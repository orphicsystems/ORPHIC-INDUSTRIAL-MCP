import copy
import math
import unittest

from polyforge.science import (compile_campaign, convert_quantity, normalize_observation,
                               propose_experiments, simulate_cure, validate_formulation)


class QuantityTests(unittest.TestCase):
    def test_absolute_temperature_and_interval_have_different_offsets(self):
        self.assertAlmostEqual(convert_quantity(25, 'C', 'K', 'absolute_temperature'), 298.15)
        self.assertEqual(convert_quantity(25, 'C', 'K', 'temperature_interval'), 25)

    def test_temperature_kind_cannot_be_inferred(self):
        with self.assertRaisesRegex(ValueError, 'requires'):
            convert_quantity(25, 'C', 'K')

    def test_absolute_zero(self):
        with self.assertRaisesRegex(ValueError, 'zero kelvin'):
            convert_quantity(-274, 'C', 'K', 'absolute_temperature')

    def test_pressure_mass_time_and_percentage(self):
        self.assertEqual(convert_quantity(5000, 'kPa', 'MPa'), 5)
        self.assertEqual(convert_quantity(1, 'kg', 'g'), 1000)
        self.assertEqual(convert_quantity(2, 'min', 's'), 120)
        self.assertEqual(convert_quantity(9, '%', 'fraction'), .09)
        self.assertEqual(convert_quantity(.9, '1', 'fraction'), .9)

    def test_incompatible_units_and_nonfinite(self):
        for value, unit, target in [(1, 'MPa', 'g'), (float('nan'), 'g', 'g'), (True, 'g', 'g')]:
            with self.assertRaises(ValueError):
                convert_quantity(value, unit, target)


