"""Continuous surrogate-design and prospective evidence invariants."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from polyforge.discovery_models import predict_gp
from polyforge.ledger import canonical
from polyforge.material_optimization import FLAGS, MaterialOptimization
from polyforge.material_optimization_demo import seed_material_optimization
from polyforge.service import Service


class MaterialOptimizationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.directory.name)/'research.db')
        self.module = MaterialOptimization(self.service)
        self.ids = seed_material_optimization(self.service)
        self.inverse = self.service.ledger.get(self.ids['inverse_plan_id'])
        self.pilot = self.service.ledger.get(self.ids['pilot_plan_id'])

    def tearDown(self):
        self.directory.cleanup()

    def plan(self, **changes):
        p = deepcopy(self.inverse['payload']['input_snapshot']); p.update(changes)
        return self.module.record('inverse_design_plan', p)

    def pilot_plan(self, **changes):
        p = deepcopy(self.pilot['payload']['input_snapshot']); p.update(changes)
        return self.module.record('material_pilot_plan', p)

    def optimize(self, plan=None):
        return self.module.operate('optimize_material_design', {'plan_id': (plan or self.inverse)['id']})

    def test_adaptive_search_improves_off_grid_initialization_and_matches_symmetric_temperature_peak(self):
        result = self.optimize()['result']
        self.assertEqual(result['status'], 'computational_proposals')
        self.assertEqual(result['search_method'], 'seeded_adaptive_projected_pattern_search')
        selected = result['selected'][0]
        # Symmetric thermal training states at 430,450,470 K put this response's
        # interior maximum at450 K; the declared initial midpoint is450.5 K.
        self.assertAlmostEqual(selected['feature_values']['nominal_temperature'], 450., delta=.06)
        self.assertAlmostEqual(selected['feature_values']['filler_fraction'], .275, delta=1e-5)
        trace = json.loads(self.service.artifacts.read(result['trace_artifact_id']))['candidates']
        initial = [row for row in trace if row['phase'] == 'seeded_initialization']
        self.assertGreater(selected['score'], max(row['score'] for row in initial))
        self.assertEqual(selected['phase'], 'adaptive_pattern_search')
        self.assertLessEqual(result['evaluation_count'], 256)
        self.assertTrue(all(result[key] is False for key in FLAGS))
        self.assertFalse(result['global_optimality_established'])
        self.assertFalse(result['chemical_applicability_established'])
        gp = self.service.ledger.get(self.ids['model_id'])['payload']['models']['tensile_strength']['gp']
        expected = predict_gp(gp, [selected['x']])[0]['mean']
        self.assertAlmostEqual(selected['score'], (expected-10)/30)

    def test_deterministic_original_trace_replay_and_seed_idempotency(self):
        result = self.optimize()
        before = deepcopy(result['record'])
        proof = self.module.operate('verify_material_design', {'result_id': before['id']})
        self.assertEqual(proof['result']['status'], 'verified_computation')
        self.assertEqual(self.service.ledger.get(before['id']), before)
        again = self.optimize()['result']
        self.assertEqual(again['selected'], result['result']['selected'])
        self.assertEqual(again['trace_sha256'], result['result']['trace_sha256'])
        self.assertFalse(seed_material_optimization(self.service)['created'])
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_objective_direction_weights_and_uncertainty_are_explicit(self):
        raw = deepcopy(self.inverse['payload']['input_snapshot'])
        raw['objectives'] = [
            {'property': 'tensile_strength', 'unit': 'MPa', 'goal': 'minimize', 'lower': 10.,
             'upper': 40., 'weight': 3., 'uncertainty_weight': .1},
            {'property': 'elongation_at_break', 'unit': 'fraction', 'goal': 'target', 'target': 4.,
             'tolerance': 1., 'weight': 1., 'uncertainty_weight': .2}]
        raw['search']['iterations'] = 8
        result = self.optimize(self.module.record('inverse_design_plan', raw))['result']
        for row in result['selected']:
            scores = row['objective_scores']
            self.assertEqual([s['normalized_weight'] for s in scores], [.75, .25])
            self.assertGreaterEqual(scores[0]['uncertainty_penalty'], 0)
            self.assertAlmostEqual(scores[0]['utility'], (40-row['predictions']['tensile_strength']['mean'])/30)
            self.assertAlmostEqual(row['score'], sum(s['weighted_score'] for s in scores))

    def test_impossible_property_constraint_keeps_all_candidates_ineligible(self):
        constraints = [{'property': 'tensile_strength', 'unit': 'MPa', 'lower': 1000., 'upper': None,
                        'max_predictive_std': None, 'coverage_factor': 2.}]
        plan = self.plan(constraints=constraints)
        result = self.optimize(plan)['result']
        self.assertEqual(result['status'], 'no_eligible_design')
        self.assertEqual(result['selected'], [])
        trace = json.loads(self.service.artifacts.read(result['trace_artifact_id']))['candidates']
        self.assertTrue(all(not row['eligible'] and row['constraint_checks'][0]['breaches'] for row in trace))

    def test_bounds_units_budgets_and_unknown_fields_are_rejected(self):
        original = deepcopy(self.inverse['payload']['input_snapshot'])
        bad = []
        p = deepcopy(original); p['variables'][0]['lower'] = -1; bad.append(p)
        p = deepcopy(original); p['variables'][1]['unit'] = 'C'; bad.append(p)
        p = deepcopy(original); p['search']['seed'] = True; bad.append(p)
        p = deepcopy(original); p['search']['max_evaluations'] = 1025; bad.append(p)
        p = deepcopy(original); p['objectives'][0]['weight'] = 0; bad.append(p)
        p = deepcopy(original); p['objectives'][0]['unit'] = 'Pa'; bad.append(p)
        p = deepcopy(original); p['allow_machine_write'] = True; bad.append(p)
        count = len(self.service.ledger.list())
        for supplied in bad:
            with self.subTest(supplied=supplied), self.assertRaises(ValueError):
                self.module.record('inverse_design_plan', supplied)
            self.assertEqual(len(self.service.ledger.list()), count)

    def test_simplex_projection_respects_box_and_exact_fraction_closure(self):
        # Independent closed-form Euclidean projection of[.9,.9] onto x+y=1
        # is[.5,.5]; the first upper bound .4 clips it to[.4,.6].
        result = self.module._project([.9, .9], np.array([.1, .2]), np.array([.4, .9]),
            [{'name': 'blend', 'features': ['a', 'b'], 'total': 1.}], {'a': 0, 'b': 1})
        np.testing.assert_allclose(result, [.4, .6], atol=1e-13, rtol=0)
        self.assertAlmostEqual(sum(result), 1., places=14)
        for point in ([-100, 100], [2, -2], [.2, .2]):
            result = self.module._project(point, np.array([.1, .2]), np.array([.4, .9]),
                [{'name': 'blend', 'features': ['a', 'b'], 'total': 1.}], {'a': 0, 'b': 1})
            self.assertTrue(np.all(result >= [.1, .2]) and np.all(result <= [.4, .9]))
            self.assertAlmostEqual(sum(result), 1., places=13)

    def simplex_plan(self):
        schema = self.service.record('feature_schema', {'name': 'Declared resin/filler fractions',
            'source_ids': [self.ids['source_id']], 'features': [
                {'name': name, 'transform': 'supplied_fraction', 'ingredient_id': ingredient,
                 'unit': 'fraction', 'quantity_kind': 'generic', 'semantic_basis': 'mass_as_supplied',
                 'availability': 'before_experiment'} for name, ingredient in
                [('matrix_fraction', 'resin'), ('filler_fraction', 'filler')]]})
        table = self.service.operate('transform_materials', {'schema_id': schema['id'],
            'definition_ids': self.ids['training_definition_ids']})['record']
        spec = self.service.ledger.get(self.ids['spec_id'])['payload']
        request = {key: deepcopy(spec[key]) for key in ('targets', 'rows', 'holdout_group_ids', 'grouping_unit', 'fidelity')}
        request['feature_table_id'] = table['id']
        dataset = self.service.operate('build_material_dataset', request)['record']
        model = self.service.operate('fit_material_model', {'dataset_id': dataset['id'],
            'hyperparameters': spec['hyperparameters']})['record']
        raw = deepcopy(self.inverse['payload']['input_snapshot'])
        raw.update(model_id=model['id'], variables=[
            {'feature': 'matrix_fraction', 'unit': 'fraction', 'lower': .725, 'upper': .965},
            {'feature': 'filler_fraction', 'unit': 'fraction', 'lower': .035, 'upper': .275}],
            simplex_groups=[{'name': 'blend', 'features': ['matrix_fraction', 'filler_fraction'], 'total': 1.}])
        raw['search']['iterations'] = 8
        return raw

    def test_actual_recipe_search_preserves_simplex_bounds_and_ingredient_mappings(self):
        plan = self.module.record('inverse_design_plan', self.simplex_plan())
        result = self.optimize(plan)['result']
        self.assertEqual(result['status'], 'computational_proposals')
        trace = json.loads(self.service.artifacts.read(result['trace_artifact_id']))['candidates']
        self.assertTrue(all(abs(sum(row['x'])-1.) < 1e-12 for row in trace))
        for row in result['selected']:
            recipe = row['simplex_recipes'][0]
            self.assertEqual([c['ingredient_id'] for c in recipe['components']], ['resin', 'filler'])
            self.assertAlmostEqual(recipe['fraction_sum'], 1., places=12)
            self.assertTrue(.725 <= row['x'][0] <= .965 and .035 <= row['x'][1] <= .275)

    def test_impossible_or_overlapping_recipe_simplexes_are_refused(self):
        raw = self.simplex_plan()
        raw['simplex_groups'][0]['total'] = .8
        with self.assertRaisesRegex(ValueError, 'close to one'):
            self.module.record('inverse_design_plan', raw)
        raw['simplex_groups'][0]['total'] = 1.
        raw['simplex_groups'].append(dict(raw['simplex_groups'][0], name='second'))
        with self.assertRaisesRegex(ValueError, 'disjoint'):
            self.module.record('inverse_design_plan', raw)

    def test_corrupt_source_rejected_before_new_design_artifact_and_result(self):
        source = self.service.ledger.get(self.ids['source_id'])
        with self.service.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                (canonical(dict(source['payload'], content='Changed without updating hash.')), source['id']))
        count = len(self.service.ledger.list())
        with patch.object(self.service.artifacts, 'put', side_effect=AssertionError('Corrupt source reached output')) as put:
            with self.assertRaisesRegex(ValueError, 'hash'):
                self.optimize()
            put.assert_not_called()
        self.assertEqual(len(self.service.ledger.list()), count)

    def test_restricted_source_is_refused_before_design_or_trace_read(self):
        source = self.service.record('source', {'title': 'Restricted', 'content': 'Internal only.',
            'origin': 'local', 'nature': 'reported', 'permitted_uses': ['internal_only']})
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Rights bypass')) as read:
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.plan(source_ids=[source['id']])
            read.assert_not_called()

    def test_rehashed_false_optimization_cannot_pass_original_replay(self):
        result = self.optimize()['record']
        changed = deepcopy(result['payload']); changed['best_evaluated_score'] += .5
        forged = self.service.ledger.append(result['kind'], changed, result['parents'])
        with self.assertRaisesRegex(ValueError, 'reproduce'):
            self.module.operate('verify_material_design', {'result_id': forged['id']})

    def test_missing_pilot_details_emit_empty_collection_template_and_explicit_gaps(self):
        result = self.module.operate('compile_material_pilot', {'plan_id': self.pilot['id']})['result']
        self.assertEqual(result['status'], 'blocked_missing_inputs')
        codes = {gap['code'] for gap in result['gaps']}
        self.assertTrue({'missing_machine_id', 'missing_quantity_kg', 'missing_testing_provider',
                         'missing_test_ageing', 'missing_test_calibration_ref',
                         'insufficient_declared_independent_groups'} <= codes)
        rows = list(csv.DictReader(io.StringIO(self.service.artifacts.read(result['template_artifact_id']).decode())))
        self.assertEqual(len(rows), 8)
        self.assertTrue(all(row['value'] == row['uncertainty'] == row['source_timestamp'] == '' for row in rows))
        self.assertEqual({row['group_role'] for row in rows}, {'development', 'confirmation'})
        self.assertEqual(len({row['specimen_local_id'] for row in rows}), 4)
        self.assertEqual(result['physical_observations_created'], 0)
        self.assertTrue(all(result[flag] is False for flag in FLAGS))

    def test_pilot_prevents_pseudoreplication_and_wrong_methods_or_batch_scope(self):
        p = deepcopy(self.pilot['payload']['input_snapshot'])
        p['groups'][0]['independent_unit_id'] = p['groups'][1]['independent_unit_id'] = 'same-preparation'
        with self.assertRaisesRegex(ValueError, 'independent'):
            self.module.record('material_pilot_plan', p)
        p = deepcopy(self.pilot['payload']['input_snapshot']); p['tests'][0]['method_revision'] = 'different/2'
        with self.assertRaisesRegex(ValueError, 'method'):
            self.module.record('material_pilot_plan', p)
        p = deepcopy(self.pilot['payload']['input_snapshot']); p['tests'] = []
        plan = self.module.record('material_pilot_plan', p)
        result = self.module.operate('compile_material_pilot', {'plan_id': plan['id']})['result']
        self.assertEqual(sum(g['code'] == 'uncovered_criterion' for g in result['gaps']), 2)

    def complete_pilot(self):
        from polyforge.manufacturing_demo import seed_manufacturing
        base = seed_manufacturing(self.service)
        definition = self.service.ledger.get(self.ids['candidate_definition_ids'][0])
        source_id = self.ids['source_id']
        provider = self.service.record('external_service_provider', {'name': 'Fictional test provider',
            'services': ['testing'], 'source_ids': [source_id], 'accreditation_claims': []})
        calibration = self.service.record('source', {'title': 'Synthetic calibration declaration',
            'content': 'Declared software control; no real calibration certificate.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'scope': {'material_definition_id': definition['id'], 'material_id': self.ids['material_id']}})
        groups = []
        for role in ('development', 'confirmation'):
            lot = self.service.record('lot', {'name': role+' independent fictional lot',
                'grade_id': definition['payload']['grade_id'], 'nature': 'synthetic'}, [source_id])
            batch = self.service.record('development_batch', {'name': role+' fictional batch',
                'definition_id': definition['id'], 'lot_id': lot['id'], 'quantity_kg': .5,
                'samples': [{'sample_id': 'sample_1', 'state': 'planned', 'quantity_kg': .1}],
                'source_ids': [source_id]})
            groups.append({'id': role+'_1', 'role': role, 'independent_unit_id': 'preparation-'+role,
                           'lot_id': lot['id'], 'batch_id': batch['id']})
        raw = deepcopy(self.pilot['payload']['input_snapshot'])
        raw.update(quantity_kg=1., machine_id=base['machine_id'], provider_id=provider['id'], groups=groups)
        criteria = self.service.ledger.get(raw['requirement_id'])['payload']['criteria']
        for test in raw['tests']:
            test.update(method_revision=criteria[test['criterion_index']]['method_revision'],
                conditions={'test_temperature': {'value': 296.15, 'unit': 'K'}, 'conditioning': 'declared-fixture/1'},
                ageing={'protocol': 'invented-ageing/1', 'duration': {'value': 24, 'unit': 'h'}},
                calibration_ref=calibration['id'])
        return raw

    def test_complete_pilot_is_only_ready_for_collection_and_creates_no_observations(self):
        raw = self.complete_pilot()
        plan = self.module.record('material_pilot_plan', raw)
        before = len(self.service.ledger.list('observation'))
        result = self.module.operate('compile_material_pilot', {'plan_id': plan['id']})['result']
        self.assertEqual(result['status'], 'ready_for_data_collection')
        self.assertEqual(result['gaps'], [])
        self.assertEqual(result['template_rows'], 8)
        self.assertFalse(result['independence_authenticated'])
        self.assertFalse(result['provider_accreditation_verified'])
        self.assertEqual(len(self.service.ledger.list('observation')), before)
        self.assertTrue(all(result[flag] is False for flag in FLAGS))

    def test_pilot_rejects_calibration_with_a_conflicting_exact_definition(self):
        raw = self.complete_pilot()
        wrong = self.service.record('source', {'title': 'Calibration with incompatible scope',
            'content': 'Declared wrong scope', 'origin': 'local', 'nature': 'synthetic',
            'permitted_uses': ['research'], 'scope': {
                'material_definition_id': self.ids['candidate_definition_ids'][1]}})
        raw['tests'][0]['calibration_ref'] = wrong['id']
        before = len(self.service.ledger.list())
        with self.assertRaisesRegex(ValueError, 'scope contradicts'):
            self.module.record('material_pilot_plan', raw)
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_corrupted_or_changed_original_trace_fails_verification(self):
        record = self.optimize()['record']
        artifact = self.service.ledger.get(record['payload']['trace_artifact_id'])
        path = self.service.artifacts._record_path(artifact['id'])[1]
        path.chmod(0o600)
        path.write_bytes(b'{}')
        before = len(self.service.ledger.list())
        with self.assertRaisesRegex(ValueError, 'size|digest'):
            self.module.operate('verify_material_design', {'result_id': record['id']})
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_context_nulls_remain_unknown_and_malformed_property_types_refuse(self):
        raw = deepcopy(self.inverse['payload']['input_snapshot'])
        raw['objectives'][0]['property'] = ['not', 'a', 'property']
        with self.assertRaises(ValueError):
            self.module.record('inverse_design_plan', raw)
        result = self.module.operate('compile_material_pilot', {'plan_id': self.pilot['id']})['result']
        self.assertTrue(all(test['conditions'] is None and test['ageing'] is None for test in result['tests']))
        self.assertTrue(all(group['lot_id'] is None for group in result['groups']))

    def test_rehashed_false_holdout_diagnostics_cannot_enable_design(self):
        original = self.service.ledger.get(self.ids['model_id'])
        payload = deepcopy(original['payload'])
        payload['holdout']['tensile_strength']['rmse'] = 0.
        forged = self.service.ledger.append(original['kind'], payload, original['parents'])
        with self.assertRaisesRegex(ValueError, 'holdout diagnostics'):
            self.plan(model_id=forged['id'])

    def test_known_batch_mass_cannot_exceed_the_declared_pilot_quantity(self):
        raw = self.complete_pilot()
        raw['quantity_kg'] = .25
        with self.assertRaisesRegex(ValueError, 'batch masses'):
            self.module.record('material_pilot_plan', raw)

    def test_nonzero_interval_at_large_center_cannot_fit_exact_point_bounds(self):
        from polyforge import material_optimization as implementation
        original_predict = implementation.predict_gp
        def prediction_oracle(gp, points, **kwargs):
            rows = original_predict(gp, points, **kwargs)
            # Fit and held-out evidence validation stay real. Only the candidate
            # prediction boundary supplies this independently specified scale.
            if 'future_noise_std' in kwargs:
                for row in rows:
                    row.update(mean=1e20, predictive_std=.1, epistemic_std=.1)
            return rows
        raw = deepcopy(self.inverse['payload']['input_snapshot'])
        raw['constraints'] = [{'property': 'tensile_strength', 'unit': 'MPa', 'lower': 1e20,
            'upper': 1e20, 'max_predictive_std': None, 'coverage_factor': 2.}]
        raw['search'].update(iterations=1, max_evaluations=8)
        plan = self.module.record('inverse_design_plan', raw)
        with patch.object(implementation, 'predict_gp', side_effect=prediction_oracle):
            result = self.optimize(plan)['result']
        self.assertEqual(result['status'], 'no_eligible_design')
        self.assertEqual(result['selected'], [])
        trace = json.loads(self.service.artifacts.read(result['trace_artifact_id']))['candidates']
        for row in trace:
            check = row['constraint_checks'][0]
            self.assertEqual(check['breaches'], ['lower', 'upper'])
            self.assertEqual(check['interval'], [1e20, 1e20])
            self.assertTrue(check['interval_display_rounded'])
            self.assertNotEqual(check['interval_exact'][0], check['interval_exact'][1])

    def test_real_model_cannot_optimize_from_a_rehashed_altered_feature_table(self):
        old = self.service.ledger.get(self.ids['dataset_id'])['payload']
        original_table = self.service.ledger.get(old['feature_table_id'])
        payload = deepcopy(original_table['payload']); payload['rows'][0]['values'][0] += .001
        forged_table = self.service.ledger.append('material_feature_table', payload, original_table['parents'])
        request = {key: deepcopy(old[key]) for key in ('targets', 'holdout_group_ids', 'grouping_unit', 'fidelity')}
        request['feature_table_id'] = forged_table['id']
        request['rows'] = [{'definition_id': row['definition_id'], 'group_id': row['group_id'],
            'observations': {prop: label['evidence_id'] for prop, label in row['y'].items()}} for row in old['rows']]
        dataset = self.service.operate('build_material_dataset', request)['record']
        parameters = self.service.ledger.get(self.ids['spec_id'])['payload']['hyperparameters']
        model = self.service.operate('fit_material_model', {'dataset_id': dataset['id'], 'hyperparameters': parameters})['record']
        before = len(self.service.ledger.list())
        with self.assertRaisesRegex(ValueError, 'feature table'):
            self.plan(model_id=model['id'])
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_feature_replay_is_read_only_and_preserves_the_original_transform_payload(self):
        table = self.service.ledger.get(self.service.ledger.get(self.ids['dataset_id'])['payload']['feature_table_id'])
        before = self.service.ledger.list()
        payload, parents = self.service.materials.compute_table(table['payload']['input_snapshot'])
        self.assertEqual(payload, table['payload'])
        self.assertEqual(parents, table['parents'])
        self.assertEqual(self.service.ledger.list(), before)

    def test_public_derived_record_kinds_cannot_be_registered_as_declarations(self):
        with self.assertRaises(ValueError):
            self.module.record('material_design_optimization', {})
        self.assertTrue(self.service.ledger.verify_chain()['valid'])


if __name__ == '__main__':
    unittest.main()
