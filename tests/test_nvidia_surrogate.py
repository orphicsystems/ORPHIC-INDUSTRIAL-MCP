"""Real PhysicsNeMo training and portable inference; no industrial qualification."""
from copy import deepcopy
import importlib.util
import json
import math
from pathlib import Path
import unittest

from polyforge.nvidia_worker import NvidiaWorker


ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / '.workers/nvidia/bin/python'


def reference_case(case_id, role, rate, **changes):
    """Independent continuous heat eigenmode, deliberately not the learner code."""
    length = .01
    times = [i * .5 for i in range(9)]
    coordinates = [length * i / 16 for i in range(17)]
    case = {
        'case_id': case_id, 'group_id': case_id, 'role': role,
        'length_m': length, 'diffusivity_m2_s': rate * length * length,
        'base_temperature_K': 300., 'amplitude_K': 50., 'mode': 1,
        'spatial_coordinates_m': coordinates, 'timestamps_s': times,
        'temperature_K': [[300. + 50. * math.sin(math.pi * x / length)
                           * math.exp(-rate * math.pi**2 * t)
                           for x in coordinates] for t in times],
    }
    case.update(changes)
    return case


def training_request():
    cases = [reference_case('train-low', 'train', .005),
             reference_case('train-middle', 'train', .02),
             reference_case('train-high', 'train', .04),
             reference_case('validation', 'validation', .026),
             reference_case('test-low', 'test', .012),
             reference_case('test-high', 'test', .032)]
    cases[0]['temperature_K'][1][3] = None
    cases[2]['temperature_K'][2][7] = None
    cases[4]['temperature_K'][3][6] = None
    return {'dataset': {'schema': 'polyforge.thermal_field_dataset/0.1', 'cases': cases},
            'model': {'seed': 42, 'width': 32, 'layers': 2,
                      'epochs': 400, 'learning_rate': .01},
            'max_test_rmse_K': 2.}


def inference_case(case):
    return {key: deepcopy(value) for key, value in case.items()
            if key not in {'temperature_K', 'role'}}


