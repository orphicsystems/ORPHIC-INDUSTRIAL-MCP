"""Material discovery through real HTTP, queue, MCP and CLI boundaries."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request,urlopen

from polyforge.discovery_demo import seed_discovery
from polyforge.mcp import Bridge
from polyforge.server import make_server


class DiscoveryHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'research.sqlite3'
        self.server=make_server(self.path,port=0);self.ids=seed_discovery(self.server.service)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()

    def call(self,path,data=None):
        request=Request(self.base+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
        with urlopen(request,timeout=30) as response:return json.load(response)

    def wait(self,kind,identity):
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            result=self.call('/api/'+kind+'/'+identity)
            if result['status'] in {'succeeded','failed','cancelled','interrupted'}:return result
            time.sleep(.02)
        self.fail('Retained discovery attempt did not finish')

    def program(self):
        job=self.call('/api/jobs',{'operation':'compile_material_research','input':{'spec_id':self.ids['spec_id']}})
        job=self.wait('jobs',job['id']);self.assertEqual(job['status'],'succeeded',job)
        compilation=self.call('/api/records/'+job['result_record_id'])
        self.assertEqual(compilation['kind'],'discovery_compilation')
        run=self.call('/api/workflows',{'plan_id':compilation['payload']['workflow_plan_id']})
        run=self.wait('workflows',run['id']);self.assertEqual(run['status'],'succeeded',run)
        return self.call('/api/records/'+run['nodes']['acquisition']['result_record_id'])

    def test_real_http_compiler_queue_workflow_projection_and_genealogy(self):
        decision=self.program()
        self.assertEqual(len(decision['payload']['selected']),2)
        self.assertEqual(decision['payload']['planned_cost'],150)
        state=self.call('/api/discovery')
        self.assertEqual(len(state['collections']['material_model']),1)
        self.assertEqual(len(state['collections']['material_dataset']),1)
        self.assertFalse(state['physical_execution_authorized'])
        self.assertEqual(self.call('/api/state')['physical_observations'],0)
        ancestry=self.call('/api/export/'+decision['id'])
        self.assertIn(self.ids['spec_id'],{r['id'] for r in ancestry['records']})
        self.assertEqual(len([r for r in ancestry['records'] if r['kind']=='observation']),24)

    def test_mcp_discovers_and_executes_the_compiler_and_retained_transformer(self):
        bridge=Bridge(self.base);names={tool['name'] for tool in bridge.tools()}
        for operation in ('compile_material_research','transform_materials','fit_material_model','rank_material_candidates','advance_material_research'):
            self.assertIn('materials.'+operation,names)
        compilation=bridge.invoke('materials.compile_material_research',{'spec_id':self.ids['spec_id']})
        self.assertEqual(compilation['result']['status'],'ready')
        result=bridge.invoke('materials.transform_materials',{'schema_id':self.ids['feature_schema_id'],'definition_ids':self.ids['candidate_definition_ids']})
        self.assertEqual(result['result']['status'],'ready')
        self.assertEqual(result['record']['kind'],'material_feature_table')

    def test_result_records_cannot_be_forged_through_record_registration(self):
        for kind in ('material_model','material_dataset','discovery_ir','discovery_compilation','discovery_decision','material_feature_table'):
            with self.subTest(kind=kind),self.assertRaises(HTTPError) as error:
                self.call('/api/records',{'kind':kind,'data':{'name':'Forged result','nature':'physical'}})
            self.assertEqual(error.exception.code,422)

    def test_cli_demo_compiles_a_real_isolated_spec_and_reuses_the_fixture(self):
        path=Path(self.temp.name)/'cli.sqlite3'
        command=[sys.executable,'-m','polyforge','--db',str(path),'discovery-demo']
        first=json.loads(subprocess.run(command,capture_output=True,text=True,check=True,timeout=30).stdout)
        second=json.loads(subprocess.run(command,capture_output=True,text=True,check=True,timeout=30).stdout)
        self.assertTrue(first['created']);self.assertFalse(second['created'])
        self.assertEqual(first['spec_id'],second['spec_id'])
        self.assertEqual(second['compilation_status'],'ready')
        self.assertTrue(second['workflow_plan_id'])
