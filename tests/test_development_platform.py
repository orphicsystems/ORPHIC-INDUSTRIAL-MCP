"""Public integration of chemical proposals, trial evidence and operational scope."""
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

from polyforge.mcp import API,Bridge
from polyforge.server import make_server


class DevelopmentPlatformTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'development.sqlite3'
        self.server=make_server(self.path,port=0);self.s=self.server.service
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.api=API(f'http://127.0.0.1:{self.server.server_port}');self.bridge=Bridge(self.api.endpoint)

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3);self.temp.cleanup()

    def test_public_registry_preserves_existing_learning_and_distinguishes_supply(self):
        operations=self.api.call('/api/capabilities')['operations']
        for name in ('benchmark_material_model','fit_material_residual_model','run_thermal_verification',
            'propose_composite_formulations','compile_development_trial','assess_development_trial',
            'advance_development_trial','build_material_handoff','assess_material_substitution'):
            self.assertIn(name,operations)
        tools={t['name'] for t in self.bridge.tools()}
        self.assertIn('materials.assess_development_trial',tools)
        self.assertIn('materials.build_material_handoff',tools)
        domains={d['id']:d for d in self.api.call('/api/platform')['domains']}
        self.assertEqual(domains['composite_development']['intelligence_layer'],'materials_and_process_development')
        self.assertEqual(domains['development_trials']['intelligence_layer'],'materials_and_process_development')
        self.assertEqual(domains['material_handoff']['intelligence_layer'],'supply_operations')
        for endpoint in ('composites','development-trials','material-handoffs'):
            self.assertIn('collections',self.api.call('/api/'+endpoint))
        self.assertEqual(self.s.ledger.list(),[])

    def test_twelve_node_program_retains_proposals_feedback_and_blocked_handoff(self):
        ids=self.api.call('/api/development/demo',{})
        again=self.api.call('/api/development/demo',{})
        self.assertFalse(again['created']);self.assertEqual(ids['program_id'],again['program_id'])
        compiled=self.bridge.invoke('materials.compile_computational_program',{'program_id':ids['program_id']})
        self.assertEqual(compiled['result']['status'],'ready',compiled)
        self.assertEqual(compiled['result']['node_count'],12)
        run=self.bridge.invoke('materials.run_workflow',{'plan_id':compiled['result']['workflow_plan_id']})
        deadline=time.monotonic()+30
        while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
            self.assertLess(time.monotonic(),deadline)
            time.sleep(.02);run=self.api.call('/api/workflows/'+run['id'])
        self.assertEqual(run['status'],'succeeded',run)
        output=lambda index:self.s.ledger.get(run['nodes'][f'p{index:03}_task']['result_record_id'])
        proposals=output(0)['payload'];self.assertEqual(proposals['closed_candidate_count'],6)
        self.assertEqual(len(proposals['selected']),2)
        self.assertEqual(proposals['selection_kind'],'existing_scoped_GP_acquisition')
        for row in proposals['candidates']:
            self.assertAlmostEqual(sum(row['mass_fractions'].values()),1)
            self.assertIsNone(row['reference_volume_fractions'])
            self.assertNotEqual(row['definition_id'],ids['trial_definition_id'])
        protocol=output(1)['payload'];self.assertFalse(protocol['execution_ready'])
        clean=output(2)['payload'];review=output(3)['payload'];feedback=output(4)['payload'];handoff=output(5)['payload']
        self.assertEqual(clean['status'],'ready_for_research_update')
        self.assertEqual(len(clean['learning_handoff']['eligible_labels']),2)
        self.assertEqual(len(clean['learning_handoff']['discovery_row_candidates']),1)
        self.assertEqual(review['status'],'requires_review')
        self.assertEqual(review['process']['status'],'outside_declared_window')
        censored=[r for criterion in review['criteria'] for r in criterion['responses'] if r['qualifier']=='<']
        self.assertEqual(len(censored),1);self.assertIsNone(censored[0]['value'])
        self.assertEqual(censored[0]['reported_bound']['value'],.02)
        self.assertFalse(review['learning_handoff']['discovery_row_candidates'])
        self.assertFalse(feedback['automatic_retraining']);self.assertEqual(feedback['decision'],'repeat')
        self.assertEqual(handoff['status'],'development_only');self.assertFalse(handoff['ready_for_operational_review'])
        self.assertFalse(handoff['substitution_authorized']);self.assertFalse(handoff['production_authorized'])
        self.assertEqual(len(self.s.ledger.list('material_model')),1)
        exported=self.bridge.invoke('materials.export_material_package',{'record_id':run['latest_event_id'],'requested_use':'research'})
        with zipfile.ZipFile(BytesIO(self.s.artifacts.read(exported['result']['package_artifact_id']))) as z:
            manifest=json.loads(z.read('manifest.json'))
        ids_in_export={r['id'] for r in manifest['records']}
        self.assertTrue({n['result_record_id'] for n in run['nodes'].values()}<=ids_in_export)
        self.assertTrue(set(ids['inspection_ids'])<=ids_in_export)
        self.assertTrue(self.s.ledger.verify_chain()['valid']);self.assertEqual(self.s.state()['physical_observations'],0)

    def test_cli_retains_and_compiles_the_development_program(self):
        path=Path(self.temp.name)/'cli.sqlite3'
        result=subprocess.run([sys.executable,'-m','polyforge','--db',str(path),'development-demo'],
            capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        ids=json.loads(result.stdout);self.assertEqual(ids['compilation_status'],'ready',ids)
        self.assertTrue(ids['trial_plan_id'].startswith('development_trial_plan:'))


if __name__=='__main__':unittest.main()
