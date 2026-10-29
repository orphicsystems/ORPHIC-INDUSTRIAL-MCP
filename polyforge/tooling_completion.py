"""Source-bound two-plate mould concepts and offline prismatic machining plans.

These operations extend the existing housing/insert research path. They retain
actual CAD and G-code as review artifacts; they grant no machine or cutting
authority. Original source/plan/result identities are checked before use.
"""
import base64
from copy import deepcopy
import hashlib
import json
import math
import re

from .json_input import finite_float
from .ledger import canonical, digest
from .materials import derived_nature, require_use
from .tooling_contract import validate_cad, geometry_expectations

KINDS = frozenset({'mould_assembly_plan', 'tooling_cam_plan'})
OPERATIONS = frozenset({'generate_mould_assembly', 'plan_tooling_cam', 'verify_tooling_completion'})
REVISION = 'polyforge.tooling_completion/0.1'
FLAGS = {'machine_write_enabled': False, 'tool_cutting_authorized': False,
    'physical_execution_authorized': False, 'physical_qualification_established': False,
    'procurement_authorized': False, 'production_authorized': False, 'motion_authorized': False,
    'external_message_sent': False, 'source_authenticity_established': False}
ASSEMBLY_BOUNDS = {'plate_length_mm':(20,600),'plate_width_mm':(20,600),'fixed_plate_mm':(10,100),
    'moving_plate_mm':(10,100),'seat_depth_mm':(.5,10),'seat_clearance_mm':(.05,1),
    'seat_relief_radius_mm':(1,6),'guide_diameter_mm':(4,16),'guide_clearance_mm':(.02,.5),
    'guide_edge_mm':(8,60),'cooling_diameter_mm':(2,8),'cooling_offset_y_mm':(5,200),
    'sprue_diameter_mm':(2,10),'gate_diameter_mm':(.5,3),'gate_land_mm':(.5,3),
    'ejector_diameter_mm':(1,6),'ejector_clearance_mm':(.01,.2)}
CAM_BOUNDS = {'feed_mm_min':(1,5000),'plunge_mm_min':(1,1000),'rapid_mm_min':(1,20000),
    'spindle_rpm':(100,30000),'stepdown_mm':(.1,5),'stepover_fraction':(.1,.75),'peck_mm':(.1,10),
    'safe_z_mm':(2,100),'breakthrough_mm':(.1,2),'support_gap_mm':(1,100)}
TOOL_FIELDS = {'diameter_mm','flute_length_mm','stickout_mm','holder_radius_mm','holder_height_mm','centre_cutting'}
ASSEMBLY_FILES = {name+'.'+fmt for name in ('fixed_plate','moving_plate','cavity','core') for fmt in ('step','stl')} | {
    'mould_assembly.step','guide_pins.step','ejector_pins.step','manifest.json'}
CAM_FILES = {'plate.nc','cam-manifest.json'}


def _obj(value, label, fields=None):
    if not isinstance(value, dict) or fields is not None and set(value) != set(fields):
        raise ValueError(label + ' requires exactly its declared fields')
    return value


def _text(value, label, maximum=300):
    if not isinstance(value, str) or not value.strip() or len(value)>maximum or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError(label + ' requires bounded nonblank text')
    return value


def _number(value, label, low, high):
    try:
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:raise ValueError()
        return float(value)
    except (ValueError,OverflowError) as exc:
        raise ValueError(label + ' requires a bounded finite number') from exc


def _ids(value, label, required=False):
    if not isinstance(value,list) or not (1 if required else 0)<=len(value)<=64:
        raise ValueError(label+' requires a bounded identifier list')
    for key in value:_text(key,label)
    if len(set(value))!=len(value):raise ValueError(label+' requires distinct identifiers')
    return value[:]


def _vector(value, label, low=-10000, high=10000):
    if not isinstance(value,list) or len(value)!=3:raise ValueError(label+' requires XYZ')
    return [_number(v,label,low,high) for v in value]


def _box(value, label):
    _obj(value,label,{'min','max'});result={k:_vector(value[k],label) for k in ('min','max')}
    if any(a>=b for a,b in zip(result['min'],result['max'])):raise ValueError(label+' has reversed or empty bounds')
    return result