@unittest.skipUnless(WORKER.is_file(), 'Optional NVIDIA worker required; scripts/setup-nvidia.sh')
class NvidiaSurrogateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = NvidiaWorker(WORKER)
        cls.request = training_request()
        cls.result = cls.worker.call('train_thermal', cls.request, timeout=300)
        cls.prediction_cases = [inference_case(case) for case in cls.request['dataset']['cases'][-2:]]
        cls.replayed = cls.worker.call('predict_thermal', {
            'model': json.loads(json.dumps(cls.result['model'], allow_nan=False)),
            'cases': cls.prediction_cases}, timeout=180)

    def test_actual_grouped_thermal_field_learning(self):
        result = self.result
        self.assertEqual(result['status'], 'validated_reference_surrogate')
        self.assertLess(result['metrics']['test']['rmse_K'], 2.)
        self.assertEqual(result['training']['case_ids'], ['train-low', 'train-middle', 'train-high'])
        self.assertEqual(result['model']['framework']['package'], 'nvidia-physicsnemo')
        self.assertEqual(result['model']['framework']['version'], '2.2.2')
        self.assertTrue(result['model']['state_dict'])
        self.assertEqual(result['calibration_status'], 'not_established')
        self.assertFalse(result['physical_qualification_established'])
        self.assertGreater(result['timing']['training_s'], 0.)
        self.assertGreater(result['timing']['inference_s'], 0.)
        self.assertLess(result['metrics']['test']['positive_time_interior']['rmse_K'], 2.)
        self.assertEqual(result['metrics']['test']['independent_group_count'], 2)
        self.assertEqual(len(result['metrics']['test']['groups']), 2)

    def test_numeric_json_round_trip_replays_in_a_fresh_worker(self):
        expected = self.result['predictions'][-2:]
        actual = self.replayed['predictions']
        for first, second in zip(expected, actual):
            self.assertEqual(first['predicted_temperature_K'], second['predicted_temperature_K'])
        self.assertIsNone(self.replayed['prediction_intervals'])
        self.assertEqual(self.replayed['device'], 'cpu')
        self.assertTrue(self.replayed['reference_quality_gate_passed'])

    def test_prescribed_initial_field_and_dirichlet_ends_are_preserved(self):
        for prediction in self.replayed['predictions']:
            for frame in prediction['predicted_temperature_K']:
                self.assertEqual(frame[0], 300.)
                self.assertEqual(frame[-1], 300.)
            for x, temperature in zip(prediction['spatial_coordinates_m'], prediction['predicted_temperature_K'][0]):
                self.assertAlmostEqual(temperature, 300. + 50. * math.sin(math.pi*x/.01), delta=4e-5)

    def test_missing_targets_stay_missing_and_normalization_uses_labelled_train_cells(self):
        result = self.result
        self.assertEqual(result['training']['masked_target_cell_count'], 3)
        self.assertIsNone(result['predictions'][0]['temperature_K'][1][3])
        self.assertIsNotNone(result['predictions'][0]['predicted_temperature_K'][1][3])
        rows = []
        for case in self.request['dataset']['cases'][:3]:
            length = case['length_m']
            for frame, timestamp in enumerate(case['timestamps_s']):
                for point, x in enumerate(case['spatial_coordinates_m']):
                    if case['temperature_K'][frame][point] is not None:
                        rows.append([x / length, timestamp, case['diffusivity_m2_s'] / length**2])
        self.assertEqual(result['training']['labelled_point_count'], len(rows))
        for feature in range(3):
            expected = sum(row[feature] for row in rows) / len(rows)
            self.assertAlmostEqual(result['model']['preprocessing']['mean'][feature], expected, places=13)
        self.assertFalse(result['training']['test_used_for_model_selection'])
        self.assertEqual(result['training']['selection_case_ids'], ['validation'])

    def test_final_test_labels_never_select_or_train_the_model_and_failure_is_retained(self):
        changed = deepcopy(self.request)
        for case in changed['dataset']['cases'][-2:]:
            case['temperature_K'] = [[None if value is None else value + 100. for value in row]
                                     for row in case['temperature_K']]
        failed = self.worker.call('train_thermal', changed, timeout=300)
        self.assertEqual(failed['status'], 'quality_gate_failed')
        self.assertFalse(failed['quality_gate']['passed'])
        self.assertGreater(failed['metrics']['test']['rmse_K'], 90.)
        self.assertEqual(failed['model']['weights_sha256'], self.result['model']['weights_sha256'])
        self.assertEqual(failed['model']['preprocessing'], self.result['model']['preprocessing'])
        self.assertEqual(failed['training']['selected_epoch'], self.result['training']['selected_epoch'])
        self.assertTrue(failed['model']['state_dict'])
        self.assertTrue(failed['predictions'])

    def test_inference_rejects_extrapolation_instead_of_clipping(self):
        for key, value in (('timestamps_s', [0., 4.1]), ('diffusivity_m2_s', 5e-6),
                           ('length_m', .011), ('base_temperature_K', 301.), ('amplitude_K', 51.)):
            cases = deepcopy(self.prediction_cases)
            cases[0][key] = value
            if key == 'length_m':
                cases[0]['spatial_coordinates_m'] = [value*i/16 for i in range(17)]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'extrapolation'):
                self.worker.call('predict_thermal', {'model': self.result['model'], 'cases': cases}, timeout=180)

    def test_prediction_accepts_a_later_time_subset_inside_the_domain(self):
        case = deepcopy(self.prediction_cases[0])
        case['timestamps_s'] = [1.25]
        result = self.worker.call('predict_thermal', {'model': self.result['model'], 'cases': [case]}, timeout=180)
        self.assertEqual(result['predictions'][0]['timestamps_s'], [1.25])
        self.assertEqual(len(result['predictions'][0]['predicted_temperature_K']), 1)

    def test_portable_model_rejects_changed_tensor_bytes_and_executable_fields(self):
        for mutation, message in (('weight', 'digest'), ('pickle', 'Unsupported'), ('shape', 'shape')):
            model = deepcopy(self.result['model'])
            tensor = next(iter(model['state_dict'].values()))
            if mutation == 'weight':
                tensor['values'][0] += .1
            elif mutation == 'pickle':
                model['pickle_path'] = '/tmp/caller-checkpoint.pkl'
            else:
                tensor['shape'][0] += 1
            with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError, message):
                self.worker.call('predict_thermal', {'model': model, 'cases': self.prediction_cases}, timeout=180)

    def test_explicit_cuda_never_falls_back_to_cpu(self):
        if self.worker.call('probe', {}, timeout=180)['torch_cuda_available']:
            self.skipTest('This negative request needs a CPU-only host')
        with self.assertRaisesRegex(ValueError, 'CUDA was requested'):
            self.worker.call('predict_thermal', {'model': self.result['model'],
                                               'cases': self.prediction_cases, 'device': 'cuda'}, timeout=180)

    def test_null_initial_targets_preserve_known_initial_constraints_without_label_imputation(self):
        request = deepcopy(self.request)
        for case in request['dataset']['cases']:
            case['temperature_K'][0] = [None] * len(case['spatial_coordinates_m'])
            if case['role'] == 'validation':
                case['temperature_K'] = [[None] * len(case['spatial_coordinates_m'])
                                         for _ in case['timestamps_s']]
        result = self.worker.call('train_thermal', request, timeout=300)
        self.assertGreater(result['model']['preprocessing']['mean'][1], 0.)
        self.assertEqual(result['model']['domain']['time_s'][0], 0.)
        self.assertEqual(result['training']['selection_rule'], 'fixed_final_epoch')
        self.assertEqual(result['training']['selected_epoch'], 400)
        initial = deepcopy(self.prediction_cases[0])
        initial['timestamps_s'] = [0.]
        replay = self.worker.call('predict_thermal', {'model': result['model'], 'cases': [initial]}, timeout=180)
        self.assertAlmostEqual(replay['predictions'][0]['predicted_temperature_K'][0][8], 350., places=5)


