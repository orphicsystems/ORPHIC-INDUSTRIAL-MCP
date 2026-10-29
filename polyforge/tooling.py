"""Source-bound prototype inserts, declared cell fit and dimensional feedback.

CAD generation and dimensional agreement do not release tooling or production.
The existing ledger, domain service and workflow owner remain authoritative.
"""
import base64
from copy import deepcopy
import hashlib
import html
import json
import math

from .ledger import canonical,digest
from .materials import derived_nature,require_use
from .tooling_contract import obj,number,validate_cad,validate_cell,validate_review,geometry_expectations
from .tooling_worker import ToolingWorker

KINDS=frozenset({'tooling_design','tooling_cell_profile','tooling_inspection_plan'})
OPERATIONS=frozenset({'probe_tooling_runtime','compile_tooling_design','generate_tooling_geometry','assess_tooling_fit',
    'assess_tooling_inspection','propose_tooling_revision','build_tooling_review_package'})
REVISION='polyforge.tooling/0.1'
FLAGS={'procurement_authorized':False,'production_authorized':False,'physical_execution_authorized':False,
    'machine_write_enabled':False,'tool_cutting_authorized':False,'physical_qualification_established':False}
OUTPUT_FILES={f'{name}.{extension}' for name in ('part','cavity','core') for extension in ('step','stl')}|{'manifest.json'}


