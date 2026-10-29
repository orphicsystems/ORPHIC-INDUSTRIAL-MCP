"""Invented supply disruption connected to the synthetic material research loop.

Coordinates, trade quantities, grades, capacities and property observations are
software controls. No real supplier, shipment, delivery or material approval is
represented. Existing research records are preserved.
"""
from copy import deepcopy
import json
import threading

from .discovery_demo import seed_discovery

KEY='polyforge.supply.demo/0.1'
_LOCK=threading.Lock()


def seed_supply(service):
    with _LOCK:
        markers=[r for r in service.ledger.list('supply_demo') if r['payload'].get('demo_key')==KEY]
        if markers:return dict(markers[-1]['payload']['ids'],created=False)
        with service.ledger.transaction():
            original=seed_discovery(service)
            source=service.record('source',{'title':'Synthetic material-flow and GIS controls',
                'content':'All sites, lines, quantities, exact-grade declarations, capacities and disruptions are invented software examples. Coordinates provide fictional Ontario-area context, not real facilities or feasible transport routes. Trade totals do not establish any grade or available supplier capacity.',
                'origin':'local','nature':'synthetic','permitted_uses':['research']})
            q=lambda value:{'value':value,'unit':'kg/day'}
            coordinates={'origin_a':[-80.5,43.5],'origin_b':[-79.9,43.2],'hub':[-80.1,43.4],'destination':[-80.25,43.6]}
            lanes=[('a_hub','origin_a','hub'),('b_hub','origin_b','hub'),('hub_site','hub','destination')]
            features=[{'type':'Feature','id':key,'properties':{'label':'Fictional '+key,'nature':'synthetic'},
                       'geometry':{'type':'Point','coordinates':value}} for key,value in coordinates.items()]
            features.extend({'type':'Feature','id':key,'properties':{'nature':'synthetic','route_viability_established':False},
                             'geometry':{'type':'LineString','coordinates':[coordinates[start],coordinates[end]]}} for key,start,end in lanes)
            artifact=service.artifacts.put(json.dumps({'type':'FeatureCollection','features':features}).encode(),
                'fictional-supply-context.geojson','application/geo+json',[source['id']],{'nature':'synthetic','permitted_uses':['research']})
            geo=service.operate('import_supply_geojson',{'artifact_id':artifact['id']})['record']
            trade=service.record('trade_flow_evidence',{'name':'Fictional polymer trade aggregate',
                'source_ids':[source['id']],'reporter':'Fictional reporting area','partner':'Fictional partner area','direction':'import',
                'hs_code':'390110','hs_revision':'HS 2022','period_start':'2026-01-01','period_end':'2026-09-30',
                'quantity':{'value':100000,'unit':'kg'},'notes':'Invented aggregate. Not evidence that this fictional base grade belongs in this commodity class.'})
            filler_material=service.record('material',{'name':'Fictional supplied filler system','family':'inorganic'},[source['id']])
            filler_grade=service.record('grade',{'name':'Fictional supplied filler grade','supplier':'Synthetic fixture',
                'specification_revision':'fictional/1','material_id':filler_material['id']},[source['id']])

            def network(material_id,grade_id,capacity,label):
                nodes=[{'id':key,'name':'Fictional '+key,'kind':'supplier' if key.startswith('origin') else ('rail_hub' if key=='hub' else 'customer'),
                        'capacity':q(capacity/2 if key.startswith('origin') else capacity),'geo_feature_id':key,
                        **({'supply':q(capacity/2)} if key.startswith('origin') else {})} for key in coordinates]
                edges=[{'id':key,'from':start,'to':end,'capacity':q(capacity if start=='hub' else capacity/2),
                        'transport_mode':'rail' if start!='hub' else 'road','geo_feature_id':key} for key,start,end in lanes]
                return service.record('material_flow_snapshot',{'name':label,'material_id':material_id,'grade_id':grade_id,
                    'source_ids':[source['id']],'industry':'agriculture_outdoor_equipment','as_of':'2026-10-28',
                    'geo_context_id':geo['id'],'trade_evidence_ids':[trade['id']] if grade_id==original['grade_id'] else [],
                    'nodes':nodes,'edges':edges,'assumptions':['Invented steady daily input and throughput capacities.',
                        'Networks are independent software controls; shared transport resources across grades have not been established.',
                        'No inventory, transit times, lead times, weather, delivery commitments or process yield are modeled.']})

            base=network(original['material_id'],original['grade_id'],120,'Fictional base-grade origins and shared hub')
            filler=network(filler_material['id'],filler_grade['id'],40,'Fictional filler origins and shared hub')
            evaluations=[];scenarios=[]
            for snapshot,required,factors in ((base,100,{}),(filler,25,{'hub':.25})):
                scenario=service.record('supply_scenario',{'name':'Fictional base case' if not factors else 'Fictional filler hub derating',
                    'snapshot_id':snapshot['id'],'source_ids':[source['id']],'node_factors':factors,
                    'reason':'Invented static disruption used to test source-constrained material discovery.'})
                scenarios.append(scenario['id'])
                evaluations.append(service.operate('evaluate_supply_scenario',{'scenario_id':scenario['id'],
                    'destination_node_id':'destination','required_rate':q(required),'screen_single_node_failures':True})['record'])

            definitions=[];assessments=[]
            for identity in original['candidate_definition_ids']:
                old=service.ledger.get(identity)['payload']
                formula=deepcopy(service.ledger.get(old['formulation_id'])['payload']['formulation'])
                for ingredient in formula['ingredients']:
                    ingredient['grade_id']=original['grade_id'] if ingredient['id']=='resin' else filler_grade['id']
                formulation=service.record('formulation_revision',{'name':old['name']+' · explicit supplied grades',
                    'formulation':formula,'source_ids':[source['id']]})
                definition=service.record('material_definition',{'name':old['name']+' · synthetic supply-context control',
                    'material_id':old['material_id'],'grade_id':old['grade_id'],'formulation_id':formulation['id'],
                    'input_quantities':old['input_quantities'],'source_ids':[source['id']],
                    'notes':'Synthetic research control only; named supplied grades do not validate the property response equations.'})
                definitions.append(definition['id'])
                assessments.append(service.operate('assess_material_supply',{'definition_id':definition['id'],
                    'total_supplied_rate':q(100),'evaluation_ids':[r['id'] for r in evaluations]})['record']['id'])
            destinations={r['payload']['grade_id']:[{'snapshot_id':r['payload']['snapshot_id'],'destination_node_id':'destination'}] for r in evaluations}
            original_spec=service.ledger.get(original['spec_id'])
            spec=deepcopy(original_spec['payload']);spec.update(name='POLYFORGE synthetic supply-constrained material study',
                source_ids=[original['source_id'],source['id']],candidate_definition_ids=definitions,costs={key:75 for key in definitions},
                supply_assessment_ids=assessments,supply_policy='require_declared_capacity',supply_required_rate=q(100),
                supply_destinations=destinations,supply_reference_date='2026-10-28',max_supply_age_days=30)
            retained=service.record('discovery_spec',spec,[original_spec['id']])
            result={'spec_id':retained['id'],'original_spec_id':original_spec['id'],'source_id':source['id'],
                'geo_artifact_id':artifact['id'],'geo_context_id':geo['id'],'trade_evidence_id':trade['id'],
                'snapshot_ids':[base['id'],filler['id']],'scenario_ids':scenarios,'evaluation_ids':[r['id'] for r in evaluations],
                'candidate_definition_ids':definitions,'supply_assessment_ids':assessments,'filler_grade_id':filler_grade['id']}
            service.ledger.append('supply_demo',{'demo_key':KEY,'ids':result,'nature':'synthetic','qualification':'NOT_QUALIFIED',
                'physical_execution_authorized':False,'interpretation':'Invented static source-context control; no commercial delivery, physical result or substitution approval.'},[retained['id']])
            return dict(result,created=True)
