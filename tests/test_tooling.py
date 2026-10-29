"""Public revision, provenance, CAD and machine-envelope tooling contracts."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from polyforge.mcp import API,Bridge
from polyforge.server import make_server
from polyforge.service import Service
from polyforge.tooling_demo import seed_tooling
from polyforge.tooling_contract import geometry_expectations,validate_cad,validate_cell

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/tooling/bin/python'


class _ToolingCase(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'tooling.sqlite3');self.ids=seed_tooling(self.s)

    def tearDown(self):self.temp.cleanup()

    def design_input(self):
        p=self.s.ledger.get(self.ids['design_id'])['payload']
        return {k:deepcopy(p[k]) for k in ('name','definition_id','machine_fit_id','process_screen_id','process_binding_basis','cad_input','review_inputs','parameter_source_ids','source_ids')}

    def cell_input(self):
        p=self.s.ledger.get(self.ids['cell_profile_id'])['payload']
        return {k:deepcopy(p[k]) for k in ('name','machine_profile_id','cnc_machine_id','press_limits','cnc_limits','parameter_source_ids','source_ids')}

    def compile(self,design_id=None):
        return self.s.operate('compile_tooling_design',{'design_id':design_id or self.ids['design_id']})['record']

class ToolingContracts(_ToolingCase):
    def test_registered_seams_and_seed_preserve_prior_records(self):
        before={r['id']:r['hash'] for r in self.s.ledger.list()}
        self.assertFalse(seed_tooling(self.s)['created'])
        self.assertEqual(before,{r['id']:r['hash'] for r in self.s.ledger.list()})
        self.assertIn('tooling_design',self.s.record_kinds());self.assertIn('generate_tooling_geometry',self.s.operation_names())
        directory=self.s.programs.state();domain=next(row for row in directory['domains'] if row['id']=='tooling')
        self.assertEqual(domain['intelligence_layer'],'materials_and_process_development')

    def test_shrinkage_is_fraction_of_tool_dimensions_and_volume_is_independent(self):
        cad=self.design_input()['cad_input'];cad['part']['draft_deg']=0;cad['shrinkage_fraction']=[.02,.01,0]
        expected=geometry_expectations(cad)
        nominal=60*40*18-56*36*16
        self.assertAlmostEqual(expected['nominal_part_volume_mm3'],nominal)
        self.assertAlmostEqual(expected['compensated_part_volume_mm3'],nominal/(.98*.99))
        self.assertAlmostEqual(expected['feature_nominals_mm']['cavity_length_top_mm'],60/.98)
        self.assertEqual(expected['feature_nominals_mm']['part_length_top_mm'],60)

    def test_compilation_matches_complete_shot_area_and_exact_nominal_wall_reference(self):
        c=self.compile()['payload'];self.assertEqual(c['status'],'ready_for_geometry');self.assertFalse(c['tool_cutting_authorized'])
        self.assertTrue(all(r['status']=='within' for r in c['checks']))
        p=self.design_input();p['review_inputs']['runner_volume_cm3']+=1
        d=self.s.record('tooling_design',p);r=self.compile(d['id'])['payload']
        self.assertEqual(r['status'],'blocked');self.assertIn('shot_volume_identity',r['blocked_reasons'])

    def test_unknown_shrinkage_and_runner_inputs_are_preserved_without_invoking_worker(self):
        p=self.design_input();p['cad_input']['shrinkage_fraction'][0]=None;p['review_inputs']['runner_volume_cm3']=None
        d=self.s.record('tooling_design',p)
        with patch.object(self.s.tooling.worker,'call',side_effect=AssertionError('Unknown geometry reached kernel')):
            c=self.compile(d['id']);self.assertEqual(c['payload']['status'],'blocked')
            self.assertIsNone(c['payload']['geometry_expectations'])
            with self.assertRaisesRegex(ValueError,'ready'):self.s.operate('generate_tooling_geometry',{'compilation_id':c['id']})

    def test_source_purpose_and_each_parameter_provenance_are_required(self):
        p=self.design_input();p['parameter_source_ids']['shrinkage_fraction']=[]
        with self.assertRaises(ValueError):self.s.record('tooling_design',p)
        restricted=self.s.record('source',{'title':'Display-only reference','origin':'local','nature':'synthetic','content':'Not research evidence','permitted_uses':['display']})
        p=self.design_input();p['parameter_source_ids']['shrinkage_fraction']=[restricted['id']]
        with self.assertRaisesRegex(ValueError,'permit'):self.s.record('tooling_design',p)
        with self.assertRaisesRegex(ValueError,'research'):self.s.operate('compile_tooling_design',{'design_id':self.ids['design_id'],'purpose':'supplier_review'})

    def test_typed_parameter_evidence_cannot_belong_to_another_material(self):
        a=self.s.artifacts.put(b'Other candidate shrinkage','other.txt','text/plain',[],
            {'nature':'reported','permitted_uses':['research'],'definition_id':'material_definition:another'})
        p=self.design_input();p['parameter_source_ids']['shrinkage_fraction']=[a['id']]
        with self.assertRaisesRegex(ValueError,'another exact material'):self.s.record('tooling_design',p)

    def test_cad_fields_budgets_and_invalid_types_are_bounded_before_worker(self):
        for value in (True,10**400,'60',float('inf'),None):
            p=self.design_input();p['cad_input']['part']['length_mm']=value
            with self.subTest(value=str(value)[:20]),self.assertRaises(ValueError):self.s.record('tooling_design',p)
        for field in ('script','output_path','gcode'):
            p=self.design_input();p['cad_input'][field]='not an executable extension'
            with self.assertRaises(ValueError):self.s.record('tooling_design',p)
        p=self.design_input();p['cad_input']['stock']['length_mm']=65
        with self.assertRaisesRegex(ValueError,'5mm'):self.s.record('tooling_design',p)
        p=self.design_input();p['cad_input']['stock']['material']=[]
        with self.assertRaises(ValueError):validate_cad(p['cad_input'])

    def test_tie_bar_less_and_unknown_clearance_are_distinct(self):
        p=self.cell_input();press,cnc=validate_cell(p['press_limits'],p['cnc_limits'])
        self.assertEqual(press['tie_bar_clearance_mm'],[None,None])
        p['press_limits']['tie_bar_clearance_mm'][0]=200
        with self.assertRaisesRegex(ValueError,'Tie-bar-less'):self.s.record('tooling_cell_profile',p)
        p=self.cell_input();p['press_limits']['tie_bar_mode']=[]
        with self.assertRaises(ValueError):validate_cell(p['press_limits'],cnc)

    def test_part_and_insert_nominals_cannot_be_silently_interchanged(self):
        for stage,feature in [('insert','part_length_top_mm'),('moulded_part','cavity_length_top_mm')]:
            spec={'stage':stage,'reference_temperature_K':293.15,'temperature_tolerance_K':2,
                'features':[{'feature_id':feature,'lower_tolerance_mm':.1,'upper_tolerance_mm':.1}]}
            with self.assertRaisesRegex(ValueError,'stage'):self.s.record('tooling_inspection_plan',{'name':'Incorrect geometry space','design_id':self.ids['design_id'],'spec':spec,'source_ids':[self.ids['source_id']]})

    def test_design_revision_requires_exact_predecessor_actor_and_reason(self):
        before=self.s.ledger.get(self.ids['design_id']);p=self.design_input();p['supersedes_id']=before['id']
        with self.assertRaisesRegex(ValueError,'actor'):self.s.record('tooling_design',p)
        p.update(revision_actor='Research tooling reviewer',revision_reason='New sourced dimension review')
        revised=self.s.record('tooling_design',p)
        self.assertIn(before['id'],revised['parents']);self.assertEqual(self.s.ledger.get(before['id'])['hash'],before['hash'])

    def test_worker_failure_retains_original_input_and_diagnostics(self):
        c=self.compile()
        with patch.object(self.s.tooling.worker,'call',side_effect=ValueError('Explicit kernel failure')):
            with self.assertRaisesRegex(ValueError,'kernel failure') as caught:self.s.operate('generate_tooling_geometry',{'compilation_id':c['id']})
        failure=self.s.ledger.get(caught.exception.result_record_id);self.assertEqual(failure['kind'],'tooling_execution_failure')
        raw=self.s.artifacts.read(failure['payload']['artifact_id']);self.assertIn(b'Explicit kernel failure',raw)
        self.assertIn(c['id'],failure['parents']);self.assertTrue(self.s.ledger.verify_chain()['valid'])


@unittest.skipUnless(WORKER.is_file(),'Optional CadQuery worker requires scripts/setup-tooling.sh')
class ToolingKernelIntegration(_ToolingCase):
    def geometry(self):
        return self.s.operate('generate_tooling_geometry',{'compilation_id':self.compile()['id']})['record']

    def inspect_geometry(self,g):
        return self.s.operate('assess_tooling_inspection',{'plan_id':self.ids['inspection_plan_id'],'geometry_id':g['id'],'artifact_id':self.ids['measurement_artifact_id']})['record']

    def test_actual_step_stl_and_scenes_preserve_units_and_source_hashes(self):
        g=self.geometry();p=g['payload'];self.assertEqual(p['backend'],'CadQuery/OpenCASCADE')
        self.assertEqual(len(p['files']),7);self.assertEqual(set(p['scenes']),{'part','cavity','core'})
        for name,entry in p['files'].items():
            raw=self.s.artifacts.read(entry['artifact_id']);self.assertEqual(hashlib.sha256(raw).hexdigest(),entry['sha256'])
            if name.endswith('.step'):self.assertIn(b'ISO-10303-21',raw)
        for scene_id in p['scenes'].values():
            scene=self.s.ledger.get(scene_id)['payload'];self.assertEqual(scene['unit'],'mm');self.assertGreater(len(scene['triangles']),0)
        self.assertTrue(p['complementarity']['passed']);self.assertAlmostEqual(p['complementarity']['metal_intersection_volume_mm3'],0)
        self.assertFalse(p['tool_cutting_authorized'])

    def test_known_bad_cnc_limit_dominates_unknown_press_data_and_other_checks_remain(self):
        g=self.geometry();p=self.cell_input();p['press_limits']['opening_stroke_mm']=None;p['cnc_limits']['travel_mm'][0]=30
        cell=self.s.record('tooling_cell_profile',p);result=self.s.operate('assess_tooling_fit',{'geometry_id':g['id'],'cell_profile_id':cell['id']})['result']
        self.assertEqual(result['status'],'outside_declared_envelope');rows={r['code']:r for r in result['checks']}
        self.assertEqual(rows['opening_stroke']['status'],'unresolved');self.assertEqual(rows['cavity_cnc_travel_x']['status'],'outside')
        self.assertEqual(rows['maximum_mould_height']['status'],'within');self.assertFalse(result['tool_cutting_authorized'])

    def test_declared_mould_assembly_must_contain_both_inserts(self):
        p=self.design_input();p['review_inputs']['mould_assembly_mm'][0]=50;d=self.s.record('tooling_design',p)
        c=self.compile(d['id']);g=self.s.operate('generate_tooling_geometry',{'compilation_id':c['id']})['record']
        f=self.s.operate('assess_tooling_fit',{'geometry_id':g['id'],'cell_profile_id':self.ids['cell_profile_id']})['result']
        self.assertEqual(f['status'],'outside_declared_envelope')

    def test_original_dimensional_rows_retain_outside_width_missing_floor_and_review_feedback(self):
        g=self.geometry();assessment=self.inspect_geometry(g);a=assessment['payload']
        self.assertEqual(a['status'],'outside_declared_tolerance');rows={r['feature_id']:r for r in a['features']}
        self.assertEqual(rows['part_length_top_mm']['status'],'within');self.assertEqual(rows['part_width_top_mm']['status'],'outside')
        self.assertEqual(rows['part_floor_mm']['status'],'unresolved')
        proposal=self.s.operate('propose_tooling_revision',{'assessment_id':assessment['id']})['result']
        width=next(v for v in proposal['feedback']['deviations'] if v['feature_id']=='part_width_top_mm')
        self.assertAlmostEqual(width['delta_mm'],.14);self.assertAlmostEqual(width['review_correction_mm'],-.14)
        self.assertIsNone(proposal['new_design_id']);self.assertFalse(proposal['automatic_geometry_update']);self.assertFalse(proposal['shrinkage_inferred'])
        self.assertFalse(a['calibrated_metrology_established'])

    def test_altered_geometry_metrics_and_copied_inspection_results_are_rejected(self):
        g=self.geometry();bad=deepcopy(g['payload']);bad['feature_nominals_mm']['part_length_top_mm']=600
        forged=self.s.ledger.append('tooling_geometry',bad,g['parents'])
        with self.assertRaisesRegex(ValueError,'dimensions'):self.s.operate('assess_tooling_fit',{'geometry_id':forged['id'],'cell_profile_id':self.ids['cell_profile_id']})
        assessment=self.inspect_geometry(g);copied=deepcopy(assessment['payload']);copied['status']='within_declared_tolerance'
        forged=self.s.ledger.append('tooling_inspection_assessment',copied,assessment['parents'])
        with self.assertRaisesRegex(ValueError,'reproduced'):self.s.operate('propose_tooling_revision',{'assessment_id':forged['id']})

    def test_restricted_measurement_bytes_are_not_read(self):
        g=self.geometry();artifact=self.s.artifacts.put(b'display only','private.csv','text/csv',[],{'nature':'reported','permitted_uses':['display']})
        original=self.s.artifacts.read
        def read(key):
            if key==artifact['id']:raise AssertionError('Purpose check happened after reading restricted measurement')
            return original(key)
        with patch.object(self.s.artifacts,'read',side_effect=read),self.assertRaisesRegex(ValueError,'permit'):
            self.s.operate('assess_tooling_inspection',{'geometry_id':g['id'],'plan_id':self.ids['inspection_plan_id'],'artifact_id':artifact['id']})

    def test_typed_measurement_identity_mismatch_is_rejected_before_reading(self):
        g=self.geometry();artifact=self.s.artifacts.put(b'Wrong design dimensional rows','other.csv','text/csv',[],
            {'nature':'reported','permitted_uses':['research'],'design_id':'tooling_design:other'})
        original=self.s.artifacts.read
        def read(key):
            if key==artifact['id']:raise AssertionError('Known wrong-design measurements were read')
            return original(key)
        with patch.object(self.s.artifacts,'read',side_effect=read),self.assertRaisesRegex(ValueError,'another exact design'):
            self.s.operate('assess_tooling_inspection',{'geometry_id':g['id'],'plan_id':self.ids['inspection_plan_id'],'artifact_id':artifact['id']})

    def test_reviewed_width_revision_rebinds_process_and_preserves_the_original_geometry(self):
        g=self.geometry();inspection=self.inspect_geometry(g);before={r['id']:r['hash'] for r in self.s.ledger.list()}
        p=self.design_input();p['cad_input']['part']['width_mm']=39.86
        p.update(supersedes_id=self.ids['design_id'],feedback_assessment_id=inspection['id'],
            revision_actor='Synthetic tooling reviewer',revision_reason='Review-only dimensional correction hypothesis; no calibrated shrinkage inference')
        provisional=self.s.record('tooling_design',p);blocked=self.compile(provisional['id'])
        self.assertEqual(blocked['payload']['status'],'blocked')
        self.assertIn('projected_area_identity',blocked['payload']['blocked_reasons'])
        old=self.s.ledger.get(self.ids['machine_fit_id'])['payload'];expected=geometry_expectations(p['cad_input']);review=p['review_inputs']
        requirements=deepcopy(old['requirements']);requirements['projected_area']['value']=(expected['projected_area_mm2']+review['runner_projected_area_mm2'])/100
        requirements['shot_volume']['value']=expected['compensated_part_volume_mm3']/1000+review['runner_volume_cm3']
        fit=self.s.operate('assess_candidate_machine_fit',{'profile_id':old['profile_id'],'definition_id':p['definition_id'],
            'requirements':requirements,'source_ids':p['source_ids']})['record']
        plan=self.s.ledger.get(self.ids['process_plan_id'])['payload'];inputs=deepcopy(plan['inputs'])
        inputs.update(width_m=.03986,shot_volume_m3=requirements['shot_volume']['value']*1e-6)
        plan=self.s.record('moulding_screen_plan',{'name':'Explicit revised-width process reference','definition_id':p['definition_id'],
            'machine_fit_id':fit['id'],'inputs':inputs,'parameter_source_ids':{k:p['source_ids'] for k in inputs},'source_ids':p['source_ids']})
        process=self.s.operate('evaluate_mix_process_screen',{'plan_id':plan['id']})['record'];p.update(machine_fit_id=fit['id'],process_screen_id=process['id'])
        revised=self.s.record('tooling_design',p);compiled=self.compile(revised['id']);self.assertEqual(compiled['payload']['status'],'ready_for_geometry')
        generated=self.s.operate('generate_tooling_geometry',{'compilation_id':compiled['id']})['record']
        self.assertEqual(generated['payload']['feature_nominals_mm']['part_width_top_mm'],39.86)
        self.assertNotEqual(generated['id'],g['id']);self.assertIn(inspection['id'],revised['parents'])
        self.assertTrue(all(self.s.ledger.get(key)['hash']==value for key,value in before.items()))

    def test_public_sixteen_node_program_and_package_keep_all_outputs(self):
        server=make_server(self.s.ledger.path,port=0)
        try:
            c=server.service.operate('compile_computational_program',{'program_id':self.ids['program_id']})['result'];self.assertEqual(c['status'],'ready',c['diagnostics'])
            run=server.workflows.submit(c['workflow_plan_id']);deadline=time.monotonic()+60
            while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
                self.assertLess(time.monotonic(),deadline);time.sleep(.05);run=server.workflows.get(run['id'])
            self.assertEqual(run['status'],'succeeded',run);self.assertEqual(len(run['nodes']),16)
            def output(stage):return self.s.ledger.get(run['nodes'][next(r['output_node_id'] for r in c['stages'] if r['id']==stage)]['result_record_id'])
            package=output('review_package')['payload'];self.assertFalse(package['tool_cutting_authorized']);self.assertEqual(package['cam_status'],'not_generated')
            self.assertEqual(package['feedback_proposal_id'],output('feedback')['id'])
            self.assertEqual(output('geometry')['payload']['runtime_probe_id'],output('runtime')['id'])
            sheet=self.s.artifacts.read(package['review_sheet_artifact_id']);self.assertIn(output('geometry')['id'].encode(),sheet)
            self.assertIn(b'outside_declared_tolerance',sheet);self.assertIn(b'unknown_value_mm',sheet)
            for label in ('drawing_artifact_id','review_sheet_artifact_id'):self.assertGreater(len(self.s.artifacts.read(package[label])),100)
            self.assertTrue(self.s.ledger.verify_chain()['valid']);self.assertEqual(self.s.state()['physical_observations'],0)
        finally:server.server_close()

    def test_http_collections_and_mcp_use_the_same_registered_contracts(self):
        server=make_server(self.s.ledger.path,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            api=API(f'http://127.0.0.1:{server.server_port}');state=api.call('/api/tooling');self.assertFalse(state['tool_cutting_authorized'])
            seeded=api.call('/api/tooling/demo',{});self.assertFalse(seeded['created']);self.assertEqual(seeded['compilation_status'],'ready')
            # API dispatch is the same stdio MCP implementation used by agents.
            reply=Bridge(api.endpoint).dispatch({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'materials.compile_tooling_design','arguments':{'design_id':self.ids['design_id']}}})
            self.assertNotIn('error',reply);self.assertFalse(reply['result'].get('isError',False))
        finally:server.shutdown();server.server_close();thread.join(3)


if __name__=='__main__':unittest.main()
