"""An explicit synthetic two-feature/two-property material research program.

All compositions, observations, methods, conditions, costs and limits are invented
software examples. No actual grade, experimental outcome or mixing instruction is
claimed. This fixture does not alter previous work or contact equipment.
"""
import threading
from .ledger import digest

KEY='polyforge.discovery.demo/0.1'
_LOCK=threading.Lock()


def seed_discovery(service):
    with _LOCK:
        markers=[r for r in service.ledger.list('discovery_demo') if r['payload'].get('demo_key')==KEY]
        if markers:
            return dict(markers[-1]['payload']['ids'],created=False)
        with service.ledger.transaction():
            source=service.record('source',{'title':'Synthetic material discovery controls',
                'content':'Every value here is invented. Two input features are supplied filler mass fraction and nominal temperature. The two synthetic response equations test software only; neither is a validated material model, experimental result or recipe.',
                'origin':'local','nature':'synthetic','permitted_uses':['research']})
            material=service.record('material',{'name':'Fictional filled thermoplastic system','family':'thermoplastic','nature':'synthetic'},[source['id']])
            grade=service.record('grade',{'name':'Fictional base grade','supplier':'Synthetic software fixture','specification_revision':'fictional/1','material_id':material['id'],'nature':'synthetic'},[source['id']])
            schema=service.record('feature_schema',{'name':'Supplied filler fraction and nominal temperature','source_ids':[source['id']], 'features':[
                {'name':'filler_fraction','transform':'supplied_fraction','ingredient_id':'filler','unit':'fraction','quantity_kind':'generic','semantic_basis':'mass_as_supplied','availability':'before_experiment'},
                {'name':'nominal_temperature','transform':'input_quantity','key':'nominal_temperature','unit':'K','quantity_kind':'absolute_temperature','semantic_basis':'nominal_processing_temperature','availability':'before_experiment'}]})
            def definition(fraction,temperature,label):
                formulation=service.record('formulation_revision',{'name':label+' · supplied-mass declaration','source_ids':[source['id']],
                    'formulation':{'basis':'mass_as_supplied','ingredients':[{'id':'resin','amount':100*(1-fraction),'role':'resin'},{'id':'filler','amount':100*fraction}]}})
                return service.record('material_definition',{'name':label,'material_id':material['id'],'grade_id':grade['id'],
                    'formulation_id':formulation['id'],'source_ids':[source['id']], 'input_quantities':{'nominal_temperature':{'value':temperature,'unit':'K',
                    'quantity_kind':'absolute_temperature','semantic_basis':'nominal_processing_temperature','availability':'before_experiment'}},
                    'notes':'Invented software control. No actual material identity or physical suitability is implied.'})
            conditions={'test_temperature':{'value':296.15,'unit':'K'},'conditioning':'fictional test conditions/1'}
            targets=[{'property':'tensile_strength','unit':'MPa','quantity_kind':'generic','method_revision':'fictional-tensile/1','conditions':conditions,
                      'direction':'maximize','min':25,'max_holdout_rmse':8},
                     {'property':'elongation_at_break','unit':'fraction','quantity_kind':'generic','method_revision':'fictional-elongation/1','conditions':conditions,
                      'direction':'maximize','min':2.5,'max_holdout_rmse':.8}]
            rows=[];definitions=[];lots=[]
            for index,fraction in enumerate((0,.1,.2,.3)):
                lot=service.record('lot',{'name':f'Fictional preparation group {index+1}','grade_id':grade['id'],'nature':'synthetic'},[source['id']]);lots.append(lot['id'])
                for temperature in (430,450,470):
                    record=definition(fraction,temperature,f'Synthetic f={fraction:g}, T={temperature:g}K');definitions.append(record['id'])
                    outcomes={'tensile_strength':22+40*fraction-.003*(temperature-450)**2,
                              'elongation_at_break':4.5-5*fraction-.002*(temperature-450)}
                    observations={}
                    for target in targets:
                        value=outcomes[target['property']]
                        observation=service.operate('normalize_observation',{'property':target['property'],'value':value,'unit':target['unit'],
                            'uncertainty':.5 if target['property']=='tensile_strength' else .05,'method_revision':target['method_revision'],
                            'conditions':conditions,'nature':'synthetic','channel':'synthetic_generator','source_id':source['id'],
                            'scope':{'material_definition_id':record['id'],'group_id':lot['id']}})['record']
                        observations[target['property']]=observation['id']
                    rows.append({'definition_id':record['id'],'group_id':lot['id'],'observations':observations})
            candidates=[definition(f,t,f'Unobserved synthetic candidate f={f:g}, T={t:g}K')['id'] for f in (.05,.15,.25) for t in (440,460)]
            parameters={t['property']:{'length_scales':[1,1], 'signal_std':{'value':8 if t['property']=='tensile_strength' else 1,'unit':t['unit']},
                                      'future_noise_std':{'value':.5 if t['property']=='tensile_strength' else .05,'unit':t['unit']}} for t in targets}
            spec=service.record('discovery_spec',{'name':'POLYFORGE synthetic formulation/process discovery study','family':'thermoplastic',
                'source_ids':[source['id']],'feature_schema_id':schema['id'],'training_definition_ids':definitions,'candidate_definition_ids':candidates,
                'rows':rows,'targets':targets,'grouping_unit':'lot','holdout_group_ids':[lots[2]],'fidelity':'synthetic',
                'hyperparameters':parameters,'budget':200,'cost_unit':'fictional_CAD','costs':{key:75 for key in candidates},'max_count':2,
                'policy':'target_probability','minimum_distance':.2,'allow_exploration':False,
                'feature_constraints':[{'feature':'filler_fraction','min':0,'max':.3,'unit':'fraction'}]})
            ids={'spec_id':spec['id'],'material_id':material['id'],'grade_id':grade['id'],'source_id':source['id'],'feature_schema_id':schema['id'],
                 'training_definition_ids':definitions,'candidate_definition_ids':candidates,'group_ids':lots}
            marker=service.ledger.append('discovery_demo',{'demo_key':KEY,'ids':ids,'nature':'synthetic','qualification':'NOT_QUALIFIED',
                'physical_execution_authorized':False,'input_digest':digest(ids)},[spec['id']])
            return dict(ids,created=True)
