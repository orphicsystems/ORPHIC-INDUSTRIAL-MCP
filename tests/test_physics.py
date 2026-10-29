import copy
import math
import tempfile
import unittest
from pathlib import Path

from polyforge.ledger import Ledger
from polyforge.physics import Physics, PARAMETERS, OPERATIONS


def q(value, unit):
    return {'value': value, 'unit': unit}


def bounds(low, high, unit):
    return {'min': q(low, unit), 'max': q(high, unit)}


class PhysicsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = Ledger(Path(self.temp.name) / 'physics.sqlite3')
        self.physics = Physics(self.ledger)
        self.source = self.ledger.append('source', {'title': 'Fictional analytical test parameters', 'nature': 'synthetic', 'permitted_uses': ['research']})

    def card(self, kind, **changes):
        params = {
            'cross_wlf': {'D1': 1000, 'A1': 10, 'A2': 100, 'Tref': 400, 'tau_star': 10000, 'n': .5},
            'tait': {'b1': .001, 'b2': 1e-6, 'b3': 1e8, 'b4': .001, 'C': .1, 'Tref': 400},
            'lumped_thermal': {'rho': 1000, 'cp': 1000, 'h': 100, 'area': .01, 'volume': .0001},
            'kamal_sourour': {'A1': .01, 'E1': 0, 'A2': 0, 'E2': 0, 'm': 1, 'n': 1},
            'uniform_stretch': {},
        }
        domains = {
            'cross_wlf': {'temperature': bounds(350, 500, 'K'), 'shear_rate': bounds(0, 10000, '1/s')},
            'tait': {'temperature': bounds(300, 500, 'K'), 'pressure': bounds(0, 1e8, 'Pa')},
            'lumped_thermal': {'temperature': bounds(250, 500, 'K')},
            'kamal_sourour': {'temperature': bounds(250, 500, 'K'), 'alpha': bounds(0, 1, '1')},
            'uniform_stretch': {'lambda_axial': bounds(.5, 10, '1'), 'lambda_hoop': bounds(.5, 10, '1'), 'density_ratio': bounds(.5, 2, '1')},
        }
        result = {'name': 'Analytical test only', 'model_type': kind,
                  'parameters': {k: q(v, PARAMETERS[kind][k]) for k, v in params[kind].items()},
                  'domain': domains[kind], 'assumptions': ['Fictional parameters for software checks only'],
                  'source_ids': [self.source['id']], 'nature': 'synthetic'}
        if kind == 'tait':
            result['phase'] = 'single_phase_melt'
        result.update(changes)
        return result

    def model(self, kind, **changes):
        return self.physics.record('physics_model', self.card(kind, **changes))

    def run_op(self, op, model, **data):
        return self.physics.operate(op, {'model_id': model['id'], **data})

    def test_registered_operations(self):
        self.assertEqual(len(OPERATIONS), 5)

    def test_viscosity_zero_shear_is_eta0_for_n_less_than_one(self):
        model = self.model('cross_wlf')
        result = self.run_op('evaluate_viscosity', model, temperature=q(400, 'K'), shear_rate=q(0, '1/s'))['result']
        self.assertEqual(result['viscosity'], q(1000, 'Pa*s'))
        self.assertEqual(result['qualification'], 'NOT_QUALIFIED')
        self.assertEqual(result['nature'], 'synthetic')

    def test_viscosity_known_nonzero_shear(self):
        model = self.model('cross_wlf')
        result = self.run_op('evaluate_viscosity', model, temperature=q(400, 'K'), shear_rate=q(10, '1/s'))['result']
        self.assertEqual(result['viscosity'], q(500, 'Pa*s'))

    def test_exact_n_one_equation_is_explicit(self):
        card = self.card('cross_wlf')
        card['parameters']['n'] = q(1, '1')
        model = self.physics.record('physics_model', card)
        result = self.run_op('evaluate_viscosity', model, temperature=q(400, 'K'), shear_rate=q(0, '1/s'))['result']
        self.assertEqual(result['viscosity'], q(500, 'Pa*s'))
        self.assertIn('n=1', str(result['limitations']))

    def test_wlf_temperature_dependence(self):
        model = self.model('cross_wlf')
        result = self.run_op('evaluate_viscosity', model, temperature=q(450, 'K'), shear_rate=q(0, '1/s'))['result']
        self.assertAlmostEqual(result['viscosity']['value'], 1000 * math.exp(-10 * 50 / 150))

    def test_wlf_denominator_cannot_cross_domain(self):
        card = self.card('cross_wlf')
        card['domain']['temperature']['min'] = q(250, 'K')
        with self.assertRaisesRegex(ValueError, 'denominator'):
            self.physics.record('physics_model', card)

    def test_wlf_invalid_n(self):
        for n in (0, -1, 1.1):
            card = self.card('cross_wlf')
            card['parameters']['n'] = q(n, '1')
            with self.subTest(n=n), self.assertRaises(ValueError):
                self.physics.record('physics_model', card)

    def test_out_of_domain_and_wrong_units_never_append_results(self):
        model = self.model('cross_wlf')
        for temp in (q(500.01, 'K'), q(150, 'C')):
            before = len(self.ledger.list())
            with self.assertRaises(ValueError):
                self.run_op('evaluate_viscosity', model, temperature=temp, shear_rate=q(1, '1/s'))
            self.assertEqual(len(self.ledger.list()), before)

    def test_viscosity_overflow_fails_without_nan(self):
        card = self.card('cross_wlf')
        card['parameters']['A1'] = q(1e6, '1')
        model = self.physics.record('physics_model', card)
        with self.assertRaisesRegex(ValueError, 'overflow'):
            self.run_op('evaluate_viscosity', model, temperature=q(350, 'K'), shear_rate=q(1, '1/s'))

    def test_tait_zero_pressure_limit(self):
        model = self.model('tait')
        result = self.run_op('evaluate_pvt', model, temperature=q(450, 'K'), pressure=q(0, 'Pa'))['result']
        self.assertAlmostEqual(result['specific_volume']['value'], .00105)
        self.assertAlmostEqual(result['density']['value'], 1 / .00105)

    def test_tait_known_compression(self):
        model = self.model('tait')
        result = self.run_op('evaluate_pvt', model, temperature=q(400, 'K'), pressure=q(1e8, 'Pa'))['result']
        self.assertAlmostEqual(result['specific_volume']['value'], .001 * (1 - .1 * math.log(2)))

    def test_tait_phase_change_is_unsupported(self):
        for phase in ('crystallization', None):
            with self.subTest(phase=phase), self.assertRaisesRegex(ValueError, 'phase'):
                self.model('tait', phase=phase)

    def test_tait_impossible_volume_rejected(self):
        card = self.card('tait')
        card['parameters']['C'] = q(10, '1')
        model = self.physics.record('physics_model', card)
        with self.assertRaisesRegex(ValueError, 'nonpositive'):
            self.run_op('evaluate_pvt', model, temperature=q(400, 'K'), pressure=q(1e8, 'Pa'))

    def test_lumped_heating_analytic_time_constant(self):
        model = self.model('lumped_thermal')
        result = self.run_op('simulate_thermal_history', model, initial_temperature=q(300, 'K'),
                             segments=[{'temperature': q(400, 'K'), 'duration': q(100, 's')}])['result']
        self.assertEqual(result['time_constant'], q(100, 's'))
        self.assertAlmostEqual(result['final_temperature']['value'], 400 - 100 / math.e)
        self.assertIn('Biot', str(result['limitations']))

    def test_lumped_piecewise_cooling_and_constant_boundary(self):
        model = self.model('lumped_thermal')
        result = self.run_op('simulate_thermal_history', model, initial_temperature=q(400, 'K'),
                             segments=[{'temperature': q(400, 'K'), 'duration': q(10, 's')},
                                       {'temperature': q(300, 'K'), 'duration': q(10000, 's')}])['result']
        self.assertEqual(result['history'][1]['temperature'], q(400, 'K'))
        self.assertAlmostEqual(result['final_temperature']['value'], 300)

    def test_lumped_nonpositive_geometry_is_invalid(self):
        card = self.card('lumped_thermal')
        card['parameters']['volume'] = q(0, 'm3')
        with self.assertRaises(ValueError):
            self.physics.record('physics_model', card)

    def test_cure_first_order_analytical_limit(self):
        model = self.model('kamal_sourour')
        result = self.run_op('simulate_cure_kinetics', model, initial_alpha=q(0, '1'), dt=q(1, 's'),
                             segments=[{'temperature': q(350, 'K'), 'duration': q(100, 's')}])['result']
        self.assertAlmostEqual(result['final_alpha_state']['value'], 1 - math.exp(-1), places=10)
        self.assertEqual(result['status'], 'evaluated')
        self.assertLess(result['diagnostics']['coarse_fine_max_alpha_difference'], 1e-9)
        self.assertIn('not measured', str(result['limitations']))

    def test_cure_initial_full_state_remains_full(self):
        model = self.model('kamal_sourour')
        result = self.run_op('simulate_cure_kinetics', model, initial_alpha=q(1, '1'), dt=q(1, 's'),
                             segments=[{'temperature': q(350, 'K'), 'duration': q(100, 's')}])['result']
        self.assertEqual(result['final_alpha_state'], q(1, '1'))

    def test_cure_arrhenius_explicit_temperature_history(self):
        card = self.card('kamal_sourour')
        card['parameters']['A1'] = q(1, '1/s')
        card['parameters']['E1'] = q(10000, 'J/mol')
        model = self.physics.record('physics_model', card)
        result = self.run_op('simulate_cure_kinetics', model, initial_alpha=q(0, '1'), dt=q(.1, 's'),
                             segments=[{'temperature': q(300, 'K'), 'duration': q(10, 's')},
                                       {'temperature': q(400, 'K'), 'duration': q(10, 's')}])['result']
        dose = 10 * math.exp(-10000 / (8.31446261815324 * 300)) + 10 * math.exp(-10000 / (8.31446261815324 * 400))
        self.assertAlmostEqual(result['final_alpha_state']['value'], 1 - math.exp(-dose), places=10)

    def test_cure_bad_dt_budget_and_negative_domain_rejected(self):
        model = self.model('kamal_sourour')
        for dt in (0, 61, 1e-10):
            with self.subTest(dt=dt), self.assertRaises(ValueError):
                self.run_op('simulate_cure_kinetics', model, initial_alpha=q(0, '1'), dt=q(dt, 's'),
                            segments=[{'temperature': q(350, 'K'), 'duration': q(100, 's')}])

    def test_cure_stiff_large_step_is_flagged(self):
        card = self.card('kamal_sourour')
        card['parameters']['A1'] = q(100, '1/s')
        model = self.physics.record('physics_model', card)
        result = self.run_op('simulate_cure_kinetics', model, initial_alpha=q(0, '1'), dt=q(1, 's'),
                             segments=[{'temperature': q(350, 'K'), 'duration': q(2, 's')}])['result']
        self.assertEqual(result['status'], 'numerical_review_required')
        self.assertGreater(result['diagnostics']['boundary_projection_steps'], 0)

    def test_cure_invalid_n_or_zero_prefactors(self):
        for params in ({'n': q(0, '1')}, {'A1': q(0, '1/s'), 'A2': q(0, '1/s')}):
            card = self.card('kamal_sourour')
            card['parameters'].update(params)
            with self.assertRaises(ValueError):
                self.physics.record('physics_model', card)

    def test_uniform_stretch_mass_conservation(self):
        model = self.model('uniform_stretch')
        result = self.run_op('estimate_stretch_thickness', model, initial_thickness=q(.004, 'm'),
                             lambda_axial=q(2, '1'), lambda_hoop=q(4, '1'), density_ratio=q(1, '1'))['result']
        self.assertEqual(result['final_thickness'], q(.0005, 'm'))
        self.assertAlmostEqual(result['final_thickness']['value'] * 2 * 4, .004)
        self.assertIn('not a blow', str(result['limitations']))

    def test_stretch_explicit_density_ratio(self):
        model = self.model('uniform_stretch')
        result = self.run_op('estimate_stretch_thickness', model, initial_thickness=q(.004, 'm'),
                             lambda_axial=q(2, '1'), lambda_hoop=q(4, '1'), density_ratio=q(1.2, '1'))['result']
        self.assertEqual(result['final_thickness'], q(.0006, 'm'))
        with self.assertRaises(ValueError):
            self.run_op('estimate_stretch_thickness', model, initial_thickness=q(.004, 'm'), lambda_axial=q(2, '1'), lambda_hoop=q(4, '1'))

    def test_models_require_evidence_and_explicit_assumptions(self):
        for changes in ({'source_ids': []}, {'source_ids': ['source:missing']}, {'assumptions': []}, {'nature': 'physical'}, {'parameters': {}}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.model('cross_wlf', **changes)

    def test_wrong_evidence_record_type_rejected(self):
        model = self.model('cross_wlf')
        with self.assertRaisesRegex(ValueError, 'source or observation'):
            self.model('cross_wlf', source_ids=[model['id']])

    def test_synthetic_source_cannot_be_promoted_to_prediction(self):
        model = self.model('cross_wlf', nature='prediction', qualification='QUALIFIED', calibration_status='VALIDATED')
        self.assertEqual(model['payload']['nature'], 'synthetic')
        self.assertEqual(model['payload']['qualification'], 'NOT_QUALIFIED')
        self.assertEqual(model['payload']['calibration_status'], 'UNVERIFIED_PARAMETER_CARD')

    def test_real_source_still_not_qualification(self):
        source = self.ledger.append('source', {'title': 'Unverified supplier data', 'permitted_uses': ['research']})
        model = self.model('cross_wlf', source_ids=[source['id']], nature='prediction')
        result = self.run_op('evaluate_viscosity', model, temperature=q(400, 'K'), shear_rate=q(0, '1/s'))['result']
        self.assertEqual(result['nature'], 'prediction')
        self.assertEqual(result['qualification'], 'NOT_QUALIFIED')

    def test_raw_inputs_parameters_evidence_and_rights_export(self):
        card = self.card('cross_wlf')
        before = copy.deepcopy(card)
        model = self.physics.record('physics_model', card)
        data = {'model_id': model['id'], 'temperature': q(400, 'K'), 'shear_rate': q(0, '1/s')}
        output = self.physics.operate('evaluate_viscosity', data)
        self.assertEqual(card, before)
        self.assertEqual(output['result']['input_snapshot'], data)
        self.assertEqual(output['result']['permitted_uses'], ['research'])
        package = self.ledger.package(output['record']['id'])
        self.assertEqual({r['kind'] for r in package['records']}, {'source', 'physics_model', 'physics_result'})
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_model_type_operation_mismatch(self):
        model = self.model('cross_wlf')
        with self.assertRaisesRegex(ValueError, 'matching physics_model'):
            self.run_op('evaluate_pvt', model, temperature=q(400, 'K'), pressure=q(0, 'Pa'))

    def test_nonfinite_parameter_and_invalid_units_rejected(self):
        for value in (q(float('nan'), 'Pa*s'), q(True, 'Pa*s'), q(1, 'cP')):
            card = self.card('cross_wlf')
            card['parameters']['D1'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.physics.record('physics_model', card)


if __name__ == '__main__':
    unittest.main()
