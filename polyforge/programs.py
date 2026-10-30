"""Computational programs over POLYFORGE's existing engines and one runtime.

A program is an immutable composition, not a second scheduler. It expands sealed
research plans, preserves typed operation inputs and binds results by ledger ID.
Program checks distinguish completed calculations from accepted scientific
outcomes. Neither kind of success establishes physical qualification or release.
"""
from copy import deepcopy
import re

from .catalog import catalog
from .jobs import input_record_ids
from .ledger import canonical,digest
from .materials import require_use,derived_nature
from .workflows import Workflows,project_runs,result_value,binding_ports

KINDS=frozenset({'computational_program'})
OPERATIONS=frozenset({'compile_computational_program','require_program_result'})
REVISION='polyforge.computational_platform/0.1'
REFERENCE_FIELDS=frozenset({'material_id','grade_id','definition_id','material_definition_id','work_order_id','part_id',
    'assembly_id','lot_id','tool_id','recipe_id','cycle_id','dataset_id','feature_table_id','model_id','formulation_id',
    'inspection_id','observation_id','spec_id','snapshot_id','scenario_id','assessment_id',
    'design_space_id','plan_id','trial_plan_id','handoff_id','preferred_handoff_id','alternative_handoff_id',
    'application_profile_id','evaluation_id','release_id','window_id','window_assessment_id','change_assessment_id',
    'record_id','geometry_id','scene_id','twin_definition_id','cases_artifact_id','md_simulation_id','rows_artifact_id','proposal_id',
    'policy_id','profile_id','machine_profile_id','confirmation_plan_id','application_review_id','validation_id','machine_fit_id',
    'quote_id','external_assessment_id','provider_id','batch_id','request_id','report_id','manual_review_id','packet_id','session_id','interface_id',
    'structured_artifact_id','original_report_artifact_id','simulation_id','analysis_id','process_screen_id','moulding_plan_id','simulation_policy_id','mix_assessment_id',
    'design_id','compilation_id','cell_profile_id','cnc_machine_id','fit_assessment_id','inspection_assessment_id','feedback_assessment_id','feedback_proposal_id','runtime_probe_id','supersedes_id',
    'primary_machine_id','auxiliary_machine_id','roster_id','recording_id','plan_assessment_id','gateway_import_id','limits_id',
    'screening_id','screening_verification_id','candidate_artifact_id','reference_artifact_id','brief_id','question_id','hypothesis_id','model_artifact_id','requirement_id','result_id','checkpoint_id','mould_plan_id','mould_result_id','inverse_plan_id','pilot_plan_id',
    'stock_id','customer_account_id','reservation_id','entry_id','offer_id','binding_id','receipt_id','account_id',
    'fit_id','prediction_id','query_artifact_id','study_plan_id'})
REFERENCE_LISTS=frozenset({'material_ids','grade_ids','definition_ids','training_definition_ids','candidate_definition_ids',
    'inspection_ids','observation_ids','evaluation_ids','supply_assessment_ids','holdout_lot_ids','holdout_group_ids','cycle_ids','interface_ids',
    'resource_ids','task_ids','evidence_ids','artifact_ids','health_ids','archive_audit_ids','signal_assessment_ids','claim_ids','profile_ids'})


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,limit=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(name+' requires bounded nonempty text')
    return value


def ids(value,name,required=False,limit=256):
    if not isinstance(value,list) or len(value)>limit or required and not value or any(not isinstance(v,str) or not v for v in value) or len(value)!=len(set(value)):
        raise ValueError(name+' requires bounded distinct identifiers')
    return value


def criteria(value):
    if not isinstance(value,list) or len(value)>16:raise ValueError('A stage supports at most 16 explicit result criteria')
    for criterion in value:
        if not isinstance(criterion,dict) or set(criterion)!={'path','equals'}:raise ValueError('Result criteria require path and equals')
        path=criterion['path']
        if not isinstance(path,list) or not 1<=len(path)<=16 or any(isinstance(v,bool) or not isinstance(v,(str,int)) or isinstance(v,int) and v<0 or isinstance(v,str) and not v for v in path):
            raise ValueError('Criterion paths require nonempty keys or nonnegative array indexes')
        canonical(criterion['equals'])
    return value


class ProgramResultRejected(ValueError):
    def __init__(self,message,record_id):
        super().__init__(message);self.result_record_id=record_id


