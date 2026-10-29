"""Independent plate/CAM invariants and actual source-bound CAD replay."""
from copy import deepcopy
import hashlib
import importlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from polyforge.ledger import canonical,digest
from polyforge.service import Service
from polyforge.tooling_completion import (ToolingCompletion,seed_tooling_completion,_semantic,FLAGS)

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/tooling/bin/python'
PACKAGE=ROOT/'workers/tooling/polyforge_tooling_worker'
ALIAS='_polyforge_completion_worker_tests'
if ALIAS not in sys.modules:
    spec=importlib.util.spec_from_file_location(ALIAS,PACKAGE/'__init__.py',submodule_search_locations=[str(PACKAGE)])
    module=importlib.util.module_from_spec(spec);sys.modules[ALIAS]=module;spec.loader.exec_module(module)
assembly_worker=importlib.import_module(ALIAS+'.assembly')
cam_worker=importlib.import_module(ALIAS+'.cam')


class PlanAndPathTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'ledger.db')
        self.domain=ToolingCompletion(self.s);self.ids=seed_tooling_completion(self.s)
        self.mould=self.s.ledger.get(self.ids['mould_plan_id']);self.cam=self.s.ledger.get(self.ids['cam_plan_id'])

    def tearDown(self):self.temp.cleanup()

    def path(self,data=None):
        data=deepcopy(data or self.cam['payload']['worker_input'])
        # Only package identity lookup is replaced in pure geometric tests;
        # the real installed identity/kernel are covered by the integration.
        with patch.object(sys.modules[ALIAS],'identity',return_value={'worker_revision':'unit-geometry','worker_code_sha256':'0'*64,'versions':{}}):
            return cam_worker.plan_prismatic_cam(data)

    def test_frozen_plans_bind_existing_definition_cnc_and_preserve_seed(self):
        before={r['id']:r['hash'] for r in self.s.ledger.list()}
        self.assertFalse(seed_tooling_completion(self.s)['created'])
        self.assertEqual(before,{r['id']:r['hash'] for r in self.s.ledger.list()})
        self.assertEqual(self.cam['payload']['mould_plan_hash'],self.mould['hash'])
        self.assertEqual(self.cam['payload']['definition_id'],self.ids['definition_id'])
        self.assertTrue(all(self.mould['payload'][field] is False for field in FLAGS))
        self.assertEqual(self.s.ledger.list('mould_assembly_result'),[])

    def test_exact_fields_and_numeric_domains_refuse_before_worker(self):
        declaration=deepcopy(self.mould['payload']['input_snapshot'])
        for field,value in [('script','anything'),('output_path','/tmp/anything')]:
            invalid=deepcopy(declaration);invalid[field]=value
            with self.assertRaises(ValueError):self.domain.record('mould_assembly_plan',invalid)
        for value in (None,True,'25',float('inf'),10**400):
            invalid=deepcopy(declaration);invalid['assembly']['fixed_plate_mm']=value
            with self.subTest(value=str(value)[:20]),self.assertRaises(ValueError):self.domain.record('mould_assembly_plan',invalid)

    def test_scope_mismatch_and_wrong_cnc_cannot_enter_a_plan(self):
        definition=self.s.ledger.get(self.ids['definition_id'])
        source=self.s.record('source',{'title':'Wrong context','content':'Declared context mismatch control.','origin':'local','nature':'synthetic','permitted_uses':['research'],
            'material_definition_id':'material_definition:unrelated'})
        declaration=deepcopy(self.mould['payload']['input_snapshot']);declaration['source_ids']=[source['id']]
        with self.assertRaisesRegex(ValueError,'scope'):self.domain.record('mould_assembly_plan',declaration)
        other=self.s.record('machine',{'name':'Other CNC','manufacturer':'Fictional','model':'CNC control',
            'controller_revision':'other/1','processes':['machining'],'interfaces':[],'nature':'synthetic'})
        declaration=deepcopy(self.cam['payload']['input_snapshot']);declaration['cnc_machine_id']=other['id']
        with self.assertRaisesRegex(ValueError,'another exact CNC'):self.domain.record('tooling_cam_plan',declaration)
        self.assertEqual(definition['id'],self.mould['payload']['definition_id'])

    def test_restricted_source_is_rejected_without_worker_or_derived_result(self):
        source=self.s.record('source',{'title':'Restricted','content':'Display-only source control.','origin':'local','nature':'synthetic','permitted_uses':['display']})
        declaration=deepcopy(self.mould['payload']['input_snapshot']);declaration['source_ids']=[source['id']]
        before=len(self.s.ledger.list())
        with patch.object(self.domain.worker,'call',side_effect=AssertionError('worker invoked')) as invoke:
            with self.assertRaisesRegex(ValueError,'permit'):self.domain.record('mould_assembly_plan',declaration)
            invoke.assert_not_called()
        self.assertEqual(len(self.s.ledger.list()),before)

    def test_corrupted_source_refuses_before_original_files_or_worker(self):
        source=self.s.ledger.get(self.ids['source_id'])
        with self.s.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                (canonical(dict(source['payload'],content='Changed after retention')),source['id']))
        with patch.object(self.s.artifacts,'read',side_effect=AssertionError('artifact read')) as read:
            with patch.object(self.domain.worker,'call',side_effect=AssertionError('worker invoked')) as call:
                with self.assertRaisesRegex(ValueError,'hash'):self.domain.operate('generate_mould_assembly',{'plan_id':self.mould['id']})
                read.assert_not_called();call.assert_not_called()
        self.assertEqual(self.s.ledger.list('mould_assembly_result'),[])

    def test_neutral_source_wrapper_cannot_hide_another_material_ancestor(self):
        other=self.s.record('material',{'name':'Unrelated PBT control','family':'PBT'})
        wrong=self.s.record('source',{'title':'Other material','content':'Scoped source control.','origin':'local',
            'nature':'synthetic','permitted_uses':['research'],'material_id':other['id']})
        wrapper=self.s.record('source',{'title':'Neutral wrapper','content':'Retained parent source.','origin':'local',
            'nature':'synthetic','permitted_uses':['research']},[wrong['id']])
        declaration=deepcopy(self.mould['payload']['input_snapshot']);declaration['source_ids']=[wrapper['id']]
        with self.assertRaisesRegex(ValueError,'scope'):self.domain.record('mould_assembly_plan',declaration)

    def test_restricted_cam_source_is_checked_before_reconstructing_mould_inputs(self):
        source=self.s.record('source',{'title':'Restricted CAM','content':'Display-only source.','origin':'local',
            'nature':'synthetic','permitted_uses':['display']})
        declaration=deepcopy(self.cam['payload']['input_snapshot']);declaration['source_ids']=[source['id']]
        with patch.object(self.s.tooling,'_compile',side_effect=AssertionError('Inputs reconstructed before rights')) as compile:
            with self.assertRaisesRegex(ValueError,'permit'):self.domain.record('tooling_cam_plan',declaration)
            compile.assert_not_called()

    def test_cam_travel_is_constrained_by_exact_declared_cnc(self):
        declaration=deepcopy(self.cam['payload']['input_snapshot']);declaration['cam']['travel_envelope_mm']['max'][0]=1000
        with self.assertRaisesRegex(ValueError,'CNC travel'):self.domain.record('tooling_cam_plan',declaration)
        for value in (None,True,[],{}):
            declaration=deepcopy(self.cam['payload']['input_snapshot']);declaration['component']=value
            with self.subTest(value=value),self.assertRaises(ValueError):self.domain.record('tooling_cam_plan',declaration)

    def test_independent_plate_volume_includes_relief_and_air_before_central_bore(self):
        actual=assembly_worker.features(self.mould['payload']['worker_input'])
        fixed=actual['plates']['fixed_plate']
        #160*140*27 blank, rectangular2mm seat plus four3/4-circle
        # reliefs, four guide bores, and25mm of central sprue metal.
        expected=160*140*27-(100.4*80.4+3*math.pi*3**2)*2-4*math.pi*4.1**2*27-math.pi*3**2*25
        self.assertAlmostEqual(fixed['expected_volume_mm3'],expected,places=7)
        self.assertEqual(actual['guide_pin_count'],4);self.assertEqual(actual['ejector_pin_count'],2)

    def test_geometry_refuses_interfering_guide_cooling_ejector_and_gate_layouts(self):
        control=deepcopy(self.mould['payload']['worker_input'])
        changes=[('guide_edge_mm',45),('cooling_offset_y_mm',21),('gate_diameter_mm',3.),
                 ('ejector_xy_mm',[[28.,0.]]),('seat_depth_mm',8.)]
        for field,value in changes:
            data=deepcopy(control);data['assembly'][field]=value
            if field=='gate_diameter_mm':data['assembly']['sprue_diameter_mm']=2.
            with self.subTest(field=field),self.assertRaises(ValueError):assembly_worker.normalize_assembly(data)

    def test_metric_gcode_and_moves_match_analytic_depths_holes_and_safe_plane(self):
        result=self.path();self.assertEqual(result['move_count'],len(result['moves']))
        self.assertEqual(result['bounds_mm']['min'][2],-27.5)
        self.assertEqual(result['bounds_mm']['max'][2],10.)
        self.assertEqual(result['feature_coverage']['corner_reliefs'],4)
        self.assertEqual(len(result['feature_coverage']['drilled_hole_ids']),5)
        for move in result['moves']:
            if move['kind']=='rapid' and move['from_mm'][:2]!=move['to_mm'][:2]:
                self.assertEqual(move['from_mm'][2],10.);self.assertEqual(move['to_mm'][2],10.)
        artifact=next(a for a in result['artifacts'] if a['filename']=='plate.nc')
        import base64
        code=base64.b64decode(artifact['content_base64']).decode('ascii')
        self.assertIn('G21 G90 G17 G94',code);self.assertIn('G43 H3',code);self.assertIn('Z-27.500000',code)
        self.assertTrue(code.endswith('M30\n%\n'));self.assertFalse(result['tool_cutting_authorized'])

    def test_declared_motion_time_uses_euclidean_lengths_and_declared_feeds(self):
        result=self.path()
        expected=sum(60*math.dist(m['from_mm'],m['to_mm'])/m['feed_mm_min'] for m in result['moves'])
        self.assertAlmostEqual(result['ideal_motion_time_s'],expected,places=9)
        self.assertIn('acceleration',' '.join(result['engineering_gaps']))

    def test_final_depth_cutter_envelope_reaches_both_short_walls_continuously(self):
        result=self.path();pocket=result['features']['pocket'];radius=pocket['relief_radius_mm']
        ymin,ymax=-pocket['width_mm']/2+radius,pocket['width_mm']/2-radius
        for wall in (-pocket['length_mm']/2+radius,pocket['length_mm']/2-radius):
            spans=[]
            for move in result['moves']:
                a,b=move['from_mm'],move['to_mm']
                if (move['kind']=='cut' and a[2]==b[2]==-pocket['depth_mm']
                        and math.isclose(a[0],wall,abs_tol=1e-6) and math.isclose(b[0],wall,abs_tol=1e-6)):
                    spans.append(sorted([a[1],b[1]]))
            cursor=ymin
            for low,high in sorted(spans):
                if low>cursor+2e-6:break
                cursor=max(cursor,high)
            self.assertGreaterEqual(cursor,ymax-2e-6,'A raster-only short wall retains uncut scallops')

    def test_fixture_collision_and_axis_envelope_refuse_offline_code(self):
        data=deepcopy(self.cam['payload']['worker_input'])
        data['cam']['clamps']=[{'min':[-55.,-40.,-10.],'max':[-45.,-30.,5.]}]
        with self.assertRaisesRegex(ValueError,'intersects'):self.path(data)
        data=deepcopy(self.cam['payload']['worker_input']);data['cam']['travel_envelope_mm']['min'][0]=-50
        with self.assertRaisesRegex(ValueError,'travel'):self.path(data)

    def test_wrong_tool_diameter_flutes_and_support_gap_refuse(self):
        for target,value in [('diameter_mm',8.),('flute_length_mm',20.)]:
            data=deepcopy(self.cam['payload']['worker_input']);data['cam']['tools']['guide_drill'][target]=value
            with self.subTest(target=target),self.assertRaises(ValueError):self.path(data)
        data=deepcopy(self.cam['payload']['worker_input']);data['cam']['support_gap_mm']=1
        with self.assertRaisesRegex(ValueError,'Support gap'):self.path(data)

    def test_holder_must_stay_above_stock_at_the_deepest_cut(self):
        data=deepcopy(self.cam['payload']['worker_input'])
        data['cam']['tools']['pocket'].update(flute_length_mm=2.,stickout_mm=2.)
        with self.assertRaisesRegex(ValueError,'holder'):self.path(data)

    def test_path_budget_refuses_before_large_allocation(self):
        data=deepcopy(self.cam['payload']['worker_input'])
        data['assembly_input']['assembly']['seat_relief_radius_mm']=1.
        data['cam']['tools']['pocket']['diameter_mm']=2.
        data['cam'].update(stepdown_mm=.1,stepover_fraction=.1,peck_mm=.1)
        with self.assertRaisesRegex(ValueError,'budget'):self.path(data)

    def test_moving_plate_setup_flips_y_and_keeps_actual_bore_depth(self):
        data=deepcopy(self.cam['payload']['worker_input']);data['component']='moving_plate'
        data['assembly_input']['assembly']['ejector_xy_mm']=[[-12.,3.],[12.,-4.]]
        data['cam']['tools']['bore_drill']['diameter_mm']=3.1
        result=self.path(data)
        ejectors=[h['xy_mm'] for h in result['features']['drilled_holes'] if h['id'].startswith('ejector')]
        self.assertEqual(ejectors,[[-12.,-3.],[12.,4.]])
        self.assertIn('Y=-y',result['setup']['component_to_setup'])

    def test_step_replay_normalizes_only_export_timestamp(self):
        raw=b"ISO-10303-21;\nHEADER;FILE_NAME('fixed','2026-10-29T12:00:00');FILE_SCHEMA(('AP214'));ENDSEC;DATA;#1=ENTITY();ENDSEC;END-ISO-10303-21;"
        later=raw.replace(b'12:00:00',b'13:45:31')
        self.assertEqual(_semantic(raw,'step'),_semantic(later,'step'))
        self.assertEqual(_semantic(raw,'step'),assembly_worker.semantic_bytes(raw,'step'))
        self.assertNotEqual(_semantic(raw,'step'),_semantic(raw.replace(b'AP214',b'AP999'),'step'))
        with self.assertRaises(ValueError):_semantic(raw.replace(b'ISO-10303-21;',b'BAD;',1),'step')


