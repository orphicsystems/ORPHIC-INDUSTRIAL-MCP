"""Invented linear five-response controls, never a material recipe or trial."""
from copy import deepcopy
import threading

from .compound_evidence import CompoundEvidence
from .ledger import canonical

KEY = 'polyforge.compound_prediction.demo/0.1'
_LOCK = threading.Lock()


def build_compound_control(service, *, source_nature='synthetic', response_origin='synthetic'):
    e = CompoundEvidence(service)
    source = service.record('source', {'title': 'Fictional compound prediction arithmetic control',
        'content': 'Invented resin, filler, stabilizer, ingredients, lots, batches, tests and all numerical responses. '
                   'The exact linear functions and calibration perturbations are software controls only. '
                   'No real compound, experimental result, laboratory certificate or process window is supplied.',
        'origin': 'local', 'nature': source_nature, 'permitted_uses': ['research']})
    materials = {}; grades = {}
    for key in ('matrix', 'filler', 'stabilizer', 'compound'):
        materials[key] = service.record('material', {'name': 'Fictional control ' + key,
            'family': 'thermoplastic' if key in {'matrix', 'compound'} else 'declared_control_component', 'nature': source_nature}, [source['id']])
        grades[key] = service.record('grade', {'name': 'Fictional control grade ' + key,
            'supplier': 'Invented software fixture', 'specification_revision': 'synthetic-control/1',
            'material_id': materials[key]['id'], 'nature': source_nature}, [source['id']])
    recipe = service.record('formulation_revision', {'name': 'Fictional supplied-mass arithmetic recipe',
        'formulation': {'basis': 'mass_as_supplied', 'ingredients': [
            {'id': key, 'grade_id': grades[key]['id'], 'role': 'resin' if key == 'matrix' else key, 'amount': amount}
            for key, amount in [('matrix', 80), ('filler', 19), ('stabilizer', 1)]]}, 'source_ids': [source['id']]})
    definition = service.record('material_definition', {'name': 'Fictional fully scoped compound control',
        'material_id': materials['compound']['id'], 'grade_id': grades['compound']['id'],
        'formulation_id': recipe['id'], 'source_ids': [source['id']]})
    profile = e.record('compound_profile', {'name': 'Fictional injection compound profile',
        'definition_id': definition['id'], 'process': 'injection_moulding',
        'component_roles': {'matrix': 'matrix', 'filler': 'filler', 'stabilizer': 'additive'}, 'source_ids': [source['id']]})
    raw_lots = {key: service.record('lot', {'name': 'Invented supplied ingredient lot ' + key,
        'grade_id': grades[key]['id'], 'nature': source_nature}, [source['id']])['id'] for key in ('matrix', 'filler', 'stabilizer')}
    feature_specs = [('test_temperature_K', 'test', 'K', 'absolute_temperature'),
        ('shear_rate_s_1', 'test', '1/s', 'generic'), ('exposure_hours', 'ageing', 'h', 'generic'),
        ('irradiance_W_m2', 'ageing', 'W/m2', 'generic'), ('immersion_hours', 'ageing', 'h', 'generic'),
        ('concentration_fraction', 'ageing', 'fraction', 'generic'),
        ('compression_fraction', 'test', 'fraction', 'generic'), ('pressure_Pa', 'test', 'Pa', 'generic'),
        ('dwell_hours', 'test', 'h', 'generic'), ('melt_temperature_K', 'process', 'K', 'absolute_temperature')]
    features = [{'key': key, 'role': role, 'unit': unit, 'quantity_kind': kind, 'basis': 'prescribed'}
                for key, role, unit, kind in feature_specs]
    target_specs = [
        ('viscosity', 'rheology', 'dynamic_viscosity', 'Pa*s', ['test_temperature_K', 'shear_rate_s_1', 'melt_temperature_K'], 1.),
        ('strength', 'mechanical', 'tensile_strength', 'MPa', ['test_temperature_K', 'melt_temperature_K'], .1),
        ('uv_retention', 'uv', 'tensile_retention_after_uv', 'fraction', ['test_temperature_K', 'exposure_hours', 'irradiance_W_m2'], .002),
        ('uptake', 'chemical', 'immersion_mass_change', 'fraction', ['test_temperature_K', 'immersion_hours', 'concentration_fraction'], .0002),
        ('leak', 'sealing', 'fixture_leak_rate', 'mL/min', ['test_temperature_K', 'compression_fraction', 'pressure_Pa', 'dwell_hours'], .001),
    ]
    targets = []
    for identity, family, prop, unit, keys, scale in target_specs:
        conditions = {'conditioning_revision': 'invented-conditioning/1'}
        conditions.update({'wavelength_band': 'invented-spectrum/1'} if family == 'uv' else
                          {'chemical_identity': 'invented-chemical/1'} if family == 'chemical' else
                          {'fixture_revision': 'invented-seal-fixture/1'} if family == 'sealing' else {})
        targets.append({'id': identity, 'family': family, 'property': prop, 'unit': unit,
            'method_revision': 'synthetic-' + identity + '/1', 'feature_keys': keys, 'fixed_conditions': conditions,
            'criteria': {'max_mae': scale * .25, 'max_rmse': scale * .25, 'max_interval_width': scale * 4,
                         'min_validation_groups': 2, 'min_test_groups': 2, 'min_calibration_groups': 4,
                         'min_coverage': 1., 'min_baseline_improvement': 0.}})
    partitions = {role: [] for role in ('train', 'validation', 'calibration', 'test')}; batches = []; rows = []
    x_pairs = {'train': [(0, 10), (2, 8), (4, 6), (1, 9), (3, 7), (5, 5)],
               'validation': [(1, 9), (3, 7), (5, 5)],
               'calibration': [(0, 10), (2, 8), (4, 6), (1, 9), (3, 7)],
               'test': [(2, 8), (4, 6), (5, 5)]}
    for role, pairs in x_pairs.items():
        for index, pair in enumerate(pairs):
            lot = service.record('lot', {'name': f'Invented {role} finished compound lot {index}',
                'grade_id': grades['compound']['id'], 'formulation_id': recipe['id'], 'nature': source_nature}, [source['id']])
            batch = service.record('development_batch', {'name': f'Invented {role} independent batch {index}',
                'definition_id': definition['id'], 'lot_id': lot['id'], 'quantity_kg': 1.,
                'samples': [{'sample_id': 'sample_A', 'state': 'planned', 'quantity_kg': .1},
                            {'sample_id': 'sample_B', 'state': 'planned', 'quantity_kg': .1}],
                'source_ids': [source['id']]})
            partitions[role].append(batch['id']); batches.append(batch['id'])
            for sample, x in zip(('sample_A', 'sample_B'), pair):
                values = {'test_temperature_K': 300 + x, 'shear_rate_s_1': 20 + 2 * x,
                    'exposure_hours': 100 + 10 * x, 'irradiance_W_m2': 100 + 5 * x,
                    'immersion_hours': 2 + x, 'concentration_fraction': (10 + x) / 100,
                    'compression_fraction': (20 + x) / 100, 'pressure_Pa': 100000 + 1000 * x,
                    'dwell_hours': 1 + x, 'melt_temperature_K': 450 + x}
                response_values = {'viscosity': 1000 - 5 * x, 'strength': 40 + 2 * x,
                    'uv_retention': .95 - .01 * x, 'uptake': .005 + .001 * x, 'leak': .1 + .02 * x}
                responses = {}
                for spec, target in zip(target_specs, targets):
                    identity, _, _, unit, _, scale = spec
                    perturbation = scale * (1 if sample == 'sample_A' else -1) if role == 'calibration' else 0.
                    responses[identity] = {'value': response_values[identity] + perturbation,
                        'unit': unit, 'qualifier': '=', 'origin': response_origin, 'uncertainty': 0., 'uncertainty_kind': 'standard',
                        'coverage_factor': None, 'method_revision': target['method_revision'], 'source_id': source['id']}
                rows.append({'case_id': f'{role}_{index}_{sample}', 'profile_id': profile['id'], 'batch_id': batch['id'],
                    'sample_id': sample, 'component_lot_ids': dict(raw_lots),
                    'features': {f['key']: {'value': values[f['key']], 'unit': f['unit'], 'basis': f['basis']} for f in features},
                    'conditions': {t['id']: deepcopy(t['fixed_conditions']) for t in targets},
                    'responses': responses, 'source_ids': [source['id']]})
    plan = e.record('compound_study_plan', {'name': 'Fictional fixed five-response independent-batch study',
        'profile_ids': [profile['id']], 'features': features, 'targets': targets,
        'partition_batches': partitions, 'independence_unit': 'compound_batch',
        'models': [{'kind': 'mean', 'seed': 42}, {'kind': 'ridge', 'alpha': 0., 'fit_intercept': True, 'seed': 42}],
        'alpha': .2, 'source_ids': [source['id']]})
    artifact = service.artifacts.put(canonical({'schema': 'polyforge.compound_rows/0.1', 'rows': rows}).encode(),
        'invented-compound-controls.json', 'application/json', [source['id']], {'nature': source_nature, 'permitted_uses': ['research']})
    query_row = deepcopy(rows[0]); query_row.update(case_id='prospective_control_A', batch_id=None,
        sample_id='prospective_sample_A', responses={})
    query = service.artifacts.put(canonical({'schema': 'polyforge.compound_rows/0.1', 'rows': [query_row]}).encode(),
        'invented-prospective-control.json', 'application/json', [source['id']], {'nature': source_nature, 'permitted_uses': ['research']})
    return {'source_id': source['id'], 'material_id': materials['compound']['id'], 'grade_id': grades['compound']['id'],
            'component_grade_ids': {k: grades[k]['id'] for k in raw_lots}, 'component_lot_ids': raw_lots,
            'definition_id': definition['id'], 'formulation_id': recipe['id'], 'profile_id': profile['id'],
            'profiles': [profile['id']], 'plan_id': plan['id'], 'artifact_id': artifact['id'], 'rows': rows,
            'query_artifact_id': query['id'], 'query_rows': [query_row], 'targets': targets, 'features': features,
            'batches': batches, 'partition_batches': partitions}


