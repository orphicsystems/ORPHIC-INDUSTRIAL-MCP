"""Synthetic prototype tooling and dimensional feedback through the shared OS."""
from copy import deepcopy
import threading

from .mix_simulation_demo import seed_mix_simulation
from .tooling_contract import geometry_expectations

KEY='polyforge.tooling.demo/0.1'
_LOCK=threading.Lock()


def seed_tooling(service):
    with _LOCK:
        s=service;markers=[r for r in s.ledger.list('tooling_demo') if r['payload'].get('demo_key')==KEY]
        if markers:return dict(markers[-1]['payload']['ids'],created=False)
        previous=seed_mix_simulation(s);definition=s.ledger.get(previous['definition_id']);oldfit=s.ledger.get(previous['machine_fit_id'])
        profile=s.ledger.get(oldfit['payload']['profile_id']);oldprogram=s.ledger.get(previous['program_id'])['payload']
        source=s.record('source',{'title':'Synthetic prototype-insert and dimensional controls','origin':'local','nature':'synthetic',
            'permitted_uses':['research'],'content':'Invented housing, shrinkage, CNC/press bounds and metrology values for software verification. No commercial grade shrinkage calibration, verified Engel/CNC envelope, CMM calibration, physical part or machining operation is asserted. STEP/STL geometry is an actual fixed-template CAD computation. Cooling, gate, runner, ejector, fixture and toolpath design remain unbound engineering work. Dimensional feedback cannot automatically modify CAD or authorize cutting.'})
        src=[source['id']]
        cad={'part':{'length_mm':60.,'width_mm':40.,'height_mm':18.,'wall_mm':2.,'floor_mm':2.,'draft_deg':1.5},
            'shrinkage_fraction':[.01,.01,.01],
            'stock':{'length_mm':100.,'width_mm':80.,'cavity_backing_mm':10.,'core_backing_mm':10.,'material':'aluminium'},
            'mesh':{'linear_tolerance_mm':.05,'angular_tolerance_rad':.1}}
        expected=geometry_expectations(cad)
        review={'mould_assembly_mm':[160.,120.,120.],'required_opening_mm':60.,'runner_projected_area_mm2':200.,
            'runner_volume_cm3':2.,'cavity_pressure_MPa':50.,'clamp_safety_factor':1.2}
        requirements=deepcopy(oldfit['payload']['requirements'])
        requirements['projected_area']['value']=(expected['projected_area_mm2']+review['runner_projected_area_mm2'])/100
        requirements['shot_volume']['value']=expected['compensated_part_volume_mm3']/1000+review['runner_volume_cm3']
        fit=s.operate('assess_candidate_machine_fit',{'profile_id':profile['id'],'definition_id':definition['id'],
            'requirements':requirements,'source_ids':src})['record']
        process_values=deepcopy(s.ledger.get(previous['moulding_plan_id'])['payload']['inputs'])
        process_values.update(length_m=.06,width_m=.04,gap_m=.002,shot_volume_m3=requirements['shot_volume']['value']*1e-6)
        process_plan=s.record('moulding_screen_plan',{'name':'Synthetic housing nominal-wall slit reference',
            'definition_id':definition['id'],'machine_fit_id':fit['id'],'inputs':process_values,
            'parameter_source_ids':{key:src for key in process_values},'source_ids':src})
        process=s.operate('evaluate_mix_process_screen',{'plan_id':process_plan['id']})['record']
        design=s.record('tooling_design',{'name':'Outdoor-housing open-box prototype insert pair',
            'definition_id':definition['id'],'machine_fit_id':fit['id'],'process_screen_id':process['id'],
            'process_binding_basis':'nominal_wall_slit_reference','cad_input':cad,'review_inputs':review,
            'parameter_source_ids':{key:src for key in ('part','shrinkage_fraction','stock','mesh','review_inputs')},'source_ids':src})
        cnc=s.record('machine',{'name':'Synthetic residual CNC envelope control','manufacturer':'Fictional','model':'Concept CNC',
            'controller_revision':'synthetic-cnc/1','nature':'synthetic','processes':['machining'],'interfaces':[]},src)
        cell=s.record('tooling_cell_profile',{'name':'Fictional press and CNC geometric limits','machine_profile_id':profile['id'],'cnc_machine_id':cnc['id'],
            'press_limits':{'platen_mm':[400.,350.],'tie_bar_mode':'tie_bar_less','tie_bar_clearance_mm':[None,None],
                'mould_height_mm':[80.,300.],'opening_stroke_mm':250.},
            'cnc_limits':{'travel_mm':[300.,250.,150.],'max_stock_mm':[250.,200.,100.],'supported_stock_materials':['aluminium']},
            'parameter_source_ids':{'press_limits':src,'cnc_limits':src},'source_ids':src})
        inspection=s.record('tooling_inspection_plan',{'name':'Frozen nominal-housing dimensional control','design_id':design['id'],
            'spec':{'stage':'moulded_part','reference_temperature_K':293.15,'temperature_tolerance_K':2.,
                'features':[{'feature_id':name,'lower_tolerance_mm':.1,'upper_tolerance_mm':.1}
                    for name in ('part_length_top_mm','part_width_top_mm','part_floor_mm')]},'source_ids':src})
        csv=('feature_id,value_mm,expanded_uncertainty_mm,temperature_K,method_revision,instrument_id,captured_at\n'
            'part_length_top_mm,60.02,0.01,293.15,synthetic-dimensional/1,fictional-CMM,2026-10-28T10:00:00-04:00\n'
            'part_width_top_mm,40.14,0.02,293.15,synthetic-dimensional/1,fictional-CMM,2026-10-28T10:01:00-04:00\n'
            'part_floor_mm,,,293.15,synthetic-dimensional/1,fictional-CMM,2026-10-28T10:02:00-04:00\n').encode()
        measurements=s.artifacts.put(csv,'synthetic-housing-dimensions.csv','text/csv',[source['id'],inspection['id']],
            {'nature':'synthetic','capture_channel':'synthetic_generator','permitted_uses':['research']})
        stages=[
            {'id':'runtime','name':'Retain the isolated CadQuery/OpenCASCADE runtime','kind':'operation','operation':'probe_tooling_runtime',
             'input':{'source_ids':src},'criteria':[{'path':['status'],'equals':'probed'}]},
            {'id':'compile','name':'Freeze exact material, process, shrinkage and geometry','kind':'operation','operation':'compile_tooling_design',
             'input':{'design_id':design['id']},'criteria':[{'path':['status'],'equals':'ready_for_geometry'}]},
            {'id':'geometry','name':'Generate actual housing, cavity and core STEP/STL','kind':'operation','operation':'generate_tooling_geometry',
             'depends_on':['runtime','compile'],'input':{},'bindings':{'compilation_id':{'stage':'compile','path':['record','id']},'runtime_probe_id':{'stage':'runtime','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'generated'},{'path':['tool_cutting_authorized'],'equals':False}]},
            {'id':'cell_fit','name':'Check declared press clearance and CNC stock envelope','kind':'operation','operation':'assess_tooling_fit',
             'depends_on':['geometry'],'input':{'cell_profile_id':cell['id']},'bindings':{'geometry_id':{'stage':'geometry','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'within_declared_envelope'},{'path':['engineering_status'],'equals':'hold_for_tooling_engineering'}]},
            {'id':'dimensions','name':'Compare every original dimensional row with the exact revision','kind':'operation','operation':'assess_tooling_inspection',
             'depends_on':['geometry'],'input':{'plan_id':inspection['id'],'artifact_id':measurements['id']},
             'bindings':{'geometry_id':{'stage':'geometry','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'outside_declared_tolerance'},{'path':['calibrated_metrology_established'],'equals':False}]},
            {'id':'feedback','name':'Retain deviations for an explicitly reviewed CAD revision','kind':'operation','operation':'propose_tooling_revision',
             'depends_on':['dimensions'],'input':{},'bindings':{'assessment_id':{'stage':'dimensions','path':['record','id']}},
             'criteria':[{'path':['automatic_geometry_update'],'equals':False},{'path':['shrinkage_inferred'],'equals':False}]},
            {'id':'review_package','name':'Build the revision-linked drawing and review sheet','kind':'operation','operation':'build_tooling_review_package',
             'depends_on':['geometry','cell_fit','dimensions','feedback'],'input':{},'bindings':{
                 'geometry_id':{'stage':'geometry','path':['record','id']},'fit_assessment_id':{'stage':'cell_fit','path':['record','id']},
                 'inspection_assessment_id':{'stage':'dimensions','path':['record','id']},'feedback_proposal_id':{'stage':'feedback','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'prepared_for_internal_review'},{'path':['cam_status'],'equals':'not_generated'}]},
            {'id':'export','name':'Export exact CAD, source measurements and all review evidence','kind':'operation','operation':'export_material_package',
             'depends_on':['review_package'],'input':{'requested_use':'research'},'bindings':{'record_id':{'stage':'review_package','path':['record','id']}},'criteria':[]}]
        program=s.record('computational_program',{'name':'POLYFORGE · prototype tooling and dimensional feedback',
            'objective':'Generate actual bounded open-box prototype inserts, compare declared press/CNC and material/process constraints, retain dimensional uncertainty/unknowns and prepare internal review evidence without cutting authority.',
            'material_ids':oldprogram['material_ids'],'source_ids':src,'stages':stages})
        result={'program_id':program['id'],'source_id':source['id'],'design_id':design['id'],'cell_profile_id':cell['id'],
            'inspection_plan_id':inspection['id'],'measurement_artifact_id':measurements['id'],'definition_id':definition['id'],
            'machine_fit_id':fit['id'],'process_plan_id':process_plan['id'],'process_screen_id':process['id'],'cnc_machine_id':cnc['id'],
            'mix_program_id':previous['program_id']}
        s.ledger.append('tooling_demo',{'demo_key':KEY,'ids':result,'nature':'synthetic','qualification':'NOT_QUALIFIED',
            'machine_write_enabled':False,'tool_cutting_authorized':False},[program['id']])
        return dict(result,created=True)
