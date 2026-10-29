"""POLYFORGE research hypotheses, Gaussian process-surrogate learning and iteration.

The surrogate is a finite polynomial Bayesian linear model, not a general Gaussian
process or a calibrated physical model. Numerical posterior uncertainty retains its
assumptions, origins and domains; no operation authorizes product release.
"""
from __future__ import annotations

from copy import deepcopy
import math

from .ledger import digest
from .science import convert_quantity, convert_process_quantity

KINDS = frozenset({'research_question', 'hypothesis', 'research_iteration'})
OPERATIONS = frozenset({'fit_bayesian_process_model', 'propose_model_experiments',
                        'evaluate_hypothesis', 'compare_candidates'})
REVISION = 'polyforge.research/0.1'
NORMAL_95 = 1.959963984540054
MAX_FULL_COVARIANCE_ROWS = 512


def _object(value, name):
    if not isinstance(value, dict):
        raise ValueError(f'{name} must be an object')
    return value


def _text(data, name):
    value = data.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be nonempty text')
    return value


def _number(value, name, minimum=None, maximum=None, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    if positive and value <= 0:
        raise ValueError(f'{name} must be positive')
    if minimum is not None and value < minimum or maximum is not None and value > maximum:
        raise ValueError(f'{name} is outside the supported bounds')
    return float(value)


def _integer(value, name, minimum=1, maximum=10000):
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f'{name} must be an integer from {minimum} to {maximum}')
    return value


def _ids(value, name, allow_empty=True):
    if not isinstance(value, list) or any(not isinstance(key, str) or not key for key in value):
        raise ValueError(f'{name} must be a list of record IDs')
    if not allow_empty and not value or len(set(value)) != len(value):
        raise ValueError(f'{name} must contain distinct record IDs' + ('' if allow_empty else ' and be nonempty'))
    return value


def _numpy():
    try:
        import numpy as np
    except ImportError as exc:
        raise ValueError('Bayesian fitting requires the declared NumPy scientific dependency') from exc
    return np


def gaussian_posterior(design, response, noise, prior_precision):
    """Conjugate zero-mean Gaussian update using whitening and Cholesky solves.

    `noise` is either a vector of strictly positive variances or a symmetric
    positive-definite observation covariance matrix in response-unit squared.
    No jitter, checksum replacement or silent covariance repair is performed.
    """
    np = _numpy()
    precision = _number(prior_precision, 'prior_precision', positive=True)
    if not isinstance(design, (list, tuple)) or not design:
        raise ValueError('Nonempty design matrix required')
    width = len(design[0]) if isinstance(design[0], (list, tuple)) else 0
    if not 1 <= width <= 6:
        raise ValueError('Design requires one to six basis features')
    if any(not isinstance(row, (list, tuple)) or len(row) != width for row in design):
        raise ValueError('Design matrix rows must have equal width')
    x = np.array([[_number(value, 'design value') for value in row] for row in design], dtype=float)
    if not isinstance(response, (list, tuple)) or len(response) != len(design):
        raise ValueError('Response length must match design')
    y = np.array([_number(value, 'response value') for value in response], dtype=float)
    if not isinstance(noise, (list, tuple)) or len(noise) != len(design):
        raise ValueError('Observation noise must match the calibration rows')
    matrix = isinstance(noise[0], (list, tuple))
    if matrix:
        if len(design) > MAX_FULL_COVARIANCE_ROWS:
            raise ValueError(f'Full covariance fitting supports at most {MAX_FULL_COVARIANCE_ROWS} rows')
        if any(not isinstance(row, (list, tuple)) or len(row) != len(design) for row in noise):
            raise ValueError('Observation covariance must be square')
        covariance = np.array([[_number(value, 'covariance value') for value in row] for row in noise])
        scale = max(1., float(np.max(np.abs(covariance))))
        if not np.allclose(covariance, covariance.T, rtol=0, atol=1e-12*scale):
            raise ValueError('Observation covariance must be symmetric')
        try:
            factor = np.linalg.cholesky(covariance)
        except np.linalg.LinAlgError as exc:
            raise ValueError('Observation covariance must be positive definite') from exc
        whitened_x = np.linalg.solve(factor, x)
        whitened_y = np.linalg.solve(factor, y)
    else:
        variances = np.array([_number(value, 'noise variance', positive=True) for value in noise])
        whitened_x = x / np.sqrt(variances)[:, None]
        whitened_y = y / np.sqrt(variances)
    with np.errstate(over='ignore', invalid='ignore'):
        posterior_precision = precision*np.eye(width) + whitened_x.T @ whitened_x
        rhs = whitened_x.T @ whitened_y
    if not np.all(np.isfinite(posterior_precision)) or not np.all(np.isfinite(rhs)):
        raise ValueError('Declared scales overflow the posterior calculation')
    try:
        factor = np.linalg.cholesky(posterior_precision)
        mean = np.linalg.solve(factor.T, np.linalg.solve(factor, rhs))
        covariance = np.linalg.solve(factor.T, np.linalg.solve(factor, np.eye(width)))
    except np.linalg.LinAlgError as exc:
        raise ValueError('Posterior precision is numerically singular at the declared scales') from exc
    if not np.all(np.isfinite(mean)) or not np.all(np.isfinite(covariance)):
        raise ValueError('Posterior calculation produced nonfinite output')
    return mean, covariance