@unittest.skipUnless(WORKER.is_file(),'Optional real CadQuery worker requires scripts/setup-tooling.sh')
class ActualToolingCompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.s=Service(Path(cls.temp.name)/'real.db')
        cls.domain=ToolingCompletion(cls.s);cls.ids=seed_tooling_completion(cls.s)
        cls.mould=cls.domain.operate('generate_mould_assembly',{'plan_id':cls.ids['mould_plan_id']})['record']
        cls.cam=cls.domain.operate('plan_tooling_cam',{'plan_id':cls.ids['cam_plan_id'],'mould_result_id':cls.mould['id']})['record']

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def test_actual_step_readbacks_stl_scenes_and_offline_code_are_retained(self):
        p=self.mould['payload'];self.assertEqual(p['computation']['component_solid_count'],10)
        self.assertAlmostEqual(p['computation']['metal_intersection_volume_mm3'],0.)
        self.assertEqual(set(p['scenes']),{'fixed_plate','moving_plate','cavity','core'})
        self.assertEqual(len(p['files']),12)
        for result in (self.mould,self.cam):
            for name,item in result['payload']['files'].items():
                raw=self.s.artifacts.read(item['artifact_id'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),item['sha256'])
                if name.endswith('.step'):self.assertIn(b'ISO-10303-21;',raw)
            self.assertTrue(all(result['payload'][field] is False for field in FLAGS))
        self.assertEqual(self.cam['payload']['component_step_sha256'],p['files']['fixed_plate.step']['sha256'])
        self.assertIn(b'M30',self.s.artifacts.read(self.cam['payload']['files']['plate.nc']['artifact_id']))

    def test_actual_installed_worker_replays_cad_and_cam_without_new_intermediate_records(self):
        for result in (self.mould,self.cam):
            before=len(self.s.ledger.list())
            verified=self.domain.operate('verify_tooling_completion',{'result_id':result['id']})
            self.assertEqual(verified['result']['status'],'verified_computation')
            self.assertEqual(len(self.s.ledger.list()),before+1)
            self.assertEqual(verified['result']['result_hash'],result['hash'])
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_coordinated_result_response_forgery_still_fails_actual_recomputation(self):
        source=self.domain._checked(self.mould['id'],'research')[1]
        changed=deepcopy(source);changed['shapes']['fixed_plate']['volume_mm3']+=100
        raw=self.domain._blob(canonical(changed).encode(),'forged-response.json',[self.ids['mould_plan_id']],'research')
        p=deepcopy(self.mould['payload']);old=p['artifact_id'];p['artifact_id']=raw['id'];p['artifact_sha256']=raw['payload']['sha256']
        p['computation']=self.domain._core(changed);p['computation_digest']=digest(p['computation'])
        parents=[raw['id'] if key==old else key for key in self.mould['parents']]
        p['bound_record_hashes']={key:self.s.ledger.get(key)['hash'] for key in parents}
        forged=self.s.ledger.append('mould_assembly_result',p,parents)
        with self.assertRaisesRegex(ValueError,'reproduce'):
            self.domain.operate('verify_tooling_completion',{'result_id':forged['id']})

    def test_wrong_mould_revision_cannot_feed_cam(self):
        other=deepcopy(self.s.ledger.get(self.ids['mould_plan_id'])['payload']['input_snapshot']);other['name']='Another exact plan'
        plan=self.domain.record('mould_assembly_plan',other)
        data=deepcopy(self.s.ledger.get(self.ids['cam_plan_id'])['payload']['input_snapshot']);data['mould_plan_id']=plan['id']
        cam=self.domain.record('tooling_cam_plan',data)
        with self.assertRaisesRegex(ValueError,'exact frozen mould'):
            self.domain.operate('plan_tooling_cam',{'plan_id':cam['id'],'mould_result_id':self.mould['id']})


if __name__=='__main__':unittest.main()
