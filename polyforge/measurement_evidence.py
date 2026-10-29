"""Source-bound joint measurement uncertainty and advisory conformance.

Standard numerical methods are implemented in-house in measurement_math. This
module owns original-byte/context binding and retained review, not instruments,
calibration accreditation, physical qualification or machine control.
"""
from copy import deepcopy
from datetime import datetime
from fractions import Fraction
import hashlib
import json
import math
import re

from .ledger import canonical, digest
from .json_input import finite_float
from .materials import derived_nature, require_use
from .measurement_math import (affine_calibration, linear_combination,
                               residual_comparison, validate_covariance)

KINDS = frozenset({'measurement_model', 'measurement_limits'})
OPERATIONS = frozenset({'analyze_measurement_evidence',
                        'assess_measurement_conformance', 'verify_measurement_analysis'})
REVISION = 'polyforge.measurement_evidence/0.1'
INPUT_SCHEMA = 'polyforge.measurement_input/0.1'
MAX_BYTES = 1024 * 1024
SCOPE_KINDS = {'material_id': 'material', 'grade_id': 'grade',
               'formulation_id': 'formulation_revision', 'lot_id': 'lot',
               'machine_id': 'machine', 'work_order_id': 'work_order',
               'specimen_id': 'specimen'}
MODEL_FIELDS = {'name', 'profile', 'input_axes', 'output_axes', 'parameters',
                'scope', 'method_revision', 'frame_id', 'reference_state', 'source_ids'}
INPUT_FIELDS = {'schema', 'model_id', 'model_hash', 'scope', 'axis_ids', 'units',
                'values', 'covariance', 'covariance_basis', 'method_revision',
                'frame_id', 'reference_state', 'source_timestamp',
                'capture_timestamp', 'axis_context'}
FLAGS = {'physical_qualification_established': False, 'source_authenticity_established': False,
         'machine_write_enabled': False, 'motion_authorized': False,
         'physical_execution_authorized': False, 'production_authorized': False,
         'procurement_authorized': False, 'external_message_sent': False,
         'controller_runtime_bound': False, 'primary_controller_replacement_authorized': False}
_STAMP = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)\Z')


