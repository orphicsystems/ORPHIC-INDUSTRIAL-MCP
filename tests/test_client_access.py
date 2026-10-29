"""Python, CLI and Rust clients use the same optional bearer boundary."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from polyforge.access import AccessControl
from polyforge.mcp import API
from polyforge.server import make_server

ROOT = Path(__file__).resolve().parents[1]


class ClientAccessTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.token = 'synthetic_client_credential_' + 'r' * 32
        access = AccessControl({'schema': 'polyforge.access_config/0.1', 'session_ttl_seconds': 600,
            'users': [{'user_id': 'researcher', 'role': 'researcher',
                       'token_sha256': hashlib.sha256(self.token.encode()).hexdigest()}]})
        self.server = make_server(Path(self.directory.name) / 'ledger.sqlite3', port=0, access=access)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.endpoint = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(3)
        self.directory.cleanup()

    def test_python_client_uses_explicit_or_environment_credential_without_retaining_it(self):
        api = API(self.endpoint, token=self.token)
        self.assertEqual(api.call('/api/state')['product'], 'POLYFORGE')
        with patch.dict(os.environ, {'POLYFORGE_API_TOKEN': self.token}):
            result = API(self.endpoint).call('/api/operations/simulate_cure', {})
        self.assertEqual(result['record']['kind'], 'simulation')
        self.assertNotIn(self.token, json.dumps(self.server.service.ledger.list()))

    def test_client_refuses_insecure_remote_or_malformed_credentials(self):
        for endpoint, token in [('http://example.test', self.token),
                                (self.endpoint, 'a credential with spaces')]:
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError) as caught:
                    API(endpoint, token=token)
                self.assertNotIn(token, str(caught.exception))

    def test_actual_headless_bevy_connects_with_environment_credential(self):
        env = dict(os.environ, POLYFORGE_API_TOKEN=self.token)
        process = subprocess.run([str(ROOT/'runner/target/debug/polyforge-runner'), '--headless', '--once',
            '--endpoint', self.endpoint], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertEqual(json.loads(process.stdout)['product'], 'POLYFORGE')
        self.assertNotIn(self.token, process.stdout + process.stderr)

    def test_actual_rust_gateway_runs_a_program_with_environment_credential(self):
        service = self.server.service
        source = service.record('source', {'title': 'Synthetic authenticated-client control',
            'content': 'Invented software inputs; no physical measurements.', 'origin': 'local',
            'nature': 'synthetic', 'permitted_uses': ['research']})
        material = service.record('material', {'name': 'Synthetic client control', 'family': 'polymer'})
        program = service.record('computational_program', {'name': 'Authenticated Rust control',
            'objective': 'Exercise the actual credential-bearing gateway over a synthetic computation.',
            'material_ids': [material['id']], 'source_ids': [source['id']], 'stages': [
                {'id': 'reference', 'name': 'Synthetic cure', 'kind': 'operation',
                 'operation': 'simulate_cure', 'input': {}, 'criteria': []}]})
        process = subprocess.run([str(ROOT/'runner/target/debug/polyforge-core'), '--endpoint', self.endpoint,
            'run-program', '--program-id', program['id'], '--request-key', 'authenticated-client-control',
            '--timeout-s', '30'], capture_output=True, text=True,
            env=dict(os.environ, POLYFORGE_API_TOKEN=self.token), timeout=40)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        self.assertTrue(json.loads(process.stdout)['result']['computational_success'])
        self.assertNotIn(self.token, process.stdout + process.stderr)


if __name__ == '__main__':
    unittest.main()