def seed_compound_prediction(service):
    """Prepare an explicitly invented control; never invent firm measurements."""
    with _LOCK:
        markers = [r for r in service.ledger.list('compound_prediction_demo') if r['payload'].get('demo_key') == KEY]
        if markers:
            return dict(markers[-1]['payload']['ids'], created=False)
        with service.ledger.transaction():
            control = build_compound_control(service)
            source = [control['source_id']]
            def stage(identity, operation, status, data=None, bindings=None, dependencies=None, criteria=None):
                return {'id': identity, 'name': identity.replace('_', ' ').capitalize(), 'kind': 'operation',
                    'operation': operation, 'input': data or {}, 'bindings': bindings or {},
                    'depends_on': dependencies or [], 'criteria': [{'path': ['status'], 'equals': status}] + (criteria or [])}
            def bind(identity):
                return {'stage': identity, 'path': ['record', 'id']}
            stages = [
                stage('import_evidence', 'import_compound_evidence', 'retained_compound_evidence',
                      {'plan_id': control['plan_id'], 'artifact_id': control['artifact_id']}),
                stage('audit_evidence', 'audit_compound_evidence', 'research_data_ready',
                      bindings={'dataset_id': bind('import_evidence')}, dependencies=['import_evidence']),
                stage('fit_five_properties', 'fit_compound_models', 'fitted_research_model',
                      bindings={'dataset_id': bind('import_evidence')}, dependencies=['import_evidence', 'audit_evidence'],
                      criteria=[{'path': ['all_retrospective_criteria_passed'], 'equals': True}]),
                stage('verify_fit', 'verify_compound_models', 'verified_computation',
                      bindings={'result_id': bind('fit_five_properties')}, dependencies=['fit_five_properties']),
                stage('predict_properties', 'predict_compound_properties', 'predicted_research_interpolation',
                      {'artifact_id': control['query_artifact_id']}, {'fit_id': bind('fit_five_properties')}, ['fit_five_properties', 'verify_fit']),
                stage('verify_predictions', 'verify_compound_models', 'verified_computation',
                      bindings={'result_id': bind('predict_properties')}, dependencies=['predict_properties']),
                stage('prepare_collection', 'prepare_compound_collection', 'prepared_blank_collection',
                      {'plan_id': control['plan_id']}, dependencies=['audit_evidence']),
                stage('hold_confirmation', 'freeze_compound_confirmation', 'blocked_missing_bindings',
                      {'name': 'Fictional control awaiting actual batch/sample bindings', 'source_ids': source},
                      {'prediction_id': bind('predict_properties')}, ['predict_properties', 'verify_predictions', 'prepare_collection'],
                      [{'path': ['procurement_authorized'], 'equals': False}]),
            ]
            materials = [control['material_id']] + [service.ledger.get(key)['payload']['material_id']
                for key in control['component_grade_ids'].values()]
            program = service.record('computational_program', {
                'name': 'POLYFORGE · exact compound prediction and evidence readiness',
                'objective': 'Exercise five property heads with invented arithmetic controls, retain exact supplied composition and process/ageing context, reproduce predictions and prepare blank data collection. Actual compound validation awaits measured firm data and fresh batch bindings.',
                'material_ids': materials, 'source_ids': source, 'stages': stages})
            result = {key: control[key] for key in ('source_id', 'material_id', 'definition_id',
                'profile_id', 'plan_id', 'artifact_id', 'query_artifact_id')}
            result['program_id'] = program['id']
            service.ledger.append('compound_prediction_demo', {'demo_key': KEY, 'ids': result,
                'nature': 'synthetic', 'qualification': 'NOT_QUALIFIED',
                'actual_compound_validation_established': False}, [program['id']])
            return dict(result, created=True)
