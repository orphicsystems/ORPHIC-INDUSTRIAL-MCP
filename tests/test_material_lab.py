"""Complete audited-learning program through the public API and job owner."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from polyforge.material_lab_demo import seed_material_lab
from polyforge.mcp import API,Bridge
from polyforge.server import make_server

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless((ROOT/'.workers/materials/bin/python').is_file(),'Optional isolated materials worker required')
class MaterialLabIntegrationTests(unittest.TestCase):
    def test_frozen_learning_residual_and_thermal_analysis_share_one_retained_program(self):
        with tempfile.TemporaryDirectory() as temp:
            server=make_server(Path(temp)/'pilot.sqlite3',port=0)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                api=API(f'http://127.0.0.1:{server.server_port}');bridge=Bridge(api.endpoint)
                ids=seed_material_lab(server.service,with_thermal_verification=False)
                again=seed_material_lab(server.service,with_thermal_verification=False)
                self.assertEqual(again['program_id'],ids['program_id']);self.assertFalse(again['created'])
                names={t['name'] for t in bridge.tools()}
                for operation in ('import_benchmark_dataset','build_material_representation','benchmark_material_model',
                    'fit_material_residual_model','compile_thermal_md_protocol','analyze_diffusion_window'):
                    self.assertIn('materials.'+operation,names)
                compiled=bridge.invoke('materials.compile_computational_program',{'program_id':ids['program_id']})
                self.assertEqual(compiled['result']['status'],'ready',compiled)
                self.assertEqual(compiled['result']['node_count'],18)
                run=bridge.invoke('materials.run_workflow',{'plan_id':compiled['result']['workflow_plan_id']})
                deadline=time.monotonic()+90
                while run['status'] not in {'succeeded','failed','interrupted','cancelled'}:
                    self.assertLess(time.monotonic(),deadline)
                    time.sleep(.05);run=bridge.invoke('materials.read_workflow',{'run_id':run['id']})
                self.assertEqual(run['status'],'succeeded',run)
                self.assertTrue(all(n['status']=='succeeded' for n in run['nodes'].values()))
                s=server.service;benchmarks=s.ledger.list('benchmark_result')
                self.assertEqual(len(benchmarks),3)
                self.assertEqual(len({r['payload']['split_id'] for r in benchmarks}),1)
                self.assertEqual(len({tuple(r['payload']['training']['row_ids']) for r in benchmarks}),1)
                residual=s.ledger.list('material_residual_model')[0]['payload']
                self.assertLess(residual['metrics']['test']['mae'],.02)
                self.assertGreater(residual['baseline_metrics']['test']['mae'],1)
                self.assertEqual(residual['nature'],'synthetic')
                density=s.ledger.list('density_temperature_analysis')[0]['payload']
                self.assertAlmostEqual(density['candidate_temperature']['value'],300,places=5)
                diffusion=s.ledger.list('diffusion_window_analysis')[0]['payload']
                self.assertAlmostEqual(diffusion['diffusion_coefficient']['value']/1e-9,1,delta=.2)
                representation=s.ledger.list('material_representation')[0]
                self.assertEqual(representation['payload']['shape'],[96,2051])
                imported=bridge.invoke('materials.submit_computation',{'operation':'import_material_representation','input':{
                    'dataset_id':representation['payload']['dataset_id'],'artifact_id':representation['payload']['matrix_artifact_id'],
                    'row_ids':representation['payload']['row_ids'],'encoder':{'name':'Synthetic matrix roundtrip control','revision':'test/1',
                        'weights_sha256':'0'*64,'pretraining_exclusions_established':False,'notes':'Invented fixture metadata; no neural checkpoint supplied.'}}})
                deadline=time.monotonic()+20
                while imported['status'] not in {'succeeded','failed','interrupted','cancelled'}:
                    self.assertLess(time.monotonic(),deadline)
                    time.sleep(.05);imported=api.call('/api/jobs/'+imported['id'])
                self.assertEqual(imported['status'],'succeeded',imported)
                copied=s.ledger.get(imported['result_record_id'])
                self.assertEqual(copied['payload']['matrix_sha256'],representation['payload']['matrix_sha256'])
                self.assertEqual(copied['payload']['pretraining_exclusion_evidence'],'unknown')
                for endpoint in ('benchmark-data','material-models','thermal-research'):
                    self.assertIn('collections',api.call('/api/'+endpoint))
                state=api.call('/api/state');self.assertEqual(state['physical_observations'],0)
                self.assertTrue(state['integrity']['valid']);self.assertFalse(state['machine_write_enabled'])
                package=s.ledger.package(run['latest_event_id'])
                self.assertTrue({r['id'] for r in benchmarks}<={r['id'] for r in package['records']})
                self.assertIn(ids['raw_dataset_artifact_id'],{r['id'] for r in package['records']})
            finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':unittest.main()