def _assembly(value):
    _obj(value,'assembly',set(ASSEMBLY_BOUNDS)|{'ejector_xy_mm'})
    result={k:_number(value[k],'assembly.'+k,*v) for k,v in ASSEMBLY_BOUNDS.items()}
    points=value['ejector_xy_mm']
    if not isinstance(points,list) or not 1<=len(points)<=4:raise ValueError('Declare one to four ejector centres')
    result['ejector_xy_mm']=[]
    for point in points:
        if not isinstance(point,list) or len(point)!=2:raise ValueError('Ejectors require XY centres')
        result['ejector_xy_mm'].append([_number(v,'ejector centre',-250,250) for v in point])
    if len({tuple(p) for p in result['ejector_xy_mm']})!=len(points):raise ValueError('Ejector centres must be distinct')
    return result


def _cam(value):
    _obj(value,'cam',set(CAM_BOUNDS)|{'postprocessor','tools','travel_envelope_mm','clamps'})
    if value['postprocessor']!='linuxcnc_metric_absolute/0.1':raise ValueError('Fixed metric absolute LinuxCNC postprocessor required')
    result={k:_number(value[k],'cam.'+k,*v) for k,v in CAM_BOUNDS.items()}
    result['postprocessor']=value['postprocessor'];result['tools']={}
    _obj(value['tools'],'tools',{'pocket','guide_drill','bore_drill'})
    for role,tool in value['tools'].items():
        _obj(tool,'tool',TOOL_FIELDS)
        if tool['centre_cutting'] is not True:raise ValueError('Explicitly centre-cutting tools required')
        result['tools'][role]={k:_number(tool[k],'tool.'+k,.1,200) for k in TOOL_FIELDS-{'centre_cutting'}}
        result['tools'][role]['centre_cutting']=True
    result['travel_envelope_mm']=_box(value['travel_envelope_mm'],'travel_envelope_mm')
    if not isinstance(value['clamps'],list) or not 1<=len(value['clamps'])<=8:raise ValueError('Declare one to eight clamp envelopes')
    result['clamps']=[_box(v,'clamp') for v in value['clamps']]
    return result


def _json(raw):
    def pairs(rows):
        result={}
        for key,value in rows:
            if key in result:raise ValueError('Duplicate tooling JSON key')
            result[key]=value
        return result
    if not isinstance(raw,bytes) or len(raw)>16*1024*1024:raise ValueError('Tooling response exceeds16MiB')
    try:
        return json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,parse_float=finite_float,
            parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite tooling JSON')))
    except (UnicodeError,json.JSONDecodeError,RecursionError) as exc:raise ValueError('Strict tooling JSON required') from exc


def _semantic(raw, fmt):
    if fmt=='step':
        if not raw.startswith(b'ISO-10303-21;') or b'DATA;' not in raw or b'END-ISO-10303-21;' not in raw:raise ValueError('STEP entity data missing')
        pattern=rb"(FILE_NAME\s*\(\s*'[^']*'\s*,\s*)'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d'"
        normalized,count=re.subn(pattern,lambda m:m.group(1)+b"'<EXPORT_TIMESTAMP>'",raw,count=1)
        if count!=1:raise ValueError('Expected fixed STEP exporter timestamp is missing')
        return normalized
    return raw


