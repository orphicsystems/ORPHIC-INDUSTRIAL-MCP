"""Connected numerical development controls, with physical evidence gaps visible."""
from copy import deepcopy

from .continuum import seed_continuum_control
from .material_optimization_demo import seed_material_optimization
from .measurement_dynamics_demo import seed_measurement_dynamics

KEY = 'polyforge.research_completion_demo/0.1'


def seed_research_completion(service):
    with service.ledger.transaction():
        previous = [r for r in service.ledger.list('research_completion_demo')
                    if r['payload'].get('demo_key') == KEY]
        if previous:
            return dict(previous[-1]['payload']['ids'], created=False)
        inverse = seed_material_optimization(service)
        dynamics = seed_measurement_dynamics(service)
        continuum = seed_continuum_control(service)
        stages = deepcopy(dynamics['stages'])
        stages.extend([
            {'id': 'inverse', 'name': 'Continuously search the exact material response model',
             'kind': 'operation', 'operation': 'optimize_material_design',
             'input': {'plan_id': inverse['inverse_plan_id']},
             'criteria': [{'path': ['status'], 'equals': 'computational_proposals'}]},
            {'id': 'inverse_verify', 'name': 'Recompute the original search and model bindings',
             'kind': 'operation', 'operation': 'verify_material_design', 'input': {},
             'depends_on': ['inverse'], 'bindings': {'result_id': {'stage': 'inverse', 'path': ['record', 'id']}},
             'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]},
            {'id': 'pilot', 'name': 'Prepare specimen/test collection and retain missing physical inputs',
             'kind': 'operation', 'operation': 'compile_material_pilot',
             'input': {'plan_id': inverse['pilot_plan_id']},
             'criteria': [{'path': ['status'], 'equals': 'blocked_missing_inputs'}]},
            {'id': 'filling', 'name': 'Advance a transient thin-cavity filling field',
             'kind': 'operation', 'operation': 'run_continuum_study', 'input': continuum['run_input'],
             'criteria': [{'path': ['status'], 'equals': 'checkpointed'}]},
            {'id': 'filling_resume', 'name': 'Continue from an independently verified numerical checkpoint',
             'kind': 'operation', 'operation': 'resume_continuum_study',
             'input': {'step_budget': continuum['continuation_step_budget']},
             'depends_on': ['filling'], 'bindings': {'result_id': {'stage': 'filling', 'path': ['record', 'id']}},
             'criteria': [{'path': ['status'], 'equals': 'filled'}]},
            {'id': 'filling_verify', 'name': 'Recompute the complete original filling/continuation history',
             'kind': 'operation', 'operation': 'verify_continuum_study', 'input': {},
             'depends_on': ['filling_resume'],
             'bindings': {'result_id': {'stage': 'filling_resume', 'path': ['record', 'id']}},
             'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]},
            {'id': 'temporal_unknown', 'name': 'Preserve a capture with unknown temporal covariance',
             'kind': 'operation', 'operation': 'analyze_temporal_measurements',
             'input': {'plan_id': dynamics['cases']['temporal']['plan_id'],
                       'artifact_id': dynamics['temporal_unknown_artifact_id'], 'as_of': dynamics['as_of']},
             'criteria': [{'path': ['status'], 'equals': 'unresolved'}]},
            {'id': 'temporal_unknown_verify', 'name': 'Recompute the explicit missing-covariance branch',
             'kind': 'operation', 'operation': 'verify_measurement_dynamics', 'input': {},
             'depends_on': ['temporal_unknown'],
             'bindings': {'analysis_id': {'stage': 'temporal_unknown', 'path': ['record', 'id']}},
             'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]},
        ])
        materials = list(dict.fromkeys([inverse['material_id'], dynamics['material_id'], continuum['material_id']]))
        sources = list(dict.fromkeys([inverse['source_id'], dynamics['source_id'], continuum['source_id']]))
        program = service.record('computational_program', {
            'name': 'POLYFORGE · integrated material research and pilot readiness',
            'objective': 'Connect declared temporal uncertainty, supplied-model estimation, continuous '
                         'inverse design, physical-pilot evidence gaps and transient field continuation '
                         'through exact original-source verification. All inputs are synthetic controls.',
            'material_ids': materials, 'source_ids': sources, 'stages': stages})
        ids = {'program_id': program['id'], 'material_ids': materials, 'source_ids': sources,
               'inverse': inverse, 'dynamics': dynamics, 'continuum': continuum}
        service.ledger.append('research_completion_demo', {'demo_key': KEY, 'ids': ids, 'nature': 'synthetic'},
                              [program['id']] + sources)
        return dict(ids, created=True)


def seed_manufacturing_completion(service):
    """Connect actual offline tooling and source-declared internal operations."""
    from .tooling_completion import seed_tooling_completion
    from .commercial_operations_demo import seed_commercial_operations
    from .service_exchange_demo import seed_service_exchange_control
    key = 'polyforge.manufacturing_completion_demo/0.1'
    with service.ledger.transaction():
        previous = [r for r in service.ledger.list('manufacturing_completion_demo')
                    if r['payload'].get('demo_key') == key]
        if previous:
            return dict(previous[-1]['payload']['ids'], created=False)
        tooling = seed_tooling_completion(service)
        commercial = seed_commercial_operations(service)
        exchange = seed_service_exchange_control(service)
        def port(stage):
            return {'stage': stage, 'path': ['record', 'id']}
        stages = [
            {'id': 'mould', 'kind': 'operation', 'name': 'Generate the declared two-plate mould concept',
             'operation': 'generate_mould_assembly', 'input': {'plan_id': tooling['mould_plan_id']},
             'criteria': [{'path': ['status'], 'equals': 'generated_for_engineering_review'},
                          {'path': ['tool_cutting_authorized'], 'equals': False}]},
            {'id': 'mould_verify', 'kind': 'operation', 'name': 'Recompute original mould solids and read-backs',
             'operation': 'verify_tooling_completion', 'input': {}, 'depends_on': ['mould'],
             'bindings': {'result_id': port('mould')},
             'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]},
            {'id': 'plate_cam', 'kind': 'operation', 'name': 'Prepare fixed-plate paths and offline G-code',
             'operation': 'plan_tooling_cam', 'input': {'plan_id': tooling['cam_plan_id']},
             'depends_on': ['mould'], 'bindings': {'mould_result_id': port('mould')},
             'criteria': [{'path': ['status'], 'equals': 'prepared_for_simulation_review'},
                          {'path': ['tool_cutting_authorized'], 'equals': False}]},
            {'id': 'cam_verify', 'kind': 'operation', 'name': 'Recompute exact plate, fixture and cutter envelopes',
             'operation': 'verify_tooling_completion', 'input': {}, 'depends_on': ['plate_cam'],
             'bindings': {'result_id': port('plate_cam')},
             'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]},
        ] + deepcopy(commercial['stages']) + deepcopy(exchange['stages'])
        definition = service.ledger.get(tooling['definition_id'])['payload']
        materials = list(dict.fromkeys([definition['material_id'], commercial['material_id'], exchange['material_id']]))
        sources = [tooling['source_id'], commercial['source_id'], exchange['source_id']]
        program = service.record('computational_program', {
            'name': 'POLYFORGE · integrated tooling, internal operations and report intake',
            'objective': 'Connect actual offline CAD and plate CAM, exact internal draft accounting and '
                         'stock allocations, and source-bound external-report import/replay. '
                         'All supplied business and material evidence is synthetic control data.',
            'material_ids': materials, 'source_ids': sources, 'stages': stages})
        ids = {'program_id': program['id'], 'material_ids': materials, 'source_ids': sources,
               'tooling': tooling, 'commercial': commercial, 'exchange': exchange}
        service.ledger.append('manufacturing_completion_demo', {'demo_key': key, 'ids': ids, 'nature': 'synthetic'},
                              [program['id']] + sources)
        return dict(ids, created=True)
