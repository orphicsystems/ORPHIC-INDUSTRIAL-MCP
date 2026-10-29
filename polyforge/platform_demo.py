"""Bounded, explicit POLYFORGE v0.3 review fixture.

Every invented number and geometry is demonstration data. No equipment endpoint,
physical observation, qualification, published offer or external write is created.
Existing engine records and user evidence are preserved unchanged.
"""
from copy import deepcopy
import json
import threading

from .engine_demo import seed_engine

KEY = 'polyforge.platform.demo/0.3'
_LOCK = threading.Lock()
CURVE_BYTES = b'time,signal\n0,2\n1,4\n2,6\n'
MEASUREMENT_BYTES = b'value,uncertainty\n<0.1,0.01\n1.2,0.03\n'
PART_OBJ = (
    '# Illustrative box envelope only; no production CAD or tolerances\n'
    'v 0 0 0\nv 80 0 0\nv 80 55 0\nv 0 55 0\n'
    'v 0 0 20\nv 80 0 20\nv 80 55 20\nv 0 55 20\n'
    'f 1 2 3 4\nf 5 8 7 6\nf 1 5 6 2\n'
    'f 2 6 7 3\nf 3 7 8 4\nf 4 8 5 1\n'
).encode()


def _existing(service):
    for record in service.ledger.list('platform_demo'):
        if record['payload'].get('demo_key') == KEY:
            return deepcopy(record['payload']['ids'])
    return None


def _quantity(value, unit):
    return {'value': value, 'unit': unit}


def _identity_refs(ids):
    references = []
    for value in ids.values():
        if isinstance(value, str):
            references.append(value)
        elif isinstance(value, list):
            references.extend(value)
    return list(dict.fromkeys(references))


def _optional_science(service, source_id, include):
    """Optional local worker calls: absence/failure never becomes a fake result."""
    materials = []
    successes = []
    failures = []
    statuses = []
    if not include:
        return materials, successes, failures, [{'status': 'not_requested'}]
    try:
        capabilities = {entry['name']: entry for entry in service.adapters.capabilities()}
    except Exception as exc:
        return materials, successes, failures, [{'status': 'unavailable', 'reason': str(exc)}]
    jobs = (
        ('PolyMetriX', 'describe_polymer', 'Synthetic polyethylene repeat-fragment hypothesis',
         'thermoplastic', {'psmiles': '*CC*'}),
        ('COSMolKit', 'analyze_structure', 'Ethanol model-compound demonstration',
         'molecular_model', {'smiles': 'CCO', 'seed': 42, 'generate_conformer': True}),
    )
    for backend, operation, name, family, inputs in jobs:
        capability = capabilities.get(backend, {})
        if not (capability.get('adapter_registered') or capability.get('registered')):
            statuses.append({'backend': backend, 'operation': operation, 'status': 'unavailable',
                             'reason': capability.get('reason', 'No registered local adapter')})
            continue
        material = service.record('material', {
            'name': name, 'family': family, 'nature': 'synthetic',
            'representation': deepcopy(inputs), 'assumptions': ['Demonstration structure; no commercial grade claim'],
        }, [source_id])
        materials.append(material['id'])
        try:
            response = service.operate(operation, dict(inputs, material_id=material['id'],
                                                       permitted_uses=['research']))
        except Exception as exc:
            failure_id = getattr(exc, 'result_record_id', None)
            if failure_id:
                failures.append(failure_id)
            statuses.append({'backend': backend, 'operation': operation, 'status': 'failed',
                             'reason': str(exc), 'failure_record_id': failure_id})
        else:
            successes.append(response['record']['id'])
            statuses.append({'backend': backend, 'operation': operation, 'status': 'succeeded',
                             'result_record_id': response['record']['id']})
    return materials, successes, failures, statuses


