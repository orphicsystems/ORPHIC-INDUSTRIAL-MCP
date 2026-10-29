"""Process-route, layered-material, continuous-genealogy and mass-balance checks."""
import tempfile
import unittest
from pathlib import Path

from polyforge.ledger import Ledger
from polyforge.processes import Processes


class ProcessesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.ledger=Ledger(Path(self.temp.name)/'ledger.sqlite3')
        self.processes=Processes(self.ledger)
        self.source=self.ledger.append('source',{'title':'Declared reference','permitted_uses':['research']})
        self.grade=self.ledger.append('grade',{'name':'Grade A'})
        self.other_grade=self.ledger.append('grade',{'name':'Grade B'})
        self.lot=self.ledger.append('lot',{'name':'Lot A','grade_id':self.grade['id'],'nature':'synthetic'},[self.grade['id']])
        self.machine=self.ledger.append('machine',{'name':'Synthetic cell','nature':'synthetic','processes':['injection_moulding','extrusion_blow_moulding','thermoforming'],
            'additional_capabilities':['temperature_control','injection_unit','extrusion_head','blow_air','sheet_heating','forming_pressure']})
        self.part=self.ledger.append('part',{'grade_id':self.grade['id'],'process':'injection_moulding'})
        self.tool=self.ledger.append('tool',{'part_id':self.part['id'],'process':'injection_moulding'})

    def tearDown(self):self.temp.cleanup()

    def profile(self,**overrides):
        data={'grade_id':self.grade['id'],'polymer_family':'HDPE','supplied_form':'pellets','mechanism':'melt','supported_routes':['injection_moulding','extrusion_blow_moulding'],'source_ids':[self.source['id']],'assumptions':[]}
        data.update(overrides)
        return self.processes.record('material_profile',data)

    def route(self,profile=None,route='injection_moulding',**overrides):
        profile=profile or self.profile()
        conditions={'melt_temperature':{'value':200,'unit':'C'},'mould_temperature':{'value':30,'unit':'C'},'injection_pressure':{'value':80,'unit':'MPa'}}
        intermediates=[]
        if route=='extrusion_blow_moulding':
            conditions={'melt_temperature':{'value':200,'unit':'C'},'mould_temperature':{'value':30,'unit':'C'},'blow_pressure':{'value':.5,'unit':'MPa'}}
            intermediates=['parison']
        if route=='thermoforming':
            conditions={'sheet_temperature':{'value':150,'unit':'C'},'forming_pressure':{'value':.1,'unit':'MPa'}}
            intermediates=['sheet']
        data={'name':'Declared route','material_profile_id':profile['id'],'route':route,'intermediate_types':intermediates,'required_capabilities':[],'conditions':conditions}
        data.update(overrides)
        return self.processes.record('process_route',data)

    def compile(self,route,**overrides):
        data={'route_id':route['id'],'machine_id':self.machine['id'],'tool_id':self.tool['id']}
        data.update(overrides)
        return self.processes.operate('compile_manufacturing_plan',data)['result']

    def test_declared_complete_injection_contract_seals_without_qualification(self):
        route=self.route()
        result=self.compile(route)
        self.assertEqual(result['status'],'ready')
        self.assertFalse(result['plan']['machine_write_enabled'])
        self.assertEqual(result['plan']['qualification'],'NOT_QUALIFIED_SYNTHETIC_ONLY')
        self.assertTrue(result['digest'])
        self.assertEqual(self.compile(route)['digest'],result['digest'])
        self.assertFalse(result['physics_models'][0]['registered'])

    def test_ptfe_sinter_profile_never_becomes_ordinary_injection(self):
        profile=self.profile(polymer_family='PTFE',supplied_form='granular_powder',mechanism='sinter',supported_routes=['injection_moulding','sintering'])
        result=self.compile(self.route(profile))
        self.assertEqual(result['status'],'blocked')
        self.assertTrue(any('mechanism' in r['field'] or 'PTFE' in r['message'] for r in result['diagnostics']))

    def test_supplied_form_and_auxiliaries_checked(self):
        profile=self.profile(supported_routes=['thermoforming'])
        result=self.compile(self.route(profile,route='thermoforming'),tool_id=None)
        self.assertEqual(result['status'],'blocked')
        self.assertTrue(any('form' in d['field'] for d in result['diagnostics']))
        profile=self.profile()
        route=self.route(profile,route='extrusion_blow_moulding')
        machine=self.ledger.append('machine',{'processes':['extrusion_blow_moulding'],'additional_capabilities':[],'nature':'synthetic'})
        result=self.compile(route,machine_id=machine['id'],tool_id=None)
        self.assertTrue(any('capabilities' in d['field'] for d in result['diagnostics']))

    def test_missing_conditions_and_physics_are_explicit(self):
        result=self.compile(self.route(conditions={'melt_temperature':{'unresolved':True,'unit':'C'}},required_capabilities=['physics:injection_flow']))
        self.assertEqual(result['status'],'blocked')
        self.assertTrue(any('physics' in d['message'].lower() for d in result['diagnostics']))
        self.assertTrue(any('conditions' in d['field'] for d in result['diagnostics']))

    def test_profile_requires_retained_grade_and_source(self):
        with self.assertRaises(ValueError):self.profile(source_ids=[])
        with self.assertRaises(ValueError):self.profile(grade_id=self.source['id'])

    def test_ordered_layers_close_in_explicit_units(self):
        architecture=self.processes.record('material_architecture',{
            'name':'Two layers','topology':'multilayer','layers':[
                {'id':'outer','grade_id':self.grade['id'],'function':'weather protection','thickness':{'value':200,'unit':'um'}},
                {'id':'inner','grade_id':self.other_grade['id'],'function':'barrier','thickness':{'value':.1,'unit':'mm'}}],
            'interfaces':[{'from':'outer','to':'inner','joining':'coextruded','requirements':[]}],
            'total_thickness':{'value':.3,'unit':'mm'}})
        self.assertAlmostEqual(architecture['payload']['known_thickness_mm'],.3)
        self.assertEqual(architecture['payload']['thickness_closure'],'closed')
        self.assertIn(self.grade['id'],architecture['parents'])

    def test_unknown_layer_is_not_filled_as_zero(self):
        architecture=self.processes.record('material_architecture',{
            'name':'Unknown liner','topology':'liner','layers':[
                {'id':'body','grade_id':self.grade['id'],'function':'structural','thickness':{'value':1,'unit':'mm'}},
                {'id':'liner','unresolved':True,'function':'unknown supplier liner'}],
            'interfaces':[{'from':'body','to':'liner','joining':'unresolved','requirements':[]}],
            'total_thickness':{'value':2,'unit':'mm'}})
        self.assertEqual(architecture['payload']['thickness_closure'],'underdetermined')
        self.assertIsNone(architecture['payload']['layers'][1].get('thickness'))
        result=self.compile(self.route(),architecture_id=architecture['id'])
        self.assertEqual(result['status'],'blocked')

    def test_nonadjacent_cycle_duplicate_layer_and_bad_closure_rejected(self):
        base={'name':'Layer test','topology':'multilayer','layers':[
            {'id':'a','grade_id':self.grade['id'],'function':'one','thickness':{'value':1,'unit':'mm'}},
            {'id':'b','grade_id':self.grade['id'],'function':'two','thickness':{'value':1,'unit':'mm'}}],
            'interfaces':[{'from':'a','to':'b','joining':'bonded','requirements':[]}]}
        for overrides in ({'interfaces':[{'from':'a','to':'b','joining':'bonded','requirements':[]},{'from':'b','to':'a','joining':'bonded','requirements':[]}]},
                          {'layers':[base['layers'][0],base['layers'][0]]},
                          {'total_thickness':{'value':1,'unit':'mm'}}):
            with self.subTest(overrides=overrides),self.assertRaises(ValueError):
                self.processes.record('material_architecture',dict(base,**overrides))

    def test_blend_has_one_quantity_basis_not_duplicate_layers(self):
        formulation={'basis':'mass_as_supplied','ingredients':[{'id':'resin','amount':100},{'id':'additive','amount':10}]}
        result=self.processes.record('material_architecture',{'name':'Blend','topology':'blend','formulation':formulation})
        self.assertAlmostEqual(result['payload']['normalized_formulation']['ingredients'][1]['mass_fraction'],10/110)
        with self.assertRaises(ValueError):
            self.processes.record('material_architecture',{'name':'Double counted','topology':'blend','formulation':formulation,'layers':[{'id':'a','grade_id':self.grade['id'],'function':'duplicate'}]})

    def test_intermediate_state_is_quantified_and_sourced(self):
        result=self.processes.record('intermediate',{'name':'Preform','type':'preform','grade_id':self.grade['id'],'source_ids':[self.source['id']],
            'state':{'temperature':{'value':23,'unit':'C'},'wall_thickness':{'value':2,'unit':'mm'}}})
        self.assertEqual(result['payload']['state']['wall_thickness']['value'],2)
        with self.assertRaises(ValueError):
            self.processes.record('intermediate',{'name':'Bad state','type':'preform','grade_id':self.grade['id'],'source_ids':[self.source['id']],'state':{'temperature':23}})

    def run_record(self,**overrides):
        route=self.route()
        data={'name':'Recorded run','machine_id':self.machine['id'],'route_id':route['id'],'grade_id':self.grade['id'],'lot_ids':[self.lot['id']],
            'started_at':'2026-01-01T00:00:00Z','ended_at':'2026-01-01T01:00:00Z','nature':'synthetic'}
        data.update(overrides)
        return self.processes.record('continuous_run',data)

    def segment(self,run,**overrides):
        data={'run_id':run['id'],'started_at':'2026-01-01T00:10:00Z','ended_at':'2026-01-01T00:20:00Z','lot_ids':[self.lot['id']],
            'mapping_basis':'recorded','source_ids':[self.source['id']],'output_form':'extrudate'}
        data.update(overrides)
        return self.processes.record('production_segment',data)

    def test_run_and_segment_interval_checks_preserve_associations(self):
        run=self.run_record()
        segment=self.segment(run)
        self.assertFalse(segment['payload']['exact_genealogy'])
        self.assertEqual(segment['payload']['genealogy_precision'],'recorded_interval_association')
        self.assertIn(run['id'],segment['parents'])
        with self.assertRaises(ValueError):self.run_record(started_at='2026-01-01T00:00:00')
        with self.assertRaises(ValueError):self.segment(run,ended_at='2026-01-01T02:00:00Z')

    def test_lag_association_requires_explicit_uncertainty(self):
        run=self.run_record()
        with self.assertRaises(ValueError):self.segment(run,mapping_basis='transport_lag_model',lag_assumptions={'lag':{'value':60,'unit':'s'},'model_revision':'transport/1'})
        segment=self.segment(run,mapping_basis='transport_lag_model',lag_assumptions={'lag':{'value':60,'unit':'s'},'uncertainty':{'value':10,'unit':'s'},'model_revision':'transport/1'})
        self.assertEqual(segment['payload']['genealogy_precision'],'estimated_transport_lag')
        self.assertEqual(segment['payload']['estimated_input_interval']['started_at'],'2026-01-01T00:08:50+00:00')
        self.assertFalse(segment['payload']['exact_genealogy'])
        self.assertEqual(segment['payload']['genealogy_status'],'underdetermined')

    def efficiency(self,**overrides):
        data={'boundary':'one moulding campaign','input_basis':'gross_processed','input_mass':{'value':100,'unit':'g'},
            'accepted':{'value':80,'unit':'g'},'runner_trim':{'value':10,'unit':'g'},'startup':{'value':5,'unit':'g'},
            'changeover':{'value':2,'unit':'g'},'reject':{'value':3,'unit':'g'},'recovered':{'value':8,'unit':'g'},
            'inventory_change':{'value':0,'unit':'g'},'recovery_source_categories':['runner_trim','reject'],'recovery_disposition':'retained'}
        data.update(overrides)
        return self.processes.operate('assess_material_efficiency',data)['result']

    def test_recovered_material_is_subset_not_extra_mass_output(self):
        result=self.efficiency()
        self.assertEqual(result['status'],'ready')
        self.assertEqual(result['accounted_mass_g'],100)
        self.assertEqual(result['discarded_loss_g'],12)
        self.assertAlmostEqual(result['accepted_yield'],.8)

    def test_internal_reuse_deducted_only_for_explicit_external_net_boundary(self):
        result=self.efficiency(input_basis='external_net',input_mass={'value':90,'unit':'g'},recovered={'value':10,'unit':'g'},recovery_disposition='reused_within_boundary')
        self.assertEqual(result['status'],'ready')
        self.assertEqual(result['accounted_mass_g'],90)
        self.assertAlmostEqual(result['accepted_yield'],80/90)

    def test_missing_mass_and_bad_closure_are_blocked_not_default_zero(self):
        result=self.efficiency(changeover=None)
        self.assertEqual(result['status'],'blocked')
        self.assertIsNone(result['accepted_yield'])
        self.assertIn('changeover',' '.join(result['reasons']))
        self.assertEqual(self.efficiency(input_mass={'value':101,'unit':'g'})['status'],'blocked')

    def test_recovery_overcount_and_incompatible_units_rejected(self):
        with self.assertRaises(ValueError):self.efficiency(recovered={'value':30,'unit':'g'})
        with self.assertRaises(ValueError):self.efficiency(input_mass={'value':100,'unit':'MPa'})

    def test_required_parameter_units_follow_quantity_kind(self):
        route=self.route(conditions={'melt_temperature':{'value':200,'unit':'C'},'mould_temperature':{'value':30,'unit':'C'},'injection_pressure':{'value':80,'unit':'C'}})
        result=self.compile(route)
        self.assertEqual(result['status'],'blocked')
        self.assertTrue(any('unit' in d['message'].lower() for d in result['diagnostics']))

    def test_each_layer_profile_must_match_route_physics_mechanism(self):
        other=self.profile(grade_id=self.other_grade['id'],mechanism='sinter',supplied_form='powder',supported_routes=['injection_moulding'])
        architecture=self.processes.record('material_architecture',{'name':'Two components','topology':'assembly','layers':[
            {'id':'a','grade_id':self.grade['id'],'function':'main','thickness':{'value':1,'unit':'mm'}},
            {'id':'b','grade_id':self.other_grade['id'],'function':'other','thickness':{'value':1,'unit':'mm'}}], 'interfaces':[]})
        result=self.compile(self.route(),architecture_id=architecture['id'],layer_profile_ids={'b':other['id']})
        self.assertEqual(result['status'],'blocked')

    def test_incomplete_timed_feed_coverage_stays_underdetermined(self):
        run=self.run_record(feed_intervals=[{'lot_id':self.lot['id'],'started_at':'2026-01-01T00:00:00Z','ended_at':'2026-01-01T00:15:00Z'}])
        segment=self.segment(run,mapping_basis='transport_lag_model',lag_assumptions={'lag':{'value':60,'unit':'s'},'uncertainty':{'value':10,'unit':'s'},'model_revision':'transport/1'})
        self.assertEqual(segment['payload']['genealogy_status'],'underdetermined')
