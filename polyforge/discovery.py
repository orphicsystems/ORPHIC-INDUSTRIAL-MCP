"""Material research compilation, grouped property models and bounded acquisition.

This path does not weaken the manufacturing dataset contract. Compilation seals
scientific meaning before lowering a computational workflow. Predictions never
become physical labels, material qualifications or equipment commands.
"""
from copy import deepcopy
from datetime import date
from decimal import Decimal
from fractions import Fraction
import math

import numpy as np

from .discovery_models import fit_gp, predict_gp
from .ledger import canonical, digest
from .materials import require_use, derived_nature, convert_feature_quantity
from .science import FAMILIES
from .supply import rate as supply_rate
from .workflows import Workflows

KINDS = frozenset({'discovery_spec'})
OPERATIONS = frozenset({'compile_material_research', 'build_material_dataset',
                        'fit_material_model', 'rank_material_candidates',
                        'advance_material_research'})
REVISION = 'polyforge.material_discovery/0.1'
NORMAL_95 = 1.959963984540054
SUPPLY_FIELDS = frozenset({'supply_assessment_ids','supply_policy','supply_reference_date','max_supply_age_days',
                           'supply_required_rate','supply_destinations'})
SPEC_FIELDS = frozenset({'name','family','feature_schema_id','training_definition_ids','candidate_definition_ids',
    'rows','targets','grouping_unit','holdout_group_ids','fidelity','hyperparameters','budget','cost_unit','costs',
    'max_count','policy','minimum_distance','allow_exploration','feature_constraints','chemistry_constraints',
    'pending_definition_ids','source_ids','procedure_id','unresolved','supersedes','previous_decision_id',
    'revision_actor','revision_reason','validation_status','notes','schema','status','revision','input_digest',
    'qualification','nature','physical_execution_authorized','permitted_uses',
    }) | SUPPLY_FIELDS


def _object(value, name):
    if not isinstance(value, dict):
        raise ValueError(f'{name} must be an object')
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be nonempty text')
    return value


