"""Verified SQLite/artifact snapshots and non-overwriting workspace restore.

This is an offline administrative utility for the selected ledger schema. It
captures one consistent database snapshot and only its referenced content blobs;
it never captures environment variables, access configuration or worker files.
Digests establish byte identity and integrity, not source authenticity.
"""
from contextlib import contextmanager
import ctypes
from datetime import datetime, timezone
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import struct
import tempfile
import time
from urllib.parse import quote
import zipfile

from .json_input import finite_float
from .ledger import canonical, digest


SCHEMA = 'polyforge.workspace_backup/0.1'
MAX_DATABASE_BYTES = 256 * 1024 * 1024
MAX_BLOB_BYTES = 64 * 1024 * 1024
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
MAX_CENTRAL_BYTES = 8 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_RECORDS = 200000
_SHA = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)
_CHUNK = 1024 * 1024
_COLUMNS = ['sequence', 'id', 'kind', 'created_at', 'payload', 'parents', 'previous_hash', 'hash']
_TABLE = '''CREATE TABLE records (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL,
    payload TEXT NOT NULL, parents TEXT NOT NULL,
    previous_hash TEXT NOT NULL, hash TEXT NOT NULL)'''
_APPLICATION_SCHEMA = {
    'records': ('table', 'records', _TABLE),
    'sqlite_sequence': ('table', 'sqlite_sequence', 'CREATE TABLE sqlite_sequence(name,seq)'),
    'sqlite_autoindex_records_1': ('index', 'records', None),
    'manufacturing_cycle_key': ('index', 'records', """CREATE UNIQUE INDEX manufacturing_cycle_key
        ON records(json_extract(payload, '$.work_order_id'), json_extract(payload, '$.cycle_number'))
        WHERE kind = 'cycle'"""),
    'learning_disposition_once': ('index', 'records', """CREATE UNIQUE INDEX learning_disposition_once
        ON records(json_extract(payload, '$.proposal_id')) WHERE kind = 'change_disposition'"""),
    'lifecycle_account_identity': ('index', 'records', """CREATE UNIQUE INDEX lifecycle_account_identity
        ON records(json_extract(payload, '$.canonical_identity')) WHERE kind = 'market_account'"""),
    'edge_packet_message_key': ('index', 'records', """CREATE UNIQUE INDEX edge_packet_message_key
        ON records(json_extract(payload,'$.message_id')) WHERE kind='edge_packet'"""),
    'edge_packet_ack_key': ('index', 'records', """CREATE UNIQUE INDEX edge_packet_ack_key
        ON records(json_extract(payload,'$.message_id')) WHERE kind='edge_packet_ack'"""),
    'evidence_search': ('table', 'evidence_search',
        'CREATE VIRTUAL TABLE evidence_search USING fts5(record_id UNINDEXED,title,body)'),
    'evidence_search_data': ('table', 'evidence_search_data',
        "CREATE TABLE 'evidence_search_data'(id INTEGER PRIMARY KEY, block BLOB)"),
    'evidence_search_idx': ('table', 'evidence_search_idx',
        "CREATE TABLE 'evidence_search_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID"),
    'evidence_search_content': ('table', 'evidence_search_content',
        "CREATE TABLE 'evidence_search_content'(id INTEGER PRIMARY KEY, c0, c1, c2)"),
    'evidence_search_docsize': ('table', 'evidence_search_docsize',
        "CREATE TABLE 'evidence_search_docsize'(id INTEGER PRIMARY KEY, sz BLOB)"),
    'evidence_search_config': ('table', 'evidence_search_config',
        "CREATE TABLE 'evidence_search_config'(k PRIMARY KEY, v) WITHOUT ROWID"),
    'evidence_search_insert': ('trigger', 'records', """CREATE TRIGGER evidence_search_insert AFTER INSERT ON records
        WHEN new.kind IN ('source','claim','research_question','hypothesis') BEGIN
        INSERT INTO evidence_search(record_id,title,body) VALUES(new.id,
        COALESCE(json_extract(new.payload,'$.title'),json_extract(new.payload,'$.name'),''),
        COALESCE(json_extract(new.payload,'$.content'),json_extract(new.payload,'$.text'),
        json_extract(new.payload,'$.question'),json_extract(new.payload,'$.statement'),'')); END"""),
}
_SEARCH_SCHEMA = frozenset(name for name in _APPLICATION_SCHEMA if name.startswith('evidence_search'))


