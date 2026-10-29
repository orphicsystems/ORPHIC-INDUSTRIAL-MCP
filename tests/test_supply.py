"""Source/grade/scope contracts at the material-supply integration boundary."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from polyforge.service import Service


def q(value,unit='kg/day'):return {'value':value,'unit':unit}


class SupplyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'db.sqlite3')
        self.source=self.s.record('source',{'title':'Synthetic supply assumptions','content':'Invented source, capacities, dates and coordinates for software tests only.','origin':'local','nature':'synthetic','permitted_uses':['research']})
        self.material=self.s.record('material',{'name':'Fictional material','family':'thermoplastic'},[self.source['id']])
        self.grade=self.s.record('grade',{'name':'Fictional grade','material_id':self.material['id'],'supplier':'Fictional','specification_revision':'demo/1'})
        self.definition=self.s.record('material_definition',{'name':'Declared grade candidate','material_id':self.material['id'],'grade_id':self.grade['id'],'source_ids':[self.source['id']]})

    def tearDown(self):self.temp.cleanup()

    def network_data(self):
        return {'name':'Two origins share one rail hub','source_ids':[self.source['id']],'material_id':self.material['id'],'grade_id':self.grade['id'],
            'industry':'agriculture_outdoor','as_of':'2026-10-28','assumptions':['Invented static single-grade daily capacities; no inventory or travel-time model.'],
            'nodes':[{'id':'a','name':'Origin A','kind':'supplier','capacity':q(8),'supply':q(8)},
                     {'id':'b','name':'Origin B','kind':'supplier','capacity':q(8),'supply':q(8)},
                     {'id':'hub','name':'Shared rail hub','kind':'rail_hub','capacity':q(10)},
                     {'id':'customer','name':'Destination','kind':'customer','capacity':q(20)}],
            'edges':[{'id':'a_h','from':'a','to':'hub','capacity':q(8),'transport_mode':'rail'},
                     {'id':'b_h','from':'b','to':'hub','capacity':q(8),'transport_mode':'rail'},
                     {'id':'h_c','from':'hub','to':'customer','capacity':q(20),'transport_mode':'road'}]}

    def scenario(self,network=None,**changes):
        network=network or self.s.record('material_flow_snapshot',self.network_data())
        return self.s.record('supply_scenario',dict({'name':'Declared disruption','snapshot_id':network['id'],'source_ids':[self.source['id']],'reason':'Software-only capacity scenario'},**changes))

    def evaluate(self,scenario=None,**changes):
        scenario=scenario or self.scenario()
        return self.s.operate('evaluate_supply_scenario',dict({'scenario_id':scenario['id'],'destination_node_id':'customer','required_rate':q(9)},**changes))

    def test_shared_convergence_and_failure_impact_are_computed(self):
        result=self.evaluate(self.scenario(blocked_nodes=['hub']),screen_single_node_failures=True)['result']
        self.assertEqual(result['baseline']['max_flow'],10)
        self.assertEqual(result['scenario']['max_flow'],0)
        self.assertEqual(result['shortfall_rate'],9)
        self.assertEqual(result['baseline']['min_cut']['node_ids'],['hub'])
        self.assertEqual(result['single_node_failure_screen'][0]['node_id'],'hub')
        self.assertEqual(result['single_node_failure_screen'][0]['capacity_loss'],10)
        self.assertEqual(result['nature'],'synthetic');self.assertFalse(result['production_authorized'])

    def test_partial_disruption_and_alternate_corridor(self):
        data=self.network_data();data['edges'].append({'id':'bypass','from':'a','to':'customer','capacity':q(4),'transport_mode':'road'})
        network=self.s.record('material_flow_snapshot',data)
        result=self.evaluate(self.scenario(network,blocked_nodes=['hub']))['result']
        self.assertEqual(result['baseline']['max_flow'],14)
        self.assertEqual(result['scenario']['max_flow'],4)
        partial=self.evaluate(self.scenario(node_factors={'hub':.5}))['result']
        self.assertEqual(partial['scenario']['max_flow'],5)

    def test_rate_units_are_normalized_before_flow(self):
        data=self.network_data();data['nodes'][0]['supply']=q(8000,'g/day');data['nodes'][0]['capacity']=q(8000,'g/day')
        data['nodes'][2]['capacity']=q(10/24,'kg/h')
        network=self.s.record('material_flow_snapshot',data)
        result=self.evaluate(self.scenario(network))['result']
        self.assertAlmostEqual(result['baseline']['max_flow'],10)
        self.assertEqual(result['rate_unit'],'kg/day')

    def test_unknown_capacities_are_never_zero_imputed(self):
        data=self.network_data();data['edges'][0]['capacity']=None
        result=self.evaluate(self.scenario(self.s.record('material_flow_snapshot',data)))['result']
        self.assertEqual(result['status'],'unresolved');self.assertIsNone(result['scenario'])
        self.assertEqual(result['missing_data'],[{'element_id':'a_h','field':'capacity'}])

    def test_trade_aggregates_do_not_establish_exact_grade_or_capacity(self):
        trade=self.s.record('trade_flow_evidence',{'name':'Reported aggregate','source_ids':[self.source['id']],'reporter':'CA','partner':'US','direction':'import',
            'hs_code':'390110','hs_revision':'HS2022','period_start':'2026-01-01','period_end':'2026-01-31','quantity':{'value':100000,'unit':'kg'}})
        self.assertFalse(trade['payload']['exact_grade_identity_established'])
        self.assertFalse(trade['payload']['supplier_capacity_established'])
        data=self.network_data();data.pop('grade_id');data['trade_evidence_ids']=[trade['id']]
        evaluation=self.evaluate(self.scenario(self.s.record('material_flow_snapshot',data)))['record']
        assessment=self.s.operate('assess_material_supply',{'definition_id':self.definition['id'],'total_supplied_rate':q(9),'evaluation_ids':[evaluation['id']]})['result']
        self.assertEqual(assessment['coverage_status'],'unresolved')
        self.assertIsNone(assessment['components'][0]['evaluation_id'])

    def test_candidate_grade_is_exact_and_qualification_remains_separate(self):
        evaluation=self.evaluate()['record']
        assessment=self.s.operate('assess_material_supply',{'definition_id':self.definition['id'],'total_supplied_rate':q(9),'evaluation_ids':[evaluation['id']]})['result']
        self.assertEqual(assessment['coverage_status'],'sufficient_declared_capacity')
        self.assertFalse(assessment['production_authorized']);self.assertFalse(assessment['automatic_substitution'])
        self.assertEqual(assessment['qualification_status'],'requires_application_scoped_evidence')
        other=self.s.record('grade',{'name':'Different grade','material_id':self.material['id'],'supplier':'Other','specification_revision':'test/2'})
        definition=self.s.record('material_definition',{'name':'Other grade candidate','material_id':self.material['id'],'grade_id':other['id']})
        assessment=self.s.operate('assess_material_supply',{'definition_id':definition['id'],'total_supplied_rate':q(9),'evaluation_ids':[evaluation['id']]})['result']
        self.assertEqual(assessment['coverage_status'],'unresolved')

    def test_all_supplied_ingredients_are_required_not_only_base_resin(self):
        formula=self.s.record('formulation_revision',{'name':'Blend','formulation':{'basis':'mass_as_supplied','ingredients':[{'id':'base','amount':80,'grade_id':self.grade['id']},{'id':'additive','amount':20}]}})
        definition=self.s.record('material_definition',{'name':'Blend definition','material_id':self.material['id'],'grade_id':self.grade['id'],'formulation_id':formula['id']})
        evaluation=self.evaluate()['record']
        result=self.s.operate('assess_material_supply',{'definition_id':definition['id'],'total_supplied_rate':q(10),'evaluation_ids':[evaluation['id']]})['result']
        self.assertEqual(result['coverage_status'],'unresolved')
        self.assertEqual(result['components'][0]['required_rate'],q(8))
        self.assertEqual(result['unresolved'][0]['ingredient_id'],'additive')

    def test_repeated_grade_fractions_are_combined_and_alternative_capacity_not_double_counted(self):
        formula=self.s.record('formulation_revision',{'name':'Same supplied grade two portions','formulation':{'basis':'mass_as_supplied','ingredients':[{'id':'a','amount':40,'grade_id':self.grade['id']},{'id':'b','amount':60,'grade_id':self.grade['id']}]}})
        definition=self.s.record('material_definition',{'name':'Same-grade allocation','material_id':self.material['id'],'formulation_id':formula['id']})
        first=self.evaluate()['record'];second=self.evaluate()['record']
        result=self.s.operate('assess_material_supply',{'definition_id':definition['id'],'total_supplied_rate':q(12),'evaluation_ids':[first['id'],second['id']]})['result']
        self.assertEqual(len(result['components']),1)
        self.assertEqual(result['components'][0]['required_rate'],q(12));self.assertEqual(result['components'][0]['best_declared_rate'],q(10))
        self.assertEqual(result['coverage_status'],'shortfall')

    def test_geojson_retains_original_and_requires_explicit_point_corridor_bindings(self):
        source={'type':'FeatureCollection','features':[{'type':'Feature','id':'site','geometry':{'type':'Point','coordinates':[-75,45]},'properties':{'note':'Declared synthetic location'}},
            {'type':'Feature','id':'rail','geometry':{'type':'LineString','coordinates':[[-75,45],[-76,44]]},'properties':{}}]}
        raw=json.dumps(source).encode();artifact=self.s.artifacts.put(raw,'network.geojson','application/geo+json',[self.source['id']],{'permitted_uses':['research'],'nature':'synthetic'})
        geo=self.s.operate('import_supply_geojson',{'artifact_id':artifact['id']})['record']
        self.assertEqual(self.s.artifacts.read(artifact['id']),raw);self.assertEqual(geo['payload']['crs'],'EPSG:4326')
        data=self.network_data();data['geo_context_id']=geo['id'];data['nodes'][0]['geo_feature_id']='site';data['edges'][0]['geo_feature_id']='rail'
        network=self.s.record('material_flow_snapshot',data);result=self.evaluate(self.scenario(network))['result']
        self.assertEqual(result['geospatial_context_id'],geo['id']);self.assertNotIn('a',result['unmapped_node_ids'])
        data['nodes'][0]['geo_feature_id']='rail'
        with self.assertRaises(ValueError):self.s.record('material_flow_snapshot',data)

    def test_invalid_shapes_units_and_unknown_disruptions_fail(self):
        for mutate in [lambda d:d['edges'][0].update(capacity=q(8,'USD')),lambda d:d['edges'][0].update(to='unknown'),lambda d:d['nodes'][0].update(capacity=q(float('inf')))]:
            data=self.network_data();mutate(data)
            with self.assertRaises(ValueError):self.s.record('material_flow_snapshot',data)
        for changes in ({'blocked_nodes':['missing']},{'edge_factors':{'a_h':1.1}},{'node_factors':{'a':True}}):
            with self.assertRaises(ValueError):self.scenario(**changes)

    def test_source_restrictions_and_synthetic_taint_propagate(self):
        private=self.s.record('source',{'title':'Restricted','content':'No research grant','origin':'local','permitted_uses':['service_only']})
        data=self.network_data();data['source_ids']=[private['id']]
        network=self.s.record('material_flow_snapshot',data)
        with self.assertRaises(ValueError):self.evaluate(self.scenario(network))
        result=self.evaluate()['record'];package=self.s.ledger.package(result['id'])
        self.assertIn(self.source['id'],{r['id'] for r in package['records']})
        self.assertEqual(result['payload']['nature'],'synthetic')

    def test_network_identifiers_match_the_math_contract_at_registration(self):
        for value in (' a','a ','a\n'):
            data=self.network_data();data['nodes'][0]['id']=value
            with self.assertRaisesRegex(ValueError,'Network IDs'):
                self.s.record('material_flow_snapshot',data)

    def test_http_and_mcp_expose_the_actual_supply_operations(self):
        import threading
        from urllib.request import urlopen,Request
        from polyforge.server import make_server
        from polyforge.mcp import Bridge
        scenario=self.scenario(blocked_edges=['h_c'])
        server=make_server(self.s.ledger.path,port=0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base=f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(base+'/api/supply') as response:state=json.load(response)
            self.assertEqual(len(state['collections']['material_flow_snapshot']),1)
            bridge=Bridge(base)
            self.assertIn('materials.evaluate_supply_scenario',{t['name'] for t in bridge.tools()})
            result=bridge.invoke('materials.evaluate_supply_scenario',{'scenario_id':scenario['id'],'destination_node_id':'customer','required_rate':q(9)})
            self.assertEqual(result['result']['scenario']['max_flow'],0)
            self.assertEqual(result['record']['kind'],'supply_evaluation')
        finally:server.shutdown();server.server_close();thread.join()

    def test_jobs_and_workflows_preserve_local_destination_ids_and_ledger_lineage(self):
        import time
        from polyforge.server import make_server
        scenario=self.scenario(blocked_nodes=['hub'])
        server=make_server(self.s.ledger.path,port=0)
        data={'scenario_id':scenario['id'],'destination_node_id':'customer','required_rate':q(9)}
        def wait(manager,key):
            deadline=time.monotonic()+10;run=manager.get(key)
            while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
                self.assertLess(time.monotonic(),deadline);time.sleep(.02);run=manager.get(key)
            return run
        try:
            job=server.jobs.submit('evaluate_supply_scenario',data)
            job=wait(server.jobs,job['id']);self.assertEqual(job['status'],'succeeded',job)
            self.assertEqual(self.s.ledger.get(job['id'])['parents'],[scenario['id']])
            plan=server.workflows.compile({'name':'Network-local destination workflow','nodes':[{'id':'supply','operation':'evaluate_supply_scenario','input':data}]})
            self.assertEqual(plan['payload']['status'],'ready')
            run=server.workflows.submit(plan['id']);run=wait(server.workflows,run['id'])
            self.assertEqual(run['status'],'succeeded',run)
            result=self.s.ledger.get(run['nodes']['supply']['result_record_id'])
            self.assertEqual(result['payload']['scenario']['max_flow'],0)
            bad=server.jobs.submit('evaluate_supply_scenario',dict(data,destination_node_id='absent_local_node'))
            self.assertEqual(wait(server.jobs,bad['id'])['status'],'failed')
            with self.assertRaises(ValueError):server.jobs.submit('evaluate_supply_scenario',dict(data,scenario_id='absent_ledger_record'))
        finally:server.server_close()
