"""Exact-compound research learners with independent grouped acceptance gates.

The existing isolated numeric learner fits fixed inexpensive candidates. This
host binds original recipes/process/test evidence, selects on validation groups,
withholds unsupported queries and replays original computations. Numeric
agreement never authenticates laboratory data or releases a compound.
"""
from copy import deepcopy
from fractions import Fraction
import base64
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from .json_input import finite_float
from .ledger import canonical, digest
from .materials import derived_nature
from .ml_worker import MaterialsWorker, encode_matrix

KINDS = frozenset()
OPERATIONS = frozenset({'fit_compound_models', 'predict_compound_properties', 'verify_compound_models'})
REVISION = 'polyforge.compound_models/0.1'
ROLES = ('train', 'validation', 'calibration', 'test')
MAX_QUERIES = 256
FLAGS = {'research_only': True, 'actual_compound_validation_established': False,
         'physical_qualification_established': False, 'physical_execution_authorized': False,
         'production_authorized': False, 'procurement_authorized': False,
         'machine_write_enabled': False, 'external_message_sent': False,
         'qualification': 'NOT_QUALIFIED'}


def _object(value, name, fields=None):
    if not isinstance(value, dict) or fields is not None and set(value) != set(fields):
        raise ValueError(name + ' requires its exact object fields')
    return value


def _text(value, name):
    if not isinstance(value, str) or not value.strip() or len(value) > 400:
        raise ValueError(name + ' requires bounded nonempty text')
    return value


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + ' requires a finite number')
    return float(value)


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate compound-model artifact key')
            result[key] = value
        return result
    def constant(_):
        raise ValueError('Nonfinite compound-model artifact number')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                          parse_float=finite_float, parse_constant=constant)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError('Compound-model artifact must be strict UTF-8 JSON') from exc


def _fraction_weights(points, query):
    """Certify a candidate witness using exact binary input-float rationals.

    The bounded numeric search can miss a witness. It cannot authorize a merely
    approximate affine extrapolation: every accepted witness closes exactly.
    """
    count = len(points)
    if not 1 <= count <= 16:
        return None
    matrix = [[Fraction(float(point[j])) for point in points] + [Fraction(float(query[j]))]
              for j in range(len(query))]
    matrix.append([Fraction(1)] * (count + 1))
    pivot = 0
    columns = []
    for column in range(count):
        row = next((i for i in range(pivot, len(matrix)) if matrix[i][column]), None)
        if row is None:
            continue
        matrix[pivot], matrix[row] = matrix[row], matrix[pivot]
        value = matrix[pivot][column]
        matrix[pivot] = [v / value for v in matrix[pivot]]
        for i in range(len(matrix)):
            if i == pivot or not matrix[i][column]:
                continue
            value = matrix[i][column]
            matrix[i] = [a - value * b for a, b in zip(matrix[i], matrix[pivot])]
            if any(v.numerator.bit_length() > 16384 or v.denominator.bit_length() > 16384 for v in matrix[i]):
                return None
        columns.append(column)
        pivot += 1
    if any(not any(row[:-1]) and row[-1] for row in matrix):
        return None
    result = [Fraction(0)] * count
    for row, column in enumerate(columns):
        result[column] = matrix[row][-1]
    if any(value < 0 for value in result) or sum(result) != 1:
        return None
    for j in range(len(query)):
        if sum((weight * Fraction(float(point[j])) for weight, point in zip(result, points)), Fraction(0)) != Fraction(float(query[j])):
            return None
    return result