def _integer(value, name, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(name + ' exceeds its nonnegative integer budget')
    return value


def _sha(value):
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        raise ValueError('Backup content identity requires a SHA256 digest')
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate backup JSON key')
        result[key] = value
    return result


def _constant(_):
    raise ValueError('Nonfinite backup JSON number')


def _json(raw):
    try:
        if isinstance(raw, bytes):
            raw = raw.decode('utf-8')
        return json.loads(raw, object_pairs_hook=_pairs, parse_float=finite_float,
                          parse_constant=_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise ValueError('Backup JSON is not strict finite UTF-8 data') from exc


def _object(value, fields, name):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(name + ' requires exactly its declared fields')
    return value


def _sql_shape(value):
    # SQL keywords/identifiers are case-insensitive; quoted strings are not.
    # A case-folded WHERE kind='CYCLE' must never stand in for kind='cycle'.
    output = []; position = 0
    while position < len(value):
        char = value[position]
        if char in ('\'', '"', '`', '['):
            close = ']' if char == '[' else char
            start = position; position += 1
            while position < len(value):
                if value[position] == close:
                    position += 1
                    if position < len(value) and value[position] == close:
                        position += 1
                    else:
                        break
                else:
                    position += 1
            else:
                raise ValueError('Backup schema contains unterminated quoted SQL')
            output.append(value[start:position])
        else:
            if not char.isspace():
                output.append(char.lower())
            position += 1
    return ''.join(output)


@contextmanager
def _readonly_database(path, *, immutable=False):
    database = sqlite3.connect('file:' + quote(str(path), safe='/') + '?mode=ro'
                               + ('&immutable=1' if immutable else ''),
                               uri=True, timeout=30)
    try:
        database.row_factory = sqlite3.Row
        database.enable_load_extension(False)
        database.execute('PRAGMA trusted_schema=OFF')
        database.execute('PRAGMA query_only=ON')
        yield database
    finally:
        database.close()


def _ledger_info(path):
    """Validate exact known application schema, chain and complete ancestry."""
    try:
        with path.open('rb') as handle:
            if handle.read(20)[18:20] != b'\x01\x01':
                raise ValueError('Backup database must be a self-contained DELETE-journal snapshot')
        with _readonly_database(path, immutable=True) as database:
            objects = database.execute('SELECT type,name,tbl_name,sql FROM sqlite_master').fetchall()
            required = {'records', 'sqlite_sequence', 'sqlite_autoindex_records_1'}
            present = {row['name'] for row in objects}
            if (not required <= present or not present <= set(_APPLICATION_SCHEMA)
                    or present & _SEARCH_SCHEMA and not _SEARCH_SCHEMA <= present):
                raise ValueError('Backup database schema contains unsupported tables or objects')
            for row in objects:
                kind, table, sql = _APPLICATION_SCHEMA[row['name']]
                valid = (row['type'] == kind and row['tbl_name'] == table
                         and (row['sql'] is None if sql is None else
                              isinstance(row['sql'], str) and _sql_shape(row['sql']) == _sql_shape(sql)))
                if not valid:
                    raise ValueError('Backup database schema is not the selected ledger profile')
            if [row['name'] for row in database.execute('PRAGMA table_info(records)')] != _COLUMNS:
                raise ValueError('Backup ledger columns differ from the selected schema')
            if database.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Backup SQLite integrity check failed')
            count = database.execute('SELECT count(*) FROM records').fetchone()[0]
            _integer(count, 'Ledger record count', MAX_RECORDS)
            previous = '0' * 64
            seen = set()
            blobs = {}
            artifact_count = 0
            maximum_sequence = 0
            for row in database.execute('SELECT * FROM records ORDER BY sequence'):
                record = dict(row)
                if (type(record['sequence']) is not int or record['sequence'] <= maximum_sequence
                        or any(not isinstance(record[key], str) for key in _COLUMNS[1:])):
                    raise ValueError('Backup ledger record shape is invalid')
                maximum_sequence = record['sequence']
                record['payload'], record['parents'] = _json(record['payload']), _json(record['parents'])
                if not isinstance(record['payload'], dict) or not isinstance(record['parents'], list):
                    raise ValueError('Backup ledger payload or lineage is malformed')
                if (any(not isinstance(parent, str) or parent not in seen for parent in record['parents'])
                        or len(set(record['parents'])) != len(record['parents'])):
                    raise ValueError('Backup ledger has missing, forward or duplicate lineage parents')
                identity = {key: value for key, value in record.items() if key not in ('sequence', 'hash')}
                if (record['id'] in seen or record['previous_hash'] != previous
                        or digest(identity) != _sha(record['hash'])):
                    raise ValueError('Backup ledger hash chain is invalid')
                previous = record['hash']; seen.add(record['id'])
                if record['kind'] == 'evidence_artifact':
                    artifact_count += 1
                    sha = _sha(record['payload'].get('sha256'))
                    size = _integer(record['payload'].get('size_bytes'), 'Artifact size', MAX_BLOB_BYTES)
                    if sha in blobs and blobs[sha] != size:
                        raise ValueError('Artifact content identity has conflicting retained sizes')
                    blobs[sha] = size
            sequence = database.execute('SELECT name,seq FROM sqlite_sequence').fetchall()
            if (len(sequence) > 1 or sequence and (sequence[0]['name'] != 'records'
                    or type(sequence[0]['seq']) is not int or sequence[0]['seq'] < maximum_sequence)):
                raise ValueError('Backup database sequence metadata is invalid')
            return {'record_count': count, 'artifact_record_count': artifact_count,
                    'tail_hash': previous}, blobs
    except (sqlite3.Error, TypeError, KeyError, OverflowError) as exc:
        raise ValueError('Backup database is not a valid selected ledger') from exc


def _regular(path, maximum, name):
    try:
        path = Path(path)
        if path.is_symlink() or not path.is_file():
            raise ValueError(name + ' must be a regular file without a link')
        size = path.stat().st_size
        if not 0 <= size <= maximum:
            raise ValueError(name + ' exceeds its byte budget')
        return path.resolve()
    except (OSError, RuntimeError, TypeError) as exc:
        raise ValueError(name + ' is unavailable or is not a regular file') from exc


def _output(path):
    try:
        path = Path(path)
        if path.exists() or path.is_symlink():
            raise ValueError('Backup or restore destination already exists')
        if not path.name or path.name in ('.', '..'):
            raise ValueError('A new destination name is required')
        parent = path.parent.resolve(strict=True)
        if not parent.is_dir():
            raise ValueError('Destination parent must be an existing directory')
        return parent / path.name
    except (OSError, RuntimeError, TypeError) as exc:
        raise ValueError('Destination parent must be an existing accessible directory') from exc


def _sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _info(name, mode):
    info = zipfile.ZipInfo(name)
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | mode) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def _transfer(source, target, expected_size=None, expected_sha=None, maximum=MAX_BLOB_BYTES):
    sha = hashlib.sha256(); total = 0
    while True:
        raw = source.read(min(_CHUNK, maximum + 1 - total))
        if not raw:
            break
        total += len(raw)
        if total > maximum or expected_size is not None and total > expected_size:
            raise ValueError('Backup file exceeds its retained size or byte budget')
        sha.update(raw); target.write(raw)
    actual = sha.hexdigest()
    if expected_size is not None and total != expected_size or expected_sha is not None and actual != expected_sha:
        raise ValueError('Backup artifact or database size/digest mismatch')
    return actual, total


@contextmanager
def _blob(root, sha, expected_size):
    directory = prefix = descriptor = None
    try:
        flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, 'O_NOFOLLOW', 0)
        directory = os.open(root, flags)
        prefix = os.open(sha[:2], flags, dir_fd=directory)
        descriptor = os.open(sha, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=prefix)
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size != expected_size:
            raise ValueError('Retained artifact blob size/type mismatch')
        with os.fdopen(descriptor, 'rb') as handle:
            descriptor = None
            yield handle
    except OSError as exc:
        raise ValueError('Retained artifact blob is absent, linked or unreadable') from exc
    finally:
        for descriptor in (descriptor, prefix, directory):
            if descriptor is not None:
                os.close(descriptor)


