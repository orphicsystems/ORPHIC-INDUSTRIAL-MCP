"""Independent analytical checks for the bounded material-property GP."""
from copy import deepcopy
import json
import math
import unittest

from polyforge.discovery_models import fit_gp, predict_gp


class DiscoveryModelTests(unittest.TestCase):
    def fit(self, **changes):
        inputs = dict(x=[[-1.], [1.]], y=[2., 4.], noise_std=[1., 1.],
                      length_scales=[1.], signal_std=2., prior_mean=0.)
        inputs.update(changes)
        return fit_gp(**inputs)

    def test_two_point_posterior_matches_explicit_inverse(self):
        # x is already zero-mean/unit-population-std. At x=0, k=[4e^-1/2]*2.
        off = 4*math.exp(-2)
        determinant = 25-off*off
        alpha0 = (5*2-off*4)/determinant
        alpha1 = (5*4-off*2)/determinant
        cross = 4*math.exp(-.5)
        expected_mean = cross*(alpha0+alpha1)
        expected_variance = 4-2*cross*cross/(5+off)
        result = predict_gp(self.fit(), [[0.]], future_noise_std=.3)[0]
        self.assertAlmostEqual(result['mean'], expected_mean, places=12)
        self.assertAlmostEqual(result['epistemic_std']**2, expected_variance, places=12)
        self.assertAlmostEqual(result['predictive_std']**2, expected_variance+.09, places=12)
        self.assertTrue(result['in_domain'])
        self.assertAlmostEqual(result['nearest_training_distance'], 1.)

    def test_serialized_roundtrip_and_reproducibility(self):
        model = self.fit()
        copy = json.loads(json.dumps(model, allow_nan=False))
        self.assertEqual(predict_gp(copy, [[-1.], [0.], [2.]]),
                         predict_gp(model, [[-1.], [0.], [2.]]))
        self.assertEqual(model, self.fit())
        self.assertEqual(model['training']['noise_std'], [1., 1.])

    def test_response_unit_scaling_scales_mean_and_uncertainty(self):
        original = predict_gp(self.fit(), [[.2]], future_noise_std=.5)[0]
        model = self.fit(y=[2000., 4000.], noise_std=[1000., 1000.], signal_std=2000.)
        changed = predict_gp(model, [[.2]], future_noise_std=500.)[0]
        for key in ('mean', 'epistemic_std', 'predictive_std'):
            self.assertAlmostEqual(changed[key]/1000, original[key], places=11)

    def test_input_unit_scaling_does_not_change_normalized_prediction(self):
        original = predict_gp(self.fit(), [[.2]])[0]
        scaled = self.fit(x=[[90.], [110.]])
        result = predict_gp(scaled, [[102.]])[0]
        for key in ('mean', 'epistemic_std', 'nearest_training_distance'):
            self.assertAlmostEqual(result[key], original[key], places=12)
        self.assertEqual(scaled['normalization']['center'], [100.])
        self.assertEqual(scaled['normalization']['scale'], [10.])

    def test_empirical_prior_uses_only_training_response(self):
        model = self.fit(prior_mean=None)
        self.assertEqual(model['prior_mean'], 3.)
        self.assertEqual(model['prior_mean_policy'], 'empirical_training_mean')
        self.assertEqual(model['normalization']['policy'], 'training_population_mean_std')
        self.assertAlmostEqual(predict_gp(model, [[1e5]])[0]['mean'], 3.)
        self.assertEqual(model['prior_mean'], 3.)

    def test_multiple_features_have_ard_distance_and_constant_feature_domain(self):
        model = self.fit(x=[[-1., 5.], [1., 5.]], length_scales=[2., 4.])
        values = predict_gp(model, [[0., 5.], [0., 6.]])
        for value in model['normalization']['scale']:
            self.assertAlmostEqual(value, 1.)
        self.assertEqual(model['normalization']['constant_features'], [False, True])
        self.assertTrue(values[0]['in_domain'])
        self.assertFalse(values[1]['in_domain'])
        self.assertAlmostEqual(values[0]['nearest_training_distance'], .5)
        self.assertAlmostEqual(values[1]['nearest_training_distance'], math.sqrt(.25+.0625))

    def test_extrapolation_is_reported_and_has_larger_latent_uncertainty(self):
        inside, outside = predict_gp(self.fit(), [[-1.], [10.]])
        self.assertTrue(inside['in_domain'])
        self.assertFalse(outside['in_domain'])
        self.assertGreater(outside['epistemic_std'], inside['epistemic_std'])
        self.assertAlmostEqual(outside['epistemic_std'], 2., places=10)

    def test_zero_noise_at_some_points_is_allowed_without_repair(self):
        model = self.fit(noise_std=[0., 1.])
        point = predict_gp(model, [[-1.]])[0]
        self.assertAlmostEqual(point['mean'], 2., places=11)
        self.assertAlmostEqual(point['epistemic_std'], 0., places=7)
        self.assertEqual(model['training']['noise_std'], [0., 1.])

    def test_singular_duplicate_noiseless_rows_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'positive definite|singular'):
            self.fit(x=[[0.], [0.], [1.]], y=[1., 1., 2.], noise_std=[0., 0., 1.])

    def test_training_factor_can_exceed_the_feature_dimension_limit(self):
        model = self.fit(x=[[i/10., i%3] for i in range(40)],
                         y=[math.sin(i/10.) for i in range(40)],
                         noise_std=[.1]*40, length_scales=[1., 2.])
        result = predict_gp(json.loads(json.dumps(model)), [[1.5, 1.]])[0]
        self.assertTrue(math.isfinite(result['mean']))
        self.assertGreater(result['epistemic_std'], 0.)
        self.assertTrue(result['in_domain'])

    def test_invalid_fit_inputs_are_rejected(self):
        invalid = [
            {'x': []}, {'x': [[1., 2.], [1.]]}, {'x': [[True], [1.]]},
            {'x': [[float('nan')], [1.]]}, {'y': [1.]}, {'y': [False, 1.]},
            {'noise_std': [0., 0.]}, {'noise_std': [-1., 1.]},
            {'noise_std': [float('inf'), 1.]}, {'length_scales': []},
            {'length_scales': [0.]}, {'signal_std': 0.}, {'prior_mean': True},
            {'x': [[0.]*33, [1.]*33]},
            {'x': [[1.]]*257, 'y': [1.]*257, 'noise_std': [1.]*257},
        ]
        for changes in invalid:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.fit(**changes)

    def test_overflow_and_underflow_fail_cleanly(self):
        for changes in ({'signal_std': 1e308}, {'signal_std': 1e-300},
                        {'noise_std': [1e308, 1.]}, {'noise_std': [1e-300, 1.]},
                        {'length_scales': [1e-300]}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.fit(**changes)
        model = self.fit(length_scales=[1e-100])
        with self.assertRaises(ValueError):
            predict_gp(model, [[1e308]])

    def test_prediction_input_shape_and_future_noise_are_checked(self):
        model = self.fit()
        for points in ([], [[1., 2.]], [[float('nan')]], [[True]], [[1.]]*4097):
            with self.subTest(points_count=len(points)), self.assertRaises(ValueError):
                predict_gp(model, points)
        for noise in (-1., float('nan'), True, 1e308):
            with self.subTest(noise=noise), self.assertRaises(ValueError):
                predict_gp(model, [[1.]], future_noise_std=noise)

    def test_deserialized_model_shapes_and_factors_are_checked(self):
        changes = [
            ('alpha', [1.]), ('alpha', [float('nan'), 1.]), ('alpha', [0., 0.]),
            ('cholesky', [[1., 0.], [0., 0.]]),
            ('cholesky', [[1., 1.], [0., 1.]]),
            ('normalized_x', [[0.], [0.]]),
            ('normalization', {'center': [0.], 'scale': [0.], 'constant_features': [False],
                               'policy': 'training_population_mean_std'}),
            ('domain', {'min': [-100.], 'max': [100.]}),
        ]
        for key, value in changes:
            model = deepcopy(self.fit())
            model[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                predict_gp(model, [[0.]])


if __name__ == '__main__':
    unittest.main()
