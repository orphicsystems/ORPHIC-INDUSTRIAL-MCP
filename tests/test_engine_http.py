"""POLYFORGE engine workflows exercised through the real HTTP transport."""
import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import quote

from polyforge.server import make_server


class EngineHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'engine.sqlite3'
        self.start_server()

    def start_server(self):
        self.server = make_server(self.path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def tearDown(self):
        self.stop_server()
        self.temp.cleanup()

    def request(self, method, path, data=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        try:
            connection.request(method, path, body=None if data is None else json.dumps(data),
                               headers={} if data is None else {'Content-Type': 'application/json'})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def get(self, path):
        status, response = self.request('GET', path)
        self.assertEqual(status, 200, response)
        return response

    def post(self, path, data, expected=201):
        status, response = self.request('POST', path, data)
        self.assertEqual(status, expected, response)
        return response

    def record(self, key):
        return self.get('/api/records/' + quote(key))

    def await_job(self, key):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            job = self.get('/api/jobs/' + quote(key))
            if job['status'] in {'succeeded', 'failed', 'cancelled', 'interrupted'}:
                return job
            time.sleep(0.01)
        self.fail(f'Job {key} did not terminate within eight seconds')

    def submit(self, operation, inputs, request_key=None):
        body = {'operation': operation, 'input': inputs}
        if request_key is not None:
            body['request_key'] = request_key
        return self.post('/api/jobs', body, expected=202)

    def test_workspace_product_and_schema_are_backwards_compatible(self):
        state = self.get('/api/state')
        self.assertEqual(state['product'], 'POLYFORGE')
        self.assertEqual(state['schema'], 'polyforge.workspace/0.1')
        self.assertEqual(state['records'], [])
        self.assertEqual(state['jobs'], [])
        self.assertEqual(state['manufacturing']['cycles'], [])
        self.assertTrue(state['integrity']['valid'])

    def test_capabilities_report_registration_separately_from_installation(self):
        capabilities = self.get('/api/capabilities')
        self.assertFalse(capabilities['machine_write_enabled'])
        self.assertFalse(capabilities['live_machine_adapter_registered'])
        self.assertIn('fit_process_model', capabilities['operations'])
        self.assertIn('analyze_cycles', capabilities['operations'])
        tools = {item['name']: item for item in capabilities['external_tools']}
        self.assertTrue({'PolyMetriX', 'PolyConstruct', 'COSMolKit', 'molrs', 'GROMACS'} <= tools.keys())
        for tool in tools.values():
            self.assertIsInstance(tool['installed'], bool)
            self.assertIsInstance(tool['adapter_registered'],bool)
            if tool['adapter_registered']:
                self.assertTrue(tool['installed'])
                self.assertTrue(tool.get('version'))
                self.assertTrue(tool.get('operations'))
                self.assertTrue(set(tool['operations']).issubset(set(capabilities['operations'])))
                if 'verify_thermal_npt' in tool.get('worker_operations',[]):
                    self.assertIn('run_thermal_verification',tool['operations'])
                    self.assertNotIn('verify_thermal_npt',tool['operations'])
            else:
                self.assertTrue(tool.get('reason'))

    def test_manufacturing_demo_has_rejects_and_reuses_exact_ids(self):
        first = self.post('/api/manufacturing/demo', {})
        self.assertTrue(first['created'])
        state = self.get('/api/state')
        count = len(state['records'])
        manufacturing = self.get('/api/manufacturing')
        self.assertEqual(len(manufacturing['cycles']), 24)
        self.assertEqual(sum(c['payload']['status'] == 'rejected' for c in manufacturing['cycles']), 3)
        self.assertEqual(sum(c['payload']['status'] == 'completed' for c in manufacturing['cycles']), 21)
        self.assertFalse(manufacturing['writes_enabled'])
        second = self.post('/api/manufacturing/demo', {})
        self.assertFalse(second['created'])
        self.assertEqual(second['cycle_ids'], first['cycle_ids'])
        self.assertEqual(second['work_order_ids'], first['work_order_ids'])
        self.assertEqual(len(self.get('/api/state')['records']), count)

    def test_invalid_cross_part_work_order_is_atomic(self):
        fixture = self.post('/api/manufacturing/demo', {})
        order = self.record(fixture['work_order_ids'][0])['payload']
        order['part_id'] = fixture['part_ids'][1]
        order['name'] = 'Invalid seal in housing tool'
        before = len(self.get('/api/state')['records'])
        error = self.post('/api/records', {'kind': 'work_order', 'data': order}, expected=422)
        self.assertIn('error', error)
        self.assertEqual(len(self.get('/api/state')['records']), before)

    def test_cycle_analysis_job_preserves_rejects_and_missing_measurements(self):
        fixture = self.post('/api/manufacturing/demo', {})
        job = self.submit('analyze_cycles', {'work_order_id': fixture['work_order_ids'][1]})
        result = self.await_job(job['id'])
        self.assertEqual(result['status'], 'succeeded')
        analysis = self.record(result['result_record_id'])['payload']
        self.assertEqual(analysis['cycle_count'], 8)
        self.assertEqual(analysis['rejected_count'], 1)
        self.assertEqual(analysis['missing_parameter_count'], 1)
        self.assertEqual(analysis['parameters']['melt_temperature']['count'], 7)
        self.assertEqual(analysis['qualification'], 'NOT_QUALIFIED_SYNTHETIC_ONLY')

    def test_successful_job_export_includes_attempt_event_and_actual_result(self):
        job = self.submit('validate_formulation', {
            'basis': 'mass_as_supplied', 'ingredients': [{'id': 'example', 'amount': 100}],
        })
        result = self.await_job(job['id'])
        self.assertEqual(result['status'], 'succeeded')
        event = self.record(result['latest_event_id'])
        self.assertIn(job['id'], event['parents'])
        self.assertIn(result['result_record_id'], event['parents'])
        package = self.get('/api/export/' + quote(result['latest_event_id']))
        ids = {record['id'] for record in package['records']}
        self.assertTrue({job['id'], result['latest_event_id'], result['result_record_id']} <= ids)
        self.assertTrue(package['integrity']['valid'])
        listed = self.get('/api/jobs')['jobs']
        self.assertEqual([entry['id'] for entry in listed], [job['id']])

    def test_request_key_reuses_attempt_but_conflicting_input_is_rejected(self):
        inputs = {'temperature_c': 150, 'duration_s': 60}
        first = self.submit('simulate_cure', inputs, request_key='repeat-safe/1')
        self.await_job(first['id'])
        second = self.submit('simulate_cure', inputs, request_key='repeat-safe/1')
        self.assertEqual(second['id'], first['id'])
        before = len(self.get('/api/state')['records'])
        self.post('/api/jobs', {'operation': 'simulate_cure', 'input': {'temperature_c': 160},
                                'request_key': 'repeat-safe/1'}, expected=422)
        self.assertEqual(len(self.get('/api/state')['records']), before)
        self.assertEqual(len(self.get('/api/jobs')['jobs']), 1)

    def test_failed_attempt_and_retry_remain_distinct_and_durable(self):
        first = self.submit('simulate_cure', {'temperature_c': -500})
        failed = self.await_job(first['id'])
        self.assertEqual(failed['status'], 'failed')
        self.assertEqual(failed['error_type'], 'ValueError')
        retry = self.post('/api/jobs/' + quote(first['id']) + '/retry', {}, expected=202)
        second = self.await_job(retry['id'])
        self.assertNotEqual(second['id'], first['id'])
        self.assertEqual(second['retry_of'], first['id'])
        self.assertEqual(second['status'], 'failed')
        self.stop_server()
        self.start_server()
        jobs = {entry['id']: entry for entry in self.get('/api/jobs')['jobs']}
        self.assertEqual(jobs[first['id']]['status'], 'failed')
        self.assertEqual(jobs[second['id']]['status'], 'failed')
        self.assertEqual(jobs[first['id']]['latest_event_id'], failed['latest_event_id'])
        self.assertTrue(self.get('/api/state')['integrity']['valid'])

    def test_cancel_terminal_attempt_does_not_rewrite_history(self):
        job = self.submit('validate_formulation', {
            'basis': 'mass_as_supplied', 'ingredients': [{'id': 'example', 'amount': 100}],
        })
        terminal = self.await_job(job['id'])
        cancelled = self.post('/api/jobs/' + quote(job['id']) + '/cancel', {})
        self.assertEqual(cancelled['status'], 'succeeded')
        self.assertEqual(cancelled['latest_event_id'], terminal['latest_event_id'])

    def test_engine_demo_uses_only_completed_cycles_and_lot_holdout(self):
        fixture = self.post('/api/engine/demo', {})
        dataset = self.record(fixture['dataset_id'])['payload']
        self.assertEqual(len(dataset['rows']), 21)
        self.assertEqual(dataset['counts'], {'train': 14, 'holdout': 7, 'train_lots': 2, 'holdout_lots': 1})
        train_lots = {row['lot_id'] for row in dataset['rows'] if row['split'] == 'train'}
        held_lots = {row['lot_id'] for row in dataset['rows'] if row['split'] == 'holdout'}
        self.assertFalse(train_lots & held_lots)
        self.assertEqual(dataset['nature'], 'synthetic')
        self.assertEqual(dataset['qualification'], 'NOT_QUALIFIED_SYNTHETIC_ONLY')
        repeated = self.post('/api/engine/demo', {})
        self.assertFalse(repeated['created'])
        self.assertEqual(repeated['model_id'], fixture['model_id'])

    def test_model_proposal_acceptance_stays_advisory_and_retains_recipe(self):
        fixture = self.post('/api/engine/demo', {})
        recipe = self.record(fixture['recipe_id'])
        fitted = self.await_job(self.submit('fit_process_model', {'dataset_id': fixture['dataset_id']})['id'])
        self.assertEqual(fitted['status'], 'succeeded')
        model = self.record(fitted['result_record_id'])['payload']
        self.assertEqual(model['training']['count'], 14)
        self.assertEqual(model['holdout']['count'], 7)
        proposed = self.await_job(self.submit('recommend_adjustment', {
            'model_id': fitted['result_record_id'], 'work_order_id': fixture['work_order_ids'][-1],
            'envelope_id': fixture['envelope_id'], 'target_value': 12, 'target_unit': 'g',
        })['id'])
        self.assertEqual(proposed['status'], 'succeeded')
        proposal = self.record(proposed['result_record_id'])['payload']
        self.assertEqual(proposal['status'], 'proposed')
        self.assertFalse(proposal['machine_write_enabled'])
        self.assertTrue(proposal['advisory_only'])
        disposition = self.post('/api/records', {'kind': 'change_disposition', 'data': {
            'proposal_id': proposed['result_record_id'], 'decision': 'accepted',
            'actor': 'HTTP test researcher', 'reason': 'Evaluate in a future controlled trial',
        }})
        self.assertTrue(disposition['payload']['advisory_only'])
        self.assertFalse(disposition['payload']['machine_write_enabled'])
        self.assertEqual(self.record(fixture['recipe_id']), recipe)
        self.assertEqual(len([r for r in self.get('/api/state')['records'] if r['kind'] == 'recipe']), 1)
        before = len(self.get('/api/state')['records'])
        self.post('/api/jobs', {'operation': 'write_machine_setpoint', 'input': {}}, expected=422)
        self.post('/api/operations/write_machine_setpoint', {}, expected=422)
        self.assertEqual(len(self.get('/api/state')['records']), before)

    def test_rejected_cycles_cannot_enter_a_learning_dataset(self):
        fixture = self.post('/api/manufacturing/demo', {})
        before = len(self.get('/api/state')['records'])
        self.post('/api/records', {'kind': 'dataset_snapshot', 'data': {
            'name': 'Invalid dataset', 'inspection_ids': fixture['inspection_ids'],
            'feature': 'pack_pressure', 'feature_unit': 'MPa', 'property': 'part_mass',
            'unit': 'g', 'holdout_lot_ids': [fixture['lot_ids'][-1]],
        }}, expected=422)
        self.assertEqual(len(self.get('/api/state')['records']), before)