def _file_sha(path):
    sha = hashlib.sha256()
    with path.open('rb') as handle:
        for raw in iter(lambda: handle.read(_CHUNK), b''):
            sha.update(raw)
    return sha.hexdigest()


def create_backup(database_path, output_archive, artifact_root=None):
    """Create a new verified archive using SQLite's consistent online backup API."""
    source_path = _regular(database_path, MAX_DATABASE_BYTES, 'Source database')
    output = _output(output_archive)
    blobs_root = Path(artifact_root) if artifact_root is not None else source_path.parent / 'artifacts'
    if blobs_root.is_symlink():
        raise ValueError('Artifact root must not be a symbolic link')
    blobs_root = blobs_root.resolve()
    if output.is_relative_to(blobs_root):
        raise ValueError('Backup archives cannot be written inside the evidence blob store')
    with tempfile.TemporaryDirectory(prefix='.polyforge-backup-', dir=output.parent) as directory:
        work = Path(directory)
        snapshot = work / 'ledger.sqlite3'
        deadline = time.monotonic() + 30
        def progress(_status, _remaining, total_pages):
            if time.monotonic() > deadline:
                raise ValueError('SQLite snapshot exceeded its 30-second budget')
            if total_pages * page_size > MAX_DATABASE_BYTES:
                raise ValueError('Logical SQLite snapshot exceeds its database byte budget')
        try:
            with _readonly_database(source_path) as source:
                page_size = source.execute('PRAGMA page_size').fetchone()[0]
                if source.execute('PRAGMA page_count').fetchone()[0] * page_size > MAX_DATABASE_BYTES:
                    raise ValueError('Logical SQLite snapshot exceeds its database byte budget')
                target = sqlite3.connect(snapshot)
                try:
                    source.backup(target, pages=1024, progress=progress, sleep=.01)
                    # A live WAL source is read consistently, then only the
                    # completed private snapshot changes journal mode. This
                    # keeps the archive independent of WAL/SHM sidecars.
                    if target.execute('PRAGMA journal_mode=DELETE').fetchone()[0] != 'delete':
                        raise ValueError('Snapshot could not become a standalone database')
                finally:
                    target.close()
            snapshot = _regular(snapshot, MAX_DATABASE_BYTES, 'Snapshot database')
            ledger, blobs = _ledger_info(snapshot)
            if len(blobs) + 2 > MAX_ENTRIES:
                raise ValueError('Backup artifact entries exceed the archive budget')
            total = snapshot.stat().st_size + sum(blobs.values())
            if total > MAX_TOTAL_BYTES:
                raise ValueError('Backup files exceed the 1 GiB profile budget')
            pending = work / 'snapshot.zip'
            with pending.open('xb') as raw_archive:
                os.chmod(pending, 0o600)
                with zipfile.ZipFile(raw_archive, 'w', allowZip64=False) as writer:
                    with snapshot.open('rb') as incoming, writer.open(_info('ledger.sqlite3', 0o600), 'w') as outgoing:
                        sha, size = _transfer(incoming, outgoing, maximum=MAX_DATABASE_BYTES)
                    database = {'path': 'ledger.sqlite3', 'sha256': sha, 'size_bytes': size}
                    artifacts = []
                    for blob_sha, blob_size in sorted(blobs.items()):
                        name = 'artifacts/' + blob_sha[:2] + '/' + blob_sha
                        with _blob(blobs_root, blob_sha, blob_size) as incoming, writer.open(_info(name, 0o400), 'w') as outgoing:
                            _transfer(incoming, outgoing, blob_size, blob_sha)
                        artifacts.append({'path': name, 'sha256': blob_sha, 'size_bytes': blob_size})
                    manifest = {'schema': SCHEMA, 'created_at': datetime.now(timezone.utc).isoformat(),
                                'database': database, 'ledger': ledger,
                                'artifacts': artifacts, 'total_bytes': total}
                    encoded = canonical(manifest).encode('utf-8')
                    if len(encoded) > MAX_MANIFEST_BYTES:
                        raise ValueError('Backup manifest exceeds its byte budget')
                    writer.writestr(_info('manifest.json', 0o600), encoded)
                raw_archive.flush(); os.fsync(raw_archive.fileno())
            archive_sha = _file_sha(pending)
            try:
                os.link(pending, output)
            except FileExistsError as exc:
                raise ValueError('Backup destination appeared before publication') from exc
            _sync_directory(output.parent)
            return dict(manifest, status='created', archive_path=str(output), archive_sha256=archive_sha)
        except (sqlite3.Error, OSError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
            raise ValueError('Workspace backup could not be created without replacing data') from exc


def _preflight(handle):
    size = os.fstat(handle.fileno()).st_size
    if not 22 <= size <= MAX_TOTAL_BYTES + MAX_MANIFEST_BYTES + MAX_CENTRAL_BYTES:
        raise ValueError('Backup archive exceeds its byte budget')
    handle.seek(-22, os.SEEK_END)
    header = handle.read(22)
    if header[:4] != b'PK\x05\x06':
        raise ValueError('Backup ZIP envelope must be single-volume without a comment')
    _, disk, start_disk, on_disk, entries, central_bytes, offset, comment = struct.unpack('<4s4H2LH', header)
    if (disk or start_disk or comment or entries != on_disk or not 2 <= entries <= MAX_ENTRIES
            or central_bytes > MAX_CENTRAL_BYTES or offset + central_bytes != size - 22
            or entries == 65535 or offset == 0xffffffff):
        raise ValueError('Backup ZIP entries or central-directory budget is invalid')
    handle.seek(0)
    if handle.read(4) != b'PK\x03\x04':
        raise ValueError('Backup ZIP must start with its own file records')
    handle.seek(0)


def _manifest(value):
    _object(value, {'schema', 'created_at', 'database', 'ledger', 'artifacts', 'total_bytes'}, 'Backup manifest')
    if value['schema'] != SCHEMA:
        raise ValueError('Unsupported backup manifest schema')
    if not isinstance(value['created_at'], str) or len(value['created_at']) > 100:
        raise ValueError('Backup creation time is invalid')
    try:
        if datetime.fromisoformat(value['created_at']).tzinfo is None:
            raise ValueError('Backup creation time requires a timezone')
    except ValueError as exc:
        raise ValueError('Backup creation time is invalid') from exc
    database = _object(value['database'], {'path', 'sha256', 'size_bytes'}, 'Backup database')
    if database['path'] != 'ledger.sqlite3':
        raise ValueError('Backup database path is fixed')
    _sha(database['sha256']); _integer(database['size_bytes'], 'Database size', MAX_DATABASE_BYTES)
    ledger = _object(value['ledger'], {'record_count', 'artifact_record_count', 'tail_hash'}, 'Backup ledger')
    _integer(ledger['record_count'], 'Record count', MAX_RECORDS)
    _integer(ledger['artifact_record_count'], 'Artifact record count', MAX_RECORDS)
    _sha(ledger['tail_hash'])
    artifacts = value['artifacts']
    if not isinstance(artifacts, list) or len(artifacts) + 2 > MAX_ENTRIES:
        raise ValueError('Backup artifact entries exceed their budget')
    blobs = {}
    for artifact in artifacts:
        _object(artifact, {'path', 'sha256', 'size_bytes'}, 'Backup artifact')
        sha = _sha(artifact['sha256'])
        if artifact['path'] != 'artifacts/' + sha[:2] + '/' + sha or sha in blobs:
            raise ValueError('Backup artifact path or duplicate identity is invalid')
        blobs[sha] = _integer(artifact['size_bytes'], 'Artifact size', MAX_BLOB_BYTES)
    total = _integer(value['total_bytes'], 'Backup total size', MAX_TOTAL_BYTES)
    if total != database['size_bytes'] + sum(blobs.values()):
        raise ValueError('Backup manifest total does not match its file declarations')
    return blobs


def _promote_new_directory(stage, target):
    """Linux's atomic NOREPLACE rename never replaces a racing destination."""
    library = ctypes.CDLL(None, use_errno=True)
    rename = getattr(library, 'renameat2', None)
    if rename is None:
        raise ValueError('Atomic non-overwriting restore is unavailable on this platform')
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(stage), -100, os.fsencode(target), 1) != 0:
        code = ctypes.get_errno()
        if code in (errno.EEXIST, errno.ENOTEMPTY):
            raise ValueError('Restore destination appeared before atomic promotion')
        raise ValueError('Atomic restore promotion failed')