class ToolingCompletion:
    def __init__(self,service,worker=None):
        self.service=service;self.ledger=service.ledger;self.artifacts=service.artifacts
        self.worker=worker or service.tooling.worker

    def _ref(self,key,kind=None):
        r=self.ledger.get(_text(key,'Record ID'))
        if digest({k:v for k,v in r.items() if k not in {'sequence','hash'}})!=r['hash']:
            raise ValueError('Retained tooling completion record hash differs from its contents')
        if kind is not None and r['kind']!=kind:raise ValueError('Tooling completion reference requires '+kind)
        return r

    def _tree(self,keys,purpose):
        if purpose!='research':raise ValueError('Tooling completion currently supports research only')
        pending=list(keys);seen=set()
        while pending:
            key=pending.pop(0)
            if key in seen:continue
            if len(seen)>=1024:raise ValueError('Tooling completion ancestry exceeds1024 records')
            r=self._ref(key);seen.add(key);pending.extend(r['parents'])
        require_use(self.ledger,list(keys),purpose)

    def _source_scope(self,keys,definition,cnc=None,press=None):
        pending=list(keys);seen=set()
        while pending:
            key=pending.pop(0)
            if key in seen:continue
            if len(seen)>=1024:raise ValueError('Tooling source ancestry exceeds1024 records')
            seen.add(key)
            r=self._ref(key)
            pending.extend(r['parents'])
            if r['kind'] not in {'source','claim','evidence_artifact'}:
                if key in keys:raise ValueError('Tooling sources require retained source evidence')
                continue
            for p in (r['payload'],r['payload'].get('scope',{})):
                _obj(p,'source scope')
                for field,expected in [('definition_id',definition['id']),('material_definition_id',definition['id']),
                    ('material_id',definition['payload']['material_id']),('cnc_machine_id',cnc),('machine_id',cnc or press)]:
                    if p.get(field) is not None and expected is not None and p[field]!=expected:
                        raise ValueError('Known tooling source scope contradicts '+field)

    def _payload(self,data,parents,purpose):
        parents=list(dict.fromkeys(parents));self._tree(parents,purpose)
        return dict(data,revision=REVISION,purpose=purpose,
            nature=derived_nature(self.ledger,parents,default='simulation'),qualification='NOT_QUALIFIED',
            permitted_uses=[purpose],computational_only=True,
            bound_record_hashes={key:self._ref(key)['hash'] for key in parents},**FLAGS),parents

    def _retain(self,kind,data,parents,purpose):
        payload,parents=self._payload(data,parents,purpose);record=self.ledger.append(kind,payload,parents)
        return {'record':record,'result':record['payload']}

    def _blob(self,raw,name,parents,purpose,media='application/json'):
        self._tree(parents,purpose)
        return self.artifacts.put(raw,name,media,parents,{'nature':derived_nature(self.ledger,parents,default='simulation'),
            'capture_channel':'transformation','permitted_uses':[purpose]})

    def _plan(self,kind,data,declared):
        p=deepcopy(_obj(data,'Tooling completion plan'));p.setdefault('purpose','research');purpose=p['purpose']
        common={'name','source_ids','purpose'}
        fields=common|({'design_id','cell_profile_id','assembly'} if kind=='mould_assembly_plan' else
                       {'mould_plan_id','component','cnc_machine_id','cam'})
        _obj(p,'Tooling completion plan',fields);_text(p['name'],'Name')
        sources=_ids(p['source_ids'],'source_ids',True)
        self._tree(sources+declared,purpose)
        if kind=='mould_assembly_plan':
            design=self._ref(p['design_id'],'tooling_design');cell=self._ref(p['cell_profile_id'],'tooling_cell_profile')
            self._tree([design['id'],cell['id']]+sources+declared,purpose)
            self.service.tooling.sealed(design,purpose);self.service.tooling.sealed(cell,purpose)
            compiled,_,_=self.service.tooling._compile({'design_id':design['id'],'purpose':purpose})
            if compiled['status']!='ready_for_geometry':raise ValueError('Mould assembly needs a ready exact tooling design')
            definition=self._ref(compiled['definition_id'],'material_definition')
            fit=self._ref(compiled['machine_fit_id'],'candidate_machine_fit')
            profile=self._ref(fit['payload']['profile_id'],'machine_capability_profile')
            if cell['payload']['machine_profile_id']!=profile['id']:raise ValueError('Mould cell and design bind different press profiles')
            self._source_scope(sources,definition,press=profile['payload']['machine_id'])
            cad=validate_cad(design['payload']['cad_input']);assembly=_assembly(p['assembly'])
            if geometry_expectations(cad) is None:raise ValueError('Explicit source-linked shrinkage is required')
            worker_input={'cad_input':cad,'assembly':assembly}
            expected={'design_id':design['id'],'design_hash':design['hash'],'cell_profile_id':cell['id'],
                'cell_profile_hash':cell['hash'],'definition_id':definition['id'],'definition_hash':definition['hash'],
                'cnc_machine_id':cell['payload']['cnc_machine_id'],'worker_input':worker_input,
                'status':'frozen_mould_concept_plan'}
            links=[design['id'],cell['id'],definition['id']]+sources+declared
        else:
            mould=self._frozen(p['mould_plan_id'],'mould_assembly_plan',purpose)
            cnc=self._ref(p['cnc_machine_id'],'machine')
            self._tree([mould['id'],cnc['id']]+sources+declared,purpose)
            if not isinstance(p['component'],str) or p['component'] not in {'fixed_plate','moving_plate'} or 'machining' not in cnc['payload'].get('processes',[]):
                raise ValueError('Prismatic CAM requires a supported plate and machining equipment')
            if cnc['id']!=mould['payload']['cnc_machine_id']:raise ValueError('CAM binds another exact CNC declaration')
            definition=self._ref(mould['payload']['definition_id'],'material_definition')
            self._source_scope(sources,definition,cnc=cnc['id'])
            normalized_cam=_cam(p['cam'])
            cell=self._ref(mould['payload']['cell_profile_id'],'tooling_cell_profile')
            limits=cell['payload']['cnc_limits'];travel=limits['travel_mm'];stock=limits['max_stock_mm']
            if any(v is None for v in travel+stock):raise ValueError('Offline CAM needs complete declared CNC travel and stock bounds')
            envelope=normalized_cam['travel_envelope_mm']
            if any(hi-lo>bound+1e-9 for lo,hi,bound in zip(envelope['min'],envelope['max'],travel)):
                raise ValueError('Local CAM envelope exceeds the exact declared CNC travel')
            assembly=mould['payload']['worker_input']['assembly']
            component_stock=[assembly['plate_length_mm'],assembly['plate_width_mm'],
                assembly['fixed_plate_mm' if p['component']=='fixed_plate' else 'moving_plate_mm']+assembly['seat_depth_mm']]
            if any(value>bound for value,bound in zip(component_stock,stock)):
                raise ValueError('CAM plate exceeds the exact declared CNC stock bounds')
            expected={'mould_plan_id':mould['id'],'mould_plan_hash':mould['hash'],'component':p['component'],
                'cnc_machine_id':cnc['id'],'cnc_machine_hash':cnc['hash'],'definition_id':definition['id'],
                'worker_input':{'assembly_input':mould['payload']['worker_input'],'component':p['component'],'cam':normalized_cam},
                'status':'frozen_offline_cam_plan'}
            links=[mould['id'],cnc['id'],definition['id']]+sources+declared
        payload=dict(expected,schema='polyforge.'+kind+'/0.1',name=p['name'],source_ids=sources,
            input_snapshot=p,declared_parent_ids=declared[:])
        return self._payload(payload,links,purpose)

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported tooling completion plan')
        declared=_ids([] if parents is None else parents,'parents');payload,links=self._plan(kind,data,declared)
        return self.ledger.append(kind,payload,links)

    def _frozen(self,key,kind,purpose):
        record=self._ref(key,kind);self._tree([record['id']],purpose)
        try:payload,parents=self._plan(kind,record['payload']['input_snapshot'],record['payload']['declared_parent_ids'])
        except (KeyError,TypeError) as exc:raise ValueError('Frozen tooling plan is incomplete') from exc
        if record['parents']!=parents or canonical(payload)!=canonical(record['payload']):
            raise ValueError('Frozen tooling plan differs from its source inputs')
        return record

    def _call(self,operation,inputs,parents,purpose):
        self._tree(parents,purpose)
        try:return self.worker.call(operation,inputs,timeout=180)
        except (ValueError,OSError) as exc:
            a=self._blob(canonical({'operation':operation,'input':inputs,'error':str(exc),
                'worker_stderr':getattr(exc,'diagnostics','')}).encode(),'tooling-completion-failure.json',parents,purpose)
            failure=self._retain('tooling_completion_failure',{'status':'failed','operation':operation,'input_digest':digest(inputs),
                'diagnostic_artifact_id':a['id'],'error':str(exc)},parents+[a['id']],purpose)
            error=ValueError(str(exc));error.result_record_id=failure['record']['id'];raise error from exc

    def _files(self,response,kind):
        wanted=ASSEMBLY_FILES if kind=='mould_assembly_result' else CAM_FILES
        artifacts=response.get('artifacts')
        if not isinstance(artifacts,list) or len(artifacts)!=len(wanted) or {v.get('filename') for v in artifacts if isinstance(v,dict)}!=wanted:
            raise ValueError('Tooling response must contain its fixed artifact set')
        result={};total=0
        for a in artifacts:
            extension=a['filename'].rsplit('.',1)[-1]
            fmt={'step':'step','stl':'stl','json':'json','nc':'gcode'}[extension]
            media={'step':'model/step','stl':'model/stl','json':'application/json','gcode':'text/plain'}[fmt]
            if a.get('format')!=fmt or a.get('media_type')!=media:raise ValueError('Tooling file format/media type differs from its fixed contract')
            try:raw=base64.b64decode(a['content_base64'],validate=True)
            except (ValueError,TypeError,KeyError) as exc:raise ValueError('Invalid tooling response artifact encoding') from exc
            total+=len(raw)
            if not raw or type(a.get('size_bytes')) is not int or a.get('size_bytes')!=len(raw) or hashlib.sha256(raw).hexdigest()!=a.get('sha256'):
                raise ValueError('Tooling response artifact hash/size differs')
            if hashlib.sha256(_semantic(raw,a.get('format'))).hexdigest()!=a.get('semantic_sha256'):
                raise ValueError('Tooling response artifact semantic hash differs')
            result[a['filename']]=(a,raw)
        if total>8*1024*1024:raise ValueError('Tooling completion artifacts exceed8MiB')
        return result

    @staticmethod
    def _core(response):
        return {k:deepcopy(v) for k,v in response.items() if k not in {'artifacts','worker_stderr'}} | {
            'artifact_semantic_hashes':{a['filename']:a['semantic_sha256'] for a in response['artifacts']}}

    def _validate(self,response,plan,kind):
        _obj(response,'Tooling worker response')
        if canonical(response.get('input_snapshot'))!=canonical(plan['payload']['worker_input']):
            raise ValueError('Tooling worker input differs from exact plan')
        expected='generated_for_engineering_review' if kind=='mould_assembly_result' else 'prepared_for_simulation_review'
        if (response.get('status')!=expected or response.get('machine_write_enabled') is not False
                or response.get('tool_cutting_authorized') is not False or response.get('production_ready') is not False):
            raise ValueError('Tooling worker status or authority differs')
        if not isinstance(response.get('worker_code_sha256'),str) or not re.fullmatch('[a-f0-9]{64}',response['worker_code_sha256']) or not isinstance(response.get('versions'),dict):
            raise ValueError('Tooling worker identity is incomplete')
        if kind=='mould_assembly_result':
            if response.get('backend')!='CadQuery/OpenCASCADE':
                raise ValueError('Actual CAD validity/interference evidence required')
            _number(response.get('metal_intersection_volume_mm3'),'metal_intersection_volume_mm3',0,1e-5)
            shapes=response.get('shapes')
            if not isinstance(shapes,dict) or set(shapes)!={'fixed_plate','moving_plate','cavity','core'}:
                raise ValueError('Four exact mould component solids required')
            for value in shapes.values():
                _obj(value,'CAD shape')
                if value.get('brep_valid') is not True or type(value.get('solid_count')) is not int or value['solid_count']!=1:
                    raise ValueError('Actual valid mould component solids required')
                _number(value.get('volume_mm3'),'CAD volume',1e-9,1e12)
        else:
            if (response.get('postprocessor')!='linuxcnc_metric_absolute/0.1' or type(response.get('move_count')) is not int
                    or not 1<=response['move_count']<=20000):
                raise ValueError('Fixed postprocessor and bounded simulated path required')
        return self._files(response,kind)

    def _store_result(self,kind,plan,response,inputs,parents,purpose,extra=None):
        files=self._validate(response,plan,kind);parents=list(dict.fromkeys([plan['id']]+parents))
        raw=self._blob(canonical(response).encode(),'mould-result.json' if kind=='mould_assembly_result' else 'offline-cam-result.json',parents,purpose)
        parents.append(raw['id']);retained={};scenes={}
        for name,(item,content) in files.items():
            a=self._blob(content,name,[raw['id']],purpose,item['media_type']);parents.append(a['id'])
            retained[name]={'artifact_id':a['id'],'sha256':a['payload']['sha256'],'semantic_sha256':item['semantic_sha256'],'size_bytes':len(content)}
            if item['format']=='stl':
                scene=self.service.geometry.operate('import_geometry',{'artifact_id':a['id'],'format':'stl','unit':'mm'})['record']
                parents.append(scene['id']);scenes[item['role']]=scene['id']
        core=self._core(response)
        data={'schema':'polyforge.'+kind+'/0.1','plan_id':plan['id'],'plan_hash':plan['hash'],
            'definition_id':plan['payload']['definition_id'],'status':response['status'],
            'artifact_id':raw['id'],'artifact_sha256':raw['payload']['sha256'],'files':retained,'scenes':scenes,
            'computation':core,'computation_digest':digest(core),'input_snapshot':deepcopy(inputs),'input_digest':digest(inputs),
            'engineering_release_established':False,'production_ready':False,'engineering_gaps':response['engineering_gaps']}
        data.update(extra or {})
        return self._retain(kind,data,parents,purpose)

    def _checked(self,key,purpose,recompute=False):
        record=self._ref(key)
        if record['kind'] not in {'mould_assembly_result','tooling_cam_result'}:raise ValueError('Tooling completion result required')
        self._tree([record['id']],purpose);p=record['payload'];kind=record['kind']
        plan=self._frozen(p.get('plan_id'),'mould_assembly_plan' if kind=='mould_assembly_result' else 'tooling_cam_plan',purpose)
        if p.get('plan_hash')!=plan['hash'] or plan['id'] not in record['parents']:
            raise ValueError('Tooling result plan binding differs')
        request=p.get('input_snapshot')
        expected_request_fields={'plan_id','purpose'}|({'mould_result_id'} if kind=='tooling_cam_result' else set())
        _obj(request,'Retained tooling request',expected_request_fields)
        if (request['plan_id']!=plan['id'] or request['purpose']!=purpose or p.get('purpose')!=purpose
                or p.get('input_digest')!=digest(request) or p.get('definition_id')!=plan['payload']['definition_id']
                or p.get('schema')!='polyforge.'+kind+'/0.1' or p.get('revision')!=REVISION):
            raise ValueError('Retained tooling request/result binding differs')
        for key,value in FLAGS.items():
            if p.get(key) is not value:raise ValueError('Tooling result cannot grant authority')
        if p.get('qualification')!='NOT_QUALIFIED' or p.get('production_ready') is not False or p.get('engineering_release_established') is not False:
            raise ValueError('Tooling result cannot establish release')
        a=self._ref(p.get('artifact_id'),'evidence_artifact')
        if a['id'] not in record['parents']:raise ValueError('Tooling response outside result ancestry')
        raw=self.artifacts.read(a['id'])
        if hashlib.sha256(raw).hexdigest()!=p.get('artifact_sha256'):raise ValueError('Original tooling response changed')
        response=_json(raw);files=self._validate(response,plan,kind);core=self._core(response)
        if p.get('status')!=response['status'] or p.get('computation_digest')!=digest(core) or canonical(p.get('computation'))!=canonical(core):
            raise ValueError('Tooling result differs from original computation')
        if canonical(p.get('engineering_gaps'))!=canonical(response['engineering_gaps']):
            raise ValueError('Tooling engineering limits differ from original output')
        expected_parents=[plan['id']]+([p.get('mould_result_id')] if kind=='tooling_cam_result' else [])+[a['id']]
        if set(p.get('files',{}))!=set(files):raise ValueError('Tooling file table is incomplete')
        expected_scenes={}
        for name,(item,content) in files.items():
            retained=p['files'][name];file=self._ref(retained.get('artifact_id'),'evidence_artifact')
            if file['id'] not in record['parents'] or retained.get('sha256')!=item['sha256'] or retained.get('semantic_sha256')!=item['semantic_sha256']:
                raise ValueError('Tooling file binding differs')
            if self.artifacts.read(file['id'])!=content:raise ValueError('Tooling file differs from original response')
            expected_parents.append(file['id'])
            if item['format']=='stl':
                scene_id=p.get('scenes',{}).get(item['role']);scene=self._ref(scene_id,'scene_geometry')
                if scene['payload'].get('artifact_id')!=file['id'] or scene['payload'].get('unit')!='mm':
                    raise ValueError('Tooling scene binds another component or unit')
                expected_scenes[item['role']]=scene_id;expected_parents.append(scene_id)
        if p.get('scenes')!=expected_scenes or record['parents']!=list(dict.fromkeys(expected_parents)):
            raise ValueError('Tooling result lineage or scene set differs')
        if p.get('bound_record_hashes')!={key:self._ref(key)['hash'] for key in record['parents']}:
            raise ValueError('Tooling result frozen parent hashes differ')
        if kind=='tooling_cam_result':
            mould,_=self._checked(p.get('mould_result_id'),purpose,recompute=recompute)
            self._cam_binding(plan,mould)
            if mould['id'] not in record['parents'] or p.get('mould_result_hash')!=mould['hash']:
                raise ValueError('CAM result binds another mould result')
            if request['mould_result_id']!=mould['id']:raise ValueError('CAM original request binds another mould result')
            component=plan['payload']['component'];sha=mould['payload']['files'][component+'.step']['sha256']
            if p.get('component_step_sha256')!=sha:raise ValueError('CAM component STEP binding differs')
        if recompute:
            operation='generate_mould_assembly' if kind=='mould_assembly_result' else 'plan_prismatic_cam'
            actual=self._call(operation,plan['payload']['worker_input'],[plan['id']],purpose)
            self._validate(actual,plan,kind)
            if canonical(self._core(actual))!=canonical(core):raise ValueError('Tooling completion cannot reproduce its original computation')
        return record,response

    @staticmethod
    def _cam_binding(plan,mould):
        if mould['payload'].get('plan_id')!=plan['payload']['mould_plan_id'] or mould['payload'].get('plan_hash')!=plan['payload']['mould_plan_hash']:
            raise ValueError('CAM requires the exact frozen mould plan result')

    def generate(self,data):
        p=deepcopy(_obj(data,'Mould request'));p.setdefault('purpose','research');_obj(p,'Mould request',{'plan_id','purpose'})
        plan=self._frozen(p['plan_id'],'mould_assembly_plan',p['purpose'])
        response=self._call('generate_mould_assembly',plan['payload']['worker_input'],[plan['id']],p['purpose'])
        return self._store_result('mould_assembly_result',plan,response,p,[],p['purpose'])

    def cam(self,data):
        p=deepcopy(_obj(data,'CAM request'));p.setdefault('purpose','research');_obj(p,'CAM request',{'plan_id','mould_result_id','purpose'})
        plan=self._frozen(p['plan_id'],'tooling_cam_plan',p['purpose'])
        mould,_=self._checked(p['mould_result_id'],p['purpose'],recompute=True);self._cam_binding(plan,mould)
        response=self._call('plan_prismatic_cam',plan['payload']['worker_input'],[plan['id'],mould['id']],p['purpose'])
        component=plan['payload']['component']
        return self._store_result('tooling_cam_result',plan,response,p,[mould['id']],p['purpose'],
            {'mould_result_id':mould['id'],'mould_result_hash':mould['hash'],
             'component_step_sha256':mould['payload']['files'][component+'.step']['sha256']})

    def verify(self,data):
        p=deepcopy(_obj(data,'Tooling verification'));p.setdefault('purpose','research');_obj(p,'Tooling verification',{'result_id','purpose'})
        record,_=self._checked(p['result_id'],p['purpose'],recompute=True)
        return self._retain('tooling_completion_verification',{'schema':'polyforge.tooling_completion_verification/0.1',
            'status':'verified_computation','result_id':record['id'],'result_hash':record['hash'],
            'verified_result_digest':digest(record['payload']),
            'verification_scope':'Original plans and artifacts recomputed; only the STEP FILE_NAME exporter timestamp is normalized.'},
            [record['id']],p['purpose'])

    def operate(self,operation,data):
        if operation not in OPERATIONS:raise ValueError('Unsupported tooling completion operation')
        if len(canonical(data).encode())>64*1024:raise ValueError('Tooling completion request exceeds64KiB')
        return {'generate_mould_assembly':self.generate,'plan_tooling_cam':self.cam,'verify_tooling_completion':self.verify}[operation](data)

    def state(self):
        return {'schema':REVISION,'collections':{kind:self.ledger.list(kind) for kind in (
            'mould_assembly_plan','mould_assembly_result','tooling_cam_plan','tooling_cam_result','tooling_completion_verification')},
            'supported_mould_profile':'two_plate_open_box_direct_pin_gate/0.1',
            'offline_cam_profile':'prismatic_seating_plate/0.1','qualification':'NOT_QUALIFIED',**FLAGS}


