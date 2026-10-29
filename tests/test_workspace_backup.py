"""Consistent SQLite snapshots and verified, non-overwriting workspace restore."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from polyforge.artifacts import ArtifactStore
from polyforge.ledger import Ledger, canonical, digest
from polyforge.service import Service
from polyforge.workspace_backup import create_backup, restore_backup
import polyforge.workspace_backup as backup_module


class WorkspaceBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db = self.root / 'source' / 'ledger.sqlite3'
        self.ledger = Ledger(self.db)
        self.artifacts = ArtifactStore(self.ledger)
        self.source = self.ledger.append('source', {'title': 'Synthetic backup source',
            'nature': 'synthetic', 'permitted_uses': ['research']})
        self.first = self.artifacts.put(b'original bytes\x00\xff', 'source.bin',
            parents=[self.source['id']], metadata={'nature': 'synthetic', 'permitted_uses': ['research']})
        self.second = self.artifacts.put(b'original bytes\x00\xff', 'alias.bin',
            parents=[self.source['id']], metadata={'nature': 'synthetic', 'permitted_uses': ['research']})
        self.result = self.ledger.append('analysis', {'value': None, 'uncertainty': None},
                                         [self.first['id'], self.second['id']])
        self.archive = self.root / 'backup.zip'
        self.destination = self.root / 'restored'

    def tearDown(self):
        self.temp.cleanup()

    def rewrite(self, mutate):
        with zipfile.ZipFile(self.archive) as reader:
            rows = [(info, reader.read(info)) for info in reader.infolist()]
        rows = mutate(rows)
        with zipfile.ZipFile(self.archive, 'w') as writer:
            for info, raw in rows:
                writer.writestr(info, raw)

    def test_round_trip_preserves_all_records_and_exact_deduplicated_blobs(self):
        before = self.ledger.list()
        created = create_backup(self.db, self.archive)
        self.assertEqual(created['status'], 'created')
        self.assertEqual(created['ledger']['record_count'], len(before))
        self.assertEqual(created['ledger']['artifact_record_count'], 2)
        self.assertEqual(len(created['artifacts']), 1)
        self.assertEqual(created['archive_sha256'], hashlib.sha256(self.archive.read_bytes()).hexdigest())
        with zipfile.ZipFile(self.archive) as reader:
            self.assertEqual(set(reader.namelist()), {'manifest.json', 'ledger.sqlite3',
                'artifacts/' + self.first['payload']['sha256'][:2] + '/' + self.first['payload']['sha256']})
        restored = restore_backup(self.archive, self.destination)
        self.assertEqual(restored['status'], 'restored')
        copy = Ledger(self.destination / 'ledger.sqlite3')
        self.assertEqual(copy.list(), before)
        self.assertTrue(copy.verify_chain()['valid'])
        self.assertEqual(ArtifactStore(copy).read(self.first['id']), b'original bytes\x00\xff')
        self.assertEqual(self.ledger.list(), before)
        self.assertEqual(stat.S_IMODE(self.archive.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(ArtifactStore(copy).path_for(self.first['id']).stat().st_mode), 0o400)

    def test_empty_workspace_and_custom_artifact_root_are_supported(self):
        empty = Ledger(self.root / 'empty.sqlite3')
        archive = self.root / 'empty.zip'
        create_backup(empty.path, archive)
        restore_backup(archive, self.root / 'empty-copy')
        self.assertEqual(Ledger(self.root / 'empty-copy/ledger.sqlite3').list(), [])
        custom = ArtifactStore(self.ledger, self.root / 'custom-blobs')
        sha = self.first['payload']['sha256']
        target = custom.root / sha[:2] / sha
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(b'original bytes\x00\xff')
        create_backup(self.db, self.archive, artifact_root=custom.root)
        restore_backup(self.archive, self.destination)
        self.assertEqual(Ledger(self.destination / 'ledger.sqlite3').list(), self.ledger.list())

    def test_service_schema_indexes_and_search_restore_without_source_data_changes(self):
        service = Service(self.db)
        before = service.ledger.list()
        original_database = hashlib.sha256(self.db.read_bytes()).hexdigest()
        original_blob = hashlib.sha256(service.artifacts.read(self.first['id'])).hexdigest()
        create_backup(self.db, self.archive)
        restore_backup(self.archive, self.destination)
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), original_database)
        self.assertEqual(hashlib.sha256(service.artifacts.read(self.first['id'])).hexdigest(), original_blob)
        restored = Service(self.destination / 'ledger.sqlite3')
        self.assertEqual(restored.ledger.list(), before)
        hits = restored.evidence.search({'query': 'Synthetic'})['hits']
        self.assertIn(self.source['id'], {hit['record_id'] for hit in hits})

    def test_changed_application_index_literal_or_search_trigger_is_rejected(self):
        Service(self.db)
        for name, original_fragment, replacement in (
                ('manufacturing_cycle_key', "'cycle'", "'CYCLE'"),
                ('evidence_search_insert', "'source','claim'", "'source','other'")):
            with self.subTest(object=name):
                with self.ledger.connect() as database:
                    item = database.execute('SELECT type,sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
                    database.execute('DROP ' + item['type'] + ' ' + name)
                    changed = item['sql'].replace(original_fragment, replacement)
                    self.assertNotEqual(changed, item['sql'])
                    database.execute(changed)
                with self.assertRaisesRegex(ValueError, 'schema|profile'):
                    create_backup(self.db, self.archive)
                self.assertFalse(self.archive.exists())
                with self.ledger.connect() as database:
                    database.execute('DROP ' + item['type'] + ' ' + name)
                    database.execute(item['sql'])

    def test_online_wal_snapshot_excludes_uncommitted_writer_records(self):
        with self.ledger.connect() as database:
            database.execute('PRAGMA journal_mode=WAL')
        before = self.ledger.list()
        with self.ledger.transaction():
            self.ledger.append('analysis', {'value': 2}, [self.result['id']])
            created = create_backup(self.db, self.archive)
            self.assertEqual(created['ledger']['record_count'], len(before))
        restore_backup(self.archive, self.destination)
        self.assertEqual({p.name for p in self.destination.iterdir()}, {'ledger.sqlite3', 'artifacts'})
        self.assertEqual(Ledger(self.destination / 'ledger.sqlite3').list(), before)
        self.assertEqual(len(self.ledger.list()), len(before) + 1)

    def test_corrupted_ledger_or_blob_never_publishes_a_backup(self):
        with self.ledger.connect() as database:
            database.execute("UPDATE records SET payload='{}' WHERE id=?", (self.source['id'],))
        with self.assertRaisesRegex(ValueError, 'hash|chain'):
            create_backup(self.db, self.archive)
        self.assertFalse(self.archive.exists())
        with self.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                             (canonical(self.source['payload']), self.source['id']))
        path = self.artifacts.path_for(self.first['id'])
        path.chmod(0o600); path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'blob|artifact|size|digest'):
            create_backup(self.db, self.archive)
        self.assertFalse(self.archive.exists())

    def test_logical_wal_size_cannot_bypass_the_database_budget(self):
        keeper = sqlite3.connect(self.db)
        try:
            keeper.execute('PRAGMA journal_mode=WAL').fetchone()
            keeper.execute('BEGIN')
            keeper.execute('SELECT count(*) FROM records').fetchone()
            self.ledger.append('source', {'text': 'x' * (256 * 1024)}, [self.source['id']])
            self.assertLess(self.db.stat().st_size, 64 * 1024)
            with patch.object(backup_module, 'MAX_DATABASE_BYTES', 64 * 1024):
                with self.assertRaisesRegex(ValueError, 'Logical SQLite snapshot'):
                    create_backup(self.db, self.archive)
            self.assertFalse(self.archive.exists())
            self.assertTrue(self.ledger.verify_chain()['valid'])
        finally:
            keeper.close()

    def test_validly_rehashed_broken_parent_or_conflicting_blob_size_is_rejected(self):
        changed = deepcopy(self.result)
        changed['parents'] = ['missing:parent']
        changed['hash'] = digest({k: v for k, v in changed.items() if k not in ('sequence', 'hash')})
        with self.ledger.connect() as database:
            database.execute('UPDATE records SET parents=?,hash=? WHERE id=?',
                (canonical(changed['parents']), changed['hash'], changed['id']))
        with self.assertRaisesRegex(ValueError, 'parent|lineage'):
            create_backup(self.db, self.archive)
        self.assertFalse(self.archive.exists())

    def test_existing_backup_or_restore_destination_is_never_overwritten(self):
        self.archive.write_bytes(b'keep original')
        with self.assertRaises(ValueError):
            create_backup(self.db, self.archive)
        self.assertEqual(self.archive.read_bytes(), b'keep original')
        self.archive.unlink(); create_backup(self.db, self.archive)
        self.destination.mkdir()
        with self.assertRaises(ValueError):
            restore_backup(self.archive, self.destination)
        sentinel = self.destination / 'keep.txt'; sentinel.write_text('original')
        with self.assertRaises(ValueError):
            restore_backup(self.archive, self.destination)
        self.assertEqual(sentinel.read_text(), 'original')

    def test_restore_rejects_unsafe_entries_without_creating_destination(self):
        for extra in ('../escape', '/absolute', 'artifacts\\escape', '.env'):
            with self.subTest(entry=extra):
                create_backup(self.db, self.archive)
                self.rewrite(lambda rows: rows + [(zipfile.ZipInfo(extra), b'unsafe')])
                with self.assertRaises(ValueError):
                    restore_backup(self.archive, self.destination)
                self.assertFalse(self.destination.exists())
                self.archive.unlink()
        create_backup(self.db, self.archive)
        link = zipfile.ZipInfo('symlink'); link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.rewrite(lambda rows: rows + [(link, b'../source')])
        with self.assertRaises(ValueError):
            restore_backup(self.archive, self.destination)
        self.assertFalse(self.destination.exists())

    def test_duplicate_or_missing_entries_fail_without_partial_restore(self):
        create_backup(self.db, self.archive)
        with self.assertWarns(UserWarning):
            self.rewrite(lambda rows: rows + [next(row for row in rows if row[0].filename == 'manifest.json')])
        with self.assertRaisesRegex(ValueError, 'duplicate|Duplicate'):
            restore_backup(self.archive, self.destination)
        self.archive.unlink(); create_backup(self.db, self.archive)
        self.rewrite(lambda rows: [row for row in rows if not row[0].filename.startswith('artifacts/')])
        with self.assertRaises(ValueError):
            restore_backup(self.archive, self.destination)
        self.assertFalse(self.destination.exists())

    def test_manifest_duplicate_keys_unknown_fields_and_forged_counts_fail(self):
        mutations = [lambda _: b'{"schema":"x","schema":"y"}',
            lambda raw: canonical(dict(json.loads(raw), extra=True)).encode(),
            lambda raw: canonical(dict(json.loads(raw), total_bytes=True)).encode(),
            lambda raw: canonical(dict(json.loads(raw), ledger={'record_count': 999,
                'artifact_record_count': 2, 'tail_hash': self.result['hash']})).encode()]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                create_backup(self.db, self.archive)
                self.rewrite(lambda rows: [(info, mutation(raw) if info.filename == 'manifest.json' else raw)
                                          for info, raw in rows])
                with self.assertRaises(ValueError):
                    restore_backup(self.archive, self.destination)
                self.assertFalse(self.destination.exists())
                self.archive.unlink()

    def test_changed_artifact_bytes_or_database_are_rejected(self):
        for selected in ('ledger.sqlite3', 'artifacts/'):
            create_backup(self.db, self.archive)
            self.rewrite(lambda rows: [(info, raw + b'changed' if info.filename.startswith(selected) else raw)
                                      for info, raw in rows])
            with self.subTest(file=selected), self.assertRaises(ValueError):
                restore_backup(self.archive, self.destination)
            self.assertFalse(self.destination.exists()); self.archive.unlink()

    def test_extra_sqlite_tables_and_executable_schema_objects_are_refused(self):
        with self.ledger.connect() as database:
            database.execute('CREATE TABLE private_credentials(token TEXT)')
        with self.assertRaisesRegex(ValueError, 'schema|table'):
            create_backup(self.db, self.archive)
        self.assertFalse(self.archive.exists())

    def test_source_and_archive_links_are_refused(self):
        db_link = self.root / 'linked.sqlite3'; db_link.symlink_to(self.db)
        with self.assertRaises(ValueError):
            create_backup(db_link, self.archive)
        create_backup(self.db, self.archive)
        link = self.root / 'linked.zip'; link.symlink_to(self.archive)
        with self.assertRaises(ValueError):
            restore_backup(link, self.destination)

    def test_blob_links_and_conflicting_sizes_are_refused(self):
        path = self.artifacts.path_for(self.first['id'])
        copy = self.root / 'external-blob'; copy.write_bytes(path.read_bytes())
        path.unlink(); path.symlink_to(copy)
        with self.assertRaisesRegex(ValueError, 'blob|artifact'):
            create_backup(self.db, self.archive)
        self.assertFalse(self.archive.exists())
        path.unlink(); path.write_bytes(copy.read_bytes())
        self.ledger.append('evidence_artifact', {'sha256': self.first['payload']['sha256'],
                                               'size_bytes': self.first['payload']['size_bytes'] + 1})
        with self.assertRaisesRegex(ValueError, 'conflicting'):
            create_backup(self.db, self.archive)
        self.assertFalse(self.archive.exists())

    def test_missing_parent_paths_are_reported_without_creating_directories(self):
        missing = self.root / 'absent' / 'backup.zip'
        with self.assertRaises(ValueError):
            create_backup(self.db, missing)
        self.assertFalse(missing.parent.exists())
        create_backup(self.db, self.archive)
        with self.assertRaises(ValueError):
            restore_backup(self.archive, self.root / 'absent' / 'restore')
        self.assertFalse(missing.parent.exists())

    def test_manifest_is_utf8_and_a_self_consistent_archive_cannot_restore_triggers(self):
        create_backup(self.db, self.archive)
        self.rewrite(lambda rows: [(info, json.dumps(json.loads(raw)).encode('utf-16')
                                  if info.filename == 'manifest.json' else raw) for info, raw in rows])
        with self.assertRaises(ValueError):
            restore_backup(self.archive, self.destination)
        self.assertFalse(self.destination.exists())
        self.archive.unlink(); create_backup(self.db, self.archive)
        with zipfile.ZipFile(self.archive) as reader:
            database = self.root / 'modified.sqlite3'; database.write_bytes(reader.read('ledger.sqlite3'))
            manifest = json.loads(reader.read('manifest.json'))
        with sqlite3.connect(database) as connection:
            connection.execute('CREATE TRIGGER backup_hidden_trigger AFTER INSERT ON records BEGIN SELECT 1; END')
        body = database.read_bytes(); manifest['database']['sha256'] = hashlib.sha256(body).hexdigest()
        manifest['total_bytes'] += len(body) - manifest['database']['size_bytes']
        manifest['database']['size_bytes'] = len(body)
        self.rewrite(lambda rows: [(info, body if info.filename == 'ledger.sqlite3' else
                                   canonical(manifest).encode() if info.filename == 'manifest.json' else raw)
                                  for info, raw in rows])
        with self.assertRaisesRegex(ValueError, 'schema|table'):
            restore_backup(self.archive, self.destination)
        self.assertFalse(self.destination.exists())

    def test_atomic_promotion_refuses_a_destination_created_during_validation(self):
        create_backup(self.db, self.archive)
        promote = backup_module._promote_new_directory
        def race(stage, target):
            target.mkdir(); (target / 'keep.txt').write_text('racing owner')
            return promote(stage, target)
        with patch.object(backup_module, '_promote_new_directory', side_effect=race):
            with self.assertRaises(ValueError):
                restore_backup(self.archive, self.destination)
        self.assertEqual((self.destination / 'keep.txt').read_text(), 'racing owner')
        self.assertFalse((self.destination / 'ledger.sqlite3').exists())

    def test_archive_entry_budget_is_checked_before_loading_the_central_directory(self):
        create_backup(self.db, self.archive)
        raw = bytearray(self.archive.read_bytes()); eocd = raw.rfind(b'PK\x05\x06')
        struct.pack_into('<HH', raw, eocd + 8, backup_module.MAX_ENTRIES + 1, backup_module.MAX_ENTRIES + 1)
        self.archive.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, 'budget|entries'):
            restore_backup(self.archive, self.destination)
        self.assertFalse(self.destination.exists())


if __name__ == '__main__':
    unittest.main()
