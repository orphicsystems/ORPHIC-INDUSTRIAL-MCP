"""Exact physical-scope evidence is distinct from capacity and substitution."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from polyforge.material_handoff import MaterialHandoff
from polyforge.service import Service


class MaterialHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'handoff.sqlite3')
        self.h=MaterialHandoff(self.s)
        self.source=self.s.record('source',{'title':'Fixture evidence declarations','content':'All physical labels in these isolated tests are deliberate software assertions, not authenticated lab evidence.',
            'origin':'local','nature':'reported','permitted_uses':['research']})
        self.requirement={'property':'part_mass','unit':'g','min':11,'max':13,'method_revision':'fixture-balance/1','conditions':{'temperature_c':23}}
        self.application=self.s.record('application_profile',{'name':'Fixture explicit application','application_class':'other',
            'exposure':{'protocol':'fixture-condition/1'},'operating_conditions':{'temperature_C':23},'requirements':[deepcopy(self.requirement)],'source_ids':[self.source['id']]})

    def tearDown(self):self.temp.cleanup()

    def candidate(self,name='A',nature='physical',application=None,recipe_pressure=45,qualified=True,plan_overrides=None,interfaces=True):
        application=application or self.application
        material=self.s.record('material',{'name':'Fixture resin '+name,'family':'thermoplastic','nature':nature},[self.source['id']])
        grade=self.s.record('grade',{'name':'Fixture grade '+name,'material_id':material['id'],'supplier':'Fixture supplier','specification_revision':'fixture-spec/'+name,'nature':nature})
        definition=self.s.record('material_definition',{'name':'Fixture definition '+name,'material_id':material['id'],'grade_id':grade['id'],'source_ids':[self.source['id']]})
        part=self.s.record('part',{'name':'Fixture part '+name,'family':'thermoplastic','grade_id':grade['id'],'process':'injection_moulding'})
        assembly=self.s.record('assembly',{'name':'Fixture assembly '+name,'application_profile':'explicit-fixture',
            'components':[{'part_id':part['id'],'quantity':1}]})
        interface=self.s.record('interface_revision',{'name':'Fixture interface '+name,'assembly_id':assembly['id'],'part_ids':[part['id']],
            'interface_type':'mechanical','requirements':[deepcopy(self.requirement)]}) if interfaces else None
        machine=self.s.record('machine',{'name':'Fixture cell '+name,'manufacturer':'Fixture','model':'Fixture','controller_revision':'1',
            'processes':['injection_moulding'],'nature':nature,'interfaces':[]})
        tool=self.s.record('tool',{'name':'Fixture tool '+name,'part_id':part['id'],'cavity_count':1,'process':'injection_moulding'})
        recipe=self.s.record('recipe',{'name':'Fixture recipe '+name,'machine_id':machine['id'],'tool_id':tool['id'],
            'parameters':{'pack_pressure':{'value':recipe_pressure,'unit':'MPa'}}})
        scope={'assembly_id':assembly['id'],'part_id':part['id'],'grade_id':grade['id'],'machine_id':machine['id'],'tool_id':tool['id'],'recipe_id':recipe['id']}
        input={'name':'Fixture hand-off '+name,'definition_id':definition['id'],'scope':scope,
            'application_profile_id':application['id'],'interface_ids':[interface['id']] if interface else [],'source_ids':[self.source['id']]}
        records={'definition':definition,'material':material,'grade':grade,'part':part,'assembly':assembly,'machine':machine,'tool':tool,'recipe':recipe,'interface':interface}
        if qualified:
            plan_data={'name':'Fixture scoped qualification '+name,'scope':scope,'definition_id':definition['id'],
                'application_profile_id':application['id'],'interface_ids':input['interface_ids'],
                'criteria':[deepcopy(self.requirement)],'required_lot_count':2,'measurement_evidence_ids':[self.source['id']]}
            plan_data.update(plan_overrides or {});plan=self.s.record('qualification_plan',plan_data)
            inspections=[]
            for index,pressure in enumerate((40,50)):
                lot=self.s.record('lot',{'name':name+str(index),'grade_id':grade['id'],'nature':nature})
                order=self.s.record('work_order',{'name':name+str(index),'assembly_id':assembly['id'],'part_id':part['id'],'machine_id':machine['id'],
                    'tool_id':tool['id'],'recipe_id':recipe['id'],'lot_id':lot['id'],'target_quantity':1,'nature':nature})
                cycle=self.s.record('cycle',{'work_order_id':order['id'],'cycle_number':1,'started_at':'2026-10-28T12:00:00+00:00',
                    'actuals':{'pack_pressure':{'value':pressure,'unit':'MPa'}},'status':'completed','nature':nature,
                    'capture_channel':'manual' if nature=='physical' else 'synthetic_generator'})
                inspection=self.s.record('inspection',{'cycle_id':cycle['id'],'property':'part_mass','value':12,'unit':'g','uncertainty':.1,
                    'method_revision':'fixture-balance/1','qualifier':'=','nature':nature,'conditions':{'temperature_c':23}})
                inspections.append(inspection)
            evaluation=self.s.operate('evaluate_qualification',{'qualification_plan_id':plan['id'],'inspection_ids':[r['id'] for r in inspections]})['record']
            window=self.s.record('process_window',{'name':'Fixture physical window '+name,'scope':scope,'qualification_plan_id':plan['id'],
                'parameters':{'pack_pressure':{'min':40,'max':50,'unit':'MPa'}}})
            assessment=self.s.operate('evaluate_process_window',{'window_id':window['id'],'evaluation_ids':[evaluation['id']]})['record']
            input.update(qualification_plan_id=plan['id'],evaluation_id=evaluation['id'],window_id=window['id'],window_assessment_id=assessment['id'])
            release=None
            if evaluation['payload']['status']=='pass' and assessment['payload']['status']=='pass':
                release=self.s.record('release_decision',{'scope':scope,'evaluation_id':evaluation['id'],'decision':'accepted',
                    'actor':'Fixture engineer','responsibility':'Fixture accountable scope owner','reason':'Fixture declared disposition',
                    'process_window_id':window['id'],'window_assessment_id':assessment['id']})
                input['release_id']=release['id']
            records.update(plan=plan,evaluation=evaluation,window=window,assessment=assessment,release=release,inspections=inspections)
        records['input']=input
        return records

    def handoff(self,candidate,**overrides):return self.h.operate('build_material_handoff',dict(candidate['input'],**overrides))

    def reasons(self,response):return {row['code'] for row in response['result']['blocked_reasons']}

    def change(self,preferred,alternative,**overrides):
        affected=[r['id'] for item in (preferred,alternative) for key,r in item.items() if key in {'part','assembly','tool','machine','recipe','interface'} and r]
        data={'name':'Fixture explicit alternative assessment','from_revision_id':preferred['grade']['id'],'to_revision_id':alternative['grade']['id'],
            'affected_ids':affected,'rationale':'Review independent evidence and every revised context; this assessment does not authorize substitution.'}
        data.update(overrides);return self.s.record('change_assessment',data)

    def test_physical_released_scope_becomes_reviewable_without_new_authorization(self):
        candidate=self.candidate();result=self.handoff(candidate)
        p=result['result'];self.assertEqual(p['status'],'ready_for_operational_review');self.assertTrue(p['physical_qualification_recorded'])
        self.assertTrue(p['process_window_boundary_coverage_recorded']);self.assertTrue(p['responsible_release_recorded'])
        self.assertEqual(p['process_window']['pack_pressure'],{'min':40,'max':50,'unit':'MPa'})
        self.assertEqual(set(p['measurement_evidence_ids']),{r['id'] for r in candidate['inspections']})
        for key in ('substitution_authorized','production_authorized','machine_write_enabled','procurement_authorized','physical_authenticity_established'):
            self.assertIs(p[key],False)
        self.assertEqual(p['formulation_disclosure'],'not_supplied')
        package=self.s.ledger.package(result['record']['id']);kinds={r['kind'] for r in package['records']}
        self.assertTrue({'application_profile','interface_revision','qualification_evaluation','release_decision','inspection','cycle','work_order','lot','grade','material_definition'}<=kinds)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_proposed_chemistry_and_synthetic_production_cannot_supply_a_qualified_handoff(self):
        proposed=self.candidate(qualified=False);result=self.handoff(proposed)
        self.assertEqual(result['result']['status'],'blocked');self.assertIn('physical_qualification',self.reasons(result))
        synthetic=self.candidate('Synthetic',nature='synthetic');result=self.handoff(synthetic)
        self.assertEqual(result['result']['status'],'development_only');self.assertFalse(result['result']['ready_for_operational_review'])
        self.assertIn('no_synthetic_ancestry',self.reasons(result))

    def test_missing_legacy_application_interface_definition_bindings_are_not_inferred(self):
        candidate=self.candidate();plan_data=deepcopy(candidate['plan']['payload'])
        for key in ('definition_id','application_profile_id','interface_ids'):plan_data.pop(key)
        plan=self.s.record('qualification_plan',plan_data)
        result=self.handoff(candidate,qualification_plan_id=plan['id'])
        self.assertTrue({'plan_definition_binding','plan_application_binding','plan_interface_binding'}<=self.reasons(result))

    def test_different_material_definition_is_blocked_even_when_family_and_properties_match(self):
        first=self.candidate();other=self.candidate('Other',qualified=False)
        result=self.handoff(first,definition_id=other['definition']['id'])
        self.assertIn('exact_definition_grade',self.reasons(result));self.assertIn('plan_definition_binding',self.reasons(result))
        self.assertFalse(result['result']['physical_qualification_recorded'])

    def test_application_conditions_and_interface_identity_cannot_be_borrowed(self):
        candidate=self.candidate();app=self.s.record('application_profile',{'name':'Different exposure','application_class':'other','exposure':{'protocol':'different/1'},
            'operating_conditions':{'temperature_C':50},'requirements':[dict(self.requirement,conditions={'temperature_c':50})],'source_ids':[self.source['id']]})
        result=self.handoff(candidate,application_profile_id=app['id'])
        self.assertTrue({'plan_application_binding','application_interface_requirements'}<=self.reasons(result))
        other=self.candidate('Other',qualified=False)
        result=self.handoff(candidate,interface_ids=[other['interface']['id']])
        self.assertIn('interface_assembly_scope',self.reasons(result));self.assertIn('plan_interface_binding',self.reasons(result))

    def test_a_weaker_qualification_criterion_does_not_cover_target_limits(self):
        candidate=self.candidate(plan_overrides={'criteria':[dict(self.requirement,min=10,max=14)]})
        result=self.handoff(candidate)
        self.assertIn('application_interface_requirements',self.reasons(result));self.assertFalse(result['result']['ready_for_operational_review'])

    def test_plan_requirement_unit_conversion_preserves_strictness(self):
        candidate=self.candidate(plan_overrides={'criteria':[dict(self.requirement,unit='kg',min=.011,max=.013)]})
        result=self.handoff(candidate)
        self.assertEqual(result['result']['status'],'ready_for_operational_review')

    def test_forged_pass_flag_without_the_retained_physical_parents_is_rejected(self):
        candidate=self.candidate();forged=self.s.ledger.append('qualification_evaluation',candidate['evaluation']['payload'],[candidate['plan']['id']])
        result=self.handoff(candidate,evaluation_id=forged['id'])
        self.assertIn('evaluation_reproducible',self.reasons(result));self.assertIn('physical_qualification',self.reasons(result))

    def test_missing_measurement_genealogy_stays_unresolved_in_the_history(self):
        candidate=self.candidate();broken=self.s.ledger.append('inspection',{'property':'part_mass','value':12,'unit':'g','nature':'physical'},[self.source['id']])
        evaluation=self.s.operate('evaluate_qualification',{'qualification_plan_id':candidate['plan']['id'],'inspection_ids':[broken['id']]})['record']
        result=self.handoff(candidate,evaluation_id=evaluation['id'])
        self.assertFalse(result['result']['ready_for_operational_review'])
        self.assertEqual(result['result']['process_histories'][0]['status'],'unresolved')
        self.assertIsNone(result['result']['process_histories'][0]['actuals'])

    def test_forged_window_pass_without_qualification_parents_is_rejected(self):
        candidate=self.candidate();forged=self.s.ledger.append('process_window_assessment',candidate['assessment']['payload'],[candidate['window']['id']])
        result=self.handoff(candidate,window_assessment_id=forged['id'])
        self.assertIn('process_window_evidence',self.reasons(result))

    def test_released_nominal_point_does_not_supply_a_process_window(self):
        candidate=self.candidate();result=self.handoff(candidate,window_id=None,window_assessment_id=None)
        self.assertIn('process_window_evidence',self.reasons(result));self.assertIn('responsible_scoped_release',self.reasons(result))

    def test_another_candidate_window_and_scope_do_not_transfer(self):
        first=self.candidate();other=self.candidate('Other')
        result=self.handoff(first,window_id=other['window']['id'],window_assessment_id=other['assessment']['id'])
        self.assertIn('process_window_evidence',self.reasons(result));self.assertIn('responsible_scoped_release',self.reasons(result))
        self.assertFalse(result['result']['process_window_boundary_coverage_recorded'])

    def test_technical_alternative_uses_independent_scopes_and_explicit_changed_context(self):
        preferred=self.candidate();alternative=self.candidate('B');a=self.handoff(preferred);b=self.handoff(alternative)
        change=self.change(preferred,alternative)
        result=self.h.operate('assess_material_substitution',{'preferred_handoff_id':a['record']['id'],'alternative_handoff_id':b['record']['id'],'change_assessment_id':change['id']})
        self.assertEqual(result['result']['status'],'ready_for_operational_review')
        self.assertEqual(result['result']['supply']['status'],'not_supplied');self.assertFalse(result['result']['substitution_authorized'])
        self.assertFalse(result['result']['supply']['availability_established'])
        without=self.change(preferred,alternative,affected_ids=[])
        result=self.h.operate('assess_material_substitution',{'preferred_handoff_id':a['record']['id'],'alternative_handoff_id':b['record']['id'],'change_assessment_id':without['id']})
        self.assertIn('change_context_recorded',self.reasons(result))

    def test_supply_capacity_for_a_different_grade_does_not_establish_an_alternative(self):
        preferred=self.candidate();alternative=self.candidate('B');a=self.handoff(preferred);b=self.handoff(alternative);change=self.change(preferred,alternative)
        supplied=self.s.ledger.append('supply_evaluation',{'grade_id':preferred['grade']['id'],'material_id':preferred['material']['id'],
            'status':'sufficient_declared_capacity','snapshot_as_of':'2026-10-28','required_rate':{'value':100,'unit':'kg/day'}},[self.source['id']])
        result=self.h.operate('assess_material_substitution',{'preferred_handoff_id':a['record']['id'],'alternative_handoff_id':b['record']['id'],
            'change_assessment_id':change['id'],'supply_evaluation_id':supplied['id']})
        self.assertIn('supply_exact_alternative',self.reasons(result));self.assertEqual(result['result']['status'],'blocked')

    def test_a_copied_handoff_ready_flag_is_recomputed_before_substitution_review(self):
        preferred=self.candidate();alternative=self.candidate('B',qualified=False);a=self.handoff(preferred);blocked=self.handoff(alternative)
        forged=self.s.ledger.append('material_handoff',dict(blocked['result'],ready_for_operational_review=True),blocked['record']['parents'])
        change=self.change(preferred,alternative)
        result=self.h.operate('assess_material_substitution',{'preferred_handoff_id':a['record']['id'],'alternative_handoff_id':forged['id'],'change_assessment_id':change['id']})
        self.assertIn('alternative_handoff_reproducible',self.reasons(result));self.assertEqual(result['result']['status'],'blocked')

    def test_static_capacity_does_not_become_inventory_or_a_delivery_commitment(self):
        preferred=self.candidate();alternative=self.candidate('B');a=self.handoff(preferred);b=self.handoff(alternative);change=self.change(preferred,alternative)
        supplied=self.s.ledger.append('supply_evaluation',{'grade_id':alternative['grade']['id'],'material_id':alternative['material']['id'],
            'status':'shortfall','snapshot_as_of':'2026-10-28','shortfall_rate':90,'required_rate':{'value':100,'unit':'kg/day'}},[self.source['id']])
        result=self.h.operate('assess_material_substitution',{'preferred_handoff_id':a['record']['id'],'alternative_handoff_id':b['record']['id'],
            'change_assessment_id':change['id'],'supply_evaluation_id':supplied['id']})
        self.assertEqual(result['result']['status'],'ready_for_operational_review')
        self.assertEqual(result['result']['supply']['status'],'shortfall');self.assertEqual(result['result']['supply']['shortfall_rate'],90)
        self.assertFalse(result['result']['supply']['availability_established']);self.assertFalse(result['result']['supply']['delivery_commitment_established'])

    def test_source_use_restrictions_are_enforced_before_a_handoff_is_retained(self):
        candidate=self.candidate();restricted=self.s.record('source',{'title':'Restricted fixture','content':'Not granted for research','origin':'local','permitted_uses':['private_review']})
        before=len(self.s.ledger.list('material_handoff'))
        with self.assertRaisesRegex(ValueError,'does not permit'):
            self.handoff(candidate,source_ids=[restricted['id']])
        self.assertEqual(len(self.s.ledger.list('material_handoff')),before)

    def test_unknown_commands_and_scope_fields_are_rejected(self):
        candidate=self.candidate(qualified=False)
        with self.assertRaisesRegex(ValueError,'Unsupported'):self.handoff(candidate,apply_to_machine=True)
        with self.assertRaisesRegex(ValueError,'scope accepts'):
            self.handoff(candidate,scope=dict(candidate['input']['scope'],exposure='guessed'))


if __name__=='__main__':unittest.main()
