"""Source/clock/scope and original-artifact contracts for dynamics extensions."""
from copy import deepcopy
from pathlib import Path
from io import BytesIO
import hashlib
import json
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

from polyforge.ledger import canonical
from polyforge.measurement_dynamics import FLAGS, INPUT_SCHEMA, MeasurementDynamics
from polyforge.service import Service
from tests.test_measurement_dynamics_math import state_model, sensor_model


STAMP = '2026-10-29T12:00:00+00:00'
AS_OF = '2026-10-29T12:01:00+00:00'


def axis(identity, unit='mm', quantity='length'):
    return {'axis_id': identity, 'unit': unit, 'quantity': quantity}


class MeasurementDynamicsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.temp.name) / 'dynamics.sqlite3')
        self.domain = MeasurementDynamics(self.service)
        self.source = self.service.record('source', {'title': 'Declared software controls',
            'content': 'Synthetic linear and temporal model assumptions, not plant observations.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research']})
        self.material = self.service.record('material', {'name': 'Fictional outdoor housing', 'family': 'ASA'})
        self.scope = {'material_id': self.material['id'], 'grade_id': None, 'formulation_id': None,
            'lot_id': None, 'machine_id': None, 'work_order_id': None, 'specimen_id': None}

    def tearDown(self):
        self.temp.cleanup()

    def declaration(self, profile='causal_fir'):
        if profile == 'causal_fir':
            inputs, outputs = [axis('width')], [axis('filtered_width')]
            parameters = {'weights': [.5, .5], 'sample_interval_s': 1., 'time_tolerance_s': 0.}
        elif profile == 'linear_gaussian_state':
            inputs, outputs = [axis('observed_width')], [axis('estimated_width')]
            parameters = state_model()
            parameters.pop('initial_time_s')
            parameters['initial_timestamp'] = STAMP
        else:
            inputs = [axis('position'), axis('velocity', 'mm/s', 'velocity')]
            outputs = [axis('position_gauge'), axis('velocity_gauge', 'mm/s', 'velocity')]
            parameters = dict(sensor_model(), model_scope='declared_linear')
        return {'name': 'Source-bound ' + profile, 'profile': profile,
            'input_axes': inputs, 'output_axes': outputs, 'parameters': parameters,
            'scope': deepcopy(self.scope), 'method_revision': 'synthetic-dynamics/1',
            'frame_id': 'synthetic_fixture', 'reference_state': 'conditioned_23C',
            'source_ids': [self.source['id']]}

    def plan(self, profile='causal_fir', **updates):
        p = self.declaration(profile)
        p.update(updates)
        return self.domain.record('measurement_dynamics_plan', p)

    def document(self, plan):
        p = plan['payload']
        if p['profile'] == 'causal_fir':
            values, seconds = [[10.], [12.], [14.]], [0, 1, 2]
        elif p['profile'] == 'linear_gaussian_state':
            values, seconds = [[2.], [2.]], [1, 2]
        else:
            values, seconds = [[0., 0.]], [0]
        contexts = [{'quality': 'good', 'semantics': 'declared',
                     'calibration_status': 'not_applicable', 'calibration_ref': None}
                    for _ in p['input_axes']]
        result = {'schema': INPUT_SCHEMA, 'plan_id': plan['id'], 'plan_hash': plan['hash'],
            'scope': deepcopy(p['scope']), 'method_revision': p['method_revision'],
            'frame_id': p['frame_id'], 'reference_state': p['reference_state'],
            'axis_ids': [a['axis_id'] for a in p['input_axes']], 'units': [a['unit'] for a in p['input_axes']],
            'frames': [{'sample_id': 'sample_' + str(i),
                'source_timestamp': f'2026-10-29T12:00:{second:02d}+00:00',
                'capture_timestamp': f'2026-10-29T12:00:{second:02d}+00:00',
                'values': value, 'axis_context': deepcopy(contexts)}
                for i, (value, second) in enumerate(zip(values, seconds))]}
        if p['profile'] == 'causal_fir':
            result.update(joint_covariance=[[1., .8, .8], [.8, 1., .8], [.8, .8, 1.]],
                          covariance_basis='full_joint_temporal_source_declared')
        else:
            result['noise_assumption'] = p['parameters']['noise_assumption']
        return result

    def artifact(self, plan, document=None, raw=None, parents=None, uses=None):
        return self.service.artifacts.put(raw if raw is not None else canonical(
            self.document(plan) if document is None else document).encode(), 'dynamics-input.json',
            'application/json', [self.source['id'], plan['id']] if parents is None else parents,
            {'nature': 'synthetic', 'capture_channel': 'synthetic_generator',
             'permitted_uses': ['research'] if uses is None else uses})

    def analyze(self, plan, document=None, artifact=None):
        operations = {'causal_fir': 'analyze_temporal_measurements',
            'linear_gaussian_state': 'estimate_linear_state', 'linear_observability': 'assess_sensor_observability'}
        blob = artifact or self.artifact(plan, document)
        return self.domain.operate(operations[plan['payload']['profile']],
            {'plan_id': plan['id'], 'artifact_id': blob['id'], 'as_of': AS_OF})

    def test_temporal_originals_shared_uncertainty_and_replay_remain_bound(self):
        plan = self.plan()
        original = self.document(plan)
        raw = ('  ' + canonical(original)).encode()
        blob = self.artifact(plan, raw=raw)
        answer = self.analyze(plan, artifact=blob)
        p = answer['result']
        self.assertEqual(p['status'], 'computed')
        self.assertEqual(p['frames'][1]['support_sample_ids'], ['sample_0', 'sample_1'])
        self.assertEqual(p['frames'][1]['values'], [11.])
        self.assertAlmostEqual(p['frames'][1]['covariance'][0][0], .9)
        self.assertAlmostEqual(p['joint_output_covariance'][0][1], .85)
        self.assertEqual(p['original_input'], original)
        self.assertEqual(self.service.artifacts.read(blob['id']), raw)
        self.assertEqual(p['scope']['grade_id'], None)
        before = deepcopy(answer['record'])
        proof = self.domain.operate('verify_measurement_dynamics', {'analysis_id': before['id']})
        self.assertEqual(proof['result']['status'], 'verified_computation')
        self.assertEqual(self.service.ledger.get(before['id']), before)
        self.assertTrue(self.service.ledger.verify_chain()['valid'])
        for result in (p, proof['result']):
            self.assertEqual(result['qualification'], 'NOT_QUALIFIED')
            self.assertTrue(all(result[key] is False for key in FLAGS))

    def test_actual_state_and_observability_controls_recompute(self):
        for profile in ('linear_gaussian_state', 'linear_observability'):
            with self.subTest(profile=profile):
                answer = self.analyze(self.plan(profile))
                self.assertEqual(answer['result']['status'], 'computed')
                if profile == 'linear_gaussian_state':
                    self.assertAlmostEqual(answer['result']['final_mean'][0], 4 / 3)
                    self.assertAlmostEqual(answer['result']['final_covariance'][0][0], 1 / 3)
                else:
                    self.assertEqual(answer['result']['selected_sensor_ids'], ['position_gauge'])
                    self.assertEqual(answer['result']['rank'], 2)
                self.assertEqual(self.domain.operate('verify_measurement_dynamics',
                    {'analysis_id': answer['record']['id']})['result']['status'], 'verified_computation')

    def test_unverified_calibration_is_excluded_without_zero_substitution(self):
        plan = self.plan('linear_gaussian_state')
        original = self.document(plan)
        original['frames'][0]['axis_context'][0].update(semantics='measured', calibration_status='unverified')
        result = self.analyze(plan, original)['result']
        self.assertFalse(result['context_complete'])
        self.assertEqual(result['frames'][0]['status'], 'prediction_only_missing_measurements')
        self.assertEqual(result['frames'][0]['selected_measurement_indices'], [])
        self.assertEqual(result['original_input']['frames'][0]['values'], [2.])
        self.assertEqual(result['frames'][1]['mean'], [1.])

    def test_unknown_temporal_covariance_and_clock_gaps_remain_explicit(self):
        plan = self.plan()
        original = self.document(plan)
        original.update(joint_covariance=None, covariance_basis='unknown')
        original['frames'][2]['source_timestamp'] = '2026-10-29T12:00:04+00:00'
        original['frames'][2]['capture_timestamp'] = '2026-10-29T12:00:04+00:00'
        result = self.analyze(plan, original)['result']
        self.assertIsNone(result['joint_output_covariance'])
        self.assertEqual(result['frames'][1]['values'], [11.])
        self.assertEqual(result['frames'][2]['status'], 'insufficient_support')
        self.assertEqual(result['frames'][2]['support_sample_ids'], [])

    def test_purpose_restriction_is_checked_before_original_bytes(self):
        plan = self.plan()
        blob = self.artifact(plan, uses=['internal_only'])
        before = self.service.ledger.list()
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Forbidden read')) as read:
            with self.assertRaises(ValueError):
                self.analyze(plan, artifact=blob)
            read.assert_not_called()
        self.assertEqual(self.service.ledger.list(), before)

    def test_known_source_scope_conflict_is_checked_before_original_bytes(self):
        plan = self.plan()
        other = self.service.record('material', {'name': 'Another material', 'family': 'PP'})
        source = self.service.record('source', {'title': 'Conflicting context', 'content': 'Different material scope.', 'origin': 'local',
            'nature': 'synthetic', 'permitted_uses': ['research'], 'material_id': other['id']})
        blob = self.artifact(plan, parents=[source['id']])
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Conflicting read')) as read:
            with self.assertRaisesRegex(ValueError, 'material'):
                self.analyze(plan, artifact=blob)
            read.assert_not_called()

    def test_corrupt_source_and_plan_records_are_rejected_before_bytes(self):
        for which in ('source', 'plan'):
            with self.subTest(which=which):
                plan = self.plan()
                blob = self.artifact(plan)
                target = self.source if which == 'source' else plan
                with self.service.ledger.connect() as db:
                    db.execute('UPDATE records SET created_at=? WHERE id=?',
                               ('2000-01-01T00:00:00+00:00', target['id']))
                try:
                    with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Corrupt read')) as read:
                        with self.assertRaisesRegex(ValueError, 'hash'):
                            self.analyze(plan, artifact=blob)
                        read.assert_not_called()
                finally:
                    with self.service.ledger.connect() as db:
                        db.execute('UPDATE records SET created_at=? WHERE id=?', (target['created_at'], target['id']))

    def test_rehashed_forged_values_flags_or_clock_context_cannot_verify(self):
        answer = self.analyze(self.plan())['record']
        for mutate in (lambda p: p['frames'][1].update(values=[999.]),
                       lambda p: p.update(physical_qualification_established=True),
                       lambda p: p.update(context_complete=False)):
            with self.subTest(mutate=mutate):
                payload = deepcopy(answer['payload'])
                mutate(payload)
                forged = self.service.ledger.append(answer['kind'], payload, answer['parents'])
                before = self.service.ledger.list()
                with self.assertRaisesRegex(ValueError, 'recomputation'):
                    self.domain.operate('verify_measurement_dynamics', {'analysis_id': forged['id']})
                self.assertEqual(self.service.ledger.list(), before)

    def test_wrong_plan_scope_axis_order_or_noise_assumption_are_rejected(self):
        for profile in ('causal_fir', 'linear_gaussian_state', 'linear_observability'):
            plan = self.plan(profile)
            for field, value in [('plan_hash', '0' * 64), ('reference_state', 'hot_ejection'),
                                 ('units', ['incorrect'] * len(plan['payload']['input_axes']))]:
                with self.subTest(profile=profile, field=field):
                    original = self.document(plan)
                    original[field] = value
                    with self.assertRaises(ValueError):
                        self.analyze(plan, original)
            if profile != 'causal_fir':
                original = self.document(plan)
                original['noise_assumption'] = 'inferred_independence'
                with self.assertRaises(ValueError):
                    self.analyze(plan, original)

    def test_calibration_reference_and_ancestry_stay_in_result_lineage(self):
        plan = self.plan()
        calibration = self.service.record('source', {'title': 'Source-declared calibration', 'content': 'Declared calibration, not authenticated.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'scope': deepcopy(self.scope)})
        original = self.document(plan)
        for frame in original['frames']:
            frame['axis_context'][0].update(semantics='measured', calibration_status='documented',
                                           calibration_ref=calibration['id'])
        answer = self.analyze(plan, original)
        self.assertTrue(answer['result']['context_complete'])
        self.assertIn(calibration['id'], answer['record']['parents'])
        self.assertFalse(answer['result']['source_authenticity_established'])

    def test_missing_future_and_out_of_order_clocks_are_not_normalized_away(self):
        plan = self.plan()
        original = self.document(plan)
        original['frames'][1]['capture_timestamp'] = None
        result = self.analyze(plan, original)['result']
        self.assertFalse(result['context_complete'])
        self.assertIsNone(result['frames'][1]['values'][0])
        original = self.document(plan)
        original['frames'][1]['source_timestamp'] = original['frames'][0]['source_timestamp']
        with self.assertRaisesRegex(ValueError, 'increasing'):
            self.analyze(plan, original)

    def test_strict_bounded_json_and_sample_ids_are_enforced(self):
        plan = self.plan()
        for raw in (b'{"schema":1,"schema":2}', b'{"v":1e-9999}', b'{"v":NaN}', b'\xff', b' ' * (1024 * 1024 + 1)):
            with self.subTest(raw=raw[:30]), self.assertRaises(ValueError):
                self.analyze(plan, artifact=self.artifact(plan, raw=raw))
        for changes in ({'sample_id': 'bad id'}, {'sample_id': 'sample_0'}, {'values': [True]}):
            original = self.document(plan)
            original['frames'][1].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.analyze(plan, original)

    def test_long_capture_span_does_not_erase_a_microsecond_cadence_error(self):
        plan = self.plan()
        original = self.document(plan)
        original['frames'][0]['source_timestamp'] = '1000-01-01T00:00:00+00:00'
        original['frames'][0]['capture_timestamp'] = '1000-01-01T00:00:00+00:00'
        original['frames'][2]['source_timestamp'] = '2026-10-29T12:00:02.000001+00:00'
        original['frames'][2]['capture_timestamp'] = '2026-10-29T12:00:02.000001+00:00'
        result = self.analyze(plan, original)['result']
        self.assertEqual(result['frames'][1]['status'], 'insufficient_support')
        self.assertEqual(result['frames'][2]['status'], 'insufficient_support')
        self.assertTrue(result['frames'][2]['gap_before'])

    def test_six_stage_public_program_and_portable_package_preserve_all_outputs(self):
        from polyforge.measurement_dynamics_demo import seed_measurement_dynamics
        from polyforge.server import make_server
        with tempfile.TemporaryDirectory() as directory:
            server = make_server(Path(directory) / 'public.db', port=0)
            try:
                service = server.service
                ids = seed_measurement_dynamics(service)
                before = {r['id']: r['hash'] for r in service.ledger.list()}
                self.assertFalse(seed_measurement_dynamics(service)['created'])
                self.assertEqual(before, {r['id']: r['hash'] for r in service.ledger.list()})
                compiled = service.operate('compile_computational_program', {'program_id': ids['program_id']})['result']
                self.assertEqual(compiled['status'], 'ready', compiled['diagnostics'])
                run = server.workflows.submit(compiled['workflow_plan_id'])
                deadline = time.monotonic() + 30
                while run['status'] not in {'succeeded', 'failed', 'cancelled', 'interrupted'}:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.01)
                    run = server.workflows.get(run['id'])
                self.assertEqual(run['status'], 'succeeded', run)
                self.assertEqual(len(run['nodes']), 12)
                package = service.operate('export_material_package',
                    {'record_id': run['latest_event_id'], 'requested_use': 'research'})['result']
                with zipfile.ZipFile(BytesIO(service.artifacts.read(package['package_artifact_id']))) as archive:
                    manifest = json.loads(archive.read('manifest.json'))
                    included = {r['id'] for r in manifest['records']}
                    self.assertTrue({n['result_record_id'] for n in run['nodes'].values()} <= included)
                    self.assertTrue({x['artifact_id'] for x in ids['cases'].values()} <= included)
                    for item in manifest['files']:
                        self.assertEqual(hashlib.sha256(archive.read(item['path'])).hexdigest(), item['sha256'])
                self.assertTrue(service.ledger.verify_chain()['valid'])
                self.assertEqual(service.state()['physical_observations'], 0)
                self.assertTrue(all(service.ledger.get(k)['hash'] == v for k, v in before.items()))
            finally:
                server.server_close()


if __name__ == '__main__':
    unittest.main()