def _obj(value, name, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(name + ' requires exactly its declared fields')
    return value


def _text(value, name, limit=300, nullable=False):
    if nullable and value is None:
        return None
    if (not isinstance(value, str) or not value.strip() or len(value) > limit or
            any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError(name + ' requires bounded nonblank text')
    return value


def _number(value, name, nullable=False):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e150
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(name + ' requires finite nonboolean numeric data within 1e150')
    return value


def _ids(value, name, required=False):
    if not isinstance(value, list) or not (int(required) <= len(value) <= 64):
        raise ValueError(name + ' requires a bounded ID list')
    for item in value:
        _text(item, name)
    if len(set(value)) != len(value):
        raise ValueError(name + ' requires distinct IDs')
    return value[:]


def _timestamp(value, name, nullable=False):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not _STAMP.fullmatch(value):
        raise ValueError(name + ' requires an aware ISO timestamp with seconds')
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if stamp.utcoffset() is None:
            raise ValueError()
        return stamp
    except (ValueError, OverflowError) as exc:
        raise ValueError(name + ' requires a valid aware ISO timestamp') from exc


def _axes(value, name):
    if not isinstance(value, list) or not 1 <= len(value) <= 16:
        raise ValueError(name + ' requires 1–16 ordered axes')
    identifiers = []
    for axis in value:
        _obj(axis, name + ' axis', {'axis_id', 'quantity', 'unit'})
        for key in axis:
            _text(axis[key], name + ' ' + key, 100)
        identifiers.append(axis['axis_id'])
    if len(set(identifiers)) != len(identifiers):
        raise ValueError(name + ' IDs must be unique')
    return value


def _bounded(value):
    try:
        if len(canonical(value).encode()) > MAX_BYTES:
            raise ValueError('Measurement declaration exceeds 1 MiB')
    except (TypeError, RecursionError, OverflowError, UnicodeError) as exc:
        raise ValueError('Measurement declaration must be bounded finite JSON') from exc


def _json(content):
    def pairs(rows):
        result = {}
        for key, value in rows:
            if key in result:
                raise ValueError('Duplicate measurement JSON key')
            result[key] = value
        return result

    def invalid(_):
        raise ValueError('Nonfinite measurement JSON number')

    if not isinstance(content, bytes) or len(content) > MAX_BYTES:
        raise ValueError('Measurement JSON exceeds 1 MiB')
    try:
        value = json.loads(content.decode('utf-8'), object_pairs_hook=pairs,
                           parse_constant=invalid, parse_float=finite_float)
        _bounded(value)
        return value
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise ValueError('Measurement input must be bounded strict UTF-8 JSON') from exc


class MeasurementEvidence:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    def _ref(self, key, kind=None):
        record = self.ledger.get(_text(key, 'Record ID'))
        if digest({field: value for field, value in record.items()
                   if field not in {'sequence', 'hash'}}) != record['hash']:
            raise ValueError('Retained measurement record hash does not match its content')
        if kind is not None and record['kind'] != kind:
            raise ValueError('Measurement reference must be ' + kind)
        return record

    def _rights(self, parents, purpose):
        if purpose != 'research':
            raise ValueError('Measurement evidence currently supports research purpose only')
        require_use(self.ledger, list(dict.fromkeys(parents)), purpose)

    def _sources(self, keys):
        result = _ids(keys, 'source_ids', True)
        for key in result:
            if self._ref(key)['kind'] not in {'source', 'claim', 'evidence_artifact'}:
                raise ValueError('Measurement sources require retained source evidence')
        return result

    @staticmethod
    def _bind_scope(known, field, key):
        _text(key, 'Scope relationship')
        if field in known and known[field] != key:
            raise ValueError('Measurement scope has a conflicting ' + field)
        known[field] = key

    def _scope(self, scope, known=None):
        _obj(scope, 'Measurement scope', SCOPE_KINDS)
        if scope['material_id'] is None:
            raise ValueError('Measurement scope requires material_id')
        # This accumulator detects contradictions across evidence sources. It
        # must never fill unknown fields in the retained declaration itself.
        known = {} if known is None else known
        for field in SCOPE_KINDS:
            if scope[field] is not None:
                self._bind_scope(known, field, scope[field])
        # JSON object key order is not semantic; replay must retain the same
        # parent order after the ledger's canonical serialization.
        pending = [(key, scope[key]) for key in SCOPE_KINDS if scope[key] is not None]
        seen = {}
        while pending:
            field, key = pending.pop(0)
            record = self._ref(key, SCOPE_KINDS[field])
            if key in seen:
                continue
            seen[key] = record
            payload = record['payload']
            # Known relationships remain checked even when their optional scope
            # field was omitted. This catches a lot from another material.
            for other, expected_kind in SCOPE_KINDS.items():
                linked = payload.get(other)
                if linked is None:
                    continue
                self._bind_scope(known, other, linked)
                related = self._ref(linked, expected_kind)
                if related['id'] not in seen:
                    pending.append((other, linked))
            if len(seen) > 64:
                raise ValueError('Measurement scope relationship budget exceeded')
        return list(seen)

    def _source_scope(self, record, scope, declarations=None, known=None):
        # A neutral artifact wrapper cannot erase a conflicting source ancestor.
        # Inspect source declarations, not arbitrary domain payloads: formulation
        # ingredient materials remain their own domain's responsibility.
        known = {} if known is None else known
        pending, seen, links = [record['id']], set(), []
        while pending:
            key = pending.pop(0)
            if key in seen:
                continue
            if len(seen) >= 256:
                raise ValueError('Measurement source ancestry exceeds 256 records')
            seen.add(key)
            source = self._ref(key)
            links.append(key)
            pending.extend(source['parents'])
            if source['kind'] not in {'source', 'claim', 'evidence_artifact'}:
                continue
            payload = source['payload']
            effective = dict(scope)
            for container in (payload, payload.get('scope', {})):
                if not isinstance(container, dict):
                    raise ValueError('Retained source scope must be an object')
                for field in SCOPE_KINDS:
                    declared = container.get(field)
                    if declared is None:
                        continue
                    if effective[field] is not None and effective[field] != declared:
                        raise ValueError('Retained evidence contradicts exact measurement ' + field)
                    effective[field] = declared
            links.extend(self._scope(effective, known))
            for field in ('method_revision', 'frame_id', 'reference_state'):
                if declarations is not None and payload.get(field) is not None and payload[field] != declarations[field]:
                    raise ValueError('Retained evidence contradicts measurement ' + field)
        return list(dict.fromkeys(links))

    def _model_scope(self, model, known):
        """Rebuild validation-only scope constraints from a frozen model."""
        payload = model['payload']
        self._scope(payload['scope'], known)
        for key in payload['source_ids']:
            self._source_scope(self._ref(key), payload['scope'], payload, known)

    def _payload(self, payload, parents, purpose):
        parents = list(dict.fromkeys(parents))
        self._rights(parents, purpose)
        return dict(payload, revision=REVISION, purpose=purpose, permitted_uses=[purpose],
                    nature=derived_nature(self.ledger, parents, default='reported'),
                    qualification='NOT_QUALIFIED', computational_only=True,
                    bound_record_hashes={key: self._ref(key)['hash'] for key in parents}, **FLAGS), parents

    def _model_payload(self, data, declared_parents):
        p = deepcopy(data)
        if not isinstance(p, dict) or not MODEL_FIELDS <= set(p) or set(p) - MODEL_FIELDS - {'purpose'}:
            raise ValueError('Measurement model requires exactly its declared fields')
        _bounded(p)
        p.setdefault('purpose', 'research')
        _text(p['name'], 'Measurement model name')
        _text(p['method_revision'], 'Measurement method revision')
        _text(p['frame_id'], 'Measurement frame', nullable=True)
        _text(p['reference_state'], 'Measurement reference state')
        inputs, outputs = _axes(p['input_axes'], 'Input axes'), _axes(p['output_axes'], 'Output axes')
        profile = p['profile']
        if profile == 'linear_combination':
            _obj(p['parameters'], 'Linear parameters', {'matrix', 'offset'})
            result = linear_combination([0] * len(inputs), p['parameters']['matrix'],
                                        p['parameters']['offset'], None)
            if len(result['values']) != len(outputs):
                raise ValueError('Linear matrix output count differs from output axes')
        elif profile == 'affine_calibration':
            _obj(p['parameters'], 'Calibration parameters', set())
            if [a['axis_id'] for a in inputs] != ['raw', 'gain', 'offset'] or len(outputs) != 1:
                raise ValueError('Calibration requires ordered raw, gain, offset axes and one output')
            raw, gain, offset = inputs
            output = outputs[0]
            if offset['unit'] != output['unit'] or offset['quantity'] != output['quantity']:
                raise ValueError('Calibration offset must match output quantity and unit')
            expected = output['unit'] + '/' + raw['unit']
            allowed = {expected} | ({'1'} if raw['unit'] == output['unit'] else set())
            if gain['unit'] not in allowed:
                raise ValueError('Calibration gain unit must declare output/input units')
        elif profile == 'paired_residual':
            _obj(p['parameters'], 'Residual parameters', set())
            count = len(outputs)
            if len(inputs) != 2 * count:
                raise ValueError('Residual input axes must be observed half then predicted half')
            for index, output in enumerate(outputs):
                for source in (inputs[index], inputs[count + index]):
                    if any(source[k] != output[k] for k in ('quantity', 'unit')):
                        raise ValueError('Residual paired quantity and unit must match output')
        else:
            raise ValueError('Unsupported measurement profile')
        known = {}
        links = _ids(declared_parents, 'Declared model parents') + self._sources(p['source_ids']) + self._scope(p['scope'], known)
        for key in p['source_ids']:
            links.extend(self._source_scope(self._ref(key), p['scope'], p, known))
        return self._payload(dict(p, schema='polyforge.measurement_model/0.1',
                                  input_snapshot=deepcopy(p), declared_parent_ids=declared_parents[:]), links, p['purpose'])

    def _limits_payload(self, data, declared_parents):
        p = deepcopy(data)
        fields = {'name', 'model_id', 'coverage_factor', 'bounds', 'source_ids'}
        if not isinstance(p, dict) or not fields <= set(p) or set(p) - fields - {'purpose'}:
            raise ValueError('Measurement limits require exactly their declared fields')
        _bounded(p)
        p.setdefault('purpose', 'research')
        _text(p['name'], 'Measurement limits name')
        factor = _number(p['coverage_factor'], 'Coverage factor')
        if not 0 < factor <= 10:
            raise ValueError('Coverage factor must lie in (0,10]')
        model = self._frozen(p['model_id'], 'measurement_model', p['purpose'])
        expected = [a['axis_id'] for a in model['payload']['output_axes']]
        if not isinstance(p['bounds'], list) or len(p['bounds']) != len(expected):
            raise ValueError('Limits require every output axis in exact order')
        for bound, axis in zip(p['bounds'], expected):
            _obj(bound, 'Measurement bound', {'axis_id', 'lower', 'upper'})
            if bound['axis_id'] != axis:
                raise ValueError('Measurement limits axis order differs from model')
            lo, hi = (_number(bound[k], 'Limit ' + k, True) for k in ('lower', 'upper'))
            if lo is not None and hi is not None and lo > hi:
                raise ValueError('Measurement limits cannot be inverted')
        known = {}
        self._model_scope(model, known)
        links = _ids(declared_parents, 'Declared limit parents') + [model['id']] + self._sources(p['source_ids'])
        for key in p['source_ids']:
            links.extend(self._source_scope(self._ref(key), model['payload']['scope'], model['payload'], known))
        return self._payload(dict(p, schema='polyforge.measurement_limits/0.1',
                                  model_hash=model['hash'], scope=deepcopy(model['payload']['scope']),
                                  input_snapshot=deepcopy(p), declared_parent_ids=declared_parents[:]), links, p['purpose'])

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported measurement input kind')
        declared = [] if parents is None else _ids(parents, 'Measurement parents')
        method = self._model_payload if kind == 'measurement_model' else self._limits_payload
        payload, links = method(data, declared)
        return self.ledger.append(kind, payload, links)

    def _frozen(self, key, kind, purpose):
        record = self._ref(key, kind)
        self._rights([key], purpose)
        p = record['payload']
        method = self._model_payload if kind == 'measurement_model' else self._limits_payload
        try:
            payload, parents = method(p['input_snapshot'], p['declared_parent_ids'])
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Frozen measurement declaration is incomplete') from exc
        if p.get('purpose') != purpose or record['parents'] != parents or canonical(p) != canonical(payload):
            raise ValueError('Frozen measurement declaration differs from its exact retained inputs')
        return record

    def _analysis(self, data, known_scope=None):
        p = deepcopy(data)
        fields = {'model_id', 'artifact_id', 'as_of'}
        if not isinstance(p, dict) or not fields <= set(p) or set(p) - fields - {'purpose'}:
            raise ValueError('Analysis requires model_id, artifact_id and as_of')
        p.setdefault('purpose', 'research')
        now = _timestamp(p['as_of'], 'as_of')
        model = self._frozen(p['model_id'], 'measurement_model', p['purpose'])
        m = model['payload']
        known_scope = {} if known_scope is None else known_scope
        self._model_scope(model, known_scope)
        artifact = self._ref(p['artifact_id'], 'evidence_artifact')
        self._rights([model['id'], artifact['id']], p['purpose'])
        if artifact['payload'].get('size_bytes', MAX_BYTES + 1) > MAX_BYTES:
            raise ValueError('Measurement input artifact exceeds 1 MiB')
        parents = [model['id'], artifact['id']] + self._source_scope(artifact, m['scope'], m, known_scope)
        self._rights(parents, p['purpose'])
        raw = self.artifacts.read(artifact['id'])
        original = _obj(_json(raw), 'Measurement input', INPUT_FIELDS)
        if original['schema'] != INPUT_SCHEMA or original['model_id'] != model['id'] or original['model_hash'] != model['hash']:
            raise ValueError('Measurement input binds a different model identity/hash')
        for key in ('scope', 'method_revision', 'frame_id', 'reference_state'):
            if canonical(original[key]) != canonical(m[key]):
                raise ValueError('Measurement input differs from declared ' + key)
        if (original['axis_ids'] != [a['axis_id'] for a in m['input_axes']] or
                original['units'] != [a['unit'] for a in m['input_axes']]):
            raise ValueError('Measurement input axis order or unit differs from model')
        count = len(m['input_axes'])
        if not isinstance(original['values'], list) or len(original['values']) != count:
            raise ValueError('Measurement values require the complete input axis order')
        for value in original['values']:
            _number(value, 'Measurement value', True)
        validate_covariance(original['covariance'], count)
        basis = 'unknown' if original['covariance'] is None else 'full_joint_source_declared'
        if original['covariance_basis'] != basis:
            raise ValueError('Covariance basis must preserve unknown or full joint declaration')
        source = _timestamp(original['source_timestamp'], 'source_timestamp', True)
        capture = _timestamp(original['capture_timestamp'], 'capture_timestamp', True)
        checks = []
        def check(condition, reason, axis_id=None):
            if not condition:
                checks.append({'reason': reason, 'axis_id': axis_id})
        check(m['frame_id'] is not None, 'unknown_frame')
        check(source is not None, 'unknown_source_timestamp')
        check(capture is not None, 'unknown_capture_timestamp')
        if source is not None:
            check(source <= now, 'future_source_timestamp')
        if capture is not None:
            check(capture <= now, 'future_capture_timestamp')
        if source is not None and capture is not None:
            check(source <= capture, 'source_after_capture')
        contexts = original['axis_context']
        if not isinstance(contexts, list) or len(contexts) != count:
            raise ValueError('Measurement context requires every input axis')
        for axis, context in zip(m['input_axes'], contexts):
            _obj(context, 'Axis context', {'quality', 'semantics', 'calibration_status', 'calibration_ref'})
            if context['quality'] not in ('good', 'bad', 'unknown') or context['semantics'] not in ('measured', 'computed', 'declared'):
                raise ValueError('Unknown measurement quality or semantics')
            if context['calibration_status'] not in ('documented', 'unverified', 'not_applicable'):
                raise ValueError('Unknown calibration status')
            calibration = context['calibration_ref']
            if calibration is not None:
                cal = self._ref(calibration)
                if cal['kind'] not in ('source', 'evidence_artifact'):
                    raise ValueError('Calibration reference must be a source or evidence artifact')
                self._rights([calibration], p['purpose'])
                parents.append(calibration)
                parents.extend(self._source_scope(cal, m['scope'], m, known_scope))
            if context['calibration_status'] == 'documented' and calibration is None:
                raise ValueError('Documented calibration requires a retained reference')
            axis_id = axis['axis_id']
            check(context['quality'] == 'good', 'unusable_quality', axis_id)
            check(context['calibration_status'] != 'unverified', 'unverified_calibration', axis_id)
            check(not (context['semantics'] == 'measured' and context['calibration_status'] == 'not_applicable'),
                  'measured_axis_without_calibration', axis_id)
        self._rights(parents, p['purpose'])
        values, covariance = original['values'], original['covariance']
        if m['profile'] == 'linear_combination':
            result = linear_combination(values, m['parameters']['matrix'], m['parameters']['offset'], covariance)
        elif m['profile'] == 'affine_calibration':
            result = affine_calibration(*values, covariance)
        else:
            half = len(m['output_axes'])
            result = residual_comparison(values[:half], values[half:], covariance)
        payload = dict(result, schema='polyforge.measurement_analysis/0.1', profile=m['profile'],
                       model_id=model['id'], model_hash=model['hash'], artifact_id=artifact['id'],
                       artifact_sha256=hashlib.sha256(raw).hexdigest(),
                       scope=deepcopy(m['scope']), input_axes=deepcopy(m['input_axes']),
                       output_axes=deepcopy(m['output_axes']), method_revision=m['method_revision'],
                       frame_id=m['frame_id'], reference_state=m['reference_state'], as_of=p['as_of'],
                       input_snapshot=p, measurement_input=original, input_digest=digest(p),
                       context_complete=not checks, checks=checks,
                       uncertainty_scope='declared_joint_covariance_not_empirical_validation')
        return self._payload(payload, parents, p['purpose'])

    def _replay(self, analysis_id, purpose, known_scope=None):
        record = self._ref(analysis_id, 'measurement_analysis')
        self._rights([record['id']], purpose)
        try:
            payload, parents = self._analysis(record['payload']['input_snapshot'], known_scope)
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Retained measurement analysis is incomplete') from exc
        if (payload['purpose'] != purpose or record['parents'] != parents or
                canonical(record['payload']) != canonical(payload)):
            raise ValueError('Retained measurement analysis cannot reproduce its original computation/context')
        return record

    def _retain(self, kind, payload, parents, purpose):
        payload, parents = self._payload(payload, parents, purpose)
        record = self.ledger.append(kind, payload, parents)
        return {'record': record, 'result': record['payload']}

    def analyze(self, data):
        payload, parents = self._analysis(data)
        record = self.ledger.append('measurement_analysis', payload, parents)
        return {'record': record, 'result': record['payload']}

    def verify(self, data):
        p = deepcopy(data)
        if not isinstance(p, dict) or 'analysis_id' not in p or set(p) - {'analysis_id', 'purpose'}:
            raise ValueError('Verification requires analysis_id only')
        purpose = p.get('purpose', 'research')
        record = self._replay(p['analysis_id'], purpose)
        return self._retain('measurement_verification', {'schema': 'polyforge.measurement_verification/0.1',
            'analysis_id': record['id'], 'analysis_hash': record['hash'], 'status': 'verified_computation',
            'verified_result_digest': digest(record['payload']),
            'verification_scope': 'recomputed_retained_input_and_context_no_source_authenticity'}, [record['id']], purpose)

    def conform(self, data):
        p = deepcopy(data)
        fields = {'analysis_id', 'limits_id'}
        if not isinstance(p, dict) or not fields <= set(p) or set(p) - fields - {'purpose'}:
            raise ValueError('Conformance requires analysis_id and limits_id')
        purpose = p.get('purpose', 'research')
        known_scope = {}
        record = self._replay(p['analysis_id'], purpose, known_scope)
        limits = self._frozen(p['limits_id'], 'measurement_limits', purpose)
        a, spec = record['payload'], limits['payload']
        if any(a[k] != spec[k] for k in ('model_id', 'model_hash', 'scope')):
            raise ValueError('Conformance limits bind another exact measurement model/scope')
        model = self._ref(a['model_id'], 'measurement_model')
        for key in spec['source_ids']:
            links = self._source_scope(self._ref(key), spec['scope'], model['payload'], known_scope)
            self._rights(links, purpose)
        rows = []
        for index, (axis, bound) in enumerate(zip(a['output_axes'], spec['bounds'])):
            value = a['values'][index]
            uncertainty = None if a['standard_uncertainties'] is None else a['standard_uncertainties'][index]
            reasons = []
            if not a['context_complete']:
                reasons.append('incomplete_measurement_context')
            for key, field in (('value', value), ('standard_uncertainty', uncertainty),
                               ('lower', bound['lower']), ('upper', bound['upper'])):
                if field is None:
                    reasons.append('unknown_' + key)
            interval = exact_interval = None
            rounded = False
            status = 'unresolved'
            if value is not None and uncertainty is not None:
                # Exact decimal-rational comparisons cannot erase a small but
                # nonzero interval around a large center. Display floats are
                # accompanied by exact endpoints and an explicit rounding flag.
                center = Fraction(str(value))
                width = Fraction(str(spec['coverage_factor'])) * Fraction(str(uncertainty))
                endpoints = [center - width, center + width]
                interval = [float(x) for x in endpoints]
                if not all(math.isfinite(x) for x in interval):
                    raise ValueError('Conformance interval exceeds finite output domain')
                exact_interval = [{'numerator': str(x.numerator), 'denominator': str(x.denominator)} for x in endpoints]
                rounded = any(Fraction(str(shown)) != exact for shown, exact in zip(interval, endpoints))
                if not reasons:
                    lower, upper = Fraction(str(bound['lower'])), Fraction(str(bound['upper']))
                    if lower <= endpoints[0] and endpoints[1] <= upper:
                        status = 'within'
                    elif endpoints[1] < lower or endpoints[0] > upper:
                        status = 'outside'
                    else:
                        reasons.append('uncertainty_interval_overlaps_declared_limit')
            rows.append(dict(axis, value=value, standard_uncertainty=uncertainty,
                             lower=bound['lower'], upper=bound['upper'], interval=interval,
                             interval_exact=exact_interval, interval_display_rounded=rounded,
                             status=status, reasons=reasons))
        status = ('outside_declared_limits' if any(r['status'] == 'outside' for r in rows) else
                  'within_declared_limits' if all(r['status'] == 'within' for r in rows) else 'unresolved')
        return self._retain('measurement_conformance', {'schema': 'polyforge.measurement_conformance/0.1',
            'analysis_id': record['id'], 'analysis_hash': record['hash'], 'limits_id': limits['id'],
            'limits_hash': limits['hash'], 'model_id': a['model_id'], 'scope': deepcopy(a['scope']),
            'status': status, 'rows': rows, 'coverage_factor': spec['coverage_factor'],
            'coverage_semantics': 'declared_multiplier_not_estimated_confidence_probability',
            'context_complete': a['context_complete']}, [record['id'], limits['id']], purpose)

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported measurement evidence operation')
        _bounded(data)
        return {'analyze_measurement_evidence': self.analyze,
                'verify_measurement_analysis': self.verify,
                'assess_measurement_conformance': self.conform}[operation](data)

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
            ('measurement_model', 'measurement_limits', 'measurement_analysis',
             'measurement_verification', 'measurement_conformance')},
            'qualification': 'NOT_QUALIFIED', **FLAGS}
