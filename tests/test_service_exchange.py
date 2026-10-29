"""Actual loopback GET and exact-source external response contracts."""
from copy import deepcopy
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch

from polyforge.ledger import canonical
from polyforge.service_exchange import CSV_COLUMNS, FLAGS, CONFIG_SCHEMA, STATUS_SCHEMA, ServiceExchange
import tests.test_external_services as fixtures


class ServiceExchangeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ExternalServiceTests('runTest'); self.fixture.setUp()
        self.s = self.fixture.s; self.module = ServiceExchange(self.s)
        self.calls = []; self.body = canonical(self.status()).encode()
        self.http_status = 200; self.advertise_length = True; self.extra_headers = {}
        self.slow_body = False; owner = self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                owner.calls.append({'method': self.command, 'path': self.path,
                                    'authorization': self.headers.get('Authorization')})
                self.send_response(owner.http_status)
                if owner.http_status == 302:
                    self.send_header('Location', '/must-not-be-followed')
                if owner.advertise_length:
                    self.send_header('Content-Length', str(len(owner.body)))
                self.send_header('ETag', '"fixture-v1"')
                self.send_header('Last-Modified', 'Wed, 28 Oct 2026 12:00:00 GMT')
                for key, value in owner.extra_headers.items():
                    self.send_header(key, value)
                self.end_headers()
                try:
                    if owner.slow_body:
                        for byte in owner.body:
                            self.wfile.write(bytes([byte])); self.wfile.flush(); time.sleep(.1)
                    else:
                        self.wfile.write(owner.body)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            def log_message(self, *args):
                pass
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True); self.thread.start()
        self.url = 'http://127.0.0.1:'+str(self.http.server_port)+'/fixed-report'
        self.config_path = self.s.ledger.path.parent/'exchange-config.json'
        self.environment = patch.dict(os.environ, {'POLYFORGE_EXCHANGE_CONFIG': str(self.config_path)})
        self.environment.start(); self.write_config()
        self.binding = self.bind()

    def tearDown(self):
        self.http.shutdown(); self.http.server_close(); self.thread.join(3)
        self.environment.stop(); self.fixture.tearDown()

    def status(self):
        r = self.fixture.request['payload']
        return {'schema': STATUS_SCHEMA, 'request_id': self.fixture.request['id'],
            'provider_id': r['provider_id'], 'definition_id': r['definition_id'], 'batch_id': r['batch_id'],
            'sample_ids': ['A'], 'method_ids': ['strength'], 'source_timestamp': '2026-10-28T12:00:00+00:00',
            'status': 'in_progress', 'provider_reference': 'fixture-response-1',
            'details': {'message': 'Declared status control.', 'estimated_completion': '2026-11-01'}}

    def write_config(self, **updates):
        entry = {'url': self.url, 'provider_id': self.fixture.provider['id'],
            'request_id': self.fixture.request['id'], 'credential_env': None,
            'allow_loopback_http': True, 'timeout_seconds': 3}
        entry.update(updates)
        self.config_path.write_text(canonical({'schema': CONFIG_SCHEMA, 'endpoints': {'fixture_endpoint': entry}}))

    def bind(self, **updates):
        data = {'name': 'Exact read-only provider response', 'request_id': self.fixture.request['id'],
            'profile': 'service_status_json', 'expected_sample_ids': ['A'], 'expected_criterion_ids': ['strength'],
            'transport_config_name': 'fixture_endpoint', 'max_response_bytes': 1024*1024,
            'source_ids': [self.fixture.source['id']]}
        data.update(updates)
        return self.module.record('external_exchange_binding', data)

    def raw_artifact(self, raw):
        return self.fixture.blob(raw)

    def report(self, **updates):
        artifact = self.fixture.report_source(**updates)
        return json.loads(self.s.artifacts.read(artifact['id']))

    def pull(self, binding=None):
        return self.module.operate('pull_external_response', {'binding_id': (binding or self.binding)['id']})

    def imported(self, body, binding=None):
        artifact = self.raw_artifact(body)
        return self.module.operate('import_external_response', {
            'binding_id': (binding or self.binding)['id'], 'artifact_id': artifact['id']})

    def test_actual_get_retains_original_scope_clocks_identity_headers_and_false_authority(self):
        answer = self.pull(); r = answer['result']
        self.assertEqual(self.calls, [{'method': 'GET', 'path': '/fixed-report', 'authorization': None}])
        self.assertEqual(r['status'], 'status_received_unverified')
        self.assertEqual(r['parsed_response'], self.status())
        self.assertEqual(r['source_timestamp'], self.status()['source_timestamp'])
        self.assertEqual(r['transport_metadata']['etag'], '"fixture-v1"')
        self.assertEqual(r['transport_metadata']['last_modified'], 'Wed, 28 Oct 2026 12:00:00 GMT')
        self.assertEqual(r['capture_semantics'], 'local_http_receipt')
        self.assertTrue(r['read_only_retrieval_performed'])
        self.assertEqual(self.s.artifacts.read(r['original_response_artifact_id']), self.body)
        self.assertIsNone(r['report_id'])
        self.assertTrue(all(r[key] is False for key in FLAGS))
        self.assertEqual(self.s.ledger.list('external_service_report'), [])
        self.assertEqual(self.s.ledger.list('observation'), [])

    def test_import_and_verification_are_offline_and_append_only_one_verification(self):
        artifact = self.raw_artifact(self.body)
        answer = self.module.operate('import_external_response', {'binding_id': self.binding['id'], 'artifact_id': artifact['id']})
        self.assertEqual(answer['result']['capture_timestamp'], artifact['created_at'])
        self.assertEqual(answer['result']['capture_semantics'], 'artifact_retention')
        self.assertFalse(answer['result']['read_only_retrieval_performed'])
        count = len(self.s.ledger.list())
        self.config_path.unlink()
        with patch.object(self.module, '_get', side_effect=AssertionError('Verification contacted network')) as get:
            with patch.object(self.module, '_transport', side_effect=AssertionError('Verification read config')) as config:
                with patch.object(self.s.external_services, 'intake', side_effect=AssertionError('Verification repeated intake')) as intake:
                    proof = self.module.operate('verify_external_exchange', {'receipt_id': answer['record']['id']})
                    get.assert_not_called(); config.assert_not_called(); intake.assert_not_called()
        self.assertEqual(proof['result']['status'], 'verified_computation')
        self.assertEqual(len(self.s.ledger.list()), count+1)
        self.assertFalse(proof['result']['network_contacted'])
        self.assertFalse(proof['result']['report_intake_reexecuted'])
        self.assertEqual(self.calls, [])

    def test_exact_report_get_reuses_intake_on_repeated_bytes_without_duplicate_measurements(self):
        self.body = canonical(self.report()).encode(); binding = self.bind(profile='lab_report_json')
        first = self.pull(binding); second = self.pull(binding)
        self.assertEqual(first['result']['report_id'], second['result']['report_id'])
        self.assertEqual(first['result']['original_response_artifact_id'], second['result']['original_response_artifact_id'])
        self.assertEqual(len(self.s.ledger.list('external_service_report')), 1)
        self.assertEqual(len(self.s.ledger.list('external_report_measurement')), 1)
        self.assertEqual(len(self.s.ledger.list('external_exchange_receipt')), 2)
        self.assertEqual(self.s.ledger.list('observation'), [])
        with patch.object(self.s.external_services, 'intake', side_effect=AssertionError('Replay repeated intake')):
            proof = self.module.operate('verify_external_exchange', {'receipt_id': second['record']['id']})
        self.assertEqual(proof['result']['status'], 'verified_computation')
        report = self.s.ledger.get(first['result']['report_id'])
        self.assertEqual(report['payload']['status'], 'reported_unverified')
        self.assertEqual(report['payload']['measurements'][0]['value'], 60)

    def csv_report(self, report):
        output = io.StringIO(newline=''); writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS, lineterminator='\n')
        writer.writeheader()
        for source in report['measurements']:
            row = {key: report[key] for key in ('request_id', 'provider_id', 'definition_id', 'batch_id', 'report_identifier', 'issued_on')}
            row.update(source_timestamp='2026-10-28T12:00:00+00:00')
            for key, value in source.items():
                if key in ('conditions', 'scope'):
                    row[key+'_json'] = '' if value is None else canonical(value)
                else:
                    row[key] = '' if value is None else value
            writer.writerow(row)
        return output.getvalue().encode()

    def test_strict_csv_import_retains_censoring_nulls_and_exact_source_context(self):
        row = self.fixture.row(value=None, qualifier='<', reported_bound=.5, uncertainty=None,
                               uncertainty_unit=None, uncertainty_basis=None)
        report = self.report(rows=[row]); raw = self.csv_report(report)
        result = self.imported(raw, self.bind(profile='lab_report_csv'))['result']
        self.assertEqual(result['source_timestamp'], '2026-10-28T12:00:00+00:00')
        self.assertEqual(result['parsed_response'], report)
        self.assertEqual(self.s.artifacts.read(result['original_response_artifact_id']), raw)
        self.assertIsNone(result['parsed_response']['measurements'][0]['value'])
        self.assertIn('unknown_uncertainty', {w['code'] for w in result['warnings']})
        self.assertEqual(self.s.ledger.list('observation'), [])

    def test_known_report_identity_method_unit_or_condition_mismatch_is_rejected(self):
        binding = self.bind(profile='lab_report_json'); original = self.report()
        mutations = []
        for key in ('request_id', 'provider_id', 'definition_id', 'batch_id'):
            body = deepcopy(original); body[key] = 'different'; mutations.append(body)
        for key, value in (('sample_id', 'B'), ('criterion_id', 'other'), ('unit', 'kPa'),
                           ('method_revision', 'other/1'), ('property', 'other'), ('conditions', {'temperature_C': 99})):
            body = deepcopy(original); body['measurements'][0][key] = value; mutations.append(body)
        for document in mutations:
            artifact = self.raw_artifact(canonical(document).encode()); count = len(self.s.ledger.list())
            with self.subTest(document=document), self.assertRaises(ValueError):
                self.module.operate('import_external_response', {'binding_id': binding['id'], 'artifact_id': artifact['id']})
            self.assertEqual(len(self.s.ledger.list()), count)

    def test_unknown_report_context_is_preserved_with_warnings_without_physical_relabelling(self):
        document = self.report(rows=[self.fixture.row(conditions=None, scope=None, uncertainty=None)])
        answer = self.imported(canonical(document).encode(), self.bind(profile='lab_report_json'))['result']
        row = answer['parsed_response']['measurements'][0]
        self.assertIsNone(row['conditions']); self.assertIsNone(row['scope']); self.assertIsNone(row['uncertainty'])
        self.assertTrue({'unknown_conditions', 'unknown_scope', 'unknown_uncertainty', 'unknown_source_timestamp'} <= {w['code'] for w in answer['warnings']})
        self.assertFalse(answer['physical_observation_created'])

    def test_actual_redirect_is_refused_without_following_even_same_origin(self):
        self.http_status = 302; count = len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError, 'redirect'):
            self.pull()
        self.assertEqual([call['path'] for call in self.calls], ['/fixed-report'])
        self.assertEqual(len(self.s.ledger.list()), count)

    def test_size_budgets_refuse_advertised_and_unadvertised_bodies(self):
        binding = self.bind(max_response_bytes=64); count = len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError, 'budget'):
            self.pull(binding)
        self.advertise_length = False
        with self.assertRaisesRegex(ValueError, 'budget'):
            self.pull(binding)
        self.assertEqual(len(self.s.ledger.list()), count)

    def test_one_wall_deadline_rejects_a_slow_byte_stream(self):
        self.slow_body = True; self.write_config(timeout_seconds=1)
        started = time.monotonic()
        with self.assertRaisesRegex(ValueError, 'transport failed'):
            self.pull()
        self.assertLess(time.monotonic()-started, 2.5)

    def test_missing_credential_environment_binding_refuses_before_network(self):
        self.write_config(credential_env='POLYFORGE_PROVIDER_EXCHANGE_TOKEN')
        with patch.dict(os.environ, {'POLYFORGE_PROVIDER_EXCHANGE_TOKEN': ''}):
            with self.assertRaisesRegex(ValueError, 'binding is missing'):
                self.pull()
        self.assertEqual(self.calls, [])

    def test_credential_is_sent_only_as_authorization_and_never_retained(self):
        secret = 'fixture-provider-token-not-to-retain'
        self.write_config(credential_env='POLYFORGE_PROVIDER_EXCHANGE_TOKEN')
        with patch.dict(os.environ, {'POLYFORGE_PROVIDER_EXCHANGE_TOKEN': secret}):
            answer = self.pull()
        self.assertEqual(self.calls[0]['authorization'], 'Bearer '+secret)
        self.assertNotIn(secret, canonical(self.s.ledger.list()))
        self.assertNotIn(secret, canonical(answer))
        for record in self.s.ledger.list('evidence_artifact'):
            self.assertNotIn(secret.encode(), self.s.artifacts.read(record['id']))

    def test_echoed_credential_response_is_refused_before_retention(self):
        secret = 'fixture-provider-token-not-to-retain'; self.body = secret.encode()
        self.write_config(credential_env='POLYFORGE_PROVIDER_EXCHANGE_TOKEN'); count = len(self.s.ledger.list())
        with patch.dict(os.environ, {'POLYFORGE_PROVIDER_EXCHANGE_TOKEN': secret}):
            with self.assertRaisesRegex(ValueError, 'echoes configured credentials'):
                self.pull()
        self.assertEqual(len(self.s.ledger.list()), count)

    def test_caller_cannot_select_urls_headers_methods_or_unbound_endpoints(self):
        for extra in ({'url': self.url}, {'method': 'POST'}, {'headers': {'Authorization': 'x'}}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.module.operate('pull_external_response', dict(binding_id=self.binding['id'], **extra))
        self.write_config(url='http://example.com/report', allow_loopback_http=True)
        with self.assertRaisesRegex(ValueError, 'requires HTTPS'):
            self.pull()
        self.write_config(provider_id='another-provider')
        with self.assertRaisesRegex(ValueError, 'another exact provider'):
            self.pull()
        self.write_config(url=self.url+'?token=forbidden')
        with self.assertRaisesRegex(ValueError, 'URL query'):
            self.pull()
        self.assertEqual(self.calls, [])

    def test_unknown_fields_duplicate_keys_nonfinite_underflow_and_csv_header_refuse(self):
        wrong = self.status(); wrong['unreviewed_extra'] = 1
        payloads = [canonical(wrong).encode(), b'{"schema":1,"schema":2}',
                    b'{"value":NaN}', b'{"value":1e-9999}']
        for raw in payloads:
            artifact = self.raw_artifact(raw); count = len(self.s.ledger.list())
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.module.operate('import_external_response', {'binding_id': self.binding['id'], 'artifact_id': artifact['id']})
            self.assertEqual(len(self.s.ledger.list()), count)
        with self.assertRaisesRegex(ValueError, 'columns'):
            self.imported(b'request_id,request_id\na,b\n', self.bind(profile='lab_report_csv'))

    def test_corrupt_source_is_rejected_before_transport_or_original_read(self):
        source = self.fixture.source
        with self.s.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                (canonical(dict(source['payload'], content='Changed without rehashing.')), source['id']))
        count = len(self.s.ledger.list())
        with patch.object(self.module, '_get', side_effect=AssertionError('Corrupt source reached GET')) as get:
            with self.assertRaisesRegex(ValueError, 'hash'):
                self.pull()
            get.assert_not_called()
        self.assertEqual(len(self.s.ledger.list()), count)
        self.assertEqual(self.calls, [])

    def test_rehashed_wrong_receipt_cannot_pass_original_response_replay(self):
        first = self.pull()['record']; changed = deepcopy(first['payload'])
        changed['parsed_response']['status'] = 'reported'
        forged = self.s.ledger.append(first['kind'], changed, first['parents'])
        with self.assertRaisesRegex(ValueError, 'cannot reproduce'):
            self.module.operate('verify_external_exchange', {'receipt_id': forged['id']})

    def test_changed_original_blob_and_report_binding_fail_without_extra_intake(self):
        self.body = canonical(self.report()).encode(); binding = self.bind(profile='lab_report_json')
        receipt = self.pull(binding)['record']
        original_report = self.s.ledger.get(receipt['payload']['report_id'])
        payload = deepcopy(original_report['payload']); payload['measurements'][0]['value'] += 1
        forged_report = self.s.ledger.append('external_service_report', payload, original_report['parents'])
        payload = deepcopy(receipt['payload']); payload.update(report_id=forged_report['id'], report_hash=forged_report['hash'])
        parents = [forged_report['id'] if key == original_report['id'] else key for key in receipt['parents']]
        payload['bound_record_hashes'] = {key: self.s.ledger.get(key)['hash'] for key in parents}
        forged = self.s.ledger.append('external_exchange_receipt', payload, parents)
        with patch.object(self.s.external_services, 'intake', side_effect=AssertionError('Replay repeated intake')):
            with self.assertRaisesRegex(ValueError, 'report intake binding'):
                self.module.operate('verify_external_exchange', {'receipt_id': forged['id']})
        original = self.s.ledger.get(receipt['payload']['original_response_artifact_id'])
        path = self.s.artifacts._record_path(original['id'])[1]; path.chmod(0o600); path.write_bytes(b'{}')
        before = len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError, 'size|digest'):
            self.module.operate('verify_external_exchange', {'receipt_id': receipt['id']})
        self.assertEqual(len(self.s.ledger.list()), before)

    def test_import_repetition_keeps_one_report_and_control_seed_is_idempotent(self):
        from polyforge.service_exchange_demo import seed_service_exchange_control
        ids = seed_service_exchange_control(self.s)
        self.assertFalse(seed_service_exchange_control(self.s)['created'])
        first = self.module.operate('import_external_response', {'binding_id': ids['binding_id'], 'artifact_id': ids['artifact_id']})
        before_reports = len(self.s.ledger.list('external_service_report'))
        before_measurements = len(self.s.ledger.list('external_report_measurement'))
        second = self.module.operate('import_external_response', {'binding_id': ids['binding_id'], 'artifact_id': ids['artifact_id']})
        self.assertEqual(first['result']['report_id'], second['result']['report_id'])
        self.assertEqual(len(self.s.ledger.list('external_service_report')), before_reports)
        self.assertEqual(len(self.s.ledger.list('external_report_measurement')), before_measurements)
        proof = self.module.operate('verify_external_exchange', {'receipt_id': second['record']['id']})
        self.assertEqual(proof['result']['status'], 'verified_computation')
        self.assertEqual(len(ids['stages']), 2)
        self.assertEqual(self.s.ledger.list('observation'), [])

    def test_restricted_source_and_changed_frozen_binding_are_refused(self):
        source = self.s.record('source', {'title': 'Restricted source', 'content': 'Do not disclose.',
            'origin': 'local', 'nature': 'reported', 'permitted_uses': ['internal_only']})
        with self.assertRaisesRegex(ValueError, 'permit'):
            self.bind(source_ids=[source['id']])
        changed = deepcopy(self.binding['payload']); changed['request_hash'] = '0'*64
        forged = self.s.ledger.append('external_exchange_binding', changed, self.binding['parents'])
        with patch.object(self.module, '_get', side_effect=AssertionError('Changed binding reached transport')) as get:
            with self.assertRaisesRegex(ValueError, 'frozen'):
                self.pull(forged)
            get.assert_not_called()

    def conflicting_source(self, **scope):
        return self.s.record('source', {'title': 'Conflicting retained external source',
            'content': 'Scope declaration retained for adversarial software control.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'scope': scope})

    def test_import_rejects_wrapped_conflicting_source_scope_before_reading_bytes(self):
        other_material = self.s.record('material', {'name': 'Other scope material', 'family': 'thermoplastic'})
        other_provider = self.fixture.provider_record(name='Other scope provider')
        other_definition = self.s.record('material_definition', {'name': 'Other definition',
            'material_id': other_material['id'], 'source_ids': [self.fixture.source['id']]})
        for scope in ({'material_id': other_material['id']}, {'provider_id': other_provider['id']},
                      {'material_definition_id': other_definition['id']}):
            source = self.conflicting_source(**scope)
            wrapper = self.s.artifacts.put(self.body, 'wrapped-status.json', 'application/json',
                [source['id']], {'nature': 'synthetic', 'permitted_uses': ['research']})
            count = len(self.s.ledger.list())
            with self.subTest(scope=scope):
                with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('Conflicting scope reached bytes')) as read:
                    with self.assertRaisesRegex(ValueError, 'scope'):
                        self.module.operate('import_external_response', {'binding_id': self.binding['id'], 'artifact_id': wrapper['id']})
                    read.assert_not_called()
            self.assertEqual(len(self.s.ledger.list()), count)

    def test_unknown_source_scope_remains_null_and_does_not_fill_report_context(self):
        source = self.s.record('source', {'title': 'Unknown source scope', 'content': 'No scope supplied.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'], 'scope': None})
        wrapper = self.s.artifacts.put(self.body, 'unknown-source-status.json', 'application/json',
            [source['id']], {'nature': 'synthetic', 'permitted_uses': ['research'], 'scope': None})
        answer = self.module.operate('import_external_response', {'binding_id': self.binding['id'], 'artifact_id': wrapper['id']})
        self.assertIsNone(self.s.ledger.get(source['id'])['payload']['scope'])
        self.assertIsNone(self.s.ledger.get(wrapper['id'])['payload']['scope'])
        self.assertEqual(answer['result']['parsed_response'], self.status())
        self.assertFalse(answer['result']['physical_qualification_established'])

    def test_binding_rejects_conflicting_source_scope_before_retention(self):
        other = self.fixture.provider_record(name='Other provider')
        source = self.conflicting_source(provider_id=other['id'])
        count = len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError, 'scope'):
            self.bind(source_ids=[source['id']])
        self.assertEqual(len(self.s.ledger.list()), count)

    def test_replay_rejects_rehashed_conflicting_artifact_ancestry_before_read(self):
        receipt = self.pull()['record']
        other = self.fixture.provider_record(name='Other provider')
        source = self.conflicting_source(provider_id=other['id'])
        original = self.s.ledger.get(receipt['payload']['original_response_artifact_id'])
        wrapper = self.s.ledger.append('evidence_artifact', deepcopy(original['payload']), [source['id']])
        payload = deepcopy(receipt['payload']); payload['original_response_artifact_id'] = wrapper['id']
        parents = [wrapper['id'] if key == original['id'] else key for key in receipt['parents']]
        payload['bound_record_hashes'] = {key: self.s.ledger.get(key)['hash'] for key in parents}
        forged = self.s.ledger.append('external_exchange_receipt', payload, parents)
        with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('Conflicting replay reached bytes')) as read:
            with self.assertRaisesRegex(ValueError, 'scope'):
                self.module.operate('verify_external_exchange', {'receipt_id': forged['id']})
            read.assert_not_called()

    def test_duplicate_length_compressed_body_and_non_200_status_are_refused(self):
        before = len(self.s.ledger.list())
        self.extra_headers = {'Content-Length': str(len(self.body))}
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            self.pull()
        self.extra_headers = {'Content-Encoding': 'gzip'}
        with self.assertRaisesRegex(ValueError, 'Compressed'):
            self.pull()
        self.extra_headers = {}; self.http_status = 404
        with self.assertRaisesRegex(ValueError, 'HTTP status 404'):
            self.pull()
        self.assertEqual(len(self.s.ledger.list()), before)


if __name__ == '__main__':
    unittest.main()