def _number(value, name, minimum=None, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be finite')
    if positive and value <= 0 or minimum is not None and value < minimum:
        raise ValueError(f'{name} must be {"positive" if positive else "nonnegative"}')
    return float(value)


def _ids(value, name, nonempty=False):
    if not isinstance(value, list) or any(not isinstance(v, str) or not v for v in value):
        raise ValueError(f'{name} must contain record IDs')
    if len(set(value)) != len(value) or len(value) > 256 or nonempty and not value:
        raise ValueError(f'{name} must contain distinct IDs, at most 256' + (' and be nonempty' if nonempty else ''))
    return value


def _convert(value, source, target, kind='generic', interval=False):
    value = _number(value, 'quantity')
    return _number(convert_feature_quantity(value, source, target,
                   'temperature_interval' if interval and kind == 'absolute_temperature' else kind), 'Converted quantity')


def _targets(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 8:
        raise ValueError('Research requires 1–8 explicit property targets')
    output = []; seen = set()
    for supplied in value:
        target = deepcopy(_object(supplied, 'target'))
        if set(target)-{'property','unit','method_revision','quantity_kind','direction','conditions','min','max','max_holdout_rmse'}:
            raise ValueError('Unsupported target fields cannot be silently ignored')
        for key in ('property', 'unit', 'method_revision'):
            _text(target.get(key), key)
        if target['property'] in seen:
            raise ValueError('Target property identities must be unique')
        seen.add(target['property'])
        target.setdefault('quantity_kind', 'generic')
        _convert(1, target['unit'], target['unit'], target['quantity_kind'])
        if target.get('direction') not in {'maximize', 'minimize'}:
            raise ValueError('Each target needs maximize or minimize direction')
        _object(target.get('conditions'), 'Target measurement conditions')
        canonical(target['conditions'])
        if not any(key in target for key in ('min', 'max')):
            raise ValueError('Each target needs a numerical min and/or max')
        for key in ('min', 'max'):
            if key in target:
                target[key] = _number(target[key], key)
        if target.get('min', -math.inf) > target.get('max', math.inf):
            raise ValueError('Target minimum exceeds maximum')
        if 'max_holdout_rmse' in target:
            _number(target['max_holdout_rmse'], 'max_holdout_rmse', positive=True)
        output.append(target)
    return output


class Discovery:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger

    def _ref(self, identity, kind):
        record = self.ledger.get(_text(identity, 'record ID'))
        allowed = {kind} if isinstance(kind, str) else set(kind)
        if record['kind'] not in allowed:
            raise ValueError(f'Reference must be {", ".join(sorted(allowed))}')
        return record

    def record(self, kind, data, parents=None):
        if kind != 'discovery_spec':
            raise ValueError('Unsupported discovery record kind')
        data = deepcopy(_object(data, 'research specification'))
        if set(data)-SPEC_FIELDS:
            raise ValueError('Unsupported research specification fields: '+', '.join(sorted(set(data)-SPEC_FIELDS)))
        _text(data.get('name'), 'Research name')
        canonical(data)
        unresolved=data.get('unresolved',[])
        if not isinstance(unresolved,list) or len(unresolved)>128 or any(not isinstance(item,str) or not item.strip() for item in unresolved):
            raise ValueError('unresolved must contain at most 128 explicit questions')
        parents = list(parents or [])
        if data.get('family') not in FAMILIES:
            raise ValueError('Research family must use a supported scientific family')
        if 'permitted_uses' in data:
            _ids(data['permitted_uses'],'permitted_uses')
        if data.get('previous_decision_id'):
            parents.append(self._ref(data['previous_decision_id'],'discovery_decision')['id'])
        for identity in _ids(data.get('supply_assessment_ids',[]),'supply_assessment_ids'):
            parents.append(self._ref(identity,'material_supply_assessment')['id'])
        _,_,supply_parents=self._supply_requirements(data)
        parents.extend(supply_parents)
        # Draft scientific dependencies may remain unresolved. Compilation reports
        # their exact paths; registering a draft never grants execution readiness.
        for field, expected in [('feature_schema_id', 'feature_schema'), ('procedure_id', 'procedure_revision'),
                                ('supersedes', 'discovery_spec')]:
            if data.get(field):
                parents.append(self._ref(data[field], expected)['id'])
        for field in ('source_ids', 'training_definition_ids', 'candidate_definition_ids', 'holdout_group_ids'):
            if field in data:
                for identity in _ids(data[field], field):
                    record = self.ledger.get(identity)
                    if field == 'source_ids' and record['kind'] != 'source':
                        raise ValueError('source_ids must reference sources')
                    if field.endswith('definition_ids') and record['kind'] != 'material_definition':
                        raise ValueError('Definition lists must reference material_definition')
                    parents.append(identity)
        data.update(schema='polyforge.discovery_spec/0.1', status='draft', revision=REVISION,
                    qualification='NOT_QUALIFIED', physical_execution_authorized=False)
        parents=list(dict.fromkeys(parents))
        data['nature'] = derived_nature(self.ledger, parents, default='reported')
        data['input_digest'] = digest({k:v for k,v in data.items() if k != 'input_digest'})
        return self.ledger.append(kind, data, parents)

    def _label(self, record, target, definition_id, group_id, grouping_unit, fidelity):
        if record['kind'] not in {'observation', 'inspection'}:
            raise ValueError('Property labels must be retained observations or inspections')
        data = record['payload']
        if data.get('nature') != fidelity:
            raise ValueError('All labels must match the explicitly declared evidence fidelity')
        if fidelity != 'synthetic' and derived_nature(self.ledger, [record['id']]) == 'synthetic':
            raise ValueError('Synthetic ancestry cannot support a nonsynthetic label')
        if data.get('qualifier', '=') != '=':
            raise ValueError('Censored bounds are not scalar material-model labels')
        if data.get('property') != target['property'] or data.get('method_revision') != target['method_revision']:
            raise ValueError('Property label and target method/property differ')
        if canonical(data.get('conditions')) != canonical(target['conditions']):
            raise ValueError('Property label and target measurement conditions differ')
        scope = _object(data.get('scope'), 'Label material scope')
        if scope.get('material_definition_id') != definition_id:
            raise ValueError('Property label must bind its exact material_definition_id')
        group = self._ref(group_id, grouping_unit)
        if fidelity == 'physical':
            definition=self._ref(definition_id,'material_definition')['payload']
            if record['kind'] == 'inspection':
                cycle = self._ref(data.get('cycle_id'), 'cycle')
                order = self._ref(cycle['payload'].get('work_order_id'), 'work_order')
                if grouping_unit != 'lot' or order['payload'].get('lot_id') != group_id:
                    raise ValueError('Inspection grouping must match its actual work-order lot')
                if cycle['payload'].get('status') != 'completed' or any(r['payload'].get('nature') != 'physical' for r in (cycle, order)):
                    raise ValueError('Physical label requires a completed physical cycle')
                if order['payload'].get('material_definition_id') != definition_id:
                    raise ValueError('Physical work order must bind the exact material definition before its observations')
                lot=self._ref(order['payload']['lot_id'],'lot')
            else:
                specimen = self._ref(data.get('specimen_id'), 'specimen')
                execution = self._ref(specimen['payload'].get('execution_id'), 'execution')
                actual_group = specimen['payload'].get('lot_id') if grouping_unit == 'lot' else execution['id'] if grouping_unit == 'execution' else None
                if actual_group != group_id or execution['payload'].get('status') != 'completed' or execution['payload'].get('nature') != 'physical':
                    raise ValueError('Physical grouping must match completed specimen/execution/lot genealogy')
                if specimen['payload'].get('method_revision') != target['method_revision'] or canonical(specimen['payload'].get('conditions')) != canonical(target['conditions']):
                    raise ValueError('Physical specimen method and conditions must match the target')
                if specimen['payload'].get('material_definition_id') != definition_id:
                    raise ValueError('Physical specimen must bind the exact material definition')
                lot=self._ref(specimen['payload'].get('lot_id'),'lot')
            grade=self._ref(lot['payload'].get('grade_id'),'grade')
            if grade['payload'].get('material_id') != definition['material_id'] or definition.get('grade_id') and grade['id'] != definition['grade_id']:
                raise ValueError('Physical specimen/work-order grade differs from the material definition')
        elif fidelity == 'reported':
            if grouping_unit != 'source' or data.get('source_id') != group['id']:
                raise ValueError('Reported labels must be grouped by their retained source')
        elif scope.get('group_id') != group_id:
            raise ValueError('Nonphysical labels require their exact declared group_id')
        uncertainty = _number(data.get('uncertainty'), 'Explicit label uncertainty', minimum=0)
        value = _convert(data.get('value'), data.get('unit'), target['unit'], target['quantity_kind'])
        uncertainty = _convert(uncertainty, data.get('uncertainty_unit', data.get('unit')), target['unit'], target['quantity_kind'], interval=True)
        return {'value':value, 'uncertainty':uncertainty, 'unit':target['unit'],
                'evidence_id':record['id'], 'evidence_hash':record['hash'], 'nature':fidelity}

    def _dataset(self, data):
        table = self._ref(data.get('feature_table_id'), 'material_feature_table')
        purpose = data.get('purpose', 'research')
        targets = _targets(data.get('targets'))
        holdout = _ids(data.get('holdout_group_ids'), 'holdout_group_ids', True)
        grouping = data.get('grouping_unit')
        if grouping not in {'lot', 'execution', 'source'}:
            raise ValueError('grouping_unit must be lot, execution or source')
        fidelity = data.get('fidelity')
        if fidelity not in {'synthetic', 'physical', 'reported', 'simulation'}:
            raise ValueError('Declare one fidelity: synthetic, physical, reported or simulation')
        if fidelity == 'reported' and grouping != 'source':
            raise ValueError('Reported data must hold out whole source records')
        supplied = data.get('rows')
        if not isinstance(supplied, list) or not 4 <= len(supplied) <= 256:
            raise ValueError('Material datasets require 4–256 evidence rows')
        features = table['payload']['columns']
        if any(col.get('availability') != 'before_experiment' for col in features):
            raise ValueError('Prospective material models cannot use after_experiment features')
        lookup = {row['definition_id']:row for row in table['payload']['rows']}
        rows = []; parents = [table['id'], *holdout]; seen = set(); used = set(); groups = set(); families = set()
        for supplied_row in supplied:
            row = _object(supplied_row, 'Dataset row')
            key = _text(row.get('definition_id'), 'definition_id')
            group_id = _text(row.get('group_id'), 'group_id')
            self._ref(group_id, grouping)
            if (key, group_id) in seen:
                raise ValueError('At most one property vector per material and independent group; pool replicates explicitly')
            seen.add((key, group_id)); groups.add(group_id)
            if key not in lookup or not lookup[key]['complete']:
                raise ValueError('Every selected material needs a complete transformed feature vector')
            definition = self._ref(key, 'material_definition')
            if fidelity != 'synthetic' and derived_nature(self.ledger, [definition['id']]) == 'synthetic':
                raise ValueError('Synthetic material definitions cannot support a nonsynthetic training claim')
            families.add(definition['payload']['family'])
            labels = _object(row.get('observations'), 'Observation bindings')
            if set(labels) != {target['property'] for target in targets}:
                raise ValueError('Each evidence row must bind exactly the named target properties')
            ys = {}
            for target in targets:
                label_id = labels[target['property']]
                if label_id in used:
                    raise ValueError('A retained property observation cannot label more than one dataset row')
                used.add(label_id)
                record = self._ref(label_id, {'observation', 'inspection'})
                ys[target['property']] = self._label(record, target, key, group_id, grouping, fidelity)
                parents.append(label_id)
            parents += [key, group_id]
            rows.append({'definition_id':key, 'material_id':definition['payload']['material_id'],
                         'group_id':group_id, 'split':'holdout' if group_id in holdout else 'train',
                         'x':deepcopy(lookup[key]['values']), 'y':ys})
        if len(families) != 1:
            raise ValueError('A material model must declare one family; cross-family transfer is unsupported')
        if groups.intersection(holdout) != set(holdout):
            raise ValueError('Every held-out group must have selected observations')
        train = [r for r in rows if r['split'] == 'train']; held = [r for r in rows if r['split'] == 'holdout']
        if len(train) < 3 or not held or len({tuple(r['x']) for r in train}) < 2:
            raise ValueError('Need three calibration rows, varying material features and an entirely held-out group')
        if any(not isinstance(v, (int,float)) or isinstance(v,bool) or not math.isfinite(v) for r in rows for v in r['x']):
            raise ValueError('Feature vectors must be finite')
        if data.get('spec_id'):
            parents.append(self._ref(data['spec_id'], 'discovery_spec')['id'])
        parents = list(dict.fromkeys(parents)); require_use(self.ledger, parents, purpose)
        result = {'schema':'polyforge.material_dataset/0.1', 'revision':REVISION,
                  'feature_table_id':table['id'], 'feature_schema_id':table['payload']['schema_id'],
                  'feature_schema_digest':table['payload']['schema_digest'], 'features':deepcopy(features),
                  'family':next(iter(families)), 'targets':targets, 'rows':rows,
                  'grouping_unit':grouping, 'holdout_group_ids':holdout, 'fidelity':fidelity,
                  'spec_id':data.get('spec_id'), 'nature':derived_nature(self.ledger, parents),
                  'purpose':purpose, 'qualification':'NOT_QUALIFIED',
                  'counts':{'train':len(train), 'holdout':len(held), 'train_groups':len({r['group_id'] for r in train}), 'holdout_groups':len(holdout)},
                  'split_policy':'Whole declared groups; no observation reuse. Declared grouping is not independent-unit authentication.',
                  'input_digest':digest(data)}
        return result, parents

    def _hyperparameters(self, dataset, supplied):
        supplied = _object(supplied, 'Per-property hyperparameters')
        if set(supplied) != {t['property'] for t in dataset['targets']}:
            raise ValueError('Explicit hyperparameters required for exactly the dataset properties')
        output = {}; width = len(dataset['features'])
        for target in dataset['targets']:
            item = _object(supplied[target['property']], 'Property hyperparameters')
            if set(item)-{'length_scales', 'signal_std', 'noise_floor', 'future_noise_std', 'prior_mean'}:
                raise ValueError('Unsupported material-model hyperparameter')
            scales = item.get('length_scales')
            if not isinstance(scales, list) or len(scales) != width:
                raise ValueError('One positive ARD length scale per standardized feature required')
            scales = [_number(v, 'length_scale', positive=True) for v in scales]
            def quantity(key, positive=False, default=None, interval=True):
                if key not in item and default is not None:
                    return default
                q = _object(item.get(key), key)
                value = _convert(q.get('value'), q.get('unit'), target['unit'], target['quantity_kind'], interval=interval)
                return _number(value, key, positive=positive, minimum=0 if interval else None)
            output[target['property']] = {'length_scales':scales,
                'signal_std':quantity('signal_std', True), 'noise_floor':quantity('noise_floor', default=0),
                'future_noise_std':quantity('future_noise_std', True),
                'prior_mean':quantity('prior_mean', interval=False) if 'prior_mean' in item else None}
            train = [r for r in dataset['rows'] if r['split'] == 'train']
            noises=[max(r['y'][target['property']]['uncertainty'], output[target['property']]['noise_floor']) for r in train]
            if not any(v>0 for v in noises):
                raise ValueError('An explicit positive measurement uncertainty/noise floor is required')
            for std in [output[target['property']]['signal_std'],output[target['property']]['future_noise_std'],*noises]:
                variance=std*std
                if not math.isfinite(variance) or std>0 and variance==0:
                    raise ValueError('Declared standard deviation variance overflows or underflows at its scale')
        return output

    def _fit(self, data):
        retained = self._ref(data.get('dataset_id'), 'material_dataset'); dataset = retained['payload']
        require_use(self.ledger, [retained['id']], data.get('purpose', 'research'))
        parameters = self._hyperparameters(dataset, data.get('hyperparameters'))
        train = [r for r in dataset['rows'] if r['split'] == 'train']; held = [r for r in dataset['rows'] if r['split'] == 'holdout']
        models = {}; diagnostics = {}
        for target in dataset['targets']:
            key = target['property']; settings = parameters[key]
            model = fit_gp([r['x'] for r in train], [r['y'][key]['value'] for r in train],
                           [max(r['y'][key]['uncertainty'], settings['noise_floor']) for r in train],
                           length_scales=settings['length_scales'], signal_std=settings['signal_std'], prior_mean=settings['prior_mean'])
            predictions = predict_gp(model, [r['x'] for r in held])
            errors = []; results = []
            for row, prediction in zip(held, predictions):
                actual = row['y'][key]['value']; error = actual-prediction['mean']; errors.append(error)
                std = math.hypot(prediction['epistemic_std'], max(row['y'][key]['uncertainty'], settings['noise_floor']))
                results.append(dict(prediction, definition_id=row['definition_id'], group_id=row['group_id'],
                                    evidence_id=row['y'][key]['evidence_id'], actual=actual, residual=error,
                                    predictive_std=std, covered_95=abs(error)<=NORMAL_95*std))
            rmse = math.sqrt(math.fsum(e*e for e in errors)/len(errors))
            gate = target.get('max_holdout_rmse')
            diagnostics[key] = {'unit':target['unit'], 'count':len(held), 'rmse':rmse,
                                'bias':math.fsum(errors)/len(errors),
                                'coverage_95':sum(r['covered_95'] for r in results)/len(results),
                                'max_holdout_rmse':gate, 'gate_passed':None if gate is None else rmse<=gate,
                                'predictions':results}
            models[key] = {'target':target, 'gp':model, 'hyperparameters':settings}
        parents = [retained['id']]
        result = {'schema':'polyforge.material_model/0.1', 'revision':REVISION,
                  'model_type':'independent_multivariate_ard_gaussian_processes',
                  'dataset_id':retained['id'], 'spec_id':dataset.get('spec_id'), 'family':dataset['family'],
                  'feature_schema_id':dataset['feature_schema_id'], 'feature_schema_digest':dataset['feature_schema_digest'],
                  'features':dataset['features'], 'fidelity':dataset['fidelity'], 'models':models,
                  'training_group_ids':sorted({r['group_id'] for r in train}),
                  'inspected_holdout_group_ids':dataset['holdout_group_ids'], 'holdout':diagnostics,
                  'nature':derived_nature(self.ledger, parents), 'output_origin':'model_prediction',
                  'qualification':'NOT_QUALIFIED', 'input_digest':digest(data), 'numpy_version':np.__version__,
                  'limitations':['Declared kernel/hyperparameters; no hyperparameter optimization or calibrated interval coverage.',
                                 'Input feature uncertainty and within-group response covariance are not propagated.',
                                 'Target models are independent; no learned cross-property covariance.',
                                 'Held-out diagnostics are not prospective confirmation or a causal mechanism.',
                                 'Bounding-box membership is a limited applicability screen, not a validated material domain.']}
        return self._retain('material_model', result, parents)

    def _constraints(self, constraints, columns):
        if not isinstance(constraints, list) or len(constraints) > 64:
            raise ValueError('feature_constraints must be a list of at most 64 bounds')
        by_name = {col['name']:col for col in columns}; result = []
        for raw in constraints:
            item = deepcopy(_object(raw, 'Feature constraint'))
            if set(item)-{'feature','unit','min','max'}:
                raise ValueError('Unsupported feature constraint fields')
            if item.get('feature') not in by_name or not any(k in item for k in ('min', 'max')):
                raise ValueError('Feature constraint needs a declared feature and numerical bound')
            col = by_name[item['feature']]; unit = col.get('encoded_unit', col['unit'])
            kind = 'generic' if col.get('encoding', 'identity') == 'ln' else col.get('quantity_kind', 'generic')
            item['unit'] = _text(item.get('unit'), 'Constraint unit')
            for bound in ('min', 'max'):
                if bound in item:
                    item[bound] = _convert(item[bound], item['unit'], unit, kind)
            if item.get('min', -math.inf)>item.get('max', math.inf):
                raise ValueError('Feature constraint minimum exceeds maximum')
            item['unit'] = unit; result.append(item)
        return result

    def _rank(self, data):
        retained = self._ref(data.get('model_id'), 'material_model'); model = retained['payload']
        table = self._ref(data.get('feature_table_id'), 'material_feature_table')
        dataset = self._ref(model['dataset_id'], 'material_dataset')['payload']
        if table['payload']['schema_id'] != model['feature_schema_id'] or table['payload']['schema_digest'] != model['feature_schema_digest']:
            raise ValueError('Candidate features must use the exact fitted feature-schema revision')
        parents = [retained['id'], table['id']]
        purpose = data.get('purpose', 'research'); require_use(self.ledger, parents, purpose)
        supply=self._supply_contexts(data,[r['definition_id'] for r in table['payload']['rows']],purpose)
        parents.extend(data.get('supply_assessment_ids',[]))
        parents.extend(self._supply_requirements(data)[2])
        budget = _number(data.get('budget'), 'budget', minimum=0)
        cost_unit = _text(data.get('cost_unit'), 'cost_unit')
        maximum = data.get('max_count')
        if isinstance(maximum,bool) or not isinstance(maximum,int) or not 1<=maximum<=16:
            raise ValueError('max_count must be 1–16')
        policy = data.get('policy')
        if policy not in {'target_probability', 'information_gain'}:
            raise ValueError('Choose target_probability or information_gain explicitly')
        allow = data.get('allow_exploration', False)
        if not isinstance(allow, bool):
            raise ValueError('allow_exploration must be boolean')
        minimum_distance = _number(data.get('minimum_distance', 0), 'minimum_distance', minimum=0)
        pending = _ids(data.get('pending_definition_ids', []), 'pending_definition_ids')
        for key in pending:
            parents.append(self._ref(key, 'material_definition')['id'])
        require_use(self.ledger, parents, purpose)
        pending_vectors=[]
        if pending:
            pending_table=self.service.materials.operate('transform_materials',{'schema_id':model['feature_schema_id'],'definition_ids':pending,'purpose':purpose})['record']
            if pending_table['payload']['status']!='ready':
                raise ValueError('Pending experiments need resolved features before acquisition')
            parents.append(pending_table['id'])
            pending_vectors=[r['values'] for r in pending_table['payload']['rows']]
        rows = table['payload']['rows']; costs = _object(data.get('costs'), 'Candidate costs')
        if set(costs) != {r['definition_id'] for r in rows}:
            raise ValueError('One explicit cost for each candidate definition is required')
        costs = {key:_number(value,'candidate cost',positive=True) for key,value in costs.items()}
        constraints = self._constraints(data.get('feature_constraints', []), model['features'])
        ready = [r for r in rows if r['complete']]
        predictions = {key:predict_gp(item['gp'], [r['values'] for r in ready], future_noise_std=item['hyperparameters']['future_noise_std']) for key,item in model['models'].items()} if ready else {}
        values_by_id = {r['definition_id']:index for index,r in enumerate(ready)}
        gated = [key for key,value in model['holdout'].items() if value['gate_passed'] is False]
        observed = [r['x'] for r in dataset['rows']]; candidates = []
        target_order = list(model['models'])
        for row in rows:
            key = row['definition_id']; definition = self._ref(key, 'material_definition')['payload']; reasons = []
            if definition['family'] != model['family']:
                reasons.append('Material family differs from the fitted family')
            if key in pending:
                reasons.append('Candidate already has a pending experiment')
            if not row['complete']:
                reasons.append('Material features remain unresolved')
            entry = {'definition_id':key, 'material_id':definition['material_id'], 'cost':costs[key],
                     'features':row['values'], 'predictions':{}, 'reasons':reasons,
                     'supply_context':supply.get(key,{'coverage_status':'unbound','qualification_status':'requires_application_scoped_evidence','production_authorized':False})}
            if data.get('supply_policy','observe')=='require_declared_capacity':
                context=supply[key]
                if context['coverage_status']!='sufficient_declared_capacity':
                    reasons.append('Declared supplied-grade capacity is insufficient or unresolved')
                if context['stale']:
                    reasons.append('Supply evidence falls outside the declared reference-date freshness policy')
            if row['complete']:
                index = values_by_id[key]; probability = 1.; information = 0.
                for property_name, item in model['models'].items():
                    prediction = predictions[property_name][index]; target = item['target']; std = prediction['predictive_std']
                    def cdf(value):
                        return .5*(1+math.erf(value/math.sqrt(2)))
                    upper = cdf((target['max']-prediction['mean'])/std) if 'max' in target else 1.
                    lower = cdf((target['min']-prediction['mean'])/std) if 'min' in target else 0.
                    chance = max(0., min(1., upper-lower)); probability *= chance
                    noise = item['hyperparameters']['future_noise_std']
                    gain = math.log(math.hypot(prediction['epistemic_std'],noise))-math.log(noise)
                    information += gain
                    entry['predictions'][property_name] = dict(prediction, unit=target['unit'], target_probability=chance, information_gain_nats=gain)
                if not allow and any(not p['in_domain'] for p in entry['predictions'].values()):
                    reasons.append('Outside the observed training-feature bounding box; exploration is disabled')
                if any(all(math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-12) for a,b in zip(row['values'],old)) for old in observed):
                    reasons.append('An identical feature vector was already observed, including inspected holdout data')
                if any(all(math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-12) for a,b in zip(row['values'],old)) for old in pending_vectors):
                    reasons.append('An equivalent feature vector already has a pending experiment')
                vector = dict(zip([f['name'] for f in model['features']], row['values']))
                for constraint in constraints:
                    if not constraint.get('min', -math.inf)<=vector[constraint['feature']]<=constraint.get('max', math.inf):
                        reasons.append('Declared feature constraint failed: '+constraint['feature'])
                if gated:
                    reasons.append('Declared held-out error gate failed: '+', '.join(gated))
                entry.update(joint_target_probability=probability, information_gain_nats=information,
                             acquisition_score=(probability if policy=='target_probability' else information)/costs[key])
            entry['eligible'] = not reasons; candidates.append(entry)
        eligible = [c for c in candidates if c['eligible']]
        for candidate in candidates:
            candidate['pareto_optimal'] = False
        for candidate in eligible:
            def dominates(other):
                advantages=[]
                for key in target_order:
                    sign = 1 if model['models'][key]['target']['direction']=='maximize' else -1
                    advantages.append(sign*(other['predictions'][key]['mean']-candidate['predictions'][key]['mean']))
                return all(v>=0 for v in advantages) and any(v>0 for v in advantages)
            candidate['pareto_optimal'] = not any(dominates(other) for other in eligible if other is not candidate)
        first = model['models'][target_order[0]]['gp']
        scales = first['normalization']['scale']; lengths = first['kernel']['length_scales']
        def distance(a,b):
            return math.sqrt(math.fsum(((x-y)/s/l)**2 for x,y,s,l in zip(a,b,scales,lengths)))
        selected = []; spent_amount = Decimal(0); budget_amount=Decimal(str(budget)); excluded = []
        for candidate in sorted(eligible, key=lambda c:(-c['acquisition_score'], c['definition_id'])):
            if len(selected)>=maximum:
                excluded.append({'definition_id':candidate['definition_id'], 'reason':'Batch size reached'}); continue
            cost_amount=Decimal(str(candidate['cost']))
            if spent_amount+cost_amount>budget_amount:
                excluded.append({'definition_id':candidate['definition_id'], 'reason':'Declared budget would be exceeded'}); continue
            if any(distance(candidate['features'], old['features'])<minimum_distance or distance(candidate['features'],old['features'])<=1e-12 for old in selected):
                excluded.append({'definition_id':candidate['definition_id'], 'reason':'Minimum batch diversity distance not met'}); continue
            selected.append(candidate); spent_amount+=cost_amount
        experiment_table = []
        for candidate in selected:
            definition = self.ledger.get(candidate['definition_id'])['payload']
            experiment_table.append({'definition_id':candidate['definition_id'], 'material_id':definition['material_id'],
                                     'formulation_id':definition.get('formulation_id'), 'planned_inputs':definition.get('input_quantities',{}),
                                     'measurements':[deepcopy(item['target']) for item in model['models'].values()],
                                     'cost':candidate['cost'], 'physical_execution_authorized':False})
        result = {'schema':'polyforge.discovery_decision/0.1', 'revision':REVISION,
                  'status':'proposed' if selected else 'no_eligible_candidates', 'spec_id':model.get('spec_id'),
                  'model_id':retained['id'], 'feature_table_id':table['id'], 'policy':policy,
                  'budget':budget, 'cost_unit':cost_unit, 'planned_cost':float(spent_amount), 'max_count':maximum,
                  'selected':selected, 'candidates':candidates, 'experiment_table':experiment_table,
                  'pending_definition_ids':pending, 'feature_constraints':constraints, 'batch_exclusions':excluded,
                  'supply_policy':data.get('supply_policy','observe'),'supply_assessment_ids':data.get('supply_assessment_ids',[]),
                  'supply_reference_date':data.get('supply_reference_date'),'max_supply_age_days':data.get('max_supply_age_days'),
                  'supply_required_rate':data.get('supply_required_rate'),'supply_destinations':data.get('supply_destinations'),
                  'nature':derived_nature(self.ledger, parents), 'qualification':'NOT_QUALIFIED',
                  'physical_execution_authorized':False, 'machine_write_enabled':False, 'input_digest':digest(data),
                  'assumptions':['Joint target probability is the product of independently fitted marginal predictions.',
                                 'Information gain uses individual latent variance and declared future independent noise; it does not discriminate mechanisms.',
                                 'Greedy cost ranking with a minimum-distance screen is not a joint batch optimum or knapsack optimum.',
                                 'Pareto flags compare eligible predicted means; they do not establish physical feasibility.',
                                 'Experiment rows require a bound preparation/testing procedure and responsible physical execution.']}
        return self._retain('discovery_decision', result, parents)

    def _supply_requirements(self,data,required=False):
        expected=None;destinations={};parents=[]
        if 'supply_required_rate' in data:
            expected=supply_rate(data['supply_required_rate'],'Campaign supplied input rate')
            if expected['value']<=0:raise ValueError('Campaign supplied input rate must be positive')
        if 'supply_destinations' in data:
            supplied=_object(data['supply_destinations'],'supply_destinations')
            if len(supplied)>64:raise ValueError('Supply destinations support at most 64 supplied grades')
            for grade_id,bindings in supplied.items():
                self._ref(grade_id,'grade');parents.append(grade_id)
                if not isinstance(bindings,list) or not 1<=len(bindings)<=16:raise ValueError('Declare 1–16 exact network/destination bindings per grade')
                destinations[grade_id]=set()
                for binding in bindings:
                    if not isinstance(binding,dict) or set(binding)!={'snapshot_id','destination_node_id'}:raise ValueError('Supply destinations need snapshot_id and destination_node_id')
                    snapshot=self._ref(binding['snapshot_id'],'material_flow_snapshot');parents.append(snapshot['id'])
                    if snapshot['payload'].get('grade_id')!=grade_id:raise ValueError('Supply destination network must bind the exact supplied grade')
                    destination=_text(binding['destination_node_id'],'Supply destination')
                    if destination not in {n['id'] for n in snapshot['payload']['nodes']}:raise ValueError('Supply destination is absent from its network')
                    pair=(snapshot['id'],destination)
                    if pair in destinations[grade_id]:raise ValueError('Duplicate network/destination binding')
                    destinations[grade_id].add(pair)
        if required and (expected is None or not destinations):
            raise ValueError('The supply gate requires supply_required_rate and explicit supply_destinations per supplied grade')
        return expected,destinations,list(dict.fromkeys(parents))

    def _supply_contexts(self,data,definition_ids,purpose):
        policy=data.get('supply_policy','observe')
        if policy not in {'observe','require_declared_capacity'}:
            raise ValueError('supply_policy must be observe or require_declared_capacity')
        identities=_ids(data.get('supply_assessment_ids',[]),'supply_assessment_ids')
        expected,destinations,requirement_parents=self._supply_requirements(data,policy=='require_declared_capacity')
        require_use(self.ledger,identities+requirement_parents,purpose)
        reference=data.get('supply_reference_date');age=data.get('max_supply_age_days')
        if policy=='require_declared_capacity' or reference is not None or age is not None:
            if not isinstance(reference,str):raise ValueError('An explicit supply_reference_date is required')
            reference_date=date.fromisoformat(reference)
            if reference_date.isoformat()!=reference or isinstance(age,bool) or not isinstance(age,int) or not 0<=age<=36500:
                raise ValueError('Supply reference date and a nonnegative max_supply_age_days are required')
        else:reference_date=None
        result={}
        for identity in identities:
            assessment=self._ref(identity,'material_supply_assessment')['payload'];key=assessment.get('definition_id')
            if key not in definition_ids or key in result:raise ValueError('Bind one supply assessment per candidate, using its exact material definition')
            if expected is not None and supply_rate(assessment['total_supplied_rate'],'Assessed input rate')!=expected:
                raise ValueError('Supply assessment input rate differs from the frozen campaign supply_required_rate')
            components=deepcopy(assessment['components']);stale=None
            coverage=assessment['coverage_status']
            if reference_date is not None or destinations:
                stale=not components if reference_date is not None else None
                for component in components:
                    options=component.get('options',[])
                    if destinations:
                        if policy=='require_declared_capacity' and component['grade_id'] not in destinations:raise ValueError('Missing campaign destination binding for a supplied ingredient grade')
                        options=[option for option in options if (option.get('snapshot_id'),option.get('destination_node_id')) in destinations.get(component['grade_id'],set())]
                    component['destination_bound']=bool(options) if destinations else None
                    eligible=[option for option in options if option.get('declared_rate') is not None and (reference_date is None or option.get('snapshot_as_of') is not None and 0<=(reference_date-date.fromisoformat(option['snapshot_as_of'])).days<=age)]
                    best=max(eligible,key=lambda option:option['declared_rate']['value']) if eligible else None
                    if best is None:
                        if reference_date is not None and options:stale=True
                        component.update(status='unresolved',evaluation_id=None,best_declared_rate=None,snapshot_as_of=None,snapshot_id=None,destination_node_id=None)
                    else:
                        exact=component.get('required_rate_exact')
                        required=Fraction(int(exact['numerator']),int(exact['denominator'])) if exact else Fraction(str(component['required_rate']['value']))
                        enough=Fraction(str(best['declared_rate']['value']))>=required
                        component.update(status='sufficient_declared_capacity' if enough else 'shortfall',evaluation_id=best['evaluation_id'],best_declared_rate=best['declared_rate'],snapshot_as_of=best['snapshot_as_of'],snapshot_id=best['snapshot_id'],destination_node_id=best['destination_node_id'])
                coverage='unresolved' if assessment.get('unresolved') or not components or any(c['status']=='unresolved' for c in components) else ('shortfall' if any(c['status']=='shortfall' for c in components) else 'sufficient_declared_capacity')
            result[key]={'assessment_id':identity,'coverage_status':coverage,'assessment_coverage_status':assessment['coverage_status'],'components':components,
                         'total_supplied_rate':assessment['total_supplied_rate'],'stale':stale,'qualification_status':assessment['qualification_status'],
                         'joint_resource_feasibility_established':False,'production_authorized':False}
        if policy=='require_declared_capacity' and set(result)!=set(definition_ids):
            raise ValueError('The supply gate requires one retained assessment for every candidate')
        return result

    def _compile(self, data):
        spec = self._ref(data.get('spec_id'), 'discovery_spec'); source = spec['payload']
        purpose = data.get('purpose', 'research'); require_use(self.ledger, [spec['id']], purpose)
        diagnostics = []; passes = []; tables = {}; parents = [spec['id']]; dataset = None; parameters = None
        def diagnostic(stage, field, message):
            diagnostics.append({'pass':stage, 'field':field, 'code':'unresolved_dependency', 'message':message})
        def stage(name, action):
            before = len(diagnostics)
            try:
                action()
            except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
                diagnostic(name, name, str(exc))
            passes.append({'name':name, 'status':'blocked' if len(diagnostics)>before else 'passed'})
        def resolve():
            for message in source.get('unresolved', []):
                diagnostic('resolve', 'unresolved', str(message))
            self._ref(source.get('feature_schema_id'), 'feature_schema')
            for key in ('training_definition_ids', 'candidate_definition_ids'):
                for identity in _ids(source.get(key), key, True):
                    definition = self._ref(identity, 'material_definition')
                    if definition['payload']['family'] != source['family']:
                        diagnostic('resolve', key, 'Material family differs from the research family')
            if source.get('procedure_id'):
                procedure = self._ref(source['procedure_id'], 'procedure_revision')
                if set(procedure['payload']['required_capabilities'])-{'manual_operator'}:
                    diagnostic('resolve', 'procedure_id', 'Preparation procedure needs an unbound physical capability')
        stage('resolve', resolve)
        targets = None
        def quantity_check():
            nonlocal targets
            targets = _targets(source.get('targets'))
        stage('quantities_and_methods', quantity_check)
        def chemistry():
            constraints = _object(source.get('chemistry_constraints', {}), 'chemistry_constraints')
            if set(constraints)-{'hydride_to_vinyl'}:
                raise ValueError('Unsupported chemistry constraint; it cannot be silently relaxed')
            if 'hydride_to_vinyl' in constraints:
                if source['family'] != 'silicone.addition_cure':
                    raise ValueError('Hydride/vinyl constraint requires the addition-cure silicone profile')
                bounds = _object(constraints['hydride_to_vinyl'], 'hydride_to_vinyl')
                lo=_number(bounds.get('min'), 'H:V minimum', minimum=0); hi=_number(bounds.get('max'), 'H:V maximum', minimum=0)
                if lo>hi:
                    raise ValueError('H:V minimum exceeds maximum')
                for key in dict.fromkeys(source.get('training_definition_ids', [])+source.get('candidate_definition_ids', [])):
                    definition=self._ref(key,'material_definition')['payload']
                    formulation=self._ref(definition.get('formulation_id'),'formulation_revision')['payload']['accounting']
                    value=formulation.get('hydride_to_vinyl_ratio')
                    if value is None:
                        diagnostic('chemistry', key, 'Functional-group concentrations/bases are unresolved; H:V ratio is undefined')
                    elif not lo<=value<=hi:
                        diagnostic('chemistry', key, 'Declared H:V chemistry constraint failed')
        stage('chemistry', chemistry)
        def transform():
            for role in ('training', 'candidate'):
                response=self.service.materials.operate('transform_materials',{'schema_id':source['feature_schema_id'], 'definition_ids':source[role+'_definition_ids'], 'purpose':purpose})
                tables[role]=response['record']; parents.append(response['record']['id'])
                if response['result']['status']!='ready':
                    for row in response['result']['rows']:
                        if not row['complete']:
                            diagnostic('feature_transformation', row['definition_id'], str(row['diagnostics']))
        if not any(p['status']=='blocked' for p in passes if p['name']=='resolve'):
            stage('feature_transformation', transform)
        else:
            passes.append({'name':'feature_transformation','status':'blocked_by_dependency'})
        def evidence():
            nonlocal dataset
            if 'training' not in tables or targets is None:
                raise ValueError('Resolve feature and target dependencies before dataset compilation')
            dataset,_=self._dataset({'feature_table_id':tables['training']['id'], 'rows':source.get('rows'),
                                    'targets':targets, 'holdout_group_ids':source.get('holdout_group_ids'),
                                    'grouping_unit':source.get('grouping_unit'), 'fidelity':source.get('fidelity'), 'spec_id':spec['id'], 'purpose':purpose})
        stage('evidence_and_groups', evidence)
        def binding():
            nonlocal parameters
            if dataset is None:
                raise ValueError('A valid evidence dataset is required before model binding')
            parameters=self._hyperparameters(dataset, source.get('hyperparameters'))
            required={'build_material_dataset','fit_material_model','rank_material_candidates'}
            if not required<=self.service.operation_names():
                raise ValueError('Material discovery operations are not registered')
        stage('model_binding', binding)
        nodes = []
        def lower():
            if dataset is None or parameters is None or 'candidate' not in tables:
                raise ValueError('Resolve material, evidence and model dependencies before lowering')
            budget=_number(source.get('budget'), 'budget', minimum=0)
            cost_unit=_text(source.get('cost_unit'), 'cost_unit')
            max_count=source.get('max_count')
            if isinstance(max_count,bool) or not isinstance(max_count,int) or not 1<=max_count<=16:
                raise ValueError('max_count must be 1–16')
            if source.get('policy') not in {'target_probability','information_gain'}:
                raise ValueError('Choose a supported acquisition policy explicitly')
            costs=_object(source.get('costs'),'Candidate costs')
            if set(costs)!=set(source['candidate_definition_ids']):
                raise ValueError('Bind one cost to each candidate definition')
            for cost in costs.values():
                _number(cost,'Candidate cost',positive=True)
            if not isinstance(source.get('allow_exploration',False),bool):
                raise ValueError('allow_exploration must be boolean')
            _number(source.get('minimum_distance',0),'minimum_distance',minimum=0)
            pending_ids=_ids(source.get('pending_definition_ids',[]),'pending_definition_ids')
            for key in pending_ids:
                require_use(self.ledger,[self._ref(key,'material_definition')['id']],purpose)
            if pending_ids:
                pending_table=self.service.materials.operate('transform_materials',{'schema_id':source['feature_schema_id'],'definition_ids':pending_ids,'purpose':purpose})['record']
                parents.append(pending_table['id'])
                if pending_table['payload']['status']!='ready':
                    raise ValueError('Pending experiments need resolved features before lowering')
            constraints=self._constraints(source.get('feature_constraints',[]), dataset['features'])
            self._supply_contexts(source,source['candidate_definition_ids'],purpose)
            parents.extend(source.get('supply_assessment_ids',[]))
            nodes.extend([
                {'id':'dataset','operation':'build_material_dataset','input':{'feature_table_id':tables['training']['id'],'targets':targets,
                  'rows':source['rows'],'holdout_group_ids':source['holdout_group_ids'],'grouping_unit':source['grouping_unit'],
                  'fidelity':source['fidelity'],'spec_id':spec['id'],'purpose':purpose}},
                {'id':'model','operation':'fit_material_model','input':{'hyperparameters':source['hyperparameters'],'purpose':purpose},
                 'depends_on':['dataset'],'bindings':{'dataset_id':{'node':'dataset','path':['record','id']}}},
                {'id':'acquisition','operation':'rank_material_candidates','input':{'feature_table_id':tables['candidate']['id'],
                  'costs':costs,'budget':budget,'cost_unit':cost_unit,'max_count':max_count,'policy':source['policy'],
                  'allow_exploration':source.get('allow_exploration',False),'minimum_distance':source.get('minimum_distance',0),
                  'pending_definition_ids':source.get('pending_definition_ids',[]),'feature_constraints':constraints,'purpose':purpose},
                 'depends_on':['model'],'bindings':{'model_id':{'node':'model','path':['record','id']}}}])
            nodes[-1]['input'].update({key:source[key] for key in SUPPLY_FIELDS if key in source})
            if source.get('procedure_id'):
                nodes.append({'id':'manual_protocol','operation':'compile_lab_protocol','input':{'procedure_id':source['procedure_id'],'available_capabilities':['manual_operator']}})
        stage('lower_workflow', lower)
        result={'schema':'polyforge.discovery_ir/0.1','revision':REVISION,'name':source['name'],'spec_id':spec['id'],
                'source_digest':digest(source),'family':source['family'],'passes':passes,'diagnostics':diagnostics,
                'status':'blocked' if diagnostics else 'ready','feature_tables':{key:value['id'] for key,value in tables.items()},
                'targets':targets,'nodes':nodes if not diagnostics else [],
                'capability_snapshot':{'model':'ARD squared-exponential Gaussian process','numpy_version':np.__version__,
                                       'input_transformer':'polyforge.materials','operations':sorted(self.service.operation_names())},
                'nature':derived_nature(self.ledger,parents),'qualification':'NOT_QUALIFIED',
                'physical_execution_authorized':False,'machine_write_enabled':False,
                'physical_procedure_status':'manual_review_only' if source.get('procedure_id') else 'unbound',
                'interpretation':'Executable computational research, distinct from chemical synthesis feasibility and physical qualification.'}
        passes.append({'name':'seal','status':'passed'})
        rights=[set(self.ledger.get(key)['payload']['permitted_uses']) for key in dict.fromkeys(parents) if 'permitted_uses' in self.ledger.get(key)['payload']]
        if rights:
            result['permitted_uses']=sorted(set.intersection(*rights))
        result['seal_digest']=digest(result)
        with self.ledger.transaction():
            ir=self.ledger.append('discovery_ir',result,list(dict.fromkeys(parents)))
            workflow=None
            if result['status']=='ready':
                workflow=Workflows.compile_plan(self.service,{'name':source['name']+' · material research','nodes':nodes},[ir['id']])
            compilation=dict(result,ir_id=ir['id'],workflow_plan_id=workflow['id'] if workflow else None)
            return self._retain('discovery_compilation',compilation,[ir['id']]+([workflow['id']] if workflow else []))

    def _advance(self, data):
        old=self._ref(data.get('spec_id'),'discovery_spec');decision=self._ref(data.get('decision_id'),'discovery_decision')
        if decision['payload'].get('spec_id')!=old['id']:
            raise ValueError('Decision belongs to a different research specification')
        for key in ('actor','reason'):
            _text(data.get(key),key)
        rows=data.get('new_rows')
        if not isinstance(rows,list) or not rows:
            raise ValueError('New observed evidence rows are required')
        selected={r['definition_id'] for r in decision['payload']['selected']}
        existing_groups={r['group_id'] for r in old['payload']['rows']}
        for row in rows:
            if row.get('definition_id') not in selected:
                raise ValueError('New evidence must concern an explicitly selected candidate')
            if row.get('group_id') in existing_groups:
                raise ValueError('New evidence must use a fresh group outside all training and inspected holdout groups')
            for identity in _object(row.get('observations'),'New observation bindings').values():
                if self.ledger.get(identity)['sequence']<=decision['sequence']:
                    raise ValueError('New evidence must have been retained after the selection decision')
        purpose=data.get('purpose','research');require_use(self.ledger,[old['id'],decision['id']],purpose)
        revised=deepcopy(old['payload'])
        completed={r['definition_id'] for r in rows}
        revised['training_definition_ids']=list(dict.fromkeys(revised['training_definition_ids']+[r['definition_id'] for r in rows]))
        revised['candidate_definition_ids']=[key for key in revised['candidate_definition_ids'] if key not in completed]
        revised['supply_assessment_ids']=[key for key in revised.get('supply_assessment_ids',[]) if self._ref(key,'material_supply_assessment')['payload']['definition_id'] not in completed]
        revised['costs']={key:value for key,value in revised['costs'].items() if key not in completed}
        revised['pending_definition_ids']=list(dict.fromkeys(key for key in revised.get('pending_definition_ids',[])+list(selected) if key not in completed))
        revised['rows']+=deepcopy(rows)
        revised['budget']=_number(data.get('next_budget'),'Explicit next-round budget',minimum=0)
        table=self.service.materials.operate('transform_materials',{'schema_id':revised['feature_schema_id'],'definition_ids':revised['training_definition_ids'],'purpose':purpose})['record']
        # Validate every old/new label and preserve the originally held-out groups.
        self._dataset({'feature_table_id':table['id'],'rows':revised['rows'],'targets':revised['targets'],
                       'holdout_group_ids':revised['holdout_group_ids'],'grouping_unit':revised['grouping_unit'],
                       'fidelity':revised['fidelity'],'purpose':purpose})
        for key in ('schema','status','revision','input_digest','qualification','nature','physical_execution_authorized'):
            revised.pop(key,None)
        revised.update(name=old['payload']['name']+' · evidence update',supersedes=old['id'],
                       previous_decision_id=decision['id'],revision_actor=data['actor'],revision_reason=data['reason'],
                       validation_status='Prior holdout diagnostics have been inspected; this is not untouched confirmation.')
        parents=[old['id'],decision['id'],table['id']]+[key for row in rows for key in row['observations'].values()]
        record=self.record('discovery_spec',revised,parents)
        return {'result':record['payload'],'record':record}

    def _retain(self, kind, payload, parents):
        record=self.ledger.append(kind,payload,list(dict.fromkeys(parents)))
        return {'result':record['payload'],'record':record}

    def state(self):
        kinds=('material_definition','feature_schema','material_feature_table','discovery_spec','discovery_ir',
               'discovery_compilation','material_dataset','material_model','discovery_decision')
        records=self.ledger.list()
        return {'schema':'polyforge.discovery_workspace/0.1','revision':REVISION,
                'collections':{kind:[r for r in records if r['kind']==kind] for kind in kinds},
                'qualification':'NOT_QUALIFIED','physical_execution_authorized':False}

    def operate(self, operation, data):
        data=deepcopy(_object(data,'Discovery operation input'));canonical(data)
        fields={
            'compile_material_research':{'spec_id','purpose'},
            'build_material_dataset':{'feature_table_id','targets','rows','holdout_group_ids','grouping_unit','fidelity','spec_id','purpose'},
            'fit_material_model':{'dataset_id','hyperparameters','purpose'},
            'rank_material_candidates':{'model_id','feature_table_id','costs','budget','cost_unit','max_count','policy','allow_exploration','minimum_distance','pending_definition_ids','feature_constraints','purpose'} | SUPPLY_FIELDS,
            'advance_material_research':{'spec_id','decision_id','new_rows','actor','reason','next_budget','purpose'}}
        if operation not in fields or set(data)-fields[operation]:
            raise ValueError('Unsupported discovery operation or input fields')
        if operation=='compile_material_research':
            return self._compile(data)
        if operation=='build_material_dataset':
            payload,parents=self._dataset(data)
            return self._retain('material_dataset',payload,parents)
        if operation=='fit_material_model':
            return self._fit(data)
        if operation=='rank_material_candidates':
            return self._rank(data)
        if operation=='advance_material_research':
            with self.ledger.transaction():
                return self._advance(data)
        raise ValueError('Unsupported discovery operation')
