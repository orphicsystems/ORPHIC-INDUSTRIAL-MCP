"""Optional workspace identities, role boundaries and expiring local sessions."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.access import AccessControl, Principal


TOKENS = {'reader': 'r' * 43, 'scientist': 's' * 43, 'owner': 'a' * 43}


def configuration():
    return {'schema': 'polyforge.access_config/0.1', 'session_ttl_seconds': 900,
            'users': [{'user_id': name, 'role': role,
                       'token_sha256': hashlib.sha256(TOKENS[name].encode()).hexdigest()}
                      for name, role in [('reader', 'viewer'), ('scientist', 'researcher'), ('owner', 'admin')]]}


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'access.json'
        self.path.write_text(json.dumps(configuration()))
        self.now = [100.]
        self.access = AccessControl.from_file(self.path, clock=lambda: self.now[0])

    def tearDown(self):
        self.temp.cleanup()

    def test_default_is_disabled_without_manufacturing_an_identity(self):
        access = AccessControl()
        self.assertFalse(access.enabled)
        self.assertIsNone(access.authenticate_bearer('Bearer ' + TOKENS['owner']))
        self.assertIsNone(access.authenticate_session('polyforge_session=' + 'x' * 43))
        self.assertTrue(access.authorize(None, 'GET', '/api/state'))
        with self.assertRaises(ValueError):
            access.issue_session(TOKENS['owner'])

    def test_only_hashed_configured_credentials_authenticate(self):
        self.assertTrue(self.access.enabled)
        for name, role in [('reader', 'viewer'), ('scientist', 'researcher'), ('owner', 'admin')]:
            self.assertEqual(self.access.authenticate_bearer('Bearer ' + TOKENS[name]), Principal(name, role))
            self.assertNotIn(TOKENS[name], repr(self.access.__dict__))
        for header in (None, '', 'Basic ' + TOKENS['owner'], 'Bearer unknown', 'Bearer ' + 'z' * 43,
                       'Bearer ' + TOKENS['owner'] + ' extra', 'Bearer ' + TOKENS['owner'] + '\n',
                       'Bearer\t' + TOKENS['owner'], 'Bearer ' + 'x' * 257):
            with self.subTest(header=header):
                self.assertIsNone(self.access.authenticate_bearer(header))

    def test_configuration_is_strict_and_identity_hashes_are_unique(self):
        mutations = [lambda c: c.update(schema='other'), lambda c: c.update(users=[]),
            lambda c: c.update(session_ttl_seconds=True), lambda c: c.update(session_ttl_seconds=59),
            lambda c: c.update(session_ttl_seconds=86401), lambda c: c.update(extra='ignored'),
            lambda c: c['users'][0].update(role='superuser'),
            lambda c: c['users'][0].update(token_sha256='wrong'),
            lambda c: c['users'][0].update(token=TOKENS['reader']),
            lambda c: c['users'][1].update(user_id='reader'),
            lambda c: c['users'][1].update(token_sha256=c['users'][0]['token_sha256'])]
        for change in mutations:
            data = configuration(); change(data); self.path.write_text(json.dumps(data))
            with self.subTest(data=data), self.assertRaises(ValueError):
                AccessControl.from_file(self.path)

    def test_duplicate_keys_invalid_text_and_oversized_config_fail_closed(self):
        for raw in (b'{"schema":"x","schema":"polyforge.access_config/0.1"}', b'\xff',
                    b'{"x":NaN}', b' ' * (64 * 1024 + 1)):
            self.path.write_bytes(raw)
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                AccessControl.from_file(self.path)
        link = self.path.with_name('linked.json'); link.symlink_to(self.path)
        with self.assertRaises(ValueError):
            AccessControl.from_file(link)

    def test_random_session_preserves_principal_without_retaining_raw_secrets(self):
        token, principal = self.access.issue_session(TOKENS['scientist'])
        self.assertNotEqual(token, TOKENS['scientist'])
        self.assertGreaterEqual(len(token), 43)
        self.assertEqual(principal, Principal('scientist', 'researcher'))
        self.assertEqual(self.access.authenticate_session('other=value; polyforge_session=' + token), principal)
        self.assertNotIn(token, repr(self.access.__dict__))
        self.assertNotIn(TOKENS['scientist'], repr(self.access.__dict__))
        self.assertIsNone(self.access.authenticate_bearer('Bearer ' + token))
        with self.assertRaises(PermissionError):
            self.access.issue_session('z' * 43)

    def test_session_expiry_is_frozen_and_a_restart_drops_all_sessions(self):
        token, principal = self.access.issue_session(TOKENS['owner'])
        cookie = 'polyforge_session=' + token
        self.now[0] = 999.999
        self.assertEqual(self.access.authenticate_session(cookie), principal)
        self.now[0] = 1000.
        self.assertIsNone(self.access.authenticate_session(cookie))
        self.now[0] = 100.
        token, _ = self.access.issue_session(TOKENS['owner'])
        self.assertIsNone(AccessControl.from_file(self.path).authenticate_session('polyforge_session=' + token))

    def test_logout_revokes_exact_session_and_malformed_cookies_do_not_authenticate(self):
        token, _ = self.access.issue_session(TOKENS['reader'])
        cookie = 'polyforge_session=' + token
        for invalid in (None, '', cookie + '; ' + cookie, cookie + '\n',
                        'polyforge_session="' + token + '"', 'polyforge_session=' + 'x' * 257,
                        'x' * 4097):
            with self.subTest(cookie=invalid):
                self.assertIsNone(self.access.authenticate_session(invalid))
        self.assertTrue(self.access.revoke_session(cookie))
        self.assertFalse(self.access.revoke_session(cookie))
        self.assertIsNone(self.access.authenticate_session(cookie))

    def test_bounded_per_user_sessions_revoke_the_oldest(self):
        issued = [self.access.issue_session(TOKENS['reader'])[0] for _ in range(9)]
        self.assertIsNone(self.access.authenticate_session('polyforge_session=' + issued[0]))
        self.assertTrue(all(self.access.authenticate_session('polyforge_session=' + t) for t in issued[1:]))

    def test_concurrent_sessions_are_distinct_and_valid(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            issued = list(pool.map(lambda _: self.access.issue_session(TOKENS['owner'])[0], range(8)))
        self.assertEqual(len(set(issued)), 8)
        self.assertTrue(all(self.access.authenticate_session('polyforge_session=' + t) for t in issued))

    def test_session_identity_collision_has_a_bounded_failure(self):
        with patch('polyforge.access.secrets.token_urlsafe', return_value='x' * 43):
            self.access.issue_session(TOKENS['reader'])
            with self.assertRaisesRegex(ValueError, 'identity'):
                self.access.issue_session(TOKENS['reader'])

    def test_viewer_can_read_but_cannot_mutate_or_fetch_administrative_data(self):
        principal = Principal('reader', 'viewer')
        for path in ('/', '/api/state', '/api/records?limit=10', '/api/artifacts/id/content', '/api/auth/session'):
            self.assertTrue(self.access.authorize(principal, 'GET', path), path)
        for method, path in [('POST', '/api/records'), ('POST', '/api/jobs'),
                             ('GET', '/api/admin/users'), ('GET', '/api/workspace/backup'),
                             ('POST', '/api/operations/apply_machine_change')]:
            self.assertFalse(self.access.authorize(principal, method, path), path)
        self.assertTrue(self.access.authorize(principal, 'POST', '/api/auth/logout'))

    def test_researcher_can_use_scientific_workflows_but_not_effective_privileged_operations(self):
        principal = Principal('scientist', 'researcher')
        for path in ('/api/operations/analyze_measurement_evidence', '/api/jobs',
                     '/api/jobs/job:one/retry', '/api/workflows', '/api/workflows/compile',
                     '/api/workflows/run:one/resume', '/api/workflows/run:one/checkpoint',
                     '/api/artifacts/raw', '/api/records',
                     '/api/measurement/demo'):
            self.assertTrue(self.access.authorize(principal, 'POST', path), path)
        # Root must also apply this effective-operation policy to a queued job's body.
        self.assertFalse(self.access.authorize(principal, 'POST', '/api/operations/apply_machine_change'))
        for operation in ('post_journal_entry', 'reverse_journal_entry',
                          'reserve_internal_stock', 'release_internal_stock'):
            self.assertFalse(self.access.authorize(principal, 'POST', '/api/operations/' + operation))
            self.assertTrue(self.access.authorize(Principal('owner', 'admin'),
                                                 'POST', '/api/operations/' + operation))
        for path in ('/api/admin/users', '/api/workspace/restore', '/api/backup', '/api/unknown-mutation'):
            self.assertFalse(self.access.authorize(principal, 'POST', path), path)

    def test_admin_can_use_administrative_routes_but_ambiguous_paths_still_fail(self):
        principal = Principal('owner', 'admin')
        self.assertTrue(self.access.authorize(principal, 'POST', '/api/workspace/backup'))
        self.assertTrue(self.access.authorize(principal, 'POST', '/api/operations/apply_machine_change'))
        for path in ('https://other/api/state', '//other/api/state', '/api/../admin', '/api/%2e%2e/admin',
                     '/api/%2561dmin/users', '/api\\admin', '/api/state\n'):
            with self.subTest(path=path):
                self.assertFalse(self.access.authorize(principal, 'GET', path))
        self.assertFalse(self.access.authorize(principal, 'CONNECT', '/api/state'))

    def test_unknown_or_stale_principals_do_not_grant_access(self):
        for principal in (None, Principal('missing', 'admin'), Principal('reader', 'admin'),
                          Principal([], 'admin'), 'owner'):
            self.assertFalse(self.access.authorize(principal, 'GET', '/api/state'))


if __name__ == '__main__':
    unittest.main()
