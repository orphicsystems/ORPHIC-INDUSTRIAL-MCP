"""Computational programs through real API, queue, MCP, CLI and restart boundaries."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from urllib.request import Request,urlopen

from polyforge.mcp import Bridge
from polyforge.server import make_server


class ProgramHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'program.sqlite3'
        self.server=make_server(self.path,port=0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()

    def call(self,path,data=None):
        request=Request(self.base+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
        with urlopen(request,timeout=30) as response:return json.load(response)

    def wait(self,kind,identity):
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            result=self.call('/api/'+kind+'/'+identity)
            if result['status'] in {'succeeded','failed','interrupted','cancelled'}:return result
            time.sleep(.02)
        self.fail('Program attempt did not reach a terminal state')

    def test_real_api_compiler_runtime_projection_and_complete_run_package(self):
        ids=self.call('/api/platform/demo',{})
        again=self.call('/api/platform/demo',{});self.assertFalse(again['created']);self.assertEqual(again['program_id'],ids['program_id'])
        job=self.call('/api/jobs',{'operation':'compile_computational_program','input':{'program_id':ids['program_id']}})
        job=self.wait('jobs',job['id']);self.assertEqual(job['status'],'succeeded',job)
        compilation=self.call('/api/records/'+job['result_record_id'])
        self.assertEqual(compilation['payload']['status'],'ready',compilation)
        self.assertEqual(compilation['payload']['node_count'],14)
        run=self.call('/api/workflows',{'plan_id':compilation['payload']['workflow_plan_id']})
        run=self.wait('workflows',run['id']);self.assertEqual(run['status'],'succeeded',run)
        platform=self.call('/api/platform');program=platform['programs'][0]
        self.assertEqual(program['status'],'succeeded');self.assertTrue(all(s['status']=='succeeded' for s in program['stages']))
        self.assertEqual(len(program['output_record_ids']),6)
        self.assertEqual(platform,self.call('/api/state')['platform'])
        self.assertFalse(program['production_authorized'])
        discovery=next(s for s in program['stages'] if s['id']=='discovery')
        decision=self.call('/api/records/'+discovery['output_record_id'])['payload']
        self.assertEqual({r['features'][0] for r in decision['selected']},{.05})
        advice=next(s for s in program['stages'] if s['id']=='advice')
        recommendation=self.call('/api/records/'+advice['output_record_id'])['payload']
        self.assertEqual(recommendation['work_order_id'],ids['reference_work_order_id'])
        self.assertFalse(recommendation['machine_write_enabled'])
        package=self.call('/api/operations/export_material_package',{'record_id':run['latest_event_id'],'requested_use':'research'})
        import io,zipfile
        raw=self.server.service.artifacts.read(package['result']['package_artifact_id'])
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest=json.loads(archive.read('manifest.json'))
            self.assertTrue(manifest)
        ancestry=self.server.service.ledger.package(run['latest_event_id'])
        self.assertTrue(set(program['output_record_ids'])|{ids['program_id']}<={r['id'] for r in ancestry['records']})
        self.assertTrue(self.call('/api/state')['integrity']['valid']);self.assertEqual(self.call('/api/state')['physical_observations'],0)

    def test_mcp_and_cli_use_the_same_program_contract(self):
        ids=self.call('/api/platform/demo',{});bridge=Bridge(self.base)
        self.assertIn('materials.compile_computational_program',{t['name'] for t in bridge.tools()})
        compiled=bridge.invoke('materials.compile_computational_program',{'program_id':ids['program_id']})
        self.assertEqual(compiled['result']['status'],'ready')
        command=[sys.executable,'-m','polyforge','--db',str(Path(self.temp.name)/'cli.sqlite3'),'program-demo']
        first=json.loads(subprocess.run(command,capture_output=True,text=True,check=True,timeout=30).stdout)
        again=json.loads(subprocess.run(command,capture_output=True,text=True,check=True,timeout=30).stdout)
        self.assertTrue(first['created']);self.assertFalse(again['created'])
        self.assertEqual(first['program_id'],again['program_id']);self.assertEqual(again['compilation_status'],'ready')

    def test_interrupted_owner_recovery_does_not_leave_stages_running(self):
        ids=self.call('/api/platform/demo',{})
        compiled=self.call('/api/operations/compile_computational_program',{'program_id':ids['program_id']})['result']
        ledger=self.server.service.ledger
        root=ledger.append('workflow_run',{'plan_id':compiled['workflow_plan_id'],'machine_write_enabled':False},[compiled['workflow_plan_id']])
        first=compiled['stages'][0]['node_ids'][0]
        ledger.append('workflow_event',{'run_id':root['id'],'status':'interrupted','nodes':{first:{'status':'running'}}},[root['id']])
        program=self.call('/api/platform')['programs'][0]
        self.assertEqual(program['status'],'interrupted')
        self.assertTrue(all(s['status']=='interrupted' for s in program['stages']))
