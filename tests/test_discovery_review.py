"""Offline scientific-review preparation through retained real ledger records.

The molecular host below is an explicit fixture seam. Worker/replay integration
is exercised separately; these tests cover proposal, citation and review laws.
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.discovery_review import DiscoveryReview, SECTIONS
from polyforge.ledger import canonical, digest
from polyforge.service import Service


class FixtureMolecularHost:
    def __init__(self, ledger):
        self.ledger = ledger
        self.calls = 0

    def validate_verification(self, verification_id, purpose='research'):
        self.calls += 1
        verification = self.ledger.get(verification_id)
        p = verification['payload']
        screening = self.ledger.get(p['screening_id'])
        if (p['status'] != 'verified_computation' or p['screening_hash'] != screening['hash']
                or p['verified_result_digest'] != digest(screening['payload'])):
            raise ValueError('Fixture verification binding differs')
        return {'screening': screening, 'verification': verification}


class DiscoveryReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.service = Service(Path(temporary.name) / 'review.sqlite3')
        self.ledger = self.service.ledger
        self.domain = DiscoveryReview(self.service)
        self.host = FixtureMolecularHost(self.ledger)
        self.service.molecular_screening = self.host
        self.source = self.source_record('UV ageing café Δ supports a discriminating control.')
        self.material = self.service.record('material', {'name': 'Fixture ASA', 'family': 'ASA'})
        self.definition = self.service.record('material_definition', {
            'name': 'Fixture exact definition', 'material_id': self.material['id'],
            'source_ids': [self.source['id']], 'input_quantities': {}})
        self.scope = {'material_definition_id': self.definition['id'],
            'material_id': self.material['id'], 'grade_id': None, 'formulation_id': None,
            'machine_id': None, 'process': 'injection_moulding',
            'reference_state': 'conditioned_23C', 'component_role': 'additive'}
        self.plan = self.ledger.append('molecular_screening_plan', {
            'name': 'Synthetic host fixture', 'material_definition_id': self.definition['id'],
            'material_definition_hash': self.definition['hash'],
            'scope': deepcopy(self.scope), 'process': 'injection_moulding', 'machine_id': None,
            'reference_state': 'conditioned_23C', 'component_role': 'additive',
            'nature': 'synthetic', 'permitted_uses': ['research']}, [self.definition['id']])
        document = {'schema': 'polyforge.molecular_candidate_rows/0.1',
            'plan_id': self.plan['id'], 'plan_hash': self.plan['hash'],
            'material_definition_id': self.definition['id'], 'role': 'candidates',
            'origin': 'synthetic', 'producer': {'name': 'Fixture', 'revision': None,
            'model_artifact_id': None}, 'rows': [{'row_id': 'a', 'smiles': 'CCO'},
                                               {'row_id': 'b', 'smiles': 'CC'}]}
        self.candidate_artifact = self.service.artifacts.put(canonical(document).encode(),
            'fixture-candidates.json', 'application/json', [self.plan['id']],
            {'nature': 'synthetic', 'permitted_uses': ['research']})
        self.screening = self.ledger.append('molecular_screening_result', {
            'status': 'screened', 'plan_id': self.plan['id'],
            'plan_hash': self.plan['hash'], 'material_definition_hash': self.definition['hash'],
            'material_definition_id': self.definition['id'], 'scope': deepcopy(self.scope),
            'original_candidate_artifact_id': self.candidate_artifact['id'],
            'rows': [{'row_id': 'a', 'original_smiles': 'CCO', 'canonical_smiles': 'CCO', 'selected': True},
                     {'row_id': 'b', 'original_smiles': 'CC', 'canonical_smiles': 'CC', 'selected': True}],
            'selected_ids': ['a', 'b'], 'nature': 'synthetic', 'permitted_uses': ['research']},
            [self.plan['id'], self.candidate_artifact['id']])
        self.verification = self.proof(self.screening)
        self.requirement = self.service.record('requirement_revision', {
            'name': 'Outdoor impact research', 'criteria': [
                {'property': 'impact_retention', 'unit': '%', 'method_revision': 'impact/1', 'min': 70},
                {'property': 'leak_rate', 'unit': 'mL/h', 'method_revision': 'seal/1', 'max': 1}],
            'source_ids': [self.source['id']]})
        self.question = self.service.record('research_question', {
            'name': 'Outdoor component question', 'question': 'Which candidate merits a controlled trial?',
            'requirement_refs': [self.requirement['id']]})
        self.claim = self.claim_record(self.source)
        self.hypothesis = self.service.record('hypothesis', {
            'name': 'Declared fixture hypothesis', 'statement': 'A controlled trial can distinguish the alternatives.',
            'scope': deepcopy(self.scope), 'supporting_ids': [self.claim['id']], 'conflicting_ids': []})

    def source_record(self, content, **updates):
        return self.service.record('source', dict(title='Synthetic research source',
            content=content, origin='local', nature='synthetic', permitted_uses=['research'], **updates))

    def claim_record(self, source, scope=None):
        content = source['payload']['content']
        return self.service.operate('register_claim', {'source_id': source['id'],
            'text': 'Caller interpretation, not verified science.',
            'scope': deepcopy(self.scope if scope is None else scope),
            'span': {'start': 0, 'end': len(content), 'quote': content}})['record']

    def proof(self, screening):
        return self.ledger.append('molecular_screening_verification', {
            'status': 'verified_computation', 'screening_id': screening['id'],
            'screening_hash': screening['hash'], 'verified_result_digest': digest(screening['payload']),
            'nature': 'synthetic', 'permitted_uses': ['research']}, [screening['id']])

    def declaration(self):
        tests = []
        for index, criterion in enumerate(self.requirement['payload']['criteria']):
            tests.append({'id': 'test_' + str(index), 'requirement_id': self.requirement['id'],
                'criterion_index': index, 'operation': 'compile_lab_protocol',
                'method_revision': criterion['method_revision'], 'unit': criterion['unit'],
                'conditions': {'temperature_c': 23, 'ageing': {'hours': 1000}},
                'controls': ['Same grade without the proposed additive'],
                'rival_hypothesis': 'Conditioning alone explains the apparent change.',
                'falsifier': 'The matched control is indistinguishable under the declared method.'})
        return {'name': 'Synthetic scientific-review packet', 'question_id': self.question['id'],
            'hypothesis_id': self.hypothesis['id'], 'screening_id': self.screening['id'],
            'selected_candidate_ids': ['b', 'a'],
            'sections': {key: {'text': 'Authored draft ' + key, 'claim_ids': [self.claim['id']]} for key in SECTIONS},
            'relations': [{'id': 'mechanism_to_outcome', 'from_section': 'mechanism',
                'to_section': 'expected_outcomes', 'relation': 'supports', 'claim_ids': [self.claim['id']]}],
            'tests': tests}

    def brief(self, declaration=None, parents=None):
        return self.domain.record('discovery_brief', declaration or self.declaration(), parents)

    def review(self, brief=None, verification=None):
        return self.domain.operate('review_discovery_brief', {
            'brief_id': (brief or self.brief())['id'],
            'screening_verification_id': (verification or self.verification)['id']})

    def test_complete_cited_brief_ready_only_for_scientific_review(self):
        before = self.ledger.list()
        declaration = self.declaration()
        snapshot = deepcopy(declaration)
        brief = self.brief(declaration)
        result = self.review(brief)['result']
        self.assertEqual(declaration, snapshot)
        self.assertEqual(result['status'], 'ready_for_scientific_review')
        self.assertFalse(result['truth_established'])
        self.assertFalse(result['physical_qualification_established'])
        self.assertFalse(result['procurement_authorized'])
        self.assertEqual(result['scope'], self.scope)
        self.assertEqual(result['selected_candidate_ids'], ['b', 'a'])
        self.assertEqual(self.host.calls, 1)
        added = self.ledger.list()[len(before):]
        self.assertEqual([r['kind'] for r in added], ['discovery_brief', 'discovery_review'])
        self.assertTrue(all(section['interpretation_status'] == 'unreviewed' for section in result['sections'].values()))
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_missing_drafts_citations_and_discriminating_test_parts_remain_incomplete(self):
        data = self.declaration()
        data['sections']['novelty'] = {'text': None, 'claim_ids': []}
        data['tests'][0].update(conditions={'weathering': {'hours': None}}, controls=[], rival_hypothesis=None, falsifier=None)
        data['tests'].pop()
        result = self.review(self.brief(data))['result']
        self.assertEqual(result['status'], 'incomplete')
        codes = {gap['code'] for gap in result['gaps']}
        self.assertTrue({'missing_section_text', 'uncited_section', 'incomplete_conditions',
            'missing_controls', 'missing_rival_hypothesis', 'missing_falsifier', 'uncovered_criterion'} <= codes)

    def test_procedural_sections_may_be_uncited_without_fake_evidence(self):
        data = self.declaration()
        for key in ('limitations', 'test_plan'):
            data['sections'][key]['claim_ids'] = []
        self.assertEqual(self.review(self.brief(data))['result']['status'], 'ready_for_scientific_review')

    def test_unknown_operation_is_retained_unavailable_and_not_executed(self):
        data = self.declaration()
        data['tests'][0]['operation'] = 'uninstalled_weathering_lab'
        with patch.object(self.service, 'operate', side_effect=AssertionError('No tool execution')):
            result = self.review(self.brief(data))['result']
        self.assertEqual(result['status'], 'incomplete')
        self.assertFalse(result['test_readiness'][0]['operation_registered'])

    def test_directed_challenge_keeps_orientation_and_needs_resolution(self):
        data = self.declaration()
        data['relations'][0].update(relation='challenges', from_section='comparison', to_section='mechanism')
        result = self.review(self.brief(data))['result']
        self.assertEqual(result['status'], 'incomplete')
        self.assertEqual(result['directed_relations'][0]['from_section'], 'comparison')
        self.assertEqual(result['directed_relations'][0]['to_section'], 'mechanism')
        self.assertEqual(result['directed_relations'][0]['relation'], 'challenges')
        self.assertIn('needs_resolution', {g['code'] for g in result['gaps']})

    def test_unscoped_claim_is_retained_as_gap_not_rejected_or_inferred(self):
        claim = self.claim_record(self.source, {})
        data = self.declaration()
        data['sections']['mechanism']['claim_ids'] = [claim['id']]
        result = self.review(self.brief(data))['result']
        row = next(row for row in result['citation_matrix'] if row['claim_id'] == claim['id'])
        self.assertEqual(row['scope_state'], 'scope_unknown')
        self.assertEqual(result['status'], 'incomplete')
        self.assertIsNone(result['scope']['grade_id'])

    def test_wrong_quote_source_hash_and_unanchored_claim_fail(self):
        for update in ({'span': {'start': 0, 'end': 1, 'quote': 'wrong'}},
                       {'source_sha256': '0' * 64}, {'offset_kind': 'utf8_bytes'}, {'span': None}):
            forged = self.ledger.append('claim', dict(self.claim['payload'], **update), self.claim['parents'])
            data = self.declaration()
            data['sections']['hypothesis']['claim_ids'] = [forged['id']]
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.brief(data)

    def test_changed_source_content_without_matching_hash_fails(self):
        source = self.ledger.append('source', dict(self.source['payload'], content='Changed source content'))
        forged = self.ledger.append('claim', dict(self.claim['payload'], source_id=source['id']), [source['id']])
        data = self.declaration()
        data['sections']['hypothesis']['claim_ids'] = [forged['id']]
        with self.assertRaises(ValueError):
            self.brief(data)

    def test_wrong_definition_claim_and_hypothesis_scope_are_rejected(self):
        other = self.service.record('material_definition', {'name': 'Other definition',
            'material_id': self.material['id'], 'source_ids': [self.source['id']]})
        claim = self.claim_record(self.source, dict(self.scope, material_definition_id=other['id']))
        data = self.declaration()
        data['sections']['comparison']['claim_ids'] = [claim['id']]
        with self.assertRaises(ValueError):
            self.brief(data)
        hypothesis = self.service.record('hypothesis', {'name': 'Other target', 'statement': 'Different definition',
            'scope': dict(self.scope, material_definition_id=other['id'])})
        data = self.declaration()
        data['hypothesis_id'] = hypothesis['id']
        with self.assertRaises(ValueError):
            self.brief(data)

    def test_unknown_grade_cannot_hide_cross_source_known_contradiction(self):
        claims = []
        for label in ('A', 'B'):
            grade = self.service.record('grade', {'name': label, 'supplier': 'Fixture',
                'specification_revision': '1', 'material_id': self.material['id']})
            source = self.source_record('Grade ' + label + ' declaration.', grade_id=grade['id'])
            claims.append(self.claim_record(source))
        for ordered in (claims, list(reversed(claims))):
            data = self.declaration()
            data['sections']['comparison']['claim_ids'] = [r['id'] for r in ordered]
            with self.subTest(order=[r['id'] for r in ordered]), self.assertRaises(ValueError):
                self.brief(data)

    def test_restricted_ancestor_denied_before_original_artifact_read(self):
        restricted = self.ledger.append('source', {'content': 'Restricted', 'permitted_uses': ['commercial']})
        wrapped = self.ledger.append('source', {'content': 'Neutral wrapper'}, [restricted['id']])
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read before rights')):
            with self.assertRaises(ValueError):
                self.brief(parents=[wrapped['id']])

    def test_selected_ids_must_be_distinct_original_selected_candidates(self):
        for values in ([], ['a', 'a'], ['missing'], ['a'] * 33):
            data = self.declaration()
            data['selected_candidate_ids'] = values
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.brief(data)
        forged = self.ledger.append('molecular_screening_result', dict(self.screening['payload'],
            rows=[{'row_id': 'invented', 'original_smiles': 'CCCC', 'selected': True}], selected_ids=['invented']), self.screening['parents'])
        data = self.declaration()
        data.update(screening_id=forged['id'], selected_candidate_ids=['invented'])
        with self.assertRaises(ValueError):
            self.brief(data)

    def test_requirement_index_method_and_unit_must_match_exact_revision(self):
        for update in ({'criterion_index': True}, {'criterion_index': 2}, {'criterion_index': -1},
                       {'method_revision': 'other/1'}, {'unit': 'fraction'}):
            data = self.declaration()
            data['tests'][0].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.brief(data)

    def test_question_unsupported_requirement_kind_is_not_ignored(self):
        unsupported = self.ledger.append('part', {'name': 'Fixture unsupported requirement'})
        question = self.service.record('research_question', {'name': 'Bad refs', 'question': 'Unbounded?',
            'requirement_refs': [unsupported['id']]})
        data = self.declaration()
        data['question_id'] = question['id']
        with self.assertRaises(ValueError):
            self.brief(data)

    def test_forged_brief_and_wrong_screen_verification_are_refused(self):
        brief = self.brief()
        forged = self.ledger.append('discovery_brief', dict(brief['payload'], selected_candidate_ids=['a']), brief['parents'])
        with self.assertRaises(ValueError):
            self.review(forged)
        other_screen = self.ledger.append('molecular_screening_result', self.screening['payload'], self.screening['parents'])
        with self.assertRaises(ValueError):
            self.review(brief, self.proof(other_screen))

    def test_known_hypothesis_conflicts_are_preserved_and_unresolved(self):
        hypothesis = self.service.record('hypothesis', {'name': 'Conflict retained', 'statement': 'Rival evidence remains',
            'scope': deepcopy(self.scope), 'supporting_ids': [], 'conflicting_ids': [self.claim['id']]})
        data = self.declaration()
        data['hypothesis_id'] = hypothesis['id']
        result = self.review(self.brief(data))['result']
        self.assertEqual(result['hypothesis_evidence']['conflicting_ids'], [self.claim['id']])
        self.assertEqual(result['status'], 'incomplete')

    def test_citation_associations_survive_reordered_sections_and_claims(self):
        second = self.claim_record(self.source)
        data = self.declaration()
        data['sections']['hypothesis']['claim_ids'] = [second['id'], self.claim['id']]
        first = self.review(self.brief(data))['result']
        data['sections'] = dict(reversed(list(data['sections'].items())))
        data['sections']['hypothesis']['claim_ids'].reverse()
        second_result = self.review(self.brief(data))['result']
        associations = lambda p: {row['claim_id']: row['section_ids'] for row in p['citation_matrix']}
        self.assertEqual(associations(first), associations(second_result))

    def test_owned_fields_and_malformed_relations_cannot_be_supplied(self):
        data = self.declaration()
        data['truth_established'] = True
        with self.assertRaises(ValueError):
            self.brief(data)
        for update in ({'relation': 'causes'}, {'to_section': 'mechanism'}, {'claim_ids': []}, {'id': 'bad id'}):
            data = self.declaration()
            data['relations'][0].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.brief(data)

    def test_compile_operation_only_appends_the_brief(self):
        result = self.domain.operate('compile_discovery_brief', self.declaration())
        self.assertEqual(result['record']['kind'], 'discovery_brief')
        self.assertEqual(result['result']['origin'], 'declared_proposal')
        self.assertEqual(self.host.calls, 0)
        self.assertFalse(self.ledger.list('observation'))

    def test_changed_frozen_plan_or_definition_hash_is_refused_before_bytes(self):
        for field in ('plan_hash', 'material_definition_hash'):
            forged = self.ledger.append('molecular_screening_result',
                dict(self.screening['payload'], **{field: '0' * 64}), self.screening['parents'])
            data = self.declaration()
            data['screening_id'] = forged['id']
            with self.subTest(field=field), patch.object(self.service.artifacts, 'read',
                    side_effect=AssertionError('Read before frozen identity validation')):
                with self.assertRaises(ValueError):
                    self.brief(data)

    def test_original_candidate_order_and_structure_cannot_be_substituted(self):
        for rows in (list(reversed(self.screening['payload']['rows'])),
                     [dict(self.screening['payload']['rows'][0], original_smiles='CCC'), self.screening['payload']['rows'][1]]):
            forged = self.ledger.append('molecular_screening_result',
                dict(self.screening['payload'], rows=rows), self.screening['parents'])
            data = self.declaration()
            data['screening_id'] = forged['id']
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.brief(data)

    def test_false_zero_conditions_are_declared_values_not_missing(self):
        data = self.declaration()
        for row in data['tests']:
            row['conditions'] = {'concentration': 0, 'treated': False}
        self.assertEqual(self.review(self.brief(data))['result']['status'], 'ready_for_scientific_review')

    def test_false_verification_digest_is_rejected_without_new_records(self):
        brief = self.brief()
        false_proof = self.ledger.append('molecular_screening_verification',
            dict(self.verification['payload'], verified_result_digest='0' * 64), self.verification['parents'])
        before = len(self.ledger.list())
        with self.assertRaises(ValueError):
            self.review(brief, false_proof)
        self.assertEqual(len(self.ledger.list()), before)


if __name__ == '__main__':
    unittest.main()
