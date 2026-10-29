"""Actual isolated chemistry/learner boundaries and safe numeric artifacts."""
from copy import deepcopy
import base64
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np

from polyforge.ml_worker import MaterialsWorker,MaterialsWorkerError,encode_matrix,decode_matrix

ROOT=Path(__file__).resolve().parents[1]
WORKER=Path(os.environ.get('POLYFORGE_MATERIALS_PYTHON') or ROOT/'.workers/materials/bin/python')


def encoded(values):return base64.b64encode(encode_matrix(np.asarray(values,dtype=float))).decode()


class NumericArtifactTests(unittest.TestCase):
    def test_numeric_array_roundtrip_preserves_missing_features_without_objects(self):
        expected=np.asarray([[1,np.nan],[3,4]],dtype=np.float32)
        actual=decode_matrix(encode_matrix(expected))
        np.testing.assert_equal(actual,expected)
        self.assertEqual(str(actual.dtype),'float32')

    def test_object_and_bad_dimensions_are_rejected_before_loading(self):
        handle=io.BytesIO();np.save(handle,np.asarray([[{'metadata':'not executable'}]],dtype=object),allow_pickle=True)
        with self.assertRaises(ValueError):decode_matrix(handle.getvalue())
        for array in (np.ones((2,2,2)),np.ones((0,2)),np.ones((1,4097)),np.asarray([[np.inf]])):
            with self.assertRaises(ValueError):encode_matrix(array)

    def test_oversized_header_and_trailing_body_are_rejected(self):
        handle=io.BytesIO();np.lib.format.write_array_header_1_0(handle,{'descr':'<f4','fortran_order':False,'shape':(10**9,10**9)})
        with self.assertRaises(ValueError):decode_matrix(handle.getvalue())
        with self.assertRaises(ValueError):decode_matrix(encode_matrix([[1.]])+b'ignored payload')