def _qualification(nature):
    return 'NOT_QUALIFIED_SYNTHETIC_ONLY' if nature == 'synthetic' else 'NOT_QUALIFIED'


def _phi(x, basis):
    z = (x-basis['center'])/basis['scale']
    values = [z**power for power in range(basis['degree']+1)]
    for value in values:
        _number(value, 'basis value')
    return values


def _predict(model, value, baseline=0):
    np = _numpy()
    phi = np.array(_phi(value, model['basis']))
    mean = baseline + float(phi @ np.array(model['coefficients']))
    variance = float(phi @ np.array(model['posterior_covariance']) @ phi)
    if variance < -1e-10:
        raise ValueError('Model covariance produced negative predictive variance')
    variance = max(0., variance)  # roundoff only; input covariance is never repaired
    future_noise = model['observation_noise']['future_noise_variance']
    return {'mean': _number(mean, 'prediction mean'),
            'epistemic_std': math.sqrt(variance),
            'predictive_std': math.sqrt(variance+future_noise)}


class Research:
    def __init__(self, ledger):
        self.ledger = ledger

    def _ref(self, key, expected=None):
        if not isinstance(key, str) or not key:
            raise ValueError('A retained record ID is required')
        record = self.ledger.get(key)
        if expected is not None and record['kind'] not in ({expected} if isinstance(expected, str) else expected):
            raise ValueError(f'Record must reference {expected}')
        return record

    def record(self, kind, data, parents=None):
        data = deepcopy(_object(data, 'research record'))
        lineage = list(_ids([] if parents is None else parents, 'parents'))
        if kind == 'research_question':
            for name in ('name', 'question'):
                _text(data, name)
            requirements = _ids(data.get('requirement_refs', []), 'requirement_refs', False)
            for key in requirements:
                self._ref(key, {'requirement_revision', 'requirement_set', 'campaign', 'part', 'qualification_plan'})
            lineage.extend(requirements)
            result = dict(data, status='open', revision=REVISION)
        elif kind == 'hypothesis':
            for name in ('name', 'statement'):
                _text(data, name)
            if not _object(data.get('scope'), 'scope'):
                raise ValueError('Hypothesis scope must be explicit')
            support = _ids(data.get('supporting_ids', []), 'supporting_ids')
            conflict = _ids(data.get('conflicting_ids', []), 'conflicting_ids')
            if set(support) & set(conflict):
                raise ValueError('Evidence cannot simultaneously support and conflict in the same hypothesis revision')
            for key in support+conflict:
                self._ref(key)
            lineage.extend(support+conflict)
            result = dict(data, supporting_ids=support, conflicting_ids=conflict,
                          assessment='unreviewed', truth_established=False, revision=REVISION)
        elif kind == 'research_iteration':
            result, links = self._iteration(data)
            lineage.extend(links)
        else:
            raise ValueError('Unsupported research record kind')
        result.setdefault('qualification', 'NOT_QUALIFIED')
        result['input_digest'] = digest(data)
        return self.ledger.append(kind, result, list(dict.fromkeys(lineage)))

    def operate(self, operation, data):
        data = deepcopy(_object(data, 'research operation'))
        if operation == 'fit_bayesian_process_model':
            kind = 'bayesian_model'; result, parents = self._fit(data)
        elif operation == 'propose_model_experiments':
            kind = 'model_experiment_proposal'; result, parents = self._propose(data)
        elif operation == 'evaluate_hypothesis':
            kind = 'hypothesis_assessment'; result, parents = self._evaluate_hypothesis(data)
        elif operation == 'compare_candidates':
            kind = 'candidate_comparison'; result, parents = self._compare(data)
        else:
            raise ValueError('Unsupported research operation')
        result.update(revision=REVISION, input_snapshot=data, input_digest=digest(data))
        record = self.ledger.append(kind, result, list(dict.fromkeys(parents)))
        return {'result': record['payload'], 'record': record}

    def _snapshot(self, dataset):
        snapshot = dataset['payload']
        rows = snapshot.get('rows')
        if not isinstance(rows, list) or not 4 <= len(rows) <= 10000:
            raise ValueError('Dataset requires 4–10000 rows')
        if snapshot.get('nature') not in {'synthetic', 'physical'}:
            raise ValueError('Dataset must retain homogeneous synthetic or physical evidence')
        train = []; held = []; lots = {}; observations = set()
        for row in rows:
            _object(row, 'dataset row')
            for key in ('x', 'y'):
                _number(row.get(key), key)
            _number(row.get('uncertainty'), 'uncertainty', minimum=0)
            key = _text(row, 'inspection_id')
            inspection = self._ref(key, 'inspection')['payload']
            if inspection.get('nature') != snapshot['nature']:
                raise ValueError('Dataset and retained inspection evidence origins differ')
            if inspection.get('qualifier', '=') != '=':
                raise ValueError('Censored inspections cannot be scalar model labels')
            if inspection.get('property') != snapshot.get('property') or inspection.get('method_revision') != snapshot.get('method_revision'):
                raise ValueError('Dataset property/method differs from its retained inspection')
            observed = convert_process_quantity(_number(inspection.get('value'), 'inspection value'), _text(inspection, 'unit'), snapshot['unit'])
            if not math.isclose(observed, row['y'], rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError('Dataset label differs from its retained inspection')
            if key in observations:
                raise ValueError('Dataset repeats an inspection')
            observations.add(key)
            lot = _text(row, 'lot_id')
            self._ref(lot, 'lot')
            split = row.get('split')
            if split not in ('train', 'holdout'):
                raise ValueError('Dataset split must be train or holdout')
            lots.setdefault(lot, set()).add(split)
            (train if split == 'train' else held).append(row)
        if any(len(splits) != 1 for splits in lots.values()):
            raise ValueError('A lot cannot appear in calibration and holdout data')
        if len(train) < 3 or not held or len({row['x'] for row in train}) < 2:
            raise ValueError('Need varying calibration data and at least one untouched holdout lot')
        return snapshot, train, held

    def _fit(self, data):
        np = _numpy()
        dataset = self._ref(data.get('dataset_id'), 'dataset_snapshot')
        snapshot, training, held = self._snapshot(dataset)
        degree = _integer(data.get('degree', 1), 'degree', maximum=5)
        if len(training) < degree+1:
            raise ValueError('Calibration rows must cover the requested basis dimension')
        precision = _number(data.get('prior_precision', 1), 'prior_precision', positive=True)
        center = math.fsum(row['x'] for row in training)/len(training)
        scale = math.sqrt(math.fsum((row['x']-center)**2 for row in training)/len(training))
        if not scale > 0:
            raise ValueError('Calibration feature must vary')
        basis = {'type':'standardized_polynomial', 'degree':degree,
                 'center':center, 'scale':scale, 'powers':list(range(degree+1)),
                 'formula':'phi_j(x) = ((x-center)/scale)^j; j=0..degree'}
        baseline = None; offsets = {}
        parents = [dataset['id']]
        if any(key in data for key in ('baseline_values','baseline_model_id','baseline_revision')):
            source = self._ref(data.get('baseline_model_id'), {'simulation','process_model','bayesian_model','solver_result','scientific_result','computation_result','physics_result','md_simulation'})
            revision = _text(data, 'baseline_revision')
            values = data.get('baseline_values')
            if not isinstance(values, list) or len(values) != len(training)+len(held):
                raise ValueError('Discrepancy fitting requires one explicit baseline per dataset observation')
            for entry in values:
                _object(entry, 'baseline entry')
                key = _text(entry, 'inspection_id')
                if key in offsets:
                    raise ValueError('Baseline repeats an observation')
                offsets[key] = convert_process_quantity(_number(entry.get('value'), 'baseline value'),
                                               _text(entry, 'unit'), snapshot['unit'])
            if set(offsets) != {row['inspection_id'] for row in training+held}:
                raise ValueError('Baseline observations must exactly match the frozen dataset')
            baseline = {'model_id':source['id'], 'revision':revision, 'values':deepcopy(values),
                        'unit':snapshot['unit'], 'interpretation':'Supplied model baseline; not physical observation'}
            parents.append(source['id'])
        noise_std = data.get('noise_std')
        full = data.get('noise_covariance')
        floor = data.get('noise_floor')
        if full is not None and (noise_std is not None or floor is not None):
            raise ValueError('Choose a full covariance or diagonal noise assumptions, not both')
        if noise_std is not None and floor is not None:
            raise ValueError('Choose explicit noise_std or a floor on measured uncertainty, not both')
        if full is not None:
            noise = full
            # gaussian_posterior validates symmetry, definiteness, dimensions and numbers.
            if not isinstance(full, list) or len(full) != len(training):
                raise ValueError('Covariance must describe calibration rows only in retained order')
            if any(not isinstance(row, list) or len(row) != len(training) for row in full):
                raise ValueError('Noise covariance must be square')
            diagonal = [_number(full[i][i], 'noise diagonal', positive=True) for i in range(len(full))]
            future_variance = float(np.median(diagonal))
            assumption = {'type':'provided_training_covariance', 'covariance':deepcopy(full),
                          'unit':snapshot['unit']+'^2', 'future_noise_variance':future_variance,
                          'future_noise_policy':'Median calibration marginal variance; new-point noise assumed independent'}
        elif noise_std is not None:
            std = _number(noise_std, 'noise_std', positive=True)
            noise = [std**2]*len(training)
            future_variance = std**2
            assumption = {'type':'declared_independent_noise_std','noise_std':std,
                          'unit':snapshot['unit'], 'future_noise_variance':future_variance}
        else:
            minimum = _number(floor, 'noise_floor', positive=True) if floor is not None else None
            stds = [max(row['uncertainty'], minimum) if minimum is not None else row['uncertainty'] for row in training]
            for std in stds:
                _number(std, 'Observation uncertainty; provide explicit positive noise_std/noise_floor when zero', positive=True)
            noise = [std**2 for std in stds]
            future_variance = float(np.median(noise))
            assumption = {'type':'declared_independent_inspection_uncertainty', 'variances':noise,
                          'unit':snapshot['unit']+'^2', 'explicit_noise_floor':minimum,
                          'future_noise_variance':future_variance}
        design = [_phi(row['x'], basis) for row in training]
        response = [row['y']-offsets.get(row['inspection_id'],0) for row in training]
        mean, covariance = gaussian_posterior(design, response, noise, precision)
        result = {'schema':'polyforge.bayesian_model/0.1','name':snapshot.get('name','Research dataset')+' · Bayesian process model',
                  'model_type':'bayesian_polynomial_discrepancy' if baseline else 'bayesian_polynomial_regression',
                  'status':'fitted', 'dataset_id':dataset['id'], 'basis':basis,
                  'coefficients':mean.tolist(), 'posterior_covariance':covariance.tolist(),
                  'prior':{'mean':[0.]*(degree+1),'precision':precision,'coefficient_unit':snapshot['unit']},
                  'observation_noise':assumption, 'baseline':baseline,
                  'feature':snapshot['feature'],'feature_unit':snapshot['feature_unit'],
                  'property':snapshot['property'],'unit':snapshot['unit'],
                  'method_revision':snapshot.get('method_revision'),
                  'domain':dict(snapshot.get('domain',{}),x_min=min(row['x'] for row in training),x_max=max(row['x'] for row in training)),
                  'nature':'synthetic' if snapshot['nature']=='synthetic' else 'prediction',
                  'training_nature':snapshot['nature'],'output_origin':'model_prediction',
                  'qualification':_qualification(snapshot['nature']),
                  'training':{'count':len(training),'lot_ids':sorted({row['lot_id'] for row in training}),
                              'inspection_ids':[row['inspection_id'] for row in training]}}
        training_residuals = [row['y']-_predict(result,row['x'],offsets.get(row['inspection_id'],0))['mean'] for row in training]
        result['training']['rmse'] = math.sqrt(math.fsum(value**2 for value in training_residuals)/len(training))
        predictions = []
        for row in held:
            prediction = _predict(result,row['x'],offsets.get(row['inspection_id'],0))
            variance = prediction['epistemic_std']**2
            hold_std = _number(noise_std, 'noise_std', positive=True) if noise_std is not None else row['uncertainty']
            if floor is not None:
                hold_std = max(hold_std, floor)
            predictive_std = math.sqrt(variance+hold_std**2)
            residual = row['y']-prediction['mean']
            predictions.append(dict(prediction, predictive_std=predictive_std, inspection_id=row['inspection_id'],
                                    lot_id=row['lot_id'], x=row['x'], actual=row['y'],
                                    predicted=prediction['mean'], residual=residual,
                                    interval_lower=prediction['mean']-NORMAL_95*predictive_std,
                                    interval_upper=prediction['mean']+NORMAL_95*predictive_std,
                                    covered=abs(residual)<=NORMAL_95*predictive_std))
        result['holdout'] = {'count':len(held),'lot_ids':sorted({row['lot_id'] for row in held}),
                             'rmse':math.sqrt(math.fsum(p['residual']**2 for p in predictions)/len(predictions)),
                             'bias':math.fsum(p['residual'] for p in predictions)/len(predictions),
                             'coverage_95':sum(p['covered'] for p in predictions)/len(predictions),
                             'predictions':predictions,
                             'policy':'Descriptive normal intervals conditional on declared noise and prior; coverage not established'}
        result['limitations'] = [
            'Polynomial Bayesian linear association; no causal mechanism or universal material predictor.',
            'Prior precision and noise/covariance are declared assumptions, not estimated lot/process variability.',
            'Held-out uncertainty uses its declared measurement uncertainty and independent new-point noise.',
            'No calibration-holdout cross-covariance is supplied; correlated later observations need an extended model.',
            'Inspecting holdout diagnostics makes them development information for later revisions; obtain new independent confirmation.',
            'No manufacturing, regulatory or product release is authorized.',
        ]
        return result, parents

    def _propose(self, data):
        model_record = self._ref(data.get('model_id'), 'bayesian_model')
        model = model_record['payload']
        candidates = data.get('candidates')
        if not isinstance(candidates, list) or not 1 <= len(candidates) <= 2500:
            raise ValueError('candidates must contain 1–2500 declared process points')
        target = _object(data.get('target'), 'target')
        if 'min' not in target and 'max' not in target:
            raise ValueError('Target requires min and/or max')
        unit = target.get('unit',model['unit'])
        bounds = {key:convert_process_quantity(_number(target[key],key),unit,model['unit']) for key in ('min','max') if key in target}
        if bounds.get('min',-math.inf)>bounds.get('max',math.inf):
            raise ValueError('Target min exceeds max')
        budget = _number(data.get('budget'), 'budget', minimum=0)
        maximum = _integer(data.get('max_count',5),'max_count',maximum=100)
        weight = _number(data.get('exploration_weight',1),'exploration_weight',minimum=0)
        allow_exploration = data.get('allow_exploration',False)
        if not isinstance(allow_exploration,bool):
            raise ValueError('allow_exploration must be boolean')
        entries = []; seen = set()
        for candidate in candidates:
            _object(candidate,'candidate')
            x = convert_process_quantity(_number(candidate.get('value'),'candidate value'),_text(candidate,'unit'),model['feature_unit'])
            cost = _number(candidate.get('cost'),'candidate cost',positive=True)
            if x in seen:
                raise ValueError('Candidate values must be distinct after unit conversion')
            seen.add(x)
            in_domain = model['domain']['x_min']<=x<=model['domain']['x_max']
            reasons=[]
            if not in_domain and not allow_exploration:
                reasons.append('Outside the observed calibration domain')
            baseline = 0
            if model.get('baseline'):
                if 'baseline_value' not in candidate:
                    reasons.append('Discrepancy prediction requires an explicit matching model baseline')
                else:
                    baseline = convert_process_quantity(_number(candidate['baseline_value'],'candidate baseline'),candidate.get('baseline_unit',model['unit']),model['unit'])
            prediction = _predict(model,x,baseline)
            std = prediction['predictive_std']
            def cdf(value):
                return .5*(1+math.erf(value/math.sqrt(2)))
            lower = cdf((bounds['min']-prediction['mean'])/std) if 'min' in bounds else 0
            upper = cdf((bounds['max']-prediction['mean'])/std) if 'max' in bounds else 1
            probability = max(0.,upper-lower)
            entries.append(dict(prediction,value=x,unit=model['feature_unit'],cost=cost,
                                eligible=not reasons,reasons=reasons,in_domain=in_domain,
                                research_extrapolation=not in_domain,
                                modeled_target_probability=probability))
        eligible=[entry for entry in entries if entry['eligible']]
        maximum_std=max((entry['epistemic_std'] for entry in eligible),default=1) or 1
        for entry in entries:
            entry['score']=(entry['modeled_target_probability']+weight*entry['epistemic_std']/maximum_std)/entry['cost']
            entry['rationale']='Declared target probability plus normalized epistemic uncertainty, divided by declared cost.'
        selected=[];remaining=budget
        for entry in sorted(eligible,key=lambda p:(-p['score'],p['value'])):
            if len(selected)>=maximum:
                break
            if entry['cost']<=remaining+1e-12:
                selected.append(deepcopy(entry));remaining-=entry['cost']
        status='proposed' if selected else ('no_feasible_candidate' if not eligible else 'budget_exhausted')
        result={'schema':'polyforge.model_experiment_proposal/0.1','model_id':model_record['id'],
                'status':status,'candidates':entries,'selected':selected,'target':dict(bounds,unit=model['unit']),
                'budget':budget,'total_cost':sum(entry['cost'] for entry in selected),
                'cost_unit':data.get('cost_unit','declared_relative_cost'),
                'max_count':maximum,'allow_exploration':allow_exploration,
                'acquisition':'finite_grid_probability_uncertainty_per_cost/0.1',
                'nature':model['nature'],'training_nature':model['training_nature'],
                'output_origin':'model_prediction','qualification':model['qualification'],
                'limitations':['Heuristic acquisition; no claim of expected-improvement or experimental-design optimality.',
                               'Probabilities are conditional on the recorded model assumptions, without calibrated coverage.',
                               'Extrapolation, when explicitly enabled, remains research-only. No physical experiment is dispatched.']}
        return result,[model_record['id']]

    def _iteration(self,data):
        campaign=self._ref(data.get('campaign_id'),'campaign')
        model=self._ref(data.get('model_id'),{'bayesian_model','process_model'})
        proposal=self._ref(data.get('proposal_id'),{'model_experiment_proposal','change_proposal'})
        if proposal['payload'].get('model_id')!=model['id']:
            raise ValueError('Proposal must reference the selected model revision')
        ids=_ids(data.get('observation_ids',[]),'observation_ids')
        evidence=[self._ref(key,{'observation','inspection'}) for key in ids]
        dataset=self._ref(model['payload']['dataset_id'],'dataset_snapshot')
        prior_ids={row['inspection_id'] for row in dataset['payload']['rows']}
        if prior_ids.intersection(ids):
            raise ValueError('Iteration observations must be new evidence, not reused calibration/holdout observations')
        spent=_number(data.get('budget_spent'),'budget_spent',minimum=0)
        limit=_number(data.get('budget_limit'),'budget_limit',minimum=0)
        policy=_object(data.get('stop_policy'),'stop_policy')
        for key in ('rmse_max','bias_max'):
            if key in policy:_number(policy[key],key,minimum=0)
        if 'coverage_min' in policy:_number(policy['coverage_min'],'coverage_min',minimum=0,maximum=1)
        minimum=_integer(policy.get('min_new_observations',1),'min_new_observations')
        parents=[campaign['id'],model['id'],proposal['id']]+ids
        prior=None
        if data.get('previous_iteration_id'):
            prior=self._ref(data['previous_iteration_id'],'research_iteration')
            if prior['payload']['campaign_id']!=campaign['id'] or spent<prior['payload']['budget_spent']:
                raise ValueError('Iteration must continue the same campaign with nondecreasing spent budget')
            reused=set()
            cursor=prior
            while cursor:
                reused.update(cursor['payload'].get('observation_ids',[]))
                previous=cursor['payload'].get('previous_iteration_id')
                cursor=self._ref(previous,'research_iteration') if previous else None
            if reused.intersection(ids):
                raise ValueError('Iteration observations must be new to this campaign iteration chain')
            parents.append(prior['id'])
        diagnostics=[]
        metrics=model['payload'].get('holdout',{})
        if 'rmse_max' in policy and metrics.get('rmse') is not None and metrics['rmse']>policy['rmse_max']:
            diagnostics.append('Held-out RMSE exceeds the declared research threshold')
        if 'bias_max' in policy and metrics.get('bias') is not None and abs(metrics['bias'])>policy['bias_max']:
            diagnostics.append('Held-out bias exceeds the declared research threshold')
        if 'coverage_min' in policy and metrics.get('coverage_95') is not None and metrics['coverage_95']<policy['coverage_min']:
            diagnostics.append('Descriptive held-out interval coverage is below the declared research threshold')
        reasons=[]
        required=('rmse_max','bias_max')
        incomplete=any(key not in policy for key in required) or any(metrics.get(key) is None for key in ('rmse','bias'))
        if 'coverage_min' in policy and metrics.get('coverage_95') is None:
            incomplete=True
            reasons.append('Model has no held-out interval-coverage metric')
        training_nature=model['payload'].get('training_nature',model['payload'].get('nature'))
        if any(record['payload'].get('nature')!=training_nature for record in evidence):
            incomplete=True
            reasons.append('New observation origins differ from the selected model calibration evidence')
        for record in evidence:
            payload = record['payload']
            if payload.get('property') != model['payload'].get('property') or payload.get('method_revision') != model['payload'].get('method_revision') or payload.get('qualifier', '=') != '=':
                incomplete=True
                reasons.append('New observations do not match the model property/method and uncensored outcome')
                continue
            try:
                convert_process_quantity(_number(payload.get('value'), 'observation value'), _text(payload, 'unit'), model['payload']['unit'])
            except ValueError:
                incomplete=True
                reasons.append('New observation quantity is incompatible with the model')
            context=self._context(record)
            if any(context.get(key)!=value for key,value in model['payload'].get('domain',{}).items() if key not in ('x_min','x_max')):
                incomplete=True
                reasons.append('New observations lack the selected model applicability context')
        selected=proposal['payload'].get('selected')
        proposal_status=proposal['payload'].get('status')
        if diagnostics:
            status='model_mismatch';reasons=diagnostics+reasons
        elif spent>=limit:
            status='budget_exhausted';reasons.append('Declared research budget is exhausted')
        elif proposal_status=='no_feasible_candidate' or selected==[]:
            status='no_feasible_candidate';reasons.append('No eligible proposed experiment remains')
        elif proposal_status in ('blocked','budget_exhausted'):
            status='insufficient_information';reasons.append('The selected proposal is blocked or unaffordable')
        elif not evidence:
            status='awaiting_measurements';reasons.append('No new observations are linked')
        elif incomplete or len(evidence)<minimum:
            status='insufficient_information';reasons.append('Declared diagnostic thresholds, metrics or fresh observations are incomplete')
        else:
            status='ready_for_confirmation';reasons.append('Declared research checks permit planning separate frozen confirmation; release is not authorized')
        result=dict(data,status=status,reasons=reasons,diagnostic_metrics=deepcopy(metrics),
                    training_nature=training_nature,qualification=_qualification(training_nature),
                    release_authorized=False,new_observations_used_for_fitting=False,policy_interpretation='Explicit software stopping heuristics, not validated statistical or manufacturing acceptance criteria',
                    revision=REVISION)
        return result,parents

    def _context(self,record):
        data=record['payload']
        context=deepcopy(data.get('scope',{})) if isinstance(data.get('scope'),dict) else {}
        for key in ('grade_id','part_id','machine_id','tool_id','assembly_id','lot_id'):
            if key in data:context[key]=data[key]
        if record['kind']=='inspection' and data.get('cycle_id'):
            cycle=self._ref(data['cycle_id'],'cycle')
            order=self._ref(cycle['payload']['work_order_id'],'work_order')
            for key in ('part_id','machine_id','tool_id','assembly_id','lot_id','recipe_id'):
                if key in order['payload']:context[key]=order['payload'][key]
        return context

    def _evaluate_hypothesis(self,data):
        hypothesis=self._ref(data.get('hypothesis_id'),'hypothesis')
        payload=hypothesis['payload'];scope=payload['scope']
        groups={'supporting':[],'conflicting':[]};unresolved=[]
        parents=[hypothesis['id']]
        for label,field in (('supporting','supporting_ids'),('conflicting','conflicting_ids')):
            for key in payload.get(field,[]):
                evidence=self._ref(key);context=self._context(evidence)
                match=all(context.get(name)==value for name,value in scope.items())
                entry={'record_id':key,'kind':evidence['kind'],'nature':evidence['payload'].get('nature','unspecified'),
                       'scope_matches':match,'context':context}
                groups[label].append(entry);parents.append(key)
                if not match:unresolved.append(key)
        support=[e for e in groups['supporting'] if e['scope_matches']]
        conflict=[e for e in groups['conflicting'] if e['scope_matches']]
        status='mixed_evidence' if support and conflict else ('supporting_evidence_present' if support else ('conflicting_evidence_present' if conflict else 'insufficient_information'))
        result={'schema':'polyforge.hypothesis_assessment/0.1','hypothesis_id':hypothesis['id'],
                'status':status,'evidence':groups,'applicability':'unresolved' if unresolved else 'scope_matched',
                'unresolved_context_ids':unresolved,'assessment':'unreviewed','truth_established':False,
                'qualification':'NOT_QUALIFIED',
                'interpretation':'Classifies retained support/conflict assertions and explicit context only; no LLM inference or claim of causal or chemical truth.'}
        return result,parents

    def _compare(self,data):
        ids=_ids(data.get('candidate_ids'),'candidate_ids',False)
        prop=_text(data,'property');unit=_text(data,'unit')
        direction=data.get('direction','maximize')
        if direction not in ('minimize','maximize'):
            raise ValueError('Comparison direction must be minimize or maximize')
        records=[self._ref(key,{'observation','inspection','prediction'}) for key in ids]
        rows=[];methods=set();contexts=[];origins=set();reasons=[]
        requested_scope=data.get('scope',{})
        _object(requested_scope,'scope')
        for record in records:
            payload=record['payload']
            if payload.get('property')!=prop:
                raise ValueError('Candidate properties differ from requested comparison')
            method=_text(payload,'method_revision');methods.add(method)
            value=convert_quantity(_number(payload.get('value'),'candidate value'),_text(payload,'unit'),unit,payload.get('quantity_kind','generic'))
            uncertainty=None
            if payload.get('uncertainty') is not None:
                uncertainty=convert_quantity(_number(payload['uncertainty'],'uncertainty',minimum=0),payload.get('uncertainty_unit',payload['unit']),unit,
                                             'temperature_interval' if payload.get('quantity_kind')=='absolute_temperature' else payload.get('quantity_kind','generic'))
            scope=self._context(record)
            if any(scope.get(key)!=value for key,value in requested_scope.items()):
                reasons.append(f'Candidate {record["id"]} lacks the requested scope')
            if 'conditions' in payload:
                context=payload['conditions']
            elif record['kind']=='inspection' and payload.get('cycle_id'):
                context={key:scope.get(key) for key in ('machine_id','tool_id','part_id','recipe_id','assembly_id')}
            else:
                context=None
                reasons.append(f'Candidate {record["id"]} has no comparison conditions')
            contexts.append(context)
            nature=payload.get('nature','unspecified');origins.add(nature)
            rows.append({'record_id':record['id'],'value':value,'unit':unit,'uncertainty':uncertainty,
                         'qualifier':payload.get('qualifier','='),'nature':nature,'method_revision':method,
                         'scope':scope,'conditions':context})
        if len(methods)!=1:reasons.append('Measurement method revisions differ')
        if any(context!=contexts[0] for context in contexts[1:]):reasons.append('Measurement or manufacturing conditions differ')
        groups=[]
        if not reasons:
            for nature in sorted(origins):
                candidates=[row for row in rows if row['nature']==nature]
                quantified=[row for row in candidates if row['qualifier']=='=']
                ranked=sorted(quantified,key=lambda row:row['value'],reverse=direction=='maximize')
                groups.append({'nature':nature,'ranking':[row['record_id'] for row in ranked],
                               'unranked_bounds':[row['record_id'] for row in candidates if row['qualifier']!='=']})
        result={'schema':'polyforge.candidate_comparison/0.1','status':'context_mismatch' if reasons else ('mixed_origins' if len(origins)>1 else 'comparable'),
                'property':prop,'unit':unit,'direction':direction,'candidates':rows,'groups':groups,'reasons':reasons,
                'qualification':'NOT_QUALIFIED','interpretation':'Ranks uncensored scalar values within evidence-origin groups; uncertainty and bounds remain visible. No qualification is inferred.'}
        return result,ids

    def state(self):
        return {kind:len(self.ledger.list(kind)) for kind in
                ('research_question','hypothesis','research_iteration','bayesian_model','model_experiment_proposal')}
