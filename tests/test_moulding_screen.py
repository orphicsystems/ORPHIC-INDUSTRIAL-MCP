"""Independent slit-flow references and plane-slab limits, in explicit SI units."""
from copy import deepcopy
import json
import math
import unittest

from polyforge.moulding_screen import screen


def inputs(**changes):
    data = {'length_m': .1, 'width_m': .02, 'gap_m': .001, 'shot_volume_m3': 1e-5,
        'fill_time_s': 10., 'viscosity_Pa_s': 10., 'density_kg_m3': 1000., 'pressure_allowance_Pa': 1e6,
        'melt_temperature_K': 500., 'mould_temperature_K': 300., 'ejection_temperature_K': 350.,
        'thermal_diffusivity_m2_s': 1e-7, 'max_cooling_time_s': 3.}
    data.update(changes)
    return data


class MouldingScreenTests(unittest.TestCase):
    def test_pressure_and_shear_match_independent_parabolic_velocity_reference(self):
        result = screen(inputs())
        metrics = result['metrics']
        # A 600kPa drop along 0.1m gives the independently specified velocity
        # u(y)=G/(2*eta)*(H^2-y^2), H=0.5mm. Integrate by Simpson's rule.
        samples = 1000
        half_gap = .0005
        gradient = 6e6
        dy = 2 * half_gap / samples
        velocity = lambda y: gradient / 20. * (half_gap**2 - y*y)
        ordinates = [velocity(-half_gap + i * dy) for i in range(samples + 1)]
        integral = dy / 3 * (ordinates[0] + ordinates[-1] +
            4 * sum(ordinates[1:-1:2]) + 2 * sum(ordinates[2:-1:2]))
        self.assertAlmostEqual(integral * .02, metrics['flow_rate_m3_s'], places=16)
        self.assertAlmostEqual(metrics['pressure_drop_Pa'], 600000., places=7)
        self.assertAlmostEqual(metrics['mean_velocity_m_s'], .05, places=14)
        self.assertAlmostEqual(metrics['wall_shear_rate_s1'], 300., places=10)
        self.assertEqual(result['status'], 'within_declared_screen')

    def test_reynolds_uses_declared_twice_gap_hydraulic_diameter(self):
        result = screen(inputs())
        self.assertAlmostEqual(result['metrics']['reynolds_number'], .01, places=14)
        self.assertEqual(result['metric_units']['pressure_drop_Pa'], 'Pa')
        self.assertEqual(result['metric_units']['cooling_time_s'], 's')
        self.assertTrue(any('Dh=2*h' in assumption for assumption in result['assumptions']))

    def test_cooling_recovers_time_from_independent_full_slab_fourier_series(self):
        # Full centre-temperature series for a slab at Fo=.2, rather than the
        # logarithmic one-mode inverse implemented by the screen.
        theta = 4 / math.pi * sum((-1.)**k / (2*k + 1) * math.exp(-(2*k + 1)**2 * math.pi**2 * .2) for k in range(16))
        ejection = 300 + 200 * theta
        result = screen(inputs(ejection_temperature_K=ejection))
        self.assertAlmostEqual(result['metrics']['cooling_time_s'], 2., delta=1e-6)
        self.assertAlmostEqual(result['metrics']['fourier_number'], .2, delta=1e-7)
        self.assertEqual(result['checks']['cooling_approximation']['status'], 'within')

    def test_gap_scaling_changes_pressure_by_eighth_and_cooling_by_four(self):
        first = screen(inputs())['metrics']
        doubled = screen(inputs(gap_m=.002))
        second = doubled['metrics']
        self.assertAlmostEqual(second['pressure_drop_Pa'] / first['pressure_drop_Pa'], 1/8, places=14)
        self.assertAlmostEqual(second['wall_shear_rate_s1'] / first['wall_shear_rate_s1'], 1/4, places=14)
        self.assertAlmostEqual(second['cooling_time_s'] / first['cooling_time_s'], 4., places=14)
        self.assertAlmostEqual(second['reynolds_number'], first['reynolds_number'], places=14)
        self.assertEqual(doubled['checks']['slit_geometry']['value'], 10.)

    def test_length_and_fill_time_scaling_do_not_change_independent_cooling(self):
        original = screen(inputs())['metrics']
        longer = screen(inputs(length_m=.2))['metrics']
        slower = screen(inputs(fill_time_s=20))['metrics']
        self.assertAlmostEqual(longer['pressure_drop_Pa'] / original['pressure_drop_Pa'], 2.)
        self.assertAlmostEqual(slower['pressure_drop_Pa'] / original['pressure_drop_Pa'], .5)
        self.assertEqual(longer['cooling_time_s'], original['cooling_time_s'])
        self.assertEqual(slower['cooling_time_s'], original['cooling_time_s'])

    def test_both_bounds_are_evaluated_with_independent_pass_and_fail_results(self):
        pressure = screen(inputs(pressure_allowance_Pa=500000))
        self.assertEqual(pressure['status'], 'outside_declared_screen')
        self.assertEqual(pressure['checks']['pressure_allowance']['status'], 'outside')
        self.assertEqual(pressure['checks']['cooling_time']['status'], 'within')
        cooling = screen(inputs(max_cooling_time_s=1))
        self.assertEqual(cooling['checks']['pressure_allowance']['status'], 'within')
        self.assertEqual(cooling['checks']['cooling_time']['status'], 'outside')
        self.assertEqual(cooling['status'], 'outside_declared_screen')

    def test_pressure_cannot_pass_outside_wide_slit_or_creeping_regimes(self):
        for changes, check in (({'width_m': .009}, 'slit_geometry'), ({'viscosity_Pa_s': .01}, 'creeping_flow')):
            result = screen(inputs(**changes))
            with self.subTest(changes=changes):
                self.assertEqual(result['checks'][check]['status'], 'inapplicable')
                self.assertEqual(result['checks']['pressure_allowance']['status'], 'unresolved')
                self.assertEqual(result['status'], 'unresolved_screen')
                self.assertIsNotNone(result['metrics']['pressure_drop_Pa'])

    def test_unknown_density_preserves_pressure_estimate_but_not_its_regime(self):
        result = screen(inputs(density_kg_m3=None))
        self.assertIsNone(result['metrics']['reynolds_number'])
        self.assertIsNotNone(result['metrics']['pressure_drop_Pa'])
        self.assertEqual(result['checks']['pressure_allowance']['status'], 'unresolved')
        self.assertEqual(result['checks']['cooling_time']['status'], 'within')
        self.assertEqual(result['status'], 'unresolved_screen')

    def test_early_ejection_and_wrong_temperature_order_remain_unresolved(self):
        for temperature in (490., 500., 300., 290., None):
            result = screen(inputs(ejection_temperature_K=temperature))
            with self.subTest(temperature=temperature):
                self.assertEqual(result['checks']['cooling_time']['status'], 'unresolved')
                self.assertEqual(result['checks']['pressure_allowance']['status'], 'within')
                self.assertEqual(result['status'], 'unresolved_screen')
        early = screen(inputs(ejection_temperature_K=490.))
        self.assertIsNotNone(early['metrics']['cooling_time_s'])
        self.assertLess(early['metrics']['fourier_number'], .1)
        self.assertFalse(early['checks']['cooling_approximation']['applicable'])

    def test_unknowns_are_not_zeroes_or_invented_defaults(self):
        result = screen({key: None for key in inputs()})
        self.assertTrue(all(value is None for value in result['metrics'].values()))
        self.assertTrue(all(check['status'] == 'unresolved' for check in result['checks'].values()))
        self.assertEqual(result['status'], 'unresolved_screen')
        json.dumps(result, allow_nan=False)

    def test_zero_allowances_are_known_failures_even_with_other_unknowns(self):
        result = screen(inputs(density_kg_m3=None, max_cooling_time_s=0))
        self.assertEqual(result['checks']['pressure_allowance']['status'], 'unresolved')
        self.assertEqual(result['checks']['cooling_time']['status'], 'outside')
        self.assertEqual(result['status'], 'outside_declared_screen')
        self.assertEqual(screen(inputs(pressure_allowance_Pa=0))['checks']['pressure_allowance']['status'], 'outside')

    def test_overflowing_pressure_does_not_discard_cooling(self):
        result = screen(inputs(viscosity_Pa_s=1e308))
        self.assertIsNone(result['metrics']['pressure_drop_Pa'])
        self.assertEqual(result['diagnostics']['pressure_drop_Pa']['status'], 'unresolved')
        self.assertEqual(result['checks']['pressure_allowance']['status'], 'unresolved')
        self.assertEqual(result['checks']['cooling_time']['status'], 'within')
        self.assertEqual(result['status'], 'unresolved_screen')
        json.dumps(result, allow_nan=False)

    def test_flow_overflow_and_gap_underflow_are_explicit_finite_json(self):
        for changes in ({'shot_volume_m3': 1e308, 'fill_time_s': 1e-308}, {'gap_m': 1e-300}):
            result = screen(inputs(**changes))
            with self.subTest(changes=changes):
                self.assertEqual(result['status'], 'unresolved_screen')
                self.assertTrue(any(item['reasons'] == ['numerical_overflow_underflow_or_division'] for item in result['diagnostics'].values()))
                json.dumps(result, allow_nan=False)

    def test_each_key_is_explicit_and_si_contract_rejects_units_or_extra_fields(self):
        missing = inputs(); missing.pop('density_kg_m3')
        for request in (missing, dict(inputs(), length_unit='mm'), [], None):
            with self.subTest(request=type(request).__name__), self.assertRaises(ValueError):
                screen(request)

    def test_bad_numeric_inputs_reject_before_any_calculation(self):
        for key, value in (('gap_m', 0), ('density_kg_m3', -1), ('viscosity_Pa_s', True),
                           ('length_m', '0.1'), ('fill_time_s', math.inf), ('melt_temperature_K', math.nan),
                           ('pressure_allowance_Pa', -1), ('max_cooling_time_s', -1), ('shot_volume_m3', 10**1000)):
            with self.subTest(key=key, value=type(value).__name__), self.assertRaises(ValueError):
                screen(inputs(**{key: value}))

    def test_pure_screen_preserves_input_and_never_establishes_production_or_calibration(self):
        request = inputs(); original = deepcopy(request)
        result = screen(request)
        self.assertEqual(request, original)
        self.assertEqual(result['schema'], 'polyforge.moulding_screen/0.1')
        for key in ('fill_solver_executed', 'certified_filling_established', 'packing_or_warpage_established',
                    'material_calibration_established', 'production_authorized', 'machine_write_enabled'):
            self.assertIs(result[key], False)
        self.assertTrue(result['assumptions'])
        self.assertTrue(result['limitations'])


if __name__ == '__main__':
    unittest.main()
