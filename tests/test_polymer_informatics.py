"""Public molecular/constitutive research and explicit unknowns, not grade claims."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from polyforge.mcp import API,Bridge
from polyforge.polymer_informatics_demo import seed_polymer_informatics
from polyforge.server import make_server
from polyforge.service import Service

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/nvidia/bin/python'


class PolymerInformaticsContracts(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'polymer.sqlite3');self.ids=seed_polymer_informatics(self.s)

    def tearDown(self):self.temp.cleanup()

    def test_seeding_compiles_without_simulating_and_preserves_exact_candidate_scope(self):
        count=len(self.s.ledger.list())
        with patch.object(self.s.nvidia_research.worker,'call',side_effect=AssertionError('declarative seed must not run a worker')):
            again=seed_polymer_informatics(self.s)
            self.assertFalse(again['created']);self.assertEqual(len(self.s.ledger.list()),count)
            result=self.s.operate('compile_computational_program',{'program_id':again['program_id']})['result']
        self.assertEqual(result['status'],'ready',result);self.assertEqual(result['node_count'],18)
        self.assertEqual(len(self.ids['candidate_definition_ids']),3)
        self.assertTrue(self.s.ledger.verify_chain()['valid']);self.assertEqual(self.s.state()['physical_observations'],0)

    def test_censor_bounds_unknown_labels_original_bytes_and_learner_mask_are_preserved(self):
        row={'row_id':'censored','group_id':'reported-lot','role':'train','temperature_K':440.,'shear_rate_s1':100.,
             'viscosity_Pa_s':None,'qualifier':'<','reported_bound_Pa_s':10.}
        source=json.dumps({'schema':'polyforge.rheology_dataset/0.1','rows':[row]},indent=2).encode()
        original=self.s.artifacts.put(source,'reported-rheology.json','application/json',[self.ids['source_id']],{'nature':'reported','permitted_uses':['research']})
        record=self.s.operate('build_rheology_dataset',{'name':'Retained censored value','source_ids':[self.ids['source_id']],
            'artifact_id':original['id'],'label_origin':'reported'})['record']
        self.assertEqual(record['payload']['censored_row_count'],1);self.assertEqual(record['payload']['missing_point_label_count'],1)
        self.assertEqual(json.loads(self.s.artifacts.read(record['payload']['dataset_artifact_id']))['rows'],[row])
        self.assertEqual(self.s.artifacts.read(original['id']),source)
        calls=[]
        def capture(op,inputs,**kwargs):calls.append(inputs);raise ValueError('Stopped at the isolated learner boundary')
        with patch.object(self.s.nvidia_research.worker,'call',side_effect=capture),self.assertRaisesRegex(ValueError,'learner boundary'):
            self.s.operate('fit_rheology_surrogate',{'dataset_id':record['id']})
        point=calls[0]['dataset']['rows'][0];self.assertIsNone(point['viscosity_Pa_s']);self.assertNotIn('reported_bound_Pa_s',point)
        self.assertTrue(self.s.ledger.list('nvidia_execution_failure'))

    def test_source_permissions_precede_bytes_and_unsupported_purpose_precedes_workers(self):
        original=self.s.artifacts.put(b'{}','display-only.json','application/json',[self.ids['source_id']],{'nature':'reported','permitted_uses':['display']})
        with patch.object(self.s.artifacts,'read',side_effect=AssertionError('restricted bytes must not be read')):
            with self.assertRaisesRegex(ValueError,'permit'):
                self.s.operate('build_rheology_dataset',{'name':'Restricted','source_ids':[self.ids['source_id']],
                    'artifact_id':original['id'],'label_origin':'reported'})
        with patch.object(self.s.nvidia_research.worker,'call',side_effect=AssertionError('worker must not run')):
            with self.assertRaisesRegex(ValueError,'research purpose'):
                self.s.operate('run_polymer_md_reference',{'source_ids':[self.ids['source_id']],'purpose':'commercial','parameters':{}})

    def test_incomplete_aliasing_and_zero_or_censored_point_labels_are_rejected(self):
        base={'row_id':'a','group_id':'a','role':'train','temperature_K':440.,'shear_rate_s1':100.,'viscosity_Pa_s':10.}
        for change in ({'temperature_K':0},{'shear_rate_s1':0},{'viscosity_Pa_s':0},
                       {'qualifier':'<','reported_bound_Pa_s':10.},{'reported_bound_Pa_s':10.}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.s.polymer_informatics.rows([dict(base,**change)])
        with self.assertRaisesRegex(ValueError,'crosses'):
            self.s.polymer_informatics.rows([base,dict(base,row_id='test',group_id='test',role='test')])
        missing=deepcopy(base);del missing['temperature_K']
        with self.assertRaises(ValueError):self.s.polymer_informatics.rows([missing])

    def test_candidate_cards_are_exact_hypotheses_missing_bindings_and_domains_stay_unknown(self):
        program=self.s.ledger.get(self.ids['program_id'])['payload'];request=deepcopy(next(s for s in program['stages'] if s['id']=='compound_screen')['input'])
        result=self.s.operate('screen_rheology_candidates',request)['result']
        self.assertEqual(result['passing_count'],1);self.assertEqual(result['unresolved_count'],1)
        self.assertEqual({r['status'] for r in result['candidates']},{'passes_declared_model_window','outside_declared_model_window','unresolved_rheology_assignment'})
        self.assertFalse(result['manufacturability_established']);self.assertFalse(result['production_authorized'])
        request['operating_points'][0]['temperature_K']=600.
        outside=self.s.operate('screen_rheology_candidates',request)['result']
        self.assertEqual(outside['passing_count'],0)
        self.assertTrue(all(r['viscosity_Pa_s'] is None for c in outside['candidates'] for r in c['point_results']))
        request['assignments'][0]['definition_id']=self.ids['material_id']
        with self.assertRaisesRegex(ValueError,'exact frozen proposal'):self.s.operate('screen_rheology_candidates',request)

    def test_extreme_constitutive_parameters_fail_as_scientific_input_errors(self):
        card=deepcopy(self.s.ledger.get(self.ids['physics_model_ids'][0])['payload'])
        card['parameters']['A1']['value']=1e300;card=self.s.record('physics_model',card)
        with self.assertRaisesRegex(ValueError,'overflowed'):
            self.s.operate('build_rheology_dataset',{'name':'Overflow reference','source_ids':[self.ids['source_id']],
                'model_id':card['id'],'curves':[{'group_id':'underflow','role':'train','temperature_K':350.,'shear_rates_s1':[10.]}]})
        self.assertEqual(self.s.ledger.list('rheology_dataset'),[])

    def test_candidate_numerical_failure_retains_other_points_and_unresolved_candidates(self):
        card=deepcopy(self.s.ledger.get(self.ids['physics_model_ids'][0])['payload'])
        card['parameters']['A1']['value']=1000.;card=self.s.record('physics_model',card)
        program=self.s.ledger.get(self.ids['program_id'])['payload'];request=deepcopy(next(s for s in program['stages'] if s['id']=='compound_screen')['input'])
        request['assignments'][1]['model_id']=card['id'];request['operating_points']=[{'temperature_K':440.,'shear_rate_s1':100.},{'temperature_K':350.,'shear_rate_s1':100.}]
        result=self.s.operate('screen_rheology_candidates',request)['result'];failed=result['candidates'][1]
        self.assertEqual(result['numerical_failure_count'],1);self.assertEqual(result['unresolved_count'],1)
        self.assertEqual(failed['status'],'numerical_evaluation_failed');self.assertEqual(len(failed['point_results']),2)
        self.assertGreater(failed['point_results'][0]['viscosity_Pa_s'],0.)
        self.assertIsNone(failed['point_results'][1]['viscosity_Pa_s']);self.assertIn('overflowed',failed['point_results'][1]['error'])
        self.assertEqual(len(result['candidates'][0]['point_results']),2)
        self.assertFalse(failed['passes_declared_viscosity_window'])


@unittest.skipUnless(WORKER.is_file(),'Optional NVIDIA/polymer worker required; scripts/setup-nvidia.sh')
class PolymerPublicIntegration(unittest.TestCase):
    def test_eighteen_nodes_run_actual_libraries_and_export_every_context_via_http_mcp(self):
        with tempfile.TemporaryDirectory() as temp:
            server=make_server(Path(temp)/'public.sqlite3',port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                api=API(f'http://127.0.0.1:{server.server_port}');bridge=Bridge(api.endpoint);s=server.service
                capabilities=api.call('/api/capabilities');self.assertIn('fit_rheology_surrogate',capabilities['operations'])
                self.assertIn('materials.inspect_materialx_asset',{t['name'] for t in bridge.tools()})
                self.assertIn('collections',api.call('/api/polymer-informatics'));self.assertIn('collections',api.call('/api/material-assets'))
                ids=api.call('/api/polymer-informatics/demo',{});self.assertFalse(api.call('/api/polymer-informatics/demo',{})['created'])
                compiled=bridge.invoke('materials.compile_computational_program',{'program_id':ids['program_id']})
                self.assertEqual(compiled['result']['status'],'ready',compiled);self.assertEqual(compiled['result']['node_count'],18)
                run=bridge.invoke('materials.run_workflow',{'plan_id':compiled['result']['workflow_plan_id']});deadline=time.monotonic()+300
                while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
                    self.assertLess(time.monotonic(),deadline);time.sleep(.1);run=api.call('/api/workflows/'+run['id'])
                self.assertEqual(run['status'],'succeeded',run)
                output=lambda i:s.ledger.get(run['nodes'][f'p{i:03d}_task']['result_record_id'])['payload']
                md,neighbors,dataset,model,inference,channel,screen,appearance=[output(i) for i in range(1,9)]
                self.assertEqual(md['atom_count'],16);self.assertEqual(md['units']['position'],'LJ_sigma');self.assertFalse(md['equilibration_established'])
                scene=s.ledger.get(md['scene_id'])['payload'];self.assertEqual(len(scene['frames']),11)
                self.assertEqual(md['display_mapping']['basis'],'visualization_only');self.assertFalse(md['physical_scale_calibration_established'])
                self.assertTrue(neighbors['validation']['independent_minimum_image_match'])
                self.assertEqual(dataset['row_count'],54);self.assertEqual(dataset['role_counts'],{'train':27,'validation':9,'test':18})
                self.assertEqual(model['status'],'validated_reference_surrogate');self.assertLess(model['metrics']['test']['rmse_log10_Pa_s'],.1)
                self.assertEqual(model['calibration_status'],'not_established');self.assertEqual(inference['status'],'predicted')
                self.assertEqual(channel['status'],'verified_equation_reference');self.assertGreater(channel['flux']['analytic_m2_s'],0.)
                self.assertEqual(screen['passing_count'],1);self.assertEqual(screen['unresolved_count'],1)
                self.assertEqual(appearance['status'],'appearance_document_valid');self.assertFalse(appearance['engineering_properties_bound'])
                self.assertFalse(appearance['solver_parameters_changed']);self.assertEqual(appearance['materialx_version'],'1.39.5')
                exported=bridge.invoke('materials.export_material_package',{'record_id':run['latest_event_id'],'requested_use':'research'})
                with zipfile.ZipFile(BytesIO(s.artifacts.read(exported['result']['package_artifact_id']))) as archive:
                    manifest=json.loads(archive.read('manifest.json'))
                ancestors={r['id'] for r in manifest['records']};self.assertTrue({n['result_record_id'] for n in run['nodes'].values()}<=ancestors)
                self.assertTrue(set(ids['candidate_definition_ids'])<=ancestors);self.assertIn(ids['appearance_artifact_id'],ancestors)
                self.assertTrue(s.ledger.verify_chain()['valid']);self.assertEqual(s.state()['physical_observations'],0)
            finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':unittest.main()
