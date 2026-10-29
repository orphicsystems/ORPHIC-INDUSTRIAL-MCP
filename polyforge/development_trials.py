"""Candidate-bound moulding trials and reviewed evidence feedback.

This joins material definitions to existing manufacturing/measurement genealogy.
It schedules no hardware, edits no recipe and does not retrain or qualify a
material. Censor bounds, missing context and failed cycles remain explicit.
"""
from copy import deepcopy
import math

from .ledger import canonical, digest
from .lifecycle import CORE_SCOPE, convert as convert_measurement
from .materials import convert_feature_quantity, derived_nature, require_use

KINDS=frozenset({'development_trial_plan'})
OPERATIONS=frozenset({'compile_development_trial','assess_development_trial','advance_development_trial'})
REVISION='polyforge.development_trials/0.1'
PROCESSES=frozenset({'injection_moulding','extrusion_blow_moulding','injection_stretch_blow_moulding',
                    'lsr_moulding','multilayer_coextrusion_blow_moulding'})
TEMP_UNITS=frozenset({'C','K','degC','°C'})
MAX_CYCLES=256
MAX_RESPONSES=1024


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,cap=1000):
    if not isinstance(value,str) or not value.strip() or len(value)>cap:raise ValueError(name+' requires bounded nonblank text')
    return value


def number(value,name,minimum=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' must be finite numeric data')
    if minimum is not None and value<minimum:raise ValueError(name+' is below its permitted minimum')
    return float(value)


def identifiers(value,name,maximum=1024,required=False):
    if not isinstance(value,list) or len(value)>maximum or required and not value or any(not isinstance(v,str) or not v for v in value) or len(set(value))!=len(value):
        raise ValueError(name+' requires bounded distinct record IDs')
    return value


def known(value):
    if value is None:return False
    if isinstance(value,str):return value.strip().casefold() not in {'','unknown','unreported','not reported','na','n/a'}
    if isinstance(value,dict):return bool(value) and all(known(v) for v in value.values())
    if isinstance(value,list):return bool(value) and all(known(v) for v in value)
    return True


def environment(value,name):
    if value is None:return None
    obj(value,name)
    if set(value)!={'revision','conditions'}:raise ValueError(name+' needs revision and conditions, with null for unknown context')
    if value['revision'] is not None:text(value['revision'],name+' revision',200)
    conditions=value['conditions']
    if conditions is not None and (not isinstance(conditions,dict) or len(conditions)>32):raise ValueError(name+' conditions require at most 32 entries or null')
    if len(canonical(value))>16000:raise ValueError(name+' context exceeds its bounded scope')
    return deepcopy(value)


