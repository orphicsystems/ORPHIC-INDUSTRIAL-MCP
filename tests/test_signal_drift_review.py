"""Independent regressions for source-gap routing and retained process outcomes.

These use actual Service records and the configured Rust binary. The baseline,
expected CUSUM values and source gaps are declared independently of the host's
implementation or its test fixtures.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.ledger import canonical
from polyforge.service import Service


ROOT = Path(__file__).resolve().parents[1]
WORKER = Path(os.environ.get('POLYFORGE_SIGNAL_WORKER') or
              ROOT / 'runner/target/debug/polyforge-signal-worker')
REFERENCE_TIME = datetime(2026, 10, 29, 12, tzinfo=timezone.utc)


def timestamp(seconds):
    return (REFERENCE_TIME + timedelta(seconds=seconds)).isoformat()


@unittest.skipUnless(WORKER.is_file(), 'Build the Rust signal worker for independent integration review')
class SignalDriftIndependentReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.s = Service(Path(temporary.name) / 'independent-review.sqlite3')
        environment = patch.dict(os.environ, {'POLYFORGE_SIGNAL_WORKER': str(WORKER.resolve())})
        environment.start()
        self.addCleanup(environment.stop)
        self.source = self.s.record('source', {
            'title': 'Independent synthetic review reference', 'origin': 'local',
            'nature': 'synthetic', 'permitted_uses': ['research'],
            'content': 'Declared reference target0mm, sigma1mm. No measured baseline or machine runtime.',
        })
        primary = self.s.record('machine', {
            'name': 'Review primary OEM press', 'manufacturer': 'Engel', 'model': 'Unbound',
            'controller_revision': 'original-oem/1', 'nature': 'synthetic',
            'processes': ['injection_moulding'], 'interfaces': [],
        }, [self.source['id']])
        auxiliary = self.s.record('machine', {
            'name': 'Review secondary fixture', 'manufacturer': 'Unbound', 'model': 'Export-only',
            'controller_revision': 'recording/1', 'nature': 'synthetic',
            'processes': ['machining'], 'interfaces': [],
        }, [self.source['id']])
        roster = self.s.record('retrofit_operator_roster', {
            'name': 'Independent internal role assignment', 'source_ids': [self.source['id']],
            'slots': [{'role': 'operator', 'assignee': None}, {'role': 'reviewer', 'assignee': None}],
        })
        self.retrofit = self.s.record('retrofit_plan', {
            'name': 'Independent recorded auxiliary plan', 'source_ids': [self.source['id']],
            'primary_machine_id': primary['id'], 'primary_interface_id': None,
            'primary_controller_policy': 'preserve_oem_controller',
            'original_controller_revision': 'original-oem/1', 'auxiliary_machine_id': auxiliary['id'],
            'auxiliary_controller': 'linuxcnc', 'runtime_revision': None, 'robot_integration': 'none',
            'roster_id': roster['id'],
            'routes': {'equipment_binding': 'reviewer', 'sample_quality': 'reviewer',
                       'source_clock': 'reviewer', 'limit_breach': 'operator', 'source_data': 'reviewer'},
            'streams': [{'name': 'fixture', 'format': 'linuxcnc_status',
                         'channels': [{'channel_id': 'x_position', 'source_name': 'X',
                                       'joint_type': 'prismatic', 'source_unit': 'mm', 'unit': 'mm'}],
                         'health_policy': {'freshness_s': 60., 'max_sample_gap_s': 2.,
                                           'limits': {'x_position': {'min': -100., 'max': 100.,
                                                                     'max_abs_slew_per_s': 100.}}}}],
        })
        self.monitor = self.s.record('signal_drift_plan', {
            'name': 'Independent fixed reference', 'retrofit_plan_id': self.retrofit['id'],
            'stream': 'fixture', 'channel_id': 'x_position', 'unit': 'mm',
            'baseline': {'target': 0., 'sigma': 1., 'basis': 'source_declared_phase_ii',
                         'context': 'Separate synthetic reference; never fitted to the assessed positions.',
                         'source_ids': [self.source['id']]},
            'chart': {'lambda': .2, 'l_factor': 3., 'k': .5, 'h': 4.},
            'min_segment_samples': 2, 'source_ids': [self.source['id']],
        })
        self.plan_assessment = self.s.operate('assess_retrofit_plan', {
            'plan_id': self.retrofit['id'],
        })['record']

    def ingest(self, values, offsets):
        raw = {'schema': 'polyforge.auxiliary_recording/0.1', 'format': 'linuxcnc_status',
               'clock_domain': 'system_time', 'samples': [
                   {'captured_at': timestamp(offset + .1), 'source_timestamp': timestamp(offset),
                    'positions': {'X': value}, 'quality': {'X': 'good'}}
                   for value, offset in zip(values, offsets)
               ]}
        artifact = self.s.artifacts.put(
            canonical(raw).encode(), 'independent-review-recording.json', 'application/json',
            [self.source['id']], {'nature': 'synthetic', 'permitted_uses': ['research']})
        return self.s.operate('ingest_auxiliary_recording', {
            'plan_id': self.retrofit['id'], 'stream': 'fixture', 'artifact_id': artifact['id'],
        })['record']

    def assess(self, recording):
        return self.s.operate('assess_signal_drift', {
            'plan_id': self.monitor['id'], 'recording_id': recording['id'], 'as_of': timestamp(15),
        })['record']

    def healthy_record(self):
        separate = self.ingest([0., 0., 0.], [10, 11, 12])
        return self.s.operate('analyze_auxiliary_health', {
            'recording_id': separate['id'], 'as_of': timestamp(15),
        })['record']

    def route(self, drift, health):
        return self.s.operate('route_retrofit_exceptions', {
            'plan_assessment_id': self.plan_assessment['id'], 'health_ids': [health['id']],
            'signal_assessment_ids': [drift['id']], 'as_of': timestamp(15),
        })['record']

    def test_source_gap_remains_in_exception_queue_beside_a_drift_breach(self):
        # Both independently resetting segments contain enough good samples.
        # Therefore the gap is unresolved context without excluded/short rows.
        original = self.ingest([3., 3., 3., 3., 3., 3.], [0, 1, 2, 10, 11, 12])
        baseline_hash = self.monitor['hash']
        drift = self.assess(original)
        payload = drift['payload']
        self.assertEqual(payload['status'], 'threshold_breach')
        self.assertEqual(payload['excluded_count'], 0)
        self.assertEqual(payload['insufficient_sample_count'], 0)
        self.assertEqual(payload['signal_count'], 4)
        self.assertIn('sample_gap_exceeded', payload['reasons'])
        self.assertEqual([segment['indices'] for segment in payload['segments']], [[1, 2, 3], [4, 5, 6]])
        for segment in payload['segments']:
            self.assertEqual([row['cusum_upper'] for row in segment['rows']], [2.5, 5., 7.5])
            self.assertAlmostEqual(segment['rows'][0]['ewma'], .6)
            self.assertEqual(segment['rows'][0]['sample_ordinal'], 0)
        self.assertEqual(self.s.ledger.get(self.monitor['id'])['hash'], baseline_hash)
        # Same stream, same plan, same review time, different healthy recording.
        # Its checks cannot stand in for the gap in this drift's own source.
        health = self.healthy_record()
        self.assertEqual(health['payload']['status'], 'within_declared_limits')
        report = self.route(drift, health)
        cases = [case for case in report['payload']['cases'] if case['origin_record_id'] == drift['id']]
        self.assertEqual({case['code'] for case in cases},
                         {'statistical_signal_drift', 'signal_drift_unresolved_samples'})
        self.assertTrue(all(not case['notification_sent'] and not case['machine_action_authorized']
                            for case in cases))
        self.assertEqual(report['payload']['status'], 'review_required')
        self.assertEqual(self.s.state()['physical_observations'], 0)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_replay_and_routing_reject_success_with_a_contradictory_timeout(self):
        original = self.ingest([0., 0., 0.], [10, 11, 12])
        genuine = self.assess(original)
        self.assertEqual(genuine['payload']['status'], 'within_declared_limits')
        self.assertEqual(genuine['payload']['kernel_identity']['status'], 'validated')
        payload = deepcopy(genuine['payload'])
        old_identity = self.s.ledger.get(payload['kernel_identity_artifact_id'])
        identity = json.loads(self.s.artifacts.read(old_identity['id']))
        identity['timed_out'] = True
        replacement = self.s.artifacts.put(
            canonical(identity).encode(), 'contradictory-review-identity.json', 'application/json',
            old_identity['parents'], {'nature': 'synthetic', 'permitted_uses': ['research']})
        payload.update(kernel_identity=identity, kernel_identity_artifact_id=replacement['id'],
                       kernel_identity_artifact_sha256=replacement['payload']['sha256'])
        parents = [replacement['id'] if key == old_identity['id'] else key for key in genuine['parents']]
        forged = self.s.ledger.append('signal_drift_assessment', payload, parents)
        # Binary bytes, request and numerical rows all remain genuine; only the
        # process outcome contradicts the claimed successful assessment.
        self.assertEqual(payload['kernel_binary_artifact_id'], genuine['payload']['kernel_binary_artifact_id'])
        self.assertEqual(payload['result_artifact_id'], genuine['payload']['result_artifact_id'])
        with self.assertRaisesRegex(ValueError, 'identity|outcome'):
            self.s.signal_drift.replay(forged['id'])
        health = self.healthy_record()
        before = len(self.s.ledger.list('retrofit_exception_report'))
        with self.assertRaisesRegex(ValueError, 'identity|outcome'):
            self.route(forged, health)
        self.assertEqual(len(self.s.ledger.list('retrofit_exception_report')), before)
        self.assertEqual(self.s.signal_drift.replay(genuine['id']), genuine['payload'])


if __name__ == '__main__':
    unittest.main()
