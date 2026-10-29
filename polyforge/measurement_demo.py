"""Synthetic correlated-measurement control through the existing OS program.

No source repository is imported or executed. These invented pressures and
dimensions exercise evidence contracts, not a calibrated cell or resin grade.
"""
from copy import deepcopy

from .ledger import canonical
from .manufacturing_demo import seed_manufacturing


KEY = 'polyforge.correlated_measurement_demo/0.1'


def seed_measurement(service, audit_artifact_ids=None):
    s = service
    with s.ledger.transaction():
        prior = [r for r in s.ledger.list('measurement_demo') if r['payload'].get('demo_key') == KEY]
        if prior:
            if audit_artifact_ids is not None and audit_artifact_ids != prior[-1]['payload']['ids']['audit_artifact_ids']:
                raise ValueError('Retained measurement demo binds different source audit artifacts')
            return dict(prior[-1]['payload']['ids'], created=False)
        if audit_artifact_ids is not None and (not isinstance(audit_artifact_ids, list) or
                len(audit_artifact_ids) > 16 or any(not isinstance(key, str) for key in audit_artifact_ids) or
                len(audit_artifact_ids) != len(set(audit_artifact_ids))):
            raise ValueError('Source audit attachments require at most sixteen distinct artifact IDs')
        audit_ids = list(audit_artifact_ids or [])
        for key in audit_ids:
            if s.ledger.get(key)['kind'] != 'evidence_artifact':
                raise ValueError('Source audit attachments must be original retained artifacts')
        old = seed_manufacturing(s)
        grade = s.ledger.get(old['grade_id'])
        source = s.record('source', {
            'title': 'Synthetic correlated measurement control; NCP reference assessment',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'content': 'Invented pressure and conditioned-dimension controls for independent standard '
                       'covariance, affine calibration and residual mathematics. Inspiration: '
                       'https://github.com/orphicsystems/Notations-Control-Protocol at '
                       '861e29fa8f78e3f953991ca7f5f62790a3088df7. The uploaded ZIP exceeded the '
                       'transfer limit and is not asserted identical to that source. No NCP code '
                       'is copied, imported or installed. These are software checks, not physical '
                       'measurements, calibration, resin properties or manufacturing qualification.',
        }, audit_ids)
        scope = {'material_id': grade['payload']['material_id'], 'grade_id': grade['id'],
                 'formulation_id': None, 'lot_id': old['lot_ids'][0],
                 'machine_id': old['machine_id'], 'work_order_id': old['work_order_ids'][0],
                 'specimen_id': None}
        as_of = '2026-10-28T12:00:10+00:00'

        def axis(identity, quantity, unit):
            return {'axis_id': identity, 'quantity': quantity, 'unit': unit}

        def model(name, profile, inputs, outputs, parameters):
            return s.record('measurement_model', {
                'name': name, 'profile': profile, 'input_axes': inputs, 'output_axes': outputs,
                'parameters': parameters, 'scope': scope, 'method_revision': 'synthetic-measurement/1',
                'frame_id': 'synthetic_cell_reference', 'reference_state': 'conditioned_23C',
                'source_ids': [source['id']],
            })

        pressure = model('Declared pressure calibration with correlated gain/offset', 'affine_calibration',
                         [axis('raw', 'voltage', 'mV'), axis('gain', 'pressure_per_voltage', 'MPa/mV'),
                          axis('offset', 'pressure', 'MPa')], [axis('pressure', 'pressure', 'MPa')], {})
        width = model('Repeated conditioned widths with shared uncertainty', 'linear_combination',
                      [axis('width_a', 'length', 'mm'), axis('width_b', 'length', 'mm')],
                      [axis('mean_width', 'length', 'mm')], {'matrix': [[.5, .5]], 'offset': [0.]})
        residual = model('Conditioned width versus declared prediction', 'paired_residual',
                         [axis('observed_width', 'length', 'mm'), axis('predicted_width', 'length', 'mm')],
                         [axis('width_residual', 'length', 'mm')], {})

        def artifact(bound, name, values, covariance):
            p = bound['payload']
            data = {'schema': 'polyforge.measurement_input/0.1', 'model_id': bound['id'],
                    'model_hash': bound['hash'], 'scope': deepcopy(scope),
                    'axis_ids': [a['axis_id'] for a in p['input_axes']],
                    'units': [a['unit'] for a in p['input_axes']],
                    'values': values, 'covariance': covariance,
                    'covariance_basis': 'unknown' if covariance is None else 'full_joint_source_declared',
                    'method_revision': p['method_revision'], 'frame_id': p['frame_id'],
                    'reference_state': p['reference_state'],
                    'source_timestamp': '2026-10-28T12:00:00+00:00',
                    'capture_timestamp': '2026-10-28T12:00:01+00:00',
                    'axis_context': [{'quality': 'good', 'semantics': 'declared',
                                      'calibration_status': 'not_applicable', 'calibration_ref': None}
                                     for _ in values]}
            return s.artifacts.put(canonical(data).encode(), name + '.json', 'application/json',
                                   [source['id'], bound['id']],
                                   {'nature': 'synthetic', 'capture_channel': 'synthetic_generator',
                                    'permitted_uses': ['research']})

        def limits(bound, lower, upper):
            return s.record('measurement_limits', {
                'name': 'Synthetic declared interval for ' + bound['payload']['name'],
                'model_id': bound['id'], 'coverage_factor': 2.,
                'bounds': [{'axis_id': bound['payload']['output_axes'][0]['axis_id'],
                            'lower': lower, 'upper': upper}], 'source_ids': [source['id']],
            })

        cases = [
            ('pressure', pressure, [20., 2., 1.], [[.04, .002, 0.], [.002, .0025, -.005], [0., -.005, .09]],
             limits(pressure, 38., 44.), 'within_declared_limits'),
            ('width', width, [59.98, 60.02], [[.01, .008], [.008, .01]],
             limits(width, 59.85, 60.15), 'unresolved'),
            ('residual', residual, [60.20, 60.], [[.01, .008], [.008, .01]],
             limits(residual, -.05, .05), 'outside_declared_limits'),
            ('unknown', width, [59.98, 60.02], None,
             limits(width, 59.85, 60.15), 'unresolved'),
        ]
        stages = []
        retained = {}

        def port(stage):
            return {'stage': stage, 'path': ['record', 'id']}

        for key, bound, values, covariance, threshold, expected in cases:
            original = artifact(bound, key + '-measurement-input', values, covariance)
            stages.append({'id': key, 'name': 'Retain correlated ' + key + ' evidence',
                           'kind': 'operation', 'operation': 'analyze_measurement_evidence',
                           'input': {'model_id': bound['id'], 'artifact_id': original['id'], 'as_of': as_of},
                           'criteria': [{'path': ['status'], 'equals': 'unresolved' if covariance is None else 'computed'}]})
            stages.append({'id': key + '_verify', 'name': 'Recompute original ' + key + ' arithmetic',
                           'kind': 'operation', 'operation': 'verify_measurement_analysis',
                           'input': {}, 'depends_on': [key], 'bindings': {'analysis_id': port(key)},
                           'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]})
            stages.append({'id': key + '_limits', 'name': 'Keep ' + key + ' conformance separate',
                           'kind': 'operation', 'operation': 'assess_measurement_conformance',
                           'input': {'limits_id': threshold['id']}, 'depends_on': [key, key + '_verify'],
                           'bindings': {'analysis_id': port(key)},
                           'criteria': [{'path': ['status'], 'equals': expected}]})
            retained[key] = {'model_id': bound['id'], 'artifact_id': original['id'],
                             'limits_id': threshold['id'], 'expected_status': expected}
        # The bound work order includes an enclosure assembly with a seal.
        # Declare both exact material identities in the program context, even
        # though these measurement models concern the rigid body and its cell.
        material_ids = list(dict.fromkeys(
            s.ledger.get(s.ledger.get(key)['payload']['grade_id'])['payload']['material_id']
            for key in old['part_ids']))
        program = s.record('computational_program', {
            'name': 'POLYFORGE · correlated measurement evidence and conformance',
            'objective': 'Retain full declared uncertainty, shared correlations, calibration/residual arithmetic '
                         'and unknowns before separate interval review; no physical qualification or release.',
            'material_ids': material_ids, 'source_ids': [source['id']], 'stages': stages,
        })
        result = {'program_id': program['id'], 'source_id': source['id'], 'scope': scope,
                  'cases': retained, 'as_of': as_of, 'audit_artifact_ids': audit_ids}
        s.ledger.append('measurement_demo', {'demo_key': KEY, 'ids': result, 'nature': 'synthetic'},
                        [program['id'], source['id']])
        return dict(result, created=True)
