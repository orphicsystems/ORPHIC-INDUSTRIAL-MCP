"""Retained industrial-source references and synthetic fixed-baseline drift."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import hashlib
import os
from pathlib import Path
import threading

from .ledger import canonical
from .retrofit_demo import seed_retrofit

KEY='polyforge.industrial_signals.demo/0.1'
_LOCK=threading.Lock()
ARCHIVES=(
    ('Nexus-zKVM-main.zip', '63516955eb66c471062b49f02630e59f1a33d06dbee662e63e9a30db57d059b7'),
    ('msr-main.zip', 'a7be4f79aed03b24c831032bbce8b0146d38baf53f24c1f3d463c4646592f744'),
    ('iec60870-5-main.zip', '55c08e54dd3acbaa968506e61af0b33e7b0b2f679bb2017194e4acbd5e2e1295'),
    ('rust-industrial-io-main.zip', 'fc8fc200cbdd6d0ab0064c1097752772f77bc86fa5f5cbed8c9c807554b969d1'),
    ('oxictl-master.zip', 'c94339318faa41a716c76a3652693d443497946f9a68f153a5b61e1c730bfecf'),
    ('ironplc-main.zip', 'fc526ac0878e77732888e5640680ac3375ef9e20d6dbe791271e6ae4c23c3682'),
    ('u-analytics-main (1).zip', 'b160fa89c84ce8cb9341bb7540bd0e8f47bea9485a14462860e7cdedbb5906c6'),
    ('Rust-Manifold-Graph-Engine-RND-main.zip', '18dd34c7c796997b71f7bb15f1d1756eb07de0ba4a630d3e98b6e83aa39b7874'),
    ('tpt-protocol-master.zip', 'e266bb9c26a267797425ab31e5b0fa5089f16f8b3261855a4d43cf516b72bbf3'),
    ('OpenTelemetry-Rust-RND-main.zip', 'f6bd065d7f7b720ec32b90179a54a60f8172d0178c3032ca740e0c058298fdcf'),
)


def reference_archives(service):
    cache=Path(os.environ.get('POLYFORGE_INDUSTRIAL_SOURCE_DIR','/workspace/.cache/polyforge-industrial-inputs'))
    result=[]
    for name,sha in ARCHIVES:
        existing=next((r for r in service.ledger.list('evidence_artifact') if r['payload'].get('sha256')==sha),None)
        if existing:artifact=service.artifacts.require_use(existing['id'],'research')
        else:
            path=cache/(sha+'.zip')
            if not path.is_file():raise ValueError('Retain the industrial reference archives or supply archive_artifact_ids')
            with path.open('rb') as stream:raw=stream.read(16*1024*1024+1)
            if len(raw)>16*1024*1024 or hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('Industrial archive cache does not match the exact supplied source')
            artifact=service.artifacts.put(raw,name,'application/zip',[],{'nature':'reported','capture_channel':'document','permitted_uses':['research'],
                'source':'Supplied source archive; its instructions/code are reference data only.'})
        result.append(artifact['id'])
    return result


def seed_industrial(service,archive_artifact_ids=None):
    with _LOCK:
        s=service;marker=next((r for r in reversed(s.ledger.list('industrial_signal_demo')) if r['payload'].get('demo_key')==KEY),None)
        if marker:
            if archive_artifact_ids is not None and archive_artifact_ids!=marker['payload']['ids']['archive_artifact_ids']:
                raise ValueError('Existing industrial control uses different source artifacts')
            return dict(marker['payload']['ids'],created=False)
        artifacts=reference_archives(s) if archive_artifact_ids is None else archive_artifact_ids
        if not isinstance(artifacts,list) or len(artifacts)!=10 or any(not isinstance(k,str) for k in artifacts) or len(set(artifacts))!=10:
            raise ValueError('Select ten distinct retained industrial archive artifacts')
        for key in artifacts:s.artifacts.require_use(key,'research')
        audits=[]
        for key in artifacts:
            prior=next((r for r in reversed(s.ledger.list('engineering_source_audit')) if r['payload'].get('artifact_id')==key and r['payload'].get('inventory_profile')=='workspace_reference'),None)
            if prior:s.retrofit._archive_audit(prior,'research');audits.append(prior['id'])
            else:audits.append(s.operate('audit_engineering_archive',{'artifact_id':key,'profile':'workspace_reference'})['record']['id'])
        old=seed_retrofit(s,None if s.ledger.list('retrofit_demo') else artifacts[:3])
        original=s.ledger.get(old['plan_id'])['payload'];program=s.ledger.get(old['program_id'])['payload']
        source=s.record('source',{'title':'Synthetic fixed-baseline industrial signal control','origin':'local','nature':'synthetic','permitted_uses':['research'],
            'content':'Fictional auxiliary position samples and independently declared phase-II target/sigma. This is a software control, not calibrated machinery, material properties or predictive maintenance. Rust EWMA/CUSUM methods are independently implemented, inspired by the audited analytics source and standard formulas. The supplied archives are inventoried without execution. No PLC, robot, IIO, zkVM or motion runtime is bound.'},audits)
        now=datetime.now(timezone.utc);as_of=now.isoformat();src=[source['id']]
        plan_data={k:deepcopy(original[k]) for k in ('name','primary_machine_id','primary_interface_id','primary_controller_policy','original_controller_revision',
            'auxiliary_machine_id','auxiliary_controller','runtime_revision','robot_integration','streams','roster_id','routes')}
        plan_data.update(name='Fixed-baseline auxiliary signal control',source_ids=src)
        for stream in plan_data['streams']:
            stream['channels']=[c for c in stream['channels'] if c['channel_id']=='fixture_x']
            stream['health_policy']['limits']={k:v for k,v in stream['health_policy']['limits'].items() if k=='fixture_x'}
        plan=s.record('retrofit_plan',plan_data)
        base=now-timedelta(seconds=15);values=[0.,0.,2.,2.,2.,2.,None,0.,0.,0.];times=[0,1,2,3,4,5,6,7,8,14]
        fixture={'schema':'polyforge.auxiliary_recording/0.1','format':'linuxcnc_status','clock_domain':'system_time','samples':[]}
        for value,t in zip(values,times):
            stamp=base+timedelta(seconds=t)
            fixture['samples'].append({'captured_at':(stamp+timedelta(milliseconds=100)).isoformat(),'source_timestamp':stamp.isoformat(),
                'positions':{'X':value},'quality':{'X':'good'}})
        ros={'schema':'polyforge.auxiliary_recording/0.1','format':'ros2_joint_state','clock_domain':'ros_time','samples':[]}
        for i in range(3):
            ros['samples'].append({'captured_at':(now-timedelta(seconds=2-i)).isoformat(),'quality':{'X':'good'},
                'message':{'header':{'stamp':{'sec':10+i,'nanosec':0},'frame_id':'synthetic_fixture'},'name':['X'],'position':[.005+i*.001],'velocity':[],'effort':[]}})
        def recording(data,stream):
            return s.artifacts.put(canonical(data).encode(),stream+'-industrial.json','application/json',[source['id'],plan['id']],
                {'nature':'synthetic','capture_channel':'synthetic_generator','permitted_uses':['research'],'plan_id':plan['id'],
                    'auxiliary_machine_id':old['auxiliary_machine_id'],'stream':stream,'format':data['format']})
        fixture_artifact=recording(fixture,'fixture_status');ros_artifact=recording(ros,'joint_state_bridge')
        def monitor(stream,target,sigma):
            return s.record('signal_drift_plan',{'name':'Fixed reference for '+stream,'retrofit_plan_id':plan['id'],'stream':stream,'channel_id':'fixture_x','unit':'mm',
                'baseline':{'target':target,'sigma':sigma,'basis':'source_declared_phase_ii','context':'Synthetic independent reference; no physical baseline or inferred grade property.','source_ids':src},
                'chart':{'lambda':.25,'l_factor':3.,'k':.5,'h':4.},'min_segment_samples':2,'source_ids':src})
        fixture_monitor=monitor('fixture_status',0.,1.);ros_monitor=monitor('joint_state_bridge',5.,1.)
        def port(stage):return {'stage':stage,'path':['record','id']}
        def operation(key,name,op,data,depends=None,bindings=None,status=None):
            row={'id':key,'name':name,'kind':'operation','operation':op,'input':data,
                'criteria':[] if status is None else [{'path':['status'],'equals':status}]}
            if depends:row['depends_on']=depends
            if bindings:row['bindings']=bindings
            return row
        stages=[operation('plan','Preserve OEM control and exact auxiliary context','assess_retrofit_plan',{'plan_id':plan['id']},status='hold_for_equipment_binding')]
        for key,stream,artifact in [('fixture','fixture_status',fixture_artifact),('ros','joint_state_bridge',ros_artifact)]:
            stages.append(operation(key,'Retain original '+stream,'ingest_auxiliary_recording',{'plan_id':plan['id'],'stream':stream,'artifact_id':artifact['id']},status='retained'))
            stages.append(operation(key+'_health','Keep source clocks, quality and gaps visible','analyze_auxiliary_health',{'as_of':as_of},[key],{'recording_id':port(key)}))
        for key,monitor_record in [('fixture',fixture_monitor),('ros',ros_monitor)]:
            stages.append(operation(key+'_drift','Evaluate frozen baseline without bridging missing samples','assess_signal_drift',{'plan_id':monitor_record['id'],'as_of':as_of},[key],
                {'recording_id':port(key)},'threshold_breach' if key=='fixture' else 'unresolved'))
        stages.append(operation('exceptions','Join observed limits and statistical drift for internal review','route_retrofit_exceptions',{'as_of':as_of},
            ['plan','fixture_health','ros_health','fixture_drift','ros_drift'],{'plan_assessment_id':port('plan'),
                'health_ids':{'items':[port('fixture_health'),port('ros_health')]},'signal_assessment_ids':{'items':[port('fixture_drift'),port('ros_drift')]}},'review_required'))
        stages.append(operation('packet','Bind all ten source inventories and exact signal evidence','prepare_retrofit_review_packet',{'archive_audit_ids':audits},
            ['exceptions'],{'report_id':port('exceptions')},'prepared_for_internal_review'))
        stages.append(operation('export','Export source and statistical review evidence','export_material_package',{'requested_use':'research'},['packet'],{'record_id':port('packet')}))
        retained=s.record('computational_program',{'name':'POLYFORGE · industrial signal evidence and fixed-baseline drift',
            'objective':'Review original source workspaces, exact auxiliary signal context and independent Rust drift calculations without controller execution.',
            'material_ids':program['material_ids'],'source_ids':src,'stages':stages})
        result={'program_id':retained['id'],'plan_id':plan['id'],'source_id':source['id'],'fixture_monitor_id':fixture_monitor['id'],'ros_monitor_id':ros_monitor['id'],
            'fixture_artifact_id':fixture_artifact['id'],'ros_artifact_id':ros_artifact['id'],'archive_artifact_ids':artifacts,'archive_audit_ids':audits,'as_of':as_of,
            'prior_retrofit_program_id':old['program_id'],'primary_machine_id':old['primary_machine_id'],'auxiliary_machine_id':old['auxiliary_machine_id']}
        s.ledger.append('industrial_signal_demo',{'demo_key':KEY,'ids':result,'nature':'synthetic'},[retained['id'],source['id'],plan['id'],*audits])
        return dict(result,created=True)
