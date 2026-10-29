"""Independent analytic checks for declared joint measurement uncertainty."""
from copy import deepcopy
import math
from random import Random
import unittest

from polyforge.measurement_math import (affine_calibration, linear_combination, propagate_covariance,
                                       residual_comparison, validate_covariance)


class CovarianceContractTests(unittest.TestCase):
    def test_unknown_is_not_independence_or_zero(self):
        self.assertIsNone(validate_covariance(None, 2))
        result = propagate_covariance([[1, -1]], None)
        self.assertEqual(result['status'], 'unresolved')
        for key in ('covariance', 'standard_uncertainties', 'budgets'):
            self.assertIsNone(result[key])

    def test_exact_decimal_singular_psd_is_retained_without_jitter(self):
        covariance = [[.1, .1], [.1, .1]]
        original = deepcopy(covariance)
        self.assertEqual(validate_covariance(covariance, 2), covariance)
        self.assertEqual(covariance, original)
        self.assertEqual(propagate_covariance([[1, -1]], covariance)['covariance'], [[0.]])

    def test_zero_variance_requires_zero_correlations(self):
        self.assertEqual(validate_covariance([[0, 0], [0, 1]], 2), [[0, 0], [0, 1]])
        with self.assertRaises(ValueError):
            validate_covariance([[0, 1e-200], [1e-200, 1]], 2)

    def test_small_indefinite_and_asymmetric_matrices_are_not_repaired(self):
        for covariance in ([[1e-100, 1.000000000000001e-100],
                            [1.000000000000001e-100, 1e-100]],
                           [[1., 1e-100], [0., 1.]],
                           [[-1e-300, 0.], [0., 1.]]):
            with self.subTest(covariance=covariance), self.assertRaises(ValueError):
                validate_covariance(covariance, 2)

    def test_square_matrix_and_axis_budget_are_required(self):
        for covariance, dimension in [([], 0), ([[1]], True), ([[1]], 17),
                                      ([[1]], 2), ([[1, 0], [0]], 2),
                                      (([1],), 1), ([['1']], 1)]:
            with self.subTest(covariance=covariance, dimension=dimension), self.assertRaises(ValueError):
                validate_covariance(covariance, dimension)

    def test_nonfinite_bool_and_excessive_numbers_are_refused(self):
        for value in (True, float('nan'), float('inf'), -float('inf'), 10 ** 151):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_covariance([[value]], 1)

    def test_tiny_positive_variance_remains_positive(self):
        result = propagate_covariance([[1]], [[1e-300]])
        self.assertEqual(result['covariance'], [[1e-300]])
        self.assertEqual(result['standard_uncertainties'], [1e-150])


