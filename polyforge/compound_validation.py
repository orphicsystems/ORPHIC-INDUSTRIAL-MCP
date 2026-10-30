"""Prospective compound prediction checks against newly retained measurements.

Retention chronology establishes the order in this ledger. It does not prove
external blinding, authenticate a laboratory, or qualify a manufactured part.
"""
from copy import deepcopy
from fractions import Fraction
import hashlib
import math
from pathlib import Path

from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset()
OPERATIONS = frozenset({'freeze_compound_confirmation', 'assess_compound_confirmation',
                        'verify_compound_confirmation'})
REVISION = 'polyforge.compound_confirmation/0.1'
FLAGS = {'production_authorized': False, 'procurement_authorized': False,
         'machine_write_enabled': False, 'motion_authorized': False,
         'physical_execution_authorized': False, 'physical_qualification_established': False,
         'physical_authenticity_established': False, 'external_message_sent': False}
OBSERVED_KINDS = frozenset({'observation', 'inspection', 'external_lab_report',
    'external_report_measurement', 'compound_dataset', 'compound_confirmation_plan',
    'compound_confirmation_assessment', 'model_validation', 'qualification_evaluation',
    'development_trial_assessment', 'release_decision', 'material_dataset'})


def _object(value, name):
    if not isinstance(value, dict):
        raise ValueError(name + ' requires an object')
    return value


