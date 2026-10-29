"""Formulation-bound molecular references and separate SI process screens.

Reduced-unit dynamics do not supply engineering properties. The shared ledger,
worker owner and procurement review remain authoritative at every hand-off.
"""
from copy import deepcopy
import hashlib
import json
import math

from .ledger import canonical,digest
from .materials import derived_nature,require_use
from .nvidia_research import NvidiaResearch,obj,text,number
from .science import validate_formulation
from .moulding_screen import screen

KINDS=frozenset({'molecular_mix_plan','moulding_screen_plan','mix_screen_policy'})
OPERATIONS=frozenset({'compile_mix_simulation','run_mix_simulation','analyze_mix_simulation',
    'evaluate_mix_process_screen','assess_mix_screen'})
REVISION='polyforge.mix_simulation/0.1'
INPUTS=frozenset({'length_m','width_m','gap_m','shot_volume_m3','fill_time_s','viscosity_Pa_s','density_kg_m3',
    'pressure_allowance_Pa','melt_temperature_K','mould_temperature_K','ejection_temperature_K',
    'thermal_diffusivity_m2_s','max_cooling_time_s'})
FLAGS={'procurement_authorized':False,'production_authorized':False,'machine_write_enabled':False,
    'physical_qualification_established':False,'physical_execution_authorized':False}


def distinct(value,name,nonempty=False,limit=128):
    if not isinstance(value,list) or len(value)>limit or nonempty and not value or any(not isinstance(v,str) or not v for v in value) or len(set(value))!=len(value):raise ValueError(name+' requires bounded distinct IDs')
    return value


def integer(value,name,lo,hi):
    if type(value) is not int or not lo<=value<=hi:raise ValueError(name+' needs a bounded integer')
    return value


def bounded(value,name,lo,hi):
    try:v=number(value,name)
    except OverflowError as exc:raise ValueError(name+' exceeds finite supported numeric bounds') from exc
    if not lo<=v<=hi:raise ValueError(name+' is outside its reference domain')
    return v


def pairs(values):
    result={}
    for key,value in values:
        if key in result:raise ValueError('Duplicate source JSON key')
        result[key]=value
    return result


def numeric_contract(value):
    """Normalize numeric serialization while keeping booleans distinct."""
    if isinstance(value,dict):return {k:numeric_contract(v) for k,v in value.items()}
    if isinstance(value,list):return [numeric_contract(v) for v in value]
    return float(value) if isinstance(value,(int,float)) and not isinstance(value,bool) else value


def worker_contract(value):
    result=numeric_contract(value)
    if not isinstance(result,dict) or not isinstance(result.get('species'),list) or not isinstance(result.get('interactions'),list):raise ValueError('Molecular input requires explicit species and interactions')
    order={s['id']:i for i,s in enumerate(result['species'])}
    for pair in result['interactions']:
        if pair['species_a'] not in order or pair['species_b'] not in order:raise ValueError('Molecular interaction references an unknown species')
        pair['species_a'],pair['species_b']=sorted((pair['species_a'],pair['species_b']),key=order.__getitem__)
    result['interactions'].sort(key=lambda p:(order[p['species_a']],order[p['species_b']]))
    return result