class DevelopmentTrials:
    def __init__(self,service):
        self.service=service;self.ledger=service.ledger

    def ref(self,key,kinds=None):
        record=self.ledger.get(text(key,'Record ID'))
        if kinds and record['kind'] not in ({kinds} if isinstance(kinds,str) else kinds):raise ValueError('Development-trial reference has the wrong record kind')
        return record

    def _retain(self,kind,payload,parents,purpose):
        parents=list(dict.fromkeys(parents));require_use(self.ledger,parents,purpose)
        result=dict(payload,revision=REVISION,purpose=purpose,nature=derived_nature(self.ledger,parents,default='reported'),
            qualification='NOT_QUALIFIED',production_authorized=False,physical_execution_authorized=False,
            machine_write_enabled=False,physical_authenticity_established=False)
        record=self.ledger.append(kind,result,parents)
        return {'result':record['payload'],'record':record}

    def _criteria(self,values,conditioning,ageing):
        if not isinstance(values,list) or not 1<=len(values)<=32:raise ValueError('Trial requires 1–32 response criteria')
        output=[];seen=set()
        for index,raw in enumerate(values):
            item=deepcopy(obj(raw,'Trial criterion'))
            if set(item)-{'id','property','unit','method_revision','conditions','min','max','min_count','quantity_kind'}:raise ValueError('Unsupported trial criterion fields')
            item.setdefault('id',f'response-{index+1}');text(item['id'],'Criterion ID',100)
            if item['id'] in seen:raise ValueError('Trial criterion IDs must be distinct')
            seen.add(item['id'])
            for key in ('property','unit','method_revision'):text(item.get(key),'Criterion '+key,200)
            if not {'min','max'}&set(item):raise ValueError('Trial criterion needs min or max')
            for key in ('min','max'):
                if key in item:number(item[key],'Criterion '+key)
            if item.get('min',-math.inf)>item.get('max',math.inf):raise ValueError('Trial criterion bounds are reversed')
            item.setdefault('quantity_kind','generic')
            if item['quantity_kind'] not in {'generic','absolute_temperature','temperature_interval'}:raise ValueError('Unsupported criterion quantity kind')
            if item['unit'] in TEMP_UNITS and item['quantity_kind']=='generic':raise ValueError('Temperature responses need explicit absolute_temperature or temperature_interval semantics')
            conditions=deepcopy(obj(item.get('conditions',{}),'Criterion conditions'))
            for field,value in (('conditioning',conditioning),('ageing',ageing)):
                if field in conditions and canonical(conditions[field])!=canonical(value):raise ValueError('Criterion '+field+' conflicts with the trial context')
                conditions[field]=deepcopy(value)
            if len(conditions)>34 or len(canonical(conditions))>32000:raise ValueError('Criterion conditions exceed their bounded scope')
            item['conditions']=conditions;item.setdefault('min_count',1)
            if isinstance(item['min_count'],bool) or not isinstance(item['min_count'],int) or not 1<=item['min_count']<=MAX_RESPONSES:raise ValueError('Criterion min_count must be 1–1024')
            output.append(item)
        return output

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported development-trial record')
        data=deepcopy(obj(data,'Development-trial plan'));canonical(data)
        allowed={'name','definition_id','work_order_id','application_profile_id','conditioning','ageing','criteria','source_ids','purpose','notes','supersedes','actor','reason'}
        if set(data)-allowed:raise ValueError('Unsupported development-trial plan fields')
        text(data.get('name'),'Trial name');purpose=data.get('purpose','research')
        links=identifiers([] if parents is None else parents,'parents')[:]
        definition=self.ref(data.get('definition_id'),'material_definition');order=self.ref(data.get('work_order_id'),'work_order')
        application=self.ref(data.get('application_profile_id'),'application_profile');links += [definition['id'],order['id'],application['id']]
        order_data=order['payload'];lot=self.ref(order_data.get('lot_id'),'lot');grade=self.ref(lot['payload'].get('grade_id'),'grade')
        material=self.ref(grade['payload'].get('material_id'),'material');part=self.ref(order_data.get('part_id'),'part')
        if part['payload'].get('process') not in PROCESSES:raise ValueError('Development trial supports injection, blow and LSR moulding routes')
        if definition['payload'].get('material_id')!=material['id']:raise ValueError('Candidate material differs from the manufactured grade material')
        if definition['payload'].get('grade_id') not in (None,grade['id']):raise ValueError('Candidate grade differs from the manufactured grade')
        formulation_id=definition['payload'].get('formulation_id')
        if formulation_id and lot['payload'].get('formulation_id') not in (None,formulation_id):raise ValueError('Trial lot formulation differs from the candidate formulation')
        if order_data.get('material_definition_id') not in (None,definition['id']):raise ValueError('Work order is prebound to another candidate definition')
        scope={key:order_data[key] for key in CORE_SCOPE if key!='grade_id'};scope['grade_id']=grade['id']
        for key in ('build_configuration_id','sku_id'):
            if key in order_data:scope[key]=order_data[key]
        scope=self.service.lifecycle.scope(scope,complete=True)
        recipe=self.ref(order_data['recipe_id'],'recipe')
        prescribed=deepcopy(recipe['payload'].get('parameters'))
        if not isinstance(prescribed,dict) or not 1<=len(prescribed)<=64:raise ValueError('Trial recipe requires 1–64 prescribed parameters')
        for name,quantity in prescribed.items():
            text(name,'Process parameter',200);obj(quantity,'Prescribed quantity');number(quantity.get('value'),'Prescribed value');text(quantity.get('unit'),'Prescribed unit',80)
            convert_measurement(quantity['value'],quantity['unit'],quantity['unit'])
            if 'tolerance' in quantity:number(quantity['tolerance'],'Prescribed tolerance',0)
        conditioning=environment(data.get('conditioning'),'conditioning');ageing=environment(data.get('ageing'),'ageing')
        criteria=self._criteria(data.get('criteria'),conditioning,ageing)
        source_ids=identifiers(data.get('source_ids',[]),'source_ids',64,True)
        for key in source_ids:self.ref(key,{'source','evidence_artifact','claim'})
        links += source_ids+[lot['id'],grade['id'],material['id'],recipe['id']]+list(scope.values())
        if data.get('supersedes'):
            previous=self.ref(data['supersedes'],'development_trial_plan');links.append(previous['id'])
            if previous['payload']['application_profile_id']!=application['id']:raise ValueError('Trial revision must retain its application identity')
            text(data.get('actor'),'Revision actor');text(data.get('reason'),'Revision reason',10000)
        if 'notes' in data:text(data['notes'],'Trial notes',10000)
        bindings={key:self.ref(key)['hash'] for key in dict.fromkeys(links)}
        payload=dict(data,schema='polyforge.development_trial_plan/0.1',scope=scope,material_id=material['id'],grade_id=grade['id'],lot_id=lot['id'],
            formulation_id=formulation_id,formulation_status='declared' if formulation_id else 'unreported',
            process=part['payload']['process'],prescribed_parameters=prescribed,conditioning=conditioning,ageing=ageing,criteria=criteria,
            bound_record_hashes=bindings,status='planned',physical_execution_authorized=False)
        return self._retain('development_trial_plan',payload,links,purpose)['record']

    def _load(self,key,purpose=None):
        record=self.ref(key,'development_trial_plan');p=record['payload'];purpose=p['purpose'] if purpose is None else purpose
        require_use(self.ledger,[record['id']],purpose)
        for identity,expected in p['bound_record_hashes'].items():
            if self.ref(identity)['hash']!=expected:raise ValueError('Frozen development-trial input changed')
        return record,purpose

    def _protocol(self,record):
        p=record['payload'];definition=self.ref(p['definition_id'],'material_definition');order=self.ref(p['work_order_id'],'work_order')
        diagnostics=[];warnings=[]
        if definition['payload'].get('grade_id')!=p['grade_id']:diagnostics.append('Candidate definition lacks the exact manufactured grade binding')
        if p['formulation_id'] is not None and self.ref(p['lot_id'],'lot')['payload'].get('formulation_id')!=p['formulation_id']:
            diagnostics.append('Declared candidate formulation is not explicitly bound to the manufactured trial lot')
        for field in ('conditioning','ageing'):
            if not known(p[field]):diagnostics.append('Explicit '+field+' revision/conditions remain unknown')
        if any(not known(c['conditions']) for c in p['criteria']):diagnostics.append('One or more response measurement conditions remain unknown')
        if any('tolerance' not in q for q in p['prescribed_parameters'].values()):diagnostics.append('Every prescribed process parameter needs an explicit development tolerance')
        if order['payload'].get('material_definition_id')!=definition['id']:warnings.append('Legacy work order lacks a prebound material definition; its inspections cannot enter the material-discovery dataset automatically')
        if p['formulation_id'] is None:warnings.append('Formulation is unreported; results apply only to the exact declared grade and trial context')
        return {'schema':'polyforge.development_trial_protocol/0.1','plan_id':record['id'],'plan_hash':record['hash'],
            'status':'blocked' if diagnostics else 'ready','diagnostics':diagnostics,'warnings':warnings,
            'definition_id':p['definition_id'],'material_id':p['material_id'],'grade_id':p['grade_id'],'formulation_id':p['formulation_id'],
            'work_order_id':p['work_order_id'],'application_profile_id':p['application_profile_id'],'lot_id':p['lot_id'],'scope':p['scope'],
            'process':p['process'],'prescribed_parameters':p['prescribed_parameters'],'conditioning':p['conditioning'],'ageing':p['ageing'],'criteria':p['criteria'],
            'execution_ready':False,'requires_operator_and_bound_cell':True,
            'limitations':['Ready means complete declared research protocol, not a connected or validated manufacturing cell.',
                'No setpoint, machine command, automatic synthesis or product release is dispatched.']}

    def compile(self,data):
        if set(data)-{'plan_id','purpose'}:raise ValueError('Unsupported trial compilation fields')
        record,purpose=self._load(data.get('plan_id'),data.get('purpose'))
        return self._retain('development_trial_protocol',self._protocol(record),[record['id']],purpose)

    def _cycles(self,p,records):
        rows=[];ignored=[];counts={key:0 for key in ('completed','rejected','interrupted')}
        for record in records:
            c=record['payload']
            if c.get('work_order_id')!=p['work_order_id']:
                ignored.append({'cycle_id':record['id'],'reason':'Cycle work order differs from the exact trial'});continue
            status=c.get('status')
            if status not in counts:raise ValueError('Retained cycle has an invalid outcome')
            counts[status]+=1;deviations=[];missing=[]
            actuals=obj(c.get('actuals'),'Cycle actuals')
            for name,prescribed in p['prescribed_parameters'].items():
                actual=actuals.get(name)
                if not isinstance(actual,dict) or actual.get('value') is None:
                    missing.append({'parameter':name,'reason':'Actual process quantity is unknown'});continue
                try:value=convert_measurement(actual['value'],actual.get('unit'),prescribed['unit'])
                except (ValueError,TypeError,KeyError) as exc:
                    missing.append({'parameter':name,'reason':str(exc)});continue
                tolerance=prescribed.get('tolerance');delta=value-prescribed['value']
                deviations.append({'parameter':name,'prescribed':prescribed['value'],'actual':value,'delta':delta,'unit':prescribed['unit'],
                    'tolerance':tolerance,'within_tolerance':None if tolerance is None else abs(delta)<=tolerance})
            rows.append({'cycle_id':record['id'],'cycle_number':c.get('cycle_number'),'status':status,'nature':c.get('nature'),
                'deviations':deviations,'missing_parameters':missing,'unprescribed_parameters':sorted(set(actuals)-set(p['prescribed_parameters']))})
        incomplete=sum(bool(r['missing_parameters']) or any(d['within_tolerance'] is None for d in r['deviations']) for r in rows)
        outside=sum(any(d['within_tolerance'] is False for d in r['deviations']) for r in rows)
        status='outside_declared_window' if outside or counts['rejected'] or counts['interrupted'] else 'inconclusive' if not rows or incomplete else 'within_declared_window'
        return {'status':status,'counts':counts,'cycles':rows,'ignored_cycles':ignored,'missing_actual_cycles':incomplete,'outside_tolerance_cycles':outside}

    def _context(self,record,p,selected_cycles):
        value=record['payload'];extra=[]
        if record['kind']=='inspection':
            cycle=self.ref(value.get('cycle_id'),'cycle');extra.append(cycle['id'])
            if cycle['id'] not in selected_cycles:return None,extra,'Inspection cycle was not explicitly selected for this trial'
            if cycle['payload'].get('work_order_id')!=p['work_order_id']:return None,extra,'Inspection work order differs from the trial'
            if value.get('nature')!=cycle['payload'].get('nature'):return None,extra,'Inspection and cycle evidence origins differ'
            if cycle['payload'].get('status') not in {'completed','rejected','interrupted'}:return None,extra,'Cycle outcome is malformed'
            context={'cycle_id':cycle['id'],'lot_id':p['lot_id'],'status':cycle['payload']['status']}
        else:
            if not value.get('specimen_id'):return None,extra,'Observation lacks a retained specimen/execution link'
            specimen=self.ref(value['specimen_id'],'specimen');execution=self.ref(specimen['payload'].get('execution_id'),'execution');extra += [specimen['id'],execution['id']]
            if execution['payload'].get('work_order_id')!=p['work_order_id']:return None,extra,'Observation execution belongs to another or unbound work order'
            if execution['payload'].get('status')!='completed':return None,extra,'Observation execution is incomplete'
            if specimen['payload'].get('lot_id')!=p['lot_id']:return None,extra,'Observation specimen lot differs from trial lot'
            if specimen['payload'].get('method_revision')!=value.get('method_revision') or canonical(specimen['payload'].get('conditions'))!=canonical(value.get('conditions')):
                return None,extra,'Specimen method or conditions differ from the observation'
            if value.get('nature')!=execution['payload'].get('nature'):return None,extra,'Observation and execution evidence origins differ'
            context={'specimen_id':specimen['id'],'execution_id':execution['id'],'lot_id':p['lot_id'],'status':'completed'}
        scope=value.get('scope',{})
        if not isinstance(scope,dict):return None,extra,'Measurement scope is malformed'
        if any(key in scope and scope[key]!=expected for key,expected in dict(p['scope'],lot_id=p['lot_id'],material_definition_id=p['definition_id']).items()):
            return None,extra,'Measurement candidate/grade/process/lot scope conflicts with trial'
        return context,extra,None

    def _response(self,record,criterion,context):
        p=record['payload'];row={'evidence_id':record['id'],'kind':record['kind'],'nature':p.get('nature'),
            'qualifier':p.get('qualifier','='),'context':context,'value':None,'uncertainty':None,'unit':criterion['unit']}
        if p.get('value') is None:return dict(row,status='missing',reason='Response value remains unknown')
        qualifier=row['qualifier']
        if qualifier not in {'=','<','<=','>','>='}:return dict(row,status='unresolved',reason='Unsupported retained reporting qualifier')
        try:
            if criterion['quantity_kind']=='temperature_interval':value=convert_feature_quantity(p['value'],p.get('unit'),criterion['unit'],'temperature_interval')
            else:value=convert_measurement(p['value'],p.get('unit'),criterion['unit'])
        except (ValueError,TypeError,KeyError) as exc:return dict(row,status='unresolved',reason=str(exc))
        if qualifier!='=':return dict(row,status='censored',reported_bound={'value':value,'unit':criterion['unit'],'qualifier':qualifier},reason='Censor bound retained without conversion to a point label')
        row['value']=value
        if p.get('uncertainty') is None:return dict(row,status='inconclusive',reason='Explicit response uncertainty is missing')
        try:
            u=number(p['uncertainty'],'Response uncertainty',0);source=p.get('uncertainty_unit',p.get('unit'))
            if source!=criterion['unit']:
                u=convert_feature_quantity(u,source,criterion['unit'],'temperature_interval' if criterion['unit'] in TEMP_UNITS else 'generic')
        except (ValueError,TypeError,KeyError) as exc:return dict(row,status='unresolved',reason=str(exc))
        row['uncertainty']=u
        if ('min' in criterion and value+u<criterion['min']) or ('max' in criterion and value-u>criterion['max']):status='outside_declared_bounds'
        elif ('min' not in criterion or value-u>=criterion['min']) and ('max' not in criterion or value+u<=criterion['max']):status='within_declared_bounds'
        else:status='inconclusive'
        return dict(row,status=status)

    def assess(self,data):
        if set(data)-{'plan_id','compilation_id','cycle_ids','inspection_ids','observation_ids','purpose'}:raise ValueError('Unsupported trial assessment fields')
        plan,purpose=self._load(data.get('plan_id'),data.get('purpose'));p=plan['payload'];protocol=self._protocol(plan);parents=[plan['id']]
        if data.get('compilation_id'):
            compiled=self.ref(data['compilation_id'],'development_trial_protocol');parents.append(compiled['id'])
            if compiled['payload'].get('plan_id')!=plan['id'] or compiled['payload'].get('plan_hash')!=plan['hash']:raise ValueError('Trial compilation belongs to a different plan revision')
        cycle_ids=identifiers(data.get('cycle_ids',[]),'cycle_ids',MAX_CYCLES)
        response_ids=identifiers(data.get('inspection_ids',[]),'inspection_ids',MAX_RESPONSES)+identifiers(data.get('observation_ids',[]),'observation_ids',MAX_RESPONSES)
        if len(response_ids)>MAX_RESPONSES or len(p['criteria'])*len(response_ids)>8192:raise ValueError('Trial response evaluation exceeds its bounded budget')
        cycles=[self.ref(key,'cycle') for key in cycle_ids]
        records=[self.ref(key,'inspection') for key in data.get('inspection_ids',[])]+[self.ref(key,'observation') for key in data.get('observation_ids',[])]
        parents += cycle_ids+response_ids;require_use(self.ledger,parents,purpose)
        process=self._cycles(p,cycles);contexts={};ignored=[]
        for record in records:
            context,extra,reason=self._context(record,p,set(cycle_ids));parents+=extra
            if reason:ignored.append({'evidence_id':record['id'],'reason':reason})
            else:contexts[record['id']]=context
        results=[];learning=[];learning_rejections=[]
        for criterion in p['criteria']:
            rows=[]
            for record in records:
                value=record['payload']
                if record['id'] not in contexts or value.get('property')!=criterion['property']:continue
                if value.get('method_revision')!=criterion['method_revision'] or canonical(value.get('conditions'))!=canonical(criterion['conditions']):
                    ignored.append({'evidence_id':record['id'],'criterion_id':criterion['id'],'reason':'Response method/conditioning/ageing/test conditions differ'});continue
                if not known(criterion['conditions']):
                    ignored.append({'evidence_id':record['id'],'criterion_id':criterion['id'],'reason':'Planned measurement conditions contain unknown context'});continue
                row=self._response(record,criterion,contexts[record['id']]);rows.append(row)
                if row['qualifier']!='=' or row['value'] is None or row['uncertainty'] is None:continue
                target={key:deepcopy(criterion[key]) for key in ('property','unit','method_revision','conditions','quantity_kind')}
                try:
                    if protocol['status']!='ready':raise ValueError('Incomplete trial protocol cannot supply automatic learning labels')
                    if process['status']!='within_declared_window':raise ValueError('Missing/out-of-window process actuals cannot automatically label the frozen trial process context')
                    if contexts[record['id']]['status']!='completed':raise ValueError('Rejected/interrupted cycle responses remain retained but are not completed-trial scalar learning labels')
                    self.service.discovery._label(record,target,p['definition_id'],p['lot_id'],'lot',value.get('nature'))
                    if value.get('nature')=='physical':
                        measured,reason=self.service.lifecycle._measurement(record)
                        if measured is None:raise ValueError(reason)
                        if measured['scope']!=p['scope']:raise ValueError('Physical measurement scope differs from frozen trial scope')
                    learning.append({'evidence_id':record['id'],'kind':record['kind'],'definition_id':p['definition_id'],
                        'group_id':p['lot_id'],'grouping_unit':'lot','lot_id':p['lot_id'],'fidelity':value['nature'],'target':target,
                        'observation_binding':{criterion['property']:record['id']}})
                except (ValueError,KeyError,TypeError) as exc:learning_rejections.append({'evidence_id':record['id'],'criterion_id':criterion['id'],'reason':str(exc)})
            exact=[r for r in rows if r['value'] is not None and r['qualifier']=='='];within=sum(r['status']=='within_declared_bounds' for r in rows)
            status='outside_declared_bounds' if any(r['status']=='outside_declared_bounds' for r in rows) else 'within_declared_bounds' if len(exact)>=criterion['min_count'] and len(rows)==len(exact) and all(r['status']=='within_declared_bounds' for r in rows) else 'inconclusive'
            results.append({'criterion':criterion,'status':status,'exact_response_count':len(exact),'within_bound_count':within,
                'censored_response_count':sum(r['status']=='censored' for r in rows),'missing_response_count':max(0,criterion['min_count']-len(rows)),
                'replicates_are_independent_groups':False,'responses':rows})
        # Replicates are never silently averaged or emitted as duplicate GP rows.
        by_property={}
        for entry in learning:
            by_property.setdefault(entry['target']['property'],{})[entry['evidence_id']]=entry
        required={c['property'] for c in p['criteria']};ambiguities=[];bindings={}
        for prop in required:
            choices=list(by_property.get(prop,{}).values())
            if len(choices)==1:bindings[prop]=choices[0]['evidence_id']
            elif choices:ambiguities.append({'property':prop,'evidence_ids':[c['evidence_id'] for c in choices],
                'reason':'Multiple retained replicates require an explicit evidence aggregation/selection policy'})
        fidelities={entry['fidelity'] for entry in learning}
        discovery_rows=[]
        if set(bindings)==required and not ambiguities and len(fidelities)==1:
            discovery_rows=[{'definition_id':p['definition_id'],'group_id':p['lot_id'],'observations':bindings}]
        response_status='outside_declared_bounds' if any(r['status']=='outside_declared_bounds' for r in results) else 'within_declared_bounds' if all(r['status']=='within_declared_bounds' for r in results) else 'inconclusive'
        status='blocked' if protocol['status']=='blocked' else 'requires_review' if 'outside' in process['status'] or response_status=='outside_declared_bounds' else 'ready_for_research_update' if process['status']=='within_declared_window' and response_status=='within_declared_bounds' and learning else 'inconclusive'
        evidence_natures={r['payload'].get('nature','unknown') for r in records+cycles}
        payload={'schema':'polyforge.development_trial_assessment/0.1','plan_id':plan['id'],'plan_hash':plan['hash'],
            'definition_id':p['definition_id'],'material_id':p['material_id'],'grade_id':p['grade_id'],'formulation_id':p['formulation_id'],'formulation_status':p['formulation_status'],
            'work_order_id':p['work_order_id'],'application_profile_id':p['application_profile_id'],'lot_id':p['lot_id'],'scope':p['scope'],
            'status':status,'protocol_status':protocol['status'],'protocol_diagnostics':protocol['diagnostics'],'warnings':protocol['warnings'],
            'process':process,'response_status':response_status,'criteria':results,'ignored_evidence':ignored,
            'cycle_ids':cycle_ids,'inspection_ids':data.get('inspection_ids',[]),'observation_ids':data.get('observation_ids',[]),
            'evidence_nature':next(iter(evidence_natures)) if len(evidence_natures)==1 else 'mixed' if evidence_natures else 'unestablished',
            'learning_handoff':{'eligible_labels':learning,'excluded_labels':learning_rejections,'grouping_unit':'lot',
                'process_assessment_status':process['status'],
                'discovery_row_candidates':discovery_rows,'ambiguous_replicates':ambiguities,
                'process_inspection_ids':list(dict.fromkeys(e['evidence_id'] for e in learning if e['kind']=='inspection')),
                'automatic_retraining':False,'physical_qualification_established':False,
                'downstream_operations':['build_material_dataset','advance_material_research'],
                'policy':'Automatic labels require completed, within-window actual process evidence and exact definition/lot/method/conditions/fidelity. Downstream APIs revalidate their own cohort, target and independence requirements.'},
            'input_digest':digest(data),'limitations':['Research criteria are not a physical qualification disposition or process-window release.',
                'Rejected/interrupted cycles and non-detects remain retained; censored bounds are not scalar learning labels.',
                'No specimen, observation, manufacturing cycle or model update is fabricated by this assessment.',
                'Physical origin declarations are not independent authentication of a machine, instrument, grade or specimen.']}
        return self._retain('development_trial_assessment',payload,parents,purpose)

    def advance(self,data):
        if set(data)-{'assessment_id','actor','reason','decision','next_plan_id','previous_iteration_id','purpose'}:raise ValueError('Unsupported development-trial feedback fields')
        assessment=self.ref(data.get('assessment_id'),'development_trial_assessment');p=assessment['payload'];purpose=data.get('purpose',p['purpose'])
        text(data.get('actor'),'Feedback actor');text(data.get('reason'),'Feedback reason',10000)
        decision=data.get('decision')
        if decision not in {'revise','repeat','stop','request_confirmation'}:raise ValueError('Unsupported development-trial decision')
        if decision=='revise' and not data.get('next_plan_id'):raise ValueError('A revised trial requires an explicit next_plan_id')
        parents=[assessment['id']];next_plan=None
        if data.get('next_plan_id'):
            next_plan,_=self._load(data['next_plan_id'],purpose);parents.append(next_plan['id'])
            if next_plan['payload']['application_profile_id']!=p['application_profile_id']:raise ValueError('A feedback loop must retain the exact application profile')
        previous=data.get('previous_iteration_id');used=set();count=0
        while previous:
            prior=self.ref(previous,'development_trial_iteration');count+=1
            if count>256:raise ValueError('Development feedback chain exceeds its 256-iteration scope')
            if prior['payload']['application_profile_id']!=p['application_profile_id']:raise ValueError('Feedback history belongs to another application')
            if prior['payload']['assessment_id']==assessment['id']:raise ValueError('Trial assessment has already been reviewed in this feedback chain')
            used.update(prior['payload'].get('reviewed_evidence_ids',[]));previous=prior['payload'].get('previous_iteration_id')
        evidence=p['cycle_ids']+p['inspection_ids']+p['observation_ids']
        if used.intersection(evidence):raise ValueError('New feedback must not reuse earlier reviewed cycles or measurements')
        if data.get('previous_iteration_id'):parents.append(data['previous_iteration_id'])
        payload={'schema':'polyforge.development_trial_iteration/0.1','assessment_id':assessment['id'],'plan_id':p['plan_id'],
            'definition_id':p['definition_id'],'application_profile_id':p['application_profile_id'],'actor':data['actor'],'reason':data['reason'],
            'decision':decision,'status':'review_recorded','next_plan_id':next_plan['id'] if next_plan else p['plan_id'] if decision=='repeat' else None,
            'previous_iteration_id':data.get('previous_iteration_id'),'reviewed_evidence_ids':evidence,'assessment_status':p['status'],
            'learning_handoff':deepcopy(p['learning_handoff']),'automatic_retraining':False,'physical_confirmation_scheduled':False,
            'input_digest':digest(data),'limitations':['Reviewed feedback does not execute the next trial or alter a model, recipe or qualification record.',
                'Use the retained eligible bindings with the existing grouped research APIs; their data-volume, prior-evidence and holdout checks still apply.']}
        return self._retain('development_trial_iteration',payload,parents,purpose)

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Development-trial operation'));canonical(data)
        if operation=='compile_development_trial':return self.compile(data)
        if operation=='assess_development_trial':return self.assess(data)
        if operation=='advance_development_trial':return self.advance(data)
        raise ValueError('Unsupported development-trial operation')

    def state(self):
        return {'schema':'polyforge.development_trial_workspace/0.1',
            'collections':{kind:self.ledger.list(kind) for kind in ('development_trial_plan','development_trial_protocol','development_trial_assessment','development_trial_iteration')},
            'machine_write_enabled':False,'production_authorized':False}
