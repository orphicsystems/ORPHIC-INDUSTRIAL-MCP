"""A synthetic mixture/process reference linked to the existing development OS."""
from copy import deepcopy
from datetime import datetime,timezone
import threading

from .development_os_demo import seed_development_os

KEY='polyforge.mix_simulation.demo/0.1'
_LOCK=threading.Lock()


def seed_mix_simulation(service):
    with _LOCK:
        s=service;markers=[r for r in s.ledger.list('mix_simulation_demo') if r['payload'].get('demo_key')==KEY]
        if markers:return dict(markers[-1]['payload']['ids'],created=False)
        previous=seed_development_os(s);old=s.ledger.get(previous['program_id'])['payload']
        stages={stage['id']:deepcopy(stage) for stage in old['stages']}
        source=s.record('source',{'title':'Synthetic mixture/process bridge controls',
            'origin':'local','nature':'synthetic','permitted_uses':['research'],
            'content':'All molecular species, interaction parameters, SI properties and processing geometry are invented software controls. Two matrix bead populations and nonbonded filler represent the declared supplied-mass fractions numerically only. No force-field/coarse-graining equivalence, molecular-to-SI calibration, viscosity, strength, equilibrium, real process window or physical qualification is established. LAMMPS dynamics and separate slit/cooling equations must not release procurement.'})
        src=[source['id']];definition=s.ledger.get(previous['definition_id'])
        fit=s.operate('assess_candidate_machine_fit',stages['machine_fit']['input'])['record']
        formula=s.ledger.get(definition['payload']['formulation_id'])['payload']['formulation']
        supplied={i['id']:i['amount'] for i in formula['ingredients']};fraction=supplied['filler']/sum(supplied.values())
        species=[{'id':'matrix_short','role':'polymer','chains':1,'beads_per_chain':8,'mass_reduced':1},
            {'id':'matrix_long','role':'polymer','chains':1,'beads_per_chain':4,'mass_reduced':1},
            {'id':'filler','role':'filler','count':2,'mass_reduced':6*fraction/(1-fraction)}]
        interactions=[]
        for i,a in enumerate(species):
            for b in species[i:]:
                interactions.append({'species_a':a['id'],'species_b':b['id'],
                    'epsilon_reduced':.8 if (a['role']=='filler')!=(b['role']=='filler') else 1.,'sigma_reduced':1.})
        plan=s.record('molecular_mix_plan',{'name':'Synthetic matrix populations and filler reference',
            'definition_id':definition['id'],'machine_fit_id':fit['id'],'representation':'coarse_grained_reference',
            'force_field_revision':'Fictional explicit KG/WCA mixture/1','species':species,'interactions':interactions,
            'ingredient_bindings':[{'ingredient_id':'resin','species_ids':['matrix_short','matrix_long']},
                {'ingredient_id':'filler','species_ids':['filler']}],'composition_tolerance':1e-8,
            'parameters':{'steps':100,'save_every':10,'dt_tau':.002,'temperature_reduced':.5,'seed':42,'device':'cpu'},
            'display_mapping':{'sigma_m':1e-9,'tau_s':1e-12,'source_id':source['id'],'basis':'visualization_only'},'source_ids':src})
        inputs={'length_m':.02,'width_m':.02,'gap_m':.001,'shot_volume_m3':fit['payload']['requirements']['shot_volume']['value']*1e-6,
            'fill_time_s':2.,'viscosity_Pa_s':200.,'density_kg_m3':1000.,'pressure_allowance_Pa':50e6,
            'melt_temperature_K':definition['payload']['input_quantities']['nominal_temperature']['value'],
            'mould_temperature_K':320.,'ejection_temperature_K':360.,'thermal_diffusivity_m2_s':1e-7,'max_cooling_time_s':30.}
        process=s.record('moulding_screen_plan',{'name':'Separate synthetic SI slit and slab reference',
            'definition_id':definition['id'],'machine_fit_id':fit['id'],'inputs':inputs,
            'parameter_source_ids':{key:src for key in inputs},'source_ids':src})
        screening=s.record('mix_screen_policy',{'name':'Frozen numerical controls before material calibration',
            'plan_id':plan['id'],'moulding_plan_id':process['id'],'min_saved_frames':11,
            'max_temperature_relative_error':5.,'max_composition_error':1e-8,'source_ids':src})
        original=s.ledger.get(previous['policy_id'])['payload']
        fields={'definition_id','process','machine_profile_id','model_id','confirmation_plan_id','application_review_id',
            'verification_batch_id','quantity_kg','currency','max_cost_amount','max_lead_days','min_target_probability',
            'min_validation_groups','min_coverage_lower_bound','max_validation_rmse','required_lab_properties'}
        policy=s.record('procurement_gate_policy',dict({key:deepcopy(original[key]) for key in fields},
            name='Require exact molecular and process evidence for this toll review',simulation_policy_id=screening['id'],
            source_ids=[*original['source_ids'],source['id']]))
        confirmation=stages['confirmation'];confirmation['id']='confirmation';confirmation.pop('depends_on',None)
        lab=stages['lab_assessment'];lab['id']='lab_assessment';lab.pop('bindings',None);lab.pop('depends_on',None)
        lab['input']['report_id']=previous['report_id'];lab['input']['as_of']=datetime.now(timezone.utc).date().isoformat()
        program_stages=[
            {'id':'compile_mix','name':'Freeze composition and residual-machine context','kind':'operation',
             'operation':'compile_mix_simulation','input':{'plan_id':plan['id']},
             'criteria':[{'path':['status'],'equals':'ready_for_reference_run'}]},
            {'id':'mixture','name':'Run actual multicomponent LAMMPS reference','kind':'operation',
             'operation':'run_mix_simulation','depends_on':['compile_mix'],'input':{},
             'bindings':{'compilation_id':{'stage':'compile_mix','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'completed'},{'path':['engineering_property_inference'],'equals':False}]},
            {'id':'trajectory','name':'Analyze retained chains, contacts and stress diagnostics','kind':'operation',
             'operation':'analyze_mix_simulation','depends_on':['mixture'],
             'input':{'equilibration_steps':20,'contact_cutoff_sigma':1.2,'max_lag_frames':4},
             'bindings':{'simulation_id':{'stage':'mixture','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'analyzed'},{'path':['equilibration_established'],'equals':False}]},
            {'id':'process_screen','name':'Evaluate separately sourced SI pressure and cooling','kind':'operation',
             'operation':'evaluate_mix_process_screen','input':{'plan_id':process['id']},
             'criteria':[{'path':['status'],'equals':'within_declared_screen'},{'path':['molecular_to_SI_mapping_established'],'equals':False}]},
            {'id':'mix_screen','name':'Retain the gap between a numerical screen and engineering evidence','kind':'operation',
             'operation':'assess_mix_screen','depends_on':['compile_mix','mixture','trajectory','process_screen'],
             'input':{'policy_id':screening['id']},'bindings':{
                 'compilation_id':{'stage':'compile_mix','path':['record','id']},'simulation_id':{'stage':'mixture','path':['record','id']},
                 'analysis_id':{'stage':'trajectory','path':['record','id']},'process_screen_id':{'stage':'process_screen','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'hold_for_engineering_evidence'},{'path':['reference_screen_passed'],'equals':True},
                 {'path':['ready_for_toll_review'],'equals':False}]},confirmation,lab,
            {'id':'procurement_gate','name':'Enforce the frozen simulation requirement in toll review','kind':'operation',
             'operation':'assess_procurement_gate','depends_on':['mix_screen','confirmation','lab_assessment'],
             'input':{'policy_id':policy['id'],'feature_table_id':previous['feature_table_id'],'machine_fit_id':fit['id'],
                 'quote_id':previous['quote_id'],'as_of':datetime.now(timezone.utc).isoformat()},
             'bindings':{'mix_assessment_id':{'stage':'mix_screen','path':['record','id']},
                 'validation_id':{'stage':'confirmation','path':['record','id']},
                 'external_assessment_id':{'stage':'lab_assessment','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'hold_for_evidence'},{'path':['simulation_requirement'],'equals':'required'}]},
            {'id':'gate_review','name':'Record the held development disposition','kind':'operation',
             'operation':'review_procurement_gate','depends_on':['procurement_gate'],
             'input':{'decision':'hold','actor':'Synthetic research reviewer','responsibility':'Software contract review',
                 'reason':'The molecular reference has no engineering calibration or established equilibrium.','source_ids':src},
             'bindings':{'assessment_id':{'stage':'procurement_gate','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'held'}]},
            {'id':'package','name':'Export all scoped molecular and process evidence for internal review','kind':'operation',
             'operation':'export_material_package','depends_on':['gate_review'],'input':{'requested_use':'research'},
             'bindings':{'record_id':{'stage':'gate_review','path':['record','id']}},'criteria':[]}]
        program=s.record('computational_program',{'name':'POLYFORGE · mixture simulation and process evidence',
            'objective':'Run an explicit formulation-bound LAMMPS mixture, retain trajectory diagnostics, evaluate separate SI pressure/cooling controls and keep toll review held until engineering mapping and physical evidence exist.',
            'material_ids':old['material_ids'],'source_ids':src,'stages':program_stages})
        ids={'program_id':program['id'],'source_id':source['id'],'plan_id':plan['id'],'moulding_plan_id':process['id'],
            'simulation_policy_id':screening['id'],'policy_id':policy['id'],'definition_id':definition['id'],
            'machine_fit_id':fit['id'],'development_os_program_id':previous['program_id']}
        s.ledger.append('mix_simulation_demo',{'demo_key':KEY,'ids':ids,'nature':'synthetic',
            'qualification':'NOT_QUALIFIED','procurement_authorized':False,'machine_write_enabled':False},[program['id']])
        return dict(ids,created=True)
