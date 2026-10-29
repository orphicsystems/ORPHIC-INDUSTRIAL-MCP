"""A single synthetic program across existing computational engines.

The historical manufacturing reference has its own exact grade and lot domain.
It is not evidence that a newly proposed research formulation was manufactured.
"""
from copy import deepcopy
import threading

from .engine_demo import seed_engine
from .supply_demo import seed_supply

KEY='polyforge.computational_program.demo/0.1'
_LOCK=threading.Lock()


def seed_program(service):
    with _LOCK:
        markers=[r for r in service.ledger.list('program_demo') if r['payload'].get('demo_key')==KEY]
        if markers:return dict(markers[-1]['payload']['ids'],created=False)
        with service.ledger.transaction():
            supply=seed_supply(service);engine=seed_engine(service)
            source=service.record('source',{'title':'Synthetic unified computational program',
                'content':'Invented software controls join supplied-input accounting, static supply context, material property discovery and a separately scoped historical process reference. The process reference is a different exact material/grade domain; it does not establish manufacturing feasibility or qualification of the discovery candidates. Every result remains synthetic and advisory.',
                'origin':'local','nature':'synthetic','permitted_uses':['research']})
            spec=service.ledger.get(supply['spec_id'])['payload'];candidate=service.ledger.get(spec['candidate_definition_ids'][0])
            formulation=service.ledger.get(candidate['payload']['formulation_id'])
            material_ids=[]
            for snapshot_id in supply['snapshot_ids']:material_ids.append(service.ledger.get(snapshot_id)['payload']['material_id'])
            for part_id in engine['part_ids']:
                part=service.ledger.get(part_id);grade=service.ledger.get(part['payload']['grade_id']);material_ids.append(grade['payload']['material_id'])
            program=service.record('computational_program',{'name':'POLYFORGE · material development program',
                'objective':'Execute one traceable computational program for source-constrained material research and a separate manufacturing-reference comparison.',
                'material_ids':list(dict.fromkeys(material_ids)),'source_ids':[source['id'],supply['source_id']],
                'evidence_ids':[supply['spec_id'],engine['dataset_id'],engine['envelope_id']],
                'stages':[
                    {'id':'accounting','name':'Supplied formulation accounting','kind':'operation','operation':'validate_formulation',
                     'input':deepcopy(formulation['payload']['formulation']),'context_ids':[candidate['id']],
                     'criteria':[{'path':['status'],'equals':'valid'}]},
                    {'id':'supply','name':'Declared filler disruption','kind':'operation','operation':'evaluate_supply_scenario',
                     'input':{'scenario_id':supply['scenario_ids'][1],'destination_node_id':'destination','required_rate':{'value':25,'unit':'kg/day'},'screen_single_node_failures':True},
                     'criteria':[{'path':['missing_data'],'equals':[]},{'path':['scenario','max_flow'],'equals':10.0}]},
                    {'id':'discovery','name':'Source-constrained material discovery','kind':'material_research','spec_id':supply['spec_id'],
                     'depends_on':['accounting','supply']},
                    {'id':'cycles','name':'Historical process-reference cycles','kind':'operation','operation':'analyze_cycles',
                     'input':{'work_order_id':engine['work_order_ids'][-1]}},
                    {'id':'process_model','name':'Separate process-reference model','kind':'operation','operation':'fit_process_model',
                     'input':{'dataset_id':engine['dataset_id']},'depends_on':['cycles'],
                     'criteria':[{'path':['status'],'equals':'fitted'}]},
                    {'id':'advice','name':'Bounded process-reference advice','kind':'operation','operation':'recommend_adjustment',
                     'input':{'work_order_id':engine['work_order_ids'][-1],'envelope_id':engine['envelope_id'],'target_value':12,'target_unit':'g'},
                     'depends_on':['process_model','discovery'],'bindings':{'model_id':{'stage':'process_model','path':['record','id']}},
                     'criteria':[{'path':['status'],'equals':'proposed'},{'path':['machine_write_enabled'],'equals':False}]}
                ]})
            result={'program_id':program['id'],'supply_spec_id':supply['spec_id'],'source_id':source['id'],
                    'reference_work_order_id':engine['work_order_ids'][-1],'reference_dataset_id':engine['dataset_id']}
            service.ledger.append('program_demo',{'demo_key':KEY,'ids':result,'nature':'synthetic','qualification':'NOT_QUALIFIED',
                'production_authorized':False,'interpretation':'The process reference is separate from the unmanufactured discovery candidates.'},[program['id']])
            return dict(result,created=True)
