"""Source-bound molecular worker and replay contracts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.ledger import canonical
from polyforge.molecular_screening import FLAGS, MolecularScreening
from polyforge.ml_worker import MaterialsWorkerError
from polyforge.service import Service


def screening_profile():
    return {'fingerprint': {'radius': 2, 'n_bits': 512},
            'required_smarts': [], 'forbidden_smarts': [],
            'descriptor_bounds': [], 'objectives': [],
            'selection': {'budget': 3, 'max_pair_similarity': 1, 'require_novel': False}}


class MolecularScreeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.temp.name) / 'screening.sqlite3')
        self.domain = MolecularScreening(self.service)
        self.source = self.service.record('source', {'title': 'Invented molecular controls',
            'content': 'Software fixture, not measured material evidence.', 'origin': 'local',
            'nature': 'synthetic', 'permitted_uses': ['research']})
        self.material = self.service.record('material', {'name': 'Fixture ASA', 'family': 'ASA'})
        self.definition = self.service.record('material_definition', {'name': 'Fixture material definition',
            'material_id': self.material['id'], 'source_ids': [self.source['id']], 'input_quantities': {}})

    def tearDown(self):
        self.temp.cleanup()

    def declaration(self, **changes):
        result = {'name': 'Bounded additive research', 'material_definition_id': self.definition['id'],
            'process': 'injection_moulding', 'machine_id': None, 'reference_state': 'conditioned_23C',
            'component_role': 'additive', 'profile': screening_profile(), 'source_ids': [self.source['id']]}
        result.update(changes)
        return result

    def plan(self, **changes):
        return self.domain.record('molecular_screening_plan', self.declaration(**changes))

    def document(self, plan, role='candidates', **changes):
        result = {'schema': 'polyforge.molecular_candidate_rows/0.1', 'plan_id': plan['id'],
            'plan_hash': plan['hash'], 'material_definition_id': self.definition['id'], 'role': role,
            'origin': 'synthetic', 'producer': {'name': 'Declared software control', 'revision': '1',
            'model_artifact_id': None}, 'rows': [{'row_id': 'ethanol', 'smiles': 'CCO'},
            {'row_id': 'alias', 'smiles': 'OCC'}, {'row_id': 'missing', 'smiles': None}]}
        result.update(changes)
        return result

    def blob(self, document=None, raw=None, parents=None, metadata=None):
        return self.service.artifacts.put(raw if raw is not None else canonical(document).encode(),
            'molecular-rows.json', 'application/json', [self.source['id']] if parents is None else parents,
            {'nature': 'synthetic', 'permitted_uses': ['research'], **(metadata or {})})

    def screen(self, plan=None, artifact=None, reference=None):
        plan = plan or self.plan()
        artifact = artifact or self.blob(self.document(plan))
        return self.domain.operate('screen_molecular_candidates', {'plan_id': plan['id'],
            'candidate_artifact_id': artifact['id'], 'reference_artifact_id': reference['id'] if reference else None})

    def source_with_scope(self, name, scope, parents=None, uses=None):
        return self.service.record('source', {'title': name, 'content': 'Declared synthetic context',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': uses or ['research'],
            'scope': scope}, parents)

    def grade(self, name, material=None):
        return self.service.record('grade', {'name': name, 'supplier': 'Fixture',
            'specification_revision': '1', 'material_id': (material or self.material)['id']})

    def test_plan_preserves_declared_profile_and_unknown_scope_without_worker(self):
        declaration = self.declaration()
        before = deepcopy(declaration)
        with patch.object(self.service.material_ml.worker, 'call', side_effect=AssertionError('Worker used')):
            plan = self.domain.record('molecular_screening_plan', declaration)
        self.assertEqual(declaration, before)
        self.assertEqual(plan['payload']['profile'], before['profile'])
        self.assertEqual(plan['payload']['material_definition_hash'], self.definition['hash'])
        self.assertIsNone(plan['payload']['scope']['grade_id'])
        self.assertIsNone(plan['payload']['scope']['machine_id'])

    def test_restricted_reference_prevents_any_original_artifact_read(self):
        plan = self.plan()
        restricted = self.service.record('source', {'title': 'Restricted', 'content': 'Display only',
            'origin': 'local', 'permitted_uses': ['display']})
        candidate = self.blob(self.document(plan))
        reference = self.blob(self.document(plan, role='reference'), parents=[restricted['id']])
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read occurred')):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.screen(plan, candidate, reference)

    def test_actual_worker_preserves_aliases_unknown_rows_and_replays(self):
        result = self.screen()
        self.assertEqual([r['row_id'] for r in result['result']['rows']], ['ethanol', 'alias', 'missing'])
        self.assertEqual(result['result']['selected_ids'], ['alias'])
        self.assertIsNone(result['result']['metrics']['novel_fraction'])
        self.assertEqual(result['result']['qualification'], 'NOT_QUALIFIED')
        proof = self.domain.operate('verify_molecular_screening', {'screening_id': result['record']['id']})
        self.assertEqual(proof['result']['status'], 'verified_computation')

    def test_no_supported_candidates_preserve_zero_denominator_unknowns(self):
        plan = self.plan()
        artifact = self.blob(self.document(plan, rows=[{'row_id': 'missing', 'smiles': None},
            {'row_id': 'invalid', 'smiles': 'not-a-molecule'}, {'row_id': 'repeat_unit', 'smiles': '*CC*'}]))
        result = self.screen(plan, artifact)['result']
        self.assertEqual(result['status'], 'no_selected_candidate')
        self.assertEqual(result['selected_ids'], [])
        self.assertEqual(result['metrics']['supported_count'], 0)
        self.assertEqual(result['pairwise_similarity'], {'row_ids': [], 'matrix': []})
        for key in ('unique_fraction', 'novel_fraction', 'nearest_reference_similarity_mean', 'internal_diversity'):
            self.assertIsNone(result['metrics'][key])
        self.assertEqual(result['rows'][2]['original_smiles'], '*CC*')
        self.assertFalse(result['rows'][2]['supported'])

    def test_actual_worker_applies_declared_constraints_and_preserves_objective_weights(self):
        profile = screening_profile()
        profile['required_smarts'] = [{'id': 'oxygen', 'smarts': 'O'}]
        profile['forbidden_smarts'] = [{'id': 'nitrogen', 'smarts': 'N'}]
        profile['descriptor_bounds'] = [{'descriptor': 'MolWt', 'unit': 'g/mol', 'lower': 30, 'upper': 100}]
        profile['objectives'] = [
            {'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'target', 'target': 46.069, 'tolerance': 10, 'weight': 3},
            {'descriptor': 'NumHDonors', 'unit': 'count', 'goal': 'maximize', 'lower': 0, 'upper': 2, 'weight': 1}]
        profile['selection']['budget'] = 1
        plan = self.plan(profile=profile)
        artifact = self.blob(self.document(plan, rows=[{'row_id': 'ethanol', 'smiles': 'CCO'},
            {'row_id': 'ether', 'smiles': 'COC'}, {'row_id': 'amine', 'smiles': 'CCN'}]))
        result = self.screen(plan, artifact)['result']
        self.assertEqual(result['profile'], profile)
        self.assertEqual(result['selected_ids'], ['ethanol'])
        scores = result['rows'][0]['objective_scores']
        self.assertEqual([row['weight'] for row in scores], [3, 1])
        self.assertEqual([row['normalized_weight'] for row in scores], [0.75, 0.25])
        self.assertEqual(result['rows'][2]['constraint_status'], 'ineligible')
        self.assertEqual(result['process_compatibility'], 'not_established')

    def test_late_source_alias_resolves_typed_relationship_even_if_grade_was_earlier_ancestor(self):
        other = self.service.record('material', {'name': 'Other material', 'family': 'PP'})
        grade = self.grade('Other grade', other)
        late = self.source_with_scope('Late alias', {'grade_id': grade['id']})
        plan = self.plan()
        artifact = self.blob(self.document(plan), parents=[grade['id'], late['id']])
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read occurred')):
            with self.assertRaisesRegex(ValueError, 'material_id'):
                self.screen(plan, artifact)

    def test_plan_source_grades_conflict_in_both_orders_without_filling_nulls(self):
        grade_a, grade_b = self.grade('A'), self.grade('B')
        source_a = self.source_with_scope('A', {'grade_id': grade_a['id']})
        source_b = self.source_with_scope('B', {'grade_id': grade_b['id']})
        for sources in ([source_a['id'], source_b['id']], [source_b['id'], source_a['id']]):
            with self.subTest(sources=sources), self.assertRaisesRegex(ValueError, 'grade_id'):
                self.plan(source_ids=sources)
        plan = self.plan(source_ids=[source_a['id']])
        self.assertIsNone(plan['payload']['scope']['grade_id'])
        self.assertIn(grade_a['id'], plan['payload']['bound_record_hashes'])

    def test_candidate_and_reference_optional_grade_conflict_before_either_read(self):
        grade_a, grade_b = self.grade('A'), self.grade('B')
        plan = self.plan()
        candidate = self.blob(self.document(plan), metadata={'grade_id': grade_a['id']})
        reference = self.blob(self.document(plan, role='reference'), metadata={'grade_id': grade_b['id']})
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read occurred')):
            with self.assertRaisesRegex(ValueError, 'grade_id'):
                self.screen(plan, candidate, reference)

    def test_profile_numeric_shape_units_and_authority_fields_refuse(self):
        variants = []
        for key, value in [('radius', True), ('radius', 4), ('n_bits', 255), ('n_bits', 257)]:
            profile = screening_profile(); profile['fingerprint'][key] = value; variants.append(profile)
        profile = screening_profile(); profile['selection']['require_novel'] = 1; variants.append(profile)
        profile = screening_profile(); profile['objectives'] = [{'descriptor': 'MolWt', 'unit': 'g/mol',
            'goal': 'target', 'target': 50, 'tolerance': 1, 'weight': 0}]; variants.append(profile)
        profile = screening_profile(); profile['descriptor_bounds'] = [{'descriptor': 'MolWt', 'unit': 'kg/mol',
            'lower': 0, 'upper': None}]; variants.append(profile)
        profile = screening_profile(); profile['descriptor_bounds'] = [{'descriptor': 'MolWt', 'unit': 'g/mol',
            'lower': None, 'upper': None}]; variants.append(profile)
        profile = screening_profile(); profile['required_smarts'] = [{'id': 'same', 'smarts': 'O'}]
        profile['forbidden_smarts'] = [{'id': 'same', 'smarts': 'N'}]; variants.append(profile)
        for profile in variants:
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                self.plan(profile=profile)
        for change in ({'machine_write_enabled': True}, {'purpose': 'production'}, {'reference_state': ''},
                       {'process': 'unknown'}, {'component_role': 'polymer_matrix'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.plan(**change)

    def test_machine_must_advertise_exact_declared_process(self):
        machine = self.service.record('machine', {'name': 'Fixture press', 'manufacturer': 'Fixture',
            'model': 'Synthetic', 'controller_revision': '1', 'nature': 'synthetic',
            'processes': ['lsr_moulding'], 'interfaces': []})
        with self.assertRaisesRegex(ValueError, 'process'):
            self.plan(machine_id=machine['id'])
        plan = self.plan(machine_id=machine['id'], process='lsr_moulding')
        self.assertEqual(plan['payload']['scope']['machine_id'], machine['id'])

    def test_caller_parent_scope_and_rights_are_enforced(self):
        restricted = self.source_with_scope('Restricted', {}, uses=['display'])
        with self.assertRaisesRegex(ValueError, 'permit'):
            self.domain.record('molecular_screening_plan', self.declaration(), [restricted['id']])
        other = self.service.record('material', {'name': 'Other', 'family': 'PP'})
        conflicting = self.source_with_scope('Other context', {'material_id': other['id']})
        with self.assertRaisesRegex(ValueError, 'material_id'):
            self.domain.record('molecular_screening_plan', self.declaration(), [conflicting['id']])

    def test_strict_original_json_rejects_before_worker_and_appends_no_failure(self):
        plan = self.plan()
        document = self.document(plan)
        variants = [b'{"rows":1,"rows":2}', b'{"x":NaN}', b'{"x":1e999}', b'{"x":1e-400}',
                    b'\xff', b' ' * (2 * 1024 * 1024 + 1), b'[' * 1500 + b']' * 1500]
        for key, value in [('plan_hash', '0' * 64), ('role', 'reference'),
                           ('material_definition_id', self.material['id']), ('extra', 'no commands')]:
            variant = deepcopy(document); variant[key] = value; variants.append(canonical(variant).encode())
        for raw in variants:
            artifact = self.blob(raw=raw)
            before = len(self.service.ledger.list())
            with self.subTest(raw=raw[:60]), patch.object(self.service.material_ml.worker, 'call', side_effect=AssertionError('Worker used')):
                with self.assertRaises(ValueError):
                    self.screen(plan, artifact)
            self.assertEqual(len(self.service.ledger.list()), before)

    def test_duplicate_or_oversized_row_ids_and_mutable_artifact_origins_refuse(self):
        plan = self.plan()
        for changes in [{'rows': [{'row_id': 'same', 'smiles': 'C'}, {'row_id': 'same', 'smiles': 'O'}]},
                        {'rows': [{'row_id': '../path', 'smiles': 'C'}]}, {'origin': 'physical'}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.screen(plan, self.blob(self.document(plan, **changes)))
        with self.assertRaisesRegex(ValueError, 'nature'):
            self.screen(plan, self.blob(self.document(plan), metadata={'nature': 'reported'}))
        # A reported declaration from synthetic ancestry remains explicitly synthetic.
        result = self.screen(plan, self.blob(self.document(plan, origin='reported')))
        self.assertEqual(result['result']['nature'], 'synthetic')

    def test_producer_artifact_is_bound_but_its_bytes_are_never_loaded(self):
        model = self.blob(raw=b'not executable, not loaded model bytes')
        plan = self.plan()
        document = self.document(plan)
        document['producer']['model_artifact_id'] = model['id']
        artifact = self.blob(document)
        original_read = self.service.artifacts.read
        def read(key):
            if key == model['id']:
                raise AssertionError('Producer model bytes were read')
            return original_read(key)
        with patch.object(self.service.artifacts, 'read', side_effect=read):
            result = self.screen(plan, artifact)
            self.domain.verify({'screening_id': result['record']['id']})
        self.assertEqual(result['result']['bound_record_hashes'][model['id']], model['hash'])
        self.assertFalse(result['result']['source_authenticity_established'])

    def test_producer_target_or_permissions_cannot_conflict_with_candidate_context(self):
        grade_a, grade_b = self.grade('A'), self.grade('B')
        plan = self.plan()
        model = self.blob(raw=b'opaque', metadata={'scope': {'grade_id': grade_b['id']}})
        document = self.document(plan); document['producer']['model_artifact_id'] = model['id']
        candidate = self.blob(document, metadata={'grade_id': grade_a['id']})
        with self.assertRaisesRegex(ValueError, 'grade_id'):
            self.screen(plan, candidate)
        restricted = self.source_with_scope('Restricted model', {}, uses=['display'])
        model = self.blob(raw=b'opaque', parents=[restricted['id']])
        document['producer']['model_artifact_id'] = model['id']
        with self.assertRaisesRegex(ValueError, 'permit'):
            self.screen(plan, self.blob(document))

    def test_explicit_reference_overlap_is_measured_and_novelty_requires_reference(self):
        plan = self.plan()
        reference = self.blob(self.document(plan, role='reference', rows=[{'row_id': 'ethanol', 'smiles': 'CCO'}]))
        result = self.screen(plan, reference=reference)['result']
        self.assertEqual(result['metrics']['novel_fraction'], 0)
        self.assertEqual(result['metrics']['nearest_reference_similarity_mean'], 1)
        profile = screening_profile(); profile['selection']['require_novel'] = True
        novel_plan = self.plan(profile=profile)
        with self.assertRaisesRegex(ValueError, 'reference'):
            self.screen(novel_plan)

    def test_worker_failure_retains_explicit_diagnostics_with_result_record_id(self):
        plan = self.plan(); artifact = self.blob(self.document(plan))
        with patch.object(self.service.material_ml.worker, 'call', side_effect=MaterialsWorkerError('Deliberate failure', 'stderr fixture')):
            with self.assertRaises(ValueError) as failure:
                self.screen(plan, artifact)
        record = self.service.ledger.get(failure.exception.result_record_id)
        self.assertEqual(record['kind'], 'molecular_screening_failure')
        diagnostic = json.loads(self.service.artifacts.read(record['payload']['diagnostics_artifact_id']))
        self.assertEqual(diagnostic['stderr'], 'stderr fixture')
        self.assertFalse(self.service.ledger.list('molecular_screening_result'))
        self.assertTrue(all(record['payload'][key] is False for key in FLAGS))

    def test_chemical_pattern_or_reference_failures_are_real_worker_failures(self):
        profile = screening_profile(); profile['required_smarts'] = [{'id': 'bad', 'smarts': '[invalid'}]
        plan = self.plan(profile=profile)
        with self.assertRaises(ValueError) as failure:
            self.screen(plan)
        self.assertEqual(self.service.ledger.get(failure.exception.result_record_id)['kind'], 'molecular_screening_failure')
        plan = self.plan()
        reference = self.blob(self.document(plan, role='reference', rows=[{'row_id': 'bad', 'smiles': None}]))
        with self.assertRaises(ValueError) as failure:
            self.screen(plan, reference=reference)
        self.assertTrue(hasattr(failure.exception, 'result_record_id'))

    def test_owned_results_never_create_observations_or_authorize_processes(self):
        answer = self.screen()
        proof = self.domain.verify({'screening_id': answer['record']['id']})
        for payload in (answer['result'], proof['result']):
            self.assertTrue(all(payload[key] is False for key in FLAGS))
            self.assertEqual(payload['process_compatibility'], 'not_established')
            self.assertEqual(payload['synthesis_feasibility'], 'not_established')
            self.assertEqual(payload['qualification'], 'NOT_QUALIFIED')
        self.assertFalse(self.service.ledger.list('observation'))
        self.assertEqual(len(self.domain.state()['collections']['screenings']), 1)

    def test_read_only_verification_validator_recomputes_once_and_appends_nothing(self):
        answer = self.screen(); proof = self.domain.verify({'screening_id': answer['record']['id']})
        before = len(self.service.ledger.list())
        with patch.object(self.service.material_ml.worker, 'call', wraps=self.service.material_ml.worker.call) as call:
            checked = self.domain.validate_verification(proof['record']['id'])
        self.assertEqual(call.call_count, 1)
        self.assertEqual(checked['screening']['id'], answer['record']['id'])
        self.assertEqual(checked['verification']['id'], proof['record']['id'])
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_source_payload_hash_corruption_refuses_before_artifact_read_or_replay(self):
        answer = self.screen(); proof = self.domain.verify({'screening_id': answer['record']['id']})
        source = self.service.ledger.get(self.source['id'])
        source['payload']['content'] = 'Changed retained source while keeping its old hash.'
        with self.service.ledger.connect() as db:
            db.execute('UPDATE records SET payload=? WHERE id=?', (canonical(source['payload']), source['id']))
        self.assertFalse(self.service.ledger.verify_chain()['valid'])
        before = len(self.service.ledger.list())
        operations = {
            'screen': lambda: self.domain.screen(answer['result']['input_snapshot']),
            'verify': lambda: self.domain.verify({'screening_id': answer['record']['id']}),
            'validate_verification': lambda: self.domain.validate_verification(proof['record']['id'])}
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Artifact read occurred')), \
             patch.object(self.service.material_ml.worker, 'call', side_effect=AssertionError('Worker ran')):
            for operation, invoke in operations.items():
                with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, 'hash'):
                    invoke()
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_bound_plan_input_response_and_proof_payload_hashes_are_recomputed(self):
        answer = self.screen(); proof = self.domain.verify({'screening_id': answer['record']['id']})
        payload = answer['result']
        keys = [payload['plan_id'], payload['material_definition_id'],
                payload['original_candidate_artifact_id'], payload['request_artifact_id'],
                payload['response_artifact_id'], answer['record']['id'], proof['record']['id']]
        before = len(self.service.ledger.list())
        for key in keys:
            record = self.service.ledger.get(key)
            damaged = dict(record['payload'], corruption_fixture=True)
            with self.service.ledger.connect() as db:
                db.execute('UPDATE records SET payload=? WHERE id=?', (canonical(damaged), key))
            try:
                with self.subTest(kind=record['kind']), \
                     patch.object(self.service.material_ml.worker, 'call', side_effect=AssertionError('Worker ran')):
                    with self.assertRaisesRegex(ValueError, 'hash'):
                        self.domain.validate_verification(proof['record']['id'])
            finally:
                with self.service.ledger.connect() as db:
                    db.execute('UPDATE records SET payload=? WHERE id=?', (canonical(record['payload']), key))
        self.assertTrue(self.service.ledger.verify_chain()['valid'])
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_forged_scientific_result_scope_selection_and_authority_cannot_verify(self):
        answer = self.screen()
        for key, value in [('selected_ids', ['missing']), ('status', 'no_selected_candidate'),
                           ('scope', {}), ('procurement_authorized', True), ('input_digest', '0' * 64)]:
            payload = deepcopy(answer['result']); payload[key] = value
            forged = self.service.ledger.append('molecular_screening_result', payload, answer['record']['parents'])
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.domain.verify({'screening_id': forged['id']})
        self.assertFalse(self.service.ledger.list('molecular_screening_verification'))

    def test_coordinated_response_and_result_forgery_still_fails_actual_recomputation(self):
        answer = self.screen(); payload = deepcopy(answer['result'])
        original = self.service.ledger.get(payload['response_artifact_id'])
        response = json.loads(self.service.artifacts.read(original['id']))
        response['rows'][0]['descriptor_values']['MolWt']['value'] = 47
        replacement = self.blob(response, parents=original['parents'])
        payload['rows'] = response['rows']
        payload['response_artifact_id'] = replacement['id']; payload['response_sha256'] = replacement['payload']['sha256']
        payload['bound_record_hashes'].pop(original['id'])
        payload['bound_record_hashes'][replacement['id']] = replacement['hash']
        parents = [replacement['id'] if key == original['id'] else key for key in answer['record']['parents']]
        forged = self.service.ledger.append('molecular_screening_result', payload, parents)
        with self.assertRaisesRegex(ValueError, 'replay'):
            self.domain.verify({'screening_id': forged['id']})

    def test_changed_installed_worker_identity_refuses_verification(self):
        answer = self.screen()
        real_call = self.service.material_ml.worker.call
        def changed(*args, **kwargs):
            result = real_call(*args, **kwargs); result['screening_code_sha256'] = 'a' * 64
            return result
        with patch.object(self.service.material_ml.worker, 'call', side_effect=changed):
            with self.assertRaisesRegex(ValueError, 'identity'):
                self.domain.verify({'screening_id': answer['record']['id']})

    def test_forged_proof_and_frozen_plan_fields_are_rejected(self):
        answer = self.screen(); proof = self.domain.verify({'screening_id': answer['record']['id']})
        payload = deepcopy(proof['result']); payload['screening_hash'] = '0' * 64
        forged = self.service.ledger.append('molecular_screening_verification', payload, proof['record']['parents'])
        with self.assertRaisesRegex(ValueError, 'verification'):
            self.domain.validate_verification(forged['id'])
        plan = self.plan(); payload = deepcopy(plan['payload']); payload['profile']['selection']['budget'] = 32
        forged = self.service.ledger.append('molecular_screening_plan', payload, plan['parents'])
        with self.assertRaisesRegex(ValueError, 'Frozen'):
            self.screen(forged)

    def test_worker_response_requires_complete_row_contract_and_finite_bound_scores(self):
        plan = self.plan(); artifact = self.blob(self.document(plan))
        original_call = self.service.material_ml.worker.call
        valid = original_call('screen_molecular_candidates', {'rows': self.document(plan)['rows'],
            'reference_rows': [], 'profile': plan['payload']['profile']})
        variants = []
        response = deepcopy(valid); response['rows'][0].pop('objective_scores'); variants.append(response)
        response = deepcopy(valid); response['rows'][2].pop('original_smiles'); variants.append(response)
        response = deepcopy(valid); response['rows'][0]['aggregate_score'] = 2; variants.append(response)
        response = deepcopy(valid); response['rows'][0]['objective_scores'] = [{'extra': 'invented'}]; variants.append(response)
        response = deepcopy(valid); response['rows'].reverse(); variants.append(response)
        response = deepcopy(valid); response['selected_ids'] = ['missing']; variants.append(response)
        response = deepcopy(valid); response['pairwise_similarity']['matrix'][0][1] = .3; variants.append(response)
        for response in variants:
            with self.subTest(response=response), patch.object(self.service.material_ml.worker, 'call', return_value=response):
                with self.assertRaises(ValueError) as failure:
                    self.screen(plan, artifact)
                self.assertTrue(hasattr(failure.exception, 'result_record_id'))
        self.assertFalse(self.service.ledger.list('molecular_screening_result'))

    def test_public_verification_worker_failure_retains_diagnostic_but_read_only_review_does_not(self):
        answer = self.screen(); proof = self.domain.verify({'screening_id': answer['record']['id']})
        before = len(self.service.ledger.list())
        with patch.object(self.service.material_ml.worker, 'call', side_effect=MaterialsWorkerError('Unavailable', 'fixture stderr')):
            with self.assertRaises(ValueError):
                self.domain.validate_verification(proof['record']['id'])
            self.assertEqual(len(self.service.ledger.list()), before)
            with self.assertRaises(ValueError) as failure:
                self.domain.verify({'screening_id': answer['record']['id']})
        record = self.service.ledger.get(failure.exception.result_record_id)
        self.assertEqual(record['payload']['operation'], 'verify_molecular_screening')
        self.assertEqual(record['payload']['screening_id'], answer['record']['id'])


if __name__ == '__main__':
    unittest.main()