def _text(value, name, limit=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(name + ' requires bounded nonempty text')
    return value


def _number(value, name, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + ' requires a finite number')
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        raise ValueError(name + ' is outside its supported bounds')
    return value


def _fraction(value):
    return Fraction(str(_number(value, 'Retained numeric value')))


def _as_float(value):
    try:
        result = float(value)
    except OverflowError:
        return None
    return result if math.isfinite(result) else None


class CompoundValidation:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger

    def ref(self, key, kind=None):
        record = self.ledger.get(_text(key, 'Record ID', 300))
        if digest({k: v for k, v in record.items() if k not in {'sequence', 'hash'}}) != record['hash']:
            raise ValueError('Compound confirmation source record hash differs')
        if kind is not None and record['kind'] != kind:
            raise ValueError('Compound confirmation reference requires ' + kind)
        return record

    def tree(self, roots, purpose):
        pending, records = list(dict.fromkeys(roots)), {}
        while pending:
            key = pending.pop()
            if key in records:
                continue
            if len(records) >= 8192:
                raise ValueError('Compound confirmation ancestry exceeds8192records')
            record = self.ref(key)
            records[key] = record
            pending.extend(record['parents'])
        require_use(self.ledger, list(records), purpose)
        return records

    def sources(self, keys):
        if not isinstance(keys, list) or not 1 <= len(keys) <= 64 or len(keys) != len(set(keys)):
            raise ValueError('Confirmation requires1–64distinct sources')
        for key in keys:
            if self.ref(key)['kind'] not in {'source', 'evidence_artifact', 'claim'}:
                raise ValueError('Confirmation sources require original source evidence')
        return list(keys)

    def payload(self, value, parents, purpose):
        parents = list(dict.fromkeys(parents))
        records = self.tree(parents, purpose)
        result = dict(value, revision=REVISION, purpose=purpose,
                      nature=derived_nature(self.ledger, parents, default='reported'),
                      qualification='NOT_QUALIFIED', research_only=True, **FLAGS)
        rights = [set(records[key]['payload']['permitted_uses']) for key in parents
                  if 'permitted_uses' in records[key]['payload']]
        if rights:
            result['permitted_uses'] = sorted(set.intersection(*rights))
        return result, parents

    def retain(self, kind, payload, parents, purpose):
        value, links = self.payload(payload, parents, purpose)
        record = self.ledger.append(kind, value, links)
        return {'record': record, 'result': record['payload']}

    def _input(self, data, fields):
        data = deepcopy(_object(data, 'Compound confirmation input'))
        if set(data) - set(fields) - {'purpose'}:
            raise ValueError('Unsupported compound confirmation fields')
        if len(canonical(data).encode()) > 64 * 1024:
            raise ValueError('Compound confirmation input exceeds64KiB')
        data.setdefault('purpose', 'research')
        if data['purpose'] != 'research':
            raise ValueError('Compound confirmation currently supports research use')
        return data

    def _identity(self):
        return {'revision': REVISION,
                'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}

    def _batch_keys(self, row, independence):
        """Keys for the declared independent preparation, including genealogy."""
        batch_id = row.get('batch_id')
        if batch_id is None:
            return set()
        pending, keys = [batch_id], set()
        while pending:
            key = pending.pop()
            if key in keys:
                continue
            record = self.ref(key)
            if record['kind'] != 'development_batch':
                raise ValueError('Confirmation batch requires an exact development batch')
            keys.add(key)
            if record['payload'].get('lot_id'):
                keys.add(self.ref(record['payload']['lot_id'], 'lot')['id'])
            if record['payload'].get('parent_batch_id'):
                pending.append(record['payload']['parent_batch_id'])
            if len(keys) > 256:
                raise ValueError('Confirmation batch ancestry exceeds256identities')
        if independence == 'feedstock_lots':
            for key in row.get('component_lot_ids', {}).values():
                if key is not None:
                    keys.add(self.ref(key, 'lot')['id'])
        return keys

    def _observed(self, cutoff, purpose):
        records = [r for r in self.ledger.list() if r['sequence'] <= cutoff]
        by_id = {r['id']: r for r in records}
        observed = set()
        for record in records:
            if record['kind'] not in OBSERVED_KINDS:
                continue
            if (record['kind'] == 'compound_confirmation_plan' and
                    record['payload'].get('status') != 'frozen_awaiting_measurements'):
                continue
            # Inspect immutable metadata/ancestry, never restricted raw bytes.
            pending, visited = [record['id']], set()
            while pending:
                key = pending.pop()
                if key in visited:
                    continue
                visited.add(key)
                item = self.ref(key)
                if key not in by_id:
                    raise ValueError('Earlier evidence has future record ancestry')
                if item['kind'] in {'development_batch', 'lot'}:
                    observed.add(key)
                pending.extend(item['parents'])
                if len(visited) > 8192:
                    raise ValueError('Observed compound evidence ancestry exceeds8192records')
            for field in ('batch_ids', 'lot_ids', 'component_lot_ids'):
                values = record['payload'].get(field, [])
                if isinstance(values, dict):
                    values = list(values.values())
                if isinstance(values, list):
                    observed.update(key for key in values if isinstance(key, str))
        return observed

    def _freeze(self, data, cutoff, recompute=True):
        p = self._input(data, {'name', 'prediction_id', 'target_ids', 'source_ids', 'uncertainty_factor'})
        _text(p.get('name'), 'Confirmation name')
        p.setdefault('uncertainty_factor', 1.)
        _number(p['uncertainty_factor'], 'Uncertainty factor', .01, 10.)
        sources = self.sources(p.get('source_ids'))
        prediction = self.service.compound_models.checked(p.get('prediction_id'), p['purpose'], recompute=recompute)
        if prediction['kind'] != 'compound_property_prediction':
            raise ValueError('Confirmation requires retained compound property predictions')
        q = prediction['payload']
        fit = self.ref(q['fit_id'], 'compound_model_fit')
        plan = self.service.compound_evidence.frozen_plan(q['plan_id'], p['purpose'])
        artifact, rows = self.service.compound_evidence.query(plan['id'], q['query_artifact_id'], p['purpose'])
        parents = [prediction['id'], fit['id'], plan['id'], artifact['id']] + sources
        self.tree(parents, p['purpose'])
        if max(self.ref(key)['sequence'] for key in parents) > cutoff:
            raise ValueError('Confirmation cannot bind future inputs')
        targets = {t['id']: t for t in plan['payload']['targets']}
        selected = p.setdefault('target_ids', list(targets))
        if (not isinstance(selected, list) or not selected or len(selected) != len(set(selected))
                or not set(selected) <= set(targets)):
            raise ValueError('Confirmation target_ids require distinct frozen target identities')
        predictions = q['predictions_by_target']
        by_target = {}
        gaps = []
        for target in selected:
            values = predictions.get(target, [])
            mapping = {r['case_id']: r for r in values}
            if len(mapping) != len(values) or set(mapping) != {r['case_id'] for r in rows}:
                raise ValueError('Prediction cases differ from the original query')
            by_target[target] = mapping
        observed = self._observed(cutoff, p['purpose'])
        forbidden = set()
        for values in plan['payload']['partition_batches'].values():
            for key in values:
                forbidden.update(self._batch_keys({'batch_id': key}, plan['payload']['independence_unit']))
        for row in rows:
            batch = row.get('batch_id')
            if batch is None:
                gaps.append({'case_id': row['case_id'], 'reason': 'missing_planned_batch'})
                continue
            keys = self._batch_keys(row, plan['payload']['independence_unit'])
            if keys.intersection(observed | forbidden):
                raise ValueError('Confirmation preparation/lot has already been observed or assigned to model development')
            parents.extend(sorted(keys))
            if not row.get('group_id'):
                gaps.append({'case_id': row['case_id'], 'reason': 'unknown_independent_group'})
            for target in selected:
                value = by_target[target][row['case_id']]
                for field in ('prediction', 'interval_radius'):
                    if value.get(field) is None:
                        gaps.append({'case_id': row['case_id'], 'target_id': target,
                                     'reason': 'unavailable_' + field})
                    else:
                        _number(value[field], 'Frozen ' + field, 0 if field == 'interval_radius' else None)
        for target in selected:
            groups = {row['group_id'] for row in rows if row.get('group_id')}
            minimum = targets[target]['criteria']['min_test_groups']
            if len(groups) < minimum:
                gaps.append({'target_id': target, 'reason': 'insufficient_fresh_independent_groups',
                             'required': minimum, 'declared': len(groups)})
        bindings = {r['case_id']: {key: deepcopy(r.get(key)) for key in
                    ('profile_id', 'batch_id', 'sample_id', 'component_lot_ids', 'group_id', 'features', 'conditions')}
                    for r in rows}
        payload = {'schema': REVISION, 'name': p['name'], 'input_snapshot': p, 'input_digest': digest(p),
            'status': 'blocked_missing_bindings' if gaps else 'frozen_awaiting_measurements',
            'prediction_id': prediction['id'], 'prediction_hash': prediction['hash'],
            'fit_id': fit['id'], 'fit_hash': fit['hash'], 'study_plan_id': plan['id'], 'study_plan_hash': plan['hash'],
            'target_ids': selected, 'case_bindings': bindings, 'prediction_digest': digest(predictions),
            'retention_cutoff_sequence': cutoff, 'uncertainty_factor': p['uncertainty_factor'], 'gaps': gaps,
            'method_identity': self._identity(),
            'chronology_scope': 'Unobserved in this retained ledger before the frozen prediction; external blinding is not authenticated.'}
        return self.payload(payload, parents, p['purpose'])

    def freeze(self, data):
        p = self._input(data, {'name', 'prediction_id', 'target_ids', 'source_ids', 'uncertainty_factor'})
        p.setdefault('uncertainty_factor', 1.)
        prediction = self.ref(p.get('prediction_id'), 'compound_property_prediction')
        study = self.ref(prediction['payload']['plan_id'], 'compound_study_plan')
        p.setdefault('target_ids', [t['id'] for t in study['payload']['targets']])
        # Repeated identical preparation is idempotent; an earlier different
        # preparation still consumes its independent cases.
        def existing():
            for record in self.ledger.list('compound_confirmation_plan'):
                if canonical(record['payload']['input_snapshot']) == canonical(p):
                    return record
            return None
        prior = existing()
        if prior is not None:
            checked = self.checked_plan(prior['id'], p['purpose'])
            return {'record': checked, 'result': checked['payload']}
        cutoff = max((r['sequence'] for r in self.ledger.list()), default=0)
        payload, parents = self._freeze(p, cutoff)
        # Numerical replay runs outside the SQLite writer transaction. Once
        # locked, recheck newly observed evidence before consuming fresh cases.
        with self.ledger.transaction():
            prior = existing()
            if prior is None:
                latest = max((r['sequence'] for r in self.ledger.list()), default=0)
                if latest != cutoff:
                    payload, parents = self._freeze(p, latest, recompute=False)
                record = self.ledger.append('compound_confirmation_plan', payload, parents)
        if prior is not None:
            record = self.checked_plan(prior['id'], p['purpose'])
        return {'record': record, 'result': record['payload']}

    def checked_plan(self, identity, purpose='research'):
        record = self.ref(identity, 'compound_confirmation_plan')
        self.tree([record['id']], purpose)
        p = record['payload']
        cutoff = p.get('retention_cutoff_sequence')
        if isinstance(cutoff, bool) or not isinstance(cutoff, int) or cutoff != record['sequence'] - 1:
            raise ValueError('Confirmation retention chronology differs from its original position')
        expected, parents = self._freeze(p['input_snapshot'], cutoff)
        if canonical(p) != canonical(expected) or record['parents'] != parents:
            raise ValueError('Confirmation plan cannot reproduce its original predictions and scope')
        return record

    def measurement_source(self, source_id, frozen, purpose='research'):
        """Require original outcome bytes first retained after the prediction.

        A different record ID cannot reset byte history or hide earlier data in
        its ancestry. Older textual protocol declarations remain context; raw
        measurement bytes must be retained separately from older file inputs.
        """
        source = self.ref(source_id, 'evidence_artifact')
        records = self.tree([source_id], purpose)
        if source['sequence'] <= frozen['sequence']:
            raise ValueError('Original confirmation measurement source predates frozen predictions')
        older = [r for r in self.ledger.list('evidence_artifact') if r['sequence'] <= frozen['sequence']]
        older_hashes = {r['payload']['sha256'] for r in older}
        for record in records.values():
            if record['kind'] != 'evidence_artifact':
                continue
            if record['sequence'] <= frozen['sequence']:
                raise ValueError('Original measurement artifact ancestor predates frozen predictions')
            if record['payload']['sha256'] in older_hashes:
                raise ValueError('Original measurement bytes were already retained before frozen predictions')
        for record in records.values():
            if record['kind'] == 'evidence_artifact':
                self.service.artifacts.read(record['id'])
        return source

    def _assess(self, data):
        p = self._input(data, {'plan_id', 'artifact_id'})
        frozen = self.checked_plan(p.get('plan_id'), p['purpose'])
        f = frozen['payload']
        if f['status'] != 'frozen_awaiting_measurements':
            raise ValueError('Confirmation requires complete frozen prediction/batch bindings')
        artifact = self.ref(p.get('artifact_id'), 'evidence_artifact')
        self.tree([artifact['id']], p['purpose'])
        if artifact['sequence'] <= frozen['sequence']:
            raise ValueError('Confirmation outcomes must be retained after their frozen predictions')
        artifact, rows = self.service.compound_evidence.confirmation(f['study_plan_id'], artifact['id'], p['purpose'])
        supplied = {r['case_id']: r for r in rows}
        if len(supplied) != len(rows) or set(supplied) - set(f['case_bindings']):
            raise ValueError('Confirmation contains duplicate or unplanned cases')
        for key, row in supplied.items():
            for field, value in f['case_bindings'][key].items():
                if canonical(row.get(field)) != canonical(value):
                    raise ValueError('Confirmation ' + field + ' differs from the exact frozen case')
        plan = self.service.compound_evidence.frozen_plan(f['study_plan_id'], p['purpose'])
        fit = self.ref(f['fit_id'], 'compound_model_fit')
        prediction = self.ref(f['prediction_id'], 'compound_property_prediction')
        parents = [frozen['id'], artifact['id'], fit['id'], prediction['id']]
        outcomes = {}
        for target_id in f['target_ids']:
            view = self.service.compound_evidence.view(plan, rows, target_id)
            target = view['target']
            allowed = set(view['eligible_case_ids'])
            predictions = {r['case_id']: r for r in prediction['payload']['predictions_by_target'][target_id]}
            records = []
            for case_id, binding in f['case_bindings'].items():
                row = supplied.get(case_id)
                forecast = predictions[case_id]
                response = {} if row is None else row['responses'].get(target_id, {})
                reasons = []
                if row is None:
                    reasons.append('missing_case')
                elif case_id not in allowed:
                    reasons.extend(next((e['reasons'] for e in view.get('exclusions', [])
                                         if e['case_id'] == case_id), ['incomplete_response_context']))
                source_id = response.get('source_id')
                if source_id is None:
                    reasons.append('missing_original_measurement_source')
                else:
                    source = self.measurement_source(source_id, frozen, p['purpose'])
                    parents.append(source_id)
                value = response.get('value')
                uncertainty = response.get('uncertainty')
                if value is None or uncertainty is None or response.get('qualifier') != '=':
                    reasons.append('missing_or_censored_value_or_uncertainty')
                item = {'case_id': case_id, 'group_id': binding['group_id'], 'profile_id': binding['profile_id'],
                        'batch_id': binding['batch_id'], 'sample_id': binding['sample_id'],
                        'prediction': forecast['prediction'], 'interval_radius': forecast['interval_radius'],
                        'reported_value': value, 'standard_uncertainty': uncertainty,
                        'source_id': source_id, 'reasons': list(dict.fromkeys(reasons)), 'complete': not reasons,
                        'absolute_error': None, 'measurement_interval_contained': None}
                if not reasons:
                    mean, radius = _fraction(forecast['prediction']), _fraction(forecast['interval_radius'])
                    observed, margin = _fraction(value), _fraction(uncertainty) * _fraction(f['uncertainty_factor'])
                    item['absolute_error'] = _as_float(abs(mean - observed))
                    item['measurement_interval_contained'] = mean - radius <= observed - margin and observed + margin <= mean + radius
                    if item['absolute_error'] is None:
                        item['complete'] = False
                        item['reasons'].append('numeric_range_unresolved')
                records.append(item)
            complete = [r for r in records if r['complete']]
            grouped = {}
            for item in records:
                grouped.setdefault(item['group_id'], []).append(item)
            complete_groups = [values for values in grouped.values() if all(v['complete'] for v in values)]
            errors = [abs(_fraction(r['prediction']) - _fraction(r['reported_value'])) for r in complete]
            exact_mae = sum(errors, Fraction()) / len(errors) if errors else None
            exact_mse = sum((e * e for e in errors), Fraction()) / len(errors) if errors else None
            mae = _as_float(exact_mae) if exact_mae is not None else None
            rmse = None if not errors else _as_float(math.hypot(*(float(v) for v in errors)) / math.sqrt(len(errors)))
            group_mae = None if not complete_groups else _as_float(sum(
                (sum((abs(_fraction(v['prediction']) - _fraction(v['reported_value'])) for v in values), Fraction()) / len(values)
                 for values in complete_groups), Fraction()) / len(complete_groups))
            exact_coverage = None if not grouped else Fraction(sum(all(v['complete'] and v['measurement_interval_contained']
                                                      for v in values) for values in grouped.values()), len(grouped))
            coverage = None if exact_coverage is None else float(exact_coverage)
            width = max((_fraction(v['interval_radius']) * 2 for v in records), default=Fraction())
            thresholds = target['criteria']
            checks = {
                'all_planned_cases_complete': len(complete) == len(records),
                'independent_groups_sufficient': len(complete_groups) >= thresholds['min_test_groups'],
                'mae_within_limit': exact_mae is not None and exact_mae <= _fraction(thresholds['max_mae']),
                'rmse_within_limit': exact_mse is not None and exact_mse <= _fraction(thresholds['max_rmse']) ** 2,
                'interval_width_within_limit': width <= _fraction(thresholds['max_interval_width']),
                'group_coverage_sufficient': exact_coverage is not None and exact_coverage >= _fraction(thresholds['min_coverage']),
                'retrospective_model_criteria_met': fit['payload']['target_results'][target_id].get('criteria_passed') is True}
            outcomes[target_id] = {'property': target['property'], 'unit': target['unit'], 'method_revision': target['method_revision'],
                'case_count': len(records), 'complete_cases': len(complete), 'independent_groups': len(complete_groups),
                'mae': mae, 'rmse': rmse, 'group_balanced_mae': group_mae, 'group_coverage': coverage,
                'maximum_interval_width': _as_float(width), 'criteria': checks, 'criteria_passed': all(checks.values()),
                'rows': records, 'thresholds': deepcopy(thresholds)}
        all_passed = all(r['criteria_passed'] for r in outcomes.values())
        incomplete = any(not r['criteria']['all_planned_cases_complete'] for r in outcomes.values())
        value = {'schema': 'polyforge.compound_confirmation_assessment/0.1',
            'status': 'incomplete' if incomplete else 'confirmation_criteria_met' if all_passed else 'confirmation_failed',
            'plan_id': frozen['id'], 'plan_hash': frozen['hash'], 'artifact_id': artifact['id'], 'artifact_hash': artifact['hash'],
            'input_snapshot': p, 'input_digest': digest(p), 'target_results': outcomes,
            'all_numerical_criteria_met': all_passed, 'uncertainty_factor': f['uncertainty_factor'],
            'method_identity': self._identity(),
            'validation_scope': 'Exact frozen compound profiles, batches, conditions and declared independent-group population; source authenticity and part qualification are separate.'}
        result, parents = self.payload(value, parents, p['purpose'])
        if any(r.get('nature') == 'synthetic' or any(v.get('origin') == 'synthetic' or
               v.get('effective_origin') == 'synthetic' for v in r.get('responses', {}).values()) for r in rows):
            result['nature'] = 'synthetic'
        result['reported_prediction_validation_passed'] = all_passed and result['nature'] != 'synthetic'
        result['actual_compound_validation_established'] = False
        result['evidence_status'] = 'synthetic_control' if result['nature'] == 'synthetic' else 'source_reported_unverified'
        return result, parents

    def assess(self, data):
        payload, parents = self._assess(data)
        record = self.ledger.append('compound_confirmation_assessment', payload, parents)
        return {'record': record, 'result': record['payload']}

    def verify(self, data):
        p = self._input(data, {'result_id'})
        record = self.ref(p.get('result_id'), 'compound_confirmation_assessment')
        self.tree([record['id']], p['purpose'])
        expected, parents = self._assess(record['payload']['input_snapshot'])
        if canonical(record['payload']) != canonical(expected) or record['parents'] != parents:
            raise ValueError('Compound confirmation cannot reproduce original measurements and criteria')
        return self.retain('compound_confirmation_verification', {'schema': 'polyforge.compound_confirmation_verification/0.1',
            'status': 'verified_computation', 'result_id': record['id'], 'result_hash': record['hash'],
            'verified_digest': digest(record['payload']), 'all_numerical_criteria_met': expected['all_numerical_criteria_met'],
            'verification_scope': 'Original source and chronological bindings plus grouped numerical comparisons; not external authenticity.'},
            [record['id']], p['purpose'])

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported compound confirmation operation')
        return {'freeze_compound_confirmation': self.freeze, 'assess_compound_confirmation': self.assess,
                'verify_compound_confirmation': self.verify}[operation](data)

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
            ('compound_confirmation_plan', 'compound_confirmation_assessment', 'compound_confirmation_verification')},
            'physical_qualification_established': False, 'external_blinding_authenticated': False, **FLAGS}
