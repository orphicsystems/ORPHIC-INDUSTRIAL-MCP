"""Actual CAD solids/exports with independent geometric and wire-contract checks."""
from base64 import b64decode
from copy import deepcopy
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'workers/tooling/polyforge_tooling_worker'
WORKER = ROOT/'.workers/tooling/bin/python'
spec = importlib.util.spec_from_file_location('tooling_cad_under_test', SOURCE/'cad.py')
cad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cad)


def request(**changes):
    data = {'part': {'length_mm': 60, 'width_mm': 40, 'height_mm': 15,
                     'wall_mm': 2, 'floor_mm': 2, 'draft_deg': 1},
            'shrinkage_fraction': [.02, .015, .01],
            'stock': {'length_mm': 90, 'width_mm': 70, 'cavity_backing_mm': 10,
                      'core_backing_mm': 10, 'material': 'aluminium'},
            'mesh': {'linear_tolerance_mm': .05, 'angular_tolerance_rad': .1}}
    data.update(changes)
    return data


def wire(raw):
    env = os.environ.copy()
    env.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    run = subprocess.run([str(WORKER), '-m', 'polyforge_tooling_worker'], input=raw,
                         capture_output=True, cwd='/tmp', env=env, timeout=120)
    response = json.loads(run.stdout)
    return run.returncode, response


def call(data):
    code, response = wire(json.dumps({'operation': 'generate_insert_pair', 'input': data}).encode())
    if code or not response['ok']:
        raise AssertionError(response)
    return response['result']


class ToolingInputTests(unittest.TestCase):
    def test_exact_fields_exclude_code_paths_and_unselected_features(self):
        for key in ['script', 'output_path', 'toolpath', 'commands']:
            data = request(); data[key] = 'forbidden'
            with self.assertRaisesRegex(ValueError, 'exactly'): cad.normalize(data)
        data = request(); data['part']['fillet_mm'] = 2
        with self.assertRaisesRegex(ValueError, 'exactly'): cad.normalize(data)

    def test_null_boolean_nonfinite_and_overflow_are_not_dimensions(self):
        for value in [None, True, '60', float('nan'), float('inf'), 10**400]:
            data = request(); data['part']['length_mm'] = value
            with self.assertRaisesRegex(ValueError, 'bounded|between'): cad.normalize(data)

    def test_shrinkage_is_explicit_three_axis_tool_relative_fraction(self):
        for value in [None, .01, [0, 0], [0, 0, 0, 0], [0, None, .01], [-.01, 0, 0], [.11, 0, 0]]:
            data = request(shrinkage_fraction=value)
            with self.assertRaisesRegex(ValueError, 'three|bounded|between'): cad.normalize(data)
        self.assertEqual(cad.normalize(request(shrinkage_fraction=[0, 0, 0]))['shrinkage_fraction'], [0., 0., 0.])

    def test_viable_positive_inner_bottom_and_floor_are_required(self):
        for changes in [{'floor_mm': 15}, {'wall_mm': 20}, {'height_mm': 300, 'draft_deg': 5}]:
            data = request(); data['part'].update(changes)
            with self.assertRaisesRegex(ValueError, 'inner-bottom|outer bottom|floor'): cad.normalize(data)

    def test_compensated_stock_margin_is_not_nominal_part_margin(self):
        data = request(); data['stock']['length_mm'] = 70
        with self.assertRaisesRegex(ValueError, '5mm'): cad.normalize(data)
        data['stock']['length_mm'] = 60/(1-.02)+10
        self.assertGreater(cad.normalize(data)['stock']['length_mm'], 70)

    def test_backing_material_and_assembly_budget_are_explicit(self):
        for material in ['hardened_steel', None, []]:
            data = request(); data['stock']['material'] = material
            with self.assertRaisesRegex(ValueError, 'aluminium'): cad.normalize(data)
        data = request(); data['stock']['core_backing_mm'] = 4
        with self.assertRaisesRegex(ValueError, 'between'): cad.normalize(data)
        data = request(); data['part'].update(length_mm=300, width_mm=300, height_mm=300, draft_deg=0)
        data['stock'].update(length_mm=400, width_mm=400, cavity_backing_mm=100, core_backing_mm=100)
        with self.assertRaisesRegex(ValueError, '500mm'): cad.normalize(data)

    def test_mesh_resolution_is_finite_and_bounded(self):
        for field, value in [('linear_tolerance_mm', 0), ('angular_tolerance_rad', .001), ('linear_tolerance_mm', 2)]:
            data = request(); data['mesh'][field] = value
            with self.assertRaisesRegex(ValueError, 'between'): cad.normalize(data)

    def test_saved_mesh_validator_rejects_corruption_and_nonclosed_facets(self):
        with self.assertRaisesRegex(ValueError, 'incomplete'): cad._mesh_metrics(b'broken', 1)
        triangle = struct.pack('<12fH', 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0)
        raw = bytes(80)+struct.pack('<I', 1)+triangle
        with self.assertRaisesRegex(ValueError, 'closed-manifold'): cad._mesh_metrics(raw, 1)
        with patch.object(cad, 'MAX_TRIANGLES', 0):
            with self.assertRaisesRegex(ValueError, 'triangle budget'): cad._mesh_metrics(raw, 1)


