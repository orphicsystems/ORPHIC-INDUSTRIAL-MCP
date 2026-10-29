"""Source-bound material supply graphs and static disruption scenarios.

Trade aggregates, GIS locations and supplier-grade evidence remain distinct.
Declared throughput is not a delivery promise, a probability forecast, a substitute
qualification or permission to book transport or change a material/process.
"""
from copy import deepcopy
from datetime import date
from fractions import Fraction
import json
import math
import re

from .ledger import canonical,digest
from .materials import require_use,derived_nature
from .science import validate_formulation
from .supply_flow import analyze_flow

KINDS=frozenset({'material_flow_snapshot','supply_scenario','trade_flow_evidence'})
OPERATIONS=frozenset({'import_supply_geojson','evaluate_supply_scenario','assess_material_supply'})
REVISION='polyforge.material_supply/0.1'
RATE_UNITS={'kg/day':Fraction(1),'g/day':Fraction(1,1000),'kg/h':Fraction(24),'g/h':Fraction(24,1000)}
SOURCES={'source','evidence_artifact','claim','trade_flow_evidence'}


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,limit=500):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(name+' must be nonempty bounded text')
    return value


def number(value,name,minimum=0):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<minimum:raise ValueError(name+' must be finite and nonnegative')
    return float(value)


def ids(value,name,limit=512):
    if not isinstance(value,list) or len(value)>limit or any(not isinstance(v,str) or not v for v in value) or len(set(value))!=len(value):raise ValueError(name+' must contain bounded distinct identifiers')
    return value


def day(value,name):
    text(value,name,10)
    try:parsed=date.fromisoformat(value)
    except ValueError as exc:raise ValueError(name+' needs an ISO calendar date') from exc
    if parsed.isoformat()!=value:raise ValueError(name+' needs YYYY-MM-DD')
    return value


def rate(value,name,unknown=False):
    if value is None and unknown:return None
    obj(value,name)
    if set(value)!={'value','unit'} or value.get('unit') not in RATE_UNITS:raise ValueError(name+' requires value and kg/day, g/day, kg/h or g/h units')
    number(value.get('value'),name)
    result=Fraction(str(value['value']))*RATE_UNITS[value['unit']]
    if result>10**15:raise ValueError('Supply rates exceed the declared 1e15 kg/day budget')
    normalized=float(result)
    if result and normalized==0:raise ValueError('Supply rate underflows the output scale')
    return {'value':normalized,'unit':'kg/day'}


def point(value):
    if not isinstance(value,list) or len(value)!=2:raise ValueError('WGS84 positions need [longitude,latitude]')
    lon,lat=value
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in value) or not -180<=lon<=180 or not -90<=lat<=90:raise ValueError('Invalid WGS84 longitude/latitude')
    return list(value)


def network_key(value,name):
    text(value,name,80)
    if value.strip()!=value or any(ord(c)<32 or ord(c)==127 for c in value):raise ValueError('Network IDs cannot contain boundary whitespace or control characters')
    return value


