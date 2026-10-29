"""Retained representations, group-held-out learners and paired residual models."""
import base64
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

import numpy as np

from polyforge.artifacts import ArtifactStore
from polyforge.benchmark_data import BenchmarkData
from polyforge.ledger import Ledger
from polyforge.material_ml import MaterialML, decode_matrix, encode_matrix
from polyforge.ml_worker import MaterialsWorker, MaterialsWorkerError

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / '.workers/materials/bin/python'


@unittest.skipUnless(WORKER.is_file(), 'Optional materials-learning worker is not installed')
class MaterialMLTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        ledger = Ledger(Path(self.temp.name) / 'models.sqlite3')
        self.worker = MaterialsWorker(WORKER)
        self.s = SimpleNamespace(ledger=ledger, artifacts=ArtifactStore(ledger))
        self.s.benchmark_data = BenchmarkData(ledger, self.s.artifacts, self.worker)
        self.ml = MaterialML(self.s, self.worker)
        self.source = ledger.append('source', {'title': 'Invented material-learning controls',
            'content': 'Every structure, method and response is a software fixture.',
            'nature': 'synthetic', 'permitted_uses': ['research']})

    def tearDown(self):
        self.temp.cleanup()

    def blob(self, content, name='fixture.json', nature='synthetic', parents=None, uses=None):
        return self.s.artifacts.put(content, name, 'application/octet-stream', parents or [self.source['id']],
            {'nature': nature, 'permitted_uses': uses or ['research']})

    def dataset(self, count=40, unknown=False, residual=False, missing_target=False, mismatched_pair=False, typed_context=False, property_specific_context=False):
        stream = io.StringIO(); writer = csv.writer(stream)
        writer.writerow(['name', 'psmiles', 'high', 'baseline', 'temperature', 'composition', 'low_temperature', 'x'])
        for i in range(1, count + 1):
            writer.writerow(['control ' + str(i), '*' + 'C' * i + '*', '' if missing_target and i % 7 == 0 else 2 * i + 3,
                2 * i, '' if unknown else 353, '' if unknown else 'neat polymer', 400 if mismatched_pair else 353, i])
        blob = self.blob(stream.getvalue().encode(), 'synthetic-materials.csv')
        properties = [{'name': 'response', 'column': 'high', 'unit': 'MPa', 'origin': 'reported'}]
        if not unknown:
            properties[0]['method'] = 'fictional-test/1'
        if property_specific_context:
            properties[0]['condition_columns'] = {'temperature': 'low_temperature'}
        if residual:
            properties.append({'name': 'simulation_response', 'column': 'baseline', 'unit': 'MPa', 'origin': 'simulation',
                'method': 'fictional-simulation/1', 'condition_columns': {'temperature': 'low_temperature'}})
        result = self.s.benchmark_data.operate('import_benchmark_dataset', {'artifact_id': blob['id'], 'name': 'Synthetic benchmark',
            'smiles_column': 'psmiles', 'name_column': 'name', 'source_ids': [self.source['id']], 'properties': properties,
            'condition_columns': {'temperature': {'column': 'temperature', 'unit': 'K'} if typed_context else 'temperature', 'composition': 'composition', 'x': 'x'}})
        return result['record']

    def rows(self, dataset):
        return self.s.benchmark_data.load(dataset['id'])[1]

    def split(self, dataset):
        return self.s.benchmark_data.operate('create_benchmark_split', {'dataset_id': dataset['id'], 'seed': 19,
            'group_by': ['identity'], 'roles': {'train': .5, 'validation': .1, 'calibration': .2, 'test': .2}})['record']

    def representation(self, dataset, values=None, context_features=None):
        rows = self.rows(dataset)
        if values is None:
            values = np.asarray([[float(row['conditions']['x'])] for row in rows])
        blob = self.blob(encode_matrix(values), 'external-embeddings.npy')
        return self.ml.operate('import_material_representation', {'dataset_id': dataset['id'], 'artifact_id': blob['id'],
            'row_ids': [r['row_id'] for r in rows], 'encoder': {'name': 'deterministic software-control encoder',
                'revision': 'fixture/1', 'weights_sha256': 'a' * 64, 'pretraining_exclusions_established': False},
            'context_features': context_features or []})['record']

    def fit(self, dataset, representation=None, split=None, kind='ridge', residual=False, **overrides):
        representation = representation or self.representation(dataset); split = split or self.split(dataset)
        data = {'dataset_id': dataset['id'], 'representation_id': representation['id'], 'split_id': split['id'],
            'model': {'kind': kind, **({'alpha': 0} if kind == 'ridge' else {})}}
        if residual:
            data.update(high_property='response', baseline_property='simulation_response', pairing_context={
                'required_keys': ['temperature', 'composition'], 'evidence_ids': [self.source['id']],
                'rationale': 'Both columns concern the same invented repeat identity, temperature and neat composition.'})
        else:
            data['property'] = 'response'
        data.update(overrides)
        return self.ml.operate('fit_material_residual_model' if residual else 'benchmark_material_model', data)

    def predictions(self, result):
        return json.loads(self.s.artifacts.read(result['result']['predictions_artifact_id']))

    def test_large_fingerprints_and_prospective_context_are_versioned_numeric_artifacts(self):
        dataset = self.dataset(count=12, typed_context=True)
        representation = self.ml.operate('build_material_representation', {'dataset_id': dataset['id'],
            'representation': {'kind': 'morgan', 'radius': 2, 'n_bits': 2048},
            'context_features': [{'key': 'temperature', 'unit': 'K', 'semantic_basis': 'nominal_test_temperature', 'availability': 'before_experiment'}]})
        payload = representation['result']
        self.assertEqual(payload['shape'], [12, 2049])
        matrix = decode_matrix(self.s.artifacts.read(payload['matrix_artifact_id']))
        self.assertTrue(np.all(matrix[:, -1] == 353))
        self.assertEqual(payload['dataset_hash'], dataset['hash']); self.assertEqual(payload['nature'], 'synthetic')
        self.assertFalse(payload['production_authorized']); self.assertEqual(payload['qualification'], 'NOT_QUALIFIED')
        with self.assertRaises(ValueError):
            self.ml.operate('build_material_representation', {'dataset_id': dataset['id'], 'representation': {'kind': 'morgan'},
                'context_features': [{'key': 'response', 'unit': 'MPa', 'semantic_basis': 'label', 'availability': 'after_experiment'}]})

    def test_imported_encoder_rows_matrix_and_checkpoint_identity_are_checked(self):
        dataset = self.dataset(count=8); rows = self.rows(dataset)
        blob = self.blob(encode_matrix(np.ones((7, 2))), 'bad-rows.npy')
        data = {'dataset_id': dataset['id'], 'artifact_id': blob['id'], 'row_ids': [r['row_id'] for r in rows],
            'encoder': {'name': 'fixture', 'revision': '1', 'weights_sha256': 'a' * 64, 'pretraining_exclusions_established': False}}
        with self.assertRaises(ValueError):self.ml.operate('import_material_representation', data)
        blob = self.blob(encode_matrix(np.full((8, 2), np.nan)), 'nan-embedding.npy'); data['artifact_id'] = blob['id']
        with self.assertRaises(ValueError):self.ml.operate('import_material_representation', data)
        representation = self.representation(dataset)
        self.assertIn('unknown', representation['payload']['warnings'][0])
        blob = self.blob(encode_matrix(np.ones((8, 2))), 'valid.npy'); data['artifact_id'] = blob['id']
        weights = self.blob(b'not the claimed bytes', 'weights.bin');data['encoder']['weights_artifact_id'] = weights['id']
        with self.assertRaisesRegex(ValueError, 'digest'):self.ml.operate('import_material_representation', data)

    def test_grouped_ridge_predictions_match_independent_line_and_replay_from_numeric_model(self):
        dataset = self.dataset(); representation = self.representation(dataset); split = self.split(dataset)
        result = self.fit(dataset, representation, split)
        self.assertEqual(result['result']['status'], 'fitted')
        self.assertLess(result['result']['metrics']['test']['mae'], 1e-8)
        by_id = {r['row_id']: r for r in self.rows(dataset)}
        for prediction in self.predictions(result):
            self.assertAlmostEqual(prediction['prediction'], 2 * float(by_id[prediction['row_id']]['conditions']['x']) + 3, places=8)
        model = json.loads(self.s.artifacts.read(result['result']['model_artifact_id']))
        self.assertEqual(model['schema'], 'polyforge.materials_numeric_model/0.1')
        self.assertEqual(set(model['training']['preprocessing_fit_row_ids']), set(split['payload']['roles']['train']))
        predicted = self.ml.operate('predict_material_model', {'model_id': result['record']['id'], 'representation_id': representation['id']})
        replay = json.loads(self.s.artifacts.read(predicted['result']['predictions_artifact_id']))
        self.assertEqual([p['prediction'] for p in replay], [p['prediction'] for p in self.predictions(result)])

    def test_missing_labels_do_not_become_zero_or_participate_in_fit(self):
        dataset = self.dataset(missing_target=True); split = self.split(dataset)
        result = self.fit(dataset, split=split)
        rows = self.rows(dataset); missing = {r['row_id'] for r in rows if r['labels']['response']['value'] is None}
        self.assertTrue(missing)
        self.assertFalse(missing.intersection(result['result']['training']['row_ids']))
        self.assertTrue(missing <= {r['row_id'] for r in result['result']['omitted_rows']})
        predicted = {r['row_id']: r for r in self.predictions(result)}
        self.assertTrue(all(predicted[key]['y_true'] is None for key in missing))

    def test_unknown_context_requires_explicit_benchmark_permission(self):
        dataset = self.dataset(unknown=True); representation = self.representation(dataset); split = self.split(dataset)
        blocked = self.fit(dataset, representation, split)
        self.assertEqual(blocked['result']['status'], 'blocked'); self.assertNotIn('model_artifact_id', blocked['result'])
        allowed = self.fit(dataset, representation, split, allow_unknown_context=True)
        self.assertEqual(allowed['result']['status'], 'fitted')
        self.assertEqual(len(allowed['result']['unknown_context_row_ids']), 40)
        self.assertTrue(any('Unknown' in warning for warning in allowed['result']['warnings']))
        self.assertFalse(allowed['result']['physical_execution_authorized'])

    def test_reconciled_dataset_needs_new_representation_and_split(self):
        dataset = self.dataset(); representation = self.representation(dataset); split = self.split(dataset)
        row = self.rows(dataset)[0]
        revised = self.s.benchmark_data.operate('reconcile_benchmark_dataset', {'dataset_id': dataset['id'], 'actor': 'Fixture researcher',
            'reason': 'Exclude a software control without overwriting its history.', 'decisions': [{'row_id': row['row_id'], 'action': 'exclude_row',
                'reason': 'Not part of revised experiment population', 'evidence_ids': [self.source['id']]}]})['record']
        with self.assertRaisesRegex(ValueError, 'exact dataset'):
            self.fit(revised, representation, split)
        self.assertEqual(self.s.ledger.get(dataset['id'])['hash'], dataset['hash'])

    def test_residual_mean_corrects_a_known_offset_and_retains_baseline_comparison(self):
        dataset = self.dataset(residual=True); result = self.fit(dataset, kind='mean', residual=True)
        payload = result['result']; self.assertEqual(payload['status'], 'fitted')
        self.assertAlmostEqual(payload['baseline_metrics']['test']['mae'], 3)
        self.assertLess(payload['metrics']['test']['mae'], 1e-10)
        self.assertEqual(payload['calibration']['unit'], 'group')
        self.assertIsNotNone(payload['calibration']['quantile'])
        self.assertTrue(all(abs(r['residual_prediction'] - 3) < 1e-10 for r in self.predictions(result)))
        self.assertEqual(payload['nature'], 'synthetic');self.assertFalse(payload['production_authorized'])

    def test_residual_pairing_does_not_invent_matching_context(self):
        dataset = self.dataset(residual=True, mismatched_pair=True)
        result = self.fit(dataset, residual=True)
        self.assertEqual(result['result']['status'], 'blocked')
        self.assertTrue(all('mismatched' in r['reason'] for r in result['result']['omitted_rows']))
        good = self.dataset(residual=True)
        with self.assertRaisesRegex(ValueError, 'temperature and composition'):
            self.fit(good, residual=True, pairing_context={'required_keys': ['temperature'], 'evidence_ids': [self.source['id']], 'rationale': 'Incomplete pairing'})

    def test_residual_prediction_needs_exact_source_backed_identity_units_and_conditions(self):
        dataset = self.dataset(residual=True); representation = self.representation(dataset)
        fitted = self.fit(dataset, representation, kind='mean', residual=True)
        request = {'model_id': fitted['record']['id'], 'representation_id': representation['id']}
        with self.assertRaises(ValueError):self.ml.operate('predict_material_model', request)
        rows = self.rows(dataset)
        manifest = {'schema': 'polyforge.material_baseline_values/0.1', 'dataset_id': dataset['id'], 'property': 'simulation_response',
            'rows': [{'row_id': r['row_id'], 'identity_key': r['identity_key'], 'unit': 'MPa', 'value': r['labels']['simulation_response']['value'],
                      'conditions': r['conditions']} for r in rows]}
        blob = self.blob(json.dumps(manifest).encode(), 'baseline.json')
        result = self.ml.operate('predict_material_model', dict(request, baseline_artifact_id=blob['id']))
        replay = json.loads(self.s.artifacts.read(result['result']['predictions_artifact_id']))
        self.assertTrue(all(abs(p['prediction'] - rows[i]['labels']['response']['value']) < 1e-10 for i, p in enumerate(replay)))
        manifest['rows'][0]['unit'] = 'GPa';bad = self.blob(json.dumps(manifest).encode(), 'wrong-unit.json')
        with self.assertRaisesRegex(ValueError, 'identity or unit'):
            self.ml.operate('predict_material_model', dict(request, baseline_artifact_id=bad['id']))

    def test_random_forest_and_mean_share_frozen_groups_without_model_pickles(self):
        dataset = self.dataset(count=24); representation = self.representation(dataset); split = self.split(dataset)
        outputs = [self.fit(dataset, representation, split, kind=kind) for kind in ('mean', 'random_forest')]
        for output in outputs:
            self.assertEqual(output['result']['split_id'], split['id'])
            model = json.loads(self.s.artifacts.read(output['result']['model_artifact_id']))
            self.assertIsInstance(model['fitted'], dict)
            self.assertEqual(output['result']['metrics']['test']['count'], len(split['payload']['roles']['test']))
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_matrix_loader_rejects_object_and_inexact_payloads(self):
        stream = io.BytesIO(); np.save(stream, np.asarray([[{'code': 'never run'}]], dtype=object), allow_pickle=True)
        with self.assertRaises(ValueError):decode_matrix(stream.getvalue())
        numeric = encode_matrix(np.ones((2, 3)))
        with self.assertRaises(ValueError):decode_matrix(numeric + b'trailing bytes')
        with self.assertRaises(ValueError):decode_matrix(numeric[:-1])

    def test_source_restriction_cannot_be_bypassed_at_representation_import(self):
        dataset = self.dataset(count=8); rows = self.rows(dataset)
        restricted = self.s.ledger.append('source', {'title': 'Restricted encoder', 'content': 'Only demonstration use', 'permitted_uses': ['demonstration']})
        raw = self.s.artifacts.put(encode_matrix(np.ones((8, 2))), 'restricted.npy', 'application/x-npy', [restricted['id']],
            {'nature': 'reported', 'permitted_uses': ['demonstration']})
        with self.assertRaisesRegex(ValueError, 'permit requested use'):
            self.ml.operate('import_material_representation', {'dataset_id': dataset['id'], 'artifact_id': raw['id'],
                'row_ids': [r['row_id'] for r in rows], 'encoder': {'name': 'fixture', 'revision': '1', 'weights_sha256': 'a' * 64, 'pretraining_exclusions_established': False}})

    def test_prospective_context_cannot_copy_a_property_target_column(self):
        original = self.dataset(count=8)
        revised = self.s.benchmark_data.operate('import_benchmark_dataset', {'artifact_id': original['payload']['raw_artifact_id'],
            'name': 'Known target-leak control', 'smiles_column': 'psmiles', 'source_ids': [self.source['id']],
            'properties': original['payload']['properties'], 'condition_columns': {'copied_response': 'high'}})['record']
        with self.assertRaisesRegex(ValueError, 'property target column'):
            self.ml.operate('build_material_representation', {'dataset_id': revised['id'], 'representation': {'kind': 'morgan'},
                'context_features': [{'key': 'copied_response', 'unit': 'MPa', 'semantic_basis': 'response leakage', 'availability': 'before_experiment'}]})

    def test_partial_embeddings_cannot_cherry_pick_a_frozen_test_cohort(self):
        dataset = self.dataset(); rows = self.rows(dataset); split = self.split(dataset)
        omitted = split['payload']['roles']['test'][0]
        subset = [r for r in rows if r['row_id'] != omitted]
        blob = self.blob(encode_matrix(np.asarray([[float(r['conditions']['x'])] for r in subset])), 'partial.npy')
        representation = self.ml.operate('import_material_representation', {'dataset_id': dataset['id'], 'artifact_id': blob['id'],
            'row_ids': [r['row_id'] for r in subset], 'encoder': {'name': 'fixture', 'revision': '1',
                'weights_sha256': 'a' * 64, 'pretraining_exclusions_established': False}})['record']
        with self.assertRaisesRegex(ValueError, 'every frozen split row'):
            self.fit(dataset, representation, split)

    def test_residual_prediction_replays_property_specific_context_overrides(self):
        dataset = self.dataset(residual=True, mismatched_pair=True, property_specific_context=True)
        representation = self.representation(dataset); fitted = self.fit(dataset, representation, kind='mean', residual=True)
        self.assertEqual(fitted['result']['status'], 'fitted')
        rows = self.rows(dataset)
        self.assertNotEqual(rows[0]['conditions']['temperature'], rows[0]['labels']['simulation_response']['conditions']['temperature'])
        manifest = {'schema': 'polyforge.material_baseline_values/0.1', 'dataset_id': dataset['id'], 'property': 'simulation_response',
            'rows': [{'row_id': r['row_id'], 'identity_key': r['identity_key'], 'unit': 'MPa',
                      'value': r['labels']['simulation_response']['value'], 'conditions': r['labels']['simulation_response']['conditions']} for r in rows]}
        blob = self.blob(json.dumps(manifest).encode(), 'property-context-baselines.json')
        result = self.ml.operate('predict_material_model', {'model_id': fitted['record']['id'], 'representation_id': representation['id'], 'baseline_artifact_id': blob['id']})
        self.assertEqual(result['result']['status'], 'predicted')
        manifest['rows'][0]['conditions'] = rows[0]['conditions']; wrong = self.blob(json.dumps(manifest).encode(), 'shared-context-is-not-target-context.json')
        with self.assertRaisesRegex(ValueError, 'condition/composition'):
            self.ml.operate('predict_material_model', {'model_id': fitted['record']['id'], 'representation_id': representation['id'], 'baseline_artifact_id': wrong['id']})

    def test_context_unknown_screening_cannot_pair_nested_unknown_temperatures(self):
        dataset=self.dataset(residual=True);decisions=[]
        for row in self.rows(dataset):
            conditions=dict(row['conditions'],temperature={'value':None,'unit':'K'})
            for prop in ('response','simulation_response'):
                decisions.append({'row_id':row['row_id'],'action':'accept_label','property':prop,
                    'conditions':conditions,'evidence_ids':[self.source['id']],
                    'reason':'Fixture retains a value with unknown temperature; screening must not imply a matching pair.'})
        revised=self.s.benchmark_data.operate('reconcile_benchmark_dataset',{'dataset_id':dataset['id'],
            'actor':'Fixture reviewer','reason':'Preserve nested unknown temperature quantities','decisions':decisions})['record']
        result=self.fit(revised,residual=True,allow_unknown_context=True)
        self.assertEqual(result['result']['status'],'blocked')
        self.assertEqual(len(result['result']['omitted_rows']),40)
        self.assertTrue(all('temperature' in row['reason'] for row in result['result']['omitted_rows']))

    def test_worker_failure_preserves_source_linked_diagnostics_and_failed_result(self):
        class FailedWorker:
            def call(self, operation, data):
                raise MaterialsWorkerError('Deliberate external worker failure', 'retained worker stderr')
        dataset = self.dataset(); representation = self.representation(dataset); split = self.split(dataset)
        failing = MaterialML(self.s, FailedWorker())
        with self.assertRaisesRegex(ValueError, 'Deliberate external worker failure') as error:
            failing.operate('benchmark_material_model', {'dataset_id': dataset['id'], 'representation_id': representation['id'],
                'split_id': split['id'], 'property': 'response', 'model': {'kind': 'mean'}})
        failure = self.s.ledger.get(error.exception.result_record_id)
        self.assertEqual(failure['kind'], 'material_worker_failure'); self.assertEqual(failure['payload']['status'], 'failed')
        diagnostics = json.loads(self.s.artifacts.read(failure['payload']['diagnostics_artifact_id']))
        self.assertEqual(diagnostics['stderr'], 'retained worker stderr')
        ancestry = self.s.ledger.package(failure['id'])
        self.assertTrue({dataset['id'], representation['id'], split['id']} <= {r['id'] for r in ancestry['records']})