@unittest.skipUnless(WORKER.is_file(), 'Optional CadQuery worker requires scripts/setup-tooling.sh')
class ToolingKernelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = request()
        cls.result = call(cls.data)
        data = request(shrinkage_fraction=[0, 0, 0]); data['part']['draft_deg'] = 0
        cls.zero = call(data)

    def test_real_versions_and_installed_worker_source_identity(self):
        result = self.result
        self.assertEqual(result['backend'], 'CadQuery/OpenCASCADE')
        self.assertEqual(result['versions']['cadquery'], '2.6.1')
        self.assertEqual(result['versions']['cadquery-ocp'], '7.8.1.1.post1')
        code = b''.join(p.name.encode()+b'\0'+p.read_bytes() for p in sorted(SOURCE.glob('*.py')))
        self.assertEqual(result['worker_code_sha256'], hashlib.sha256(code).hexdigest())

    def test_zero_draft_analytic_rectangular_shell_and_plates(self):
        r = self.zero
        expected_outer = 60*40*15
        expected_inner = (60-4)*(40-4)*(15-2)
        expected_shell = expected_outer-expected_inner
        self.assertAlmostEqual(r['nominal_part_volume_mm3'], expected_shell, places=5)
        self.assertAlmostEqual(r['shapes']['cavity']['volume_mm3'], 90*70*(15+10)-expected_outer, places=5)
        self.assertAlmostEqual(r['shapes']['core']['volume_mm3'], 90*70*10+expected_inner, places=5)
        self.assertIn('zero_draft_no_pull_clearance', r['warnings'])
        self.assertFalse(r['production_ready'])

    def test_drafted_prismoid_volume_from_independent_simpson_rule(self):
        # Every rectangle side varies linearly with z, so Simpson integration is exact.
        slope = math.tan(math.pi/180)
        def volume(l0, w0, l1, w1, h):
            return h/6*(l0*w0+4*((l0+l1)/2)*((w0+w1)/2)+l1*w1)
        outer = volume(60-30*slope, 40-30*slope, 60, 40, 15)
        inner = volume(56-26*slope, 36-26*slope, 56, 36, 13)
        expected = outer-inner
        self.assertAlmostEqual(self.result['nominal_part_volume_mm3'], expected, places=5)
        factor = math.prod(1/(1-s) for s in [.02, .015, .01])
        self.assertAlmostEqual(self.result['compensated_part_volume_mm3'], expected*factor, places=5)

    def test_insert_metal_complementarity_has_actual_valid_polymer_gap(self):
        r = self.result
        self.assertTrue(r['complementarity']['passed'])
        self.assertEqual(r['complementarity']['metal_intersection_volume_mm3'], 0)
        self.assertLessEqual(r['complementarity']['symmetric_gap_error_mm3'], r['complementarity']['volume_tolerance_mm3'])
        gap = r['complementarity']['polymer_gap']
        self.assertTrue(gap['brep_valid']); self.assertEqual(gap['solid_count'], 1)
        self.assertAlmostEqual(gap['volume_mm3'], r['compensated_part_volume_mm3'], places=6)
        h = 15/.99
        metal = sum(r['shapes'][key]['volume_mm3'] for key in ['core', 'cavity'])
        self.assertAlmostEqual(90*70*(h+20)-metal, gap['volume_mm3'], places=5)

    def test_nominal_part_export_and_compensated_inserts_keep_distinct_spaces(self):
        r = self.result
        self.assertEqual(r['coordinate_system']['part_export_space'], 'nominal_finished_part')
        self.assertEqual(r['coordinate_system']['insert_export_space'], 'compensated_insert_assembly')
        f = r['feature_nominals_mm']
        self.assertEqual(f['part_length_top_mm'], 60)
        self.assertAlmostEqual(f['cavity_length_top_mm'], 60/.98)
        self.assertAlmostEqual(f['core_width_top_mm'], 36/.985)
        self.assertAlmostEqual(f['tool_floor_mm'], 2/.99)
        self.assertAlmostEqual(r['projected_area_mm2'], (60/.98)*(40/.985))
        bounds = r['shapes']['part']['bounds_mm']
        self.assertAlmostEqual(bounds['max'][0], 30, places=5)
        self.assertAlmostEqual(r['shapes']['core']['bounds_mm']['min'][2], 2/.99, places=5)

    def test_anisotropic_scaling_changes_both_compensated_draft_angles(self):
        r = self.result
        for axis, i in [('x', 0), ('y', 1)]:
            expected = math.degrees(math.atan(math.tan(math.pi/180)*(.99/(1-[.02, .015][i]))))
            self.assertAlmostEqual(r['compensated_draft_deg'][axis], expected, places=10)
        self.assertNotEqual(r['compensated_draft_deg']['x'], r['compensated_draft_deg']['y'])

    def test_all_six_real_exports_and_manifest_have_exact_hashes_and_fixed_names(self):
        artifacts = self.result['artifacts']
        self.assertEqual([a['filename'] for a in artifacts], ['part.step', 'part.stl', 'cavity.step', 'cavity.stl', 'core.step', 'core.stl', 'manifest.json'])
        for artifact in artifacts:
            raw = b64decode(artifact['content_base64'], validate=True)
            self.assertEqual(len(raw), artifact['size_bytes'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), artifact['sha256'])
            if artifact['format'] == 'step':
                self.assertTrue(raw.startswith(b'ISO-10303-21;'))
                self.assertIn(b'SI_UNIT(.MILLI.,.METRE.)', raw)
        manifest = json.loads(b64decode(artifacts[-1]['content_base64']))
        self.assertEqual(manifest['input_snapshot'], self.result['input_snapshot'])
        self.assertEqual([a['sha256'] for a in manifest['files']], [a['sha256'] for a in artifacts[:-1]])
        self.assertLess(sum(a['size_bytes'] for a in artifacts), 8*1024*1024)

    def test_saved_stl_is_closed_positive_volume_and_bounded_for_bevy(self):
        for name, shape in self.result['shapes'].items():
            with self.subTest(name=name):
                self.assertTrue(shape['brep_valid']); self.assertEqual(shape['solid_count'], 1)
                mesh = shape['saved_mesh']
                self.assertTrue(mesh['closed_manifold'])
                self.assertLessEqual(mesh['point_count'], 10000)
                self.assertLessEqual(mesh['triangle_count'], 50000)
                self.assertGreater(mesh['oriented_volume_mm3'], 0)
                self.assertLess(mesh['relative_volume_error'], 5e-4)
                raw = b64decode(next(a['content_base64'] for a in self.result['artifacts'] if a['filename'] == name+'.stl'))
                self.assertEqual(len(raw), 84+50*struct.unpack_from('<I', raw, 80)[0])

    def test_geometry_is_repeatable_without_claiming_step_byte_reproducibility(self):
        again = call(self.data)
        self.assertEqual(self.result['feature_nominals_mm'], again['feature_nominals_mm'])
        self.assertEqual(self.result['shapes'], again['shapes'])
        self.assertEqual(self.result['complementarity'], again['complementarity'])
        # STEP includes writer metadata; geometry and STL bytes, not timestamped STEP, are compared.
        self.assertEqual([a['sha256'] for a in self.result['artifacts'] if a['format'] == 'stl'],
                         [a['sha256'] for a in again['artifacts'] if a['format'] == 'stl'])

    def test_worker_protocol_rejects_duplicate_keys_nonfinite_and_unknown_operations(self):
        for raw in [b'{"operation":"probe","input":{},"input":{}}',
                    b'{"operation":"probe","input":{"x":1,"x":2}}',
                    b'{"operation":"probe","input":{"x":NaN}}',
                    b'{"operation":"python","input":{"script":"print(1)"}}',
                    b'{}', b'[]', b'x'*65537]:
            code, response = wire(raw)
            self.assertNotEqual(code, 0); self.assertFalse(response['ok'])
        code, response = wire(b'{"operation":"probe","input":{}}')
        self.assertEqual(code, 0)
        self.assertEqual(response['result']['operations'], ['probe', 'generate_insert_pair'])
        self.assertFalse(response['result']['cam_available'])


if __name__ == '__main__':
    unittest.main()