class PropagationTests(unittest.TestCase):
    def test_correlated_outputs_and_signed_cross_terms_match_analytic_result(self):
        # Var(2x-y)=4*4+9-4*1=21; Var(x+y)=4+9+2=15;
        # Cov(2x-y,x+y)=2*(4+1)-(1+9)=0.
        result = propagate_covariance([[2, -1], [1, 1]], [[4, 1], [1, 9]])
        self.assertEqual(result['covariance'], [[21., 0.], [0., 15.]])
        self.assertEqual(result['standard_uncertainties'], [math.sqrt(21), math.sqrt(15)])
        self.assertEqual(result['status'], 'computed')
        budget = result['budgets'][0]
        self.assertEqual(budget['diagonal_terms'], [16., 9.])
        self.assertEqual(budget['cross_terms'], [{'i': 0, 'j': 1, 'value': -4.}])
        self.assertEqual(budget['total_variance'], 21.)

    def test_perfect_correlation_can_cancel_without_erasing_signed_budget(self):
        result = propagate_covariance([[3, -2]], [[4, 6], [6, 9]])
        self.assertEqual(result['covariance'], [[0.]])
        self.assertEqual(result['standard_uncertainties'], [0.])
        self.assertEqual(result['budgets'][0]['diagonal_terms'], [36., 36.])
        self.assertEqual(result['budgets'][0]['cross_terms'][0]['value'], -72.)

    def test_zero_jacobian_with_unknown_covariance_remains_unknown(self):
        result = propagate_covariance([[0, 0]], None)
        self.assertIsNone(result['covariance'])
        self.assertEqual(result['status'], 'unresolved')

    def test_known_covariance_and_identity_preserve_input_order(self):
        covariance = [[4, 1, -1], [1, 9, 0], [-1, 0, 16]]
        result = propagate_covariance([[0, 0, 1], [1, 0, 0]], covariance)
        self.assertEqual(result['covariance'], [[16., -1.], [-1., 4.]])

    def test_bad_jacobian_is_refused_even_when_covariance_unknown(self):
        for jacobian in ([], [[]], [[1], [1, 2]], [[True]], [[None]],
                         [[float('nan')]], [[1] for _ in range(17)], [[1] * 17]):
            with self.subTest(jacobian=jacobian), self.assertRaises(ValueError):
                propagate_covariance(jacobian, None)

    def test_nonzero_output_or_budget_underflow_is_refused(self):
        for jacobian, covariance in [([[1e-20]], [[1e-300]]),
                                      ([[1e-150, 1]], [[1e-100, 0], [0, 1]])]:
            with self.subTest(jacobian=jacobian), self.assertRaises(ValueError):
                propagate_covariance(jacobian, covariance)

    def test_numeric_output_overflow_is_refused(self):
        with self.assertRaises(ValueError):
            propagate_covariance([[1e150]], [[1e150]])

    def test_linear_combination_uses_exact_declared_decimal_mean(self):
        result = linear_combination([.1, .2], [[1, 1], [2, -1]], [.3, 0], [[1, 0], [0, 4]])
        self.assertEqual(result['values'], [.6, 0.])
        self.assertEqual(result['jacobian'], [[1, 1], [2, -1]])
        self.assertEqual(result['covariance'], [[5., -2.], [-2., 8.]])

    def test_linear_combination_masks_only_means_that_depend_on_missing_input(self):
        result = linear_combination([None, 3], [[1, 0], [0, 2], [0, 0]], [1, 1, 7], [[1, 0], [0, 4]])
        self.assertEqual(result['values'], [None, 7., 7.])
        self.assertEqual(result['covariance'], [[1., 0., 0.], [0., 16., 0.], [0., 0., 0.]])
        self.assertEqual(result['status'], 'unresolved')

    def test_linear_combination_offset_and_input_dimensions_are_required(self):
        for values, matrix, offset in [([1], [[1, 0]], [0]), ([1], [[1]], []),
                                       ([1], [[1]], [None]), ([True], [[1]], [0])]:
            with self.subTest(values=values, offset=offset), self.assertRaises(ValueError):
                linear_combination(values, matrix, offset, None)

    def test_full_axis_budget_matches_independent_latent_factor_construction(self):
        # Independent unit-variance latent sources have C=B B^T. Transforming
        # their loadings first gives the independent oracle (A B)(A B)^T.
        random = Random(20261029)
        for dimension in (1, 2, 8, 16):
            basis = [[random.randint(-5, 5) for _ in range(dimension)] for _ in range(dimension)]
            covariance = [[sum(basis[i][k] * basis[j][k] for k in range(dimension))
                           for j in range(dimension)] for i in range(dimension)]
            matrix = [[random.randint(-3, 3) for _ in range(dimension)] for _ in range(dimension)]
            transformed = [[sum(matrix[i][k] * basis[k][j] for k in range(dimension))
                            for j in range(dimension)] for i in range(dimension)]
            expected = [[sum(transformed[i][k] * transformed[j][k] for k in range(dimension))
                         for j in range(dimension)] for i in range(dimension)]
            with self.subTest(dimension=dimension):
                self.assertEqual(propagate_covariance(matrix, covariance)['covariance'], expected)