class FormulationTests(unittest.TestCase):
    def test_phr_uses_total_supplied_denominator(self):
        result = validate_formulation({'basis': 'phr', 'ingredients': [
            {'id': 'polymer', 'role': 'resin', 'amount': 100}, {'id': 'filler', 'amount': 10}]})
        self.assertAlmostEqual(result['ingredients'][1]['mass_fraction'], 10 / 110)
        self.assertAlmostEqual(sum(r['mass_fraction'] for r in result['constituents']), 1)

    def test_phr_requires_declared_resin(self):
        with self.assertRaisesRegex(ValueError, 'role=resin'):
            validate_formulation({'basis': 'phr', 'ingredients': [{'id': 'polymer', 'amount': 100}]})

    def test_unknown_composition_is_preserved(self):
        result = validate_formulation({'basis': 'mass_as_supplied', 'ingredients': [
            {'id': 'masterbatch', 'amount': 50, 'components': [{'id': 'filler', 'fraction': .4}], 'unknown_fraction': .6},
            {'id': 'resin', 'amount': 50}]})
        self.assertAlmostEqual(result['constituents'][0]['mass_fraction'], .2)
        self.assertAlmostEqual(result['constituents'][1]['mass_fraction'], .3)
        self.assertTrue(result['constituents'][1]['unresolved'])
        self.assertTrue(result['diagnostics'])

    def test_missing_unknown_is_not_zero(self):
        with self.assertRaisesRegex(ValueError, 'close to one'):
            validate_formulation({'basis': 'mass_as_supplied', 'ingredients': [
                {'id': 'base', 'amount': 50, 'components': [{'id': 'filler', 'fraction': .4}]}]})

    def test_cycles_and_duplicates(self):
        for ingredients in [
            [{'id': 'a', 'amount': 1, 'components': [{'id': 'a', 'fraction': 1}]}],
            [{'id': 'a', 'amount': 1}, {'id': 'a', 'amount': 2}],
        ]:
            with self.assertRaises(ValueError):
                validate_formulation({'basis': 'mass_as_supplied', 'ingredients': ingredients})

    def test_active_conversion_once_and_nonunit_ratio_valid(self):
        result = validate_formulation({'basis': 'mass_as_supplied', 'ingredients': [
            {'id': 'a', 'amount': 100, 'reactive': {'basis': 'active_polymer', 'active_fraction': .5, 'hydride_mol_per_kg': 0, 'vinyl_mol_per_kg': 2}},
            {'id': 'b', 'amount': 100, 'reactive': {'basis': 'as_supplied', 'hydride_mol_per_kg': 2, 'vinyl_mol_per_kg': 0, 'active_fraction': .5}}]})
        self.assertAlmostEqual(result['hydride_to_vinyl_ratio'], 2)
        self.assertEqual(result['status'], 'valid')

    def test_zero_vinyl_has_no_fabricated_ratio(self):
        result = validate_formulation({'basis': 'mass_as_supplied', 'ingredients': [
            {'id': 'a', 'amount': 1, 'reactive': {'basis': 'as_supplied', 'hydride_mol_per_kg': 2, 'vinyl_mol_per_kg': 0}}]})
        self.assertIsNone(result['hydride_to_vinyl_ratio'])
        self.assertIn('zero', result['diagnostics'][0])

    def test_invalid_shapes_raise_validation_errors(self):
        examples = [None, [], {'basis': 'wrong'}, {'basis': 'mass_as_supplied', 'ingredients': [None]},
            {'basis': 'mass_as_supplied', 'ingredients': [{'id': 'a', 'amount': 1, 'components': [None]}]},
            {'basis': 'mass_as_supplied', 'ingredients': [{'id': 'a', 'amount': 1, 'reactive': []}]}]
        for value in examples:
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_formulation(value)


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.observation = {'nature': 'physical', 'channel': 'instrument', 'property': 'tensile_strength',
                            'value': 5000, 'unit': 'kPa', 'uncertainty': 100, 'uncertainty_unit': 'kPa',
                            'method_revision': 'tensile/1', 'specimen_id': 'specimen:1'}

    def test_normalization_preserves_origin_and_input(self):
        snapshot = copy.deepcopy(self.observation)
        result = normalize_observation(self.observation)
        self.assertEqual(result['value'], 5)
        self.assertEqual(result['uncertainty'], .1)
        self.assertEqual(result['unit'], 'MPa')
        self.assertEqual(result['nature'], 'physical')
        self.assertEqual(self.observation, snapshot)
        self.assertEqual(result['input_snapshot'], snapshot)

    def test_censored_value_remains_a_bound(self):
        self.observation.update(value=4, qualifier='<')
        result = normalize_observation(self.observation)
        self.assertEqual(result['qualifier'], '<')
        self.assertEqual(result['value'], .004)

    def test_temperature_uncertainty_is_interval(self):
        self.observation.update(property='temperature', value=25, unit='C', uncertainty=2,
                                uncertainty_unit='C', quantity_kind='absolute_temperature')
        result = normalize_observation(self.observation)
        self.assertAlmostEqual(result['value'], 298.15)
        self.assertEqual(result['uncertainty'], 2)

    def test_physical_requires_specimen_lineage(self):
        del self.observation['specimen_id']
        with self.assertRaisesRegex(ValueError, 'specimen_id'):
            normalize_observation(self.observation)

    def test_channel_cannot_promote_simulation_to_physical(self):
        self.observation['channel'] = 'solver'
        with self.assertRaisesRegex(ValueError, 'inconsistent'):
            normalize_observation(self.observation)

    def test_prediction_requires_model_and_report_requires_source(self):
        for nature, channel, key in [('prediction', 'model', 'model_revision'), ('simulation', 'solver', 'model_revision'), ('reported', 'document', 'source_id')]:
            self.observation.update(nature=nature, channel=channel)
            with self.assertRaisesRegex(ValueError, key):
                normalize_observation(self.observation)

    def test_incompatible_uncertainty_units_rejected(self):
        self.observation['uncertainty_unit'] = 'kg'
        with self.assertRaises(ValueError):
            normalize_observation(self.observation)


