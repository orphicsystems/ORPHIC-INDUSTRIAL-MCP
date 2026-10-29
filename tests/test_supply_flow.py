"""Analytical throughput, min-cut and numerical-boundary checks."""
from copy import deepcopy
from decimal import Decimal
import json
import math
import unittest

from polyforge.supply_flow import analyze_flow


def node(identity, supply=0, capacity=100):
    return {'id':identity,'supply':supply,'capacity':capacity}


def edge(identity, origin, target, capacity):
    return {'id':identity,'from':origin,'to':target,'capacity':capacity}


class SupplyFlowTests(unittest.TestCase):
    def diamond(self):
        return [node('s',10),node('a'),node('b'),node('d')], [edge('sa','s','a',6),edge('ad','a','d',6),edge('sb','s','b',4),edge('bd','b','d',4)]

    def test_diamond_has_known_throughput_and_supplier_cut(self):
        nodes,edges=self.diamond();result=analyze_flow(nodes,edges,destination='d')
        self.assertEqual(result['max_flow'],10)
        self.assertEqual(result['edge_flows'],{'sa':6,'ad':6,'sb':4,'bd':4})
        self.assertEqual(result['supplier_flows'],{'s':10})
        self.assertEqual(result['min_cut']['supplier_ids'],['s'])
        self.assertEqual(result['min_cut']['capacity'],10)
        self.assertEqual(result['topology_affected_nodes'],[])
        json.dumps(result,allow_nan=False)

    def test_shared_hub_capacity_is_not_bypassed_by_multiple_inputs(self):
        nodes=[node('s1',8),node('s2',8),node('hub',capacity=5),node('d')]
        edges=[edge('one','s1','hub',8),edge('two','s2','hub',8),edge('out','hub','d',20)]
        result=analyze_flow(nodes,edges,destination='d')
        self.assertEqual(result['max_flow'],5)
        self.assertEqual(result['node_flows']['hub'],5)
        self.assertEqual(result['min_cut']['node_ids'],['hub'])
        self.assertIn('hub',result['reachable_node_inputs'])
        self.assertNotIn('hub',result['reachable_nodes'])
        failed=analyze_flow(nodes,edges,destination='d',blocked_nodes=['hub'])
        self.assertEqual(failed['max_flow'],0)
        self.assertEqual(failed['min_cut']['node_ids'],['hub'])
        self.assertEqual(failed['topology_affected_nodes'],['d','hub'])

    def test_parallel_and_antiparallel_connections_retain_individual_flows(self):
        nodes=[node('s',10),node('a'),node('d')]
        edges=[edge('parallel1','s','a',3),edge('parallel2','s','a',4),edge('back','a','s',8),edge('ad','a','d',9)]
        result=analyze_flow(nodes,edges,destination='d')
        self.assertEqual(result['max_flow'],7)
        self.assertEqual(result['edge_flows']['parallel1'],3)
        self.assertEqual(result['edge_flows']['parallel2'],4)
        self.assertEqual(result['edge_flows']['back'],0)
        self.assertEqual(set(result['min_cut']['edge_ids']),{'parallel1','parallel2'})

    def test_destination_capacity_and_local_supply_are_constrained(self):
        result=analyze_flow([node('s',10),node('d',2,4)],[edge('sd','s','d',10)],destination='d')
        self.assertEqual(result['max_flow'],4)
        self.assertEqual(result['node_flows']['d'],4)
        self.assertEqual(result['min_cut']['node_ids'],['d'])
        self.assertEqual(sum(result['supplier_flows'].values()),4)
        local=analyze_flow([node('d',10,3)],[],destination='d')
        self.assertEqual(local['max_flow'],3)

    def test_node_factor_reduces_both_supply_and_throughput(self):
        nodes,edges=self.diamond()
        result=analyze_flow(nodes,edges,destination='d',node_factors={'s':.25})
        self.assertEqual(result['max_flow'],2.5)
        nodes[0]['capacity']=8
        result=analyze_flow(nodes,edges,destination='d',node_factors={'s':.25})
        self.assertEqual(result['max_flow'],2)
        self.assertEqual(result['min_cut']['node_ids'],['s'])

    def test_edge_reduction_blocking_and_alternate_branch(self):
        nodes,edges=self.diamond()
        result=analyze_flow(nodes,edges,destination='d',edge_factors={'ad':.5})
        self.assertEqual(result['max_flow'],7)
        blocked=analyze_flow(nodes,edges,destination='d',blocked_edges=['ad'])
        self.assertEqual(blocked['max_flow'],4)
        self.assertEqual(blocked['edge_flows']['ad'],0)
        self.assertEqual(blocked['topology_affected_nodes'],['a','d'])
        both=analyze_flow(nodes,edges,destination='d',blocked_edges=['ad'],edge_factors={'ad':.5})
        self.assertEqual(both['max_flow'],4)

    def test_cycle_and_self_connection_do_not_create_flow(self):
        nodes=[node('s',7),node('a'),node('b'),node('d')]
        edges=[edge('sa','s','a',7),edge('ab','a','b',7),edge('ba','b','a',9),edge('bb','b','b',10),edge('bd','b','d',3)]
        result=analyze_flow(nodes,edges,destination='d')
        self.assertEqual(result['max_flow'],3)
        self.assertEqual(result['edge_flows']['ba'],0)
        self.assertEqual(result['edge_flows']['bb'],0)

    def test_flow_conservation_across_two_suppliers(self):
        nodes=[node('x',6),node('y',4),node('a',capacity=8),node('b'),node('d')]
        edges=[edge('xa','x','a',6),edge('ya','y','a',4),edge('ab','a','b',8),edge('bd','b','d',7),edge('ad','a','d',1)]
        result=analyze_flow(nodes,edges,destination='d')
        self.assertEqual(result['max_flow'],8)
        incoming={n['id']:result['supplier_flows'].get(n['id'],0) for n in nodes}
        outgoing={n['id']:0 for n in nodes}
        for e in edges:
            incoming[e['to']]+=result['edge_flows'][e['id']]
            outgoing[e['from']]+=result['edge_flows'][e['id']]
        for n in nodes:
            if n['id']=='d':self.assertEqual(incoming['d']-outgoing['d'],8)
            else:self.assertEqual(incoming[n['id']],outgoing[n['id']])
            self.assertLessEqual(result['node_flows'][n['id']],n['capacity'])
        self.assertEqual(Decimal(result['exact']['max_flow']),Decimal(result['exact']['min_cut_capacity']))

    def test_decimal_and_tiny_capacities_have_no_epsilon_cutoff(self):
        result=analyze_flow([node('s',1),node('d')],[edge('one','s','d',.1),edge('two','s','d',.2)],destination='d')
        self.assertEqual(result['max_flow'],.3)
        self.assertEqual(Decimal(result['exact']['max_flow']),Decimal('.3'))
        tiny=analyze_flow([node('s',1e-300,1e-300),node('d',capacity=1e-300)],[edge('tiny','s','d',1e-300)],destination='d')
        self.assertEqual(tiny['max_flow'],1e-300)
        self.assertEqual(tiny['edge_flows']['tiny'],1e-300)

    def test_tiny_increment_is_retained_in_exact_aggregate(self):
        tiny=5e-324
        result=analyze_flow([node('s',2),node('d',capacity=2)],[edge('large','s','d',1),edge('tiny','s','d',tiny)],destination='d')
        self.assertEqual(result['max_flow'],1)
        self.assertEqual(result['edge_flows']['tiny'],tiny)
        self.assertGreater(Decimal(result['exact']['max_flow']),Decimal(1))
        self.assertEqual(Decimal(result['exact']['max_flow'])-Decimal(1),Decimal(str(tiny)))

    def test_underflowing_positive_projection_is_an_error(self):
        with self.assertRaisesRegex(ValueError,'underflows'):
            analyze_flow([node('s',1e-300,1e-300),node('d',capacity=1e-300)],
                         [edge('tiny','s','d',1e-300)],destination='d',edge_factors={'tiny':1e-300})

    def test_zero_supply_or_disconnected_network_is_zero_not_fabricated_capacity(self):
        result=analyze_flow([node('s',0),node('d')],[edge('route','s','d',100)],destination='d')
        self.assertEqual(result['max_flow'],0);self.assertEqual(result['supplier_flows'],{})
        isolated=analyze_flow([node('s',5),node('d')],[],destination='d')
        self.assertEqual(isolated['max_flow'],0);self.assertEqual(isolated['edge_flows'],{})
        self.assertEqual(isolated['reachable_nodes'],['s'])

    def test_invalid_numeric_fields_are_rejected_without_mutating_inputs(self):
        nodes,edges=self.diamond();snapshot=deepcopy((nodes,edges))
        for bad in (None,True,-1,float('nan'),float('inf'),1e16,'10'):
            changed=deepcopy(nodes);changed[0]['supply']=bad
            with self.subTest(bad=bad),self.assertRaises(ValueError):analyze_flow(changed,edges,destination='d')
        self.assertEqual((nodes,edges),snapshot)
        with self.assertRaises(ValueError):analyze_flow([{'id':'s','capacity':2}],[],destination='s')
        with self.assertRaises(ValueError):analyze_flow([{'id':'s','supply':2}],[],destination='s')

    def test_invalid_identifiers_duplicates_and_endpoints_are_rejected(self):
        nodes,edges=self.diamond()
        for changed_nodes,changed_edges,destination in [(nodes+[nodes[0]],edges,'d'),(nodes,edges+[edges[0]],'d'),
                (nodes,[edge('unknown','s','missing',1)],'d'),(nodes,edges,'missing'),([node(' bad',2)],[],' bad'),
                ([node('bad\n',2)],[],'bad\n')]:
            with self.subTest(destination=destination),self.assertRaises(ValueError):analyze_flow(changed_nodes,changed_edges,destination=destination)

    def test_disruptions_only_reference_known_distinct_objects_and_valid_factors(self):
        nodes,edges=self.diamond()
        cases=[{'blocked_nodes':['missing']},{'blocked_edges':['missing']},{'blocked_nodes':['a','a']},
               {'blocked_edges':'ad'},{'node_factors':{'missing':.5}},{'edge_factors':{'ad':1.1}},
               {'edge_factors':{'ad':-1}},{'node_factors':{'a':True}},{'edge_factors':{'ad':float('nan')}}]
        for changes in cases:
            with self.subTest(changes=changes),self.assertRaises(ValueError):analyze_flow(nodes,edges,destination='d',**changes)

    def test_input_budgets_are_bounded(self):
        with self.assertRaises(ValueError):analyze_flow([],[],destination='missing')
        with self.assertRaises(ValueError):analyze_flow([node(str(i)) for i in range(65)],[],destination='0')
        with self.assertRaises(ValueError):analyze_flow([node('s',1),node('d')],[edge(str(i),'s','d',1) for i in range(257)],destination='d')

    def test_topological_exposure_is_distinct_from_flow_loss(self):
        nodes,edges=self.diamond()
        edges.append(edge('unused','a','b',0))
        baseline=analyze_flow(nodes,edges,destination='d')
        disrupted=analyze_flow(nodes,edges,destination='d',blocked_edges=['unused'])
        self.assertEqual(baseline['max_flow'],disrupted['max_flow'])
        self.assertEqual(disrupted['topology_affected_nodes'],['a','b','d'])

    def test_small_graphs_match_independent_enumeration_of_all_split_cuts(self):
        import random
        random_source=random.Random(173)
        for case in range(64):
            count=random_source.randint(2,5)
            nodes=[node(str(i),random_source.randint(0,6),random_source.randint(0,8)) for i in range(count)]
            edges=[edge(str(i),str(random_source.randrange(count)),str(random_source.randrange(count)),random_source.randint(0,7)) for i in range(random_source.randint(0,10))]
            destination=str(count-1)
            states=[(n['id'],side) for n in nodes for side in ('in','out') if (n['id'],side)!=(destination,'out')]
            minimum=None
            for mask in range(1<<len(states)):
                reachable={state for index,state in enumerate(states) if mask&(1<<index)}
                # Source is always on the origin side; sink output is always
                # on the other side. Enumerating all remaining split-state
                # cuts is independent of residual search/augmentation.
                capacity=sum(n['supply'] for n in nodes if (n['id'],'in') not in reachable)
                capacity+=sum(n['capacity'] for n in nodes if (n['id'],'in') in reachable and (n['id'],'out') not in reachable)
                capacity+=sum(e['capacity'] for e in edges if (e['from'],'out') in reachable and (e['to'],'in') not in reachable)
                minimum=capacity if minimum is None else min(minimum,capacity)
            with self.subTest(case=case):
                result=analyze_flow(nodes,edges,destination=destination)
                self.assertEqual(result['max_flow'],minimum)
