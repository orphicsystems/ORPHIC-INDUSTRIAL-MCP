import io,json,tempfile,threading,time,unittest
from pathlib import Path
from polyforge.server import make_server
from polyforge.mcp import Bridge,serve_stdio

class MCPTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.server=make_server(Path(self.temp.name)/'db.sqlite3',port=0)
  self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
  self.endpoint=f'http://127.0.0.1:{self.server.server_port}';self.bridge=Bridge(self.endpoint)
 def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join(2);self.temp.cleanup()
 def test_protocol_initialization_and_notification(self):
  result=self.bridge.dispatch({'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-06-18'}})['result']
  self.assertEqual(result['serverInfo']['name'],'POLYFORGE');self.assertEqual(result['protocolVersion'],'2025-06-18')
  self.assertIsNone(self.bridge.dispatch({'jsonrpc':'2.0','method':'notifications/initialized'}))
 def test_tools_execute_actual_scientific_validation(self):
  names={x['name'] for x in self.bridge.tools()}
  self.assertIn('materials.validate_formulation',names);self.assertIn('materials.submit_computation',names)
  result=self.bridge.invoke('materials.validate_formulation',{'basis':'mass_as_supplied','ingredients':[{'id':'x','amount':100}]})
  self.assertEqual(result['result']['status'],'valid')
  with self.assertRaises(ValueError):self.bridge.invoke('materials.execute_shell',{'cmd':'arbitrary'})
 def test_agents_register_external_service_drafts_but_cannot_forge_derived_gate_results(self):
  names={x['name'] for x in self.bridge.tools()}
  self.assertIn('materials.register_record_revision',names)
  source=self.bridge.invoke('materials.register_record_revision',{'kind':'source','data':{
   'title':'Synthetic service contract fixture','origin':'local','nature':'synthetic',
   'content':'No provider contacted or authority asserted.','permitted_uses':['research']}})
  provider=self.bridge.invoke('materials.register_record_revision',{'kind':'external_service_provider','data':{
   'name':'Fictional provider','services':['compounding'],'accreditation_claims':[], 'source_ids':[source['id']]}})
  self.assertEqual(provider['payload']['nature'],'synthetic')
  self.assertFalse(provider['payload']['external_action_performed'])
  with self.assertRaises(ValueError):
   self.bridge.invoke('materials.register_record_revision',{'kind':'procurement_gate_assessment','data':{'ready_for_toll_review':True}})
 def test_stdio_has_only_framed_json_and_retains_tool_errors(self):
  lines=[{'jsonrpc':'2.0','id':1,'method':'initialize'}, {'jsonrpc':'2.0','method':'notifications/initialized'},
         {'jsonrpc':'2.0','id':2,'method':'tools/call','params':{'name':'materials.simulate_cure','arguments':{'temperature_c':-500}}}]
  source=io.StringIO('\n'.join(json.dumps(x) for x in lines)+'\nnotjson\n');out=io.StringIO()
  serve_stdio(self.endpoint,source,out);responses=[json.loads(x) for x in out.getvalue().splitlines()]
  self.assertEqual(len(responses),3);self.assertTrue(responses[1]['result']['isError']);self.assertEqual(responses[2]['error']['code'],-32700)
 def test_checkpoint_and_resume_reuse_exact_completed_outputs_via_stdio_contract(self):
  names={x['name'] for x in self.bridge.tools()}
  self.assertIn('materials.checkpoint_workflow',names);self.assertIn('materials.resume_workflow',names)
  plan=self.bridge.invoke('materials.compile_workflow',{'name':'MCP continuation','nodes':[{'id':'calculate','operation':'simulate_cure'}]})
  run=self.bridge.invoke('materials.run_workflow',{'plan_id':plan['id']})
  deadline=time.monotonic()+15
  while run['status'] not in ('succeeded','failed','interrupted','cancelled'):
   self.assertLess(time.monotonic(),deadline);time.sleep(.02)
   run=self.bridge.invoke('materials.read_workflow',{'run_id':run['id']})
  self.assertEqual(run['status'],'succeeded')
  checkpoint=self.bridge.invoke('materials.checkpoint_workflow',{'run_id':run['id']})
  resumed=self.bridge.invoke('materials.resume_workflow',{'checkpoint_id':checkpoint['id'],'request_key':'mcp-resume-once'})
  while resumed['status'] not in ('succeeded','failed','interrupted','cancelled'):
   self.assertLess(time.monotonic(),deadline);time.sleep(.02)
   resumed=self.bridge.invoke('materials.read_workflow',{'run_id':resumed['id']})
  self.assertEqual(resumed['status'],'succeeded')
  self.assertEqual(resumed['nodes']['calculate']['result_record_id'],run['nodes']['calculate']['result_record_id'])
  self.assertEqual(len(self.server.service.ledger.list('simulation')),1)
