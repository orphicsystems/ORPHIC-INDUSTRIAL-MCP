"""Candidate-bound development feedback uses existing manufacturing evidence.

All readings and all physical-origin declarations below are contract fixtures.
No equipment, instrument, supplier or physical material is accessed.
"""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from polyforge.development_trials import DevelopmentTrials
from polyforge.service import Service


class DevelopmentTrialTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'trials.sqlite3')
        self.trials=DevelopmentTrials(self.s);self.build()

    def tearDown(self):self.temp.cleanup()

    def build(self,nature='synthetic',process='injection_moulding',prebound=True):
        self.nature=nature
        self.source=self.s.record('source',{'title':'Fictional development-trial fixture','content':'Every value and origin declaration is a software contract control, not a physical measurement.',
            'origin':'local','nature':'synthetic' if nature=='synthetic' else 'reported','permitted_uses':['research']})
        self.material=self.s.record('material',{'name':'Fixture outdoor polymer','family':'thermoplastic','nature':nature},[self.source['id']])
        self.grade=self.s.record('grade',{'name':'Fixture grade','material_id':self.material['id'],'supplier':'Fictional supplier','specification_revision':'fixture/1','nature':nature})
        self.part=self.s.record('part',{'name':'Fixture enclosure part','family':'thermoplastic','grade_id':self.grade['id'],'process':process})
        self.assembly=self.s.record('assembly',{'name':'Fixture enclosure','application_profile':'outdoor_sensor','components':[{'part_id':self.part['id'],'quantity':1}]})
        self.machine=self.s.record('machine',{'name':'Fixture moulding cell','manufacturer':'Fictional','model':'Unbound','controller_revision':'fixture/1',
            'processes':[process],'nature':nature,'interfaces':[]})
        self.tool=self.s.record('tool',{'name':'Fixture tool','part_id':self.part['id'],'process':process,'cavity_count':1})
        self.recipe=self.s.record('recipe',{'name':'Fixture process prescription','machine_id':self.machine['id'],'tool_id':self.tool['id'],
            'parameters':{'pack_pressure':{'value':45,'unit':'MPa','tolerance':2},'melt_temperature':{'value':230,'unit':'C','tolerance':3}}})
        self.lot=self.s.record('lot',{'name':'Fixture lot','grade_id':self.grade['id'],'nature':nature})
        self.definition=self.s.record('material_definition',{'name':'Exact fixture candidate','material_id':self.material['id'],'grade_id':self.grade['id'],'source_ids':[self.source['id']]})
        self.application=self.s.record('application_profile',{'name':'Fixture weather-exposed enclosure','application_class':'stationary_outdoor','exposure':{'use':'outdoor'},'operating_conditions':{},
            'requirements':[{'property':'part_mass','unit':'g','method_revision':'fixture-balance/1','min':11,'max':13,'conditions':{}}],'source_ids':[self.source['id']]})
        data={'name':'Fixture instrumented development order','assembly_id':self.assembly['id'],'part_id':self.part['id'],'machine_id':self.machine['id'],
            'tool_id':self.tool['id'],'recipe_id':self.recipe['id'],'lot_id':self.lot['id'],'target_quantity':10,'nature':nature}
        if prebound:data['material_definition_id']=self.definition['id']
        self.order=self.s.record('work_order',data)
        self.conditioning={'revision':'fixture-conditioning/1','conditions':{'temperature':{'value':23,'unit':'C'},'duration':{'value':24,'unit':'h'}}}
        self.ageing={'revision':'fixture-unaged/1','conditions':{'regime':'unaged_control','exposure':{'value':0,'unit':'h'}}}

    def plan(self,**changes):
        data={'name':'Fixture grade/process/ageing trial','definition_id':self.definition['id'],'work_order_id':self.order['id'],
            'application_profile_id':self.application['id'],'conditioning':deepcopy(self.conditioning),'ageing':deepcopy(self.ageing),
            'criteria':[{'id':'mass','property':'part_mass','unit':'g','method_revision':'fixture-balance/1','min':11,'max':13,
                'conditions':{'test_temperature':{'value':23,'unit':'C'}}}],'source_ids':[self.source['id']]}
        data.update(changes)
        return self.s.record('development_trial_plan',data)

    def cycle(self,index=1,**changes):
        data={'work_order_id':self.order['id'],'cycle_number':index,'started_at':'2026-10-28T12:00:00+00:00','nature':self.nature,
            'capture_channel':'synthetic_generator' if self.nature=='synthetic' else 'manual','status':'completed',
            'actuals':{'pack_pressure':{'value':450,'unit':'bar'},'melt_temperature':{'value':503.15,'unit':'K'}}}
        data.update(changes)
        return self.s.record('cycle',data)

    def inspection(self,plan,cycle,**changes):
        data={'cycle_id':cycle['id'],'property':'part_mass','value':12,'unit':'g','uncertainty':.1,'method_revision':'fixture-balance/1',
            'qualifier':'=','nature':self.nature,'conditions':deepcopy(plan['payload']['criteria'][0]['conditions']),
            'scope':{'material_definition_id':self.definition['id'],'group_id':self.lot['id']}}
        data.update(changes)
        return self.s.record('inspection',data)

    def assessment(self,plan,cycles=(),inspections=(),observations=(),**changes):
        data={'plan_id':plan['id'],'cycle_ids':[r['id'] for r in cycles],'inspection_ids':[r['id'] for r in inspections],
            'observation_ids':[r['id'] for r in observations]}
        data.update(changes)
        return self.trials.operate('assess_development_trial',data)

    def observation(self,plan,conditions=None,lot=None,**changes):
        conditions=deepcopy(plan['payload']['criteria'][0]['conditions'] if conditions is None else conditions)
        compiled=self.s.operate('compile_campaign',{'name':'Fixture manual measurement','family':'thermoplastic','adapter':'manual_protocol',
            'formulation':{'basis':'mass_as_supplied','ingredients':[{'id':'fixture','amount':100}]},
            'requirements':[{'property':'part_mass','unit':'g','method_revision':'fixture-balance/1','min':11,'max':13}]})['record']
        self.assertEqual(compiled['payload']['status'],'ready')
        execution=self.s.record('execution',{'plan_id':compiled['id'],'status':'completed','nature':self.nature,'work_order_id':self.order['id']})
        lot=lot or self.lot
        specimen=self.s.record('specimen',{'name':'Fixture retained specimen','execution_id':execution['id'],'lot_id':lot['id'],
            'method_revision':'fixture-balance/1','conditions':conditions,'material_definition_id':self.definition['id']})
        data={'nature':self.nature,'channel':'synthetic_generator' if self.nature=='synthetic' else 'manual','specimen_id':specimen['id'],
            'property':'part_mass','method_revision':'fixture-balance/1','unit':'g','value':12,'uncertainty':.1,'conditions':conditions,
            'scope':{'material_definition_id':self.definition['id'],'group_id':lot['id'],'lot_id':lot['id']}}
        data.update(changes)
        return self.s.operate('normalize_observation',data)['record']

    def test_ready_protocol_preserves_grade_context_recipe_hashes_and_no_machine_authority(self):
        plan=self.plan();compiled=self.trials.operate('compile_development_trial',{'plan_id':plan['id']})
        p=compiled['result'];self.assertEqual(p['status'],'ready');self.assertFalse(p['execution_ready'])
        self.assertEqual(p['grade_id'],self.grade['id']);self.assertEqual(p['prescribed_parameters'],self.recipe['payload']['parameters'])
        self.assertEqual(p['plan_hash'],plan['hash']);self.assertFalse(p['physical_execution_authorized']);self.assertFalse(p['machine_write_enabled'])
        self.assertEqual(plan['payload']['formulation_status'],'unreported');self.assertIn('Formulation is unreported',p['warnings'][0])

    def test_selected_cycle_units_and_response_produce_reusable_research_bindings(self):
        plan=self.plan();cycle=self.cycle();inspection=self.inspection(plan,cycle)
        result=self.assessment(plan,[cycle],[inspection]);p=result['result']
        self.assertEqual(p['status'],'ready_for_research_update');self.assertEqual(p['nature'],'synthetic')
        self.assertTrue(all(row['within_tolerance'] for row in p['process']['cycles'][0]['deviations']))
        self.assertAlmostEqual(p['process']['cycles'][0]['deviations'][0]['delta'],0)
        self.assertEqual(p['learning_handoff']['discovery_row_candidates'],[{'definition_id':self.definition['id'],'group_id':self.lot['id'],
            'observations':{'part_mass':inspection['id']}}])
        self.assertEqual(p['learning_handoff']['process_inspection_ids'],[inspection['id']])
        self.assertFalse(p['learning_handoff']['automatic_retraining']);self.assertFalse(p['production_authorized'])
        package=self.s.ledger.package(result['record']['id'])
        self.assertTrue({plan['id'],cycle['id'],inspection['id'],self.definition['id'],self.application['id']}<={r['id'] for r in package['records']})
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_unknown_conditioning_and_unbound_grade_block_without_fabrication(self):
        plan=self.plan(conditioning=None);result=self.trials.operate('compile_development_trial',{'plan_id':plan['id']})
        self.assertEqual(result['result']['status'],'blocked');self.assertIsNone(plan['payload']['criteria'][0]['conditions']['conditioning'])
        definition=self.s.record('material_definition',{'name':'Unbound exact grade','material_id':self.material['id'],'source_ids':[self.source['id']]})
        legacy=dict(self.order['payload']);legacy.pop('material_definition_id');legacy['name']='Unbound definition order'
        order=self.s.record('work_order',legacy)
        unbound=self.plan(definition_id=definition['id'],work_order_id=order['id'])
        self.assertEqual(self.trials.operate('compile_development_trial',{'plan_id':unbound['id']})['result']['status'],'blocked')

    def test_candidate_material_or_grade_mismatch_is_rejected_before_retention(self):
        other=self.s.record('grade',{'name':'Another grade','supplier':'Fictional','specification_revision':'fixture/2','material_id':self.material['id']})
        definition=self.s.record('material_definition',{'name':'Other candidate','material_id':self.material['id'],'grade_id':other['id']})
        before=len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError,'grade differs'):self.plan(definition_id=definition['id'])
        self.assertEqual(len(self.s.ledger.list()),before)

    def test_missing_actuals_and_missing_responses_stay_unknown(self):
        plan=self.plan();cycle=self.cycle(actuals={});p=self.assessment(plan,[cycle])['result']
        self.assertEqual(p['status'],'inconclusive');self.assertEqual(len(p['process']['cycles'][0]['missing_parameters']),2)
        self.assertEqual(p['criteria'][0]['missing_response_count'],1);self.assertEqual(p['criteria'][0]['responses'],[])
        self.assertFalse(p['learning_handoff']['eligible_labels'])

    def test_rejected_and_interrupted_cycle_responses_are_retained_without_success_or_model_labels(self):
        plan=self.plan();cycles=[self.cycle(1,status='rejected'),self.cycle(2,status='interrupted')]
        inspections=[self.inspection(plan,c,value=8) for c in cycles]
        p=self.assessment(plan,cycles,inspections)['result']
        self.assertEqual(p['status'],'requires_review');self.assertEqual(p['process']['counts'],{'completed':0,'rejected':1,'interrupted':1})
        self.assertEqual(len(p['criteria'][0]['responses']),2);self.assertEqual(p['response_status'],'outside_declared_bounds')
        self.assertEqual(p['learning_handoff']['eligible_labels'],[]);self.assertEqual(len(p['learning_handoff']['excluded_labels']),2)

    def test_non_detect_retains_reported_bound_without_imputing_a_point(self):
        plan=self.plan();cycle=self.cycle();inspection=self.inspection(plan,cycle,value=.05,qualifier='<')
        p=self.assessment(plan,[cycle],[inspection])['result'];row=p['criteria'][0]['responses'][0]
        self.assertEqual(row['status'],'censored');self.assertIsNone(row['value']);self.assertIsNone(row['uncertainty'])
        self.assertEqual(row['reported_bound'],{'value':.05,'unit':'g','qualifier':'<'})
        self.assertEqual(p['criteria'][0]['censored_response_count'],1);self.assertEqual(p['status'],'inconclusive')
        self.assertEqual(p['learning_handoff']['eligible_labels'],[])

    def test_response_conditions_and_method_mismatch_are_explicitly_ignored(self):
        plan=self.plan();cycle=self.cycle();inspection=self.inspection(plan,cycle,conditions={'unknown':'other exposure'})
        p=self.assessment(plan,[cycle],[inspection])['result']
        self.assertEqual(p['criteria'][0]['responses'],[]);self.assertIn('conditioning/ageing',p['ignored_evidence'][0]['reason'])
        self.assertEqual(p['status'],'inconclusive')

    def test_outside_or_unknown_actual_process_cannot_silently_label_nominal_definition(self):
        plan=self.plan();cycle=self.cycle(actuals={'pack_pressure':{'value':55,'unit':'MPa'},'melt_temperature':{'value':230,'unit':'C'}})
        inspection=self.inspection(plan,cycle);p=self.assessment(plan,[cycle],[inspection])['result']
        self.assertEqual(p['status'],'requires_review');self.assertEqual(p['response_status'],'within_declared_bounds')
        self.assertEqual(p['process']['status'],'outside_declared_window');self.assertEqual(p['learning_handoff']['eligible_labels'],[])
        self.assertIn('process actuals',p['learning_handoff']['excluded_labels'][0]['reason'])

    def test_temperature_values_and_uncertainties_keep_absolute_and_interval_meanings(self):
        plan=self.plan(criteria=[{'property':'transition_temperature','unit':'K','quantity_kind':'absolute_temperature',
            'method_revision':'fixture-thermal/1','min':295,'max':297}])
        cycle=self.cycle();inspection=self.inspection(plan,cycle,property='transition_temperature',value=23,unit='C',uncertainty=2,
            method_revision='fixture-thermal/1',quantity_kind='absolute_temperature')
        row=self.assessment(plan,[cycle],[inspection])['result']['criteria'][0]['responses'][0]
        self.assertAlmostEqual(row['value'],296.15);self.assertEqual(row['uncertainty'],2)
        self.assertEqual(row['status'],'inconclusive')

    def test_nested_unknown_ageing_quantity_does_not_become_zero_exposure(self):
        ageing={'revision':'unknown-exposure/1','conditions':{'exposure':{'value':None,'unit':'h'}}}
        plan=self.plan(ageing=ageing)
        compiled=self.s.operate('compile_development_trial',{'plan_id':plan['id']})
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertIsNone(plan['payload']['ageing']['conditions']['exposure']['value'])

    def test_declared_candidate_formulation_requires_an_explicit_trial_lot_binding(self):
        formulation=self.s.record('formulation_revision',{'name':'Fixture compounded material','source_ids':[self.source['id']],
            'formulation':{'basis':'mass_as_supplied','ingredients':[{'id':'matrix','amount':80},{'id':'filler','amount':20}]}})
        definition=self.s.record('material_definition',{'name':'Fixture exact compounded candidate','material_id':self.material['id'],'grade_id':self.grade['id'],
            'formulation_id':formulation['id'],'source_ids':[self.source['id']]})
        order_data=deepcopy(self.order['payload']);order_data.update(name='Compound trial order',material_definition_id=definition['id'])
        order=self.s.record('work_order',order_data)
        missing=self.plan(definition_id=definition['id'],work_order_id=order['id'])
        self.assertEqual(self.s.operate('compile_development_trial',{'plan_id':missing['id']})['result']['status'],'blocked')
        lot_data=deepcopy(self.lot['payload']);lot_data.update(name='Exact compounded lot',formulation_id=formulation['id'])
        lot=self.s.record('lot',lot_data);order_data.update(name='Bound compound order',lot_id=lot['id']);order=self.s.record('work_order',order_data)
        bound=self.plan(definition_id=definition['id'],work_order_id=order['id'])
        self.assertEqual(self.s.operate('compile_development_trial',{'plan_id':bound['id']})['result']['status'],'ready')

    def test_other_work_order_or_unselected_cycle_cannot_be_mixed_into_the_trial(self):
        plan=self.plan();cycle=self.cycle();inspection=self.inspection(plan,cycle)
        p=self.assessment(plan,[],[inspection])['result'];self.assertIn('not explicitly selected',p['ignored_evidence'][0]['reason'])
        other_data=deepcopy(self.order['payload']);other_data['name']='Another work-order revision';other=self.s.record('work_order',other_data)
        foreign=self.cycle(1,work_order_id=other['id']);p=self.assessment(plan,[foreign])['result']
        self.assertEqual(len(p['process']['ignored_cycles']),1);self.assertEqual(p['process']['counts']['completed'],0)

    def test_multiple_exact_replicates_are_not_averaged_or_duplicated_as_gp_rows(self):
        plan=self.plan();cycles=[self.cycle(1),self.cycle(2)];inspections=[self.inspection(plan,c) for c in cycles]
        p=self.assessment(plan,cycles,inspections)['result']
        self.assertEqual(len(p['learning_handoff']['eligible_labels']),2)
        self.assertEqual(p['learning_handoff']['discovery_row_candidates'],[])
        self.assertEqual(p['learning_handoff']['ambiguous_replicates'][0]['evidence_ids'],[r['id'] for r in inspections])

    def test_retained_specimen_observation_uses_completed_execution_definition_and_lot(self):
        plan=self.plan();cycle=self.cycle();observation=self.observation(plan)
        p=self.assessment(plan,[cycle],observations=[observation])['result']
        self.assertEqual(p['status'],'ready_for_research_update');self.assertEqual(p['learning_handoff']['eligible_labels'][0]['evidence_id'],observation['id'])
        other_lot=self.s.record('lot',{'name':'Other specimen lot','grade_id':self.grade['id'],'nature':self.nature})
        wrong=self.observation(plan,lot=other_lot)
        mismatch=self.assessment(plan,[cycle],observations=[wrong])['result']
        self.assertIn('specimen lot differs',mismatch['ignored_evidence'][0]['reason']);self.assertFalse(mismatch['learning_handoff']['eligible_labels'])

    def test_physical_contract_fixture_reuses_existing_lineage_checks_without_qualification(self):
        self.build(nature='physical');plan=self.plan();cycle=self.cycle();inspection=self.inspection(plan,cycle)
        p=self.assessment(plan,[cycle],[inspection])['result']
        self.assertEqual(p['evidence_nature'],'physical');self.assertEqual(p['nature'],'reported')
        self.assertEqual(p['learning_handoff']['eligible_labels'][0]['fidelity'],'physical')
        self.assertFalse(p['physical_authenticity_established']);self.assertFalse(p['learning_handoff']['physical_qualification_established'])
        self.assertEqual(p['qualification'],'NOT_QUALIFIED')

    def test_legacy_physical_order_remains_reviewable_but_cannot_retroactively_bind_discovery_labels(self):
        self.build(nature='physical',prebound=False);plan=self.plan();cycle=self.cycle();inspection=self.inspection(plan,cycle)
        p=self.assessment(plan,[cycle],[inspection])['result']
        self.assertEqual(p['protocol_status'],'ready');self.assertTrue(any('Legacy work order' in s for s in p['warnings']))
        self.assertEqual(p['learning_handoff']['eligible_labels'],[])
        self.assertIn('before its observations',p['learning_handoff']['excluded_labels'][0]['reason'])

    def test_feedback_is_immutable_review_and_refuses_reused_evidence(self):
        plan=self.plan();cycle=self.cycle();inspection=self.inspection(plan,cycle);assessment=self.assessment(plan,[cycle],[inspection])
        data={'assessment_id':assessment['record']['id'],'actor':'Fixture researcher','reason':'Review fictional process-compatible trial evidence','decision':'repeat'}
        iteration=self.trials.operate('advance_development_trial',data)
        self.assertEqual(iteration['result']['next_plan_id'],plan['id']);self.assertFalse(iteration['result']['automatic_retraining'])
        self.assertFalse(iteration['result']['physical_confirmation_scheduled'])
        with self.assertRaisesRegex(ValueError,'already been reviewed'):
            self.trials.operate('advance_development_trial',dict(data,previous_iteration_id=iteration['record']['id']))
        duplicate=self.assessment(plan,[cycle],[inspection])
        with self.assertRaisesRegex(ValueError,'reuse earlier reviewed'):
            self.trials.operate('advance_development_trial',dict(data,assessment_id=duplicate['record']['id'],previous_iteration_id=iteration['record']['id']))
        self.assertEqual(len(self.s.ledger.list('development_trial_iteration')),1)

    def test_plan_revisions_and_compilation_cannot_silently_transfer_to_new_context(self):
        first=self.plan();compiled=self.trials.operate('compile_development_trial',{'plan_id':first['id']})
        revised=self.plan(supersedes=first['id'],actor='Fixture reviewer',reason='Retain an explicit trial revision',name='Revised fixture protocol')
        self.assertEqual(self.s.ledger.get(first['id'])['hash'],first['hash'])
        with self.assertRaisesRegex(ValueError,'different plan revision'):
            self.assessment(revised,compilation_id=compiled['record']['id'])

    def test_purpose_limits_unknown_fields_and_runtime_budgets_are_enforced(self):
        plan=self.plan();before=len(self.s.ledger.list())
        with self.assertRaises(ValueError):self.trials.operate('compile_development_trial',{'plan_id':plan['id'],'purpose':'commercial'})
        with self.assertRaisesRegex(ValueError,'Unsupported'):self.plan(command='change setpoint')
        with self.assertRaises(ValueError):self.assessment(plan,cycle_ids=['not-a-record']*257)
        with self.assertRaises(ValueError):self.trials.operate('assess_development_trial',{'plan_id':plan['id'],'run_machine':True})
        self.assertEqual(len(self.s.ledger.list()),before)


if __name__=='__main__':unittest.main()
