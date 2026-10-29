"""Bounded inverse design and source-linked pilot preparation.

Optimization searches a supplied numeric surrogate. It does not invent chemistry,
authenticate a laboratory, release procurement, or create measured observations.
"""
from copy import deepcopy
from fractions import Fraction
import csv
import hashlib
import io
import math
from pathlib import Path
import re

import numpy as np

from .discovery_models import predict_gp
from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset({'inverse_design_plan', 'material_pilot_plan'})
OPERATIONS = frozenset({'optimize_material_design', 'verify_material_design', 'compile_material_pilot'})
REVISION = 'polyforge.material_optimization/0.1'
FLAGS = {'physical_qualification_established': False, 'source_authenticity_established': False,
         'machine_write_enabled': False, 'motion_authorized': False,
         'physical_execution_authorized': False, 'production_authorized': False,
         'procurement_authorized': False, 'external_message_sent': False,
         'laboratory_capability_established': False}
MAX_EVALUATIONS = 1024
_ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z')
PROCESSES = frozenset({'injection_moulding', 'extrusion_blow_moulding',
                       'injection_stretch_blow_moulding', 'lsr_moulding'})


def _object(value, name, fields=None):
    if not isinstance(value, dict) or fields is not None and set(value) != set(fields):
        raise ValueError(name + ' requires exactly its declared object fields')
    return value


def _text(value, name, nullable=False, limit=400):
    if nullable and value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(name + ' requires bounded nonblank text')
    return value


def _number(value, name, nullable=False, minimum=None):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e100
    except OverflowError:
        valid = False
    if not valid or minimum is not None and value < minimum:
        raise ValueError(name + ' requires finite bounded nonboolean numeric data')
    return float(value)


