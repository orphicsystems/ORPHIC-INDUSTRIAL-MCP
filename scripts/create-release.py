#!/usr/bin/env python3
"""Build a private, verified source release without executing or publishing it.

The command accepts only the current checkout's fixed source roots. A passed
verification report must cover the exact runtime, tests and configuration bytes;
documentation is hashed separately and is not represented as tested software.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'polyforge.source_release/0.1'
FIXED_ROOTS = ('.github', '.gitignore', 'README.md', 'pyproject.toml',
               'requirements.lock', 'docs', 'polyforge', 'runner', 'scripts',
               'tests', 'workers')
EXCLUDED_DIRECTORIES = frozenset({'.git', '.polyforge', '.workers', '.venv',
    '.cache', '__pycache__', 'target', 'build', 'dist', 'node_modules',
    '.pytest_cache', '.mypy_cache', '.ruff_cache', '.ssh', 'credentials',
    'secrets', 'private'})
PRIVATE_FILENAMES = frozenset({'access.json', 'auth.json', 'auth-config.json',
    'access-config.json', 'access_config.json', 'auth_config.json',
    'credentials.json', 'secrets.json', 'exchange.json', 'exchange-config.json',
    'exchange_config.json'})
PRIVATE_SUFFIXES = frozenset({'.token', '.key', '.pem', '.p12', '.pfx',
    '.sqlite', '.sqlite3', '.db'})
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_REPORT_BYTES = 16 * 1024 * 1024
MAX_FILES = 20000
_SHA = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate release report JSON key')
        result[key] = value
    return result


def _constant(_):
    raise ValueError('Nonfinite release report number')


def _float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('Nonfinite release report number')
    return result


def _json(raw):
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs,
                          parse_constant=_constant, parse_float=_float)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('Release report must be strict UTF-8 JSON') from exc


def _bytes(path, limit=MAX_FILE_BYTES):
    """Read a regular file without following a final-component symbolic link."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError('Release input is not a bounded regular file')
        raw = handle.read(limit + 1)
        if len(raw) > limit:
            raise ValueError('Release input exceeds its byte budget')
        return raw


def _safe_relative(value):
    if not isinstance(value, str) or not value or '\\' in value or '\x00' in value:
        raise ValueError('Release source identity needs a relative POSIX path')
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or '..' in path.parts:
        raise ValueError('Release source identity needs a relative POSIX path')
    return value


def _source_map(report):
    if not isinstance(report, dict) or report.get('status') != 'passed':
        raise ValueError('Release requires a passed verification report')
    direct = report.get('source_sha256')
    frozen = report.get('frozen_sources_and_tests')
    nested = frozen.get('source_sha256') if isinstance(frozen, dict) else None
    if direct is not None and nested is not None and direct != nested:
        raise ValueError('Conflicting release source identity maps')
    mapping = direct if direct is not None else nested
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError('Verification report has no source_sha256 map')
    for key, value in mapping.items():
        _safe_relative(key)
        if not isinstance(value, str) or not _SHA.fullmatch(value):
            raise ValueError('Release source identity requires a SHA256 digest')
    return mapping


def _excluded(path):
    name = path.name.lower()
    return (name in EXCLUDED_DIRECTORIES or name.endswith('.egg-info') or
            name in PRIVATE_FILENAMES or name == '.env' or name.startswith('.env.') or
            path.suffix.lower() in PRIVATE_SUFFIXES or
            path.suffix.lower() in {'.pyc', '.pyo'} or
            name.endswith(('.sqlite3-wal', '.sqlite3-shm', '.sqlite-wal',
                           '.sqlite-shm', '.db-wal', '.db-shm')))


def _contains(path, parent):
    return path == parent or parent in path.parents


def _inventory(root, output):
    result = {}
    excluded = []
    total = 0

    def visit(path):
        nonlocal total
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise ValueError('Symbolic links are not supported in source release: ' + relative)
        if _contains(path, output) or _excluded(path):
            excluded.append(relative)
            return
        if stat.S_ISDIR(info.st_mode):
            for child in sorted(path.iterdir(), key=lambda p: p.name):
                visit(child)
            return
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Source release contains a non-regular file: ' + relative)
        raw = _bytes(path)
        # Access configuration is private even when given an innocuous filename.
        if path.suffix.lower() == '.json' and len(raw) <= MAX_REPORT_BYTES:
            try:
                value = _json(raw)
            except ValueError:
                value = None
            if isinstance(value, dict) and value.get('schema') == 'polyforge.access_config/0.1':
                excluded.append(relative)
                return
        total += len(raw)
        if total > MAX_TOTAL_BYTES or len(result) >= MAX_FILES:
            raise ValueError('Source release exceeds its total byte or file budget')
        result[relative] = raw

    for item in FIXED_ROOTS:
        path = root / item
        if path.exists() or path.is_symlink():
            visit(path)
    if 'pyproject.toml' not in result or 'polyforge/__init__.py' not in result:
        raise ValueError('Source release root is not the selected POLYFORGE checkout')
    return dict(sorted(result.items())), sorted(excluded)


def _tested_source(relative):
    return not (relative.startswith('docs/') or relative.lower().endswith('.md'))


