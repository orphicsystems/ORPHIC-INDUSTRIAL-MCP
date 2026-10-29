"""Versioned adapters for real optional scientific tools in an isolated worker.

Operations are explicitly registered and bounded. Artifacts retain originals and
result files; no tool output is promoted into physical or qualified evidence.
"""
import base64
from copy import deepcopy
import hashlib
import json
import os
import signal
from pathlib import Path
import subprocess
import time

from .ledger import digest

OPERATIONS = frozenset({'describe_polymer','build_polymer','analyze_structure',
                        'analyze_trajectory','prepare_md','run_md','build_polymer_topology'})
REVISION = 'polyforge.scientific_adapters/0.1'
ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT/'workers/scientific_worker.py'
MAX_WORKER_OUTPUT = 64*1024*1024

FIELDS = {
    'describe_polymer':{'psmiles'},
    'analyze_structure':{'smiles','seed','generate_conformer'},
    'build_polymer':{'start_artifact_id','monomer_artifact_id','end_artifact_id','repeat_count','connection_map','joins','dummy_names'},
    'build_polymer_topology':{'monomer_artifact_id','repeat_count','junctions','force_field_revision','topology_format','seed'},
    'analyze_trajectory':{'artifact_id','format','length_unit','time_unit','time_step','unwrapped','max_lag'},
    'prepare_md':{'preset','steps','dt_ps','seed','coordinates_artifact_id','topology_artifact_id','force_field_revision'},
    'run_md':{'prepared_id'},
}
BACKENDS = {'describe_polymer':'PolyMetriX','analyze_structure':'COSMolKit','build_polymer':'PolyConstruct',
            'build_polymer_topology':'PolyConstruct','analyze_trajectory':'molrs','prepare_md':'GROMACS','run_md':'GROMACS'}
KINDS = {'describe_polymer':'descriptor_result','analyze_structure':'molecular_analysis',
         'build_polymer':'polymer_structure','analyze_trajectory':'trajectory_analysis',
         'prepare_md':'md_preparation','run_md':'md_simulation','build_polymer_topology':'polymer_topology'}


class WorkerFailure(ValueError):
    def __init__(self,message,files):
        super().__init__(message)
        self.files=files


class AdapterExecutionError(ValueError):
    def __init__(self,message,record_id):
        super().__init__(message)
        self.result_record_id=record_id


