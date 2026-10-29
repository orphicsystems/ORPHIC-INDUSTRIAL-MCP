"""Source-bound transient thin-cavity studies and verified continuation.

The supplied Newtonian/isothermal model is a numerical research profile. Its
checkpoints are data, never executable code or physical manufacturing authority.
"""
from copy import deepcopy
import hashlib
import json
import math
import re

from .json_input import finite_float
from .ledger import canonical, digest
from .materials import derived_nature, require_use
from .nvidia_worker import NvidiaWorker
from .measurement_evidence import (FLAGS, SCOPE_KINDS, _obj, _text, _ids)


KINDS = frozenset({'continuum_study_plan'})
OPERATIONS = frozenset({'run_continuum_study', 'resume_continuum_study', 'verify_continuum_study'})
REVISION = 'polyforge.continuum_research/0.1'
MAX_BYTES = 8 * 1024 * 1024
PROFILE = 'isothermal_hele_shaw'
IDENTITY = ('worker_revision', 'worker_code_sha256', 'versions', 'solver_revision', 'solver_code_sha256', 'numpy_version')
RESPONSE_KEYS = {'schema', 'status', 'configuration', 'configuration_digest', 'solver_revision',
    'solver_code_sha256', 'numpy_version', 'backend', 'device', 'units', 'steps_executed',
    'cumulative_steps', 'time_s', 'mesh', 'fields', 'diagnostics', 'checkpoint', 'limitations',
    'industrial_moulding_solver', 'physical_qualification_established', 'machine_write_enabled',
    'physical_execution_authorized', 'production_authorized', 'procurement_authorized',
    'checkpoint_prefix_recomputed', 'worker_revision', 'worker_code_sha256', 'versions'}
STATES = {'checkpointed', 'filled', 'time_limit', 'step_limit', 'stalled'}
UNITS = {'position': 'm', 'time': 's', 'pressure': 'Pa', 'volume': 'm^3',
         'mass': 'kg', 'viscosity': 'Pa*s', 'fill_fraction': 'fraction'}
_SHA = re.compile(r'[a-f0-9]{64}\Z')


def _number(value, name, low, high, nullable=False):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and low <= value <= high
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(name + ' is outside its finite continuum bounds')
    return float(value)


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(name + ' requires a bounded integer')
    return value


def _bounded(value):
    try:
        raw = canonical(value).encode()
    except (TypeError, ValueError, RecursionError, OverflowError, UnicodeError) as exc:
        raise ValueError('Continuum data must be bounded finite JSON') from exc
    if len(raw) > MAX_BYTES:
        raise ValueError('Continuum data exceeds8MiB')
    return raw


