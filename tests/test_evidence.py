import tempfile,unittest
from pathlib import Path
from polyforge.ledger import Ledger
from polyforge.evidence import Evidence

class EvidenceTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.ledger=Ledger(Path(self.temp.name)/'db.sqlite3');self.evidence=Evidence(self.ledger)
  self.source=self.ledger.append('source',{'title':'UV test','content':'A reported weathering result.','content_sha256':'retained','permitted_uses':['research'],'origin':'literature'})
 def tearDown(self):self.temp.cleanup()
 def test_span_quote_and_rights(self):
  claim=self.evidence.operate('register_claim',{'source_id':self.source['id'],'text':'Reported result','scope':{'grade':'unresolved'},'span':{'start':2,'end':10,'quote':'reported'}})['record']
  self.assertEqual(claim['payload']['nature'],'reported');self.assertEqual(claim['payload']['permitted_uses'],['research'])
  with self.assertRaises(ValueError):self.evidence.operate('register_claim',{'source_id':self.source['id'],'text':'x','scope':{},'span':{'start':0,'end':4,'quote':'fake'}})
 def test_literal_search_is_source_linked(self):
  result=self.evidence.operate('search_evidence',{'query':'weathering'})['result']
  self.assertEqual(result['hits'][0]['record_id'],self.source['id']);self.assertTrue(result['retrieval_is_not_claim_verification'])
  self.assertEqual(self.evidence.operate('search_evidence',{'query':'" OR *'})['result']['hits'],[])
 def test_unregistered_hardware_blocks_manual_protocol(self):
  p=self.evidence.record('procedure_revision',{'name':'Mix','operations':[{'operation':'mix','parameters':{}}],'required_capabilities':['robot_mixer']})
  result=self.evidence.operate('compile_lab_protocol',{'procedure_id':p['id']})['result']
  self.assertEqual(result['status'],'blocked');self.assertFalse(result['actuation_enabled'])