def _integer(value, name, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(name + ' exceeds its integer budget')
    return value


def _array(value, name, lower, upper):
    if not isinstance(value, list) or not lower <= len(value) <= upper:
        raise ValueError(name + ' exceeds its array budget')
    return value


def _ids(value, name, lower=0, upper=64):
    _array(value, name, lower, upper)
    for item in value:
        _text(item, name)
    if len(set(value)) != len(value):
        raise ValueError(name + ' requires distinct IDs')
    return value[:]


def _local(value, name):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(name + ' requires a bounded ASCII local identifier')
    return value


def _missing(value):
    if isinstance(value, (dict, list)):
        return not value or any(_missing(v) for v in (value.values() if isinstance(value, dict) else value))
    return value is None


def _bounded(value):
    try:
        raw = canonical(value).encode('utf-8')
        if len(raw) > 1024*1024:
            raise ValueError('Material design declarations exceed1 MiB')
    except (TypeError, RecursionError, OverflowError, UnicodeError) as exc:
        raise ValueError('Material design requires bounded finite JSON') from exc


class MaterialOptimization:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    def _ref(self, key, kind=None):
        record = self.ledger.get(_text(key, 'Record ID'))
        if digest({k: v for k, v in record.items() if k not in ('hash', 'sequence')}) != record['hash']:
            raise ValueError('Material design reference hash differs from its retained contents')
        if kind is not None and record['kind'] not in ({kind} if isinstance(kind, str) else kind):
            raise ValueError('Material design reference has the wrong record kind')
        return record

    def _tree(self, roots, purpose):
        if purpose != 'research':
            raise ValueError('Material design currently supports research only')
        # Check use declarations before any original artifact bytes are opened.
        require_use(self.ledger, roots, purpose)
        pending, found = list(roots), {}
        while pending:
            key = pending.pop()
            if key in found:
                continue
            if len(found) >= 4096:
                raise ValueError('Material design ancestry exceeds its 4096-record budget')
            record = self._ref(key)
            found[key] = record
            pending.extend(record['parents'])
        return found

    def _sources(self, keys):
        keys = _ids(keys, 'source_ids', 1)
        for key in keys:
            self._ref(key, {'source', 'claim', 'evidence_artifact'})
        return keys

    def _payload(self, value, parents, purpose):
        parents = list(dict.fromkeys(parents))
        self._tree(parents, purpose)
        payload = dict(value, revision=REVISION, purpose=purpose,
            permitted_uses=['research'], nature=derived_nature(self.ledger, parents),
            qualification='NOT_QUALIFIED', computational_only=True,
            bound_record_hashes={key: self._ref(key)['hash'] for key in parents}, **FLAGS)
        canonical(payload)
        return payload, parents

    def _model(self, key, purpose):
        record = self._ref(key, 'material_model')
        self._tree([key], purpose)
        p = record['payload']
        if p.get('model_type') != 'independent_multivariate_ard_gaussian_processes':
            raise ValueError('Inverse design requires the existing independent material GP model')
        dataset = self._ref(p['dataset_id'], 'material_dataset')
        schema = self._ref(p['feature_schema_id'], 'feature_schema')
        d = dataset['payload']
        self._tree([record['id'], dataset['id'], schema['id']], purpose)
        table = self._ref(d['feature_table_id'], 'material_feature_table')
        self._tree([table['id']], purpose)
        transform = table['payload']['input_snapshot']
        if not isinstance(transform, dict) or transform.get('schema_id') != schema['id']:
            raise ValueError('Original feature table transform binds another schema')
        definitions = _ids(transform.get('definition_ids'), 'Original table definitions', 1, 256)
        self._tree([schema['id']]+definitions, purpose)
        rebuilt_table, table_parents = self.service.materials.compute_table(transform)
        self._tree(table_parents, purpose)
        if canonical(rebuilt_table) != canonical(table['payload']) or table_parents != table['parents']:
            raise ValueError('Original feature table cannot reproduce exact definitions and schema')
        if record['parents'] != [dataset['id']]:
            raise ValueError('Material model must retain its exact dataset parent')
        if p['feature_schema_digest'] != digest(schema['payload']) or any(p[k] != d[k] for k in ('features', 'feature_schema_id', 'feature_schema_digest', 'fidelity')):
            raise ValueError('Model/feature-schema/dataset identities differ')
        targets = {t['property']: t for t in d['targets']}
        if set(p['models']) != set(targets):
            raise ValueError('Model target set differs from its frozen dataset')
        # Rebuild the scientific dataset through the established grouped-label
        # checks, rather than trusting internally consistent invented GP factors.
        request = {key: deepcopy(d[key]) for key in
                   ('feature_table_id', 'targets', 'holdout_group_ids', 'grouping_unit', 'fidelity')}
        request['rows'] = [{'definition_id': row['definition_id'], 'group_id': row['group_id'],
            'observations': {prop: label['evidence_id'] for prop, label in row['y'].items()}} for row in d['rows']]
        request['purpose'] = purpose
        if d.get('spec_id') is not None:
            request['spec_id'] = d['spec_id']
        rebuilt, rebuilt_parents = self.service.discovery._dataset(request)
        keys = ('family', 'feature_table_id', 'feature_schema_id', 'feature_schema_digest', 'features',
                'targets', 'rows', 'grouping_unit', 'holdout_group_ids', 'fidelity', 'counts', 'nature', 'purpose')
        if any(rebuilt[key] != d[key] for key in keys) or rebuilt_parents != dataset['parents']:
            raise ValueError('Material dataset cannot reproduce exact original labels and groups')
        train = [r for r in d['rows'] if r['split'] == 'train']
        held = [r for r in d['rows'] if r['split'] == 'holdout']
        for prop, item in p['models'].items():
            if item['target'] != targets[prop]:
                raise ValueError('Model target differs from its exact dataset target')
            gp, settings = item['gp'], item['hyperparameters']
            if gp['training']['x'] != [r['x'] for r in train] or gp['training']['y'] != [r['y'][prop]['value'] for r in train]:
                raise ValueError('Retained GP training values differ from its dataset')
            expected_noise = [max(r['y'][prop]['uncertainty'], settings['noise_floor']) for r in train]
            if gp['training']['noise_std'] != expected_noise:
                raise ValueError('Retained GP noise differs from its declared dataset/settings')
            if gp['kernel']['length_scales'] != settings['length_scales'] or gp['kernel']['signal_std'] != settings['signal_std']:
                raise ValueError('Retained GP kernel differs from the declared hyperparameters')
            if _number(settings['future_noise_std'], 'Future observation noise', minimum=0) == 0:
                raise ValueError('Inverse prediction requires explicit positive future observation noise')
            # The shared predictor checks factors, normalization and coefficients
            # against the retained kernel and source training values.
            predictions = predict_gp(gp, [row['x'] for row in held])
            errors, retained = [], []
            for row, prediction in zip(held, predictions):
                actual = row['y'][prop]['value']; error = actual-prediction['mean']; errors.append(error)
                std = math.hypot(prediction['epistemic_std'], max(row['y'][prop]['uncertainty'], settings['noise_floor']))
                retained.append(dict(prediction, definition_id=row['definition_id'], group_id=row['group_id'],
                    evidence_id=row['y'][prop]['evidence_id'], actual=actual, residual=error,
                    predictive_std=std, covered_95=abs(error) <= 1.959963984540054*std))
            rmse = math.sqrt(math.fsum(error*error for error in errors)/len(errors))
            gate = targets[prop].get('max_holdout_rmse')
            diagnostics = {'unit': targets[prop]['unit'], 'count': len(held), 'rmse': rmse,
                'bias': math.fsum(errors)/len(errors), 'coverage_95': sum(row['covered_95'] for row in retained)/len(held),
                'max_holdout_rmse': gate, 'gate_passed': None if gate is None else rmse <= gate,
                'predictions': retained}
            if canonical(diagnostics) != canonical(p['holdout'][prop]):
                raise ValueError('Retained holdout diagnostics cannot reproduce exact grouped evidence')
        return record, dataset

    def _inverse(self, raw, declared):
        p = deepcopy(raw)
        fields = {'name', 'model_id', 'variables', 'objectives', 'constraints', 'simplex_groups',
                  'search', 'selection', 'source_ids'}
        if not isinstance(p, dict) or set(p) - fields - {'purpose'} or not fields <= set(p):
            raise ValueError('Inverse design plan requires its exact declared fields')
        p.setdefault('purpose', 'research')
        _text(p['name'], 'Name')
        sources = self._sources(p['source_ids'])
        self._tree(sources + declared, p['purpose'])
        model, dataset = self._model(p['model_id'], p['purpose'])
        features = model['payload']['features']
        variables = _array(p['variables'], 'Variables', 1, 32)
        if len(variables) != len(features):
            raise ValueError('Declare every model feature in its original order')
        domain = next(iter(model['payload']['models'].values()))['gp']['domain']
        varying = 0
        for index, (variable, feature) in enumerate(zip(variables, features)):
            _object(variable, 'Variable', {'feature', 'unit', 'lower', 'upper'})
            if variable['feature'] != feature['name'] or variable['unit'] != feature['encoded_unit'] or feature['availability'] != 'before_experiment' or feature['encoding'] != 'identity':
                raise ValueError('Variables require exact prospective identity-encoded model features/units')
            lower, upper = (_number(variable[k], 'Variable ' + k) for k in ('lower', 'upper'))
            if lower > upper or lower < domain['min'][index] or upper > domain['max'][index]:
                raise ValueError('Inverse bounds must lie inside the frozen training bounding box')
            varying += lower < upper
        if not 1 <= varying <= 8:
            raise ValueError('Inverse design needs 1–8 varying features')
        target_map = {key: item['target'] for key, item in model['payload']['models'].items()}
        seen = set()
        for objective in _array(p['objectives'], 'Objectives', 1, 8):
            common = {'property', 'unit', 'goal', 'weight', 'uncertainty_weight'}
            goal = objective.get('goal') if isinstance(objective, dict) else None
            extra = {'target', 'tolerance'} if goal == 'target' else {'lower', 'upper'}
            _object(objective, 'Objective', common | extra)
            prop = _text(objective['property'], 'Objective property')
            if prop not in target_map or prop in seen or objective['unit'] != target_map[prop]['unit'] or goal not in ('target', 'maximize', 'minimize'):
                raise ValueError('Objectives require distinct exact model properties/units and supported direction')
            seen.add(prop)
            _number(objective['weight'], 'Weight', minimum=0)
            _number(objective['uncertainty_weight'], 'Uncertainty weight', minimum=0)
            if goal == 'target':
                _number(objective['target'], 'Target')
                if _number(objective['tolerance'], 'Tolerance', minimum=0) == 0:
                    raise ValueError('Target tolerance must be positive')
            elif _number(objective['lower'], 'Objective lower') >= _number(objective['upper'], 'Objective upper'):
                raise ValueError('Directional objective needs a positive declared scale interval')
        if math.fsum(o['weight'] for o in p['objectives']) <= 0:
            raise ValueError('At least one objective weight must be positive')
        constrained = set()
        for constraint in _array(p['constraints'], 'Constraints', 0, 8):
            _object(constraint, 'Constraint', {'property', 'unit', 'lower', 'upper', 'max_predictive_std', 'coverage_factor'})
            prop = _text(constraint['property'], 'Constraint property')
            if prop not in target_map or prop in constrained or constraint['unit'] != target_map[prop]['unit']:
                raise ValueError('Constraints require distinct exact model properties/units')
            constrained.add(prop)
            lower, upper = (_number(constraint[k], 'Constraint ' + k, nullable=True) for k in ('lower', 'upper'))
            if lower is not None and upper is not None and lower > upper:
                raise ValueError('Constraint bounds are reversed')
            maximum = _number(constraint['max_predictive_std'], 'Maximum predictive std', nullable=True, minimum=0)
            if lower is None and upper is None and maximum is None:
                raise ValueError('A constraint must declare at least one bound')
            if not 0 <= _number(constraint['coverage_factor'], 'Coverage multiplier') <= 5:
                raise ValueError('Coverage multiplier must lie between zero and five')
        names = {v['feature']: (index, v) for index, v in enumerate(variables)}
        grouped, group_names = set(), set()
        for group in _array(p['simplex_groups'], 'Simplex groups', 0, 4):
            _object(group, 'Simplex group', {'name', 'features', 'total'})
            _local(group['name'], 'Simplex name')
            if group['name'] in group_names:
                raise ValueError('Simplex names must be unique')
            group_names.add(group['name'])
            members = _ids(group['features'], 'Simplex features', 2, 8)
            if group['total'] != 1 or type(group['total']) not in (int, float):
                raise ValueError('Recipe simplex groups explicitly close to one fraction')
            if any(name not in names or name in grouped or names[name][1]['unit'] not in ('fraction', '1') for name in members):
                raise ValueError('Simplex members require disjoint fraction features')
            grouped.update(members)
            bounds = [names[name][1] for name in members]
            if any(v['lower'] < 0 or v['upper'] > 1 for v in bounds) or math.fsum(v['lower'] for v in bounds) > 1 or math.fsum(v['upper'] for v in bounds) < 1:
                raise ValueError('Simplex bounds cannot close a nonnegative recipe')
        search = _object(p['search'], 'Search', {'seed', 'population', 'iterations', 'max_evaluations', 'initial_step', 'minimum_step'})
        _integer(search['seed'], 'Seed', 0, 2**32 - 1)
        _integer(search['population'], 'Population', 2, 32)
        _integer(search['iterations'], 'Iterations', 1, 64)
        _integer(search['max_evaluations'], 'Evaluations', search['population'], MAX_EVALUATIONS)
        if not 0 < _number(search['minimum_step'], 'Minimum normalized step') < _number(search['initial_step'], 'Initial normalized step') <= .5:
            raise ValueError('Search steps require 0 < minimum < initial <= 0.5')
        selection = _object(p['selection'], 'Selection', {'max_count', 'minimum_distance'})
        _integer(selection['max_count'], 'Selection budget', 1, 16)
        if not 0 <= _number(selection['minimum_distance'], 'Minimum normalized distance') <= 2:
            raise ValueError('Selection distance must lie between zero and two')
        parents = [model['id'], dataset['id']] + sources + declared
        value = {'schema': 'polyforge.inverse_design_plan/0.1', 'input_snapshot': p,
                 'input_digest': digest(p), 'model_id': model['id'], 'model_hash': model['hash'],
                 'dataset_id': dataset['id'], 'dataset_hash': dataset['hash'],
                 'status': 'declared_inverse_design', 'feature_domain': domain}
        return self._payload(value, parents, p['purpose'])

    def _pilot(self, raw, declared):
        p = deepcopy(raw)
        fields = {'name', 'definition_id', 'requirement_id', 'process', 'machine_id', 'provider_id',
                  'route', 'quantity_kg', 'formulation_required', 'groups', 'minimum_groups',
                  'specimens_per_group', 'tests', 'source_ids'}
        if not isinstance(p, dict) or set(p) - fields - {'purpose'} or not fields <= set(p):
            raise ValueError('Pilot plan requires its exact declared fields')
        p.setdefault('purpose', 'research')
        _text(p['name'], 'Name')
        sources = self._sources(p['source_ids'])
        self._tree(sources + declared, p['purpose'])
        definition = self._ref(p['definition_id'], 'material_definition')
        requirements = self._ref(p['requirement_id'], 'requirement_revision')
        self._tree([definition['id'], requirements['id']], p['purpose'])
        if p['process'] is not None:
            _text(p['process'], 'Process')
            if p['process'] not in PROCESSES:
                raise ValueError('Pilot process must be supported or explicitly unknown')
        if p['route'] not in ('internal', 'external') or type(p['formulation_required']) is not bool:
            raise ValueError('Pilot route and composition requirement must be explicit')
        if p['quantity_kg'] is not None and not 0 < _number(p['quantity_kg'], 'Batch kg') <= 1000:
            raise ValueError('Pilot quantity must be positive and at most 1000 kg')
        parents = [definition['id'], requirements['id']] + sources + declared
        d = definition['payload']
        for field, kind in (('material_id', 'material'), ('grade_id', 'grade'), ('formulation_id', 'formulation_revision')):
            if d.get(field) is not None:
                related = self._ref(d[field], kind)
                parents.append(related['id'])
                if kind == 'grade' and related['payload']['material_id'] != d['material_id']:
                    raise ValueError('Pilot grade belongs to another material')
        if p['machine_id'] is not None:
            machine = self._ref(p['machine_id'], 'machine')
            parents.append(machine['id'])
            if p['process'] is not None and p['process'] not in machine['payload']['processes']:
                raise ValueError('Pilot machine does not declare the selected process')
        if p['provider_id'] is not None:
            provider = self._ref(p['provider_id'], 'external_service_provider')
            parents.append(provider['id'])
            if 'testing' not in provider['payload']['services']:
                raise ValueError('Pilot provider does not declare testing service')
        minimum = _object(p['minimum_groups'], 'Minimum groups', {'development', 'confirmation'})
        for value in minimum.values():
            _integer(value, 'Minimum independent groups', 1, 16)
        _integer(p['specimens_per_group'], 'Specimens per group', 1, 32)
        groups = _array(p['groups'], 'Groups', 1, 32)
        names, units, lots, batches = set(), set(), set(), {}
        for group in groups:
            _object(group, 'Group', {'id', 'role', 'independent_unit_id', 'lot_id', 'batch_id'})
            _local(group['id'], 'Group ID')
            if group['id'] in names or group['role'] not in ('development', 'confirmation'):
                raise ValueError('Pilot groups require unique local IDs and explicit roles')
            names.add(group['id'])
            unit = _text(group['independent_unit_id'], 'Independent unit', nullable=True)
            if unit is not None:
                if unit in units:
                    raise ValueError('Repeated independent-unit IDs cannot count as independent groups')
                units.add(unit)
            if group['lot_id'] is not None:
                lot = self._ref(group['lot_id'], 'lot')
                if lot['id'] in lots or d.get('grade_id') is None or lot['payload']['grade_id'] != d['grade_id']:
                    raise ValueError('Pilot lots must be distinct and bind the exact definition grade')
                lots.add(lot['id']); parents.append(lot['id'])
            if group['batch_id'] is not None:
                batch = self._ref(group['batch_id'], 'development_batch')
                if batch['payload']['definition_id'] != definition['id'] or group['lot_id'] is not None and batch['payload'].get('lot_id') != group['lot_id']:
                    raise ValueError('Pilot batch differs from exact definition/lot')
                parents.append(batch['id'])
                batches[batch['id']] = batch['payload']['quantity_kg']
        if p['quantity_kg'] is not None and math.fsum(batches.values()) > p['quantity_kg'] + 1e-12:
            raise ValueError('Known distinct pilot batch masses exceed the planned quantity')
        criteria = requirements['payload'].get('criteria')
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= 32:
            raise ValueError('Pilot requirement needs1–32 explicit criteria')
        seen = set()
        for test in _array(p['tests'], 'Tests', 0, 32):
            _object(test, 'Test', {'criterion_index', 'method_revision', 'unit', 'conditions', 'ageing', 'calibration_ref'})
            index = _integer(test['criterion_index'], 'Criterion index', 0, len(criteria) - 1)
            if index in seen:
                raise ValueError('Each pilot criterion has one explicit collection specification')
            seen.add(index)
            for field in ('method_revision', 'unit'):
                value = _text(test[field], 'Test ' + field, nullable=True)
                declared_value = criteria[index].get(field)
                if value is not None and declared_value is not None and value != declared_value:
                    raise ValueError('Pilot test differs from exact criterion method/unit')
            for field in ('conditions', 'ageing'):
                if test[field] is not None and not isinstance(test[field], dict):
                    raise ValueError('Pilot ' + field + ' requires an object or null')
                canonical(test[field])
            if test['calibration_ref'] is not None:
                calibration = self._ref(test['calibration_ref'], {'source', 'evidence_artifact'})
                parents.append(calibration['id'])
        expected = {'material_definition_id': definition['id'], 'material_id': d['material_id'],
                    'grade_id': d.get('grade_id'), 'formulation_id': d.get('formulation_id'),
                    'machine_id': p['machine_id'], 'process': p['process']}
        self._pilot_source_scope(parents, expected)
        return self._payload({'schema': 'polyforge.material_pilot_plan/0.1',
            'input_snapshot': p, 'input_digest': digest(p), 'definition_id': definition['id'],
            'definition_hash': definition['hash'], 'requirement_id': requirements['id'],
            'requirement_hash': requirements['hash'], 'status': 'declared_pilot_plan'}, parents, p['purpose'])

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported material optimization record')
        _bounded(data)
        declared = _ids([] if parents is None else parents, 'Parents')
        payload, links = (self._inverse if kind == 'inverse_design_plan' else self._pilot)(data, declared)
        payload['declared_parent_ids'] = declared
        return self.ledger.append(kind, payload, links)

    def _pilot_source_scope(self, roots, expected):
        """Source declarations constrain the target; ingredients remain separate."""
        known = {key: value for key, value in expected.items() if value is not None}
        pending, seen = list(roots), set()
        kinds = {'material_definition_id': 'material_definition', 'material_id': 'material',
                 'grade_id': 'grade', 'formulation_id': 'formulation_revision', 'machine_id': 'machine'}
        while pending:
            key = pending.pop()
            if key in seen:
                continue
            if len(seen) >= 4096:
                raise ValueError('Pilot scope ancestry exceeds its budget')
            seen.add(key); record = self._ref(key); pending.extend(record['parents'])
            if record['kind'] not in {'source', 'claim', 'evidence_artifact', 'requirement_revision'}:
                continue
            payload = record['payload']
            for container in (payload, payload.get('scope', {})):
                if not isinstance(container, dict):
                    raise ValueError('Pilot source scope must be an object')
                for field in expected:
                    value = container.get(field)
                    if field == 'material_definition_id' and value is None:
                        value = container.get('definition_id')
                    if value is None:
                        continue
                    _text(value, 'Source scope ' + field)
                    if field in known and known[field] != value:
                        raise ValueError('Pilot source scope contradicts exact ' + field)
                    known[field] = value
                    if field in kinds:
                        related = self._ref(value, kinds[field])
                        if field == 'grade_id' and related['payload']['material_id'] != expected['material_id']:
                            raise ValueError('Pilot source grade belongs to another material')

    def _frozen(self, key, kind, purpose):
        record = self._ref(key, kind)
        self._tree([key], purpose)
        p = record['payload']
        payload, parents = (self._inverse if kind == 'inverse_design_plan' else self._pilot)(p['input_snapshot'], p['declared_parent_ids'])
        payload['declared_parent_ids'] = p['declared_parent_ids']
        if record['parents'] != parents or canonical(payload) != canonical(p) or p['purpose'] != purpose:
            raise ValueError('Frozen material design plan differs from its original declarations')
        return record

    @staticmethod
    def _project(point, lower, upper, groups, names):
        original = np.array(point, dtype=float)
        x = np.clip(original, lower, upper)
        for group in groups:
            indices = [names[name] for name in group['features']]
            # Project the unmodified proposal onto the intersection. Clipping
            # first changes the Euclidean optimum at active ingredient bounds.
            values, lo, hi = original[indices], lower[indices], upper[indices]
            a, b = float(np.min(values-hi))-1., float(np.max(values-lo))+1.
            for _ in range(80):
                middle = (a+b)/2
                if math.fsum(np.clip(values-middle, lo, hi)) > 1:
                    a = middle
                else:
                    b = middle
            projected = np.clip(values-(a+b)/2, lo, hi)
            remaining = 1.-math.fsum(projected)
            for index in range(len(indices)):
                delta = min(float(hi[index]-projected[index]), remaining) if remaining >= 0 else max(float(lo[index]-projected[index]), remaining)
                projected[index] += delta; remaining -= delta
            if abs(math.fsum(projected)-1.) > 1e-12:
                raise ValueError('Projected recipe cannot close within numeric tolerance')
            x[indices] = projected
        return x

    def _search(self, plan):
        p = plan['payload']['input_snapshot']
        model, _ = self._model(p['model_id'], p['purpose'])
        m = model['payload']; variables = p['variables']; search = p['search']
        lower = np.array([v['lower'] for v in variables], dtype=float)
        upper = np.array([v['upper'] for v in variables], dtype=float)
        widths = upper-lower; scale = np.where(widths > 0, widths, 1.)
        names = {v['feature']: index for index, v in enumerate(variables)}
        varying = [i for i, width in enumerate(widths) if width > 0]
        rng = np.random.default_rng(search['seed'])
        total_weight = math.fsum(o['weight'] for o in p['objectives'])
        traces, seen, history = [], set(), []
        required_properties = {item['property'] for item in p['objectives']+p['constraints']}
        model_gaps = [key for key, value in m['holdout'].items()
                      if key in required_properties and value.get('gate_passed') is not True]

        def evaluate(points, phase):
            candidates = []
            for point in points:
                x = self._project(point, lower, upper, p['simplex_groups'], names)
                identity = canonical(x.tolist())
                if identity in seen or len(traces)+len(candidates) >= search['max_evaluations']:
                    continue
                seen.add(identity); candidates.append(x.tolist())
            if not candidates:
                return []
            predictions = {key: predict_gp(item['gp'], candidates,
                future_noise_std=item['hyperparameters']['future_noise_std']) for key, item in m['models'].items()}
            output = []
            for index, point in enumerate(candidates):
                values = {key: prediction[index] for key, prediction in predictions.items()}
                scores = []
                for objective in p['objectives']:
                    prediction = values[objective['property']]; mean = prediction['mean']
                    if objective['goal'] == 'target':
                        span = objective['tolerance']; utility = max(0., 1.-abs(mean-objective['target'])/span)
                    else:
                        span = objective['upper']-objective['lower']
                        utility = (mean-objective['lower'])/span if objective['goal'] == 'maximize' else (objective['upper']-mean)/span
                        utility = min(1., max(0., utility))
                    penalty = objective['uncertainty_weight']*prediction['predictive_std']/span
                    scores.append({'property': objective['property'], 'unit': objective['unit'],
                        'goal': objective['goal'], 'utility': utility, 'uncertainty_penalty': penalty,
                        'normalized_weight': objective['weight']/total_weight,
                        'weighted_score': objective['weight']/total_weight*(utility-penalty)})
                score = math.fsum(s['weighted_score'] for s in scores)
                reasons, violation = [], Fraction(0)
                if model_gaps:
                    reasons.append('model_holdout_gate_unresolved_or_failed')
                checks = []
                for constraint in p['constraints']:
                    prediction = values[constraint['property']]
                    center = Fraction(str(prediction['mean']))
                    width = Fraction(str(constraint['coverage_factor']))*Fraction(str(prediction['predictive_std']))
                    endpoints = [center-width, center+width]
                    try:
                        interval = [float(value) for value in endpoints]
                    except (OverflowError, ValueError) as exc:
                        raise ValueError('Inverse constraint interval exceeds finite numeric output') from exc
                    if not all(math.isfinite(value) for value in interval):
                        raise ValueError('Inverse constraint interval exceeds finite numeric output')
                    exact = [{'numerator': str(value.numerator), 'denominator': str(value.denominator)} for value in endpoints]
                    rounded = any(Fraction(str(shown)) != value for shown, value in zip(interval, endpoints))
                    breaches = []
                    for field, amount in (('lower', None if constraint['lower'] is None else Fraction(str(constraint['lower']))-endpoints[0]),
                                          ('upper', None if constraint['upper'] is None else endpoints[1]-Fraction(str(constraint['upper']))),
                                          ('max_predictive_std', None if constraint['max_predictive_std'] is None else Fraction(str(prediction['predictive_std']))-Fraction(str(constraint['max_predictive_std'])))):
                        if amount is not None and amount > 0:
                            breaches.append(field); violation += amount/max(Fraction(1), abs(Fraction(str(constraint[field]))))
                    if breaches:
                        reasons.append('constraint:' + constraint['property'])
                    checks.append({'property': constraint['property'], 'interval': interval,
                        'interval_exact': exact, 'interval_display_rounded': rounded, 'breaches': breaches})
                try:
                    shown_violation = float(violation)
                except OverflowError as exc:
                    raise ValueError('Inverse constraint violation exceeds finite numeric output') from exc
                if not math.isfinite(score) or not math.isfinite(shown_violation):
                    raise ValueError('Inverse objective or constraint exceeds finite numeric output')
                candidate = {'candidate_id': 'candidate_' + str(len(traces)+1).zfill(4),
                    'phase': phase, 'feature_values': dict(zip(names, point)), 'x': point,
                    'predictions': values, 'objective_scores': scores, 'score': score,
                    'constraint_checks': checks, 'constraint_violation': shown_violation,
                    'constraint_violation_exact': {'numerator': str(violation.numerator), 'denominator': str(violation.denominator)},
                    'eligible': not reasons, 'reasons': reasons}
                traces.append(candidate); output.append(candidate)
            return output

        def rank(row):
            exact = row['constraint_violation_exact']
            return (not row['eligible'], Fraction(int(exact['numerator']), int(exact['denominator'])), -row['score'], row['x'])

        initial = [(lower+upper)/2]
        initial.extend(lower+rng.random(len(variables))*widths for _ in range(search['population']-1))
        evaluate(initial, 'seeded_initialization')
        best = min(traces, key=rank); step = search['initial_step']
        history.append({'iteration': 0, 'best_candidate_id': best['candidate_id'], 'score': best['score'], 'step': step})
        for iteration in range(1, search['iterations']+1):
            if len(traces) >= search['max_evaluations'] or step < search['minimum_step']:
                break
            proposals = []
            for index in varying:
                for sign in (-1., 1.):
                    point = np.array(best['x']); point[index] += sign*step*scale[index]; proposals.append(point)
            for _ in range(min(4, len(varying))):
                proposals.append(np.array(best['x'])+rng.uniform(-step, step, len(variables))*widths)
            new = evaluate(proposals, 'adaptive_pattern_search')
            previous = best
            best = min([best]+new, key=rank)
            if rank(best) >= rank(previous):
                step *= .5
            history.append({'iteration': iteration, 'best_candidate_id': best['candidate_id'],
                            'score': best['score'], 'step': step})
        selected = []
        for row in sorted((r for r in traces if r['eligible']), key=rank):
            if len(selected) >= p['selection']['max_count']:
                break
            if any(float(np.linalg.norm((np.array(row['x'])-np.array(old['x']))/scale)) < p['selection']['minimum_distance'] for old in selected):
                continue
            selected.append(deepcopy(row))
        for row in selected:
            row['simplex_recipes'] = [{'name': group['name'], 'basis': 'declared_feature_fraction',
                'components': [{'feature': name, 'fraction': row['feature_values'][name],
                    'ingredient_id': m['features'][names[name]].get('ingredient_id')} for name in group['features']],
                'fraction_sum': math.fsum(row['feature_values'][name] for name in group['features'])} for group in p['simplex_groups']]
        result = {'schema': 'polyforge.material_design_optimization/0.1', 'plan_id': plan['id'],
            'plan_hash': plan['hash'], 'model_id': model['id'], 'model_hash': model['hash'],
            'status': 'computational_proposals' if selected else 'no_eligible_design',
            'selected': selected, 'selected_candidate_ids': [r['candidate_id'] for r in selected],
            'evaluation_count': len(traces), 'search_history': history, 'model_validation_gaps': model_gaps,
            'best_evaluated_score': best['score'], 'bounds_policy': 'training_bounding_box_only',
            'search_method': 'seeded_adaptive_projected_pattern_search', 'global_optimality_established': False,
            'chemical_applicability_established': False,
            'runtime_identity': {'revision': REVISION, 'numpy_version': np.__version__,
                'module_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
            'interpretation': 'Conditional surrogate designs for scientific review; no synthesis, processability, durability or procurement claim.'}
        return result, traces

    def optimize(self, data):
        p = self._operation_input(data, 'plan_id')
        plan = self._frozen(p['plan_id'], 'inverse_design_plan', p['purpose'])
        result, traces = self._search(plan)
        raw = canonical({'schema': 'polyforge.material_design_trace/0.1', 'plan_id': plan['id'],
                         'plan_hash': plan['hash'], 'candidates': traces}).encode()
        if len(raw) > 8*1024*1024:
            raise ValueError('Inverse design trace exceeds8 MiB')
        artifact = self.artifacts.put(raw, 'inverse-design-candidates.json', 'application/json', [plan['id']],
            {'nature': derived_nature(self.ledger, [plan['id']]), 'permitted_uses': ['research']})
        result.update(trace_artifact_id=artifact['id'], trace_sha256=hashlib.sha256(raw).hexdigest(),
                      input_snapshot=p, input_digest=digest(p))
        payload, parents = self._payload(result, [plan['id'], artifact['id']], p['purpose'])
        record = self.ledger.append('material_design_optimization', payload, parents)
        return {'record': record, 'result': record['payload']}

    @staticmethod
    def _operation_input(data, field):
        if not isinstance(data, dict) or field not in data or set(data)-{field, 'purpose'}:
            raise ValueError('Operation requires only ' + field + ' and optional purpose')
        p = deepcopy(data); p.setdefault('purpose', 'research'); _text(p[field], field)
        return p

    def verify(self, data):
        p = self._operation_input(data, 'result_id')
        record = self._ref(p['result_id'], 'material_design_optimization')
        self._tree([record['id']], p['purpose'])
        r = record['payload']
        plan = self._frozen(r['plan_id'], 'inverse_design_plan', p['purpose'])
        expected, trace = self._search(plan)
        artifact = self._ref(r['trace_artifact_id'], 'evidence_artifact')
        self.artifacts.require_use(artifact['id'], p['purpose'])
        raw = self.artifacts.read(artifact['id'])
        trace_raw = canonical({'schema': 'polyforge.material_design_trace/0.1', 'plan_id': plan['id'],
                               'plan_hash': plan['hash'], 'candidates': trace}).encode()
        if raw != trace_raw or r['trace_sha256'] != hashlib.sha256(raw).hexdigest():
            raise ValueError('Inverse design original trace cannot reproduce')
        expected.update(trace_artifact_id=artifact['id'], trace_sha256=hashlib.sha256(raw).hexdigest(),
                        input_snapshot={'plan_id': plan['id'], 'purpose': p['purpose']})
        expected['input_digest'] = digest(expected['input_snapshot'])
        payload, parents = self._payload(expected, [plan['id'], artifact['id']], p['purpose'])
        if parents != record['parents'] or canonical(payload) != canonical(r):
            raise ValueError('Inverse design result cannot reproduce its original computation')
        result, links = self._payload({'schema': 'polyforge.material_design_verification/0.1',
            'result_id': record['id'], 'result_hash': record['hash'], 'plan_id': plan['id'],
            'status': 'verified_computation', 'verified_result_digest': digest(r),
            'verification_scope': 'recomputed_conditional_numeric_surrogate_not_material_validity'}, [record['id']], p['purpose'])
        proof = self.ledger.append('material_design_verification', result, links)
        return {'record': proof, 'result': proof['payload']}

    def compile_pilot(self, data):
        p = self._operation_input(data, 'plan_id')
        plan = self._frozen(p['plan_id'], 'material_pilot_plan', p['purpose'])
        declaration = plan['payload']['input_snapshot']; definition = self._ref(declaration['definition_id'], 'material_definition')
        requirements = self._ref(declaration['requirement_id'], 'requirement_revision')
        gaps = []
        def gap(code, **context):
            gaps.append(dict(code=code, **context))
        d = definition['payload']
        if d.get('grade_id') is None:
            gap('missing_exact_grade')
        if declaration['formulation_required'] and d.get('formulation_id') is None:
            gap('missing_exact_formulation')
        for field in ('process', 'quantity_kg', 'machine_id'):
            if declaration[field] is None:
                gap('missing_' + field)
        if declaration['route'] == 'external' and declaration['provider_id'] is None:
            gap('missing_testing_provider')
        for role, minimum in declaration['minimum_groups'].items():
            actual = [g for g in declaration['groups'] if g['role'] == role and g['independent_unit_id'] is not None and g['lot_id'] is not None and g['batch_id'] is not None]
            if len(actual) < minimum:
                gap('insufficient_declared_independent_groups', role=role, required=minimum, declared_complete=len(actual))
        for group in declaration['groups']:
            for field in ('independent_unit_id', 'lot_id', 'batch_id'):
                if group[field] is None:
                    gap('missing_group_' + field, group_id=group['id'])
        by_index = {test['criterion_index']: test for test in declaration['tests']}
        tests = []
        for index, criterion in enumerate(requirements['payload']['criteria']):
            test = by_index.get(index)
            if test is None:
                gap('uncovered_criterion', criterion_index=index)
                continue
            for field in ('method_revision', 'unit', 'conditions', 'ageing', 'calibration_ref'):
                if _missing(test[field]):
                    gap('missing_test_' + field, criterion_index=index)
            for field in ('method_revision', 'unit'):
                if _missing(criterion.get(field)):
                    gap('missing_requirement_' + field, criterion_index=index)
            tests.append(dict(deepcopy(test), property=criterion.get('property'), criterion=deepcopy(criterion),
                              test_executed=False, requirement_met=False))
        header = ['plan_id', 'definition_id', 'grade_id', 'formulation_id', 'process', 'machine_id',
                  'group_id', 'group_role', 'independent_unit_id', 'lot_id', 'batch_id', 'specimen_local_id',
                  'criterion_index', 'property', 'method_revision', 'unit', 'conditions_json', 'ageing_json',
                  'calibration_ref', 'source_timestamp', 'value', 'qualifier', 'uncertainty', 'source_artifact_id']
        stream = io.StringIO(newline=''); writer = csv.writer(stream, lineterminator='\n'); writer.writerow(header)
        row_count = 0
        def cell(value):
            text = '' if value is None else str(value)
            return "'"+text if text.startswith(('=', '+', '-', '@', '\t', '\r')) else text
        for group in declaration['groups']:
            for sample in range(declaration['specimens_per_group']):
                for test in tests:
                    row = [plan['id'], definition['id'], d.get('grade_id'), d.get('formulation_id'),
                        declaration['process'], declaration['machine_id'], group['id'], group['role'],
                        group['independent_unit_id'], group['lot_id'], group['batch_id'],
                        group['id']+'_specimen_'+str(sample+1), test['criterion_index'], test['property'],
                        test['method_revision'], test['unit'], None if test['conditions'] is None else canonical(test['conditions']),
                        None if test['ageing'] is None else canonical(test['ageing']), test['calibration_ref'],
                        None, None, None, None, None]
                    writer.writerow([cell(value) for value in row]); row_count += 1
        raw = stream.getvalue().encode()
        if len(raw) > 8*1024*1024:
            raise ValueError('Pilot collection template exceeds8 MiB')
        artifact = self.artifacts.put(raw, 'pilot-data-collection.csv', 'text/csv', [plan['id']],
            {'nature': derived_nature(self.ledger, [plan['id']]), 'permitted_uses': ['research'],
             'content_role': 'blank_prospective_collection_template_not_observations'})
        result, parents = self._payload({'schema': 'polyforge.material_pilot_compilation/0.1',
            'plan_id': plan['id'], 'plan_hash': plan['hash'], 'definition_id': definition['id'],
            'requirement_id': requirements['id'], 'status': 'blocked_missing_inputs' if gaps else 'ready_for_data_collection',
            'gaps': gaps, 'groups': deepcopy(declaration['groups']), 'tests': tests,
            'template_artifact_id': artifact['id'], 'template_sha256': hashlib.sha256(raw).hexdigest(),
            'template_rows': row_count, 'physical_observations_created': 0,
            'independence_authenticated': False, 'provider_accreditation_verified': False,
            'interpretation': 'Prospective collection declarations and empty measurement cells; physical execution and evidence review remain separate.'},
            [plan['id'], artifact['id']], p['purpose'])
        record = self.ledger.append('material_pilot_compilation', result, parents)
        return {'record': record, 'result': record['payload']}

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported material optimization operation')
        _bounded(data)
        return {'optimize_material_design': self.optimize, 'verify_material_design': self.verify,
                'compile_material_pilot': self.compile_pilot}[operation](data)

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
            ('inverse_design_plan', 'material_pilot_plan', 'material_design_optimization',
             'material_design_verification', 'material_pilot_compilation')},
            'qualification': 'NOT_QUALIFIED', **FLAGS}
