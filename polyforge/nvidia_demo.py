"""Retained numerical controls for NVIDIA physics, learning and twin projection.

The thermal slab, rigid box and fictional cell are separate reference contexts.
Nothing here supplies a machine mesh, mould-filling solver or measured grade.
"""
import json
import threading

from .manufacturing_demo import seed_manufacturing

KEY='polyforge.nvidia_reference.demo/0.1'
_LOCK=threading.Lock()


def thermal_cases():
    cases=[]
    for index,(alpha,role) in enumerate(((6e-8,'train'),(1.2e-7,'train'),(1.8e-7,'train'),
            (1e-7,'validation'),(9e-8,'test'),(1.5e-7,'test')),1):
        cases.append({'case_id':f'slab-{index}','group_id':f'effective-diffusivity-{index}','role':role,
            'parameters':{'device':'cpu','grid_points':33,'length_m':.002,'diffusivity_m2_s':alpha,
                'dt_s':.005,'steps':400,'base_temperature_K':300.,'amplitude_K':100.,'mode':1,'save_every':40}})
    return cases


def seed_nvidia(service):
    with _LOCK:
        previous=[r for r in service.ledger.list('nvidia_reference_demo') if r['payload'].get('demo_key')==KEY]
        if previous:return dict(previous[-1]['payload']['ids'],created=False)
        s=service;cell=seed_manufacturing(s)
        source=s.record('source',{'title':'Declared NVIDIA numerical and synthetic replay controls',
            'origin':'local','nature':'synthetic','permitted_uses':['research'],
            'content':'Homogeneous 2 mm slab conduction with prescribed first-sine-mode temperature and invented diffusivities, a separate rigid box freefall, and fictional pressure snapshots. These are explicit software controls, not measured polymer properties, machine CAD, controller emulation or physical trial evidence. No network endpoint is contacted.'})
        material=s.record('material',{'name':'Numerical thermal slab and rigid-body reference context',
            'family':'numerical_reference','nature':'synthetic'},[source['id']])
        # Actual retained triangle geometry, explicitly a numerical body rather than press CAD.
        points=[[-.02,-.03,-.01],[.02,-.03,-.01],[.02,.03,-.01],[-.02,.03,-.01],
                [-.02,-.03,.01],[.02,-.03,.01],[.02,.03,.01],[-.02,.03,.01]]
        triangles=[[0,2,1],[0,3,2],[4,5,6],[4,6,7],[0,1,5],[0,5,4],
                   [1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7]]
        mesh=''.join('v '+' '.join(map(str,p))+'\n' for p in points)+''.join('f '+' '.join(str(i+1) for i in t)+'\n' for t in triangles)
        blob=s.artifacts.put(mesh.encode(),'declared-reference-box.obj','text/plain',[source['id']],
            {'nature':'synthetic','permitted_uses':['research']})
        geometry=s.operate('import_geometry',{'artifact_id':blob['id'],'format':'obj','unit':'m'})['record']
        signal=s.record('signal_definition',{'machine_id':cell['machine_id'],'name':'Synthetic pressure replay channel',
            'parameter':'pack_pressure','quantity_kind':'pressure','unit':'bar','location':'fictional export channel',
            'semantics':'machine_reported_actual','sample_interval_ms':2000,'calibration_status':'not_applicable'})
        interface=s.record('interface_capability',{'machine_id':cell['machine_id'],'protocol':'opcua','mode':'read_only',
            'source_kind':'simulator','source_mappings':{'P':signal['id']},'endpoint':'opc.tcp://127.0.0.1:4840',
            'node_allowlist':{'P':'ns=2;s=SyntheticPressure'}})
        session=s.record('acquisition_session',{'work_order_id':cell['work_order_ids'][0],'interface_id':interface['id'],
            'started_at':'2026-10-28T12:00:00+00:00','status':'open','freshness_timeout_s':60})
        snapshots=[]
        for second,value in ((1,450),(3,530),(5,None)):
            capture=f'2026-10-28T12:00:{second:02d}+00:00'
            data={'ok':True,'captured_at':capture,'session_id':session['id'],'interface_id':interface['id'],
                'samples':{'P':{'value':value,'status_code':0,
                    'source_timestamp':f'2026-10-28T12:00:{second-1:02d}+00:00','server_timestamp':capture}}}
            snapshot=s.artifacts.put(json.dumps(data,allow_nan=False).encode(),'synthetic-opcua-snapshot.json','application/json',
                [source['id'],session['id'],interface['id']],{'nature':'synthetic','permitted_uses':['research']})
            snapshots.append(snapshot['id'])
        twin=s.record('twin_definition',{'name':'POLYFORGE synthetic cell and separate reference geometry',
            'source_ids':[source['id']],'up_axis':'Z',
            'notes':'Separate numerical reference geometry shares the scene with a fictional press identity. No machine CAD or material relationship is implied.',
            'assets':[{'id':'Press','record_id':cell['machine_id'],'translation':{'value':[0,0,0],'unit':'m'},
                       'rotation_wxyz':[1,0,0,0],'scale':[1,1,1]},
                      {'id':'ReferenceBody','record_id':material['id'],'geometry_id':geometry['id'],
                       'translation':{'value':[0,0,1],'unit':'m'},'rotation_wxyz':[1,0,0,0],'scale':[1,1,1],
                       'mass':{'value':.123,'unit':'kg','source_id':source['id']}}],
            'signal_bindings':[{'signal_id':signal['id'],'asset_id':'Press','attribute':'pack_pressure','unit':'MPa'}]})
        prediction={'cases':[{'case_id':'interpolated-diffusivity','length_m':.002,'diffusivity_m2_s':1.3e-7,
            'base_temperature_K':300.,'amplitude_K':100.,'mode':1,
            'spatial_coordinates_m':[i*.002/32 for i in range(33)],'timestamps_s':[0.,.5,1.,1.5,2.]}]}
        prediction_blob=s.artifacts.put(json.dumps(prediction,allow_nan=False).encode(),'thermal-prediction-request.json','application/json',
            [source['id'],material['id']],{'nature':'synthetic','permitted_uses':['research']})
        stages=[
            {'id':'runtime','name':'Retain actual runtime and compute availability','kind':'operation','operation':'probe_nvidia_runtime',
             'input':{},'criteria':[{'path':['status'],'equals':'probed'}]},
            {'id':'fields','name':'Generate grouped Warp conduction reference fields','kind':'operation','operation':'build_nvidia_thermal_dataset',
             'depends_on':['runtime'],'input':{'name':'Six grouped homogeneous thermal references','source_ids':[source['id']],
                 'material_id':material['id'],'cases':thermal_cases()},'criteria':[{'path':['status'],'equals':'retained'}]},
            {'id':'surrogate','name':'Fit PhysicsNeMo and assess untouched numerical cases','kind':'operation','operation':'fit_nvidia_thermal_surrogate',
             'depends_on':['fields'],'input':{'device':'cpu','model':{'seed':42,'width':32,'layers':2,'epochs':400,'learning_rate':.01},'max_test_rmse_K':5.},
             'bindings':{'dataset_id':{'stage':'fields','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'validated_reference_surrogate'}]},
            {'id':'inference','name':'Reload numeric weights for in-domain inference','kind':'operation','operation':'predict_nvidia_thermal_surrogate',
             'depends_on':['surrogate'],'input':{'cases_artifact_id':prediction_blob['id'],'device':'cpu'},
             'bindings':{'model_id':{'stage':'surrogate','path':['record','id']}},'criteria':[{'path':['status'],'equals':'predicted'}]},
            {'id':'rigid','name':'Newton freefall reference and Bevy trajectory','kind':'operation','operation':'run_nvidia_rigid',
             'depends_on':['runtime'],'input':{'name':'Separate rigid reference body','source_ids':[source['id']],'material_id':material['id'],
                 'parameters':{'scene':'freefall','device':'cpu','mass_kg':.123,'dimensions_m':[.04,.06,.02],
                     'initial_position_m':[.1,-.2,1.],'gravity_m_s2':9.81,'dt_s':.002,'steps':100,'save_every':5}},
             'criteria':[{'path':['status'],'equals':'completed'}]},
            {'id':'usd','name':'Export retained identities and declared geometry to OpenUSD','kind':'operation','operation':'export_twin_snapshot',
             'depends_on':['runtime'],'input':{'definition_id':twin['id']},'criteria':[{'path':['status'],'equals':'exported'}]},
            {'id':'replay','name':'Replay a pressure excursion and missing sample','kind':'operation','operation':'replay_twin_telemetry',
             'depends_on':['usd'],'input':{'definition_id':twin['id'],'artifact_ids':snapshots,
                 'as_of':'2026-10-28T12:00:10+00:00','freshness_timeout_s':60,
                 'thresholds':[{'signal_id':signal['id'],'unit':'MPa','min':43.,'max':47.}]},
             'criteria':[{'path':['status'],'equals':'completed'},{'path':['synchronization_status'],'equals':'not_live'}]}]
        materials=[material['id']]
        for part_id in cell['part_ids']:
            part=s.ledger.get(part_id);materials.append(s.ledger.get(part['payload']['grade_id'])['payload']['material_id'])
        program=s.record('computational_program',{'name':'POLYFORGE · NVIDIA numerical references and twin replay',
            'objective':'Run real CPU numerical libraries, a grouped learned conduction reference, portable inference, separate rigid-body motion and evidence-backed scene/telemetry projections. This does not simulate polymer filling, a machine controller or a physical production cell.',
            'material_ids':materials,'source_ids':[source['id']],'stages':stages})
        ids={'program_id':program['id'],'source_id':source['id'],'material_id':material['id'],
            'twin_definition_id':twin['id'],'reference_geometry_id':geometry['id'],'signal_id':signal['id'],
            'interface_id':interface['id'],'session_id':session['id'],'snapshot_artifact_ids':snapshots,
            'prediction_cases_artifact_id':prediction_blob['id']}
        links=[v for value in ids.values() for v in (value if isinstance(value,list) else [value])]
        s.ledger.append('nvidia_reference_demo',{'demo_key':KEY,'ids':ids,'nature':'synthetic',
            'physical_experiments_claimed':0,'production_authorized':False,'machine_write_enabled':False},links)
        return dict(ids,created=True)
