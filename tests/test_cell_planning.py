"""Calendar proposals preserve paid work and declared whole-interval capacity."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from polyforge.cell_planning import CellPlanning, FLAGS, KINDS, OPERATIONS
from polyforge.service import Service


def at(hour, minute=0):
    return f'2026-11-02T{hour:02d}:{minute:02d}:00+00:00'


class CellPlanningTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.s=Service(Path(self.temp.name)/'cell.sqlite3')
        self.p=CellPlanning(self.s)
        self.source=self.s.record('source',{'title':'Fictional small-shop calendars',
            'origin':'local','nature':'synthetic','permitted_uses':['research'],
            'content':'Declared software fixtures only; no employees, customer orders or real capacity asserted.'})
        self.material=self.s.record('material',{'name':'Fixture outdoor resin','family':'thermoplastic','nature':'synthetic'})
        grade=self.s.record('grade',{'name':'Fixture grade','material_id':self.material['id'],'nature':'synthetic',
                                    'supplier':'Fixture','specification_revision':'fixture/1'})
        self.definition=self.s.record('material_definition',{'name':'Fixture formulation context',
            'material_id':self.material['id'],'grade_id':grade['id'],'source_ids':[self.source['id']]})
        part=self.s.record('part',{'name':'Fixture housing','grade_id':grade['id'],'family':'thermoplastic','process':'injection_moulding'})
        assembly=self.s.record('assembly',{'name':'Fixture assembly','application_profile':'fixture',
            'components':[{'part_id':part['id'],'quantity':1}]})
        tool=self.s.record('tool',{'name':'Fixture tool','part_id':part['id'],'process':'injection_moulding','cavity_count':1})
        lot=self.s.record('lot',{'name':'Fixture lot','grade_id':grade['id'],'nature':'synthetic'})
        self.machines=[];self.orders=[]
        for index in range(2):
            machine=self.s.record('machine',{'name':f'Fixture residual press {index}','manufacturer':'Fixture',
                'model':'Fixture','controller_revision':'fixture/1','nature':'synthetic',
                'processes':['injection_moulding'],'interfaces':[]})
            recipe=self.s.record('recipe',{'name':'Fixture recipe','machine_id':machine['id'],'tool_id':tool['id'],
                'parameters':{'pack_pressure':{'value':45,'unit':'MPa'}}})
            order=self.s.record('work_order',{'name':'Fixture declared paid order','assembly_id':assembly['id'],
                'part_id':part['id'],'machine_id':machine['id'],'tool_id':tool['id'],'recipe_id':recipe['id'],
                'lot_id':lot['id'],'target_quantity':1,'nature':'synthetic'})
            self.machines.append(machine);self.orders.append(order)
        self.press=[self.resource('machine',machine_id=machine['id']) for machine in self.machines]
        self.staff=self.resource('staff_pool',capacity=2)

    def resource(self, kind, **changes):
        data={'name':'Declared '+kind,'resource_type':kind,'capacity':1 if kind=='machine' else 2,
              'availability':[{'start':at(8),'end':at(16)}],'source_ids':[self.source['id']]}
        data.update(changes)
        return self.p.record('cell_resource',data)

    def task(self, category='development', minutes=60, machine=0, staff=None, **changes):
        staff=self.staff if staff is None else staff
        requirements=[{'resource_id':self.press[machine]['id'],'units':1},{'resource_id':staff['id'],'units':1}]
        data={'name':'Declared '+category,'category':category,'resource_requirements':requirements,
              'duration_minutes':minutes,'earliest_start':at(8),'deadline':at(16),'depends_on_ids':[],
              'source_ids':[self.source['id']]}
        data['work_order_id' if category=='paid_production' else 'definition_id']=self.orders[machine]['id'] if category=='paid_production' else self.definition['id']
        data.update(changes)
        return self.p.record('cell_task',data)

    def commitment(self, task, start, end):
        return {'task_id':task['id'],'start':start,'end':end,'source_id':self.source['id']}

    def plan(self, tasks, resources=None, commitments=None, **changes):
        data={'resource_ids':[r['id'] for r in (resources or [*self.press,self.staff])],
              'task_ids':[task['id'] for task in tasks],'as_of':at(8),'horizon_end':at(16),
              'protected_commitments':commitments or []}
        data.update(changes)
        return self.p.operate('plan_cell_capacity',data)

    def test_fully_occupied_paid_interval_defers_material_research(self):
        paid=self.task('paid_production',480)
        research=self.task(minutes=60)
        result=self.plan([research,paid],commitments=[self.commitment(paid,at(8),at(16))])['result']
        self.assertEqual([row['task_id'] for row in result['scheduled']],[paid['id']])
        self.assertEqual(result['scheduled'][0]['start'],at(8))
        self.assertEqual(result['unplanned'][0]['task_id'],research['id'])
        self.assertEqual(result['protected_commitment_count'],1)
        self.assertTrue(result['protected_commitments_preserved'])

    def test_uncommitted_paid_tasks_get_capacity_before_standalone_development(self):
        research=self.task(minutes=60,deadline=at(9))
        paid=self.task('paid_production',120,deadline=at(10))
        result=self.plan([research,paid])['result']
        self.assertEqual(result['scheduled'][0]['task_id'],paid['id'])
        self.assertEqual(result['scheduled'][0]['end'],at(10))
        self.assertEqual(result['unplanned'][0]['task_id'],research['id'])

    def test_one_declared_operator_prevents_two_press_oversubscription(self):
        one=self.resource('staff_pool',capacity=1)
        tasks=[self.task(machine=i,staff=one,deadline=at(10)) for i in range(2)]
        result=self.plan(tasks,resources=[*self.press,one])['result']
        self.assertEqual(result['scheduled_count'],2)
        intervals=sorted((row['start'],row['end']) for row in result['scheduled'])
        self.assertEqual(intervals,[(at(8),at(9)),(at(9),at(10))])

    def test_capacity_is_checked_inside_the_interval_not_only_at_start(self):
        requirements=[{'resource_id':self.press[0]['id'],'units':1},{'resource_id':self.staff['id'],'units':2}]
        paid=self.task('paid_production',60,resource_requirements=requirements)
        research=self.task(machine=1,minutes=120,deadline=at(12))
        result=self.plan([research,paid],commitments=[self.commitment(paid,at(9),at(10))])['result']
        proposed=next(row for row in result['scheduled'] if row['task_id']==research['id'])
        self.assertEqual((proposed['start'],proposed['end']),(at(10),at(12)))

    def test_declared_units_and_staff_limits_remain_explicit(self):
        requirements=[{'resource_id':self.press[0]['id'],'units':1},{'resource_id':self.staff['id'],'units':3}]
        task=self.task(resource_requirements=requirements)
        result=self.plan([task])['result']
        self.assertEqual(result['scheduled_count'],0)
        self.assertIn('required_units_exceed_capacity',result['unplanned'][0]['reasons'])
        with self.assertRaises(ValueError):self.resource('staff_pool',capacity=6)
        with self.assertRaises(ValueError):self.resource('staff_pool',capacity=True)

    def test_availability_gaps_cannot_be_spent_as_one_contiguous_task(self):
        press=self.resource('machine',machine_id=self.machines[0]['id'],availability=[
            {'start':at(8),'end':at(9)},{'start':at(10),'end':at(11)}])
        task=self.task(minutes=120,resource_requirements=[{'resource_id':press['id'],'units':1},{'resource_id':self.staff['id'],'units':1}])
        result=self.plan([task],resources=[press,self.staff])['result']
        self.assertEqual(result['scheduled_count'],0)
        self.assertIn('no_feasible_contiguous_window',result['unplanned'][0]['reasons'])

    def test_dependencies_finish_before_the_next_task_and_paid_priority_flows_back(self):
        prep=self.task(category='cnc_tooling',minutes=30,machine=1)
        paid=self.task('paid_production',60,depends_on_ids=[prep['id']],deadline=at(10))
        result=self.plan([paid,prep])['result']
        by_id={row['task_id']:row for row in result['scheduled']}
        self.assertEqual(by_id[prep['id']]['end'],at(8,30))
        self.assertEqual(by_id[paid['id']]['start'],at(8,30))
        self.assertEqual(by_id[paid['id']]['scope']['work_order_id'],self.orders[0]['id'])
        self.assertEqual(by_id[prep['id']]['scope']['definition_id'],self.definition['id'])

    def test_unselected_dependency_is_unknown_not_assumed_complete(self):
        prep=self.task(minutes=30)
        task=self.task(machine=1,depends_on_ids=[prep['id']])
        result=self.plan([task])['result']
        self.assertEqual(result['scheduled_count'],0)
        self.assertIn('dependency_not_selected_completion_unknown',result['unplanned'][0]['reasons'])

    def test_overlapping_protected_commitments_are_rejected_atomically(self):
        first=self.task('paid_production',120)
        second=self.task('paid_production',60)
        before=self.s.ledger.list()
        with self.assertRaisesRegex(ValueError,'Protected.*capacity conflict'):
            self.plan([first,second],commitments=[self.commitment(first,at(8),at(10)),self.commitment(second,at(9),at(10))])
        self.assertEqual(self.s.ledger.list(),before)

    def test_impossible_protected_duration_deadline_and_sources_do_not_create_partial_plan(self):
        paid=self.task('paid_production',60,deadline=at(10))
        for commitment in (self.commitment(paid,at(8),at(10)),self.commitment(paid,at(10),at(11)),
                           dict(self.commitment(paid,at(8),at(9)),source_id=self.definition['id'])):
            before=len(self.s.ledger.list())
            with self.assertRaises(ValueError):self.plan([paid],commitments=[commitment])
            self.assertEqual(len(self.s.ledger.list()),before)

    def test_protected_prerequisites_are_placed_or_the_whole_plan_is_rejected(self):
        prep=self.task(minutes=30,machine=1)
        paid=self.task('paid_production',60,depends_on_ids=[prep['id']])
        result=self.plan([paid,prep],commitments=[self.commitment(paid,at(10),at(11))])['result']
        self.assertEqual(result['scheduled_count'],2)
        before=len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError,'prerequisite'):
            self.plan([paid,prep],commitments=[self.commitment(paid,at(8),at(9))])
        self.assertEqual(len(self.s.ledger.list()),before)

    def test_unknown_calendars_staff_capacity_and_omitted_attendance_are_retained(self):
        unknown=self.resource('staff_pool',capacity=None,availability=None)
        task=self.task(staff=unknown)
        result=self.plan([task],resources=[*self.press,unknown])['result']
        self.assertEqual(result['unknowns'],[{'resource_id':unknown['id'],'fields':['capacity','availability']}])
        self.assertIn('capacity_unreported',result['unplanned'][0]['reasons'])
        unattended=self.task(resource_requirements=[{'resource_id':self.press[0]['id'],'units':1}])
        result=self.plan([unattended])['result']
        self.assertIn('staff_requirement_unreported',result['unplanned'][0]['reasons'])
        no_machine=self.task('paid_production',resource_requirements=[{'resource_id':self.staff['id'],'units':1}])
        result=self.plan([no_machine])['result']
        self.assertIn('machine_requirement_unreported',result['unplanned'][0]['reasons'])

    def test_resource_aliases_cannot_double_count_machine_or_people(self):
        alias=self.resource('machine',machine_id=self.machines[0]['id'])
        task=self.task()
        with self.assertRaisesRegex(ValueError,'duplicate an exact machine'):
            self.plan([task],resources=[*self.press,alias,self.staff])
        extra_people=self.resource('staff_pool',capacity=5)
        with self.assertRaisesRegex(ValueError,'aggregate staff pool'):
            self.plan([task],resources=[*self.press,self.staff,extra_people])

    def test_exact_paid_scope_and_inherited_source_rights_are_enforced(self):
        with self.assertRaisesRegex(ValueError,'work-order machine'):
            self.task('paid_production',resource_requirements=[{'resource_id':self.press[1]['id'],'units':1},{'resource_id':self.staff['id'],'units':1}])
        task=self.task()
        before=len(self.s.ledger.list())
        with self.assertRaisesRegex(ValueError,'permit'):self.plan([task],purpose='commercial')
        self.assertEqual(len(self.s.ledger.list()),before)
        result=self.plan([task])['record']
        ancestors={record['id'] for record in self.s.ledger.package(result['id'])['records']}
        self.assertTrue({self.source['id'],self.definition['id'],self.material['id'],self.staff['id']}<=ancestors)

    def test_asof_timezone_and_in_progress_paid_commitment_have_explicit_meaning(self):
        self.press[0]=self.resource('machine',machine_id=self.machines[0]['id'],availability=[{'start':at(7),'end':at(16)}])
        self.staff=self.resource('staff_pool',capacity=2,availability=[{'start':at(7),'end':at(16)}])
        paid=self.task('paid_production',120,earliest_start=at(7),deadline=at(10))
        result=self.plan([paid],commitments=[self.commitment(paid,at(7),at(9))],as_of='2026-11-02T03:00:00-05:00')['result']
        self.assertEqual(result['as_of'],at(8))
        self.assertEqual(result['scheduled'][0]['start'],at(7))
        self.assertFalse(result['calendar_freshness_established'])
        expired=self.task(minutes=30,earliest_start=at(6),deadline=at(7))
        result=self.plan([expired])['result']
        self.assertIn('deadline_passed',result['unplanned'][0]['reasons'])

    def test_plan_is_deterministic_and_does_not_mutate_orders_or_dispatch(self):
        tasks=[self.task(machine=0),self.task(machine=1)]
        original=deepcopy(self.s.ledger.get(self.orders[0]['id']))
        first=self.plan(tasks)['result']
        second=self.plan(list(reversed(tasks)),resources=[self.staff,*reversed(self.press)])['result']
        self.assertEqual(first['scheduled'],second['scheduled'])
        self.assertEqual(first['status'],'proposed_no_commitment')
        for key in FLAGS:self.assertIs(first[key],False)
        self.assertEqual(self.s.ledger.get(self.orders[0]['id']),original)
        before=len(self.s.ledger.list())
        state=self.p.state()
        self.assertEqual(len(self.s.ledger.list()),before)
        self.assertEqual(len(state['collections']['cell_capacity_plan']),2)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_bounded_inputs_schema_and_explicit_timezone_are_required(self):
        task=self.task()
        for changes in ({'as_of':'2026-11-02T08:00:00'},{'horizon_end':'2026-12-04T08:00:00+00:00'},
                        {'task_ids':[task['id']]*65},{'resource_ids':[self.press[0]['id']]*17},{'purchase':True}):
            with self.assertRaises(ValueError):self.plan([task],**changes)
        with self.assertRaises(ValueError):self.resource('staff_pool',availability=[{'start':at(9),'end':at(8)}])
        self.assertEqual(KINDS,{'cell_resource','cell_task'})
        self.assertEqual(OPERATIONS,{'plan_cell_capacity'})

    def test_cycle_in_legacy_task_input_is_rejected_without_partial_plan(self):
        first=self.task()
        second=self.task(machine=1,depends_on_ids=[first['id']])
        original_ref=self.p.ref
        def legacy_ref(key, kind=None):
            record=deepcopy(original_ref(key,kind))
            if key==first['id']:
                record['payload']['depends_on_ids']=[second['id']]
            return record
        before=self.s.ledger.list()
        with patch.object(self.p,'ref',side_effect=legacy_ref),self.assertRaisesRegex(ValueError,'dependency cycle'):
            self.plan([first,second])
        self.assertEqual(self.s.ledger.list(),before)


if __name__=='__main__':unittest.main()
