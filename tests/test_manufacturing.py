"""Manufacturing lineage and descriptive cycle behavior through persistent records."""
from concurrent.futures import ThreadPoolExecutor
import tempfile
import unittest
from pathlib import Path

from polyforge.ledger import Ledger
from polyforge.manufacturing import Manufacturing, convert_value
from polyforge.manufacturing_demo import seed_manufacturing
from polyforge.service import Service


class ManufacturingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.service=Service(Path(self.temp.name)/'ledger.sqlite3')
        self.m=Manufacturing(self.service.ledger)
        self.ids=seed_manufacturing(self.service)

    def tearDown(self):
        self.temp.cleanup()

    def order(self):
        return self.service.ledger.get(self.ids['work_order_ids'][0])

    def new_cycle(self, number=9, **overrides):
        data={'work_order_id':self.ids['work_order_ids'][0], 'cycle_number':number,
              'started_at':'2026-10-28T12:00:00+00:00','actuals':{'pack_pressure':{'value':450,'unit':'bar'}},
              'status':'completed','nature':'synthetic','capture_channel':'synthetic_generator'}
        data.update(overrides)
        return self.m.record('cycle',data)

    def test_demo_is_idempotent_and_all_observations_are_synthetic(self):
        count=len(self.service.ledger.list())
        second=seed_manufacturing(self.service)
        self.assertFalse(second['created'])
        self.assertEqual(second['assembly_id'],self.ids['assembly_id'])
        self.assertEqual(len(self.service.ledger.list()),count)
        self.assertEqual(len(self.ids['work_order_ids']),3)
        self.assertEqual(len(self.ids['cycle_ids']),24)
        self.assertTrue(all(r['payload']['nature']=='synthetic' for r in self.service.ledger.list('cycle')))
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_analysis_keeps_rejects_missing_signals_and_actual_deltas(self):
        result=self.m.operate('analyze_cycles',{'work_order_id':self.ids['work_order_ids'][1]})
        data=result['result']
        self.assertEqual(data['cycle_count'],8)
        self.assertEqual(data['rejected_count'],1)
        self.assertEqual(data['missing_parameter_count'],1)
        self.assertEqual(data['parameters']['pack_pressure']['min'],30)
        self.assertEqual(next(d for d in data['cycles'][0]['deviations'] if d['parameter']=='pack_pressure')['delta'],-15)
        self.assertEqual(data['cycles'][3]['missing_parameters'],['melt_temperature'])
        self.assertEqual(data['qualification'],'NOT_QUALIFIED_SYNTHETIC_ONLY')
        package=self.service.ledger.package(result['record']['id'])
        keys={r['id'] for r in package['records']}
        self.assertIn(self.ids['machine_id'],keys)
        self.assertIn(self.ids['assembly_id'],keys)

    def test_compatible_units_are_converted_for_recipe_comparison(self):
        cycle=self.new_cycle()
        result=self.m.operate('analyze_cycles',{'work_order_id':self.ids['work_order_ids'][0]})['result']
        row=next(r for r in result['cycles'] if r['cycle_id']==cycle['id'])
        self.assertAlmostEqual(next(d for d in row['deviations'] if d['parameter']=='pack_pressure')['delta'],0)
        self.assertEqual(set(row['missing_parameters']),{'melt_temperature','cycle_time'})

    def test_duplicate_cycle_key_rejected_atomically(self):
        before=len(self.service.ledger.list('cycle'))
        def attempt(_):
            try:
                return self.new_cycle(number=9)['id']
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses=list(pool.map(attempt,range(2)))
        self.assertEqual(sum(r is not None for r in responses),1)
        self.assertEqual(len(self.service.ledger.list('cycle')),before+1)

    def test_wrong_record_kind_reference_rejected_without_append(self):
        before=len(self.service.ledger.list())
        with self.assertRaisesRegex(ValueError,'work_order'):
            self.new_cycle(work_order_id=self.ids['machine_id'])
        self.assertEqual(len(self.service.ledger.list()),before)

    def test_synthetic_cycle_cannot_become_physical(self):
        with self.assertRaises(ValueError):
            self.new_cycle(nature='physical',capture_channel='instrument')
        with self.assertRaises(ValueError):
            self.new_cycle(capture_channel='instrument')

    def test_physical_order_cannot_use_synthetic_machine_or_lot(self):
        data=dict(self.order()['payload'],name='Attempt physical',nature='physical')
        with self.assertRaisesRegex(ValueError,'Synthetic'):
            self.m.record('work_order',data)

    def test_inspection_cannot_change_evidence_origin(self):
        with self.assertRaises(ValueError):
            self.m.record('inspection',{'cycle_id':self.ids['cycle_ids'][0],'property':'part_mass','value':12,'unit':'g',
                'uncertainty':.1,'method_revision':'weigh/1','qualifier':'=','nature':'physical'})

    def test_censored_inspection_is_retained_as_bound(self):
        record=self.m.record('inspection',{'cycle_id':self.ids['cycle_ids'][0],'property':'part_mass','value':12,'unit':'g',
            'uncertainty':.1,'method_revision':'weigh/1','qualifier':'<','nature':'synthetic'})
        self.assertEqual(record['payload']['value'],12)
        self.assertEqual(record['payload']['qualifier'],'<')

    def test_recorded_machine_has_no_write_capability(self):
        machine=self.service.ledger.get(self.ids['machine_id'])['payload']
        self.assertFalse(machine['writes_enabled'])
        self.assertEqual(machine['connection_status'],'not_connected')
        with self.assertRaises(ValueError):
            self.m.record('machine',dict(machine,name='Attempt control',writes_enabled=True))
        with self.assertRaises(ValueError):
            self.m.record('machine',dict(machine,name='Attempt interface',interfaces=[{'protocol':'opc_ua','mode':'write'}]))

    def test_process_is_not_inferred_between_injection_and_lsr(self):
        with self.assertRaises(ValueError):
            self.m.record('tool',{'name':'Wrong process','part_id':self.ids['part_id'],'cavity_count':1,'process':'lsr_moulding'})
        seal_tool=self.m.record('tool',{'name':'Seal tool','part_id':self.ids['part_ids'][1],'cavity_count':1,'process':'lsr_moulding'})
        with self.assertRaises(ValueError):
            self.m.record('recipe',{'name':'Unsupported LSR','machine_id':self.ids['machine_id'],'tool_id':seal_tool['id'],
                'parameters':{'cycle_time':{'value':30,'unit':'s'}}})

    def test_wrong_grade_or_recipe_context_rejected(self):
        other=self.service.record('material',{'name':'Other material','family':'thermoplastic'})
        grade=self.service.record('grade',{'name':'Other grade','material_id':other['id'],'supplier':'Fictional','specification_revision':'1'})
        lot=self.service.record('lot',{'name':'Other lot','grade_id':grade['id']})
        data=dict(self.order()['payload'],lot_id=lot['id'],name='Wrong lot')
        with self.assertRaises(ValueError):
            self.m.record('work_order',data)

    def test_missing_actual_values_remain_missing(self):
        self.new_cycle(actuals={})
        result=self.m.operate('analyze_cycles',{'work_order_id':self.ids['work_order_ids'][0]})['result']
        self.assertEqual(result['cycles'][-1]['deviations'],[])
        self.assertEqual(len(result['cycles'][-1]['missing_parameters']),3)

    def test_nonfinite_values_and_incompatible_units_rejected(self):
        for value in [float('nan'),float('inf'),True]:
            with self.assertRaises(ValueError):
                self.new_cycle(actuals={'pack_pressure':{'value':value,'unit':'MPa'}})
        with self.assertRaises(ValueError):
            self.new_cycle(actuals={'pack_pressure':{'value':40,'unit':'g'}})
        with self.assertRaises(ValueError):
            self.new_cycle(started_at='2026-10-28T12:00:00')

    def test_new_ledger_instance_restores_assembly_genealogy(self):
        reopened=Ledger(self.service.ledger.path)
        package=reopened.package(self.ids['inspection_ids'][0])
        self.assertIn(self.ids['assembly_id'],{r['id'] for r in package['records']})
        self.assertTrue(package['integrity']['valid'])
        self.assertEqual(self.m.state()['summary']['cycles'],24)

    def test_temperature_and_unit_conversions(self):
        self.assertAlmostEqual(convert_value(230,'C','K'),503.15)
        self.assertEqual(convert_value(1,'kg','g'),1000)
        self.assertEqual(convert_value(450,'bar','MPa'),45)
        with self.assertRaises(ValueError):
            convert_value(-1,'K','C')
