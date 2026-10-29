"""Actual retained-byte, joint uncertainty and conformance integration contracts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.ledger import canonical
from polyforge.measurement_evidence import FLAGS, INPUT_SCHEMA, MeasurementEvidence
from polyforge.service import Service


STAMP = '2026-10-29T12:00:00+00:00'
AS_OF = '2026-10-29T12:00:10+00:00'


def model_declaration(material_id, source_id, **updates):
    result = {'name': 'Synthetic correlated dimension comparison', 'profile': 'linear_combination',
        'input_axes': [{'axis_id': 'left', 'quantity': 'length', 'unit': 'mm'},
                       {'axis_id': 'right', 'quantity': 'length', 'unit': 'mm'}],
        'output_axes': [{'axis_id': 'gap', 'quantity': 'length', 'unit': 'mm'}],
        'parameters': {'matrix': [[1, -1]], 'offset': [0]},
        'scope': {'material_id': material_id, 'grade_id': None, 'formulation_id': None,
                  'lot_id': None, 'machine_id': None, 'work_order_id': None, 'specimen_id': None},
        'method_revision': 'declared-joint-dimension/1', 'frame_id': 'fixture/1',
        'reference_state': 'conditioned_23C', 'source_ids': [source_id]}
    result.update(updates)
    return result


def input_document(model, **updates):
    p = model['payload']
    result = {'schema': INPUT_SCHEMA, 'model_id': model['id'], 'model_hash': model['hash'],
        'scope': deepcopy(p['scope']), 'axis_ids': [a['axis_id'] for a in p['input_axes']],
        'units': [a['unit'] for a in p['input_axes']], 'values': [10.2, 10],
        'covariance': [[.01, .005], [.005, .01]], 'covariance_basis': 'full_joint_source_declared',
        'method_revision': p['method_revision'], 'frame_id': p['frame_id'],
        'reference_state': p['reference_state'], 'source_timestamp': STAMP,
        'capture_timestamp': STAMP,
        'axis_context': [{'quality': 'good', 'semantics': 'declared',
                          'calibration_status': 'not_applicable', 'calibration_ref': None}
                         for _ in p['input_axes']]}
    result.update(updates)
    return result


class MeasurementEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.temp.name) / 'measurement.sqlite3')
        self.domain = MeasurementEvidence(self.service)
        self.source = self.service.record('source', {'title': 'Synthetic measurement definitions',
            'content': 'Declared numerical fixture; no physical measurements or calibration.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research']})
        self.material = self.service.record('material', {'name': 'Fixture polymer', 'family': 'ASA'})
        self.model = self.domain.record('measurement_model', model_declaration(self.material['id'], self.source['id']))

    def tearDown(self):
        self.temp.cleanup()

    def model_input(self, **changes):
        return model_declaration(self.material['id'], self.source['id'], **changes)

    def blob(self, document=None, raw=None, parents=None, metadata=None):
        metadata = dict(metadata or {}, nature='synthetic', permitted_uses=['research'])
        content = canonical(input_document(self.model) if document is None else document).encode() if raw is None else raw
        return self.service.artifacts.put(content, 'measurement.json', 'application/json',
                                         [self.source['id']] if parents is None else parents, metadata)

    def analyze(self, document=None, artifact=None, model=None, **changes):
        selected = model or self.model
        artifact = artifact or self.blob(input_document(selected) if document is None else document)
        data = {'model_id': selected['id'], 'artifact_id': artifact['id'], 'as_of': AS_OF}
        data.update(changes)
        return self.domain.operate('analyze_measurement_evidence', data)

    def limits(self, model=None, lower=0, upper=.4, factor=2):
        selected = model or self.model
        return self.domain.record('measurement_limits', {'name': 'Declared interval',
            'model_id': selected['id'], 'coverage_factor': factor,
            'bounds': [{'axis_id': a['axis_id'], 'lower': lower, 'upper': upper}
                       for a in selected['payload']['output_axes']], 'source_ids': [self.source['id']]})

    def conform(self, analysis, limits=None):
        limits = limits or self.limits()
        return self.domain.operate('assess_measurement_conformance',
            {'analysis_id': analysis['record']['id'], 'limits_id': limits['id']})['result']

    def scoped_source(self, name, scope, nested=False, parents=None):
        return self.service.record('source', {'title': name, 'content': 'Synthetic scope declaration',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            **({'scope': scope} if nested else scope)}, parents)

    def grade_pair(self):
        return [self.service.record('grade', {'name': name, 'supplier': 'Fixture',
            'specification_revision': '1', 'material_id': self.material['id']})
                for name in ('Grade A', 'Grade B')]

    def test_actual_original_bytes_correlated_budget_and_independent_replay(self):
        original = input_document(self.model)
        raw = json.dumps(original, indent=2).encode()
        artifact = self.blob(raw=raw)
        answer = self.analyze(artifact=artifact)
        result = answer['result']
        self.assertEqual(self.service.artifacts.read(artifact['id']), raw)
        self.assertEqual(result['measurement_input'], original)
        self.assertEqual(result['values'], [.2])
        self.assertEqual(result['covariance'], [[.01]])
        self.assertEqual(result['standard_uncertainties'], [.1])
        self.assertEqual(result['budgets'][0]['cross_terms'][0]['value'], -.01)
        self.assertTrue(result['context_complete'])
        self.assertEqual(result['status'], 'computed')
        self.assertEqual(result['nature'], 'synthetic')
        self.assertEqual(result['qualification'], 'NOT_QUALIFIED')
        self.assertTrue(all(result[key] is False for key in FLAGS))
        before = deepcopy(answer['record'])
        verification = self.domain.operate('verify_measurement_analysis', {'analysis_id': before['id']})
        self.assertEqual(verification['result']['status'], 'verified_computation')
        self.assertEqual(self.service.ledger.get(before['id']), before)
        self.assertNotEqual(verification['record']['id'], before['id'])
        package = self.service.ledger.package(verification['record']['id'])
        self.assertTrue({self.model['id'], self.material['id'], self.source['id'], artifact['id']}
                        <= {r['id'] for r in package['records']})

    def test_corrupt_source_is_rejected_before_bytes_in_analysis_and_replay(self):
        artifact = self.blob()
        analysis = self.analyze(artifact=artifact)['record']
        limits = self.limits()
        changed = dict(self.source['payload'], content='Altered after the source hash was retained.')
        with self.service.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                             (canonical(changed), self.source['id']))
        self.assertFalse(self.service.ledger.verify_chain()['valid'])
        before = self.service.ledger.list()
        requests = [
            ('analyze_measurement_evidence', {'model_id': self.model['id'],
                'artifact_id': artifact['id'], 'as_of': AS_OF}),
            ('verify_measurement_analysis', {'analysis_id': analysis['id']}),
            ('assess_measurement_conformance', {'analysis_id': analysis['id'], 'limits_id': limits['id']}),
        ]
        for operation, data in requests:
            with self.subTest(operation=operation):
                with patch.object(self.service.artifacts, 'read',
                                  side_effect=AssertionError('Corrupted source reached original bytes')) as read:
                    with self.assertRaisesRegex(ValueError, 'hash'):
                        self.service.operate(operation, data)
                    read.assert_not_called()
                self.assertEqual(self.service.ledger.list(), before)

    def test_corrupt_record_identity_cannot_be_ignored_by_recomputation(self):
        artifact = self.blob()
        analysis = self.analyze(artifact=artifact)['record']
        limits = self.limits()
        analyze = ('analyze_measurement_evidence', {'model_id': self.model['id'],
                   'artifact_id': artifact['id'], 'as_of': AS_OF})
        cases = [(record, analyze) for record in (self.material, self.model, artifact)]
        cases += [(analysis, ('verify_measurement_analysis', {'analysis_id': analysis['id']})),
                  (limits, ('assess_measurement_conformance',
                            {'analysis_id': analysis['id'], 'limits_id': limits['id']}))]
        for record, (operation, data) in cases:
            with self.subTest(kind=record['kind']):
                with self.service.ledger.connect() as database:
                    database.execute('UPDATE records SET created_at=? WHERE id=?',
                                     ('2000-01-01T00:00:00+00:00', record['id']))
                before = self.service.ledger.list()
                try:
                    with self.assertRaisesRegex(ValueError, 'hash'):
                        self.service.operate(operation, data)
                    self.assertEqual(self.service.ledger.list(), before)
                finally:
                    with self.service.ledger.connect() as database:
                        database.execute('UPDATE records SET created_at=? WHERE id=?',
                                         (record['created_at'], record['id']))
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_corrupt_calibration_source_cannot_support_a_new_result(self):
        calibration = self.scoped_source('Declared calibration', self.model['payload']['scope'])
        original = input_document(self.model)
        original['axis_context'][0] = {'quality': 'good', 'semantics': 'measured',
            'calibration_status': 'documented', 'calibration_ref': calibration['id']}
        artifact = self.blob(original)
        self.assertTrue(self.analyze(artifact=artifact)['result']['context_complete'])
        with self.service.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                (canonical(dict(calibration['payload'], content='Changed calibration declaration.')),
                 calibration['id']))
        before = self.service.ledger.list()
        with self.assertRaisesRegex(ValueError, 'hash'):
            self.analyze(artifact=artifact)
        self.assertEqual(self.service.ledger.list(), before)

    def test_closed_interval_boundary_is_within_and_never_qualification(self):
        result = self.conform(self.analyze())
        self.assertEqual(result['rows'][0]['interval'], [0, .4])
        self.assertEqual(result['status'], 'within_declared_limits')
        self.assertFalse(result['physical_qualification_established'])
        self.assertFalse(result['procurement_authorized'])
        self.assertEqual(result['coverage_semantics'], 'declared_multiplier_not_estimated_confidence_probability')

    def test_wholly_outside_partial_overlap_and_touching_from_outside(self):
        for values, lower, upper, expected in [([11, 10], 0, .4, 'outside_declared_limits'),
                ([10.3, 10], 0, .4, 'unresolved'), ([10.2, 10], .4, .6, 'unresolved')]:
            with self.subTest(values=values, lower=lower):
                result = self.conform(self.analyze(input_document(self.model, values=values)),
                                      self.limits(lower=lower, upper=upper))
                self.assertEqual(result['status'], expected)

    def test_unknown_covariance_is_retained_and_never_replaced_by_zero(self):
        result = self.analyze(input_document(self.model, covariance=None, covariance_basis='unknown'))
        self.assertIsNone(result['result']['covariance'])
        self.assertIsNone(result['result']['standard_uncertainties'])
        self.assertEqual(result['result']['values'], [.2])
        self.assertEqual(result['result']['status'], 'unresolved')
        self.assertEqual(self.conform(result)['status'], 'unresolved')

    def test_unknown_value_preserves_known_covariance_and_unresolved_conformance(self):
        result = self.analyze(input_document(self.model, values=[None, 10]))
        self.assertEqual(result['result']['values'], [None])
        self.assertEqual(result['result']['covariance'], [[.01]])
        self.assertEqual(self.conform(result)['status'], 'unresolved')

    def test_unknown_limits_remain_unresolved_and_inverted_limits_refuse(self):
        self.assertEqual(self.conform(self.analyze(), self.limits(lower=None))['status'], 'unresolved')
        with self.assertRaises(ValueError):
            self.limits(lower=1, upper=0)
        for factor in [0, -1, 11, True, float('inf')]:
            with self.subTest(factor=factor), self.assertRaises(ValueError):
                self.limits(factor=factor)

    def test_source_capture_clock_failures_block_conformance_without_masking_math(self):
        variants = [({'source_timestamp': None}, 'unknown_source_timestamp'),
                    ({'capture_timestamp': None}, 'unknown_capture_timestamp'),
                    ({'source_timestamp': '2026-10-29T12:00:20Z'}, 'future_source_timestamp'),
                    ({'capture_timestamp': '2026-10-29T12:00:20Z'}, 'future_capture_timestamp'),
                    ({'source_timestamp': '2026-10-29T12:00:01Z'}, 'source_after_capture')]
        for change, reason in variants:
            with self.subTest(change=change):
                result = self.analyze(input_document(self.model, **change))
                self.assertEqual(result['result']['values'], [.2])
                self.assertFalse(result['result']['context_complete'])
                self.assertIn(reason, {r['reason'] for r in result['result']['checks']})
                self.assertEqual(self.conform(result)['status'], 'unresolved')

    def test_timezone_equivalent_stamps_and_frozen_review_time(self):
        result = self.analyze(input_document(self.model, source_timestamp='2026-10-29T08:00:00-04:00'))
        self.assertTrue(result['result']['context_complete'])
        self.assertEqual(result['result']['as_of'], AS_OF)
        self.assertEqual(self.conform(result)['status'], 'within_declared_limits')
        for stamp in ['2026-10-29', '2026-10-29T12:00:00', '2026-02-30T12:00:00Z', True]:
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                self.analyze(input_document(self.model, source_timestamp=stamp))

    def test_quality_calibration_and_missing_frame_context_remain_unresolved(self):
        for field, value in [('quality', 'bad'), ('quality', 'unknown'),
                             ('calibration_status', 'unverified'), ('semantics', 'measured')]:
            document = input_document(self.model)
            document['axis_context'][0][field] = value
            with self.subTest(field=field, value=value):
                result = self.analyze(document)
                self.assertEqual(result['result']['status'], 'computed')
                self.assertFalse(result['result']['context_complete'])
                self.assertEqual(self.conform(result)['status'], 'unresolved')
        model = self.domain.record('measurement_model', self.model_input(frame_id=None))
        result = self.analyze(model=model)
        self.assertFalse(result['result']['context_complete'])
        self.assertEqual(self.conform(result, self.limits(model=model))['status'], 'unresolved')

    def test_documented_calibration_requires_actual_retained_reference_and_preserves_lineage(self):
        document = input_document(self.model)
        document['axis_context'][0].update(semantics='measured', calibration_status='documented')
        with self.assertRaises(ValueError):
            self.analyze(document)
        document['axis_context'][0]['calibration_ref'] = self.source['id']
        result = self.analyze(document)
        self.assertTrue(result['result']['context_complete'])
        self.assertIn(self.source['id'], result['record']['parents'])
        self.assertFalse(result['result']['source_authenticity_established'])
        document['axis_context'][0]['calibration_ref'] = self.material['id']
        with self.assertRaises(ValueError):
            self.analyze(document)

    def test_restricted_ancestry_rejected_before_original_artifact_read(self):
        source = self.service.record('source', {'title': 'Restricted', 'content': 'No research',
            'origin': 'local', 'permitted_uses': ['display']})
        artifact = self.blob(parents=[source['id']])
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read occurred')):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.analyze(artifact=artifact)

    def test_restricted_calibration_source_refuses_no_analysis_append(self):
        source = self.service.record('source', {'title': 'Restricted calibration', 'content': 'No research',
            'origin': 'local', 'permitted_uses': ['display']})
        document = input_document(self.model)
        document['axis_context'][0].update(semantics='measured', calibration_status='documented',
                                           calibration_ref=source['id'])
        count = len(self.service.ledger.list('measurement_analysis'))
        with self.assertRaisesRegex(ValueError, 'permit'):
            self.analyze(document)
        self.assertEqual(len(self.service.ledger.list('measurement_analysis')), count)

    def test_wrong_scope_model_hash_axis_unit_or_condition_refuses(self):
        for field, change in [('model_hash', '0' * 64), ('model_id', self.source['id']),
                ('axis_ids', ['right', 'left']), ('units', ['m', 'mm']),
                ('frame_id', 'other'), ('reference_state', 'hot_ejection'), ('method_revision', 'other')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.analyze(input_document(self.model, **{field: change}))
        document = input_document(self.model)
        document['scope']['machine_id'] = self.source['id']
        with self.assertRaises(ValueError):
            self.analyze(document)

    def test_source_and_artifact_scope_alias_conflicts_refuse(self):
        other = self.service.record('material', {'name': 'Other', 'family': 'PP'})
        for metadata in [{'material_id': other['id']}, {'scope': {'material_id': other['id']}},
                         {'reference_state': 'hot_ejection'}]:
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                self.analyze(artifact=self.blob(metadata=metadata))
        source = self.service.record('source', {'title': 'Wrong material', 'content': 'Mismatch',
            'origin': 'local', 'permitted_uses': ['research'], 'material_id': other['id']})
        with self.assertRaises(ValueError):
            self.domain.record('measurement_model', self.model_input(source_ids=[source['id']]))

    def test_grade_lot_closure_rejects_other_material_even_without_declared_grade(self):
        other = self.service.record('material', {'name': 'Other', 'family': 'PP'})
        grade = self.service.record('grade', {'name': 'Other grade', 'supplier': 'Fixture',
            'specification_revision': '1', 'material_id': other['id']})
        lot = self.service.record('lot', {'name': 'Other lot', 'grade_id': grade['id']})
        data = self.model_input()
        data['scope']['lot_id'] = lot['id']
        with self.assertRaisesRegex(ValueError, 'material_id'):
            self.domain.record('measurement_model', data)

    def test_matching_scope_closure_preserves_actual_related_records(self):
        grade = self.service.record('grade', {'name': 'Matched grade', 'supplier': 'Fixture',
            'specification_revision': '1', 'material_id': self.material['id']})
        lot = self.service.record('lot', {'name': 'Matched lot', 'grade_id': grade['id']})
        data = self.model_input()
        data['scope']['lot_id'] = lot['id']
        model = self.domain.record('measurement_model', data)
        self.assertTrue({lot['id'], grade['id'], self.material['id']} <= set(model['parents']))
        self.assertIsNone(model['payload']['scope']['grade_id'])
        self.assertEqual(self.analyze(model=model)['result']['status'], 'computed')

    def test_source_alias_scope_closure_cannot_hide_conflicting_material(self):
        other = self.service.record('material', {'name': 'Other', 'family': 'PP'})
        grade = self.service.record('grade', {'name': 'Other grade', 'supplier': 'Fixture',
            'specification_revision': '1', 'material_id': other['id']})
        # The model leaves grade_id unknown, but this declared grade still has
        # a known relationship to a different material.
        with self.assertRaisesRegex(ValueError, 'material_id'):
            self.analyze(artifact=self.blob(metadata={'grade_id': grade['id']}))

    def test_source_alias_relationship_rights_checked_before_artifact_read(self):
        restricted = self.service.record('source', {'title': 'Restricted grade', 'content': 'No research',
            'origin': 'local', 'permitted_uses': ['display']})
        grade = self.service.record('grade', {'name': 'Restricted grade', 'supplier': 'Fixture',
            'specification_revision': '1', 'material_id': self.material['id']}, [restricted['id']])
        artifact = self.blob(metadata={'grade_id': grade['id']})
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read occurred')):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.analyze(artifact=artifact)

    def test_model_sources_reject_conflicting_optional_grades_in_either_order(self):
        grades = self.grade_pair()
        sources = [self.scoped_source('Grade ' + str(i), {'grade_id': grade['id']}, nested=bool(i))
                   for i, grade in enumerate(grades)]
        before = len(self.service.ledger.list('measurement_model'))
        for ordered in (sources, sources[::-1]):
            with self.subTest(order=[s['id'] for s in ordered]), self.assertRaisesRegex(ValueError, 'grade_id'):
                self.domain.record('measurement_model', self.model_input(source_ids=[s['id'] for s in ordered]))
        self.assertEqual(len(self.service.ledger.list('measurement_model')), before)

    def test_raw_and_calibration_source_grades_cannot_conflict_when_model_grade_unknown(self):
        grades = self.grade_pair()
        sources = [self.scoped_source('Context ' + str(i), {'grade_id': grade['id']}, nested=bool(i))
                   for i, grade in enumerate(grades)]
        before = len(self.service.ledger.list('measurement_analysis'))
        for raw_source, calibration_source in (sources, sources[::-1]):
            document = input_document(self.model, values=[15, 10], covariance=[[0, 0], [0, 0]])
            document['axis_context'][0].update(semantics='measured', calibration_status='documented',
                                               calibration_ref=calibration_source['id'])
            artifact = self.blob(document, parents=[raw_source['id']])
            with self.subTest(raw=raw_source['id']), self.assertRaisesRegex(ValueError, 'grade_id'):
                self.analyze(artifact=artifact)
        self.assertEqual(len(self.service.ledger.list('measurement_analysis')), before)

    def test_model_source_scope_is_shared_with_raw_input_before_original_bytes_read(self):
        grade_a, grade_b = self.grade_pair()
        model_source = self.scoped_source('Model A', {'grade_id': grade_a['id']})
        model = self.domain.record('measurement_model', self.model_input(source_ids=[model_source['id']]))
        raw_source = self.scoped_source('Raw B', {'grade_id': grade_b['id']}, nested=True)
        artifact = self.blob(input_document(model), parents=[raw_source['id']])
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read occurred')):
            with self.assertRaisesRegex(ValueError, 'grade_id'):
                self.analyze(artifact=artifact, model=model)

    def test_source_ancestry_and_lot_closure_share_optional_grade_constraints(self):
        grade_a, grade_b = self.grade_pair()
        lot = self.service.record('lot', {'name': 'Lot A', 'grade_id': grade_a['id']})
        lot_source = self.scoped_source('Lot context', {'lot_id': lot['id']})
        grade_source = self.scoped_source('Grade context', {'grade_id': grade_b['id']}, nested=True)
        for parents in ([lot_source['id'], grade_source['id']], [grade_source['id'], lot_source['id']]):
            wrapper = self.scoped_source('Neutral wrapper', {}, parents=parents)
            artifact = self.blob(parents=[wrapper['id']])
            with self.subTest(parents=parents), patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Read occurred')):
                with self.assertRaisesRegex(ValueError, 'grade_id'):
                    self.analyze(artifact=artifact)

    def test_optional_machine_constraints_cannot_disagree_across_model_sources(self):
        machines = [self.service.record('machine', {'name': name, 'manufacturer': 'Fixture',
            'model': 'Synthetic', 'controller_revision': '1', 'nature': 'synthetic',
            'processes': ['injection_moulding'], 'interfaces': []}) for name in ('Cell A', 'Cell B')]
        sources = [self.scoped_source(machine['payload']['name'], {'machine_id': machine['id']}, nested=bool(i))
                   for i, machine in enumerate(machines)]
        with self.assertRaisesRegex(ValueError, 'machine_id'):
            self.domain.record('measurement_model', self.model_input(source_ids=[s['id'] for s in sources]))

    def test_limits_source_scope_is_shared_with_model_and_analysis_context(self):
        grade_a, grade_b = self.grade_pair()
        source_a = self.scoped_source('Model or raw A', {'grade_id': grade_a['id']})
        source_b = self.scoped_source('Limits B', {'grade_id': grade_b['id']}, nested=True)
        model_a = self.domain.record('measurement_model', self.model_input(source_ids=[source_a['id']]))
        declaration = {'name': 'Scoped limits', 'model_id': model_a['id'], 'coverage_factor': 2,
            'bounds': [{'axis_id': 'gap', 'lower': 0, 'upper': .4}], 'source_ids': [source_b['id']]}
        with self.assertRaisesRegex(ValueError, 'grade_id'):
            self.domain.record('measurement_limits', declaration)
        # Each record is internally consistent; conformance must also reject a
        # conflict that appears only when these separate evidence sets meet.
        declaration['model_id'] = self.model['id']
        limits = self.domain.record('measurement_limits', declaration)
        analysis = self.analyze(artifact=self.blob(parents=[source_a['id']]))
        with self.assertRaisesRegex(ValueError, 'grade_id'):
            self.conform(analysis, limits)

    def test_consistent_discovered_grade_stays_unknown_in_exact_declared_scope(self):
        grade, _ = self.grade_pair()
        lot = self.service.record('lot', {'name': 'Same grade lot', 'grade_id': grade['id']})
        source = self.scoped_source('Direct grade', {'grade_id': grade['id']})
        nested = self.scoped_source('Lot alias', {'lot_id': lot['id']}, nested=True)
        for sources in ([source['id'], nested['id']], [nested['id'], source['id']]):
            with self.subTest(source_order=sources):
                model = self.domain.record('measurement_model', self.model_input(source_ids=sources))
                document = input_document(model)
                document['axis_context'][0].update(semantics='measured', calibration_status='documented',
                                                   calibration_ref=nested['id'])
                analysis = self.analyze(artifact=self.blob(document, parents=[source['id']]), model=model)
                limits = self.domain.record('measurement_limits', {'name': 'Consistent limits',
                    'model_id': model['id'], 'coverage_factor': 2,
                    'bounds': [{'axis_id': 'gap', 'lower': 0, 'upper': .4}], 'source_ids': [nested['id']]})
                conformance = self.conform(analysis, limits)
                for payload in (model['payload'], analysis['result'], analysis['result']['measurement_input'],
                                limits['payload'], conformance):
                    self.assertEqual(payload['scope'], self.model['payload']['scope'])
                self.assertTrue(analysis['result']['context_complete'])
                self.assertEqual(conformance['status'], 'within_declared_limits')
                self.assertEqual(self.domain.verify({'analysis_id': analysis['record']['id']})['result']['status'],
                                 'verified_computation')
                self.assertTrue({grade['id'], lot['id']} <= set(analysis['result']['bound_record_hashes']))

    def test_strict_json_duplicate_nonfinite_invalid_utf8_and_oversize_refuse(self):
        for raw in [b'{"schema":1,"schema":2}', b'{"x":NaN}', b'{"x":1e9999}',
                    b'\xff', b' ' * (1024 * 1024 + 1), b'[' * 2000 + b']' * 2000]:
            with self.subTest(prefix=raw[:20]), self.assertRaises(ValueError):
                self.analyze(artifact=self.blob(raw=raw))

    def test_unknown_fields_malformed_nested_context_and_boolean_numbers_refuse(self):
        documents = []
        for key, value in [('execute_shell', 'do not execute'), ('values', [True, 10]),
                           ('axis_context', {}), ('covariance', [[1, 2], [2, 1]]),
                           ('covariance_basis', 'independent_assumed')]:
            documents.append(input_document(self.model, **{key: value}))
        d = input_document(self.model); d['axis_context'][0]['extra'] = 'invalid'; documents.append(d)
        d = input_document(self.model); d['axis_context'][0]['quality'] = []; documents.append(d)
        for document in documents:
            with self.subTest(document=document), self.assertRaises(ValueError):
                self.analyze(document)

    def test_rehashed_wrong_results_context_or_flags_fail_before_conformance_and_verification(self):
        answer = self.analyze()
        for key, value in [('values', [.1]), ('covariance', [[0]]), ('context_complete', False),
                           ('procurement_authorized', True), ('model_hash', 'f' * 64),
                           ('input_digest', 'f' * 64)]:
            payload = deepcopy(answer['result']); payload[key] = value
            forged = self.service.ledger.append('measurement_analysis', payload, answer['record']['parents'])
            for operation, args in [('verify_measurement_analysis', {'analysis_id': forged['id']}),
                    ('assess_measurement_conformance', {'analysis_id': forged['id'], 'limits_id': self.limits()['id']})]:
                with self.subTest(key=key, operation=operation), self.assertRaisesRegex(ValueError, 'reproduce'):
                    self.domain.operate(operation, args)

    def test_forged_model_or_limit_owned_fields_do_not_bypass_replay(self):
        payload = deepcopy(self.model['payload']); payload['parameters']['offset'] = [20]
        model = self.service.ledger.append('measurement_model', payload, self.model['parents'])
        with self.assertRaisesRegex(ValueError, 'Frozen'):
            self.analyze(model=model)
        limits = self.limits(); payload = deepcopy(limits['payload']); payload['coverage_factor'] = 0
        forged = self.service.ledger.append('measurement_limits', payload, limits['parents'])
        with self.assertRaisesRegex(ValueError, 'Frozen'):
            self.conform(self.analyze(), forged)

    def test_limits_from_different_exact_model_revision_refuse(self):
        other = self.domain.record('measurement_model', self.model_input(name='Different revision'))
        with self.assertRaisesRegex(ValueError, 'another exact'):
            self.conform(self.analyze(), self.limits(model=other))

    def test_calibration_has_explicit_units_and_first_order_joint_result(self):
        axes = [{'axis_id': 'raw', 'quantity': 'sensor_count', 'unit': 'count'},
                {'axis_id': 'gain', 'quantity': 'gain', 'unit': 'mm/count'},
                {'axis_id': 'offset', 'quantity': 'length', 'unit': 'mm'}]
        data = self.model_input(profile='affine_calibration', input_axes=axes,
                               output_axes=[{'axis_id': 'length', 'quantity': 'length', 'unit': 'mm'}], parameters={})
        model = self.domain.record('measurement_model', data)
        document = input_document(model, values=[2, 3, 1], covariance=[[1, 0, 0], [0, .25, 0], [0, 0, .01]])
        result = self.analyze(document, model=model)['result']
        self.assertEqual(result['values'], [7])
        self.assertEqual(result['covariance'], [[10.01]])
        self.assertEqual(result['uncertainty_method'], 'first_order_supplied_joint_covariance')
        for change in ['unit', 'order', 'offset_quantity']:
            wrong = deepcopy(data)
            if change == 'unit': wrong['input_axes'][1]['unit'] = 'mm'
            elif change == 'order': wrong['input_axes'].reverse()
            else: wrong['input_axes'][2]['quantity'] = 'pressure'
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.domain.record('measurement_model', wrong)

    def test_paired_residual_preserves_shared_prediction_covariance(self):
        model = self.domain.record('measurement_model', self.model_input(profile='paired_residual', parameters={}))
        result = self.analyze(model=model)
        self.assertEqual(result['result']['values'], [.2])
        self.assertEqual(result['result']['covariance'], [[.01]])
        bad = self.model_input(profile='paired_residual', parameters={})
        bad['input_axes'][1]['unit'] = 'm'
        with self.assertRaises(ValueError): self.domain.record('measurement_model', bad)

    def test_api_input_fields_purpose_axes_and_unknown_record_kind_are_bounded(self):
        for changes in [{'extra': True}, {'input_axes': []}, {'input_axes': self.model_input()['input_axes'] * 2},
                        {'profile': []}, {'purpose': 'production'}, {'source_ids': []}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.domain.record('measurement_model', self.model_input(**changes))
        with self.assertRaises(ValueError): self.domain.record('measurement_analysis', {})
        with self.assertRaises(ValueError): self.domain.operate('unrecognized', {})
        with self.assertRaises(ValueError): self.domain.operate('verify_measurement_analysis', {'analysis_id': self.model['id']})


if __name__ == '__main__':
    unittest.main()