def convex_support(training, point, case_ids=None):
    """Find and exactly certify a conservative training-convex-hull witness.

    At most128 candidate vertices,16 active weights and256 search steps are
    supported. Failure is unresolved/withheld, never a relaxed bounding box.
    """
    points = np.asarray(training, dtype=float)
    query = np.asarray(point, dtype=float)
    result = {'supported': False, 'method': 'exact_rational_convex_witness',
              'reason': None, 'certificate': None, 'search_vertex_limit': 128,
              'certificate_weight_limit': 16, 'search_iteration_limit': 256}
    if (points.ndim != 2 or query.ndim != 1 or not len(points) or points.shape[1] != len(query)
            or points.shape[0] > 4096 or points.shape[1] > 256
            or not np.isfinite(points).all() or not np.isfinite(query).all()):
        result['reason'] = 'Missing or invalid finite training/query features'
        return result
    keys = list(case_ids or [str(i) for i in range(len(points))])
    if len(keys) != len(points):
        raise ValueError('Convex support case identities must align with training rows')
    lo, hi = np.min(points, axis=0), np.max(points, axis=0)
    if np.any(query < lo) or np.any(query > hi):
        result['reason'] = 'Outside exact labelled-training feature bounds'
        return result
    exact = np.flatnonzero(np.all(points == query, axis=1))
    if len(exact):
        result.update(supported=True, reason=None, certificate={'case_ids': [keys[int(exact[0])]],
                      'weights': ['1'], 'exact_coordinate_closure': True})
        return result
    varying = hi > lo
    if not np.any(varying):
        result['reason'] = 'Query differs from a constant training condition'
        return result
    span = hi[varying] - lo[varying]
    if not np.isfinite(span).all():
        result['reason'] = 'Training scale is not representable without overflow'
        return result
    scaled = (points[:, varying] - lo[varying]) / span
    target = (query[varying] - lo[varying]) / span
    distances = np.sum((scaled - target) ** 2, axis=1)
    candidates = set(np.argsort(distances, kind='stable')[:64].tolist())
    for column in range(scaled.shape[1]):
        candidates.add(int(np.argmin(scaled[:, column])))
        candidates.add(int(np.argmax(scaled[:, column])))
    selected = sorted(candidates, key=lambda i: (float(distances[i]), i))[:128]
    vertices = scaled[selected]
    active = [0]
    weights = np.asarray([1.])
    current = vertices[0].copy()
    for _ in range(256):
        residual = current - target
        if float(np.linalg.norm(residual)) <= 1e-10:
            nonzero = [i for i, value in zip(active, weights) if value > 1e-12]
            original = [selected[i] for i in nonzero]
            exact_weights = _fraction_weights(points[original], query)
            if exact_weights is not None:
                kept = [(i, w) for i, w in zip(original, exact_weights) if w]
                result.update(supported=True, reason=None, certificate={
                    'case_ids': [keys[i] for i, _ in kept],
                    'weights': [str(value) for _, value in kept], 'exact_coordinate_closure': True})
                return result
        gradient = vertices @ residual
        next_vertex = int(np.argmin(gradient))
        gap = float(residual @ (current - vertices[next_vertex]))
        if gap <= 1e-14 or next_vertex in active or len(active) >= 16:
            break
        active.append(next_vertex)
        weights = np.append(weights, 0.)
        for _minor in range(32):
            system = np.vstack([vertices[active].T, np.ones(len(active))])
            affine = np.linalg.lstsq(system, np.append(target, 1.), rcond=1e-12)[0]
            if not np.isfinite(affine).all():
                break
            if np.all(affine >= -1e-13):
                weights = np.maximum(affine, 0.)
                total = float(np.sum(weights))
                if total <= 0:
                    break
                weights /= total
                current = weights @ vertices[active]
                break
            negatives = [i for i, value in enumerate(affine) if value < 0]
            ratios = [weights[i] / (weights[i] - affine[i]) for i in negatives]
            theta = min(ratios)
            weights = weights + theta * (affine - weights)
            keep = [i for i, value in enumerate(weights) if value > 1e-12]
            if not keep:
                break
            active = [active[i] for i in keep]
            weights = weights[keep]
            weights /= np.sum(weights)
            current = weights @ vertices[active]
    result['reason'] = 'No exact bounded convex witness; interpolation support is unresolved or outside'
    return result


