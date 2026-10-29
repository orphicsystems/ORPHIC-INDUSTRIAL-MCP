"""Versioned OpenUSD scene projections and recorded, read-only telemetry replay.

The ledger retains authority. CAD/signal source declarations and replay status do
not authenticate a physical twin, certify SimReady, or predict moulding defects.
"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import math
import re

from .geometry import MAX_POINTS,MAX_TRIANGLES,positions
from .ledger import canonical,digest
from .materials import convert_feature_quantity,derived_nature,require_use

KINDS=frozenset({'twin_definition'})
OPERATIONS=frozenset({'export_twin_snapshot','replay_twin_telemetry'})
REVISION='polyforge.digital_twins/0.1'
TOKEN=re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,47}$')
LENGTH={'m':1.,'cm':.01,'mm':.001,'nm':1e-9,'angstrom':1e-10}
ASSET_KINDS={'machine','tool','part','material','material_definition','grade'}
MAX_FRAMES=256
MAX_SAMPLES=4096


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,limit=1000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(name+' needs bounded nonblank text')
    return value


def number(value,name,low=None,high=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' requires finite numeric data')
    if low is not None and value<low or high is not None and value>high:raise ValueError(name+' is outside its bounded domain')
    return float(value)


def ids(value,name,required=False,limit=256):
    if not isinstance(value,list) or len(value)>limit or required and not value or any(not isinstance(v,str) or not v for v in value) or len(set(value))!=len(value):raise ValueError(name+' requires bounded distinct record IDs')
    return value


def token(value,name):
    if not isinstance(value,str) or not TOKEN.fullmatch(value):raise ValueError(name+' requires a safe local token')
    return value


def vector(value,n,name):
    if not isinstance(value,list) or len(value)!=n:raise ValueError(name+' has an invalid vector shape')
    return [number(v,name) for v in value]


def stamp(value,name):
    try:
        result=datetime.fromisoformat(value.replace('Z','+00:00'))
        if result.tzinfo is None:raise ValueError('Timezone absent')
        return result
    except (AttributeError,TypeError,ValueError) as exc:raise ValueError(name+' needs an ISO timestamp with timezone') from exc


class DigitalTwins:
    def __init__(self,service,worker=None):
        self.service=service;self.ledger=service.ledger;self.artifacts=service.artifacts;self._worker=worker

    @property
    def worker(self):
        if self._worker is None:
            from .nvidia_worker import NvidiaWorker
            self._worker=NvidiaWorker()
        return self._worker

    def ref(self,key,kind=None):
        record=self.ledger.get(text(key,'record ID'))
        allowed={kind} if isinstance(kind,str) else kind
        if allowed and record['kind'] not in allowed:raise ValueError('Digital-twin reference has the wrong kind')
        return record

    def _contract(self,data):
        if set(data)-{'name','source_ids','assets','signal_bindings','work_order_id','up_axis','purpose','notes','supersedes','actor','reason'}:raise ValueError('Unsupported twin-definition fields')
        text(data.get('name'),'Twin name');purpose=data.get('purpose','research');text(purpose,'purpose',100)
        sources=ids(data.get('source_ids'),'source_ids',True,64)
        for key in sources:self.ref(key,{'source','evidence_artifact','claim'})
        require_use(self.ledger,sources,purpose)
        if 'notes' in data:text(data['notes'],'Twin notes',10000)
        axis=data.get('up_axis','Z')
        if axis not in {'Y','Z'}:raise ValueError('Stage up_axis requires Y or Z')
        assets=data.get('assets');bindings=data.get('signal_bindings',[])
        if not isinstance(assets,list) or not 1<=len(assets)<=32:raise ValueError('A twin needs 1–32 declared assets')
        if not isinstance(bindings,list) or len(bindings)>64:raise ValueError('At most 64 signal bindings are supported')
        parents=list(sources);names={};normalized=[];total_points=0;total_triangles=0
        order=self.ref(data['work_order_id'],'work_order') if data.get('work_order_id') else None
        if order:parents.append(order['id'])
        grade=self.ref(self.ref(order['payload']['part_id'],'part')['payload']['grade_id'],'grade') if order else None
        for original in assets:
            asset=deepcopy(obj(original,'Twin asset'))
            if set(asset)-{'id','record_id','geometry_id','translation','rotation_wxyz','scale','mass'}:raise ValueError('Unsupported twin asset fields')
            name=token(asset.get('id'),'Asset id')
            if name in names:raise ValueError('Twin asset IDs must be distinct')
            record=self.ref(asset.get('record_id'),ASSET_KINDS);parents.append(record['id']);names[name]=record
            require_use(self.ledger,[record['id']],purpose)
            if order:
                expected={'machine':order['payload']['machine_id'],'tool':order['payload']['tool_id'],'part':order['payload']['part_id'],
                    'grade':grade['id'],'material':grade['payload']['material_id']}
                if record['kind'] in expected and record['id']!=expected[record['kind']]:raise ValueError('Twin asset differs from the exact work-order scope')
                if record['kind']=='material_definition':
                    d=record['payload']
                    if d.get('material_id')!=grade['payload']['material_id'] or d.get('grade_id') not in (None,grade['id']):raise ValueError('Twin material definition differs from work-order material/grade')
                    if order['payload'].get('material_definition_id') not in (None,record['id']):raise ValueError('Twin definition differs from the bound work-order candidate')
            translation=obj(asset.get('translation'),'Asset translation')
            if set(translation)!={'value','unit'} or translation.get('unit') not in LENGTH:raise ValueError('Asset translation requires a vector and explicit length unit')
            t=[v*LENGTH[translation['unit']] for v in vector(translation['value'],3,'Asset translation')]
            if any(abs(v)>1e6 for v in t):raise ValueError('Asset translation exceeds the scene domain')
            q=vector(asset.get('rotation_wxyz'),4,'Asset rotation_wxyz');scale=vector(asset.get('scale'),3,'Asset scale')
            if abs(sum(v*v for v in q)-1)>1e-6 or any(not 0<v<=1e6 for v in scale):raise ValueError('Asset rotation must be a unit quaternion and scale must be positive/bounded')
            points=[];triangles=[];geometry=None
            if asset.get('geometry_id'):
                geometry=self.ref(asset['geometry_id'],'scene_geometry');parents.append(geometry['id']);g=geometry['payload']
                if g.get('unit') not in LENGTH:raise ValueError('Source geometry has unsupported length units')
                # Verify original retained bytes; a scene reference is not CAD authentication.
                original_artifact=self.ref(g.get('artifact_id'),'evidence_artifact');require_use(self.ledger,[geometry['id'],original_artifact['id']],purpose)
                self.artifacts.read(original_artifact['id']);parents.append(original_artifact['id'])
                points=[[v*LENGTH[g['unit']] for v in p] for p in positions(g.get('positions'))]
                if any(abs(v)>1e6 for p in points for v in p):raise ValueError('Source geometry exceeds the local scene domain')
                triangles=deepcopy(g.get('triangles',[]))
                if not isinstance(triangles,list):raise ValueError('Geometry triangles must be a list')
                for tri in triangles:
                    if not isinstance(tri,list) or len(tri)!=3 or any(isinstance(v,bool) or not isinstance(v,int) or not 0<=v<len(points) for v in tri):raise ValueError('Source geometry contains an invalid triangle')
                total_points+=len(points);total_triangles+=len(triangles)
                if total_points>MAX_POINTS or total_triangles>MAX_TRIANGLES:raise ValueError('Aggregate twin geometry budget exceeded')
            mass=None;mass_source=None
            if asset.get('mass') is not None:
                m=obj(asset['mass'],'Declared asset mass')
                if set(m)!={'value','unit','source_id'} or m.get('unit') not in {'kg','g'}:raise ValueError('Asset mass needs an explicit value/unit/source')
                mass=number(m['value'],'Asset mass',0)*(.001 if m['unit']=='g' else 1)
                if not 0<mass<=1e12:raise ValueError('Asset mass must be positive and <=1e12 kg')
                mass_source=self.ref(m['source_id'],{'source','evidence_artifact'})['id'];parents.append(mass_source)
            normalized.append({'id':name,'record_id':record['id'],'record_hash':record['hash'],'kind':record['kind'],
                'nature':record['payload'].get('nature','unreported'),'geometry_id':geometry['id'] if geometry else None,
                'points_m':points,'triangles':triangles,'translation_m':t,'rotation_wxyz':q,'scale':scale,'mass_kg':mass,'mass_source_id':mass_source})
        resolved=[];signals=set();destinations=set()
        for binding in bindings:
            if not isinstance(binding,dict) or set(binding)!={'signal_id','asset_id','attribute','unit'}:raise ValueError('Signal binding requires signal_id, local asset_id, attribute and unit')
            asset=binding['asset_id'];attribute=token(binding['attribute'],'Signal attribute')
            if asset not in names:raise ValueError('Signal binding names an unknown local asset')
            signal=self.ref(binding['signal_id'],'signal_definition');p=signal['payload'];target=names[asset]
            expected_machine=target['id'] if target['kind']=='machine' else order['payload']['machine_id'] if order else None
            if expected_machine is None or p.get('machine_id')!=expected_machine:raise ValueError('Signal must bind the exact asset/work-order machine')
            text(binding['unit'],'Signal display unit',80);kind='absolute_temperature' if p.get('quantity_kind')=='absolute_temperature' else 'generic'
            convert_feature_quantity(1,p.get('unit'),binding['unit'],kind)
            if signal['id'] in signals or (asset,attribute) in destinations:raise ValueError('Signal mappings cannot reuse a signal or overwrite an attribute')
            signals.add(signal['id']);destinations.add((asset,attribute));parents.append(signal['id'])
            resolved.append(dict(deepcopy(binding),semantics=p['semantics'],quantity_kind=p['quantity_kind'],calibration_status=p['calibration_status']))
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)
        return normalized,resolved,list(dict.fromkeys(parents))

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported twin registerable kind')
        data=deepcopy(obj(data,'Twin definition'));canonical(data);assets,bindings,links=self._contract(data)
        links+=ids(parents or [],'parents')
        if data.get('supersedes'):
            links.append(self.ref(data['supersedes'],'twin_definition')['id']);text(data.get('actor'),'Revision actor');text(data.get('reason'),'Revision reason')
        links=list(dict.fromkeys(links));purpose=data.get('purpose','research');require_use(self.ledger,links,purpose)
        diagnostics=[]
        for a in assets:
            if not a['points_m']:diagnostics.append({'asset_id':a['id'],'field':'geometry','state':'unreported'})
            if a['mass_kg'] is None:diagnostics.append({'asset_id':a['id'],'field':'mass','state':'unreported'})
            diagnostics.append({'asset_id':a['id'],'field':'thermal_boundary_and_material_parameters','state':'unreported'})
        payload=dict(data,schema='polyforge.twin_definition/0.1',revision=REVISION,up_axis=data.get('up_axis','Z'),purpose=purpose,
            status='static_definition',nature=derived_nature(self.ledger,links,default='reported'),diagnostics=diagnostics,
            qualification='NOT_QUALIFIED',physical_twin_established=False,simready_certified=False,simready_validated=False,production_authorized=False,machine_write_enabled=False)
        payload['input_digest']=digest(data)
        return self.ledger.append(kind,payload,links)

    def _load(self,key,purpose=None):
        definition=self.ref(key,'twin_definition');p=definition['payload'];purpose=purpose or p['purpose']
        if purpose!=p['purpose']:raise ValueError('Twin purpose must match its frozen definition')
        require_use(self.ledger,[definition['id']],purpose)
        raw={key:deepcopy(value) for key,value in p.items() if key in {'name','source_ids','assets','signal_bindings','work_order_id','up_axis','purpose','notes','supersedes','actor','reason'}}
        assets,bindings,parents=self._contract(raw);require_use(self.ledger,[definition['id'],*parents],purpose)
        return definition,assets,bindings,purpose

    def _retain(self,kind,payload,parents,purpose):
        parents=list(dict.fromkeys(parents));require_use(self.ledger,parents,purpose)
        payload=dict(payload,revision=REVISION,nature=derived_nature(self.ledger,parents,default='reported'),qualification='NOT_QUALIFIED',
            physical_twin_established=False,simready_certified=False,simready_validated=False,physical_accuracy_established=False,
            production_authorized=False,machine_write_enabled=False,purpose=purpose)
        record=self.ledger.append(kind,payload,parents);return {'result':deepcopy(record['payload']),'record':record}

    def _project(self,definition,assets,bindings,purpose,parents,frames=None):
        parents=list(dict.fromkeys(parents))
        request={'name':definition['payload']['name'],'definition_id':definition['id'],'definition_hash':definition['hash'],
            'up_axis':definition['payload']['up_axis'],'assets':assets,'bindings':bindings,'frames':frames or []}
        try:response=self.worker.call('export_usd',request,timeout=120)
        except ValueError as exc:
            record=self._retain('digital_twin_failure',{'status':'failed','operation':'export_usd','definition_id':definition['id'],
                'error':str(exc),'worker_diagnostics':str(getattr(exc,'diagnostics',''))[-16000:]},parents,purpose)['record']
            error=ValueError(str(exc));error.result_record_id=record['id'];raise error from exc
        usd=response.get('usd_text');manifest=obj(response.get('manifest'),'USD projection manifest')
        if not isinstance(usd,str) or not usd.startswith('#usda') or len(usd.encode())>16*1024*1024:raise ValueError('Worker did not return bounded USDA text')
        if manifest.get('definition_id')!=definition['id'] or manifest.get('definition_hash')!=definition['hash'] or manifest.get('meters_per_unit')!=1.:raise ValueError('USD projection differs from frozen identity/units')
        nature=derived_nature(self.ledger,parents,default='reported');metadata={'nature':nature,'capture_channel':'transformation','permitted_uses':[purpose]}
        with self.ledger.transaction():
            stage=self.artifacts.put(usd.encode(),'polyforge-twin-replay.usda' if frames else 'polyforge-twin.usda','text/plain',list(dict.fromkeys(parents)),metadata)
            receipt=self.artifacts.put(canonical(manifest).encode(),'polyforge-twin-manifest.json','application/json',[stage['id'],*list(dict.fromkeys(parents))],metadata)
            preview=response.get('scene_preview');scene=None;preview_blob=None
            if preview is not None:
                obj(preview,'USD scene preview');pts=positions(preview.get('positions'))
                if preview.get('unit')!='m':raise ValueError('USD preview must preserve SI metres')
                triangles=preview.get('triangles',[])
                if not isinstance(triangles,list) or len(triangles)>MAX_TRIANGLES:raise ValueError('USD preview triangle budget exceeded')
                for tri in triangles:
                    if not isinstance(tri,list) or len(tri)!=3 or any(isinstance(i,bool) or not isinstance(i,int) or not 0<=i<len(pts) for i in tri):raise ValueError('Invalid USD preview triangle')
                preview_blob=self.artifacts.put(canonical(preview).encode(),'polyforge-twin-scene.json','application/json',[stage['id'],receipt['id']],metadata)
                scene=self.ledger.append('scene_geometry',dict(preview,artifact_id=preview_blob['id'],source_sha256=preview_blob['payload']['sha256'],
                    format='openusd_projection',nature=nature,qualification='NOT_QUALIFIED',algorithm_revision=REVISION,
                    limitations=['Source geometry/transforms only; no physical validation, inferred deformation, collision or material solver.']),[stage['id'],receipt['id'],preview_blob['id']])
            retained={'usd_artifact_id':stage['id'],'manifest_artifact_id':receipt['id'],'scene_record_id':scene['id'] if scene else None,
                'scene_artifact_id':preview_blob['id'] if preview_blob else None,'preview_status':'retained_static_geometry' if scene else 'geometry_unreported',
                'versions':response.get('versions',{}),'worker_revision':response.get('worker_revision'),'worker_code_sha256':response.get('worker_code_sha256'),
                'worker_stderr':response.get('worker_stderr'),
                'projection_manifest':manifest}
            return retained,[stage['id'],receipt['id'],*([scene['id']] if scene else [])]

    def export(self,data):
        if set(data)-{'definition_id','purpose'}:raise ValueError('Unsupported twin export fields')
        definition,assets,bindings,purpose=self._load(data.get('definition_id'),data.get('purpose'));parents=[definition['id']]
        projection,outputs=self._project(definition,assets,bindings,purpose,parents)
        return self._retain('twin_snapshot',dict(projection,status='exported',mode='static_snapshot',definition_id=definition['id'],definition_hash=definition['hash'],
            authority='ledger_is_authoritative_usd_is_a_projection',diagnostics=definition['payload']['diagnostics'],
            input_digest=digest(data)),parents+outputs,purpose)

    def _cycle_frames(self,definition,bindings,cycle_ids):
        frames=[];parents=[]
        for key in ids(cycle_ids,'cycle_ids',True,MAX_FRAMES):
            cycle=self.ref(key,'cycle');p=cycle['payload'];order=self.ref(p.get('work_order_id'),'work_order');parents.extend([key,order['id']])
            if definition['payload'].get('work_order_id') and order['id']!=definition['payload']['work_order_id']:raise ValueError('Cycle belongs to a different twin work order')
            timestamp=p.get('started_at');stamp(timestamp,'Cycle association timestamp');samples=[]
            for binding in bindings:
                signal=self.ref(binding['signal_id'],'signal_definition')['payload'];value=None;unit=signal['unit'];reason=None
                if signal['machine_id']!=order['payload']['machine_id']:reason='no_cycle_for_signal_machine'
                else:
                    actual=p.get('actuals',{}).get(signal['parameter'])
                    if actual is not None:
                        obj(actual,'Retained cycle actual');value=number(actual.get('value'),'Retained cycle actual');unit=actual.get('unit')
                    else:reason='actual_unreported'
                if signal['semantics']=='setpoint':value=None;reason='setpoint_not_a_cycle_actual'
                samples.append({'signal_id':binding['signal_id'],'value':value,'unit':unit,'source_timestamp':None,'quality':'unreported',
                    'source_status':reason or 'retained_cycle_actual','calibration_status':signal['calibration_status']})
            frames.append({'timestamp':timestamp,'timestamp_basis':'cycle_association_not_sensor_time','cycle_id':key,'cycle_status':p.get('status'),'samples':samples})
        return frames,parents

    def _gateway_frames(self,definition,bindings,artifact_ids,purpose):
        frames=[];parents=[]
        for key in ids(artifact_ids,'artifact_ids',True,MAX_FRAMES):
            artifact=self.ref(key,'evidence_artifact');require_use(self.ledger,[key],purpose);content=self.artifacts.read(key)
            if len(content)>2*1024*1024:raise ValueError('Gateway snapshot exceeds 2 MiB')
            try:data=json.loads(content,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite telemetry')))
            except (ValueError,UnicodeError) as exc:raise ValueError('Gateway snapshot requires finite JSON') from exc
            obj(data,'Gateway snapshot')
            if data.get('ok') is not True:raise ValueError('Only successful retained gateway reads can be replayed')
            session=self.ref(data.get('session_id'),'acquisition_session');interface=self.ref(data.get('interface_id'),'interface_capability')
            if session['payload'].get('interface_id')!=interface['id']:raise ValueError('Gateway snapshot session/interface mismatch')
            if not {session['id'],interface['id']}<=set(artifact['parents']):raise ValueError('Gateway snapshot must retain its exact session/interface ancestry')
            order=self.ref(session['payload'].get('work_order_id'),'work_order')
            if definition['payload'].get('work_order_id') and order['id']!=definition['payload']['work_order_id']:raise ValueError('Gateway read belongs to a different twin work order')
            if interface['payload'].get('machine_id')!=order['payload'].get('machine_id'):raise ValueError('Gateway snapshot machine mismatch')
            if artifact['payload'].get('nature')!=session['payload'].get('nature'):raise ValueError('Gateway artifact and session evidence origins differ')
            timestamp=data.get('captured_at');capture=stamp(timestamp,'Gateway capture timestamp')
            if capture<stamp(session['payload']['started_at'],'Session start'):raise ValueError('Gateway capture predates acquisition session')
            raw=obj(data.get('samples'),'Gateway source samples');mapping=interface['payload']['source_mappings'];samples=[]
            for binding in bindings:
                signal=self.ref(binding['signal_id'],'signal_definition')['payload'];source=next((k for k,v in mapping.items() if v==binding['signal_id']),None)
                sample=raw.get(source) if source is not None else None
                if sample is None:samples.append({'signal_id':binding['signal_id'],'value':None,'unit':signal['unit'],'source_timestamp':None,'quality':'unreported','source_status':'signal_unreported','calibration_status':signal['calibration_status']});continue
                obj(sample,'Gateway source sample');code=sample.get('status_code')
                if 'unit' in sample and sample['unit']!=signal['unit']:raise ValueError('Gateway sample unit conflicts with frozen signal definition')
                if 'semantics' in sample and sample['semantics']!=signal['semantics']:raise ValueError('Gateway sample semantics conflict with frozen signal definition')
                if isinstance(code,bool) or not isinstance(code,int) or not 0<=code<2**32:raise ValueError('Gateway quality needs an unsigned OPC UA status code')
                quality='good' if code&0xC0000000==0 else 'uncertain' if code&0xC0000000==0x40000000 else 'bad'
                source_time=sample.get('source_timestamp')
                if source_time is not None:stamp(source_time,'Source timestamp')
                if sample.get('server_timestamp') is not None:stamp(sample['server_timestamp'],'Server timestamp')
                value=sample.get('value')
                if value is not None:value=number(value,'Gateway sample value')
                samples.append({'signal_id':binding['signal_id'],'value':value,'unit':signal['unit'],'source_timestamp':source_time,'quality':quality,
                    'source_status':code,'server_timestamp':sample.get('server_timestamp'),'calibration_status':signal['calibration_status']})
            parents.extend([key,session['id'],interface['id'],order['id']])
            frames.append({'timestamp':timestamp,'timestamp_basis':'retained_gateway_capture','gateway_artifact_id':key,'samples':samples})
        return frames,list(dict.fromkeys(parents))

    def replay(self,data):
        if set(data)-{'definition_id','cycle_ids','artifact_ids','as_of','freshness_timeout_s','thresholds','purpose'}:raise ValueError('Unsupported twin replay fields')
        if ('cycle_ids' in data)==('artifact_ids' in data):raise ValueError('Replay selects exactly one cycle_ids or gateway artifact_ids input')
        definition,assets,bindings,purpose=self._load(data.get('definition_id'),data.get('purpose'))
        if not bindings:raise ValueError('Telemetry replay requires frozen signal bindings')
        reference=stamp(data.get('as_of'),'Replay as_of');freshness=number(data.get('freshness_timeout_s'),'freshness_timeout_s',1,86400)
        thresholds=data.get('thresholds',[])
        if not isinstance(thresholds,list) or len(thresholds)>64:raise ValueError('At most 64 explicit thresholds are supported')
        by_signal={b['signal_id']:b for b in bindings};limits={}
        for threshold in thresholds:
            if not isinstance(threshold,dict) or set(threshold)-{'signal_id','unit','min','max'} or not {'min','max'}&set(threshold):raise ValueError('Threshold requires a bound signal, unit and min/max')
            signal=threshold.get('signal_id')
            if signal not in by_signal or signal in limits:raise ValueError('Threshold signal is unbound or reused')
            b=by_signal[signal];kind='absolute_temperature' if b['quantity_kind']=='absolute_temperature' else 'generic';bound={}
            for name in ('min','max'):
                if name in threshold:bound[name]=convert_feature_quantity(number(threshold[name],'Threshold'),threshold.get('unit'),b['unit'],kind)
            if bound.get('min',-math.inf)>bound.get('max',math.inf):raise ValueError('Threshold minimum exceeds maximum')
            limits[signal]=bound
        if 'cycle_ids' in data:frames,inputs=self._cycle_frames(definition,bindings,data['cycle_ids'])
        else:frames,inputs=self._gateway_frames(definition,bindings,data['artifact_ids'],purpose)
        if len(frames)*len(bindings)>MAX_SAMPLES:raise ValueError('Replay exceeds 4096 field samples')
        parents=list(dict.fromkeys([definition['id'],*inputs]));require_use(self.ledger,parents,purpose)
        previous=None;previous_source={};first=None;output=[];rows=[];breaches=0;verified_breaches=0;unresolved=0
        for frame in frames:
            captured=stamp(frame['timestamp'],'Frame timestamp')
            if captured>reference:raise ValueError('Replay frame occurs after the explicit as_of time')
            if previous is not None and captured<=previous:raise ValueError('Replay frame timestamps must be strictly increasing in supplied order')
            previous=captured;first=first or captured;values=[]
            for sample in frame['samples']:
                b=by_signal[sample['signal_id']];kind='absolute_temperature' if b['quantity_kind']=='absolute_temperature' else 'generic';value=sample['value']
                if value is not None:value=convert_feature_quantity(value,sample['unit'],b['unit'],kind)
                source=stamp(sample['source_timestamp'],'Source timestamp') if sample['source_timestamp'] else None
                age=(reference-source).total_seconds() if source else None
                fresh='unknown' if source is None else 'future' if source>captured or age<0 else 'fresh' if age<=freshness else 'stale'
                if source is not None:
                    if b['signal_id'] in previous_source and source<previous_source[b['signal_id']]:fresh='out_of_order'
                    previous_source[b['signal_id']]=source
                valid=value is not None and sample['quality']=='good' and fresh=='fresh' and b['calibration_status'] in {'documented','not_applicable'}
                status='not_requested';breach=False
                if b['signal_id'] in limits:
                    if b['semantics']=='setpoint':status='not_evaluated_setpoint'
                    elif value is None:status='unknown'
                    else:
                        bound=limits[b['signal_id']];breach=('min' in bound and value<bound['min']) or ('max' in bound and value>bound['max'])
                        status=('breach' if breach else 'within')+('' if valid else '_unverified')
                    breaches+=bool(breach)
                    verified_breaches+=bool(breach and valid)
                if not valid:unresolved+=1
                row={**deepcopy(sample),'value':value,'unit':b['unit'],'semantics':b['semantics'],'quantity_kind':b['quantity_kind'],
                    'freshness':fresh,'age_s':age,'threshold_status':status,'replay_context_complete':valid,
                    'timestamp':frame['timestamp'],'timestamp_basis':frame['timestamp_basis'],'prim_path':'/Polyforge/'+b['asset_id'],
                    'cycle_id':frame.get('cycle_id'),'cycle_status':frame.get('cycle_status'),'gateway_artifact_id':frame.get('gateway_artifact_id'),
                    'attribute':'polyforge:signals:'+b['attribute']}
                rows.append(row)
                # Bad/uncertain/future/stale readings remain in the report but
                # author a USD value block rather than an apparently current value.
                display=value if sample['quality'] not in {'bad','uncertain'} and fresh not in {'future','stale','out_of_order'} else None
                values.append({key:row[key] for key in ('signal_id','source_timestamp','quality','freshness','calibration_status','threshold_status')}|{'value':display,'reported_value':value})
            output.append({'time_s':(captured-first).total_seconds(),'timestamp':frame['timestamp'],'samples':values})
        projection,artifacts=self._project(definition,assets,bindings,purpose,parents,output)
        return self._retain('twin_telemetry_replay',dict(projection,schema='polyforge.twin_telemetry_replay/0.1',status='completed',mode='recorded_replay',
            definition_id=definition['id'],definition_hash=definition['hash'],as_of=data['as_of'],freshness_timeout_s=freshness,
            frame_count=len(frames),sample_count=len(rows),frames=output,rows=rows,threshold_breach_count=breaches,verified_context_breach_count=verified_breaches,unresolved_sample_count=unresolved,
            synchronization_status='not_live',prediction_status='no_quality_or_maintenance_model_bound',input_digest=digest(data),
            limitations=['Recorded replay/explicit thresholds only; not a live synchronized twin, anomaly-trained model or moulding defect forecast.',
                'Cycle times are associations, not invented sensor source timestamps. Freshness is relative to the caller-declared historical as_of.',
                'Signal definitions/calibration and raw samples remain source assertions; no instrument or physical state is authenticated.',
                'Threshold breaches do not establish sink marks, flash, weld lines, maintenance need or safe control changes.',
                'USD source values use discrete string samples; numeric visualization needs a held reader or exact sample selection. Missing/bad/stale data is explicitly blocked.',
                'Static geometry is not inferred thermal deformation.']),parents+artifacts,purpose)

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Digital-twin operation'));canonical(data)
        if operation=='export_twin_snapshot':return self.export(data)
        if operation=='replay_twin_telemetry':return self.replay(data)
        raise ValueError('Unsupported digital-twin operation')

    def state(self):
        kinds=('twin_definition','twin_snapshot','twin_telemetry_replay','digital_twin_failure')
        return {'schema':'polyforge.digital_twin_workspace/0.1','collections':{kind:self.ledger.list(kind) for kind in kinds},
            'ledger_authoritative':True,'physical_twin_established':False,'machine_write_enabled':False}
