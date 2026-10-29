"""Read-only residual-cell integration, auxiliary evidence and role routing.

The original machine controller remains the process/motion owner. Export format
support is not a bound LinuxCNC, Machinekit, ROS or physical driver installation.
"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import re

from .ledger import canonical,digest
from .materials import derived_nature,require_use
from .auxiliary_samples import FORMATS,validate_channels,validate_policy,parse_recording,analyze_recording

KINDS=frozenset({'retrofit_plan','retrofit_operator_roster'})
OPERATIONS=frozenset({'assess_retrofit_plan','ingest_auxiliary_recording','analyze_auxiliary_health',
    'route_retrofit_exceptions','prepare_retrofit_review_packet'})
REVISION='polyforge.retrofit/0.1'
ROUTES={'equipment_binding','sample_quality','source_clock','limit_breach','source_data'}
FLAGS={'primary_controller_replacement_authorized':False,'motion_authorized':False,'machine_write_enabled':False,
    'physical_execution_authorized':False,'production_authorized':False,'procurement_authorized':False,
    'external_message_sent':False,'physical_qualification_established':False,'controller_runtime_bound':False}


def obj(value,name,fields=None):
    if not isinstance(value,dict) or fields is not None and set(value)!=set(fields):raise ValueError(name+' requires its exact declared fields')
    return value


def text(value,name,maximum=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum:raise ValueError(name+' requires bounded nonblank text')
    return value


def token(value,name):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}',value):raise ValueError(name+' requires a bounded identifier')
    return value


def ids(value,name,required=False,maximum=64):
    if not isinstance(value,list) or len(value)>maximum or required and not value or any(not isinstance(v,str) or not v for v in value) or len(set(value))!=len(value):raise ValueError(name+' requires bounded distinct IDs')
    return value


def stamp(value):
    try:
        d=datetime.fromisoformat(value.replace('Z','+00:00'))
        if d.utcoffset() is None:raise ValueError()
    except (ValueError,AttributeError,OverflowError) as exc:raise ValueError('as_of requires a timezone-aware ISO timestamp') from exc
    return value


class Retrofit:
    def __init__(self,service):self.service=service;self.ledger=service.ledger;self.artifacts=service.artifacts

    def ref(self,key,kind=None):
        r=self.ledger.get(text(key,'Record ID'))
        if kind and r['kind']!=kind:raise ValueError('Retrofit reference must be '+kind)
        return r

    def rights(self,parents,purpose):
        if purpose!='research':raise ValueError('Retrofit evidence currently supports research purpose only')
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)

    def sources(self,value):
        for key in ids(value,'source_ids',True):
            if self.ref(key)['kind'] not in {'source','claim','evidence_artifact'}:raise ValueError('Retrofit declarations require retained source evidence')
        return value[:]

    def retain(self,kind,payload,parents,purpose='research'):
        parents=list(dict.fromkeys(parents));self.rights(parents,purpose)
        record=self.ledger.append(kind,dict(payload,revision=REVISION,purpose=purpose,nature=derived_nature(self.ledger,parents,default='reported'),
            qualification='NOT_QUALIFIED',**FLAGS),parents)
        return {'record':record,'result':record['payload']}

    def blob(self,content,name,parents,purpose='research',media='application/json'):
        self.rights(parents,purpose)
        return self.artifacts.put(content,name,media,list(dict.fromkeys(parents)),{'nature':derived_nature(self.ledger,parents,default='reported'),
            'capture_channel':'transformation','permitted_uses':[purpose]})

    def sealed(self,record,purpose):
        self.rights([record['id']],purpose);hashes=record['payload'].get('bound_record_hashes')
        if not isinstance(hashes,dict) or set(hashes)!=set(record['parents']) or any(self.ref(key)['hash']!=value for key,value in hashes.items()):raise ValueError('Frozen retrofit source/parent binding changed')

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported retrofit input record')
        p=deepcopy(obj(data,'Retrofit input'));canonical(p);purpose=p.get('purpose','research')
        links=list(ids([] if parents is None else parents,'parents'))+self.sources(p.get('source_ids'));text(p.get('name'),'Name')
        common={'name','source_ids','purpose'}
        if kind=='retrofit_operator_roster':
            if set(p)-common-{'slots'}:raise ValueError('Unsupported operator roster fields')
            slots=p.get('slots')
            if not isinstance(slots,list) or not 2<=len(slots)<=5:raise ValueError('Declare two to five operator-role slots')
            roles=set()
            for row in slots:
                obj(row,'Operator slot',{'role','assignee'});role=token(row['role'],'Operator role')
                if role in roles:raise ValueError('Operator role slots must be distinct')
                roles.add(role)
                if row['assignee'] is not None:text(row['assignee'],'Assignee',200)
            p.update(schema='polyforge.retrofit_operator_roster/0.1',status='source_declared_internal_roles')
        else:
            fields={'primary_machine_id','primary_interface_id','primary_controller_policy','original_controller_revision',
                'auxiliary_machine_id','auxiliary_controller','runtime_revision','robot_integration','streams','roster_id','routes','notes'}
            if set(p)-common-fields or not fields-{'notes'}<=set(p):raise ValueError('Declare all retrofit identity/control/data fields explicitly')
            primary=self.ref(p['primary_machine_id'],'machine');aux=self.ref(p['auxiliary_machine_id'],'machine')
            if primary['id']==aux['id']:raise ValueError('Auxiliary controller retrofit cannot target the primary residual machine')
            if p['primary_controller_policy']!='preserve_oem_controller' or p['original_controller_revision']!=primary['payload']['controller_revision']:
                raise ValueError('Preserve the exact original primary controller revision')
            if not isinstance(p['auxiliary_controller'],str) or p['auxiliary_controller'] not in {'linuxcnc','machinekit','existing_oem','none'}:raise ValueError('Declare the auxiliary controller family without replacing the primary controller')
            if p['runtime_revision'] is not None:text(p['runtime_revision'],'Declared auxiliary runtime revision',200)
            if not isinstance(p['robot_integration'],str) or p['robot_integration'] not in {'none','ros2_telemetry_bridge'}:raise ValueError('Only recorded ROS2 telemetry integration is selected')
            interface=None
            if p['primary_interface_id'] is not None:
                interface=self.ref(p['primary_interface_id'],'interface_capability');i=interface['payload']
                if i['machine_id']!=primary['id'] or i.get('mode')!='read_only' or i.get('writes_enabled') is not False or i.get('protocol') not in {'opcua','euromap63_file','modbus_tcp'}:
                    raise ValueError('Primary data interface must belong to the same exact machine and be read-only')
                links.append(interface['id'])
            roster=self.ref(p['roster_id'],'retrofit_operator_roster');self.sealed(roster,purpose)
            roles={r['role'] for r in roster['payload']['slots']};routes=obj(p['routes'],'Exception routes',ROUTES)
            if any(not isinstance(role,str) or role not in roles for role in routes.values()):raise ValueError('Every exception class must route to a declared operator role')
            streams=p['streams']
            if not isinstance(streams,list) or not 1<=len(streams)<=4:raise ValueError('Declare one to four bounded auxiliary export streams')
            names=set()
            for stream in streams:
                obj(stream,'Auxiliary stream',{'name','format','channels','health_policy'});name=token(stream['name'],'Stream name')
                if name in names:raise ValueError('Auxiliary stream names must be distinct')
                names.add(name)
                if not isinstance(stream['format'],str) or stream['format'] not in FORMATS:raise ValueError('Unsupported auxiliary telemetry format')
                if stream['format']=='ros2_joint_state' and p['robot_integration']!='ros2_telemetry_bridge':raise ValueError('ROS2 data requires an explicitly selected telemetry bridge')
                if stream['format'] in {'linuxcnc_status','machinekit_status'} and stream['format']!=p['auxiliary_controller']+'_status':raise ValueError('Recorded status format must match the selected auxiliary controller family')
                stream['channels']=validate_channels(stream['channels']);stream['health_policy']=validate_policy(stream['health_policy'],stream['channels'])
                if stream['format']=='ros2_joint_state' and any(c['source_unit']!=('m' if c['joint_type']=='prismatic' else 'rad') for c in stream['channels']):raise ValueError('ROS2 position mappings need explicit metre/radian source units')
            for key in p['source_ids']:
                evidence=self.ref(key)['payload']
                for field in ('primary_machine_id','auxiliary_machine_id'):
                    if evidence.get(field) is not None and evidence[field]!=p[field]:raise ValueError('Typed retrofit source evidence belongs to another machine')
            if p.get('notes') is not None:text(p['notes'],'Notes',4000)
            links += [primary['id'],aux['id'],roster['id']]
            p.update(schema='polyforge.retrofit_plan/0.1',status='frozen_read_only_integration_plan',primary_machine_hash=primary['hash'],
                auxiliary_machine_hash=aux['hash'],primary_interface_hash=interface['hash'] if interface else None,roster_hash=roster['hash'])
        links=list(dict.fromkeys(links));self.rights(links,purpose);p['bound_record_hashes']={key:self.ref(key)['hash'] for key in links}
        return self.retain(kind,p,links,purpose)['record']

    def plan(self,key,purpose):
        p=self.ref(key,'retrofit_plan');self.sealed(p,purpose);return p

    def stream(self,plan,name):
        token(name,'Stream name')
        selected=next((s for s in plan['payload']['streams'] if s['name']==name),None)
        if selected is None:raise ValueError('Stream is not selected by the exact retrofit plan')
        return selected

    def _assessment(self,data):
        if set(data)-{'plan_id','purpose'}:raise ValueError('Unsupported retrofit assessment input')
        purpose=data.get('purpose','research');plan=self.plan(data.get('plan_id'),purpose);p=plan['payload']
        checks=[{'code':'primary_controller_preserved','status':'within','controller_revision':p['original_controller_revision']},
            {'code':'auxiliary_target_distinct','status':'within','machine_id':p['auxiliary_machine_id']},
            {'code':'primary_read_interface','status':'within' if p['primary_interface_id'] is not None else 'unresolved'},
            {'code':'auxiliary_runtime_revision','status':'declared_unverified' if p['runtime_revision'] is not None else 'unresolved'},
            {'code':'physical_equipment_binding','status':'unresolved'},
            {'code':'recorded_export_formats','status':'within','formats':[s['format'] for s in p['streams']]}]
        return {'schema':'polyforge.retrofit_plan_assessment/0.1','status':'hold_for_equipment_binding','plan_id':plan['id'],'plan_hash':plan['hash'],
            'primary_machine_id':p['primary_machine_id'],'auxiliary_machine_id':p['auxiliary_machine_id'],
            'checks':checks,'read_only_contract_supported':p['primary_interface_id'] is not None,
            'runtime_installation_claimed':False,'robot_motion_or_collision_model_bound':False,'primary_controller_rewritten':False,
            'input_snapshot':deepcopy(data),'input_digest':digest(data)},[plan['id']],purpose

    def assess(self,data):
        result,parents,purpose=self._assessment(data);return self.retain('retrofit_plan_assessment',result,parents,purpose)

    def _recording(self,data):
        if set(data)-{'plan_id','stream','artifact_id','purpose'}:raise ValueError('Unsupported auxiliary recording input')
        purpose=data.get('purpose','research');plan=self.plan(data.get('plan_id'),purpose);stream=self.stream(plan,data.get('stream'))
        artifact=self.ref(data.get('artifact_id'),'evidence_artifact');parents=[plan['id'],artifact['id']];self.rights(parents,purpose)
        context={'plan_id':plan['id'],'machine_id':plan['payload']['auxiliary_machine_id'],
            'auxiliary_machine_id':plan['payload']['auxiliary_machine_id'],'stream':stream['name'],'format':stream['format']}
        for key,expected in context.items():
            if artifact['payload'].get(key) is not None and artifact['payload'][key]!=expected:raise ValueError('Typed auxiliary recording belongs to another exact machine/plan/stream')
        if artifact['payload'].get('size_bytes',0)>1024*1024:raise ValueError('Auxiliary recording exceeds1MiB')
        raw=self.artifacts.read(artifact['id']);parsed=parse_recording(raw,stream['format'],stream['channels'])
        return parsed,plan,artifact,stream,parents,purpose

    def ingest(self,data):
        parsed,plan,artifact,stream,parents,purpose=self._recording(data)
        blob=self.blob(canonical(parsed).encode(),'normalized-auxiliary-recording.json',parents,purpose);parents.append(blob['id'])
        return self.retain('auxiliary_recording',{'schema':'polyforge.auxiliary_recording_result/0.1','status':'retained',
            'plan_id':plan['id'],'plan_hash':plan['hash'],'stream':stream['name'],'format':stream['format'],
            'auxiliary_machine_id':plan['payload']['auxiliary_machine_id'],'original_artifact_id':artifact['id'],
            'original_sha256':artifact['payload']['sha256'],'artifact_id':blob['id'],'artifact_sha256':blob['payload']['sha256'],
            'sample_count':parsed['sample_count'],'clock_domain':parsed['clock_domain'],'input_snapshot':deepcopy(data),'input_digest':digest(data)},parents,purpose)

    def _read_recording(self,key,purpose):
        record=self.ref(key,'auxiliary_recording');self.rights([record['id']],purpose);p=record['payload']
        parsed,plan,original,stream,parents,_=self._recording(p['input_snapshot'])
        if p.get('plan_id')!=plan['id'] or p.get('plan_hash')!=plan['hash'] or p.get('stream')!=stream['name'] or p.get('original_artifact_id')!=original['id'] or p.get('original_sha256')!=original['payload']['sha256'] or not set(parents)<=set(record['parents']):
            raise ValueError('Auxiliary result does not reproduce its exact source context')
        artifact=self.ref(p.get('artifact_id'),'evidence_artifact');self.rights([artifact['id']],purpose)
        if artifact['id'] not in record['parents']:raise ValueError('Normalized auxiliary artifact is outside result lineage')
        raw=self.artifacts.read(artifact['id'])
        if hashlib.sha256(raw).hexdigest()!=p.get('artifact_sha256') or raw!=canonical(parsed).encode():raise ValueError('Normalized auxiliary data differs from its original recording')
        return record,parsed,plan,stream

    def _health(self,data):
        if set(data)-{'recording_id','as_of','purpose'}:raise ValueError('Unsupported auxiliary health input')
        purpose=data.get('purpose','research');record,parsed,plan,stream=self._read_recording(data.get('recording_id'),purpose)
        result=analyze_recording(parsed,stream['health_policy'],stamp(data.get('as_of')))
        return dict(result,schema='polyforge.auxiliary_health_assessment/0.1',recording_id=record['id'],plan_id=plan['id'],plan_hash=plan['hash'],
            stream=stream['name'],input_snapshot=deepcopy(data),input_digest=digest(data)),[record['id'],plan['id']],purpose

    def health(self,data):
        result,parents,purpose=self._health(data);return self.retain('auxiliary_health_assessment',result,parents,purpose)

    def _replay(self,record,method,purpose):
        self.rights([record['id']],purpose);result,parents,_=method(record['payload']['input_snapshot'])
        if any(canonical(record['payload'].get(k))!=canonical(v) for k,v in result.items()) or not set(parents)<=set(record['parents']):raise ValueError('Retained retrofit decision cannot be reproduced from its original evidence')
        return result

    def _route(self,data):
        if set(data)-{'plan_assessment_id','health_ids','signal_assessment_ids','gateway_import_id','as_of','purpose'}:raise ValueError('Unsupported exception routing input')
        purpose=data.get('purpose','research');as_of=stamp(data.get('as_of'));assessment=self.ref(data.get('plan_assessment_id'),'retrofit_plan_assessment')
        base=self._replay(assessment,self._assessment,purpose);plan=self.plan(base['plan_id'],purpose);p=plan['payload']
        roster=self.ref(p['roster_id'],'retrofit_operator_roster');self.sealed(roster,purpose);parents=[plan['id'],assessment['id'],roster['id']]
        slots={s['role']:s['assignee'] for s in roster['payload']['slots']};cases=[];grouped={}
        def case(category,code,origin,severity='review',detail=None):
            signal=next((detail[k] for k in ('channel_id','signal_key','stream') if isinstance(detail.get(k),str)),None) if isinstance(detail,dict) else None
            key=(category,code,origin,signal)
            sample=detail.get('sample_index') if isinstance(detail,dict) else None
            if key in grouped:
                row=grouped[key];row['occurrence_count']+=1
                if sample is not None and sample not in row['sample_indices']:row['sample_indices'].append(sample)
                return
            if len(cases)>=4096:raise ValueError('Exception review exceeds4096 distinct cases')
            role=p['routes'][category];row={'category':category,'code':code,'origin_record_id':origin,'severity':severity,
                'assigned_role':role,'assignee':slots[role],'assignment_status':'assigned_internal_role' if slots[role] is not None else 'unassigned_role',
                'detail':deepcopy(detail),'detail_semantics':'First occurrence; all original checks remain in the referenced source result.',
                'occurrence_count':1,'sample_indices':[] if sample is None else [sample],
                'notification_sent':False,'machine_action_authorized':False}
            grouped[key]=row;cases.append(row)
        case('equipment_binding','physical_controller_runtime_unbound',assessment['id'],detail=base['checks'])
        seen=set()
        for key in ids(data.get('health_ids'),'health_ids',True,4):
            record=self.ref(key,'auxiliary_health_assessment');r=self._replay(record,self._health,purpose)
            if r['plan_id']!=plan['id'] or r['plan_hash']!=plan['hash'] or r['as_of']!=as_of or r['stream'] in seen:raise ValueError('Exception health inputs must bind distinct streams of the exact plan and as_of')
            seen.add(r['stream']);parents.append(record['id'])
            for check in r['checks']:
                if check['status']=='within':continue
                code=check['code'];category='limit_breach' if check['status']=='breach' else 'sample_quality' if code in {'bad_quality','unknown_quality','missing_value','no_eligible_samples'} else 'source_clock' if any(word in code for word in ('clock','timestamp','fresh','interval','gap','capture','source_after','order','slew_samples')) else 'source_data'
                case(category,code,record['id'],'hold_for_review' if check['status']=='breach' else 'review',check)
        for stream in p['streams']:
            if stream['name'] not in seen:case('source_data','missing_stream_health',plan['id'],detail={'stream':stream['name']})
        monitors=set()
        for key in ids(data.get('signal_assessment_ids',[]),'signal_assessment_ids',False,8):
            record=self.ref(key,'signal_drift_assessment');r=self.service.signal_drift.replay(record,purpose)
            if r['retrofit_plan_id']!=plan['id'] or r['as_of']!=as_of or r['plan_id'] in monitors:
                raise ValueError('Signal drift assessments require distinct exact monitors, retrofit plan and review time')
            monitors.add(r['plan_id']);parents.append(record['id'])
            detail={k:r[k] for k in ('plan_id','stream','channel_id','unit','status','signal_count','excluded_count','insufficient_sample_count')}
            if r['status']=='threshold_breach':case('limit_breach','statistical_signal_drift',record['id'],'hold_for_review',detail)
            if r['status']=='unresolved' or r['excluded_count'] or r['insufficient_sample_count'] or any(check['status']=='unresolved' for check in r['checks']):
                case('source_data','signal_drift_unresolved_samples',record['id'],detail=detail)
        if data.get('gateway_import_id') is None:
            case('source_data','primary_read_capture_not_selected',plan['id'])
        else:
            capture=self.ref(data['gateway_import_id'],'gateway_import');self.rights([capture['id']],purpose)
            if capture['payload']['interface_id']!=p['primary_interface_id']:raise ValueError('Primary read capture belongs to another exact interface')
            artifact=self.ref(capture['payload']['artifact_id'],'evidence_artifact');self.rights([artifact['id']],purpose)
            if artifact['id'] not in capture['parents']:raise ValueError('Primary read artifact is outside capture lineage')
            raw=self.artifacts.read(artifact['id']);interface=self.ref(p['primary_interface_id'],'interface_capability');session=self.ref(capture['payload']['session_id'],'acquisition_session')
            if interface['payload']['protocol']!='modbus_tcp':raise ValueError('The selected primary capture review currently supports the explicit Modbus snapshot contract')
            snapshot=json.loads(raw);normalized,metadata,details=self.service.gateway.normalize_modbus_capture(snapshot,interface,session)
            if canonical(snapshot.get('normalized_samples'))!=canonical(details) or canonical(snapshot.get('normalized_signal_metadata'))!=canonical(metadata):raise ValueError('Primary Modbus normalization differs from original read bytes')
            for detail in details:
                for reason in detail['unknown_reasons']:case('sample_quality' if 'quality' in reason or 'value' in reason else 'source_clock',reason,capture['id'],detail=detail)
                timestamp=detail['source_timestamp']
                if timestamp is not None:
                    age=(datetime.fromisoformat(as_of.replace('Z','+00:00'))-datetime.fromisoformat(timestamp.replace('Z','+00:00'))).total_seconds()
                    if age<0 or age>session['payload']['freshness_timeout_s']:case('source_clock','primary_source_after_review' if age<0 else 'stale_primary_source_at_review',capture['id'],detail={'signal_key':detail['signal_key'],'source_age_s':age})
            for cycle_id in capture['payload']['cycle_ids']:
                cycle=self.ref(cycle_id,'cycle');expected=self.service.gateway._cycle_data(dict(snapshot['cycle_association'],**normalized),session,interface)
                if any(canonical(cycle['payload'].get(k))!=canonical(v) for k,v in expected.items()):raise ValueError('Captured cycle differs from normalized read evidence')
            parents += [capture['id'],artifact['id']]
        return {'schema':'polyforge.retrofit_exception_report/0.1','status':'review_required','plan_id':plan['id'],'plan_hash':plan['hash'],
            'as_of':as_of,'cases':cases,'case_count':len(cases),'unassigned_count':sum(c['assignee'] is None for c in cases),
            'queue_semantics':'Retained internal operator-role assignments; no background notification or machine command.',
            'input_snapshot':deepcopy(data),'input_digest':digest(data)},parents,purpose

    def route(self,data):
        result,parents,purpose=self._route(data);return self.retain('retrofit_exception_report',result,parents,purpose)

    def _archive_audit(self,record,purpose):
        from .engineering_sources import inventory_zip
        self.rights([record['id']],purpose);p=record['payload'];original=self.ref(p.get('artifact_id'),'evidence_artifact')
        index=self.ref(p.get('index_artifact_id'),'evidence_artifact');self.rights([original['id'],index['id']],purpose)
        if not {original['id'],index['id']}<=set(record['parents']):raise ValueError('Archive audit must retain original ZIP and source-index lineage')
        if p.get('archive_record_hash')!=original['hash']:raise ValueError('Archive source record identity changed')
        replay=inventory_zip(self.artifacts.read(original['id']),profile=p.get('inventory_profile','bounded_source'));replay.update(artifact_id=original['id'],archive_filename=original['payload']['filename'],archive_record_hash=original['hash'])
        if any(canonical(p.get(k))!=canonical(v) for k,v in replay.items() if k!='schema'):raise ValueError('Archive audit differs from original ZIP source inventory')
        raw=self.artifacts.read(index['id'])
        if hashlib.sha256(raw).hexdigest()!=p.get('index_sha256') or raw!=canonical(replay).encode():raise ValueError('Archive index differs from original ZIP evidence')
        return replay

    def packet(self,data):
        if set(data)-{'report_id','archive_audit_ids','purpose'}:raise ValueError('Unsupported retrofit review packet input')
        purpose=data.get('purpose','research');report=self.ref(data.get('report_id'),'retrofit_exception_report');result=self._replay(report,self._route,purpose)
        parents=[report['id']];audits=[]
        for key in ids(data.get('archive_audit_ids'),'archive_audit_ids',True,16):
            record=self.ref(key,'engineering_source_audit');self.rights([record['id']],purpose);a=record['payload']
            self._archive_audit(record,purpose)
            if a.get('runtime_instruction_authority') is not False or a.get('code_executed') is not False or a.get('imported_training_labels') is not False:raise ValueError('Source archives must be audited as nonexecuting references')
            audits.append({'record_id':record['id'],'archive_sha256':a['archive_sha256'],'file_count':a['file_count']});parents.append(record['id'])
        summary={'plan_id':result['plan_id'],'exception_report_id':report['id'],'status':'prepared_for_internal_review','as_of':result['as_of'],
            'source_archives':audits,'cases':result['cases'],'disclosure':'internal_research_only',
            'controller_policy':'Primary residual OEM controller preserved; no auxiliary/robot motion path is supplied.',
            'runtime_boundary':'LinuxCNC/Machinekit/ROS formats are supported; their hardware drivers/runtimes remain unbound.',**FLAGS}
        blob=self.blob(canonical(summary).encode(),'retrofit-internal-review.json',parents,purpose);parents.append(blob['id'])
        return self.retain('retrofit_review_packet',{'schema':'polyforge.retrofit_review_packet/0.1','status':'prepared_for_internal_review',
            'plan_id':result['plan_id'],'report_id':report['id'],'archive_audit_ids':[r['record_id'] for r in audits],
            'artifact_id':blob['id'],'artifact_sha256':blob['payload']['sha256'],'case_count':result['case_count'],
            'input_digest':digest(data),'runtime_boundary':summary['runtime_boundary']},parents,purpose)

    def operate(self,operation,data):
        if not isinstance(data,dict):raise ValueError('Retrofit operation requires an object')
        methods={'assess_retrofit_plan':self.assess,'ingest_auxiliary_recording':self.ingest,'analyze_auxiliary_health':self.health,
            'route_retrofit_exceptions':self.route,'prepare_retrofit_review_packet':self.packet}
        if operation not in methods:raise ValueError('Unsupported retrofit operation')
        return methods[operation](data)

    def state(self):
        kinds=KINDS|{'retrofit_plan_assessment','auxiliary_recording','auxiliary_health_assessment','retrofit_exception_report','retrofit_review_packet'}
        return dict(schema='polyforge.retrofit/0.1',collections={kind:self.ledger.list(kind) for kind in sorted(kinds)},**FLAGS)
