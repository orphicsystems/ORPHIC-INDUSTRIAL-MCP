"""Invented temporal/filter/sensor controls for the shared program runtime."""
from copy import deepcopy

from .ledger import canonical
from .measurement_dynamics import INPUT_SCHEMA, MeasurementDynamics


KEY = 'polyforge.measurement_dynamics_demo/0.1'


def seed_measurement_dynamics(service):
    """Retain/reuse three explicit numerical controls and their six-stage program."""
    s = service
    with s.ledger.transaction():
        prior = [r for r in s.ledger.list('measurement_dynamics_demo') if r['payload'].get('demo_key') == KEY]
        if prior:
            return dict(prior[-1]['payload']['ids'], created=False)
        domain = getattr(s, 'measurement_dynamics', None) or MeasurementDynamics(s)
        material = s.record('material', {'name': 'Fictional outdoor housing for dynamics controls', 'family': 'ASA'})
        source = s.record('source', {'title': 'Synthetic temporal uncertainty and linear-model controls',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'material_id': material['id'],
            'content': 'Invented correlated pressure captures, scalar dimension estimates and a '
                       'pressure/rate sensor study. All state transitions, noise covariances, '
                       'independence assumptions and source contexts are synthetic software '
                       'controls. They do not characterize or qualify a resin, gauge or machine.'})
        definition = s.record('material_definition', {'name': 'Fictional dynamics-control housing context',
            'material_id': material['id'], 'source_ids': [source['id']], 'input_quantities': {}})
        scope = {'material_id': material['id'], 'grade_id': None, 'formulation_id': None,
            'lot_id': None, 'machine_id': None, 'work_order_id': None, 'specimen_id': None}

        def axis(identity, quantity, unit):
            return {'axis_id': identity, 'quantity': quantity, 'unit': unit}

        def plan(name, profile, inputs, outputs, parameters):
            return domain.record('measurement_dynamics_plan', {'name': name, 'profile': profile,
                'input_axes': inputs, 'output_axes': outputs, 'parameters': parameters,
                'scope': deepcopy(scope), 'method_revision': 'synthetic-dynamics/1',
                'frame_id': 'synthetic_dynamics_reference', 'reference_state': 'conditioned_23C',
                'source_ids': [source['id']]}, [definition['id']])

        temporal = plan('Synthetic causal pressure average with shared uncertainty', 'causal_fir',
            [axis('pressure', 'pressure', 'MPa')], [axis('filtered_pressure', 'pressure', 'MPa')],
            {'weights': [.5, .5], 'sample_interval_s': 1., 'time_tolerance_s': 0.})
        state = plan('Synthetic scalar dimension estimate with declared noise', 'linear_gaussian_state',
            [axis('observed_width', 'length', 'mm')], [axis('estimated_width', 'length', 'mm')],
            {'transition': [[1.]], 'transition_offset': [0.], 'observation': [[1.]], 'observation_offset': [0.],
             'initial_mean': [0.], 'initial_covariance': [[1.]], 'initial_timestamp': '2026-10-29T12:00:00+00:00',
             'process_covariance': [[0.]], 'measurement_covariance': [[1.]],
             'process_measurement_covariance': [[0.]], 'sample_interval_s': 1., 'time_tolerance_s': 0.,
             'noise_assumption': 'white_joint_process_measurement_independent_of_prior',
             'numerical_relative_tolerance': 1e-12})
        sensors = plan('Synthetic pressure/rate observability and one-sensor budget', 'linear_observability',
            [axis('pressure', 'pressure', 'MPa'), axis('pressure_rate', 'pressure_rate', 'MPa/s')],
            [axis('pressure_gauge', 'pressure', 'MPa'), axis('rate_gauge', 'pressure_rate', 'MPa/s')],
            {'transition': [[1., 1.], [0., 1.]], 'sensitivity': [[1., 0.], [0., 1.]],
             'measurement_covariance': [[1., 0.], [0., 4.]], 'state_scales': [1., 1.],
             'horizon': 2, 'sensor_budget': 1, 'relative_rank_tolerance': 1e-10,
             'noise_assumption': 'white_measurement_noise_across_time_source_declared',
             'model_scope': 'declared_linear'})

        def artifact(bound, name, values, times, joint_covariance=None):
            p = bound['payload']
            contexts = [{'quality': 'good', 'semantics': 'declared',
                'calibration_status': 'not_applicable', 'calibration_ref': None} for _ in p['input_axes']]
            body = {'schema': INPUT_SCHEMA, 'plan_id': bound['id'], 'plan_hash': bound['hash'],
                'scope': deepcopy(scope), 'method_revision': p['method_revision'],
                'frame_id': p['frame_id'], 'reference_state': p['reference_state'],
                'axis_ids': [a['axis_id'] for a in p['input_axes']], 'units': [a['unit'] for a in p['input_axes']],
                'frames': [{'sample_id': name + '_' + str(i),
                    'source_timestamp': f'2026-10-29T12:00:{second:02d}+00:00',
                    'capture_timestamp': f'2026-10-29T12:00:{second:02d}+00:00',
                    'values': row, 'axis_context': deepcopy(contexts)}
                    for i, (row, second) in enumerate(zip(values, times))]}
            if p['profile'] == 'causal_fir':
                body.update(joint_covariance=joint_covariance,
                    covariance_basis='unknown' if joint_covariance is None else 'full_joint_temporal_source_declared')
            else:
                body['noise_assumption'] = p['parameters']['noise_assumption']
            return s.artifacts.put(canonical(body).encode(), name + '.json', 'application/json',
                [source['id'], bound['id']], {'nature': 'synthetic', 'capture_channel': 'synthetic_generator',
                                            'permitted_uses': ['research']})

        temporal_blob = artifact(temporal, 'temporal', [[40.], [42.], [44.]], [0, 1, 2],
            [[1., .8, .8], [.8, 1., .8], [.8, .8, 1.]])
        state_blob = artifact(state, 'state', [[2.], [2.]], [1, 2])
        sensor_blob = artifact(sensors, 'sensors', [[40., 2.]], [0])
        unknown_blob = artifact(temporal, 'temporal_unknown', [[40.], [42.], [44.]], [0, 1, 2])
        cases = {
            'temporal': {'plan_id': temporal['id'], 'artifact_id': temporal_blob['id'],
                         'operation': 'analyze_temporal_measurements', 'expected_status': 'computed'},
            'state': {'plan_id': state['id'], 'artifact_id': state_blob['id'],
                      'operation': 'estimate_linear_state', 'expected_status': 'computed'},
            'sensors': {'plan_id': sensors['id'], 'artifact_id': sensor_blob['id'],
                        'operation': 'assess_sensor_observability', 'expected_status': 'computed'},
        }
        stages = []
        for name, case in cases.items():
            stages.append({'id': name, 'name': 'Compute supplied ' + name + ' model', 'kind': 'operation',
                'operation': case['operation'], 'input': {'plan_id': case['plan_id'], 'artifact_id': case['artifact_id'],
                    'as_of': '2026-10-29T12:01:00+00:00'}, 'criteria': [{'path': ['status'], 'equals': case['expected_status']}]})
            stages.append({'id': name + '_verify', 'name': 'Recompute original ' + name + ' inputs', 'kind': 'operation',
                'operation': 'verify_measurement_dynamics', 'input': {}, 'depends_on': [name],
                'bindings': {'analysis_id': {'stage': name, 'path': ['record', 'id']}},
                'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]})
        program = s.record('computational_program', {'name': 'POLYFORGE · temporal uncertainty and supplied-model studies',
            'objective': 'Retain causal support and full covariance, declared linear state/noise assumptions and '
                         'bounded sensor studies with exact replay. No plant-model identification or qualification follows.',
            'material_ids': [material['id']], 'source_ids': [source['id']], 'stages': stages})
        ids = {'program_id': program['id'], 'material_id': material['id'], 'material_definition_id': definition['id'],
            'source_id': source['id'], 'scope': scope, 'as_of': '2026-10-29T12:01:00+00:00',
            'cases': cases, 'temporal_unknown_artifact_id': unknown_blob['id'], 'stages': stages}
        s.ledger.append('measurement_dynamics_demo', {'demo_key': KEY, 'ids': ids, 'nature': 'synthetic'},
                        [program['id'], source['id']])
        return dict(ids, created=True)
