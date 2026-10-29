"""Source-bound extensions for temporal uncertainty and supplied linear models.

The existing measurement domain owns typed scope, source ancestry, rights and
record integrity. This extension retains original inputs, ordered time support,
declared noise assumptions, bounded numerical results and independent replay.
It does not identify plant physics, fit noise or actuate equipment.
"""
from copy import deepcopy
from datetime import timezone
from fractions import Fraction
import hashlib
from pathlib import Path
import re

import numpy as np

from .ledger import canonical, digest
from .materials import derived_nature
from .measurement_evidence import (
    FLAGS, MeasurementEvidence, _axes, _bounded, _ids, _json, _obj, _text, _timestamp,
)
from . import measurement_dynamics_math as numeric


REVISION = 'polyforge.measurement_dynamics/0.1'
KINDS = frozenset({'measurement_dynamics_plan'})
OPERATIONS = frozenset({'analyze_temporal_measurements', 'estimate_linear_state',
                        'assess_sensor_observability', 'verify_measurement_dynamics'})
INPUT_SCHEMA = 'polyforge.measurement_dynamics_input/0.1'
PLAN_FIELDS = {'name', 'profile', 'input_axes', 'output_axes', 'parameters', 'scope',
               'method_revision', 'frame_id', 'reference_state', 'source_ids'}
PROFILES = {'causal_fir': ('analyze_temporal_measurements', 'temporal_measurement_analysis'),
            'linear_gaussian_state': ('estimate_linear_state', 'state_estimation_analysis'),
            'linear_observability': ('assess_sensor_observability', 'sensor_observability_analysis')}
RESULT_KINDS = frozenset(value[1] for value in PROFILES.values())
ROW_ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z')