class Programs:
    def __init__(self,service):self.service=service;self.ledger=service.ledger

    def ref(self,identity,kind=None):
        record=self.ledger.get(text(identity,'record ID'))
        if kind and record['kind']!=kind:raise ValueError('Program reference must be '+kind)
        return record

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported computational platform record')
        data=deepcopy(obj(data,'Program'));canonical(data)
        allowed={'name','objective','material_ids','source_ids','evidence_ids','stages','purpose','supersedes','revision_actor','revision_reason','notes',
                 'schema','revision','nature','status','qualification','production_authorized','machine_write_enabled','input_digest','permitted_uses'}
        if set(data)-allowed:raise ValueError('Unsupported computational program fields')
        text(data.get('name'),'Program name');text(data.get('objective'),'Program objective',10000)
        parents=list(parents or [])
        for identity in ids(data.get('material_ids'),'material_ids',True,64):parents.append(self.ref(identity,'material')['id'])
        for identity in ids(data.get('source_ids'),'source_ids',True,64):
            record=self.ref(identity)
            if record['kind'] not in {'source','evidence_artifact'}:raise ValueError('Program source_ids require source text or original artifacts')
            parents.append(identity)
        for identity in ids(data.get('evidence_ids',[]),'evidence_ids'):parents.append(self.ref(identity)['id'])
        text(data.setdefault('purpose','research'),'Program purpose',100)
        if data.get('supersedes'):
            parents.append(self.ref(data['supersedes'],'computational_program')['id'])
            text(data.get('revision_actor'),'Revision actor');text(data.get('revision_reason'),'Revision reason')
        stages=data.get('stages')
        if not isinstance(stages,list) or not 1<=len(stages)<=16:raise ValueError('A program requires 1–16 stages before expansion')
        seen=set()
        for stage in stages:
            obj(stage,'Stage');identity=stage.get('id')
            if not isinstance(identity,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}',identity) or identity in seen:raise ValueError('Stages require unique bounded IDs')
            seen.add(identity);text(stage.setdefault('name',identity),'Stage name')
            ids(stage.setdefault('depends_on',[]),'Stage dependencies',limit=16)
            criteria(stage.setdefault('criteria',[]))
            for key in ids(stage.setdefault('context_ids',[]),'Stage context'):parents.append(self.ref(key)['id'])
            common={'id','name','kind','depends_on','criteria','context_ids'}
            if stage.get('kind')=='material_research':
                if set(stage)-common-{'spec_id'}:raise ValueError('Research stages bind a sealed specification, not input overrides')
                if len(stage['criteria'])>15:raise ValueError('Research stages reserve one of 16 criteria for their mandatory acquisition check')
                parents.append(self.ref(stage.get('spec_id'),'discovery_spec')['id'])
            elif stage.get('kind')=='operation':
                if set(stage)-common-{'operation','input','bindings'}:raise ValueError('Unsupported operation stage fields')
                text(stage.get('operation'),'Stage operation',100);obj(stage.setdefault('input',{}),'Stage input')
                bindings=obj(stage.setdefault('bindings',{}),'Stage bindings')
                for field,binding in bindings.items():
                    if not isinstance(field,str) or not field or field in stage['input'] or not isinstance(binding,dict):
                        raise ValueError('Stage bindings need a distinct missing input field, producer stage and output path')
                    for port in binding_ports(binding,'stage'):
                        text(port['stage'],'Producer stage',48)
                        criteria([{'path':port['path'],'equals':None}])
                for identity in input_record_ids(stage['operation'],stage['input']):parents.append(self.ref(identity)['id'])
            else:raise ValueError('Stage kind must be operation or material_research')
        parents=list(dict.fromkeys(parents))
        data.update(schema='polyforge.computational_program/0.1',revision=REVISION,status='draft',
            nature=derived_nature(self.ledger,parents,default='reported'),qualification='NOT_QUALIFIED',production_authorized=False,machine_write_enabled=False)
        data['input_digest']=digest({k:v for k,v in data.items() if k!='input_digest'})
        return self.ledger.append(kind,data,parents)

    def material_context(self,roots,allowed):
        """Check explicit identity references, without inferring applicability."""
        pending=list(roots);visited=set();materials=set();mismatches=[];positions=0
        while pending:
            identity=pending.pop()
            if identity in visited:continue
            visited.add(identity)
            if len(visited)>4096:raise ValueError('Program identity-reference budget exceeded')
            record=self.ref(identity);payload=record['payload']
            if record['kind']=='material':
                materials.add(identity)
                if identity not in allowed:mismatches.append(identity)
                continue
            if record['kind'] in {'source','evidence_artifact','claim','computational_program'}:continue
            stack=[payload]
            while stack:
                value=stack.pop();positions+=1
                if positions>100000:raise ValueError('Program identity-context budget exceeded')
                if isinstance(value,dict):
                    if isinstance(value.get('id'),str) and isinstance(value.get('kind'),str) and isinstance(value.get('payload'),dict):
                        nested=self.ref(value['id'])
                        if nested['kind']!=value['kind']:raise ValueError('Nested record identity does not match its authoritative kind')
                        pending.append(nested['id'])
                    for key,item in value.items():
                        if key in REFERENCE_FIELDS and isinstance(item,str):pending.append(item)
                        elif key in REFERENCE_LISTS and isinstance(item,list):pending.extend(v for v in item if isinstance(v,str))
                        elif isinstance(item,(dict,list)):stack.append(item)
                elif isinstance(value,list):stack.extend(v for v in value if isinstance(v,(dict,list)))
        return {'status':'mismatch' if mismatches else ('matches_explicit_references' if materials else 'unbound'),
                'material_ids':sorted(materials),'mismatched_material_ids':sorted(mismatches),
                'interpretation':'Only explicit identity references were checked. Physical compatibility, model applicability and process qualification are not established.'}

    def compile(self,data):
        if set(data)-{'program_id'}:raise ValueError('Compile a retained computational program using program_id')
        program=self.ref(data.get('program_id'),'computational_program');source=program['payload'];purpose=source['purpose']
        require_use(self.ledger,[program['id']],purpose)
        stages=source['stages'];known={s['id']:s for s in stages};diagnostics=[];parents=[program['id']];nodes=[];lowered=[]
        def block(stage,message):diagnostics.append({'stage':stage,'message':message})
        remaining={s['id']:set(s['depends_on']) for s in stages};order=[]
        for stage in stages:
            if not set(stage['depends_on'])<=known.keys():block(stage['id'],'Unknown stage dependency')
            for binding in stage.get('bindings',{}).values():
                for port in binding_ports(binding,'stage'):
                    if port['stage'] not in stage['depends_on']:block(stage['id'],'A result producer must be an explicit stage dependency')
            if stage['kind']=='operation' and (stage['operation'] not in self.service.operation_names() or stage['operation'] in OPERATIONS):
                block(stage['id'],'Choose a registered domain operation; recursive program operations are not stages')
        while remaining and not diagnostics:
            ready=[key for key,deps in remaining.items() if deps<=set(order)]
            if not ready:block(None,'Program contains a dependency cycle');break
            for key in ready:order.append(key);del remaining[key]
        if not diagnostics:
            try:
                scope=self.material_context([p for p in program['parents'] if p!=source.get('supersedes')],set(source['material_ids']))
                if scope['status']=='mismatch':block(None,'Explicit material references fall outside the program material_ids: '+', '.join(scope['mismatched_material_ids']))
            except ValueError as exc:block(None,str(exc))
        mapping={};stage_metadata={};position={s['id']:i for i,s in enumerate(stages)}
        if not diagnostics:
            for key in order:
                stage=known[key];prefix=f'p{position[key]:03d}';dependencies=[mapping[dep]['completion'] for dep in stage['depends_on']]
                checks=deepcopy(stage['criteria']);expanded=[];research=None
                if stage['kind']=='material_research':
                    research=self.service.operate('compile_material_research',{'spec_id':stage['spec_id'],'purpose':purpose});parents.append(research['record']['id'])
                    if research['result']['status']!='ready':
                        block(key,'Research specification is blocked');diagnostics.extend({'stage':key,**d} for d in research['result']['diagnostics']);break
                    plan=self.ref(research['result']['workflow_plan_id'],'workflow_plan')['payload'];aliases={n['id']:f'{prefix}_n{i:03d}' for i,n in enumerate(plan['nodes'])}
                    for original in plan['nodes']:
                        node=deepcopy(original);node['id']=aliases[original['id']]
                        node['depends_on']=[aliases[dep] for dep in original['depends_on']]
                        if not node['depends_on']:node['depends_on'].extend(dependencies)
                        for binding in node['bindings'].values():
                            for port in binding_ports(binding):port['node']=aliases[port['node']]
                        expanded.append(node)
                    output=aliases['acquisition']
                    used={dep for n in plan['nodes'] for dep in n['depends_on']}
                    terminals=[aliases[n['id']] for n in plan['nodes'] if n['id'] not in used]
                    checks.insert(0,{'path':['status'],'equals':'proposed'})
                else:
                    output=prefix+'_task';bindings={};deps=list(dependencies)
                    for field,binding in stage['bindings'].items():
                        ports=[]
                        for port in binding_ports(binding,'stage'):
                            producer=mapping[port['stage']]['output'];deps.append(producer)
                            ports.append({'node':producer,'path':port['path']})
                        bindings[field]={'items':ports} if 'items' in binding else ports[0]
                    expanded=[{'id':output,'operation':stage['operation'],'input':deepcopy(stage['input']),
                               'depends_on':list(dict.fromkeys(deps)),'bindings':bindings}]
                    terminals=[output]
                gate=prefix+'_check'
                expanded.append({'id':gate,'operation':'require_program_result','input':{'program_id':program['id'],'criteria':checks,'purpose':purpose},
                    'depends_on':list(dict.fromkeys(terminals+[output])), 'bindings':{'record_id':{'node':output,'path':['record','id']}}})
                nodes.extend(expanded);mapping[key]={'output':output,'completion':gate}
                stage_metadata[key]={'id':key,'name':stage['name'],'kind':stage['kind'],'depends_on':stage['depends_on'],'context_ids':stage['context_ids'],
                    'node_ids':[n['id'] for n in expanded],'output_node_id':output,'completion_node_id':gate,
                    'research_compilation_id':research['record']['id'] if research else None}
                if len(nodes)>32:block(key,'Program exceeds the 32-node workflow budget after expansion');break
        lowered=[stage_metadata[key] for key in order if key in stage_metadata]
        plan=None
        if not diagnostics:
            plan=Workflows.compile_plan(self.service,{'name':source['name']+' · computational program','nodes':nodes},parents)
            if plan['payload']['status']!='ready':diagnostics.extend(plan['payload']['diagnostics'])
        payload={'schema':'polyforge.program_compilation/0.1','revision':REVISION,'program_id':program['id'],'source_digest':digest(source),
            'status':'blocked' if diagnostics else 'ready','diagnostics':diagnostics,'stages':lowered,'node_count':len(nodes),
            'workflow_plan_id':plan['id'] if plan and not diagnostics else None,'purpose':purpose,
            'nature':derived_nature(self.ledger,parents),'qualification':'NOT_QUALIFIED','production_authorized':False,'machine_write_enabled':False,
            'interpretation':'One existing workflow runtime. Scientific acceptance checks and material identity context are explicit; computation does not authorize manufacturing or material substitution.'}
        if plan:parents.append(plan['id'])
        return self.retain('program_compilation',payload,parents)

    def check(self,data):
        if set(data)-{'record_id','program_id','criteria','purpose'}:raise ValueError('Unsupported program result check fields')
        record=self.ref(data.get('record_id'));checks=criteria(data.get('criteria',[]));parents=[record['id']]
        program=self.ref(data['program_id'],'computational_program') if data.get('program_id') else None
        purpose=data.get('purpose',program['payload']['purpose'] if program else 'research')
        if program:
            parents.append(program['id'])
            if purpose!=program['payload']['purpose']:raise ValueError('Program result purpose differs from the frozen program')
        require_use(self.ledger,parents,purpose)
        try:scope=self.material_context([record['id']],set(program['payload']['material_ids'])) if program else None
        except ValueError as exc:scope={'status':'unresolved','diagnostics':[str(exc)],'material_ids':[],'mismatched_material_ids':[]}
        rows=[];root=result_value(record)
        for criterion in checks:
            found=True;value=root
            for part in criterion['path']:
                if isinstance(value,dict) and isinstance(part,str) and part in value:value=value[part]
                elif isinstance(value,list) and isinstance(part,int) and 0<=part<len(value):value=value[part]
                else:found=False;value=None;break
            passed=found and canonical(value)==canonical(criterion['equals'])
            rows.append(dict(criterion,found=found,actual=value,passed=passed))
        passed=all(r['passed'] for r in rows) and (scope is None or scope['status'] not in {'mismatch','unresolved'})
        payload={'schema':'polyforge.program_result_check/0.1','revision':REVISION,'program_id':program['id'] if program else None,'record_id':record['id'],
            'status':'passed' if passed else 'rejected','criteria':rows,'material_context':scope,
            'nature':derived_nature(self.ledger,parents),'qualification':'NOT_QUALIFIED','production_authorized':False,'machine_write_enabled':False,
            'interpretation':'Declared computational result criteria only; this check does not grant physical qualification, material substitution or production release.'}
        result=self.retain('program_result_check',payload,parents)
        if not passed:raise ProgramResultRejected('Program result criteria or explicit material scope were not satisfied',result['record']['id'])
        return result

    def state(self,records=None):
        records=self.ledger.list() if records is None else records;by_id={r['id']:r for r in records};runs=project_runs(records)
        domains=catalog(self.service.operation_names());programs=[]
        superseded={r['payload'].get('supersedes'):r['id'] for r in records if r['kind']=='computational_program' and r['payload'].get('supersedes')}
        for record in records:
            if record['kind']!='computational_program':continue
            source=record['payload'];compilations=[r for r in records if r['kind']=='program_compilation' and r['payload']['program_id']==record['id']]
            compilation=compilations[-1] if compilations else None;compiled=compilation['payload'] if compilation else {}
            plans={r['payload'].get('workflow_plan_id') for r in compilations};history=[r for r in runs if r['plan_id'] in plans]
            current=[r for r in history if r['plan_id']==compiled.get('workflow_plan_id')];latest=current[-1] if current else None
            node_states=latest.get('nodes',{}) if latest else {};stages=[]
            metadata={s['id']:s for s in compiled.get('stages',[])}
            for stage in source['stages']:
                item=metadata.get(stage['id'],{});output=node_states.get(item.get('output_node_id'),{});completion=node_states.get(item.get('completion_node_id'),{})
                status=completion.get('status','pending' if latest else compiled.get('status','draft'))
                if output.get('status') in {'failed','interrupted','cancelled'}:status=output['status']
                if latest and latest['status'] in {'interrupted','cancelled','failed'} and status in {'pending','queued','running'}:
                    status='blocked' if latest['status']=='failed' else latest['status']
                stages.append({'id':stage['id'],'name':stage['name'],'kind':stage['kind'],'depends_on':stage['depends_on'],'status':status,
                    'output_record_id':output.get('result_record_id'),'check_record_id':completion.get('result_record_id'),
                    'context_ids':stage['context_ids'],'node_ids':item.get('node_ids',[])})
            output_ids=[s['output_record_id'] for s in stages if s['output_record_id'] in by_id]
            programs.append({'id':record['id'],'name':source['name'],'objective':source['objective'],'nature':source['nature'],
                'status':latest['status'] if latest else compiled.get('status','draft'),'material_ids':source['material_ids'],
                'compilation_id':compilation['id'] if compilation else None,'workflow_plan_id':compiled.get('workflow_plan_id'),
                'diagnostics':compiled.get('diagnostics',[]),'stages':stages,'latest_run':latest,'runs':history,'output_record_ids':output_ids,
                'supersedes':source.get('supersedes'),'superseded_by':superseded.get(record['id']),
                'qualification':'NOT_QUALIFIED','production_authorized':False,'machine_write_enabled':False})
        return {'schema':'polyforge.computational_platform/0.1','product':'POLYFORGE','domains':domains,'programs':programs,
            'counts':{'programs':len(programs),'active_programs':sum(not p['superseded_by'] for p in programs),'domains':len(domains),
                      'operations':sum(len(d['operations']) for d in domains),'program_runs':sum(len(p['runs']) for p in programs)},
            'qualification':'NOT_QUALIFIED','production_authorized':False,'machine_write_enabled':False}

    def retain(self,kind,payload,parents):
        record=self.ledger.append(kind,payload,list(dict.fromkeys(parents)));return {'result':record['payload'],'record':record}

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Computational platform input'));canonical(data)
        if operation=='compile_computational_program':return self.compile(data)
        if operation=='require_program_result':return self.check(data)
        raise ValueError('Unsupported computational platform operation')
