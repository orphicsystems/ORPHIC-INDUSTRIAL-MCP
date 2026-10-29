"""Ordered multi-source bindings use the same durable DAG and result checks."""
from copy import deepcopy
from pathlib import Path
import tempfile
import time
import unittest

from polyforge.jobs import JobManager,TERMINAL
from polyforge.service import Service
from polyforge.workflows import Workflows


class CollectionBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'bindings.sqlite3')
        self.jobs=JobManager(self.s);self.w=Workflows(self.s,self.jobs)

    def tearDown(self):self.w.close();self.jobs.close();self.temp.cleanup()

    def nodes(self):
        return [{'id':'low','operation':'simulate_cure','input':{'temperature_c':130}},
            {'id':'high','operation':'simulate_cure','input':{'temperature_c':170}},
            {'id':'collect','operation':'propose_experiments','input':{'durations_s':[30],'budget':1},'depends_on':['low','high'],
             'bindings':{'temperatures_c':{'items':[{'node':'high','path':['result','inputs','temperature_c']},
                {'node':'low','path':['result','inputs','temperature_c']}]}}}]

    def wait(self,plan):
        r=self.w.submit(plan['id']);end=time.monotonic()+15
        while r['status'] not in TERMINAL:
            self.assertLess(time.monotonic(),end);time.sleep(.02);r=self.w.get(r['id'])
        return r

    def test_ordered_collection_is_used_as_the_actual_candidate_grid(self):
        p=self.w.compile({'name':'Collect exact producer outputs','nodes':self.nodes()});r=self.wait(p)
        self.assertEqual(r['status'],'succeeded',r)
        output=self.s.ledger.get(r['nodes']['collect']['result_record_id'])
        self.assertEqual([c['temperature_c'] for c in output['payload']['candidates']],[170,130])
        job=self.jobs.get(r['nodes']['collect']['job_id']);self.assertEqual(job['input']['temperatures_c'],[170,130])
        ancestors={v['id'] for v in self.s.ledger.package(r['latest_event_id'])['records']}
        self.assertTrue({r['nodes'][key]['result_record_id'] for key in ('low','high','collect')}<=ancestors)

    def test_every_collected_producer_must_be_an_explicit_dependency(self):
        nodes=self.nodes();nodes[-1]['depends_on']=['low']
        with self.assertRaisesRegex(ValueError,'declared dependency'):self.w.compile({'name':'No implicit producer','nodes':nodes})

    def test_empty_oversized_nested_or_malformed_collections_are_rejected(self):
        for binding in ({'items':[]},{'items':[{'node':'low','path':['result']}]*17},
            {'items':[{'items':[{'node':'low','path':['result']}]}]},
            {'items':[{'node':'low','path':[-1]}]},{'items':[{'node':'low','path':[True]}]},
            {'items':[{'node':'low','path':[]}]},{'items':[{'node':'low','path':['result'],'execute':'anything'}]},
            {'items':[{'node':'low','path':['result']}],'node':'low'}):
            nodes=self.nodes();nodes[-1]['bindings']['temperatures_c']=binding
            with self.subTest(binding=binding),self.assertRaises(ValueError):self.w.compile({'name':'Bad collection','nodes':nodes})

    def test_missing_collected_path_fails_without_running_the_consumer(self):
        nodes=self.nodes();nodes[-1]['bindings']['temperatures_c']['items'][1]['path']=['result','not_present']
        run=self.wait(self.w.compile({'name':'Unresolvable producer value','nodes':nodes}))
        self.assertEqual(run['status'],'failed');self.assertEqual(run['nodes']['collect']['status'],'failed')
        self.assertEqual(len(self.s.ledger.list('proposal')),0);self.assertEqual(len(self.s.ledger.list('simulation')),2)

    def program(self):
        source=self.s.record('source',{'title':'Synthetic binding contract','content':'Toy numerical grid only','origin':'local','nature':'synthetic','permitted_uses':['research']})
        material=self.s.record('material',{'name':'Toy binding material','family':'silicone.addition_cure','nature':'synthetic'})
        stages=[]
        for node in self.nodes():
            n=deepcopy(node);n['kind']='operation';n['name']=n['id'];n['criteria']=[]
            for binding in n.get('bindings',{}).values():
                for port in binding['items']:port['stage']=port.pop('node')
            stages.append(n)
        return {'name':'Bounded collected program','objective':'Collect exact producer values into the candidate grid','material_ids':[material['id']],
            'source_ids':[source['id']],'stages':stages}

    def test_program_lowering_preserves_list_order_and_each_result_check(self):
        p=self.s.record('computational_program',self.program());compiled=self.s.operate('compile_computational_program',{'program_id':p['id']})['result']
        self.assertEqual(compiled['status'],'ready',compiled['diagnostics']);run=self.wait(self.s.ledger.get(compiled['workflow_plan_id']))
        self.assertEqual(run['status'],'succeeded',run);self.assertEqual(len(run['nodes']),6)
        checks=self.s.ledger.list('program_result_check');self.assertEqual(len(checks),3);self.assertTrue(all(r['payload']['status']=='passed' for r in checks))
        proposal=self.s.ledger.list('proposal')[-1]['payload'];self.assertEqual([c['temperature_c'] for c in proposal['candidates']],[170,130])

    def test_program_collection_does_not_override_literal_inputs_or_hide_dependencies(self):
        data=self.program();data['stages'][-1]['input']['temperatures_c']=[100]
        with self.assertRaisesRegex(ValueError,'distinct missing'):self.s.record('computational_program',data)
        data=self.program();data['stages'][-1]['depends_on']=['low']
        p=self.s.record('computational_program',data);c=self.s.operate('compile_computational_program',{'program_id':p['id']})['result']
        self.assertEqual(c['status'],'blocked');self.assertIsNone(c['workflow_plan_id'])


if __name__=='__main__':unittest.main()
