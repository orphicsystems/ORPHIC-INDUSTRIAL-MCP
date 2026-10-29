"""Synthetic inverse-search and prospective data-collection controls."""
from copy import deepcopy

from .discovery_demo import seed_discovery
from .material_optimization import MaterialOptimization

KEY = 'polyforge.material_optimization_demo/0.1'


def seed_material_optimization(service):
    with service.ledger.transaction():
        old = [r for r in service.ledger.list('material_optimization_demo') if r['payload'].get('demo_key') == KEY]
        if old:
            return dict(old[-1]['payload']['ids'], created=False)
        ids = seed_discovery(service)
        spec = service.ledger.get(ids['spec_id'])['payload']
        table = service.operate('transform_materials', {
            'schema_id': ids['feature_schema_id'], 'definition_ids': ids['training_definition_ids']})['record']
        data = {key: deepcopy(spec[key]) for key in ('targets', 'rows', 'holdout_group_ids', 'grouping_unit', 'fidelity')}
        data['feature_table_id'] = table['id']
        dataset = service.operate('build_material_dataset', data)['record']
        model = service.operate('fit_material_model', {'dataset_id': dataset['id'],
                                                      'hyperparameters': spec['hyperparameters']})['record']
        module = MaterialOptimization(service)
        inverse = module.record('inverse_design_plan', {
            'name': 'Synthetic continuous material/process inverse-search control',
            'model_id': model['id'],
            'variables': [{'feature': 'filler_fraction', 'unit': 'fraction', 'lower': .035, 'upper': .275},
                          {'feature': 'nominal_temperature', 'unit': 'K', 'lower': 437., 'upper': 464.}],
            'objectives': [{'property': 'tensile_strength', 'unit': 'MPa', 'goal': 'maximize',
                            'lower': 10., 'upper': 40., 'weight': 1., 'uncertainty_weight': 0.}],
            'constraints': [], 'simplex_groups': [],
            'search': {'seed': 23, 'population': 2, 'iterations': 40, 'max_evaluations': 256,
                       'initial_step': .25, 'minimum_step': 1e-5},
            'selection': {'max_count': 2, 'minimum_distance': .05}, 'source_ids': [ids['source_id']],
        })
        requirement = service.record('requirement_revision', {
            'name': 'Synthetic pilot confirmation requirements; no actual material specification',
            'source_ids': [ids['source_id']], 'criteria': [
                {'property': 'modulus_retention', 'unit': 'fraction', 'min': .8,
                 'method_revision': 'synthetic-UV-retention/1'},
                {'property': 'mass_change', 'unit': 'fraction', 'max': .02,
                 'method_revision': 'synthetic-immersion/1'},
            ]})
        pilot = module.record('material_pilot_plan', {
            'name': 'Fictional outdoor housing pilot with unknown execution evidence',
            'definition_id': ids['candidate_definition_ids'][0], 'requirement_id': requirement['id'],
            'process': 'injection_moulding', 'machine_id': None, 'provider_id': None,
            'route': 'external', 'quantity_kg': None, 'formulation_required': True,
            'groups': [{'id': 'development_1', 'role': 'development', 'independent_unit_id': None,
                        'lot_id': None, 'batch_id': None},
                       {'id': 'confirmation_1', 'role': 'confirmation', 'independent_unit_id': None,
                        'lot_id': None, 'batch_id': None}],
            'minimum_groups': {'development': 1, 'confirmation': 1}, 'specimens_per_group': 2,
            'tests': [{'criterion_index': index, 'method_revision': None, 'unit': 'fraction',
                       'conditions': None, 'ageing': None, 'calibration_ref': None} for index in range(2)],
            'source_ids': [ids['source_id']],
        })
        result = dict(ids, model_id=model['id'], dataset_id=dataset['id'],
                      inverse_plan_id=inverse['id'], pilot_plan_id=pilot['id'], requirement_id=requirement['id'])
        service.ledger.append('material_optimization_demo', {'demo_key': KEY, 'ids': result, 'nature': 'synthetic'},
                              [inverse['id'], pilot['id']])
        return dict(result, created=True)
