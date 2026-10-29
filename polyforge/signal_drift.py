"""Source-linked, advisory EWMA/CUSUM over retained auxiliary recordings.

The Rust worker performs only bounded arithmetic. Original recordings, source
clocks, exporter quality, frozen declarations and the OS ledger own the context.
There is no controller, motion, qualification or maintenance authority here.
"""
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .auxiliary_samples import analyze_recording
from .ledger import canonical, digest
from .materials import derived_nature
from .retrofit import FLAGS, ids, obj, text

KINDS = frozenset({'signal_drift_plan'})
OPERATIONS = frozenset({'assess_signal_drift'})
REVISION = 'polyforge.signal_drift/0.1'
REQUEST_SCHEMA = 'polyforge.signal_analysis_request/0.1'
RESULT_SCHEMA = 'polyforge.signal_analysis_result/0.1'
ALGORITHM_REVISION = 'polyforge.ewma_cusum/0.1'
# This is the source identity of the independently tested, in-house Rust kernel.
# It does not assert that the binary is authenticated or a machine is installed.
KERNEL_SOURCE_SHA256 = '203a954a678818e9876c85f6e5767891fdbd4530bf6b5173372de7359705caf4'
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_BINARY_BYTES = 32 * 1024 * 1024
MAX_CONTEXT_BYTES = 64 * 1024 * 1024
MAX_SEGMENTS = 64
MAX_KERNEL_SAMPLES = 1024
HEX_SHA = re.compile(r'[a-f0-9]{64}', re.ASCII)
PLAN_FIELDS = {'name', 'retrofit_plan_id', 'stream', 'channel_id', 'unit',
               'baseline', 'chart', 'min_segment_samples', 'source_ids'}
ROW_FIELDS = {'index', 'segment_id', 'sample_ordinal', 'ewma', 'lcl', 'ucl',
              'ewma_signal', 'cusum_upper', 'cusum_lower', 'cusum_signal'}
SOURCE_BLOCKERS = {
    'future_capture_timestamp', 'out_of_order_capture', 'missing_source_timestamp',
    'source_clock_not_wall_time', 'unknown_source_clock', 'future_source_timestamp',
    'stale_source_sample', 'source_after_capture', 'duplicate_source_timestamp',
    'out_of_order_source',
}
ARTIFACT_FIELDS = ('health', 'selection', 'request', 'result', 'kernel_identity', 'kernel_binary')


def _finite(value, name, low=-1e12, high=1e12, nullable=False):
    if value is None and nullable:
        return None
    try:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError()
        value = float(value)
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError()
    except (ValueError, OverflowError) as exc:
        raise ValueError(name + ' must be finite numeric data inside its declared bounds') from exc
    return value


def _integer(value, name, low=0, high=MAX_KERNEL_SAMPLES):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(name + ' must be an integer inside its declared bounds')
    return value


def _sha(value, name):
    if not isinstance(value, str) or not HEX_SHA.fullmatch(value):
        raise ValueError(name + ' requires an exact SHA-256 identity')
    return value


def _duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate kernel JSON fields')
        result[key] = value
    return result


