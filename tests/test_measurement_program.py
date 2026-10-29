"""Public evidence/workflow/API behavior for correlated measurement controls."""
from io import BytesIO
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

from polyforge.measurement_demo import seed_measurement
from polyforge.mcp import API
from polyforge.server import make_server
from polyforge.service import Service


class MeasurementProgramTests(unittest.TestCase):
    def test_seed_preserves_exact_audit_bindings_and_prior_records(self):
        with tempfile.TemporaryDirectory() as directory:
            s = Service(Path(directory) / 'seed.db')
            artifact = s.artifacts.put(b'{"fixture":"source audit, not source authority"}',
                                      'review.json', 'application/json', [],
                                      {'nature': 'synthetic', 'permitted_uses': ['research']})
            ids = seed_measurement(s, [artifact['id']])
            before = {r['id']: r['hash'] for r in s.ledger.list()}
            self.assertFalse(seed_measurement(s)['created'])
            self.assertFalse(seed_measurement(s, [artifact['id']])['created'])
            with self.assertRaises(ValueError):
                seed_measurement(s, [])
            self.assertEqual(before, {r['id']: r['hash'] for r in s.ledger.list()})
            self.assertIn(artifact['id'], s.ledger.get(ids['source_id'])['parents'])
            # The work order includes the seal as well as the housing material.
            p = s.ledger.get(ids['program_id'])['payload']
            self.assertEqual(len(p['material_ids']), 2)
            self.assertEqual(s.state()['physical_observations'], 0)

    def test_twenty_four_nodes_preserve_correlations_unknowns_and_original_package(self):
        with tempfile.TemporaryDirectory() as directory:
            server = make_server(Path(directory) / 'run.db', port=0)
            try:
                s = server.service
                ids = seed_measurement(s)
                before = {r['id']: r['hash'] for r in s.ledger.list()}
                c = s.operate('compile_computational_program', {'program_id': ids['program_id']})['result']
                self.assertEqual(c['status'], 'ready', c['diagnostics'])
                self.assertEqual(len(c['stages']), 12)
                run = server.workflows.submit(c['workflow_plan_id'])
                deadline = time.monotonic() + 30
                while run['status'] not in {'succeeded', 'failed', 'cancelled', 'interrupted'}:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                    run = server.workflows.get(run['id'])
                self.assertEqual(run['status'], 'succeeded', run)
                self.assertEqual(len(run['nodes']), 24)

                def output(stage):
                    node = next(row['output_node_id'] for row in c['stages'] if row['id'] == stage)
                    return s.ledger.get(run['nodes'][node]['result_record_id'])

                expected = {'pressure': (41., 1.21, 'within_declared_limits'),
                            'width': (60., .009, 'unresolved'),
                            'residual': (.2, .004, 'outside_declared_limits'),
                            'unknown': (60., None, 'unresolved')}
                for key, (value, variance, status) in expected.items():
                    analysis = output(key)['payload']
                    self.assertEqual(analysis['values'], [value])
                    self.assertEqual(analysis['covariance'], None if variance is None else [[variance]])
                    self.assertEqual(output(key + '_verify')['payload']['status'], 'verified_computation')
                    conformance = output(key + '_limits')['payload']
                    self.assertEqual(conformance['status'], status)
                    for flag in ('machine_write_enabled', 'production_authorized',
                                 'procurement_authorized', 'physical_qualification_established'):
                        self.assertIs(conformance[flag], False)
                # Positive shared correlation increases mean variance beyond
                # the independence result .005. Negative residual cross terms
                # reduce variance from .02 to .004; neither is discarded.
                self.assertGreater(output('width')['payload']['covariance'][0][0], .005)
                self.assertLess(output('residual')['payload']['covariance'][0][0], .02)
                package = s.operate('export_material_package',
                                    {'record_id': run['latest_event_id'], 'requested_use': 'research'})['result']
                with zipfile.ZipFile(BytesIO(s.artifacts.read(package['package_artifact_id']))) as archive:
                    manifest = json.loads(archive.read('manifest.json'))
                    included = {r['id'] for r in manifest['records']}
                    self.assertTrue({n['result_record_id'] for n in run['nodes'].values()} <= included)
                    self.assertTrue({c['artifact_id'] for c in ids['cases'].values()} <= included)
                    for item in manifest['files']:
                        self.assertEqual(hashlib.sha256(archive.read(item['path'])).hexdigest(), item['sha256'])
                self.assertTrue(s.ledger.verify_chain()['valid'])
                self.assertTrue(all(s.ledger.get(key)['hash'] == value for key, value in before.items()))
                self.assertEqual(s.state()['physical_observations'], 0)
                self.assertEqual(s.ledger.list('gateway_import'), [])
            finally:
                server.server_close()

    def test_http_compilation_and_existing_workbench_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            server = make_server(Path(directory) / 'http.db', port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                api = API(f'http://127.0.0.1:{server.server_port}')
                ids = api.call('/api/measurement/demo', {})
                self.assertEqual(ids['compilation_status'], 'ready')
                self.assertEqual(len(server.service.ledger.get(ids['workflow_plan_id'])['payload']['nodes']), 24)
                state = api.call('/api/measurement-evidence')
                self.assertIs(state['machine_write_enabled'], False)
                self.assertEqual(server.jobs.list(), [])
                self.assertEqual(server.workflows.list(), [])
                self.assertEqual(api.call('/api/measurement/demo', {})['program_id'], ids['program_id'])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(3)

    def test_cli_compiles_without_source_repository_or_new_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'cli.db'
            result = subprocess.run([sys.executable, '-m', 'polyforge', '--db', str(db), 'measurement-demo'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            self.assertEqual(response['compilation_status'], 'ready')
            s = Service(db)
            self.assertEqual(s.ledger.list('workflow_run'), [])
            self.assertEqual(s.ledger.list('gateway_import'), [])
            self.assertEqual(s.state()['physical_observations'], 0)


if __name__ == '__main__':
    unittest.main()
