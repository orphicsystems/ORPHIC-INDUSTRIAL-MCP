"""Explicit synthetic end-to-end POLYFORGE fixture, independent of machine access."""
import threading
from .demo import seed
from .manufacturing_demo import seed_manufacturing

_LOCK = threading.Lock()
KEY = 'polyforge.engine.demo/0.2'


def seed_engine(service):
    with _LOCK:
        existing = [r for r in service.ledger.list('engine_demo') if r['payload'].get('demo_key') == KEY]
        if existing:
            return dict(existing[-1]['payload']['ids'], created=False)
        research = seed(service)
        manufacturing = seed_manufacturing(service)
        inspections = [key for key in manufacturing['inspection_ids']
                       if service.ledger.get(service.ledger.get(key)['payload']['cycle_id'])['payload']['status'] == 'completed']
        dataset = service.record('dataset_snapshot', {
            'name':'POLYFORGE synthetic pressure–mass study',
            'inspection_ids':inspections, 'feature':'pack_pressure', 'feature_unit':'MPa',
            'property':'part_mass', 'unit':'g', 'holdout_lot_ids':[manufacturing['lot_ids'][-1]],
        })
        model = service.operate('fit_process_model', {'dataset_id':dataset['id']})['record']
        envelope = service.record('adjustment_envelope', {
            'name':'Synthetic advisory envelope — no machine connection',
            'work_order_id':manufacturing['work_order_ids'][-1], 'parameter':'pack_pressure',
            'unit':'MPa', 'min':30, 'max':54, 'max_step':5,
        })
        proposal = service.operate('recommend_adjustment', {
            'model_id':model['id'], 'work_order_id':manufacturing['work_order_ids'][-1],
            'envelope_id':envelope['id'], 'target_value':12, 'target_unit':'g',
        })['record']
        ids = dict(manufacturing, campaign_id=research['campaign_id'],
                   dataset_id=dataset['id'], model_id=model['id'],
                   envelope_id=envelope['id'], proposal_id=proposal['id'])
        ids.pop('created',None)
        service.ledger.append('engine_demo', {
            'demo_key':KEY, 'nature':'synthetic', 'qualification':'NOT_QUALIFIED_SYNTHETIC_ONLY', 'ids':ids,
        }, [dataset['id'], model['id'], envelope['id'], proposal['id']])
        return dict(ids,created=True)
