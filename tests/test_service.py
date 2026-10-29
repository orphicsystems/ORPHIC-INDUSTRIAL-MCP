"""Integration checks for scientific operations and persistent evidence lineage."""
import tempfile
import unittest
from pathlib import Path

from polyforge.service import Service


def campaign_data():
    return {
        'name': 'Traceable synthetic cure study',
        'family': 'silicone.addition_cure',
        'formulation': {
            'basis': 'mass_as_supplied',
            'ingredients': [
                {'id': 'vinyl', 'amount': 100, 'reactive': {
                    'vinyl_mol_per_kg': 0.1, 'hydride_mol_per_kg': 0,
                    'basis': 'as_supplied'}},
                {'id': 'hydride', 'amount': 10, 'reactive': {
                    'vinyl_mol_per_kg': 0, 'hydride_mol_per_kg': 1,
                    'basis': 'as_supplied'}},
            ],
        },
        'requirements': [
            {'property': 'conversion_proxy', 'min': 0.9, 'unit': 'fraction',
             'method_revision': 'toy-cure/1'},
        ],
        'adapter': 'simulation',
    }


def synthetic_observation():
    return {
        'nature': 'synthetic', 'channel': 'synthetic_generator',
        'property': 'conversion_proxy', 'value': 0.99, 'unit': 'fraction',
        'method_revision': 'toy-cure/1', 'model_revision': 'toy-model/1',
    }


class ServiceFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'ledger.sqlite3'
        self.service = Service(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def source(self):
        return self.service.record('source', {
            'title': 'Synthetic supplier example', 'content': 'Demonstration text',
            'origin': 'supplier', 'permitted_uses': ['research'],
        })



class ServiceTests(ServiceFixture):
    def campaign(self):
        return self.service.record('campaign', campaign_data())

    def plan(self):
        campaign = self.campaign()
        response = self.service.operate('compile_campaign', {'campaign_id': campaign['id']})
        self.assertEqual(response['result']['status'], 'ready')
        return response['record']

    def test_source_requires_data_rights(self):
        with self.assertRaises(ValueError):
            self.service.record('source', {
                'title': 'No permitted use', 'content': 'Restricted', 'origin': 'supplier',
            })
        self.assertEqual(self.service.ledger.list(), [])

    def test_reference_must_have_expected_kind(self):
        source = self.source()
        with self.assertRaises(ValueError):
            self.service.record('grade', {
                'name': 'Bad linkage', 'material_id': source['id'],
                'supplier': 'Demo supplier', 'specification_revision': '1',
            })
        self.assertEqual(len(self.service.ledger.list()), 1)

    def test_physical_observation_requires_specimen(self):
        observation = synthetic_observation()
        observation.update(nature='physical', channel='manual')
        with self.assertRaises(ValueError):
            self.service.operate('normalize_observation', observation)
        self.assertEqual(self.service.ledger.list(), [])

    def test_synthetic_observation_cannot_pass_physical_verification(self):
        campaign = self.campaign()
        response = self.service.operate('normalize_observation', synthetic_observation())
        decision = self.service.operate('verify_requirement', {
            'campaign_id': campaign['id'],
            'observation_ids': [response['record']['id']],
        })
        self.assertEqual(decision['result']['status'], 'inconclusive')
        self.assertEqual(decision['result']['production_status'], 'NOT_QUALIFIED')

    def test_execution_retry_keeps_both_attempts(self):
        plan = self.plan()
        first = self.service.record('execution', {
            'plan_id': plan['id'], 'status': 'failed', 'nature': 'synthetic',
            'deviation': 'Solver interrupted',
        })
        second = self.service.record('execution', {
            'plan_id': plan['id'], 'status': 'completed', 'nature': 'synthetic',
        })
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(self.service.ledger.get(first['id'])['payload']['status'], 'failed')
        self.assertEqual(self.service.ledger.get(second['id'])['payload']['status'], 'completed')

    def test_export_preserves_lineage_across_restart(self):
        source = self.source()
        claim = self.service.record('claim', {
            'text': 'An illustrative supplier assertion', 'source_id': source['id'],
            'scope': {'grade': 'fictional'},
        })
        reopened = Service(self.path)
        package = reopened.ledger.package(claim['id'])
        self.assertEqual(package['root'], claim['id'])
        self.assertEqual({r['id'] for r in package['records']}, {source['id'], claim['id']})
        self.assertTrue(package['integrity']['valid'])

    def test_unknown_operation_does_not_append(self):
        with self.assertRaises(ValueError):
            self.service.operate('actuate_molding_machine', {})
        self.assertEqual(self.service.ledger.list(), [])

    def test_failed_compilation_cannot_start_execution(self):
        data = campaign_data()
        data['adapter'] = 'unavailable_robot'
        campaign = self.service.record('campaign', data)
        response = self.service.operate('compile_campaign', {'campaign_id': campaign['id']})
        self.assertEqual(response['result']['status'], 'blocked')
        with self.assertRaises(ValueError):
            self.service.record('execution', {
                'plan_id': response['record']['id'], 'status': 'running',
                'nature': 'synthetic',
            })

    def test_cure_worker_cannot_run_against_unbound_manual_plan(self):
        data = campaign_data()
        data['adapter'] = 'manual_protocol'
        data['family'] = 'thermoplastic'
        campaign = self.service.record('campaign', data)
        plan = self.service.operate('compile_campaign', {'campaign_id': campaign['id']})['record']
        with self.assertRaises(ValueError):
            self.service.operate('simulate_cure', {'plan_id': plan['id']})

    def test_source_content_is_retained(self):
        source = self.source()
        reopened = Service(self.path)
        self.assertEqual(reopened.ledger.get(source['id'])['payload']['content'],
                         'Demonstration text')
        self.assertTrue(reopened.state()['integrity']['valid'])


class PhysicalEvidenceTests(ServiceFixture):
    """Conservative screening exercises the real persisted genealogy."""
    def physical_chain(self, nature='physical', requirement_unit='MPa'):
        material = self.service.record('material', {
            'name': 'Illustrative silicone', 'family': 'silicone.addition_cure',
        })
        grade = self.service.record('grade', {
            'name': 'Research grade', 'material_id': material['id'],
            'supplier': 'Example supplier', 'specification_revision': '1',
        })
        lot = self.service.record('lot', {'name': 'Lot A', 'grade_id': grade['id']})
        data = campaign_data()
        data['adapter'] = 'manual_protocol'
        data['requirements'] = [{
            'property': 'tensile_strength', 'min': 5000 if requirement_unit=='kPa' else 5, 'unit': requirement_unit,
            'method_revision': 'tensile/1',
            'conditions': {'temperature_c': 23}, 'scope': {'lot_id': lot['id']},
        }]
        campaign = self.service.record('campaign', data)
        plan = self.service.operate('compile_campaign', {'campaign_id': campaign['id']})['record']
        execution = self.service.record('execution', {
            'plan_id': plan['id'], 'status': 'completed', 'nature': nature,
        })
        specimen = self.service.record('specimen', {
            'name': 'Specimen A1', 'execution_id': execution['id'],
            'lot_id': lot['id'], 'method_revision': 'tensile/1',
            'conditions': {'temperature_c': 23},
        })
        return campaign, specimen, lot

    def reading(self, specimen, lot, value, **overrides):
        data = {
            'nature': 'physical', 'channel': 'manual', 'property': 'tensile_strength',
            'value': value, 'unit': 'MPa', 'uncertainty': 0.2, 'uncertainty_unit': 'MPa',
            'specimen_id': specimen['id'], 'method_revision': 'tensile/1',
            'conditions': {'temperature_c': 23}, 'scope': {'lot_id': lot['id']},
        }
        data.update(overrides)
        return self.service.operate('normalize_observation', data)['record']

    def decision(self, campaign, observation):
        return self.service.operate('verify_requirement', {
            'campaign_id': campaign['id'], 'observation_ids': [observation['id']],
        })['result']

    def test_physical_screening_passes_only_with_matching_context(self):
        campaign, specimen, lot = self.physical_chain()
        observation = self.reading(specimen, lot, 5.5)
        result = self.decision(campaign, observation)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['production_status'], 'NOT_QUALIFIED')
        self.assertEqual(result['criteria'][0]['evidence_ids'], [observation['id']])
        package = self.service.ledger.package(observation['id'])
        self.assertIn(campaign['id'], {r['id'] for r in package['records']})

    def test_physical_screening_fails_outside_uncertainty_bound(self):
        campaign, specimen, lot = self.physical_chain()
        observation = self.reading(specimen, lot, 4.5)
        self.assertEqual(self.decision(campaign, observation)['status'], 'fail')

    def test_boundary_overlap_is_inconclusive(self):
        campaign, specimen, lot = self.physical_chain()
        observation = self.reading(specimen, lot, 5.1)
        self.assertEqual(self.decision(campaign, observation)['status'], 'inconclusive')

    def test_changed_conditions_rejected_at_ingestion(self):
        _, specimen, lot = self.physical_chain()
        before = len(self.service.ledger.list())
        with self.assertRaises(ValueError):
            self.reading(specimen, lot, 5.5, conditions={'temperature_c': 80})
        self.assertEqual(len(self.service.ledger.list()), before)

    def test_observation_without_uncertainty_cannot_pass(self):
        campaign, specimen, lot = self.physical_chain()
        observation = self.service.operate('normalize_observation', {
            'nature': 'physical', 'channel': 'manual', 'property': 'tensile_strength',
            'value': 10, 'unit': 'MPa', 'specimen_id': specimen['id'],
            'method_revision': 'tensile/1', 'conditions': {'temperature_c': 23},
            'scope': {'lot_id': lot['id']},
        })['record']
        self.assertEqual(self.decision(campaign, observation)['status'], 'inconclusive')

    def test_synthetic_execution_cannot_supply_physical_evidence(self):
        _, specimen, lot = self.physical_chain(nature='synthetic')
        with self.assertRaises(ValueError):
            self.reading(specimen, lot, 10)

    def test_same_method_different_campaign_not_interchangeable(self):
        campaign, specimen, lot = self.physical_chain()
        observation = self.reading(specimen, lot, 5.5)
        another = self.service.record('campaign', dict(campaign['payload'], name='Another study'))
        self.assertEqual(self.decision(another, observation)['status'], 'inconclusive')

    def test_claim_cannot_widen_source_permissions(self):
        source = self.source()
        claim = self.service.record('claim', {
            'source_id': source['id'], 'text': 'Example', 'scope': {'grade': 'example'},
            'permitted_uses': ['research', 'commercial_training'],
        })
        self.assertEqual(claim['payload']['permitted_uses'], ['research'])

    def test_observation_cannot_relabel_specimen_lot(self):
        _, specimen, lot = self.physical_chain()
        grade_id = lot['payload']['grade_id']
        another_lot = self.service.record('lot', {'name': 'Lot B', 'grade_id': grade_id})
        with self.assertRaises(ValueError):
            self.reading(specimen, lot, 5.5, scope={'lot_id': another_lot['id']})

    def test_equivalent_pressure_units_compare_after_conversion(self):
        campaign, specimen, lot = self.physical_chain(requirement_unit='kPa')
        observation = self.reading(specimen, lot, 5.5)
        self.assertEqual(self.decision(campaign,observation)['status'], 'pass')
