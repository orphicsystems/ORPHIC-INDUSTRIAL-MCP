"""POLYFORGE process learning and advisory changes, using retained observations.

The first model is deliberately transparent univariate ordinary least squares.
It is a scoped research model, not a release decision or a machine-write adapter.
"""
from __future__ import annotations

from copy import deepcopy
import math
import sqlite3

from .ledger import digest
from .science import convert_process_quantity as convert_quantity

KINDS = frozenset({'dataset_snapshot', 'adjustment_envelope', 'change_disposition'})
OPERATIONS = frozenset({'fit_process_model', 'recommend_adjustment'})
REVISION = 'polyforge.process_learning/0.1'
QUALIFICATION = 'NOT_QUALIFIED'


def _object(value, field):
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be an object')
    return value


def _text(data, field):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be nonempty text')
    return value


def _number(value, field, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{field} must be a finite number')
    if minimum is not None and value < minimum:
        raise ValueError(f'{field} must be at least {minimum}')
    return float(value)


def _qualification(nature):
    return 'NOT_QUALIFIED_SYNTHETIC_ONLY' if nature == 'synthetic' else QUALIFICATION


class Learning:
    """Versioned datasets, a small process surrogate and bounded advice."""

    def __init__(self, ledger):
        self.ledger = ledger
        # Enforce one immutable disposition per proposal across server threads
        # and process restarts, rather than relying on a check-then-write race.
        with ledger.connect() as db:
            db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS learning_disposition_once
                          ON records(json_extract(payload, '$.proposal_id'))
                          WHERE kind = 'change_disposition' ''')

    def _ref(self, key, kind):
        if not isinstance(key, str) or not key:
            raise ValueError(f'{kind} record ID required')
        record = self.ledger.get(key)
        if record['kind'] != kind:
            raise ValueError(f'{key} must reference a {kind} record')
        return record

    def _domain(self, order):
        data = _object(order['payload'], 'work_order')
        part = self._ref(data.get('part_id'), 'part')
        lot = self._ref(data.get('lot_id'), 'lot')
        grade_id = lot['payload'].get('grade_id')
        self._ref(grade_id, 'grade')
        if part['payload'].get('grade_id') != grade_id:
            raise ValueError('Work-order lot and part grades differ')
        return {key: data.get(key) for key in
                ('machine_id', 'tool_id', 'part_id', 'recipe_id', 'assembly_id')} | {'grade_id': grade_id}

    def _nature(self, payload):
        nature = payload.get('nature')
        if nature not in ('physical', 'synthetic'):
            raise ValueError('Learning evidence nature must be physical or synthetic')
        return nature

    def _recipe_parameter(self, order, parameter, unit):
        recipe = self._ref(order['payload'].get('recipe_id'), 'recipe')
        values = _object(recipe['payload'].get('parameters'), 'recipe parameters')
        entry = _object(values.get(parameter), f'recipe parameter {parameter}')
        value = _number(entry.get('value'), 'recipe parameter value')
        actual_unit = _text(entry, 'unit')
        return convert_quantity(value, actual_unit, unit)

    def record(self, kind, data, parents=None):
        data = deepcopy(_object(data, 'record data'))
        if parents is not None and (not isinstance(parents, list) or
                                    any(not isinstance(key, str) for key in parents)):
            raise ValueError('parents must be a list of record IDs')
        lineage = list(parents or [])
        if kind == 'dataset_snapshot':
            payload, required_parents = self._dataset(data)
        elif kind == 'adjustment_envelope':
            payload, required_parents = self._envelope(data)
        elif kind == 'change_disposition':
            payload, required_parents = self._disposition(data)
        else:
            raise ValueError('Unsupported learning record kind')
        lineage.extend(required_parents)
        try:
            return self.ledger.append(kind, payload, list(dict.fromkeys(lineage)))
        except sqlite3.IntegrityError as exc:
            if kind == 'change_disposition':
                raise ValueError('Proposal already has a disposition; create a new proposal for another decision') from exc
            raise

    def _dataset(self, data):
        for field in ('name', 'feature', 'feature_unit', 'property', 'unit'):
            _text(data, field)
        ids = data.get('inspection_ids')
        holdout = data.get('holdout_lot_ids')
        if (not isinstance(ids, list) or not 4 <= len(ids) <= 10000 or
                any(not isinstance(key, str) for key in ids) or len(set(ids)) != len(ids)):
            raise ValueError('inspection_ids must contain 4–10000 distinct inspection IDs')
        if (not isinstance(holdout, list) or not holdout or
                any(not isinstance(key, str) for key in holdout) or len(set(holdout)) != len(holdout)):
            raise ValueError('holdout_lot_ids must be a nonempty list of distinct lot IDs')
        for lot_id in holdout:
            self._ref(lot_id, 'lot')
        holdout_set = set(holdout)
        rows = []
        seen_cycles = set()
        nature = None
        domain = None
        method = None
        lineage = list(ids)
        for inspection_id in ids:
            inspection = self._ref(inspection_id, 'inspection')
            observation = inspection['payload']
            cycle = self._ref(observation.get('cycle_id'), 'cycle')
            if cycle['id'] in seen_cycles:
                raise ValueError('Select at most one inspection per cycle; repeated readings are not independent cycles')
            seen_cycles.add(cycle['id'])
            cycle_data = cycle['payload']
            if cycle_data.get('status') != 'completed':
                raise ValueError('Learning dataset requires completed cycles')
            if observation.get('qualifier', '=') != '=':
                raise ValueError('Censored inspections are not scalar training labels')
            if observation.get('property') != data['property']:
                raise ValueError('Inspection property does not match the dataset')
            current_method = _text(observation, 'method_revision')
            if method is not None and current_method != method:
                raise ValueError('Dataset cannot mix inspection method revisions')
            method = current_method
            order = self._ref(cycle_data.get('work_order_id'), 'work_order')
            current_nature = self._nature(observation)
            if self._nature(cycle_data) != current_nature or self._nature(order['payload']) != current_nature:
                raise ValueError('Inspection, cycle and work-order evidence origins differ')
            if nature is not None and nature != current_nature:
                raise ValueError('Dataset cannot mix physical and synthetic evidence')
            nature = current_nature
            current_domain = self._domain(order)
            if domain is not None and domain != current_domain:
                raise ValueError('Dataset requires one machine/tool/part/recipe/grade/assembly domain')
            domain = current_domain
            actuals = _object(cycle_data.get('actuals'), 'cycle actuals')
            feature = _object(actuals.get(data['feature']), 'cycle feature')
            x = convert_quantity(_number(feature.get('value'), 'feature value'),
                                 _text(feature, 'unit'), data['feature_unit'])
            y = convert_quantity(_number(observation.get('value'), 'inspection value'),
                                 _text(observation, 'unit'), data['unit'])
            uncertainty = convert_quantity(_number(observation.get('uncertainty'), 'inspection uncertainty', 0),
                                           observation.get('uncertainty_unit', observation['unit']), data['unit'], interval=True)
            lot_id = order['payload']['lot_id']
            rows.append({'inspection_id': inspection_id, 'cycle_id': cycle['id'],
                         'work_order_id': order['id'], 'lot_id': lot_id,
                         'x': x, 'y': y, 'uncertainty': uncertainty,
                         'split': 'holdout' if lot_id in holdout_set else 'train'})
        represented_holdout = {row['lot_id'] for row in rows if row['split'] == 'holdout'}
        if represented_holdout != holdout_set:
            raise ValueError('Every holdout lot must have selected observations')
        training = [row for row in rows if row['split'] == 'train']
        held = [row for row in rows if row['split'] == 'holdout']
        if len(training) < 3 or not held:
            raise ValueError('Need at least three calibration cycles and one held-out cycle in another lot')
        if len({row['x'] for row in training}) < 2:
            raise ValueError('Calibration feature must vary')
        payload = {key: data[key] for key in ('name', 'feature', 'feature_unit', 'property', 'unit')}
        payload.update({'schema': 'polyforge.dataset/0.1', 'revision': REVISION,
                        'inspection_ids': list(ids), 'holdout_lot_ids': list(holdout),
                        'rows': rows, 'domain': domain, 'method_revision': method, 'nature': nature,
                        'counts': {'train': len(training), 'holdout': len(held),
                                   'train_lots': len({row['lot_id'] for row in training}),
                                   'holdout_lots': len(represented_holdout)},
                        'split_policy': 'Whole supplied lots are held out; one inspection per completed cycle.',
                        'qualification': _qualification(nature), 'input_snapshot': deepcopy(data),
                        'input_digest': digest(data)})
        return payload, lineage

    def _envelope(self, data):
        for field in ('name', 'parameter', 'unit'):
            _text(data, field)
        order = self._ref(data.get('work_order_id'), 'work_order')
        minimum = _number(data.get('min'), 'min')
        maximum = _number(data.get('max'), 'max')
        step = _number(data.get('max_step'), 'max_step', 0)
        if minimum >= maximum or step == 0:
            raise ValueError('Envelope needs min < max and positive max_step')
        baseline = self._recipe_parameter(order, data['parameter'], data['unit'])
        if not minimum <= baseline <= maximum:
            raise ValueError('Current recipe value lies outside the envelope')
        payload = {key: data[key] for key in ('name', 'work_order_id', 'parameter', 'unit')}
        payload.update({'min': minimum, 'max': maximum, 'max_step': step,
                        'baseline_value': baseline, 'recipe_id': order['payload']['recipe_id'],
                        'nature': self._nature(order['payload']), 'domain': self._domain(order),
                        'advisory_only': True, 'machine_write_enabled': False,
                        'revision': REVISION, 'input_digest': digest(data)})
        return payload, [order['id'], order['payload']['recipe_id']]

    def _disposition(self, data):
        proposal = self._ref(data.get('proposal_id'), 'change_proposal')
        for field in ('actor', 'reason'):
            _text(data, field)
        decision = data.get('decision')
        if decision not in ('accepted', 'rejected'):
            raise ValueError('Disposition decision must be accepted or rejected')
        if decision == 'accepted' and proposal['payload'].get('status') != 'proposed':
            raise ValueError('A blocked proposal cannot be accepted')
        if any(record['payload'].get('proposal_id') == proposal['id']
               for record in self.ledger.list('change_disposition')):
            raise ValueError('Proposal already has a disposition')
        payload = {key: data[key] for key in ('proposal_id', 'decision', 'actor', 'reason')}
        payload.update({'advisory_only': True, 'machine_write_enabled': False,
                        'nature': proposal['payload']['nature'], 'revision': REVISION,
                        'qualification': proposal['payload']['qualification']})
        return payload, [proposal['id']]

    def operate(self, operation, data):
        data = deepcopy(_object(data, 'operation input'))
        if operation == 'fit_process_model':
            result, parents = self._fit(data)
            kind = 'process_model'
        elif operation == 'recommend_adjustment':
            result, parents = self._recommend(data)
            kind = 'change_proposal'
        else:
            raise ValueError('Unsupported learning operation')
        record = self.ledger.append(kind, result, parents)
        return {'result': record['payload'], 'record': record}

    def _fit(self, data):
        dataset = self._ref(data.get('dataset_id'), 'dataset_snapshot')
        snapshot = dataset['payload']
        rows = snapshot['rows']
        training = [row for row in rows if row['split'] == 'train']
        held = [row for row in rows if row['split'] == 'holdout']
        n = len(training)
        x_mean = math.fsum(row['x'] for row in training) / n
        y_mean = math.fsum(row['y'] for row in training) / n
        sxx = math.fsum((row['x'] - x_mean) ** 2 for row in training)
        if sxx <= 0:
            raise ValueError('Calibration feature must vary')
        slope = math.fsum((row['x'] - x_mean) * (row['y'] - y_mean) for row in training) / sxx
        intercept = y_mean - slope * x_mean
        squared_error = math.fsum((row['y'] - (intercept + slope * row['x'])) ** 2 for row in training)
        residual_std = math.sqrt(squared_error / (n - 2))
        predictions = []
        for row in held:
            predicted = intercept + slope * row['x']
            predictions.append({'inspection_id': row['inspection_id'], 'cycle_id': row['cycle_id'],
                                'lot_id': row['lot_id'], 'x': row['x'], 'actual': row['y'],
                                'predicted': predicted, 'residual': row['y'] - predicted})
        rmse = math.sqrt(math.fsum(row['residual'] ** 2 for row in predictions) / len(predictions))
        bias = math.fsum(row['residual'] for row in predictions) / len(predictions)
        for value in (slope, intercept, residual_std, rmse, bias):
            _number(value, 'fitted statistic')
        domain = dict(snapshot['domain'], x_min=min(row['x'] for row in training),
                      x_max=max(row['x'] for row in training))
        result = {'schema': 'polyforge.process_model/0.1', 'algorithm_revision': REVISION,
                  'model_type': 'univariate_ordinary_least_squares', 'dataset_id': dataset['id'],
                  'name': snapshot['name'] + ' · linear process model', 'status': 'fitted',
                  'feature': snapshot['feature'], 'feature_unit': snapshot['feature_unit'],
                  'property': snapshot['property'], 'unit': snapshot['unit'],
                  'method_revision': snapshot['method_revision'],
                  'coefficients': {'intercept': intercept, 'slope': slope},
                  'residual_std': residual_std,
                  'training': {'count': n, 'x_mean': x_mean, 'sxx': sxx,
                               'rmse': math.sqrt(squared_error / n),
                               'lots': snapshot['counts']['train_lots']},
                  'holdout': {'count': len(predictions), 'rmse': rmse, 'bias': bias,
                              'lots': snapshot['counts']['holdout_lots'], 'predictions': predictions},
                  'domain': domain, 'nature': snapshot['nature'],
                  'qualification': _qualification(snapshot['nature']),
                  'limitations': ['Unweighted linear association; no causal identification.',
                                  'No multivariate process model or automatic machine control.',
                                  'Residual predictive uncertainty assumes independent, constant-variance errors; coverage is not established.',
                                  'Held-out lot metrics are descriptive and do not grant product qualification.'],
                  'input_digest': digest({'dataset_id': dataset['id'], 'dataset_hash': dataset['hash']})}
        return result, [dataset['id']]

    def _recommend(self, data):
        model_record = self._ref(data.get('model_id'), 'process_model')
        order = self._ref(data.get('work_order_id'), 'work_order')
        envelope_record = self._ref(data.get('envelope_id'), 'adjustment_envelope')
        model = model_record['payload']
        envelope = envelope_record['payload']
        target = _number(data.get('target_value'), 'target_value')
        target_unit = _text(data, 'target_unit')
        normalized_target = convert_quantity(target, target_unit, model['unit'])
        baseline = self._recipe_parameter(order, model['feature'], model['feature_unit'])
        reasons = []
        domain = self._domain(order)
        if any(model['domain'].get(key) != value for key, value in domain.items()):
            reasons.append('Work order lies outside the model machine/tool/part/recipe/grade/assembly domain')
        if self._nature(order['payload']) != model['nature']:
            reasons.append('Model and work-order evidence origins differ')
        if envelope['work_order_id'] != order['id']:
            reasons.append('Envelope belongs to another work order')
        if envelope['parameter'] != model['feature']:
            reasons.append('Envelope parameter differs from the model feature')
        try:
            envelope_min = convert_quantity(envelope['min'], envelope['unit'], model['feature_unit'])
            envelope_max = convert_quantity(envelope['max'], envelope['unit'], model['feature_unit'])
            envelope_step = convert_quantity(envelope['max_step'], envelope['unit'], model['feature_unit'], interval=True)
        except ValueError:
            reasons.append('Envelope units are incompatible with model feature')
            envelope_min = envelope_max = envelope_step = None
        if not model['domain']['x_min'] <= baseline <= model['domain']['x_max']:
            reasons.append('Current recipe value lies outside the observed calibration domain')
        slope = model['coefficients']['slope']
        proposed = predicted = prediction_std = None
        if abs(slope) <= 1e-12:
            reasons.append('Model slope is too small to invert reliably')
        else:
            proposed = (normalized_target - model['coefficients']['intercept']) / slope
            if not math.isfinite(proposed):
                reasons.append('Target inversion produced a nonfinite parameter')
                proposed = None
            else:
                if not model['domain']['x_min'] <= proposed <= model['domain']['x_max']:
                    reasons.append('Suggested parameter lies outside the observed calibration domain')
                if envelope_min is not None and not envelope_min <= proposed <= envelope_max:
                    reasons.append('Suggested parameter lies outside the adjustment envelope')
                if envelope_step is not None and abs(proposed - baseline) > envelope_step + 1e-12:
                    reasons.append('Suggested parameter exceeds the maximum allowed step')
                predicted = model['coefficients']['intercept'] + slope * proposed
                training = model['training']
                prediction_std = model['residual_std'] * math.sqrt(
                    1 + 1 / training['count'] + (proposed - training['x_mean']) ** 2 / training['sxx'])
        result = {'schema': 'polyforge.change_proposal/0.1', 'revision': REVISION,
                  'model_id': model_record['id'], 'work_order_id': order['id'],
                  'envelope_id': envelope_record['id'], 'recipe_id': order['payload']['recipe_id'],
                  'status': 'blocked' if reasons else 'proposed', 'reasons': reasons,
                  'parameter': model['feature'], 'parameter_unit': model['feature_unit'],
                  'baseline_value': baseline, 'proposed_value': proposed,
                  'predicted_value': predicted, 'prediction_std': prediction_std,
                  'prediction_unit': model['unit'], 'target_value': target, 'target_unit': target_unit,
                  'nature': model['nature'], 'advisory_only': True, 'machine_write_enabled': False,
                  'qualification': _qualification(model['nature']),
                  'uncertainty_policy': 'Residual-based predictive standard deviation; uncalibrated coverage.',
                  'input_snapshot': deepcopy(data), 'input_digest': digest(data)}
        return result, [model_record['id'], order['id'], envelope_record['id']]

    def state(self):
        return {'datasets': len(self.ledger.list('dataset_snapshot')),
                'models': len(self.ledger.list('process_model')),
                'proposals': len(self.ledger.list('change_proposal')),
                'dispositions': len(self.ledger.list('change_disposition')),
                'machine_write_enabled': False}
