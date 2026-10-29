"""Explicit software controls joining separate molecular/constitutive studies."""
import json
import threading

from .physics import PARAMETERS

KEY='polyforge.polymer_informatics_demo/0.1'
_LOCK=threading.Lock()
APPEARANCE='''<?xml version="1.0" encoding="UTF-8"?>
<materialx version="1.39">
  <standard_surface name="ReferenceSurface" type="surfaceshader">
    <input name="base_color" type="color3" value="0.15, 0.5, 0.4"/>
    <input name="specular_roughness" type="float" value="0.35"/>
  </standard_surface>
  <surfacematerial name="ReferenceAppearance" type="material">
    <input name="surfaceshader" type="surfaceshader" nodename="ReferenceSurface"/>
  </surfacematerial>
</materialx>'''


def seed_polymer_informatics(service):
    with _LOCK:
        s=service;prior=[r for r in s.ledger.list('polymer_informatics_demo') if r['payload'].get('demo_key')==KEY]
        if prior:return dict(prior[-1]['payload']['ids'],created=False)
        source=s.record('source',{'title':'Synthetic molecular, rheology, compound and appearance controls',
            'origin':'local','nature':'synthetic','permitted_uses':['research'],
            'content':'All coefficients, component grades, proposed compounds, geometry display scales and appearance values are invented software controls. Short Kremer–Grest chains use reduced units and supply no Cross-WLF coefficients, chemical identity or polymer-grade properties. Each constitutive-card assignment is an explicit unverified hypothesis for that exact proposed formulation. Visual appearance supplies no engineering properties. No materials were compounded or physically tested.'})
        numeric=s.record('material',{'name':'Separate reduced-unit bead-chain reference','family':'numerical_reference','nature':'synthetic'},[source['id']])
        material=s.record('material',{'name':'Synthetic outdoor compound development context','family':'thermoplastic','nature':'synthetic'},[source['id']])
        filler=s.record('material',{'name':'Fictional short-fibre filler identity','family':'auxiliary','nature':'synthetic'},[source['id']])
        matrix_grade=s.record('grade',{'name':'Unmeasured recycled-matrix supplied-grade control','supplier':'Fictional supplied product',
            'specification_revision':'synthetic/1','material_id':material['id'],'nature':'synthetic'},[source['id']])
        filler_grade=s.record('grade',{'name':'Unmeasured fibre supplied-grade control','supplier':'Fictional supplied product',
            'specification_revision':'synthetic/1','material_id':filler['id'],'nature':'synthetic'},[source['id']])
        q=lambda value,unit:{'value':value,'unit':unit}
        bounds=lambda lo,hi,unit:{'min':q(lo,unit),'max':q(hi,unit)}
        def card(name,d1):
            values={'D1':d1,'A1':10.,'A2':100.,'Tref':400.,'tau_star':10000.,'n':.5}
            return s.record('physics_model',{'name':name,'model_type':'cross_wlf','nature':'synthetic','source_ids':[source['id']],
                'parameters':{key:q(value,PARAMETERS['cross_wlf'][key]) for key,value in values.items()},
                'domain':{'temperature':bounds(350,550,'K'),'shear_rate':bounds(0,1e5,'1/s')},
                'assumptions':['Unmeasured numerical coefficients; no grade/formulation calibration.',
                    'Pressure dependence omitted; MD beads do not supply constitutive coefficients.']})
        baseline=card('Declared Cross-WLF numerical reference',1000.);high=card('Separate higher-viscosity numerical hypothesis',20000.)
        space=s.record('composite_design_space',{'name':'Three declared supplied-component compound hypotheses','material_id':material['id'],
            'process':'injection_moulding','basis':'mass_as_supplied','source_ids':[source['id']],
            'components':[{'id':'matrix','role':'matrix','grade_id':matrix_grade['id'],'min':.85,'max':.95,'step':.05},
                {'id':'filler','role':'filler','grade_id':filler_grade['id'],'min':.05,'max':.15,'step':.05,
                    'morphology':{'kind':'short_fiber','descriptors':{}}}],
            'process_parameters':{'nominal_temperature':{'values':[440.],'unit':'K','quantity_kind':'absolute_temperature',
                'semantic_basis':'nominal_processing_temperature','availability':'before_experiment'}},
            'max_combinations':32,'max_candidates':8})
        proposal=s.operate('propose_composite_formulations',{'design_space_id':space['id'],'max_count':3})['record']
        candidates=proposal['payload']['candidates'];assignments=[]
        for candidate,model in zip(candidates[:2],(baseline,high)):
            assignments.append({'definition_id':candidate['definition_id'],'model_id':model['id'],'source_ids':[source['id']],
                'rationale':'Exact synthetic candidate/card hypothesis for software screening only. No constituent mixing rule, measured compound rheology or MD-to-macro calibration is asserted.'})
        curves=[]
        for role,temps in (('train',(380.,440.,500.)),('validation',(420.,)),('test',(400.,460.))):
            for temp in temps:curves.append({'group_id':'temperature-'+str(int(temp)),'role':role,'temperature_K':temp,
                'shear_rates_s1':[10.**(index/2) for index in range(9)]})
        predictions={'rows':[{'row_id':'interpolated-reference-430K','temperature_K':430.,'shear_rate_s1':100.},
                             {'row_id':'interpolated-reference-470K','temperature_K':470.,'shear_rate_s1':1000.}]}
        requests=s.artifacts.put(json.dumps(predictions,allow_nan=False).encode(),'rheology-prediction-request.json','application/json',[source['id']],
            {'nature':'synthetic','permitted_uses':['research']})
        appearance=s.artifacts.put(APPEARANCE.encode(),'declared-reference-appearance.mtlx','application/xml',[source['id']],
            {'nature':'synthetic','permitted_uses':['research']})
        stages=[
            {'id':'runtime','name':'Record actual numerical runtime availability','kind':'operation','operation':'probe_nvidia_runtime',
             'input':{},'criteria':[{'path':['status'],'equals':'probed'}]},
            {'id':'molecular','name':'LAMMPS short reduced-unit bead chains','kind':'operation','operation':'run_polymer_md_reference',
             'depends_on':['runtime'],'input':{'source_ids':[source['id']],'material_id':numeric['id'],
                'parameters':{'chains':2,'beads_per_chain':8,'steps':100,'save_every':10,'dt_tau':.002,'temperature_reduced':.5,'seed':42,'device':'cpu'},
                'display_mapping':{'sigma_m':1e-9,'tau_s':1e-12,'source_id':source['id'],'basis':'visualization_only'}},
             'criteria':[{'path':['status'],'equals':'completed'},{'path':['equilibration_established'],'equals':False}]},
            {'id':'neighbors','name':'ALCHEMI geometric neighbours on a retained MD frame','kind':'operation','operation':'analyze_atomistic_neighbors',
             'depends_on':['molecular'],'input':{'frame_index':-1,'cutoff_sigma':1.2,'device':'cpu'},
             'bindings':{'md_simulation_id':{'stage':'molecular','path':['record','id']}},
             'criteria':[{'path':['validation','independent_minimum_image_match'],'equals':True}]},
            {'id':'rheology_data','name':'Freeze a separate constitutive-reference dataset','kind':'operation','operation':'build_rheology_dataset',
             'depends_on':['runtime'],'input':{'name':'54 grouped Cross-WLF reference points','source_ids':[source['id']],
                'material_id':material['id'],'model_id':baseline['id'],'curves':curves},'criteria':[{'path':['status'],'equals':'retained'}]},
            {'id':'rheology_model','name':'PhysicsNeMo rheology learning with untouched cohorts','kind':'operation','operation':'fit_rheology_surrogate',
             'depends_on':['rheology_data'],'input':{'device':'cpu','max_test_log10_rmse':.1,
                'model':{'seed':42,'width':32,'layers':2,'epochs':400,'learning_rate':.01}},
             'bindings':{'dataset_id':{'stage':'rheology_data','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'validated_reference_surrogate'}]},
            {'id':'inference','name':'Reconstruct numeric weights and reject extrapolation','kind':'operation','operation':'predict_rheology_surrogate',
             'depends_on':['rheology_model'],'input':{'rows_artifact_id':requests['id'],'device':'cpu'},
             'bindings':{'model_id':{'stage':'rheology_model','path':['record','id']}},'criteria':[{'path':['status'],'equals':'predicted'}]},
            {'id':'equations','name':'PhysicsNeMo Sym power-law momentum verification','kind':'operation','operation':'check_rheology_channel',
             'depends_on':['runtime'],'input':{'source_ids':[source['id']],'parameters':{'device':'cpu','consistency_Pa_s_n':100.,
                'flow_index':.5,'pressure_gradient_Pa_m':1e6,'half_gap_m':.001,'points':64}},
             'criteria':[{'path':['status'],'equals':'verified_equation_reference'}]},
            {'id':'compound_screen','name':'Check exact formulation/card hypotheses and missing bindings','kind':'operation','operation':'screen_rheology_candidates',
             'input':{'proposal_id':proposal['id'],'assignments':assignments,'operating_points':[{'temperature_K':440.,'shear_rate_s1':100.}],
                'viscosity_window':{'min_Pa_s':20.,'max_Pa_s':100.}},
             'criteria':[{'path':['status'],'equals':'research_screen_complete'},{'path':['passing_count'],'equals':1},{'path':['unresolved_count'],'equals':1}]},
            {'id':'appearance','name':'Inspect rendering appearance without engineering-property inference','kind':'operation','operation':'inspect_materialx_asset',
             'input':{'artifact_id':appearance['id'],'source_ids':[source['id']],'material_id':material['id']},
             'criteria':[{'path':['status'],'equals':'appearance_document_valid'},{'path':['engineering_properties_bound'],'equals':False}]}]
        program=s.record('computational_program',{'name':'POLYFORGE · molecular, rheology and compound research',
            'objective':'Run actual LAMMPS/ALCHEMI/PhysicsNeMo/MaterialX numerical software while keeping reduced-unit chains, uncalibrated constitutive cards, exact formulation hypotheses and visual appearance in their declared contexts. No molecular-to-moulding calibration, measured grade properties, controller changes or physical experiments are implied.',
            'material_ids':[numeric['id'],material['id'],filler['id']],'source_ids':[source['id']],'stages':stages})
        ids={'program_id':program['id'],'source_id':source['id'],'material_id':material['id'],'molecular_material_id':numeric['id'],
            'design_space_id':space['id'],'proposal_id':proposal['id'],'physics_model_ids':[baseline['id'],high['id']],
            'candidate_definition_ids':[c['definition_id'] for c in candidates],'prediction_rows_artifact_id':requests['id'],
            'appearance_artifact_id':appearance['id']}
        parents=[key for value in ids.values() for key in (value if isinstance(value,list) else [value])]
        s.ledger.append('polymer_informatics_demo',{'demo_key':KEY,'ids':ids,'nature':'synthetic','physical_experiments_claimed':0,
            'production_authorized':False,'machine_write_enabled':False},parents)
        return dict(ids,created=True)
