import tempfile
import unittest
from pathlib import Path
from polyforge.ledger import Ledger


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'ledger.sqlite3'
        self.ledger = Ledger(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_persists_and_checks_chain(self):
        source = self.ledger.append('source', {'title': 'Supplier sheet', 'nature': 'reported_claim'})
        claim = self.ledger.append('claim', {'text': 'Reported value'}, [source['id']])
        self.assertEqual(Ledger(self.path).get(claim['id'])['parents'], [source['id']])
        self.assertEqual(self.ledger.verify_chain(), {'valid': True, 'records': 2})

    def test_missing_parent_is_atomic(self):
        with self.assertRaises(ValueError):
            self.ledger.append('claim', {'text': 'unsupported'}, ['missing'])
        self.assertEqual(self.ledger.list(), [])

    def test_hash_detects_tampering(self):
        self.ledger.append('source', {'title': 'Original'})
        with self.ledger.connect() as db:
            db.execute("UPDATE records SET payload = '{}' WHERE sequence=1")
        self.assertFalse(self.ledger.verify_chain()['valid'])

    def test_payload_is_immutable_snapshot(self):
        data = {'title': 'Original'}
        record = self.ledger.append('source', data)
        data['title'] = 'changed'
        self.assertEqual(self.ledger.get(record['id'])['payload']['title'], 'Original')

    def test_reject_nonfinite_and_duplicate_parents(self):
        with self.assertRaises(ValueError):
            self.ledger.append('source', {'value': float('nan')})
        source = self.ledger.append('source', {'title': 'x'})
        with self.assertRaises(ValueError):
            self.ledger.append('claim', {}, [source['id'], source['id']])

    def test_derived_permissions_are_intersection_not_union(self):
        first = self.ledger.append('source', {'permitted_uses':['research','internal']})
        second = self.ledger.append('source', {'permitted_uses':['research','publish']})
        result = self.ledger.append('transform', {'permitted_uses':['research','publish']}, [first['id'],second['id']])
        self.assertEqual(result['payload']['permitted_uses'], ['research'])
        descendant = self.ledger.append('model', {}, [result['id']])
        self.assertEqual(descendant['payload']['permitted_uses'], ['research'])

    def test_atomic_transaction_keeps_read_your_writes_and_rollback(self):
        with self.assertRaises(ValueError):
            with self.ledger.transaction():
                source=self.ledger.append('source', {'title':'first'})
                self.assertEqual(self.ledger.get(source['id'])['payload']['title'],'first')
                self.ledger.append('claim',{'text':'second'},['missing'])
        self.assertEqual(self.ledger.list(),[])
        with self.ledger.transaction():
            source=self.ledger.append('source',{'title':'retained'})
            self.ledger.append('claim',{'text':'linked'},[source['id']])
        self.assertEqual(self.ledger.verify_chain(),{'valid':True,'records':2})

    def test_nested_transaction_rolls_back_only_inner_scope(self):
        with self.ledger.transaction():
            source=self.ledger.append('source',{'title':'retained'})
            try:
                with self.ledger.transaction():
                    self.ledger.append('claim',{'text':'discarded'},[source['id']])
                    raise ValueError('bad row')
            except ValueError:
                pass
            self.ledger.append('claim',{'text':'valid'},[source['id']])
        self.assertEqual([r['payload'].get('text') for r in self.ledger.list('claim')],['valid'])
        self.assertTrue(self.ledger.verify_chain()['valid'])
