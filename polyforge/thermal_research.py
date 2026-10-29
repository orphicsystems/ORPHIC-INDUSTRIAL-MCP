"""Explicit thermal protocols and provisional density/trajectory estimates.

These operations retain computational hypotheses and their actual inputs. They
do not manufacture observations, establish equilibration, or qualify a grade.
"""
import base64
from copy import deepcopy
import hashlib
import json
import math

import numpy as np

from .ingestion import _csv
from .ledger import canonical,digest
from .materials import require_use,derived_nature

KINDS=frozenset()
OPERATIONS=frozenset({'compile_thermal_md_protocol','run_thermal_verification',
                       'analyze_density_temperature','analyze_diffusion_window'})
REVISION='polyforge.thermal_research/0.1'
LENGTH={'m':1.,'nm':1e-9,'angstrom':1e-10}
TIME={'s':1.,'ns':1e-9,'ps':1e-12,'fs':1e-15}


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def number(value,name,minimum=None,maximum=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' must be finite numeric')
    if minimum is not None and value<minimum or maximum is not None and value>maximum:raise ValueError(name+' is outside the supported domain')
    return float(value)


def integer(value,name,minimum,maximum):
    if isinstance(value,bool) or not isinstance(value,int) or not minimum<=value<=maximum:raise ValueError(name+' must be a bounded integer')
    return value


