"""Optional roles apply to real HTTP requests and queued operations alike."""
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

from polyforge.access import AccessControl
from polyforge.server import make_server


class AuthenticatedHTTPTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.tokens = {role: role[0] * 40 for role in ('viewer', 'researcher', 'admin')}
        self.access = AccessControl({'schema': 'polyforge.access_config/0.1',
            'session_ttl_seconds': 600,
            'users': [{'user_id': role, 'role': role,
                       'token_sha256': hashlib.sha256(token.encode()).hexdigest()}
                      for role, token in self.tokens.items()]})
        self.server = make_server(Path(self.directory.name) / 'ledger.sqlite3', port=0, access=self.access)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.origin = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        self.directory.cleanup()

    def request(self, method, path, data=None, role=None, headers=None):
        body = None if data is None else json.dumps(data)
        selected = {'Content-Type': 'application/json'} if body is not None else {}
        if role:
            selected['Authorization'] = 'Bearer ' + self.tokens[role]
        selected.update(headers or {})
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=20)
        try:
            connection.request(method, path, body, selected)
            response = connection.getresponse()
            raw = response.read()
            value = json.loads(raw) if response.getheader('Content-Type', '').startswith('application/json') else raw
            return response.status, value, dict(response.getheaders())
        finally:
            connection.close()

    def test_unauthenticated_api_and_workspace_are_protected(self):
        self.assertEqual(self.request('GET', '/api/state')[0], 401)
        status, _, headers = self.request('GET', '/')
        self.assertEqual(status, 303)
        self.assertEqual(headers['Location'], '/login')
        self.assertEqual(self.request('GET', '/login')[0], 200)
        self.assertEqual(self.server.service.ledger.list(), [])

    def test_viewer_reads_but_cannot_create_records_or_jobs(self):
        self.assertEqual(self.request('GET', '/api/state', role='viewer')[0], 200)
        for path, data in [('/api/demo', {}), ('/api/jobs', {'operation': 'simulate_cure', 'input': {}}),
                           ('/api/records', {'kind': 'source', 'data': {'title': 'x'}})]:
            self.assertEqual(self.request('POST', path, data, role='viewer')[0], 403)
        self.assertEqual(self.server.service.ledger.list(), [])

    def test_researcher_cannot_bypass_operation_policy_through_a_job_or_workflow(self):
        self.assertEqual(self.request('POST', '/api/operations/simulate_cure', {}, role='researcher')[0], 201)
        before = self.server.service.ledger.list()
        for path, data in [('/api/operations/apply_machine_change', {}),
                           ('/api/jobs', {'operation': 'apply_machine_change', 'input': {}}),
                           ('/api/workflows/compile', {'name': 'privileged', 'nodes':
                            [{'id': 'write', 'operation': 'apply_machine_change', 'input': {}}]})]:
            self.assertEqual(self.request('POST', path, data, role='researcher')[0], 403)
        self.assertEqual(self.server.service.ledger.list(), before)

    def test_researcher_cannot_run_a_privileged_plan_prepared_by_an_admin(self):
        status, plan, _ = self.request('POST', '/api/workflows/compile',
            {'name': 'prepared privileged plan', 'nodes': [{'id': 'write', 'operation': 'apply_machine_change'}]},
            role='admin')
        self.assertEqual(status, 201)
        before = self.server.service.ledger.list()
        self.assertEqual(self.request('POST', '/api/workflows', {'plan_id': plan['id']}, role='researcher')[0], 403)
        self.assertEqual(self.server.service.ledger.list(), before)

    def test_commercial_demo_cannot_bypass_admin_record_and_journal_permissions(self):
        before = self.server.service.ledger.list()
        self.assertEqual(self.request('POST', '/api/manufacturing-completion/demo', {}, role='researcher')[0], 403)
        self.assertEqual(self.server.service.ledger.list(), before)

    def test_cookie_session_requires_origin_on_writes_and_logout_revokes_it(self):
        token = self.tokens['researcher']
        self.assertEqual(self.request('POST', '/api/auth/login', {'token': token})[0], 403)
        status, body, headers = self.request('POST', '/api/auth/login', {'token': token},
                                            headers={'Origin': self.origin})
        self.assertEqual(status, 200)
        self.assertNotIn(token, json.dumps(body))
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        cookie = headers['Set-Cookie'].split(';')[0]
        self.assertEqual(self.request('GET', '/api/state', headers={'Cookie': cookie})[0], 200)
        self.assertEqual(self.request('POST', '/api/operations/simulate_cure', {}, headers={'Cookie': cookie})[0], 403)
        self.assertEqual(self.request('POST', '/api/operations/simulate_cure', {},
                         headers={'Cookie': cookie, 'Origin': self.origin})[0], 201)
        self.assertEqual(self.request('POST', '/api/auth/logout', {},
                         headers={'Cookie': cookie, 'Origin': self.origin})[0], 200)
        self.assertEqual(self.request('GET', '/api/state', headers={'Cookie': cookie})[0], 401)

    def test_conflicting_bearer_and_cookie_are_rejected(self):
        _, _, headers = self.request('POST', '/api/auth/login', {'token': self.tokens['viewer']},
                                      headers={'Origin': self.origin})
        self.assertEqual(self.request('GET', '/api/state', role='admin',
            headers={'Cookie': headers['Set-Cookie'].split(';')[0]})[0], 401)


if __name__ == '__main__':
    unittest.main()
