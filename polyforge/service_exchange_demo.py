"""Explicit synthetic report import control; no provider is contacted."""
from .external_services import REPORT_SCHEMA
from .ledger import canonical
from .service_exchange import ServiceExchange

KEY = 'polyforge.service_exchange_demo/0.1'


def seed_service_exchange_control(service):
    with service.ledger.transaction():
        prior = [r for r in service.ledger.list('service_exchange_demo') if r['payload'].get('demo_key') == KEY]
        if prior:
            return dict(prior[-1]['payload']['ids'], created=False)
        source = service.record('source', {'title': 'Synthetic external exchange control',
            'content': 'Invented provider, request, sample and numerical report for interface verification. '
                       'This source supplies no real material, laboratory report, calibration or commercial commitment.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research']})
        material = service.record('material', {'name': 'Fictional exchange-control thermoplastic',
            'family': 'thermoplastic', 'nature': 'synthetic'}, [source['id']])
        grade = service.record('grade', {'name': 'Fictional exchange-control grade', 'supplier': 'Synthetic fixture',
            'specification_revision': 'synthetic/1', 'material_id': material['id'], 'nature': 'synthetic'})
        lot = service.record('lot', {'name': 'Fictional exchange-control lot', 'grade_id': grade['id'], 'nature': 'synthetic'})
        definition = service.record('material_definition', {'name': 'Fictional exchange-control definition',
            'material_id': material['id'], 'grade_id': grade['id'], 'source_ids': [source['id']]})
        provider = service.record('external_service_provider', {'name': 'Fictional control provider',
            'services': ['testing'], 'source_ids': [source['id']], 'accreditation_claims': []})
        batch = service.record('development_batch', {'name': 'Fictional exchange-control batch',
            'definition_id': definition['id'], 'lot_id': lot['id'], 'quantity_kg': 1.,
            'samples': [{'sample_id': 'control_A', 'state': 'planned', 'quantity_kg': .1}],
            'source_ids': [source['id']]})
        conditions = {'conditioning': 'synthetic_24h', 'temperature_C': 23.}
        scope = {'material_definition_id': definition['id'], 'specimen': 'synthetic_bar'}
        term = {'text': 'Synthetic planning text; no service agreement.', 'source_id': source['id']}
        request = service.record('external_service_request', {'name': 'Fictional exact-scope report request',
            'provider_id': provider['id'], 'service': 'testing', 'definition_id': definition['id'],
            'batch_id': batch['id'], 'sample_ids': ['control_A'], 'quantity_kg': .1,
            'methods': [{'id': 'strength', 'property': 'tensile_strength', 'method_revision': 'synthetic-tensile/1',
                'unit': 'MPa', 'conditions': conditions, 'scope': scope, 'min': 50., 'max': 80.}],
            'terms': {key: dict(term) for key in ('confidentiality', 'ownership', 'cleanout', 'residual_return')},
            'disclosure_artifact_ids': [], 'accreditation_required': False, 'status': 'quote_only',
            'source_ids': [source['id']]})
        report = {'schema': REPORT_SCHEMA, 'request_id': request['id'], 'provider_id': provider['id'],
            'definition_id': definition['id'], 'batch_id': batch['id'], 'report_identifier': KEY,
            'issued_on': '2026-10-29', 'measurements': [{'id': 'control_strength_A', 'sample_id': 'control_A',
                'criterion_id': 'strength', 'property': 'tensile_strength', 'method_revision': 'synthetic-tensile/1',
                'unit': 'MPa', 'conditions': conditions, 'scope': scope, 'performed_on': '2026-10-28',
                'value': 60., 'qualifier': '=', 'reported_bound': None, 'uncertainty': 2.,
                'uncertainty_unit': 'MPa', 'uncertainty_basis': 'invented software-control uncertainty'}]}
        artifact = service.artifacts.put(canonical(report).encode(), 'synthetic-provider-response.json',
            'application/json', [source['id'], request['id']], {'nature': 'synthetic', 'permitted_uses': ['research']})
        binding = ServiceExchange(service).record('external_exchange_binding', {
            'name': 'Exact synthetic report import binding', 'request_id': request['id'], 'profile': 'lab_report_json',
            'expected_sample_ids': ['control_A'], 'expected_criterion_ids': ['strength'],
            'transport_config_name': None, 'max_response_bytes': 1024*1024, 'source_ids': [source['id']]})
        stages = [
            {'id': 'exchange_import', 'kind': 'operation', 'name': 'Import exact source-linked external response',
             'operation': 'import_external_response', 'input': {'binding_id': binding['id'], 'artifact_id': artifact['id']},
             'criteria': [{'path': ['status'], 'equals': 'reported_unverified'}]},
            {'id': 'exchange_verify', 'kind': 'operation', 'name': 'Replay external exchange without network',
             'operation': 'verify_external_exchange', 'input': {}, 'depends_on': ['exchange_import'],
             'bindings': {'receipt_id': {'stage': 'exchange_import', 'path': ['record', 'id']}},
             'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]},
        ]
        ids = {'source_id': source['id'], 'material_id': material['id'], 'grade_id': grade['id'],
            'definition_id': definition['id'], 'provider_id': provider['id'], 'batch_id': batch['id'],
            'request_id': request['id'], 'binding_id': binding['id'], 'artifact_id': artifact['id'], 'stages': stages}
        service.ledger.append('service_exchange_demo', {'demo_key': KEY, 'ids': ids, 'nature': 'synthetic'},
                              [binding['id'], artifact['id']])
        return dict(ids, created=True)
