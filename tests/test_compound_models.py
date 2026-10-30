"""Compound models retain exact grouped evidence and independent applicability."""
import unittest
from polyforge.compound_models import convex_support


class CompoundConvexSupportTests(unittest.TestCase):
    def test_convex_support_rejects_unobserved_corner_inside_axis_bounds(self):
        result = convex_support([[0., 0.], [1., 0.], [0., 1.]], [.9, .9])
        self.assertFalse(result['supported'])

    def test_exact_rational_interior_witness_and_constant_axes(self):
        result = convex_support([[0., 7.], [1., 7.]], [.5, 7.])
        self.assertTrue(result['supported'], result)
        self.assertEqual(result['certificate']['weights'], ['1/2', '1/2'])
        self.assertFalse(convex_support([[0., 7.], [1., 7.]], [.5, 7.000000000001])['supported'])

    def test_two_dimensional_interior_has_an_exact_nonnegative_witness(self):
        result = convex_support([[0., 0.], [1., 0.], [0., 1.]], [.25, .25], ['origin', 'x', 'y'])
        self.assertTrue(result['supported'], result)
        from fractions import Fraction
        weights = dict(zip(result['certificate']['case_ids'], map(Fraction, result['certificate']['weights'])))
        self.assertEqual(weights, {'origin': Fraction(1, 2), 'x': Fraction(1, 4), 'y': Fraction(1, 4)})

    def test_exact_training_point_and_large_constant_axis_are_preserved(self):
        self.assertTrue(convex_support([[0., 1e20], [1., 1e20]], [0., 1e20])['supported'])
        self.assertFalse(convex_support([[0., 1e20], [1., 1e20]], [-1e-12, 1e20])['supported'])

from copy import deepcopy
from pathlib import Path
import json
import shutil
import tempfile

from polyforge.compound_evidence import CompoundEvidence
from polyforge.compound_models import CompoundModels
from polyforge.ledger import canonical
from polyforge.service import Service
from tests.compound_fixture import seed_compound_fixture


class CompoundModelIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = tempfile.TemporaryDirectory(prefix='polyforge-compound-model-tests-')
        root = Path(cls.baseline.name)
        service = Service(root / 'ledger.sqlite3')
        service.compound_evidence = CompoundEvidence(service)
        cls.ids = seed_compound_fixture(service)
        cls.dataset = service.compound_evidence.operate('import_compound_evidence', {
            'plan_id': cls.ids['plan_id'], 'artifact_id': cls.ids['artifact_id']})['record']
        cls.fit_record = CompoundModels(service).operate('fit_compound_models', {'dataset_id': cls.dataset['id']})['record']
        cls.prediction_record = CompoundModels(service).operate('predict_compound_properties', {
            'fit_id': cls.fit_record['id'], 'artifact_id': cls.ids['query_artifact_id']})['record']

    @classmethod
    def tearDownClass(cls):
        cls.baseline.cleanup()

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='polyforge-compound-model-case-')
        root = Path(self.directory.name); source = Path(self.baseline.name)
        shutil.copyfile(source / 'ledger.sqlite3', root / 'ledger.sqlite3')
        shutil.copytree(source / 'artifacts', root / 'artifacts')
        self.s = Service(root / 'ledger.sqlite3')
        self.s.compound_evidence = CompoundEvidence(self.s)
        self.e = self.s.compound_evidence
        self.models = CompoundModels(self.s)

    def tearDown(self):
        self.directory.cleanup()

    def artifact(self, rows, filename='compound-model-input.json', metadata=None):
        return self.s.artifacts.put(canonical({'schema': 'polyforge.compound_rows/0.1', 'rows': rows}).encode(),
            filename, 'application/json', [self.ids['source_id']],
            metadata or {'nature': 'synthetic', 'permitted_uses': ['research']})

    def one_target(self, edit_rows=None, alpha=.2, target_ids=('strength',)):
        original = deepcopy(self.e.frozen_plan(self.ids['plan_id'])['payload']['input_snapshot'])
        original['targets'] = [t for t in original['targets'] if t['id'] in target_ids]
        original['alpha'] = alpha
        plan = self.e.record('compound_study_plan', original)
        rows = deepcopy(self.ids['rows'])
        for row in rows:
            row['responses'] = {key: row['responses'][key] for key in target_ids}
            row['conditions'] = {key: row['conditions'][key] for key in target_ids}
            if edit_rows:
                edit_rows(row)
        artifact = self.artifact(rows)
        dataset = self.e.operate('import_compound_evidence', {'plan_id': plan['id'], 'artifact_id': artifact['id']})['record']
        fit = self.models.operate('fit_compound_models', {'dataset_id': dataset['id']})['record']
        return plan, dataset, fit

    def test_five_fixed_learners_use_validation_selection_and_independent_calibration(self):
        result = self.fit_record['payload']
        self.assertEqual(result['status'], 'fitted_research_model')
        self.assertTrue(result['all_retrospective_criteria_passed'])
        self.assertEqual(set(result['target_results']), {'viscosity', 'strength', 'uv_retention', 'uptake', 'leak'})
        self.assertEqual(len(result['used_batch_ids']), 17)
        self.assertEqual(result['independence_unit'], 'compound_batch')
        for head in result['target_results'].values():
            self.assertEqual(head['selected_configuration']['kind'], 'ridge')
            self.assertTrue(head['criteria_passed'])
            self.assertEqual(head['counts']['train']['groups'], 6)
            self.assertEqual(head['counts']['calibration']['groups'], 5)
            self.assertGreater(head['calibration']['quantile'], 0)
            self.assertEqual(head['coverage']['test']['group_coverage'], 1.)
            self.assertEqual(head['evidence_classification'], ['synthetic_control'])
            self.assertEqual(head['actual_measurement_case_ids'], [])
            self.assertIn(head['selected_model_artifact_id'], {r['id'] for r in self.s.ledger.package(self.fit_record['id'])['records']})
        self.assertEqual(result['nature'], 'synthetic')
        self.assertFalse(result['actual_compound_validation_established'])
        self.assertFalse(result['procurement_authorized'])
        self.assertFalse(result['production_authorized'])

    def test_actual_predictions_match_independent_five_response_linear_oracle(self):
        result = self.prediction_record['payload']
        self.assertEqual(result['status'], 'predicted_research_interpolation')
        expected = {'viscosity': 1000., 'strength': 40., 'uv_retention': .95, 'uptake': .005, 'leak': .1}
        for key, value in expected.items():
            row = result['predictions_by_target'][key][0]
            self.assertAlmostEqual(row['prediction'], value, places=10)
            self.assertLess(row['lower_bound'], value)
            self.assertGreater(row['upper_bound'], value)
            self.assertGreater(row['interval_radius'], 0)
            self.assertTrue(row['eligible'])
            self.assertTrue(row['applicability']['certificate']['exact_coordinate_closure'])
            self.assertFalse(row['actual_compound_validation_established'])
        self.assertEqual(result['fit_hash'], self.fit_record['hash'])
        self.assertEqual(result['query_artifact_id'], self.ids['query_artifact_id'])

    def test_offline_replay_checks_original_numeric_artifacts_without_appending(self):
        before = self.s.ledger.list()
        self.assertEqual(self.models.checked(self.prediction_record['id'])['id'], self.prediction_record['id'])
        self.assertEqual(self.s.ledger.list(), before)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_missing_target_labels_do_not_block_other_response_heads(self):
        def edit(row):
            if row['case_id'].startswith('train_'):
                row['responses']['uv_retention']['value'] = None
        _, _, fit = self.one_target(edit, target_ids=('strength', 'uv_retention'))
        self.assertEqual(fit['payload']['status'], 'partial')
        self.assertTrue(fit['payload']['target_results']['strength']['criteria_passed'])
        missing = fit['payload']['target_results']['uv_retention']
        self.assertEqual(missing['status'], 'blocked_missing_evidence')
        self.assertEqual(missing['candidates'], [])
        self.assertEqual(missing['counts']['train']['rows'], 0)
        self.assertIsNone(missing['selected_model'])

    def test_final_test_labels_never_choose_the_candidate(self):
        def edit(row):
            if row['case_id'].startswith('test_'):
                row['responses']['strength']['value'] = 50.
        _, _, fit = self.one_target(edit)
        head = fit['payload']['target_results']['strength']
        self.assertEqual(head['selected_configuration']['kind'], 'ridge')
        self.assertEqual(head['baseline_metrics']['test']['mae'], 0.)
        self.assertGreater(head['metrics']['test']['mae'], 1.)
        self.assertFalse(head['criteria_passed'])
        self.assertTrue(any(not c['passed'] for c in head['criteria_assessment']))

    def test_insufficient_finite_sample_calibration_stays_blocked_for_prediction(self):
        plan, _, fit = self.one_target(alpha=.1)
        head = fit['payload']['target_results']['strength']
        self.assertIsNone(head['calibration']['quantile'])
        self.assertFalse(head['finite_group_quantile'])
        self.assertFalse(head['criteria_passed'])
        query = deepcopy(self.ids['query_rows'])
        query[0]['conditions'] = {'strength': query[0]['conditions']['strength']}
        artifact = self.artifact(query)
        result = self.models.operate('predict_compound_properties', {'fit_id': fit['id'], 'artifact_id': artifact['id']})['result']
        row = result['predictions_by_target']['strength'][0]
        self.assertEqual(result['status'], 'withheld')
        self.assertIsNone(row['prediction'])
        self.assertIsNone(result['computation_traces']['strength'])

    def test_missing_property_features_withhold_only_affected_heads(self):
        query = deepcopy(self.ids['query_rows'])
        query[0]['features']['exposure_hours']['value'] = None
        artifact = self.artifact(query)
        result = self.models.operate('predict_compound_properties', {'fit_id': self.fit_record['id'], 'artifact_id': artifact['id']})['result']
        self.assertEqual(result['status'], 'partial')
        self.assertIsNone(result['predictions_by_target']['uv_retention'][0]['prediction'])
        self.assertIn('missing_feature:exposure_hours', result['predictions_by_target']['uv_retention'][0]['reasons'])
        self.assertTrue(result['predictions_by_target']['strength'][0]['eligible'])

    def test_jointly_unobserved_process_combination_is_withheld_inside_axis_bounds(self):
        query = deepcopy(self.ids['query_rows'])
        query[0]['features']['melt_temperature_K']['value'] = 460.
        artifact = self.artifact(query)
        result = self.models.operate('predict_compound_properties', {'fit_id': self.fit_record['id'], 'artifact_id': artifact['id']})['result']
        for key in ('strength', 'viscosity'):
            row = result['predictions_by_target'][key][0]
            self.assertFalse(row['eligible'])
            self.assertIsNone(row['prediction'])
            self.assertFalse(row['applicability']['supported'])
        self.assertTrue(result['predictions_by_target']['uv_retention'][0]['eligible'])

    def test_unseen_feedstock_lot_cannot_borrow_conditional_batch_calibration(self):
        query = deepcopy(self.ids['query_rows'])
        new_lot = self.s.record('lot', {'name': 'A different source-declared matrix lot',
            'grade_id': self.ids['component_grade_ids']['matrix'], 'nature': 'synthetic'}, [self.ids['source_id']])
        query[0]['component_lot_ids']['matrix'] = new_lot['id']
        artifact = self.artifact(query)
        result = self.models.operate('predict_compound_properties', {'fit_id': self.fit_record['id'], 'artifact_id': artifact['id']})['result']
        self.assertEqual(result['status'], 'withheld')
        for rows in result['predictions_by_target'].values():
            self.assertIsNone(rows[0]['prediction'])
            self.assertTrue(any('conditional on observed feedstock' in reason for reason in rows[0]['reasons']))

    def test_corrupt_source_is_rejected_before_any_derived_record(self):
        source = self.s.ledger.get(self.ids['source_id'])
        with self.s.ledger.connect() as db:
            db.execute('UPDATE records SET payload=? WHERE id=?',
                       (canonical(dict(source['payload'], content='Changed source bytes')), source['id']))
        before = self.s.ledger.list()
        with self.assertRaisesRegex(ValueError, 'hash|integrity'):
            self.models.checked(self.fit_record['id'])
        self.assertEqual(self.s.ledger.list(), before)

    def test_freshly_hashed_changed_calibration_cannot_replay(self):
        payload = deepcopy(self.fit_record['payload'])
        payload['target_results']['strength']['calibration']['quantile'] = 100.
        forged = self.s.ledger.append('compound_model_fit', payload, self.fit_record['parents'])
        before = self.s.ledger.list()
        with self.assertRaisesRegex(ValueError, 'reproduce|original'):
            self.models.checked(forged['id'])
        self.assertEqual(self.s.ledger.list(), before)

    def test_restricted_query_refuses_before_worker_requests_or_model_replay(self):
        artifact = self.artifact(deepcopy(self.ids['query_rows']), metadata={'nature': 'synthetic', 'permitted_uses': ['internal']})
        before = self.s.ledger.list()
        with self.assertRaisesRegex(ValueError, 'permit|use|rights'):
            self.models.operate('predict_compound_properties', {'fit_id': self.fit_record['id'], 'artifact_id': artifact['id']})
        self.assertEqual(self.s.ledger.list(), before)

    def test_forged_original_response_artifact_is_not_a_model(self):
        trace = self.fit_record['payload']['target_results']['strength']['candidates'][0]['trace']
        artifact = self.s.ledger.get(trace['response']['id'])
        content = json.loads(self.s.artifacts.read(artifact['id']))
        content['metrics']['validation']['group_balanced_mae'] = 0.
        altered = self.s.artifacts.put(canonical(content).encode(), 'forged-response.json', 'application/json', artifact['parents'],
                    {'nature': 'synthetic', 'permitted_uses': ['research']})
        payload = deepcopy(self.fit_record['payload'])
        payload['target_results']['strength']['candidates'][0]['trace']['response'] = self.models._artifact_info(altered)
        forged = self.s.ledger.append('compound_model_fit', payload, self.fit_record['parents'] + [altered['id']])
        with self.assertRaisesRegex(ValueError, 'reproduce|original|differs'):
            self.models.checked(forged['id'])


