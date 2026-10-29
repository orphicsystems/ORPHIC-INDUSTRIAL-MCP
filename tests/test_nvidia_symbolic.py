"""Actual PhysicsNeMo symbolic channel residual and independent flow checks."""
import importlib.util
import math
from pathlib import Path
import unittest

from polyforge.nvidia_worker import NvidiaWorker


ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / '.workers/nvidia/bin/python'


def channel_request(**changes):
    data = {'device': 'cpu', 'consistency_Pa_s_n': 100., 'flow_index': .5,
            'pressure_gradient_Pa_m': 1e6, 'half_gap_m': .001, 'points': 64}
    data.update(changes)
    return data


@unittest.skipUnless(WORKER.is_file(), 'Optional NVIDIA worker required; scripts/setup-nvidia.sh')
class NvidiaSymbolicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = NvidiaWorker(WORKER)
        cls.power = cls.worker.call('check_rheology_channel', channel_request(), timeout=180)
        cls.newtonian = cls.worker.call('check_rheology_channel', channel_request(flow_index=1.), timeout=180)
        cls.coarse = cls.worker.call('check_rheology_channel', channel_request(points=32), timeout=180)
        cls.lower_index = cls.worker.call('check_rheology_channel', channel_request(flow_index=.2, points=8), timeout=180)

    def test_actual_symbolic_power_law_residual(self):
        result = self.power
        self.assertEqual(result['status'], 'verified_equation_reference')
        self.assertEqual(result['backend'], 'NVIDIA PhysicsNeMo Sym')
        self.assertLess(result['validation']['max_relative_momentum_residual'], 1e-8)
        self.assertFalse(result['physical_qualification_established'])
        self.assertFalse(result['trained_model'])
        self.assertEqual(result['device'], 'cpu')
        self.assertEqual(result['calibration_status'], 'analytic_equation_reference_only')
        self.assertTrue(result['validation']['passed'])
        self.assertGreater(result['elapsed_s'], 0.)

    def test_newtonian_limit_is_the_classical_parabola_and_flux(self):
        result = self.newtonian
        self.assertEqual(result['status'], 'verified_equation_reference')
        mu, g, h = 100., 1e6, .001
        for y, velocity, gradient, viscosity in zip(result['y_m'], result['velocity_m_s'],
                                                   result['velocity_gradient_s_inverse'], result['apparent_viscosity_Pa_s']):
            self.assertAlmostEqual(velocity, g/(2.*mu)*(h*h-y*y), delta=1e-16)
            self.assertAlmostEqual(gradient, -g/mu*y, delta=1e-12)
            self.assertEqual(viscosity, mu)
        expected_flux = 2.*g*h**3/(3.*mu)
        self.assertAlmostEqual(result['flux']['analytic_m2_s'], expected_flux, delta=1e-19)
        self.assertAlmostEqual(result['flux']['relative_error'], 1./63**2, delta=1e-12)

    def test_half_index_limit_has_the_independent_cubic_flux(self):
        result = self.power
        g, k, h = 1e6, 100., .001
        expected_flux = g*g*h**4/(2.*k*k)
        expected_centreline = g*g*h**3/(3.*k*k)
        self.assertAlmostEqual(result['flux']['analytic_m2_s'], expected_flux, delta=1e-18)
        self.assertAlmostEqual(result['centreline_velocity_m_s'], expected_centreline, delta=1e-15)

    def test_pressure_force_balance_and_stress_signs_are_independent_of_index(self):
        for result in (self.power, self.newtonian, self.lower_index):
            with self.subTest(index=result['parameters']['flow_index']):
                for y, tau in zip(result['y_m'], result['shear_stress_Pa']):
                    self.assertAlmostEqual(tau, -1e6*y, delta=1e-8)
                left, right = result['shear_stress_Pa'][0], result['shear_stress_Pa'][-1]
                self.assertGreater(left, 0.)
                self.assertLess(right, 0.)
                self.assertAlmostEqual(left-right, 2.*1e6*.001, delta=1e-8)
                self.assertLess(result['validation']['force_balance_relative_error'], 1e-10)

    def test_wall_constraints_symmetry_and_centreline_exclusion(self):
        result = self.power
        self.assertEqual(result['velocity_m_s'][0], 0.)
        self.assertEqual(result['velocity_m_s'][-1], 0.)
        self.assertNotIn(0., result['y_m'])
        self.assertEqual(len(result['y_m']), 64)
        self.assertFalse(result['validation']['centreline_evaluated'])
        self.assertTrue(all(value >= 0. for value in result['velocity_m_s']))
        for u, other in zip(result['velocity_m_s'], reversed(result['velocity_m_s'])):
            self.assertAlmostEqual(u, other, delta=1e-15)
        self.assertGreater(result['apparent_viscosity_Pa_s'][31], result['apparent_viscosity_Pa_s'][0])
        for signed, magnitude in zip(result['velocity_gradient_s_inverse'], result['shear_rate_s_inverse']):
            self.assertEqual(abs(signed), magnitude)

    def test_flux_quadrature_refines_at_second_order(self):
        coarse = self.coarse['flux']['relative_error']
        fine = self.power['flux']['relative_error']
        self.assertGreater(coarse/fine, 3.8)
        self.assertLess(coarse/fine, 4.3)
        self.assertLess(fine, self.power['flux']['grid_tolerance'])
        self.assertLess(self.lower_index['flux']['relative_error'], self.lower_index['flux']['grid_tolerance'])

    def test_even_extreme_index_reference_is_finite_and_within_its_declared_tolerance(self):
        result = self.lower_index
        self.assertEqual(result['status'], 'verified_equation_reference')
        for key in ('velocity_m_s', 'shear_rate_s_inverse', 'shear_stress_Pa', 'momentum_residual_Pa_m'):
            self.assertTrue(all(math.isfinite(value) for value in result[key]))
        self.assertLess(result['validation']['max_relative_momentum_residual'], 1e-8)

    def test_explicit_unavailable_cuda_fails_without_cpu_substitution(self):
        if self.worker.call('probe', {}, timeout=180)['torch_cuda_available']:
            self.skipTest('This negative request requires a CPU-only host')
        with self.assertRaisesRegex(ValueError, 'CUDA was requested'):
            self.worker.call('check_rheology_channel', channel_request(device='cuda'), timeout=180)


class NvidiaSymbolicValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'workers/nvidia/polyforge_nvidia_worker/symbolic_rheology.py'
        spec = importlib.util.spec_from_file_location('channel_reference_validation', path)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def test_unknown_equations_commands_and_nonfinite_parameters_are_rejected(self):
        for mutation in ({'equation': 'caller expression'}, {'command': 'echo caller'},
                         {'consistency_Pa_s_n': float('nan')}, {'flow_index': True},
                         {'pressure_gradient_Pa_m': float('inf')}, {'device': 'auto'}):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.module.check_channel(channel_request(**mutation))

    def test_positive_domain_and_index_bounds_are_enforced(self):
        for mutation in ({'consistency_Pa_s_n': 0.}, {'flow_index': .199}, {'flow_index': 1.001},
                         {'pressure_gradient_Pa_m': 0.}, {'half_gap_m': 0.}, {'half_gap_m': .11}):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.module.check_channel(channel_request(**mutation))

    def test_odd_unbounded_or_nonnumeric_point_counts_are_rejected(self):
        for points in (7, 9, 257, 64., True, None):
            with self.subTest(points=points), self.assertRaisesRegex(ValueError, 'even integer'):
                self.module.check_channel(channel_request(points=points))

    def test_unbounded_derived_shear_or_velocity_is_rejected_before_library_import(self):
        with self.assertRaisesRegex(ValueError, 'Derived channel'):
            self.module.check_channel(channel_request(consistency_Pa_s_n=1e-6, flow_index=.2,
                                                     pressure_gradient_Pa_m=1e12, half_gap_m=.1))

    def test_parameters_must_be_explicit(self):
        with self.assertRaisesRegex(ValueError, 'finite numeric'):
            self.module.check_channel({})


if __name__ == '__main__':
    unittest.main()
