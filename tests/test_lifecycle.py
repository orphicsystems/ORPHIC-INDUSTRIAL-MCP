"""Product/release and economic boundaries through real persistent records."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from polyforge.ledger import Ledger
from polyforge.lifecycle import Lifecycle
from polyforge.manufacturing import Manufacturing


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.ledger=Ledger(Path(self.temp.name)/'lifecycle.sqlite3')
        self.lifecycle=Lifecycle(self.ledger)
        self.m=Manufacturing(self.ledger)
        self.source=self.ledger.append('source',{'title':'Declared fixture metrology evidence','content':'Test fixture','permitted_uses':['research']})
        material=self.ledger.append('material',{'name':'Fixture polymer','family':'thermoplastic','nature':'physical'})
        self.grade=self.ledger.append('grade',{'name':'Grade A','material_id':material['id'],'nature':'physical'},[material['id']])
        self.part=self.m.record('part',{'name':'Housing','family':'thermoplastic','grade_id':self.grade['id'],'process':'injection_moulding'})
        self.assembly=self.m.record('assembly',{'name':'Housing assembly','application_profile':'outdoor_sensor','components':[{'part_id':self.part['id'],'quantity':1}]})
        self.machine=self.m.record('machine',{'name':'Fixture cell','manufacturer':'Fixture','model':'Fixture','controller_revision':'1',
            'processes':['injection_moulding'],'nature':'physical','clamp_force_kn':1000,'interfaces':[]})
        self.tool=self.m.record('tool',{'name':'Fixture tool','part_id':self.part['id'],'cavity_count':2,'process':'injection_moulding'})
        self.recipe=self.m.record('recipe',{'name':'Fixture recipe','machine_id':self.machine['id'],'tool_id':self.tool['id'],
            'parameters':{'pack_pressure':{'value':45,'unit':'MPa'}}})
        self.scope={'assembly_id':self.assembly['id'],'part_id':self.part['id'],'grade_id':self.grade['id'],
            'machine_id':self.machine['id'],'tool_id':self.tool['id'],'recipe_id':self.recipe['id']}
        self.lots=[];self.orders=[];self.inspections=[]
        for name in ('A','B'):
            lot,order=self.order(name)
            self.lots.append(lot);self.orders.append(order)
            self.inspections.append(self.inspection(order,1,12))

    def tearDown(self):
        self.temp.cleanup()

    def order(self,name,nature='physical',**overrides):
        lot=self.ledger.append('lot',{'name':name,'grade_id':self.grade['id'],'nature':nature},[self.grade['id']])
        data={'name':name,'assembly_id':self.assembly['id'],'part_id':self.part['id'],'machine_id':self.machine['id'],
              'tool_id':self.tool['id'],'recipe_id':self.recipe['id'],'lot_id':lot['id'],'target_quantity':3,'nature':nature}
        data.update(overrides)
        return lot,self.m.record('work_order',data)

    def inspection(self,order,index,value,pressure=45,**overrides):
        nature=order['payload']['nature']
        cycle=self.m.record('cycle',{'work_order_id':order['id'],'cycle_number':index,'started_at':'2026-10-28T12:00:00+00:00',
            'actuals':{'pack_pressure':{'value':pressure,'unit':'MPa'}},'status':'completed','nature':nature,
            'capture_channel':'manual' if nature=='physical' else 'synthetic_generator'})
        data={'cycle_id':cycle['id'],'property':'part_mass','value':value,'unit':'g','uncertainty':.1,
              'method_revision':'balance/1','qualifier':'=','nature':nature,'conditions':{'temperature_c':23}}
        data.update(overrides)
        return self.m.record('inspection',data)

    def plan(self,**overrides):
        data={'name':'Fixture qualification','scope':deepcopy(self.scope),
              'criteria':[{'property':'part_mass','unit':'g','min':11,'max':13,'method_revision':'balance/1','conditions':{'temperature_c':23}}],
              'required_lot_count':2,'measurement_evidence_ids':[self.source['id']]}
        data.update(overrides)
        return self.lifecycle.record('qualification_plan',data)

    def evaluate(self,plan=None,inspections=None,**overrides):
        plan=plan or self.plan()
        data={'qualification_plan_id':plan['id'],'inspection_ids':[r['id'] for r in (self.inspections if inspections is None else inspections)]}
        data.update(overrides)
        return self.lifecycle.operate('evaluate_qualification',data)

    def release(self,evaluation,**overrides):
        data={'scope':deepcopy(self.scope),'evaluation_id':evaluation['record']['id'],'decision':'accepted',
              'actor':'Fixture engineer','responsibility':'Fixture scope owner','reason':'Recorded engineering disposition'}
        data.update(overrides)
        return self.lifecycle.record('release_decision',data)

    def model(self,**overrides):
        dataset=self.ledger.append('dataset_snapshot',{'rows':[{'lot_id':self.lots[0]['id'],'split':'train'},
            {'lot_id':self.lots[1]['id'],'split':'holdout'}]},[l['id'] for l in self.lots])
        data={'dataset_id':dataset['id'],'nature':'physical','domain':deepcopy(self.scope)}
        data.update(overrides)
        return self.ledger.append('process_model',data,[dataset['id']])

    def sku(self,**overrides):
        data={'name':'Configured housing','assembly_id':self.assembly['id'],'options':{'port':'sealed'},
              'claim_scope':{'assembly_id':self.assembly['id'],'grade_ids':[self.grade['id']]}}
        data.update(overrides)
        return self.lifecycle.record('sku_configuration',data)

    def funding(self,**overrides):
        data={'name':'Declared project scenario','currency':'CAD','applicant':{'legal_identity':'Fixture applicant','jurisdiction':'Ontario'},
              'site':{'address':'Fixture site','jurisdiction':'Ontario'},'project':{'name':'Fixture project'},
              'call_revision':{'program':'Hypothetical program','revision':'r1','as_of':'2026-10-28','source_id':self.source['id']},
              'source_ids':[self.source['id']],'criteria':[{'name':'Site scope','result':True,'reason':'Source-linked declared assumption'}],
              'allocations':[{'cost_key':'fixture-tool-invoice','eligible_cost':100,'requested_support':50,'other_support':0}]}
        data.update(overrides)
        return self.lifecycle.record('funding_assessment',data)

    def test_physical_qualification_and_explicit_scoped_release(self):
        result=self.evaluate()
        self.assertEqual(result['result']['status'],'pass')
        self.assertEqual(result['result']['criteria'][0]['independent_lot_count'],2)
        release=self.release(result)
        self.assertEqual(release['payload']['status'],'accepted_scope_recorded')
        self.assertFalse(release['payload']['regulatory_certification'])
        self.assertFalse(release['payload']['machine_write_enabled'])

    def test_synthetic_readings_cannot_qualify_or_release(self):
        _,order=self.order('Synthetic',nature='synthetic')
        observation=self.inspection(order,1,12)
        result=self.evaluate(inspections=[observation])
        self.assertEqual(result['result']['status'],'inconclusive')
        with self.assertRaisesRegex(ValueError,'physical evidence'):
            self.release(result)

    def test_failed_property_dominates_other_passing_measurements(self):
        failed=self.inspection(self.orders[0],2,10)
        result=self.evaluate(inspections=self.inspections+[failed])
        self.assertEqual(result['result']['status'],'fail')
        with self.assertRaises(ValueError):self.release(result)

    def test_uncertainty_overlap_is_inconclusive(self):
        overlap=self.inspection(self.orders[0],2,11.05)
        self.assertEqual(self.evaluate(inspections=self.inspections+[overlap])['result']['status'],'inconclusive')

    def test_one_lot_repeated_cycles_do_not_supply_independent_lots(self):
        repeat=self.inspection(self.orders[0],2,12)
        self.assertEqual(self.evaluate(inspections=[self.inspections[0],repeat])['result']['status'],'inconclusive')

    def test_missing_conditions_or_censoring_cannot_pass(self):
        for fields in ({'conditions':{}},{'qualifier':'<'}):
            with self.subTest(fields=fields):
                observation=self.inspection(self.orders[0],len(self.ledger.list('cycle'))+1,12,**fields)
                result=self.evaluate(inspections=[observation,self.inspections[1]])
                self.assertEqual(result['result']['status'],'inconclusive')

    def test_changed_assembly_cannot_reuse_qualification(self):
        another=self.m.record('assembly',{'name':'Another assembly','application_profile':'uav','components':[{'part_id':self.part['id'],'quantity':1}]})
        scope=dict(self.scope,assembly_id=another['id'])
        result=self.evaluate(plan=self.plan(scope=scope))
        self.assertEqual(result['result']['status'],'inconclusive')
        with self.assertRaisesRegex(ValueError,'scope differs'):
            self.release(self.evaluate(),scope=scope)

    def test_equivalent_mass_units_are_converted(self):
        result=self.evaluate(plan=self.plan(criteria=[{'property':'part_mass','unit':'mg','min':11000,'max':13000,
            'method_revision':'balance/1','conditions':{'temperature_c':23}}]))
        self.assertEqual(result['result']['status'],'pass')
        self.assertEqual(result['result']['criteria'][0]['measurements'][0]['value'],12000)

    def test_release_requires_measurement_capability_evidence(self):
        result=self.evaluate(plan=self.plan(measurement_evidence_ids=[]))
        self.assertEqual(result['result']['status'],'pass')
        with self.assertRaisesRegex(ValueError,'measurement capability'):
            self.release(result)

    def test_confirmation_excludes_both_training_and_inspected_holdout_lots(self):
        model=self.model();plan=self.plan(model_id=model['id'])
        data={'name':'Frozen candidate','qualification_plan_id':plan['id'],'model_id':model['id'],
              'candidate_id':self.part['id'],'new_lot_ids':[l['id'] for l in self.lots]}
        with self.assertRaisesRegex(ValueError,'training/holdout'):
            self.lifecycle.record('confirmation_plan',data)
        fresh=[self.order('Untouched C')[0],self.order('Untouched D')[0]]
        frozen=self.lifecycle.record('confirmation_plan',dict(data,new_lot_ids=[r['id'] for r in fresh]))
        self.assertEqual(frozen['payload']['frozen_model_hash'],model['hash'])
        self.assertEqual(frozen['payload']['status'],'frozen')

    def test_model_driven_release_requires_unseen_confirmation_evidence(self):
        model=self.model();plan=self.plan(model_id=model['id'])
        self.assertEqual(self.evaluate(plan=plan)['result']['status'],'inconclusive')
        new=[self.order('Unseen E'),self.order('Unseen F')]
        frozen=self.lifecycle.record('confirmation_plan',{'name':'Freeze','qualification_plan_id':plan['id'],'model_id':model['id'],
            'candidate_id':self.part['id'],'new_lot_ids':[x[0]['id'] for x in new]})
        observations=[self.inspection(x[1],1,12) for x in new]
        result=self.evaluate(plan=plan,inspections=observations,confirmation_plan_id=frozen['id'])
        self.assertEqual(result['result']['status'],'pass')
        self.assertEqual(self.release(result)['payload']['decision'],'accepted')

    def test_qualification_model_requires_all_exact_manufacturing_context(self):
        for field in self.scope:
            with self.subTest(field=field):
                model=self.model(domain=dict(self.scope,**{field:'unrelated-revision'}))
                with self.assertRaisesRegex(ValueError,'Model domain differs'):
                    self.plan(model_id=model['id'])
        with self.assertRaisesRegex(ValueError,'Model domain differs'):
            self.plan(model_id=self.model(domain={})['id'])

    def test_unbound_qualification_cannot_freeze_unrelated_model(self):
        model=self.model(domain=dict(self.scope,grade_id='unrelated-grade'))
        new=[self.order('New confirmation C')[0],self.order('New confirmation D')[0]]
        with self.assertRaisesRegex(ValueError,'Model domain differs'):
            self.lifecycle.record('confirmation_plan',{'name':'Wrong model domain','qualification_plan_id':self.plan()['id'],
                'model_id':model['id'],'candidate_id':self.part['id'],'new_lot_ids':[lot['id'] for lot in new]})

    def test_confirmation_proposal_requires_same_model_and_compatible_context(self):
        model=self.model();other=self.model();plan=self.plan(model_id=model['id'])
        new=[self.order('New confirmation C')[0],self.order('New confirmation D')[0]]
        data={'name':'Frozen proposal','qualification_plan_id':plan['id'],'model_id':model['id'],
              'new_lot_ids':[lot['id'] for lot in new]}
        candidate=self.ledger.append('model_experiment_proposal',{'model_id':other['id']},[other['id']])
        with self.assertRaisesRegex(ValueError,'another or unbound model'):
            self.lifecycle.record('confirmation_plan',dict(data,candidate_id=candidate['id']))
        for field in self.scope:
            with self.subTest(field=field):
                candidate=self.ledger.append('model_experiment_proposal',{'model_id':model['id'],
                    'domain':dict(self.scope,**{field:'unrelated-revision'})},[model['id']])
                with self.assertRaisesRegex(ValueError,'candidate domain differs'):
                    self.lifecycle.record('confirmation_plan',dict(data,candidate_id=candidate['id']))
        unbound=self.ledger.append('experiment_proposal',{'nature':'synthetic','selected':[]})
        with self.assertRaisesRegex(ValueError,'another or unbound model'):
            self.lifecycle.record('confirmation_plan',dict(data,candidate_id=unbound['id']))
        candidate=self.ledger.append('model_experiment_proposal',{'model_id':model['id']},[model['id']])
        frozen=self.lifecycle.record('confirmation_plan',dict(data,candidate_id=candidate['id']))
        self.assertEqual(frozen['payload']['candidate_id'],candidate['id'])

    def test_confirmation_change_proposal_cannot_hide_conflicting_order_context(self):
        model=self.model();plan=self.plan(model_id=model['id'])
        other_assembly=self.m.record('assembly',{'name':'Different configuration','application_profile':'uav',
            'components':[{'part_id':self.part['id'],'quantity':1}]})
        lot,order=self.order('Other order',assembly_id=other_assembly['id'])
        fresh=self.order('Fresh confirmation')[0]
        candidate=self.ledger.append('change_proposal',{'model_id':model['id'],'work_order_id':order['id'],
            'recipe_id':self.recipe['id']},[model['id'],order['id']])
        with self.assertRaisesRegex(ValueError,'candidate domain differs'):
            self.lifecycle.record('confirmation_plan',{'name':'Wrong order','qualification_plan_id':plan['id'],
                'model_id':model['id'],'candidate_id':candidate['id'],'new_lot_ids':[lot['id'],fresh['id']]})

    def test_release_cannot_attach_another_assembly_process_window(self):
        other_assembly=self.m.record('assembly',{'name':'Different configuration','application_profile':'uav',
            'components':[{'part_id':self.part['id'],'quantity':1}]})
        scope=dict(self.scope,assembly_id=other_assembly['id'])
        orders=[self.order('Other '+str(index),assembly_id=other_assembly['id'])[1] for index in range(2)]
        inspections=[self.inspection(order,1,12,pressure=pressure) for order,pressure in zip(orders,(40,50))]
        plan=self.plan(scope=scope)
        window=self.lifecycle.record('process_window',{'name':'Other window','scope':scope,
            'qualification_plan_id':plan['id'],'parameters':{'pack_pressure':{'min':40,'max':50,'unit':'MPa'}}})
        evaluation=self.evaluate(plan,inspections)
        assessment=self.lifecycle.operate('evaluate_process_window',{'window_id':window['id'],
            'evaluation_ids':[evaluation['record']['id']]})
        self.assertEqual(assessment['result']['status'],'pass')
        with self.assertRaisesRegex(ValueError,'exact scope and qualification plan'):
            self.release(self.evaluate(),process_window_id=window['id'],window_assessment_id=assessment['record']['id'])

    def test_process_window_cannot_borrow_different_qualification_protocol(self):
        first=self.plan();second=self.plan()
        window=self.lifecycle.record('process_window',{'name':'Protocol-specific window','scope':self.scope,
            'qualification_plan_id':second['id'],'parameters':{'pack_pressure':{'min':40,'max':50,'unit':'MPa'}}})
        inspections=[self.inspection(order,2,12,pressure=pressure) for order,pressure in zip(self.orders,(40,50))]
        first_eval=self.evaluate(first,inspections)
        wrong=self.lifecycle.operate('evaluate_process_window',{'window_id':window['id'],'evaluation_ids':[first_eval['record']['id']]})
        self.assertEqual(wrong['result']['status'],'inconclusive')
        second_eval=self.evaluate(second,inspections)
        correct=self.lifecycle.operate('evaluate_process_window',{'window_id':window['id'],'evaluation_ids':[second_eval['record']['id']]})
        self.assertEqual(correct['result']['status'],'pass')
        with self.assertRaisesRegex(ValueError,'exact scope and qualification plan'):
            self.release(first_eval,process_window_id=window['id'],window_assessment_id=correct['record']['id'])

    def test_nominal_point_does_not_establish_process_window(self):
        plan=self.plan();window=self.lifecycle.record('process_window',{'name':'Pressure window','scope':self.scope,
            'qualification_plan_id':plan['id'],'parameters':{'pack_pressure':{'min':40,'max':50,'unit':'MPa'}}})
        evaluation=self.evaluate(plan)
        assessment=self.lifecycle.operate('evaluate_process_window',{'window_id':window['id'],'evaluation_ids':[evaluation['record']['id']]})
        self.assertEqual(assessment['result']['status'],'inconclusive')
        with self.assertRaisesRegex(ValueError,'boundary coverage'):
            self.release(evaluation,process_window_id=window['id'],window_assessment_id=assessment['record']['id'])
        extremes=[]
        for order in self.orders:
            extremes.extend([self.inspection(order,2,12,pressure=40),self.inspection(order,3,12,pressure=50)])
        evaluation=self.evaluate(plan,extremes)
        assessment=self.lifecycle.operate('evaluate_process_window',{'window_id':window['id'],'evaluation_ids':[evaluation['record']['id']]})
        self.assertEqual(assessment['result']['status'],'pass')
        self.release(evaluation,process_window_id=window['id'],window_assessment_id=assessment['record']['id'])

    def test_clamp_screen_uses_total_projected_area_and_cavity_pressure(self):
        data={'part_id':self.part['id'],'tool_id':self.tool['id'],'machine_id':self.machine['id'],
              'projected_area':{'value':100,'unit':'cm2','basis':'all_cavities_and_runners'},
              'cavity_pressure':{'value':50,'unit':'MPa'},'margin':1.2}
        result=self.lifecycle.operate('assess_manufacturability',data)['result']
        self.assertAlmostEqual(result['clamp_screen']['required_kn'],600)
        self.assertEqual(result['status'],'screen_pass')
        self.assertTrue(result['unassessed'])
        data['cavity_pressure']['value']=100
        self.assertEqual(self.lifecycle.operate('assess_manufacturability',data)['result']['status'],'incompatible')
        data['projected_area']['basis']='one_cavity'
        with self.assertRaises(ValueError):self.lifecycle.operate('assess_manufacturability',data)

    def test_process_capability_mismatch_blocks_manufacturability(self):
        lsr=self.m.record('machine',{'name':'LSR only','manufacturer':'Fixture','model':'Fixture','controller_revision':'1',
            'processes':['lsr_moulding'],'nature':'physical','interfaces':[]})
        result=self.lifecycle.operate('assess_manufacturability',{'part_id':self.part['id'],'tool_id':self.tool['id'],'machine_id':lsr['id']})['result']
        self.assertEqual(result['status'],'incompatible')

    def test_sku_cannot_borrow_other_assembly_or_grade_claims(self):
        with self.assertRaises(ValueError):self.sku(claim_scope={'assembly_id':self.assembly['id'],'grade_ids':[]})
        claim=self.ledger.append('claim',{'scope':{'assembly_id':'another'}})
        with self.assertRaisesRegex(ValueError,'Claim does not cover'):
            self.sku(claim_ids=[claim['id']])

    def test_cost_yield_and_tool_amortization_are_distinct_from_cash(self):
        sku=self.sku()
        cost=self.lifecycle.record('cost_snapshot',{'name':'Scenario costs','currency':'CAD','yield_fraction':.8,
            'lines':[{'category':'Material and conversion','value':2,'basis':'per_started_part'},
                     {'category':'Packaging','value':1,'basis':'per_good_part'},{'category':'Order administration','value':20,'basis':'per_order'}]})
        tool=self.lifecycle.record('tooling_option',{'name':'Tool option','currency':'CAD','capital_cost':1000,
            'setup_cost_per_order':50,'cycle_seconds':30,'amortization_good_parts':1000})
        offer=self.lifecycle.record('offer_revision',{'name':'100 housings','sku_id':sku['id'],'quantity':100,'currency':'CAD','unit_price':10,
            'cost_snapshot_id':cost['id'],'tooling_option_id':tool['id']})
        result=self.lifecycle.operate('evaluate_quote',{'offer_id':offer['id']})['result']
        self.assertEqual(result['expected_started_quantity'],125)
        self.assertEqual(result['variable_cost'],350)
        self.assertEqual(result['allocated_total_cost'],520)
        self.assertEqual(result['allocated_profit'],480)
        self.assertEqual(result['scenario_cash_outlay_including_new_tool'],1420)
        with self.assertRaises(ValueError):self.lifecycle.record('offer_revision',dict(offer['payload'],currency='USD'))

    def test_non_detect_declaration_keeps_bound_and_never_zero_imputes(self):
        data={'name':'Chemical declaration','grade_id':self.grade['id'],'source_id':self.source['id'],'regime':'Declared customer requirement',
              'scope':{'service':'Fixture only'},'analytes':[{'name':'Analyte A','status':'non_detect','reporting_limit':.1,'unit':'mg/L'}]}
        declaration=self.lifecycle.record('chemical_declaration',data)
        self.assertEqual(declaration['payload']['analytes'][0]['qualifier'],'<')
        self.assertNotIn('value',declaration['payload']['analytes'][0])
        data['analytes'][0]['value']=0
        with self.assertRaisesRegex(ValueError,'never an imputed value'):self.lifecycle.record('chemical_declaration',data)

    def test_source_roles_do_not_execute_external_service(self):
        shipment=self.lifecycle.record('shipment_evidence',{'name':'Coordination record','scope':{'assembly_id':self.assembly['id']},
            'role':'logistics_coordinator','source_ids':[self.source['id']]})
        self.assertFalse(shipment['payload']['booking_performed'])
        with self.assertRaises(ValueError):self.lifecycle.record('shipment_evidence',{'name':'Carrier claim','scope':{},'role':'carrier','source_ids':[self.source['id']]})

    def test_transfer_export_includes_decision_and_ancestry(self):
        release=self.release(self.evaluate())
        result=self.lifecycle.operate('export_transfer_package',{'root_id':release['id']})['result']
        kinds={r['kind'] for r in result['package']['records']}
        self.assertTrue({'qualification_plan','qualification_evaluation','release_decision','inspection','lot','grade'}<=kinds)
        self.assertEqual(result['status'],'released_scope_recorded')
        self.assertFalse(result['regulatory_certification'])

    def test_market_account_canonical_identity_deduplicates_aliases(self):
        data={'name':'Fixture business','canonical_identity':' EXAMPLE.test/Entity ', 'aliases':['Fixture alias'],
              'sites':[{'name':'Fixture site','jurisdiction':'Ontario','role':'customer target'}],'source_ids':[self.source['id']]}
        account=self.lifecycle.record('market_account',data)
        self.assertEqual(account['payload']['canonical_identity'],'example.test/entity')
        self.assertEqual(account['payload']['demand_status'],'hypothesis')
        with self.assertRaisesRegex(ValueError,'already exists'):self.lifecycle.record('market_account',dict(data,name='Alias listing'))

    def test_funding_unknown_is_not_eligibility_or_cash(self):
        assessment=self.funding(criteria=[{'name':'Entity tenure','result':None,'reason':'Not yet established'}])
        result=self.lifecycle.operate('evaluate_funding',{'assessment_ids':[assessment['id']]})['result']
        self.assertEqual(result['status'],'insufficient_information')
        self.assertFalse(result['eligibility_verified'])
        self.assertEqual(result['documented_approved_support'],0)
        with self.assertRaises(ValueError):self.funding(approved_support=25)

    def test_funding_combination_prevents_double_funding_cost(self):
        first=self.funding()
        second=self.funding(name='Second program',allocations=[{'cost_key':'fixture-tool-invoice','eligible_cost':100,'requested_support':60,'other_support':0}])
        result=self.lifecycle.operate('evaluate_funding',{'assessment_ids':[first['id'],second['id']]})['result']
        self.assertEqual(result['status'],'blocked')
        self.assertTrue(result['cost_allocations']['fixture-tool-invoice']['overallocated'])
        approved=self.funding(approved_support=25,approval_evidence_id=self.source['id'])
        result=self.lifecycle.operate('evaluate_funding',{'assessment_ids':[approved['id']]})['result']
        self.assertEqual(result['documented_approved_support'],25)
        self.assertFalse(result['cash_availability_verified'])

    def test_funding_cost_rows_and_currency_are_explicit(self):
        with self.assertRaisesRegex(ValueError,'duplicated'):
            self.funding(allocations=[{'cost_key':'a','eligible_cost':10,'requested_support':1,'other_support':0}]*2)
        cad=self.funding();usd=self.funding(currency='USD')
        with self.assertRaisesRegex(ValueError,'one currency'):
            self.lifecycle.operate('evaluate_funding',{'assessment_ids':[cad['id'],usd['id']]})

    def test_invalid_scopes_and_units_do_not_append_partial_records(self):
        before=len(self.ledger.list())
        with self.assertRaises(ValueError):self.plan(scope=dict(self.scope,grade_id=self.source['id']))
        self.assertEqual(len(self.ledger.list()),before)
