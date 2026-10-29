"""0.3 cross-module audit regressions through a real local HTTP backend.

All input evidence is explicitly synthetic. Optional chemistry checks run the
actual installed scientific worker; they never substitute a fake backend.
"""
import base64
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.parse import quote

from polyforge.server import make_server


class PlatformHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'platform.sqlite3'
        self.server = make_server(self.path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.temp.cleanup()

    def request(self, method, path, data=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=180)
        try:
            connection.request(method, path, body=None if data is None else json.dumps(data),
                               headers={} if data is None else {'Content-Type': 'application/json'})
            response = connection.getresponse()
            raw = response.read()
            body = json.loads(raw) if response.getheader('Content-Type', '').startswith('application/json') else raw
            return response.status, body, dict(response.getheaders())
        finally:
            connection.close()

    def get(self, path):
        status, body, _ = self.request('GET', path)
        self.assertEqual(status, 200, body)
        return body

    def post(self, path, data, expected=201):
        status, body, _ = self.request('POST', path, data)
        self.assertEqual(status, expected, body)
        return body

    def record(self, kind, data):
        return self.post('/api/records', {'kind': kind, 'data': data})

    def fetch_record(self, key):
        return self.get('/api/records/' + quote(key))

    def operation(self, name, data):
        return self.post('/api/operations/' + name, data)

    def artifact(self, content, filename='original.csv', rights=None, parents=None, media_type='text/csv'):
        if isinstance(content, str):
            content = content.encode()
        return self.post('/api/artifacts', {
            'filename': filename, 'media_type': media_type,
            'content_base64': base64.b64encode(content).decode(), 'parents': parents or [],
            'metadata': {'nature': 'synthetic', 'capture_channel': 'synthetic_generator',
                         'permitted_uses': ['research'] if rights is None else rights},
        })

    def count(self):
        return len(self.get('/api/state')['records'])

    def job(self, operation, inputs):
        submitted = self.post('/api/jobs', {'operation': operation, 'input': inputs}, expected=202)
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            result = self.get('/api/jobs/' + quote(submitted['id']))
            if result['status'] in {'succeeded', 'failed', 'cancelled', 'interrupted'}:
                return result
            time.sleep(.03)
        self.fail('Worker did not complete within its bounded test deadline')

    def scope(self, fixture):
        return {key: fixture[key] for key in ('assembly_id', 'part_id', 'grade_id', 'machine_id', 'tool_id', 'recipe_id')}

    def backend(self, name):
        entries = self.get('/api/capabilities')['external_tools']
        entry = next(item for item in entries if item['name'] == name)
        if not entry.get('adapter_registered'):
            self.skipTest(f'Actual {name} worker unavailable: ' + entry.get('reason', 'not installed'))
        return entry

    def test_binary_artifact_roundtrip_identity_and_attachment_headers(self):
        content = b'\x00\xfforiginal\r\nretained\x00'
        artifact = self.artifact(content, 'raw sample.bin', media_type='application/octet-stream')
        self.assertEqual(artifact['payload']['sha256'], hashlib.sha256(content).hexdigest())
        status, downloaded, headers = self.request('GET', '/api/artifacts/' + quote(artifact['id']) + '/content')
        self.assertEqual(status, 200)
        self.assertEqual(downloaded, content)
        self.assertIn('attachment', headers['Content-Disposition'])
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertNotIn('storage_path', artifact['payload'])

    def test_invalid_artifact_base64_and_filename_do_not_append(self):
        for changes in ({'content_base64': '%%%not-base64'}, {'filename': '../escape.csv'},
                        {'filename': 'header\r\ninjection.csv'}):
            with self.subTest(changes=changes):
                body = {'filename': 'file.csv', 'media_type': 'text/csv',
                        'content_base64': 'eA==', 'metadata': {'nature': 'synthetic',
                        'capture_channel': 'synthetic_generator', 'permitted_uses': ['research']}}
                body.update(changes)
                self.post('/api/artifacts', body, expected=422)
        self.assertEqual(self.count(), 0)

    def test_symlink_replacement_of_retained_blob_is_rejected(self):
        artifact = self.artifact('unchanged bytes')
        sha = artifact['payload']['sha256']
        blob = self.server.service.artifacts.root / sha[:2] / sha
        external = Path(self.temp.name) / 'external.csv'
        external.write_bytes(b'unchanged bytes')
        blob.unlink()
        blob.symlink_to(external)
        status, body, _ = self.request('GET', '/api/artifacts/' + quote(artifact['id']) + '/content')
        self.assertIn(status, {404, 422})
        self.assertIn('error', body)

    def test_parent_rights_cannot_be_widened_by_artifact_and_transform(self):
        parent = self.artifact('confidential', rights=['inspection_only'])
        derived = self.artifact('t,v\n0,1\n1,2\n', parents=[parent['id']], rights=['inspection_only', 'research'])
        self.assertEqual(derived['payload']['permitted_uses'], ['inspection_only'])
        before = self.count()
        self.post('/api/operations/derive_curve_features', {
            'artifact_id': derived['id'], 'time_column': 't', 'value_column': 'v',
            'time_unit': 's', 'value_unit': 'g',
        }, expected=422)
        self.assertEqual(self.count(), before)

    def test_curve_transform_retains_raw_bytes_and_independently_known_integral(self):
        raw = b'time,signal\r\n0,1\r\n1,3\r\n2,1\r\n'
        source = self.artifact(raw)
        transformed = self.operation('derive_curve_features', {
            'artifact_id': source['id'], 'time_column': 'time', 'value_column': 'signal',
            'time_unit': 's', 'value_unit': 'g', 'baseline': {'mode': 'constant', 'value': 1, 'unit': 'g'},
        })
        result = transformed['result']
        self.assertEqual(result['features']['trapezoidal_area'], 2)
        self.assertEqual(result['features']['raw_maximum'], 3)
        self.assertEqual(result['features']['maximum'], 2)
        package = self.get('/api/export/' + quote(transformed['record']['id']))
        self.assertTrue({source['id'], result['output_artifact_id']} <= {r['id'] for r in package['records']})
        self.assertEqual(self.request('GET', '/api/artifacts/' + quote(source['id']) + '/content')[1], raw)

    def test_late_duplicate_bulk_cycle_rolls_back_first_new_row(self):
        fixture = self.post('/api/manufacturing/demo', {})
        source = self.artifact('cycle,timestamp,p\n101,2026-10-28T12:00:00+00:00,450\n1,2026-10-28T12:00:30+00:00,450\n')
        before = self.count()
        self.post('/api/operations/normalize_process_csv', {
            'artifact_id': source['id'], 'work_order_id': fixture['work_order_ids'][0],
            'columns': {'cycle_number': 'cycle', 'started_at': 'timestamp',
                        'actuals': {'pack_pressure': {'column': 'p', 'unit': 'bar'}}},
        }, expected=422)
        self.assertEqual(self.count(), before)
        cycles = self.get('/api/manufacturing')['cycles']
        self.assertFalse(any(row['payload']['cycle_number'] == 101 for row in cycles))
        self.assertEqual(len(cycles), 24)

    def test_raw_process_csv_to_bayesian_model_cannot_establish_release(self):
        fixture = self.post('/api/manufacturing/demo', {})
        artifacts = []
        inspection_ids = []
        for order_id in fixture['work_order_ids']:
            source = self.artifact('cycle,timestamp,p\n101,2026-10-28T12:00:00+00:00,340\n102,2026-10-28T12:00:30+00:00,420\n103,2026-10-28T12:01:00+00:00,500\n')
            artifacts.append(source['id'])
            imported = self.operation('normalize_process_csv', {
                'artifact_id': source['id'], 'work_order_id': order_id,
                'columns': {'cycle_number': 'cycle', 'started_at': 'timestamp',
                            'actuals': {'pack_pressure': {'column': 'p', 'unit': 'bar'}}},
            })
            for cycle_id, pressure in zip(imported['result']['cycle_ids'], (34, 42, 50)):
                inspection = self.record('inspection', {
                    'cycle_id': cycle_id, 'property': 'part_mass', 'value': 10 + .04 * pressure,
                    'unit': 'g', 'uncertainty': .03, 'method_revision': 'synthetic-balance/1',
                    'nature': 'synthetic', 'qualifier': '=', 'conditions': {},
                })
                inspection_ids.append(inspection['id'])
        dataset = self.record('dataset_snapshot', {
            'name': 'Raw-file linked model', 'inspection_ids': inspection_ids,
            'feature': 'pack_pressure', 'feature_unit': 'MPa', 'property': 'part_mass', 'unit': 'g',
            'holdout_lot_ids': [fixture['lot_ids'][-1]],
        })
        fitted = self.job('fit_bayesian_process_model', {'dataset_id': dataset['id'], 'degree': 1, 'prior_precision': 1})
        self.assertEqual(fitted['status'], 'succeeded', fitted)
        model = self.fetch_record(fitted['result_record_id'])
        self.assertEqual(model['payload']['training']['count'], 6)
        self.assertEqual(model['payload']['holdout']['count'], 3)
        self.assertEqual(model['payload']['nature'], 'synthetic')
        package = self.get('/api/export/' + quote(model['id']))
        self.assertTrue(set(artifacts) <= {r['id'] for r in package['records']})
        plan = self.record('qualification_plan', {
            'name': 'Synthetic evidence audit', 'scope': self.scope(fixture), 'required_lot_count': 2,
            'criteria': [{'property': 'part_mass', 'unit': 'g', 'min': 11, 'max': 13,
                          'method_revision': 'synthetic-balance/1', 'conditions': {}}],
            'model_id': model['id'],
        })
        evaluated = self.operation('evaluate_qualification', {'qualification_plan_id': plan['id'], 'inspection_ids': inspection_ids})
        self.assertEqual(evaluated['result']['status'], 'inconclusive')
        before = self.count()
        self.post('/api/records', {'kind': 'release_decision', 'data': {
            'scope': self.scope(fixture), 'evaluation_id': evaluated['record']['id'], 'decision': 'accepted',
            'actor': 'Software audit fixture', 'responsibility': 'Research', 'reason': 'Synthetic cannot qualify',
        }}, expected=422)
        self.assertEqual(self.count(), before)

    def test_confirmation_rejects_every_lot_already_inspected_by_model(self):
        fixture = self.post('/api/engine/demo', {})
        plan = self.record('qualification_plan', {
            'name': 'Freeze boundary', 'scope': self.scope(fixture), 'required_lot_count': 1,
            'criteria': [{'property': 'part_mass', 'unit': 'g', 'min': 11, 'max': 13,
                          'method_revision': 'synthetic-balance/1', 'conditions': {}}],
            'model_id': fixture['model_id'],
        })
        before = self.count()
        for lot_id in (fixture['lot_ids'][0], fixture['lot_ids'][-1]):
            self.post('/api/records', {'kind': 'confirmation_plan', 'data': {
                'name': 'Leaked confirmation', 'qualification_plan_id': plan['id'], 'model_id': fixture['model_id'],
                'candidate_id': fixture['part_id'], 'new_lot_ids': [lot_id],
            }}, expected=422)
        self.assertEqual(self.count(), before)

    def test_geometry_job_uses_retained_coordinates_and_explicit_unit(self):
        source = self.artifact('3\nsynthetic coordinates\nC 0 0 0\nO 1 0 0\nH 0 1 0\n', 'fixture.xyz', media_type='chemical/x-xyz')
        completed = self.job('import_geometry', {'artifact_id': source['id'], 'format': 'xyz', 'unit': 'angstrom'})
        self.assertEqual(completed['status'], 'succeeded', completed)
        scene = self.fetch_record(completed['result_record_id'])
        self.assertEqual(scene['payload']['positions'], [[0, 0, 0], [1, 0, 0], [0, 1, 0]])
        self.assertEqual(scene['payload']['unit'], 'angstrom')
        self.assertEqual(scene['payload']['nature'], 'synthetic')
        self.assertIn(source['id'], scene['parents'])

    def test_real_scientific_adapter_job_retains_actual_backend_and_geometry(self):
        backend = self.backend('COSMolKit')
        completed = self.job('analyze_structure', {'smiles': 'CCO', 'seed': 42})
        self.assertEqual(completed['status'], 'succeeded', completed)
        result = self.fetch_record(completed['result_record_id'])['payload']
        self.assertEqual(result['backend'], backend['name'])
        self.assertAlmostEqual(result['molecular_weight']['value'], 46.069, places=3)
        self.assertNotEqual(result['nature'], 'physical')
        scene = self.get('/api/artifacts/' + quote(result['scene_artifact_id']) + '/content')
        scene_data = json.loads(scene) if isinstance(scene, bytes) else scene
        self.assertEqual(len(scene_data['positions']), 9)

    def test_failed_scientific_job_exports_failure_evidence(self):
        self.backend('COSMolKit')
        failed = self.job('analyze_structure', {'smiles': 'this is not SMILES', 'seed': 42})
        self.assertEqual(failed['status'], 'failed', failed)
        self.assertIn('result_record_id', failed)
        evidence = self.fetch_record(failed['result_record_id'])
        self.assertEqual(evidence['kind'], 'scientific_execution')
        self.assertEqual(evidence['payload']['status'], 'failed')
        event = self.fetch_record(failed['latest_event_id'])
        self.assertIn(evidence['id'], event['parents'])
        package = self.get('/api/export/' + quote(event['id']))
        self.assertIn(evidence['id'], {row['id'] for row in package['records']})

    def test_worker_lease_rejects_second_backend_without_disrupting_first(self):
        with self.assertRaisesRegex(ValueError, 'lease'):
            make_server(self.path, port=0)
        self.assertTrue(self.get('/api/state')['integrity']['valid'])

    def test_quote_preserves_yield_denominator_and_does_not_count_funding_as_cash(self):
        fixture = self.post('/api/manufacturing/demo', {})
        grades = [self.fetch_record(key)['payload']['grade_id'] for key in fixture['part_ids']]
        sku = self.record('sku_configuration', {'name': 'Declared example SKU', 'assembly_id': fixture['assembly_id'],
            'options': {}, 'claim_scope': {'assembly_id': fixture['assembly_id'], 'grade_ids': grades}})
        cost = self.record('cost_snapshot', {'name': 'Declared costs', 'currency': 'CAD', 'yield_fraction': .8,
            'lines': [{'category': 'Material', 'value': 2, 'basis': 'per_started_part'},
                      {'category': 'Packaging', 'value': 1, 'basis': 'per_good_part'},
                      {'category': 'Administration', 'value': 20, 'basis': 'per_order'}]})
        offer = self.record('offer_revision', {'name': 'Draft fixture quote', 'sku_id': sku['id'], 'quantity': 100,
            'currency': 'CAD', 'unit_price': 10, 'cost_snapshot_id': cost['id']})
        quote_result = self.operation('evaluate_quote', {'offer_id': offer['id']})['result']
        self.assertEqual(quote_result['expected_started_quantity'], 125)
        self.assertEqual(quote_result['allocated_total_cost'], 370)
        self.assertEqual(quote_result['allocated_profit'], 630)
        source = self.record('source', {'title': 'Hypothetical funding terms', 'content': 'Fixture only',
            'origin': 'local', 'permitted_uses': ['research']})
        assessments = []
        for name in ('A', 'B'):
            assessments.append(self.record('funding_assessment', {
                'name': name, 'currency': 'CAD', 'applicant': {'legal_identity': 'Fixture applicant', 'jurisdiction': 'Ontario'},
                'site': {'address': 'Fixture site', 'jurisdiction': 'Ontario'}, 'project': {'name': 'Fixture research'},
                'call_revision': {'program': name, 'revision': '1', 'as_of': '2026-10-28', 'source_id': source['id']},
                'source_ids': [source['id']], 'criteria': [{'name': 'Declared site match', 'result': True, 'reason': 'Fixture'}],
                'allocations': [{'cost_key': 'same-invoice', 'eligible_cost': 100, 'requested_support': 60}],
            })['id'])
        funding = self.operation('evaluate_funding', {'assessment_ids': assessments})['result']
        self.assertEqual(funding['status'], 'blocked')
        self.assertFalse(funding['cash_availability_verified'])
        self.assertFalse(funding['eligibility_verified'])
        self.assertEqual(funding['documented_paid_support'], 0)

    def test_record_pagination_preserves_order_without_overlap(self):
        expected = [self.record('material', {'name': f'Material {i}', 'family': 'thermoplastic'})['id'] for i in range(5)]
        first = self.get('/api/records?after=0&limit=2')
        self.assertTrue(first['has_more'])
        second = self.get('/api/records?after=' + str(first['cursor']) + '&limit=2')
        third = self.get('/api/records?after=' + str(second['cursor']) + '&limit=2')
        actual = [row['id'] for page in (first, second, third) for row in page['records']]
        self.assertEqual(actual, expected)
        self.assertFalse(third['has_more'])

    def await_workflow(self, run_id):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            run = self.get('/api/workflows/' + quote(run_id))
            if run['status'] in {'succeeded', 'failed', 'cancelled', 'interrupted'}:
                return run
            time.sleep(.03)
        self.fail('Workflow did not finish its local bounded operations')

    def test_workflow_resolves_model_output_binding_and_retains_result_ancestry(self):
        fixture = self.post('/api/engine/demo', {})
        plan = self.post('/api/workflows/compile', {'name': 'Fit then recommend', 'nodes': [
            {'id': 'fit', 'operation': 'fit_process_model', 'input': {'dataset_id': fixture['dataset_id']},
             'depends_on': [], 'bindings': {}},
            {'id': 'recommend', 'operation': 'recommend_adjustment', 'depends_on': ['fit'],
             'input': {'work_order_id': fixture['work_order_ids'][-1], 'envelope_id': fixture['envelope_id'],
                       'target_value': 12, 'target_unit': 'g'},
             'bindings': {'model_id': {'node': 'fit', 'path': ['record', 'id']}}},
        ]})
        self.assertEqual(plan['payload']['status'], 'ready')
        submitted = self.post('/api/workflows', {'plan_id': plan['id'], 'request_key': 'fit-and-recommend/1'}, expected=202)
        run = self.await_workflow(submitted['id'])
        self.assertEqual(run['status'], 'succeeded', run)
        nodes = run['nodes']
        proposal = self.fetch_record(nodes['recommend']['result_record_id'])
        self.assertEqual(proposal['payload']['model_id'], nodes['fit']['result_record_id'])
        self.assertIn(nodes['fit']['result_record_id'], proposal['parents'])
        package = self.get('/api/export/' + quote(run['latest_event_id']))
        ids = {r['id'] for r in package['records']}
        self.assertTrue({plan['id'], run['id'], proposal['id'], nodes['fit']['result_record_id']} <= ids)
        repeated = self.post('/api/workflows', {'plan_id': plan['id'], 'request_key': 'fit-and-recommend/1'}, expected=202)
        self.assertEqual(repeated['id'], submitted['id'])
        listed = self.get('/api/workflows')['runs']
        self.assertEqual([r['id'] for r in listed], [run['id']])

    def test_workflow_failed_dependency_blocks_downstream_computation(self):
        plan = self.post('/api/workflows/compile', {'name': 'Failure remains failure', 'nodes': [
            {'id': 'bad', 'operation': 'simulate_cure', 'input': {'temperature_c': -500}, 'depends_on': [], 'bindings': {}},
            {'id': 'downstream', 'operation': 'simulate_cure', 'input': {'temperature_c': 150},
             'depends_on': ['bad'], 'bindings': {}},
        ]})
        run = self.await_workflow(self.post('/api/workflows', {'plan_id': plan['id']}, expected=202)['id'])
        self.assertEqual(run['status'], 'failed')
        self.assertEqual(run['nodes']['bad']['status'], 'failed')
        self.assertEqual(run['nodes']['downstream']['status'], 'blocked')
        self.assertEqual(len(self.get('/api/jobs')['jobs']), 1)
        self.assertFalse(any(row['kind'] == 'simulation' for row in self.get('/api/state')['records']))

    def test_workflow_cycle_is_reviewable_blocked_plan_and_cannot_start(self):
        plan = self.post('/api/workflows/compile', {'name': 'Cycle detection', 'nodes': [
            {'id': 'a', 'operation': 'validate_formulation', 'input': {}, 'depends_on': ['b'], 'bindings': {}},
            {'id': 'b', 'operation': 'validate_formulation', 'input': {}, 'depends_on': ['a'], 'bindings': {}},
        ]})
        self.assertEqual(plan['payload']['status'], 'blocked')
        self.assertTrue(plan['payload']['diagnostics'])
        before = self.count()
        self.post('/api/workflows', {'plan_id': plan['id']}, expected=422)
        self.assertEqual(self.count(), before)
        self.assertEqual(self.get('/api/workflows')['runs'], [])

    def test_synthetic_read_only_gateway_keeps_setpoints_out_of_actual_history(self):
        fixture = self.post('/api/manufacturing/demo', {})
        pressure = self.record('signal_definition', {
            'machine_id': fixture['machine_id'], 'name': 'Exported pressure', 'parameter': 'pack_pressure',
            'quantity_kind': 'pressure', 'unit': 'bar', 'location': 'Synthetic process export',
            'semantics': 'machine_reported_actual', 'sample_interval_ms': 1000, 'calibration_status': 'not_applicable',
        })
        setpoint = self.record('signal_definition', {
            'machine_id': fixture['machine_id'], 'name': 'Temperature setpoint', 'parameter': 'melt_temperature',
            'quantity_kind': 'absolute_temperature', 'unit': 'C', 'location': 'Synthetic controller setting',
            'semantics': 'setpoint', 'sample_interval_ms': 1000, 'calibration_status': 'not_applicable',
        })
        interface = self.record('interface_capability', {
            'machine_id': fixture['machine_id'], 'protocol': 'euromap63_file', 'mode': 'read_only',
            'source_kind': 'simulator', 'source_mappings': {'Pressure': pressure['id'], 'TemperatureSetting': setpoint['id']},
        })
        session = self.record('acquisition_session', {
            'work_order_id': fixture['work_order_ids'][0], 'interface_id': interface['id'],
            'started_at': '2026-10-28T12:00:00+00:00', 'status': 'open', 'freshness_timeout_s': 60,
        })
        source = self.artifact(json.dumps([{'cycle_number': 101, 'started_at': '2026-10-28T12:00:00+00:00',
            'status': 'completed', 'Pressure': 450, 'TemperatureSetting': 230}]), 'export.json', media_type='application/json')
        acquired = self.job('ingest_gateway_export', {'session_id': session['id'], 'artifact_id': source['id'], 'format': 'json'})
        self.assertEqual(acquired['status'], 'succeeded', acquired)
        imported = self.fetch_record(acquired['result_record_id'])['payload']
        cycle = self.fetch_record(imported['cycle_ids'][0])
        self.assertEqual(cycle['payload']['actuals'], {'pack_pressure': {'value': 450, 'unit': 'bar'}})
        self.assertFalse(imported['writes_enabled'])
        package = self.get('/api/export/' + quote(cycle['id']))
        self.assertTrue({source['id'], session['id'], interface['id']} <= {r['id'] for r in package['records']})
        before = self.count()
        self.post('/api/operations/apply_machine_change', {'session_id': session['id']}, expected=422)
        self.assertEqual(self.count(), before)
