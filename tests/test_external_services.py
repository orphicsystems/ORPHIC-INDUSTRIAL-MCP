"""Synthetic external-development contracts; no provider or lab is contacted."""
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from polyforge.external_services import ExternalServices, REPORT_SCHEMA
from polyforge.service import Service


class ExternalServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = Service(Path(self.temp.name) / 'external.sqlite3')
        self.external = ExternalServices(self.s)
        self.build()

    def tearDown(self):
        self.temp.cleanup()

    def build(self, nature='synthetic'):
        self.nature = nature
        self.source = self.s.record('source', {'title': 'Fictional external-services control',
            'content': 'All vendors, quotes, samples and results are contract fixtures. SECRET_FORMULA stays private.',
            'origin': 'local', 'nature': nature, 'permitted_uses': ['research', 'supplier_review']})
        self.material = self.s.record('material', {'name': 'Fixture polymer', 'family': 'thermoplastic', 'nature': nature}, [self.source['id']])
        self.grade = self.s.record('grade', {'name': 'Fixture grade', 'material_id': self.material['id'],
            'supplier': 'Fictional supplier', 'specification_revision': 'fixture/1', 'nature': nature})
        self.lot = self.s.record('lot', {'name': 'Fixture lot', 'grade_id': self.grade['id'], 'nature': nature})
        self.definition = self.s.record('material_definition', {'name': 'Exact candidate', 'material_id': self.material['id'],
            'grade_id': self.grade['id'], 'source_ids': [self.source['id']]})
        self.certificate = self.blob(b'Fictional scope declaration, not an authenticated certificate.')
        self.drawing = self.blob(b'Selected drawing only.')
        self.secret = self.blob(b'SECRET_FORMULA must not be expanded into a packet.')
        self.scope = {'matrix': 'thermoplastic', 'specimen': 'moulded_bar'}
        self.conditions = {'temperature_C': 23, 'conditioning': 'dry_24h'}
        self.provider = self.provider_record()
        self.batch = self.batch_record()
        self.request = self.request_record()

    def blob(self, content, uses=None, parents=None, nature=None):
        return self.s.artifacts.put(content, 'retained-evidence.bin', 'application/octet-stream',
            [self.source['id']] if parents is None else parents,
            {'nature': nature or self.nature, 'permitted_uses': ['research', 'supplier_review'] if uses is None else uses})

    def provider_record(self, **updates):
        data = {'name': 'Fictional external developer', 'services': ['compounding', 'testing', 'moulding'],
            'source_ids': [self.source['id']], 'accreditation_claims': [{
                'standard': 'ISO/IEC 17025 example declaration, unverified', 'scope_artifact_id': self.certificate['id'],
                'valid_from': '2026-01-01', 'valid_until': '2026-12-31',
                'methods': [{'method_revision': 'fixture-tensile/1', 'scope': deepcopy(self.scope)}]}]}
        data.update(updates)
        return self.external.record('external_service_provider', data)

    def batch_record(self, **updates):
        data = {'name': 'Fictional ten-kg development batch', 'definition_id': self.definition['id'], 'quantity_kg': 10,
            'lot_id': self.lot['id'], 'source_ids': [self.source['id']],
            'samples': [{'sample_id': 'A', 'state': 'prepared', 'quantity_kg': 1},
                        {'sample_id': 'B', 'state': 'unknown', 'quantity_kg': None}]}
        data.update(updates)
        return self.external.record('development_batch', data)

    def request_record(self, **updates):
        term = {'text': 'Declared fixture terms, no agreement made.', 'source_id': self.source['id']}
        data = {'name': 'Fictional tensile quote request', 'provider_id': self.provider['id'], 'service': 'testing',
            'definition_id': self.definition['id'], 'batch_id': self.batch['id'], 'sample_ids': ['A'], 'quantity_kg': 1,
            'methods': [{'id': 'strength', 'property': 'tensile_strength', 'method_revision': 'fixture-tensile/1',
                'unit': 'MPa', 'conditions': deepcopy(self.conditions), 'scope': deepcopy(self.scope), 'min': 50, 'max': 80}],
            'terms': {key: deepcopy(term) for key in ('confidentiality', 'ownership', 'cleanout', 'residual_return')},
            'source_ids': [self.source['id']], 'disclosure_artifact_ids': [self.drawing['id']],
            'accreditation_required': True, 'status': 'quote_only'}
        data.update(updates)
        return self.external.record('external_service_request', data)

    def row(self, **updates):
        data = {'id': 'result-A', 'sample_id': 'A', 'criterion_id': 'strength', 'property': 'tensile_strength',
            'method_revision': 'fixture-tensile/1', 'unit': 'MPa', 'conditions': deepcopy(self.conditions),
            'scope': deepcopy(self.scope), 'performed_on': '2026-10-27', 'value': 60, 'qualifier': '=',
            'reported_bound': None, 'uncertainty': 2, 'uncertainty_unit': 'MPa', 'uncertainty_basis': 'declared expanded interval, k=2'}
        data.update(updates)
        return data

    def report_source(self, rows=None, **updates):
        r = self.request['payload']
        data = {'schema': REPORT_SCHEMA, 'request_id': self.request['id'], 'provider_id': r['provider_id'],
            'definition_id': r['definition_id'], 'batch_id': r['batch_id'], 'report_identifier': 'Fictional-report-1',
            'issued_on': '2026-10-28', 'measurements': rows or [self.row()]}
        data.update(updates)
        return self.blob(json.dumps(data, allow_nan=False).encode())

    def intake(self, source=None, original=None):
        source = source or self.report_source()
        original = original or self.blob(b'%PDF-1.7 Fictional original report.')
        return self.external.operate('intake_external_service_report', {'request_id': self.request['id'],
            'structured_artifact_id': source['id'], 'original_report_artifact_id': original['id']})

    def review(self, report, **updates):
        data = {'report_id': report['id'], 'reviewer': 'Explicit fixture reviewer', 'reviewed_on': '2026-10-28',
            'report_authenticity': 'accepted', 'accreditation_authenticity': 'accepted',
            'rationale': 'Responsible manual disposition in a synthetic software fixture, not laboratory authentication.',
            'source_ids': [self.source['id']]}
        data.update(updates)
        return self.external.record('external_service_review', data)

    def assess(self, report, review=None):
        data = {'report_id': report['id'], 'as_of': '2026-10-29'}
        if review:
            data['manual_review_id'] = review['id']
        return self.external.operate('assess_external_service_report', data)['result']

    def quote(self, **updates):
        data = {'request_id': self.request['id'], 'quote_reference': 'Fictional quote 1', 'quoted_on': '2026-10-28',
            'valid_until': '2026-11-28', 'minimum_quantity_kg': 0, 'minimum_samples': 1,
            'price_amount': 100, 'currency': 'CAD', 'price_basis': 'total', 'turnaround_days': 14,
            'source_ids': [self.source['id']]}
        data.update(updates)
        return self.external.record('external_service_quote', data)

    def test_exact_report_retains_sources_and_requires_manual_research_review(self):
        report = self.intake()['record']
        result = self.assess(report)
        self.assertEqual(result['measurements'][0]['numeric_status'], 'pass')
        self.assertEqual(result['measurements'][0]['claimed_accreditation_coverage']['status'], 'source_claim_covers_method_scope_date')
        self.assertEqual(result['eligible_research_labels'], [])
        reviewed = self.assess(report, self.review(report))
        self.assertEqual(len(reviewed['eligible_research_labels']), 1)
        exported = json.loads(self.s.artifacts.read(reviewed['research_labels_artifact_id']))
        self.assertEqual(exported['labels'], reviewed['eligible_research_labels'])
        self.assertFalse(exported['automatic_training_authorized'])
        self.assertEqual(reviewed['eligible_research_labels'][0]['nature'], 'synthetic')
        self.assertFalse(reviewed['eligible_research_labels'][0]['automatic_training_authorized'])
        self.assertFalse(reviewed['accreditation_authenticated'])
        self.assertFalse(reviewed['physical_authenticity_established'])
        self.assertFalse(reviewed['assembly_qualification_established'])
        ancestry = {row['id'] for row in self.s.ledger.package(report['id'])['records']}
        self.assertTrue({self.source['id'], self.definition['id'], self.batch['id'], self.request['id'], self.certificate['id']} <= ancestry)

    def test_reported_inputs_never_create_physical_observations_or_release(self):
        self.build('reported')
        before = {kind: len(self.s.ledger.list(kind)) for kind in ('observation', 'inspection', 'release_decision', 'material_model')}
        report = self.intake()['record']
        result = self.assess(report, self.review(report))
        self.assertEqual(report['payload']['nature'], 'reported')
        label = result['eligible_research_labels'][0]
        self.assertEqual(label['classification'], 'reported_external_result')
        self.assertEqual(label['nature'], 'reported')
        self.assertEqual(before, {kind: len(self.s.ledger.list(kind)) for kind in before})
        self.assertFalse(result['production_authorized'])

    def test_wrong_request_provider_definition_batch_and_sample_are_rejected(self):
        for key in ('request_id', 'provider_id', 'definition_id', 'batch_id'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'binding'):
                self.intake(self.report_source(**{key: 'wrong'}))
        with self.assertRaisesRegex(ValueError, 'sample'):
            self.intake(self.report_source([self.row(sample_id='B')]))

    def test_wrong_method_and_conditions_remain_reported_but_ineligible(self):
        report = self.intake(self.report_source([self.row(method_revision='fixture-tensile/2', conditions={'temperature_C': 90})]))['record']
        result = self.assess(report, self.review(report))
        row = result['measurements'][0]
        self.assertIn('method_revision_mismatch', row['reasons'])
        self.assertIn('conditions_mismatch', row['reasons'])
        self.assertFalse(row['eligible_research_label'])
        self.assertEqual(self.s.ledger.list('external_report_measurement')[-1]['payload']['method_revision'], 'fixture-tensile/2')

    def test_accreditation_scope_and_validity_are_exact_source_claims(self):
        for change in ('expired', 'unknown_dates', 'wrong_scope'):
            claims = deepcopy(self.provider['payload']['accreditation_claims'])
            if change == 'expired':
                claims[0]['valid_until'] = '2026-01-02'
            elif change == 'unknown_dates':
                claims[0]['valid_from'] = None
            else:
                claims[0]['methods'][0]['scope'] = {'matrix': 'metal'}
            provider = self.provider_record(accreditation_claims=claims)
            self.request = self.request_record(provider_id=provider['id'])
            report = self.intake()['record']
            row = self.assess(report, self.review(report))['measurements'][0]
            with self.subTest(change=change):
                self.assertEqual(row['numeric_status'], 'pass')
                self.assertFalse(row['eligible_research_label'])
                self.assertIn('required_accreditation_claim_scope_uncovered', row['reasons'])

    def test_censored_values_and_missing_uncertainty_stay_explicit(self):
        rows = [self.row(value=None, qualifier='<', reported_bound=10, uncertainty=None, uncertainty_basis=None)]
        report = self.intake(self.report_source(rows))['record']
        stored = report['payload']['measurements'][0]
        self.assertIsNone(stored['value'])
        self.assertEqual(stored['reported_bound'], 10)
        result = self.assess(report, self.review(report))
        self.assertEqual(result['eligible_research_labels'], [])
        self.assertEqual(result['measurements'][0]['numeric_status'], 'inconclusive')
        self.assertIn('censored_or_missing_point_value', result['measurements'][0]['reasons'])

    def test_unit_conversion_keeps_negative_and_borderline_research_labels(self):
        rows = [self.row(value=60000, unit='kPa', uncertainty=2000, uncertainty_unit='kPa'),
                self.row(id='below', value=40, uncertainty=1), self.row(id='borderline', value=50, uncertainty=2)]
        report = self.intake(self.report_source(rows))['record']
        result = self.assess(report, self.review(report))
        self.assertEqual([row['numeric_status'] for row in result['measurements']], ['pass', 'fail', 'inconclusive'])
        self.assertEqual(result['measurements'][0]['value'], 60)
        self.assertEqual(result['measurements'][0]['uncertainty'], 2)
        self.assertEqual(len(result['eligible_research_labels']), 3)
        thermal = {'id': 'temperature', 'property': 'transition_temperature', 'method_revision': 'fixture-thermal/1',
            'unit': 'C', 'quantity_kind': 'absolute_temperature', 'conditions': deepcopy(self.conditions),
            'scope': deepcopy(self.scope), 'min': 20, 'max': 30}
        self.request = self.request_record(methods=[thermal], accreditation_required=False)
        report = self.intake(self.report_source([self.row(criterion_id='temperature', property='transition_temperature',
            method_revision='fixture-thermal/1', value=298.15, unit='K', uncertainty=2, uncertainty_unit='K')]))['record']
        converted = self.assess(report, self.review(report))['measurements'][0]
        self.assertAlmostEqual(converted['value'], 25)
        self.assertEqual(converted['uncertainty'], 2)

    def test_quote_minimums_are_supplier_source_values_not_universal_defaults(self):
        high = self.quote(minimum_quantity_kg=1000)['payload']
        self.assertEqual(high['minimum_status'], 'below_supplier_minimum')
        self.assertEqual(high['minimum_quantity_kg'], 1000)
        normal = self.quote()['payload']
        self.assertEqual(normal['minimum_status'], 'meets_declared_minimum')
        unknown = self.quote(minimum_quantity_kg=None, minimum_samples=None, price_amount=None, currency=None,
                             price_basis='unknown', turnaround_days=None, valid_until=None)['payload']
        self.assertEqual(unknown['minimum_status'], 'unknown')
        self.assertIsNone(unknown['price_amount'])
        self.assertFalse(normal['price_authenticity_established'])
        self.assertFalse(normal['order_placed'])
        with self.assertRaisesRegex(ValueError, 'currency'):
            self.quote(currency=None)

    def test_batch_parent_mass_and_lot_must_match_exact_definition(self):
        child = self.batch_record(parent_batch_id=self.batch['id'], quantity_kg=2)
        self.assertEqual(child['payload']['definition_id'], self.definition['id'])
        with self.assertRaisesRegex(ValueError, 'parent mass'):
            self.batch_record(parent_batch_id=self.batch['id'], quantity_kg=11)
        other = self.s.record('grade', {'name': 'Other grade', 'material_id': self.material['id'],
            'supplier': 'Fictional', 'specification_revision': '2'})
        lot = self.s.record('lot', {'name': 'Other lot', 'grade_id': other['id']})
        with self.assertRaisesRegex(ValueError, 'grade'):
            self.batch_record(lot_id=lot['id'])
        with self.assertRaisesRegex(ValueError, 'mass'):
            self.batch_record(quantity_kg=.5)

    def test_requests_cannot_be_orders_or_omit_terms_or_provider_service(self):
        for updates in ({'status': 'ordered'}, {'service': 'freight'}, {'terms': {}}, {'quantity_kg': 20}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                self.request_record(**updates)
        self.assertFalse(self.request['payload']['message_sent'])
        self.assertEqual(self.request['payload']['status'], 'quote_only')

    def test_json_packet_contains_only_selected_allowed_bytes(self):
        result = self.external.operate('prepare_external_service_packet', {'request_id': self.request['id'],
            'artifact_ids': [self.drawing['id']], 'disclosure_use': 'supplier_review'})['result']
        raw = self.s.artifacts.read(result['packet_artifact_id'])
        content = json.loads(raw)
        self.assertEqual([item['artifact_id'] for item in content['attachments']], [self.drawing['id']])
        self.assertNotIn(b'SECRET_FORMULA', raw)
        self.assertFalse(content['formula_or_ancestor_expansion_performed'])
        self.assertFalse(result['message_sent'])
        with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('must reject before bytes')):
            with self.assertRaisesRegex(ValueError, 'allowlist'):
                self.external.operate('prepare_external_service_packet', {'request_id': self.request['id'],
                    'artifact_ids': [self.secret['id']], 'disclosure_use': 'supplier_review'})

    def test_zip_packet_contains_exact_selected_attachment_and_manifest(self):
        result = self.external.operate('prepare_external_service_packet', {'request_id': self.request['id'],
            'artifact_ids': [self.drawing['id']], 'format': 'zip', 'disclosure_use': 'supplier_review'})['result']
        with zipfile.ZipFile(io.BytesIO(self.s.artifacts.read(result['packet_artifact_id']))) as archive:
            self.assertEqual(archive.namelist(), ['manifest.json', 'attachments/0000.bin'])
            self.assertEqual(archive.read('attachments/0000.bin'), b'Selected drawing only.')
            self.assertNotIn('records.json', archive.namelist())

    def test_intake_and_disclosure_rights_are_checked_before_bytes(self):
        restricted = self.s.record('source', {'title': 'Restricted input', 'content': 'Display only',
            'origin': 'local', 'permitted_uses': ['display']})
        report_source = self.blob(b'{}', uses=['display'], parents=[restricted['id']])
        original = self.blob(b'Original report')
        internal_only = self.blob(b'Internal drawing', uses=['research'])
        request = self.request_record(disclosure_artifact_ids=[internal_only['id']])
        with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('bytes touched')):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.intake(report_source, original)
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.external.operate('prepare_external_service_packet', {'request_id': request['id'],
                    'artifact_ids': [internal_only['id']], 'disclosure_use': 'supplier_review'})

    def test_report_intake_is_idempotent_and_changed_source_identity_conflicts(self):
        source = self.report_source()
        original = self.blob(b'Original report')
        first = self.intake(source, original)['record']
        count = len(self.s.ledger.list())
        second = self.intake(source, original)['record']
        self.assertEqual(first['id'], second['id'])
        self.assertEqual(len(self.s.ledger.list()), count)
        with self.assertRaisesRegex(ValueError, 'identity already exists'):
            self.intake(self.report_source([self.row(value=70)]), original)
        same_bytes_new_identity = self.blob(self.s.artifacts.read(source['id']))
        with self.assertRaisesRegex(ValueError, 'identity already exists'):
            self.intake(same_bytes_new_identity, original)

    def test_missing_requested_sample_and_unknown_context_are_inconclusive(self):
        self.request = self.request_record(sample_ids=['A', 'B'])
        report = self.intake(self.report_source([self.row(conditions=None, uncertainty_basis=None)]))['record']
        result = self.assess(report, self.review(report))
        self.assertEqual(len(result['measurements']), 2)
        self.assertIn('unknown_conditions_or_scope', result['measurements'][0]['reasons'])
        self.assertEqual(result['measurements'][1]['sample_id'], 'B')
        self.assertEqual(result['measurements'][1]['reasons'], ['requested_result_not_reported'])
        self.assertEqual(result['eligible_research_labels'], [])

    def test_manual_review_must_bind_exact_report_and_known_dates(self):
        first = self.intake()['record']
        second = self.intake(self.report_source(report_identifier='Fictional-report-2'))['record']
        with self.assertRaisesRegex(ValueError, 'another report'):
            self.assess(first, self.review(second))
        with self.assertRaisesRegex(ValueError, 'after as_of'):
            self.assess(first, self.review(first, reviewed_on='2026-11-01'))
        with self.assertRaisesRegex(ValueError, 'precedes'):
            self.review(first, reviewed_on='2026-10-01')
        with self.assertRaisesRegex(ValueError, 'ISO'):
            self.external.operate('assess_external_service_report', {'report_id': first['id'], 'as_of': 'unknown'})

    def test_unaccredited_methods_can_be_requested_without_fabricating_claims(self):
        provider = self.provider_record(accreditation_claims=[])
        self.request = self.request_record(provider_id=provider['id'], accreditation_required=False)
        report = self.intake()['record']
        result = self.assess(report, self.review(report, accreditation_authenticity='unconfirmed'))
        self.assertEqual(len(result['eligible_research_labels']), 1)
        self.assertEqual(result['measurements'][0]['claimed_accreditation_coverage']['status'], 'no_covering_source_claim')
        self.assertFalse(result['accreditation_authenticated'])

    def test_invalid_dates_nonfinite_numbers_and_changed_originals_fail(self):
        with self.assertRaisesRegex(ValueError, 'follows'):
            self.intake(self.report_source([self.row(performed_on='2026-10-30')]))
        with self.assertRaises(ValueError):
            self.batch_record(quantity_kg=float('inf'))
        with self.assertRaises(ValueError):
            self.intake(self.report_source([self.row(uncertainty=-1)]))
        duplicate = self.s.artifacts.read(self.report_source()['id']).replace(b'"request_id":', b'"request_id":"ambiguous","request_id":', 1)
        with self.assertRaises(ValueError):
            self.intake(self.blob(duplicate))
        source = self.report_source()
        original = self.blob(b'Original report')
        report = self.intake(source, original)['record']
        retained = self.s.artifacts.path_for(original['id'])
        retained.chmod(0o600)
        retained.write_bytes(b'Changed content')
        with self.assertRaisesRegex(ValueError, 'digest|size'):
            self.assess(report)


if __name__ == '__main__':
    unittest.main()