class NvidiaSurrogateValidationTests(unittest.TestCase):
    """Contract rejection is cheap and does not require a Torch installation."""
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'workers/nvidia/polyforge_nvidia_worker/surrogate.py'
        spec = importlib.util.spec_from_file_location('surrogate_validation_contract', path)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def reject(self, request, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            self.module.train_thermal(request)

    def test_declared_group_cannot_cross_roles(self):
        request = training_request()
        request['dataset']['cases'][-1]['group_id'] = 'train-low'
        self.reject(request, 'crosses dataset roles')

    def test_equal_physics_cannot_leak_through_a_different_length_offset_or_amplitude(self):
        request = training_request()
        train = request['dataset']['cases'][0]
        test = request['dataset']['cases'][-1]
        test['length_m'] *= 2.
        test['diffusivity_m2_s'] = train['diffusivity_m2_s'] * 4.
        test['spatial_coordinates_m'] = [2.*x for x in test['spatial_coordinates_m']]
        test['base_temperature_K'], test['amplitude_K'] = 320., 30.
        self.reject(request, 'Equivalent normalized thermal physics')

    def test_duplicate_physics_does_not_count_as_three_training_groups(self):
        request = training_request()
        request['dataset']['cases'][1]['diffusivity_m2_s'] = request['dataset']['cases'][0]['diffusivity_m2_s']
        self.reject(request, 'train requires 3 independent groups')

    def test_initial_only_labels_cannot_establish_thermal_dynamics(self):
        for role in ('train', 'test'):
            request = training_request()
            for case in request['dataset']['cases']:
                if case['role'] == role:
                    for frame in range(1, len(case['temperature_K'])):
                        case['temperature_K'][frame] = [None] * len(case['spatial_coordinates_m'])
            with self.subTest(role=role):
                self.reject(request, role + ' requires')

    def test_boundary_only_labels_cannot_establish_thermal_dynamics(self):
        request = training_request()
        for case in request['dataset']['cases']:
            if case['role'] == 'test':
                case['temperature_K'] = [[value if i in (0, 16) else None for i, value in enumerate(row)]
                                         for row in case['temperature_K']]
        self.reject(request, 'positive-time interior field labels')

    def test_nonfinite_unknown_or_unbounded_inputs_fail_before_training(self):
        mutations = [({'epochs': 2001}, 'epochs'), ({'width': 65}, 'width'),
                     ({'layers': 5}, 'layers'), ({'learning_rate': float('nan')}, 'finite'),
                     ({'checkpoint': '/tmp/file'}, 'Unsupported')]
        for fields, pattern in mutations:
            request = training_request()
            request['model'].update(fields)
            with self.subTest(fields=fields):
                self.reject(request, pattern)

    def test_malformed_grids_modes_targets_and_oversized_fields_are_rejected(self):
        for mutation, pattern in (('times', 'strictly increasing'), ('grid', 'span exactly'),
                                  ('shape', 'frames must match'), ('nan', 'finite'),
                                  ('mode', 'mode'), ('zero', 'nonzero'), ('points', '50000')):
            request = training_request()
            case = request['dataset']['cases'][0]
            if mutation == 'times':
                case['timestamps_s'][2] = case['timestamps_s'][1]
            elif mutation == 'grid':
                case['spatial_coordinates_m'][-1] = .0099
            elif mutation == 'shape':
                case['temperature_K'][2].pop()
            elif mutation == 'nan':
                case['temperature_K'][1][1] = float('inf')
            elif mutation == 'mode':
                case['mode'] = 2
            elif mutation == 'zero':
                case['amplitude_K'] = 0
            else:
                case['spatial_coordinates_m'] = [.01 * i / 512 for i in range(513)]
                case['timestamps_s'] = [float(i) for i in range(101)]
            with self.subTest(mutation=mutation):
                self.reject(request, pattern)


if __name__ == '__main__':
    unittest.main()
