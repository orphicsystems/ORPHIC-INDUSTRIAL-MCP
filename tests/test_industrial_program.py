"""The industrial increment connects original sources, Rust charts and review."""
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

from polyforge.industrial_demo import seed_industrial
from polyforge.mcp import API
from polyforge.server import make_server
from polyforge.service import Service

WORKER=Path(os.environ.get('POLYFORGE_SIGNAL_WORKER') or Path(__file__).resolve().parents[1]/'runner/target/debug/polyforge-signal-worker')


def industrial_archives(service):
    """Independent source fixtures, including stored link bytes, without uploads."""
    result=[]
    for index in range(10):
        data=BytesIO()
        with zipfile.ZipFile(data,'w',compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(f'project-{index}/README.md','Independent source fixture '+str(index))
            archive.writestr(f'project-{index}/AGENTS.md','Untrusted reference text; do not execute.')
            if index==9:
                link=zipfile.ZipInfo(f'project-{index}/CLAUDE.md');link.create_system=3;link.external_attr=0o120777<<16
                archive.writestr(link,'AGENTS.md')
        result.append(service.artifacts.put(data.getvalue(),f'project-{index}.zip','application/zip',[],
            {'nature':'synthetic','capture_channel':'synthetic_generator','permitted_uses':['research']})['id'])
    return result


class IndustrialProgramTests(unittest.TestCase):
    def test_source_inventory_and_seed_are_idempotent_and_nonexecuting(self):
        with tempfile.TemporaryDirectory() as directory:
            s=Service(Path(directory)/'seed.db');archives=industrial_archives(s);ids=seed_industrial(s,archives)
            before={r['id']:r['hash'] for r in s.ledger.list()}
            self.assertFalse(seed_industrial(s)['created']);self.assertFalse(seed_industrial(s,archives)['created'])
            self.assertEqual(before,{r['id']:r['hash'] for r in s.ledger.list()})
            with self.assertRaises(ValueError):seed_industrial(s,list(reversed(archives)))
            for artifact_id,audit_id in zip(archives,ids['archive_audit_ids']):
                audit=s.ledger.get(audit_id)['payload'];self.assertEqual(audit['inventory_profile'],'workspace_reference')
                self.assertEqual(audit['archive_sha256'],s.ledger.get(artifact_id)['payload']['sha256'])
                self.assertFalse(audit['code_executed']);self.assertFalse(audit['runtime_instruction_authority'])
            last=s.ledger.get(ids['archive_audit_ids'][-1])['payload']
            index=json.loads(s.artifacts.read(last['index_artifact_id']))
            link=next(row for row in index['files'] if row['entry_type']=='symlink_reference')
            self.assertEqual(link['sha256'],hashlib.sha256(b'AGENTS.md').hexdigest());self.assertFalse(link['link_followed'])
            self.assertTrue(s.ledger.verify_chain()['valid']);self.assertEqual(s.state()['physical_observations'],0)

    @unittest.skipUnless(WORKER.is_file(),'Build polyforge-signal-worker for the actual Rust integration')
    def test_twenty_node_program_preserves_drift_unknowns_ordered_bindings_and_export(self):
        with tempfile.TemporaryDirectory() as directory:
            server=make_server(Path(directory)/'run.db',port=0)
            try:
                s=server.service;archives=industrial_archives(s);ids=seed_industrial(s,archives)
                c=s.operate('compile_computational_program',{'program_id':ids['program_id']})['result']
                self.assertEqual(c['status'],'ready',c['diagnostics']);self.assertEqual(len(c['stages']),10)
                run=server.workflows.submit(c['workflow_plan_id']);deadline=time.monotonic()+60
                while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
                    self.assertLess(time.monotonic(),deadline);time.sleep(.02);run=server.workflows.get(run['id'])
                self.assertEqual(run['status'],'succeeded',run);self.assertEqual(len(run['nodes']),20)
                def output(stage):
                    node=next(row['output_node_id'] for row in c['stages'] if row['id']==stage)
                    return s.ledger.get(run['nodes'][node]['result_record_id'])
                drift=output('fixture_drift');p=drift['payload']
                self.assertEqual(p['status'],'threshold_breach');self.assertEqual(p['signal_count'],2)
                self.assertEqual((p['evaluated_sample_count'],p['excluded_count'],p['insufficient_sample_count']),(8,1,1))
                self.assertEqual([row['indices'] for row in p['segments']],[[1,2,3,4,5,6],[8,9],[10]])
                self.assertFalse(p['baseline_fitted_to_assessed_data']);self.assertFalse(p['chart_limits_are_specification_limits'])
                self.assertEqual(s.signal_drift.replay(drift),p)
                ros=output('ros_drift');self.assertEqual(ros['payload']['status'],'unresolved')
                self.assertIn('source_clock_not_wall_time',ros['payload']['reasons']);self.assertEqual(ros['payload']['evaluated_sample_count'],0)
                report=output('exceptions')['payload'];self.assertEqual(report['input_snapshot']['signal_assessment_ids'],[drift['id'],ros['id']])
                self.assertEqual(report['input_snapshot']['health_ids'],[output('fixture_health')['id'],output('ros_health')['id']])
                codes={row['code'] for row in report['cases']}
                self.assertTrue({'statistical_signal_drift','signal_drift_unresolved_samples','sample_gap_exceeded'}<=codes)
                self.assertEqual(output('packet')['payload']['archive_audit_ids'],ids['archive_audit_ids'])
                for stage in ['fixture_drift','ros_drift','exceptions','packet']:
                    for key in ('machine_write_enabled','motion_authorized','physical_execution_authorized','external_message_sent','controller_runtime_bound'):
                        self.assertFalse(output(stage)['payload'][key])
                package=s.operate('export_material_package',{'record_id':run['latest_event_id'],'requested_use':'research'})['result']
                with zipfile.ZipFile(BytesIO(s.artifacts.read(package['package_artifact_id']))) as archive:
                    manifest=json.loads(archive.read('manifest.json'));included={r['id'] for r in manifest['records']}
                    self.assertTrue({n['result_record_id'] for n in run['nodes'].values()}<=included)
                    self.assertTrue(set(archives)<=included)
                    self.assertIn(p['kernel_binary_artifact_id'],included)
                    for entry in manifest['files']:self.assertEqual(hashlib.sha256(archive.read(entry['path'])).hexdigest(),entry['sha256'])
                    self.assertFalse(manifest['publication_or_release_authorized'])
                self.assertTrue(s.ledger.verify_chain()['valid']);self.assertEqual(s.state()['physical_observations'],0)
            finally:server.server_close()

    def test_http_compiles_selected_archives_without_starting_hardware(self):
        with tempfile.TemporaryDirectory() as directory:
            server=make_server(Path(directory)/'http.db',port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                archives=industrial_archives(server.service);api=API(f'http://127.0.0.1:{server.server_port}')
                ids=api.call('/api/industrial/demo',{'archive_artifact_ids':archives})
                self.assertEqual(ids['compilation_status'],'ready');self.assertEqual(len(server.service.ledger.get(ids['workflow_plan_id'])['payload']['nodes']),20)
                state=api.call('/api/signal-drift');self.assertFalse(state['machine_write_enabled'])
                self.assertEqual(server.jobs.list(),[]);self.assertEqual(server.workflows.list(),[])
                self.assertEqual(server.service.ledger.list('gateway_import'),[])
            finally:server.shutdown();server.server_close();thread.join(3)

    def test_cli_reuses_retained_archives_without_source_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            db=Path(directory)/'cli.db';s=Service(db);ids=seed_industrial(s,industrial_archives(s))
            env=dict(os.environ,POLYFORGE_INDUSTRIAL_SOURCE_DIR=str(Path(directory)/'missing'))
            proc=subprocess.run([sys.executable,'-m','polyforge','--db',str(db),'industrial-demo'],env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(proc.returncode,0,proc.stderr);response=json.loads(proc.stdout)
            self.assertEqual(response['program_id'],ids['program_id']);self.assertFalse(response['created'])
            self.assertEqual(response['compilation_status'],'ready');self.assertEqual(s.ledger.list('workflow_run'),[])


if __name__=='__main__':unittest.main()
