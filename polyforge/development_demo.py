"""Separate, explicit synthetic controls for chemical design and moulding trials.

No generated composite is represented as manufactured. A separate reference
grade exercises trial evidence; its observed software controls cannot qualify
the proposed formulations or turn a supply hand-off into a material release.
"""
from copy import deepcopy
from datetime import datetime,timezone
import threading

from .discovery_demo import seed_discovery
from .manufacturing_demo import seed_manufacturing

KEY='polyforge.development_platform.demo/0.1'
_LOCK=threading.Lock()


def seed_development(service):
    with _LOCK:
        previous=[r for r in service.ledger.list('development_platform_demo') if r['payload'].get('demo_key')==KEY]
        if previous:return dict(previous[-1]['payload']['ids'],created=False)
        s=service;chemical=seed_discovery(s);reference=seed_manufacturing(s)
        source=s.record('source',{'title':'Synthetic composite development and trial controls',
            'content':'Every grade, mixture, process, measurement and threshold is an invented software control. The chemical proposal branch and separate moulded-reference trial are different material contexts. No generated composite was manufactured. Censored/rejected responses remain retained, and neither branch supplies physical qualification or operational substitution evidence.',
            'origin':'local','nature':'synthetic','permitted_uses':['research']})
        spec=s.ledger.get(chemical['spec_id'])['payload']
        features=s.operate('transform_materials',{'schema_id':chemical['feature_schema_id'],'definition_ids':spec['training_definition_ids']})['record']
        dataset=s.operate('build_material_dataset',{'feature_table_id':features['id'],'targets':spec['targets'],'rows':spec['rows'],
            'holdout_group_ids':spec['holdout_group_ids'],'grouping_unit':spec['grouping_unit'],'fidelity':spec['fidelity']})['record']
        model=s.operate('fit_material_model',{'dataset_id':dataset['id'],'hyperparameters':spec['hyperparameters']})['record']
        filler=s.record('material',{'name':'Fictional composite filler reference','family':'auxiliary','nature':'synthetic'},[source['id']])
        filler_grade=s.record('grade',{'name':'Fictional filler supplied product','material_id':filler['id'],
            'supplier':'Synthetic software control','specification_revision':'fictional/1','nature':'synthetic'},[source['id']])
        application=s.record('application_profile',{'name':'Synthetic outdoor enclosure development question',
            'application_class':'stationary_outdoor','exposure':{'weathering':'unqualified; no field equivalence'},
            'operating_conditions':{'service_temperature':'unreported'},
            'requirements':[{'property':'part_mass','unit':'g','min':11.5,'max':12.5,'method_revision':'synthetic-balance/1',
                             'conditions':{'test_temperature':{'value':23,'unit':'C'}}}],
            'source_ids':[source['id']]})
        space=s.record('composite_design_space',{'name':'Synthetic matrix/filler/process design grid',
            'material_id':chemical['material_id'],'process':'injection_moulding','basis':'mass_as_supplied',
            'components':[{'id':'resin','role':'matrix','grade_id':chemical['grade_id'],'min':.75,'max':.95,'step':.1},
                {'id':'filler','role':'filler','grade_id':filler_grade['id'],'min':.05,'max':.25,'step':.1,
                 'morphology':{'kind':'unreported','descriptors':{}}}],
            'process_parameters':{'nominal_temperature':{'values':[440,460],'unit':'K','quantity_kind':'absolute_temperature',
                'semantic_basis':'nominal_processing_temperature','availability':'before_experiment'}},
            'process_bounds':[{'key':'nominal_temperature','min':430,'max':470,'unit':'K'}],
            'application_profile_id':application['id'],'source_ids':[source['id'],chemical['source_id']],
            'max_combinations':100,'max_candidates':64,
            'notes':'Reference GP uses only declared filler loading and nominal temperature. Morphology, stabilizer/adhesion effects and machine filling remain unbound.'})
        grade=s.ledger.get(reference['grade_id']);housing_material=s.ledger.get(grade['payload']['material_id'])
        definition=s.record('material_definition',{'name':'Separate synthetic moulded reference grade',
            'material_id':housing_material['id'],'grade_id':grade['id'],'source_ids':[source['id']],
            'notes':'Separate process/evidence reference, not a manufactured candidate from the composite search. Formulation is unreported.'})
        original=s.ledger.get(reference['work_order_ids'][0])['payload']
        order=s.record('work_order',{**{key:deepcopy(original[key]) for key in ('assembly_id','part_id','machine_id','tool_id','recipe_id','lot_id','target_quantity','nature')},
            'name':'Synthetic instrumented-reference trial','material_definition_id':definition['id']},[source['id'],definition['id']])
        plan=s.record('development_trial_plan',{'name':'Synthetic reference grade/process/ageing trial',
            'definition_id':definition['id'],'work_order_id':order['id'],'application_profile_id':application['id'],
            'conditioning':{'revision':'fictional-conditioning/1','conditions':{'temperature':{'value':23,'unit':'C'},'duration':{'value':24,'unit':'h'}}},
            'ageing':{'revision':'fictional-unaged/1','conditions':{'regime':'unaged','exposure':{'value':0,'unit':'h'}}},
            'criteria':[{'property':'part_mass','unit':'g','method_revision':'synthetic-balance/1','min':11.5,'max':12.5,
                'conditions':{'test_temperature':{'value':23,'unit':'C'}}},
                {'property':'pressure_decay','unit':'kPa','method_revision':'fictional-pressure-decay-control/1','max':.1,
                 'conditions':{'test_temperature':{'value':23,'unit':'C'}}}],
            'source_ids':[source['id']]})
        cycles=[];measurements=[];good=[]
        for index,(status,pressure) in enumerate([('completed',45),('completed',52),('rejected',45)],1):
            actuals={'pack_pressure':{'value':pressure,'unit':'MPa'},'melt_temperature':{'value':230,'unit':'C'},'cycle_time':{'value':30,'unit':'s'}}
            if status=='rejected':del actuals['cycle_time']
            cycle=s.record('cycle',{'work_order_id':order['id'],'cycle_number':index,'started_at':datetime.now(timezone.utc).isoformat(),
                'actuals':actuals,'status':status,'nature':'synthetic','capture_channel':'synthetic_generator'},[source['id']]);cycles.append(cycle['id'])
            for criterion in plan['payload']['criteria']:
                decay=criterion['property']=='pressure_decay';value=.01 if decay else 12.05
                qualifier='<' if decay and index==2 else '='
                if qualifier=='<':value=.02
                inspection=s.record('inspection',{'cycle_id':cycle['id'],'property':criterion['property'],'value':value,
                    'unit':criterion['unit'],'uncertainty':.001 if decay else .03,'method_revision':criterion['method_revision'],
                    'conditions':criterion['conditions'],'qualifier':qualifier,'nature':'synthetic',
                    'scope':{'material_definition_id':definition['id'],'group_id':order['payload']['lot_id']}},[source['id']])
                measurements.append(inspection['id'])
                if index==1:good.append(inspection['id'])
        model_screening={'model_id':model['id'],'policy':'target_probability','candidate_cost':75,'budget':200,
            'cost_unit':'fictional_CAD','allow_exploration':False,
            'binding':{'component_grade_ids':{'resin':chemical['grade_id'],'filler':filler_grade['id']},
                'process':'injection_moulding','source_ids':[source['id']],
                'rationale':'The invented reference model describes the same synthetic loading and nominal-temperature controls only. It does not establish real-grade, morphology, UV, chemical or machine applicability.'}}
        stages=[{'id':'composites','name':'Constrained composite/process proposals','kind':'operation','operation':'propose_composite_formulations',
            'input':{'design_space_id':space['id'],'max_count':2,'model_screening':model_screening},'criteria':[{'path':['status'],'equals':'model_screened'}]},
            {'id':'protocol','name':'Freeze the separate reference trial','kind':'operation','operation':'compile_development_trial',
             'input':{'plan_id':plan['id']},'criteria':[{'path':['status'],'equals':'ready'},{'path':['execution_ready'],'equals':False}]},
            {'id':'clean_feedback','name':'Matching uncensored reference labels','kind':'operation','operation':'assess_development_trial','depends_on':['protocol'],
             'input':{'plan_id':plan['id'],'cycle_ids':[cycles[0]],'inspection_ids':good},
             'bindings':{'compilation_id':{'stage':'protocol','path':['record','id']}},
             'criteria':[{'path':['status'],'equals':'ready_for_research_update'}]},
            {'id':'trial_review','name':'Retain process deviations, rejected cycles and censor bounds','kind':'operation','operation':'assess_development_trial','depends_on':['protocol'],
             'input':{'plan_id':plan['id'],'cycle_ids':cycles,'inspection_ids':measurements},
             'bindings':{'compilation_id':{'stage':'protocol','path':['record','id']}},'criteria':[{'path':['status'],'equals':'requires_review'}]},
            {'id':'feedback','name':'Review the next trial without actuation or automatic retraining','kind':'operation','operation':'advance_development_trial','depends_on':['trial_review'],
             'input':{'actor':'Synthetic control reviewer','reason':'Retain deviations and non-detects; repeat under a separately reviewed protocol. No physical test occurred.','decision':'repeat'},
             'bindings':{'assessment_id':{'stage':'trial_review','path':['record','id']}},'criteria':[{'path':['status'],'equals':'review_recorded'}]},
            {'id':'handoff','name':'Keep proposed chemistry separate from qualified operational alternatives','kind':'operation','operation':'build_material_handoff','depends_on':['composites'],
             'input':{'name':'Synthetic proposed-composite hand-off','scope':{},'application_profile_id':application['id'],'interface_ids':[],'source_ids':[source['id']]},
             'bindings':{'definition_id':{'stage':'composites','path':['result','candidates',0,'definition_id']}},
             'criteria':[{'path':['status'],'equals':'development_only'},{'path':['ready_for_operational_review'],'equals':False}]}]
        materials=[chemical['material_id'],filler['id'],housing_material['id']]
        for part_id in reference['part_ids']:
            part=s.ledger.get(part_id);materials.append(s.ledger.get(part['payload']['grade_id'])['payload']['material_id'])
        program=s.record('computational_program',{'name':'POLYFORGE · composite development and evidence hand-off',
            'objective':'Separate chemistry/process candidate generation, a different exact reference-grade trial, reviewed feedback and downstream qualification checks. No generated formulation was manufactured.',
            'material_ids':list(dict.fromkeys(materials)),'source_ids':[source['id'],chemical['source_id']],'stages':stages})
        ids={'program_id':program['id'],'source_id':source['id'],'design_space_id':space['id'],'model_id':model['id'],
            'trial_plan_id':plan['id'],'trial_definition_id':definition['id'],'work_order_id':order['id'],
            'cycle_ids':cycles,'inspection_ids':measurements,'application_profile_id':application['id']}
        s.ledger.append('development_platform_demo',{'demo_key':KEY,'ids':ids,'nature':'synthetic','qualification':'NOT_QUALIFIED',
            'production_authorized':False,'substitution_authorized':False},[program['id']])
        return dict(ids,created=True)