def _zip(path, members):
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as archive:
        for name, raw in sorted(members.items()):
            item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (stat.S_IFREG | 0o600) << 16
            item.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(item, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def _verify_zip(path, members):
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        if [item.filename for item in infos] != sorted(members):
            raise ValueError('Produced release archive has an inconsistent member set')
        for info in infos:
            raw = archive.read(info)
            if raw != members[info.filename]:
                raise ValueError('Produced release archive failed content verification')


def create_release(output_dir, verification_report, wheel=None, *, root=ROOT):
    root = Path(root).resolve(strict=True)
    output = Path(os.path.abspath(output_dir))
    if output.exists() or output.is_symlink():
        raise FileExistsError('Release output directory must be absent')
    if not output.parent.is_dir() or output.parent.resolve() != output.parent:
        raise ValueError('Release output parent must exist without symbolic links')
    report_path = Path(os.path.abspath(verification_report))
    if any(parent.is_symlink() for parent in report_path.parents):
        raise ValueError('Verification report may not traverse symbolic links')
    report_raw = _bytes(report_path, MAX_REPORT_BYTES)
    report = _json(report_raw)
    checked = _source_map(report)
    files, excluded = _inventory(root, output)
    required = {name: _sha(raw) for name, raw in files.items() if _tested_source(name)}
    missing = set(required) - set(checked)
    if missing:
        raise ValueError('Verification report does not cover source: ' + ', '.join(sorted(missing)))
    changed = [name for name, sha in required.items() if checked[name] != sha]
    if changed:
        raise ValueError('Source changed after verification: ' + ', '.join(changed))
    extra = set(checked) - set(files)
    # Extra identities are not silently treated as a verified release source.
    # A report may legitimately cover compiled/native inputs outside this bundle;
    # list those omissions explicitly without trusting or reading their paths.
    members = {'source/' + name: raw for name, raw in files.items()}
    members['verification/report.json'] = report_raw
    wheel_description = None
    if wheel is not None:
        wheel_path = Path(os.path.abspath(wheel))
        if wheel_path.suffix != '.whl' or not wheel_path.name.isascii():
            raise ValueError('Release wheel must have an ASCII .whl filename')
        if any(parent.is_symlink() for parent in wheel_path.parents):
            raise ValueError('Release wheel may not traverse symbolic links')
        wheel_raw = _bytes(wheel_path)
        wheel_hash = _sha(wheel_raw)
        if report.get('wheel_sha256') != wheel_hash:
            raise ValueError('Wheel does not match verification report wheel_sha256')
        members['packages/' + wheel_path.name] = wheel_raw
        wheel_description = {'path': 'packages/' + wheel_path.name,
                             'sha256': wheel_hash, 'size_bytes': len(wheel_raw)}
    manifest = {
        'schema': SCHEMA,
        'status': 'verified_local_bundle',
        'report_sha256': _sha(report_raw),
        'source_sha256': required,
        'documentation_and_evidence_sha256': {name: _sha(raw) for name, raw in files.items()
                                               if not _tested_source(name)},
        'excluded_paths': excluded,
        'report_sources_not_bundled': sorted(extra),
        'wheel': wheel_description,
        'members': {name: {'sha256': _sha(raw), 'size_bytes': len(raw)}
                    for name, raw in sorted(members.items())},
        'authority': {'published': False, 'signed': False,
            'physical_qualification': False, 'hosted_ci_executed': False},
    }
    manifest_raw = (json.dumps(manifest, sort_keys=True, indent=2, ensure_ascii=True,
                               allow_nan=False) + '\n').encode('utf-8')
    members['manifest.json'] = manifest_raw
    # Work in a private directory and verify before exposing the completed files.
    # mkdir is exclusive: an existing or racing destination is never overwritten.
    with tempfile.TemporaryDirectory(prefix='.polyforge-release-', dir=output.parent) as temp:
        private = Path(temp)
        bundle = private / 'polyforge-source-release.zip'
        _zip(bundle, members)
        os.chmod(bundle, 0o600)
        _verify_zip(bundle, members)
        archive_sha = _sha(_bytes(bundle, MAX_TOTAL_BYTES + MAX_REPORT_BYTES + MAX_FILE_BYTES))
        summary = {'schema': SCHEMA, 'status': 'passed',
            'archive': 'polyforge-source-release.zip', 'archive_sha256': archive_sha,
            'manifest_sha256': _sha(manifest_raw),
            'source_files': len(required),
            'documentation_and_evidence_files': len(files) - len(required),
            'archive_members': len(members), 'wheel': wheel_description,
            'published': False, 'signed': False}
        (private / 'manifest.json').write_bytes(manifest_raw)
        (private / 'release.json').write_text(json.dumps(summary, sort_keys=True, indent=2) + '\n')
        os.mkdir(output, 0o700)
        try:
            def copy_file(name):
                descriptor = os.open(output / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, 'wb') as target:
                    with (private / name).open('rb') as source:
                        shutil.copyfileobj(source, target)
                    target.flush()
                    os.fsync(target.fileno())

            for name in ('polyforge-source-release.zip', 'manifest.json'):
                copy_file(name)
            _verify_zip(output / summary['archive'], members)
            if _sha(_bytes(output / summary['archive'],
                           MAX_TOTAL_BYTES + MAX_REPORT_BYTES + MAX_FILE_BYTES)) != archive_sha:
                raise ValueError('Completed release archive does not retain its original identity')
            copy_file('release.json')
        except BaseException:
            # Remove only files created by this invocation, never a prior output.
            for name in ('polyforge-source-release.zip', 'manifest.json', 'release.json'):
                (output / name).unlink(missing_ok=True)
            output.rmdir()
            raise
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--verification-report', required=True)
    parser.add_argument('--wheel')
    args = parser.parse_args(argv)
    try:
        result = create_release(args.output_dir, args.verification_report, args.wheel)
    except (OSError, ValueError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        # Credentials, source bytes and environment values are never printed.
        parser.exit(1, 'Release refused: ' + str(exc) + '\n')
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
