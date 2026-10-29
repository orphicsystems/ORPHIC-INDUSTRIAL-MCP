"""Declared composite grids, scientific accounting and existing GP inverse screening."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from polyforge.composites import CompositeDevelopment
from polyforge.discovery_demo import seed_discovery
from polyforge.service import Service


class CompositeDevelopmentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'composites.sqlite3');self.c=CompositeDevelopment(self.s)
        self.source=self.s.record('source',{'title':'Invented composite software controls','content':'All component/process values are invented numerical fixtures.',
            'origin':'local','nature':'synthetic','permitted_uses':['research']})
        self.material=self.s.record('material',{'name':'Synthetic filled thermoplastic','family':'thermoplastic','nature':'synthetic'},[self.source['id']])
        filler=self.s.record('material',{'name':'Synthetic filler','family':'mineral','nature':'synthetic'},[self.source['id']])
        self.base=self.s.record('grade',{'name':'Fictional matrix grade','supplier':'Synthetic supplier','specification_revision':'fictional/1','material_id':self.material['id'],'nature':'synthetic'},[self.source['id']])
        self.filler=self.s.record('grade',{'name':'Fictional filler grade','supplier':'Synthetic supplier','specification_revision':'fictional/1','material_id':filler['id'],'nature':'synthetic'},[self.source['id']])

    def tearDown(self):self.temp.cleanup()

    def density(self,value,temperature=298.15,unit='kg/m3'):
        return {'value':value,'unit':unit,'basis':'material_density_not_bulk_packing','conditions':{'temperature_K':temperature,'pressure_Pa':101325},
                'method_revision':'fictional-density/1','source_id':self.source['id']}

    def parameter(self,values=(440,460)):
        return {'values':list(values),'unit':'K','quantity_kind':'absolute_temperature','semantic_basis':'nominal_processing_temperature','availability':'before_experiment'}

    def space_input(self,**updates):
        data={'name':'Synthetic composite process grid','material_id':self.material['id'],'process':'injection_moulding','basis':'mass_as_supplied',
            'components':[{'id':'resin','role':'matrix','grade_id':self.base['id'],'min':.8,'max':1,'step':.1,'density':self.density(1000)},
                {'id':'filler','role':'filler','grade_id':self.filler['id'],'min':0,'max':.2,'step':.1,'density':self.density(2500),
                 'morphology':{'kind':'short_fiber','descriptors':{'initial_aspect_ratio':{'value':20,'unit':'1','quantity_kind':'generic','semantic_basis':'as_supplied_fiber_aspect_ratio','availability':'before_experiment'}}}}],
            'process_parameters':{'nominal_temperature':self.parameter()},'process_bounds':[{'key':'nominal_temperature','min':430,'max':470,'unit':'K'}],
            'source_ids':[self.source['id']],'max_combinations':100,'max_candidates':64}
        data.update(updates);return data

    def space(self,**updates):return self.c.record('composite_design_space',self.space_input(**updates))

    def propose(self,space=None,**updates):
        data={'design_space_id':(space or self.space())['id'],'max_count':4};data.update(updates)
        return self.c.operate('propose_composite_formulations',data)

    def test_closed_mixture_process_grid_preserves_exact_component_grades_and_nature(self):
        data=self.space_input();before=deepcopy(data);space=self.c.record('composite_design_space',data)
        result=self.propose(space)['result'];self.assertEqual(data,before)
        self.assertEqual(result['enumerated_count'],18);self.assertEqual(result['closed_candidate_count'],6)
        self.assertEqual(result['status'],'proposed_needs_model');self.assertEqual(len(result['selected']),4)
        self.assertEqual(result['nature'],'synthetic');self.assertFalse(result['processability_established'])
        self.assertFalse(result['physical_execution_authorized']);self.assertFalse(result['production_authorized'])
        self.assertIn('injection_pressure',result['unresolved_process_parameters'])
        for candidate in result['candidates']:
            self.assertAlmostEqual(sum(candidate['mass_fractions'].values()),1)
            form=self.s.ledger.get(candidate['formulation_id'])
            self.assertEqual({r['grade_id'] for r in form['payload']['formulation']['ingredients']},{self.base['id'],self.filler['id']})
            definition=self.s.ledger.get(candidate['definition_id'])
            self.assertNotIn('grade_id',definition['payload'])
            self.assertIn('component.filler.initial_aspect_ratio',definition['payload']['input_quantities'])
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_mass_to_reference_volume_conversion_is_not_weight_percent(self):
        data=self.space_input();data['components'][0].update(min=.8,max=.8);data['components'][1].update(min=.2,max=.2)
        result=self.propose(self.c.record('composite_design_space',data))['result']['candidates'][0]
        self.assertAlmostEqual(result['mass_fractions']['filler'],.2)
        self.assertAlmostEqual(result['reference_volume_fractions']['filler'],1/11)
        definition=self.s.ledger.get(result['definition_id'])['payload']
        self.assertEqual(definition['input_quantities']['composite.volume_fraction.filler']['semantic_basis'],'component_reference_volume')

    def test_volume_to_mass_conversion_uses_declared_material_density_and_normalizes(self):
        data=self.space_input(basis='volume_as_supplied');data['components'][0].update(min=.8,max=.8);data['components'][1].update(min=.2,max=.2)
        candidate=self.propose(self.c.record('composite_design_space',data))['result']['candidates'][0]
        self.assertAlmostEqual(candidate['reference_volume_fractions']['filler'],.2)
        self.assertAlmostEqual(candidate['mass_fractions']['filler'],500/1300)
        self.assertAlmostEqual(sum(candidate['mass_fractions'].values()),1)

    def test_unknown_density_keeps_volume_unresolved_without_imputing_zero(self):
        data=self.space_input();data['components'][1]['density']={'unresolved':'Unknown supplier density'}
        result=self.propose(self.c.record('composite_design_space',data))['result']
        candidate=next(row for row in result['candidates'] if row['mass_fractions']['filler']>.1)
        self.assertIsNone(candidate['reference_volume_fractions']);self.assertIsNotNone(candidate['definition_id'])
        self.assertIn('unknown',candidate['diagnostics'][0])
        known_zero=next(row for row in result['candidates'] if row['mass_fractions']['filler']==0)
        self.assertEqual(known_zero['reference_volume_fractions']['filler'],0)

    def test_volume_basis_with_unknown_density_cannot_create_mass_formulation(self):
        data=self.space_input(basis='volume_as_supplied');data['components'][1]['density']={'unresolved':'No material density'}
        data['components'][0].update(min=.8,max=.8);data['components'][1].update(min=.2,max=.2)
        result=self.propose(self.c.record('composite_design_space',data))['result']
        self.assertEqual(result['status'],'unresolved');self.assertFalse(result['selected'])
        self.assertTrue(all(row['mass_fractions'] is None and row['definition_id'] is None for row in result['candidates']))
        self.assertFalse(self.s.ledger.list('formulation_revision'))

    def test_mismatched_density_reference_conditions_do_not_mix_room_and_melt_values(self):
        data=self.space_input();data['components'][1]['density']=self.density(2300,temperature=550)
        candidate=next(row for row in self.propose(self.c.record('composite_design_space',data))['result']['candidates'] if row['mass_fractions']['filler']>.1)
        self.assertIsNone(candidate['reference_volume_fractions'])
        self.assertIn('reference conditions differ',candidate['diagnostics'][0])
        data['basis']='volume_as_supplied'
        result=self.propose(self.c.record('composite_design_space',data))['result']
        self.assertTrue(all(row['definition_id'] is None for row in result['candidates'] if row['reference_volume_fractions']['filler']>0))

    def test_bulk_density_nested_unknown_and_wrong_density_units_are_rejected(self):
        for change in ({'basis':'bulk_packing'},{'conditions':{'temperature':{'value':None,'unit':'K'}}},{'unit':'MPa'}):
            data=self.space_input();data['components'][1]['density'].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):self.c.record('composite_design_space',data)

    def test_unknown_constituents_survive_standard_formulation_and_typed_definition(self):
        data=self.space_input();data['components'][0].update(components=[{'id':'known_polymer','fraction':.8}],unknown_fraction=.2)
        candidate=self.propose(self.c.record('composite_design_space',data))['result']['candidates'][0]
        self.assertTrue(candidate['unknown_constituents'])
        form=self.s.ledger.get(candidate['formulation_id'])['payload']['formulation']
        self.assertEqual(form['ingredients'][0]['unknown_fraction'],.2)

    def test_declared_process_bounds_convert_temperature_and_filter_without_simulation(self):
        data=self.space_input(process_parameters={'nominal_temperature':self.parameter((400,450,500))},
            process_bounds=[{'key':'nominal_temperature','min':150,'max':200,'unit':'C'}])
        result=self.propose(self.c.record('composite_design_space',data))['result']
        self.assertEqual(result['closed_candidate_count'],3)
        self.assertTrue(all(row['process_quantities']['nominal_temperature']['value']==450 for row in result['candidates']))
        self.assertEqual(result['diagnostic_counts']['Declared process-input bound failed'],6)

    def test_one_sided_temperature_bound_does_not_convert_a_default_from_wrong_unit(self):
        data=self.space_input(process_parameters={'nominal_temperature':self.parameter((400,450,500))},
            process_bounds=[{'key':'nominal_temperature','max':200,'unit':'C'}])
        result=self.propose(self.c.record('composite_design_space',data))['result']
        self.assertEqual(result['closed_candidate_count'],6)
        self.assertEqual({row['process_quantities']['nominal_temperature']['value'] for row in result['candidates']},{400,450})

    def test_cartesian_and_closed_candidate_budgets_fail_without_partial_candidates(self):
        with self.assertRaisesRegex(ValueError,'max_combinations'):self.space(max_combinations=10)
        space=self.space(max_candidates=1);before=len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError,'max_candidates'):self.propose(space)
        self.assertEqual(len(self.s.ledger.list()),before)

    def test_generated_scalar_budget_respects_existing_material_definition_contract(self):
        data=self.space_input();q=data['components'][1]['morphology']['descriptors']['initial_aspect_ratio']
        for i in range(3):
            row=deepcopy(data['components'][1]);row['id']='fixed_filler_'+str(i);row.update(min=0,max=0)
            row['morphology']['descriptors']={str(j):deepcopy(q) for j in range(16)};data['components'].append(row)
        data['components'][1]['morphology']['descriptors']={str(j):deepcopy(q) for j in range(16)}
        with self.assertRaisesRegex(ValueError,'64-quantity'):self.c.record('composite_design_space',data)

    def test_after_experiment_morphology_role_family_and_unknown_fields_fail(self):
        cases=[]
        data=self.space_input();data['components'][1]['morphology']['descriptors']['initial_aspect_ratio']['availability']='after_experiment';cases.append(data)
        data=self.space_input();data['components'][0]['role']='unknown';cases.append(data)
        data=self.space_input(process='lsr_moulding');cases.append(data)
        data=self.space_input();data['components'][0]['grade_id']=self.filler['id'];cases.append(data)
        data=self.space_input(command='arbitrary');cases.append(data)
        for data in cases:
            with self.subTest(data=data),self.assertRaises(ValueError):self.c.record('composite_design_space',data)

    def test_explicit_matrix_material_profile_cannot_contradict_the_process_route(self):
        profile=self.s.processes.record('material_profile',{'grade_id':self.base['id'],'polymer_family':'fictional powder',
            'supplied_form':'powder','mechanism':'sinter','supported_routes':['sintering'],'source_ids':[self.source['id']]})
        data=self.space_input();data['components'][0]['material_profile_id']=profile['id']
        with self.assertRaisesRegex(ValueError,'does not support'):self.c.record('composite_design_space',data)
        data['components'][1]['material_profile_id']=profile['id'];data['components'][0].pop('material_profile_id')
        with self.assertRaisesRegex(ValueError,'exact grade'):self.c.record('composite_design_space',data)

    def test_source_rights_checked_before_registration_and_generated_kind_is_not_registerable(self):
        source=self.s.record('source',{'title':'Restricted fixture','content':'Display only','origin':'local','permitted_uses':['display']})
        before=len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError,'permit requested use'):self.space(source_ids=[source['id']])
        self.assertEqual(len(self.s.ledger.list()),before)
        with self.assertRaises(ValueError):self.c.record('composite_design_proposal',self.space_input())

    def fit_existing_model(self):
        ids=seed_discovery(self.s);spec=self.s.ledger.get(ids['spec_id'])['payload']
        table=self.s.materials.operate('transform_materials',{'schema_id':ids['feature_schema_id'],'definition_ids':ids['training_definition_ids']})['record']
        data={key:spec[key] for key in ('targets','rows','holdout_group_ids','grouping_unit','fidelity')};data['feature_table_id']=table['id']
        dataset=self.s.discovery.operate('build_material_dataset',data)['record']
        model=self.s.discovery.operate('fit_material_model',{'dataset_id':dataset['id'],'hyperparameters':spec['hyperparameters']})['record']
        data=self.space_input(material_id=ids['material_id']);data['components'][0].update(min=.75,max=.95,grade_id=ids['grade_id'])
        data['components'][1].update(min=.05,max=.25)
        space=self.c.record('composite_design_space',data)
        screening={'model_id':model['id'],'policy':'target_probability','candidate_cost':75,'budget':200,'cost_unit':'fictional_CAD',
            'allow_exploration':False,'minimum_distance':.2,'binding':{'component_grade_ids':{'resin':ids['grade_id'],'filler':self.filler['id']},
                'process':'injection_moulding','source_ids':[self.source['id']],
                'rationale':'Explicit synthetic applicability declaration; this two-feature control does not establish grade, morphology, additive or process generalization.'}}
        return space,screening

    def test_inverse_screening_runs_existing_scoped_nonlinear_property_model(self):
        space,screening=self.fit_existing_model();result=self.propose(space,max_count=2,model_screening=screening)['result']
        self.assertEqual(result['status'],'model_screened');self.assertEqual(len(result['candidates']),6)
        self.assertEqual(len(result['selected']),2);self.assertEqual(result['selection_kind'],'existing_scoped_GP_acquisition')
        decision=self.s.ledger.get(result['discovery_decision_id'])['payload']
        self.assertEqual(decision['planned_cost'],150);self.assertEqual(result['selected'],decision['selected'])
        for row in result['selected']:
            self.assertIn('tensile_strength',row['predictions']);self.assertIn('elongation_at_break',row['predictions'])
        self.assertEqual(result['model_scope_validation'],'caller_declared_only_not_authenticated')
        self.assertIn('component.filler.initial_aspect_ratio',result['morphology_features_not_in_model'])
        self.assertTrue(self.s.ledger.verify_chain()['valid']);self.assertEqual(result['nature'],'synthetic')

    def test_model_grade_scope_and_ignored_varying_process_inputs_are_rejected_atomically(self):
        space,screening=self.fit_existing_model();screening['binding']['component_grade_ids']['filler']=self.base['id']
        before=len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError,'exact component/process'):self.propose(space,model_screening=screening)
        self.assertEqual(len(self.s.ledger.list()),before)
        space,screening=self.fit_existing_model();data=self.space_input(material_id=space['payload']['material_id'])
        data['components'][0]['grade_id']=space['payload']['components'][0]['grade_id']
        data['process_parameters']['unrepresented_pressure']={'values':[30,40],'unit':'MPa','quantity_kind':'generic','semantic_basis':'nominal_pressure','availability':'before_experiment'}
        new=self.c.record('composite_design_space',data)
        with self.assertRaisesRegex(ValueError,'varying process parameter'):self.propose(new,model_screening=screening)

    def test_candidate_fingerprints_reproduce_and_previous_outputs_remain_immutable(self):
        space=self.space();one=self.propose(space);two=self.propose(space)
        self.assertEqual([r['candidate_id'] for r in one['result']['candidates']],[r['candidate_id'] for r in two['result']['candidates']])
        self.assertNotEqual(one['record']['id'],two['record']['id'])
        self.assertEqual(self.s.ledger.get(one['record']['id']),one['record'])


if __name__=='__main__':unittest.main()