def restore_backup(archive, target_dir):
    """Verify all snapshot bytes, then atomically create one new offline workspace."""
    archive_path = _regular(archive, MAX_TOTAL_BYTES + MAX_MANIFEST_BYTES + MAX_CENTRAL_BYTES, 'Backup archive')
    target = _output(target_dir)
    try:
        with archive_path.open('rb') as raw:
            initial = os.fstat(raw.fileno())
            archive_sha = hashlib.sha256()
            for chunk in iter(lambda: raw.read(_CHUNK), b''):
                archive_sha.update(chunk)
            _preflight(raw)
            with zipfile.ZipFile(raw) as reader:
                infos = reader.infolist()
                names = [info.filename for info in infos]
                if len(names) != len(set(names)):
                    raise ValueError('Backup archive contains duplicate file entries')
                total = 0
                for info in infos:
                    mode = (info.external_attr >> 16) & 0xffff
                    if (info.is_dir() or stat.S_IFMT(mode) not in (0, stat.S_IFREG)
                            or info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                        raise ValueError('Backup archive contains a link, special or unsupported entry')
                    if (info.filename.startswith('/') or '\\' in info.filename
                            or any(part in ('', '.', '..') for part in info.filename.split('/'))):
                        raise ValueError('Backup archive contains an unsafe path')
                    maximum = (MAX_MANIFEST_BYTES if info.filename == 'manifest.json' else
                               MAX_DATABASE_BYTES if info.filename == 'ledger.sqlite3' else MAX_BLOB_BYTES)
                    if not 0 <= info.file_size <= maximum:
                        raise ValueError('Backup file size exceeds its budget')
                    total += info.file_size
                if total > MAX_TOTAL_BYTES + MAX_MANIFEST_BYTES:
                    raise ValueError('Expanded backup exceeds its total byte budget')
                if 'manifest.json' not in names:
                    raise ValueError('Backup manifest is absent')
                manifest = _json(reader.read('manifest.json'))
                blobs = _manifest(manifest)
                declared = [manifest['database']] + manifest['artifacts']
                if set(names) != {'manifest.json', *(item['path'] for item in declared)}:
                    raise ValueError('Backup files differ from the exact manifest')
                for item in declared:
                    if reader.getinfo(item['path']).file_size != item['size_bytes']:
                        raise ValueError('Backup ZIP and manifest sizes disagree')
                with tempfile.TemporaryDirectory(prefix='.polyforge-restore-', dir=target.parent) as directory:
                    stage = Path(directory) / 'workspace'; stage.mkdir(mode=0o700)
                    database = stage / 'ledger.sqlite3'
                    item = manifest['database']
                    with reader.open(item['path']) as incoming, database.open('xb') as outgoing:
                        os.chmod(database, 0o600)
                        _transfer(incoming, outgoing, item['size_bytes'], item['sha256'], MAX_DATABASE_BYTES)
                        outgoing.flush(); os.fsync(outgoing.fileno())
                    ledger, actual_blobs = _ledger_info(database)
                    if ledger != manifest['ledger'] or actual_blobs != blobs:
                        raise ValueError('Backup ledger and artifact declarations do not match original records')
                    (stage / 'artifacts').mkdir(mode=0o700)
                    for item in manifest['artifacts']:
                        path = stage / item['path']; path.parent.mkdir(mode=0o700, exist_ok=True)
                        with reader.open(item['path']) as incoming, path.open('xb') as outgoing:
                            _transfer(incoming, outgoing, item['size_bytes'], item['sha256'])
                            outgoing.flush(); os.fsync(outgoing.fileno())
                        os.chmod(path, 0o400)
                    for prefix in sorted((stage / 'artifacts').iterdir()):
                        _sync_directory(prefix)
                    _sync_directory(stage / 'artifacts')
                    _sync_directory(stage)
                    final = os.fstat(raw.fileno())
                    if (initial.st_size, initial.st_mtime_ns, initial.st_ctime_ns) != (final.st_size, final.st_mtime_ns, final.st_ctime_ns):
                        raise ValueError('Backup archive changed during validation')
                    _promote_new_directory(stage, target)
                    _sync_directory(target.parent)
                return dict(manifest, status='restored', restored_to=str(target), archive_sha256=archive_sha.hexdigest())
    except (OSError, sqlite3.Error, zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError) as exc:
        raise ValueError('Workspace backup could not be restored into a new destination') from exc
