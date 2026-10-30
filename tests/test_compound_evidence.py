"""Exact compound genealogy, independent groups and response eligibility."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.compound_evidence import CompoundEvidence, convert
from polyforge.ledger import canonical
from polyforge.service import Service
from tests.compound_fixture import seed_compound_fixture


class CompoundEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.directory.name) / 'ledger.sqlite3')
        self.evidence = CompoundEvidence(self.service)
        self.ids = seed_compound_fixture(self.service)

    def tearDown(self):
        self.directory.cleanup()

    def blob(self, rows, parents=None, **metadata):
        return self.service.artifacts.put(canonical({'schema': 'polyforge.compound_rows/0.1', 'rows': rows}).encode(),
            'compound-controls.json', 'application/json', parents or [self.ids['source_id']],
            dict({'nature': 'synthetic', 'permitted_uses': ['research']}, **metadata))

    def imported(self, rows=None):
        artifact = self.blob(rows) if rows is not None else self.service.ledger.get(self.ids['artifact_id'])
        return self.evidence.operate('import_compound_evidence', {'plan_id': self.ids['plan_id'], 'artifact_id': artifact['id']})

    def test_recipe_and_batch_genealogy_produce_exact_supplied_fractions_and_five_heads(self):
        dataset = self.imported()['record']
        record, rows = self.evidence.load(dataset['id'])
        self.assertEqual(len(rows), 34)
        self.assertEqual(record['payload']['nature'], 'synthetic')
        profile = self.evidence.ref(self.ids['profile_id'])['payload']
        self.assertEqual({v['ingredient_id']: v['mass_fraction'] for v in profile['components']}, {'matrix': .8, 'filler': .19, 'stabilizer': .01})
        for target in self.ids['targets']:
            view = self.evidence.materialize(dataset['id'], target['id'])
            self.assertEqual(len(view['eligible_case_ids']), 34)
            self.assertEqual(view['matrix'].shape[0], 34)
            self.assertTrue(view['feature_names'][0].startswith('comp:'))
        self.assertEqual(len({v['group_id'] for v in rows}), 17)

    def test_unknown_and_censored_responses_are_retained_without_becoming_labels(self):
        rows = deepcopy(self.ids['rows'])
        rows[0]['responses']['strength']['value'] = None
        rows[1]['responses']['strength']['qualifier'] = '<'
        rows[2]['responses']['strength']['uncertainty'] = None
        dataset = self.imported(rows)['record']
        _, normalized = self.evidence.load(dataset['id'])
        self.assertIsNone(normalized[0]['responses']['strength']['value'])
        self.assertEqual(normalized[1]['responses']['strength']['qualifier'], '<')
        view = self.evidence.materialize(dataset['id'], 'strength')
        self.assertEqual(len(view['eligible_case_ids']), 31)
        self.assertEqual(view['labels'][:3], [None, None, None])
        self.assertEqual(len(self.evidence.materialize(dataset['id'], 'viscosity')['eligible_case_ids']), 34)

    def test_query_keeps_feature_eligibility_separate_from_absent_labels(self):
        artifact, rows = self.evidence.query(self.ids['plan_id'], self.ids['query_artifact_id'])
        view = self.evidence.view(self.evidence.frozen_plan(self.ids['plan_id']), rows, 'strength')
        self.assertEqual(view['eligible_case_ids'], [])
        self.assertEqual(view['feature_eligible_case_ids'], [rows[0]['case_id']])
        self.assertEqual(view['labels'], [None])

    def test_corrupted_source_is_refused_before_any_original_bytes_are_read(self):
        source = self.service.ledger.get(self.ids['source_id'])
        with self.service.ledger.connect() as db:
            db.execute('UPDATE records SET payload=? WHERE id=?', (canonical(dict(source['payload'], content='changed')), source['id']))
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('bytes read')):
            with self.assertRaisesRegex(ValueError, 'hash'):
                self.imported()

    def test_shared_lot_cannot_cross_independent_partition_roles(self):
        plan = deepcopy(self.evidence.frozen_plan(self.ids['plan_id'])['payload']['input_snapshot'])
        training = self.evidence.ref(plan['partition_batches']['train'][0])
        validation = self.evidence.ref(plan['partition_batches']['validation'][0])
        forged = self.service.ledger.append('development_batch', dict(validation['payload'], lot_id=training['payload']['lot_id']),
                                             list(dict.fromkeys(validation['parents'] + [training['payload']['lot_id']])))
        plan['partition_batches']['validation'][0] = forged['id']
        with self.assertRaisesRegex(ValueError, 'group|partition|lot'):
            self.evidence.record('compound_study_plan', plan)

    def test_longitudinal_ageing_rows_remain_one_group_and_duplicate_aliases_fail(self):
        rows = deepcopy(self.ids['rows'])
        aged = deepcopy(rows[0]); aged['case_id'] = 'same_specimen_later_ageing'
        aged['features']['exposure_hours']['value'] += 100
        aged['responses']['uv_retention']['value'] -= .05
        dataset = self.imported(rows + [aged])['record']
        _, normalized = self.evidence.load(dataset['id'])
        self.assertEqual(len(normalized), 35)
        self.assertEqual(normalized[0]['group_id'], normalized[-1]['group_id'])
        self.assertEqual(len({r['group_id'] for r in normalized}), 17)
        duplicate = deepcopy(rows[0]); duplicate['case_id'] = 'aliased_same_measurement'
        with self.assertRaisesRegex(ValueError, 'Duplicate specimen'):
            self.imported(rows + [duplicate])

    def test_known_source_scope_contradiction_is_rejected_before_bytes(self):
        artifact = self.blob(self.ids['rows'], scope={'grade_id': 'grade:unrelated'})
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('bytes read')):
            with self.assertRaisesRegex(ValueError, 'scope'):
                self.evidence.imported({'plan_id': self.ids['plan_id'], 'artifact_id': artifact['id']})

    def test_basis_units_and_target_conditions_do_not_silently_change(self):
        rows = deepcopy(self.ids['rows'])
        rows[0]['features']['test_temperature_K'] = {'value': 26.85, 'unit': 'C', 'basis': 'prescribed'}
        dataset = self.imported(rows)['record']
        _, normalized = self.evidence.load(dataset['id'])
        self.assertAlmostEqual(normalized[0]['features']['test_temperature_K'], 300.)
        rows[0]['features']['test_temperature_K']['basis'] = 'actual_before_test'
        with self.assertRaisesRegex(ValueError, 'basis'):
            self.imported(rows)
        rows = deepcopy(self.ids['rows']); rows[0]['responses']['strength']['unit'] = 's'
        with self.assertRaisesRegex(ValueError, 'unit'):
            self.imported(rows)
        rows = deepcopy(self.ids['rows']); rows[0]['conditions']['strength'] = None
        dataset = self.imported(rows)['record']
        self.assertNotIn(rows[0]['case_id'], self.evidence.materialize(dataset['id'], 'strength')['eligible_case_ids'])

    def test_expanded_uncertainty_needs_explicit_coverage_factor(self):
        rows = deepcopy(self.ids['rows'])
        rows[0]['responses']['strength'].update(uncertainty=4., uncertainty_kind='expanded', coverage_factor=2.)
        rows[1]['responses']['strength'].update(uncertainty=4., uncertainty_kind='expanded', coverage_factor=None)
        rows[2]['responses']['strength'].update(uncertainty=4., uncertainty_kind=None)
        dataset = self.imported(rows)['record']
        _, normalized = self.evidence.load(dataset['id'])
        self.assertEqual(normalized[0]['responses']['strength']['uncertainty'], 2.)
        self.assertEqual(normalized[0]['responses']['strength']['reported_uncertainty'], 4.)
        view = self.evidence.materialize(dataset['id'], 'strength')
        self.assertIn(rows[0]['case_id'], view['eligible_case_ids'])
        self.assertNotIn(rows[1]['case_id'], view['eligible_case_ids'])
        self.assertNotIn(rows[2]['case_id'], view['eligible_case_ids'])

    def test_simulations_predictions_and_unknown_origins_are_excluded_from_measured_heads(self):
        rows = deepcopy(self.ids['rows'])
        for index, origin in enumerate(('simulation', 'prediction', 'unknown')):
            rows[index]['responses']['strength']['origin'] = origin
        dataset = self.imported(rows)['record']
        view = self.evidence.materialize(dataset['id'], 'strength')
        self.assertEqual(view['labels'][:3], [None, None, None])
        self.assertEqual(view['actual_measurement_case_ids'], [])
        self.assertEqual(view['evidence_classification'], ['synthetic_control'])

    def test_simulation_artifact_defeats_a_contrary_measured_claim(self):
        rows = deepcopy(self.ids['rows'])
        for row in rows:
            row['responses']['strength']['origin'] = 'measured'
        artifact = self.blob(rows, nature='simulation')
        dataset = self.evidence.imported({'plan_id': self.ids['plan_id'], 'artifact_id': artifact['id']})['record']
        view = self.evidence.materialize(dataset['id'], 'strength')
        self.assertEqual(view['eligible_case_ids'], [])
        self.assertTrue(all(row['responses']['strength']['effective_origin'] == 'simulation' for row in view['rows']))

    def test_feedstock_lot_independence_unions_shared_raw_materials(self):
        plan = deepcopy(self.evidence.frozen_plan(self.ids['plan_id'])['payload']['input_snapshot'])
        plan['independence_unit'] = 'feedstock_lots'
        record = self.evidence.record('compound_study_plan', plan)
        with self.assertRaisesRegex(ValueError, 'group.*crosses'):
            self.evidence.imported({'plan_id': record['id'], 'artifact_id': self.ids['artifact_id']})

    def test_prediction_query_cannot_supply_labels_or_untrained_ingredients(self):
        rows = deepcopy(self.ids['query_rows']); rows[0]['responses'] = deepcopy(self.ids['rows'][0]['responses'])
        artifact = self.blob(rows)
        with self.assertRaisesRegex(ValueError, 'cannot provide'):
            self.evidence.query(self.ids['plan_id'], artifact['id'])
        rows = deepcopy(self.ids['query_rows']); rows[0]['component_lot_ids']['matrix'] = self.ids['component_lot_ids']['filler']
        artifact = self.blob(rows)
        with self.assertRaisesRegex(ValueError, 'another exact grade'):
            self.evidence.query(self.ids['plan_id'], artifact['id'])

    def test_freshly_hashed_profile_and_dataset_forgeries_do_not_reproduce_sources(self):
        profile = self.evidence.ref(self.ids['profile_id'])
        payload = deepcopy(profile['payload']); payload['components'][0]['mass_fraction'] = .9
        forged = self.service.ledger.append('compound_profile', payload, profile['parents'])
        with self.assertRaisesRegex(ValueError, 'reproduce'):
            self.evidence.frozen_profile(forged['id'])
        dataset = self.imported()['record']
        payload = deepcopy(dataset['payload']); payload['role_group_counts']['test'] = 900
        forged = self.service.ledger.append('compound_dataset', payload, dataset['parents'])
        with self.assertRaisesRegex(ValueError, 'reproduce'):
            self.evidence.load(forged['id'])

    def test_collection_has_blank_values_and_empty_evidence_stays_blocked(self):
        result = self.evidence.collection({'plan_id': self.ids['plan_id']})['result']
        document = __import__('json').loads(self.service.artifacts.read(result['artifact_ids'][0]))
        self.assertEqual(len(document['rows']), 34)
        self.assertTrue(all(v['value'] is None and v['uncertainty'] is None and v['origin'] == 'unknown'
                            for row in document['rows'] for v in row['responses'].values()))
        csv_rows = list(__import__('csv').DictReader(__import__('io').StringIO(self.service.artifacts.read(result['artifact_ids'][1]).decode())))
        self.assertEqual(len(csv_rows), 170)
        self.assertTrue(all(r['origin'] == 'unknown' and r['value'] == '' and r['uncertainty_kind'] == '' for r in csv_rows))
        dataset = self.imported([])['record']
        self.assertEqual(dataset['payload']['status'], 'blocked_no_compound_measurements')
        audit = self.evidence.audit({'dataset_id': dataset['id']})['result']
        self.assertEqual(audit['status'], 'blocked_missing_compound_evidence')
        self.assertFalse(audit['actual_compound_evidence_present'])

    def test_response_namespace_is_not_a_prospective_feature(self):
        plan = deepcopy(self.evidence.frozen_plan(self.ids['plan_id'])['payload']['input_snapshot'])
        plan['features'].append({'key': 'label_strength', 'unit': 'MPa', 'role': 'process', 'quantity_kind': 'generic', 'basis': 'prescribed'})
        with self.assertRaisesRegex(ValueError, 'namespace'):
            self.evidence.record('compound_study_plan', plan)

    def test_json_duplicate_keys_nonfinite_underflow_and_unknown_fields_are_refused(self):
        contents = [b'{"schema":"polyforge.compound_rows/0.1","rows":[],"rows":[]}',
                    b'{"schema":"polyforge.compound_rows/0.1","rows":[],"x":NaN}',
                    b'{"schema":"polyforge.compound_rows/0.1","rows":[],"x":1e-9999}',
                    b'{"schema":"polyforge.compound_rows/0.1","rows":[],"extra":1}']
        for raw in contents:
            artifact = self.service.artifacts.put(raw, 'malformed.json', 'application/json', [self.ids['source_id']],
                {'nature': 'synthetic', 'permitted_uses': ['research']})
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.evidence.imported({'plan_id': self.ids['plan_id'], 'artifact_id': artifact['id']})

    def test_declared_source_method_conflicts_and_nulls_are_not_lost(self):
        source = self.service.record('source', {'title': 'Fictional mismatched method source', 'origin': 'local',
            'nature': 'synthetic', 'content': 'Declared incompatible source method.', 'permitted_uses': ['research'],
            'scope': {'method_revision': 'wrong-method/1'}})
        rows = deepcopy(self.ids['rows']); rows[0]['responses']['strength']['source_id'] = source['id']
        with self.assertRaisesRegex(ValueError, 'method_revision'):
            self.imported(rows)
        source = self.service.record('source', {'title': 'Fictional unreported method source', 'origin': 'local',
            'nature': 'synthetic', 'content': 'Unknown source method stays unknown.', 'permitted_uses': ['research'],
            'scope': {'method_revision': None}})
        rows[0]['responses']['strength']['source_id'] = source['id']
        dataset = self.imported(rows)['record']
        view = self.evidence.materialize(dataset['id'], 'strength')
        self.assertNotIn(rows[0]['case_id'], view['eligible_case_ids'])
        self.assertIn('source_method_revision_unknown', view['exclusions'][0]['reasons'])

    def test_source_condition_mismatch_is_refused_and_opaque_chemistry_stays_unknown(self):
        source = self.service.record('source', {'title': 'Fictional wrong-temperature source', 'origin': 'local',
            'nature': 'synthetic', 'content': 'Conflicting measured condition.', 'permitted_uses': ['research'],
            'scope': {'conditions': {'test_temperature_K': {'value': 500, 'unit': 'K'}}}})
        rows = deepcopy(self.ids['rows']); rows[0]['responses']['strength']['source_id'] = source['id']
        with self.assertRaisesRegex(ValueError, 'normalized compound feature'):
            self.imported(rows)
        self.assertTrue(self.evidence.frozen_profile(self.ids['profile_id'])['payload']['undisclosed_constituents'])

    def test_explicit_synthetic_response_taints_otherwise_reported_ancestry(self):
        ids = seed_compound_fixture(self.service, source_nature='reported', response_origin='synthetic')
        dataset = self.evidence.imported({'plan_id': ids['plan_id'], 'artifact_id': ids['artifact_id']})['record']
        self.assertEqual(dataset['payload']['nature'], 'synthetic')
        self.assertEqual(dataset['payload']['evidence_classification'], ['synthetic_control'])
        view = self.evidence.materialize(dataset['id'], 'strength')
        self.assertEqual(len(view['eligible_case_ids']), 34)
        self.assertEqual(view['actual_measurement_case_ids'], [])
        self.assertTrue(all(row['nature'] == 'synthetic' for row in view['rows']))

    def test_temperature_responses_require_explicit_absolute_or_interval_kind(self):
        plan = deepcopy(self.evidence.frozen_plan(self.ids['plan_id'])['payload']['input_snapshot'])
        target = deepcopy(plan['targets'][1]); target.update(family='thermal', property='thermal_transition', unit='K')
        plan['targets'] = [target]
        with self.assertRaisesRegex(ValueError, 'Temperature'):
            self.evidence.record('compound_study_plan', plan)
        for kind, expected in [('absolute_temperature', 313.15), ('temperature_interval', 40.)]:
            target['quantity_kind'] = kind
            record = self.evidence.record('compound_study_plan', plan)
            rows = deepcopy(self.ids['rows'])
            for row in rows:
                response = row['responses']['strength']; response.update(value=40., unit='C', uncertainty=4., uncertainty_kind='expanded', coverage_factor=2.)
                row['responses'] = {'strength': response}; row['conditions'] = {'strength': target['fixed_conditions']}
            artifact = self.blob(rows)
            dataset = self.evidence.imported({'plan_id': record['id'], 'artifact_id': artifact['id']})['record']
            _, normalized = self.evidence.load(dataset['id'])
            self.assertAlmostEqual(normalized[0]['responses']['strength']['value'], expected)
            self.assertAlmostEqual(normalized[0]['responses']['strength']['uncertainty'], 2.)

    def test_confirmation_parser_accepts_fresh_declared_batches_and_keeps_responses(self):
        profile = self.evidence.frozen_profile(self.ids['profile_id'])
        lot = self.service.record('lot', {'name': 'Fictional future-lot control', 'grade_id': self.ids['grade_id'], 'nature': 'synthetic'},
            [self.ids['source_id']])
        batch = self.service.record('development_batch', {'name': 'Fictional untouched confirmation',
            'definition_id': profile['payload']['definition_id'], 'lot_id': lot['id'], 'quantity_kg': 1.,
            'samples': [{'sample_id': 'future_A', 'state': 'planned', 'quantity_kg': .1}], 'source_ids': [self.ids['source_id']]})
        row = deepcopy(self.ids['rows'][0]); row.update(case_id='future_A', batch_id=batch['id'], sample_id='future_A')
        artifact = self.blob([row])
        _, normalized = self.evidence.confirmation(self.ids['plan_id'], artifact['id'])
        self.assertEqual(normalized[0]['role'], 'confirmation')
        self.assertEqual(normalized[0]['responses']['strength']['value'], 40.)
        self.assertIn('lot:' + lot['id'], normalized[0]['independence_keys'])

    def test_phr_uses_total_supplied_mass_instead_of_misreading_weight_percent(self):
        recipe = self.service.record('formulation_revision', {'name': 'Fictional PHR normalization control',
            'formulation': {'basis': 'phr', 'ingredients': [
                {'id': 'resin', 'role': 'resin', 'grade_id': self.ids['component_grade_ids']['matrix'], 'amount': 100},
                {'id': 'glass', 'role': 'filler', 'grade_id': self.ids['component_grade_ids']['filler'], 'amount': 25}]},
            'source_ids': [self.ids['source_id']]})
        definition = self.service.record('material_definition', {'name': 'Fictional PHR compound',
            'material_id': self.ids['material_id'], 'grade_id': self.ids['grade_id'],
            'formulation_id': recipe['id'], 'source_ids': [self.ids['source_id']]})
        profile = self.evidence.record('compound_profile', {'name': 'Fictional PHR profile',
            'definition_id': definition['id'], 'process': 'injection_moulding',
            'component_roles': {'resin': 'matrix', 'glass': 'filler'}, 'source_ids': [self.ids['source_id']]})
        self.assertEqual({c['ingredient_id']: c['mass_fraction'] for c in profile['payload']['components']}, {'resin': .8, 'glass': .2})

    def test_restricted_original_artifact_is_refused_before_byte_access(self):
        source = self.service.record('source', {'title': 'Restricted rights control', 'origin': 'local',
            'nature': 'synthetic', 'content': 'Research is not a permitted use.', 'permitted_uses': ['commercial']})
        artifact = self.blob(self.ids['rows'], parents=[source['id']])
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('bytes read')):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.evidence.imported({'plan_id': self.ids['plan_id'], 'artifact_id': artifact['id']})

    def test_nonzero_uncertainty_conversion_cannot_underflow_into_exact_zero(self):
        rows = deepcopy(self.ids['rows'])
        rows[0]['responses']['strength'].update(value=40e6, unit='Pa', uncertainty=1e-320)
        with self.assertRaisesRegex(ValueError, 'underflow'):
            self.imported(rows)
        self.assertEqual(convert(273.15, 'K', 'C', 'absolute_temperature'), 0.)

    def test_positive_supplied_ingredient_cannot_normalize_into_absent_fraction(self):
        recipe = self.service.record('formulation_revision', {'name': 'Fictional extreme ingredient control',
            'formulation': {'basis': 'mass_as_supplied', 'ingredients': [
                {'id': 'resin', 'role': 'resin', 'grade_id': self.ids['component_grade_ids']['matrix'], 'amount': 1e12},
                {'id': 'filler', 'role': 'filler', 'grade_id': self.ids['component_grade_ids']['filler'], 'amount': 1e-320}]},
            'source_ids': [self.ids['source_id']]})
        definition = self.service.record('material_definition', {'name': 'Fictional extreme compound',
            'material_id': self.ids['material_id'], 'grade_id': self.ids['grade_id'],
            'formulation_id': recipe['id'], 'source_ids': [self.ids['source_id']]})
        with self.assertRaisesRegex(ValueError, 'underflow'):
            self.evidence.record('compound_profile', {'name': 'Fictional unrepresentable fraction',
                'definition_id': definition['id'], 'process': 'injection_moulding',
                'component_roles': {'resin': 'matrix', 'filler': 'filler'}, 'source_ids': [self.ids['source_id']]})

    def scope_carrier(self, scope):
        material = self.service.record('material', {'name': 'Fictional source-carrier material',
            'family': 'thermoplastic', 'nature': 'synthetic'}, [self.ids['source_id']])
        declared = dict(scope)
        if declared.get('material_id') == 'OTHER_MATERIAL':
            declared['material_id'] = material['id']
        source = self.service.record('source', {'title': 'Fictional scoped source behind typed carrier',
            'content': 'Synthetic provenance-graph scope regression; no real experiment.', 'origin': 'local',
            'nature': 'synthetic', 'permitted_uses': ['research'], 'scope': declared})
        carrier = self.service.record('material_definition', {'name': 'Fictional typed source carrier',
            'material_id': material['id'], 'source_ids': [source['id']]})
        return source, carrier

    def test_typed_carrier_cannot_launder_original_artifact_source_scope_before_reads(self):
        _, carrier = self.scope_carrier({'material_id': 'OTHER_MATERIAL'})
        artifact = self.blob(self.ids['rows'], parents=[carrier['id']])
        before = self.service.ledger.list()
        with patch.object(self.service.artifacts, 'read', wraps=self.service.artifacts.read) as reads:
            with self.assertRaisesRegex(ValueError, 'scope.*material_id'):
                self.evidence.imported({'plan_id': self.ids['plan_id'], 'artifact_id': artifact['id']})
            self.assertEqual(reads.call_count, 0)
        self.assertEqual(self.service.ledger.list(), before)

    def test_response_source_scopes_and_explicit_unknowns_survive_typed_carriers(self):
        for scope, error, diagnostic in [
            ({'method_revision': 'wrong-method/1'}, 'method_revision', None),
            ({'conditions': {'test_temperature_K': {'value': 500, 'unit': 'K'}}}, 'normalized compound feature', None),
            ({'method_revision': None}, None, 'source_method_revision_unknown'),
            ({'conditions': None}, None, 'source_conditions_unknown'),
        ]:
            with self.subTest(scope=scope):
                _, carrier = self.scope_carrier(scope)
                wrapper = self.service.artifacts.put(b'Fictional response source bytes', 'response-source.txt',
                    'text/plain', [carrier['id']], {'nature': 'synthetic', 'permitted_uses': ['research']})
                rows = deepcopy(self.ids['rows'])
                rows[0]['responses']['strength']['source_id'] = wrapper['id']
                if error:
                    before = self.service.ledger.list()
                    with self.assertRaisesRegex(ValueError, error):
                        self.imported(rows)
                    # Only the caller-owned original row artifact can precede
                    # rejection; no normalized dataset/result is retained.
                    added = self.service.ledger.list()[len(before):]
                    self.assertTrue(all(r['kind'] == 'evidence_artifact' for r in added))
                else:
                    dataset = self.imported(rows)['record']
                    view = self.evidence.materialize(dataset['id'], 'strength')
                    self.assertNotIn(rows[0]['case_id'], view['eligible_case_ids'])
                    excluded = next(r for r in view['exclusions'] if r['case_id'] == rows[0]['case_id'])
                    self.assertIn(diagnostic, excluded['reasons'])

    def test_ingredient_data_sheet_can_support_context_but_not_a_compound_measurement(self):
        grade_id = self.ids['component_grade_ids']['matrix']
        material_id = self.service.ledger.get(grade_id)['payload']['material_id']
        tds = self.service.record('source', {'title': 'Fictional matrix grade context',
            'content': 'Synthetic ingredient data sheet; not a finished compound measurement.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'scope': {'material_id': material_id, 'grade_id': grade_id}})
        profile = deepcopy(self.evidence.frozen_profile(self.ids['profile_id'])['payload']['input_snapshot'])
        profile['source_ids'].append(tds['id'])
        profiled = self.evidence.record('compound_profile', profile)
        artifact = self.blob(self.ids['rows'], parents=[profiled['id']])
        dataset = self.evidence.imported({'plan_id': self.ids['plan_id'], 'artifact_id': artifact['id']})
        self.assertEqual(dataset['result']['row_count'], 34)
        rows = deepcopy(self.ids['rows'])
        rows[0]['responses']['strength']['source_id'] = tds['id']
        with self.assertRaisesRegex(ValueError, 'scope.*material_id'):
            self.imported(rows)

    def test_explicit_unknown_response_material_cannot_borrow_the_row_identity(self):
        source = self.service.record('source', {'title': 'Fictional report with unknown compound identity',
            'content': 'Synthetic report has not identified its tested material.', 'origin': 'local',
            'nature': 'synthetic', 'permitted_uses': ['research'], 'scope': {'material_id': None}})
        rows = deepcopy(self.ids['rows'])
        rows[0]['responses']['strength']['source_id'] = source['id']
        dataset = self.imported(rows)['record']
        view = self.evidence.materialize(dataset['id'], 'strength')
        self.assertNotIn(rows[0]['case_id'], view['eligible_case_ids'])
        excluded = next(r for r in view['exclusions'] if r['case_id'] == rows[0]['case_id'])
        self.assertIn('source_material_id_unknown', excluded['reasons'])


if __name__ == '__main__':
    unittest.main()
