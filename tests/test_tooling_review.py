"""Independent tooling identity, source restrictions and numerical-envelope checks."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.mix_simulation_demo import seed_mix_simulation
from polyforge.service import Service
from polyforge.tooling_contract import geometry_expectations, validate_cad, validate_cell

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT/'.workers/tooling/bin/python'
CSV_HEADER = 'feature_id,value_mm,expanded_uncertainty_mm,temperature_K,method_revision,instrument_id,captured_at\n'


def cad_input():
    return {'part': {'length_mm': 60., 'width_mm': 40., 'height_mm': 15.,
        'wall_mm': 2., 'floor_mm': 2., 'draft_deg': 1.},
        'shrinkage_fraction': [.02, .015, .01],
        'stock': {'length_mm': 90., 'width_mm': 70., 'cavity_backing_mm': 10.,
            'core_backing_mm': 10., 'material': 'aluminium'},
        'mesh': {'linear_tolerance_mm': .05, 'angular_tolerance_rad': .1}}


def press_limits():
    return {'platen_mm': [600., 600.], 'tie_bar_mode': 'tie_bar_less',
        'tie_bar_clearance_mm': [None, None], 'mould_height_mm': [50., 500.], 'opening_stroke_mm': 200.}


def cnc_limits():
    return {'travel_mm': [400., 300., 200.], 'max_stock_mm': [400., 300., 200.],
        'supported_stock_materials': ['aluminium']}


class ToolingIndependentReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.s = Service(Path(cls.temp.name)/'tooling-review.sqlite3')
        cls.ids = seed_mix_simulation(cls.s)
        cls.source = cls.ids['source_id']
        src = [cls.source]
        oldfit = cls.s.ledger.get(cls.ids['machine_fit_id'])['payload']
        cls.profile_id = oldfit['profile_id']
        geometry = geometry_expectations(cad_input())
        requirements = deepcopy(oldfit['requirements'])
        requirements['projected_area']['value'] = geometry['projected_area_mm2']/100
        requirements['shot_volume']['value'] = geometry['compensated_part_volume_mm3']/1000 + .2
        cls.fit = cls.s.operate('assess_candidate_machine_fit', {'profile_id': cls.profile_id,
            'definition_id': cls.ids['definition_id'], 'requirements': requirements, 'source_ids': src})['record']
        original = cls.s.ledger.get(cls.ids['moulding_plan_id'])['payload']
        inputs = deepcopy(original['inputs'])
        inputs.update(length_m=.06, width_m=.04, gap_m=.002,
            shot_volume_m3=requirements['shot_volume']['value']*1e-6)
        cls.process_plan = cls.s.record('moulding_screen_plan', {'name': 'Review exact insert process reference',
            'definition_id': cls.ids['definition_id'], 'machine_fit_id': cls.fit['id'], 'inputs': inputs,
            'parameter_source_ids': {key: src for key in inputs}, 'source_ids': src})
        cls.process = cls.s.operate('evaluate_mix_process_screen', {'plan_id': cls.process_plan['id']})['record']
        cls.design_input = {'name': 'Independent review single-cavity housing',
            'definition_id': cls.ids['definition_id'], 'machine_fit_id': cls.fit['id'],
            'process_screen_id': cls.process['id'], 'process_binding_basis': 'nominal_wall_slit_reference',
            'cad_input': cad_input(), 'review_inputs': {'mould_assembly_mm': [150., 130., 100.],
                'required_opening_mm': 50., 'runner_projected_area_mm2': 0., 'runner_volume_cm3': .2,
                'cavity_pressure_MPa': requirements['cavity_pressure']['value'],
                'clamp_safety_factor': requirements['clamp_margin']},
            'parameter_source_ids': {key: src for key in ('part', 'shrinkage_fraction', 'stock', 'mesh', 'review_inputs')},
            'source_ids': src}
        cls.design = cls.s.record('tooling_design', cls.design_input)
        cls.compiled = cls.s.operate('compile_tooling_design', {'design_id': cls.design['id']})['record']

    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def test_exact_public_compilation_matches_compensated_area_and_complete_shot(self):
        result = self.compiled['payload']
        self.assertEqual(result['status'], 'ready_for_geometry')
        self.assertTrue(all(check['status'] == 'within' for check in result['checks']))
        self.assertEqual(result['definition_id'], self.ids['definition_id'])
        self.assertEqual(result['machine_fit_id'], self.fit['id'])
        self.assertFalse(result['tool_cutting_authorized'])

    def test_known_wrong_material_parameter_artifact_cannot_support_shrinkage(self):
        other = next(record for record in self.s.ledger.list('material_definition') if record['id'] != self.ids['definition_id'])
        evidence = self.s.artifacts.put(b'Explicitly a shrinkage source for a different exact formulation.',
            'other-formulation-shrinkage.txt', 'text/plain', [other['id']],
            {'nature': 'reported', 'capture_channel': 'document', 'permitted_uses': ['research'],
                'definition_id': other['id']})
        data = deepcopy(self.design_input)
        data['parameter_source_ids']['shrinkage_fraction'] = [evidence['id']]
        with self.assertRaisesRegex(ValueError, 'definition|material|candidate|bound'):
            self.s.record('tooling_design', data)

    def test_known_conflicting_definition_alias_is_not_hidden_by_matching_primary_field(self):
        other = next(record for record in self.s.ledger.list('material_definition') if record['id'] != self.ids['definition_id'])
        evidence = self.s.artifacts.put(b'Conflicting identity aliases in a source are not resolved evidence.',
            'conflicting-shrinkage-identity.txt', 'text/plain', [],
            {'nature': 'reported', 'permitted_uses': ['research'], 'definition_id': self.ids['definition_id'],
                'material_definition_id': other['id']})
        data = deepcopy(self.design_input)
        data['parameter_source_ids']['shrinkage_fraction'] = [evidence['id']]
        with self.assertRaisesRegex(ValueError, 'definition|material|candidate|bound'):
            self.s.record('tooling_design', data)

    def test_unsupported_material_and_tie_bar_shapes_are_validation_errors(self):
        data = cad_input(); data['stock']['material'] = []
        with self.assertRaises(ValueError): validate_cad(data)
        press = press_limits(); press['tie_bar_mode'] = []
        with self.assertRaises(ValueError): validate_cell(press, cnc_limits())
        cnc = cnc_limits(); cnc['supported_stock_materials'] = [[]]
        with self.assertRaises(ValueError): validate_cell(press_limits(), cnc)

    def test_typed_press_or_cnc_parameter_source_cannot_belong_to_other_equipment(self):
        machine = self.s.record('machine', {'name': 'Independent source-declared CNC identity', 'manufacturer': 'Control',
            'model': 'Research machine', 'controller_revision': 'declared/1', 'nature': 'synthetic',
            'processes': ['machining'], 'interfaces': []})
        press_machine_id = self.s.ledger.get(self.profile_id)['payload']['machine_id']
        for parameter, wrong_machine in [('press_limits', machine['id']), ('cnc_limits', press_machine_id)]:
            with self.subTest(parameter=parameter):
                evidence = self.s.artifacts.put(b'Explicit equipment-specific dimensions.',
                    'wrong-equipment-limits.txt', 'text/plain', [],
                    {'nature': 'reported', 'permitted_uses': ['research'], 'machine_id': wrong_machine})
                sources = {key: [self.source] for key in ('press_limits', 'cnc_limits')}
                sources[parameter] = [evidence['id']]
                data = {'name': 'Contradictory typed equipment source', 'machine_profile_id': self.profile_id,
                    'cnc_machine_id': machine['id'], 'press_limits': press_limits(), 'cnc_limits': cnc_limits(),
                    'parameter_source_ids': sources, 'source_ids': [self.source]}
                with self.assertRaisesRegex(ValueError, 'machine|equipment|press|CNC|profile'):
                    self.s.record('tooling_cell_profile', data)

    def test_restricted_parameter_source_is_rejected_before_worker_or_artifact_read(self):
        evidence = self.s.artifacts.put(b'Restricted shrinkage assumption.', 'display-only-shrinkage.txt',
            'text/plain', [], {'nature': 'reported', 'permitted_uses': ['display']})
        data = deepcopy(self.design_input)
        data['parameter_source_ids']['shrinkage_fraction'] = [evidence['id']]
        with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('Restricted bytes reached reader')):
            with patch.object(self.s.tooling.worker, 'call', side_effect=AssertionError('Restricted source reached CAD worker')):
                with self.assertRaisesRegex(ValueError, 'permit'): self.s.record('tooling_design', data)

    def test_unknown_shrinkage_cannot_compile_by_borrowing_previous_geometry(self):
        data = deepcopy(self.design_input)
        data['cad_input']['shrinkage_fraction'][0] = None
        design = self.s.record('tooling_design', data)
        compiled = self.s.operate('compile_tooling_design', {'design_id': design['id']})['record']
        self.assertEqual(compiled['payload']['status'], 'blocked')
        self.assertIsNone(compiled['payload']['geometry_expectations'])
        with patch.object(self.s.tooling.worker, 'call', side_effect=AssertionError('Unknown shrinkage reached worker')):
            with self.assertRaisesRegex(ValueError, 'ready'): self.s.operate('generate_tooling_geometry', {'compilation_id': compiled['id']})

    def test_process_reference_cannot_be_reused_for_another_machine_fit(self):
        data = deepcopy(self.design_input)
        data['machine_fit_id'] = self.ids['machine_fit_id']
        with self.assertRaisesRegex(ValueError, 'exact material and machine fit'):
            self.s.record('tooling_design', data)

    def test_inspection_stage_cannot_substitute_compensated_tool_dimensions_for_part_targets(self):
        base = {'name': 'Independent mismatched feature stage', 'design_id': self.design['id'],
            'source_ids': [self.source], 'spec': {'stage': 'moulded_part',
                'reference_temperature_K': 293.15, 'temperature_tolerance_K': 1.,
                'features': [{'feature_id': 'cavity_length_top_mm', 'lower_tolerance_mm': .1, 'upper_tolerance_mm': .1}]}}
        with self.assertRaisesRegex(ValueError, 'stage'): self.s.record('tooling_inspection_plan', base)

    def generated(self):
        cls = type(self)
        if not hasattr(cls, 'geometry'):
            cls.geometry = self.s.operate('generate_tooling_geometry', {'compilation_id': self.compiled['id']})['record']
        return cls.geometry

    def inspection_plan(self, design_id=None):
        return self.s.record('tooling_inspection_plan', {'name': 'Independent exact source dimensions',
            'design_id': design_id or self.design['id'], 'source_ids': [self.source],
            'spec': {'stage': 'moulded_part', 'reference_temperature_K': 293.15, 'temperature_tolerance_K': 1.,
                'features': [{'feature_id': 'part_length_top_mm', 'lower_tolerance_mm': .1, 'upper_tolerance_mm': .1}]}})

    def measurement_artifact(self, rights=None):
        raw = (CSV_HEADER + 'part_length_top_mm,61,0.05,293.15,cmm/1,CMM-7,2026-10-28T12:00:00-04:00\n').encode()
        return self.s.artifacts.put(raw, 'revision-measurements.csv', 'text/csv', [],
            {'nature': 'reported', 'capture_channel': 'document', 'permitted_uses': rights or ['research']})

    @unittest.skipUnless(WORKER.is_file(), 'Actual CAD worker requires scripts/setup-tooling.sh')
    def test_known_cnc_failure_survives_unknown_press_geometry(self):
        geometry = self.generated()
        machine = self.s.record('machine', {'name': 'Independent source-declared CNC', 'manufacturer': 'Control',
            'model': 'Research machine', 'controller_revision': 'declared/1', 'nature': 'synthetic',
            'processes': ['machining'], 'interfaces': []})
        press = press_limits(); press['platen_mm'][1] = None
        cnc = cnc_limits(); cnc['travel_mm'][0] = 1.
        cell = self.s.record('tooling_cell_profile', {'name': 'Outside CNC and unresolved platen',
            'machine_profile_id': self.profile_id, 'cnc_machine_id': machine['id'],
            'press_limits': press, 'cnc_limits': cnc,
            'parameter_source_ids': {key: [self.source] for key in ('press_limits', 'cnc_limits')},
            'source_ids': [self.source]})
        result = self.s.operate('assess_tooling_fit', {'geometry_id': geometry['id'], 'cell_profile_id': cell['id']})['result']
        self.assertEqual(result['status'], 'outside_declared_envelope')
        by_code = {check['code']: check for check in result['checks']}
        self.assertEqual(by_code['platen_y']['status'], 'unresolved')
        self.assertEqual(by_code['cavity_cnc_travel_x']['status'], 'outside')
        self.assertFalse(result['tool_cutting_authorized'])

    @unittest.skipUnless(WORKER.is_file(), 'Actual CAD worker requires scripts/setup-tooling.sh')
    def test_measurement_source_rights_are_checked_before_its_bytes_are_read(self):
        geometry = self.generated(); plan = self.inspection_plan(); artifact = self.measurement_artifact(['display'])
        original_read = self.s.artifacts.read
        def guarded_read(key):
            if key == artifact['id']: raise AssertionError('Restricted measurement bytes were read')
            return original_read(key)
        with patch.object(self.s.artifacts, 'read', side_effect=guarded_read):
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.s.operate('assess_tooling_inspection', {'plan_id': plan['id'],
                    'geometry_id': geometry['id'], 'artifact_id': artifact['id']})

    @unittest.skipUnless(WORKER.is_file(), 'Actual CAD worker requires scripts/setup-tooling.sh')
    def test_identical_geometry_for_another_design_does_not_satisfy_inspection_revision_binding(self):
        geometry = self.generated(); another = self.s.record('tooling_design', deepcopy(self.design_input))
        plan = self.inspection_plan(another['id']); artifact = self.measurement_artifact()
        with self.assertRaisesRegex(ValueError, 'exact generated design revision'):
            self.s.operate('assess_tooling_inspection', {'plan_id': plan['id'],
                'geometry_id': geometry['id'], 'artifact_id': artifact['id']})

    @unittest.skipUnless(WORKER.is_file(), 'Actual CAD worker requires scripts/setup-tooling.sh')
    def test_forged_passing_inspection_cannot_drive_revision_feedback(self):
        geometry = self.generated(); plan = self.inspection_plan(); artifact = self.measurement_artifact()
        result = self.s.operate('assess_tooling_inspection', {'plan_id': plan['id'],
            'geometry_id': geometry['id'], 'artifact_id': artifact['id']})['record']
        self.assertEqual(result['payload']['status'], 'outside_declared_tolerance')
        payload = deepcopy(result['payload']); payload['status'] = 'within_declared_tolerance'
        payload['measurements'][0]['value_mm'] = 60.
        forged = self.s.ledger.append('tooling_inspection_assessment', payload, result['parents'])
        with self.assertRaisesRegex(ValueError, 'reproduced'):
            self.s.operate('propose_tooling_revision', {'assessment_id': forged['id']})


if __name__ == '__main__': unittest.main()
