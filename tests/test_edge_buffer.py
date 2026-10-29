"""Durable offline packets and atomic central replay without equipment I/O."""
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import sqlite3
import unittest
from unittest.mock import patch

from polyforge.edge_buffer import EdgeBuffer, EdgeOutbox
from polyforge.manufacturing_demo import seed_manufacturing
from polyforge.service import Service


def stamp(offset=0):
    return (datetime.now(timezone.utc)+timedelta(seconds=offset)).isoformat()


def offline_packet(**changes):
    packet = {'schema': 'polyforge.edge_gateway_packet/0.1', 'session_id': 'session:offline',
              'interface_id': 'interface:offline', 'interface_hash': 'a'*64,
              'captured_at': stamp(), 'rows': [{'cycle_number': 9, 'started_at': stamp(-1),
                                             'status': 'completed', 'PackPressure': 450.}]}
    packet.update(changes)
    return json.dumps(packet, indent=2).encode()


class EdgeOutboxTests(unittest.TestCase):
    def test_offline_packet_bytes_and_identity_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'offline.sqlite3'
            raw = offline_packet()
            EdgeOutbox(path).enqueue(raw, 'message-1', 'session:offline', 'a'*64)
            stored = EdgeOutbox(path).get('message-1')
            self.assertEqual(stored['raw_bytes'], raw)
            self.assertEqual(stored['packet_sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(stored['state'], 'pending')

    def test_message_id_reuse_requires_exact_original_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EdgeOutbox(Path(directory)/'offline.sqlite3')
            raw = offline_packet()
            queue.enqueue(raw, 'same-id', 'session:offline', 'a'*64)
            queue.enqueue(raw, 'same-id', 'session:offline', 'a'*64)
            with self.assertRaisesRegex(ValueError, 'conflict'):
                queue.enqueue(offline_packet(rows=[]), 'same-id', 'session:offline', 'a'*64)

    def test_capacity_is_bounded_without_evicting_original_packet(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EdgeOutbox(Path(directory)/'offline.sqlite3', max_messages=1)
            raw = offline_packet()
            queue.enqueue(raw, 'first', 'session:offline', 'a'*64)
            with self.assertRaisesRegex(ValueError, 'capacity'):
                queue.enqueue(raw, 'second', 'session:offline', 'a'*64)
            self.assertEqual(queue.get('first')['raw_bytes'], raw)
            self.assertEqual(len(queue.pending()), 1)

    def test_invalid_shape_duplicate_keys_and_sensitive_fields_are_not_queued(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EdgeOutbox(Path(directory)/'offline.sqlite3')
            for raw in (b'{"schema":"a","schema":"b"}', b'{',
                        offline_packet(password='never-retain-this'), offline_packet(rows=[]),
                        offline_packet(captured_at=stamp(3600)), offline_packet(captured_at=stamp(-367*86400))):
                with self.subTest(raw=raw[:60]), self.assertRaises(ValueError):
                    queue.enqueue(raw, 'invalid', 'session:offline', 'a'*64)
            self.assertEqual(queue.pending(), [])

    def test_overflowing_numbers_and_invalid_quality_types_are_rejected_as_input_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EdgeOutbox(Path(directory)/'offline.sqlite3')
            for sample in ({'quality': []}, {'calibration_status': {}}, {'status_code': True}):
                packet = json.loads(offline_packet())
                packet['rows'][0]['signal_metadata'] = {'PackPressure': sample}
                with self.subTest(sample=sample), self.assertRaises(ValueError):
                    queue.enqueue(json.dumps(packet).encode(), 'invalid', 'session:offline', 'a'*64)
            for value in (10**1000, float('inf')):
                packet = json.loads(offline_packet())
                packet['rows'][0]['PackPressure'] = value
                with self.subTest(value_type=type(value).__name__), self.assertRaises(ValueError):
                    queue.enqueue(json.dumps(packet).encode(), 'invalid', 'session:offline', 'a'*64)

    def test_wrong_declared_session_or_interface_is_not_queued(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = EdgeOutbox(Path(directory)/'offline.sqlite3')
            for session, fingerprint in (('other-session', 'a'*64), ('session:offline', 'b'*64)):
                with self.subTest(session=session), self.assertRaisesRegex(ValueError, 'binding'):
                    queue.enqueue(offline_packet(), 'm', session, fingerprint)

    def test_local_sqlite_corruption_is_detected_before_forwarding(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'offline.sqlite3'
            queue = EdgeOutbox(path)
            raw = offline_packet()
            queue.enqueue(raw, 'corrupt', 'session:offline', 'a'*64)
            with sqlite3.connect(path) as db:
                db.execute('UPDATE edge_outbox SET raw=? WHERE message_id=?', (raw.replace(b'450.0', b'451.0'), 'corrupt'))
            calls = []
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                queue.forward_one(lambda message: calls.append(message))
            self.assertEqual(calls, [])


class EdgeBufferTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/'ledger.sqlite3'
        self.service = Service(self.path)
        self.ids = seed_manufacturing(self.service)
        self.gateway = self.service.gateway
        self.edge = EdgeBuffer(self.service)
        self.signal = self.gateway.record('signal_definition', {
            'machine_id': self.ids['machine_id'], 'name': 'Machine pressure export', 'parameter': 'pack_pressure',
            'quantity_kind': 'pressure', 'unit': 'bar', 'location': 'Machine reported export, not a cavity sensor',
            'semantics': 'machine_reported_actual', 'sample_interval_ms': 1000,
            'calibration_status': 'not_applicable'})
        self.interface = self.gateway.record('interface_capability', {
            'machine_id': self.ids['machine_id'], 'protocol': 'euromap63_file', 'mode': 'read_only',
            'source_kind': 'simulator', 'source_mappings': {'PackPressure': self.signal['id']}})
        self.session = self.new_session(self.interface)
        self.initial_cycles = len(self.service.ledger.list('cycle'))

    def tearDown(self):
        self.temp.cleanup()

    def new_session(self, interface, started_at=None):
        return self.gateway.record('acquisition_session', {'work_order_id': self.ids['work_order_ids'][0],
            'interface_id': interface['id'], 'started_at': started_at or stamp(-10),
            'freshness_timeout_s': 60, 'status': 'open'})

    def packet(self, cycle=9, captured_at=None, metadata=None, session=None, interface=None):
        session, interface = session or self.session, interface or self.interface
        captured_at = captured_at or stamp()
        if metadata is None:
            metadata = {'source_timestamp': captured_at, 'server_timestamp': captured_at,
                        'status_code': 0, 'quality': 'good', 'calibration_status': 'not_applicable'}
        return {'schema': 'polyforge.edge_gateway_packet/0.1', 'session_id': session['id'],
            'interface_id': interface['id'], 'interface_hash': interface['hash'], 'captured_at': captured_at,
            'rows': [{'cycle_number': cycle, 'started_at': captured_at, 'status': 'completed',
                      'PackPressure': 450., 'signal_metadata': {'PackPressure': metadata}}]}

    def source_artifact(self, packet, parents=None):
        raw = packet if isinstance(packet, bytes) else json.dumps(packet, indent=2).encode()
        artifact = self.service.artifacts.put(raw, 'offline-original.json', 'application/json', parents,
            {'nature': 'synthetic', 'capture_channel': 'synthetic_generator', 'permitted_uses': ['research']})
        return artifact, raw

    def retain(self, packet=None, message='edge-1', session=None, interface=None):
        packet = packet or self.packet()
        artifact, raw = self.source_artifact(packet)
        result = self.edge.operate('retain_edge_packet', {'session_id': (session or self.session)['id'],
            'artifact_id': artifact['id'], 'message_id': message,
            'expected_interface_hash': (interface or self.interface)['hash']})
        return result, artifact, raw

    def replay(self, retained):
        return self.edge.operate('replay_edge_packet', {'packet_id': retained['record']['id']})

    def forward_adapter(self, message):
        artifact, _ = self.source_artifact(message['raw_bytes'])
        retained = self.edge.operate('retain_edge_packet', {'session_id': message['session_id'],
            'artifact_id': artifact['id'], 'message_id': message['message_id'],
            'expected_interface_hash': message['interface_hash']})
        return self.replay(retained)

    def test_raw_bytes_configuration_and_cycle_time_are_retained(self):
        packet = self.packet()
        retained, source, raw = self.retain(packet)
        acknowledgement = self.replay(retained)
        payload = retained['result']
        self.assertEqual(self.service.artifacts.read(payload['source_artifact_id']), raw)
        self.assertEqual(payload['packet_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(payload['session_hash'], self.session['hash'])
        self.assertEqual(payload['interface_hash'], self.interface['hash'])
        self.assertEqual(payload['accepted_signal_count'], 1)
        cycle = self.service.ledger.get(acknowledgement['result']['cycle_ids'][0])
        self.assertEqual(cycle['payload']['started_at'], packet['rows'][0]['started_at'])
        self.assertEqual(cycle['payload']['actuals']['pack_pressure'], {'value': 450., 'unit': 'bar'})
        lineage = {record['id'] for record in self.service.ledger.package(cycle['id'])['records']}
        self.assertTrue({source['id'], self.session['id'], self.interface['id'], self.signal['id'],
                         retained['record']['id'], retained['result']['quality_artifact_id']} <= lineage)
        self.assertFalse(acknowledgement['result']['writes_enabled'])
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_lost_acknowledgement_replays_exactly_once_after_both_restarts(self):
        queue_path = Path(self.temp.name)/'outbox.sqlite3'
        raw = json.dumps(self.packet(), indent=2).encode()
        queue = EdgeOutbox(queue_path)
        queue.enqueue(raw, 'offline-message', self.session['id'], self.interface['hash'])
        committed = []
        def lost_ack(message):
            committed.append(self.forward_adapter(message))
            raise ConnectionError('lost acknowledgement; do not copy credential values')
        result = queue.forward_one(lost_ack)
        self.assertEqual(result['status'], 'retry_pending')
        self.assertEqual(queue.get('offline-message')['attempts'], 1)
        self.assertNotIn('credential values', queue.get('offline-message')['last_error'])
        self.service = Service(self.path)
        self.edge = EdgeBuffer(self.service)
        result = EdgeOutbox(queue_path).forward_one(self.forward_adapter)
        self.assertEqual(result['status'], 'acknowledged')
        self.assertEqual(result['acknowledgement']['receipt_id'], committed[0]['record']['id'])
        self.assertEqual(EdgeOutbox(queue_path).get('offline-message')['attempts'], 2)
        self.assertEqual(len(self.service.ledger.list('cycle')), self.initial_cycles+1)
        self.assertEqual(len(self.service.ledger.list('gateway_import')), 1)
        self.assertEqual(len(self.service.ledger.list('edge_packet_ack')), 1)

    def test_concurrent_replay_and_intake_share_one_ack_and_cycle(self):
        packet = self.packet()
        artifact, _ = self.source_artifact(packet)
        data = {'session_id': self.session['id'], 'artifact_id': artifact['id'],
                'message_id': 'concurrent', 'expected_interface_hash': self.interface['hash']}
        with ThreadPoolExecutor(max_workers=4) as pool:
            retained = list(pool.map(lambda _: EdgeBuffer(self.service).operate('retain_edge_packet', data), range(4)))
        self.assertEqual(len({item['record']['id'] for item in retained}), 1)
        with ThreadPoolExecutor(max_workers=4) as pool:
            acknowledgements = list(pool.map(lambda _: self.replay(retained[0]), range(4)))
        self.assertEqual(len({item['record']['id'] for item in acknowledgements}), 1)
        self.assertEqual(sum(not item['idempotent'] for item in acknowledgements), 1)
        self.assertEqual(len(self.service.ledger.list('cycle')), self.initial_cycles+1)

    def test_concurrent_forward_claim_does_not_duplicate_an_inflight_adapter(self):
        path = Path(self.temp.name)/'outbox.sqlite3'
        queue = EdgeOutbox(path)
        queue.enqueue(json.dumps(self.packet()).encode(), 'race', self.session['id'], self.interface['hash'])
        started, finish = threading.Event(), threading.Event()
        def adapter(message):
            started.set()
            self.assertTrue(finish.wait(5))
            return self.forward_adapter(message)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(queue.forward_one, adapter)
            self.assertTrue(started.wait(5))
            second = EdgeOutbox(path).forward_one(self.forward_adapter)
            finish.set()
            self.assertEqual(first.result(timeout=10)['status'], 'acknowledged')
        self.assertEqual(second['status'], 'idle')
        self.assertEqual(queue.get('race')['attempts'], 1)
        self.assertEqual(len(self.service.ledger.list('edge_packet_ack')), 1)

    def test_abandoned_durable_forward_lease_can_be_retried_after_restart(self):
        path = Path(self.temp.name)/'outbox.sqlite3'
        queue = EdgeOutbox(path)
        queue.enqueue(json.dumps(self.packet()).encode(), 'abandoned', self.session['id'], self.interface['hash'])
        def interrupted(_):
            raise SystemExit('simulated process exit before a reply')
        with self.assertRaises(SystemExit):
            queue.forward_one(interrupted, lease_seconds=1)
        self.assertEqual(queue.get('abandoned')['state'], 'inflight')
        with patch('polyforge.edge_buffer.time.time', return_value=__import__('time').time()+2):
            result = EdgeOutbox(path).forward_one(self.forward_adapter)
        self.assertEqual(result['status'], 'acknowledged')
        self.assertEqual(queue.get('abandoned')['attempts'], 2)

    def test_import_and_acknowledgement_failure_roll_back_all_cycles(self):
        retained, _, _ = self.retain()
        original = self.service.ledger.append
        def reject_ack(kind, payload, parents=None):
            if kind == 'edge_packet_ack':
                raise RuntimeError('simulated acknowledgement persistence failure')
            return original(kind, payload, parents)
        with patch.object(self.service.ledger, 'append', side_effect=reject_ack), self.assertRaisesRegex(ValueError, 'retained failure'):
            self.replay(retained)
        self.assertEqual(len(self.service.ledger.list('cycle')), self.initial_cycles)
        self.assertEqual(self.service.ledger.list('gateway_import'), [])
        self.assertEqual(self.service.ledger.list('edge_packet_ack'), [])
        self.assertEqual(len(self.service.ledger.list('edge_packet_failure')), 1)
        self.replay(retained)
        self.assertEqual(len(self.service.ledger.list('cycle')), self.initial_cycles+1)

    def test_old_capture_never_becomes_current_on_forward(self):
        old_session = self.new_session(self.interface, started_at=stamp(-7300))
        packet = self.packet(captured_at=stamp(-7200), session=old_session)
        retained, _, _ = self.retain(packet, session=old_session)
        result = self.replay(retained)['result']
        imported = self.service.ledger.get(result['gateway_import_id'])['payload']
        self.assertEqual(imported['captured_at'], packet['captured_at'])
        self.assertEqual(result['source_captured_at'], packet['captured_at'])
        self.assertFalse(result['capture_is_current'])
        status = next(row for row in self.gateway.state()['sessions'] if row['session_id'] == old_session['id'])
        self.assertEqual(status['status'], 'stale')
        self.assertEqual(status['last_sample_at'], packet['captured_at'])
        self.assertIn('pack_pressure', self.service.ledger.get(result['cycle_ids'][0])['payload']['actuals'])

    def test_out_of_order_capture_does_not_age_a_newer_acquisition(self):
        session = self.new_session(self.interface, started_at=stamp(-400))
        fresh = self.packet(cycle=10, captured_at=stamp(), session=session)
        old = self.packet(cycle=9, captured_at=stamp(-120), session=session)
        latest, _, _ = self.retain(fresh, message='fresh-first', session=session)
        historical, _, _ = self.retain(old, message='historical-later', session=session)
        self.replay(latest)
        old_ack = self.replay(historical)
        status = next(item for item in self.gateway.state()['sessions'] if item['session_id'] == session['id'])
        self.assertEqual(status['status'], 'open')
        self.assertEqual(status['last_event_at'], fresh['captured_at'])
        self.assertEqual(status['last_sample_at'], fresh['captured_at'])
        self.assertFalse(old_ack['result']['capture_is_current'])
        imports = [record['payload'] for record in self.service.ledger.list('gateway_import')]
        self.assertEqual([item['captured_at'] for item in imports], [fresh['captured_at'], old['captured_at']])

    def test_newer_disconnection_survives_an_old_replay_until_new_source_data_arrives(self):
        session = self.new_session(self.interface, started_at=stamp(-400))
        fresh = self.packet(cycle=10, captured_at=stamp(-1), session=session)
        latest, _, _ = self.retain(fresh, message='before-disconnection', session=session)
        self.replay(latest)
        disconnected_at = stamp()
        self.gateway.record('acquisition_status', {'session_id': session['id'], 'status': 'disconnected',
            'observed_at': disconnected_at, 'reason': 'Explicit retained source-status control'})
        old = self.packet(cycle=9, captured_at=stamp(-120), session=session)
        historical, _, _ = self.retain(old, message='while-disconnected', session=session)
        self.replay(historical)
        status = next(item for item in self.gateway.state()['sessions'] if item['session_id'] == session['id'])
        self.assertEqual(status['status'], 'disconnected')
        self.assertEqual(status['last_event_at'], disconnected_at)
        self.assertEqual(status['last_sample_at'], fresh['captured_at'])
        newer = self.packet(cycle=11, session=session)
        next_packet, _, _ = self.retain(newer, message='newer-source-data', session=session)
        self.replay(next_packet)
        status = next(item for item in self.gateway.state()['sessions'] if item['session_id'] == session['id'])
        self.assertEqual(status['status'], 'open')
        self.assertEqual(status['last_event_at'], newer['captured_at'])
        self.assertEqual(status['last_sample_at'], newer['captured_at'])

    def test_terminal_completion_precedes_newer_observed_times(self):
        session = self.new_session(self.interface, started_at=stamp(-400))
        fresh = self.packet(cycle=10, captured_at=stamp(-1), session=session)
        retained, _, _ = self.retain(fresh, message='before-completion', session=session)
        ack = self.replay(retained)
        completed_at = stamp(-180)
        self.gateway.record('acquisition_status', {'session_id': session['id'], 'status': 'completed',
            'observed_at': completed_at, 'reason': 'Retrospective terminal source-status control'})
        status = next(item for item in self.gateway.state()['sessions'] if item['session_id'] == session['id'])
        self.assertEqual(status['status'], 'completed')
        self.assertEqual(status['last_event_at'], completed_at)
        self.assertEqual(status['last_sample_at'], fresh['captured_at'])
        self.assertEqual(self.replay(retained)['record']['id'], ack['record']['id'])
        with self.assertRaisesRegex(ValueError, 'reopened'):
            self.gateway.record('acquisition_status', {'session_id': session['id'], 'status': 'open',
                'observed_at': stamp(), 'reason': 'Rejected reopening control'})

    def test_bad_stale_missing_or_uncertain_samples_remain_unknown_without_zero_imputation(self):
        captured = stamp()
        samples = [{'source_timestamp': captured, 'status_code': 0x80000000, 'quality': 'good'},
                   {'source_timestamp': stamp(-120), 'status_code': 0, 'quality': 'good'},
                   {'source_timestamp': captured, 'status_code': 0, 'quality': 'uncertain'}, {}]
        for index, metadata in enumerate(samples):
            with self.subTest(metadata=metadata):
                retained, _, raw = self.retain(self.packet(cycle=9+index, captured_at=captured, metadata=metadata), message='unknown-'+str(index))
                ack = self.replay(retained)
                actuals = self.service.ledger.get(ack['result']['cycle_ids'][0])['payload']['actuals']
                self.assertEqual(actuals, {})
                quality = json.loads(self.service.artifacts.read(retained['result']['quality_artifact_id']))['signals'][0]
                self.assertEqual(quality['effective_quality'], 'unknown')
                self.assertTrue(quality['unknown_reasons'])
                self.assertEqual(self.service.artifacts.read(retained['result']['source_artifact_id']), raw)

    def test_unverified_measured_calibration_is_not_promoted_by_packet(self):
        signal = self.gateway.record('signal_definition', dict(self.signal['payload'], semantics='measured', calibration_status='unverified'))
        interface = self.gateway.record('interface_capability', dict(self.interface['payload'], source_mappings={'PackPressure': signal['id']}))
        session = self.new_session(interface)
        captured = stamp()
        packet = self.packet(session=session, interface=interface, captured_at=captured,
            metadata={'source_timestamp': captured, 'quality': 'good', 'status_code': 0, 'calibration_status': 'documented'})
        retained, _, _ = self.retain(packet, session=session, interface=interface)
        ack = self.replay(retained)
        self.assertEqual(self.service.ledger.get(ack['result']['cycle_ids'][0])['payload']['actuals'], {})
        quality = json.loads(self.service.artifacts.read(retained['result']['quality_artifact_id']))['signals'][0]
        self.assertIn('unsupported_calibration_promotion', quality['unknown_reasons'])
        self.assertIn('measured_calibration_unverified', quality['unknown_reasons'])

    def test_documented_measured_calibration_keeps_its_exact_source_reference(self):
        calibration = self.service.record('source', {'title': 'Synthetic calibration-control document',
            'origin': 'local', 'content': 'Fictional control only.', 'nature': 'synthetic', 'permitted_uses': ['research']})
        signal = self.gateway.record('signal_definition', dict(self.signal['payload'], semantics='measured',
            calibration_status='documented', calibration_ref=calibration['id']))
        interface = self.gateway.record('interface_capability', dict(self.interface['payload'], source_mappings={'PackPressure': signal['id']}))
        session = self.new_session(interface)
        captured = stamp()
        retained, _, _ = self.retain(self.packet(session=session, interface=interface, captured_at=captured,
            metadata={'source_timestamp': captured, 'quality': 'good', 'status_code': 0, 'calibration_status': 'documented'}),
            session=session, interface=interface)
        ack = self.replay(retained)
        quality = json.loads(self.service.artifacts.read(retained['result']['quality_artifact_id']))['signals'][0]
        self.assertEqual(quality['calibration_ref'], calibration['id'])
        self.assertEqual(quality['signal_hash'], signal['hash'])
        self.assertEqual(quality['effective_quality'], 'good')
        self.assertEqual(self.service.ledger.get(ack['result']['cycle_ids'][0])['payload']['actuals']['pack_pressure']['value'], 450.)
        self.assertFalse(ack['result']['physical_authenticity_established'])

    def test_setpoint_and_derived_values_stay_raw_without_becoming_actuals(self):
        for index, semantics in enumerate(('setpoint', 'derived')):
            signal = self.gateway.record('signal_definition', dict(self.signal['payload'], semantics=semantics))
            interface = self.gateway.record('interface_capability', dict(self.interface['payload'], source_mappings={'PackPressure': signal['id']}))
            session = self.new_session(interface)
            retained, _, _ = self.retain(self.packet(cycle=9+index, session=session, interface=interface),
                message='nonactual-'+str(index), session=session, interface=interface)
            ack = self.replay(retained)
            self.assertEqual(self.service.ledger.get(ack['result']['cycle_ids'][0])['payload']['actuals'], {})

    def test_future_source_sample_is_unknown_and_future_capture_cannot_refresh_a_session(self):
        captured = stamp()
        retained, _, _ = self.retain(self.packet(captured_at=captured,
            metadata={'source_timestamp': stamp(10), 'status_code': 0, 'quality': 'good'}))
        ack = self.replay(retained)
        self.assertEqual(self.service.ledger.get(ack['result']['cycle_ids'][0])['payload']['actuals'], {})
        future, _, _ = self.retain(self.packet(cycle=10, captured_at=stamp(60)), message='future')
        with self.assertRaisesRegex(ValueError, 'Future source capture'):
            self.replay(future)
        self.assertEqual(len(self.service.ledger.list('cycle')), self.initial_cycles+1)

    def test_oversized_source_is_rejected_before_reading_packet_bytes(self):
        artifact, _ = self.source_artifact(b' '*1048577)
        with patch.object(self.service.artifacts, 'read') as reader, self.assertRaisesRegex(ValueError, '1048576'):
            self.edge.operate('retain_edge_packet', {'session_id': self.session['id'], 'artifact_id': artifact['id'],
                'message_id': 'oversized', 'expected_interface_hash': self.interface['hash']})
        reader.assert_not_called()
        with patch.object(self.service.artifacts, 'read') as reader, self.assertRaisesRegex(ValueError, '1048576'):
            EdgeOutbox(Path(self.temp.name)/'oversized.sqlite3').enqueue_artifact(self.service.artifacts,
                artifact['id'], 'oversized', self.session['id'], self.interface['hash'])
        reader.assert_not_called()

    def test_mismatched_acknowledgement_is_never_accepted(self):
        queue = EdgeOutbox(Path(self.temp.name)/'outbox.sqlite3')
        queue.enqueue(json.dumps(self.packet()).encode(), 'bad-ack', self.session['id'], self.interface['hash'])
        def bad_ack(message):
            response = self.forward_adapter(message)
            response['result'] = dict(response['result'], packet_sha256='b'*64)
            return response
        self.assertEqual(queue.forward_one(bad_ack)['status'], 'retry_pending')
        self.assertEqual(queue.get('bad-ack')['state'], 'pending')
        self.assertIsNone(queue.get('bad-ack')['acknowledgement'])
        self.assertEqual(queue.forward_one(self.forward_adapter)['status'], 'acknowledged')
        self.assertEqual(len(self.service.ledger.list('cycle')), self.initial_cycles+1)

    def test_wrong_session_interface_and_changed_message_bytes_are_rejected(self):
        packet = self.packet()
        retained, artifact, _ = self.retain(packet)
        another = self.new_session(self.interface)
        with self.assertRaisesRegex(ValueError, 'binding'):
            self.edge.operate('retain_edge_packet', {'session_id': another['id'], 'artifact_id': artifact['id'],
                'message_id': 'wrong-session', 'expected_interface_hash': self.interface['hash']})
        with patch.object(self.service.artifacts, 'read') as reader, self.assertRaisesRegex(ValueError, 'revision/hash'):
            self.edge.operate('retain_edge_packet', {'session_id': self.session['id'], 'artifact_id': artifact['id'],
                'message_id': 'wrong-interface', 'expected_interface_hash': 'b'*64})
        reader.assert_not_called()
        changed = self.packet()
        changed['rows'][0]['PackPressure'] = 451.
        with self.assertRaisesRegex(ValueError, 'conflict'):
            self.retain(changed)
        self.assertEqual(len(self.service.ledger.list('edge_packet')), 1)

    def test_source_rights_are_checked_before_reading_packet_bytes(self):
        source = self.service.record('source', {'title': 'Restricted export source', 'origin': 'local',
            'content': 'Only evaluation permitted.', 'permitted_uses': ['evaluation']})
        artifact, _ = self.source_artifact(self.packet(), [source['id']])
        request = {'session_id': self.session['id'], 'artifact_id': artifact['id'],
                   'message_id': 'restricted', 'expected_interface_hash': self.interface['hash']}
        with patch.object(self.service.artifacts, 'read') as reader, self.assertRaisesRegex(ValueError, 'permit'):
            self.edge.operate('retain_edge_packet', request)
        reader.assert_not_called()
        with patch.object(self.service.artifacts, 'read') as reader, self.assertRaisesRegex(ValueError, 'permit'):
            EdgeOutbox(Path(self.temp.name)/'restricted.sqlite3').enqueue_artifact(self.service.artifacts,
                artifact['id'], 'restricted', self.session['id'], self.interface['hash'])
        reader.assert_not_called()

    def test_closed_session_rejects_new_replay_but_keeps_an_existing_ack_idempotent(self):
        retained, _, _ = self.retain()
        ack = self.replay(retained)
        pending, _, _ = self.retain(self.packet(cycle=10), message='not-yet-imported')
        self.gateway.operate('close_acquisition', {'session_id': self.session['id']})
        self.assertEqual(self.replay(retained)['record']['id'], ack['record']['id'])
        with self.assertRaisesRegex(ValueError, 'completed'):
            self.replay(pending)
        self.assertEqual(len(self.service.ledger.list('cycle')), self.initial_cycles+1)

    def test_opcua_packet_replay_uses_no_live_reads_or_write_route(self):
        interface = self.gateway.record('interface_capability', dict(self.interface['payload'], protocol='opcua',
            endpoint='opc.tcp://127.0.0.1:4840', node_allowlist={'PackPressure': 'ns=2;s=PackPressure'}))
        session = self.new_session(interface)
        retained, _, _ = self.retain(self.packet(session=session, interface=interface), session=session, interface=interface)
        with patch('polyforge.gateway.subprocess.run') as process:
            self.replay(retained)
        process.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'machine writes'):
            self.edge.operate('apply_machine_change', {'session_id': session['id']})
        self.assertFalse(self.edge.state()['machine_write_enabled'])


if __name__ == '__main__':
    unittest.main()