class MeasurementDynamics:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts
        self.base = getattr(service, 'measurement_evidence', None) or MeasurementEvidence(service)

    def _ref(self, key, kind=None):
        return self.base._ref(key, kind)

    @staticmethod
    def _bounded_links(parents):
        selected = list(dict.fromkeys(parents))
        if len(selected) > 512:
            raise ValueError('Measurement dynamics lineage exceeds 512 records')
        return selected

    def _payload(self, result, parents, purpose):
        parents = self._bounded_links(parents)
        self.base._rights(parents, purpose)
        payload = dict(result, revision=REVISION, purpose=purpose, permitted_uses=['research'],
            nature=derived_nature(self.ledger, parents, default='reported'),
            qualification='NOT_QUALIFIED', computational_only=True,
            bound_record_hashes={key: self._ref(key)['hash'] for key in parents},
            scope_applicability_established=False, **FLAGS)
        if len(canonical(payload).encode()) > 2 * 1024 * 1024:
            raise ValueError('Measurement dynamics result exceeds two MiB')
        return payload, parents

    @staticmethod
    def _state_parameters(parameters):
        if not isinstance(parameters, dict):
            raise ValueError('State parameters require an object')
        expected = (numeric.STATE_FIELDS - {'initial_time_s'}) | {'initial_timestamp'}
        _obj(parameters, 'State parameters', expected)
        _timestamp(parameters['initial_timestamp'], 'Initial state timestamp')
        converted = deepcopy(parameters)
        converted.pop('initial_timestamp')
        converted['initial_time_s'] = 0.
        numeric.validate_state_model(converted)
        return converted

    @staticmethod
    def _sensor_parameters(parameters):
        _obj(parameters, 'Observability parameters', numeric.OBSERVABILITY_FIELDS | {'model_scope'})
        if parameters['model_scope'] not in ('declared_linear', 'declared_local_linearization'):
            raise ValueError('Declare linear or local-linearization sensitivity scope')
        converted = deepcopy(parameters)
        converted.pop('model_scope')
        numeric.validate_sensor_model(converted)
        return converted

    def _plan_payload(self, data, declared_parents):
        p = deepcopy(data)
        if not isinstance(p, dict) or not PLAN_FIELDS <= set(p) or set(p) - PLAN_FIELDS - {'purpose'}:
            raise ValueError('Measurement dynamics plan requires exactly its declared fields')
        _bounded(p)
        p.setdefault('purpose', 'research')
        for field in ('name', 'method_revision', 'reference_state'):
            _text(p[field], field)
        _text(p['frame_id'], 'frame_id', nullable=True)
        profile = p['profile']
        if not isinstance(profile, str) or profile not in PROFILES:
            raise ValueError('Unsupported measurement dynamics profile')
        inputs = _axes(p['input_axes'], 'Input axes')
        outputs = _axes(p['output_axes'], 'Output axes')
        parameters = p['parameters']
        if profile == 'causal_fir':
            _obj(parameters, 'Causal FIR parameters', {'weights', 'sample_interval_s', 'time_tolerance_s'})
            if len(inputs) > 4 or len(inputs) != len(outputs) or any(
                    left['unit'] != right['unit'] or left['quantity'] != right['quantity']
                    for left, right in zip(inputs, outputs)):
                raise ValueError('Temporal filters preserve one through four declared quantities and units')
            numeric.causal_fir([[0.] * len(inputs)], [0.], parameters['weights'], None,
                              parameters['sample_interval_s'], parameters['time_tolerance_s'])
        elif profile == 'linear_gaussian_state':
            n, m = numeric.validate_state_model(self._state_parameters(parameters))
            if len(inputs) != m or len(outputs) != n:
                raise ValueError('State/measurement matrices differ from the declared ordered axes')
        else:
            n, m = numeric.validate_sensor_model(self._sensor_parameters(parameters))
            if len(inputs) != n or len(outputs) != m:
                raise ValueError('Sensor/state matrices differ from the declared ordered axes')
        known = {}
        parents = self.base._scope(p['scope'], known)
        source_ids = self.base._sources(p['source_ids'])
        parents += source_ids + declared_parents
        for key in source_ids + declared_parents:
            parents.extend(self.base._source_scope(self._ref(key), p['scope'], p, known))
            parents = self._bounded_links(parents)
        result = dict(p, schema='polyforge.measurement_dynamics_plan/0.1',
            input_snapshot=deepcopy(p), declared_parent_ids=declared_parents[:],
            numerical_contract_revision=numeric.REVISION,
            coefficient_unit_policy='caller_declared_ordered_axis_relationships_no_automatic_conversion')
        return self._payload(result, parents, p['purpose'])

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported measurement dynamics input kind')
        declared = [] if parents is None else _ids(parents, 'Declared dynamics parents')
        payload, links = self._plan_payload(data, declared)
        return self.ledger.append(kind, payload, links)

    def _plan(self, key, purpose):
        record = self._ref(key, 'measurement_dynamics_plan')
        self.base._rights([key], purpose)
        p = record['payload']
        try:
            rebuilt, parents = self._plan_payload(p['input_snapshot'], p['declared_parent_ids'])
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Frozen dynamics plan is incomplete') from exc
        if canonical(p) != canonical(rebuilt) or record['parents'] != parents or p['purpose'] != purpose:
            raise ValueError('Frozen dynamics plan differs from its original declaration')
        return record

    def _frames(self, original, plan, now, parents, purpose, known):
        p = plan['payload']
        count = len(p['input_axes'])
        frames = original['frames']
        if not isinstance(frames, list) or not 1 <= len(frames) <= numeric.MAX_FRAMES:
            raise ValueError('Measurement dynamics supports one through 32 frames')
        if p['profile'] == 'linear_observability' and len(frames) != 1:
            raise ValueError('A sensor study binds exactly one declared linearization-point frame')
        parsed, checks, seen, calibration_links = [], [], set(), {}
        if p['frame_id'] is None:
            checks.append({'reason': 'unknown_frame', 'sample_id': None, 'axis_id': None})
        last_known = None
        for index, frame in enumerate(frames):
            _obj(frame, 'Dynamics frame', {'sample_id', 'source_timestamp', 'capture_timestamp', 'values', 'axis_context'})
            identity = frame['sample_id']
            if not isinstance(identity, str) or not ROW_ID.fullmatch(identity) or identity in seen:
                raise ValueError('Dynamics sample IDs require distinct bounded ASCII identities')
            seen.add(identity)
            values = numeric.vector(frame['values'], 'Frame values', count, nullable=True)
            source = _timestamp(frame['source_timestamp'], 'source_timestamp', True)
            capture = _timestamp(frame['capture_timestamp'], 'capture_timestamp', True)
            if source is not None and last_known is not None and source <= last_known:
                raise ValueError('Dynamics source timestamps must remain strictly increasing')
            if source is not None:
                last_known = source
            clock_reasons = []
            for reason, failed in (
                    ('unknown_source_timestamp', source is None), ('unknown_capture_timestamp', capture is None),
                    ('future_source_timestamp', source is not None and source > now),
                    ('future_capture_timestamp', capture is not None and capture > now),
                    ('source_after_capture', source is not None and capture is not None and source > capture)):
                if failed:
                    clock_reasons.append(reason)
                    checks.append({'reason': reason, 'sample_id': identity, 'axis_id': None})
            contexts = frame['axis_context']
            if not isinstance(contexts, list) or len(contexts) != count:
                raise ValueError('Dynamics context must cover every ordered input axis')
            usable, axis_checks = [], []
            for axis, value, context in zip(p['input_axes'], values, contexts):
                _obj(context, 'Dynamics axis context', {'quality', 'semantics', 'calibration_status', 'calibration_ref'})
                if context['quality'] not in ('good', 'bad', 'unknown') or context['semantics'] not in ('declared', 'computed', 'measured'):
                    raise ValueError('Unknown measurement quality or semantics')
                if context['calibration_status'] not in ('documented', 'unverified', 'not_applicable'):
                    raise ValueError('Unknown calibration status')
                calibration = context['calibration_ref']
                if calibration is not None and calibration not in calibration_links:
                    cal = self._ref(calibration)
                    if cal['kind'] not in ('source', 'evidence_artifact'):
                        raise ValueError('Calibration requires a source or evidence artifact')
                    self.base._rights([calibration], purpose)
                    links = [calibration] + self.base._source_scope(cal, p['scope'], p, known)
                    parents[:] = self._bounded_links(parents + links)
                    calibration_links[calibration] = links
                if context['calibration_status'] == 'documented' and calibration is None:
                    raise ValueError('Documented calibration requires a retained reference')
                reasons = clock_reasons[:]
                if p['frame_id'] is None:
                    reasons.append('unknown_frame')
                point_used = p['profile'] != 'linear_observability' or p['parameters']['model_scope'] == 'declared_local_linearization'
                for reason, failed in (
                        ('unusable_quality', context['quality'] != 'good'),
                        ('unverified_calibration', context['calibration_status'] == 'unverified'),
                        ('measured_axis_without_calibration', context['semantics'] == 'measured' and context['calibration_status'] == 'not_applicable'),
                        ('unknown_value', value is None and point_used)):
                    if failed:
                        reasons.append(reason)
                        checks.append({'reason': reason, 'sample_id': identity, 'axis_id': axis['axis_id']})
                usable.append(value if not reasons else None)
                axis_checks.append({'axis_id': axis['axis_id'], 'usable': not reasons, 'reasons': reasons})
            parsed.append({'frame_index': index, 'sample_id': identity, 'source_timestamp': frame['source_timestamp'],
                           'capture_timestamp': frame['capture_timestamp'], 'source': source,
                           'values': usable, 'axis_checks': axis_checks})
        self.base._rights(parents, purpose)
        return parsed, checks

    @staticmethod
    def _relative_times(frames, origin):
        result = []
        for frame in frames:
            if frame['source'] is None:
                result.append(None)
            else:
                delta = frame['source'].astimezone(timezone.utc) - origin.astimezone(timezone.utc)
                microseconds = ((delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds)
                result.append(Fraction(microseconds, 1000000))
        return result

    def _compute(self, operation, data):
        p = deepcopy(data)
        if not isinstance(p, dict) or not {'plan_id', 'artifact_id', 'as_of'} <= set(p) or set(p) - {'plan_id', 'artifact_id', 'as_of', 'purpose'}:
            raise ValueError('Dynamics analysis requires plan_id, artifact_id and as_of')
        _bounded(p)
        p.setdefault('purpose', 'research')
        now = _timestamp(p['as_of'], 'as_of')
        plan = self._plan(p['plan_id'], p['purpose'])
        m = plan['payload']
        expected_operation, kind = PROFILES[m['profile']]
        if operation != expected_operation:
            raise ValueError('Dynamics operation differs from the frozen plan profile')
        artifact = self._ref(p['artifact_id'], 'evidence_artifact')
        self.base._rights([plan['id'], artifact['id']], p['purpose'])
        known = {}
        parents = [plan['id'], artifact['id']] + self.base._scope(m['scope'], known)
        for key in m['source_ids'] + plan['payload']['declared_parent_ids']:
            parents += self.base._source_scope(self._ref(key), m['scope'], m, known)
            parents = self._bounded_links(parents)
        parents += self.base._source_scope(artifact, m['scope'], m, known)
        parents = self._bounded_links(parents)
        self.base._rights(parents, p['purpose'])
        if artifact['payload'].get('size_bytes', 1048577) > 1024 * 1024:
            raise ValueError('Dynamics original input exceeds one MiB')
        raw = self.artifacts.read(artifact['id'])
        original = _json(raw)
        common = {'schema', 'plan_id', 'plan_hash', 'scope', 'method_revision', 'frame_id',
                  'reference_state', 'axis_ids', 'units', 'frames'}
        specific = {'joint_covariance', 'covariance_basis'} if m['profile'] == 'causal_fir' else {'noise_assumption'}
        _obj(original, 'Original measurement dynamics input', common | specific)
        if original['schema'] != INPUT_SCHEMA or original['plan_id'] != plan['id'] or original['plan_hash'] != plan['hash']:
            raise ValueError('Dynamics original input differs from its exact plan identity')
        for field in ('scope', 'method_revision', 'frame_id', 'reference_state'):
            if canonical(original[field]) != canonical(m[field]):
                raise ValueError('Dynamics original input differs from declared ' + field)
        if original['axis_ids'] != [a['axis_id'] for a in m['input_axes']] or original['units'] != [a['unit'] for a in m['input_axes']]:
            raise ValueError('Dynamics original axis order or units differ')
        frames, checks = self._frames(original, plan, now, parents, p['purpose'], known)
        values = [frame['values'] for frame in frames]
        if m['profile'] == 'causal_fir':
            basis = 'unknown' if original['joint_covariance'] is None else 'full_joint_temporal_source_declared'
            if original['covariance_basis'] != basis:
                raise ValueError('Temporal covariance must remain full joint or explicitly unknown')
            origin = next((frame['source'] for frame in frames if frame['source'] is not None), now)
            result = numeric.causal_fir(values, self._relative_times(frames, origin), m['parameters']['weights'],
                original['joint_covariance'], m['parameters']['sample_interval_s'], m['parameters']['time_tolerance_s'])
        else:
            if original['noise_assumption'] != m['parameters']['noise_assumption']:
                raise ValueError('Original dynamics input must retain the exact declared noise assumption')
            if m['profile'] == 'linear_gaussian_state':
                initial = _timestamp(m['parameters']['initial_timestamp'], 'Initial state timestamp')
                result = numeric.linear_gaussian_state(self._state_parameters(m['parameters']), values,
                                                       self._relative_times(frames, initial))
            else:
                result = numeric.sensor_observability(self._sensor_parameters(m['parameters']))
                result['linearization_point'] = deepcopy(original['frames'][0]['values'])
                result['model_scope'] = m['parameters']['model_scope']
                if checks:
                    result['numerical_status'] = result['status']
                    result['status'] = 'unresolved'
                if result['selected_sensor_indices'] is not None:
                    result['selected_sensor_ids'] = [m['output_axes'][i]['axis_id'] for i in result['selected_sensor_indices']]
                else:
                    result['selected_sensor_ids'] = None
        for row in result.get('frames', []):
            source = frames[row['frame_index']]
            row.update(sample_id=source['sample_id'], source_timestamp=source['source_timestamp'],
                       capture_timestamp=source['capture_timestamp'], axis_checks=source['axis_checks'])
            if 'support_indices' in row:
                row['support_sample_ids'] = [frames[i]['sample_id'] for i in row['support_indices']]
            if row['status'] == 'blocked_time_support':
                checks.append({'reason': 'unsupported_state_time_step', 'sample_id': source['sample_id'], 'axis_id': None})
        result.update(schema='polyforge.' + kind + '/0.1', profile=m['profile'],
            plan_id=plan['id'], plan_hash=plan['hash'], artifact_id=artifact['id'],
            original_sha256=hashlib.sha256(raw).hexdigest(), original_input=original,
            input_snapshot=p, input_digest=digest(p), scope=deepcopy(m['scope']),
            input_axes=deepcopy(m['input_axes']), output_axes=deepcopy(m['output_axes']),
            method_revision=m['method_revision'], frame_id=m['frame_id'], reference_state=m['reference_state'],
            as_of=p['as_of'], checks=checks, context_complete=not checks,
            interpretation='supplied_linear_or_temporal_model_computation_no_empirical_validation',
            numerical_identity={'revision': numeric.REVISION, 'numpy_version': np.__version__,
                'code_sha256': hashlib.sha256(Path(numeric.__file__).read_bytes()).hexdigest(),
                'host_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
        payload, parents = self._payload(result, parents, p['purpose'])
        return kind, payload, parents

    def _replay(self, analysis_id, purpose):
        record = self._ref(analysis_id)
        if record['kind'] not in RESULT_KINDS:
            raise ValueError('Dynamics verification requires an analysis result')
        self.base._rights([record['id']], purpose)
        try:
            operation = PROFILES[record['payload']['profile']][0]
            kind, payload, parents = self._compute(operation, record['payload']['input_snapshot'])
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Dynamics result has incomplete original bindings') from exc
        if (kind != record['kind'] or payload['purpose'] != purpose or record['parents'] != parents
                or canonical(payload) != canonical(record['payload'])):
            raise ValueError('Dynamics result differs from original-input recomputation')
        return record

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported measurement dynamics operation')
        _bounded(data)
        if operation == 'verify_measurement_dynamics':
            if not isinstance(data, dict) or 'analysis_id' not in data or set(data) - {'analysis_id', 'purpose'}:
                raise ValueError('Dynamics verification requires analysis_id and optional purpose')
            purpose = data.get('purpose', 'research')
            record = self._replay(data['analysis_id'], purpose)
            payload, parents = self._payload({'schema': 'polyforge.measurement_dynamics_verification/0.1',
                'analysis_id': record['id'], 'analysis_hash': record['hash'],
                'verified_result_digest': digest(record['payload']), 'status': 'verified_computation',
                'verification_scope': 'recomputed_original_declared_linear_temporal_inputs_not_physical_validity'},
                [record['id']], purpose)
            result = self.ledger.append('measurement_dynamics_verification', payload, parents)
        else:
            kind, payload, parents = self._compute(operation, data)
            result = self.ledger.append(kind, payload, parents)
        return {'record': result, 'result': result['payload']}

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
                ['measurement_dynamics_plan', *sorted(RESULT_KINDS), 'measurement_dynamics_verification']},
                'qualification': 'NOT_QUALIFIED', **FLAGS}
