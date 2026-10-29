"""Independent oracles for supplied linear and temporal measurement models."""
from copy import deepcopy
import unittest

from polyforge.measurement_dynamics_math import (
    causal_fir, linear_gaussian_state, sensor_observability,
)


def state_model(**updates):
    result = {
        'transition': [[1.]], 'transition_offset': [0.],
        'observation': [[1.]], 'observation_offset': [0.],
        'initial_mean': [0.], 'initial_covariance': [[1.]], 'initial_time_s': 0.,
        'process_covariance': [[0.]], 'measurement_covariance': [[1.]],
        'process_measurement_covariance': [[0.]],
        'sample_interval_s': 1., 'time_tolerance_s': 0.,
        'noise_assumption': 'white_joint_process_measurement_independent_of_prior',
        'numerical_relative_tolerance': 1e-12,
    }
    result.update(updates)
    return result


def sensor_model(**updates):
    result = {'transition': [[1., 1.], [0., 1.]],
        'sensitivity': [[1., 0.], [0., 1.]],
        'measurement_covariance': [[1., 0.], [0., 4.]],
        'state_scales': [1., 1.], 'horizon': 2, 'sensor_budget': 1,
        'relative_rank_tolerance': 1e-10,
        'noise_assumption': 'white_measurement_noise_across_time_source_declared'}
    result.update(updates)
    return result


