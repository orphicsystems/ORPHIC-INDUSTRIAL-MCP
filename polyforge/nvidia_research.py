"""Retained NVIDIA numerical references and scoped thermal surrogate learning.

The original ledger and job owner remain authoritative. Reference simulations
and learned fields cannot qualify a grade or become a mould-filling solver.
"""
from copy import deepcopy
import hashlib
import json
import math

from .ledger import canonical,digest
from .materials import derived_nature,require_use
from .nvidia_worker import NvidiaWorker

KINDS=frozenset()
OPERATIONS=frozenset({'probe_nvidia_runtime','run_nvidia_thermal','run_nvidia_rigid',
    'build_nvidia_thermal_dataset','fit_nvidia_thermal_surrogate','predict_nvidia_thermal_surrogate'})
REVISION='polyforge.nvidia_research/0.1'
FIELD_SCHEMA='polyforge.thermal_field_dataset/0.1'
ROLES={'train','validation','test'}


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,maximum=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum:raise ValueError(name+' needs bounded nonblank text')
    return value


def number(value,name,positive=False):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or positive and value<=0:raise ValueError(name+' must be finite'+(' and positive' if positive else ''))
    return float(value)


def json_bytes(raw):
    return json.loads(raw,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite field JSON')))


class NvidiaResearch:
    def __init__(self,service,worker=None):
        self.service=service;self.ledger=service.ledger;self.artifacts=service.artifacts;self.worker=worker or NvidiaWorker()

    def ref(self,key,kind=None):
        record=self.ledger.get(text(key,'Record ID'))
        if kind and record['kind']!=kind:raise ValueError('NVIDIA research reference must be '+kind)
        return record

    def context(self,data):
        purpose=data.get('purpose','research');text(purpose,'Purpose',100)
        sources=data.get('source_ids')
        if not isinstance(sources,list) or not 1<=len(sources)<=64 or any(not isinstance(v,str) or not v for v in sources) or len(set(sources))!=len(sources):raise ValueError('Retained source_ids are required')
        parents=[]
        for key in sources:
            record=self.ref(key)
            if record['kind'] not in {'source','evidence_artifact','claim'}:raise ValueError('NVIDIA assumptions require source evidence')
            parents.append(key)
        if data.get('material_id'):parents.append(self.ref(data['material_id'],'material')['id'])
        require_use(self.ledger,parents,purpose)
        return parents,purpose

    def blob(self,content,name,parents,purpose,nature,media='application/json'):
        return self.artifacts.put(content,name,media,list(dict.fromkeys(parents)),
            {'nature':nature,'capture_channel':'transformation','permitted_uses':[purpose]})

    def retain(self,kind,payload,parents,purpose,default='simulation'):
        parents=list(dict.fromkeys(parents));require_use(self.ledger,parents,purpose)
        payload=dict(payload,revision=REVISION,purpose=purpose,nature=derived_nature(self.ledger,parents,default),
            qualification='NOT_QUALIFIED',physical_qualification_established=False,production_authorized=False,
            machine_write_enabled=False,physical_execution_authorized=False)
        record=self.ledger.append(kind,payload,parents)
        return {'result':record['payload'],'record':record}

    def invoke(self,operation,inputs,parents,purpose,timeout=180):
        try:return self.worker.call(operation,inputs,timeout=timeout)
        except (ValueError,OSError) as exc:
            nature=derived_nature(self.ledger,parents)
            blob=self.blob(canonical({'operation':operation,'input':inputs,'error':str(exc),
                'worker_stderr':getattr(exc,'diagnostics','')}).encode(),'nvidia-worker-failure.json',parents,purpose,nature)
            result=self.retain('nvidia_execution_failure',{'schema':'polyforge.nvidia_failure/0.1','status':'failed',
                'operation':operation,'error':str(exc),'input_digest':digest(inputs),'diagnostic_artifact_id':blob['id']},parents+[blob['id']],purpose)
            error=ValueError(str(exc));error.result_record_id=result['record']['id'];raise error from exc

    @staticmethod
    def provenance(response):
        return {key:deepcopy(response.get(key)) for key in ('versions','worker_revision','worker_code_sha256')}

    def run(self,data,rigid=False):
        if set(data)-{'name','source_ids','material_id','parameters','purpose'}:raise ValueError('Unsupported NVIDIA simulation input')
        parents,purpose=self.context(data);parameters=deepcopy(obj(data.get('parameters'),'SI numerical parameters'))
        if rigid and purpose!='research':raise ValueError('Rigid reference geometry currently supports only the research purpose')
        operation='newton_reference' if rigid else 'warp_thermal'
        response=self.invoke(operation,parameters,parents,purpose,300)
        nature=derived_nature(self.ledger,parents,default='simulation')
        raw=self.blob(canonical(response).encode(),'newton-rigid-reference.json' if rigid else 'warp-thermal-field.json',parents,purpose,nature)
        payload={'schema':'polyforge.nvidia_rigid_simulation/0.1' if rigid else 'polyforge.nvidia_thermal_simulation/0.1',
            'name':text(data.get('name','Newton rigid numerical reference' if rigid else 'Warp thermal numerical reference'),'Simulation name'),
            'status':response['status'],'material_id':data.get('material_id'),'source_ids':data['source_ids'],'artifact_id':raw['id'],
            'artifact_sha256':raw['payload']['sha256'],'backend':response['backend'],'device':response['device'],
            'units':response['units'],'validation':response['validation'],'elapsed_s':response['elapsed_s'],
            'parameters':parameters,'input_digest':digest(data),'calibration_status':'unvalidated_numerical_reference',
            'limitations':response.get('limitations',[]),**self.provenance(response)}
        links=parents+[raw['id']]
        if rigid:
            trajectory={'unit':'m','triangles':response['triangles'],'frames':[{'time_s':t,'positions':points}
                for t,points in zip(response['timestamps_s'],response['box_vertices_m'])]}
            scene_blob=self.blob(canonical(trajectory).encode(),'newton-rigid-trajectory.json',[raw['id']],purpose,nature)
            scene=self.service.geometry.operate('import_geometry',{'artifact_id':scene_blob['id'],'format':'trajectory_json','unit':'m'})['record']
            payload.update(scene_id=scene['id'],trajectory_artifact_id=scene_blob['id'],scene=response['scene'],
                effective_mass_kg=response['effective_mass_kg'],effective_inertia_kg_m2=response['effective_inertia_kg_m2'],
                collision_safety_established=False)
            links += [scene_blob['id'],scene['id']]
        return self.retain('nvidia_rigid_simulation' if rigid else 'nvidia_thermal_simulation',payload,links,purpose)

    def validate_cases(self,cases):
        if not isinstance(cases,list) or not 1<=len(cases)<=16:raise ValueError('Thermal datasets support1–16 cases')
        seen=set();groups={};physics=[];counts={role:0 for role in ROLES};point_count=0
        for case in cases:
            obj(case,'Thermal case');key=text(case.get('case_id'),'case_id',100)
            if key in seen:raise ValueError('Thermal case IDs must be unique')
            seen.add(key);group=text(case.get('group_id'),'Numerical case group',100);role=case.get('role')
            if role not in ROLES:raise ValueError('Thermal case role must be train, validation or test')
            if group in groups and groups[group]!=role:raise ValueError('A numerical case group crosses roles')
            groups[group]=role;counts[role]+=1
            parameters=case.get('parameters',case)
            length=number(parameters.get('length_m'),'length_m',True);alpha=number(parameters.get('diffusivity_m2_s'),'diffusivity_m2_s',True)
            if not 1e-5<=length<=1. or not 1e-10<=alpha<=1e-3:raise ValueError('Thermal length_m or diffusivity_m2_s is outside the supported domain')
            if isinstance(parameters.get('mode'),bool) or parameters.get('mode')!=1:raise ValueError('The learned thermal dataset requires the explicit first-eigenmode contract')
            base=number(parameters.get('base_temperature_K'),'base_temperature_K');amplitude=number(parameters.get('amplitude_K'),'amplitude_K')
            if not 0<=base<=2000 or not 1e-6<=abs(amplitude)<=1000 or base<abs(amplitude):raise ValueError('Thermal dataset needs a bounded nonzero initial temperature mode')
            if 'parameters' not in case:
                allowed={'case_id','group_id','role','length_m','diffusivity_m2_s','base_temperature_K','amplitude_K',
                    'mode','spatial_coordinates_m','timestamps_s','temperature_K'}
                if set(case)!=allowed:raise ValueError('Imported thermal cases require complete axes, labels and first-eigenmode metadata')
                axes=[]
                for field,minimum,maximum,low,high in (('spatial_coordinates_m',3,513,0.,length),('timestamps_s',2,1025,0.,1e6)):
                    values=case[field]
                    if not isinstance(values,list) or not minimum<=len(values)<=maximum:raise ValueError(field+' requires a bounded axis')
                    values=[number(v,field) for v in values]
                    if any(not low<=v<=high for v in values) or any(a>=b for a,b in zip(values,values[1:])):raise ValueError(field+' must be bounded and strictly increasing')
                    axes.append(values)
                xs,ts=axes
                if xs[0]!=0 or not math.isclose(xs[-1],length,rel_tol=1e-12,abs_tol=0.) or ts[0]!=0 or any(0<t<1e-12 for t in ts):raise ValueError('Thermal axes must span the slab and include its initial time')
                labels=case['temperature_K']
                if not isinstance(labels,list) or len(labels)!=len(ts):raise ValueError('Thermal labels need one frame per timestamp')
                for row in labels:
                    if not isinstance(row,list) or len(row)!=len(xs):raise ValueError('Thermal label frames must match their spatial axis')
                    if any(v is not None and not 0<=number(v,'temperature_K')<=4000 for v in row):raise ValueError('Thermal labels must be null or bounded kelvin values')
                point_count+=len(xs)*len(ts)
                if point_count>50000:raise ValueError('Thermal dataset exceeds50000 field cells')
            rate=alpha/(length*length)
            if not math.isfinite(rate):raise ValueError('Effective diffusivity must be finite')
            for previous,prior_role in physics:
                if math.isclose(rate,previous,rel_tol=1e-10,abs_tol=0.) and role!=prior_role:
                    raise ValueError('Equivalent normalized thermal physics crosses dataset roles')
            physics.append((rate,role))
        return counts,groups

    def build_dataset(self,data):
        if set(data)-{'name','source_ids','material_id','cases','artifact_id','purpose'}:raise ValueError('Unsupported thermal dataset fields')
        if ('cases' in data)==('artifact_id' in data):raise ValueError('Choose generated cases or one retained thermal-field JSON artifact')
        parents,purpose=self.context(data);bindings=[]
        if 'artifact_id' in data:
            source=self.ref(data['artifact_id'],'evidence_artifact');parents.append(source['id']);require_use(self.ledger,parents,purpose)
            raw=self.artifacts.read(source['id'])
            if len(raw)>8*1024*1024:raise ValueError('Thermal field source exceeds8MiB')
            dataset=obj(json_bytes(raw),'Thermal dataset')
            if set(dataset)!={'schema','cases'} or dataset['schema']!=FIELD_SCHEMA:raise ValueError('Exact thermal-field dataset schema is required')
            self.validate_cases(dataset['cases']);bindings=[{'case_id':c['case_id'],'artifact_id':source['id']} for c in dataset['cases']]
        else:
            cases=deepcopy(data['cases']);self.validate_cases(cases);collected=[]
            point_budget=0;step_budget=0
            for case in cases:
                if set(case)!={'case_id','group_id','role','parameters'}:raise ValueError('Generated thermal cases need IDs, role and SI parameters')
                p=obj(case['parameters'],'Thermal parameters');n=p.get('grid_points',65);steps=p.get('steps');stride=p.get('save_every',steps)
                if any(isinstance(v,bool) or not isinstance(v,int) or v<1 for v in (n,steps,stride)):raise ValueError('Grid/step/save counts must be positive integers')
                point_budget+=n*(steps//stride+1+(steps%stride!=0));step_budget+=steps
            if point_budget>50000 or step_budget>32768:raise ValueError('Thermal study exceeds50000 saved field cells or32768 total integration steps')
            for case in cases:
                try:
                    simulation=self.run({'name':data.get('name','Thermal field dataset')+' / '+case['case_id'],
                        'source_ids':data['source_ids'],'parameters':case['parameters'],'purpose':purpose,
                        **({'material_id':data['material_id']} if data.get('material_id') else {})})['record']
                except ValueError as exc:
                    if getattr(exc,'result_record_id',None):parents.append(exc.result_record_id)
                    failure=self.retain('nvidia_execution_failure',{'schema':'polyforge.nvidia_dataset_failure/0.1',
                        'status':'failed','operation':'build_nvidia_thermal_dataset','error':str(exc),'failed_case_id':case['case_id'],
                        'completed_case_bindings':bindings,'input_digest':digest(data)},parents,purpose)
                    error=ValueError(str(exc));error.result_record_id=failure['record']['id'];raise error from exc
                response=json_bytes(self.artifacts.read(simulation['payload']['artifact_id']))
                keys=('length_m','diffusivity_m2_s','base_temperature_K','amplitude_K','mode','spatial_coordinates_m','timestamps_s','temperature_K')
                collected.append({key:deepcopy(case[key]) for key in ('case_id','group_id','role')}|{key:response[key] for key in keys})
                parents.append(simulation['id']);bindings.append({'case_id':case['case_id'],'simulation_id':simulation['id'],'simulation_hash':simulation['hash']})
            dataset={'schema':FIELD_SCHEMA,'cases':collected}
        content=canonical(dataset).encode()
        if len(content)>8*1024*1024:raise ValueError('Thermal field dataset exceeds8MiB')
        nature=derived_nature(self.ledger,parents,default='simulation')
        artifact=self.blob(content,'thermal-field-dataset.json',parents,purpose,nature)
        counts,groups=self.validate_cases(dataset['cases'])
        return self.retain('nvidia_thermal_dataset',{'schema':FIELD_SCHEMA,'name':text(data.get('name'),'Dataset name'),
            'status':'retained','material_id':data.get('material_id'),'source_ids':data['source_ids'],
            'dataset_artifact_id':artifact['id'],'dataset_sha256':artifact['payload']['sha256'],'case_count':len(dataset['cases']),
            'case_bindings':bindings,'role_counts':counts,'group_roles':groups,'fidelity':'simulation',
            'units':{'space':'m','time':'s','temperature':'K','diffusivity':'m2/s'},'input_digest':digest(data),
            'interpretation':'Homogeneous first-eigenmode conduction reference fields; not arbitrary CAE meshes or measured plant observations.'},parents+[artifact['id']],purpose)

    def dataset(self,key,purpose):
        record=self.ref(key,'nvidia_thermal_dataset');require_use(self.ledger,[record['id']],purpose)
        content=self.artifacts.read(record['payload']['dataset_artifact_id'])
        if hashlib.sha256(content).hexdigest()!=record['payload']['dataset_sha256']:raise ValueError('Retained thermal field dataset bytes changed')
        dataset=json_bytes(content);self.validate_cases(dataset['cases'])
        return record,dataset

    def fit(self,data):
        if set(data)-{'dataset_id','model','device','max_test_rmse_K','purpose'}:raise ValueError('Unsupported PhysicsNeMo fit fields')
        purpose=data.get('purpose','research');dataset,fields=self.dataset(data.get('dataset_id'),purpose);parents=[dataset['id']]
        request={'dataset':fields,'model':data.get('model',{}),'device':data.get('device','cpu'),'max_test_rmse_K':data.get('max_test_rmse_K',5.)}
        response=self.invoke('train_thermal',request,parents,purpose,600);nature=derived_nature(self.ledger,parents)
        model=self.blob(canonical(response['model']).encode(),'physicsnemo-thermal-model.json',parents,purpose,nature)
        predictions=self.blob(canonical(response['predictions']).encode(),'physicsnemo-thermal-validation.json',parents,purpose,nature)
        payload={'schema':'polyforge.nvidia_thermal_surrogate/0.1','status':response['status'],'dataset_id':dataset['id'],
            'dataset_hash':dataset['hash'],'material_id':dataset['payload'].get('material_id'),'model_artifact_id':model['id'],
            'model_sha256':model['payload']['sha256'],'predictions_artifact_id':predictions['id'],
            'backend':'NVIDIA PhysicsNeMo FullyConnected','device':data.get('device','cpu'),
            'metrics':response['metrics'],'training':response['training'],'quality_gate':response['quality_gate'],
            'timing':response.get('timing'),'calibration_status':response.get('calibration_status','not_established'),
            'input_digest':digest(data),'scope':'simulation_field_reference_only',**self.provenance(response),
            'limitations':response.get('limitations',[])}
        return self.retain('nvidia_thermal_surrogate',payload,parents+[model['id'],predictions['id']],purpose,default='prediction')

    def predict(self,data):
        if set(data)-{'model_id','cases_artifact_id','device','purpose'}:raise ValueError('Unsupported thermal inference fields')
        purpose=data.get('purpose','research');fitted=self.ref(data.get('model_id'),'nvidia_thermal_surrogate')
        artifact=self.ref(data.get('cases_artifact_id'),'evidence_artifact');parents=[fitted['id'],artifact['id']]
        require_use(self.ledger,parents,purpose)
        if fitted['payload']['status']!='validated_reference_surrogate':raise ValueError('Thermal inference requires a model passing its frozen reference test gate')
        model_content=self.artifacts.read(fitted['payload']['model_artifact_id'])
        if hashlib.sha256(model_content).hexdigest()!=fitted['payload']['model_sha256']:raise ValueError('Frozen PhysicsNeMo model bytes changed')
        raw=self.artifacts.read(artifact['id'])
        if len(raw)>8*1024*1024:raise ValueError('Thermal prediction cases exceed8MiB')
        inputs=json_bytes(raw)
        if not isinstance(inputs,dict) or set(inputs)!={'cases'}:raise ValueError('Prediction source needs explicit cases')
        response=self.invoke('predict_thermal',{'model':json_bytes(model_content),'cases':inputs['cases'],
            'device':data.get('device','cpu')},parents,purpose,180)
        nature=derived_nature(self.ledger,parents);blob=self.blob(canonical(response).encode(),'physicsnemo-thermal-predictions.json',parents,purpose,nature)
        return self.retain('nvidia_thermal_predictions',{'schema':'polyforge.nvidia_thermal_predictions/0.1','status':'predicted',
            'model_id':fitted['id'],'material_id':fitted['payload'].get('material_id'),'cases_artifact_id':artifact['id'],
            'predictions_artifact_id':blob['id'],'backend':'NVIDIA PhysicsNeMo FullyConnected',
            'calibration_status':'not_established','input_digest':digest(data),**self.provenance(response)},parents+[blob['id']],purpose,default='prediction')

    def state(self):
        kinds=('nvidia_runtime_probe','nvidia_thermal_simulation','nvidia_rigid_simulation','nvidia_thermal_dataset','nvidia_thermal_surrogate','nvidia_thermal_predictions','nvidia_execution_failure')
        records=self.ledger.list()
        return {'schema':'polyforge.nvidia_workspace/0.1','worker_configured':self.worker.worker_python.is_file(),
            'collections':{kind:[r for r in records if r['kind']==kind] for kind in kinds},'production_authorized':False,'machine_write_enabled':False}

    def operate(self,operation,data):
        data=deepcopy(obj(data,'NVIDIA research input'));canonical(data)
        if operation=='run_nvidia_thermal':return self.run(data)
        if operation=='run_nvidia_rigid':return self.run(data,True)
        if operation=='build_nvidia_thermal_dataset':return self.build_dataset(data)
        if operation=='fit_nvidia_thermal_surrogate':return self.fit(data)
        if operation=='predict_nvidia_thermal_surrogate':return self.predict(data)
        if operation=='probe_nvidia_runtime':
            if data:raise ValueError('NVIDIA runtime probe takes no fields')
            response=self.invoke('probe',{},[],'research',60)
            return self.retain('nvidia_runtime_probe',dict(response,schema='polyforge.nvidia_runtime/0.1',status='probed'),[],'research',default='reported')
        raise ValueError('Unsupported NVIDIA research operation')
