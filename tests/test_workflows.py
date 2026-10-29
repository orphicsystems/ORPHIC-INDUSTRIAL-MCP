import tempfile,time,unittest
from pathlib import Path
from polyforge.service import Service
from polyforge.jobs import JobManager,TERMINAL
from polyforge.workflows import Workflows

class WorkflowTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.service=Service(Path(self.temp.name)/'db.sqlite3')
  self.jobs=JobManager(self.service);self.workflows=Workflows(self.service,self.jobs)
 def tearDown(self):self.workflows.close();self.jobs.close();self.temp.cleanup()
 def wait(self,key):
  end=time.monotonic()+15
  while time.monotonic()<end:
   r=self.workflows.get(key)
   if r['status'] in TERMINAL:return r
   time.sleep(.02)
  self.fail('Workflow did not finish')
 def test_successful_dependencies_and_ancestry(self):
  plan=self.workflows.compile({'name':'Two computations','nodes':[{'id':'a','operation':'simulate_cure','input':{}},{'id':'b','operation':'simulate_cure','input':{'temperature_c':180},'depends_on':['a']}]})
  run=self.wait(self.workflows.submit(plan['id'])['id'])
  self.assertEqual(run['status'],'succeeded');self.assertEqual(len(self.service.ledger.list('simulation')),2)
  package=self.service.ledger.package(run['latest_event_id']);self.assertIn(plan['id'],{r['id'] for r in package['records']})
 def test_failed_predecessor_does_not_execute_downstream(self):
  p=self.workflows.compile({'name':'Fail','nodes':[{'id':'a','operation':'simulate_cure','input':{'temperature_c':-500}},{'id':'b','operation':'simulate_cure','input':{},'depends_on':['a']}]})
  r=self.wait(self.workflows.submit(p['id'])['id'])
  self.assertEqual(r['status'],'failed');self.assertEqual(r['nodes']['b']['status'],'blocked');self.assertEqual(len(self.service.ledger.list('job')),1)
 def test_cycle_and_unknown_operation_are_blocked(self):
  for nodes in [[{'id':'a','operation':'simulate_cure','depends_on':['b']},{'id':'b','operation':'simulate_cure','depends_on':['a']}],[{'id':'a','operation':'set_machine_pressure'}]]:
   p=self.workflows.compile({'name':'Blocked','nodes':nodes});self.assertEqual(p['payload']['status'],'blocked')
   with self.assertRaises(ValueError):self.workflows.submit(p['id'])
 def test_binding_is_explicit_and_idempotency_is_plan_scoped(self):
  p=self.workflows.compile({'name':'Binding','nodes':[{'id':'a','operation':'simulate_cure'},{'id':'b','operation':'simulate_cure','depends_on':['a'],'bindings':{'temperature_c':{'node':'a','path':['result','inputs','temperature_c']}}}]})
  r=self.workflows.submit(p['id'],request_key='same');self.assertEqual(self.workflows.submit(p['id'],request_key='same')['id'],r['id'])
  self.assertEqual(self.wait(r['id'])['status'],'succeeded')
  with self.assertRaises(ValueError):self.workflows.compile({'name':'Wrong','nodes':[{'id':'a','operation':'simulate_cure'},{'id':'b','operation':'simulate_cure','bindings':{'temperature_c':{'node':'a','path':['result']}}}]})

 def test_terminal_event_cannot_be_overwritten_by_late_cancel(self):
  p=self.workflows.compile({'name':'One','nodes':[{'id':'a','operation':'simulate_cure'}]})
  run=self.wait(self.workflows.submit(p['id'])['id'])
  self.assertEqual(run['status'],'succeeded')
  self.assertEqual(self.workflows._event(run['id'],'running',cancellation_requested=True)['status'],'succeeded')
  self.assertEqual(self.workflows.cancel(run['id'])['status'],'succeeded')

 def test_missing_runtime_binding_fails_node_and_blocks_descendants(self):
  p=self.workflows.compile({'name':'Bad retained result binding','nodes':[
   {'id':'a','operation':'simulate_cure'},
   {'id':'b','operation':'simulate_cure','depends_on':['a'],'bindings':{'temperature_c':{'node':'a','path':['result','missing_field']}}},
   {'id':'c','operation':'simulate_cure','depends_on':['b']}]})
  r=self.wait(self.workflows.submit(p['id'])['id'])
  self.assertEqual(r['status'],'failed')
  self.assertEqual(r['nodes']['a']['status'],'succeeded')
  self.assertEqual(r['nodes']['b']['status'],'failed')
  self.assertEqual(r['nodes']['c']['status'],'blocked')
  self.assertEqual(len(self.service.ledger.list('simulation')),1)
