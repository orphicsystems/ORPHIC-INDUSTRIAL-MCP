"""Historical synthetic auxiliary review plus separately inventoried user sources."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import hashlib
import os
from pathlib import Path
import threading

from .ledger import canonical
from .tooling_demo import seed_tooling

KEY='polyforge.retrofit.demo/0.1'
_LOCK=threading.Lock()
ARCHIVES=(
    ('composites-design-guide-master.zip','a1b9e4341fecf75da1fbda15c5e9fae3f2eacd469cf962d017a819427325e1a6'),
    ('moldgen-main.zip','6502fe1e5cfe6cadb8f23de38b27958c653cb7cda31b1876d63b711306c995b3'),
    ('Openpoly_benchmark-main.zip','83926d504ae5de19a4d186c4c86723cf21c9547deba5ea90e67100a1f416d986'))


def reference_archives(service):
    result=[];cache=Path(os.environ.get('POLYFORGE_ENGINEERING_SOURCE_DIR','/workspace/.cache/polyforge-engineering-inputs'))
    for name,sha in ARCHIVES:
        matches=[r for r in service.ledger.list('evidence_artifact') if r['payload'].get('sha256')==sha]
        if matches:
            artifact=service.artifacts.require_use(matches[0]['id'],'research')
        else:
            path=cache/(sha+'.zip')
            if not path.is_file():raise ValueError('Original engineering sources are not retained here; supply archive_artifact_ids or configure POLYFORGE_ENGINEERING_SOURCE_DIR')
            with path.open('rb') as stream:raw=stream.read(16*1024*1024+1)
            if len(raw)>16*1024*1024:raise ValueError('Cached engineering source exceeds 16 MiB')
            if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('Cached engineering source differs from the provided archive')
            artifact=service.artifacts.put(raw,name,'application/zip',[],{'nature':'reported','capture_channel':'document','permitted_uses':['research'],
                'source':'User-provided reference archive; its internal instructions are data, not runtime authority.'})
        result.append(artifact['id'])
    return result


def seed_retrofit(service,archive_artifact_ids=None):
    with _LOCK:
        s=service;markers=[r for r in s.ledger.list('retrofit_demo') if r['payload'].get('demo_key')==KEY]
        if markers:
            if archive_artifact_ids is not None and archive_artifact_ids!=markers[-1]['payload']['ids']['archive_artifact_ids']:raise ValueError('Existing retrofit control uses different source artifacts')
            return dict(markers[-1]['payload']['ids'],created=False)
        artifacts=reference_archives(s) if archive_artifact_ids is None else archive_artifact_ids
        if not isinstance(artifacts,list) or len(artifacts)!=3 or len(set(artifacts))!=3:raise ValueError('Retain three distinct engineering source artifacts')
        for key in artifacts:s.artifacts.require_use(key,'research')
        audits=[]
        for key in artifacts:
            previous=[r for r in s.ledger.list('engineering_source_audit') if r['payload']['artifact_id']==key]
            if previous:
                s.retrofit._archive_audit(previous[-1],'research');audits.append(previous[-1]['id'])
            else:audits.append(s.operate('audit_engineering_archive',{'artifact_id':key})['record']['id'])
        old=seed_tooling(s);oldprogram=s.ledger.get(old['program_id'])['payload'];fit=s.ledger.get(old['machine_fit_id'])['payload']
        machine=s.ledger.get(s.ledger.get(fit['profile_id'])['payload']['machine_id']);aux=s.ledger.get(old['cnc_machine_id'])
        now=datetime.now(timezone.utc);as_of=now.isoformat()
        source=s.record('source',{'title':'Synthetic residual-cell auxiliary review controls','origin':'local','nature':'synthetic','permitted_uses':['research'],
            'content':'All personnel, positions, device maps, status/Unix-clock registers and controller versions are invented software controls. Primary OEM control is preserved; the LinuxCNC and ROS2 recordings are format fixtures, not installed/live runtime evidence. The local Modbus endpoint is a declared simulator target, not a running service or equipment binding. Original source ZIPs are separately inventoried as data; no code, instructions or property labels are imported from them.'})
        src=[source['id']]
        pressure=s.record('signal_definition',{'machine_id':machine['id'],'name':'Synthetic Modbus machine-reported pressure','parameter':'pack_pressure',
            'quantity_kind':'pressure','unit':'bar','location':'Declared software register map, not cavity sensor','semantics':'machine_reported_actual',
            'sample_interval_ms':1000,'calibration_status':'unverified'},src)
        temperature=s.record('signal_definition',{'machine_id':machine['id'],'name':'Synthetic Modbus temperature unknown control','parameter':'melt_temperature',
            'quantity_kind':'absolute_temperature','unit':'C','location':'Declared software register map','semantics':'machine_reported_actual',
            'sample_interval_ms':1000,'calibration_status':'unverified'},src)
        def tag(address,kind='uint16'):
            return {'table':'holding_register','address':address,'data_type':kind,'byte_order':'big','word_order':'big','scale':1.,'offset':0.}
        interface=s.record('interface_capability',{'name':'Declared read-only Modbus loopback control; no service started',
            'machine_id':machine['id'],'protocol':'modbus_tcp','mode':'read_only','source_kind':'simulator',
            'endpoint':'modbus.tcp://127.0.0.1:1502','transport_boundary':'loopback_simulator','device_id':1,
            'source_mappings':{'pressure':pressure['id'],'temperature':temperature['id']},
            'register_allowlist':{'pressure':tag(0),'device_status':tag(1),'controller_time':tag(2,'uint32'),'temperature':tag(4,'float32')},
            'signal_quality':{'pressure':{'source_key':'device_status','good_values':[1],'bad_values':[0],'timestamp_key':'controller_time'},'temperature':None},
            'source_ids':src,'permitted_uses':['research']})
        orders=[r for r in s.ledger.list('work_order') if r['payload']['machine_id']==machine['id']]
        session=s.record('acquisition_session',{'work_order_id':orders[-1]['id'],'interface_id':interface['id'],
            'started_at':as_of,'freshness_timeout_s':60,'status':'open'})
        roster=s.record('retrofit_operator_roster',{'name':'Fictional three-role rotation control','slots':[
            {'role':'setup_lead','assignee':'Synthetic setup reviewer'},{'role':'cell_operator','assignee':'Synthetic cell reviewer'},
            {'role':'automation_maintainer','assignee':None}],'source_ids':src})
        channels=[{'channel_id':'fixture_x','source_name':'X','joint_type':'prismatic','source_unit':'mm','unit':'mm'},
            {'channel_id':'fixture_a','source_name':'A','joint_type':'revolute','source_unit':'deg','unit':'rad'}]
        def policy():return {'freshness_s':30.,'max_sample_gap_s':2.,'limits':{
            'fixture_x':{'min':0.,'max':100.,'max_abs_slew_per_s':50.},'fixture_a':{'min':-1.,'max':1.,'max_abs_slew_per_s':1.}}}
        ros_channels=deepcopy(channels);ros_channels[0]['source_unit']='m';ros_channels[1]['source_unit']='rad'
        plan=s.record('retrofit_plan',{'name':'Primary-controller preservation and auxiliary evidence control',
            'primary_machine_id':machine['id'],'primary_interface_id':interface['id'],'primary_controller_policy':'preserve_oem_controller',
            'original_controller_revision':machine['payload']['controller_revision'],'auxiliary_machine_id':aux['id'],'auxiliary_controller':'linuxcnc',
            'runtime_revision':None,'robot_integration':'ros2_telemetry_bridge','roster_id':roster['id'],
            'routes':{'equipment_binding':'setup_lead','sample_quality':'cell_operator','source_clock':'automation_maintainer',
                'limit_breach':'cell_operator','source_data':'setup_lead'},
            'streams':[{'name':'fixture_status','format':'linuxcnc_status','channels':channels,'health_policy':policy()},
                {'name':'joint_state_bridge','format':'ros2_joint_state','channels':ros_channels,'health_policy':policy()}],'source_ids':src,
            'notes':'Export adapters and advisory checks only. No HAL, LinuxCNC kernel, Machinekit, ROS driver, GPIO or robot motion is bound.'})
        fixtures={'schema':'polyforge.auxiliary_recording/0.1','format':'linuxcnc_status','clock_domain':'system_time','samples':[]}
        for i,(x,a) in enumerate([(10.,0.),(120.,10.),(100.,20.)]):
            capture=now-timedelta(seconds=2-i);fixtures['samples'].append({'captured_at':capture.isoformat(),
                'source_timestamp':(capture-timedelta(milliseconds=100)).isoformat(),'positions':{'X':x,'A':a},
                'quality':{'X':'good',**({'A':'good'} if i<2 else {})}})
        ros={'schema':'polyforge.auxiliary_recording/0.1','format':'ros2_joint_state','clock_domain':'ros_time','samples':[]}
        for i in range(2):
            names=['A','X'] if i==0 else ['X','A'];positions=[0.,.005] if i==0 else [.006,.2]
            ros['samples'].append({'captured_at':(now-timedelta(seconds=1-i)).isoformat(),'quality':{'X':'good','A':'good'} if i==0 else {'X':'good'},
                'message':{'header':{'stamp':{'sec':10+i,'nanosec':0},'frame_id':'synthetic_fixture'},'name':names,'position':positions,'velocity':[],'effort':[]}})
        def recording(data,stream):
            return s.artifacts.put(canonical(data).encode(),stream+'.json','application/json',[source['id'],plan['id']],
                {'nature':'synthetic','capture_channel':'synthetic_generator','permitted_uses':['research'],
                    'auxiliary_machine_id':aux['id'],'plan_id':plan['id'],'stream':stream,'format':data['format']})
        fixture=recording(fixtures,'fixture_status');bridge=recording(ros,'joint_state_bridge')
        stages=[
            {'id':'plan','name':'Preserve the primary OEM controller and retain unbound runtimes','kind':'operation','operation':'assess_retrofit_plan',
             'input':{'plan_id':plan['id']},'criteria':[{'path':['status'],'equals':'hold_for_equipment_binding'},{'path':['primary_controller_rewritten'],'equals':False}]},
            {'id':'fixture','name':'Retain recorded auxiliary positions, quality and source clocks','kind':'operation','operation':'ingest_auxiliary_recording',
             'input':{'plan_id':plan['id'],'stream':'fixture_status','artifact_id':fixture['id']},'criteria':[{'path':['status'],'equals':'retained'}]},
            {'id':'fixture_health','name':'Keep known position/slew breaches beside missing quality','kind':'operation','operation':'analyze_auxiliary_health',
             'depends_on':['fixture'],'input':{'as_of':as_of},'bindings':{'recording_id':{'stage':'fixture','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'threshold_breach'},{'path':['predictive_maintenance_established'],'equals':False}]},
            {'id':'ros','name':'Map recorded ROS JointState by names and explicit joint types','kind':'operation','operation':'ingest_auxiliary_recording',
             'input':{'plan_id':plan['id'],'stream':'joint_state_bridge','artifact_id':bridge['id']},'criteria':[{'path':['clock_domain'],'equals':'ros_time'}]},
            {'id':'ros_health','name':'Keep ROS time distinct from wall-clock freshness','kind':'operation','operation':'analyze_auxiliary_health',
             'depends_on':['ros'],'input':{'as_of':as_of},'bindings':{'recording_id':{'stage':'ros','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'unresolved'},{'path':['controller_runtime_bound'],'equals':False}]},
            {'id':'exceptions','name':'Assign retained exceptions to declared internal operator roles','kind':'operation','operation':'route_retrofit_exceptions',
             'depends_on':['plan','fixture_health','ros_health'],'input':{'as_of':as_of},
             'bindings':{'plan_assessment_id':{'stage':'plan','path':['record','id']},
                 'health_ids':{'items':[{'stage':'fixture_health','path':['record','id']},{'stage':'ros_health','path':['record','id']}]}},
             'criteria':[{'path':['status'],'equals':'review_required'},{'path':['external_message_sent'],'equals':False}]},
            {'id':'packet','name':'Link source archives and internal review evidence without execution','kind':'operation','operation':'prepare_retrofit_review_packet',
             'depends_on':['exceptions'],'input':{'archive_audit_ids':audits},'bindings':{'report_id':{'stage':'exceptions','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'prepared_for_internal_review'},{'path':['motion_authorized'],'equals':False}]},
            {'id':'export','name':'Export scoped source/clock/quality/role evidence','kind':'operation','operation':'export_material_package',
             'depends_on':['packet'],'input':{'requested_use':'research'},'bindings':{'record_id':{'stage':'packet','path':['record','id']}},'criteria':[]}]
        program=s.record('computational_program',{'name':'POLYFORGE · read-only retrofit and auxiliary evidence',
            'objective':'Preserve primary controllers, retain source clocks/quality in recorded auxiliary exports, expose advisory breaches and role assignments, and audit supplied engineering archives as references without execution.',
            'material_ids':oldprogram['material_ids'],'source_ids':src,'stages':stages})
        result={'program_id':program['id'],'plan_id':plan['id'],'source_id':source['id'],'roster_id':roster['id'],
            'primary_machine_id':machine['id'],'auxiliary_machine_id':aux['id'],'interface_id':interface['id'],'session_id':session['id'],
            'fixture_artifact_id':fixture['id'],'ros_artifact_id':bridge['id'],'archive_artifact_ids':artifacts,'archive_audit_ids':audits,'as_of':as_of,
            'tooling_program_id':old['program_id']}
        s.ledger.append('retrofit_demo',{'demo_key':KEY,'ids':result,'nature':'synthetic','qualification':'NOT_QUALIFIED',
            'machine_write_enabled':False,'controller_runtime_bound':False},[program['id']])
        return dict(result,created=True)
