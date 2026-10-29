"""Evidence bytes remain immutable, bounded, permission-scoped and traceable."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from polyforge.artifacts import ArtifactStore, MAX_ARTIFACT_BYTES
from polyforge.ledger import Ledger


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.ledger = Ledger(self.root/'ledger.sqlite3')
        self.store = ArtifactStore(self.ledger)

    def tearDown(self):
        self.temp.cleanup()

    def put(self, content=b'original\x00signal', **kwargs):
        return self.store.put(content, kwargs.pop('filename','signal.bin'),
                              metadata=kwargs.pop('metadata',{'permitted_uses':['research']}), **kwargs)

    def test_raw_bytes_sha_and_restart_recovery(self):
        original = b'original\x00signal'
        record = self.put(original)
        self.assertEqual(record['payload']['sha256'], hashlib.sha256(original).hexdigest())
        self.assertEqual(record['payload']['size_bytes'],len(original))
        self.assertEqual(ArtifactStore(Ledger(self.ledger.path)).read(record['id']), original)
        self.assertNotIn('path', record['payload'])
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_content_dedup_keeps_distinct_evidence_captures(self):
        first = self.put()
        second = self.put(filename='second-capture.bin')
        self.assertNotEqual(first['id'],second['id'])
        self.assertEqual(first['payload']['sha256'],second['payload']['sha256'])
        self.assertEqual(self.store.path_for(first['id']), self.store.path_for(second['id']))
        self.assertEqual(len(list(self.store.root.glob('*/*'))),1)

    def test_parent_rights_intersect_and_cannot_be_widened(self):
        parent = self.ledger.append('source',{'permitted_uses':['research','internal']})
        child = self.put(parents=[parent['id']], metadata={'permitted_uses':['research','publish']})
        self.assertEqual(child['payload']['permitted_uses'],['research'])
        no_rights = self.ledger.append('source',{'permitted_uses':[]})
        restricted = self.put(parents=[no_rights['id']])
        self.assertEqual(restricted['payload']['permitted_uses'],[])
        self.assertEqual(self.store.read(restricted['id']),b'original\x00signal')
        with self.assertRaisesRegex(ValueError,'does not permit'):
            self.store.require_use(restricted['id'])

    def test_explicit_declared_uses_are_required(self):
        for metadata in (None,{}, {'permitted_uses':[]},{'permitted_uses':'research'}):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                self.store.put(b'abc','file.bin',metadata=metadata)
        self.assertEqual(self.ledger.list(),[])
        self.assertEqual(list(self.store.root.iterdir()),[])

    def test_bad_parent_is_rejected_before_file_publication(self):
        with self.assertRaises(ValueError):
            self.put(parents=['missing'])
        self.assertEqual(self.ledger.list(),[])
        self.assertEqual(list(self.store.root.iterdir()),[])

    def test_filename_and_header_injection_are_rejected(self):
        for name in ('../outside','/absolute','a/b','a\\b','..','', 'name\nheader'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.put(filename=name)
        for media_type in ('text/html\r\nX-Header: injected','text/plain; charset=utf-8','invalid'):
            with self.subTest(media_type=media_type), self.assertRaises(ValueError):
                self.put(media_type=media_type)
        self.assertEqual(self.ledger.list(),[])

    def test_capture_metadata_cannot_override_content_identity(self):
        for key in ('sha256','size_bytes','filename','media_type','path','storage_path','schema','revision'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.put(metadata={'permitted_uses':['research'],key:'forged'})

    def test_tampering_detected_without_overwriting_the_blob(self):
        record = self.put(b'original')
        path = self.store.path_for(record['id'])
        os.chmod(path,0o600)
        path.write_bytes(b'changed!')
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            self.store.read(record['id'])
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            self.put(b'original')
        self.assertEqual(path.read_bytes(),b'changed!')
        self.assertEqual(len(self.ledger.list('evidence_artifact')),1)

    def test_missing_or_symlinked_blob_is_rejected(self):
        record = self.put()
        path = self.store.path_for(record['id'])
        path.unlink()
        with self.assertRaises(ValueError):
            self.store.read(record['id'])
        outside = self.root/'outside.bin'
        outside.write_bytes(b'not a retained blob')
        path.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.store.path_for(record['id'])

    def test_forged_digest_never_becomes_a_filesystem_path(self):
        record = self.ledger.append('evidence_artifact',{'sha256':'../../outside','size_bytes':1})
        with self.assertRaisesRegex(ValueError,'content identity'):
            self.store.read(record['id'])

    def test_oversized_content_is_rejected_without_writing(self):
        with self.assertRaisesRegex(ValueError,'64 MiB'):
            self.put(b'x'*(MAX_ARTIFACT_BYTES+1))
        self.assertEqual(self.ledger.list(),[])
        self.assertEqual(list(self.store.root.iterdir()),[])

    def test_nature_channel_consistency_and_metadata_snapshot(self):
        with self.assertRaises(ValueError):
            self.put(metadata={'permitted_uses':['research'],'nature':'synthetic','capture_channel':'instrument'})
        metadata = {'permitted_uses':['research'],'nature':'synthetic','capture_channel':'synthetic_generator'}
        result = self.put(metadata=metadata)
        metadata['permitted_uses'].append('publish')
        self.assertEqual(self.ledger.get(result['id'])['payload']['permitted_uses'],['research'])

    def test_concurrent_capture_atomically_publishes_one_blob(self):
        def capture(_):
            return self.put(b'concurrent bytes')['id']
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids = list(pool.map(capture,range(8)))
        self.assertEqual(len(set(ids)),8)
        self.assertEqual(len(list(self.store.root.glob('*/*'))),1)
        self.assertTrue(self.ledger.verify_chain()['valid'])
        self.assertTrue(all(self.store.read(key)==b'concurrent bytes' for key in ids))
