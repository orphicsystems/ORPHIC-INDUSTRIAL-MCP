"""Independent source/clock masking, phase-II chart and retained replay checks."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.auxiliary_samples import parse_recording
from polyforge.ledger import canonical
from polyforge.service import Service
from polyforge.signal_drift import (ALGORITHM_REVISION, KERNEL_SOURCE_SHA256, REQUEST_SCHEMA,
                                   RESULT_SCHEMA, SignalDrift, select_samples, validate_kernel_result)

ROOT = Path(__file__).resolve().parents[1]
WORKER = Path(os.environ.get('POLYFORGE_SIGNAL_WORKER') or ROOT / 'runner/target/debug/polyforge-signal-worker')
T0 = datetime(2026, 10, 29, 12, tzinfo=timezone.utc)


def stamp(seconds):
    return (T0 + timedelta(seconds=seconds)).isoformat().replace('+00:00', 'Z')


def channels(extra=False):
    result = [{'channel_id': 'fixture_x', 'source_name': 'X', 'joint_type': 'prismatic',
               'source_unit': 'mm', 'unit': 'mm'}]
    if extra:
        result.append(dict(result[0], channel_id='fixture_y', source_name='Y'))
    return result


def health_policy(extra=False):
    limits = {'fixture_x': {'min': 0., 'max': 100., 'max_abs_slew_per_s': 50.}}
    if extra:
        limits['fixture_y'] = {'min': None, 'max': None, 'max_abs_slew_per_s': None}
    return {'freshness_s': 30., 'max_sample_gap_s': 2., 'limits': limits}


def recording(values=(0, 0), offsets=None, qualities=None, clock='system_time', extra=False):
    offsets = list(range(len(values))) if offsets is None else offsets
    samples = []
    for ordinal, (value, offset) in enumerate(zip(values, offsets)):
        positions = {'X': value}
        quality = {'X': 'good' if qualities is None else qualities[ordinal]}
        if extra:
            positions['Y'] = None
            quality['Y'] = 'unknown'
        samples.append({'captured_at': stamp(offset), 'source_timestamp': stamp(offset),
                        'positions': positions, 'quality': quality})
    return {'schema': 'polyforge.auxiliary_recording/0.1', 'format': 'linuxcnc_status',
            'clock_domain': clock, 'samples': samples}


def parsed(raw, extra=False):
    return parse_recording(canonical(raw).encode(), 'linuxcnc_status', channels(extra))


def manual_request():
    return {'schema': REQUEST_SCHEMA, 'policy': {'target': 0., 'sigma': 1., 'lambda': 1.,
                                               'l_factor': 2., 'k': .5, 'h': 1.5},
            'segments': [{'id': 2, 'indices': [3, 4, 5], 'values': [0., 2., 2.]}]}


def manual_result():
    # lambda=1 gives z=x and fixed ±2 limits. CUSUM equals h on row2,
    # so only row3 signals; the comparison must be strictly greater.
    rows = [{'index': index, 'segment_id': 2, 'sample_ordinal': ordinal,
             'ewma': value, 'lcl': -2., 'ucl': 2., 'ewma_signal': False,
             'cusum_upper': upper, 'cusum_lower': 0., 'cusum_signal': ordinal == 2}
            for ordinal, (index, value, upper) in enumerate(zip([3, 4, 5], [0., 2., 2.], [0., 1.5, 3.]))]
    return {'schema': RESULT_SCHEMA, 'sample_count': 3, 'segments': [{'id': 2, 'rows': rows}],
            'algorithm_revision': ALGORITHM_REVISION, 'kernel_source_sha256': KERNEL_SOURCE_SHA256,
            'computational_only': True}


class SignalNumericalContractTests(unittest.TestCase):
    def test_hand_calculated_boundary_and_standardized_cusum(self):
        result = validate_kernel_result(canonical(manual_result()).encode(), manual_request())
        self.assertEqual([r['cusum_signal'] for r in result['segments'][0]['rows']], [False, False, True])
        self.assertFalse(any(r['ewma_signal'] for r in result['segments'][0]['rows']))

    def test_wrong_algorithm_source_metrics_flags_indices_or_extra_fields_fail(self):
        changes = [('algorithm_revision', 'other/1'), ('kernel_source_sha256', '0' * 64),
                   ('sample_count', 2), ('computational_only', False), ('extra', 'ignored')]
        for field, value in changes:
            result = manual_result()
            result[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_kernel_result(canonical(result).encode(), manual_request())
        for field, value in [('ewma', 1.), ('cusum_upper', 10.), ('cusum_signal', False),
                             ('sample_ordinal', 3), ('index', 99), ('segment_id', 3), ('ewma_signal', 0)]:
            result = manual_result()
            result['segments'][0]['rows'][2][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_kernel_result(canonical(result).encode(), manual_request())

    def test_duplicate_nonfinite_unbounded_or_reordered_output_fails(self):
        for raw in [b'{"schema":1,"schema":2}', b'{"x":NaN}', b'{"x":1e9999}', b' ' * (1024 * 1024 + 1)]:
            with self.subTest(raw=raw[:30]), self.assertRaises(ValueError):
                validate_kernel_result(raw, manual_request())
        result = manual_result()
        result['segments'][0]['rows'].reverse()
        with self.assertRaises(ValueError):
            validate_kernel_result(canonical(result).encode(), manual_request())

    def test_small_lambda_limits_match_independent_variance_recurrence(self):
        request = manual_request()
        weight = 1e-6
        request['policy'].update({'lambda': weight, 'l_factor': 3.})
        request['segments'][0].update(indices=[3, 4], values=[0., 0.])
        # Var[z_n]/sigma² = lambda² + (1-lambda)² Var[z_(n-1)]/sigma².
        variance = 0.
        rows = []
        for ordinal, index in enumerate([3, 4]):
            variance = weight * weight + (1 - weight) ** 2 * variance
            width = 3. * math.sqrt(variance)
            rows.append({'index': index, 'segment_id': 2, 'sample_ordinal': ordinal,
                         'ewma': 0., 'lcl': -width, 'ucl': width, 'ewma_signal': False,
                         'cusum_upper': 0., 'cusum_lower': 0., 'cusum_signal': False})
        result = manual_result()
        result.update(sample_count=2, segments=[{'id': 2, 'rows': rows}])
        validate_kernel_result(canonical(result).encode(), request)
        self.assertAlmostEqual(rows[0]['ucl'], 3e-6, places=18)


class SignalSampleSelectionTests(unittest.TestCase):
    def test_missing_quality_and_source_gap_reset_without_bridging(self):
        raw = recording([0, 1, None, 0, 1, 0], offsets=[0, 1, 2, 3, 4, 10])
        _, selection = select_samples(parsed(raw), health_policy(), 'fixture_x', 2, stamp(11))
        self.assertEqual([s['indices'] for s in selection['segments']], [[1, 2], [4, 5], [6]])
        self.assertEqual([s['chart_ready'] for s in selection['segments']], [True, True, False])
        self.assertEqual(selection['rows'][2]['excluded_reasons'], ['missing_value'])
        self.assertEqual(selection['segment_resets'][1]['reason'], 'previous_sample_excluded')
        self.assertEqual(selection['segment_resets'][2]['reason'], 'sample_gap_exceeded')
        self.assertEqual(selection['checks'][-1]['sample_indices'], [6])

    def test_range_and_slew_breaches_preserve_good_numeric_samples(self):
        policy = health_policy()
        policy['limits']['fixture_x'].update(max=1., max_abs_slew_per_s=.1)
        health, selection = select_samples(parsed(recording([0, 5, 5])), policy, 'fixture_x', 2, stamp(3))
        self.assertEqual(health['status'], 'threshold_breach')
        self.assertEqual(selection['segments'][0]['values'], [0., 5., 5.])
        self.assertTrue(all(row['eligible'] for row in selection['rows']))
        self.assertEqual(selection['checks'], [])

    def test_unrelated_channel_quality_and_limits_do_not_contaminate_selection(self):
        health, selection = select_samples(parsed(recording([0, 0, 0], extra=True), True),
                                           health_policy(True), 'fixture_x', 2, stamp(3))
        self.assertEqual(health['status'], 'unresolved')
        self.assertEqual(selection['checks'], [])
        self.assertEqual(selection['segments'][0]['indices'], [1, 2, 3])
        self.assertFalse(any(c.get('channel_id') == 'fixture_y' for c in selection['selected_health_checks']))

    def test_ros_or_unknown_clock_never_uses_fresh_receipt_as_source_time(self):
        for clock in ('ros_time', 'unknown'):
            _, selection = select_samples(parsed(recording([0, 0, 0], clock=clock)),
                                           health_policy(), 'fixture_x', 2, stamp(3))
            with self.subTest(clock=clock):
                self.assertEqual(selection['segments'], [])
                self.assertTrue(all(not r['eligible'] for r in selection['rows']))
                self.assertTrue(all(r['source_timestamp'] is not None for r in selection['rows']))

    def test_stale_future_duplicate_and_out_of_order_clocks_are_explicit(self):
        cases = [('stale_source_sample', recording([0, 0]), stamp(40)),
                 ('future_source_timestamp', recording([0, 0], offsets=[0, 4]), stamp(3)),
                 ('duplicate_source_timestamp', recording([0, 0], offsets=[0, 0]), stamp(1)),
                 ('out_of_order_source', recording([0, 0, 0, 0], offsets=[0, 2, 1, 3]), stamp(4))]
        for code, raw, now in cases:
            _, selection = select_samples(parsed(raw), health_policy(), 'fixture_x', 2, now)
            with self.subTest(code=code):
                self.assertIn(code, {c['code'] for c in selection['checks']})
                self.assertEqual([r['sample_index'] for r in selection['rows']], list(range(1, len(raw['samples']) + 1)))
        _, stale = select_samples(parsed(recording()), health_policy(), 'fixture_x', 2, stamp(40))
        self.assertIn('stale_capture_timestamp', {c['code'] for c in stale['checks']})

    def test_bad_unknown_quality_and_unknown_clock_policy_cannot_pass(self):
        _, selection = select_samples(parsed(recording([0, 0, 0], qualities=['bad', 'unknown', 'good'])),
                                       health_policy(), 'fixture_x', 2, stamp(3))
        self.assertEqual([r['eligible'] for r in selection['rows']], [False, False, True])
        self.assertIn('insufficient_segment_samples', {c['code'] for c in selection['checks']})
        for field in ('freshness_s', 'max_sample_gap_s'):
            policy = health_policy()
            policy[field] = None
            _, unknown = select_samples(parsed(recording()), policy, 'fixture_x', 2, stamp(3))
            with self.subTest(field=field):
                self.assertEqual(unknown['segments'], [])
                self.assertTrue(all(not row['eligible'] for row in unknown['rows']))

    def test_rewound_source_cannot_reenter_at_an_already_seen_timestamp(self):
        _, selection = select_samples(parsed(recording([0] * 5, offsets=[0, 2, 1, 2, 3])),
                                       health_policy(), 'fixture_x', 2, stamp(4))
        self.assertEqual([row['eligible'] for row in selection['rows']], [True, True, False, False, True])
        self.assertIn('duplicate_source_timestamp', selection['rows'][3]['excluded_reasons'])
        self.assertEqual([segment['indices'] for segment in selection['segments']], [[1, 2], [5]])

    def test_rejected_future_timestamp_does_not_poison_later_valid_segment(self):
        _, selection = select_samples(parsed(recording([0] * 4, offsets=[0, 100, 2, 3])),
                                       health_policy(), 'fixture_x', 2, stamp(4))
        self.assertEqual([row['eligible'] for row in selection['rows']], [True, False, True, True])
        self.assertEqual([segment['indices'] for segment in selection['segments']], [[1], [3, 4]])
        self.assertEqual(selection['segment_resets'][1]['reason'], 'previous_sample_excluded')


class SignalDriftHostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = Service(Path(self.temp.name) / 'signal.sqlite3')
        self.d = SignalDrift(self.s)
        self.s.signal_drift = self.d
        self.source = self.s.record('source', {'title': 'Synthetic declared phase-II fixture baseline', 'origin': 'local',
                                              'nature': 'synthetic', 'permitted_uses': ['research'],
                                              'content': 'Declared target=0mm sigma=1mm; synthetic only, no physical capability claim.'})
        self.primary = self.s.record('machine', {'name': 'Synthetic residual OEM press', 'manufacturer': 'Engel',
                                               'model': 'Unbound residual', 'controller_revision': 'original-oem/1',
                                               'nature': 'synthetic', 'processes': ['injection_moulding'], 'interfaces': []}, [self.source['id']])
        self.aux = self.s.record('machine', {'name': 'Synthetic secondary fixture', 'manufacturer': 'Unbound',
                                           'model': 'Recorded fixture', 'controller_revision': 'export-only/1',
                                           'nature': 'synthetic', 'processes': ['machining'], 'interfaces': []}, [self.source['id']])
        roster = self.s.record('retrofit_operator_roster', {'name': 'Two synthetic roles', 'source_ids': [self.source['id']],
                                                         'slots': [{'role': 'operator', 'assignee': None}, {'role': 'reviewer', 'assignee': None}]})
        self.retrofit_input = {'name': 'Synthetic auxiliary source plan', 'source_ids': [self.source['id']],
                              'primary_machine_id': self.primary['id'], 'primary_interface_id': None,
                              'primary_controller_policy': 'preserve_oem_controller', 'original_controller_revision': 'original-oem/1',
                              'auxiliary_machine_id': self.aux['id'], 'auxiliary_controller': 'linuxcnc',
                              'runtime_revision': None, 'robot_integration': 'none', 'roster_id': roster['id'],
                              'routes': {'equipment_binding': 'reviewer', 'sample_quality': 'operator', 'source_clock': 'reviewer',
                                         'limit_breach': 'operator', 'source_data': 'reviewer'},
                              'streams': [{'name': 'fixture', 'format': 'linuxcnc_status', 'channels': channels(), 'health_policy': health_policy()}]}
        self.retrofit = self.s.record('retrofit_plan', self.retrofit_input)
        self.input = {'name': 'Source-declared fixture X drift', 'retrofit_plan_id': self.retrofit['id'],
                      'stream': 'fixture', 'channel_id': 'fixture_x', 'unit': 'mm',
                      'baseline': {'target': 0., 'sigma': 1., 'basis': 'source_declared_phase_ii',
                                   'context': 'Synthetic fixture phase-II reference; not fitted to this recording.', 'source_ids': [self.source['id']]},
                      'chart': {'lambda': .2, 'l_factor': 3., 'k': .5, 'h': 4.},
                      'min_segment_samples': 2, 'source_ids': [self.source['id']]}
        self.plan = self.d.record('signal_drift_plan', self.input)

    def tearDown(self):
        self.temp.cleanup()

    def ingest(self, raw=None, plan=None):
        raw = recording() if raw is None else raw
        selected = self.retrofit if plan is None else plan
        blob = self.s.artifacts.put(canonical(raw).encode(), 'synthetic-signal-recording.json', 'application/json',
                                    [self.source['id']], {'nature': 'synthetic', 'permitted_uses': ['research']})
        return self.s.operate('ingest_auxiliary_recording', {'plan_id': selected['id'], 'stream': 'fixture', 'artifact_id': blob['id']})['record']

    def assess(self, raw=None, plan=None, as_of=None):
        sample = self.ingest(raw)
        return self.d.assess({'plan_id': (self.plan if plan is None else plan)['id'],
                              'recording_id': sample['id'], 'as_of': stamp(15) if as_of is None else as_of})['record']

    def test_declared_baseline_unit_chart_bounds_and_exact_fields(self):
        invalid = [{'unit': 'inch'}, {'channel_id': 'fixture_y'}, {'min_segment_samples': True},
                   {'min_segment_samples': 1}, {'min_segment_samples': 65}, {'executable': '/bin/sh'}]
        for changes in invalid:
            value = deepcopy(self.input)
            value.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.d.record('signal_drift_plan', value)
        for field, value in [('target', math.nan), ('target', 1e13), ('sigma', 0), ('sigma', 1e-13), ('sigma', 1e13),
                             ('basis', 'fit_current_recording'), ('context', ' '), ('source_ids', [])]:
            data = deepcopy(self.input)
            data['baseline'][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.d.record('signal_drift_plan', data)
        for field, value in [('lambda', 0), ('lambda', 1e-7), ('lambda', 2), ('l_factor', 0), ('h', 101), ('k', -.1), ('k', True)]:
            data = deepcopy(self.input)
            data['chart'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.d.record('signal_drift_plan', data)

    def test_unknown_baseline_is_retained_and_no_worker_or_data_fit_occurs(self):
        data = deepcopy(self.input)
        data['baseline'].update(target=None, sigma=None)
        plan = self.d.record('signal_drift_plan', data)
        with patch('polyforge.signal_drift.invoke_kernel', side_effect=AssertionError('Unknown baseline launched kernel')):
            record = self.assess(recording([40, 50]), plan)
        p = record['payload']
        self.assertEqual(p['status'], 'unresolved')
        self.assertIsNone(p['baseline']['target'])
        self.assertIsNone(p['baseline']['sigma'])
        self.assertFalse(p['baseline_fitted_to_assessed_data'])
        self.assertIsNone(p['request_artifact_id'])
        self.assertEqual(p['evaluated_sample_count'], 0)
        self.d.replay(record)

    def test_restricted_baseline_rights_are_checked_before_artifact_bytes(self):
        restricted = self.s.artifacts.put(b'Private reference', 'restricted-baseline.txt', 'text/plain', [],
                                         {'nature': 'reported', 'permitted_uses': ['display']})
        data = deepcopy(self.input)
        data['baseline']['source_ids'] = [restricted['id']]
        with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('Restricted source read')):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.d.record('signal_drift_plan', data)

    def test_wrong_plan_stream_or_machine_identity_rejected_before_source_read(self):
        other_input = deepcopy(self.retrofit_input)
        other_input['name'] = 'Other exact retrofit plan'
        other = self.s.record('retrofit_plan', other_input)
        sample = self.ingest(plan=other)
        with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('Mismatched recording read')):
            with self.assertRaisesRegex(ValueError, 'exact retrofit'):
                self.d.assess({'plan_id': self.plan['id'], 'recording_id': sample['id'], 'as_of': stamp(15)})
        changed = deepcopy(self.plan['payload'])
        changed['auxiliary_machine_id'] = self.primary['id']
        fake = self.s.ledger.append('signal_drift_plan', changed, self.plan['parents'])
        with self.assertRaisesRegex(ValueError, 'reproduce'):
            self.d.plan(fake['id'])

    def test_absent_worker_is_retained_unresolved_without_python_fallback(self):
        with patch.dict(os.environ, {'POLYFORGE_SIGNAL_WORKER': str(Path(self.temp.name) / 'absent-worker')}):
            record = self.assess()
        p = record['payload']
        self.assertEqual(p['status'], 'unresolved')
        self.assertIn('kernel_unavailable', p['reasons'])
        self.assertEqual(p['evaluated_sample_count'], 0)
        self.assertIsNotNone(p['request_artifact_id'])
        self.assertIsNone(p['result_artifact_id'])
        self.assertEqual(self.d.replay(record), p)

    def test_invalid_kernel_response_is_retained_as_unresolved_and_replayed(self):
        capture = {'binary': b'synthetic-test-double-only', 'stdout': b'{"schema": "forged"}',
                   'exit_code': 0, 'timed_out': False, 'failure_code': None}
        with patch('polyforge.signal_drift.invoke_kernel', return_value=capture):
            record = self.assess()
        self.assertEqual(record['payload']['status'], 'unresolved')
        self.assertIn('kernel_response_invalid', record['payload']['reasons'])
        self.assertEqual(self.s.artifacts.read(record['payload']['result_artifact_id']), capture['stdout'])
        self.d.replay(record)

    def test_ros_joint_state_clock_remains_unresolved_despite_fresh_capture(self):
        data = deepcopy(self.retrofit_input)
        data['robot_integration'] = 'ros2_telemetry_bridge'
        data['streams'][0]['format'] = 'ros2_joint_state'
        data['streams'][0]['channels'][0]['source_unit'] = 'm'
        retrofit = self.s.record('retrofit_plan', data)
        drift = deepcopy(self.input)
        drift['retrofit_plan_id'] = retrofit['id']
        drift = self.d.record('signal_drift_plan', drift)
        raw = {'schema': 'polyforge.auxiliary_recording/0.1', 'format': 'ros2_joint_state',
               'clock_domain': 'ros_time', 'samples': []}
        for second in (0, 1):
            raw['samples'].append({'captured_at': stamp(second), 'quality': {'X': 'good'},
                                   'message': {'header': {'stamp': {'sec': second, 'nanosec': 0}, 'frame_id': 'fixture'},
                                               'name': ['X'], 'position': [.001 * second], 'velocity': [], 'effort': []}})
        sample = self.ingest(raw, retrofit)
        with patch('polyforge.signal_drift.invoke_kernel', side_effect=AssertionError('ROS time used as a wall clock')):
            result = self.d.assess({'plan_id': drift['id'], 'recording_id': sample['id'], 'as_of': stamp(3)})['record']
        self.assertEqual(result['payload']['status'], 'unresolved')
        self.assertEqual(result['payload']['excluded_count'], 2)
        self.assertIn('source_clock_not_wall_time', result['payload']['reasons'])
        selected = json.loads(self.s.artifacts.read(result['payload']['selection_artifact_id']))
        self.assertEqual(selected['rows'][1]['reported_value'], 1.)
        self.assertEqual(selected['rows'][1]['source_timestamp'], {'sec': 1, 'nanosec': 0})
        self.d.replay(result)

    def test_more_than_kernel_segment_budget_is_explicit_hold_without_truncation(self):
        data = deepcopy(self.retrofit_input)
        data['streams'][0]['health_policy']['freshness_s'] = 86400.
        retrofit = self.s.record('retrofit_plan', data)
        drift = deepcopy(self.input)
        drift['retrofit_plan_id'] = retrofit['id']
        drift = self.d.record('signal_drift_plan', drift)
        sample = self.ingest(recording([0, 0, None] * 85), retrofit)
        with patch('polyforge.signal_drift.invoke_kernel', side_effect=AssertionError('Over-budget segments launched kernel')):
            result = self.d.assess({'plan_id': drift['id'], 'recording_id': sample['id'], 'as_of': stamp(255)})['record']
        p = result['payload']
        self.assertEqual(p['status'], 'unresolved')
        self.assertEqual(p['segment_count'], 85)
        self.assertEqual(p['sample_count'], 255)
        self.assertEqual(p['excluded_count'], 85)
        self.assertIn('kernel_segment_budget_exceeded', p['reasons'])
        self.assertEqual(p['evaluated_sample_count'], 0)
        self.assertIsNone(p['request_artifact_id'])
        self.d.replay(result)

    @unittest.skipUnless(WORKER.is_file(), 'Build the Rust signal worker for actual-binary integration')
    def test_actual_worker_known_drift_missing_sample_and_gap_singleton(self):
        raw = recording([0, 0, 2, 2, 2, 2, None, 0, 0, 0], offsets=[0, 1, 2, 3, 4, 5, 6, 7, 8, 14])
        before = self.s.ledger.get(self.plan['id'])['hash']
        with patch.dict(os.environ, {'POLYFORGE_SIGNAL_WORKER': str(WORKER)}):
            record = self.assess(raw)
        p = record['payload']
        self.assertEqual(p['status'], 'threshold_breach')
        self.assertGreater(p['signal_count'], 0)
        self.assertEqual(p['evaluated_sample_count'], 8)
        self.assertEqual(p['excluded_count'], 1)
        self.assertEqual(p['insufficient_sample_count'], 1)
        self.assertEqual([s['indices'] for s in p['segments']], [[1, 2, 3, 4, 5, 6], [8, 9], [10]])
        self.assertEqual([r['sample_ordinal'] for r in p['segments'][1]['rows']], [0, 1])
        self.assertEqual(p['segments'][1]['rows'][0]['cusum_upper'], 0)
        self.assertEqual(p['segments'][1]['rows'][0]['ewma'], 0)
        self.assertIn('missing_value', p['reasons'])
        self.assertIn('sample_gap_exceeded', p['reasons'])
        self.assertIn('insufficient_segment_samples', p['reasons'])
        self.assertEqual(self.s.ledger.get(self.plan['id'])['hash'], before)
        self.assertEqual(p['baseline']['target'], 0)
        self.assertEqual(p['baseline']['sigma'], 1)
        health = json.loads(self.s.artifacts.read(p['health_artifact_id']))
        self.assertFalse(any(c['status'] == 'breach' for c in health['checks']))
        binary = self.s.artifacts.read(p['kernel_binary_artifact_id'])
        self.assertEqual(hashlib.sha256(binary).hexdigest(), p['kernel_identity']['binary_sha256'])
        for key in ('controller_runtime_bound', 'motion_authorized', 'machine_write_enabled', 'physical_execution_authorized',
                    'physical_qualification_established', 'predictive_maintenance_established', 'process_capability_established'):
            self.assertFalse(p[key])
        self.assertEqual(self.s.state()['physical_observations'], 0)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    @unittest.skipUnless(WORKER.is_file(), 'Build the Rust signal worker for actual-binary integration')
    def test_actual_success_replays_without_current_worker_or_source_checkout(self):
        with patch.dict(os.environ, {'POLYFORGE_SIGNAL_WORKER': str(WORKER)}):
            record = self.assess()
        self.assertEqual(record['payload']['status'], 'within_declared_limits')
        with patch('polyforge.signal_drift.invoke_kernel', side_effect=AssertionError('Replay executed kernel')), \
                patch('polyforge.signal_drift.Path', side_effect=AssertionError('Replay opened source checkout')):
            self.assertEqual(self.d.replay(record), record['payload'])

    @unittest.skipUnless(WORKER.is_file(), 'Build the Rust signal worker for actual-binary integration')
    def test_forged_passing_summary_or_kernel_rows_cannot_be_replayed(self):
        with patch.dict(os.environ, {'POLYFORGE_SIGNAL_WORKER': str(WORKER)}):
            record = self.assess(recording([4, 4, 4]))
        self.assertEqual(record['payload']['status'], 'threshold_breach')
        payload = deepcopy(record['payload'])
        payload.update(status='within_declared_limits', checks=[], reasons=[], signal_count=0)
        fake = self.s.ledger.append('signal_drift_assessment', payload, record['parents'])
        with self.assertRaisesRegex(ValueError, 'reproduced'):
            self.d.replay(fake)
        payload = deepcopy(record['payload'])
        original = self.s.ledger.get(payload['result_artifact_id'])
        result = json.loads(self.s.artifacts.read(original['id']))
        result['segments'][0]['rows'][0]['ewma'] = 0.
        changed = self.s.artifacts.put(canonical(result).encode(), 'forged-kernel-result.json', 'application/json',
                                       original['parents'], {'nature': 'synthetic', 'permitted_uses': ['research']})
        payload.update(result_artifact_id=changed['id'], result_artifact_sha256=changed['payload']['sha256'])
        parents = [changed['id'] if key == original['id'] else key for key in record['parents']]
        fake = self.s.ledger.append('signal_drift_assessment', payload, parents)
        with self.assertRaisesRegex(ValueError, 'kernel identity|numerical|outcome'):
            self.d.replay(fake)

    @unittest.skipUnless(WORKER.is_file(), 'Build the Rust signal worker for actual-binary integration')
    def test_stripping_binary_identity_cannot_preserve_a_passing_result(self):
        with patch.dict(os.environ, {'POLYFORGE_SIGNAL_WORKER': str(WORKER)}):
            record = self.assess()
        payload = deepcopy(record['payload'])
        identity = deepcopy(payload['kernel_identity'])
        identity['binary_sha256'] = None
        original_identity = self.s.ledger.get(payload['kernel_identity_artifact_id'])
        changed = self.s.artifacts.put(canonical(identity).encode(), 'stripped-kernel-identity.json', 'application/json',
                                       original_identity['parents'], {'nature': 'synthetic', 'permitted_uses': ['research']})
        original_binary_id = payload['kernel_binary_artifact_id']
        payload.update(kernel_identity=identity, kernel_identity_artifact_id=changed['id'],
                       kernel_identity_artifact_sha256=changed['payload']['sha256'],
                       kernel_binary_artifact_id=None, kernel_binary_artifact_sha256=None)
        parents = [changed['id'] if key == original_identity['id'] else key for key in record['parents'] if key != original_binary_id]
        fake = self.s.ledger.append('signal_drift_assessment', payload, parents)
        with self.assertRaisesRegex(ValueError, 'identity|outcome|reproduced'):
            self.d.replay(fake)

    @unittest.skipUnless(WORKER.is_file(), 'Build the Rust signal worker for actual-binary integration')
    def test_unrelated_channel_unknowns_do_not_block_actual_stable_chart(self):
        data = deepcopy(self.retrofit_input)
        data['streams'][0].update(channels=channels(True), health_policy=health_policy(True))
        plan = self.s.record('retrofit_plan', data)
        drift = deepcopy(self.input)
        drift['retrofit_plan_id'] = plan['id']
        drift = self.d.record('signal_drift_plan', drift)
        sample = self.ingest(recording([0, 0, 0], extra=True), plan)
        with patch.dict(os.environ, {'POLYFORGE_SIGNAL_WORKER': str(WORKER)}):
            result = self.d.assess({'plan_id': drift['id'], 'recording_id': sample['id'], 'as_of': stamp(3)})['result']
        self.assertEqual(result['status'], 'within_declared_limits')
        health = json.loads(self.s.artifacts.read(result['health_artifact_id']))
        self.assertEqual(health['status'], 'unresolved')
        self.assertEqual(result['excluded_count'], 0)
        self.assertEqual(result['evaluated_sample_count'], 3)


if __name__ == '__main__':
    unittest.main()