class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.campaign = {'name': 'Fictional cure', 'family': 'silicone.addition_cure', 'adapter': 'simulation',
                         'formulation': {'basis': 'mass_as_supplied', 'ingredients': [{'id': 'base', 'amount': 100}]},
                         'requirements': [{'property': 'alpha_proxy', 'min': .9, 'unit': 'fraction', 'method_revision': 'toy/1'}]}

    def test_seal_is_deterministic_and_input_preserved(self):
        original = copy.deepcopy(self.campaign)
        first = compile_campaign(self.campaign)
        self.assertEqual(first['status'], 'ready')
        self.assertEqual(first['plan']['adapter'], 'simulation')
        self.assertEqual(first['digest'], compile_campaign(self.campaign)['digest'])
        self.assertEqual(self.campaign, original)
        self.campaign['requirements'][0]['min'] = .8
        self.assertNotEqual(first['digest'], compile_campaign(self.campaign)['digest'])

    def test_unbound_method_blocks(self):
        del self.campaign['requirements'][0]['method_revision']
        result = compile_campaign(self.campaign)
        self.assertEqual(result['status'], 'blocked')
        self.assertEqual(result['plan']['operations'], [])

    def test_physical_actuation_not_registered(self):
        self.campaign['adapter'] = 'actuate_molding_machine'
        result = compile_campaign(self.campaign)
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('physical actuation', str(result['diagnostics']))

    def test_model_family_mismatch_blocks(self):
        self.campaign['family'] = 'thermoplastic'
        self.assertEqual(compile_campaign(self.campaign)['status'], 'blocked')
        self.campaign['adapter'] = 'manual_protocol'
        self.assertEqual(compile_campaign(self.campaign)['status'], 'ready')

    def test_reversed_requirement_blocks(self):
        self.campaign['requirements'][0]['max'] = .5
        self.assertEqual(compile_campaign(self.campaign)['status'], 'blocked')

    def test_incomplete_reactive_information_blocks(self):
        self.campaign['formulation']['ingredients'][0]['reactive'] = {'basis': 'as_supplied', 'hydride_mol_per_kg': 1, 'vinyl_mol_per_kg': 0}
        self.assertEqual(compile_campaign(self.campaign)['status'], 'blocked')


class SimulationTests(unittest.TestCase):
    def test_uniform_case_matches_analytical_limit(self):
        result = simulate_cure({'thermal_lag_s': 0, 'temperature_c': 150, 'reference_temperature_c': 150,
                                'duration_s': 600, 'rate_at_reference_s': .003})
        self.assertAlmostEqual(result['dose'], 1.8, places=10)
        self.assertAlmostEqual(result['alpha_proxy'], 1 - math.exp(-1.8), places=10)
        self.assertEqual(result['nature'], 'synthetic')
        self.assertEqual(result['qualification'], 'NOT_QUALIFIED_SYNTHETIC_ONLY')

    def test_thermal_lag_reduces_cure_dose(self):
        result = simulate_cure({})
        self.assertLess(result['alpha_proxy'], result['uniform_alpha_proxy'])
        self.assertEqual(len(result['curve']), 101)
        self.assertTrue(all(a['alpha_proxy'] <= b['alpha_proxy'] for a, b in zip(result['curve'], result['curve'][1:])))

    def test_isothermal_lag_matches_uniform(self):
        result = simulate_cure({'initial_temperature_c': 150, 'temperature_c': 150, 'thermal_lag_s': 500})
        self.assertAlmostEqual(result['alpha_proxy'], result['uniform_alpha_proxy'], places=10)

    def test_invalid_domains_rejected(self):
        for data in [{'duration_s': 0}, {'thermal_lag_s': -1}, {'temperature_c': 251}, {'rate_at_reference_s': float('inf')}, {'activation_energy_j_mol': True}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                simulate_cure(data)

    def test_candidate_grid_dedup_and_budget(self):
        result = propose_experiments({'temperatures_c': [150, 150, 160], 'durations_s': [600, 1200], 'budget': 2, 'target_alpha': .7})
        self.assertEqual(result['candidate_count'], 4)
        self.assertEqual(len(result['selected']), 2)
        self.assertTrue(all(r['alpha_proxy'] >= .7 for r in result['selected']))
        self.assertEqual(result, propose_experiments({'temperatures_c': [150, 150, 160], 'durations_s': [600, 1200], 'budget': 2, 'target_alpha': .7}))

    def test_infeasible_grid_has_explicit_outcome(self):
        result = propose_experiments({'temperatures_c': [20], 'durations_s': [1], 'target_alpha': .99})
        self.assertEqual(result['status'], 'no_feasible_candidate')
        self.assertEqual(result['selected'], [])

    def test_bad_grid_rejected(self):
        for data in [{'temperatures_c': []}, {'budget': True}, {'budget': 0}, {'model_inputs': []}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                propose_experiments(data)


if __name__ == '__main__':
    unittest.main()