class CalibrationAndResidualTests(unittest.TestCase):
    def test_calibration_first_order_full_joint_cross_terms(self):
        result = affine_calibration(10, 2, 1, [[4, .1, -.25], [.1, .04, 0], [-.25, 0, .25]])
        self.assertEqual(result['values'], [21.])
        self.assertEqual(result['jacobian'], [[2, 10, 1]])
        self.assertEqual(result['covariance'], [[23.25]])
        self.assertEqual(result['budgets'][0]['diagonal_terms'], [16., 4., .25])
        self.assertEqual([row['value'] for row in result['budgets'][0]['cross_terms']], [4., -1., 0.])
        self.assertEqual(result['uncertainty_method'], 'first_order_supplied_joint_covariance')

    def test_calibration_unknown_covariance_keeps_known_nominal(self):
        result = affine_calibration(10, 2, 1, None)
        self.assertEqual(result['values'], [21.])
        self.assertIsNone(result['covariance'])
        self.assertEqual(result['status'], 'unresolved')

    def test_unknown_raw_or_gain_keeps_nullable_jacobian_and_unknown_propagation(self):
        covariance = [[1, 0, 0], [0, .1, 0], [0, 0, .1]]
        for raw, gain, expected in [(None, 2, [2, None, 1]), (10, None, [None, 10, 1])]:
            with self.subTest(raw=raw, gain=gain):
                result = affine_calibration(raw, gain, 1, covariance)
                self.assertEqual(result['values'], [None])
                self.assertEqual(result['jacobian'], [expected])
                self.assertIsNone(result['covariance'])
                self.assertEqual(result['status'], 'unresolved')

    def test_unknown_offset_still_allows_uncertainty_but_not_nominal(self):
        result = affine_calibration(10, 2, None, [[1, 0, 0], [0, 0, 0], [0, 0, 1]])
        self.assertEqual(result['values'], [None])
        self.assertEqual(result['covariance'], [[5.]])
        self.assertEqual(result['status'], 'unresolved')

    def test_unknown_mean_cannot_hide_invalid_joint_covariance(self):
        with self.assertRaises(ValueError):
            affine_calibration(None, 2, 1, [[-1, 0, 0], [0, 1, 0], [0, 0, 1]])

    def test_calibration_mean_product_underflow_is_refused(self):
        # Preserve a nonzero exact result rather than reporting zero.
        with self.assertRaises(ValueError):
            affine_calibration(5e-324, .1, 0, None)

    def test_residual_covariance_includes_observed_prediction_cross_correlation(self):
        # Observed-predicted uncertainty is 4+9-2*1=11, not 13.
        result = residual_comparison([10], [8], [[4, 1], [1, 9]])
        self.assertEqual(result['values'], [2.])
        self.assertEqual(result['jacobian'], [[1, -1]])
        self.assertEqual(result['covariance'], [[11.]])
        self.assertEqual(result['budgets'][0]['cross_terms'][0]['value'], -2.)

    def test_residual_vector_has_full_cross_output_covariance(self):
        covariance = [[4, 1, 1, 0], [1, 9, 0, 2], [1, 0, 4, 1], [0, 2, 1, 9]]
        result = residual_comparison([10, 20], [8, 21], covariance)
        self.assertEqual(result['values'], [2., -1.])
        self.assertEqual(result['covariance'], [[6., 2.], [2., 14.]])

    def test_missing_residual_means_do_not_hide_computable_covariance(self):
        result = residual_comparison([None], [8], [[4, 1], [1, 9]])
        self.assertEqual(result['values'], [None])
        self.assertEqual(result['covariance'], [[11.]])
        self.assertEqual(result['status'], 'unresolved')

    def test_residual_lengths_and_joint_budget_are_explicit(self):
        for observed, predicted in [([], []), ([1], [1, 2]), ([1] * 9, [1] * 9), ((1,), [1])]:
            with self.subTest(observed=observed), self.assertRaises(ValueError):
                residual_comparison(observed, predicted, None)

    def test_nonfinite_and_bool_nominal_values_are_refused(self):
        for value in (True, float('nan'), float('inf'), '1'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                affine_calibration(value, 2, 1, None)
            with self.subTest(residual=value), self.assertRaises(ValueError):
                residual_comparison([value], [1], None)


if __name__ == '__main__':
    unittest.main()