@unittest.skipUnless(WORKER.is_file(),'Optional materials worker is not installed')
class ActualMaterialsWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.worker=MaterialsWorker(WORKER)

    def training(self,x=None,y=None,roles=None,groups=None,model=None,**options):
        if x is None:x=np.arange(10,dtype=float).reshape(-1,1)
        keys=[f'r{i}' for i in range(len(x))]
        return dict({'matrix_content':encoded(x),'row_ids':keys,'labels':list(3*np.asarray(x)[:,0]+2) if y is None else y,
             'roles':roles or {'train':keys[:4],'validation':keys[4:5],'calibration':keys[5:9],'test':keys[9:]},
             'groups':groups or {key:'g'+key for key in keys},'model':model or {'kind':'ridge','alpha':0,'seed':42}},**options)

    def test_installed_package_runs_from_outside_checkout_and_reports_pins(self):
        with tempfile.TemporaryDirectory() as temp:
            run=subprocess.run([str(WORKER),'-m','polyforge_materials_worker'],input=json.dumps({'operation':'probe','input':{}}),capture_output=True,text=True,cwd=temp,timeout=30,check=True)
        result=json.loads(run.stdout)['result']
        self.assertIn('site-packages',result['module_path'])
        self.assertEqual(result['versions']['scikit-learn'],'1.7.2')
        self.assertEqual(result['versions']['rdkit'],'2025.9.6')
        self.assertEqual(len(result['worker_code_sha256']),64)

    def test_canonicalization_preserves_stereo_and_reports_per_row_invalidity(self):
        rows=[{'row_id':'one','smiles':'*CC*'},{'row_id':'alias','smiles':'[*]CC[*]'},
              {'row_id':'stereo_a','smiles':'*C[C@H](F)*'},{'row_id':'stereo_b','smiles':'*C[C@@H](F)*'},
              {'row_id':'bad','smiles':'not_a_smiles'},{'row_id':'not_repeat','smiles':'CCO'}]
        result=self.worker.call('canonicalize',{'rows':rows})['rows']
        self.assertEqual(result[0]['canonical_smiles'],result[1]['canonical_smiles'])
        self.assertNotEqual(result[2]['canonical_smiles'],result[3]['canonical_smiles'])
        self.assertFalse(result[4]['valid']);self.assertIsNone(result[4]['canonical_smiles'])
        self.assertFalse(result[5]['valid']);self.assertEqual(result[5]['attachment_points'],0)

    def test_conservative_aliases_cover_boundary_cuts_and_atom_maps_without_rewriting_identity(self):
        supplied=['*CC*','C(C[*:2])[*:1]',
                  '*C(=O)OCCOC(=O)c1ccc(*)cc1','*OCCOC(=O)c1ccc(C(*)=O)cc1',
                  '*O[Si](*)(C)C','C[Si](C)(O[*:2])[*:1]']
        response=self.worker.call('canonicalize',{'rows':[{'row_id':str(i),'smiles':s} for i,s in enumerate(supplied)]})
        result=response['rows']
        for first,second in ((0,1),(2,3),(4,5)):
            self.assertNotEqual(result[first]['canonical_smiles'],result[second]['canonical_smiles'])
            self.assertEqual(result[first]['grouping_alias_key'],result[second]['grouping_alias_key'])
            self.assertEqual(result[first]['grouping_alias_method'],'three_unit_cyclic_supercell')
        self.assertIn(':1',result[1]['canonical_smiles']);self.assertEqual(supplied[1],'C(C[*:2])[*:1]')
        self.assertEqual(response['grouping_revision'],'rdkit.conservative_periodic_alias/0.1')

    def test_alias_heuristic_preserves_chemistry_and_stereo_and_declares_unresolved_period_lengths(self):
        supplied=['*CC*','*CO*','*C[C@H](F)*','*C[C@@H](F)*','*CCCC*','*CC*.[Na+]','*=CC*']
        response=self.worker.call('canonicalize',{'rows':[{'row_id':str(i),'smiles':s} for i,s in enumerate(supplied)]})
        result=response['rows']
        self.assertEqual(len({r['grouping_alias_key'] for r in result}),len(result))
        for i in (2,3,5,6):
            self.assertTrue(result[i]['grouping_warnings']);self.assertEqual(result[i]['grouping_alias_method'],'map_normalized_supplied_graph')
        self.assertIn('stereochemistry',result[2]['grouping_warnings'][0])
        self.assertTrue(any('different periodic lengths' in item for item in response['limitations']))

    def test_morgan_representation_is_a_real_2048_feature_numeric_artifact(self):
        rows=[{'row_id':'a','canonical_smiles':'*CC*'},{'row_id':'b','canonical_smiles':'*CC(O)*'}]
        result=self.worker.call('represent',{'rows':rows,'representation':{'kind':'morgan','radius':2,'n_bits':2048}})
        matrix=decode_matrix(base64.b64decode(result['matrix']['content_base64']))
        self.assertEqual(matrix.shape,(2,2048));self.assertEqual(set(np.unique(matrix)),{0.,1.})
        self.assertFalse(np.array_equal(matrix[0],matrix[1]))
        self.assertEqual(len(result['feature_names']),2048)

    def test_named_descriptors_match_known_small_molecule_quantities(self):
        result=self.worker.call('represent',{'rows':[{'row_id':'ethanol','canonical_smiles':'CCO'}],
             'representation':{'kind':'rdkit','names':['MolWt','TPSA']}})
        matrix=decode_matrix(base64.b64decode(result['matrix']['content_base64']))
        self.assertAlmostEqual(matrix[0,0],46.069,places=3);self.assertAlmostEqual(matrix[0,1],20.23,places=3)

    def test_ridge_recovers_known_line_and_portable_replay(self):
        data=self.training();fit=self.worker.call('fit_model',data)
        self.assertEqual(fit['status'],'fitted')
        self.assertAlmostEqual(fit['predictions'][-1]['prediction'],29.,places=9)
        self.assertLess(fit['metrics']['test']['mae'],1e-10)
        replay=self.worker.call('predict_model',{'model':fit['model'],'matrix_content':data['matrix_content'],'row_ids':data['row_ids']})
        np.testing.assert_allclose([r['prediction'] for r in replay['predictions']],[3*i+2 for i in range(10)],rtol=1e-12,atol=1e-12)
        self.assertLess(fit['portability_check']['max_absolute_error'],1e-12)

    def test_preprocessing_uses_labelled_training_only_and_drops_unobserved_columns(self):
        x=[[0,np.nan],[np.nan,np.nan],[2,np.nan],[999999,99],[1000,200],[3,300],[4,400]]
        keys=[f'r{i}' for i in range(len(x))]
        data=self.training(x=x,y=[0.,1.,2.,None,1000.,3.,None],roles={'train':keys[:4],'validation':[keys[4]],'calibration':[keys[5]],'test':[keys[6]]})
        fit=self.worker.call('fit_model',data);settings=fit['model']['preprocessing']
        self.assertEqual(settings['kept_indices'],[0]);self.assertEqual(settings['medians'],[1.]);self.assertEqual(settings['means'],[1.])
        self.assertEqual(fit['training']['preprocessing_fit_row_ids'],keys[:3])
        self.assertEqual(fit['training']['dropped_feature_indices'],[1])
        self.assertEqual(fit['metrics']['train']['count'],3)
        self.assertEqual(fit['metrics']['test']['count'],0)
        self.assertAlmostEqual(fit['predictions'][-1]['prediction'],4.)

    def test_group_crossing_or_row_reuse_is_rejected(self):
        data=self.training();data['groups']['r9']=data['groups']['r0']
        with self.assertRaisesRegex(ValueError,'group cannot cross'):self.worker.call('fit_model',data)
        data=self.training();data['roles']['test']=['r0','r9']
        with self.assertRaisesRegex(ValueError,'assigned once'):self.worker.call('fit_model',data)

    def test_forest_numeric_export_matches_actual_sklearn_and_replays_exactly(self):
        x=np.arange(18,dtype=float).reshape(-1,1);keys=[f'r{i}' for i in range(18)]
        data=self.training(x=x,y=[float((i%5)**2) for i in range(18)],roles={'train':keys[:10],'validation':keys[10:12],'calibration':keys[12:16],'test':keys[16:]},
             model={'kind':'random_forest','seed':7,'n_estimators':12,'max_depth':4,'min_samples_leaf':1})
        fit=self.worker.call('fit_model',data)
        self.assertLessEqual(fit['portability_check']['max_absolute_error'],1e-12)
        replay=self.worker.call('predict_model',{'model':fit['model'],'matrix_content':data['matrix_content'],'row_ids':data['row_ids']})
        self.assertEqual([r['prediction'] for r in replay['predictions']],[r['prediction'] for r in fit['predictions']])
        self.assertEqual(len(fit['model']['fitted']['trees']),12)

    def test_conformal_scores_use_group_maxima_and_finite_sample_rank(self):
        x=np.zeros((11,1));keys=[f'r{i}' for i in range(11)]
        y=[0.,0.,0.,.1,.2,.3,10.,1.,2.,3.,2.5]
        groups={key:key for key in keys}
        for key in keys[3:7]:groups[key]='same_calibration_group'
        data=self.training(x=x,y=y,groups=groups,roles={'train':keys[:3],'validation':[],'calibration':keys[3:10],'test':keys[10:]},model={'kind':'mean'},alpha=.4)
        fit=self.worker.call('fit_model',data)
        self.assertEqual(fit['calibration']['group_count'],4);self.assertEqual(fit['calibration']['rank'],3);self.assertEqual(fit['calibration']['quantile'],3.)
        self.assertEqual(fit['predictions'][-1]['lower_bound'],-3.);self.assertEqual(fit['predictions'][-1]['upper_bound'],3.)
        self.assertEqual(fit['metrics']['test']['group_coverage'],1.)

    def test_insufficient_calibration_groups_do_not_clamp_the_quantile(self):
        data=self.training();data['roles']={'train':['r0','r1','r2','r3'],'validation':['r4','r5','r6','r7'],'calibration':['r8'],'test':['r9']};data['alpha']=.1
        fit=self.worker.call('fit_model',data)
        self.assertIsNone(fit['calibration']['quantile']);self.assertIn('Insufficient',fit['calibration']['reason'])
        self.assertIsNone(fit['predictions'][-1]['lower_bound']);self.assertIsNone(fit['metrics']['test']['coverage'])

    def test_residual_fit_preserves_baseline_metrics_and_requires_baseline_on_replay(self):
        data=self.training(baseline_values=[5.]*10);fit=self.worker.call('fit_model',data)
        self.assertTrue(fit['model']['residual']);self.assertAlmostEqual(fit['predictions'][-1]['prediction'],29.,places=9)
        self.assertGreater(fit['baseline_metrics']['test']['mae'],20.)
        self.assertLess(fit['metrics']['test']['mae'],1e-10)
        with self.assertRaisesRegex(ValueError,'explicit aligned baseline'):
            self.worker.call('predict_model',{'model':fit['model'],'matrix_content':data['matrix_content'],'row_ids':data['row_ids']})
        replay=self.worker.call('predict_model',{'model':fit['model'],'matrix_content':data['matrix_content'],'row_ids':data['row_ids'],'baseline_values':[6.]*10})
        self.assertAlmostEqual(replay['predictions'][-1]['prediction'],30.,places=9)

    def test_unsafe_model_structures_dimensions_and_unknown_operations_fail(self):
        data=self.training();fit=self.worker.call('fit_model',data)
        with self.assertRaisesRegex(ValueError,'feature width'):
            self.worker.call('predict_model',{'model':fit['model'],'matrix_content':encoded(np.ones((10,2))),'row_ids':data['row_ids']})
        bad=deepcopy(fit['model']);bad['pickle_payload']='not an accepted model field'
        with self.assertRaisesRegex(ValueError,'Unsupported numeric model'):
            self.worker.call('predict_model',{'model':bad,'matrix_content':data['matrix_content'],'row_ids':data['row_ids']})
        with self.assertRaisesRegex(ValueError,'Registered materials operation'):
            self.worker.call('execute_python',{'code':'arbitrary'})

    def test_no_labelled_training_feature_and_missing_baseline_are_explicit(self):
        data=self.training(x=np.full((10,1),np.nan),y=[1.]*10)
        with self.assertRaisesRegex(ValueError,'No feature'):self.worker.call('fit_model',data)
        data=self.training(baseline_values=[None]*10)
        with self.assertRaisesRegex(ValueError,'three labelled training'):self.worker.call('fit_model',data)
