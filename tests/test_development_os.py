"""One shared runtime connects development gates, external evidence and the cell."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import zipfile

from polyforge.development_os_demo import seed_development_os
from polyforge.edge_buffer import EdgeOutbox
from polyforge.server import make_server
from polyforge.mcp import API


class DevelopmentOSTests(unittest.TestCase):
    def test_connected_program_holds_procurement_protects_paid_work_and_replays_once(self):
        with tempfile.TemporaryDirectory() as directory:
            server=make_server(Path(directory)/'development.sqlite3',port=0)
            try:
                s=server.service;ids=seed_development_os(s)
                before={r['id']:r['hash'] for r in s.ledger.list()}
                self.assertFalse(seed_development_os(s)['created'])
                self.assertEqual(before,{r['id']:r['hash'] for r in s.ledger.list()})
                compiled=s.operate('compile_computational_program',{'program_id':ids['program_id']})['result']
                self.assertEqual(compiled['status'],'ready',compiled['diagnostics'])
                self.assertEqual(len(compiled['stages']),12)
                run=server.workflows.submit(compiled['workflow_plan_id']);deadline=time.monotonic()+30
                while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
                    self.assertLess(time.monotonic(),deadline,'Development OS run did not settle')
                    time.sleep(.02);run=server.workflows.get(run['id'])
                self.assertEqual(run['status'],'succeeded',run)
                self.assertEqual(len(run['nodes']),24)
                def output(stage):
                    node=next(v['output_node_id'] for v in compiled['stages'] if v['id']==stage)
                    return s.ledger.get(run['nodes'][node]['result_record_id'])
                gate=output('procurement_gate')['payload']
                self.assertEqual(gate['status'],'hold_for_evidence')
                self.assertIn('no_synthetic_ancestry',gate['blocked_reasons'])
                self.assertIn('minimal_external_verification',gate['blocked_reasons'])
                self.assertFalse(gate['procurement_authorized'])
                self.assertEqual(output('gate_review')['payload']['status'],'held')
                validation=output('confirmation')['payload']
                for metric in validation['properties'].values():
                    self.assertEqual(metric['known_group_count'],3)
                    self.assertLess(metric['coverage_wilson_95_lower'],.8)
                lab=output('lab_assessment')['payload']
                self.assertEqual(lab['batch_id'],ids['batch_id'])
                self.assertEqual(len(lab['eligible_research_labels']),2)
                self.assertTrue(any('censored_or_missing_point_value' in m['reasons'] for m in lab['measurements']))
                self.assertFalse(lab['physical_observation_created'])
                packet=output('supplier_packet')['payload']
                self.assertEqual(packet['selected_artifact_ids'],[ids['selected_artifact_id']])
                with zipfile.ZipFile(BytesIO(s.artifacts.read(packet['packet_artifact_id']))) as archive:
                    manifest=json.loads(archive.read('manifest.json'))
                    self.assertEqual(len(manifest['attachments']),1)
                    self.assertNotIn(b'Private synthetic formulation',b''.join(archive.read(n) for n in archive.namelist()))
                self.assertFalse(packet['message_sent'])
                capacity=output('capacity')['payload']
                self.assertEqual((capacity['scheduled_count'],capacity['unplanned_count']),(1,1))
                self.assertEqual(capacity['scheduled'][0]['task_id'],ids['task_ids'][0])
                self.assertEqual(capacity['unplanned'][0]['task_id'],ids['task_ids'][1])
                first=output('edge_replay');again=output('edge_retry')
                self.assertEqual(first['id'],again['id'])
                self.assertEqual(len(s.ledger.list('edge_packet_ack')),1)
                self.assertEqual(output('edge_retain')['payload']['unknown_signal_count'],1)
                self.assertFalse(first['payload']['capture_is_current'])
                cycle=s.ledger.get(first['payload']['cycle_ids'][0])
                self.assertEqual(cycle['payload']['actuals'],{'pack_pressure':{'value':45.,'unit':'MPa'}})
                session=next(r for r in s.gateway.state()['sessions'] if r['session_id']==ids['session_id'])
                self.assertEqual(session['status'],'stale')
                self.assertEqual(session['last_sample_at'],first['payload']['source_captured_at'])
                queue=EdgeOutbox(ids['edge_outbox_path']);self.assertEqual(len(queue.pending()),1)
                acknowledged=queue.forward_one(lambda message:s.operate('replay_edge_packet',{'packet_id':first['payload']['packet_id']}))
                self.assertEqual(acknowledged['status'],'acknowledged')
                self.assertEqual(EdgeOutbox(ids['edge_outbox_path']).pending(),[])
                self.assertEqual(s.state()['physical_observations'],0)
                self.assertTrue(s.ledger.verify_chain()['valid'])
                after={r['id']:r['hash'] for r in s.ledger.list()}
                self.assertTrue(all(after[key]==value for key,value in before.items()))
            finally:server.server_close()

    def test_new_domains_share_the_same_registry_and_do_not_create_a_second_scheduler(self):
        with tempfile.TemporaryDirectory() as directory:
            server=make_server(Path(directory)/'empty.sqlite3',port=0)
            try:
                s=server.service
                domains={v['id']:v for v in s.programs.state()['domains']}
                for key in ('development_gate','external_services','cell_planning','edge_buffer'):
                    self.assertIn(key,domains)
                    self.assertEqual(domains[key]['intelligence_layer'],'materials_and_process_development')
                self.assertIn('model_confirmation_plan',s.record_kinds())
                self.assertIn('external_service_request',s.record_kinds())
                self.assertIn('edge_packet',s.record_kinds())
                self.assertEqual(server.jobs.list(),[])
                self.assertEqual(server.workflows.list(),[])
                self.assertTrue(s.ledger.verify_chain()['valid'])
            finally:server.server_close()

    def test_http_demo_compiles_without_starting_jobs_or_claiming_physical_results(self):
        with tempfile.TemporaryDirectory() as directory:
            server=make_server(Path(directory)/'http.sqlite3',port=0)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                api=API(f'http://127.0.0.1:{server.server_port}')
                result=api.call('/api/development-os/demo',{})
                self.assertEqual(result['compilation_status'],'ready',result['diagnostics'])
                plan=server.service.ledger.get(result['workflow_plan_id'])
                self.assertEqual(len(plan['payload']['nodes']),24)
                again=api.call('/api/development-os/demo',{})
                self.assertEqual(again['program_id'],result['program_id'])
                self.assertFalse(again['created'])
                self.assertEqual(server.jobs.list(),[])
                self.assertEqual(server.workflows.list(),[])
                self.assertEqual(server.service.state()['physical_observations'],0)
            finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':unittest.main()
