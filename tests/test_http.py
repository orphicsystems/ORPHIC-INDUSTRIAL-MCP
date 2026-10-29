"""Public HTTP contract tested through real loopback requests."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import quote

from polyforge.server import make_server


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = make_server(Path(self.temp.name) / 'ledger.sqlite3', port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def request(self, method, path, data=None, headers=None, raw=None):
        body = raw if raw is not None else (json.dumps(data) if data is not None else None)
        request_headers = {'Content-Type': 'application/json'} if body is not None else {}
        request_headers.update(headers or {})
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=request_headers)
            response = conn.getresponse()
            payload = response.read()
            if response.getheader('Content-Type', '').startswith('application/json'):
                payload = json.loads(payload)
            return response.status, payload, dict(response.getheaders())
        finally:
            conn.close()

    def test_workspace_static_assets(self):
        for path, content_type in [('/', 'text/html'), ('/app.js', 'text/javascript'),
                                   ('/style.css', 'text/css')]:
            with self.subTest(path=path):
                status, body, headers = self.request('GET', path)
                self.assertEqual(status, 200)
                self.assertTrue(body)
                self.assertTrue(headers['Content-Type'].startswith(content_type))
                self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
                self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])

    def test_demo_idempotency_and_exported_campaign_lineage(self):
        status, first, _ = self.request('POST', '/api/demo', {})
        self.assertEqual(status, 201)
        self.assertTrue(first['created'])
        _, state, _ = self.request('GET', '/api/state')
        count = len(state['records'])
        self.assertTrue(state['integrity']['valid'])
        self.assertEqual(state['physical_observations'], 0)
        _, second, _ = self.request('POST', '/api/demo', {})
        self.assertFalse(second['created'])
        self.assertEqual(second['campaign_id'], first['campaign_id'])
        _, state, _ = self.request('GET', '/api/state')
        self.assertEqual(len(state['records']), count)
        status, package, _ = self.request('GET', '/api/export/' + quote(first['campaign_id']))
        self.assertEqual(status, 200)
        self.assertEqual(package['root'], first['campaign_id'])
        self.assertIn('source', {r['kind'] for r in package['records']})
        self.assertEqual(package['qualification'], 'NOT_QUALIFIED')

    def test_invalid_science_input_returns_422_without_append(self):
        status, error, _ = self.request('POST', '/api/operations/simulate_cure', {
            'temperature_c': -500,
        })
        self.assertEqual(status, 422)
        self.assertIn('error', error)
        _, state, _ = self.request('GET', '/api/state')
        self.assertEqual(state['records'], [])

    def test_cross_origin_mutation_forbidden(self):
        status, error, _ = self.request('POST', '/api/demo', {}, {
            'Origin': 'https://untrusted.example',
        })
        self.assertEqual(status, 403)
        self.assertIn('error', error)
        self.assertEqual(self.server.service.ledger.list(), [])

    def test_unrecognized_host_forbidden(self):
        status, _, _ = self.request('POST', '/api/demo', {}, {'Host': 'untrusted.example'})
        self.assertEqual(status, 403)
        self.assertEqual(self.server.service.ledger.list(), [])

    def test_unrecognized_host_cannot_read_evidence(self):
        status, _, _ = self.request('GET', '/api/state', headers={'Host': 'untrusted.example'})
        self.assertEqual(status, 403)

    def test_invalid_json_and_nonfinite_json_return_structured_errors(self):
        for body in ('{', '[]', '{"value": NaN}', '{"value": Infinity}'):
            with self.subTest(body=body):
                status, error, _ = self.request('POST', '/api/demo', raw=body)
                self.assertEqual(status, 422)
                self.assertIsInstance(error['error'], str)
        self.assertEqual(self.server.service.ledger.list(), [])

    def test_unsupported_media_type_and_body_size_rejected(self):
        status, _, _ = self.request('POST', '/api/demo', {}, {'Content-Type': 'text/plain'})
        self.assertEqual(status, 415)
        # The limit is declared in the header; the server must reject before reading.
        # Sending the oversized body races its early close and can break the client pipe.
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.putrequest('POST', '/api/demo')
            conn.putheader('Content-Type', 'application/json')
            conn.putheader('Content-Length', str(1024 * 1024 + 1))
            conn.endheaders()
            response = conn.getresponse()
            self.assertEqual(response.status, 413)
            self.assertIn('error', json.loads(response.read()))
        finally:
            conn.close()
        self.assertEqual(self.server.service.ledger.list(), [])

    def test_static_traversal_cannot_read_python_or_database(self):
        for path in ('/../server.py', '/%2e%2e/server.py', '/static/../service.py',
                     '/%2e%2e/%2e%2e/.polyforge/ledger.sqlite3'):
            with self.subTest(path=path):
                status, body, _ = self.request('GET', path)
                self.assertEqual(status, 404)
                self.assertEqual(body, {'error': 'Not found'})

    def test_unknown_records_and_operations_are_structured_errors(self):
        status, error, _ = self.request('GET', '/api/records/missing')
        self.assertEqual(status, 404)
        self.assertIn('error', error)
        status, error, _ = self.request('POST', '/api/operations/arbitrary_execution', {})
        self.assertEqual(status, 422)
        self.assertIn('error', error)

    def test_binding_to_external_interfaces_is_rejected(self):
        with self.assertRaises(ValueError):
            make_server(Path(self.temp.name) / 'external.sqlite3', host='0.0.0.0', port=0)
