"""Supply context changes acquisition, without changing property evidence or qualification."""
from copy import deepcopy
from pathlib import Path
import tempfile,time,unittest
from polyforge.discovery_demo import seed_discovery
from polyforge.server import make_server


def q(value):return {'value':value,'unit':'kg/day'}


class SupplyDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.server=make_server(Path(self.temp.name)/'db.sqlite3',port=0)
        self.s=self.server.service;self.ids=seed_discovery(self.s);self.spec=self.s.ledger.get(self.ids['spec_id'])
        material=self.s.record('material',{'name':'Fictional filler identity','family':'inorganic'},[self.ids['source_id']])
        self.filler=self.s.record('grade',{'name':'Fictional supplied filler','supplier':'Synthetic fixture','specification_revision':'fictional/1','material_id':material['id']})
        self.evaluations=[self.evaluation(self.ids['material_id'],self.ids['grade_id'],100),self.evaluation(material['id'],self.filler['id'],10)]
        self.candidates=[];self.assessments=[];self.costs={}
        for identity in self.ids['candidate_definition_ids']:
            old=self.s.ledger.get(identity)['payload'];formula=deepcopy(self.s.ledger.get(old['formulation_id'])['payload']['formulation'])
            for ingredient in formula['ingredients']:ingredient['grade_id']=self.ids['grade_id'] if ingredient['id']=='resin' else self.filler['id']
            formulation=self.s.record('formulation_revision',{'name':old['name']+' · explicit supplied-grade control','formulation':formula,'source_ids':[self.ids['source_id']]})
            definition=self.s.record('material_definition',{'name':old['name']+' · supply-context control','material_id':old['material_id'],'grade_id':old['grade_id'],
                'formulation_id':formulation['id'],'input_quantities':old['input_quantities'],'source_ids':[self.ids['source_id']]})
            self.candidates.append(definition['id']);self.costs[definition['id']]=75
            assessment=self.s.operate('assess_material_supply',{'definition_id':definition['id'],'total_supplied_rate':q(100),'evaluation_ids':[r['id'] for r in self.evaluations]})['record']
            self.assessments.append(assessment['id'])

    def tearDown(self):self.server.server_close();self.temp.cleanup()

    def evaluation(self,material_id,grade_id,capacity,as_of='2026-10-28',destination='destination'):
        snapshot=self.s.record('material_flow_snapshot',{'name':'Fictional grade network','source_ids':[self.ids['source_id']],'material_id':material_id,'grade_id':grade_id,
            'industry':'outdoor_equipment','as_of':as_of,'assumptions':['Invented independent daily rates; no inventory, transit time, delivery commitment or shared-resource conclusion.'],
            'nodes':[{'id':'origin','name':'Declared origin','kind':'supplier','capacity':q(capacity),'supply':q(capacity)},{'id':'destination','name':'Destination','kind':'customer','capacity':q(capacity)}],
            'edges':[{'id':'lane','from':'origin','to':'destination','capacity':q(capacity),'transport_mode':'rail'}]})
        scenario=self.s.record('supply_scenario',{'name':'Fictional snapshot case','snapshot_id':snapshot['id'],'source_ids':[self.ids['source_id']],'reason':'Software integration control'})
        return self.s.operate('evaluate_supply_scenario',{'scenario_id':scenario['id'],'destination_node_id':destination,'required_rate':q(1)})['record']

    def destinations(self,evaluations=None):
        bindings={}
        for evaluation in evaluations or self.evaluations:
            payload=evaluation['payload']
            bindings.setdefault(payload['grade_id'],[]).append({'snapshot_id':payload['snapshot_id'],'destination_node_id':'destination'})
        return bindings

    def compile(self,policy='observe',**changes):
        payload=deepcopy(self.spec['payload']);payload.update(candidate_definition_ids=self.candidates,costs=self.costs,supply_assessment_ids=self.assessments,
            supply_policy=policy,supply_reference_date='2026-10-28',max_supply_age_days=30,supply_required_rate=q(100),supply_destinations=self.destinations())
        payload.update(changes)
        spec=self.s.record('discovery_spec',payload,[self.spec['id']])
        return self.s.operate('compile_material_research',{'spec_id':spec['id']})

    def execute(self,compiled):
        self.assertEqual(compiled['result']['status'],'ready',compiled['result']['diagnostics'])
        run=self.server.workflows.submit(compiled['result']['workflow_plan_id']);end=time.monotonic()+15
        while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
            self.assertLess(time.monotonic(),end);time.sleep(.02);run=self.server.workflows.get(run['id'])
        self.assertEqual(run['status'],'succeeded',run)
        return self.s.ledger.get(run['nodes']['acquisition']['result_record_id'])

    def test_observe_preserves_performance_ranking_and_gate_selects_sourced_inputs(self):
        observed=self.execute(self.compile())['payload'];gated=self.execute(self.compile('require_declared_capacity'))['payload']
        self.assertEqual(sum(c['eligible'] for c in observed['candidates']),6)
        self.assertEqual(sum(c['eligible'] for c in gated['candidates']),2)
        self.assertTrue(all(c['features'][0]==.05 for c in gated['selected']))
        self.assertTrue(any(c['features'][0]==.25 for c in observed['selected']))
        for candidate in gated['candidates']:
            self.assertFalse(candidate['supply_context']['production_authorized'])
            self.assertEqual(candidate['supply_context']['qualification_status'],'requires_application_scoped_evidence')
        self.assertEqual(gated['nature'],'synthetic')
        self.assertFalse(gated['physical_execution_authorized'])

    def test_gate_is_lowered_into_real_workflow_with_frozen_assessments(self):
        compiled=self.compile('require_declared_capacity')
        workflow=self.s.ledger.get(compiled['result']['workflow_plan_id'])['payload']
        acquisition=next(n for n in workflow['nodes'] if n['id']=='acquisition')
        self.assertEqual(acquisition['input']['supply_assessment_ids'],self.assessments)
        self.assertEqual(acquisition['input']['supply_required_rate'],q(100))
        self.assertEqual(acquisition['input']['supply_destinations'],self.destinations())
        decision=self.execute(compiled)
        ancestry=self.s.ledger.package(decision['id'])
        self.assertTrue(set(self.assessments)<={r['id'] for r in ancestry['records']})
        self.assertTrue(all(r['id'] in {v['id'] for v in ancestry['records']} for r in self.evaluations))

    def test_missing_and_wrong_candidate_bindings_block_compilation(self):
        for changes in ({'supply_assessment_ids':self.assessments[:-1]},):
            compiled=self.compile('require_declared_capacity',**changes)
            self.assertEqual(compiled['result']['status'],'blocked');self.assertIsNone(compiled['result']['workflow_plan_id'])
        with self.assertRaises(ValueError):
            self.compile('require_declared_capacity',supply_assessment_ids=[self.assessments[0],self.assessments[0]])
        original=self.s.operate('assess_material_supply',{'definition_id':self.ids['candidate_definition_ids'][0],'total_supplied_rate':q(100),'evaluation_ids':[]})['record']
        compiled=self.compile('require_declared_capacity',supply_assessment_ids=self.assessments[:-1]+[original['id']])
        self.assertEqual(compiled['result']['status'],'blocked')

    def test_stale_and_future_dated_evidence_cannot_pass_hard_gate(self):
        for reference in ('2027-01-01','2026-10-01'):
            decision=self.execute(self.compile('require_declared_capacity',supply_reference_date=reference))['payload']
            self.assertFalse(decision['selected'])
            self.assertTrue(all(c['supply_context']['stale'] for c in decision['candidates']))
        compiled=self.compile('require_declared_capacity',supply_reference_date=None)
        self.assertEqual(compiled['result']['status'],'blocked')

    def test_unresolved_ingredient_grade_cannot_be_promoted_by_base_resin_capacity(self):
        original=self.ids['candidate_definition_ids'][0]
        assessment=self.s.operate('assess_material_supply',{'definition_id':original,'total_supplied_rate':q(100),'evaluation_ids':[self.evaluations[0]['id']]})['record']
        self.assertEqual(assessment['payload']['coverage_status'],'unresolved')
        compiled=self.compile('require_declared_capacity',candidate_definition_ids=[original],costs={original:75},supply_assessment_ids=[assessment['id']])
        decision=self.execute(compiled)['payload']
        self.assertFalse(decision['selected'])
        self.assertEqual(decision['candidates'][0]['supply_context']['coverage_status'],'unresolved')

    def test_assessment_cannot_satisfy_a_larger_campaign_input_rate(self):
        wrong=[self.s.operate('assess_material_supply',{'definition_id':key,'total_supplied_rate':q(1),'evaluation_ids':[r['id'] for r in self.evaluations]})['record']['id'] for key in self.candidates]
        compiled=self.compile('require_declared_capacity',supply_assessment_ids=wrong)
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertTrue(any('input rate differs' in d['message'] for d in compiled['result']['diagnostics']))
        # Unit-equivalent campaign rates have the same meaning.
        self.assertEqual(self.compile('require_declared_capacity',supply_required_rate={'value':100000,'unit':'g/day'})['result']['status'],'ready')

    def test_network_and_destination_are_bound_beyond_local_node_names(self):
        different=self.evaluation(self.ids['material_id'],self.ids['grade_id'],100)
        bindings=self.destinations();bindings[self.ids['grade_id']]=[{'snapshot_id':different['payload']['snapshot_id'],'destination_node_id':'destination'}]
        decision=self.execute(self.compile('require_declared_capacity',supply_destinations=bindings))['payload']
        self.assertFalse(decision['selected'])
        self.assertTrue(all(c['supply_context']['components'][0]['destination_bound'] is False for c in decision['candidates']))
        # Even within the same network, receipt at the origin cannot stand in for delivery.
        bindings=self.destinations();bindings[self.ids['grade_id']][0]['destination_node_id']='origin'
        self.assertFalse(self.execute(self.compile('require_declared_capacity',supply_destinations=bindings))['payload']['selected'])

    def test_smaller_fresh_network_is_not_hidden_by_a_larger_stale_alternative(self):
        stale=self.evaluation(self.filler['payload']['material_id'],self.filler['id'],100,as_of='2026-08-01')
        assessments=[self.s.operate('assess_material_supply',{'definition_id':key,'total_supplied_rate':q(100),'evaluation_ids':[r['id'] for r in self.evaluations]+[stale['id']]})['record']['id'] for key in self.candidates]
        bindings=self.destinations(self.evaluations+[stale])
        decision=self.execute(self.compile('require_declared_capacity',supply_assessment_ids=assessments,supply_destinations=bindings))['payload']
        self.assertEqual(sum(c['eligible'] for c in decision['candidates']),2)
        for candidate in decision['selected']:
            filler=next(c for c in candidate['supply_context']['components'] if c['grade_id']==self.filler['id'])
            self.assertEqual(filler['evaluation_id'],self.evaluations[1]['id'])
            self.assertEqual(filler['best_declared_rate'],q(10))

    def test_hard_gate_needs_rate_and_every_known_supplied_grade_destination(self):
        payload=deepcopy(self.spec['payload']);payload.update(candidate_definition_ids=self.candidates,costs=self.costs,supply_assessment_ids=self.assessments,
            supply_policy='require_declared_capacity',supply_reference_date='2026-10-28',max_supply_age_days=30)
        spec=self.s.record('discovery_spec',payload)
        self.assertEqual(self.s.operate('compile_material_research',{'spec_id':spec['id']})['result']['status'],'blocked')
        bindings=self.destinations();del bindings[self.filler['id']]
        self.assertEqual(self.compile('require_declared_capacity',supply_destinations=bindings)['result']['status'],'blocked')
