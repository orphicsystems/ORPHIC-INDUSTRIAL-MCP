"""Public candidate-screening and scientific-review workflow contracts."""
from pathlib import Path
from io import BytesIO
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

from polyforge.candidate_discovery_demo import seed_candidate_discovery
from polyforge.mcp import API
from polyforge.server import make_server
from polyforge.service import Service
from polyforge.jobs import input_record_ids


class CandidateDiscoveryProgramTests(unittest.TestCase):
    def test_candidate_row_labels_are_local_only_to_brief_compilation(self):
        data = {'question_id': 'question-record', 'hypothesis_id': 'hypothesis-record',
                'screening_id': 'screen-record', 'selected_candidate_ids': ['phenol', 'row-2']}
        self.assertEqual(input_record_ids('compile_discovery_brief', data),
                         ['question-record', 'hypothesis-record', 'screen-record'])
        self.assertIn('phenol', input_record_ids('another_operation', data))

    def test_public_registry_places_discovery_tools_in_material_development(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Service(Path(directory) / 'registry.db')
            expected = {'screen_molecular_candidates', 'verify_molecular_screening',
                        'compile_discovery_brief', 'review_discovery_brief'}
            self.assertTrue(expected <= service.operation_names())
            self.assertTrue({'molecular_screening_plan', 'discovery_brief'} <= service.record_kinds())
            domains = service.programs.state()['domains']
            selected = [d for d in domains if set(d['operations']) & expected]
            self.assertEqual({d['id'] for d in selected}, {'molecular_screening', 'discovery_review'})
            self.assertTrue(all(d['intelligence_layer'] == 'materials_and_process_development'
                                for d in selected))
            self.assertEqual(service.ledger.list(), [])

    def test_seed_preserves_original_audit_binding_without_rewriting_records(self):
        with tempfile.TemporaryDirectory() as directory:
            s = Service(Path(directory) / 'seed.db')
            artifact = s.artifacts.put(b'{"review":"synthetic control"}', 'review.json',
                'application/json', [], {'nature': 'synthetic', 'permitted_uses': ['research']})
            ids = seed_candidate_discovery(s, [artifact['id']])
            before = {r['id']: r['hash'] for r in s.ledger.list()}
            self.assertFalse(seed_candidate_discovery(s)['created'])
            self.assertFalse(seed_candidate_discovery(s, [artifact['id']])['created'])
            with self.assertRaises(ValueError):
                seed_candidate_discovery(s, [])
            self.assertEqual(before, {r['id']: r['hash'] for r in s.ledger.list()})
            self.assertIn(artifact['id'], s.ledger.get(ids['source_id'])['parents'])

    def test_real_worker_program_retains_rows_unknowns_directed_gaps_and_complete_package(self):
        with tempfile.TemporaryDirectory() as directory:
            server = make_server(Path(directory) / 'run.db', port=0)
            try:
                s = server.service
                ids = seed_candidate_discovery(s)
                before = {r['id']: r['hash'] for r in s.ledger.list()}
                compiled = s.operate('compile_computational_program', {'program_id': ids['program_id']})['result']
                self.assertEqual(compiled['status'], 'ready', compiled['diagnostics'])
                self.assertEqual(len(compiled['stages']), 8)
                run = server.workflows.submit(compiled['workflow_plan_id'])
                deadline = time.monotonic() + 120
                while run['status'] not in {'succeeded', 'failed', 'cancelled', 'interrupted'}:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                    run = server.workflows.get(run['id'])
                self.assertEqual(run['status'], 'succeeded', run)
                self.assertEqual(len(run['nodes']), 16)

                def output(stage):
                    node = next(x['output_node_id'] for x in compiled['stages'] if x['id'] == stage)
                    return s.ledger.get(run['nodes'][node]['result_record_id'])['payload']

                screening = output('screen')
                self.assertEqual(screening['selected_ids'], ['phenol', 'pcresol', 'hydroquinone'])
                original = json.loads(s.artifacts.read(ids['candidate_artifact_id']))['rows']
                self.assertEqual([x['row_id'] for x in screening['rows']], [x['row_id'] for x in original])
                rows = {x['row_id']: x for x in screening['rows']}
                self.assertEqual(rows['phenol_alias']['duplicate_of'], 'phenol')
                self.assertIsNone(rows['missing']['original_smiles'])
                self.assertFalse(rows['invalid']['parsed_valid'])
                self.assertTrue(rows['repeat_graph']['parsed_valid'])
                self.assertFalse(rows['repeat_graph']['supported'])
                self.assertFalse(rows['mixture']['supported'])
                self.assertFalse(rows['anisole']['selected'])
                self.assertFalse(rows['chlorophenol']['selected'])
                self.assertEqual(screening['metrics']['unique_supported_count'], 7)
                self.assertAlmostEqual(screening['metrics']['novel_fraction'], 6 / 7)
                for field in ('novel_fraction', 'nearest_reference_similarity_mean'):
                    self.assertIsNone(output('unknown_reference')['metrics'][field])
                for stage in ('screen_verify', 'unknown_reference_verify'):
                    self.assertEqual(output(stage)['status'], 'verified_computation')
                incomplete, ready = output('brief_review'), output('complete_brief_review')
                self.assertEqual(incomplete['status'], 'incomplete')
                self.assertEqual({g['code'] for g in incomplete['gaps']},
                    {'missing_section_text', 'needs_resolution', 'incomplete_conditions',
                     'missing_controls', 'missing_rival_hypothesis', 'missing_falsifier'})
                self.assertEqual(incomplete['directed_adjacency']['limitations'][0]['to_section'], 'hypothesis')
                self.assertEqual(incomplete['directed_adjacency']['hypothesis'], [])
                self.assertEqual(ready['status'], 'ready_for_scientific_review')
                self.assertEqual(ready['gaps'], [])
                self.assertFalse(ready['scientific_truth_assessed'])
                self.assertFalse(ready['novelty_assessed'])
                for result in (screening, incomplete, ready):
                    self.assertEqual(result['qualification'], 'NOT_QUALIFIED')
                    for flag in ('machine_write_enabled', 'procurement_authorized',
                                 'production_authorized', 'physical_qualification_established'):
                        self.assertIs(result[flag], False)
                package = s.operate('export_material_package',
                    {'record_id': run['latest_event_id'], 'requested_use': 'research'})['result']
                with zipfile.ZipFile(BytesIO(s.artifacts.read(package['package_artifact_id']))) as archive:
                    manifest = json.loads(archive.read('manifest.json'))
                    included = {r['id'] for r in manifest['records']}
                    self.assertTrue({n['result_record_id'] for n in run['nodes'].values()} <= included)
                    self.assertTrue({ids['candidate_artifact_id'], ids['reference_artifact_id']} <= included)
                    for item in manifest['files']:
                        self.assertEqual(hashlib.sha256(archive.read(item['path'])).hexdigest(), item['sha256'])
                self.assertTrue(s.ledger.verify_chain()['valid'])
                self.assertTrue(all(s.ledger.get(key)['hash'] == value for key, value in before.items()))
                self.assertEqual(s.state()['physical_observations'], 0)
                self.assertEqual(s.ledger.list('gateway_import'), [])
            finally:
                server.server_close()

    def test_http_seed_and_query_register_tools_without_automatically_running_them(self):
        with tempfile.TemporaryDirectory() as directory:
            server = make_server(Path(directory) / 'http.db', port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                api = API(f'http://127.0.0.1:{server.server_port}')
                ids = api.call('/api/candidate-discovery/demo', {})
                self.assertEqual(ids['compilation_status'], 'ready')
                self.assertEqual(len(server.service.ledger.get(ids['workflow_plan_id'])['payload']['nodes']), 16)
                for path in ('/api/molecular-screening', '/api/discovery-review'):
                    state = api.call(path)
                    self.assertFalse(state['machine_write_enabled'])
                    self.assertFalse(state['physical_qualification_established'])
                self.assertEqual(server.jobs.list(), [])
                self.assertEqual(server.workflows.list(), [])
                self.assertEqual(api.call('/api/candidate-discovery/demo', {})['program_id'], ids['program_id'])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(3)

    def test_cli_prepares_program_without_invoking_a_producer_model(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'cli.db'
            result = subprocess.run([sys.executable, '-m', 'polyforge', '--db', str(db),
                                     'candidate-discovery-demo'], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['compilation_status'], 'ready')
            s = Service(db)
            self.assertEqual(s.ledger.list('molecular_screening_result'), [])
            self.assertEqual(s.ledger.list('workflow_run'), [])
            self.assertEqual(s.state()['physical_observations'], 0)


if __name__ == '__main__':
    unittest.main()