def seed_platform(service, include_optional_adapters=True):
    """Create or reuse one immutable review package; return retained ID keys.

    Optional adapters are local registered scientific workers only. Calls never
    install dependencies, contact equipment, or turn unavailable tools into
    invented successes. A later repeat reuses the original marker and does not
    silently enrich an already reviewed fixture.
    """
    with _LOCK:
        existing = _existing(service)
        if existing is not None:
            return dict(existing, created=False)
        # Keep base seeding outside the extension transaction to avoid reversing
        # the existing engine/manufacturing lock order during concurrent callers.
        base = seed_engine(service)
        base.pop('created', None)
        with service.ledger.transaction():
            existing = _existing(service)
            if existing is not None:
                return dict(existing, created=False)
            source = service.record('source', {
                'title': 'POLYFORGE platform review fixture · synthetic assumptions',
                'content': (
                    'All data, Cross-WLF parameters, part geometry, motion, prices and acceptance limits '
                    'in this fixture are invented software examples. The existing pressure/mass observations '
                    'are synthetic. No physical experiment, supplier performance, machine connection, '
                    'qualified process, funding award or published customer offer is claimed.'
                ),
                'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            })
            metadata = {'nature': 'synthetic', 'capture_channel': 'synthetic_generator',
                        'permitted_uses': ['research'], 'source': 'Explicit platform review fixture'}
            curve = service.artifacts.put(CURVE_BYTES, 'synthetic-curve.csv', 'text/csv',
                                          [source['id']], metadata)
            transform = service.operate('derive_curve_features', {
                'artifact_id': curve['id'], 'time_column': 'time', 'value_column': 'signal',
                'time_unit': 's', 'value_unit': 'g', 'baseline': {'mode': 'none'}, 'filter': {'method': 'none'},
            })['record']
            measurements = service.artifacts.put(MEASUREMENT_BYTES, 'synthetic-bounded-readings.csv', 'text/csv',
                                                 [source['id']], metadata)
            imported = service.operate('ingest_measurement_csv', {
                'artifact_id': measurements['id'], 'columns': {'value': 'value', 'uncertainty': 'uncertainty'},
                'property': 'demonstration_mass_signal', 'unit': 'g', 'method_revision': 'synthetic-import/1',
                'context': {'conditions': {}, 'scope': {}},
            })['record']
            bayes = service.operate('fit_bayesian_process_model', {
                'dataset_id': base['dataset_id'], 'degree': 1, 'prior_precision': 0.001, 'noise_std': 0.05,
            })['record']
            experiments = service.operate('propose_model_experiments', {
                'model_id': bayes['id'],
                'candidates': [{'value': value, 'unit': 'MPa', 'cost': 1} for value in (38, 46, 50)],
                'target': {'min': 11.8, 'max': 12.2, 'unit': 'g'},
                'budget': 2, 'max_count': 2, 'exploration_weight': 1, 'allow_exploration': False,
            })['record']
            question = service.record('research_question', {
                'name': 'Synthetic pressure–mass study',
                'question': 'How do retained synthetic lot differences compare with the declared pressure–mass relationship?',
                'requirement_refs': [base['part_id']], 'nature': 'synthetic',
            }, [source['id']])
            order = service.ledger.get(base['work_order_ids'][-1])['payload']
            scope = {key: order[key] for key in ('assembly_id', 'part_id', 'machine_id', 'tool_id', 'recipe_id')}
            scope['grade_id'] = base['grade_id']
            hypothesis = service.record('hypothesis', {
                'name': 'Synthetic pressure response and lot offset',
                'statement': 'The invented fixture includes a positive pressure–mass trend and an explicit lot offset.',
                'scope': scope, 'supporting_ids': [source['id'], base['model_id']], 'conflicting_ids': [],
                'nature': 'synthetic',
            })
            hypothesis_evaluation = service.operate('evaluate_hypothesis', {'hypothesis_id': hypothesis['id']})['record']

            q = _quantity
            physics = service.record('physics_model', {
                'name': 'Fictional Cross-WLF reference card', 'model_type': 'cross_wlf', 'nature': 'synthetic',
                'parameters': {'D1': q(1000, 'Pa*s'), 'A1': q(10, '1'), 'A2': q(100, 'K'),
                               'Tref': q(400, 'K'), 'tau_star': q(10000, 'Pa'), 'n': q(0.5, '1')},
                'domain': {'temperature': {'min': q(350, 'K'), 'max': q(500, 'K')},
                           'shear_rate': {'min': q(0, '1/s'), 'max': q(10000, '1/s')}},
                'source_ids': [source['id']],
                'assumptions': ['Invented parameters; no calibration, actual material property or process suitability claim'],
            })
            viscosity = service.operate('evaluate_viscosity', {
                'model_id': physics['id'], 'temperature': q(400, 'K'), 'shear_rate': q(10, '1/s'),
            })['record']
            design_space = service.record('design_space', {
                'name': 'Single-grade supplied-mass closure control grid', 'mode': 'formulation',
                'basis': 'mass_as_supplied', 'ingredients': [
                    {'id': 'housing_grade', 'grade_id': base['grade_id'], 'min': 80, 'max': 100, 'step': 10},
                ],
                'total_amount': 100, 'budget': 3, 'max_candidates': 3, 'permitted_uses': ['research'],
                'assumptions': ['Single fictional grade control; no blend compatibility or physical property prediction'],
                'input_evidence_nature': 'synthetic',
            }, [source['id']])
            formulation = service.operate('propose_formulations', {'design_space_id': design_space['id']})['record']
            profile = service.record('material_profile', {
                'grade_id': base['grade_id'], 'polymer_family': 'DEMO_THERMOPLASTIC',
                'supplied_form': 'pellets', 'mechanism': 'melt', 'supported_routes': ['injection_moulding'],
                'source_ids': [source['id']], 'nature': 'synthetic',
                'assumptions': ['Fictional generic grade; route declaration is not physical capability or qualification'],
            })
            route = service.record('process_route', {
                'name': 'Synthetic enclosure injection route', 'material_profile_id': profile['id'],
                'route': 'injection_moulding', 'intermediate_types': [], 'required_capabilities': [],
                'nature': 'synthetic', 'conditions': {'melt_temperature': q(230, 'C'),
                    'mould_temperature': q(35, 'C'), 'injection_pressure': q(60, 'MPa')},
            })
            manufacturing_plan = service.operate('compile_manufacturing_plan', {
                'route_id': route['id'], 'machine_id': base['machine_id'], 'tool_id': base['tool_id'],
            })['record']
            plan = service.record('qualification_plan', {
                'name': 'Synthetic enclosure scope · qualification boundary demonstration', 'scope': scope,
                'criteria': [{'property': 'part_mass', 'min': 11, 'max': 13, 'unit': 'g',
                              'method_revision': 'synthetic-balance/1', 'conditions': {}}],
                'required_lot_count': 2, 'measurement_evidence_ids': [], 'nature': 'synthetic',
            }, [source['id']])
            evaluation = service.operate('evaluate_qualification', {
                'qualification_plan_id': plan['id'], 'inspection_ids': base['inspection_ids'], 'observation_ids': [],
            })['record']
            assembly = service.ledger.get(base['assembly_id'])['payload']
            grade_ids = sorted({service.ledger.get(c['part_id'])['payload']['grade_id'] for c in assembly['components']})
            sku = service.record('sku_configuration', {
                'name': 'Synthetic enclosure assembly configuration', 'assembly_id': base['assembly_id'],
                'options': {'purpose': 'software review only'}, 'nature': 'synthetic',
                'claim_scope': {'assembly_id': base['assembly_id'], 'grade_ids': grade_ids},
            }, [source['id']])
            costs = service.record('cost_snapshot', {
                'name': 'Fictional quote costs · declared assumptions', 'currency': 'CAD', 'yield_fraction': 0.95,
                'nature': 'synthetic', 'lines': [
                    {'category': 'Material and processing', 'value': 5, 'basis': 'per_started_part', 'source_id': source['id']},
                    {'category': 'Inspection and packing', 'value': 1, 'basis': 'per_good_part', 'source_id': source['id']},
                    {'category': 'Order engineering', 'value': 200, 'basis': 'per_order', 'source_id': source['id']},
                ],
            })
            tooling = service.record('tooling_option', {
                'name': 'Fictional tooling scenario · no supplier quotation', 'currency': 'CAD',
                'capital_cost': 0, 'setup_cost_per_order': 100, 'cycle_seconds': 30,
                'amortization_good_parts': 10000, 'source_ids': [source['id']], 'nature': 'synthetic',
            })
            offer = service.record('offer_revision', {
                'name': 'Synthetic enclosure offer · not published', 'sku_id': sku['id'], 'quantity': 100,
                'currency': 'CAD', 'unit_price': 20, 'cost_snapshot_id': costs['id'],
                'tooling_option_id': tooling['id'], 'nature': 'synthetic',
            })
            quote = service.operate('evaluate_quote', {'offer_id': offer['id']})['record']

            part_file = service.artifacts.put(PART_OBJ, 'illustrative-enclosure-envelope.obj', 'text/plain',
                                              [source['id'], base['part_id']], metadata)
            part_scene = service.operate('import_geometry', {
                'artifact_id': part_file['id'], 'format': 'obj', 'unit': 'mm',
            })['record']
            trajectory_data = {'unit': 'angstrom', 'elements': ['O', 'H', 'H'], 'frames': [
                {'time_s': t, 'positions': [[0, 0, 0], [1, 0.1*t, 0], [0, 1, 0.1*t]]} for t in (0, 1, 2)
            ], 'source': 'Invented illustrative motion; not a solver trajectory'}
            trajectory_file = service.artifacts.put(json.dumps(trajectory_data, allow_nan=False).encode(),
                'illustrative-molecular-motion.json', 'application/json', [source['id']], metadata)
            trajectory_scene = service.operate('import_geometry', {
                'artifact_id': trajectory_file['id'], 'format': 'trajectory_json', 'unit': 'angstrom',
            })['record']
            molecular_materials, optional_results, optional_failures, optional_status = _optional_science(
                service, source['id'], include_optional_adapters)
            ids = dict(base, source_id=source['id'], curve_artifact_id=curve['id'], curve_transform_id=transform['id'],
                       measurement_artifact_id=measurements['id'], measurement_import_id=imported['id'],
                       imported_observation_ids=imported['payload']['observation_ids'], bayesian_model_id=bayes['id'],
                       model_experiment_proposal_id=experiments['id'], research_question_id=question['id'],
                       hypothesis_id=hypothesis['id'], hypothesis_evaluation_id=hypothesis_evaluation['id'],
                       physics_model_id=physics['id'], physics_result_id=viscosity['id'], design_space_id=design_space['id'],
                       design_proposal_id=formulation['id'], material_profile_id=profile['id'], process_route_id=route['id'],
                       manufacturing_plan_id=manufacturing_plan['id'], qualification_plan_id=plan['id'],
                       qualification_evaluation_id=evaluation['id'], sku_id=sku['id'], cost_snapshot_id=costs['id'],
                       tooling_option_id=tooling['id'], offer_id=offer['id'], quote_assessment_id=quote['id'],
                       part_geometry_artifact_id=part_file['id'], part_scene_id=part_scene['id'],
                       trajectory_artifact_id=trajectory_file['id'], trajectory_scene_id=trajectory_scene['id'],
                       molecular_material_ids=molecular_materials, adapter_result_ids=optional_results,
                       adapter_failure_ids=optional_failures)
            service.ledger.append('platform_demo', {
                'demo_key': KEY, 'schema': 'polyforge.platform_demo/0.3', 'ids': ids,
                'nature': 'synthetic', 'qualification': 'NOT_QUALIFIED_SYNTHETIC_ONLY',
                'physical_experiments_claimed': 0, 'machine_write_enabled': False,
                'optional_tools': optional_status,
                'interpretation': 'A browsable software review fixture, not physical manufacturing, a calibrated material model, supplier evidence or a published offer.',
            }, _identity_refs(ids))
            return dict(ids, created=True)
