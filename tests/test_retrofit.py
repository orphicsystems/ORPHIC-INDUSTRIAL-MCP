"""Recorded retrofit programs share source evidence and the existing OS runtime."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

from polyforge.mcp import API
from polyforge.retrofit_demo import seed_retrofit
from polyforge.server import make_server
from polyforge.service import Service


def archive_fixtures(service):
    """Three bounded source archives, independent of host uploads or caches."""
    result=[]
    for index,name in enumerate(['composite-guide','mould-reference','benchmark-reference']):
        buffer=BytesIO()
        with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(name+'/CLAUDE.md','Reference text only; no authority to execute or control machinery. '+str(index))
            archive.writestr(name+'/data/example.csv','identity,value,conditions\ncontrol-'+str(index)+',,unknown\n')
        result.append(service.artifacts.put(buffer.getvalue(),name+'.zip','application/zip',[],
            {'nature':'synthetic','capture_channel':'synthetic_generator','permitted_uses':['research']})['id'])
    return result


class RetrofitProgramTests(unittest.TestCase):
    def test_source_seed_is_idempotent_and_preserves_all_prior_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            s=Service(Path(directory)/'seed.sqlite3');archives=archive_fixtures(s);ids=seed_retrofit(s,archive_artifact_ids=archives)
            before={r['id']:r['hash'] for r in s.ledger.list()}
            self.assertFalse(seed_retrofit(s,archive_artifact_ids=archives)['created'])
            self.assertFalse(seed_retrofit(s)['created'])
            self.assertEqual(before,{r['id']:r['hash'] for r in s.ledger.list()})
            self.assertEqual(ids['archive_artifact_ids'],archives);self.assertEqual(len(ids['archive_audit_ids']),3)
            for archive_id,audit_id in zip(archives,ids['archive_audit_ids']):
                original=s.ledger.get(archive_id);audit=s.ledger.get(audit_id)
                self.assertEqual(audit['payload']['archive_sha256'],original['payload']['sha256'])
                self.assertIn(archive_id,audit['parents']);self.assertFalse(audit['payload']['runtime_instruction_authority'])
                self.assertFalse(audit['payload']['code_executed']);self.assertFalse(audit['payload']['imported_training_labels'])
            plan=s.ledger.get(ids['plan_id']);self.assertIn(ids['primary_machine_id'],plan['parents'])
            self.assertIn(ids['auxiliary_machine_id'],plan['parents']);self.assertNotEqual(ids['primary_machine_id'],ids['auxiliary_machine_id'])
            self.assertEqual(plan['payload']['primary_controller_policy'],'preserve_oem_controller')
            self.assertTrue(s.ledger.verify_chain()['valid']);self.assertEqual(s.state()['physical_observations'],0)

    def test_connected_sixteen_node_program_keeps_ordered_stream_bindings_and_complete_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            server=make_server(Path(directory)/'runtime.sqlite3',port=0)
            try:
                s=server.service;archives=archive_fixtures(s);ids=seed_retrofit(s,archive_artifact_ids=archives)
                before={r['id']:r['hash'] for r in s.ledger.list()}
                compiled=s.operate('compile_computational_program',{'program_id':ids['program_id']})['result']
                self.assertEqual(compiled['status'],'ready',compiled['diagnostics']);self.assertEqual(len(compiled['stages']),8)
                run=server.workflows.submit(compiled['workflow_plan_id']);deadline=time.monotonic()+60
                while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
                    self.assertLess(time.monotonic(),deadline,'Recorded retrofit program did not settle')
                    time.sleep(.02);run=server.workflows.get(run['id'])
                self.assertEqual(run['status'],'succeeded',run);self.assertEqual(len(run['nodes']),16)
                def output(stage):
                    node=next(row['output_node_id'] for row in compiled['stages'] if row['id']==stage)
                    return s.ledger.get(run['nodes'][node]['result_record_id'])
                plan=output('plan')['payload'];self.assertEqual(plan['status'],'hold_for_equipment_binding')
                self.assertFalse(plan['primary_controller_rewritten']);self.assertFalse(plan['runtime_installation_claimed'])
                fixture=output('fixture');ros=output('ros')
                self.assertEqual(fixture['payload']['original_artifact_id'],ids['fixture_artifact_id'])
                self.assertEqual(ros['payload']['original_artifact_id'],ids['ros_artifact_id'])
                self.assertEqual(fixture['payload']['plan_hash'],s.ledger.get(ids['plan_id'])['hash'])
                self.assertEqual(ros['payload']['clock_domain'],'ros_time')
                fixture_health=output('fixture_health');ros_health=output('ros_health')
                self.assertEqual(fixture_health['payload']['status'],'threshold_breach')
                self.assertIn('upper_limit_breach',fixture_health['payload']['reasons'])
                self.assertIn('unknown_quality',fixture_health['payload']['reasons'])
                self.assertEqual(ros_health['payload']['status'],'unresolved')
                self.assertIn('source_clock_not_wall_time',ros_health['payload']['reasons'])
                self.assertEqual(ros_health['payload']['channels']['fixture_x']['min'],5)
                self.assertEqual(ros_health['payload']['channels']['fixture_x']['max'],6)
                report=output('exceptions')['payload']
                self.assertEqual(report['input_snapshot']['health_ids'],[fixture_health['id'],ros_health['id']])
                cases=report['cases'];self.assertGreater(report['unassigned_count'],0)
                self.assertTrue(any(c['category']=='limit_breach' and c['assigned_role']=='cell_operator' for c in cases))
                self.assertTrue(any(c['category']=='source_clock' and c['assignment_status']=='unassigned_role' for c in cases))
                self.assertTrue(all(not c['notification_sent'] and not c['machine_action_authorized'] for c in cases))
                packet=output('packet');self.assertEqual(packet['payload']['archive_audit_ids'],ids['archive_audit_ids'])
                summary=json.loads(s.artifacts.read(packet['payload']['artifact_id']))
                self.assertEqual([a['record_id'] for a in summary['source_archives']],ids['archive_audit_ids'])
                self.assertEqual(summary['disclosure'],'internal_research_only');self.assertEqual(summary['cases'],cases)
                for stage in ['plan','fixture','fixture_health','ros','ros_health','exceptions','packet']:
                    payload=output(stage)['payload']
                    for key in ('machine_write_enabled','motion_authorized','physical_execution_authorized','external_message_sent','controller_runtime_bound'):
                        self.assertFalse(payload[key],(stage,key))
                exported=s.operate('export_material_package',{'record_id':run['latest_event_id'],'requested_use':'research'})['result']
                with zipfile.ZipFile(BytesIO(s.artifacts.read(exported['package_artifact_id']))) as archive:
                    manifest=json.loads(archive.read('manifest.json'));included={r['id'] for r in manifest['records']}
                    self.assertTrue({n['result_record_id'] for n in run['nodes'].values()}<=included)
                    self.assertTrue(set(archives)<=included)
                    for entry in manifest['files']:
                        raw=archive.read(entry['path']);self.assertEqual(hashlib.sha256(raw).hexdigest(),entry['sha256'])
                    self.assertFalse(manifest['publication_or_release_authorized'])
                self.assertTrue(all(s.ledger.get(key)['hash']==value for key,value in before.items()))
                self.assertTrue(s.ledger.verify_chain()['valid']);self.assertEqual(s.state()['physical_observations'],0)
            finally:server.server_close()

    def test_http_source_parameters_compile_without_starting_any_acquisition(self):
        with tempfile.TemporaryDirectory() as directory:
            server=make_server(Path(directory)/'http.sqlite3',port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                s=server.service;archives=archive_fixtures(s);api=API(f'http://127.0.0.1:{server.server_port}')
                result=api.call('/api/retrofit/demo',{'archive_artifact_ids':archives})
                self.assertTrue(result['created']);self.assertEqual(result['compilation_status'],'ready',result['diagnostics'])
                self.assertEqual(len(s.ledger.get(result['workflow_plan_id'])['payload']['nodes']),16)
                again=api.call('/api/retrofit/demo',{});self.assertFalse(again['created']);self.assertEqual(again['program_id'],result['program_id'])
                for path in ['/api/retrofit','/api/engineering-sources']:
                    state=api.call(path);self.assertFalse(state['machine_write_enabled'])
                capabilities=api.call('/api/capabilities')
                self.assertEqual(capabilities['protocol_adapters']['modbus_tcp']['mode'],'read_only')
                self.assertEqual(server.jobs.list(),[]);self.assertEqual(server.workflows.list(),[])
                self.assertEqual(s.ledger.list('gateway_import'),[]);self.assertEqual(s.state()['physical_observations'],0)
            finally:server.shutdown();server.server_close();thread.join(3)

    def test_cli_reuses_retained_sources_without_archive_cache_or_worker_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'cli.sqlite3';s=Service(path);ids=seed_retrofit(s,archive_artifact_ids=archive_fixtures(s))
            proc=subprocess.run([sys.executable,'-m','polyforge','--db',str(path),'retrofit-demo'],capture_output=True,text=True,timeout=30)
            self.assertEqual(proc.returncode,0,proc.stderr);result=json.loads(proc.stdout)
            self.assertFalse(result['created']);self.assertEqual(result['program_id'],ids['program_id']);self.assertEqual(result['compilation_status'],'ready')
            self.assertEqual(s.ledger.list('workflow_run'),[]);self.assertEqual(s.ledger.list('gateway_import'),[])


if __name__=='__main__':unittest.main()