def _json(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError('Continuum artifact exceeds8MiB')
    def pairs(rows):
        result = {}
        for key, value in rows:
            if key in result:
                raise ValueError('Duplicate continuum JSON key')
            result[key] = value
        return result
    try:
        value = json.loads(raw.decode(), object_pairs_hook=pairs, parse_float=finite_float,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite continuum JSON')))
        _bounded(value)
        return value
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise ValueError('Strict bounded continuum JSON is required') from exc


def parameters(raw):
    _obj(raw, 'Continuum parameters', {'profile', 'geometry', 'material', 'boundary', 'integration', 'device'})
    if raw['profile'] != PROFILE or raw['device'] != 'cpu':
        raise ValueError('Only the explicit CPU isothermal_hele_shaw profile is supported')
    g = _obj(raw['geometry'], 'Geometry', {'length_m', 'width_m', 'gap_m', 'nx', 'ny'})
    geom = {k: _number(g[k], k, 1e-6 if k == 'gap_m' else 1e-4,
                       .01 if k == 'gap_m' else 1.) for k in ('length_m', 'width_m', 'gap_m')}
    geom.update(nx=_integer(g['nx'], 'nx', 4, 64), ny=_integer(g['ny'], 'ny', 1, 32))
    if geom['nx'] * geom['ny'] > 256 or geom['gap_m'] > .1 * min(geom['length_m'], geom['width_m']):
        raise ValueError('Continuum mesh/thin-cavity aspect-ratio budget exceeded')
    m = _obj(raw['material'], 'Material', {'viscosity_Pa_s', 'density_kg_m3', 'temperature_K'})
    material = {'viscosity_Pa_s': _number(m['viscosity_Pa_s'], 'Viscosity', 1e-4, 1e8, True),
                'density_kg_m3': _number(m['density_kg_m3'], 'Density', 1., 1e5, True),
                'temperature_K': _number(m['temperature_K'], 'Temperature', 1., 2000., True)}
    b = _obj(raw['boundary'], 'Boundary', {'inlet_pressure_Pa', 'front_pressure_Pa', 'gate_rows'})
    boundary = {k: _number(b[k], k, 0., 1e9, True) for k in ('inlet_pressure_Pa', 'front_pressure_Pa')}
    if None not in boundary.values() and boundary['inlet_pressure_Pa'] - boundary['front_pressure_Pa'] < 1e-3:
        raise ValueError('Inlet pressure must exceed front pressure by at least0.001Pa')
    if not isinstance(b['gate_rows'], list) or not 1 <= len(b['gate_rows']) <= geom['ny']:
        raise ValueError('Declare1..ny inlet gate rows')
    for row in b['gate_rows']:
        _integer(row, 'Gate row', 0, geom['ny'] - 1)
    if len(set(b['gate_rows'])) != len(b['gate_rows']):
        raise ValueError('Gate rows must be distinct')
    boundary['gate_rows'] = sorted(b['gate_rows'])
    i = _obj(raw['integration'], 'Integration', {'max_steps', 'max_time_s', 'max_fraction_step'})
    integration = {'max_steps': _integer(i['max_steps'], 'Maximum steps', 1, 4096),
                   'max_time_s': _number(i['max_time_s'], 'Maximum time', 1e-12, 1e9),
                   'max_fraction_step': _number(i['max_fraction_step'], 'Maximum fraction step', .01, .5)}
    return {'profile': PROFILE, 'geometry': geom, 'material': material, 'boundary': boundary,
            'integration': integration, 'device': 'cpu'}


def _gaps(config):
    return [key for key in ('viscosity_Pa_s',) if config['material'][key] is None] + [
        key for key in ('inlet_pressure_Pa', 'front_pressure_Pa') if config['boundary'][key] is None]


class ContinuumResearch:
    def __init__(self, service, worker=None):
        self.service, self.ledger, self.artifacts = service, service.ledger, service.artifacts
        self.measurements = service.measurement_evidence
        self.worker = worker or NvidiaWorker()

    def _ref(self, key, kind=None):
        return self.measurements._ref(key, kind)

    def _rights(self, parents, purpose):
        if purpose != 'research':
            raise ValueError('Continuum studies support research purpose only')
        require_use(self.ledger, list(dict.fromkeys(parents)), purpose)

    def _seal(self, payload, parents, purpose):
        parents = list(dict.fromkeys(parents))
        self._rights(parents, purpose)
        return dict(payload, revision=REVISION, purpose=purpose, permitted_uses=[purpose],
            nature=derived_nature(self.ledger, parents, default='simulation'), qualification='NOT_QUALIFIED',
            computational_only=True, bound_record_hashes={key: self._ref(key)['hash'] for key in parents},
            **FLAGS), parents

    def _plan_payload(self, data, declared):
        p = deepcopy(data)
        fields = {'name', 'definition_id', 'scope', 'method_revision', 'reference_state', 'frame_id', 'parameters', 'source_ids'}
        if not isinstance(p, dict) or not fields <= set(p) or set(p) - fields - {'purpose'}:
            raise ValueError('Continuum plan requires its exact declared fields')
        p.setdefault('purpose', 'research')
        _bounded(p)
        for key in ('name', 'method_revision', 'reference_state'):
            _text(p[key], key)
        _text(p['frame_id'], 'Frame ID', nullable=True)
        config = parameters(p['parameters'])
        definition = self._ref(p['definition_id'], 'material_definition')
        known = {}
        links = [definition['id']] + self.measurements._scope(p['scope'], known)
        effective = dict(p['scope'])
        for field in SCOPE_KINDS:
            value = definition['payload'].get(field)
            if value is not None:
                self.measurements._bind_scope(known, field, value)
                effective[field] = value
        links += self.measurements._scope(effective, known)
        for key in _ids(p['source_ids'], 'Continuum sources', True):
            source = self._ref(key)
            if source['kind'] not in {'source', 'claim', 'evidence_artifact'}:
                raise ValueError('Continuum assumptions require retained source evidence')
            links += self.measurements._source_scope(source, p['scope'], p, known)
        for key in declared:
            links += self.measurements._source_scope(self._ref(key), p['scope'], p, known)
        payload = dict(p, schema='polyforge.continuum_study_plan/0.1', parameters=config,
                       input_snapshot=p, declared_parent_ids=declared[:],
                       numerical_scope='supplied_isothermal_newtonian_thin_cavity',
                       industrial_moulding_solver=False)
        return self._seal(payload, links, p['purpose'])

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported continuum record kind')
        declared = _ids([] if parents is None else parents, 'Continuum parents')
        payload, links = self._plan_payload(data, declared)
        return self.ledger.append(kind, payload, links)

    def _plan(self, key, purpose):
        record = self._ref(key, 'continuum_study_plan')
        self._rights([key], purpose)
        p = record['payload']
        try:
            expected, parents = self._plan_payload(p['input_snapshot'], p['declared_parent_ids'])
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Frozen continuum plan is incomplete') from exc
        if purpose != p.get('purpose') or record['parents'] != parents or canonical(p) != canonical(expected):
            raise ValueError('Frozen continuum plan differs from its original inputs')
        return record

    def _blob(self, value, name, parents, purpose):
        return self.artifacts.put(_bounded(value), name, 'application/json', list(dict.fromkeys(parents)),
            {'nature': derived_nature(self.ledger, parents, default='simulation'),
             'capture_channel': 'transformation', 'permitted_uses': [purpose]})

    def _artifact(self, key, expected_sha, purpose):
        record = self._ref(key, 'evidence_artifact')
        self._rights([key], purpose)
        if record['payload'].get('size_bytes', MAX_BYTES + 1) > MAX_BYTES or record['payload'].get('sha256') != expected_sha:
            raise ValueError('Continuum artifact identity/size differs')
        return _json(self.artifacts.read(key))

    def _artifact_scope(self, plan, records, purpose):
        """Preflight the entire original-artifact set before reading any bytes.

        One accumulator includes optional identities discovered in the frozen
        definition/plan and in every artifact ancestor. It is validation-only:
        declared null scope fields must remain null in the retained result.
        """
        p = plan['payload']
        known = {}
        links = self.measurements._scope(p['scope'], known)
        definition = self._ref(p['definition_id'], 'material_definition')
        effective = dict(p['scope'])
        for field in SCOPE_KINDS:
            value = definition['payload'].get(field)
            if value is not None:
                self.measurements._bind_scope(known, field, value)
                effective[field] = value
        links += self.measurements._scope(effective, known)
        for record in [plan] + records:
            links += self.measurements._source_scope(record, p['scope'], p, known)
        self._rights(links, purpose)

    @staticmethod
    def _identity(response):
        return {key: deepcopy(response[key]) for key in IDENTITY}

    @staticmethod
    def _validate_response(response, config, budget, resumed):
        _bounded(response)
        if not isinstance(response, dict) or set(response) - {'worker_stderr'} != RESPONSE_KEYS:
            raise ValueError('Continuum worker response has unknown or missing fields')
        if response['schema'] != 'polyforge.continuum_field/0.1' or response['status'] not in STATES:
            raise ValueError('Continuum worker returned an invalid result state')
        if canonical(response['configuration']) != canonical(config) or response['configuration_digest'] != digest(config):
            raise ValueError('Continuum worker configuration differs from the frozen plan')
        if response['device'] != 'cpu' or response['backend'] != 'numpy_finite_volume_hele_shaw' or response['units'] != UNITS:
            raise ValueError('Continuum backend/device/units differ')
        for key in ('worker_code_sha256', 'solver_code_sha256'):
            if not isinstance(response[key], str) or not _SHA.fullmatch(response[key]):
                raise ValueError('Continuum worker needs exact code identities')
        for key in ('worker_revision', 'solver_revision', 'numpy_version'):
            _text(response[key], key)
        if not isinstance(response['versions'], dict) or not response['versions']:
            raise ValueError('Continuum worker versions are missing')
        _integer(response['steps_executed'], 'Executed steps', 0, budget)
        _integer(response['cumulative_steps'], 'Cumulative steps', 0, config['integration']['max_steps'])
        _number(response['time_s'], 'Elapsed model time', 0., config['integration']['max_time_s'])
        if response['checkpoint_prefix_recomputed'] is not resumed:
            raise ValueError('Continuum checkpoint replay declaration differs')
        if response['industrial_moulding_solver'] is not False or any(response[key] is not False for key in
                ('physical_qualification_established', 'machine_write_enabled', 'physical_execution_authorized', 'production_authorized', 'procurement_authorized')):
            raise ValueError('Continuum computation cannot grant physical authority')
        g = config['geometry']
        _obj(response['fields'], 'Continuum fields', {'fill_fraction', 'pressure_Pa', 'front_pressure_on_partial_cells'})
        if response['fields']['front_pressure_on_partial_cells'] is not True:
            raise ValueError('Continuum front-pressure assumption is missing')
        for key in ('fill_fraction', 'pressure_Pa'):
            rows = response['fields'][key]
            if not isinstance(rows, list) or len(rows) != g['ny']:
                raise ValueError('Continuum field row shape differs')
            for row in rows:
                if not isinstance(row, list) or len(row) != g['nx']:
                    raise ValueError('Continuum field column shape differs')
                for value in row:
                    _number(value, key, 0., 1. if key == 'fill_fraction' else 1e9)
        checkpoint = response['checkpoint']
        if not isinstance(checkpoint, dict) or checkpoint.get('step') != response['cumulative_steps'] or checkpoint.get('fill_fraction') != response['fields']['fill_fraction']:
            raise ValueError('Continuum checkpoint differs from its field state')
        if checkpoint.get('configuration_digest') != digest(config):
            raise ValueError('Continuum checkpoint configuration differs')
        return response

    def _invoke(self, request, parents, purpose, request_record=None):
        try:
            response = self.worker.call('run_continuum_reference', request, timeout=180)
            return self._validate_response(response, request['configuration'], request['step_budget'], request['checkpoint'] is not None)
        except (ValueError, OSError) as exc:
            evidence = self._blob({'operation': 'run_continuum_reference', 'input_digest': digest(request),
                'error': str(exc), 'diagnostics': getattr(exc, 'diagnostics', '')},
                'continuum-failure.json', parents, purpose)
            payload, links = self._seal({'schema': 'polyforge.continuum_execution_failure/0.1',
                'status': 'failed', 'request_artifact_id': None if request_record is None else request_record['id'],
                'diagnostic_artifact_id': evidence['id'], 'error': str(exc)}, parents + [evidence['id']], purpose)
            record = self.ledger.append('continuum_execution_failure', payload, links)
            error = ValueError(str(exc)); error.result_record_id = record['id']
            raise error from exc

    def _checkpoint_document(self, plan, response, request_record, response_record):
        return {'schema': 'polyforge.continuum_checkpoint/0.1', 'plan_id': plan['id'], 'plan_hash': plan['hash'],
            'worker_identity': self._identity(response), 'request_artifact_id': request_record['id'],
            'request_sha256': request_record['payload']['sha256'], 'response_artifact_id': response_record['id'],
            'response_sha256': response_record['payload']['sha256'], 'numeric_checkpoint': response['checkpoint']}

    def _result_payload(self, plan, snapshot, response, records, context):
        missing = _gaps(plan['payload']['parameters'])
        result = {'schema': 'polyforge.continuum_study_result/0.1', 'input_snapshot': snapshot,
            'input_digest': digest(snapshot), 'plan_id': plan['id'], 'plan_hash': plan['hash'],
            'definition_id': plan['payload']['definition_id'], 'scope': deepcopy(plan['payload']['scope']),
            'status': 'blocked' if response is None else response['status'], 'missing_inputs': missing,
            'numerical_scope': 'supplied_isothermal_newtonian_thin_cavity', 'industrial_moulding_solver': False,
            'resume_of': snapshot['resume_of'], 'worker_identity': None if response is None else self._identity(response),
            'numerical_result': None if response is None else {k: deepcopy(v) for k, v in response.items() if k != 'worker_stderr'},
            'material_model_validated': False, 'physical_observations_created': 0}
        for label, record in zip(('request', 'response', 'checkpoint'), records):
            result[label + '_artifact_id'] = None if record is None else record['id']
            result[label + '_sha256'] = None if record is None else record['payload']['sha256']
        return self._seal(result, context + [r['id'] for r in records if r is not None], snapshot['purpose'])

    def _execute(self, snapshot, previous=None):
        plan = self._plan(snapshot['plan_id'], snapshot['purpose'])
        context = [plan['id']] + ([] if previous is None else [previous['record']['id']])
        if _gaps(plan['payload']['parameters']):
            payload, parents = self._result_payload(plan, snapshot, None, [None] * 3, context)
        else:
            request = {'configuration': plan['payload']['parameters'], 'step_budget': snapshot['step_budget'],
                       'checkpoint': None if previous is None else previous['response']['checkpoint']}
            request_record = self._blob(request, 'continuum-request.json', context, snapshot['purpose'])
            response = self._invoke(request, context + [request_record['id']], snapshot['purpose'], request_record)
            response_record = self._blob(response, 'continuum-response.json', context + [request_record['id']], snapshot['purpose'])
            checkpoint_record = self._blob(self._checkpoint_document(plan, response, request_record, response_record),
                'continuum-checkpoint.json', [response_record['id'], plan['id']], snapshot['purpose'])
            payload, parents = self._result_payload(plan, snapshot, response,
                [request_record, response_record, checkpoint_record], context)
        record = self.ledger.append('continuum_study_result', payload, parents)
        return {'record': record, 'result': record['payload']}

    def _replay(self, key, purpose, cache=None):
        _text(key, 'Continuum result ID')
        cache = {} if cache is None else cache
        if key in cache:
            if cache[key] is None:
                raise ValueError('Continuum continuation lineage contains a cycle')
            return cache[key]
        if len(cache) >= 32:
            raise ValueError('Continuum continuation exceeds32 results')
        cache[key] = None
        record = self._ref(key, 'continuum_study_result')
        self._rights([key], purpose)
        p = record['payload']
        bindings = p.get('bound_record_hashes')
        if not isinstance(bindings, dict) or set(bindings) != set(record['parents']):
            raise ValueError('Continuum bound reference hashes are incomplete')
        for parent, expected in bindings.items():
            if self._ref(parent)['hash'] != expected:
                raise ValueError('Continuum bound reference hash differs')
        snapshot = p.get('input_snapshot')
        _obj(snapshot, 'Retained continuum request', {'plan_id', 'step_budget', 'resume_of', 'purpose'})
        if snapshot['purpose'] != purpose:
            raise ValueError('Continuum replay purpose differs')
        _integer(snapshot['step_budget'], 'Step budget', 1, 512)
        plan = self._plan(snapshot['plan_id'], purpose)
        records = None
        if not _gaps(plan['payload']['parameters']):
            records = [self._ref(p.get(label + '_artifact_id'), 'evidence_artifact')
                       for label in ('request', 'response', 'checkpoint')]
            # Validate every member and its ancestry together before the first
            # request/response/checkpoint read or earlier-prefix recomputation.
            self._artifact_scope(plan, [record] + records, purpose)
        previous = None if snapshot['resume_of'] is None else self._replay(snapshot['resume_of'], purpose, cache)
        context = [plan['id']] + ([] if previous is None else [previous['record']['id']])
        if previous is not None and (previous['plan']['id'] != plan['id'] or previous['record']['payload']['status'] != 'checkpointed'):
            raise ValueError('Continuum continuation does not bind an unfinished exact plan')
        if _gaps(plan['payload']['parameters']):
            response, records = None, [None] * 3
        else:
            original_request, original_response, checkpoint = [self._artifact(r['id'], p.get(label + '_sha256'), purpose)
                for label, r in zip(('request', 'response', 'checkpoint'), records)]
            request = {'configuration': plan['payload']['parameters'], 'step_budget': snapshot['step_budget'],
                       'checkpoint': None if previous is None else previous['response']['checkpoint']}
            if canonical(request) != canonical(original_request):
                raise ValueError('Continuum retained request differs from original inputs')
            response = self._invoke(request, context + [r['id'] for r in records], purpose, records[0])
            if canonical({k: v for k, v in response.items() if k != 'worker_stderr'}) != canonical({k: v for k, v in original_response.items() if k != 'worker_stderr'}):
                raise ValueError('Continuum original calculation/worker identity does not reproduce')
            expected_checkpoint = self._checkpoint_document(plan, response, records[0], records[1])
            if canonical(checkpoint) != canonical(expected_checkpoint):
                raise ValueError('Continuum checkpoint document differs from the verified response')
        expected, parents = self._result_payload(plan, snapshot, response, records, context)
        if record['parents'] != parents or canonical(p) != canonical(expected):
            raise ValueError('Continuum result differs from its original computation and context')
        cache[key] = {'record': record, 'plan': plan, 'response': response}
        return cache[key]

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported continuum operation')
        _bounded(data)
        if not isinstance(data, dict):
            raise ValueError('Continuum operation requires an object')
        if operation == 'verify_continuum_study':
            if set(data) - {'result_id', 'purpose'} or 'result_id' not in data:
                raise ValueError('Continuum verification requires result_id')
            purpose = data.get('purpose', 'research')
            checked = self._replay(data['result_id'], purpose)
            payload, parents = self._seal({'schema': 'polyforge.continuum_study_verification/0.1',
                'result_id': checked['record']['id'], 'result_hash': checked['record']['hash'],
                'status': 'verified_blocked_declaration' if checked['response'] is None else 'verified_computation',
                'verified_result_digest': digest(checked['record']['payload']),
                'worker_executed': checked['response'] is not None,
                'verification_scope': 'original_numeric_inputs_and_checkpoint_prefix_not_physical_applicability'},
                [checked['record']['id']], purpose)
            record = self.ledger.append('continuum_study_verification', payload, parents)
            return {'record': record, 'result': record['payload']}
        reference = 'plan_id' if operation == 'run_continuum_study' else 'result_id'
        if set(data) - {reference, 'step_budget', 'purpose'} or not {reference, 'step_budget'} <= set(data):
            raise ValueError('Continuum execution needs exact reference and step_budget')
        purpose = data.get('purpose', 'research')
        budget = _integer(data['step_budget'], 'Step budget', 1, 512)
        previous = None
        if operation == 'resume_continuum_study':
            previous = self._replay(data['result_id'], purpose)
            if previous['record']['payload']['status'] != 'checkpointed':
                raise ValueError('Only a checkpointed exact continuum study can continue')
            plan_id = previous['plan']['id']
        else:
            plan_id = data['plan_id']
        return self._execute({'plan_id': plan_id, 'step_budget': budget,
                              'resume_of': None if previous is None else previous['record']['id'], 'purpose': purpose}, previous)

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
            ('continuum_study_plan', 'continuum_study_result', 'continuum_study_verification', 'continuum_execution_failure')},
            'profile': PROFILE, 'industrial_moulding_solver': False,
            'limits': {'max_cells': 256, 'max_steps_per_chunk': 512, 'max_cumulative_steps': 4096}, **FLAGS}