class Supply:
    def __init__(self,ledger,artifacts):self.ledger=ledger;self.artifacts=artifacts

    def ref(self,key,kind=None):
        record=self.ledger.get(text(key,'record ID'))
        if kind and record['kind'] not in ({kind} if isinstance(kind,str) else kind):raise ValueError('Wrong supply reference kind')
        return record

    def sources(self,values):
        keys=ids(values,'source_ids',100)
        if not keys:raise ValueError('Supply and trade declarations need source evidence')
        for key in keys:self.ref(key,SOURCES)
        return keys

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported supply record kind')
        supplied=deepcopy(obj(data,'Supply record'));canonical(supplied)
        text(supplied.get('name'),'name')
        links=list(parents or []);links.extend(self.sources(supplied.get('source_ids',[])))
        if kind=='trade_flow_evidence':
            allowed={'name','source_ids','reporter','partner','direction','hs_code','hs_revision','period_start','period_end','quantity','trade_value','notes'}
            if set(supplied)-allowed:raise ValueError('Unsupported aggregate trade fields')
            for key in ('reporter','partner','hs_revision'):text(supplied.get(key),key)
            if supplied.get('direction') not in {'import','export'}:raise ValueError('Trade direction must be import or export')
            code=supplied.get('hs_code')
            if not isinstance(code,str) or not re.fullmatch(r'(?:\d{2}|\d{4}|\d{6}|\d{8}|\d{10})',code):raise ValueError('HS codes need an explicit 2/4/6/8/10-digit code and revision')
            if day(supplied.get('period_start'),'period_start')>day(supplied.get('period_end'),'period_end'):raise ValueError('Trade reporting period is reversed')
            quantity=obj(supplied.get('quantity'),'Trade quantity')
            if set(quantity)!={'value','unit'} or quantity.get('unit') not in {'kg','g','t'}:raise ValueError('Trade mass quantity requires kg, g or t')
            number(quantity.get('value'),'Trade quantity')
            if 'trade_value' in supplied:
                value=obj(supplied['trade_value'],'trade_value');number(value.get('value'),'Trade value');text(value.get('currency'),'Currency')
            supplied.update(aggregation_level='country_pair_commodity',exact_grade_identity_established=False,
                            supplier_capacity_established=False,automatic_network_mapping=False)
        elif kind=='material_flow_snapshot':
            allowed={'name','source_ids','material_id','grade_id','industry','as_of','nodes','edges','geo_context_id','trade_evidence_ids','assumptions','notes'}
            if set(supplied)-allowed:raise ValueError('Unsupported flow snapshot fields')
            material=self.ref(supplied.get('material_id'),'material');links.append(material['id'])
            if supplied.get('grade_id'):
                grade=self.ref(supplied['grade_id'],'grade');links.append(grade['id'])
                if grade['payload']['material_id']!=material['id']:raise ValueError('Supply grade and material differ')
            text(supplied.get('industry'),'Industry context');day(supplied.get('as_of'),'Snapshot as_of')
            assumptions=supplied.get('assumptions')
            if not isinstance(assumptions,list) or not assumptions or any(not isinstance(v,str) or not v.strip() for v in assumptions):raise ValueError('Declare the static network assumptions')
            nodes=supplied.get('nodes');edges=supplied.get('edges')
            if not isinstance(nodes,list) or not 1<=len(nodes)<=64 or not isinstance(edges,list) or len(edges)>256:raise ValueError('Supply snapshots support 1–64 nodes and up to 256 edges')
            geo={}
            if supplied.get('geo_context_id'):
                context=self.ref(supplied['geo_context_id'],'supply_geo_context');links.append(context['id']);geo={f['id']:f for f in context['payload']['features']}
            node_ids=[];edge_ids=[]
            for node in nodes:
                obj(node,'Network node')
                if set(node)-{'id','name','kind','capacity','supply','geo_feature_id','source_ids'}:raise ValueError('Unsupported supply node fields')
                node_ids.append(network_key(node.get('id'),'Node ID'));text(node.get('name'),'Node name')
                if node.get('kind') not in {'supplier','plant','port','rail_hub','warehouse','customer','region'}:raise ValueError('Unsupported supply node kind')
                node['capacity']=rate(node.get('capacity'),'Node throughput capacity',True)
                node['supply']=rate(node.get('supply'),'External supply',True) if node['kind']=='supplier' or 'supply' in node else {'value':0.,'unit':'kg/day'}
                if node.get('geo_feature_id'):
                    feature=geo.get(node['geo_feature_id'])
                    if not feature or feature['geometry']['type']!='Point':raise ValueError('A node needs an explicitly bound Point feature')
                if node.get('source_ids'):links.extend(self.sources(node['source_ids']))
            ids(node_ids,'Node IDs',64)
            for edge in edges:
                obj(edge,'Network edge')
                if set(edge)-{'id','from','to','capacity','transport_mode','geo_feature_id','source_ids'}:raise ValueError('Unsupported supply edge fields')
                edge_ids.append(network_key(edge.get('id'),'Edge ID'))
                if edge.get('from') not in node_ids or edge.get('to') not in node_ids or edge['from']==edge['to']:raise ValueError('Edges need distinct existing endpoint IDs')
                edge['capacity']=rate(edge.get('capacity'),'Corridor capacity',True)
                if edge.get('transport_mode') not in {'road','rail','sea','air','pipeline','transfer'}:raise ValueError('Explicit transport mode required')
                if edge.get('geo_feature_id'):
                    feature=geo.get(edge['geo_feature_id'])
                    if not feature or feature['geometry']['type']!='LineString':raise ValueError('A corridor needs an explicitly bound LineString feature')
                if edge.get('source_ids'):links.extend(self.sources(edge['source_ids']))
            ids(edge_ids,'Edge IDs',256)
            for key in ids(supplied.get('trade_evidence_ids',[]),'trade_evidence_ids',100):links.append(self.ref(key,'trade_flow_evidence')['id'])
            supplied.update(flow_scope='exact_declared_grade' if supplied.get('grade_id') else 'material_aggregate',canonical_rate_unit='kg/day',capacity_authenticity_established=False)
        else:
            allowed={'name','source_ids','snapshot_id','blocked_nodes','blocked_edges','node_factors','edge_factors','reason','notes'}
            if set(supplied)-allowed:raise ValueError('Unsupported disruption scenario fields')
            snapshot=self.ref(supplied.get('snapshot_id'),'material_flow_snapshot');links.append(snapshot['id']);network=snapshot['payload']
            self.validate_scenario(supplied,network)
            text(supplied.get('reason'),'Scenario rationale',5000)
            supplied['counterfactual']=True
        links=list(dict.fromkeys(links));supplied.update(schema='polyforge.'+kind+'/0.1',revision=REVISION,nature=derived_nature(self.ledger,links,default='reported'),qualification='NOT_QUALIFIED',production_authorized=False)
        return self.ledger.append(kind,supplied,links)

    def validate_scenario(self,data,network):
        for key,kind in [('blocked_nodes','nodes'),('blocked_edges','edges')]:
            values=ids(data.get(key,[]),key,256)
            known={v['id'] for v in network[kind]}
            if not set(values)<=known:raise ValueError('Disruption references unknown nodes or edges')
        for key,kind in [('node_factors','nodes'),('edge_factors','edges')]:
            factors=obj(data.get(key,{}),key);known={v['id'] for v in network[kind]}
            if not set(factors)<=known:raise ValueError('Capacity factor references an unknown network element')
            for value in factors.values():
                if number(value,'Capacity factor')>1:raise ValueError('Capacity factors must lie between zero and one')

    def import_geojson(self,data):
        if set(data)-{'artifact_id','purpose'}:raise ValueError('Unsupported geospatial import fields')
        artifact=self.ref(data.get('artifact_id'),'evidence_artifact');purpose=data.get('purpose','research')
        require_use(self.ledger,[artifact['id']],purpose)
        content=self.artifacts.read(artifact['id'])
        if len(content)>2*1024*1024:raise ValueError('Supply GeoJSON import is limited to 2 MiB')
        try:source=json.loads(content)
        except (ValueError,UnicodeError) as exc:raise ValueError('Valid UTF-8 GeoJSON required') from exc
        if not isinstance(source,dict) or source.get('type')!='FeatureCollection' or source.get('crs') is not None:raise ValueError('RFC 7946 WGS84 FeatureCollection required')
        features=source.get('features')
        if not isinstance(features,list) or not 1<=len(features)<=256:raise ValueError('GeoJSON requires 1–256 features')
        result=[];all_points=[];seen=set()
        for feature in features:
            obj(feature,'GeoJSON feature');identity=text(feature.get('id'),'GeoJSON feature ID',100)
            if identity in seen or feature.get('type')!='Feature':raise ValueError('GeoJSON features need unique IDs')
            seen.add(identity);geometry=obj(feature.get('geometry'),'Geometry');kind=geometry.get('type')
            if kind=='Point':positions=[point(geometry.get('coordinates'))]
            elif kind=='LineString':
                coords=geometry.get('coordinates')
                if not isinstance(coords,list) or not 2<=len(coords)<=1024:raise ValueError('Corridors need 2–1024 declared WGS84 positions')
                positions=[point(v) for v in coords]
                if any(abs(a[0]-b[0])>180 for a,b in zip(positions,positions[1:])):raise ValueError('Split antimeridian corridors explicitly')
            else:raise ValueError('Site/corridor context supports Point and LineString geometries')
            all_points.extend(positions)
            if len(all_points)>4096:raise ValueError('Supply GeoJSON exceeds the 4096-position budget')
            properties=obj(feature.get('properties',{}),'Feature properties');canonical(properties)
            result.append({'id':identity,'geometry':{'type':kind,'coordinates':positions[0] if kind=='Point' else positions},'properties':deepcopy(properties)})
        payload={'schema':'polyforge.supply_geo_context/0.1','revision':REVISION,'artifact_id':artifact['id'],'source_sha256':artifact['payload']['sha256'],
                 'crs':'EPSG:4326','features':result,'feature_count':len(result),'bbox':[min(p[0] for p in all_points),min(p[1] for p in all_points),max(p[0] for p in all_points),max(p[1] for p in all_points)],
                 'nature':derived_nature(self.ledger,[artifact['id']]),'qualification':'NOT_QUALIFIED',
                 'interpretation':'Retained site/corridor geometry. No live congestion, route viability, capacity or satellite observation is inferred.'}
        return self.retain('supply_geo_context',payload,[artifact['id']])

    def evaluate(self,data):
        if set(data)-{'scenario_id','destination_node_id','required_rate','screen_single_node_failures','purpose'}:raise ValueError('Unsupported supply scenario fields')
        scenario=self.ref(data.get('scenario_id'),'supply_scenario');snapshot=self.ref(scenario['payload']['snapshot_id'],'material_flow_snapshot');network=snapshot['payload']
        parents=[scenario['id'],snapshot['id']];require_use(self.ledger,parents,data.get('purpose','research'))
        self.validate_scenario(scenario['payload'],network)
        destination=text(data.get('destination_node_id'),'destination_node_id',80)
        if destination not in {n['id'] for n in network['nodes']}:raise ValueError('Unknown supply destination')
        required=rate(data.get('required_rate'),'Required supply rate')
        if required['value']<=0:raise ValueError('A positive requested supply rate is required')
        screen=data.get('screen_single_node_failures',False)
        if not isinstance(screen,bool):raise ValueError('screen_single_node_failures must be boolean')
        missing=[]
        for element,fields in [(n,('capacity','supply')) for n in network['nodes']]+[(e,('capacity',)) for e in network['edges']]:
            for field in fields:
                if element.get(field) is None:missing.append({'element_id':element['id'],'field':field})
        baseline=changed=None;failures=[]
        if not missing:
            nodes=[{'id':n['id'],'capacity':n['capacity']['value'],'supply':n['supply']['value']} for n in network['nodes']]
            edges=[{'id':e['id'],'from':e['from'],'to':e['to'],'capacity':e['capacity']['value']} for e in network['edges']]
            baseline=analyze_flow(nodes,edges,destination=destination)
            options={key:scenario['payload'].get(key) for key in ('blocked_nodes','blocked_edges','node_factors','edge_factors')}
            changed=analyze_flow(nodes,edges,destination=destination,**options)
            if screen:
                for node in nodes:
                    if node['id']==destination:continue
                    failed=analyze_flow(nodes,edges,destination=destination,blocked_nodes=[node['id']])
                    failures.append({'node_id':node['id'],'remaining_rate':failed['max_flow'],'capacity_loss':max(0,baseline['max_flow']-failed['max_flow']),
                                     'required_rate_still_covered':failed['max_flow']>=required['value']})
                failures.sort(key=lambda row:(-row['capacity_loss'],row['node_id']))
        covered=changed is not None and changed['max_flow']>=required['value']
        payload={'schema':'polyforge.supply_evaluation/0.1','revision':REVISION,'scenario_id':scenario['id'],'snapshot_id':snapshot['id'],
            'status':'unresolved' if missing else ('sufficient_declared_capacity' if covered else 'shortfall'),
            'material_id':network['material_id'],'grade_id':network.get('grade_id'),'industry':network['industry'],'snapshot_as_of':network['as_of'],
            'destination_node_id':destination,'required_rate':required,'rate_unit':'kg/day','baseline':baseline,'scenario':changed,'missing_data':missing,
            'single_node_failure_screen':failures,'shortfall_rate':None if changed is None else max(0,required['value']-changed['max_flow']),
            'geospatial_context_id':network.get('geo_context_id'),
            'unmapped_node_ids':[n['id'] for n in network['nodes'] if not n.get('geo_feature_id')],
            'unmapped_edge_ids':[e['id'] for e in network['edges'] if not e.get('geo_feature_id')],
            'nature':derived_nature(self.ledger,parents),'qualification':'NOT_QUALIFIED','production_authorized':False,'input_digest':digest(data),
            'assumptions':network['assumptions'],
            'limitations':['Static single-commodity capacities; no inventory, transit-time, customs, tariff, weather or demand forecast.',
                           'Throughput is a declared model bound, not committed inventory or an authenticated delivery promise.',
                           'Single-node failure losses describe this graph, not failure probabilities or undiscovered upstream dependencies.',
                           'Trade quantities and GIS locations do not establish an exact grade or its qualification.']}
        return self.retain('supply_evaluation',payload,parents)

    def assess(self,data):
        if set(data)-{'definition_id','total_supplied_rate','evaluation_ids','purpose'}:raise ValueError('Unsupported material supply assessment fields')
        definition=self.ref(data.get('definition_id'),'material_definition');rate_q=rate(data.get('total_supplied_rate'),'Total supplied material input rate')
        if rate_q['value']<=0:raise ValueError('Total supplied input rate must be positive')
        evaluation_ids=ids(data.get('evaluation_ids',[]),'evaluation_ids',256)
        evaluations=[self.ref(key,'supply_evaluation') for key in evaluation_ids]
        parents=[definition['id'],*evaluation_ids];require_use(self.ledger,parents,data.get('purpose','research'))
        supplied=[];unresolved=[];payload=definition['payload']
        if payload.get('formulation_id'):
            formulation=self.ref(payload['formulation_id'],'formulation_revision');parents.append(formulation['id'])
            recipe=formulation['payload']['formulation'];validate_formulation(recipe)
            amounts=[Fraction(str(i['amount'])) for i in recipe['ingredients']];total=sum(amounts)
            for ingredient,amount in zip(recipe['ingredients'],amounts):
                if amount==0:continue
                grade_id=ingredient.get('grade_id')
                if not grade_id:
                    unresolved.append({'ingredient_id':ingredient['id'],'reason':'Exact supplied ingredient grade_id is unresolved'})
                    continue
                self.ref(grade_id,'grade');parents.append(grade_id)
                supplied.append((grade_id,Fraction(str(rate_q['value']))*amount/total,ingredient['id']))
        elif payload.get('grade_id'):
            supplied=[(payload['grade_id'],Fraction(str(rate_q['value'])),'whole_grade')]
        else:unresolved.append({'reason':'Exact commercial supplied-grade identity is unresolved'})
        grouped={}
        for grade_id,required,ingredient_id in supplied:
            group=grouped.setdefault(grade_id,{'required':Fraction(0),'ingredients':[]});group['required']+=required;group['ingredients'].append(ingredient_id)
        require_use(self.ledger,list(dict.fromkeys(parents)),data.get('purpose','research'))
        components=[]
        for grade_id,group in grouped.items():
            options=[r for r in evaluations if r['payload'].get('grade_id')==grade_id and r['payload'].get('rate_unit')=='kg/day']
            known=[r for r in options if r['payload'].get('scenario') is not None and r['payload'].get('status')!='unresolved']
            best=max(known,key=lambda r:r['payload']['scenario']['max_flow']) if known else None
            available=Fraction(str(best['payload']['scenario']['max_flow'])) if best else None
            status='unresolved' if available is None else ('sufficient_declared_capacity' if available>=group['required'] else 'shortfall')
            components.append({'grade_id':grade_id,'ingredient_ids':group['ingredients'],'required_rate':{'value':float(group['required']),'unit':'kg/day'},
                'required_rate_exact':{'numerator':str(group['required'].numerator),'denominator':str(group['required'].denominator)},
                'best_declared_rate':None if available is None else {'value':float(available),'unit':'kg/day'},'evaluation_id':best['id'] if best else None,'status':status,
                'snapshot_as_of':best['payload']['snapshot_as_of'] if best else None,
                'snapshot_id':best['payload']['snapshot_id'] if best else None,'destination_node_id':best['payload']['destination_node_id'] if best else None,
                'options':[{'evaluation_id':r['id'],'snapshot_as_of':r['payload']['snapshot_as_of'],'snapshot_id':r['payload']['snapshot_id'],
                            'destination_node_id':r['payload']['destination_node_id'],'declared_rate':{'value':r['payload']['scenario']['max_flow'],'unit':'kg/day'}} for r in known]})
        status='unresolved' if unresolved or not components or any(c['status']=='unresolved' for c in components) else ('shortfall' if any(c['status']=='shortfall' for c in components) else 'sufficient_declared_capacity')
        result={'schema':'polyforge.material_supply_assessment/0.1','revision':REVISION,'definition_id':definition['id'],'total_supplied_rate':rate_q,
            'coverage_status':status,'components':components,'unresolved':unresolved,'evaluation_ids':evaluation_ids,
            'qualification_status':'requires_application_scoped_evidence','automatic_substitution':False,'production_authorized':False,
            'joint_resource_feasibility_established':False,'nature':derived_nature(self.ledger,list(dict.fromkeys(parents))),
            'qualification':'NOT_QUALIFIED','input_digest':digest(data),
            'interpretation':'Per-grade supplied-input coverage. Alternative networks are compared, never summed. Shared resources across different grades, processing yield, delivery dates and substitution qualification are not established.'}
        return self.retain('material_supply_assessment',result,parents)

    def retain(self,kind,data,parents):
        record=self.ledger.append(kind,data,list(dict.fromkeys(parents)))
        return {'result':record['payload'],'record':record}

    def state(self):
        records=self.ledger.list();kinds=(*sorted(KINDS),'supply_geo_context','supply_evaluation','material_supply_assessment')
        return {'schema':'polyforge.supply_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in kinds},'production_authorized':False}

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Supply operation'));canonical(data)
        if operation=='import_supply_geojson':return self.import_geojson(data)
        if operation=='evaluate_supply_scenario':return self.evaluate(data)
        if operation=='assess_material_supply':return self.assess(data)
        raise ValueError('Unsupported supply operation')
