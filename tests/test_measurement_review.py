"""Independent source-bound and numerical review regressions.

These use a fresh Service ledger and source artifacts, with no upstream NCP
runtime. Reference outcomes follow analytical covariance and interval laws.
"""
from copy import deepcopy
import http.client
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest

from polyforge.ledger import canonical
from polyforge.measurement_math import propagate_covariance, residual_comparison
from polyforge.service import Service
from polyforge.server import make_server
from polyforge.mcp import serve_stdio


class MeasurementIndependentReviewTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.service = Service(Path(temporary.name) / 'measurement-review.sqlite3')
        self.source = self.service.record('source', {
            'title': 'Independent numerical measurement review', 'origin': 'local',
            'content': 'Synthetic analytical controls only.', 'nature': 'synthetic',
            'permitted_uses': ['research'],
        })
        self.material = self.service.record('material', {'name': 'Review ASA', 'family': 'ASA'})
        scope = {key: None for key in ('grade_id', 'formulation_id', 'lot_id',
                                      'machine_id', 'work_order_id', 'specimen_id')}
        scope['material_id'] = self.material['id']
        self.model = self.service.record('measurement_model', {
            'name': 'Independent scalar identity', 'profile': 'linear_combination',
            'input_axes': [{'axis_id': 'indication', 'quantity': 'length', 'unit': 'mm'}],
            'output_axes': [{'axis_id': 'dimension', 'quantity': 'length', 'unit': 'mm'}],
            'parameters': {'matrix': [[1]], 'offset': [0]}, 'scope': scope,
            'method_revision': 'independent-review/1', 'frame_id': 'fixture-review/1',
            'reference_state': 'declared_23C', 'source_ids': [self.source['id']],
        })

    def document(self, value, variance):
        model = self.model['payload']
        return {'schema': 'polyforge.measurement_input/0.1',
                'model_id': self.model['id'], 'model_hash': self.model['hash'],
                'scope': deepcopy(model['scope']), 'axis_ids': ['indication'], 'units': ['mm'],
                'values': [value], 'covariance': None if variance is None else [[variance]],
                'covariance_basis': 'unknown' if variance is None else 'full_joint_source_declared',
                'method_revision': model['method_revision'], 'frame_id': model['frame_id'],
                'reference_state': model['reference_state'],
                'source_timestamp': '2026-10-29T10:00:00Z',
                'capture_timestamp': '2026-10-29T10:00:01Z',
                'axis_context': [{'quality': 'good', 'semantics': 'declared',
                                  'calibration_status': 'not_applicable', 'calibration_ref': None}]}

    def analyze(self, document, parents=None):
        artifact = self.service.artifacts.put(canonical(document).encode(), 'review-measurement.json',
            'application/json', parents if parents is not None else [self.source['id']],
            {'nature': 'synthetic', 'permitted_uses': ['research']})
        return self.service.operate('analyze_measurement_evidence', {
            'model_id': self.model['id'], 'artifact_id': artifact['id'],
            'as_of': '2026-10-29T10:00:10Z',
        })['record']

    def conform(self, analysis, lower, upper, factor=1):
        limits = self.service.record('measurement_limits', {
            'name': 'Independent scalar limits', 'model_id': self.model['id'],
            'coverage_factor': factor,
            'bounds': [{'axis_id': 'dimension', 'lower': lower, 'upper': upper}],
            'source_ids': [self.source['id']],
        })
        return self.service.operate('assess_measurement_conformance', {
            'analysis_id': analysis['id'], 'limits_id': limits['id'],
        })['result']

    def local_server(self):
        server = make_server(self.service.ledger.path, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def test_http_nonzero_model_coefficient_cannot_parse_as_false_zero(self):
        server = self.local_server()
        raw = canonical({'kind': 'measurement_model',
                         'data': self.model['payload']['input_snapshot']}).encode()
        self.assertIn(b'"matrix":[[1]]', raw)
        raw = raw.replace(b'"matrix":[[1]]', b'"matrix":[[1e-400]]')
        before = len(self.service.ledger.list())
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=5)
        try:
            connection.request('POST', '/api/records', body=raw,
                               headers={'Content-Type': 'application/json'})
            response = connection.getresponse()
            body = json.loads(response.read())
            self.assertEqual(response.status, 422, body)
        finally:
            connection.close()
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_mcp_nonzero_model_coefficient_cannot_be_reserialized_as_false_zero(self):
        server = self.local_server()
        raw = canonical({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
            'name': 'materials.register_record_revision', 'arguments': {
                'kind': 'measurement_model', 'data': self.model['payload']['input_snapshot']}}})
        self.assertIn('"matrix":[[1]]', raw)
        raw = raw.replace('"matrix":[[1]]', '"matrix":[[1e-400]]')
        before = len(self.service.ledger.list())
        output = io.StringIO()
        serve_stdio(f'http://127.0.0.1:{server.server_port}', io.StringIO(raw + '\n'), output)
        response = json.loads(output.getvalue())
        self.assertTrue('error' in response or response.get('result', {}).get('isError'), response)
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_nonzero_interval_cannot_collapse_into_extreme_point_limits(self):
        # A positive width around a point can never be contained by that point.
        # Decimal addition with fixed precision must not erase the width.
        analysis = self.analyze(self.document(1e150, 1e-300))
        result = self.conform(analysis, 1e150, 1e150, factor=1e-100)
        self.assertEqual(result['status'], 'unresolved')
        self.assertEqual(result['rows'][0]['status'], 'unresolved')

    def test_negative_extreme_point_limits_also_preserve_positive_width(self):
        analysis = self.analyze(self.document(-1e150, 1e-300))
        result = self.conform(analysis, -1e150, -1e150, factor=1e-100)
        self.assertEqual(result['status'], 'unresolved')

    def test_original_json_nonzero_covariance_cannot_parse_as_false_zero(self):
        raw = canonical(self.document(0, 1)).encode()
        self.assertIn(b'"covariance":[[1]]', raw)
        raw = raw.replace(b'"covariance":[[1]]', b'"covariance":[[1e-400]]')
        artifact = self.service.artifacts.put(raw, 'underflowing-covariance.json',
            'application/json', [self.source['id']],
            {'nature': 'synthetic', 'permitted_uses': ['research']})
        with self.assertRaises(ValueError):
            self.service.operate('analyze_measurement_evidence', {
                'model_id': self.model['id'], 'artifact_id': artifact['id'],
                'as_of': '2026-10-29T10:00:10Z',
            })

    def test_original_json_nonzero_value_cannot_parse_as_false_zero(self):
        raw = canonical(self.document(1, 0)).encode()
        self.assertIn(b'"values":[1]', raw)
        raw = raw.replace(b'"values":[1]', b'"values":[1e-400]')
        artifact = self.service.artifacts.put(raw, 'underflowing-indication.json',
            'application/json', [self.source['id']],
            {'nature': 'synthetic', 'permitted_uses': ['research']})
        with self.assertRaises(ValueError):
            self.service.operate('analyze_measurement_evidence', {
                'model_id': self.model['id'], 'artifact_id': artifact['id'],
                'as_of': '2026-10-29T10:00:10Z',
            })

    def test_source_parent_cannot_hide_known_conflicting_material_identity(self):
        other = self.service.record('material', {'name': 'Different review PP', 'family': 'PP'})
        other_source = self.service.record('source', {
            'title': 'Explicit other-material numerical source', 'origin': 'local',
            'content': 'This source belongs to the other material.', 'nature': 'synthetic',
            'permitted_uses': ['research'], 'material_id': other['id'],
        }, [other['id']])
        with self.assertRaises(ValueError):
            self.analyze(self.document(5, 1), parents=[other_source['id']])

    def test_invalid_utc_offset_minutes_are_not_silently_normalized(self):
        for field in ('source_timestamp', 'capture_timestamp'):
            document = self.document(5, 1)
            # datetime.fromisoformat accepts +00:60 as +01:00, but this is not
            # the declared ISO timestamp syntax and must not silently change it.
            document[field] = '2026-10-29T10:00:00+00:60'
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.analyze(document)

    def test_unknown_calibration_cannot_be_overridden_by_zero_uncertainty(self):
        document = self.document(5, 0)
        document['axis_context'][0] = {'quality': 'good', 'semantics': 'measured',
            'calibration_status': 'unverified', 'calibration_ref': None}
        analysis = self.analyze(document)
        self.assertFalse(analysis['payload']['context_complete'])
        result = self.conform(analysis, 5, 5)
        self.assertEqual(result['status'], 'unresolved')
        self.assertFalse(result['physical_qualification_established'])

    def test_forged_saved_result_cannot_turn_unknown_into_zero_covariance(self):
        analysis = self.analyze(self.document(5, None))
        payload = deepcopy(analysis['payload'])
        payload.update(covariance=[[0.]], standard_uncertainties=[0.], status='computed')
        forged = self.service.ledger.append('measurement_analysis', payload, analysis['parents'])
        with self.assertRaises(ValueError):
            self.service.operate('verify_measurement_analysis', {'analysis_id': forged['id']})
        with self.assertRaises(ValueError):
            self.conform(forged, 5, 5)

    def test_correlated_large_cancellation_retains_tiny_independent_variance(self):
        # Two copies of the same large error cancel; a separate error remains.
        covariance = [[1e150, 1e150, 0], [1e150, 1e150, 0], [0, 0, 1e-300]]
        result = propagate_covariance([[1, -1, 1]], covariance)
        self.assertEqual(result['covariance'], [[1e-300]])
        self.assertEqual(result['standard_uncertainties'], [1e-150])

    def test_negative_observation_prediction_correlation_increases_residual_variance(self):
        result = residual_comparison([8], [5], [[4, -3], [-3, 9]])
        self.assertEqual(result['values'], [3.])
        self.assertEqual(result['covariance'], [[19.]])
        self.assertEqual(result['budgets'][0]['cross_terms'][0]['value'], 6.)


if __name__ == '__main__':
    unittest.main()