class CompoundModels:
    def __init__(self, service, worker=None):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts
        self._configured_worker = worker

    @property
    def evidence(self):
        existing = getattr(self.service, 'compound_evidence', None)
        if existing is not None:
            return existing
        from .compound_evidence import CompoundEvidence
        return CompoundEvidence(self.service)

    @property
    def worker(self):
        if self._configured_worker is None:
            ml = getattr(self.service, 'material_ml', None)
            self._configured_worker = ml.worker if ml is not None else MaterialsWorker()
        return self._configured_worker

    def ref(self, key, kind=None):
        return self.evidence.ref(key, kind)

    @staticmethod
    def _input(data, required):
        value = deepcopy(_object(data, 'Compound-model input'))
        if set(value) - set(required) - {'purpose'} or not set(required) <= set(value):
            raise ValueError('Unsupported or missing compound-model input fields')
        if value.setdefault('purpose', 'research') != 'research':
            raise ValueError('Compound models currently support research only')
        for field in required:
            _text(value[field], field)
        if len(canonical(value).encode()) > 64 * 1024:
            raise ValueError('Compound-model input exceeds64KiB')
        return value

    def _payload(self, value, parents, purpose):
        parents = list(dict.fromkeys(parents))
        records = self.evidence.tree(parents, purpose)
        payload = dict(value, revision=REVISION, purpose=purpose,
                       nature=derived_nature(self.ledger, parents, default='prediction'),
                       host_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                       source_record_hashes={key: record['hash'] for key, record in sorted(records.items())}, **FLAGS)
        rights = [set(records[key]['payload']['permitted_uses']) for key in parents
                  if 'permitted_uses' in records[key]['payload']]
        if rights:
            payload['permitted_uses'] = sorted(set.intersection(*rights))
        return payload, parents

    def _retain(self, kind, value, parents, purpose):
        payload, parents = self._payload(value, parents, purpose)
        record = self.ledger.append(kind, payload, parents)
        return {'record': record, 'result': record['payload']}

    def _blob(self, data, filename, parents, purpose):
        self.evidence.tree(parents, purpose)
        return self.artifacts.put(canonical(data).encode(), filename, 'application/json', parents,
            {'permitted_uses': [purpose], 'nature': derived_nature(self.ledger, parents),
             'capture_channel': 'transformation'})

    @staticmethod
    def _artifact_info(record):
        return {'id': record['id'], 'hash': record['hash'], 'sha256': record['payload']['sha256']}

    def _read_artifact(self, descriptor, purpose):
        _object(descriptor, 'Original computation artifact', {'id', 'hash', 'sha256'})
        records = self.evidence.tree([descriptor['id']], purpose)
        record = records[descriptor['id']]
        if record['kind'] != 'evidence_artifact' or record['hash'] != descriptor['hash'] or record['payload']['sha256'] != descriptor['sha256']:
            raise ValueError('Original compound computation artifact identity differs')
        return record, _json(self.artifacts.read(record['id']))

    @staticmethod
    def _core(response):
        return {key: deepcopy(value) for key, value in response.items() if key != 'diagnostics'}

    def _trace(self, operation, request, parents, purpose, label, replay=None):
        if replay is not None:
            _object(replay, 'Retained compound computation trace', {'operation', 'request', 'response', 'model'})
            if replay['operation'] != operation:
                raise ValueError('Original compound worker operation differs')
            request_record, original_request = self._read_artifact(replay['request'], purpose)
            response_record, original_response = self._read_artifact(replay['response'], purpose)
            if request_record['parents'] != parents or response_record['parents'] != [request_record['id']]:
                raise ValueError('Original compound worker trace ancestry differs')
            if canonical(original_request) != canonical({'operation': operation, 'input': request}):
                raise ValueError('Original compound worker input cannot be reconstructed')
            response = self.worker.call(operation, request)
            if canonical(self._core(response)) != canonical(self._core(original_response)):
                raise ValueError('Original compound worker result does not reproduce')
            if operation == 'fit_model':
                model_record, original_model = self._read_artifact(replay['model'], purpose)
                if model_record['parents'] != [response_record['id']] or canonical(original_model) != canonical(response['model']):
                    raise ValueError('Original fitted compound model differs from the recomputed learner')
            elif replay['model'] is not None:
                raise ValueError('A prediction trace cannot introduce a fitted model')
            return self._core(response), deepcopy(replay)
        request_record = self._blob({'operation': operation, 'input': request}, label + '-request.json', parents, purpose)
        try:
            response = self.worker.call(operation, request)
            _object(response, 'Compound worker response')
            if not isinstance(response.get('worker_code_sha256'), str) or len(response['worker_code_sha256']) != 64:
                raise ValueError('Compound worker must identify its exact executable code')
            response_record = self._blob(response, label + '-response.json', [request_record['id']], purpose)
            model = None
            if operation == 'fit_model':
                model_record = self._blob(response['model'], label + '-model.json', [response_record['id']], purpose)
                model = self._artifact_info(model_record)
            return self._core(response), {'operation': operation, 'request': self._artifact_info(request_record),
                                         'response': self._artifact_info(response_record), 'model': model}
        except (ValueError, TypeError, KeyError) as exc:
            failure = self._retain('compound_model_failure', {'schema': 'polyforge.compound_model_failure/0.1',
                'status': 'failed', 'operation': operation, 'request_artifact_id': request_record['id'],
                'error': str(exc), 'diagnostics': str(getattr(exc, 'diagnostics', ''))[-16000:]},
                [request_record['id']], purpose)
            error = ValueError(str(exc)); error.result_record_id = failure['record']['id']
            raise error from exc

    @staticmethod
    def _wire(matrix):
        return base64.b64encode(encode_matrix(matrix)).decode('ascii')

    @staticmethod
    def _counts(view):
        eligible = set(view['eligible_case_ids'])
        return {role: {'rows': sum(key in eligible for key in view['roles'].get(role, [])),
                       'groups': len({view['groups'][key] for key in view['roles'].get(role, []) if key in eligible})}
                for role in ROLES}

    @staticmethod
    def _reported_uncertainty(row, target_id):
        value = row.get('responses', {}).get(target_id, {}).get('uncertainty')
        return None if value is None else _number(value, 'Reported uncertainty')

    def _coverage(self, view, response):
        target = view['target']; target_id = target['id']
        rows = {row['case_id']: row for row in view['rows']}
        predictions = {row['row_id']: row for row in response['predictions']}
        radius = response['model']['conformal']['quantile']
        output = {}
        for role in ROLES:
            covered = []
            by_group = {}
            for key in view['roles'].get(role, []):
                if key not in set(view['eligible_case_ids']):
                    continue
                row = predictions[key]
                uncertainty = self._reported_uncertainty(rows[key], target_id)
                if radius is None or uncertainty is None:
                    continue
                centre, actual = Fraction(str(row['prediction'])), Fraction(str(row['y_true']))
                q, u = Fraction(str(radius)), Fraction(str(uncertainty))
                within = centre - q <= actual - u and centre + q >= actual + u
                covered.append(within)
                by_group.setdefault(view['groups'][key], []).append(within)
            output[role] = {'row_count': len(covered), 'group_count': len(by_group),
                'coverage': None if not covered else sum(covered) / len(covered),
                'group_coverage': None if not by_group else sum(all(values) for values in by_group.values()) / len(by_group),
                'comparison': 'exact_decimal_endpoints_full_reported_uncertainty_interval'}
        return output

    @staticmethod
    def _check(name, actual, expected, passed, reason=None):
        return {'name': name, 'actual': actual, 'expected': expected, 'passed': bool(passed), 'reason': reason}

    @staticmethod
    def _statistics(view, response):
        predictions = {row['row_id']: row for row in response['predictions']}
        actuals = dict(zip(view['row_ids'], view['labels']))
        eligible = set(view['eligible_case_ids'])
        statistics = {}
        for role in ROLES:
            errors = []; grouped = {}
            for key in view['roles'].get(role, []):
                if key not in eligible:
                    continue
                actual = actuals[key]
                prediction = _number(predictions[key]['prediction'], 'Compound prediction')
                if actual is None:
                    raise ValueError('Eligible compound row cannot have an unknown response')
                error = Fraction(str(prediction)) - Fraction(str(actual))
                errors.append(error); grouped.setdefault(view['groups'][key], []).append(abs(error))
            if not errors:
                statistics[role] = {'mae': None, 'rmse': None, 'group_balanced_mae': None,
                    'mae_exact': None, 'mean_squared_error_exact': None, 'group_balanced_mae_exact': None,
                    'display_underflow_fields': []}
                continue
            mae = sum(map(abs, errors), Fraction(0)) / len(errors)
            mse = sum((error * error for error in errors), Fraction(0)) / len(errors)
            group_mae = sum((sum(values, Fraction(0)) / len(values) for values in grouped.values()), Fraction(0)) / len(grouped)
            magnitudes = [float(abs(value)) for value in errors]
            maximum = max(magnitudes)
            # Scale before squaring; the worker's display RMSE can underflow for
            # representable residuals. Decisions below compare exact MSE instead.
            rmse = maximum * math.sqrt(math.fsum((value / maximum) ** 2 for value in magnitudes) / len(errors)) if maximum else 0.
            values = {'mae': float(mae), 'rmse': rmse, 'group_balanced_mae': float(group_mae)}
            if not all(math.isfinite(value) for value in values.values()):
                raise ValueError('Compound residual metrics exceed the finite display range')
            statistics[role] = dict(values, mae_exact=str(mae), mean_squared_error_exact=str(mse),
                group_balanced_mae_exact=str(group_mae), display_underflow_fields=[
                    name for name, fraction in (('mae', mae), ('rmse', mse), ('group_balanced_mae', group_mae))
                    if fraction and values[name] == 0.])
        return statistics

    @staticmethod
    def _display_metrics(response, statistics):
        result = deepcopy(response['metrics'])
        for role in ROLES:
            if role not in result:
                continue
            for field in ('mae', 'rmse', 'group_balanced_mae'):
                result[role][field] = statistics[role][field]
        return result

    def _assess(self, view, selected, baseline):
        criteria = view['target']['criteria']; counts = self._counts(view)
        statistics = self._statistics(view, selected)
        baseline_statistics = self._statistics(view, baseline)
        calibration = selected['model']['conformal']
        coverage = self._coverage(view, selected)
        q = calibration['quantile']; checks = []
        for role, field in [('validation', 'min_validation_groups'), ('test', 'min_test_groups'), ('calibration', 'min_calibration_groups')]:
            actual = counts[role]['groups']; required = criteria[field]
            checks.append(self._check(field, actual, required, actual >= required))
        checks.append(self._check('finite_group_quantile', q, 'finite nonnegative',
            q is not None and math.isfinite(q) and q >= 0, calibration.get('reason')))
        for field in ('mae', 'rmse'):
            actual = statistics['test'][field]; maximum = criteria['max_' + field]
            exact = statistics['test']['mae_exact' if field == 'mae' else 'mean_squared_error_exact']
            limit = Fraction(str(maximum)) ** (2 if field == 'rmse' else 1)
            check = self._check('test_' + field, actual, maximum, exact is not None and Fraction(exact) <= limit)
            check['exact_mae' if field == 'mae' else 'exact_mean_squared_error'] = exact
            checks.append(check)
        actual = coverage['test']['group_coverage']; required = criteria['min_coverage']
        checks.append(self._check('test_full_measurement_interval_group_coverage', actual, required,
                                  actual is not None and actual >= required))
        width_ok = q is not None and 2 * Fraction(str(q)) <= Fraction(str(criteria['max_interval_width']))
        checks.append(self._check('maximum_interval_width', None if q is None else str(2 * Fraction(str(q))),
                                  criteria['max_interval_width'], width_ok))
        baseline_error = baseline_statistics['test']['group_balanced_mae_exact']
        selected_error = statistics['test']['group_balanced_mae_exact']
        improvement = None if baseline_error is None or selected_error is None else Fraction(baseline_error) - Fraction(selected_error)
        check = self._check('test_group_mae_improvement_over_mean', None if improvement is None else float(improvement),
            criteria['min_baseline_improvement'], improvement is not None and improvement >= Fraction(str(criteria['min_baseline_improvement'])))
        check['exact_improvement'] = None if improvement is None else str(improvement)
        checks.append(check)
        return checks, coverage

    @staticmethod
    def _candidate_summary(candidate):
        response = candidate['response']
        return {key: deepcopy(candidate[key]) for key in ('configuration', 'validation_group_balanced_mae', 'validation_group_balanced_mae_exact', 'trace')} | {
            'metrics': CompoundModels._display_metrics(response, candidate['statistics']),
            'exact_error_statistics': deepcopy(candidate['statistics']), 'calibration': deepcopy(response['calibration']),
            'training': deepcopy(response['training']), 'portability_check': deepcopy(response['portability_check']),
            'worker_identity': {'versions': deepcopy(response['versions']), 'worker_revision': response['worker_revision'],
                                'worker_code_sha256': response['worker_code_sha256']}}

    def _fit_payload(self, data, replay=None):
        purpose = data['purpose']
        dataset, rows = self.evidence.load(data['dataset_id'], purpose)
        plan = self.evidence.frozen_plan(dataset['payload']['plan_id'], purpose)
        parents = [dataset['id'], plan['id']]
        target_results = {}
        all_candidates = []
        for target in plan['payload']['targets']:
            key = target['id']; view = self.evidence.materialize(dataset['id'], key, purpose)
            if view['plan']['id'] != plan['id'] or view['dataset']['id'] != dataset['id']:
                raise ValueError('Compound evidence view binds another exact plan/dataset')
            counts = self._counts(view)
            head = {'target_id': key, 'family': target['family'], 'property': target['property'], 'unit': target['unit'],
                'method_revision': target['method_revision'], 'fixed_conditions': deepcopy(target['fixed_conditions']),
                'feature_names': list(view['feature_names']), 'feature_schema_digest': digest({'features': view['feature_names'], 'target': target}),
                'status': 'blocked_missing_evidence', 'counts': counts, 'criteria_passed': False,
                'criteria_assessment': [], 'selected_model': None, 'selected_model_artifact_id': None,
                'calibration': None, 'finite_group_quantile': False, 'candidates': [],
                'exclusions': deepcopy(view['exclusions']), 'missing_inputs': [],
                'evidence_classification': deepcopy(view.get('evidence_classification', [])),
                'actual_measurement_case_ids': list(view.get('actual_measurement_case_ids', []))}
            if counts['train']['groups'] < 3 or counts['train']['rows'] < 4:
                head['missing_inputs'].append('At least3 independent training groups and4 complete labelled rows required')
            if counts['validation']['groups'] < target['criteria']['min_validation_groups']:
                head['missing_inputs'].append('Insufficient independent complete validation groups for model selection')
            if head['missing_inputs']:
                if replay is not None and replay.get('target_results', {}).get(key, {}).get('candidates'):
                    raise ValueError('Blocked compound head cannot retain fitted computation traces')
                target_results[key] = head
                continue
            candidates = []
            previous = None if replay is None else replay.get('target_results', {}).get(key, {}).get('candidates')
            configs = plan['payload']['models']
            if previous is not None and len(previous) != len(configs):
                raise ValueError('Original compound candidate trace count differs')
            if replay is not None and previous is None:
                raise ValueError('Original compound candidate traces missing')
            for index, config in enumerate(configs):
                request = {'matrix_content': self._wire(view['matrix']), 'row_ids': view['row_ids'],
                    'labels': view['labels'], 'roles': view['roles'], 'groups': view['groups'],
                    'model': config, 'alpha': plan['payload']['alpha']}
                original = None if previous is None else previous[index]['trace']
                response, trace = self._trace('fit_model', request, [dataset['id'], plan['id']], purpose,
                                               'compound-' + key + '-' + str(index), original)
                if response.get('status') != 'fitted' or [p['row_id'] for p in response.get('predictions', [])] != view['row_ids']:
                    raise ValueError('Compound learner changed fitted status or original row identities')
                if response['model']['input_features'] != len(view['feature_names']):
                    raise ValueError('Compound learner changed original feature width')
                if response['training']['groups'] != sorted({view['groups'][case] for case in view['roles']['train'] if case in set(view['eligible_case_ids'])}):
                    raise ValueError('Compound learner training group identity differs')
                statistics = self._statistics(view, response)
                candidate = {'configuration': deepcopy(config), 'validation_group_balanced_mae': statistics['validation']['group_balanced_mae'],
                             'validation_group_balanced_mae_exact': statistics['validation']['group_balanced_mae_exact'],
                             'statistics': statistics, 'trace': trace, 'response': response}
                candidates.append(candidate)
                parents += [trace['request']['id'], trace['response']['id'], trace['model']['id']]
            if not candidates or not any(c['configuration']['kind'] == 'mean' for c in candidates):
                raise ValueError('Compound study must retain its predeclared mean baseline')
            valid = [(i, c) for i, c in enumerate(candidates) if c['validation_group_balanced_mae_exact'] is not None]
            if not valid:
                raise ValueError('Compound selection requires finite validation-group errors')
            selected_index, chosen = min(valid, key=lambda pair: (Fraction(pair[1]['validation_group_balanced_mae_exact']), pair[0]))
            baseline = next(c for c in candidates if c['configuration']['kind'] == 'mean')
            checks, coverage = self._assess(view, chosen['response'], baseline['response'])
            head.update(status='fitted_research_model', candidates=[self._candidate_summary(c) for c in candidates],
                selected_candidate_index=selected_index, selected_model=dict(chosen['trace']['model'], kind=chosen['configuration']['kind']),
                selected_model_artifact_id=chosen['trace']['model']['id'],
                selected_configuration=deepcopy(chosen['configuration']),
                selection_basis='minimum_validation_group_balanced_mae_predeclared_candidates_then_fixed_order',
                metrics=self._display_metrics(chosen['response'], chosen['statistics']),
                baseline_metrics=self._display_metrics(baseline['response'], baseline['statistics']),
                exact_error_statistics=deepcopy(chosen['statistics']),
                baseline_exact_error_statistics=deepcopy(baseline['statistics']),
                metric_basis='exact_decimal_residuals_with_scaled_RMSE_display',
                coverage=coverage, calibration=deepcopy(chosen['response']['model']['conformal']),
                finite_group_quantile=chosen['response']['model']['conformal']['quantile'] is not None,
                criteria_assessment=checks, criteria_passed=all(c['passed'] for c in checks),
                training_case_ids=list(chosen['response']['model']['training']['row_ids']),
                training_groups=list(chosen['response']['model']['training']['groups']))
            target_results[key] = head
            all_candidates.extend(candidates)
        fitted = sum(r['status'] == 'fitted_research_model' for r in target_results.values())
        status = 'fitted_research_model' if fitted == len(target_results) else 'partial' if fitted else 'blocked_missing_evidence'
        batches = sorted({r['batch_id'] for r in rows if r.get('batch_id')})
        batch_records = [self.ref(key, 'development_batch') for key in batches]
        lots = sorted({r['payload']['lot_id'] for r in batch_records if r['payload'].get('lot_id')})
        feedstock = sorted({value for row in rows for value in row.get('component_lot_ids', {}).values() if value})
        value = {'schema': 'polyforge.compound_model_fit/0.1', 'status': status,
            'dataset_id': dataset['id'], 'dataset_hash': dataset['hash'], 'plan_id': plan['id'], 'plan_hash': plan['hash'],
            'input_snapshot': deepcopy(data), 'input_digest': digest(data), 'target_results': target_results,
            'partition_batches': deepcopy(plan['payload']['partition_batches']),
            'used_batch_ids': batches, 'used_lot_ids': lots, 'used_feedstock_lot_ids': feedstock,
            'independence_unit': plan['payload']['independence_unit'],
            'used_group_ids': sorted({r['group_id'] for r in rows if r.get('group_id')}),
            'all_retrospective_criteria_passed': bool(target_results) and all(v['criteria_passed'] for v in target_results.values()),
            'worker_identities': [dict(c['response']['versions'], worker_revision=c['response']['worker_revision'],
                worker_code_sha256=c['response']['worker_code_sha256']) for c in all_candidates],
            'interpretation': 'Fixed candidate selection uses validation groups only. Test gates are retrospective research evidence, not prospective physical confirmation.',
            'limitations': ['Independent-group exchangeability and source declarations are assumptions, not authenticated physical facts.',
                'Conformal calibration uses group maxima of point-label residuals; full reported measurement-uncertainty containment is checked separately.',
                'No held-out model choice is made from final-test errors; changing the study after seeing test results needs a separate independent study.',
                'Mixture/process feature agreement does not establish chemistry, synthesis, durability or machine applicability.']}
        return self._payload(value, parents, purpose)

    def fit(self, data):
        inputs = self._input(data, {'dataset_id'})
        value, parents = self._fit_payload(inputs)
        record = self.ledger.append('compound_model_fit', value, parents)
        return {'record': record, 'result': record['payload']}

    @staticmethod
    def _feedstock_signature(row):
        mapping = row.get('component_lot_ids', {})
        signature = set()
        for component in row.get('components', []):
            if component['mass_fraction'] <= 0:
                continue
            lot = mapping.get(component['ingredient_id'])
            if lot is None:
                return None
            signature.add((component['role'], component['grade_id'], lot))
        return tuple(sorted(signature)) if signature else None

    def _prediction_payload(self, data, replay=None):
        purpose = data['purpose']
        # Validate both requested roots and the original query before reading or
        # recomputing an expensive fitted model. A restricted query grants no
        # permission to read any otherwise valid model artifacts.
        self.evidence.tree([data['fit_id'], data['artifact_id']], purpose)
        original_fit = self.ref(data['fit_id'], 'compound_model_fit')
        plan = self.evidence.frozen_plan(original_fit['payload']['plan_id'], purpose)
        artifact, rows = self.evidence.query(plan['id'], data['artifact_id'], purpose)
        fit = self.checked(original_fit['id'], purpose, recompute=True)
        if not 1 <= len(rows) <= MAX_QUERIES:
            raise ValueError('Compound prediction supports1–256 query cases')
        parents = [fit['id'], plan['id'], artifact['id']]
        predictions_by_target = {}; traces = {}
        for target in plan['payload']['targets']:
            key = target['id']; head = fit['payload']['target_results'][key]
            view = self.evidence.view(plan, rows, key)
            if len(view['row_ids']) != len(rows):
                raise ValueError('Compound query view changed original row count')
            eligible = set(view.get('feature_eligible_case_ids', []))
            feature_reasons = {r['case_id']: list(r['reasons']) for r in view.get('feature_exclusions', [])}
            training = self.evidence.materialize(fit['payload']['dataset_id'], key, purpose)
            train_ids = set(head.get('training_case_ids', []))
            train_indices = [i for i, case in enumerate(training['row_ids']) if case in train_ids]
            train_matrix = training['matrix'][train_indices]
            training_rows = {row['case_id']: row for row in training['rows']}
            feedstock_support = {self._feedstock_signature(training_rows[training['row_ids'][i]]) for i in train_indices}
            feedstock_support.discard(None)
            outputs = []; selected = []; supports = {}
            ready = head['status'] == 'fitted_research_model' and head['finite_group_quantile'] and head['criteria_passed']
            for i, row in enumerate(rows):
                case = row['case_id']; reasons = list(feature_reasons.get(case, []))
                if not ready:
                    reasons.append('Target head lacks passing retrospective accuracy/group/calibration/width/coverage criteria')
                if case not in eligible:
                    if not reasons:
                        reasons.append('Exact target conditions or features are incomplete')
                if plan['payload']['independence_unit'] == 'compound_batch' and self._feedstock_signature(row) not in feedstock_support:
                    reasons.append('Unknown or unseen ingredient lots; compound-batch calibration is conditional on observed feedstock')
                if ready and case in eligible and not reasons:
                    support = convex_support(train_matrix, view['matrix'][i], [training['row_ids'][j] for j in train_indices])
                    supports[case] = support
                    if not support['supported']:
                        reasons.append(support['reason'])
                if not reasons:
                    selected.append(i)
                outputs.append({'case_id': case, 'profile_id': row['profile_id'], 'batch_id': row.get('batch_id'),
                    'sample_id': row['sample_id'], 'target_id': key, 'unit': target['unit'],
                    'method_revision': target['method_revision'], 'fixed_conditions': deepcopy(target['fixed_conditions']),
                    'status': 'withheld' if reasons else 'predicted_research_interpolation', 'eligible': not reasons,
                    'reasons': reasons, 'prediction': None, 'lower_bound': None, 'upper_bound': None, 'interval_radius': None,
                    'feature_values': {name: None if not np.isfinite(value) else float(value) for name, value in zip(view['feature_names'], view['matrix'][i])},
                    'applicability': supports.get(case), 'actual_compound_validation_established': False})
            trace = None
            if selected:
                model_descriptor = head['candidates'][head['selected_candidate_index']]['trace']['model']
                _, numeric_model = self._read_artifact(model_descriptor, purpose)
                request = {'model': numeric_model, 'matrix_content': self._wire(view['matrix'][selected]),
                           'row_ids': [rows[i]['case_id'] for i in selected]}
                original = None if replay is None else replay.get('computation_traces', {}).get(key)
                if replay is not None and original is None:
                    raise ValueError('Original compound prediction trace missing')
                response, trace = self._trace('predict_model', request, [fit['id'], plan['id'], artifact['id']], purpose,
                                               'compound-query-' + key, original)
                expected = [rows[i]['case_id'] for i in selected]
                if [r['row_id'] for r in response.get('predictions', [])] != expected:
                    raise ValueError('Compound prediction worker changed retained query identities')
                radius = head['calibration']['quantile']
                for i, prediction in zip(selected, response['predictions']):
                    if not prediction['in_training_range'] or prediction['missing_feature_count']:
                        raise ValueError('Certified compound query differs from original learner feature domain')
                    for field in ('prediction', 'lower_bound', 'upper_bound'):
                        outputs[i][field] = _number(prediction[field], 'Calibrated compound prediction')
                    outputs[i]['interval_radius'] = _number(radius, 'Finite calibration radius')
                parents += [trace['request']['id'], trace['response']['id']]
            elif replay is not None and replay.get('computation_traces', {}).get(key) is not None:
                raise ValueError('Withheld compound head cannot contain a worker prediction trace')
            predictions_by_target[key] = outputs
            traces[key] = trace
        value = {'schema': 'polyforge.compound_property_prediction/0.1',
            'status': 'predicted_research_interpolation' if all(r['eligible'] for rows_for_target in predictions_by_target.values() for r in rows_for_target)
                      else 'partial' if any(r['eligible'] for rows_for_target in predictions_by_target.values() for r in rows_for_target) else 'withheld',
            'fit_id': fit['id'], 'fit_hash': fit['hash'], 'plan_id': plan['id'], 'plan_hash': plan['hash'],
            'query_artifact_id': artifact['id'], 'query_artifact_hash': artifact['hash'],
            'query_artifact_sha256': artifact['payload']['sha256'],
            'input_snapshot': deepcopy(data), 'input_digest': digest(data),
            'predictions_by_target': predictions_by_target, 'computation_traces': traces,
            'interpretation': 'Numerically certified interpolation of a retrospectively gated research model; no real compound validation or production release is established.'}
        return self._payload(value, parents, purpose)

    def predict(self, data):
        inputs = self._input(data, {'fit_id', 'artifact_id'})
        value, parents = self._prediction_payload(inputs)
        record = self.ledger.append('compound_property_prediction', value, parents)
        return {'record': record, 'result': record['payload']}

    def checked(self, result_id, purpose='research', recompute=True):
        record = self.ref(result_id, {'compound_model_fit', 'compound_property_prediction'})
        self.evidence.tree([record['id']], purpose)
        payload = record['payload']
        if payload.get('host_code_sha256') != hashlib.sha256(Path(__file__).read_bytes()).hexdigest():
            raise ValueError('Original compound model host code identity differs')
        if not recompute:
            return record
        inputs = self._input(payload.get('input_snapshot'), {'dataset_id'} if record['kind'] == 'compound_model_fit' else {'fit_id', 'artifact_id'})
        if inputs['purpose'] != purpose:
            raise ValueError('Compound replay purpose differs from the frozen computation')
        expected, parents = (self._fit_payload(inputs, payload) if record['kind'] == 'compound_model_fit'
                             else self._prediction_payload(inputs, payload))
        if canonical(payload) != canonical(expected) or record['parents'] != parents:
            raise ValueError('Compound result cannot reproduce its complete original evidence and computation')
        return record

    def verify(self, data):
        inputs = self._input(data, {'result_id'})
        record = self.checked(inputs['result_id'], inputs['purpose'], recompute=True)
        return self._retain('compound_model_verification', {'schema': 'polyforge.compound_model_verification/0.1',
            'status': 'verified_computation', 'result_id': record['id'], 'result_hash': record['hash'],
            'verified_payload_digest': digest(record['payload']),
            'verification_scope': 'Original exact compound evidence, fixed grouped fits, numeric models, applicability and predictions recomputed; source authenticity is unestablished.'},
            [record['id']], inputs['purpose'])

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported compound-model operation')
        return {'fit_compound_models': self.fit, 'predict_compound_properties': self.predict,
                'verify_compound_models': self.verify}[operation](data)

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in (
            'compound_model_fit', 'compound_property_prediction', 'compound_model_verification', 'compound_model_failure')},
            'models': ['mean', 'ridge', 'random_forest'], 'maximum_query_cases': MAX_QUERIES,
            'applicability': 'bounded_exact_rational_convex_witness', **FLAGS}