class TemporalCovarianceTests(unittest.TestCase):
    def test_shared_uncertainty_does_not_average_away_and_cross_windows_remain(self):
        answer = causal_fir([[10.], [12.], [14.]], [0., 1., 2.], [.5, .5],
                            [[1., .8, .8], [.8, 1., .8], [.8, .8, 1.]], 1., 0.)
        self.assertEqual(answer['frames'][0]['status'], 'insufficient_support')
        self.assertEqual(answer['frames'][1]['values'], [11.])
        self.assertEqual(answer['frames'][2]['values'], [13.])
        self.assertAlmostEqual(answer['frames'][1]['covariance'][0][0], .9)
        self.assertEqual(answer['covariance_output_order'],
                         [{'frame_index': 1, 'axis_index': 0}, {'frame_index': 2, 'axis_index': 0}])
        self.assertAlmostEqual(answer['joint_output_covariance'][0][1], .85)

    def test_causal_order_uses_only_current_and_prior_values(self):
        c = [[1., 0., 0.], [0., 1., 0.], [0., 0., 1.]]
        first = causal_fir([[2.], [4.], [1000.]], [0., 1., 2.], [.25, .75], c, 1., 0.)
        second = causal_fir([[2.], [4.], [-1000.]], [0., 1., 2.], [.25, .75], c, 1., 0.)
        self.assertEqual(first['frames'][1], second['frames'][1])
        self.assertEqual(first['frames'][1]['values'], [3.5])

    def test_missing_covariance_and_values_remain_explicit(self):
        answer = causal_fir([[None], [3.], [5.]], [0., 1., 2.], [.5, .5], None, 1., 0.)
        self.assertIsNone(answer['frames'][1]['values'][0])
        self.assertEqual(answer['frames'][2]['values'], [4.])
        self.assertIsNone(answer['frames'][2]['covariance'])
        self.assertIsNone(answer['joint_output_covariance'])

    def test_clock_gap_restarts_support_without_inventing_samples(self):
        answer = causal_fir([[1.], [3.], [7.], [9.]], [0., 1., 4., 5.], [.5, .5], None, 1., 0.)
        self.assertEqual(answer['frames'][2]['status'], 'insufficient_support')
        self.assertEqual(answer['frames'][3]['support_indices'], [2, 3])
        self.assertEqual(answer['frames'][3]['values'], [8.])
        self.assertTrue(answer['frames'][2]['gap_before'])

    def test_unknown_clock_and_nonincreasing_clock_cannot_make_a_causal_window(self):
        answer = causal_fir([[1.], [3.], [5.]], [0., None, 2.], [.5, .5], None, 1., 0.)
        self.assertEqual(answer['frames'][2]['status'], 'insufficient_support')
        for times in ([0., 0.], [1., 0.]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                causal_fir([[1.], [2.]], times, [.5, .5], None, 1., 0.)

    def test_joint_matrix_is_not_repaired_or_diagonalized(self):
        for c in ([[1., .5], [.4, 1.]], [[1., 2.], [2., 1.]], [[0., .1], [.1, 1.]]):
            with self.subTest(c=c), self.assertRaises(ValueError):
                causal_fir([[1.], [3.]], [0., 1.], [.5, .5], c, 1., 0.)

    def test_channel_order_and_signed_fir_coefficients_are_retained(self):
        answer = causal_fir([[1., 4.], [3., 10.]], [0., 1.], [-1., 1.],
            [[1., .2, .4, .1], [.2, 2., .1, .5], [.4, .1, 1., .2], [.1, .5, .2, 2.]], 1., 0.)
        self.assertEqual(answer['frames'][1]['values'], [2., 6.])
        self.assertAlmostEqual(answer['frames'][1]['covariance'][0][0], 1.2)
        self.assertAlmostEqual(answer['frames'][1]['covariance'][0][1], .2)


class StateEstimationTests(unittest.TestCase):
    def test_two_scalar_updates_match_independent_bayesian_posterior(self):
        answer = linear_gaussian_state(state_model(), [[2.], [2.]], [1., 2.])
        self.assertEqual(answer['status'], 'computed')
        self.assertAlmostEqual(answer['frames'][0]['mean'][0], 1.)
        self.assertAlmostEqual(answer['frames'][0]['covariance'][0][0], .5)
        self.assertAlmostEqual(answer['frames'][1]['mean'][0], 4 / 3)
        self.assertAlmostEqual(answer['frames'][1]['covariance'][0][0], 1 / 3)

    def test_declared_process_measurement_correlation_changes_gain(self):
        # P-=2, R=1, C=.5 -> S=4, K=2.5/4, P+=2-6.25/4.
        model = state_model(process_covariance=[[1.]], process_measurement_covariance=[[.5]])
        row = linear_gaussian_state(model, [[2.]], [1.])['frames'][0]
        self.assertAlmostEqual(row['gain'][0][0], .625)
        self.assertAlmostEqual(row['mean'][0], 1.25)
        self.assertAlmostEqual(row['covariance'][0][0], .4375)

    def test_missing_noise_never_becomes_zero_or_independence(self):
        for field in ('initial_covariance', 'process_covariance', 'measurement_covariance',
                      'process_measurement_covariance'):
            with self.subTest(field=field):
                row = linear_gaussian_state(state_model(**{field: None}), [[2.]], [1.])['frames'][0]
                self.assertNotEqual(row['status'], 'updated')
                self.assertEqual(row['mean'], [0.])
                if field in ('initial_covariance', 'process_covariance'):
                    self.assertIsNone(row['covariance'])

    def test_missing_measurement_produces_prediction_without_fake_update(self):
        answer = linear_gaussian_state(state_model(), [[None], [2.]], [1., 2.])
        self.assertEqual(answer['frames'][0]['status'], 'prediction_only_missing_measurements')
        self.assertEqual(answer['frames'][0]['mean'], [0.])
        self.assertAlmostEqual(answer['frames'][1]['mean'][0], 1.)

    def test_gap_blocks_later_estimates_until_a_new_plan_supplies_a_state(self):
        answer = linear_gaussian_state(state_model(), [[2.], [2.], [2.]], [1., 4., 5.])
        self.assertEqual(answer['frames'][1]['status'], 'blocked_time_support')
        self.assertIsNone(answer['frames'][1]['mean'])
        self.assertEqual(answer['frames'][2]['status'], 'blocked_time_support')

    def test_singular_innovation_stays_unresolved_without_jitter(self):
        answer = linear_gaussian_state(state_model(initial_covariance=[[0.]], measurement_covariance=[[0.]]),
                                       [[0.]], [1.])
        self.assertEqual(answer['frames'][0]['status'], 'prediction_only_singular_innovation')
        self.assertEqual(answer['frames'][0]['covariance'], [[0.]])

    def test_joint_noise_must_be_psd_and_assumptions_are_explicit(self):
        for updates in ({'process_measurement_covariance': [[2.]]}, {'noise_assumption': 'automatic'},
                        {'transition': [[True]]}, {'measurement_covariance': [[-1.]]}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                linear_gaussian_state(state_model(**updates), [[2.]], [1.])

    def test_nonzero_process_prediction_variance_cannot_underflow_to_false_certainty(self):
        model = state_model(transition=[[1e-200]], initial_covariance=[[1e-200]])
        with self.assertRaisesRegex(ValueError, 'underflow'):
            linear_gaussian_state(model, [[0.]], [1.])

    def test_full_correlated_measurement_covariance_changes_posterior(self):
        model = state_model(observation=[[1.], [1.]], observation_offset=[0., 0.],
            measurement_covariance=[[1., .8], [.8, 1.]], process_measurement_covariance=[[0., 0.]])
        answer = linear_gaussian_state(model, [[2., 2.]], [1.])
        self.assertAlmostEqual(answer['final_mean'][0], 20 / 19)
        self.assertAlmostEqual(answer['final_covariance'][0][0], 9 / 19)

    def test_coupled_position_velocity_model_matches_a_two_step_analytic_update(self):
        model = state_model(transition=[[1., 1.], [0., 1.]], transition_offset=[0., 0.],
            observation=[[1., 0.]], initial_mean=[0., 0.], initial_covariance=[[1., 0.], [0., 1.]],
            process_covariance=[[0., 0.], [0., 0.]], process_measurement_covariance=[[0.], [0.]])
        answer = linear_gaussian_state(model, [[1.], [2.]], [1., 2.])
        self.assertAlmostEqual(answer['final_mean'][0], 5 / 3)
        self.assertAlmostEqual(answer['final_mean'][1], 2 / 3)
        self.assertAlmostEqual(answer['final_covariance'][0][0], 2 / 3)
        self.assertAlmostEqual(answer['final_covariance'][1][1], 1 / 3)


class ObservabilityTests(unittest.TestCase):
    def test_dynamic_position_sensor_observes_velocity_but_velocity_alone_does_not(self):
        answer = sensor_observability(sensor_model())
        self.assertEqual(answer['rank'], 2)
        self.assertEqual(answer['observability_status'], 'observable')
        self.assertEqual(answer['selected_sensor_indices'], [0])
        subsets = {tuple(row['sensor_indices']): row for row in answer['sensor_subsets']}
        self.assertEqual(subsets[(0,)]['rank'], 2)
        self.assertEqual(subsets[(1,)]['rank'], 1)

    def test_correlated_sensor_noise_is_used_in_information_matrix(self):
        model = sensor_model(transition=[[1.]], sensitivity=[[1.], [1.]],
            measurement_covariance=[[1., .8], [.8, 1.]], state_scales=[1.], horizon=1, sensor_budget=2)
        answer = sensor_observability(model)
        self.assertAlmostEqual(answer['selected_information'][0][0], 10 / 9)

    def test_missing_or_singular_noise_preserves_rank_but_not_weighted_recommendation(self):
        for covariance in (None, [[1., 1.], [1., 1.]]):
            with self.subTest(covariance=covariance):
                answer = sensor_observability(sensor_model(measurement_covariance=covariance))
                self.assertEqual(answer['rank'], 2)
                self.assertEqual(answer['status'], 'unresolved')
                self.assertIsNone(answer['selected_sensor_indices'])

    def test_rank_tolerance_and_declared_scaling_are_explicit_and_input_is_not_mutated(self):
        model = sensor_model(transition=[[1., 0.], [0., 1.]], sensitivity=[[1., 0.], [0., 1e-12]],
                             state_scales=[1., 1.], horizon=1)
        original = deepcopy(model)
        self.assertEqual(sensor_observability(model)['rank'], 1)
        self.assertEqual(model, original)
        model['state_scales'] = [1., 1e12]
        self.assertEqual(sensor_observability(model)['rank'], 2)

    def test_dimensions_budgets_and_nonnumeric_values_are_refused(self):
        for updates in ({'horizon': 0}, {'sensor_budget': 3}, {'state_scales': [1.]},
                        {'relative_rank_tolerance': 0.}, {'sensitivity': [[float('nan'), 0.]]}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                sensor_observability(sensor_model(**updates))

    def test_nonzero_information_cannot_underflow_to_an_apparent_full_rank_recommendation(self):
        model = sensor_model(transition=[[1.]], sensitivity=[[1e-200]], measurement_covariance=[[1.]],
                             state_scales=[1.], horizon=1, sensor_budget=1)
        with self.assertRaisesRegex(ValueError, 'underflow'):
            sensor_observability(model)

    def test_log_information_uses_whitened_singular_values_before_normal_equation_rounding(self):
        model = sensor_model(transition=[[1., 0.], [0., 1.]], sensitivity=[[1., 1.], [1., 1.00000001]],
                             measurement_covariance=[[1., 0.], [0., 1.]], state_scales=[1., 1.],
                             horizon=1, sensor_budget=2, relative_rank_tolerance=1e-12)
        answer = sensor_observability(model)
        self.assertEqual(answer['rank'], 2)
        self.assertEqual(answer['sensor_subsets'][0]['logdet_method'], 'twice_sum_log_whitened_singular_values')
        self.assertAlmostEqual(answer['sensor_subsets'][0]['logdet_information'], -36.8413615, places=5)


if __name__ == '__main__':
    unittest.main()
