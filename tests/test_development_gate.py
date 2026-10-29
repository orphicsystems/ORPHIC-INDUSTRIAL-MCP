"""Reported/synthetic contract fixtures, never actual laboratory or machine work."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from polyforge.external_services import REPORT_SCHEMA
from polyforge.service import Service


class DevelopmentGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = Service(Path(self.temp.name) / 'gate.sqlite3')
        self.build_model()

    def tearDown(self):
        self.temp.cleanup()

    def source(self, name, nature=None, uses=None):
        return self.s.record('source', {'title': name, 'content': 'Invented source-declaration contract fixture; no physical experiment or supplier contact.',
            'origin': 'local', 'nature': nature or self.fidelity, 'permitted_uses': uses or ['research', 'supplier_review']})

    def definition(self, fraction, name):
        formulation = self.s.record('formulation_revision', {'name': name + ' formulation', 'source_ids': [self.root['id']],
            'formulation': {'basis': 'mass_as_supplied', 'ingredients': [{'id': 'resin', 'amount': 100 * (1 - fraction)}, {'id': 'filler', 'amount': 100 * fraction}]}})
        return self.s.record('material_definition', {'name': name, 'material_id': self.material['id'], 'grade_id': self.grade['id'],
            'formulation_id': formulation['id'], 'source_ids': [self.root['id']], 'input_quantities': {'loading': {
                'value': fraction, 'unit': 'fraction', 'quantity_kind': 'generic', 'semantic_basis': 'declared_loading', 'availability': 'before_experiment'}}})

    def observation(self, definition, group, value=60, **changes):
        data = {'property': 'tensile_strength', 'value': value, 'unit': 'MPa', 'uncertainty': .2,
            'method_revision': 'fixture-tensile/1', 'conditions': deepcopy(self.conditions), 'nature': self.fidelity,
            'channel': 'document' if self.fidelity == 'reported' else 'synthetic_generator', 'source_id': group['id'],
            'scope': {'material_definition_id': definition['id'], 'group_id': group['id']}}
        data.update(changes)
        return self.s.operate('normalize_observation', data)['record']

    def table(self, definitions):
        return self.s.operate('transform_materials', {'schema_id': self.schema['id'], 'definition_ids': [d['id'] for d in definitions]})['record']

    def build_model(self, fidelity='reported'):
        self.fidelity = fidelity
        self.root = self.source('Gate root, fictional source declarations')
        self.material = self.s.record('material', {'name': 'Fixture thermoplastic', 'family': 'thermoplastic', 'nature': fidelity}, [self.root['id']])
        self.grade = self.s.record('grade', {'name': 'Fixture grade', 'material_id': self.material['id'], 'supplier': 'Fictional',
            'specification_revision': 'fixture/1', 'nature': fidelity}, [self.root['id']])
        self.conditions = {'test_temperature_K': 296.15, 'conditioning': 'fixture-dry'}
        self.target = {'property': 'tensile_strength', 'unit': 'MPa', 'quantity_kind': 'generic', 'method_revision': 'fixture-tensile/1',
            'conditions': deepcopy(self.conditions), 'direction': 'maximize', 'min': 50, 'max': 80, 'max_holdout_rmse': 5}
        self.schema = self.s.record('feature_schema', {'name': 'One declared loading feature', 'source_ids': [self.root['id']], 'features': [{
            'name': 'loading', 'transform': 'input_quantity', 'key': 'loading', 'unit': 'fraction', 'quantity_kind': 'generic',
            'semantic_basis': 'declared_loading', 'availability': 'before_experiment'}]})
        self.training = [self.definition(f, 'Training ' + str(i)) for i, f in enumerate((0, .1, .2, .15))]
        self.training_groups = [self.source('Independent declared training source ' + str(i)) for i in range(4)]
        rows = [{'definition_id': d['id'], 'group_id': g['id'], 'observations': {'tensile_strength': self.observation(d, g)['id']}}
                for d, g in zip(self.training, self.training_groups)]
        dataset = self.s.operate('build_material_dataset', {'feature_table_id': self.table(self.training)['id'], 'targets': [self.target],
            'rows': rows, 'grouping_unit': 'source', 'holdout_group_ids': [self.training_groups[-1]['id']], 'fidelity': fidelity})['record']
        self.model = self.s.operate('fit_material_model', {'dataset_id': dataset['id'], 'hyperparameters': {'tensile_strength': {
            'length_scales': [1], 'signal_std': {'value': 1, 'unit': 'MPa'}, 'prior_mean': {'value': 60, 'unit': 'MPa'},
            'future_noise_std': {'value': .5, 'unit': 'MPa'}}}})['record']
        self.candidate = self.definition(.1, 'Frozen toll candidate')
        self.candidate_table = self.table([self.candidate])
        self.machine = self.s.record('machine', {'name': 'Declared fixture machine', 'manufacturer': 'Fictional', 'model': 'Unbound fixture',
            'controller_revision': 'fixture/1', 'clamp_force_kn': 800, 'processes': ['injection_moulding', 'extrusion_blow_moulding'],
            # Manufacturing contracts require physical/synthetic classification.
            # This is only a source-declared fixture machine, never contacted.
            'interfaces': [], 'nature': 'physical' if fidelity == 'reported' else 'synthetic'}, [self.root['id']])
        self.profile_input = {'name': 'Source-declared injection envelope', 'machine_id': self.machine['id'], 'controller_revision': 'fixture/1',
            'process': 'injection_moulding', 'source_ids': [self.root['id']], 'limits': {
                'clamp_force': {'min': 0, 'max': 800, 'unit': 'kN'}, 'shot_volume': {'min': 5, 'max': 250, 'unit': 'cm3'},
                'melt_temperature': {'min': 430, 'max': 560, 'unit': 'K'}}}
        self.profile = self.s.record('machine_capability_profile', self.profile_input)
        self.requirements = {'projected_area': {'value': 80, 'unit': 'cm2', 'basis': 'all_cavities_and_runners'},
            'cavity_pressure': {'value': 40, 'unit': 'MPa'}, 'clamp_margin': 1.5,
            'shot_volume': {'value': 80, 'unit': 'cm3', 'basis': 'all_cavities_and_runners'},
            'melt_temperature': {'min': 450, 'max': 520, 'unit': 'K'}}

    def fit(self, profile=None, requirements=None, definition=None):
        return self.s.operate('assess_candidate_machine_fit', {'profile_id': (profile or self.profile)['id'],
            'definition_id': (definition or self.candidate)['id'], 'requirements': deepcopy(self.requirements if requirements is None else requirements),
            'source_ids': [self.root['id']]})

    def confirmation(self, group_pattern=None, values=None, before_plan=False):
        pattern = group_pattern or [0, 1, 2]
        groups = {i: self.source('Untouched prospective source ' + str(i)) for i in set(pattern)}
        definitions = [self.definition(.05 + i * .04, 'Confirmation ' + str(i)) for i in range(len(pattern))]
        table = self.table(definitions)
        cases = [{'definition_id': d['id'], 'group_id': groups[i]['id']} for d, i in zip(definitions, pattern)]
        def labels():
            return [{'definition_id': d['id'], 'group_id': groups[i]['id'], 'observations': {
                'tensile_strength': self.observation(d, groups[i], 60 if values is None else values[index])['id']}}
                for index, (d, i) in enumerate(zip(definitions, pattern))]
        rows = labels() if before_plan else None
        plan = self.s.record('model_confirmation_plan', {'name': 'Prospective frozen source cohorts', 'model_id': self.model['id'],
            'feature_table_id': table['id'], 'cases': cases, 'source_ids': [self.root['id']]})
        return plan, rows or labels()

    def validate(self, plan, rows):
        return self.s.operate('validate_development_model', {'plan_id': plan['id'], 'rows': rows})

    def artifact(self, content):
        return self.s.artifacts.put(content, 'fixture-report.json', 'application/json', [self.root['id']],
            {'nature': self.fidelity, 'permitted_uses': ['research', 'supplier_review']})

    def complete(self):
        self.plan, rows = self.confirmation()
        self.validation = self.validate(self.plan, rows)['record']
        self.machine_fit = self.fit()['record']
        provider = self.s.record('external_service_provider', {'name': 'Fictional compounding and test provider', 'services': ['compounding', 'testing'],
            'source_ids': [self.root['id']], 'accreditation_claims': []})
        self.batch = self.s.record('development_batch', {'name': 'Exact candidate verification batch', 'definition_id': self.candidate['id'],
            'quantity_kg': 10, 'samples': [{'sample_id': 'A', 'state': 'prepared', 'quantity_kg': .5}], 'source_ids': [self.root['id']]})
        term = {'text': 'Source-declared fixture terms; no contract or disclosure performed.', 'source_id': self.root['id']}
        method = {'id': 'strength', 'property': 'tensile_strength', 'method_revision': self.target['method_revision'], 'unit': 'MPa',
            'conditions': deepcopy(self.conditions), 'scope': {'matrix': 'thermoplastic', 'specimen': 'bar'}, 'min': 50, 'max': 80}
        self.request_input = {'name': 'Bounded toll development request', 'provider_id': provider['id'], 'service': 'compounding',
            'definition_id': self.candidate['id'], 'batch_id': self.batch['id'], 'sample_ids': ['A'], 'quantity_kg': 10,
            'methods': [method], 'terms': {key: deepcopy(term) for key in ('confidentiality', 'ownership', 'cleanout', 'residual_return')},
            'source_ids': [self.root['id']], 'disclosure_artifact_ids': [], 'accreditation_required': False, 'status': 'quote_only'}
        self.request = self.s.record('external_service_request', self.request_input)
        self.quote_input = {'request_id': self.request['id'], 'quote_reference': 'Fictional total-price quote', 'quoted_on': '2026-10-28',
            'valid_until': '2026-12-31', 'minimum_quantity_kg': 1, 'minimum_samples': 1, 'price_amount': 1000, 'currency': 'CAD',
            'price_basis': 'total', 'turnaround_days': 7, 'source_ids': [self.root['id']]}
        self.quote = self.s.record('external_service_quote', self.quote_input)
        lab_request = self.s.record('external_service_request', dict(self.request_input, name='Separate source-declared test', service='testing', quantity_kg=.5))
        report = {'schema': REPORT_SCHEMA, 'request_id': lab_request['id'], 'provider_id': provider['id'], 'definition_id': self.candidate['id'],
            'batch_id': self.batch['id'], 'report_identifier': 'Fixture-lab-report', 'issued_on': '2026-10-28', 'measurements': [{
                'id': 'result-A', 'sample_id': 'A', 'criterion_id': 'strength', 'property': 'tensile_strength', 'method_revision': method['method_revision'],
                'unit': 'MPa', 'conditions': deepcopy(self.conditions), 'scope': deepcopy(method['scope']), 'performed_on': '2026-10-27',
                'value': 60, 'qualifier': '=', 'reported_bound': None, 'uncertainty': 2, 'uncertainty_unit': 'MPa',
                'uncertainty_basis': 'Source-declared expanded interval, k=2'}]}
        structured = self.artifact(json.dumps(report).encode())
        original = self.artifact(b'Fictional original report bytes; no actual laboratory work.')
        self.report = self.s.operate('intake_external_service_report', {'request_id': lab_request['id'], 'structured_artifact_id': structured['id'],
            'original_report_artifact_id': original['id']})['record']
        review = self.s.record('external_service_review', {'report_id': self.report['id'], 'reviewer': 'Explicit fixture reviewer',
            'reviewed_on': '2026-10-28', 'report_authenticity': 'accepted', 'accreditation_authenticity': 'unconfirmed',
            'rationale': 'Source-declaration software fixture, not real authentication.', 'source_ids': [self.root['id']]})
        self.lab = self.s.operate('assess_external_service_report', {'report_id': self.report['id'], 'manual_review_id': review['id'], 'as_of': '2026-10-29'})['record']
        applicability = self.s.record('model_applicability_review', {'name': 'Responsible exact candidate applicability declaration', 'model_id': self.model['id'],
            'definition_id': self.candidate['id'], 'process': 'injection_moulding', 'conditions': {
                'formulation_id': self.candidate['payload']['formulation_id'], 'process': 'injection_moulding',
                'conditioning': {'regime': 'fixture-dry'}, 'ageing': {'regime': 'unaged_control', 'hours': 0}},
            'decision': 'accepted', 'actor': 'Fixture material reviewer', 'responsibility': 'Research applicability review',
            'rationale': 'Declared contract coverage; no causal or physical qualification claim.',
            'evidence_ids': [self.validation['id'], self.lab['id']], 'source_ids': [self.root['id']]})
        self.policy_input = {'name': 'Bounded toll review policy', 'definition_id': self.candidate['id'], 'process': 'injection_moulding',
            'machine_profile_id': self.profile['id'], 'model_id': self.model['id'], 'confirmation_plan_id': self.plan['id'],
            'application_review_id': applicability['id'], 'verification_batch_id': self.batch['id'], 'quantity_kg': 10, 'currency': 'CAD',
            'max_cost_amount': 2000, 'max_lead_days': 14, 'min_target_probability': .99, 'min_validation_groups': 3,
            'min_coverage_lower_bound': .4, 'max_validation_rmse': {'tensile_strength': {'value': 5, 'unit': 'MPa'}},
            'required_lab_properties': ['tensile_strength'], 'source_ids': [self.root['id']]}
        self.policy = self.s.record('procurement_gate_policy', self.policy_input)
        self.assessment_input = {'policy_id': self.policy['id'], 'feature_table_id': self.candidate_table['id'], 'machine_fit_id': self.machine_fit['id'],
            'validation_id': self.validation['id'], 'quote_id': self.quote['id'], 'external_assessment_id': self.lab['id'], 'as_of': '2026-10-29T12:00:00+00:00'}

    def assess(self, **changes):
        request = deepcopy(self.assessment_input)
        request.update(changes)
        return self.s.operate('assess_procurement_gate', request)

    def test_exact_machine_demands_use_complete_area_and_shot_basis(self):
        result = self.fit()['result']
        self.assertEqual(result['status'], 'within_declared_machine_envelope')
        # SI reference: 0.008m2 *40MPa *1.5 =480kN.
        self.assertAlmostEqual(result['required_clamp_force_kN'], 480)
        self.assertEqual({row['unit'] for row in result['checks']}, {'kN', 'cm3', 'K'})
        self.assertFalse(result['manufacturability_established'])
        for field in ('projected_area', 'shot_volume'):
            data = deepcopy(self.requirements); data[field]['basis'] = 'one_cavity_only'
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'basis'):
                self.fit(requirements=data)

    def test_unknown_dimensions_and_outside_machine_demands_never_pass(self):
        unknown = deepcopy(self.profile_input); unknown['limits']['shot_volume']['max'] = None
        profile = self.s.record('machine_capability_profile', unknown)
        self.assertEqual(self.fit(profile=profile)['result']['status'], 'insufficient_machine_data')
        for field in ('melt_temperature', 'shot_volume', 'projected_area', 'clamp_margin'):
            request = deepcopy(self.requirements); request[field] = None
            with self.subTest(field=field):
                self.assertEqual(self.fit(requirements=request)['result']['status'], 'insufficient_machine_data')
        outside = deepcopy(self.requirements); outside['shot_volume']['value'] = 251
        result = self.fit(requirements=outside)['result']
        self.assertEqual(result['status'], 'outside_declared_machine_envelope')
        self.assertEqual(next(r for r in result['checks'] if r['dimension'] == 'shot_volume')['status'], 'outside')

    def test_canonical_units_controller_revision_and_declared_clamp_limit_are_enforced(self):
        for field, unit in (('projected_area', 'm2'), ('shot_volume', 'ml'), ('cavity_pressure', 'bar'), ('melt_temperature', 'C')):
            request = deepcopy(self.requirements); request[field]['unit'] = unit
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'unit|kelvin'):
                self.fit(requirements=request)
        for update in ('controller', 'clamp'):
            data = deepcopy(self.profile_input)
            if update == 'controller':data['controller_revision'] = 'other/2'
            else:data['limits']['clamp_force']['max'] = 900
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.s.record('machine_capability_profile', data)

    def test_blow_profile_requires_its_own_parison_and_pressure_contract(self):
        profile = self.s.record('machine_capability_profile', dict(self.profile_input, process='extrusion_blow_moulding', limits={
            'clamp_force': {'min': 0, 'max': 800, 'unit': 'kN'}, 'parison_mass': {'min': 5, 'max': 200, 'unit': 'g'},
            'melt_temperature': {'min': 430, 'max': 560, 'unit': 'K'}, 'blow_pressure': {'min': .2, 'max': 2, 'unit': 'MPa'}}))
        request = {'projected_area': {'value': 100, 'unit': 'cm2', 'basis': 'all_cavities_and_runners'},
            'blow_pressure': {'value': 1, 'unit': 'MPa'}, 'clamp_margin': 2,
            'parison_mass': {'value': 100, 'unit': 'g', 'basis': 'parison_including_flash'}, 'melt_temperature': {'min': 450, 'max': 500, 'unit': 'K'}}
        result = self.fit(profile=profile, requirements=request)['result']
        self.assertEqual(result['status'], 'within_declared_machine_envelope')
        self.assertAlmostEqual(result['required_clamp_force_kN'], 20)
        request['blow_pressure']['value'] = 2.1
        self.assertEqual(self.fit(profile=profile, requirements=request)['result']['status'], 'outside_declared_machine_envelope')

    def test_confirmation_rejects_reused_training_and_inspected_holdout_groups(self):
        table = self.table([self.candidate])
        for group in (self.training_groups[0], self.training_groups[-1]):
            with self.subTest(group=group['id']), self.assertRaisesRegex(ValueError, 'inspected'):
                self.s.record('model_confirmation_plan', {'name': 'Invalid reused group', 'model_id': self.model['id'],
                    'feature_table_id': table['id'], 'cases': [{'definition_id': self.candidate['id'], 'group_id': group['id']}],
                    'source_ids': [self.root['id']]})

    def test_preexisting_confirmation_observations_remain_unresolved(self):
        # A group with already inspectable labels cannot become prospective.
        with self.assertRaisesRegex(ValueError, 'inspected'):
            self.confirmation(before_plan=True)
        # Substituting old labels after freezing a genuinely fresh cohort also
        # fails the independent record-order check, before label applicability.
        old = self.s.ledger.list('observation')[0]['id']
        plan, rows = self.confirmation()
        for row in rows:
            row['observations']['tensile_strength'] = old
        result = self.validate(plan, rows)['result']
        self.assertEqual(result['status'], 'requires_review')
        self.assertEqual(result['properties']['tensile_strength']['known_group_count'], 0)
        self.assertIsNone(result['properties']['tensile_strength']['coverage_wilson_95_lower'])
        self.assertTrue(all('before the plan' in point['reason'] for point in result['properties']['tensile_strength']['points']))

    def test_wilson_metrics_count_declared_groups_and_require_whole_group_coverage(self):
        plan, rows = self.confirmation([0, 0, 1], [60, 70, 60])
        result = self.validate(plan, rows)['result']['properties']['tensile_strength']
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['known_group_count'], 2)
        self.assertEqual(result['covered_group_count'], 1)
        self.assertEqual(result['coverage_95'], .5)
        self.assertAlmostEqual(result['coverage_wilson_95_lower'], .09453120573423074, places=12)
        plan, rows = self.confirmation()
        all_covered = self.validate(plan, rows)['result']['properties']['tensile_strength']
        self.assertAlmostEqual(all_covered['coverage_wilson_95_lower'], .4385029682449546, places=12)
        self.assertEqual(all_covered['rmse'], 0)

    def test_confirmation_missing_censored_and_wrong_context_are_explicit(self):
        plan, rows = self.confirmation()
        rows[0]['observations'] = {}
        old = self.s.ledger.get(rows[1]['observations']['tensile_strength'])
        changed = self.s.operate('normalize_observation', dict(old['payload']['input_snapshot'], qualifier='<'))['record']
        rows[1]['observations']['tensile_strength'] = changed['id']
        old = self.s.ledger.get(rows[2]['observations']['tensile_strength'])
        changed = self.s.operate('normalize_observation', dict(old['payload']['input_snapshot'], conditions={'conditioning': 'wrong'}))['record']
        rows[2]['observations']['tensile_strength'] = changed['id']
        result = self.validate(plan, rows)['result']
        self.assertEqual(result['status'], 'requires_review')
        self.assertEqual(len(result['unresolved']), 3)
        self.assertEqual(result['properties']['tensile_strength']['known_group_count'], 0)

    def test_reported_source_declarations_can_reach_budgeted_review_without_ordering(self):
        self.complete()
        assessment = self.assess()
        result = assessment['result']
        self.assertEqual(result['status'], 'ready_for_toll_review', result['blocked_reasons'])
        self.assertEqual(result['blocked_reasons'], [])
        self.assertGreater(result['conservative_conditional_target_probability'], .99)
        self.assertEqual(result['nature'], 'reported')
        before = {kind: len(self.s.ledger.list(kind)) for kind in ('observation', 'inspection', 'release_decision')}
        review = self.s.operate('review_procurement_gate', {'assessment_id': assessment['record']['id'], 'decision': 'accepted',
            'actor': 'Fixture budget holder', 'responsibility': 'Bounded development review', 'reason': 'Explicit fixture review only.',
            'source_ids': [self.root['id']], 'as_of': '2026-10-30T12:00:00+00:00'})['result']
        self.assertEqual(review['status'], 'accepted_budgeted_toll_review')
        self.assertEqual(before, {kind: len(self.s.ledger.list(kind)) for kind in before})
        for flag in ('procurement_authorized', 'purchase_order_sent', 'production_authorized', 'physical_execution_authorized', 'machine_write_enabled'):
            self.assertIs(review[flag], False)

    def test_synthetic_confidence_cannot_clear_procurement(self):
        self.build_model('synthetic'); self.complete()
        result = self.assess()
        self.assertGreater(result['result']['conservative_conditional_target_probability'], .99)
        self.assertFalse(result['result']['ready_for_toll_review'])
        self.assertIn('no_synthetic_ancestry', result['result']['blocked_reasons'])
        with self.assertRaisesRegex(ValueError, 'synthetic|held'):
            self.s.operate('review_procurement_gate', {'assessment_id': result['record']['id'], 'decision': 'accepted',
                'actor': 'Fixture reviewer', 'responsibility': 'No authority', 'reason': 'Must be denied.',
                'source_ids': [self.root['id']], 'as_of': '2026-10-30T12:00:00+00:00'})

    def test_known_quote_minimum_price_currency_turnaround_and_dates_are_required(self):
        self.complete()
        for changes in ({'minimum_quantity_kg': 1000}, {'minimum_samples': None}, {'price_amount': 2001},
                        {'currency': 'USD'}, {'price_basis': 'per_kg'}, {'turnaround_days': 15}, {'valid_until': '2026-10-28'}):
            quote = self.s.record('external_service_quote', dict(self.quote_input, **changes))
            with self.subTest(changes=changes):
                result = self.assess(quote_id=quote['id'])['result']
                self.assertIn('quoted_minimum_cost_and_dates', result['blocked_reasons'])

    def test_quote_wrong_definition_service_quantity_and_unknown_terms_are_held(self):
        self.complete()
        other = self.s.record('development_batch', {'name': 'Different definition batch', 'definition_id': self.training[0]['id'], 'quantity_kg': 10,
            'samples': [{'sample_id': 'A', 'state': 'planned', 'quantity_kg': .5}], 'source_ids': [self.root['id']]})
        cases = [{'definition_id': self.training[0]['id'], 'batch_id': other['id']}, {'service': 'testing'}, {'quantity_kg': 9}]
        terms = deepcopy(self.request_input['terms']); terms['ownership']['text'] = 'unknown'; cases.append({'terms': terms})
        for changes in cases:
            request = self.s.record('external_service_request', dict(self.request_input, **changes))
            quote = self.s.record('external_service_quote', dict(self.quote_input, request_id=request['id']))
            with self.subTest(changes=changes):
                self.assertFalse(self.assess(quote_id=quote['id'])['result']['ready_for_toll_review'])

    def test_missing_or_wrong_verification_batch_cannot_clear_the_policy(self):
        self.complete()
        other = self.s.record('development_batch', {'name': 'Other same-definition batch', 'definition_id': self.candidate['id'], 'quantity_kg': 10,
            'samples': [{'sample_id': 'A', 'state': 'planned', 'quantity_kg': .5}], 'source_ids': [self.root['id']]})
        for batch_id in (None, other['id']):
            policy = self.s.record('procurement_gate_policy', dict(self.policy_input, verification_batch_id=batch_id))
            with self.subTest(batch=batch_id):
                self.assertFalse(self.assess(policy_id=policy['id'])['result']['ready_for_toll_review'])

    def test_source_purposes_and_assessment_timezone_are_not_assumed(self):
        restricted = self.source('Display-only declaration', uses=['display'])
        with self.assertRaisesRegex(ValueError, 'permit'):
            self.s.record('machine_capability_profile', dict(self.profile_input, source_ids=[restricted['id']]))
        self.complete()
        with self.assertRaisesRegex(ValueError, 'timezone'):
            self.assess(as_of='2026-10-29T12:00:00')

    def test_accepted_review_rechecks_expiring_quote_at_review_date(self):
        self.complete()
        quote = self.s.record('external_service_quote', dict(self.quote_input, valid_until='2026-10-29'))
        assessment = self.assess(quote_id=quote['id'])
        self.assertTrue(assessment['result']['ready_for_toll_review'])
        with self.assertRaisesRegex(ValueError, 'held'):
            self.s.operate('review_procurement_gate', {'assessment_id': assessment['record']['id'], 'decision': 'accepted',
                'actor': 'Fixture reviewer', 'responsibility': 'Budget review', 'reason': 'Quote expired before review.',
                'source_ids': [self.root['id']], 'as_of': '2026-10-30T12:00:00+00:00'})

    def test_confirmation_metrics_are_recomputed_instead_of_trusting_a_copied_digest(self):
        self.complete()
        altered=deepcopy(self.validation['payload'])
        altered['properties']['tensile_strength']['coverage_wilson_95_lower']=1.
        copied=self.s.ledger.append('development_model_validation',altered,self.validation['parents'])
        result=self.assess(validation_id=copied['id'])['result']
        check=next(item for item in result['checks'] if item['code']=='validation_reproducible')
        self.assertFalse(check['passed'])
        self.assertFalse(result['ready_for_toll_review'])

    def test_external_label_values_are_replayed_from_the_original_report(self):
        self.complete()
        altered=deepcopy(self.lab['payload'])
        altered['eligible_research_labels'][0]['value']=65.
        copied=self.s.ledger.append('external_service_assessment',altered,self.lab['parents'])
        result=self.assess(external_assessment_id=copied['id'])['result']
        check=next(item for item in result['checks'] if item['code']=='external_evidence_reproducible')
        self.assertFalse(check['passed'])
        self.assertFalse(result['ready_for_toll_review'])


if __name__ == '__main__':
    unittest.main()