def seed_tooling_completion(service):
    """Prepare explicit synthetic plans; do not run CAD, cut or release a tool."""
    from .tooling_demo import seed_tooling
    key='polyforge.tooling_completion_control/0.1'
    prior=[r for r in service.ledger.list('tooling_completion_control') if r['payload'].get('control_key')==key]
    if prior:return dict(prior[-1]['payload']['ids'],created=False)
    old=seed_tooling(service);domain=ToolingCompletion(service)
    source=service.record('source',{'title':'Synthetic two-plate and offline CAM control','origin':'local','nature':'synthetic',
        'permitted_uses':['research'],'content':'Invented plate, seat, bore, tool, fixture and feed declarations exercise actual CAD and offline G-code generation. No shop setup, calibrated tool table, cutting performance, physical moulding or production release is established.'})
    assembly={'plate_length_mm':160.,'plate_width_mm':140.,'fixed_plate_mm':25.,'moving_plate_mm':25.,
        'seat_depth_mm':2.,'seat_clearance_mm':.2,'seat_relief_radius_mm':3.,'guide_diameter_mm':8.,'guide_clearance_mm':.1,
        'guide_edge_mm':14.,'cooling_diameter_mm':4.,'cooling_offset_y_mm':30.,'sprue_diameter_mm':6.,'gate_diameter_mm':1.5,
        'gate_land_mm':1.,'ejector_diameter_mm':3.,'ejector_clearance_mm':.05,'ejector_xy_mm':[[-12.,0.],[12.,0.]]}
    mould=domain.record('mould_assembly_plan',{'name':'Synthetic two-plate housing mould concept','design_id':old['design_id'],
        'cell_profile_id':old['cell_profile_id'],'assembly':assembly,'source_ids':[source['id']]})
    def tool(diameter,flute=40.,stickout=50.):return {'diameter_mm':diameter,'flute_length_mm':flute,'stickout_mm':stickout,
        'holder_radius_mm':10.,'holder_height_mm':20.,'centre_cutting':True}
    cam={'postprocessor':'linuxcnc_metric_absolute/0.1','tools':{'pocket':tool(6.,12.,30.),'guide_drill':tool(8.2),'bore_drill':tool(6.)},
        'feed_mm_min':400.,'plunge_mm_min':100.,'rapid_mm_min':2000.,'spindle_rpm':2500.,'stepdown_mm':1.,
        'stepover_fraction':.5,'peck_mm':3.,'safe_z_mm':10.,'breakthrough_mm':.5,'support_gap_mm':5.,
        'travel_envelope_mm':{'min':[-150.,-125.,-40.],'max':[150.,125.,100.]},
        'clamps':[{'min':[74.,-10.,-30.],'max':[95.,10.,5.]}]}
    plan=domain.record('tooling_cam_plan',{'name':'Synthetic fixed-plate machining review','mould_plan_id':mould['id'],
        'component':'fixed_plate','cnc_machine_id':old['cnc_machine_id'],'cam':cam,'source_ids':[source['id']]})
    ids={'mould_plan_id':mould['id'],'cam_plan_id':plan['id'],'source_id':source['id'],
        'definition_id':old['definition_id'],'cnc_machine_id':old['cnc_machine_id']}
    service.ledger.append('tooling_completion_control',{'control_key':key,'ids':ids,'nature':'synthetic'},[mould['id'],plan['id']])
    return dict(ids,created=True)
