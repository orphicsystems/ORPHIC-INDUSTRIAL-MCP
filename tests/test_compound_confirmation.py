"""Real compound-model collaborators; synthetic controls never become experiments."""
from copy import deepcopy
from pathlib import Path
import json
import shutil
import tempfile
import unittest

from polyforge.compound_validation import CompoundValidation
from polyforge.ledger import canonical
from polyforge.service import Service
from tests.compound_fixture import seed_compound_fixture


class CompoundConfirmationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.TemporaryDirectory()
        cls.root = Path(cls.base.name) / 'baseline'
        cls.root.mkdir()
        s = Service(cls.root / 'ledger.sqlite3')
        cls.ids = seed_compound_fixture(s)
        dataset = s.operate('import_compound_evidence', {'plan_id': cls.ids['plan_id'], 'artifact_id': cls.ids['artifact_id']})
        fitted = s.operate('fit_compound_models', {'dataset_id': dataset['record']['id']})
        cls.fit_id = fitted['record']['id']
        if not all(v['criteria_passed'] for v in fitted['result']['target_results'].values()):
            raise AssertionError('Independent linear control must clear its declared benchmark criteria')
        # Every test receives a private copy of one actually fitted/predicted
        # fixture. No learner or verification result is mocked or substituted.
        bootstrap = cls('test_independent_five_property_confirmation_is_reproducible_but_stays_synthetic')
        bootstrap.s = s
        cls.cached_rows, prediction = bootstrap.prospective()
        cls.cached_prediction_id = prediction['id']

    @classmethod
    def tearDownClass(cls):
        cls.base.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        target = Path(self.temp.name) / 'workspace'
        shutil.copytree(self.root, target)
        self.s = Service(target / 'ledger.sqlite3')
        self.v = CompoundValidation(self.s)

    def tearDown(self):
        self.temp.cleanup()

    def blob(self, rows, name):
        return self.s.artifacts.put(canonical({'schema': 'polyforge.compound_rows/0.1', 'rows': rows}).encode(),
            name, 'application/json', [self.ids['source_id']], {'nature': 'synthetic', 'permitted_uses': ['research']})

    def prospective(self, missing_feature=False):
        if not missing_feature and getattr(self, 'cached_prediction_id', None):
            return deepcopy(self.cached_rows), self.s.ledger.get(self.cached_prediction_id)
        rows = []
        for index in range(2):
            lot = self.s.record('lot', {'name': 'Fictional fresh confirmation lot ' + str(index),
                'grade_id': self.ids['grade_id'], 'formulation_id': self.ids['formulation_id'], 'nature': 'synthetic'},
                [self.ids['source_id']])
            batch = self.s.record('development_batch', {'name': 'Fictional fresh confirmation batch ' + str(index),
                'definition_id': self.ids['definition_id'], 'lot_id': lot['id'], 'quantity_kg': 1.,
                'samples': [{'sample_id': 'future_A', 'state': 'planned', 'quantity_kg': .1},
                            {'sample_id': 'future_B', 'state': 'planned', 'quantity_kg': .1}],
                'source_ids': [self.ids['source_id']]})
            for j, old in enumerate(self.ids['rows'][4:6]):
                row = deepcopy(old)
                row.update(case_id=f'fresh_{index}_{j}', batch_id=batch['id'], sample_id=('future_A', 'future_B')[j], responses={})
                if missing_feature:
                    row['features']['exposure_hours']['value'] = None
                rows.append(row)
        artifact = self.blob(rows, 'synthetic-fresh-prospective-inputs.json')
        prediction = self.s.operate('predict_compound_properties', {'fit_id': self.fit_id, 'artifact_id': artifact['id']})
        return rows, prediction['record']

    def freeze(self, prediction, targets=None):
        request = {'name': 'Fictional independent compound confirmation', 'prediction_id': prediction['id'],
                   'source_ids': [self.ids['source_id']]}
        if targets is not None:
            request['target_ids'] = targets
        return self.s.operate('freeze_compound_confirmation', request)['record'], request

    def outcomes(self, rows, change=None, source_id=None):
        copied = deepcopy(rows)
        for row in copied:
            for target in self.ids['targets']:
                identity = target['id']
                old = self.ids['rows'][4 + int(row['case_id'].rsplit('_', 1)[1])]['responses'][identity]
                row['responses'][identity] = deepcopy(old)
                if change:
                    change(row, identity)
        if source_id is None:
            raw = self.s.artifacts.put(canonical({'declared_control_measurements': copied}).encode(),
                'invented-original-test-report.json', 'application/json', [self.ids['source_id']],
                {'nature': 'synthetic', 'permitted_uses': ['research']})
            source_id = raw['id']
        for row in copied:
            for target in self.ids['targets']:
                row['responses'][target['id']]['source_id'] = source_id
        return self.blob(copied, 'synthetic-confirmation-outcomes.json')

    def test_independent_five_property_confirmation_is_reproducible_but_stays_synthetic(self):
        rows, prediction = self.prospective()
        frozen, request = self.freeze(prediction)
        self.assertEqual(frozen['payload']['status'], 'frozen_awaiting_measurements')
        count = len(self.s.ledger.list())
        self.assertEqual(self.s.operate('freeze_compound_confirmation', request)['record']['id'], frozen['id'])
        self.assertEqual(len(self.s.ledger.list()), count)
        artifact = self.outcomes(rows)
        result = self.s.operate('assess_compound_confirmation', {'plan_id': frozen['id'], 'artifact_id': artifact['id']})
        self.assertEqual(result['result']['status'], 'confirmation_criteria_met', result['result']['target_results'])
        self.assertTrue(result['result']['all_numerical_criteria_met'])
        self.assertEqual(result['result']['nature'], 'synthetic')
        self.assertFalse(result['result']['reported_prediction_validation_passed'])
        self.assertFalse(result['result']['actual_compound_validation_established'])
        for target in result['result']['target_results'].values():
            self.assertEqual(target['independent_groups'], 2)
            self.assertLess(target['mae'], 1e-8)
            self.assertEqual(target['group_coverage'], 1.)
        verified = self.s.operate('verify_compound_confirmation', {'result_id': result['record']['id']})
        self.assertEqual(verified['result']['status'], 'verified_computation')
        self.assertEqual(self.s.state()['physical_observations'], 0)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_known_property_failure_remains_failed(self):
        rows, prediction = self.prospective()
        frozen, _ = self.freeze(prediction)
        def change(row, identity):
            if identity == 'strength':
                row['responses'][identity]['value'] += 10.
        artifact = self.outcomes(rows, change)
        result = self.v.assess({'plan_id': frozen['id'], 'artifact_id': artifact['id']})['result']
        self.assertEqual(result['status'], 'confirmation_failed')
        self.assertFalse(result['target_results']['strength']['criteria_passed'])
        self.assertTrue(result['target_results']['viscosity']['criteria_passed'])

    def test_censoring_and_missing_uncertainty_remain_incomplete(self):
        rows, prediction = self.prospective()
        frozen, _ = self.freeze(prediction)
        def change(row, identity):
            if identity == 'viscosity' and row['case_id'] == 'fresh_0_0':
                row['responses'][identity]['qualifier'] = '<'
            if identity == 'uv_retention':
                row['responses'][identity]['uncertainty'] = None
        artifact = self.outcomes(rows, change)
        result = self.v.assess({'plan_id': frozen['id'], 'artifact_id': artifact['id']})['result']
        self.assertEqual(result['status'], 'incomplete')
        self.assertFalse(result['all_numerical_criteria_met'])
        self.assertEqual(result['target_results']['uv_retention']['complete_cases'], 0)

    def test_preexisting_original_results_cannot_be_presented_as_prospective(self):
        rows, prediction = self.prospective()
        artifact = self.outcomes(rows)
        frozen, _ = self.freeze(prediction)
        before = len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError, 'after their frozen'):
            self.v.assess({'plan_id': frozen['id'], 'artifact_id': artifact['id']})
        self.assertEqual(len(self.s.ledger.list()), before)

    def test_new_wrapper_cannot_relabel_an_old_report_as_unseen(self):
        rows, prediction = self.prospective()
        old_source = self.s.artifacts.put(b'Invented old report', 'old.txt', 'text/plain', [self.ids['source_id']],
            {'nature': 'synthetic', 'permitted_uses': ['research']})
        frozen, _ = self.freeze(prediction)
        artifact = self.outcomes(rows, source_id=old_source['id'])
        with self.assertRaisesRegex(ValueError, 'source predates'):
            self.v.assess({'plan_id': frozen['id'], 'artifact_id': artifact['id']})

    def test_postfreeze_wrapper_cannot_hide_preexisting_report_ancestry(self):
        rows, prediction = self.prospective()
        old = self.s.artifacts.put(b'Invented old measurement report', 'old-report.txt', 'text/plain',
            [self.ids['source_id']], {'nature': 'synthetic', 'permitted_uses': ['research']})
        frozen, _ = self.freeze(prediction)
        wrapper = self.s.artifacts.put(b'Invented new wrapper for existing outcomes', 'wrapper.txt', 'text/plain',
            [old['id']], {'nature': 'synthetic', 'permitted_uses': ['research']})
        artifact = self.outcomes(rows, source_id=wrapper['id'])
        with self.assertRaisesRegex(ValueError, 'ancestor predates'):
            self.v.assess({'plan_id': frozen['id'], 'artifact_id': artifact['id']})

    def test_training_batch_cannot_be_reused_for_fresh_confirmation(self):
        rows = deepcopy(self.ids['rows'][:4])
        for row in rows:
            row['responses'] = {}
        artifact = self.blob(rows, 'old-preparations.json')
        prediction = self.s.operate('predict_compound_properties', {'fit_id': self.fit_id, 'artifact_id': artifact['id']})['record']
        with self.assertRaisesRegex(ValueError, 'already been observed|model development'):
            self.freeze(prediction)

    def test_missing_exposure_withholds_only_affected_property_and_blocks_its_confirmation(self):
        _, prediction = self.prospective(missing_feature=True)
        p = prediction['payload']['predictions_by_target']
        self.assertTrue(all(row['prediction'] is None for row in p['uv_retention']))
        self.assertTrue(all(row['prediction'] is not None for row in p['strength']))
        frozen, _ = self.freeze(prediction, ['uv_retention'])
        self.assertEqual(frozen['payload']['status'], 'blocked_missing_bindings')
        self.assertTrue(frozen['payload']['gaps'])

    def test_rehashed_confirmation_cannot_change_scientific_decision(self):
        rows, prediction = self.prospective()
        frozen, _ = self.freeze(prediction)
        artifact = self.outcomes(rows)
        result = self.v.assess({'plan_id': frozen['id'], 'artifact_id': artifact['id']})['record']
        payload = deepcopy(result['payload']); payload['target_results']['strength']['mae'] = 999.
        forged = self.s.ledger.append('compound_confirmation_assessment', payload, result['parents'])
        with self.assertRaisesRegex(ValueError, 'reproduce'):
            self.v.verify({'result_id': forged['id']})


if __name__ == '__main__':
    unittest.main()