class CompoundIntervalContainmentTests(unittest.TestCase):
    def test_tiny_representable_residual_cannot_pass_from_squared_error_underflow(self):
        model = CompoundModels.__new__(CompoundModels)
        roles = {'validation': ['v1', 'v2'], 'calibration': ['c1', 'c2', 'c3', 'c4'], 'test': ['t1', 't2']}
        keys = sum(roles.values(), [])
        view = {'target': {'id': 'p', 'criteria': {'min_validation_groups': 2, 'min_test_groups': 2,
            'min_calibration_groups': 4, 'max_mae': 1e-190, 'max_rmse': 1e-201,
            'min_coverage': 1., 'max_interval_width': 1., 'min_baseline_improvement': 0.}},
            'rows': [{'case_id': key, 'responses': {'p': {'uncertainty': 0.}}} for key in keys],
            'row_ids': keys, 'labels': [0.] * len(keys), 'eligible_case_ids': keys,
            'roles': roles, 'groups': {key: key for key in keys}}
        metrics = {role: {'mae': 1e-200, 'rmse': 0., 'group_balanced_mae': 1e-200} for role in roles}
        response = {'model': {'conformal': {'quantile': 1e-199, 'reason': None}}, 'metrics': metrics,
            'predictions': [{'row_id': key, 'prediction': 1e-200, 'y_true': 0.} for key in keys]}
        baseline = {'metrics': {'test': {'group_balanced_mae': 1e-190}},
            'predictions': [{'row_id': key, 'prediction': 1e-190, 'y_true': 0.} for key in keys]}
        checks, _ = model._assess(view, response, baseline)
        self.assertFalse(next(c for c in checks if c['name'] == 'test_rmse')['passed'])

    def test_reported_uncertainty_is_compared_without_rounding_narrow_large_intervals(self):
        model = CompoundModels.__new__(CompoundModels)
        view = {'target': {'id': 'p'}, 'rows': [{'case_id': 'a', 'responses': {'p': {'uncertainty': 1.}}}],
            'row_ids': ['a'], 'labels': [1e20],
            'eligible_case_ids': ['a'], 'roles': {'test': ['a']}, 'groups': {'a': 'group'}}
        response = {'model': {'conformal': {'quantile': .1}},
                    'predictions': [{'row_id': 'a', 'prediction': 1e20, 'y_true': 1e20}]}
        self.assertEqual(model._coverage(view, response)['test']['group_coverage'], 0.)
        view['rows'][0]['responses']['p']['uncertainty'] = .01
        self.assertEqual(model._coverage(view, response)['test']['group_coverage'], 1.)


if __name__ == '__main__':
    unittest.main()