def _json(raw):
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError('Kernel JSON must contain 1 byte to 1 MiB')
    try:
        result = json.loads(raw.decode('utf-8'), object_pairs_hook=_duplicates,
                            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite kernel JSON')))
        canonical(result)
        return result
    except (ValueError, UnicodeError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError('Kernel output must be finite, duplicate-free UTF-8 JSON') from exc


def _fma(a, b, c):
    """Match the kernel's one explicitly fused operation without a dependency."""
    a, b, c = float(a), float(b), float(c)
    if hasattr(math, 'fma'):
        return math.fma(a, b, c)
    return float(Fraction.from_float(a) * Fraction.from_float(b) + Fraction.from_float(c))


def _oracle(request):
    """Independent numerical verifier, never a substitute for an absent worker."""
    policy = request['policy']
    target, sigma, weight = policy['target'], policy['sigma'], policy['lambda']
    output = []
    for segment in request['segments']:
        prior = target
        upper = lower = 0.0
        rows = []
        for ordinal, (index, value) in enumerate(zip(segment['indices'], segment['values'])):
            prior = _fma(weight, value - prior, prior)
            factor = (1.0 if weight == 1.0 else weight / (2.0 - weight) *
                      -math.expm1(2.0 * (ordinal + 1) * math.log1p(-weight)))
            width = policy['l_factor'] * sigma * math.sqrt(factor)
            if not math.isfinite(width) or width <= 0:
                raise ValueError('Kernel chart width is outside the representable numerical domain')
            lcl, ucl = target - width, target + width
            standardized = (value - target) / sigma
            upper = max(0.0, upper + standardized - policy['k'])
            lower = max(0.0, lower - standardized - policy['k'])
            rows.append({'index': index, 'segment_id': segment['id'], 'sample_ordinal': ordinal,
                         'ewma': prior, 'lcl': lcl, 'ucl': ucl,
                         'ewma_signal': prior < lcl or prior > ucl,
                         'cusum_upper': upper, 'cusum_lower': lower,
                         'cusum_signal': upper > policy['h'] or lower > policy['h']})
        output.append({'id': segment['id'], 'rows': rows})
    return output


def validate_kernel_result(raw, request):
    """Reject malformed, reordered or numerically forged retained worker results."""
    result = _json(raw)
    obj(result, 'Kernel result', {'schema', 'sample_count', 'segments', 'algorithm_revision',
                                'kernel_source_sha256', 'computational_only'})
    if (result['schema'] != RESULT_SCHEMA or result['algorithm_revision'] != ALGORITHM_REVISION or
            result['kernel_source_sha256'] != KERNEL_SOURCE_SHA256 or result['computational_only'] is not True):
        raise ValueError('Kernel result source/schema/algorithm identity does not match the pinned implementation')
    expected_count = sum(len(s['indices']) for s in request['segments'])
    if _integer(result['sample_count'], 'Kernel sample_count') != expected_count:
        raise ValueError('Kernel result sample count differs from the exact request')
    expected = _oracle(request)
    if not isinstance(result['segments'], list) or len(result['segments']) != len(expected):
        raise ValueError('Kernel result segments differ from the exact request')
    for segment, expected_segment in zip(result['segments'], expected):
        obj(segment, 'Kernel segment', {'id', 'rows'})
        if _integer(segment['id'], 'Kernel segment ID') != expected_segment['id']:
            raise ValueError('Kernel result segment order/identity differs from the request')
        if not isinstance(segment['rows'], list) or len(segment['rows']) != len(expected_segment['rows']):
            raise ValueError('Kernel result rows differ from the exact request')
        for row, expected_row in zip(segment['rows'], expected_segment['rows']):
            obj(row, 'Kernel result row', ROW_FIELDS)
            for key in ('index', 'segment_id', 'sample_ordinal'):
                if _integer(row[key], 'Kernel ' + key) != expected_row[key]:
                    raise ValueError('Kernel result original indices/ordinals differ from the request')
            for key in ('ewma', 'lcl', 'ucl', 'cusum_upper', 'cusum_lower'):
                actual = _finite(row[key], 'Kernel ' + key, low=-1e30, high=1e30)
                want = expected_row[key]
                if not math.isclose(actual, want, rel_tol=5e-13,
                                    abs_tol=max(16 * math.ulp(want), 1e-300)):
                    raise ValueError('Kernel result does not reproduce the declared EWMA/CUSUM arithmetic')
            for key in ('ewma_signal', 'cusum_signal'):
                if type(row[key]) is not bool or row[key] != expected_row[key]:
                    raise ValueError('Kernel result signal flags differ from the independent arithmetic')
            if (row['ewma_signal'] != (row['ewma'] < row['lcl'] or row['ewma'] > row['ucl']) or
                    row['cusum_signal'] != (row['cusum_upper'] > request['policy']['h'] or
                                            row['cusum_lower'] > request['policy']['h'])):
                raise ValueError('Kernel result flags contradict its retained numerical rows')
    return result


def select_samples(recording, policy, channel_id, minimum, as_of):
    """Replay health, mask source-invalid samples and reset contiguous segments.

    Range/slew breaches are contextual process checks and do not change numeric
    eligibility. A valid sample after a gap starts a new segment. No receipt
    clock is substituted for a missing or non-wall source clock.
    """
    minimum = _integer(minimum, 'min_segment_samples', 2, 64)
    health = analyze_recording(recording, policy, as_of)
    channel = next((row for row in recording['channels'] if row['channel_id'] == channel_id), None)
    if channel is None:
        raise ValueError('Drift channel is outside the exact original recording')
    relevant = [deepcopy(c) for c in health['checks'] if c.get('channel_id') in {None, channel_id}]
    by_index = {}
    for check in relevant:
        by_index.setdefault(check.get('sample_index'), []).append(check)
    times = {row['sample_index']: row for row in health['sample_times']}
    rows, segments, checks, resets = [], [], [], []
    active = None
    prior_excluded = False
    source_high_water = capture_high_water = None
    fresh, gap = health['policy']['freshness_s'], health['policy']['max_sample_gap_s']
    for frame in recording['frames']:
        index = frame['sample_index']
        sample = frame['channels'][channel_id]
        clock_reasons = [c['code'] for c in by_index.get(index, [])
                         if c['status'] == 'unresolved' and c['code'] in SOURCE_BLOCKERS and
                         c['code'] not in {'out_of_order_capture', 'out_of_order_source', 'duplicate_source_timestamp'}]
        source_time, capture_time = frame['source_time_ns'], frame['capture_time_ns']
        # Adjacent checks alone would let a repeated old timestamp re-enter
        # after a backwards frame. A rejected future clock, however, must not
        # advance the accepted high water and poison subsequent valid times.
        capture_ready = fresh is not None and 0 <= times[index]['receive_age_s'] <= fresh
        if capture_ready and capture_high_water is not None and capture_time < capture_high_water:
            clock_reasons.append('out_of_order_capture')
            capture_ready = False
        if capture_ready:
            capture_high_water = capture_time
        if fresh is None:
            clock_reasons.append('unknown_freshness_limit')
        elif times[index]['receive_age_s'] > fresh:
            clock_reasons.append('stale_capture_timestamp')
        if source_time is not None and capture_ready and not clock_reasons:
            if source_high_water is not None:
                if source_time < source_high_water:
                    clock_reasons.append('out_of_order_source')
                elif source_time == source_high_water:
                    clock_reasons.append('duplicate_source_timestamp')
            if not clock_reasons:
                source_high_water = source_time
        # Capture reordering does not erase an independently known repeated or
        # backwards source timestamp from the original health context.
        if source_time is not None and source_high_water is not None and source_time < source_high_water:
            clock_reasons.append('out_of_order_source')
        reasons = list(sample['reasons']) + clock_reasons
        if gap is None:
            reasons.append('unknown_gap_limit')
        value = sample['value']
        if value is not None and abs(value) > 1e12:
            reasons.append('outside_kernel_numeric_domain')
        reasons = list(dict.fromkeys(reasons))
        gap_breach = any(c['code'] == 'sample_gap_exceeded' for c in by_index.get(index, []))
        row = {'sample_index': index, 'captured_at': frame['captured_at'],
               'capture_time_ns': frame['capture_time_ns'], 'source_timestamp': deepcopy(frame['source_timestamp']),
               'source_time_ns': frame['source_time_ns'], 'clock_domain': recording['clock_domain'],
               'raw_value': sample['raw_value'], 'reported_value': sample['reported_value'], 'value': value,
               'source_unit': sample['source_unit'], 'unit': sample['unit'], 'quality': sample['quality'],
               'eligible': not reasons, 'excluded_reasons': reasons, 'segment_id': None,
               'chart_ready': False, 'raw_sample': deepcopy(frame['raw_sample'])}
        rows.append(row)
        if reasons:
            for reason in reasons:
                checks.append({'code': reason, 'status': 'unresolved', 'channel_id': channel_id,
                               'sample_index': index})
            active = None
            prior_excluded = True
            continue
        if gap_breach:
            active = None
            checks.append({'code': 'sample_gap_exceeded', 'status': 'unresolved',
                           'channel_id': channel_id, 'sample_index': index})
        if active is None:
            active = {'id': len(segments), 'indices': [], 'values': []}
            segments.append(active)
            reason = 'sample_gap_exceeded' if gap_breach else 'previous_sample_excluded' if prior_excluded else 'initial_sample'
            resets.append({'segment_id': active['id'], 'sample_index': index, 'reason': reason})
        active['indices'].append(index)
        active['values'].append(float(value))
        row['segment_id'] = active['id']
        prior_excluded = False
    for segment in segments:
        segment['sample_count'] = len(segment['indices'])
        segment['chart_ready'] = segment['sample_count'] >= minimum
        if not segment['chart_ready']:
            checks.append({'code': 'insufficient_segment_samples', 'status': 'unresolved',
                           'channel_id': channel_id, 'segment_id': segment['id'],
                           'sample_indices': segment['indices'][:], 'sample_count': segment['sample_count'],
                           'required_sample_count': minimum})
    segment_map = {s['id']: s for s in segments}
    for row in rows:
        row['chart_ready'] = row['eligible'] and segment_map[row['segment_id']]['chart_ready']
    return health, {'schema': 'polyforge.signal_sample_selection/0.1', 'channel_id': channel_id,
                    'unit': channel['unit'], 'as_of': as_of, 'clock_domain': recording['clock_domain'],
                    'min_segment_samples': minimum, 'rows': rows, 'segments': segments,
                    'segment_resets': resets, 'selected_health_checks': relevant, 'checks': checks}


def _read_binary(path):
    try:
        with path.open('rb') as handle:
            raw = handle.read(MAX_BINARY_BYTES + 1)
    except OSError as exc:
        raise ValueError('Configured signal worker is unavailable') from exc
    if not raw or len(raw) > MAX_BINARY_BYTES:
        raise ValueError('Configured signal worker exceeds the retained binary bound')
    return raw


def invoke_kernel(request):
    """Execute only the locally configured worker, with no caller command fields."""
    path = Path(os.environ.get('POLYFORGE_SIGNAL_WORKER') or
                Path(__file__).resolve().parents[1] / 'runner/target/debug/polyforge-signal-worker')
    capture = {'binary': None, 'stdout': None, 'exit_code': None,
               'timed_out': False, 'failure_code': None}
    try:
        capture['binary'] = _read_binary(path)
    except ValueError:
        capture['failure_code'] = 'kernel_unavailable'
        return capture
    try:
        with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
            process = subprocess.Popen([str(path.resolve())], stdin=subprocess.PIPE,
                                       stdout=stdout, stderr=stderr, shell=False)
            try:
                process.communicate(canonical(request).encode(), timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate(timeout=2)
                capture['timed_out'] = True
                capture['failure_code'] = 'kernel_timeout'
            capture['exit_code'] = process.returncode
            stdout.seek(0)
            raw = stdout.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                capture['failure_code'] = 'kernel_output_exceeds_bound'
            elif raw:
                capture['stdout'] = raw
        if capture['binary'] != _read_binary(path):
            capture['failure_code'] = 'kernel_binary_changed'
    except (OSError, ValueError, subprocess.SubprocessError):
        capture['failure_code'] = 'kernel_execution_failed'
    return capture


def _interpret_kernel(request, capture):
    failure = capture['failure_code']
    result = None
    if failure is None:
        if (not isinstance(capture['binary'], bytes) or not capture['binary'] or
                not isinstance(capture['stdout'], bytes) or not capture['stdout'] or
                capture['exit_code'] != 0 or capture['timed_out']):
            failure = 'kernel_execution_failed'
        else:
            try:
                result = validate_kernel_result(capture['stdout'], request)
            except ValueError:
                failure = 'kernel_response_invalid'
    identity = {'schema': 'polyforge.signal_kernel_identity/0.1',
                'status': 'validated' if result is not None else 'unavailable' if failure == 'kernel_unavailable' else 'failed',
                'failure_code': failure, 'exit_code': capture['exit_code'], 'timed_out': capture['timed_out'],
                'algorithm_revision': ALGORITHM_REVISION, 'kernel_source_sha256': KERNEL_SOURCE_SHA256,
                'binary_sha256': hashlib.sha256(capture['binary']).hexdigest() if capture['binary'] is not None else None,
                'computational_only': True, 'source_identity_basis': 'pinned_in_house_source_digest',
                'source_authenticity_established': False, 'controller_runtime_bound': False}
    return identity, result


class SignalDrift:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    @property
    def retrofit(self):
        return self.service.retrofit

    def _payload(self, payload, parents, purpose):
        self.retrofit.rights(parents, purpose)
        return dict(payload, revision=REVISION, purpose=purpose,
                    permitted_uses=[purpose],
                    nature=derived_nature(self.ledger, parents, default='reported'),
                    qualification='NOT_QUALIFIED', predictive_maintenance_established=False,
                    process_capability_established=False, source_authenticity_established=False, **FLAGS)

    def _prepare_plan(self, data, parents):
        p = deepcopy(obj(data, 'Signal drift plan'))
        canonical(p)
        if set(p) - PLAN_FIELDS - {'purpose'} or not PLAN_FIELDS <= set(p):
            raise ValueError('Signal drift plan requires exactly its declared fields')
        purpose = p.get('purpose', 'research')
        text(p['name'], 'Signal drift name', 300)
        links = list(ids(parents, 'Signal drift parents'))
        links += self.retrofit.sources(p['source_ids'])
        baseline = obj(p['baseline'], 'Phase II baseline', {'target', 'sigma', 'basis', 'context', 'source_ids'})
        if baseline['basis'] != 'source_declared_phase_ii':
            raise ValueError('Use a source-declared Phase II baseline, never a fit of assessed samples')
        text(baseline['context'], 'Baseline context', 4000)
        baseline['target'] = _finite(baseline['target'], 'Baseline target', nullable=True)
        baseline['sigma'] = _finite(baseline['sigma'], 'Baseline sigma', 1e-12, 1e12, nullable=True)
        links += self.retrofit.sources(baseline['source_ids'])
        chart = obj(p['chart'], 'Drift chart', {'lambda', 'l_factor', 'k', 'h'})
        chart['lambda'] = _finite(chart['lambda'], 'EWMA lambda', 1e-6, 1)
        for key in ('l_factor', 'h'):
            chart[key] = _finite(chart[key], 'Chart ' + key, 0, 100)
            if chart[key] <= 0:
                raise ValueError('Chart ' + key + ' must be positive')
        chart['k'] = _finite(chart['k'], 'CUSUM k', 0, 100)
        p['min_segment_samples'] = _integer(p['min_segment_samples'], 'min_segment_samples', 2, 64)
        plan = self.retrofit.plan(p['retrofit_plan_id'], purpose)
        stream = self.retrofit.stream(plan, p['stream'])
        channel = next((c for c in stream['channels'] if c['channel_id'] == p['channel_id']), None)
        if channel is None or p['unit'] != channel['unit']:
            raise ValueError('Drift channel and canonical unit must match the exact retrofit stream')
        links.append(plan['id'])
        for key in list(dict.fromkeys(p['source_ids'] + baseline['source_ids'])):
            source = self.retrofit.ref(key)['payload']
            context = {'retrofit_plan_id': plan['id'], 'stream': stream['name'],
                       'channel_id': p['channel_id'], 'unit': p['unit'],
                       'primary_machine_id': plan['payload']['primary_machine_id'],
                       'auxiliary_machine_id': plan['payload']['auxiliary_machine_id']}
            if any(source.get(field) is not None and source[field] != expected for field, expected in context.items()):
                raise ValueError('Declared signal source belongs to another exact channel/machine context')
        links = list(dict.fromkeys(links))
        self.retrofit.rights(links, purpose)
        p.update(schema='polyforge.signal_drift_plan/0.1', status='frozen_source_declared_phase_ii',
                 baseline_status='unresolved' if baseline['target'] is None or baseline['sigma'] is None else 'source_declared',
                 retrofit_plan_hash=plan['hash'], stream_hash=digest(stream), channel_hash=digest(channel),
                 health_policy=deepcopy(stream['health_policy']), health_policy_hash=digest(stream['health_policy']),
                 primary_machine_id=plan['payload']['primary_machine_id'],
                 primary_machine_hash=plan['payload']['primary_machine_hash'],
                 auxiliary_machine_id=plan['payload']['auxiliary_machine_id'],
                 auxiliary_machine_hash=plan['payload']['auxiliary_machine_hash'],
                 baseline_fitted_to_assessed_data=False, input_snapshot=deepcopy(data), input_digest=digest(data),
                 declared_parent_ids=parents[:],
                 bound_record_hashes={key: self.retrofit.ref(key)['hash'] for key in links})
        return self._payload(p, links, purpose), links, purpose

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported signal drift input kind')
        payload, links, _ = self._prepare_plan(data, [] if parents is None else parents)
        return self.ledger.append(kind, payload, links)

    def plan(self, key, purpose='research'):
        record = self.retrofit.ref(key, 'signal_drift_plan')
        self.retrofit.rights([record['id']], purpose)
        p = record['payload']
        try:
            payload, parents, original_purpose = self._prepare_plan(p['input_snapshot'], p['declared_parent_ids'])
        except (KeyError, TypeError) as exc:
            raise ValueError('Frozen signal drift plan lacks its exact declarations') from exc
        if original_purpose != purpose or record['parents'] != parents or canonical(payload) != canonical(p):
            raise ValueError('Frozen signal drift plan cannot reproduce its exact source declarations')
        return record

    def _context(self, data):
        data = deepcopy(obj(data, 'Signal drift assessment'))
        if set(data) - {'plan_id', 'recording_id', 'as_of', 'purpose'} or not {'plan_id', 'recording_id', 'as_of'} <= set(data):
            raise ValueError('Signal drift assessment requires plan_id, recording_id and as_of only')
        canonical(data)
        purpose = data.get('purpose', 'research')
        plan = self.plan(data['plan_id'], purpose)
        recording = self.retrofit.ref(data['recording_id'], 'auxiliary_recording')
        self.retrofit.rights([plan['id'], recording['id']], purpose)
        p, r = plan['payload'], recording['payload']
        if r.get('plan_id') != p['retrofit_plan_id'] or r.get('plan_hash') != p['retrofit_plan_hash'] or r.get('stream') != p['stream']:
            raise ValueError('Recording must bind the signal plan exact retrofit plan and stream')
        recording, parsed, retrofit_plan, stream = self.retrofit._read_recording(recording['id'], purpose)
        if digest(stream) != p['stream_hash'] or digest(stream['health_policy']) != p['health_policy_hash']:
            raise ValueError('Signal plan stream/health policy differs from its frozen retrofit context')
        health, selection = select_samples(parsed, p['health_policy'], p['channel_id'], p['min_segment_samples'], data['as_of'])
        segments = [{'id': s['id'], 'indices': s['indices'][:], 'values': s['values'][:]}
                    for s in selection['segments'] if s['chart_ready']]
        checks = deepcopy(selection['checks'])
        if p['baseline']['target'] is None:
            checks.append({'code': 'baseline_target_unknown', 'status': 'unresolved', 'channel_id': p['channel_id']})
        if p['baseline']['sigma'] is None:
            checks.append({'code': 'baseline_sigma_unknown', 'status': 'unresolved', 'channel_id': p['channel_id']})
        if len(segments) > MAX_SEGMENTS or sum(len(s['indices']) for s in segments) > MAX_KERNEL_SAMPLES:
            checks.append({'code': 'kernel_segment_budget_exceeded', 'status': 'unresolved', 'channel_id': p['channel_id']})
        request = None
        if (segments and p['baseline_status'] == 'source_declared' and len(segments) <= MAX_SEGMENTS and
                sum(len(s['indices']) for s in segments) <= MAX_KERNEL_SAMPLES):
            request = {'schema': REQUEST_SCHEMA, 'policy': dict(p['chart'], target=p['baseline']['target'], sigma=p['baseline']['sigma']),
                       'segments': segments}
        parents = [plan['id'], recording['id'], retrofit_plan['id'], r['original_artifact_id'], r['artifact_id']]
        self.retrofit.rights(parents, purpose)
        return {'input': data, 'purpose': purpose, 'plan': plan, 'recording': recording,
                'health': health, 'selection': selection, 'request': request,
                'checks': checks, 'parents': list(dict.fromkeys(parents))}

    def _summary(self, context, artifacts, identity, result):
        plan, recording = context['plan'], context['recording']
        p, original = plan['payload'], recording['payload']
        selection = context['selection']
        checks = deepcopy(context['checks'])
        segments = deepcopy(selection['segments'])
        result_segments = {s['id']: s['rows'] for s in result['segments']} if result is not None else {}
        signal_count = evaluated = 0
        for segment in segments:
            segment['rows'] = deepcopy(result_segments.get(segment['id'], []))
            segment['evaluated'] = segment['id'] in result_segments
            for row in segment['rows']:
                evaluated += 1
                signalled = row['ewma_signal'] or row['cusum_signal']
                signal_count += int(signalled)
                for name in ('ewma', 'cusum'):
                    checks.append({'code': name + '_drift_signal' if row[name + '_signal'] else name + '_within_declared_chart',
                                   'status': 'breach' if row[name + '_signal'] else 'within', 'channel_id': p['channel_id'],
                                   'sample_index': row['index'], 'segment_id': row['segment_id'],
                                   'sample_ordinal': row['sample_ordinal']})
        if context['request'] is not None and result is None:
            checks.append({'code': identity['failure_code'], 'status': 'unresolved', 'channel_id': p['channel_id']})
        if not evaluated:
            checks.append({'code': 'no_evaluated_signal_samples', 'status': 'unresolved', 'channel_id': p['channel_id']})
        status = ('threshold_breach' if signal_count else 'unresolved' if any(c['status'] == 'unresolved' for c in checks)
                  else 'within_declared_limits')
        payload = {'schema': 'polyforge.signal_drift_assessment/0.1', 'status': status,
                   'plan_id': plan['id'], 'plan_hash': plan['hash'], 'retrofit_plan_id': p['retrofit_plan_id'],
                   'retrofit_plan_hash': p['retrofit_plan_hash'], 'recording_id': recording['id'], 'recording_hash': recording['hash'],
                   'primary_machine_id': p['primary_machine_id'], 'primary_machine_hash': p['primary_machine_hash'],
                   'auxiliary_machine_id': p['auxiliary_machine_id'], 'auxiliary_machine_hash': p['auxiliary_machine_hash'],
                   'stream': p['stream'], 'channel_id': p['channel_id'], 'unit': p['unit'], 'as_of': context['input']['as_of'],
                   'baseline': deepcopy(p['baseline']), 'chart': deepcopy(p['chart']), 'baseline_status': p['baseline_status'],
                   'baseline_fitted_to_assessed_data': False, 'health_policy_hash': p['health_policy_hash'],
                   'original_artifact_id': original['original_artifact_id'], 'original_sha256': original['original_sha256'],
                   'normalized_artifact_id': original['artifact_id'], 'normalized_sha256': original['artifact_sha256'],
                   'sample_count': len(selection['rows']), 'evaluated_sample_count': evaluated, 'signal_count': signal_count,
                   'excluded_count': sum(not row['eligible'] for row in selection['rows']),
                   'insufficient_sample_count': sum(s['sample_count'] for s in segments if not s['chart_ready']),
                   'segment_count': len(segments), 'segments': segments, 'segment_resets': deepcopy(selection['segment_resets']),
                   'checks': checks, 'reasons': sorted({c['code'] for c in checks if c['status'] != 'within'}),
                   'kernel_identity': deepcopy(identity), 'input_snapshot': deepcopy(context['input']), 'input_digest': digest(context['input']),
                   'chart_limits_are_specification_limits': False,
                   'limitations': ['Baseline center and spread are source declarations, not fitted or physically validated by this assessment.',
                                   'A chart signal is advisory drift evidence, not process capability, material qualification, maintenance or a control instruction.',
                                   'Source-clock and exporter-quality declarations are retained without source authentication.',
                                   'Known position/slew breaches remain in the exact health artifact and do not mask numerical drift.']}
        for name in ARTIFACT_FIELDS:
            artifact = artifacts.get(name)
            payload[name + '_artifact_id'] = artifact['id'] if artifact is not None else None
            payload[name + '_artifact_sha256'] = artifact['payload']['sha256'] if artifact is not None else None
        parents = context['parents'] + [artifacts[name]['id'] for name in ARTIFACT_FIELDS if artifacts.get(name) is not None]
        return self._payload(payload, parents, context['purpose']), parents

    def assess(self, data):
        with self.ledger.transaction():
            context = self._context(data)
            parents, purpose = context['parents'], context['purpose']
            blobs = {name: None for name in ARTIFACT_FIELDS}
            for name in ('health', 'selection'):
                blobs[name] = self.retrofit.blob(canonical(context[name]).encode(), 'signal-' + name + '.json', parents, purpose)
            identity, result = None, None
            if context['request'] is not None:
                request = context['request']
                blobs['request'] = self.retrofit.blob(canonical(request).encode(), 'signal-kernel-request.json', parents, purpose)
                capture = invoke_kernel(request)
                identity, result = _interpret_kernel(request, capture)
                if capture['stdout'] is not None:
                    blobs['result'] = self.retrofit.blob(capture['stdout'], 'signal-kernel-result.json', parents, purpose)
                if capture['binary'] is not None:
                    blobs['kernel_binary'] = self.retrofit.blob(capture['binary'], 'signal-kernel-binary.bin', parents, purpose,
                                                               media='application/octet-stream')
                blobs['kernel_identity'] = self.retrofit.blob(canonical(identity).encode(), 'signal-kernel-identity.json', parents, purpose)
            payload, links = self._summary(context, blobs, identity, result)
            record = self.ledger.append('signal_drift_assessment', payload, links)
            return {'record': record, 'result': record['payload']}

    def replay(self, record_or_id, purpose='research'):
        record = (self.retrofit.ref(record_or_id, 'signal_drift_assessment') if isinstance(record_or_id, str)
                  else self.retrofit.ref(record_or_id['id'], 'signal_drift_assessment'))
        self.retrofit.rights([record['id']], purpose)
        p = record['payload']
        try:
            context = self._context(p['input_snapshot'])
        except (KeyError, TypeError) as exc:
            raise ValueError('Retained signal assessment lacks its original input context') from exc
        if purpose != context['purpose']:
            raise ValueError('Signal replay must use the exact original purpose')
        blobs, raw = {}, {}
        for name in ARTIFACT_FIELDS:
            key = p.get(name + '_artifact_id')
            if key is None:
                if p.get(name + '_artifact_sha256') is not None:
                    raise ValueError('Signal artifact hash has no corresponding retained artifact')
                blobs[name] = None
                continue
            artifact = self.retrofit.ref(key, 'evidence_artifact')
            self.retrofit.rights([artifact['id']], purpose)
            if artifact['id'] not in record['parents'] or not set(context['parents']) <= set(artifact['parents']):
                raise ValueError('Signal artifact is outside its exact original source lineage')
            if artifact['payload']['sha256'] != p.get(name + '_artifact_sha256'):
                raise ValueError('Signal artifact differs from its retained byte identity')
            maximum = (MAX_BINARY_BYTES if name == 'kernel_binary' else MAX_CONTEXT_BYTES
                       if name in {'health', 'selection'} else MAX_RESPONSE_BYTES)
            if artifact['payload']['size_bytes'] > maximum:
                raise ValueError('Retained signal artifact exceeds its bounded contract')
            blobs[name] = artifact
            raw[name] = self.artifacts.read(artifact['id'])
        if raw.get('health') != canonical(context['health']).encode() or raw.get('selection') != canonical(context['selection']).encode():
            raise ValueError('Signal selection/health differs from the original recording and frozen source policy')
        identity, result = None, None
        if context['request'] is None:
            if any(blobs[name] is not None for name in ('request', 'result', 'kernel_identity', 'kernel_binary')):
                raise ValueError('A blocked signal selection cannot claim kernel artifacts')
        else:
            if raw.get('request') != canonical(context['request']).encode() or 'kernel_identity' not in raw:
                raise ValueError('Signal kernel request differs from its exact frozen baseline and source segments')
            identity = _json(raw['kernel_identity'])
            obj(identity, 'Signal kernel identity', {'schema', 'status', 'failure_code', 'exit_code', 'timed_out',
                                                    'algorithm_revision', 'kernel_source_sha256', 'binary_sha256',
                                                    'computational_only', 'source_identity_basis',
                                                    'source_authenticity_established', 'controller_runtime_bound'})
            if identity['binary_sha256'] is None:
                if blobs['kernel_binary'] is not None:
                    raise ValueError('Signal binary artifact contradicts the retained identity')
            elif 'kernel_binary' not in raw or hashlib.sha256(raw['kernel_binary']).hexdigest() != _sha(identity['binary_sha256'], 'Kernel binary'):
                raise ValueError('Signal binary differs from its retained exact identity')
            if type(identity['timed_out']) is not bool or identity['exit_code'] is not None and (isinstance(identity['exit_code'], bool) or not isinstance(identity['exit_code'], int)):
                raise ValueError('Signal process outcome must remain explicit typed data')
            failure = identity['failure_code']
            if failure is not None and failure not in {'kernel_unavailable', 'kernel_timeout', 'kernel_output_exceeds_bound',
                                                        'kernel_binary_changed', 'kernel_execution_failed', 'kernel_response_invalid'}:
                raise ValueError('Unsupported signal worker failure reason')
            # Derive invalid-response failures again. Other historical process
            # failures remain holds; replay never launches the current binary.
            capture_failure = None if failure == 'kernel_response_invalid' else failure
            capture = {'binary': raw.get('kernel_binary'), 'stdout': raw.get('result'),
                       'exit_code': identity['exit_code'], 'timed_out': identity['timed_out'], 'failure_code': capture_failure}
            reproduced_identity, result = _interpret_kernel(context['request'], capture)
            if canonical(reproduced_identity) != canonical(identity):
                raise ValueError('Signal kernel identity/result does not reproduce its retained outcome')
        payload, parents = self._summary(context, blobs, identity, result)
        if record['parents'] != parents or canonical(payload) != canonical(p):
            raise ValueError('Signal assessment cannot be reproduced from original evidence and numerical result bytes')
        return payload

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported signal drift operation')
        return self.assess(data)

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
                ('signal_drift_plan', 'signal_drift_assessment')}, 'algorithm_revision': ALGORITHM_REVISION,
                'kernel_source_sha256': KERNEL_SOURCE_SHA256, 'qualification': 'NOT_QUALIFIED', **FLAGS}
