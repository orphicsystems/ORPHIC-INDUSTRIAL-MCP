"""Public learning operations against an actual temporary SQLite ledger."""
import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from polyforge.ledger import Ledger
from polyforge.learning import Learning


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.temp.name) / 'learning.sqlite3')
        self.learning = Learning(self.ledger)
        self.material = self.ledger.append('material', {'name': 'Analytical fixture'})
        self.grade = self.ledger.append('grade', {'name': 'Fixture grade', 'material_id': self.material['id']}, [self.material['id']])
        self.part = self.ledger.append('part', {'name': 'Fixture part', 'grade_id': self.grade['id']}, [self.grade['id']])
        self.machine = self.ledger.append('machine', {'name': 'Synthetic fixture cell', 'nature': 'synthetic'})
        self.tool = self.ledger.append('tool', {'name': 'Fixture tool', 'part_id': self.part['id']}, [self.part['id']])
        self.assembly = self.ledger.append('assembly', {'name': 'Fixture assembly'})
        self.recipe = self.ledger.append('recipe', {'name': 'Fixture recipe', 'parameters': {'pack_pressure': {'value': 40, 'unit': 'MPa'}}})
        self.train_order, self.train_lot = self.order('Calibration')
        self.hold_order, self.hold_lot = self.order('Holdout')
        self.inspections = [self.inspection(self.train_order, index, x, 2*x + 3) for index,x in enumerate([30,40,50],1)]
        self.inspections += [self.inspection(self.hold_order, index, x, 2*x + 5) for index,x in enumerate([35,45],1)]

    def tearDown(self):
        self.temp.cleanup()

    def order(self, name, nature='synthetic', grade_id=None):
        grade = grade_id or self.grade['id']
        lot = self.ledger.append('lot', {'name': name, 'grade_id': grade}, [grade])
        data = {'name': name, 'nature': nature, 'lot_id': lot['id'], 'machine_id': self.machine['id'],
                'tool_id': self.tool['id'], 'part_id': self.part['id'], 'recipe_id': self.recipe['id'],
                'assembly_id': self.assembly['id']}
        order = self.ledger.append('work_order', data, [lot['id'],self.machine['id'],self.tool['id'],self.part['id'],self.recipe['id'],self.assembly['id']])
        return order, lot

    def inspection(self, order, number, x, y, nature=None, qualifier='=', status='completed', method='balance/1', raw_units=False):
        nature = nature or order['payload']['nature']
        cycle = self.ledger.append('cycle', {'work_order_id': order['id'], 'cycle_number': number,
            'status': status, 'nature': nature,
            'actuals': {'pack_pressure': {'value': x*1000 if raw_units else x, 'unit': 'kPa' if raw_units else 'MPa'}}}, [order['id']])
        return self.ledger.append('inspection', {'cycle_id': cycle['id'], 'property': 'part_mass',
            'value': y*1000 if raw_units else y, 'unit': 'mg' if raw_units else 'g',
            'uncertainty': 10 if raw_units else 0.01, 'method_revision': method,
            'qualifier': qualifier, 'nature': nature}, [cycle['id']])

    def dataset_input(self, inspections=None, holdout=None):
        return {'name': 'Analytical data', 'inspection_ids': [r['id'] for r in (inspections or self.inspections)],
                'feature': 'pack_pressure', 'feature_unit': 'MPa', 'property': 'part_mass', 'unit': 'g',
                'holdout_lot_ids': holdout or [self.hold_lot['id']]}

    def model(self):
        dataset = self.learning.record('dataset_snapshot',self.dataset_input())
        result = self.learning.operate('fit_process_model',{'dataset_id':dataset['id']})
        return result['record'], dataset

    def envelope(self, **overrides):
        data = {'name': 'Fixture range', 'work_order_id':self.train_order['id'],
                'parameter':'pack_pressure','unit':'MPa','min':30,'max':50,'max_step':5}
        data.update(overrides)
        return self.learning.record('adjustment_envelope',data)

    def proposal(self, target=91, **overrides):
        model,_ = self.model()
        envelope = self.envelope()
        data = {'model_id':model['id'],'work_order_id':self.train_order['id'],
                'envelope_id':envelope['id'],'target_value':target,'target_unit':'g'}
        data.update(overrides)
        return self.learning.operate('recommend_adjustment',data)['record']

    def test_fit_known_linear_relation_excludes_holdout_bias(self):
        model,dataset = self.model()
        self.assertAlmostEqual(model['payload']['coefficients']['intercept'],3)
        self.assertAlmostEqual(model['payload']['coefficients']['slope'],2)
        self.assertAlmostEqual(model['payload']['holdout']['rmse'],2)
        self.assertAlmostEqual(model['payload']['holdout']['bias'],2)
        self.assertEqual(model['payload']['training']['count'],3)
        self.assertEqual(model['payload']['qualification'],'NOT_QUALIFIED_SYNTHETIC_ONLY')
        self.assertEqual(model['parents'],[dataset['id']])
        self.assertEqual(dataset['payload']['counts'],{'train':3,'holdout':2,'train_lots':1,'holdout_lots':1})
        self.assertEqual({r['split'] for r in dataset['payload']['rows'] if r['lot_id']==self.hold_lot['id']},{'holdout'})

    def test_temperature_dataset_and_advisory_convert_values_but_not_step_intervals(self):
        from polyforge.research import Research
        recipe=self.ledger.append('recipe',{'parameters':{'melt_temperature':{'value':433.15,'unit':'K'}}})
        orders=[self.ledger.append('work_order',dict(order['payload'],recipe_id=recipe['id']),[order['id'],recipe['id']]) for order in (self.train_order,self.hold_order)]
        inspections=[]
        for order,xs in zip(orders,([150,160,170],[155,165])):
            for index,x in enumerate(xs,1):
                cycle=self.ledger.append('cycle',{'work_order_id':order['id'],'cycle_number':index,'status':'completed','nature':'synthetic','actuals':{'melt_temperature':{'value':x+273.15,'unit':'K'}}},[order['id']])
                inspections.append(self.ledger.append('inspection',{'cycle_id':cycle['id'],'property':'part_mass','value':2*x+3,'unit':'g','uncertainty':.01,'method_revision':'balance/1','nature':'synthetic'},[cycle['id']]))
        data=self.dataset_input(inspections);data.update(feature='melt_temperature',feature_unit='C')
        dataset=self.learning.record('dataset_snapshot',data)
        model=self.learning.operate('fit_process_model',{'dataset_id':dataset['id']})['record']
        envelope=self.learning.record('adjustment_envelope',{'name':'Temperature interval','work_order_id':orders[0]['id'],'parameter':'melt_temperature','unit':'K','min':423.15,'max':443.15,'max_step':5})
        for target,status in [(331,'proposed'),(339,'blocked')]:
            result=self.learning.operate('recommend_adjustment',{'model_id':model['id'],'work_order_id':orders[0]['id'],'envelope_id':envelope['id'],'target_value':target,'target_unit':'g'})['result']
            self.assertEqual(result['status'],status)
        research=Research(self.ledger)
        bayes=research.operate('fit_bayesian_process_model',{'dataset_id':dataset['id'],'degree':1,'prior_precision':1,'noise_std':1})['record']
        result=research.operate('propose_model_experiments',{'model_id':bayes['id'],'candidates':[{'value':433.15,'unit':'K','cost':1}],'target':{'min':300,'max':350,'unit':'g'},'budget':1,'max_count':1})['result']
        self.assertAlmostEqual(result['candidates'][0]['value'],160)

    def test_recommendation_is_bounded_advice_and_exact_inversion(self):
        proposal = self.proposal()
        p = proposal['payload']
        self.assertEqual(p['status'],'proposed')
        self.assertAlmostEqual(p['proposed_value'],44)
        self.assertAlmostEqual(p['predicted_value'],91)
        self.assertTrue(p['advisory_only'])
        self.assertFalse(p['machine_write_enabled'])
        self.assertEqual(p['reasons'],[])

    def test_step_limit_blocks_without_clamping(self):
        p = self.proposal(target=99)['payload']
        self.assertEqual(p['status'],'blocked')
        self.assertAlmostEqual(p['proposed_value'],48)
        self.assertTrue(any('step' in reason for reason in p['reasons']))

    def test_extrapolation_blocks_without_clamping(self):
        p = self.proposal(target=123)['payload']
        self.assertEqual(p['status'],'blocked')
        self.assertAlmostEqual(p['proposed_value'],60)
        self.assertTrue(any('calibration domain' in reason for reason in p['reasons']))

    def test_target_units_are_converted(self):
        p = self.proposal(target=91000,target_unit='mg')['payload']
        self.assertEqual(p['status'],'proposed')
        self.assertAlmostEqual(p['proposed_value'],44)

    def test_dataset_rejects_repeated_cycle_readings(self):
        original = self.inspections[0]
        repeated = self.ledger.append('inspection',dict(original['payload']),original['parents'])
        with self.assertRaisesRegex(ValueError,'one inspection per cycle'):
            self.learning.record('dataset_snapshot',self.dataset_input(self.inspections+[repeated]))

    def test_dataset_rejects_censored_labels(self):
        bad = self.inspection(self.hold_order,3,42,87,qualifier='<')
        before = len(self.ledger.list())
        with self.assertRaisesRegex(ValueError,'Censored'):
            self.learning.record('dataset_snapshot',self.dataset_input(self.inspections+[bad]))
        self.assertEqual(len(self.ledger.list()),before)

    def test_dataset_rejects_failed_or_rejected_cycles(self):
        bad = self.inspection(self.hold_order,3,42,87,status='rejected')
        with self.assertRaisesRegex(ValueError,'completed cycles'):
            self.learning.record('dataset_snapshot',self.dataset_input(self.inspections+[bad]))

    def test_dataset_rejects_mixed_origins(self):
        order,_ = self.order('Physical lot',nature='physical')
        bad = self.inspection(order,1,42,87)
        with self.assertRaisesRegex(ValueError,'mix physical and synthetic'):
            self.learning.record('dataset_snapshot',self.dataset_input(self.inspections+[bad]))

    def test_dataset_rejects_origin_relabel(self):
        bad = self.inspection(self.hold_order,3,42,87,nature='physical')
        with self.assertRaisesRegex(ValueError,'origins differ'):
            self.learning.record('dataset_snapshot',self.dataset_input(self.inspections+[bad]))

    def test_dataset_rejects_method_mixture(self):
        bad = self.inspection(self.hold_order,3,42,87,method='another-method/1')
        with self.assertRaisesRegex(ValueError,'method revisions'):
            self.learning.record('dataset_snapshot',self.dataset_input(self.inspections+[bad]))

    def test_dataset_rejects_no_calibration_after_lot_split(self):
        with self.assertRaisesRegex(ValueError,'three calibration'):
            self.learning.record('dataset_snapshot',self.dataset_input(holdout=[self.train_lot['id'],self.hold_lot['id']]))

    def test_dataset_rejects_unrepresented_holdout_lot(self):
        _,lot = self.order('Not selected')
        with self.assertRaisesRegex(ValueError,'Every holdout lot'):
            self.learning.record('dataset_snapshot',self.dataset_input(holdout=[lot['id']]))

    def test_dataset_normalizes_feature_response_uncertainty_units(self):
        raw = [self.inspection(self.train_order,index,x,2*x+3,raw_units=True) for index,x in enumerate([30,40,50],10)]
        raw.append(self.inspection(self.hold_order,10,45,95,raw_units=True))
        dataset = self.learning.record('dataset_snapshot',self.dataset_input(raw))
        self.assertEqual(dataset['payload']['rows'][0]['x'],30)
        self.assertEqual(dataset['payload']['rows'][0]['y'],63)
        self.assertAlmostEqual(dataset['payload']['rows'][0]['uncertainty'],0.01)

    def test_envelope_requires_coherent_baseline_and_bounds(self):
        for overrides in ({'min':45},{'max':30},{'max_step':0},{'max_step':float('nan')}):
            with self.subTest(overrides=overrides),self.assertRaises(ValueError):
                self.envelope(**overrides)

    def test_another_work_order_envelope_cannot_authorize_change(self):
        envelope = self.envelope(work_order_id=self.hold_order['id'])
        p = self.proposal(envelope_id=envelope['id'])['payload']
        self.assertEqual(p['status'],'blocked')
        self.assertIn('Envelope belongs to another work order',p['reasons'])

    def test_synthetic_model_cannot_advise_physical_work_order(self):
        physical,_ = self.order('Physical',nature='physical')
        envelope = self.envelope(work_order_id=physical['id'])
        p = self.proposal(work_order_id=physical['id'],envelope_id=envelope['id'])['payload']
        self.assertEqual(p['status'],'blocked')
        self.assertIn('Model and work-order evidence origins differ',p['reasons'])

    def test_blocked_proposal_cannot_be_accepted(self):
        proposal = self.proposal(target=123)
        with self.assertRaisesRegex(ValueError,'blocked'):
            self.learning.record('change_disposition',{'proposal_id':proposal['id'],'decision':'accepted','actor':'Researcher','reason':'Test'})

    def test_acceptance_does_not_enable_hardware_and_persists_once(self):
        proposal = self.proposal()
        data = {'proposal_id':proposal['id'],'decision':'accepted','actor':'Researcher','reason':'Next planned trial'}
        disposition = self.learning.record('change_disposition',data)
        self.assertFalse(disposition['payload']['machine_write_enabled'])
        self.assertEqual(disposition['parents'],[proposal['id']])
        with self.assertRaisesRegex(ValueError,'already has a disposition'):
            Learning(self.ledger).record('change_disposition',dict(data,decision='rejected'))

    def test_concurrent_dispositions_preserve_one_decision(self):
        proposal = self.proposal()
        def decide(index):
            try:
                self.learning.record('change_disposition',{'proposal_id':proposal['id'],'decision':'accepted',
                    'actor':f'Actor{index}','reason':'Concurrent fixture'})
                return True
            except ValueError:
                return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            self.assertEqual(sum(executor.map(decide,range(4))),1)
        self.assertEqual(len(self.ledger.list('change_disposition')),1)

    def test_export_contains_original_cycle_and_lot_genealogy(self):
        proposal = self.proposal()
        package = self.ledger.package(proposal['id'])
        kinds = {record['kind'] for record in package['records']}
        self.assertTrue({'inspection','cycle','work_order','lot','dataset_snapshot','process_model','adjustment_envelope'} <= kinds)
        self.assertTrue(package['integrity']['valid'])

    def test_models_and_proposals_cannot_be_registered_directly(self):
        for kind in ('process_model','change_proposal'):
            with self.assertRaises(ValueError):
                self.learning.record(kind,{'status':'fitted'})

    def test_wrong_reference_kind_rejected(self):
        with self.assertRaises(ValueError):
            self.learning.operate('fit_process_model',{'dataset_id':self.recipe['id']})

    def test_caller_owned_data_and_dataset_snapshot_remain_immutable(self):
        request = self.dataset_input()
        dataset = self.learning.record('dataset_snapshot',request)
        request['name'] = 'Mutated'
        request['inspection_ids'].clear()
        stored = self.ledger.get(dataset['id'])['payload']
        self.assertEqual(stored['name'],'Analytical data')
        self.assertEqual(len(stored['inspection_ids']),5)


if __name__ == '__main__':
    unittest.main()