class MixSimulation(NvidiaResearch):
    def retain(self,kind,payload,parents,purpose='research',default='simulation'):
        if purpose!='research':raise ValueError('Mix simulation currently supports research purpose only')
        return super().retain(kind,dict(payload,pipeline_revision=REVISION,**FLAGS),parents,purpose,default)

    def rights(self,parents,purpose):
        if purpose!='research':raise ValueError('Mix simulation currently supports research purpose only')
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)

    def sealed(self,record,purpose):
        self.rights([record['id']],purpose)
        for key,expected in record['payload']['bound_record_hashes'].items():
            if self.ref(key)['hash']!=expected:raise ValueError('Frozen simulation reference changed')

    def _fit(self,key,definition,purpose):
        fit=self.ref(key,'candidate_machine_fit');f=fit['payload']
        if f['definition_id']!=definition['id'] or f['definition_hash']!=definition['hash']:raise ValueError('Simulation must bind the exact machine-fit material definition')
        self.rights([fit['id'],definition['id']],purpose)
        profile=self.ref(f['profile_id'],'machine_capability_profile')
        replay=self.service.development_gate.machine_fit({'profile_id':profile['id'],'definition_id':definition['id'],
            'requirements':f['requirements'],'source_ids':profile['payload']['source_ids'],'purpose':purpose},retain_result=False)['result']
        if any(canonical(f.get(key))!=canonical(value) for key,value in replay.items() if key!='input_digest') or not {profile['id'],definition['id']}<=set(fit['parents']):raise ValueError('Machine-fit result is not reproducible')
        return fit

    def _species(self,species):
        if not isinstance(species,list) or not 1<=len(species)<=4:raise ValueError('Declare1–4 molecular model species')
        names=set();masses={};total=0
        for row in species:
            obj(row,'Model species');name=text(row.get('id'),'Species ID',32)
            if name in names or not name[0].isalpha() or any(not (c.isascii() and (c.isalnum() or c=='_')) for c in name):raise ValueError('Species IDs must be distinct safe model tokens')
            names.add(name);role=row.get('role')
            fields={'id','role','mass_reduced'}|({'chains','beads_per_chain'} if role=='polymer' else {'count'} if role=='filler' else set())
            if role not in {'polymer','filler'} or set(row)!=fields:raise ValueError('Species require explicit polymer-chain or nonbonded-filler declarations')
            if role=='polymer':count=integer(row['chains'],'chains',1,4)*integer(row['beads_per_chain'],'beads_per_chain',2,16)
            else:count=integer(row['count'],'filler count',1,32)
            mass=bounded(row['mass_reduced'],'Reduced bead mass',.1,100);masses[name]=count*mass;total+=count
        if total>128 or not any(row['role']=='polymer' for row in species):raise ValueError('Mixture requires a polymer and at most128 particles')
        return masses,total

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported mixture record')
        data=deepcopy(obj(data,'Mixture record'));canonical(data);purpose=data.get('purpose','research')
        links=list(distinct([] if parents is None else parents,'parents'))
        context,_=self.context({'source_ids':data.get('source_ids'),'purpose':purpose});links+=context
        text(data.get('name'),'Name');common={'name','source_ids','purpose'}
        if kind=='molecular_mix_plan':
            if set(data)-common-{'definition_id','machine_fit_id','representation','force_field_revision','species','interactions',
                    'ingredient_bindings','composition_tolerance','parameters','display_mapping'}:raise ValueError('Unsupported molecular-plan fields')
            definition=self.ref(data.get('definition_id'),'material_definition')
            fit=self._fit(data.get('machine_fit_id'),definition,purpose)
            formulation=self.ref(definition['payload'].get('formulation_id'),'formulation_revision')
            if data.get('representation')!='coarse_grained_reference':raise ValueError('Only explicit coarse-grained reference models are implemented')
            text(data.get('force_field_revision'),'Force-field reference revision');self._species(data.get('species'))
            bounded(data.get('composition_tolerance'),'Composition tolerance',0,.1)
            bindings=data.get('ingredient_bindings');names={s['id'] for s in data['species']};used=[];ingredients=[]
            if not isinstance(bindings,list) or not 1<=len(bindings)<=4:raise ValueError('Explicit ingredient/species bindings required')
            for row in bindings:
                if not isinstance(row,dict) or set(row)!={'ingredient_id','species_ids'}:raise ValueError('Bind each supplied ingredient to explicit model species')
                ingredients.append(text(row['ingredient_id'],'Ingredient ID'));used+=distinct(row['species_ids'],'Bound species IDs',True,4)
            if len(set(ingredients))!=len(ingredients) or set(used)!=names or len(used)!=len(names):raise ValueError('Bind every model species exactly once without duplicate ingredients')
            parameters=obj(data.get('parameters'),'Mixture parameters')
            if set(parameters)!={'steps','save_every','dt_tau','temperature_reduced','seed','device'}:raise ValueError('Explicit bounded integrator/thermostat parameters required')
            steps=integer(parameters['steps'],'steps',1,2000);stride=integer(parameters['save_every'],'save_every',1,steps)
            if math.ceil(steps/stride)+1>257:raise ValueError('Mixture supports at most257 saved frames')
            bounded(parameters['dt_tau'],'Time step',1e-5,.005);bounded(parameters['temperature_reduced'],'Temperature',.05,2)
            integer(parameters['seed'],'seed',1,899999999)
            if parameters['device']!='cpu':raise ValueError('Pinned mixture worker is CPU only')
            interactions=data.get('interactions');expected={tuple(sorted((a,b))) for a in names for b in names};actual=set()
            if not isinstance(interactions,list):raise ValueError('An explicit complete unordered pair table is required')
            for pair in interactions:
                if not isinstance(pair,dict) or set(pair)!={'species_a','species_b','epsilon_reduced','sigma_reduced'}:raise ValueError('Pair interactions require exact species/epsilon/sigma fields')
                key=tuple(sorted((pair['species_a'],pair['species_b'])))
                if key not in expected or key in actual:raise ValueError('Pair interactions duplicate or reference an unknown species')
                actual.add(key);bounded(pair['epsilon_reduced'],'Pair epsilon',.1,10);bounded(pair['sigma_reduced'],'Pair sigma',.5,3)
            if actual!=expected:raise ValueError('No pair mixing rule is inferred for missing coefficients')
            bead_masses={row['id']:row['mass_reduced'] for row in data['species']}
            for pair in interactions:
                scale=parameters['dt_tau']*math.sqrt(pair['epsilon_reduced']/(min(bead_masses[pair['species_a']],bead_masses[pair['species_b']])*pair['sigma_reduced']**2))
                if scale>.005:raise ValueError('Combined interaction/mass/time-step scale exceeds the bounded reference limit')
            mapping=data.get('display_mapping')
            if mapping is not None:
                if not isinstance(mapping,dict) or set(mapping)!={'sigma_m','tau_s','source_id','basis'} or mapping['basis']!='visualization_only':raise ValueError('Display mapping must explicitly remain visualization_only')
                for key in ('sigma_m','tau_s'):bounded(mapping[key],key,1e-15,1e-3)
                source=self.ref(mapping['source_id'])
                if source['kind'] not in {'source','evidence_artifact'}:raise ValueError('Display mapping requires a retained source')
                links.append(source['id'])
            links += [definition['id'],formulation['id'],fit['id']]
            data.update(definition_hash=definition['hash'],formulation_id=formulation['id'],process=fit['payload']['process'],
                machine_profile_id=fit['payload']['profile_id'],status='frozen_reference_plan',engineering_parameterization_established=False)
        elif kind=='moulding_screen_plan':
            if set(data)-common-{'definition_id','machine_fit_id','inputs','parameter_source_ids','viscosity_model_id','viscosity_binding_rationale'}:raise ValueError('Unsupported process-screen plan fields')
            definition=self.ref(data.get('definition_id'),'material_definition');fit=self._fit(data.get('machine_fit_id'),definition,purpose)
            if fit['payload']['process']!='injection_moulding':raise ValueError('The slit screen supports injection references; blow moulding requires another solver contract')
            inputs=obj(data.get('inputs'),'SI screen inputs')
            if set(inputs)!=INPUTS:raise ValueError('Every SI input must be explicit, with null for unknown')
            screen(inputs)  # Pure validation; it is allowed to retain an unresolved plan.
            sources=obj(data.get('parameter_source_ids'),'Parameter sources')
            if set(sources)!=INPUTS:raise ValueError('Explicit source lists for every SI parameter are required')
            for key,values in sources.items():
                for identity in distinct(values,'Parameter source IDs',inputs[key] is not None,16):
                    r=self.ref(identity)
                    if r['kind'] not in {'source','claim','evidence_artifact','physics_result','external_report_measurement'}:raise ValueError('Parameter sources must be retained evidence or calculations')
                    declared=r['payload'].get('definition_id',r['payload'].get('material_definition_id'))
                    if declared is not None and declared!=definition['id']:raise ValueError('Typed parameter evidence belongs to another exact material definition')
                    if r['payload'].get('material_id') is not None and r['payload']['material_id']!=definition['payload']['material_id']:raise ValueError('Typed parameter evidence belongs to another material')
                    if r['kind']=='external_report_measurement' and inputs[key] is not None:
                        allowed={'viscosity_Pa_s':({'viscosity','dynamic_viscosity'},'Pa*s'),
                            'density_kg_m3':({'density'},'kg/m3'),'thermal_diffusivity_m2_s':({'thermal_diffusivity'},'m2/s')}
                        if key not in allowed or r['payload']['property'] not in allowed[key][0] or r['payload']['unit']!=allowed[key][1] or r['payload']['qualifier']!='=' or r['payload']['value'] is None or not math.isclose(inputs[key],r['payload']['value'],rel_tol=1e-9):raise ValueError('Typed SI parameter evidence requires the matching property, canonical unit and exact point value')
                    links.append(identity)
            if data.get('viscosity_model_id') is not None:
                card=self.ref(data['viscosity_model_id'],'physics_model')
                if card['payload']['model_type']!='cross_wlf' or inputs['viscosity_Pa_s'] is not None:raise ValueError('Cross-WLF calculation requires a null supplied viscosity and an exact card')
                text(data.get('viscosity_binding_rationale'),'Exact material/card binding rationale');links.append(card['id'])
            links += [definition['id'],fit['id']]
            data.update(definition_hash=definition['hash'],machine_profile_id=fit['payload']['profile_id'],
                process=fit['payload']['process'],status='frozen_source_declared_screen',material_parameter_authenticity_established=False)
        else:
            if set(data)-common-{'plan_id','moulding_plan_id','min_saved_frames','max_temperature_relative_error','max_composition_error'}:raise ValueError('Unsupported mixed-scale policy fields')
            plan=self.ref(data.get('plan_id'),'molecular_mix_plan');process=self.ref(data.get('moulding_plan_id'),'moulding_screen_plan')
            if any(plan['payload'][key]!=process['payload'][key] for key in ('definition_id','machine_fit_id')):raise ValueError('Molecular and process screens must bind the same exact candidate and machine fit')
            integer(data.get('min_saved_frames'),'Minimum retained frames',3,257)
            bounded(data.get('max_temperature_relative_error'),'Temperature reference deviation',0,10)
            bounded(data.get('max_composition_error'),'Composition error',0,.1)
            links += [plan['id'],process['id']]
            data.update(definition_id=plan['payload']['definition_id'],machine_fit_id=plan['payload']['machine_fit_id'],
                status='frozen_reference_screen_policy',engineering_mapping_required_for_toll_review=True)
        links=list(dict.fromkeys(links));self.rights(links,purpose)
        data['bound_record_hashes']={key:self.ref(key)['hash'] for key in links}
        return self.retain(kind,data,links,purpose,'reported')['record']

    def _compile(self,data):
        if set(data)-{'plan_id','purpose'}:raise ValueError('Unsupported mixture compilation fields')
        purpose=data.get('purpose','research');plan=self.ref(data.get('plan_id'),'molecular_mix_plan');self.sealed(plan,purpose);p=plan['payload']
        definition=self.ref(p['definition_id'],'material_definition');fit=self._fit(p['machine_fit_id'],definition,purpose)
        formula=self.ref(p['formulation_id'],'formulation_revision');accounting=validate_formulation(formula['payload']['formulation'])
        masses,count=self._species(p['species']);total=math.fsum(masses.values());rows=[];diagnostics=[]
        declared={r['id']:r['mass_fraction'] for r in accounting['ingredients']}
        if accounting['basis']!='mass_as_supplied':diagnostics.append('Supplied-mass formulation basis is required for this representation check')
        if any(row.get('unresolved') for row in accounting['constituents']):diagnostics.append('Nested ingredient composition remains unresolved; no missing constituent is filled in')
        bindings={r['ingredient_id']:r['species_ids'] for r in p['ingredient_bindings']}
        if set(bindings)!=set(declared):diagnostics.append('Every supplied ingredient must be explicitly represented; missing additives are not ignored')
        for key in sorted(set(bindings)|set(declared)):
            modeled=math.fsum(masses[s] for s in bindings.get(key,[]))/total if key in bindings else None
            expected=declared.get(key);error=abs(modeled-expected) if modeled is not None and expected is not None else None
            rows.append({'ingredient_id':key,'supplied_mass_fraction':expected,'model_mass_fraction':modeled,'absolute_error':error})
            if error is None or error>p['composition_tolerance']+1e-12:diagnostics.append('Model mass fraction outside the declared tolerance: '+key)
        if fit['payload']['status']!='within_declared_machine_envelope':diagnostics.append('Declared machine envelope remains outside or unresolved')
        parents=[plan['id'],definition['id'],formula['id'],fit['id']]
        result={'schema':'polyforge.mix_simulation_compilation/0.1','status':'blocked' if diagnostics else 'ready_for_reference_run',
            'plan_id':plan['id'],'plan_hash':plan['hash'],'definition_id':definition['id'],'formulation_id':formula['id'],
            'machine_fit_id':fit['id'],'atom_count':count,'composition':rows,'diagnostics':diagnostics,
            'worker_input':dict(deepcopy(p['parameters']),species=deepcopy(p['species']),interactions=deepcopy(p['interactions'])),
            'representation_equivalence_established':False,'engineering_parameterization_established':False,
            'interpretation':'Mass-accounting closure of a declared bead representation does not establish chemical or coarse-graining equivalence.',
            'input_snapshot':deepcopy(data),'input_digest':digest(data)}
        return result,parents,purpose

    def compile(self,data):
        result,parents,purpose=self._compile(data)
        return self.retain('mix_simulation_compilation',result,parents,purpose)

    def _read(self,record):
        artifact=self.ref(record['payload']['artifact_id'],'evidence_artifact')
        self.rights([record['id'],artifact['id']],record['payload'].get('purpose','research'))
        if artifact['id'] not in record['parents']:raise ValueError('Simulation artifact must belong to its retained result lineage')
        raw=self.artifacts.read(artifact['id'])
        if hashlib.sha256(raw).hexdigest()!=record['payload']['artifact_sha256']:raise ValueError('Frozen simulation artifact digest changed')
        return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite source JSON')))

    def run(self,data):
        if set(data)-{'compilation_id','purpose'}:raise ValueError('Unsupported mixture run fields')
        purpose=data.get('purpose','research');compiled=self.ref(data.get('compilation_id'),'mix_simulation_compilation');c=compiled['payload']
        self.rights([compiled['id']],purpose);replay,_,_=self._compile(c['input_snapshot'])
        if any(canonical(c.get(k))!=canonical(v) for k,v in replay.items()) or c['status']!='ready_for_reference_run':raise ValueError('A reproducible ready mixture compilation is required')
        plan=self.ref(c['plan_id'],'molecular_mix_plan');parents=[compiled['id'],plan['id']]
        response=self.invoke('run_mixture_md',c['worker_input'],parents,purpose,180)
        nature=derived_nature(self.ledger,parents,default='simulation')
        blob=self.blob(canonical(response).encode(),'lammps-mixture-reference.json',parents,purpose,nature);parents.append(blob['id']);scene=None
        mapping=plan['payload'].get('display_mapping')
        if mapping is not None:
            trajectory={'unit':'m','frames':[{'time_s':f['time_tau']*mapping['tau_s'],
                'positions':[[v*mapping['sigma_m'] for v in point] for point in f['positions_sigma']]} for f in response['frames']],
                'display_mapping':mapping,'interpretation':'Visualization-only mapping of reduced molecular units; no physical length/time calibration.'}
            preview=self.blob(canonical(trajectory).encode(),'mixture-display-trajectory.json',parents,purpose,nature)
            scene=self.service.geometry.operate('import_geometry',{'artifact_id':preview['id'],'format':'trajectory_json','unit':'m'})['record'];parents += [preview['id'],scene['id']]
        return self.retain('mixture_simulation',{'schema':'polyforge.mixture_simulation/0.1','status':response['status'],
            'plan_id':plan['id'],'plan_hash':plan['hash'],'compilation_id':compiled['id'],'definition_id':c['definition_id'],
            'machine_fit_id':c['machine_fit_id'],'artifact_id':blob['id'],'artifact_sha256':blob['payload']['sha256'],
            'backend':response['backend'],'device':response['device'],'units':response['units'],'atom_count':response['atom_count'],
            'frame_count':len(response['frames']),'validation':response['validation'],'scene_id':scene['id'] if scene else None,
            'display_mapping':mapping,'equilibration_established':False,'engineering_property_inference':False,
            'input_digest':digest(data),**self.provenance(response)},parents,purpose)

    def analyze(self,data):
        if set(data)-{'simulation_id','equilibration_steps','contact_cutoff_sigma','max_lag_frames','purpose'}:raise ValueError('Unsupported mixture analysis fields')
        purpose=data.get('purpose','research');run=self.ref(data.get('simulation_id'),'mixture_simulation');parents=[run['id']]
        self.rights(parents,purpose);source=self._read(run)
        parameters={key:data[key] for key in ('equilibration_steps','contact_cutoff_sigma','max_lag_frames')}
        response=self.invoke('analyze_mixture_md',dict(parameters,simulation=source),parents,purpose,180)
        blob=self.blob(canonical(response).encode(),'mixture-trajectory-analysis.json',parents,purpose,derived_nature(self.ledger,parents,default='simulation'))
        return self.retain('mixture_analysis',{'schema':'polyforge.mixture_analysis/0.1','status':response['status'],
            'simulation_id':run['id'],'plan_id':run['payload']['plan_id'],'definition_id':run['payload']['definition_id'],
            'artifact_id':blob['id'],'artifact_sha256':blob['payload']['sha256'],'parameters':parameters,
            'engineering_property_inference':False,'equilibration_established':False,'input_digest':digest(data),
            **self.provenance(response)},parents+[blob['id']],purpose)

    def _process(self,data):
        if set(data)-{'plan_id','purpose'}:raise ValueError('Unsupported process-screen input')
        purpose=data.get('purpose','research');plan=self.ref(data.get('plan_id'),'moulding_screen_plan');self.sealed(plan,purpose);p=plan['payload']
        definition=self.ref(p['definition_id'],'material_definition');fit=self._fit(p['machine_fit_id'],definition,purpose);parents=[plan['id'],fit['id']]
        inputs=deepcopy(p['inputs']);viscosity=None
        if p.get('viscosity_model_id') is not None:
            card,parameters,ranges=self.service.polymer_informatics.physics_card(p['viscosity_model_id'],parents,purpose)
            shear=screen(inputs)['metrics']['wall_shear_rate_s1']
            reason='Shear rate or melt temperature is unknown'
            if shear is not None and inputs['melt_temperature_K'] is not None:
                request={'model_id':card['id'],'temperature':{'value':inputs['melt_temperature_K'],'unit':'K'},'shear_rate':{'value':shear,'unit':'1/s'}}
                try:inputs['viscosity_Pa_s']=self.service.polymer_informatics.evaluate_card(card,parameters,ranges,request);reason=None
                except ValueError as exc:inputs['viscosity_Pa_s']=None;reason=str(exc)
            viscosity={'model_id':card['id'],'model_hash':card['hash'],'value_Pa_s':inputs['viscosity_Pa_s'],
                'shear_rate_s1':shear,'binding':'source_declared_unvalidated','unresolved_reason':reason}
        calculated=screen(inputs);f=fit['payload']['requirements'];T=inputs['melt_temperature_K'];window=f['melt_temperature']
        temperature_fit=T is not None and window is not None and window['min']<=T<=window['max']
        shot=f['shot_volume'];shot_fit=inputs['shot_volume_m3'] is not None and shot is not None and math.isclose(inputs['shot_volume_m3'],shot['value']*1e-6,rel_tol=1e-9,abs_tol=0.)
        result={'schema':'polyforge.mix_process_screen/0.1','status':calculated['status'],
            'plan_id':plan['id'],'plan_hash':plan['hash'],'definition_id':definition['id'],'machine_fit_id':fit['id'],
            'screen':calculated,'viscosity_calculation':viscosity,'temperature_inside_declared_window':temperature_fit,
            'shot_matches_declared_complete_shot':shot_fit,'material_parameter_binding':'source_declared_unvalidated',
            'molecular_to_SI_mapping_established':False,'production_window_established':False,
            'input_snapshot':deepcopy(data),'input_digest':digest(data)}
        contexts=[]
        if not temperature_fit:contexts.append('unresolved' if T is None or window is None else 'outside')
        if not shot_fit:contexts.append('unresolved' if inputs['shot_volume_m3'] is None or shot is None else 'outside')
        if 'outside' in contexts:result['status']='outside_declared_screen'
        elif contexts and result['status']!='outside_declared_screen':result['status']='unresolved_screen'
        return result,parents,purpose

    def process(self,data):
        result,parents,purpose=self._process(data)
        return self.retain('mix_process_screen',result,parents,purpose)

    def _assessment(self,data):
        if set(data)-{'policy_id','compilation_id','simulation_id','analysis_id','process_screen_id','purpose'}:raise ValueError('Unsupported mixed-scale screen input')
        purpose=data.get('purpose','research');policy=self.ref(data.get('policy_id'),'mix_screen_policy');self.sealed(policy,purpose);p=policy['payload']
        compiled=self.ref(data.get('compilation_id'),'mix_simulation_compilation');run=self.ref(data.get('simulation_id'),'mixture_simulation')
        analysis=self.ref(data.get('analysis_id'),'mixture_analysis');process=self.ref(data.get('process_screen_id'),'mix_process_screen')
        parents=[policy['id'],compiled['id'],run['id'],analysis['id'],process['id']];self.rights(parents,purpose)
        if compiled['payload']['plan_id']!=p['plan_id'] or run['payload']['compilation_id']!=compiled['id'] or analysis['payload']['simulation_id']!=run['id'] or process['payload']['plan_id']!=p['moulding_plan_id']:raise ValueError('Mixed-scale evidence belongs to another frozen plan/run')
        creplay,_,_=self._compile(compiled['payload']['input_snapshot']);preplay,_,_=self._process(process['payload']['input_snapshot'])
        if any(canonical(compiled['payload'].get(k))!=canonical(v) for k,v in creplay.items()) or any(canonical(process['payload'].get(k))!=canonical(v) for k,v in preplay.items()):raise ValueError('Frozen compilation/process result cannot be reproduced')
        molecular=self._read(run);diagnostic=self._read(analysis)
        if any(run['payload'].get(key)!=creplay[key] for key in ('plan_id','plan_hash','definition_id','machine_fit_id')):raise ValueError('Molecular run identity differs from the frozen compilation')
        if canonical(worker_contract(molecular.get('input_snapshot')))!=canonical(worker_contract(creplay['worker_input'])):raise ValueError('Molecular species/parameters differ from the frozen worker input')
        if diagnostic.get('simulation_sha256')!=digest(molecular):raise ValueError('Trajectory analysis belongs to another molecular artifact')
        # Replay the analysis validator and deterministic metrics against the
        # original trajectory. Copied finite flags cannot replace valid geometry.
        replay=self.worker.call('analyze_mixture_md',dict(analysis['payload']['parameters'],simulation=molecular),timeout=180)
        ignored={'worker_revision','worker_code_sha256','versions','worker_stderr'}
        if any(canonical(diagnostic.get(key))!=canonical(value) for key,value in replay.items() if key not in ignored):raise ValueError('Retained trajectory diagnostics cannot be reproduced')
        checks=[]
        def check(code,passed,detail):checks.append({'code':code,'passed':bool(passed),'detail':detail})
        check('composition_accounting',all(row['absolute_error'] is not None and row['absolute_error']<=p['max_composition_error']+1e-12 for row in creplay['composition']),creplay['composition'])
        check('saved_reference_frames',len(molecular['frames'])>=p['min_saved_frames'],{'frames':len(molecular['frames']),'minimum':p['min_saved_frames']})
        temps=[row['temp'] for row in molecular['observables']];target=self.ref(p['plan_id'])['payload']['parameters']['temperature_reduced']
        deviation=max(abs(value-target)/target for value in temps)
        check('temperature_reference_deviation',math.isfinite(deviation) and deviation<=p['max_temperature_relative_error'],{'relative_error':deviation if math.isfinite(deviation) else None,'maximum':p['max_temperature_relative_error']})
        check('finite_molecular_result',all(math.isfinite(value) for value in temps) and molecular['validation'].get('finite') is True,molecular['validation'])
        check('analysis_retained',diagnostic.get('status')=='analyzed',analysis['id'])
        check('declared_process_screen',preplay['status']=='within_declared_screen',{'status':preplay['status'],'checks':preplay['screen']['checks']})
        reference=all(c['passed'] for c in checks)
        check('engineering_parameterization',False,'Reduced-unit bead interactions have no established real-grade force-field or constitutive calibration')
        check('equilibrium_and_sampling',False,'A supplied equilibration cut is not evidence of equilibrium, stress-integral convergence or independent replicas')
        check('molecular_to_process_mapping',False,'SI viscosity, density and diffusivity are separate source declarations; no conversion from trajectory diagnostics is inferred')
        check('no_synthetic_ancestry',derived_nature(self.ledger,parents)!='synthetic','Synthetic controls cannot release real development procurement')
        result={'schema':'polyforge.mix_screen_assessment/0.1','status':'hold_for_engineering_evidence',
            'policy_id':policy['id'],'definition_id':p['definition_id'],'machine_fit_id':p['machine_fit_id'],
            'reference_screen_passed':reference,'ready_for_toll_review':False,'checks':checks,
            'blocked_reasons':[c['code'] for c in checks if not c['passed']],
            'input_snapshot':deepcopy(data),'input_digest':digest(data),
            'scope':'Numerical composition/trajectory and separate SI slit/cooling references; no engineering property inference.',
            'requirements_for_engineering_use':['Source-assigned force field/coarse-graining for the exact grade/formulation',
                'Equilibrium, sampling, independent replicas and measured property/process calibration',
                'Validated molecular-to-constitutive mapping and external qualification evidence']}
        return result,parents,purpose

    def assess(self,data):
        result,parents,purpose=self._assessment(data)
        return self.retain('mix_screen_assessment',result,parents,purpose)

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Mix operation'));canonical(data)
        methods={'compile_mix_simulation':self.compile,'run_mix_simulation':self.run,'analyze_mix_simulation':self.analyze,
            'evaluate_mix_process_screen':self.process,'assess_mix_screen':self.assess}
        if operation not in methods:raise ValueError('Unsupported mix-simulation operation')
        return methods[operation](data)

    def state(self):
        kinds=KINDS|{'mix_simulation_compilation','mixture_simulation','mixture_analysis','mix_process_screen','mix_screen_assessment'}
        records=self.ledger.list()
        return {'schema':'polyforge.mix_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in sorted(kinds)},**FLAGS}
