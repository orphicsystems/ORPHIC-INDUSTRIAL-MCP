"""Governance audits reflect real records without promoting plans to production."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.governance import Governance, OPERATIONS, STATUSES
from polyforge.service import Service


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.temp.name) / 'ledger.sqlite3')
        self.governance = Governance(self.service)
        self.ledger = self.service.ledger
        self.backends = [{'name': name, 'installed': False, 'registered': False, 'adapter_registered': False,
                          'operations': [], 'reason': 'Explicitly unbound fixture worker'}
                         for name in ('PolyMetriX', 'PolyConstruct', 'COSMolKit', 'molrs', 'GROMACS')]
        self.capabilities = patch.object(self.service.adapters, 'capabilities', return_value=self.backends)
        self.capabilities.start()
        self.material = self.service.record('material', {'name': 'Fixture polymer', 'family': 'thermoplastic', 'nature': 'physical'})
        self.grade = self.service.record('grade', {'name': 'Fixture grade', 'material_id': self.material['id'], 'nature': 'physical',
                                                  'supplier': 'Declared fixture', 'specification_revision': 'r1'})
        self.lot = self.service.record('lot', {'name': 'Fixture lot', 'grade_id': self.grade['id'], 'nature': 'physical'})
        self.part = self.service.record('part', {'name': 'Fixture housing', 'grade_id': self.grade['id'],
                                                'family': 'thermoplastic', 'process': 'injection_moulding'})
        self.assembly = self.service.record('assembly', {'name': 'Fixture assembly', 'application_profile': 'outdoor_sensor',
            'components': [{'part_id': self.part['id'], 'quantity': 1}]})
        self.machine = self.service.record('machine', {'name': 'Declared fixture cell', 'manufacturer': 'Fixture', 'model': 'Fixture',
            'controller_revision': 'r1', 'processes': ['injection_moulding'], 'nature': 'physical', 'interfaces': []})
        self.tool = self.service.record('tool', {'name': 'Fixture tool', 'part_id': self.part['id'],
            'process': 'injection_moulding', 'cavity_count': 2})
        self.recipe = self.service.record('recipe', {'name': 'Fixture recipe', 'machine_id': self.machine['id'], 'tool_id': self.tool['id'],
            'parameters': {'pack_pressure': {'value': 45, 'unit': 'MPa'}}})
        self.order_data = {'name': 'Planned fixture order', 'assembly_id': self.assembly['id'], 'part_id': self.part['id'],
            'machine_id': self.machine['id'], 'tool_id': self.tool['id'], 'recipe_id': self.recipe['id'], 'lot_id': self.lot['id'],
            'target_quantity': 2, 'nature': 'physical'}
        self.order = self.service.record('work_order', self.order_data)

    def tearDown(self):
        self.capabilities.stop()
        self.temp.cleanup()

    def cycle(self, index, status='completed', actuals=None):
        return self.service.record('cycle', {'work_order_id': self.order['id'], 'cycle_number': index, 'status': status,
            'started_at': '2026-10-28T12:00:00+00:00', 'nature': 'physical', 'capture_channel': 'manual',
            'actuals': {'pack_pressure': {'value': 45, 'unit': 'MPa'}} if actuals is None else actuals})

    def report(self, **data):
        return self.governance.operate('audit_work_orders', data)['result']

    def revise(self, changes=None, **overrides):
        data = {'work_order_id': self.order['id'], 'changes': {'target_quantity': 8} if changes is None else changes,
                'actor': 'Fixture planner', 'reason': 'Revise the planned quantity'}
        data.update(overrides)
        return self.governance.operate('revise_work_order', data)

    def test_read_only_audit_has_final_directives_and_actual_registry(self):
        before = self.ledger.list()
        report = self.governance.audit()
        self.assertEqual(self.ledger.list(), before)
        self.assertEqual(report['product'], 'POLYFORGE')
        self.assertEqual(report['version'], '0.4.0')
        self.assertEqual(report['directives']['runner'], 'Bevy')
        self.assertEqual(set(report['operation_names']), self.service.operation_names())
        self.assertEqual(report['qualification'], 'NOT_ESTABLISHED_BY_AUDIT')
        self.assertEqual(report['physical_experiments_claimed'], 0)
        self.assertFalse(report['machine_write_enabled'])
        self.assertEqual(len(report['scientific_backends']), 5)
        self.assertTrue(all(source['sha256'] and not source['runtime_instruction_authority'] for source in report['design_inputs']))

    def test_compound_software_availability_does_not_close_real_measurement_gap(self):
        rows = {row['id']: row for row in self.governance.audit()['orders']}
        self.assertEqual(rows['compound_prediction_contracts']['status'], 'available')
        self.assertEqual(rows['actual_compound_confirmation']['status'], 'awaiting_evidence')
        self.ledger.append('compound_confirmation_assessment', {'nature': 'synthetic',
            'reported_prediction_validation_passed': True, 'all_numerical_criteria_met': True})
        rows = {row['id']: row for row in self.governance.audit()['orders']}
        self.assertEqual(rows['actual_compound_confirmation']['status'], 'awaiting_evidence')
        with patch.object(self.service, 'operation_names', return_value=self.service.operation_names() - {'fit_compound_models'}):
            rows = {row['id']: row for row in self.governance.audit()['orders']}
            self.assertEqual(rows['compound_prediction_contracts']['status'], 'build_required')

    def test_every_plan_track_is_visible_and_dependencies_resolve(self):
        rows = self.governance.audit()['orders']
        by_id = {row['id']: row for row in rows}
        self.assertEqual(len(rows), len(by_id))
        expected = {'identity', 'earlier_identity', 'workspace', 'ledger', 'raw_artifacts', 'source_claims', 'evidence_index',
                    'scientific_compiler', 'measurement_ingestion', 'polymetrix', 'polyconstruct', 'cosmolkit', 'molrs', 'gromacs',
                    'bevy_runner', 'geometry_views', 'models', 'recursive_research', 'confirmation_contracts', 'physical_campaign',
                    'extended_processes', 'multilayer_continuous', 'continuum_solver', 'read_only_gateway', 'live_gateway_binding',
                    'bounded_commands', 'application_interfaces', 'sku_economics', 'market_accounts', 'funding',
                    'services_shipments_chemicals', 'evidence_rights', 'workflow_dag', 'mcp_interoperability',
                    'shared_auth_deployment', 'polymer_archive', 'fluid_archive', 'polymer_builder_reference',
                    'continuous_material_design', 'prospective_material_pilot', 'temporal_measurement_models',
                    'supplied_state_estimation', 'sensor_observability', 'thin_cavity_filling', 'mould_assembly',
                    'offline_plate_cam', 'internal_commercial_ledger', 'read_only_external_exchange',
                    'workflow_continuation', 'workspace_access_control', 'workspace_recovery', 'local_release_artifacts'}
        self.assertTrue(expected <= by_id.keys())
        for row in rows:
            self.assertIn(row['status'], STATUSES)
            self.assertTrue(set(row['dependencies']) <= by_id.keys())
        self.assertEqual(by_id['earlier_identity']['status'], 'superseded')
        self.assertEqual(by_id['identity']['status'], 'available')
        self.assertEqual(by_id['shared_auth_deployment']['status'], 'not_selected')

    def test_extension_availability_tracks_actual_registered_contracts(self):
        contracts = {
            'continuous_material_design': {'optimize_material_design', 'verify_material_design'},
            'prospective_material_pilot': {'compile_material_pilot'},
            'temporal_measurement_models': {'analyze_temporal_measurements', 'verify_measurement_dynamics'},
            'supplied_state_estimation': {'estimate_linear_state', 'verify_measurement_dynamics'},
            'sensor_observability': {'assess_sensor_observability', 'verify_measurement_dynamics'},
            'thin_cavity_filling': {'run_continuum_study', 'resume_continuum_study', 'verify_continuum_study'},
            'mould_assembly': {'generate_mould_assembly', 'verify_tooling_completion'},
            'offline_plate_cam': {'plan_tooling_cam', 'verify_tooling_completion'},
            'internal_commercial_ledger': {'post_journal_entry', 'reverse_journal_entry', 'assess_journal_balance',
                'generate_draft_invoice', 'reserve_internal_stock', 'release_internal_stock',
                'assess_internal_stock', 'verify_commercial_operation'},
            'read_only_external_exchange': {'pull_external_response', 'import_external_response', 'verify_external_exchange'},
        }
        before = self.ledger.list()
        rows = {row['id']: row for row in self.governance.audit()['orders']}
        registered = self.service.operation_names()
        for key, expected in contracts.items():
            with self.subTest(track=key):
                self.assertEqual(set(rows[key]['operations']), expected)
                self.assertEqual(rows[key]['status'], 'available')
                missing = sorted(expected)[0]
                with patch.object(self.service, 'operation_names', return_value=registered - {missing}):
                    altered = {row['id']: row for row in self.governance.audit()['orders']}
                self.assertEqual(altered[key]['status'], 'build_required')
                self.assertIn('Unregistered operations: ' + missing, altered[key]['blockers'])
        self.assertEqual(self.ledger.list(), before)

    def test_bounded_extensions_leave_full_solver_physical_and_hosting_work_visible(self):
        rows = {row['id']: row for row in self.governance.audit()['orders']}
        self.assertEqual(rows['thin_cavity_filling']['status'], 'available')
        self.assertEqual(rows['continuum_solver']['status'], 'awaiting_binding')
        self.assertTrue(any('packing and warpage' in text for text in rows['continuum_solver']['blockers']))
        self.assertEqual(rows['physical_campaign']['status'], 'awaiting_evidence')
        self.assertEqual(rows['live_gateway_binding']['status'], 'awaiting_binding')
        self.assertEqual(rows['bounded_commands']['status'], 'awaiting_binding')
        self.assertEqual(rows['shared_auth_deployment']['status'], 'not_selected')
        self.assertTrue(any('tenant partitioning' in text for text in rows['shared_auth_deployment']['blockers']))
        for key in ('continuous_material_design', 'prospective_material_pilot', 'temporal_measurement_models',
                    'supplied_state_estimation', 'sensor_observability', 'thin_cavity_filling', 'mould_assembly',
                    'offline_plate_cam', 'internal_commercial_ledger', 'read_only_external_exchange',
                    'workflow_continuation', 'workspace_access_control', 'workspace_recovery', 'local_release_artifacts'):
            with self.subTest(track=key):
                self.assertTrue(any(item['type'] == 'boundary' and item['value'] for item in rows[key]['evidence']))
        for key in ('workflow_continuation', 'workspace_access_control', 'workspace_recovery'):
            self.assertEqual(rows[key]['status'], 'available')

    def test_backend_availability_uses_probe_and_registration(self):
        rows = {row['id']: row for row in self.governance.audit()['orders']}
        self.assertEqual(rows['polymetrix']['status'], 'awaiting_binding')
        self.backends[0].update(installed=True, adapter_registered=True, registered=True)
        rows = {row['id']: row for row in self.governance.audit()['orders']}
        self.assertEqual(rows['polymetrix']['status'], 'available')
        registered = self.service.operation_names() - {'describe_polymer'}
        with patch.object(self.service, 'operation_names', return_value=registered):
            rows = {row['id']: row for row in self.governance.audit()['orders']}
        self.assertEqual(rows['polymetrix']['status'], 'build_required')
        self.assertTrue(any('describe_polymer' in message for message in rows['polymetrix']['blockers']))

    def test_software_presence_does_not_claim_physical_or_machine_readiness(self):
        rows = {row['id']: row for row in self.governance.audit()['orders']}
        self.assertEqual(rows['physical_campaign']['status'], 'awaiting_evidence')
        self.assertEqual(rows['live_gateway_binding']['status'], 'awaiting_binding')
        self.assertEqual(rows['bounded_commands']['status'], 'awaiting_binding')
        self.assertTrue(any('registered denial' in text for text in rows['bounded_commands']['blockers']))
        for key in ('polymer_archive', 'fluid_archive', 'polymer_builder_reference'):
            self.assertEqual(rows[key]['status'], 'not_selected')
            self.assertTrue(rows[key]['blockers'])

    def test_implementation_operation_retains_report_with_evidence_lineage(self):
        result = self.governance.operate('audit_implementation', {})
        self.assertEqual(result['record']['kind'], 'implementation_audit')
        self.assertIn(self.order['id'], result['record']['parents'])
        self.assertEqual(result['record']['payload']['orders'], result['result']['orders'])
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_order_targets_and_completed_output_never_imply_accepted_quality(self):
        self.cycle(1); self.cycle(2, 'rejected'); self.cycle(3, 'interrupted', {})
        report = self.report()['orders'][0]
        self.assertEqual(report['target_quantity'], 2)
        self.assertEqual(report['operating_status'], 'planned')
        self.assertEqual(report['cycle_outcomes'], {'completed': 1, 'rejected': 1, 'interrupted': 1})
        self.assertEqual(report['completed_cycle_output_estimate'], 2)
        self.assertEqual(report['output_estimate_unit'], 'nominal_cavity_opportunities')
        self.assertIsNone(report['accepted_quality_quantity'])
        self.assertFalse(report['quality_acceptance_established'])
        self.assertTrue(any(item['field'] == 'actuals.pack_pressure' for item in report['missing_data']))
        self.assertTrue(any(item['field'] == 'inspection_evidence' for item in report['missing_data']))

    def test_missing_conditions_and_censored_inspections_remain_missing(self):
        cycle = self.cycle(1)
        inspection = self.service.record('inspection', {'cycle_id': cycle['id'], 'nature': 'physical', 'property': 'part_mass',
            'value': 12, 'unit': 'g', 'uncertainty': .1, 'method_revision': 'balance/1', 'qualifier': '<'})
        report = self.report()['orders'][0]
        missing = {(item['record_id'], item['field']) for item in report['missing_data']}
        self.assertIn((inspection['id'], 'conditions'), missing)
        self.assertIn((inspection['id'], 'uncensored_value'), missing)

    def test_legacy_inconsistent_grade_and_assembly_are_reported(self):
        other = self.service.record('grade', {'name': 'Another grade', 'material_id': self.material['id'],
                                            'supplier': 'Fixture', 'specification_revision': 'r1'})
        lot = self.service.record('lot', {'name': 'Wrong grade lot', 'grade_id': other['id']})
        legacy = self.ledger.append('work_order', dict(self.order_data, lot_id=lot['id']))
        report = self.report(work_order_ids=[legacy['id']])['orders'][0]
        self.assertEqual(report['audit_status'], 'inconsistent')
        self.assertTrue(any(item['code'] == 'lot_grade' and item['status'] == 'fail' for item in report['checks']))

    def test_synthetic_material_cannot_hide_behind_physical_grade_label(self):
        material = self.service.record('material', {'name': 'Synthetic fixture', 'family': 'thermoplastic', 'nature': 'synthetic'})
        grade = self.service.record('grade', {'name': 'Claimed physical grade', 'material_id': material['id'], 'nature': 'physical',
                                            'supplier': 'Fixture', 'specification_revision': 'r1'})
        part = self.service.record('part', dict(self.part['payload'], grade_id=grade['id']))
        assembly = self.service.record('assembly', {'name': 'Another assembly', 'application_profile': 'fixture',
            'components': [{'part_id': part['id'], 'quantity': 1}]})
        tool = self.service.record('tool', dict(self.tool['payload'], part_id=part['id']))
        recipe = self.service.record('recipe', dict(self.recipe['payload'], tool_id=tool['id']))
        lot = self.service.record('lot', {'name': 'Synthetic material lot', 'grade_id': grade['id'], 'nature': 'physical'})
        legacy = self.ledger.append('work_order', dict(self.order_data, part_id=part['id'], assembly_id=assembly['id'],
            tool_id=tool['id'], recipe_id=recipe['id'], lot_id=lot['id']))
        report = self.report(work_order_ids=[legacy['id']])['orders'][0]
        self.assertEqual(report['grade_origin']['material_nature'], 'synthetic')
        self.assertEqual(report['audit_status'], 'inconsistent')

    def test_unknown_grade_origin_is_not_inferred_from_order_nature(self):
        grade = self.service.record('grade', {'name': 'Unknown origin grade', 'material_id': self.material['id'],
                                            'supplier': 'Fixture', 'specification_revision': 'r1'})
        part = self.service.record('part', dict(self.part['payload'], grade_id=grade['id']))
        legacy = self.ledger.append('work_order', dict(self.order_data, part_id=part['id']))
        report = self.report(work_order_ids=[legacy['id']])['orders'][0]
        self.assertEqual(report['grade_origin']['nature'], 'unknown')
        self.assertFalse(report['grade_origin']['authenticity_established'])
        self.assertTrue(any(item['field'] == 'grade.nature' for item in report['missing_data']))

    def test_revision_retains_prior_record_cycles_and_new_planned_target(self):
        cycle = self.cycle(1)
        prior = deepcopy(self.ledger.get(self.order['id']))
        result = self.revise()
        revised = result['record']
        self.assertEqual(self.ledger.get(self.order['id']), prior)
        self.assertEqual(self.ledger.get(cycle['id'])['payload']['work_order_id'], prior['id'])
        self.assertIn(prior['id'], revised['parents'])
        self.assertEqual(revised['payload']['supersedes'], prior['id'])
        self.assertEqual(revised['payload']['revision']['actor'], 'Fixture planner')
        self.assertEqual(revised['payload']['target_quantity'], 8)
        self.assertEqual(revised['payload']['status'], 'planned')
        reports = {row['work_order_id']: row for row in self.report()['orders']}
        self.assertEqual(reports[prior['id']]['revision_status'], 'superseded')
        self.assertEqual(reports[revised['id']]['cycle_count'], 0)
        self.assertEqual(reports[revised['id']]['completed_cycle_output_estimate'], 0)

    def test_invalid_revision_is_atomic_and_cannot_reassign_historical_cycles(self):
        cases = [{'status': 'completed'}, {'actuals': {}}, {'target_quantity': 0},
                 {'lot_id': 'unknown-lot'}, {'name': self.order_data['name']}]
        for changes in cases:
            with self.subTest(changes=changes):
                before = len(self.ledger.list())
                with self.assertRaises(ValueError):
                    self.revise(changes)
                self.assertEqual(len(self.ledger.list()), before)
        for overrides in ({'actor': ''}, {'reason': ''}, {'changes': {}}):
            with self.assertRaises(ValueError):
                self.revise(**overrides)

    def test_revision_rejects_cross_configuration_binding(self):
        other = self.service.record('assembly', {'name': 'Other configuration', 'application_profile': 'uav',
            'components': [{'part_id': self.part['id'], 'quantity': 1}]})
        sku = self.service.record('sku_configuration', {'name': 'Other SKU', 'assembly_id': other['id'], 'options': {},
            'claim_scope': {'assembly_id': other['id'], 'grade_ids': [self.grade['id']]}})
        before = len(self.ledger.list())
        with self.assertRaisesRegex(ValueError, 'sku_id_assembly'):
            self.revise({'sku_id': sku['id']})
        self.assertEqual(len(self.ledger.list()), before)

    def test_audit_selection_and_operation_contracts_are_bounded(self):
        for data in ({'work_order_ids': [self.grade['id']]}, {'work_order_ids': [self.order['id'], self.order['id']]},
                     {'work_order_ids': 'all'}, {'write_machine': True}):
            with self.assertRaises(ValueError):
                self.governance.operate('audit_work_orders', data)
        self.assertEqual(self.report(work_order_ids=[])['summary']['order_count'], 0)
        self.assertEqual(OPERATIONS, {'audit_work_orders', 'revise_work_order', 'audit_implementation'})
        with self.assertRaises(ValueError):
            self.governance.operate('audit_implementation', {'approve_all': True})
        with self.assertRaises(ValueError):
            self.governance.operate('unknown', {})


if __name__ == '__main__':
    unittest.main()