def text(value,name,maximum=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum:raise ValueError(name+' needs bounded text')
    return value


def ids(value,name,required=False):
    if not isinstance(value,list) or len(value)>64 or required and not value or any(not isinstance(v,str) or not v for v in value) or len(value)!=len(set(value)):
        raise ValueError(name+' needs bounded distinct record IDs')
    return value


def close(a,b):
    try:return isinstance(a,(int,float)) and not isinstance(a,bool) and math.isfinite(a) and math.isclose(a,b,rel_tol=1e-7,abs_tol=1e-7)
    except (OverflowError,TypeError):return False


class Tooling:
    def __init__(self,service,worker=None):
        self.service=service;self.ledger=service.ledger;self.artifacts=service.artifacts;self.worker=worker or ToolingWorker()

    def ref(self,key,kind=None):
        r=self.ledger.get(text(key,'Record ID'))
        if kind and r['kind']!=kind:raise ValueError('Tooling reference must be '+kind)
        return r

    def rights(self,parents,purpose='research'):
        if purpose!='research':raise ValueError('Prototype tooling currently supports research purpose only')
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)

    def sources(self,value):
        for key in ids(value,'source_ids',True):
            if self.ref(key)['kind'] not in {'source','claim','evidence_artifact'}:raise ValueError('Tooling assumptions require retained source evidence')
        return value[:]

    def retain(self,kind,payload,parents,purpose='research',default='reported'):
        parents=list(dict.fromkeys(parents));self.rights(parents,purpose)
        record=self.ledger.append(kind,dict(payload,revision=REVISION,purpose=purpose,nature=derived_nature(self.ledger,parents,default=default),
            qualification='NOT_QUALIFIED',**FLAGS),parents)
        return {'record':record,'result':record['payload']}

    def blob(self,content,name,parents,purpose='research',media='application/json'):
        self.rights(parents,purpose)
        return self.artifacts.put(content,name,media,list(dict.fromkeys(parents)),
            {'nature':derived_nature(self.ledger,parents,default='simulation'),'capture_channel':'transformation','permitted_uses':[purpose]})

    def sealed(self,record,purpose):
        self.rights([record['id']],purpose)
        expected=record['payload'].get('bound_record_hashes')
        if not isinstance(expected,dict) or set(expected)!=set(record['parents']):raise ValueError('Tooling record must retain every frozen parent hash')
        if any(self.ref(key)['hash']!=value for key,value in expected.items()):raise ValueError('Frozen tooling reference changed')

    def _read(self,record):
        p=record['payload'];a=self.ref(p.get('artifact_id'),'evidence_artifact');self.rights([record['id'],a['id']],p.get('purpose','research'))
        if a['id'] not in record['parents']:raise ValueError('Tooling artifact must belong to its result lineage')
        raw=self.artifacts.read(a['id'])
        if hashlib.sha256(raw).hexdigest()!=p.get('artifact_sha256'):raise ValueError('Frozen tooling artifact changed')
        return json.loads(raw,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite tooling artifact')))

    def _fit(self,key,definition,purpose):
        return self.service.mix_simulation._fit(key,definition,purpose)

    def _process(self,key,definition,fit,purpose):
        record=self.ref(key,'mix_process_screen');p=record['payload'];self.rights([record['id']],purpose)
        if p.get('definition_id')!=definition['id'] or p.get('machine_fit_id')!=fit['id']:raise ValueError('Tooling process evidence must bind the exact material and machine fit')
        replay,parents,_=self.service.mix_simulation._process(p['input_snapshot'])
        if any(canonical(p.get(k))!=canonical(v) for k,v in replay.items()) or not set(parents)<=set(record['parents']):raise ValueError('Tooling process screen cannot be reproduced')
        return record

    def _parameter_sources(self,data,fields,parents,definition=None,equipment=None):
        mapping=obj(data.get('parameter_source_ids'),'parameter_source_ids',set(fields))
        for field in fields:
            for key in ids(mapping[field],field+' sources',True):
                record=self.ref(key)
                if record['kind'] not in {'source','claim','evidence_artifact'}:raise ValueError('Tooling parameters require source evidence')
                if definition is not None:
                    evidence=record['payload']
                    for alias in ('definition_id','material_definition_id'):
                        if evidence.get(alias) is not None and evidence[alias]!=definition['id']:raise ValueError('Typed tooling parameter evidence belongs to another exact material definition')
                    if evidence.get('material_id') is not None and evidence['material_id']!=definition['payload']['material_id']:raise ValueError('Typed tooling parameter evidence belongs to another material')
                for field_name,expected in (equipment or {}).get(field,{}).items():
                    if record['payload'].get(field_name) is not None and record['payload'][field_name]!=expected:raise ValueError('Typed tooling equipment evidence belongs to another machine or profile')
                parents.append(key)

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported tooling record kind')
        p=deepcopy(obj(data,'Tooling record'));canonical(p);purpose=p.get('purpose','research')
        links=list(ids([] if parents is None else parents,'parents'))+self.sources(p.get('source_ids'))
        common={'name','source_ids','purpose'};text(p.get('name'),'Name')
        if kind=='tooling_design':
            allowed=common|{'definition_id','machine_fit_id','process_screen_id','process_binding_basis','cad_input','review_inputs','parameter_source_ids',
                'supersedes_id','feedback_assessment_id','revision_actor','revision_reason'}
            if set(p)-allowed:raise ValueError('Unsupported tooling design fields')
            definition=self.ref(p.get('definition_id'),'material_definition');fit=self._fit(p.get('machine_fit_id'),definition,purpose)
            process=self._process(p.get('process_screen_id'),definition,fit,purpose)
            if self.ref(fit['payload']['profile_id'])['payload']['process']!='injection_moulding':raise ValueError('This insert template requires injection moulding')
            if p.get('process_binding_basis')!='nominal_wall_slit_reference':raise ValueError('Declare the separate nominal-wall slit reference basis')
            p['cad_input']=validate_cad(p.get('cad_input'));p['review_inputs']=validate_review(p.get('review_inputs'))
            self._parameter_sources(p,['part','shrinkage_fraction','stock','mesh','review_inputs'],links,definition)
            links += [definition['id'],fit['id'],process['id']]
            if p.get('supersedes_id'):
                previous=self.ref(p['supersedes_id'],'tooling_design');self.sealed(previous,purpose);links.append(previous['id'])
                if previous['payload']['definition_id']!=definition['id']:raise ValueError('A tooling revision must retain the material definition; create a separate design for another material')
                text(p.get('revision_actor'),'Revision actor');text(p.get('revision_reason'),'Revision reason')
                if p.get('feedback_assessment_id'):
                    assessment=self.ref(p['feedback_assessment_id'],'tooling_inspection_assessment')
                    self._inspection_replay(assessment,purpose)
                    if assessment['payload']['design_id']!=previous['id']:raise ValueError('Revision feedback belongs to another tooling design')
                    links.append(assessment['id'])
            elif any(p.get(k) for k in ('feedback_assessment_id','revision_actor','revision_reason')):raise ValueError('Revision feedback requires an exact superseded design')
            p.update(schema='polyforge.tooling_design/0.1',template='single_cavity_open_box/0.1',status='frozen_research_design',
                definition_hash=definition['hash'],machine_fit_hash=fit['hash'],process_screen_hash=process['hash'])
        elif kind=='tooling_cell_profile':
            if set(p)-common-{'machine_profile_id','cnc_machine_id','press_limits','cnc_limits','parameter_source_ids'}:raise ValueError('Unsupported tooling cell profile fields')
            profile=self.ref(p.get('machine_profile_id'),'machine_capability_profile');cnc=self.ref(p.get('cnc_machine_id'),'machine')
            if profile['payload']['process']!='injection_moulding' or 'machining' not in cnc['payload']['processes']:raise ValueError('Tooling cell requires injection press and declared machining equipment')
            p['press_limits'],p['cnc_limits']=validate_cell(p.get('press_limits'),p.get('cnc_limits'))
            self._parameter_sources(p,['press_limits','cnc_limits'],links,equipment={
                'press_limits':{'machine_id':profile['payload']['machine_id'],'machine_profile_id':profile['id'],'profile_id':profile['id']},
                'cnc_limits':{'machine_id':cnc['id'],'cnc_machine_id':cnc['id']}});links += [profile['id'],cnc['id']]
            p.update(schema='polyforge.tooling_cell_profile/0.1',status='source_declared_unvalidated',machine_profile_hash=profile['hash'],cnc_machine_hash=cnc['hash'])
        else:
            from .tooling_metrology import validate_spec
            if set(p)-common-{'design_id','spec'}:raise ValueError('Unsupported tooling inspection plan fields')
            design=self.ref(p.get('design_id'),'tooling_design');self.sealed(design,purpose);links.append(design['id'])
            p['spec']=validate_spec(p.get('spec'));expected=geometry_expectations(design['payload']['cad_input'])
            if expected is None:raise ValueError('Inspection targets require known shrinkage and an exact geometry design')
            available=expected['feature_nominals_mm']
            for feature in p['spec']['features']:
                name=feature['feature_id']
                if name not in available or name.startswith('part_')!=(p['spec']['stage']=='moulded_part'):raise ValueError('Inspection feature must belong to the exact nominal-part or compensated-insert stage')
            p.update(schema='polyforge.tooling_inspection_plan/0.1',status='frozen_dimensional_contract',design_hash=design['hash'])
        links=list(dict.fromkeys(links));self.rights(links,purpose)
        p['bound_record_hashes']={key:self.ref(key)['hash'] for key in links}
        return self.retain(kind,p,links,purpose)['record']

    def _compile(self,data):
        if set(data)-{'design_id','purpose'}:raise ValueError('Unsupported tooling compilation input')
        purpose=data.get('purpose','research');design=self.ref(data.get('design_id'),'tooling_design');self.sealed(design,purpose);p=design['payload']
        definition=self.ref(p['definition_id'],'material_definition');fit=self._fit(p['machine_fit_id'],definition,purpose)
        process=self._process(p['process_screen_id'],definition,fit,purpose);cad=validate_cad(p['cad_input']);review=validate_review(p['review_inputs'])
        expected=geometry_expectations(cad);checks=[]
        def check(code,status,actual,expected_value):checks.append({'code':code,'status':status,'actual':actual,'expected':expected_value})
        check('explicit_shrinkage','within' if expected is not None else 'unresolved',cad['shrinkage_fraction'],'three sourced fractions relative to tool dimensions')
        requirements=fit['payload']['requirements']
        for field,key,actual in [('projected_area','runner_projected_area_mm2',None if expected is None else expected['projected_area_mm2']),
                                 ('shot_volume','runner_volume_cm3',None if expected is None else expected['compensated_part_volume_mm3']/1000)]:
            target=requirements.get(field);extra=review[key];value=None if actual is None or extra is None else actual+extra
            reference=None if target is None else target['value']*(100 if field=='projected_area' else 1)
            check(field+'_identity','unresolved' if value is None or reference is None else 'within' if close(value,reference) else 'outside',value,reference)
        for key,reference in [('cavity_pressure_MPa',requirements.get('cavity_pressure',{}).get('value')),('clamp_safety_factor',requirements.get('clamp_margin'))]:
            value=review[key];check(key+'_identity','unresolved' if value is None or reference is None else 'within' if close(value,reference) else 'outside',value,reference)
        process_inputs=process['payload']['screen']['inputs_si'];part=cad['part']
        for key,reference in [('length_m',part['length_mm']/1000),('width_m',part['width_mm']/1000),('gap_m',part['wall_mm']/1000)]:
            value=process_inputs[key];check('slit_reference_'+key,'unresolved' if value is None else 'within' if close(value,reference) else 'outside',value,reference)
        ready=all(row['status']=='within' for row in checks)
        payload={'schema':'polyforge.tooling_compilation/0.1','status':'ready_for_geometry' if ready else 'blocked',
            'design_id':design['id'],'design_hash':design['hash'],'definition_id':definition['id'],'machine_fit_id':fit['id'],
            'process_screen_id':process['id'],'template':p['template'],'worker_input':cad,'geometry_expectations':expected,
            'checks':checks,'blocked_reasons':[row['code'] for row in checks if row['status']!='within'],
            'process_binding_basis':p['process_binding_basis'],'material_parameter_binding':'source_declared_unvalidated',
            'input_snapshot':deepcopy(data),'input_digest':digest(data)}
        return payload,[design['id'],fit['id'],process['id']],purpose

    def compile(self,data):
        result,parents,purpose=self._compile(data);return self.retain('tooling_compilation',result,parents,purpose)

    def invoke(self,operation,inputs,parents,purpose):
        self.rights(parents,purpose)
        try:return self.worker.call(operation,inputs,timeout=120)
        except (ValueError,OSError) as exc:
            diagnostic=self.blob(canonical({'operation':operation,'input':inputs,'error':str(exc),'worker_stderr':getattr(exc,'diagnostics','')}).encode(),
                'tooling-execution-failure.json',parents,purpose)
            failure=self.retain('tooling_execution_failure',{'schema':'polyforge.tooling_failure/0.1','status':'failed','operation':operation,
                'error':str(exc),'input_digest':digest(inputs),'artifact_id':diagnostic['id']},parents+[diagnostic['id']],purpose)
            error=ValueError(str(exc));error.result_record_id=failure['record']['id'];raise error from exc

    def probe(self,data):
        if set(data)-{'source_ids','purpose'}:raise ValueError('Unsupported tooling runtime probe input')
        parents=self.sources(data.get('source_ids'));purpose=data.get('purpose','research');response=self.invoke('probe',{},parents,purpose)
        return self.retain('tooling_runtime_probe',dict(response,schema='polyforge.tooling_runtime/0.1',status='probed'),parents,purpose)

    def generate(self,data):
        if set(data)-{'compilation_id','runtime_probe_id','purpose'}:raise ValueError('Unsupported tooling generation input')
        purpose=data.get('purpose','research');compiled=self.ref(data.get('compilation_id'),'tooling_compilation');self.rights([compiled['id']],purpose)
        replay,_,_=self._compile(compiled['payload']['input_snapshot'])
        if any(canonical(compiled['payload'].get(k))!=canonical(v) for k,v in replay.items()) or replay['status']!='ready_for_geometry':raise ValueError('A reproducible ready tooling compilation is required')
        links=[compiled['id'],replay['design_id']];probe=None
        if data.get('runtime_probe_id') is not None:
            probe=self.ref(data['runtime_probe_id'],'tooling_runtime_probe');self.rights([probe['id']],purpose);links.append(probe['id'])
        response=self.invoke('generate_insert_pair',replay['worker_input'],links,purpose)
        if probe and any(canonical(probe['payload'].get(k))!=canonical(response.get(k)) for k in ('versions','worker_revision','worker_code_sha256')):raise ValueError('CAD worker identity differs from the selected runtime probe')
        artifacts=response.get('artifacts');self._validate_worker(response,replay)
        raw=self.blob(canonical(response).encode(),'tooling-cad-result.json',links,purpose);links.append(raw['id'])
        retained={};scenes={}
        for item in artifacts:
            content=base64.b64decode(item['content_base64'],validate=True);filename=item['filename'];fmt=filename.rsplit('.',1)[-1]
            a=self.blob(content,filename,[raw['id']],purpose,{'step':'model/step','stl':'model/stl','json':'application/json'}[fmt]);links.append(a['id'])
            retained[filename]={'artifact_id':a['id'],'sha256':a['payload']['sha256'],'size_bytes':len(content)}
            if fmt=='stl':
                scene=self.service.geometry.operate('import_geometry',{'artifact_id':a['id'],'format':'stl','unit':'mm'})['record'];links.append(scene['id']);scenes[filename[:-4]]=scene['id']
        payload={'schema':'polyforge.tooling_geometry/0.1','status':'generated','design_id':replay['design_id'],'design_hash':replay['design_hash'],
            'definition_id':replay['definition_id'],'machine_fit_id':replay['machine_fit_id'],'compilation_id':compiled['id'],
            'artifact_id':raw['id'],'artifact_sha256':raw['payload']['sha256'],'files':retained,'scenes':scenes,
            'feature_nominals_mm':response['feature_nominals_mm'],'geometry_expectations':replay['geometry_expectations'],
            'backend':response['backend'],'units':response['units'],'shapes':response['shapes'],'complementarity':response['complementarity'],
            'coordinate_system':response['coordinate_system'],'warnings':response['warnings'],
            'versions':response.get('versions'),'worker_revision':response.get('worker_revision'),'worker_code_sha256':response.get('worker_code_sha256'),
            'input_digest':digest(data),'input_snapshot':deepcopy(data),'engineering_release_established':False}
        if probe:payload['runtime_probe_id']=probe['id']
        return self.retain('tooling_geometry',payload,links,purpose,default='simulation')

    def _validate_worker(self,response,compilation):
        if canonical(response.get('input_snapshot'))!=canonical(compilation['worker_input']):raise ValueError('CAD worker input identity differs from the frozen design')
        expected=compilation['geometry_expectations'];features=response.get('feature_nominals_mm')
        if not isinstance(features,dict) or set(features)!=set(expected['feature_nominals_mm']) or any(not close(features[k],v) for k,v in expected['feature_nominals_mm'].items()):raise ValueError('CAD dimensions differ from the compiled design')
        if response.get('units')!={'length':'mm','area':'mm2','volume':'mm3','angle':'deg'}:raise ValueError('CAD output requires explicit canonical millimetre units')
        for key in ('nominal_part_volume_mm3','compensated_part_volume_mm3','projected_area_mm2'):
            if not close(response.get(key),expected[key]):raise ValueError('CAD volume or projected area differs from the compiled design')
        shapes=obj(response.get('shapes'),'CAD shapes',{'part','cavity','core'})
        for key,shape in shapes.items():
            if not isinstance(shape,dict) or shape.get('brep_valid') is not True or shape.get('solid_count')!=1:raise ValueError('CAD output requires actual valid single-solid BReps')
            if not close(shape.get('volume_mm3'),expected['expected_solid_volumes_mm3'][key]):raise ValueError('CAD solid volume differs from independent loft/stock accounting')
        complement=obj(response.get('complementarity'),'CAD metal/gap complementarity')
        if complement.get('passed') is not True or not close(complement.get('metal_intersection_volume_mm3'),0.) or not close(complement.get('symmetric_gap_error_mm3'),0.):raise ValueError('CAD insert interference or polymer gap is invalid')
        items=response.get('artifacts')
        if not isinstance(items,list) or len(items)!=len(OUTPUT_FILES) or {v.get('filename') for v in items if isinstance(v,dict)}!=OUTPUT_FILES:raise ValueError('CAD worker must return the fixed STEP/STL/manifest files')
        total=0
        for item in items:
            try:raw=base64.b64decode(item['content_base64'],validate=True)
            except (ValueError,KeyError,TypeError) as exc:raise ValueError('Invalid CAD artifact encoding') from exc
            total+=len(raw)
            if not raw or len(raw)!=item.get('size_bytes') or hashlib.sha256(raw).hexdigest()!=item.get('sha256'):raise ValueError('CAD artifact digest or size mismatch')
        if total>8*1024*1024:raise ValueError('CAD artifacts exceed8MiB')

    def _geometry(self,key,purpose):
        record=self.ref(key,'tooling_geometry');p=record['payload'];self.rights([record['id']],purpose)
        compilation=self.ref(p.get('compilation_id'),'tooling_compilation');replay,_,_=self._compile(compilation['payload']['input_snapshot'])
        if not {compilation['id'],replay['design_id']}<=set(record['parents']):raise ValueError('Tooling geometry must retain its exact compilation and design lineage')
        if any(canonical(compilation['payload'].get(k))!=canonical(v) for k,v in replay.items()):raise ValueError('Tooling compilation cannot be reproduced')
        source=self._read(record);self._validate_worker(source,replay)
        if p.get('runtime_probe_id') is not None:
            probe=self.ref(p['runtime_probe_id'],'tooling_runtime_probe');self.rights([probe['id']],purpose)
            if probe['id'] not in record['parents'] or any(canonical(probe['payload'].get(k))!=canonical(source.get(k)) for k in ('versions','worker_revision','worker_code_sha256')):raise ValueError('CAD runtime probe identity differs from its retained run')
        for key in ('design_id','design_hash','definition_id','machine_fit_id'):
            if p.get(key)!=replay[key]:raise ValueError('Tooling geometry belongs to another compiled design')
        if canonical(p.get('feature_nominals_mm'))!=canonical(source['feature_nominals_mm']):raise ValueError('Tooling dimensions differ from original CAD output')
        for key in ('backend','units','shapes','complementarity','coordinate_system','warnings'):
            if canonical(p.get(key))!=canonical(source.get(key)):raise ValueError('Retained CAD geometry metrics differ from original output')
        items={item['filename']:item for item in source['artifacts']}
        if set(p.get('files',{}))!=OUTPUT_FILES:raise ValueError('Retained CAD artifact table is incomplete')
        for filename,item in p['files'].items():
            a=self.ref(item.get('artifact_id'),'evidence_artifact');self.rights([a['id']],purpose)
            if a['id'] not in record['parents']:raise ValueError('CAD file is outside the geometry lineage')
            raw=self.artifacts.read(a['id'])
            if hashlib.sha256(raw).hexdigest()!=items[filename]['sha256'] or raw!=base64.b64decode(items[filename]['content_base64'],validate=True):raise ValueError('Retained CAD file differs from its original result')
        return record,source,replay

    def _fit_assessment(self,data):
        if set(data)-{'geometry_id','cell_profile_id','purpose'}:raise ValueError('Unsupported tooling-fit input')
        purpose=data.get('purpose','research');geometry,source,compiled=self._geometry(data.get('geometry_id'),purpose)
        cell=self.ref(data.get('cell_profile_id'),'tooling_cell_profile');self.sealed(cell,purpose);c=cell['payload']
        design=self.ref(compiled['design_id'],'tooling_design');p=design['payload'];fit=self.ref(compiled['machine_fit_id'],'candidate_machine_fit')
        if c['machine_profile_id']!=fit['payload']['profile_id']:raise ValueError('Tooling cell must bind the exact press profile')
        press,cnc=validate_cell(c['press_limits'],c['cnc_limits']);review=p['review_inputs'];e=compiled['geometry_expectations'];checks=[]
        def compare(code,actual,limit,minimum=False):
            status='unresolved' if actual is None or limit is None else 'within' if (actual>=limit if minimum else actual<=limit) else 'outside'
            checks.append({'code':code,'status':status,'value':actual,'limit':limit,'unit':'mm','comparison':'>=' if minimum else '<='})
        assembly=review['mould_assembly_mm'];stock=p['cad_input']['stock'];inserts=[stock['length_mm'],stock['width_mm'],e['feature_nominals_mm']['assembled_insert_height_mm']]
        for i,axis in enumerate('xyz'):
            compare('insert_inside_declared_mould_'+axis,assembly[i],inserts[i],minimum=True)
            if i<2:compare('platen_'+axis,assembly[i],press['platen_mm'][i])
        for i,axis in enumerate('xy'):
            mode=press['tie_bar_mode']
            if mode=='tie_bar_less':checks.append({'code':'tie_bar_'+axis,'status':'not_applicable','reason':'source-declared tie-bar-less press'})
            else:compare('tie_bar_'+axis,assembly[i],press['tie_bar_clearance_mm'][i] if mode=='clearance_required' else None)
        compare('minimum_mould_height',assembly[2],press['mould_height_mm'][0],minimum=True);compare('maximum_mould_height',assembly[2],press['mould_height_mm'][1])
        compare('opening_stroke',review['required_opening_mm'],press['opening_stroke_mm'])
        compare('minimum_core_clearance',review['required_opening_mm'],e['feature_nominals_mm']['core_projection_mm'],minimum=True)
        for shape,z in [('cavity',e['feature_nominals_mm']['cavity_insert_height_mm']),('core',e['feature_nominals_mm']['core_insert_height_mm'])]:
            for i,axis in enumerate('xyz'):
                actual=[stock['length_mm'],stock['width_mm'],z][i]
                compare(shape+'_cnc_travel_'+axis,actual,cnc['travel_mm'][i]);compare(shape+'_cnc_stock_'+axis,actual,cnc['max_stock_mm'][i])
        checks.append({'code':'stock_material','status':'unresolved' if not cnc['supported_stock_materials'] else 'within' if stock['material'] in cnc['supported_stock_materials'] else 'outside','value':stock['material'],'supported':cnc['supported_stock_materials']})
        f=fit['payload'];process=self.ref(p['process_screen_id'],'mix_process_screen')['payload']
        checks.append({'code':'material_machine_envelope','status':'within' if f['status']=='within_declared_machine_envelope' else 'outside' if f['status']=='outside_declared_machine_envelope' else 'unresolved','source_status':f['status']})
        checks.append({'code':'material_process_screen','status':'within' if process['status']=='within_declared_screen' else 'outside' if process['status']=='outside_declared_screen' else 'unresolved','source_status':process['status']})
        statuses={r['status'] for r in checks};status='outside_declared_envelope' if 'outside' in statuses else 'unresolved_envelope' if 'unresolved' in statuses else 'within_declared_envelope'
        payload={'schema':'polyforge.tooling_fit_assessment/0.1','status':status,'geometry_id':geometry['id'],'design_id':design['id'],
            'definition_id':compiled['definition_id'],'machine_fit_id':fit['id'],'cell_profile_id':cell['id'],'checks':checks,
            'machining_orientation':'Source-declared fixed XY stock orientation; CNC Z compares full stock height only.',
            'parameter_binding':'source_declared_unvalidated','engineering_status':'hold_for_tooling_engineering',
            'engineering_gaps':['Complete mould-base, mounting, nozzle and ejector interfaces are not generated or verified.',
                'Gates/runners, vents, cooling, fasteners, ejection and toolholder/fixture accessibility require engineering review.',
                'No CAM/postprocessor, cutter collision analysis, authenticated equipment limits or qualified material/process evidence is bound.'],
            'input_snapshot':deepcopy(data),'input_digest':digest(data)}
        return payload,[geometry['id'],cell['id'],design['id'],fit['id'],p['process_screen_id']],purpose

    def fit(self,data):
        result,parents,purpose=self._fit_assessment(data);return self.retain('tooling_fit_assessment',result,parents,purpose)

    def _inspection(self,data):
        from .tooling_metrology import parse_measurements,assess_measurements
        if set(data)-{'plan_id','geometry_id','artifact_id','purpose'}:raise ValueError('Unsupported dimensional inspection input')
        purpose=data.get('purpose','research');plan=self.ref(data.get('plan_id'),'tooling_inspection_plan');self.sealed(plan,purpose)
        geometry,source,compiled=self._geometry(data.get('geometry_id'),purpose)
        if plan['payload']['design_id']!=geometry['payload']['design_id'] or plan['payload']['design_hash']!=compiled['design_hash']:raise ValueError('Inspection must bind the exact generated design revision')
        artifact=self.ref(data.get('artifact_id'),'evidence_artifact');parents=[plan['id'],geometry['id'],artifact['id']];self.rights(parents,purpose)
        context={'geometry_id':geometry['id'],'design_id':compiled['design_id'],'definition_id':compiled['definition_id'],
            'material_definition_id':compiled['definition_id'],'inspection_plan_id':plan['id'],'plan_id':plan['id'],'stage':plan['payload']['spec']['stage']}
        for key,expected in context.items():
            if artifact['payload'].get(key) is not None and artifact['payload'][key]!=expected:raise ValueError('Typed dimensional evidence belongs to another exact design, material, stage or inspection plan')
        raw=self.artifacts.read(artifact['id']);spec=plan['payload']['spec'];rows=parse_measurements(raw,spec)
        result=assess_measurements(spec,rows,source['feature_nominals_mm'])
        payload=dict(result,schema='polyforge.tooling_inspection_assessment/0.1',plan_id=plan['id'],geometry_id=geometry['id'],
            design_id=compiled['design_id'],design_hash=compiled['design_hash'],measurement_artifact_id=artifact['id'],
            measurement_sha256=artifact['payload']['sha256'],source_authenticity_established=False,calibrated_metrology_established=False,
            input_snapshot=deepcopy(data),input_digest=digest(data))
        return payload,parents,purpose

    def inspect(self,data):
        result,parents,purpose=self._inspection(data);return self.retain('tooling_inspection_assessment',result,parents,purpose)

    def _inspection_replay(self,record,purpose):
        self.rights([record['id']],purpose);replay,parents,_=self._inspection(record['payload']['input_snapshot'])
        if any(canonical(record['payload'].get(k))!=canonical(v) for k,v in replay.items()) or not set(parents)<=set(record['parents']):raise ValueError('Dimensional assessment cannot be reproduced from its source bytes')
        return replay

    def _proposal(self,data):
        if set(data)-{'assessment_id','purpose'}:raise ValueError('Unsupported tooling feedback input')
        purpose=data.get('purpose','research');assessment=self.ref(data.get('assessment_id'),'tooling_inspection_assessment')
        replay=self._inspection_replay(assessment,purpose)
        return {'schema':'polyforge.tooling_revision_proposal/0.1','status':'review_required',
            'assessment_id':assessment['id'],'design_id':replay['design_id'],'geometry_id':replay['geometry_id'],'dimensional_status':replay['status'],
            'feedback':replay['feedback'],'new_design_id':None,'automatic_geometry_update':False,'shrinkage_inferred':False,
            'next_step':'Review the original dimension/context evidence. Register an explicit tooling_design revision with supersedes_id, feedback_assessment_id, actor and reason; recompute material/machine/process bindings when geometry changes.',
            'input_snapshot':deepcopy(data),'input_digest':digest(data)},[assessment['id'],replay['design_id'],replay['geometry_id']],purpose

    def propose(self,data):
        result,parents,purpose=self._proposal(data);return self.retain('tooling_revision_proposal',result,parents,purpose)

    def document(self,data):
        if set(data)-{'geometry_id','fit_assessment_id','inspection_assessment_id','feedback_proposal_id','purpose'}:raise ValueError('Unsupported tooling documentation input')
        purpose=data.get('purpose','research');geometry,source,compiled=self._geometry(data.get('geometry_id'),purpose)
        fit=self.ref(data.get('fit_assessment_id'),'tooling_fit_assessment');self.rights([fit['id']],purpose)
        replay,_,_=self._fit_assessment(fit['payload']['input_snapshot'])
        if fit['payload'].get('geometry_id')!=geometry['id'] or any(canonical(fit['payload'].get(k))!=canonical(v) for k,v in replay.items()):raise ValueError('Tooling documentation requires the exact reproducible fit assessment')
        inspection=self.ref(data.get('inspection_assessment_id'),'tooling_inspection_assessment');i=self._inspection_replay(inspection,purpose)
        if i['geometry_id']!=geometry['id']:raise ValueError('Tooling documentation inspection belongs to another geometry')
        feedback=self.ref(data.get('feedback_proposal_id'),'tooling_revision_proposal');self.rights([feedback['id']],purpose)
        proposed,proposal_parents,_=self._proposal(feedback['payload']['input_snapshot'])
        if proposed['assessment_id']!=inspection['id'] or any(canonical(feedback['payload'].get(k))!=canonical(v) for k,v in proposed.items()) or not set(proposal_parents)<=set(feedback['parents']):raise ValueError('Tooling documentation feedback must reproduce the exact inspection review')
        design=self.ref(compiled['design_id'],'tooling_design');p=design['payload'];parents=[geometry['id'],fit['id'],inspection['id'],feedback['id'],design['id']]
        escape=lambda x:html.escape(str(x),quote=True)
        drawing=self._drawing(p,compiled)
        svg=self.blob(drawing.encode(),'tooling-footprint.svg',parents,purpose,'image/svg+xml');parents.append(svg['id'])
        body=''.join('<tr><th>'+escape(k)+'</th><td>'+escape(v)+'</td></tr>' for k,v in source['feature_nominals_mm'].items())
        report=('<!doctype html><html lang="en"><meta charset="utf-8"><title>POLYFORGE tooling review</title><body>'
            '<h1>POLYFORGE tooling review package</h1><p>Research prototype geometry — engineering review required.</p>'
            '<p>Design '+escape(design['id'])+' · SHA256 '+escape(design['hash'])+'</p>'
            '<p>Geometry '+escape(geometry['id'])+' · '+escape(geometry['payload']['artifact_sha256'])+'</p>'
            '<p>Cell fit: '+escape(replay['status'])+'; dimensional inspection: '+escape(i['status'])+'.</p>'
            '<p>All dimensions below are millimetres. Part dimensions are nominal; insert dimensions include explicitly declared shrinkage compensation.</p>'
            '<table><caption>Revision-bound dimensions</caption>'+body+'</table><h2>Declared inputs and provenance</h2><pre>'+escape(canonical(p))+'</pre>'
            '<h2>Cell checks</h2><pre>'+escape(json.dumps(replay['checks'],indent=2))+'</pre><h2>Inspection and unknowns</h2><pre>'+escape(json.dumps(i,indent=2))+'</pre>'
            '<h2>Engineering requirements</h2><ul>'+''.join('<li>'+escape(v)+'</li>' for v in replay['engineering_gaps'])+'</ul>'
            '<p>This package contains no CAM/G-code and grants no tool cutting, purchasing or production authority. Source clock, uncertainty and measurement context remain part of the evidence.</p></body></html>')
        sheet=self.blob(report.encode(),'tooling-review-sheet.html',parents,purpose,'text/html');parents.append(sheet['id'])
        return self.retain('tooling_review_package',{'schema':'polyforge.tooling_review_package/0.1','status':'prepared_for_internal_review',
            'design_id':design['id'],'geometry_id':geometry['id'],'fit_assessment_id':fit['id'],'inspection_assessment_id':inspection['id'],
            'feedback_proposal_id':feedback['id'],
            'drawing_artifact_id':svg['id'],'review_sheet_artifact_id':sheet['id'],'file_artifacts':deepcopy(geometry['payload']['files']),
            'engineering_status':'hold_for_tooling_engineering','cam_status':'not_generated','input_digest':digest(data)},parents,purpose)

    @staticmethod
    def _drawing(p,compiled):
        cad=p['cad_input'];part=cad['part'];stock=cad['stock'];e=compiled['geometry_expectations'];L=stock['length_mm'];W=stock['width_mm'];scale=500/max(L,W)
        x=70;y=90;width=L*scale;height=W*scale;topL=part['length_mm']/(1-cad['shrinkage_fraction'][0])*scale;topW=part['width_mm']/(1-cad['shrinkage_fraction'][1])*scale
        # A source-dimension projection, not a CAD drawing with GD&T or machining instructions.
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="900" height="650" viewBox="0 0 900 650">'
            '<title>POLYFORGE declared insert footprint</title><desc>Source-dimension schematic of the insert stock and compensated cavity footprint, in millimetres.</desc>'
            '<rect width="900" height="650" fill="white"/><g fill="none" stroke="#163840" stroke-width="2">'
            f'<rect x="{x}" y="{y}" width="{width}" height="{height}"/><rect x="{x+(width-topL)/2}" y="{y+(height-topW)/2}" width="{topL}" height="{topW}"/></g>'
            '<g fill="#163840" font-family="sans-serif" font-size="18"><text x="40" y="35">POLYFORGE · prototype insert review schematic</text>'
            f'<text x="70" y="70">Stock {L:g} × {W:g} mm · compensated cavity footprint</text>'
            f'<text x="70" y="{y+height+35}">Cavity {e["feature_nominals_mm"]["cavity_length_top_mm"]:.5g} × {e["feature_nominals_mm"]["cavity_width_top_mm"]:.5g} mm</text>'
            '<text x="40" y="560">Parting plane: Z = compensated part height; pull direction +Z.</text>'
            '<text x="40" y="590">No cooling, runner, ejector, fixture or toolpath layout is defined.</text>'
            '<text x="40" y="620">Engineering review required · dimensions and uncertainty remain source-bound.</text></g></svg>')

    def operate(self,operation,data):
        if not isinstance(data,dict):raise ValueError('Tooling operation input must be an object')
        methods={'probe_tooling_runtime':self.probe,'compile_tooling_design':self.compile,'generate_tooling_geometry':self.generate,
            'assess_tooling_fit':self.fit,'assess_tooling_inspection':self.inspect,'propose_tooling_revision':self.propose,
            'build_tooling_review_package':self.document}
        if operation not in methods:raise ValueError('Unsupported tooling operation')
        return methods[operation](data)

    def state(self):
        kinds=sorted(KINDS|{'tooling_runtime_probe','tooling_compilation','tooling_geometry','tooling_fit_assessment',
            'tooling_inspection_assessment','tooling_revision_proposal','tooling_review_package','tooling_execution_failure'})
        return dict(schema='polyforge.tooling/0.1',collections={kind:self.ledger.list(kind) for kind in kinds},
            worker_configured=self.worker.worker_python.is_file(),**FLAGS)