class Adapters:
    def __init__(self,ledger,artifacts,worker_python=None):
        self.ledger=ledger
        self.artifacts=artifacts
        configured=worker_python or os.environ.get('POLYFORGE_SCIENTIFIC_PYTHON')
        self.worker_python=Path(configured) if configured else ROOT/'.workers/scientific/bin/python'
        self._cached_capabilities=None
        self._cache_time=0

    def _worker(self,operation,inputs,timeout=125):
        if not self.worker_python.is_file():
            raise ValueError('Scientific worker unavailable; run scripts/setup-scientific.sh')
        raw=json.dumps({'operation':operation,'input':inputs},allow_nan=False).encode()
        if len(raw)>16*1024*1024:raise ValueError('Scientific worker request exceeds16MiB')
        env=os.environ.copy()
        env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
        process=subprocess.Popen([str(self.worker_python),'-m','polyforge_scientific_worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,start_new_session=True)
        try:
            stdout,stderr=process.communicate(raw,timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL);process.communicate()
            raise ValueError('Scientific worker and owned solver processes exceeded the timeout')
        result=subprocess.CompletedProcess(process.args,process.returncode,stdout,stderr)
        if len(result.stdout)>MAX_WORKER_OUTPUT:raise ValueError('Scientific worker output exceeds64MiB')
        try:response=json.loads(result.stdout)
        except (ValueError,UnicodeDecodeError) as exc:
            raise ValueError('Scientific worker returned invalid JSON: '+result.stderr.decode(errors='replace')[-1500:]) from exc
        if not isinstance(response,dict):raise ValueError('Scientific worker result must be an object')
        diagnostic_files=[]
        if result.stderr:
            diagnostic_files.append({'filename':'worker-diagnostics.log','media_type':'text/plain',
                'content_base64':base64.b64encode(result.stderr[:16*1024*1024]).decode()})
        if result.returncode or response.get('ok') is not True:
            raise WorkerFailure(response.get('error','Scientific worker failed'),response.get('files',[])+diagnostic_files)
        payload=response['result']
        if not isinstance(payload,dict):raise ValueError('Scientific worker result payload must be an object')
        if diagnostic_files:
            payload.setdefault('files',[]).extend(diagnostic_files)
            payload['diagnostic_bytes']=len(result.stderr)
            payload['diagnostics_truncated']=len(result.stderr)>16*1024*1024
        return payload

    def capabilities(self,refresh=False):
        if not refresh and self._cached_capabilities is not None and time.monotonic()-self._cache_time<60:
            return deepcopy(self._cached_capabilities)
        if not self.worker_python.is_file():
            result=[{'name':name,'installed':False,'registered':False,'adapter_registered':False,'operations':[],
                     'reason':'Scientific worker not configured; run scripts/setup-scientific.sh'}
                    for name in ('PolyMetriX','PolyConstruct','COSMolKit','molrs','GROMACS')]
        else:
            try:
                probe=self._worker('probe',{},timeout=30)
                result=probe['backends']
                for entry in result:
                    # Worker entry points can sit behind stricter public contracts.
                    # Do not advertise an internal solver call as an API operation.
                    entry['worker_operations']=list(entry.get('operations',[]))
                    entry['operations']=[{'verify_thermal_npt':'run_thermal_verification'}.get(name,name)
                                         for name in entry['worker_operations']]
                    entry['adapter_registered']=entry.get('registered',False)
                    entry['worker_revision']=probe.get('worker_revision')
                    entry['worker_code_sha256']=probe.get('worker_code_sha256')
            except Exception as exc:
                result=[{'name':name,'installed':False,'registered':False,'adapter_registered':False,'operations':[],
                         'reason':str(exc)} for name in ('PolyMetriX','PolyConstruct','COSMolKit','molrs','GROMACS')]
        self._cached_capabilities=deepcopy(result);self._cache_time=time.monotonic()
        return result

    def _artifact(self,key,purpose):
        record=self.ledger.get(key)
        if record['kind']!='evidence_artifact':raise ValueError('Scientific file input requires an evidence_artifact record')
        if purpose not in record['payload'].get('permitted_uses',[]):
            raise ValueError(f'Artifact does not permit requested use: {purpose}')
        return record

    def operate(self,operation,data):
        if operation not in OPERATIONS:raise ValueError('Unregistered scientific adapter operation')
        if not isinstance(data,dict):raise ValueError('Scientific adapter input must be an object')
        unknown=set(data)-FIELDS[operation]-{'permitted_uses','requested_use','material_id'}
        if unknown:raise ValueError('Unsupported adapter fields: '+', '.join(sorted(unknown)))
        inputs=deepcopy(data)
        purpose=data.get('requested_use','research')
        if not isinstance(purpose,str) or not purpose:raise ValueError('requested_use must be nonempty text')
        rights=data.get('permitted_uses',['research'])
        if not isinstance(rights,list) or not rights or any(not isinstance(x,str) or not x for x in rights):raise ValueError('permitted_uses requires nonempty use names')
        if purpose not in rights:raise ValueError('Requested use is absent from declared permitted_uses')
        parents=[]
        worker_input={key:value for key,value in inputs.items() if key in FIELDS[operation]}
        if data.get('material_id'):
            material=self.ledger.get(data['material_id'])
            if material['kind']!='material':raise ValueError('material_id must reference material')
            parents.append(material['id'])
        mapping={'start_artifact_id':'start_content','monomer_artifact_id':'monomer_content',
                 'end_artifact_id':'end_content','artifact_id':'trajectory_content',
                 'coordinates_artifact_id':'coordinates_content','topology_artifact_id':'topology_content'}
        for field,target in mapping.items():
            if field in worker_input:
                artifact=self._artifact(worker_input.pop(field),purpose)
                parents.append(artifact['id'])
                worker_input[target]=base64.b64encode(self.artifacts.read(artifact['id'])).decode()
        if operation=='run_md':
            prepared=self.ledger.get(data.get('prepared_id',''))
            if prepared['kind']!='md_preparation' or prepared['payload'].get('status')!='prepared':
                raise ValueError('run_md requires a retained prepared GROMACS input')
            if purpose not in prepared['payload'].get('permitted_uses',[]):raise ValueError('Preparation does not permit requested use')
            parents.append(prepared['id'])
            tpr_id=prepared['payload'].get('tpr_artifact_id')
            if not tpr_id:raise ValueError('Preparation lacks a retained TPR artifact')
            self._artifact(tpr_id,purpose)
            worker_input={'tpr_content':base64.b64encode(self.artifacts.read(tpr_id)).decode(),'preset':prepared['payload'].get('preset')}
        capabilities={entry['name']:entry for entry in self.capabilities()}
        backend=capabilities[BACKENDS[operation]]
        if not backend.get('adapter_registered') or operation not in backend.get('operations',[]):
            raise ValueError(f'{BACKENDS[operation]} is unavailable: '+backend.get('reason','worker setup incomplete'))
        start=time.monotonic()
        try:
            result=self._worker(operation,worker_input)
        except (ValueError,subprocess.TimeoutExpired) as exc:
            failure={'schema':'polyforge.scientific_execution/0.1','operation':operation,'status':'failed',
                     'backend':BACKENDS[operation],'backend_revision':backend.get('version'),
                     'error':str(exc),'input_snapshot':inputs,'input_digest':digest(inputs),
                     'nature':'simulation' if operation in ('prepare_md','run_md') else 'prediction',
                     'qualification':'NOT_QUALIFIED','permitted_uses':rights}
            failure['input_origins']={key:self.ledger.get(key)['payload'].get('nature','unspecified') for key in parents}
            if 'synthetic' in failure['input_origins'].values():
                failure['nature']='synthetic';failure['qualification']='NOT_QUALIFIED_SYNTHETIC_ONLY'
            failure_files=[]
            for output in getattr(exc,'files',[]):
                artifact=self.artifacts.put(base64.b64decode(output['content_base64'],validate=True),output['filename'],
                    output.get('media_type','application/octet-stream'),parents=list(dict.fromkeys(parents)),
                    metadata={'permitted_uses':rights,'nature':failure['nature'],
                              'capture_channel':'synthetic_generator' if failure['nature']=='synthetic' else ('solver' if failure['nature']=='simulation' else 'model'),'qualification':'NOT_QUALIFIED'})
                failure_files.append(artifact['id'])
            failure['artifact_ids']=failure_files
            record=self.ledger.append('scientific_execution',failure,list(dict.fromkeys(parents+failure_files)))
            raise AdapterExecutionError(str(exc),record['id']) from exc
        outputs=result.pop('files',[])
        artifacts=[]
        origins={key:self.ledger.get(key)['payload'].get('nature','unspecified') for key in parents}
        result['input_origins']=origins
        nature=result.get('nature','prediction')
        if 'synthetic' in origins.values():
            result['computed_nature']=nature
            result['nature']='synthetic'
            nature='synthetic'
        for output in outputs:
            content=base64.b64decode(output['content_base64'],validate=True)
            output_parents=list(parents)
            if output.get('source_filename'):
                sources=[a for a in artifacts if a['filename']==output['source_filename']]
                if len(sources)!=1:raise ValueError('Worker preview source artifact was not retained')
                output_parents.append(sources[0]['id'])
            artifact=self.artifacts.put(content,output['filename'],output.get('media_type','application/octet-stream'),
                parents=list(dict.fromkeys(output_parents)),metadata={'permitted_uses':rights,'nature':nature,
                    'capture_channel':'synthetic_generator' if nature=='synthetic' else ('solver' if nature=='simulation' else 'model'),
                    'operation':operation,'model_revision':result.get('backend_revision'),'qualification':'NOT_QUALIFIED'})
            artifacts.append({'id':artifact['id'],'filename':artifact['payload']['filename'],
                              'sha256':artifact['payload']['sha256'],'media_type':artifact['payload']['media_type']})
        result.update(schema='polyforge.scientific_execution/0.1',adapter_revision=REVISION,
                      operation=operation,input_snapshot=inputs,input_digest=digest(inputs),
                      adapter_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      artifacts=artifacts,elapsed_seconds=round(time.monotonic()-start,6),
                      qualification='NOT_QUALIFIED_SYNTHETIC_ONLY' if nature=='synthetic' else 'NOT_QUALIFIED',permitted_uses=rights)
        for item in artifacts:
            if item['filename']=='run.tpr':result['tpr_artifact_id']=item['id']
            if item['filename'].endswith('-scene.json'):result['scene_artifact_id']=item['id']
            if item['filename'].endswith('.xyz'):result['coordinate_artifact_id']=item['id']
            if item['filename'].endswith('.itp'):result['topology_artifact_id']=item['id']
            if item['filename'].endswith('.trr'):result['trajectory_artifact_id']=item['id']
            if item['filename']=='trajectory-preview.json':result['trajectory_preview_artifact_id']=item['id']
        if operation=='run_md':
            preparation=self.ledger.get(data['prepared_id'])
            result['prepared_id']=preparation['id']
            result['scope']=preparation['payload'].get('scope')
            result['steps']=preparation['payload'].get('steps')
            result['dt_ps']=preparation['payload'].get('dt_ps')
        record=self.ledger.append(KINDS[operation],result,list(dict.fromkeys(parents+[a['id'] for a in artifacts])))
        return {'result':result,'record':record}