def text(value,name,limit=1000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(name+' requires bounded nonempty text')
    return value


def identities(value,name,limit=100):
    if not isinstance(value,list) or len(value)>limit or any(not isinstance(v,str) or not v for v in value) or len(value)!=len(set(value)):raise ValueError(name+' needs bounded distinct IDs')
    return value


def quantity(value,name,units):
    obj(value,name)
    if set(value)!={'value','unit'} or value.get('unit') not in units:raise ValueError(name+' requires explicit supported value/unit')
    result=number(value['value'],name)*units[value['unit']]
    if not math.isfinite(result):raise ValueError(name+' conversion is nonfinite')
    return result


def temperature(value,name):
    obj(value,name)
    if set(value)!={'value','unit'} or value.get('unit') not in {'K','C','degC','°C'}:raise ValueError(name+' needs absolute K or C')
    result=number(value['value'],name)+(0 if value['unit']=='K' else 273.15)
    if not 0<result<=1500:raise ValueError(name+' must be positive absolute temperature <=1500 K')
    return result


def line_fit(x,y):
    x=np.asarray(x,dtype=float);y=np.asarray(y,dtype=float)
    if len(x)<3 or len(set(x.tolist()))<3:return None
    center=float(np.mean(x));den=float(np.dot(x-center,x-center))
    if den<=0:return None
    slope=float(np.dot(x-center,y-float(np.mean(y)))/den)
    intercept=float(np.mean(y))-slope*center
    residual=y-(slope*x+intercept);sse=float(np.dot(residual,residual));sst=float(np.dot(y-np.mean(y),y-np.mean(y)))
    return {'slope':slope,'intercept':intercept,'r2':None if sst<=np.finfo(float).tiny else 1-sse/sst,'sse':sse,'count':len(x)}


def npt_deck(temp,pressure,compressibility,steps,dt,seed,continuation):
    """The exact source-controlled local verification deck; no shell fields."""
    return f'''integrator = md
nsteps = {steps}
dt = {dt:.12g}
nstxout = 1
nstvout = 0
nstfout = 0
nstenergy = 1
nstlog = 1
cutoff-scheme = Verlet
nstlist = 1
rlist = 0.8
coulombtype = Cut-off
rcoulomb = 0.8
vdwtype = Cut-off
rvdw = 0.8
pbc = xyz
constraints = h-bonds
continuation = {'yes' if continuation else 'no'}
gen-vel = {'no' if continuation else 'yes'}
gen-temp = {temp:.12g}
gen-seed = {seed}
ld-seed = {seed}
tcoupl = v-rescale
tc-grps = System
tau-t = 0.1
ref-t = {temp:.12g}
pcoupl = c-rescale
pcoupltype = isotropic
tau-p = 5
ref-p = {pressure:.12g}
compressibility = {compressibility:.12g}
'''


class ThermalExecutionError(ValueError):
    def __init__(self,message,record_id):super().__init__(message);self.result_record_id=record_id


class ThermalResearch:
    def __init__(self,ledger,artifacts,scientific_adapter=None):
        self.ledger=ledger;self.artifacts=artifacts;self.scientific_adapter=scientific_adapter

    def ref(self,identity,kind=None):
        record=self.ledger.get(text(identity,'record ID'))
        if kind and record['kind']!=kind:raise ValueError('Thermal reference must be '+kind)
        return record

    def parents(self,data,initial):
        parents=list(initial)
        for identity in identities(data.get('source_ids',[]),'source_ids'):
            record=self.ref(identity)
            if record['kind'] not in {'source','evidence_artifact','observation'}:raise ValueError('Thermal evidence must be source/artifact/observation')
            parents.append(identity)
        if data.get('material_id'):parents.append(self.ref(data['material_id'],'material')['id'])
        for identity in identities(data.get('equilibration_evidence_ids',[]),'equilibration_evidence_ids'):
            parents.append(self.ref(identity)['id'])
        parents=list(dict.fromkeys(parents));require_use(self.ledger,parents,data.get('purpose','research'));return parents

    def nature(self,data,parents,default='simulation'):
        origin=data.get('origin',default)
        if origin not in {'simulation','reported','synthetic'}:raise ValueError('Thermal analysis origin must be simulation, reported or synthetic')
        return 'synthetic' if origin=='synthetic' else derived_nature(self.ledger,parents,default=origin)

    def retain(self,kind,payload,parents):
        payload.update(schema='polyforge.'+kind+'/0.1',revision=REVISION,qualification='NOT_QUALIFIED',production_authorized=False,machine_write_enabled=False)
        record=self.ledger.append(kind,payload,list(dict.fromkeys(parents)));return {'result':record['payload'],'record':record}

    def put(self,content,name,media_type,parents,nature,purpose):
        return self.artifacts.put(content,name,media_type,parents,{'nature':nature,'permitted_uses':[purpose],
            'capture_channel':'synthetic_generator' if nature=='synthetic' else ('solver' if nature=='simulation' else 'document'),'qualification':'NOT_QUALIFIED'})

    def compile_protocol(self,data):
        allowed={'name','material_id','coordinates_artifact_id','topology_artifact_id','force_field_revision','source_ids','schedule','pressure','compressibility','dt','seed','profile','purpose','assumptions'}
        if set(data)-allowed:raise ValueError('Unsupported thermal protocol fields')
        text(data.get('name'),'Protocol name');purpose=data.get('purpose','research')
        parents=self.parents(data,[]);diagnostics=[];artifacts={}
        if not data.get('source_ids'):diagnostics.append({'field':'source_ids','message':'Protocol assumptions and force-field parameter sources are unresolved'})
        for field in ('coordinates_artifact_id','topology_artifact_id'):
            if not data.get(field):diagnostics.append({'field':field,'message':'Exact retained input artifact is unresolved'});continue
            record=self.ref(data[field],'evidence_artifact');require_use(self.ledger,[record['id']],purpose)
            self.artifacts.read(record['id']);parents.append(record['id']);artifacts[field]={'id':record['id'],'sha256':record['payload']['sha256']}
        revision=data.get('force_field_revision')
        if revision is None:diagnostics.append({'field':'force_field_revision','message':'Exact force-field revision is unresolved'})
        else:text(revision,'force_field_revision')
        profile=data.get('profile')
        if profile not in {'local_verification','external_production'}:raise ValueError('Declare local_verification or external_production profile')
        schedule=data.get('schedule')
        if not isinstance(schedule,list) or not 1<=len(schedule)<=64:raise ValueError('Thermal schedule requires 1–64 explicit phases')
        pressure=quantity(data.get('pressure'),'Pressure',{'bar':1.,'Pa':1e-5,'kPa':.01,'MPa':10.})
        if not 1e-6<=pressure<=10000:raise ValueError('Pressure must be in [1e-6,10000] bar')
        compressibility=None
        if data.get('compressibility') is None:diagnostics.append({'field':'compressibility','message':'Material compressibility is unresolved; no water value is assumed'})
        else:
            compressibility=quantity(data['compressibility'],'Compressibility',{'1/bar':1.})
            if not 1e-12<=compressibility<=.1:raise ValueError('Compressibility must be in [1e-12,.1] 1/bar')
        dt=quantity(data.get('dt'),'Timestep',{'ps':1.,'fs':.001})
        if not .0001<=dt<=.002:raise ValueError('Timestep must be .0001–.002 ps')
        seed=integer(data.get('seed'),'seed',0,2**31-1);normalized=[]
        for phase in schedule:
            if not isinstance(phase,dict) or set(phase)!={'temperature','steps'}:raise ValueError('Schedule phases need exactly temperature and steps')
            kelvin=temperature(phase['temperature'],'Phase temperature')
            if kelvin<1:raise ValueError('Protocol phase temperature must be at least 1 K')
            normalized.append({'temperature_K':kelvin,'steps':integer(phase['steps'],'Phase steps',1,10**9)})
        total=sum(p['steps'] for p in normalized)
        if profile=='local_verification' and (len(normalized)>3 or total>500 or any(p['steps']>250 for p in normalized)):
            raise ValueError('Local verification supports at most 3 phases, 250 steps/phase and 500 total steps')
        assumptions=data.get('assumptions',[])
        if not isinstance(assumptions,list) or len(assumptions)>100 or any(not isinstance(a,str) or not a.strip() for a in assumptions):raise ValueError('Assumptions must contain bounded explicit text')
        nature=self.nature(data,parents);decks=[]
        if compressibility is not None:
            for index,phase in enumerate(normalized):
                content=npt_deck(phase['temperature_K'],pressure,compressibility,phase['steps'],dt,seed,index>0).encode()
                artifact=self.put(content,f'thermal-phase-{index:02}.mdp','text/plain',parents,nature,purpose)
                decks.append({'phase':index,'artifact_id':artifact['id'],'sha256':artifact['payload']['sha256']});parents.append(artifact['id'])
        payload={'name':data['name'],'material_id':data.get('material_id'),'profile':profile,
            'status':'blocked' if diagnostics else ('ready' if profile=='local_verification' else 'prepared_unbound'),
            'diagnostics':diagnostics,'execution_ready':not diagnostics and profile=='local_verification',
            'input_artifacts':artifacts,'force_field_revision':revision,'schedule':normalized,'pressure_bar':pressure,'compressibility_per_bar':compressibility,
            'dt_ps':dt,'seed':seed,'total_steps':total,'scheduled_duration_ps':total*dt,'mdp_decks':decks,'purpose':purpose,'nature':nature,
            'executor':'bounded_local_GROMACS_verification' if profile=='local_verification' else None,
            'assumptions':assumptions,'equilibration_established':False,'input_digest':digest(data),
            'limitations':['Stepwise NPT temperature phases; thermostat/barostat settings are explicit in every retained deck.',
                'A short runtime verification is not an equilibrated polymer production calculation or evidence of Tg.',
                'Force-field/material applicability and parameter/charge coverage require independent evidence.',
                'External production profiles only prepare decks; no long-run executor, allocation or checkpoint service is bound.']}
        return self.retain('thermal_md_protocol',payload,parents)

    def run_verification(self,data):
        if set(data)-{'protocol_id','purpose'}:raise ValueError('Thermal verification accepts only a retained protocol_id and purpose')
        protocol=self.ref(data.get('protocol_id'),'thermal_md_protocol');plan=protocol['payload'];purpose=data.get('purpose',plan['purpose'])
        if purpose!=plan['purpose']:raise ValueError('Execution purpose differs from the frozen protocol')
        parents=[protocol['id']];require_use(self.ledger,parents,purpose)
        if plan['status']!='ready' or plan['profile']!='local_verification' or not plan['execution_ready']:raise ValueError('Only ready bounded local-verification profiles can execute')
        if self.scientific_adapter is None:raise ValueError('Scientific worker is unbound for thermal verification')
        inputs={'schedule':plan['schedule'],'pressure_bar':plan['pressure_bar'],'compressibility_per_bar':plan['compressibility_per_bar'],
                'dt_ps':plan['dt_ps'],'seed':plan['seed'],'deck_sha256s':[d['sha256'] for d in plan['mdp_decks']]}
        for field,key in [('coordinates_artifact_id','coordinates_content'),('topology_artifact_id','topology_content')]:
            item=plan['input_artifacts'][field];record=self.ref(item['id'],'evidence_artifact')
            if record['payload']['sha256']!=item['sha256']:raise ValueError('Thermal input artifact changed from its frozen manifest')
            inputs[key]=base64.b64encode(self.artifacts.read(item['id'])).decode()
        nature=derived_nature(self.ledger,parents,default='simulation')
        try:result=self.scientific_adapter._worker('verify_thermal_npt',inputs,timeout=120)
        except Exception as exc:
            files=[]
            for item in getattr(exc,'files',[]):
                blob=self.put(base64.b64decode(item['content_base64'],validate=True),item['filename'],item.get('media_type','application/octet-stream'),parents,nature,purpose)
                files.append(blob['id'])
            failed=self.retain('thermal_md_verification',{'protocol_id':protocol['id'],'status':'failed','error':str(exc),'nature':nature,
                'artifact_ids':files,'equilibration_established':False},parents+files)
            raise ThermalExecutionError(str(exc),failed['record']['id']) from exc
        files=[]
        for item in result.pop('files',[]):
            artifact_parents=list(parents)
            if item.get('source_filename'):
                sources=[f for f in files if f['filename']==item['source_filename']]
                if len(sources)!=1:raise ValueError('Thermal preview lacks its retained original trajectory')
                artifact_parents.append(sources[0]['id'])
            artifact=self.put(base64.b64decode(item['content_base64'],validate=True),item['filename'],item.get('media_type','application/octet-stream'),artifact_parents,nature,purpose)
            files.append({'id':artifact['id'],'filename':artifact['payload']['filename'],'sha256':artifact['payload']['sha256']})
            if item['filename']=='thermal-trajectory-preview.json':result['trajectory_preview_artifact_id']=artifact['id']
            if item['filename']=='thermal-unwrapped.trr':result['trajectory_artifact_id']=artifact['id']
            if item['filename']=='thermal-density.csv':result['density_artifact_id']=artifact['id']
        result.update(protocol_id=protocol['id'],material_id=plan.get('material_id'),nature=nature,artifacts=files,equilibration_established=False)
        return self.retain('thermal_md_verification',result,parents+[f['id'] for f in files])

    @staticmethod
    def fit_density(rows,windows,min_r2):
        grouped={}
        for row in rows:grouped.setdefault(row['temperature_K'],[]).append(row['density_kg_m3'])
        values=sorted((t,float(np.mean(v))) for t,v in grouped.items())
        if len(values)<6:return None,['At least six distinct temperature states are required']
        x=np.asarray([v[0] for v in values]);y=np.asarray([v[1] for v in values]);choices=[]
        if windows is not None:
            lo=(x>=windows['low'][0])&(x<=windows['low'][1]);hi=(x>=windows['high'][0])&(x<=windows['high'][1]);choices=[(lo,hi)]
        else:choices=[(np.arange(len(x))<i,np.arange(len(x))>=i) for i in range(3,len(x)-2)]
        accepted=[];reasons=[]
        for lo,hi in choices:
            first=line_fit(x[lo],y[lo]);second=line_fit(x[hi],y[hi])
            if first is None or second is None:reasons.append('Each fitting regime needs at least three distinct temperatures');continue
            difference=first['slope']-second['slope'];scale=max(abs(first['slope']),abs(second['slope']),1.)
            if abs(difference)<=1e-8*scale:reasons.append('Density regimes are parallel or insufficiently distinguishable');continue
            tg=(second['intercept']-first['intercept'])/difference
            gap=(float(max(x[lo])),float(min(x[hi])))
            if not gap[0]<=tg<=gap[1]:reasons.append('The fitted intersection is outside the gap between observed regimes');continue
            if first['slope']>=0 or second['slope']>=first['slope']:reasons.append('Density slopes do not show the declared two-regime thermal-expansion ordering');continue
            if any(f['r2'] is None or f['r2']<min_r2 for f in (first,second)):reasons.append('A regime fails the declared fit-quality threshold');continue
            accepted.append({'temperature_K':float(tg),'low':first,'high':second,'gap_K':list(gap),'fit_sse':first['sse']+second['sse'],
                'fitted_temperatures_K':{'low':x[lo].tolist(),'high':x[hi].tolist()}})
        if not accepted:return None,sorted(set(reasons))
        return min(accepted,key=lambda fit:fit['fit_sse']),[]

    def density(self,data):
        allowed={'artifact_id','columns','units','direction','windows','min_r2','bootstrap_samples','seed','origin','material_id','equilibration_evidence_ids','source_ids','purpose','name','cooling_rate'}
        if set(data)-allowed:raise ValueError('Unsupported density-temperature fields')
        artifact=self.ref(data.get('artifact_id'),'evidence_artifact');parents=self.parents(data,[artifact['id']]);content=self.artifacts.read(artifact['id'])
        if len(content)>4*1024*1024:raise ValueError('Density CSV is limited to 4 MiB')
        header,raw,skipped=_csv(content)
        if len(raw)>10000:raise ValueError('Density analysis is limited to 10000 rows')
        columns=obj(data.get('columns'),'Density columns');units=obj(data.get('units'),'Density units')
        if set(columns)-{'temperature','density','replica'} or not {'temperature','density'}<=columns.keys() or any(c not in header for c in columns.values()):raise ValueError('Map temperature/density and optional replica to retained CSV columns')
        if set(units)!={'temperature','density'} or units['temperature'] not in {'K','C','degC','°C'} or units['density'] not in {'kg/m3','g/cm3'}:raise ValueError('Density units require absolute K/C and kg/m3 or g/cm3')
        if data.get('direction') not in {'cooling','heating'}:raise ValueError('Declare cooling or heating direction')
        rows=[];missing=[]
        for line,row in raw:
            if any(not row[columns[key]].strip() for key in ('temperature','density')):
                missing.append({'source_row':line,'reason':'Missing temperature or density remains unknown'});continue
            try:t=temperature({'value':float(row[columns['temperature']]),'unit':units['temperature']},'CSV temperature');rho=number(float(row[columns['density']]),'CSV density',minimum=0)
            except (ValueError,OverflowError) as exc:raise ValueError(f'Density CSV line {line}: {exc}') from exc
            if rho<=0:raise ValueError('Density must be positive')
            replica=row[columns['replica']].strip() if 'replica' in columns else 'single_capture'
            if not replica:missing.append({'source_row':line,'reason':'Missing replica identifier'});continue
            rows.append({'source_row':line,'temperature_K':t,'density_kg_m3':rho*(1000 if units['density']=='g/cm3' else 1),'replica':replica})
        windows=None
        if data.get('windows') is not None:
            supplied=obj(data['windows'],'Temperature windows')
            if set(supplied)!={'low','high'}:raise ValueError('Temperature windows require low and high')
            windows={}
            for key in ('low','high'):
                values=supplied[key]
                if not isinstance(values,list) or len(values)!=2:raise ValueError('Each temperature window needs min/max quantities')
                windows[key]=[temperature(q,key+' window') for q in values]
                if windows[key][0]>=windows[key][1]:raise ValueError('Temperature window is reversed')
            if windows['low'][1]>=windows['high'][0]:raise ValueError('Density fitting windows must be distinct and ordered')
        threshold=number(data.get('min_r2',.95),'min_r2',0,1);samples=integer(data.get('bootstrap_samples',200),'bootstrap_samples',0,1000);seed=integer(data.get('seed',42),'seed',0,2**31-1)
        fit,reasons=self.fit_density(rows,windows,threshold);replicas=sorted({r['replica'] for r in rows});draws=[]
        if fit and len(replicas)>=2 and samples:
            rng=np.random.default_rng(seed)
            for _ in range(samples):
                selected=rng.choice(replicas,size=len(replicas),replace=True).tolist();sample=[r for replica in selected for r in rows if r['replica']==replica]
                estimate,_=self.fit_density(sample,windows,threshold)
                if estimate is not None:draws.append(estimate['temperature_K'])
        interval=None
        if len(draws)>=max(20,int(.8*samples)):
            interval={'min':float(np.quantile(draws,.025)),'max':float(np.quantile(draws,.975)),'unit':'K','method':'declared_replica_bootstrap','successful_samples':len(draws),'requested_samples':samples}
        nature=self.nature(data,parents,artifact['payload'].get('nature') if artifact['payload'].get('nature') in {'reported','simulation','synthetic'} else 'reported')
        cooling_rate=data.get('cooling_rate')
        if cooling_rate is not None:
            obj(cooling_rate,'Cooling rate')
            if cooling_rate.get('unit') not in {'K/s','K/ps'} or set(cooling_rate)!={'value','unit'}:raise ValueError('Cooling rate requires positive K/s or K/ps')
            number(cooling_rate['value'],'Cooling rate',minimum=np.finfo(float).tiny)
        payload={'name':data.get('name','Density-temperature transition analysis'),'artifact_id':artifact['id'],'source_sha256':artifact['payload']['sha256'],
            'status':'estimated' if fit else 'unresolved','candidate_temperature':None if fit is None else {'value':fit['temperature_K'],'unit':'K'},
            'fits':fit,'diagnostics':reasons,'direction':data['direction'],'cooling_rate':cooling_rate,'input_windows_K':windows,'min_r2':threshold,
            'replica_ids':replicas,'interval':interval,'uncertainty_status':'conditional_declared_replica_interval' if interval else 'unavailable',
            'missing_rows':missing,'skipped_empty_rows':skipped,'used_source_rows':[r['source_row'] for r in rows],
            'material_id':data.get('material_id'),'equilibration_evidence_ids':data.get('equilibration_evidence_ids',[]),'equilibration_established':False,
            'nature':nature,'input_digest':digest(data),
            'limitations':['Two-regime density intersection is a provisional transition estimate, not a validated glass-transition measurement.',
                'A fit and a selected trajectory tail do not establish equilibration; cooling rate, morphology and force-field applicability remain separately scoped.',
                'Replica labels and linked evidence are caller declarations, not proof of independent preparations.',
                'A single capture has no independent-replica uncertainty interval.']}
        return self.retain('density_temperature_analysis',payload,parents)

    @staticmethod
    def diffusion_fit(times,msd,fit_min,fit_max,dimensions,min_r2,alpha_bounds):
        times=np.asarray(times,dtype=float);msd=np.asarray(msd,dtype=float)
        use=(times>=fit_min)&(times<=fit_max)&(times>0)&(msd>0)
        if use.sum()<4:return None,['Diffusive window needs at least four positive lag/MSD points']
        x=times[use];y=msd[use];fit=line_fit(x,y);logfit=line_fit(np.log(x),np.log(y))
        if fit is None or logfit is None:return None,['Diffusive window is underdetermined']
        alpha=logfit['slope'];reasons=[]
        if fit['slope']<=0:reasons.append('MSD slope is nonpositive')
        if fit['r2'] is None or fit['r2']<min_r2:reasons.append('MSD window fails the declared linear-fit threshold')
        if not alpha_bounds[0]<=alpha<=alpha_bounds[1]:reasons.append('MSD log-log slope is inconsistent with the declared diffusive regime')
        result={'diffusion_coefficient_m2_s':fit['slope']/(2*dimensions),'slope_m2_s':fit['slope'],'intercept_m2':fit['intercept'],
            'r2':fit['r2'],'log_log_alpha':alpha,'lag_points':int(use.sum()),'fit_window_s':[float(x.min()),float(x.max())]}
        return (None,reasons) if reasons else (result,[])

    def diffusion(self,data):
        allowed={'artifact_id','analysis_id','length_unit','time_unit','unwrapped','dimensions','atom_indices','fit_window','max_lag','min_r2','alpha_bounds','origin','material_id','source_ids','purpose','name'}
        if set(data)-allowed:raise ValueError('Unsupported diffusion fields')
        if bool(data.get('artifact_id'))==bool(data.get('analysis_id')):raise ValueError('Choose a retained trajectory artifact or a trajectory_analysis record')
        if data.get('unwrapped') is not True:raise ValueError('Diffusion requires explicitly declared unwrapped coordinates')
        dimensions=data.get('dimensions',[0,1,2])
        if not isinstance(dimensions,list) or not 1<=len(dimensions)<=3 or any(isinstance(v,bool) or v not in (0,1,2) for v in dimensions) or len(set(dimensions))!=len(dimensions):raise ValueError('dimensions must select distinct coordinate axes')
        window=obj(data.get('fit_window'),'Fit window')
        if set(window)!={'min','max'}:raise ValueError('Fit window needs explicit min/max times')
        fit_min=quantity(window['min'],'Minimum lag',TIME);fit_max=quantity(window['max'],'Maximum lag',TIME)
        if not 0<fit_min<fit_max:raise ValueError('Fit lags must be positive and ordered')
        threshold=number(data.get('min_r2',.95),'min_r2',0,1);alpha=data.get('alpha_bounds',[.8,1.2])
        if not isinstance(alpha,list) or len(alpha)!=2:raise ValueError('alpha_bounds needs two finite bounds')
        alpha=[number(v,'alpha bound',0,3) for v in alpha]
        if not alpha[0]<alpha[1]:raise ValueError('alpha bounds are reversed')
        curves=[];replica_diagnostics=[];parents=[]
        if data.get('analysis_id'):
            record=self.ref(data['analysis_id'],'trajectory_analysis');parents=self.parents(data,[record['id']]);payload=record['payload']
            snapshot=payload.get('input_snapshot',{})
            if snapshot.get('unwrapped') is not True:raise ValueError('Original trajectory analysis does not declare unwrapped coordinates')
            if data.get('atom_indices') is not None or dimensions!=[0,1,2]:raise ValueError('Existing total MSD cannot be reselected into axes or atoms')
            curve=payload.get('curve',{});time_unit=curve.get('time_unit');value_unit=curve.get('value_unit')
            if time_unit not in TIME or value_unit not in {u+'^2' for u in LENGTH}:raise ValueError('MSD curve units are unsupported or unresolved')
            unit=value_unit[:-2];times=np.asarray(curve.get('lag_times'),dtype=float)*TIME[time_unit];values=np.asarray(curve.get('mean_squared_displacement'),dtype=float)*LENGTH[unit]**2
            if times.ndim!=1 or values.shape!=times.shape or len(times)<5 or not np.all(np.isfinite(times)) or not np.all(np.isfinite(values)) or np.any(np.diff(times)<=0) or np.any(values<0):raise ValueError('Retained MSD curve is not finite and ordered')
            curves=[{'replica':'retained_msd_capture','lag_times_s':times.tolist(),'mean_squared_displacement_m2':values.tolist()}]
            replica_diagnostics.append('Existing molrs curve uses caller-declared sampling interval; actual timestamp consistency was not re-established here.')
        else:
            artifact=self.ref(data['artifact_id'],'evidence_artifact');parents=self.parents(data,[artifact['id']]);content=self.artifacts.read(artifact['id'])
            if len(content)>32*1024*1024:raise ValueError('Trajectory JSON is limited to 32 MiB')
            try:payload=json.loads(content)
            except (ValueError,UnicodeError) as exc:raise ValueError('Trajectory must be retained UTF-8 JSON') from exc
            obj(payload,'Trajectory')
            if payload.get('unwrapped') is False:raise ValueError('Retained trajectory explicitly declares wrapped positions')
            length_unit=data.get('length_unit',payload.get('length_unit',payload.get('unit')))
            time_unit=data.get('time_unit',payload.get('time_unit','s' if payload.get('frames') else None))
            if length_unit not in LENGTH or time_unit not in TIME:raise ValueError('Trajectory needs explicit supported length/time units')
            if data.get('length_unit') and payload.get('length_unit',payload.get('unit')) not in {None,length_unit}:raise ValueError('Declared length unit conflicts with retained trajectory')
            if data.get('time_unit') and payload.get('time_unit') not in {None,time_unit}:raise ValueError('Declared time unit conflicts with retained trajectory')
            replicas=payload.get('replicas',[payload])
            if not isinstance(replicas,list) or not 1<=len(replicas)<=32:raise ValueError('Trajectory supports 1–32 declared replicas')
            seen=set()
            for index,replica in enumerate(replicas):
                obj(replica,'Replica');identity=str(replica.get('id',f'capture_{index}'))
                if replica.get('unwrapped') is False:raise ValueError('A retained replica explicitly declares wrapped coordinates')
                if replica.get('length_unit') not in {None,length_unit} or replica.get('time_unit') not in {None,time_unit}:raise ValueError('Replica units conflict with the declared common trajectory units')
                if identity in seen:raise ValueError('Replica identifiers must be distinct')
                seen.add(identity)
                frames=replica.get('frames')
                if frames is not None:
                    if not isinstance(frames,list) or any(not isinstance(f,dict) or 'time_s' not in f for f in frames):raise ValueError('Retained scene frames require actual time_s timestamps')
                    if time_unit!='s':raise ValueError('Scene frame time_s fields have seconds units')
                    positions=np.asarray([f.get('positions') for f in frames],dtype=float);times=np.asarray([f['time_s'] for f in frames],dtype=float)
                else:
                    positions=np.asarray(replica.get('positions'),dtype=float);times=np.asarray(replica.get('timestamps'),dtype=float)*TIME[time_unit]
                if positions.ndim!=3 or positions.shape[2]!=3 or not 6<=positions.shape[0]<=512 or not 1<=positions.shape[1]<=2000 or positions.shape[0]*positions.shape[1]>500000 or not np.all(np.isfinite(positions)):
                    raise ValueError('Trajectory needs 6–512 finite (N,3) frames within 500000 atom-frames')
                if times.shape!=(len(positions),) or not np.all(np.isfinite(times)) or np.any(np.diff(times)<=0):raise ValueError('Actual timestamps must be finite and strictly increasing')
                steps=np.diff(times);dt=float(steps[0])
                if not np.allclose(steps,dt,rtol=1e-7,atol=max(abs(dt)*1e-10,np.finfo(float).tiny)):raise ValueError('Irregular timestamps require an explicit resampling workflow, not an invented average interval')
                selection=data.get('atom_indices',list(range(positions.shape[1])))
                if not isinstance(selection,list) or not selection or any(isinstance(i,bool) or not isinstance(i,int) or not 0<=i<positions.shape[1] for i in selection) or len(selection)!=len(set(selection)):raise ValueError('Atom selection requires distinct existing indices')
                coords=positions[:,selection,:][:,:,dimensions]*LENGTH[length_unit]
                maxlag=integer(data.get('max_lag',max(4,min(64,len(coords)//3))),'max_lag',4,min(len(coords)-1,128))
                values=[0.]+[float(np.mean(np.sum((coords[lag:]-coords[:-lag])**2,axis=-1))) for lag in range(1,maxlag+1)]
                curves.append({'replica':identity,'lag_times_s':[lag*dt for lag in range(maxlag+1)],'mean_squared_displacement_m2':values,'atom_count':len(selection),'frame_count':len(coords),'actual_time_step_s':dt})
        estimates=[];diagnostics=[]
        for curve in curves:
            fit,reasons=self.diffusion_fit(curve['lag_times_s'],curve['mean_squared_displacement_m2'],fit_min,fit_max,len(dimensions),threshold,alpha)
            if fit is None:diagnostics.append({'replica':curve['replica'],'reasons':reasons})
            else:estimates.append({'replica':curve['replica'],**fit})
        accepted=len(estimates)==len(curves) and bool(curves);coefficient=float(np.mean([e['diffusion_coefficient_m2_s'] for e in estimates])) if accepted else None
        interval=None
        if accepted and len(estimates)>=3:
            values=np.asarray([e['diffusion_coefficient_m2_s'] for e in estimates]);rng=np.random.default_rng(42)
            draws=np.mean(rng.choice(values,size=(500,len(values)),replace=True),axis=1)
            interval={'min':max(0.,float(np.quantile(draws,.025))),'max':float(np.quantile(draws,.975)),'unit':'m2/s','method':'declared_replica_mean_bootstrap','replica_count':len(estimates)}
        nature=self.nature(data,parents)
        result={'name':data.get('name','Selected tracer-diffusion window'),'artifact_id':data.get('artifact_id'),'analysis_id':data.get('analysis_id'),
            'material_id':data.get('material_id'),'status':'estimated' if accepted else 'unresolved','diffusion_coefficient':None if coefficient is None else {'value':coefficient,'unit':'m2/s'},
            'fit_window_s':[fit_min,fit_max],'dimensions':dimensions,'alpha_bounds':alpha,'min_r2':threshold,'replica_estimates':estimates,'diagnostics':diagnostics,
            'atom_indices':data.get('atom_indices'),'input_snapshot':deepcopy(data),
            'curves':curves,'interval':interval,'uncertainty_status':'conditional_declared_replica_interval' if interval else 'unavailable','nature':nature,'input_digest':digest(data),
            'limitations':replica_diagnostics+['Tracer MSD slope only; not sorption, permeability, chemical resistance or ionic conductivity.',
                'A linear/log-log window screen is not proof of equilibrium, force-field accuracy or independent replicas.',
                'Unwrapped coordinates and replica independence remain explicit caller declarations; no periodic-cell unwrapping is inferred.',
                'No center-of-mass drift subtraction or molecular grouping is silently applied.']}
        return self.retain('diffusion_window_analysis',result,parents)

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Thermal operation'));canonical(data)
        if operation=='compile_thermal_md_protocol':return self.compile_protocol(data)
        if operation=='run_thermal_verification':return self.run_verification(data)
        if operation=='analyze_density_temperature':return self.density(data)
        if operation=='analyze_diffusion_window':return self.diffusion(data)
        raise ValueError('Unsupported thermal research operation')

    def state(self):
        kinds=('thermal_md_protocol','thermal_md_verification','density_temperature_analysis','diffusion_window_analysis')
        records=self.ledger.list()
        return {'schema':'polyforge.thermal_research_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in kinds},'production_authorized':False}
