"""Integration tests for the bounded v0.3 software-review fixture."""
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from polyforge.engine_demo import seed_engine
from polyforge.platform_demo import CURVE_BYTES, KEY, PART_OBJ, seed_platform
from polyforge.service import Service


class PlatformDemoTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name) / 'platform.sqlite3'
        self.service = Service(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def seed(self):
        return seed_platform(self.service, include_optional_adapters=False)

    def test_idempotent_restart_preserves_original_records(self):
        original = self.service.record('source', {'title': 'User-owned evidence', 'content': 'Keep exactly',
            'origin': 'local', 'permitted_uses': ['research']})
        first = self.seed()
        hashes = {r['id']: r['hash'] for r in self.service.ledger.list()}
        reopened = Service(self.path)
        second = seed_platform(reopened)  # Must not run newly available optional tools on a repeat.
        self.assertTrue(first['created'])
        self.assertFalse(second['created'])
        self.assertEqual({k: v for k, v in first.items() if k != 'created'},
                         {k: v for k, v in second.items() if k != 'created'})
        self.assertEqual(hashes, {r['id']: r['hash'] for r in reopened.ledger.list()})
        self.assertEqual(reopened.ledger.get(original['id'])['payload']['content'], 'Keep exactly')
        self.assertTrue(reopened.ledger.verify_chain()['valid'])

    def test_original_files_curve_units_censoring_and_permissions(self):
        ids = self.seed()
        self.assertEqual(self.service.artifacts.read(ids['curve_artifact_id']), CURVE_BYTES)
        curve = self.service.ledger.get(ids['curve_transform_id'])['payload']
        self.assertEqual(curve['features']['trapezoidal_area'], 8)
        self.assertEqual(curve['features']['area_unit'], 'g*s')
        self.assertEqual(curve['nature'], 'synthetic')
        readings = [self.service.ledger.get(key)['payload'] for key in ids['imported_observation_ids']]
        self.assertEqual(readings[0]['qualifier'], '<')
        self.assertEqual(readings[0]['value'], 0.1)
        self.assertTrue(all(row['nature'] == 'synthetic' for row in readings))
        source = self.service.ledger.get(ids['source_id'])
        package = self.service.ledger.package(ids['curve_transform_id'])
        self.assertIn(source['id'], {r['id'] for r in package['records']})
        self.assertEqual(curve['permitted_uses'], ['research'])

    def test_fictional_physics_and_single_grade_candidate_preserve_limits(self):
        ids = self.seed()
        physics = self.service.ledger.get(ids['physics_result_id'])['payload']
        self.assertEqual(physics['nature'], 'synthetic')
        self.assertEqual(physics['viscosity'], {'value': 500.0, 'unit': 'Pa*s'})
        self.assertEqual(physics['calibration_status'], 'UNVERIFIED_PARAMETER_CARD')
        self.assertEqual(physics['qualification'], 'NOT_QUALIFIED')
        design = self.service.ledger.get(ids['design_proposal_id'])['payload']
        self.assertEqual(design['enumerated_count'], 3)
        self.assertEqual(design['feasible_count'], 1)
        self.assertEqual(design['selected'][0]['formulation']['ingredients'][0]['amount'], 100)
        self.assertEqual(design['selected'][0]['grade_ids'], [ids['grade_id']])
        self.assertFalse(design['physical_execution_authorized'])
        manufacturing = self.service.ledger.get(ids['manufacturing_plan_id'])['payload']
        self.assertFalse(manufacturing['plan']['machine_write_enabled'])
        self.assertFalse(manufacturing['plan']['execution_authorized'])
        self.assertTrue(all(item['registered'] is False for item in manufacturing['physics_models']))

    def test_holdout_and_synthetic_qualification_boundaries(self):
        ids = self.seed()
        dataset = self.service.ledger.get(ids['dataset_id'])['payload']
        training = {row['lot_id'] for row in dataset['rows'] if row['split'] == 'train'}
        holdout = {row['lot_id'] for row in dataset['rows'] if row['split'] == 'holdout'}
        self.assertFalse(training & holdout)
        model = self.service.ledger.get(ids['bayesian_model_id'])['payload']
        self.assertEqual(model['nature'], 'synthetic')
        self.assertEqual(model['holdout']['count'], 7)
        hypothesis = self.service.ledger.get(ids['hypothesis_evaluation_id'])['payload']
        self.assertFalse(hypothesis['truth_established'])
        self.assertEqual(hypothesis['assessment'], 'unreviewed')
        evaluation = self.service.ledger.get(ids['qualification_evaluation_id'])['payload']
        self.assertEqual(evaluation['status'], 'inconclusive')
        self.assertFalse(evaluation['release_granted'])
        self.assertEqual(evaluation['evidence_nature'], 'unestablished')
        self.assertTrue(evaluation['ignored_evidence'])
        self.assertFalse(self.service.ledger.list('release_decision'))
        self.assertFalse(self.service.ledger.list('command_attempt'))
        self.assertFalse(any(r['kind'] in {'observation','inspection'} and r['payload'].get('nature') == 'physical'
                             for r in self.service.ledger.list()))

    def test_geometry_motion_and_quote_are_retained_declarations(self):
        ids = self.seed()
        self.assertEqual(self.service.artifacts.read(ids['part_geometry_artifact_id']), PART_OBJ)
        geometry = self.service.ledger.get(ids['part_scene_id'])['payload']
        self.assertEqual(len(geometry['positions']), 8)
        self.assertEqual(len(geometry['triangles']), 12)
        self.assertEqual(geometry['bounds'], {'min': [0, 0, 0], 'max': [80, 55, 20]})
        self.assertEqual(geometry['unit'], 'mm')
        self.assertEqual(geometry['nature'], 'synthetic')
        motion = self.service.ledger.get(ids['trajectory_scene_id'])['payload']
        self.assertEqual([f['time_s'] for f in motion['frames']], [0, 1, 2])
        self.assertEqual(motion['nature'], 'synthetic')
        offer = self.service.ledger.get(ids['offer_id'])['payload']
        self.assertEqual(offer['publication_status'], 'not_published')
        quote = self.service.ledger.get(ids['quote_assessment_id'])['payload']
        expected = (100 / .95 * 5 + 100 + 200 + 100) / 100
        self.assertTrue(math.isclose(quote['allocated_unit_cost'], expected))
        self.assertIn('Declared', quote['assumptions'])

    def test_marker_links_every_returned_identity(self):
        ids = self.seed()
        marker = self.service.ledger.list('platform_demo')[-1]
        self.assertEqual(marker['payload']['demo_key'], KEY)
        self.assertEqual(marker['payload']['physical_experiments_claimed'], 0)
        self.assertFalse(marker['payload']['machine_write_enabled'])
        references = []
        for key, value in ids.items():
            if key == 'created':
                continue
            references.extend(value if isinstance(value, list) else [value])
        self.assertTrue(set(references) <= set(marker['parents']))
        package = self.service.ledger.package(marker['id'])
        self.assertTrue(set(references) <= {r['id'] for r in package['records']})
        self.assertEqual(marker['payload']['optional_tools'], [{'status': 'not_requested'}])

    def test_concurrent_callers_reuse_one_marker(self):
        def run(_):
            return seed_platform(Service(self.path), include_optional_adapters=False)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(run, range(3)))
        self.assertEqual(sum(r['created'] for r in results), 1)
        self.assertEqual(len({r['source_id'] for r in results}), 1)
        self.assertEqual(len(self.service.ledger.list('platform_demo')), 1)
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_unavailable_and_failed_optional_tools_are_not_successes(self):
        class Unavailable:
            def capabilities(self):
                return [{'name': name, 'registered': False, 'reason': 'Not configured in this test'}
                        for name in ('PolyMetriX','COSMolKit')]
            def operate(self, *args):
                raise AssertionError('Unavailable tool must not execute')
        self.service.adapters = Unavailable()
        ids = seed_platform(self.service)
        self.assertEqual(ids['adapter_result_ids'], [])
        statuses = self.service.ledger.list('platform_demo')[-1]['payload']['optional_tools']
        self.assertTrue(all(row['status'] == 'unavailable' for row in statuses))

        with TemporaryDirectory() as other:
            service = Service(Path(other) / 'failure.sqlite3')
            class Failing:
                def capabilities(self):
                    return [{'name': name, 'registered': True} for name in ('PolyMetriX','COSMolKit')]
                def operate(self, *args):
                    raise ValueError('Controlled local worker failure')
            service.adapters = Failing()
            failed_ids = seed_platform(service)
            self.assertEqual(failed_ids['adapter_result_ids'], [])
            self.assertFalse(service.ledger.list('descriptor_result'))
            self.assertFalse(service.ledger.list('molecular_analysis'))
            statuses = service.ledger.list('platform_demo')[-1]['payload']['optional_tools']
            self.assertTrue(all(row['status'] == 'failed' for row in statuses))

    def test_extension_failure_rolls_back_without_modifying_engine_fixture(self):
        seed_engine(self.service)
        before = {r['id']: r['hash'] for r in self.service.ledger.list()}
        original = self.service.operate
        def failing(operation, data):
            if operation == 'evaluate_viscosity':
                raise ValueError('Controlled fixture interruption')
            return original(operation, data)
        with patch.object(self.service, 'operate', side_effect=failing):
            with self.assertRaisesRegex(ValueError, 'Controlled fixture interruption'):
                self.seed()
        self.assertEqual(before, {r['id']: r['hash'] for r in self.service.ledger.list()})
        self.assertFalse(self.service.ledger.list('platform_demo'))
        self.assertFalse(self.service.ledger.list('physics_model'))
        self.assertTrue(self.seed()['created'])


if __name__ == '__main__':
    unittest.main()
