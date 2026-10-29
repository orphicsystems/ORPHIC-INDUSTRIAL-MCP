"""The platform directory reflects authoritative contracts without probing workers."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from polyforge.catalog import catalog


class CatalogTests(unittest.TestCase):
    def test_every_current_service_operation_is_covered_once(self):
        from polyforge.service import Service
        with tempfile.TemporaryDirectory() as temp:
            service = Service(Path(temp) / 'catalog.sqlite3')
            names = service.operation_names()
            before = service.ledger.list()
            with patch.object(service.adapters, 'capabilities', side_effect=AssertionError('Worker probe')):
                domains = catalog(names)
            advertised = [operation for domain in domains for operation in domain['operations']]
            self.assertEqual(set(advertised), names)
            self.assertEqual(len(advertised), len(names))
            self.assertEqual(service.ledger.list(), before)
            by_id = {domain['id']: domain for domain in domains}
            self.assertIn('transform_materials', by_id['material_transformer']['operations'])
            self.assertIn('compile_material_research', by_id['material_discovery']['operations'])
            self.assertIn('evaluate_supply_scenario', by_id['supply']['operations'])
            self.assertIn('run_md', by_id['scientific_workers']['operations'])
            self.assertIn('apply_machine_change', by_id['gateway']['operations'])

    def test_filtered_registry_does_not_advertise_other_available_contracts(self):
        names = {'fit_material_model', 'run_md', 'import_geometry'}
        domains = catalog(names)
        self.assertEqual({domain['id'] for domain in domains},
                         {'material_discovery', 'scientific_workers', 'geometry'})
        self.assertEqual({name for domain in domains for name in domain['operations']}, names)
        self.assertTrue(all(domain['operations'] for domain in domains))

    def test_unclassified_registered_operations_remain_visible_as_platform(self):
        names = {'compile_computational_program', 'require_program_result', 'future_registered_operation'}
        domains = catalog(names)
        self.assertEqual(len(domains), 1)
        self.assertEqual(domains[0]['id'], 'platform')
        self.assertEqual(domains[0]['operations'], sorted(names))

    def test_order_is_stable_and_responses_do_not_share_mutable_state(self):
        names = ['run_md', 'transform_materials', 'validate_formulation', 'custom_operation', 'run_md']
        first = catalog(iter(names))
        second = catalog(reversed(names))
        self.assertEqual(first, second)
        self.assertEqual([domain['id'] for domain in first], sorted(domain['id'] for domain in first))
        self.assertTrue(all(domain['operations'] == sorted(domain['operations']) for domain in first))
        first[0]['name'] = 'Changed client label'
        first[0]['operations'].append('unregistered_invention')
        self.assertEqual(catalog(names), second)

    def test_empty_registry_has_no_advertised_domains(self):
        self.assertEqual(catalog([]), [])

    def test_material_science_and_downstream_supply_have_distinct_responsibilities(self):
        domains={d['id']:d for d in catalog({'simulate_cure','run_md','fit_material_model',
            'evaluate_supply_scenario','export_material_package','compile_computational_program'})}
        self.assertEqual(domains['scientific_workers']['intelligence_layer'],'materials_and_process_development')
        self.assertEqual(domains['material_discovery']['intelligence_layer'],'materials_and_process_development')
        self.assertEqual(domains['foundation']['intelligence_layer'],'materials_and_process_development')
        self.assertEqual(domains['supply']['intelligence_layer'],'supply_operations')
        self.assertEqual(domains['packages']['intelligence_layer'],'shared_evidence_and_governance')
        self.assertEqual(domains['platform']['intelligence_layer'],'shared_evidence_and_governance')
        self.assertEqual({op for d in domains.values() for op in d['operations']},
            {'simulate_cure','run_md','fit_material_model','evaluate_supply_scenario','export_material_package','compile_computational_program'})

    def test_fresh_import_and_catalog_do_not_launch_workers_or_import_service(self):
        script = """
import socket
import subprocess
import sys
from unittest.mock import patch
with patch.object(subprocess, 'Popen', side_effect=AssertionError('Unexpected process')), \\
     patch.object(socket, 'create_connection', side_effect=AssertionError('Unexpected network')):
    from polyforge.catalog import catalog
    domains = catalog({'run_md', 'read_opcua', 'fit_material_model'})
assert 'polyforge.service' not in sys.modules
assert {name for domain in domains for name in domain['operations']} == {'run_md', 'read_opcua', 'fit_material_model'}
"""
        completed = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True,
                                   timeout=30, cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