def seed_continuum_control(service):
    """Prepare a separate synthetic thin-cavity control; do not run a worker."""
    source = service.record('source', {'title': 'Synthetic Newtonian thin-cavity software control',
        'content': 'Invented geometry, viscosity, pressure and density for a numerical conservation/continuation control.',
        'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research']})
    material = service.record('material', {'name': 'Fictional continuum control matrix', 'family': 'PP', 'nature': 'synthetic'})
    definition = service.record('material_definition', {'name': 'Synthetic continuum definition',
        'material_id': material['id'], 'source_ids': [source['id']], 'input_quantities': {}})
    domain = ContinuumResearch(service)
    plan = domain.record('continuum_study_plan', {'name': 'Isothermal thin-cavity continuation control',
        'definition_id': definition['id'], 'scope': {key: material['id'] if key == 'material_id' else None for key in SCOPE_KINDS},
        'method_revision': 'synthetic-newtonian-fv/1', 'reference_state': 'supplied_constant_viscosity', 'frame_id': 'cavity/1',
        'parameters': {'profile': PROFILE, 'geometry': {'length_m': .1, 'width_m': .02, 'gap_m': .001, 'nx': 12, 'ny': 3},
            'material': {'viscosity_Pa_s': 100., 'density_kg_m3': 1000., 'temperature_K': 473.},
            'boundary': {'inlet_pressure_Pa': 1e6, 'front_pressure_Pa': 0., 'gate_rows': [0, 1, 2]},
            'integration': {'max_steps': 4096, 'max_time_s': 100., 'max_fraction_step': .25}, 'device': 'cpu'},
        'source_ids': [source['id']]})
    return {'source_id': source['id'], 'material_id': material['id'], 'definition_id': definition['id'], 'plan_id': plan['id'],
        'run_input': {'plan_id': plan['id'], 'step_budget': 20}, 'continuation_step_budget': 128}
