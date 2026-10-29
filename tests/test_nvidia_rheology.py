"""Actual CPU rheology learning plus isolated pre-execution contract checks."""
from copy import deepcopy
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from polyforge.ledger import Ledger
from polyforge.physics import PARAMETERS, Physics


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'workers/nvidia/polyforge_nvidia_worker/rheology.py'
WORKER = ROOT / '.workers/nvidia/bin/python'


def source_module():
    spec = importlib.util.spec_from_file_location('polyforge_rheology_under_test', SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def training_request():
    """Use the actual source-linked POLYFORGE Cross-WLF evaluator as labels."""
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger(Path(folder) / 'labels.sqlite3')
        physics = Physics(ledger)
        source = ledger.append('source', {'title': 'Fictional rheology numerical control',
            'nature': 'synthetic', 'permitted_uses': ['research']})
        q = lambda value, unit: {'value': value, 'unit': unit}
        bound = lambda low, high, unit: {'min': q(low, unit), 'max': q(high, unit)}
        values = {'D1': 1000., 'A1': 10., 'A2': 100., 'Tref': 400., 'tau_star': 10000., 'n': .5}
        model = physics.record('physics_model', {'name': 'Numerical Cross-WLF control', 'model_type': 'cross_wlf',
            'parameters': {key: q(value, PARAMETERS['cross_wlf'][key]) for key, value in values.items()},
            'domain': {'temperature': bound(350, 550, 'K'), 'shear_rate': bound(0, 1e5, '1/s')},
            'source_ids': [source['id']], 'nature': 'synthetic',
            'assumptions': ['Invented coefficients for software checks; no physical grade calibration.']})
        rows = []
        for role, temperatures in (('train', (380., 440., 500.)), ('validation', (420.,)), ('test', (400., 460.))):
            for temperature in temperatures:
                for index in range(9):
                    shear = 10.**(index/2)
                    value = physics.operate('evaluate_viscosity', {'model_id': model['id'],
                        'temperature': q(temperature, 'K'), 'shear_rate': q(shear, '1/s')})['result']['viscosity']['value']
                    rows.append({'row_id': f'{temperature}-{index}', 'group_id': f'cohort-{temperature}',
                        'role': role, 'temperature_K': temperature, 'shear_rate_s1': shear, 'viscosity_Pa_s': value})
    # Known missing targets remain absent; the extra unlabelled condition must
    # not widen the fitted normalization or physical applicability domain.
    rows[1]['viscosity_Pa_s'] = None
    rows[-2]['viscosity_Pa_s'] = None
    rows.append({'row_id': 'unknown-outside', 'group_id': 'cohort-380.0', 'role': 'train',
                 'temperature_K': 550., 'shear_rate_s1': 1e5, 'viscosity_Pa_s': None})
    return {'dataset': {'schema': 'polyforge.rheology_dataset/0.1', 'rows': rows},
            'model': {'seed': 42, 'width': 32, 'layers': 2, 'epochs': 400, 'learning_rate': .01},
            'device': 'cpu', 'max_test_log10_rmse': .1}


# Source loading allows development tests against the new module before the
# optional package's final wheel installation, without mutating that environment.
# The fixed script still runs actual PhysicsNeMo/Torch in its isolated Python.
BOOTSTRAP = '''
from contextlib import redirect_stdout
import importlib.util,json,sys
try:
    request=json.load(sys.stdin)
    spec=importlib.util.spec_from_file_location('rheology_under_test',sys.argv[1])
    module=importlib.util.module_from_spec(spec)
    with redirect_stdout(sys.stderr):
        spec.loader.exec_module(module)
        if request['operation']=='train_rheology':result=module.train_rheology(request['input'])
        elif request['operation']=='predict_rheology':result=module.predict_rheology(request['input'])
        else:raise ValueError('Unregistered test operation')
    print(json.dumps({'ok':True,'result':result},allow_nan=False))
except Exception as exc:
    print(json.dumps({'ok':False,'error':str(exc),'error_type':type(exc).__name__}))
'''


def call(operation, data):
    env = os.environ.copy()
    env.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    result = subprocess.run([str(WORKER), '-c', BOOTSTRAP, str(SOURCE)],
        input=json.dumps({'operation': operation, 'input': data}, allow_nan=False),
        capture_output=True, text=True, env=env, timeout=180)
    if result.returncode:
        raise AssertionError(result.stderr[-4000:])
    response = json.loads(result.stdout)
    if not response['ok']:
        raise ValueError(response['error'])
    return response['result']


class RheologyContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = source_module()
        cls.request = training_request()

    def reject(self, request, pattern):
        with patch.object(self.module, '_runtime', side_effect=AssertionError('Validation must precede runtime')), \
                self.assertRaisesRegex(ValueError, pattern):
            self.module.train_rheology(request)

    def test_duplicate_conditions_cannot_cross_roles_under_new_names(self):
        request = deepcopy(self.request)
        test = next(row for row in request['dataset']['rows'] if row['role'] == 'test')
        train = request['dataset']['rows'][0]
        test.update(temperature_K=train['temperature_K'], shear_rate_s1=train['shear_rate_s1'])
        self.reject(request, 'crosses roles')

    def test_explicit_cohort_cannot_cross_roles_even_when_conditions_differ(self):
        request = deepcopy(self.request)
        test = next(row for row in request['dataset']['rows'] if row['role'] == 'test')
        test['group_id'] = request['dataset']['rows'][0]['group_id']
        self.reject(request, 'crosses roles')

    def test_duplicate_training_grids_do_not_create_independent_groups(self):
        request = deepcopy(self.request)
        rows = [row for row in request['dataset']['rows'] if row['group_id'] != 'cohort-500.0']
        clone = [dict(row, row_id='copy-'+row['row_id'], group_id='new-claimed-cohort')
                 for row in rows if row['group_id'] == 'cohort-440.0']
        request['dataset']['rows'] = rows+clone
        self.reject(request, '3 independent')

    def test_null_labels_do_not_satisfy_independent_test_coverage(self):
        request = deepcopy(self.request)
        for row in request['dataset']['rows']:
            if row['role'] == 'test' and row['temperature_K'] == 460.:
                row['viscosity_Pa_s'] = None
        self.reject(request, '2 independent')

    def test_single_axis_conditions_cannot_establish_a_two_input_surface(self):
        request = deepcopy(self.request)
        request['dataset']['rows'] = [row for row in request['dataset']['rows']
            if row['role'] != 'train' or row['shear_rate_s1'] == 1.]
        self.reject(request, 'noncollinear')

    def test_nonfinite_nonpositive_boolean_and_unknown_data_are_rejected(self):
        for field, value in (('temperature_K', 0), ('temperature_K', float('inf')),
                             ('shear_rate_s1', 0), ('shear_rate_s1', -1),
                             ('viscosity_Pa_s', 0), ('viscosity_Pa_s', True)):
            request = deepcopy(self.request)
            request['dataset']['rows'][0][field] = value
            self.reject(request, 'bounds|finite')
        for changes in ({'pressure_Pa': 1.}, {'python': 'do not execute'}):
            request = deepcopy(self.request)
            request['dataset']['rows'][0].update(changes)
            self.reject(request, 'Unsupported')

    def test_bounded_schema_rows_and_training_settings_are_required(self):
        request = deepcopy(self.request)
        request['dataset']['schema'] = 'arbitrary'
        self.reject(request, 'schema')
        request = deepcopy(self.request)
        request['dataset']['rows'] *= 100
        self.reject(request, '4096')
        for settings in ({'epochs': 2001}, {'width': 65}, {'layers': 5}, {'learning_rate': .2}, {'seed': True}):
            request = deepcopy(self.request)
            request['model'].update(settings)
            self.reject(request, 'bounds')


@unittest.skipUnless(WORKER.is_file(), 'Optional NVIDIA worker required; scripts/setup-nvidia.sh')
class RheologyLearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = training_request()
        cls.result = call('train_rheology', cls.request)
        cls.inference = [{key: row[key] for key in ('row_id', 'temperature_K', 'shear_rate_s1')}
                         for row in cls.request['dataset']['rows'] if row['role'] == 'test']
        cls.replayed = call('predict_rheology', {'model': json.loads(json.dumps(cls.result['model'])), 'rows': cls.inference})

    def test_actual_cross_wlf_reference_learning_and_group_balanced_error(self):
        result = self.result
        self.assertEqual(result['status'], 'validated_reference_surrogate')
        metrics = result['metrics']['test']
        self.assertLess(metrics['rmse_log10_Pa_s'], .1)
        self.assertLess(metrics['group_balanced_rmse_log10_Pa_s'], .1)
        self.assertLess(metrics['rmse_log10_Pa_s'], metrics['training_mean_baseline_rmse_log10_Pa_s'])
        self.assertEqual(metrics['independent_group_count'], 2)
        self.assertEqual(result['training']['independent_group_count'], 3)
        self.assertEqual(result['model']['framework']['package'], 'nvidia-physicsnemo')
        self.assertEqual(result['model']['framework']['version'], '2.2.2')
        self.assertTrue(result['model']['state_dict'])
        self.assertEqual(result['calibration_status'], 'not_established')
        self.assertFalse(result['physical_qualification_established'])
        self.assertIsNone(result['prediction_intervals'])
        self.assertGreater(result['timing']['training_s'], 0.)

    def test_independent_known_cross_wlf_point_and_complete_positive_predictions(self):
        # At Tref=400 K, gamma=tau_star/D1=10 /s, eta=D1/(1+1)=500 Pa.s.
        known = next(row for row in self.result['predictions'] if row['temperature_K'] == 400. and row['shear_rate_s1'] == 10.)
        self.assertEqual(known['viscosity_Pa_s'], 500.)
        # The frozen gate bounds mean error, not every point. Keep a separate
        # explicit anchor tolerance rather than treating RMSE as a maximum.
        self.assertLess(abs(math.log10(known['predicted_viscosity_Pa_s']/500.)), .15)
        self.assertTrue(all(math.isfinite(row['predicted_viscosity_Pa_s']) and row['predicted_viscosity_Pa_s'] > 0.
                            for row in self.result['predictions']))

    def test_fresh_process_numeric_json_replay_matches_original_predictions(self):
        expected = [row for row in self.result['predictions'] if row['role'] == 'test']
        for original, replay in zip(expected, self.replayed['predictions']):
            self.assertEqual(original['row_id'], replay['row_id'])
            self.assertAlmostEqual(original['predicted_log10_viscosity_Pa_s'], replay['predicted_log10_viscosity_Pa_s'], places=6)

    def test_masked_labels_and_train_only_feature_target_normalization(self):
        rows = [row for row in self.request['dataset']['rows'] if row['role'] == 'train' and row['viscosity_Pa_s'] is not None]
        features = [[1000./row['temperature_K'], math.log10(row['shear_rate_s1'])] for row in rows]
        prep = self.result['model']['preprocessing']
        for index in range(2):
            mean = sum(row[index] for row in features)/len(features)
            std = math.sqrt(sum((row[index]-mean)**2 for row in features)/len(features))
            self.assertAlmostEqual(prep['mean'][index], mean)
            self.assertAlmostEqual(prep['scale'][index], std)
        self.assertAlmostEqual(prep['target_mean_log10_Pa_s'], sum(math.log10(row['viscosity_Pa_s']) for row in rows)/len(rows))
        self.assertEqual(set(self.result['training']['normalization_fit_row_ids']), {row['row_id'] for row in rows})
        self.assertEqual(self.result['training']['masked_target_row_count'], 3)
        self.assertEqual(self.result['model']['domain']['temperature_K'], [380., 500.])
        unknown = next(row for row in self.result['predictions'] if row['row_id'] == 'unknown-outside')
        self.assertIsNone(unknown['viscosity_Pa_s'])
        self.assertFalse(unknown['within_training_domain'])

    def test_test_labels_do_not_change_weights_preprocessing_or_checkpoint_selection(self):
        request = deepcopy(self.request)
        for row in request['dataset']['rows']:
            if row['role'] == 'test' and row['viscosity_Pa_s'] is not None:
                row['viscosity_Pa_s'] *= 10.
        result = call('train_rheology', request)
        self.assertEqual(result['model']['weights_sha256'], self.result['model']['weights_sha256'])
        self.assertEqual(result['model']['preprocessing'], self.result['model']['preprocessing'])
        self.assertEqual(result['training']['selected_epoch'], self.result['training']['selected_epoch'])
        self.assertFalse(result['training']['test_used_for_model_selection'])
        self.assertEqual(result['status'], 'quality_gate_failed')
        self.assertTrue(result['model']['state_dict'])
        self.assertEqual(len(result['predictions']), len(request['dataset']['rows']))
        with self.assertRaisesRegex(ValueError, 'passing frozen'):
            call('predict_rheology', {'model': result['model'], 'rows': self.inference})

    def test_missing_validation_uses_fixed_final_epoch(self):
        request = deepcopy(self.request)
        request['model']['epochs'] = 3
        for row in request['dataset']['rows']:
            if row['role'] == 'validation':
                row['viscosity_Pa_s'] = None
        result = call('train_rheology', request)
        self.assertEqual(result['training']['selection_rule'], 'fixed_final_epoch')
        self.assertEqual(result['training']['selected_epoch'], 3)
        self.assertEqual(result['training']['selection_row_ids'], [])

    def test_independent_arrhenius_power_law_surface_is_learned(self):
        request = deepcopy(self.request)
        request['dataset']['rows'] = [row for row in request['dataset']['rows'] if row['row_id'] != 'unknown-outside']
        for row in request['dataset']['rows']:
            row['viscosity_Pa_s'] = 1000.*math.exp(2000.*(1./row['temperature_K']-1./400.))*row['shear_rate_s1']**(-.4)
        request['max_test_log10_rmse'] = .05
        result = call('train_rheology', request)
        self.assertEqual(result['status'], 'validated_reference_surrogate')
        self.assertLess(result['metrics']['test']['rmse_log10_Pa_s'], .05)

    def test_extrapolation_is_rejected_in_both_physical_axes(self):
        for changes in ({'temperature_K': 379.}, {'shear_rate_s1': .9}, {'shear_rate_s1': 10001.}):
            row = dict(self.inference[0], **changes)
            with self.assertRaisesRegex(ValueError, 'extrapolation'):
                call('predict_rheology', {'model': self.result['model'], 'rows': [row]})

    def test_convex_hull_rejects_unobserved_corner_inside_axis_bounds(self):
        module = source_module()
        model = deepcopy(self.result['model'])
        # A canonical triangle retains both axis extrema but excludes one corner.
        # Recompute the non-authenticating byte checksum for this test fixture.
        model['domain']['feature_space_convex_hull'] = model['domain']['feature_space_convex_hull'][:3]
        model['model_sha256'] = module._digest({key: value for key, value in model.items() if key != 'model_sha256'})
        row = {'row_id': 'unobserved-corner', 'temperature_K': 500., 'shear_rate_s1': 10000.}
        with patch.object(module, '_runtime', side_effect=AssertionError('Reject before model execution')):
            with self.assertRaisesRegex(ValueError, 'convex_hull'):
                module.predict_rheology({'model': model, 'rows': [row]})

    def test_changed_tensors_metadata_shapes_and_executable_fields_are_rejected(self):
        module = source_module()
        base = self.result['model']
        for change in ('weight', 'metadata', 'shape', 'code'):
            model = deepcopy(base)
            tensor = next(iter(model['state_dict'].values()))
            if change == 'weight': tensor['values'][0] += .001
            elif change == 'metadata': model['preprocessing']['target_mean_log10_Pa_s'] += .001
            elif change == 'shape': tensor['shape'][0] += 1
            else: model['python'] = '__import__("os").system("not-executed")'
            with patch.object(module, '_runtime', side_effect=AssertionError('Reject before runtime')):
                with self.assertRaises(ValueError):
                    module.predict_rheology({'model': model, 'rows': self.inference})

    def test_explicit_cuda_never_silently_falls_back(self):
        # The locked optional environment intentionally uses a CPU Torch build.
        with self.assertRaisesRegex(ValueError, 'CUDA.*unavailable'):
            call('predict_rheology', {'model': self.result['model'], 'rows': self.inference, 'device': 'cuda'})


if __name__ == '__main__':
    unittest.main()
