"""Exact compound recipes, original measurements and independent study groups.

These contracts retain what a supplier/laboratory/source declares. They do not
authenticate an experiment, identify undisclosed constituents or release a part.
"""
from copy import deepcopy
from fractions import Fraction
from functools import wraps
import csv
import io
import json
import math
import re
import threading

import numpy as np

from .json_input import finite_float
from .ledger import canonical, digest
from .materials import convert_feature_quantity
from .science import validate_formulation

KINDS = frozenset({'compound_profile', 'compound_study_plan'})
OPERATIONS = frozenset({'import_compound_evidence', 'audit_compound_evidence', 'prepare_compound_collection'})
REVISION = 'polyforge.compound_evidence/0.1'
INPUT_SCHEMA = 'polyforge.compound_rows/0.1'
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 4096
ROLES = ('train', 'validation', 'calibration', 'test')
PROCESSES = frozenset({'injection_moulding', 'extrusion_blow_moulding', 'injection_stretch_blow_moulding',
                      'multilayer_coextrusion_blow_moulding', 'lsr_moulding'})
COMPONENT_ROLES = frozenset({'matrix', 'filler', 'additive', 'elastomer'})
FLAGS = {'research_only': True, 'qualification': 'NOT_QUALIFIED', 'production_authorized': False,
         'procurement_authorized': False, 'machine_write_enabled': False, 'motion_authorized': False,
         'physical_execution_authorized': False, 'physical_qualification_established': False,
         'actual_compound_validation_established': False, 'source_authenticity_established': False,
         'external_message_sent': False}
REQUIRED_FEATURES = {
    'rheology': {'test_temperature_K', 'shear_rate_s_1'},
    'mechanical': {'test_temperature_K'},
    'uv': {'test_temperature_K', 'exposure_hours', 'irradiance_W_m2'},
    'chemical': {'test_temperature_K', 'immersion_hours', 'concentration_fraction'},
    'sealing': {'test_temperature_K', 'compression_fraction', 'pressure_Pa', 'dwell_hours'},
    'thermal': {'test_temperature_K'},
}
REQUIRED_UNITS = {'test_temperature_K': 'K', 'shear_rate_s_1': '1/s', 'exposure_hours': 'h',
                  'irradiance_W_m2': 'W/m2', 'immersion_hours': 'h', 'concentration_fraction': 'fraction',
                  'compression_fraction': 'fraction', 'pressure_Pa': 'Pa', 'dwell_hours': 'h'}
_KEY = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,79}\Z', re.ASCII)


def obj(value, name, fields=None):
    if not isinstance(value, dict) or fields is not None and set(value) != set(fields):
        raise ValueError(name + ' requires its exact declared object fields')
    return value


def text(value, name, limit=300, nullable=False):
    if nullable and value is None:
        return None
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError(name + ' requires bounded nonblank text')
    return value


def number(value, name, minimum=None, nullable=False):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e100
    except OverflowError:
        valid = False
    if not valid or minimum is not None and value < minimum:
        raise ValueError(name + ' requires bounded finite numeric data')
    return float(value)


def ids(value, name, cap=4096, required=False):
    if (not isinstance(value, list) or len(value) > cap or required and not value
            or any(not isinstance(v, str) or not v for v in value) or len(value) != len(set(value))):
        raise ValueError(name + ' requires bounded distinct identifiers')
    return value


def known(value, depth=0):
    if depth > 8 or value is None:
        return False
    if isinstance(value, str):
        return value.strip().casefold() not in {'', 'unknown', 'unreported', 'not reported', 'na', 'n/a'}
    if isinstance(value, dict):
        return bool(value) and all(known(v, depth + 1) for v in value.values())
    if isinstance(value, list):
        return bool(value) and all(known(v, depth + 1) for v in value)
    return True


def strict_json(content):
    if not isinstance(content, bytes) or len(content) > MAX_BYTES:
        raise ValueError('Compound input exceeds its 8 MiB byte budget')
    def pairs(rows):
        result = {}
        for key, value in rows:
            if key in result:
                raise ValueError('Duplicate compound JSON key')
            result[key] = value
        return result
    try:
        return json.loads(content.decode('utf-8'), object_pairs_hook=pairs, parse_float=finite_float,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON number')))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('Compound input requires bounded strict UTF-8 JSON') from exc


def convert(value, source, target, kind='generic'):
    value = number(value, 'Quantity')
    text(source, 'Source unit', 80); text(target, 'Target unit', 80)
    if source == target and source not in {'K', 'C', 'degC', '°C'}:
        if kind != 'generic':
            raise ValueError('Temperature quantity kind requires a temperature unit')
        return value
    result = number(convert_feature_quantity(value, source, target, kind), 'Converted quantity')
    if kind != 'absolute_temperature' and value != 0 and result == 0:
        raise ValueError('Compound quantity conversion underflows a nonzero value to zero')
    return result


def _reads(method):
    """Cache immutable record reads only inside one public call/thread.

    The cache is discarded at the boundary, so subsequent calls still detect
    source corruption. No long-lived result or validity cache is introduced.
    """
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        if getattr(self._local, 'records', None) is not None:
            return method(self, *args, **kwargs)
        self._local.records = {}
        try:
            return method(self, *args, **kwargs)
        finally:
            del self._local.records
    return wrapped


class CompoundEvidence:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts
        self._local = threading.local()

    def ref(self, key, kind=None):
        text(key, 'Compound record ID')
        cache = getattr(self._local, 'records', None)
        record = cache.get(key) if cache is not None else None
        if record is None:
            record = self.ledger.get(key)
            if cache is not None:
                cache[key] = record
        if digest({k: v for k, v in record.items() if k not in {'sequence', 'hash'}}) != record['hash']:
            raise ValueError('Compound source record hash differs from its content')
        kinds = {kind} if isinstance(kind, str) else kind
        if kinds is not None and record['kind'] not in kinds:
            raise ValueError('Compound reference has the wrong record kind')
        return record

    def tree(self, roots, purpose='research'):
        text(purpose, 'Purpose', 100)
        if not isinstance(roots, (list, tuple, set)) or any(not isinstance(key, str) for key in roots):
            raise ValueError('Compound ancestry roots require record IDs')
        pending = ids(list(dict.fromkeys(roots)), 'Ancestry roots', 8192)
        records = {}
        while pending:
            key = pending.pop()
            if key in records:
                continue
            if len(records) >= 8192:
                raise ValueError('Compound ancestry exceeds 8192 records')
            record = self.ref(key)
            records[key] = record
            pending.extend(record['parents'])
        for record in records.values():
            rights = record['payload'].get('permitted_uses')
            if 'permitted_uses' in record['payload'] and (not isinstance(rights, list) or purpose not in rights):
                raise ValueError('Compound evidence does not permit requested use')
        return records

    def _nature(self, roots, default='reported'):
        return 'synthetic' if any(r['payload'].get('nature') == 'synthetic' for r in self.tree(roots).values()) else default

    def _sources(self, values, purpose):
        result = ids(values, 'source_ids', 64, True)
        for key in result:
            self.ref(key, {'source', 'claim', 'evidence_artifact'})
        self.tree(result, purpose)
        return list(result)

    def _scope(self, roots, allowed, purpose):
        records = self.tree(roots, purpose)
        for record in records.values():
            if record['kind'] not in {'source', 'claim', 'evidence_artifact'}:
                continue
            scope = record['payload'].get('scope')
            if scope is None:
                continue
            obj(scope, 'Source scope')
            for field, values in allowed.items():
                value = scope.get(field)
                if value is not None and (not isinstance(value, (str, int, float, bool)) or value not in values):
                    raise ValueError('Compound source scope conflicts with exact ' + field)
        return records

    def _payload(self, value, parents, purpose):
        parents = list(dict.fromkeys(parents))
        self.tree(parents, purpose)
        nature = 'synthetic' if value.get('nature') == 'synthetic' else self._nature(parents)
        value = dict(value, revision=REVISION, purpose=purpose, nature=nature, **FLAGS)
        value['bound_record_hashes'] = {key: self.ref(key)['hash'] for key in parents}
        rights = [set(self.ref(k)['payload']['permitted_uses']) for k in parents
                  if 'permitted_uses' in self.ref(k)['payload']]
        if rights:
            value['permitted_uses'] = sorted(set.intersection(*rights))
        return value, parents

    def _retain(self, kind, value, parents, purpose):
        payload, links = self._payload(value, parents, purpose)
        record = self.ledger.append(kind, payload, links)
        return {'record': record, 'result': record['payload']}

    def _profile_payload(self, raw, declared):
        data = deepcopy(obj(raw, 'Compound profile'))
        allowed = {'name', 'definition_id', 'process', 'component_roles', 'source_ids', 'purpose'}
        if set(data) - allowed:
            raise ValueError('Unsupported compound profile fields')
        text(data.get('name'), 'Profile name'); purpose = data.setdefault('purpose', 'research')
        if purpose != 'research' or data.get('process') not in PROCESSES:
            raise ValueError('Compound profile requires a selected research moulding process')
        definition = self.ref(data.get('definition_id'), 'material_definition')
        dp = definition['payload']; material = self.ref(dp['material_id'], 'material')
        links = list(declared) + [definition['id'], material['id']] + self._sources(data.get('source_ids'), purpose)
        self.tree(links, purpose)
        grade = None
        if dp.get('grade_id'):
            grade = self.ref(dp['grade_id'], 'grade'); links.append(grade['id'])
            if grade['payload']['material_id'] != material['id']:
                raise ValueError('Compound definition grade/material identity differs')
        roles = obj(data.get('component_roles'), 'component_roles')
        components = []; chemistry_unknown = False
        if dp.get('formulation_id'):
            formulation = self.ref(dp['formulation_id'], 'formulation_revision'); links.append(formulation['id'])
            recipe = formulation['payload'].get('formulation')
            accounting = validate_formulation(recipe)
            ingredients = recipe['ingredients']
            if len(ingredients) > 64 or set(roles) != {v['id'] for v in ingredients}:
                raise ValueError('component_roles must bind every supplied ingredient exactly')
            total = sum((Fraction(str(v['amount'])) for v in ingredients), Fraction(0))
            for ingredient in ingredients:
                role = roles[ingredient['id']]
                if role not in COMPONENT_ROLES:
                    raise ValueError('Unsupported supplied component role')
                component_grade = self.ref(ingredient.get('grade_id'), 'grade'); links.append(component_grade['id'])
                if ingredient.get('material_id') not in (None, component_grade['payload']['material_id']):
                    raise ValueError('Supplied ingredient grade/material identity differs')
                exact_fraction = Fraction(str(ingredient['amount'])) / total
                fraction = float(exact_fraction)
                if exact_fraction != 0 and fraction == 0:
                    raise ValueError('Supplied compound mass fraction underflows a positive ingredient to zero')
                components.append({'ingredient_id': ingredient['id'], 'grade_id': component_grade['id'], 'role': role,
                                   'mass_fraction': fraction})
            chemistry_unknown = (any(row.get('unresolved') for row in accounting['constituents']) or
                                 any('components' not in ingredient for ingredient in ingredients))
            recipe_basis = recipe['basis']
        else:
            if grade is None or roles:
                raise ValueError('An opaque catalog compound requires an exact grade and empty component_roles')
            components = [{'ingredient_id': 'catalog_grade', 'grade_id': grade['id'], 'role': 'matrix', 'mass_fraction': 1.}]
            chemistry_unknown = True; recipe_basis = 'opaque_catalog_grade'
        components.sort(key=lambda row: row['ingredient_id'])
        if not any(c['role'] in {'matrix', 'elastomer'} and c['mass_fraction'] > 0 for c in components):
            raise ValueError('A moulding compound needs a declared matrix or elastomer phase')
        scope = {'definition_id': {definition['id']}, 'material_definition_id': {definition['id']},
                 'material_id': {material['id']} | {self.ref(c['grade_id'], 'grade')['payload']['material_id'] for c in components},
                 'grade_id': {c['grade_id'] for c in components} | ({grade['id']} if grade else set()),
                 'formulation_id': {dp.get('formulation_id')}, 'process': {data['process']}}
        self._scope(data['source_ids'], scope, purpose)
        value = {'schema': 'polyforge.compound_profile/0.1', 'input_snapshot': data, 'input_digest': digest(data),
                 'declared_parents': list(declared), 'name': data['name'], 'definition_id': definition['id'],
                 'material_id': material['id'], 'grade_id': dp.get('grade_id'), 'formulation_id': dp.get('formulation_id'),
                 'process': data['process'], 'components': components, 'recipe_basis': recipe_basis,
                 'undisclosed_constituents': chemistry_unknown,
                 'chemistry_interpretation': 'Exact supplied grade/amount declarations; undisclosed constituent chemistry is not inferred.'}
        return self._payload(value, links, purpose)

    @_reads
    def frozen_profile(self, profile_id, purpose='research'):
        record = self.ref(profile_id, 'compound_profile'); self.tree([profile_id], purpose)
        expected, links = self._profile_payload(record['payload'].get('input_snapshot'), record['payload'].get('declared_parents', []))
        if expected != record['payload'] or links != record['parents'] or purpose != expected['purpose']:
            raise ValueError('Compound profile does not reproduce its exact source recipe')
        return record

    def _batch(self, key):
        batch = self.ref(key, 'development_batch'); p = batch['payload']
        definition = self.ref(p.get('definition_id'), 'material_definition')
        lot = self.ref(p.get('lot_id'), 'lot')
        if definition['payload'].get('grade_id') != lot['payload'].get('grade_id'):
            raise ValueError('Compound batch needs the exact definition grade/lot binding')
        lineage = []; current = batch; visited = set()
        while current is not None:
            if current['id'] in visited:
                raise ValueError('Compound parent-batch genealogy contains a cycle')
            visited.add(current['id']); lineage.append(current['id'])
            cp = current['payload']
            if cp.get('definition_id') != definition['id'] or cp.get('lot_id') != lot['id']:
                raise ValueError('Compound parent batch changes exact definition or finished lot')
            current = self.ref(cp['parent_batch_id'], 'development_batch') if cp.get('parent_batch_id') else None
        return batch, definition, lot, lineage

    def _groups(self, plan, rows=None):
        partitions = plan['partition_batches']; role_for = {}
        for role in ROLES:
            for key in partitions[role]:
                if key in role_for:
                    raise ValueError('A batch cannot cross independent partition roles')
                role_for[key] = role
        keys = list(role_for)
        for row in rows or []:
            if row['batch_id'] and row['batch_id'] not in keys:
                keys.append(row['batch_id'])
        parent = {key: key for key in keys}; metadata = {}; token_owner = {}
        def find(key):
            while parent[key] != key:
                parent[key] = parent[parent[key]]; key = parent[key]
            return key
        def merge(a, b):
            aa, bb = find(a), find(b)
            if aa != bb:
                parent[max(aa, bb)] = min(aa, bb)
        per_batch = {}
        for row in rows or []:
            if not row['batch_id']:
                continue
            previous = per_batch.get(row['batch_id'])
            mapping = row['component_lot_ids']
            if previous is not None and previous != mapping:
                raise ValueError('Samples of one batch cannot declare inconsistent component lots')
            per_batch[row['batch_id']] = mapping
        for key in keys:
            batch, definition, lot, lineage = self._batch(key)
            tokens = {'batch:' + v for v in lineage} | {'lot:' + lot['id']}
            if plan['independence_unit'] == 'feedstock_lots':
                tokens |= {'feedstock:' + v for v in per_batch.get(key, {}).values() if v is not None}
            metadata[key] = {'batch': batch, 'definition': definition, 'lot': lot, 'lineage': lineage, 'tokens': sorted(tokens)}
            for token in tokens:
                if token in token_owner:
                    merge(key, token_owner[token])
                token_owner[token] = key
        components = {}
        for key in keys:
            components.setdefault(find(key), []).append(key)
        result = {}
        for values in components.values():
            roles = {role_for[v] for v in values if v in role_for}
            if len(roles) > 1:
                raise ValueError('Connected batch/lot/feedstock group crosses independent partition roles')
            tokens = sorted({t for v in values for t in metadata[v]['tokens']})
            original = sorted(v for v in values if v in role_for)
            group_id = 'compound_group:' + digest(original or tokens)
            for key in values:
                result[key] = dict(metadata[key], group_id=group_id, role=role_for.get(key), independence_keys=tokens)
        return result

    @staticmethod
    def _model_config(config):
        config = deepcopy(obj(config, 'Model configuration')); kind = config.get('kind')
        allowed = {'kind', 'seed'} | ({'alpha', 'fit_intercept'} if kind == 'ridge' else
                    {'n_estimators', 'max_depth', 'min_samples_leaf'} if kind == 'random_forest' else set())
        if kind not in {'mean', 'ridge', 'random_forest'} or set(config) - allowed:
            raise ValueError('Unsupported fixed compound learner configuration')
        seed = config.setdefault('seed', 42)
        if type(seed) is not int or not 0 <= seed < 2 ** 31:
            raise ValueError('Model seed must be a bounded integer')
        if kind == 'ridge':
            alpha = number(config.setdefault('alpha', 1.), 'Ridge alpha', 0)
            if alpha > 1e9 or type(config.setdefault('fit_intercept', True)) is not bool:
                raise ValueError('Unsupported ridge configuration')
        if kind == 'random_forest':
            for key, default, maximum in [('n_estimators', 32, 64), ('max_depth', 8, 12), ('min_samples_leaf', 2, 32)]:
                value = config.setdefault(key, default)
                if type(value) is not int or not 1 <= value <= maximum:
                    raise ValueError('Unsupported bounded forest configuration')
        return config

    def _plan_payload(self, raw, declared):
        data = deepcopy(obj(raw, 'Compound study plan'))
        allowed = {'name', 'profile_ids', 'features', 'targets', 'partition_batches', 'independence_unit', 'models', 'alpha', 'source_ids', 'purpose'}
        if set(data) - allowed:
            raise ValueError('Unsupported compound study-plan fields')
        text(data.get('name'), 'Study name'); purpose = data.setdefault('purpose', 'research')
        if purpose != 'research':
            raise ValueError('Compound studies currently support research purpose')
        profiles = [self.frozen_profile(key, purpose) for key in ids(data.get('profile_ids'), 'profile_ids', 64, True)]
        if len({p['payload']['process'] for p in profiles}) != 1:
            raise ValueError('A compound study binds one exact manufacturing process')
        features = data.get('features')
        if not isinstance(features, list) or not 1 <= len(features) <= 32:
            raise ValueError('A compound study needs1–32 declared numeric context features')
        seen = set()
        for feature in features:
            obj(feature, 'Compound feature', {'key', 'role', 'unit', 'quantity_kind', 'basis'})
            if not isinstance(feature['key'], str) or not _KEY.fullmatch(feature['key']) or feature['key'] in seen:
                raise ValueError('Compound feature keys must be distinct bounded identifiers')
            lowered = feature['key'].casefold()
            if lowered in {'response', 'responses', 'target', 'targets', 'label', 'labels', 'y', 'y_true', 'prediction', 'predicted_value'} or lowered.startswith(('response_', 'target_', 'label_', 'prediction_')):
                raise ValueError('A prospective compound feature cannot use a response/label namespace')
            seen.add(feature['key'])
            if feature['role'] not in {'process', 'ageing', 'test'} or feature['basis'] not in {'prescribed', 'actual_before_test'}:
                raise ValueError('Compound features must be prospective process/ageing/test quantities')
            if feature['quantity_kind'] not in {'generic', 'absolute_temperature', 'temperature_interval'}:
                raise ValueError('Unknown compound feature quantity kind')
            convert(0., feature['unit'], feature['unit'], feature['quantity_kind'])
            if feature['key'] in REQUIRED_UNITS and feature['unit'] != REQUIRED_UNITS[feature['key']]:
                raise ValueError('Named compound feature requires its canonical declared unit')
        targets = data.get('targets')
        if not isinstance(targets, list) or not 1 <= len(targets) <= 16:
            raise ValueError('A compound study needs1–16 property-specific targets')
        seen_targets = set()
        for target in targets:
            obj(target, 'Compound target')
            required_target = {'id', 'family', 'property', 'unit', 'method_revision', 'feature_keys', 'fixed_conditions', 'criteria'}
            if not required_target <= set(target) or set(target) - required_target - {'quantity_kind'}:
                raise ValueError('Compound target requires its exact declared fields')
            if not isinstance(target['id'], str) or not _KEY.fullmatch(target['id']) or target['id'] in seen_targets:
                raise ValueError('Compound target IDs must be distinct bounded identifiers')
            seen_targets.add(target['id'])
            for field in ('property', 'unit', 'method_revision'):
                text(target[field], 'Target ' + field)
            kind = target.get('quantity_kind', 'generic')
            if kind not in {'generic', 'absolute_temperature', 'temperature_interval'}:
                raise ValueError('Unknown target quantity kind')
            convert(0., target['unit'], target['unit'], kind)
            keys = ids(target['feature_keys'], 'Target feature_keys', 32, True)
            required = REQUIRED_FEATURES.get(target['family'])
            if required is None or not required <= set(keys) or not set(keys) <= seen:
                raise ValueError('Target is missing required family context or references an unknown feature')
            conditions = obj(target['fixed_conditions'], 'Fixed test conditions')
            fixed_required = {'conditioning_revision'} | ({'wavelength_band'} if target['family'] == 'uv' else
                    {'chemical_identity'} if target['family'] == 'chemical' else {'fixture_revision'} if target['family'] == 'sealing' else set())
            if not fixed_required <= set(conditions) or not known(conditions) or len(canonical(conditions)) > 16000:
                raise ValueError('Target requires known property-specific conditioning/exposure/fixture conditions')
            criteria = obj(target['criteria'], 'Target validation criteria', {'max_mae', 'max_rmse', 'max_interval_width',
                'min_validation_groups', 'min_test_groups', 'min_calibration_groups', 'min_coverage', 'min_baseline_improvement'})
            for key in ('max_mae', 'max_rmse', 'max_interval_width', 'min_baseline_improvement'):
                number(criteria[key], 'Criterion ' + key, 0)
            coverage = number(criteria['min_coverage'], 'Minimum coverage')
            if not 0 < coverage <= 1:
                raise ValueError('Minimum prediction coverage must lie in(0,1]')
            for key in ('min_validation_groups', 'min_test_groups', 'min_calibration_groups'):
                if type(criteria[key]) is not int or not 2 <= criteria[key] <= 1024:
                    raise ValueError('Minimum independent group counts must be2–1024')
        if any(t['id'].casefold() in {k.casefold() for k in seen} or t['property'].casefold() in {k.casefold() for k in seen} for t in targets):
            raise ValueError('A prospective feature cannot select a response target')
        partitions = obj(data.get('partition_batches'), 'partition_batches', ROLES)
        for role in ROLES:
            ids(partitions[role], 'Partition ' + role, 1024)
        if sum(map(len, partitions.values())) > 2048:
            raise ValueError('Compound batch partitions exceed2048 declarations')
        if data.get('independence_unit') not in {'compound_batch', 'feedstock_lots'}:
            raise ValueError('Select compound_batch or feedstock_lots independence')
        models = data.get('models')
        if not isinstance(models, list) or not 1 <= len(models) <= 3:
            raise ValueError('Declare1–3 fixed learner configurations')
        data['models'] = [self._model_config(m) for m in models]
        kinds = [m['kind'] for m in data['models']]
        if len(set(kinds)) != len(kinds) or 'mean' not in kinds:
            raise ValueError('Fixed learners require distinct kinds including a mean baseline')
        if not 0 < number(data.get('alpha'), 'Conformal alpha') < 1:
            raise ValueError('Conformal alpha must lie strictly between zero and one')
        links = list(declared) + [p['id'] for p in profiles] + self._sources(data.get('source_ids'), purpose)
        by_definition = {p['payload']['definition_id']: p for p in profiles}
        groups = self._groups(data)
        for key, info in groups.items():
            if info['definition']['id'] not in by_definition:
                raise ValueError('Partition batch has an unselected exact compound definition')
            links.extend(info['lineage'] + [info['lot']['id']])
        self.tree(links, purpose)
        catalog = sorted({(c['role'], c['grade_id']) for p in profiles for c in p['payload']['components']})
        if len(catalog) > 128:
            raise ValueError('Compound component catalog exceeds128 role/grade combinations')
        value = {'schema': 'polyforge.compound_study_plan/0.1', 'input_snapshot': data, 'input_digest': digest(data),
                 'declared_parents': list(declared), **deepcopy(data), 'process': profiles[0]['payload']['process'],
                 'composition_catalog': [{'role': role, 'grade_id': grade, 'feature': 'comp:' + role + ':' + grade} for role, grade in catalog],
                 'partition_group_ids': {key: info['group_id'] for key, info in groups.items()},
                 'independence_interpretation': 'Independent prepared batches/finished lots; conditional on declared feedstock.' if data['independence_unit'] == 'compound_batch'
                     else 'Prepared batches, finished lots and shared supplied-feedstock lots stay in one group.'}
        return self._payload(value, links, purpose)

    @_reads
    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported compound evidence record kind')
        obj(data, 'Compound record data')
        declared = list(ids(parents or [], 'parents', 256)); self.tree(declared, data.get('purpose', 'research'))
        if len(canonical(data).encode()) > 256 * 1024:
            raise ValueError('Compound declaration exceeds256KiB')
        payload, links = (self._profile_payload(data, declared) if kind == 'compound_profile' else self._plan_payload(data, declared))
        return self.ledger.append(kind, payload, links)

    @_reads
    def frozen_plan(self, plan_id, purpose='research'):
        record = self.ref(plan_id, 'compound_study_plan'); self.tree([plan_id], purpose)
        expected, links = self._plan_payload(record['payload'].get('input_snapshot'), record['payload'].get('declared_parents', []))
        if expected != record['payload'] or links != record['parents'] or purpose != expected['purpose']:
            raise ValueError('Compound study plan does not reproduce its exact declarations and genealogy')
        return record

    def _allowed_scope(self, plan):
        p = plan['payload']; profiles = [self.frozen_profile(k, p['purpose']) for k in p['profile_ids']]
        groups = self._groups(p)
        return {'profile_id': set(p['profile_ids']), 'definition_id': {r['payload']['definition_id'] for r in profiles},
                'material_definition_id': {r['payload']['definition_id'] for r in profiles},
                'material_id': {r['payload']['material_id'] for r in profiles} |
                    {self.ref(c['grade_id'], 'grade')['payload']['material_id']
                     for r in profiles for c in r['payload']['components']},
                'grade_id': {c['grade_id'] for r in profiles for c in r['payload']['components']} |
                    {r['payload']['grade_id'] for r in profiles if r['payload']['grade_id']},
                'formulation_id': {r['payload']['formulation_id'] for r in profiles},
                'batch_id': set(groups), 'lot_id': {g['lot']['id'] for g in groups.values()}, 'process': {p['process']}}

    def _response(self, raw, target, purpose, origin_roots=()):
        if raw is None:
            return {'value': None, 'unit': target['unit'], 'qualifier': None, 'uncertainty': None,
                    'method_revision': None, 'source_id': None, 'origin': 'unknown', 'effective_origin': 'unknown',
                    'evidence_classification': 'unknown', 'diagnostics': ['missing_response']}, []
        obj(raw, 'Compound response')
        required = {'value', 'unit', 'qualifier', 'uncertainty', 'method_revision', 'source_id'}
        if not required <= set(raw) or set(raw) - required - {'uncertainty_kind', 'coverage_factor', 'origin'}:
            raise ValueError('Compound response requires its exact declared fields')
        result = deepcopy(raw); result['reported_unit'] = raw['unit']; diagnostics = []
        if raw['qualifier'] not in {'=', '<', '<=', '>', '>=', None}:
            raise ValueError('Unknown censoring qualifier')
        source = raw['source_id']; links = []
        if source is not None:
            self.ref(source, {'source', 'evidence_artifact', 'claim'}); self.tree([source], purpose); links.append(source)
        else:
            diagnostics.append('missing_response_source')
        origin = raw.get('origin', 'unknown')
        if origin not in {'measured', 'reported_measurement', 'simulation', 'prediction', 'synthetic', 'unknown'}:
            raise ValueError('Response origin must distinguish measured, reported, simulated, predicted, synthetic and unknown values')
        source_natures = {r['payload'].get('nature') for r in self.tree(links + list(origin_roots), purpose).values()}
        effective = ('simulation' if 'simulation' in source_natures or origin == 'simulation' else
                     'prediction' if 'prediction' in source_natures or origin == 'prediction' else
                     'unknown' if origin == 'unknown' else
                     'synthetic' if 'synthetic' in source_natures or origin == 'synthetic' else origin)
        classification = ('synthetic_control' if effective == 'synthetic' else
                          'source_declared_measurement' if effective in {'measured', 'reported_measurement'} else effective)
        result.update(origin=origin, effective_origin=effective, evidence_classification=classification)
        if effective in {'simulation', 'prediction', 'unknown'}:
            diagnostics.append('not_measured_compound_evidence:' + effective)
        value = number(raw['value'], 'Response value', nullable=True)
        reported = number(raw['uncertainty'], 'Reported response uncertainty', 0, nullable=True)
        basis = raw.get('uncertainty_kind'); factor = number(raw.get('coverage_factor'), 'Coverage factor', nullable=True)
        if basis not in {'standard', 'expanded', None} or factor is not None and factor <= 0:
            raise ValueError('Uncertainty requires explicit standard/expanded basis and positive coverage factor')
        if basis == 'standard' and factor not in (None, 1.):
            raise ValueError('A standard uncertainty cannot also have a nonunit coverage factor')
        uncertainty = reported if basis == 'standard' else None
        if basis == 'expanded' and factor is not None and reported is not None:
            uncertainty = number(reported / factor, 'Normalized standard uncertainty', 0)
            if reported != 0 and uncertainty == 0:
                raise ValueError('Normalized uncertainty underflows its representable domain')
        result.update(uncertainty_kind=basis, coverage_factor=factor, reported_uncertainty=reported,
                      uncertainty_interpretation='standard_uncertainty' if uncertainty is not None else 'unknown_standard_uncertainty')
        if raw['unit'] is None:
            diagnostics.append('unknown_response_unit'); result['value'] = None; result['uncertainty'] = None
        else:
            text(raw['unit'], 'Response unit', 80)
            kind = target.get('quantity_kind', 'generic')
            result['value'] = None if value is None else convert(value, raw['unit'], target['unit'], kind)
            result['uncertainty'] = None if uncertainty is None else convert(uncertainty, raw['unit'], target['unit'],
                                        'temperature_interval' if kind in {'absolute_temperature', 'temperature_interval'} else 'generic')
            result['unit'] = target['unit']
        text(raw['method_revision'], 'Response method', nullable=True)
        if value is None:
            diagnostics.append('missing_response_value')
        if raw['qualifier'] != '=':
            diagnostics.append('censored_or_unknown_qualifier')
        if uncertainty is None:
            diagnostics.append('unknown_response_uncertainty')
        if raw['method_revision'] != target['method_revision']:
            diagnostics.append('method_revision_mismatch_or_unknown')
        result['diagnostics'] = diagnostics
        return result, links

    def _response_scope(self, response, target, scope, features, feature_specs, purpose):
        if response['source_id'] is None:
            return
        roots = [response['source_id']]
        expected = dict(scope, method_revision={target['method_revision']}, property={target['property']},
                        unit={response['unit'], target['unit'], response.get('reported_unit')})
        records = self._scope(roots, expected, purpose)
        for record in records.values():
            if record['kind'] not in {'source', 'claim', 'evidence_artifact'}:
                continue
            source_scope = record['payload'].get('scope')
            if not isinstance(source_scope, dict):
                continue
            for field in expected:
                if field in source_scope and source_scope[field] is None:
                    response['diagnostics'].append('source_' + field + '_unknown')
            if 'conditions' not in source_scope:
                continue
            declared = source_scope['conditions']
            if declared is None:
                response['diagnostics'].append('source_conditions_unknown'); continue
            obj(declared, 'Source measurement conditions')
            for name, value in declared.items():
                if not known(value):
                    response['diagnostics'].append('source_condition_unknown:' + name)
                elif name in target['fixed_conditions']:
                    if canonical(value) != canonical(target['fixed_conditions'][name]):
                        raise ValueError('Source measurement conditions conflict with the exact compound target')
                elif name in target['feature_keys']:
                    spec = feature_specs[name]
                    if isinstance(value, dict):
                        obj(value, 'Source condition quantity', {'value', 'unit'})
                        actual = convert(value['value'], value['unit'], spec['unit'], spec['quantity_kind'])
                    else:
                        actual = number(value, 'Source condition value')
                    if features[name] is None:
                        response['diagnostics'].append('source_condition_unbound:' + name)
                    elif actual != features[name]:
                        raise ValueError('Source measurement conditions conflict with the normalized compound feature')
                else:
                    response['diagnostics'].append('source_condition_unbound:' + name)

    def _parse_rows(self, plan, artifact_id, purpose, mode):
        p = plan['payload']; artifact = self.ref(artifact_id, 'evidence_artifact')
        self.tree([artifact_id, plan['id']], purpose)
        if artifact['payload']['size_bytes'] > MAX_BYTES:
            raise ValueError('Compound input exceeds8MiB')
        # The import population is known before bytes; query/confirmation may
        # add a compatible recipe/batch, whose narrower scope is checked below.
        if mode == 'dataset':
            self._scope([artifact_id], self._allowed_scope(plan), purpose)
        else:
            self._scope([artifact_id], {'process': {p['process']}}, purpose)
        document = strict_json(self.artifacts.read(artifact_id)); obj(document, 'Compound row document', {'schema', 'rows'})
        if document['schema'] != INPUT_SCHEMA or not isinstance(document['rows'], list) or len(document['rows']) > MAX_ROWS:
            raise ValueError('Compound document requires its schema and at most4096rows')
        features = {f['key']: f for f in p['features']}; targets = {t['id']: t for t in p['targets']}
        catalog = {(v['role'], v['grade_id']) for v in p['composition_catalog']}
        by_definition = {self.frozen_profile(key, purpose)['payload']['definition_id']: key for key in p['profile_ids']}
        rows = []; parents = [plan['id'], artifact_id]; seen = set(); specimens = set()
        for index, raw in enumerate(document['rows']):
            obj(raw, 'Compound row', {'case_id', 'profile_id', 'batch_id', 'sample_id', 'component_lot_ids', 'features', 'conditions', 'responses', 'source_ids'})
            case_id = text(raw['case_id'], 'Case ID', 100)
            if case_id in seen:
                raise ValueError('Compound case IDs must be distinct')
            seen.add(case_id)
            profile = self.frozen_profile(raw['profile_id'], purpose); pp = profile['payload']
            if pp['process'] != p['process'] or not {(c['role'], c['grade_id']) for c in pp['components']} <= catalog:
                raise ValueError('Compound query changes process or supplied component-grade catalog')
            if mode == 'dataset' and (profile['id'] not in p['profile_ids'] or pp['definition_id'] not in by_definition):
                raise ValueError('Dataset recipe is outside the exact frozen study population')
            source_ids = self._sources(raw['source_ids'], purpose)
            links = [profile['id']] + source_ids
            batch_id = raw['batch_id']; sample_id = text(raw['sample_id'], 'Sample ID', 100)
            lot_id = None
            if batch_id is not None:
                batch, definition, lot, lineage = self._batch(batch_id)
                if definition['id'] != pp['definition_id']:
                    raise ValueError('Compound row batch binds another exact profile definition')
                if sample_id not in {s['sample_id'] for s in batch['payload']['samples']}:
                    raise ValueError('Compound sample is outside its declared batch')
                lot_id = lot['id']; links += lineage + [lot_id]
                if mode == 'dataset' and batch_id not in p['partition_group_ids']:
                    raise ValueError('Compound row batch has no frozen partition role')
            elif mode != 'query':
                raise ValueError('Measured/confirmation compound rows require an exact batch')
            mapping = obj(raw['component_lot_ids'], 'Supplied component lot mapping')
            ingredients = {c['ingredient_id']: c for c in pp['components']}
            if set(mapping) != set(ingredients):
                raise ValueError('Component lots must account for every supplied ingredient, with null for unknown')
            for key, value in mapping.items():
                if value is None:
                    continue
                component_lot = self.ref(value, 'lot'); links.append(value)
                if component_lot['payload']['grade_id'] != ingredients[key]['grade_id']:
                    raise ValueError('Supplied component lot belongs to another exact grade')
            raw_features = obj(raw['features'], 'Compound numeric features')
            if set(raw_features) - set(features):
                raise ValueError('Compound row supplies an unknown or response-derived feature')
            normalized_features = {}; diagnostics = []
            for key, spec in features.items():
                quantity = raw_features.get(key)
                if quantity is None:
                    normalized_features[key] = None; diagnostics.append('missing_feature:' + key); continue
                obj(quantity, 'Feature quantity', {'value', 'unit', 'basis'})
                if quantity['basis'] != spec['basis']:
                    raise ValueError('Actual/prescribed feature basis differs from the frozen study')
                value = number(quantity['value'], 'Feature value', nullable=True)
                if quantity['unit'] is None or value is None:
                    normalized_features[key] = None; diagnostics.append('missing_feature:' + key)
                else:
                    normalized_features[key] = convert(value, quantity['unit'], spec['unit'], spec['quantity_kind'])
                    if key == 'test_temperature_K' and normalized_features[key] < 0:
                        raise ValueError('Test temperature is below absolute zero')
                    if key in REQUIRED_UNITS and key != 'test_temperature_K' and normalized_features[key] < 0:
                        raise ValueError('Negative exposure/shear/pressure/fraction context is unsupported')
                    if key in {'concentration_fraction', 'compression_fraction'} and normalized_features[key] > 1:
                        raise ValueError('Fraction context exceeds one')
            conditions = deepcopy(obj(raw['conditions'], 'Property-specific row conditions'))
            responses = obj(raw['responses'], 'Property responses')
            if set(conditions) - set(targets) or set(responses) - set(targets):
                raise ValueError('Unknown target in compound response or condition context')
            if mode == 'query' and responses:
                raise ValueError('Prediction queries cannot provide target responses')
            normalized_responses = {}
            for key, target in targets.items():
                condition = conditions.get(key)
                if condition is not None and (not isinstance(condition, dict) or len(canonical(condition)) > 16000):
                    raise ValueError('Row test conditions must be a bounded object or null')
                conditions.setdefault(key, None)
                response, extra = self._response(responses.get(key), target, purpose, [artifact_id] + source_ids); links.extend(extra)
                normalized_responses[key] = response
            specimen_context = digest({'batch_id': batch_id, 'profile_id': profile['id'], 'sample_id': sample_id,
                'features': normalized_features, 'conditions': conditions,
                'methods': {k: v['method_revision'] for k, v in normalized_responses.items()}})
            if specimen_context in specimens:
                raise ValueError('Duplicate specimen measurement context cannot become another independent case')
            specimens.add(specimen_context)
            scope = {'profile_id': {profile['id']}, 'definition_id': {pp['definition_id']}, 'material_definition_id': {pp['definition_id']},
                'material_id': {pp['material_id']}, 'grade_id': {c['grade_id'] for c in pp['components']} | ({pp['grade_id']} if pp['grade_id'] else set()),
                'formulation_id': {pp['formulation_id']}, 'process': {pp['process']}, 'batch_id': {batch_id},
                'lot_id': {lot_id} | {v for v in mapping.values() if v is not None}}
            # Ingredient data sheets may support the study context; they do
            # not constitute measurements of the finished compound response.
            context_scope = dict(scope, material_id=scope['material_id'] |
                {self.ref(c['grade_id'], 'grade')['payload']['material_id'] for c in pp['components']})
            self._scope([artifact_id] + source_ids, context_scope, purpose)
            for key, response in normalized_responses.items():
                self._response_scope(response, targets[key], scope, normalized_features, features, purpose)
            if any(value is None for value in mapping.values()):
                diagnostics.append('unknown_component_lot')
            row_nature = ('synthetic' if any(v['effective_origin'] == 'synthetic' for v in normalized_responses.values())
                          else self._nature(links + [artifact_id]))
            row = {'case_id': case_id, 'profile_id': profile['id'], 'batch_id': batch_id, 'sample_id': sample_id,
                'lot_id': lot_id, 'definition_id': pp['definition_id'], 'component_lot_ids': deepcopy(mapping),
                'components': deepcopy(pp['components']), 'features': normalized_features, 'conditions': conditions,
                'responses': normalized_responses, 'source_ids': source_ids,
                'nature': row_nature,
                'diagnostics': diagnostics, 'query_mode': mode == 'query', 'input_snapshot': deepcopy(raw), 'original_index': index}
            parents.extend(links); rows.append(row)
        grouped = self._groups(p, rows)
        for row in rows:
            if row['batch_id']:
                info = grouped[row['batch_id']]
                row.update(group_id=info['group_id'], role=info['role'] if mode == 'dataset' else mode,
                           independence_keys=info['independence_keys'], parent_batch_ids=info['lineage'])
            else:
                row.update(group_id='prospective:' + row['case_id'], role=mode, independence_keys=[], parent_batch_ids=[])
        self.tree(parents, purpose)
        return artifact, rows, list(dict.fromkeys(parents))

    @_reads
    def query(self, plan_id, artifact_id, purpose='research'):
        artifact, rows, _ = self._parse_rows(self.frozen_plan(plan_id, purpose), artifact_id, purpose, 'query')
        return artifact, rows

    @_reads
    def confirmation(self, plan_id, artifact_id, purpose='research'):
        artifact, rows, _ = self._parse_rows(self.frozen_plan(plan_id, purpose), artifact_id, purpose, 'confirmation')
        return artifact, rows

    def _dataset_values(self, plan, artifact, rows):
        return {'schema': 'polyforge.compound_dataset/0.1', 'plan_id': plan['id'], 'plan_hash': plan['hash'],
            'artifact_id': artifact['id'], 'artifact_hash': artifact['hash'],
            'original_artifact_id': artifact['id'], 'original_sha256': artifact['payload']['sha256'], 'row_count': len(rows),
            'profile_ids': sorted({r['profile_id'] for r in rows}), 'batch_ids': sorted({r['batch_id'] for r in rows}),
            'lot_ids': sorted({r['lot_id'] for r in rows}), 'case_ids': [r['case_id'] for r in rows],
            'source_ids': sorted({v for r in rows for v in r['source_ids']} |
                                 {v['source_id'] for r in rows for v in r['responses'].values() if v['source_id']}),
            'group_ids': sorted({r['group_id'] for r in rows}),
            'role_group_counts': {role: len({r['group_id'] for r in rows if r['role'] == role}) for role in ROLES},
            'independence_keys': sorted({key for row in rows for key in row['independence_keys']}),
            'nature': 'synthetic' if any(r['nature'] == 'synthetic' for r in rows) else 'reported',
            'evidence_classification': sorted({v['evidence_classification'] for r in rows for v in r['responses'].values()}),
            'normalized_rows_digest': digest(rows), 'status': 'retained_compound_evidence' if rows else 'blocked_no_compound_measurements'}

    @_reads
    def imported(self, data):
        obj(data, 'Compound import')
        if set(data) - {'plan_id', 'artifact_id', 'purpose'}:
            raise ValueError('Unsupported compound import fields')
        purpose = data.get('purpose', 'research'); plan = self.frozen_plan(data.get('plan_id'), purpose)
        artifact, rows, parents = self._parse_rows(plan, data.get('artifact_id'), purpose, 'dataset')
        content = canonical(rows).encode()
        if len(content) > 32 * 1024 * 1024:
            raise ValueError('Normalized compound data exceeds32MiB')
        with self.ledger.transaction():
            nature = 'synthetic' if any(r['nature'] == 'synthetic' for r in rows) else self._nature(parents)
            normalized = self.artifacts.put(content, 'normalized-compound-rows.json', 'application/json', parents,
                {'nature': nature, 'permitted_uses': [purpose], 'capture_channel': 'transformation'})
            value = dict(self._dataset_values(plan, artifact, rows), normalized_artifact_id=normalized['id'],
                         normalized_sha256=normalized['payload']['sha256'])
            return self._retain('compound_dataset', value, parents + [normalized['id']], purpose)

    @_reads
    def load(self, dataset_id, purpose='research'):
        record = self.ref(dataset_id, 'compound_dataset'); self.tree([dataset_id], purpose); p = record['payload']
        plan = self.frozen_plan(p['plan_id'], purpose)
        artifact, rows, parents = self._parse_rows(plan, p['original_artifact_id'], purpose, 'dataset')
        normalized = self.ref(p['normalized_artifact_id'], 'evidence_artifact')
        self.tree([normalized['id']], purpose)
        if (self.artifacts.read(normalized['id']) != canonical(rows).encode() or
                normalized['payload']['sha256'] != p['normalized_sha256']):
            raise ValueError('Compound normalized rows cannot reproduce original source bytes')
        expected, links = self._payload(dict(self._dataset_values(plan, artifact, rows), normalized_artifact_id=normalized['id'],
            normalized_sha256=normalized['payload']['sha256']), parents + [normalized['id']], purpose)
        if p != expected or record['parents'] != links:
            raise ValueError('Compound dataset cannot reproduce its original evidence and genealogy')
        return record, rows

    @_reads
    def view(self, plan_record, normalized_rows, target_id):
        plan = self.frozen_plan(plan_record['id'], plan_record['payload']['purpose']); p = plan['payload']
        found = [t for t in p['targets'] if t['id'] == target_id]
        if len(found) != 1:
            raise ValueError('Target must identify one frozen compound response')
        target = found[0]; catalog = p['composition_catalog']; keys = target['feature_keys']
        names = [v['feature'] for v in catalog] + keys
        matrix = []; labels = []; exclusions = []; feature_exclusions = []; eligible = []; feature_eligible = []
        profiles = {}
        for row in normalized_rows:
            profiles[row['profile_id']] = self.frozen_profile(row['profile_id'], p['purpose'])
            fractions = {}
            for c in row['components']:
                pair = (c['role'], c['grade_id']); fractions[pair] = fractions.get(pair, 0.) + c['mass_fraction']
            values = [fractions.get((c['role'], c['grade_id']), 0.) for c in catalog] + [row['features'].get(k) for k in keys]
            reasons = ['missing_feature:' + key for key in keys if row['features'].get(key) is None]
            if not known(row['conditions'].get(target_id)) or row['conditions'].get(target_id) != target['fixed_conditions']:
                reasons.append('test_condition_mismatch_or_unknown')
            if p['independence_unit'] == 'feedstock_lots' and any(v is None for v in row['component_lot_ids'].values()):
                reasons.append('unknown_feedstock_lot_for_selected_independence')
            if reasons:
                feature_exclusions.append({'case_id': row['case_id'], 'reasons': list(reasons)})
            else:
                feature_eligible.append(row['case_id'])
            response = row['responses'][target_id]
            all_reasons = reasons + response['diagnostics']
            if not all_reasons:
                eligible.append(row['case_id']); labels.append(response['value'])
            else:
                labels.append(None); exclusions.append({'case_id': row['case_id'], 'reasons': list(dict.fromkeys(all_reasons))})
            matrix.append([np.nan if v is None else v for v in values])
        return {'plan': plan, 'target': deepcopy(target), 'rows': deepcopy(normalized_rows),
            'row_ids': [r['case_id'] for r in normalized_rows], 'feature_names': names,
            'matrix': np.asarray(matrix, dtype=float).reshape((len(matrix), len(names))), 'labels': labels,
            'roles': {role: [r['case_id'] for r in normalized_rows if r['role'] == role] for role in ROLES},
            'groups': {r['case_id']: r['group_id'] for r in normalized_rows},
            'exclusions': exclusions, 'eligible_case_ids': eligible, 'feature_eligible_case_ids': feature_eligible,
            'feature_exclusions': feature_exclusions, 'profiles': profiles, 'composition_catalog': deepcopy(catalog), 'purpose': p['purpose'],
            'evidence_classification': sorted({'synthetic_control' if r['nature'] == 'synthetic' else
                r['responses'][target_id]['evidence_classification'] for r in normalized_rows}),
            'actual_measurement_case_ids': [r['case_id'] for r in normalized_rows if r['case_id'] in eligible and
                r['nature'] != 'synthetic' and r['responses'][target_id]['effective_origin'] in {'measured', 'reported_measurement'}]}

    @_reads
    def materialize(self, dataset_id, target_id, purpose='research'):
        dataset, rows = self.load(dataset_id, purpose)
        return dict(self.view(self.frozen_plan(dataset['payload']['plan_id'], purpose), rows, target_id), dataset=dataset)

    @_reads
    def audit(self, data):
        if set(obj(data, 'Compound audit')) - {'dataset_id', 'purpose'}:
            raise ValueError('Unsupported compound audit fields')
        purpose = data.get('purpose', 'research'); dataset, rows = self.load(data.get('dataset_id'), purpose)
        plan = self.frozen_plan(dataset['payload']['plan_id'], purpose); targets = {}
        for target in plan['payload']['targets']:
            view = self.view(plan, rows, target['id']); good = set(view['eligible_case_ids'])
            counts = {role: len({r['group_id'] for r in rows if r['role'] == role and r['case_id'] in good}) for role in ROLES}
            ready = counts['train'] >= 3 and sum(r['case_id'] in good and r['role'] == 'train' for r in rows) >= 4
            targets[target['id']] = {'eligible_rows': len(good), 'excluded_rows': len(view['exclusions']),
                'role_group_counts': counts, 'exclusions': view['exclusions'], 'training_data_ready': ready,
                'evidence_classification': view['evidence_classification'],
                'actual_measurement_rows': len(view['actual_measurement_case_ids']),
                'missing_response_values': sum(r['responses'][target['id']]['value'] is None for r in rows),
                'censored_or_unknown_qualifiers': sum(r['responses'][target['id']]['qualifier'] != '=' for r in rows)}
        value = {'schema': 'polyforge.compound_evidence_audit/0.1', 'dataset_id': dataset['id'], 'plan_id': plan['id'],
            'status': 'research_data_ready' if rows and all(t['training_data_ready'] for t in targets.values()) else 'blocked_missing_compound_evidence',
            'row_count': len(rows), 'targets': targets,
            'actual_compound_evidence_present': any(self.view(plan, rows, t['id'])['actual_measurement_case_ids'] for t in plan['payload']['targets']),
            'interpretation': 'Row genealogy and declared source context only; experiment authenticity and material qualification remain unestablished.'}
        return self._retain('compound_evidence_audit', value, [dataset['id'], plan['id']], purpose)

    @_reads
    def collection(self, data):
        if set(obj(data, 'Compound collection')) - {'plan_id', 'purpose'}:
            raise ValueError('Unsupported compound collection fields')
        purpose = data.get('purpose', 'research'); plan = self.frozen_plan(data.get('plan_id'), purpose); p = plan['payload']
        profiles = {self.frozen_profile(k, purpose)['payload']['definition_id']: self.frozen_profile(k, purpose) for k in p['profile_ids']}
        rows = []
        for role in ROLES:
            for batch_id in p['partition_batches'][role]:
                batch, definition, _, _ = self._batch(batch_id); profile = profiles[definition['id']]
                for sample in batch['payload']['samples']:
                    rows.append({'case_id': 'collect_' + str(len(rows) + 1), 'profile_id': profile['id'], 'batch_id': batch_id,
                        'sample_id': sample['sample_id'], 'component_lot_ids': {c['ingredient_id']: None for c in profile['payload']['components']},
                        'features': {f['key']: {'value': None, 'unit': f['unit'], 'basis': f['basis']} for f in p['features']},
                        'conditions': {t['id']: None for t in p['targets']},
                        'responses': {t['id']: {'value': None, 'unit': t['unit'], 'qualifier': None, 'uncertainty': None,
                            'origin': 'unknown',
                            'uncertainty_kind': None, 'coverage_factor': None,
                            'method_revision': None, 'source_id': None} for t in p['targets']}, 'source_ids': p['source_ids']})
        raw = canonical({'schema': INPUT_SCHEMA, 'rows': rows}).encode()
        output = io.StringIO(); writer = csv.writer(output); writer.writerow(['case_id', 'batch_id', 'sample_id', 'target_id', 'value', 'unit', 'qualifier', 'origin', 'uncertainty', 'uncertainty_kind', 'coverage_factor', 'method_revision', 'source_id'])
        for row in rows:
            for t in p['targets']:
                writer.writerow([row['case_id'], row['batch_id'], row['sample_id'], t['id'], '', t['unit'], '', 'unknown', '', '', '', '', ''])
        with self.ledger.transaction():
            artifacts = [self.artifacts.put(content, filename, media, [plan['id']], {'nature': self._nature([plan['id']]),
                         'permitted_uses': [purpose], 'capture_channel': 'transformation'})
                for content, filename, media in [(raw, 'compound-collection-template.json', 'application/json'),
                    (output.getvalue().encode(), 'compound-response-collection.csv', 'text/csv')]]
            return self._retain('compound_collection_template', {'schema': 'polyforge.compound_collection_template/0.1',
                'status': 'prepared_blank_collection', 'plan_id': plan['id'], 'case_count': len(rows),
                'artifact_ids': [r['id'] for r in artifacts], 'physical_values_created': False,
                'missing_input_fields': ['component lots', 'actual/prescribed context values', 'test conditions', 'responses', 'uncertainty', 'method and source evidence']},
                [plan['id']] + [r['id'] for r in artifacts], purpose)

    @_reads
    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported compound evidence operation')
        return {'import_compound_evidence': self.imported, 'audit_compound_evidence': self.audit,
                'prepare_compound_collection': self.collection}[operation](data)

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
            ('compound_profile', 'compound_study_plan', 'compound_dataset', 'compound_evidence_audit', 'compound_collection_template')}, **FLAGS}
