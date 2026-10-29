"""Bounded material-property Gaussian-process mathematics.

This module does not fit hyperparameters, establish causality or grant material
qualification. Its uncertainty is conditional on declared kernel/noise assumptions.
Units, physical context, evidence origins and validation live in the caller.
"""
from __future__ import annotations

import math

import numpy as np

SCHEMA = 'polyforge.discovery_gp/0.1'
MAX_TRAINING_ROWS = 256
MAX_FEATURES = 32
MAX_PREDICTION_ROWS = 4096


def _number(value, name, *, minimum=None, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    value = float(value)
    if positive and value <= 0 or minimum is not None and value < minimum:
        raise ValueError(f'{name} must be {"positive" if positive else "nonnegative"}')
    return value


def _vector(values, name, size, *, minimum=None, positive=False):
    if not isinstance(values, (list, tuple)) or len(values) != size:
        raise ValueError(f'{name} must have {size} entries')
    return np.array([_number(v, name, minimum=minimum, positive=positive) for v in values], dtype=float)


def _matrix(values, name, max_rows, *, width=None, max_columns=MAX_FEATURES):
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= max_rows:
        raise ValueError(f'{name} requires 1–{max_rows} rows')
    first = values[0]
    if not isinstance(first, (list, tuple)) or not 1 <= len(first) <= max_columns:
        raise ValueError(f'{name} requires 1–{max_columns} columns')
    columns = width if width is not None else len(first)
    if any(not isinstance(row, (list, tuple)) or len(row) != columns for row in values):
        raise ValueError(f'{name} rows must have {columns} features')
    return np.array([[_number(v, name) for v in row] for row in values], dtype=float)


def _finite(values, message):
    if not np.all(np.isfinite(values)):
        raise ValueError(message)
    return values


def _variance(value, name, *, positive=False):
    value = _number(value, name, minimum=0, positive=positive)
    variance = value*value
    if not math.isfinite(variance) or value > 0 and variance == 0:
        raise ValueError(f'{name} variance overflows or underflows at the declared scale')
    return variance


def _normalization(x):
    count, width = x.shape
    # Divide before summation and norm accumulation so representable large
    # feature scales need not overflow merely while computing their statistics.
    try:
        center = np.array([math.fsum(float(v)/count for v in x[:, j]) for j in range(width)])
        with np.errstate(over='ignore', invalid='ignore'):
            centered = x-center
        _finite(centered, 'Feature centering overflows at the declared scales')
        scale = np.array([math.hypot(*(float(v)/math.sqrt(count) for v in centered[:, j]))
                          for j in range(width)])
    except (OverflowError, ValueError) as exc:
        raise ValueError('Feature normalization overflows at the declared scales') from exc
    constant = np.all(x == x[0], axis=0)
    scale[constant] = 1.
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0):
        raise ValueError('Nonconstant feature variance is not representable at the declared scales')
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        normalized = centered/scale
    _finite(normalized, 'Feature normalization is not finite')
    return center, scale, constant, normalized


def _distance_squared(a, b, length_scales):
    distance = np.zeros((len(a), len(b)))
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        for column, length in enumerate(length_scales):
            delta = (a[:, None, column]-b[None, :, column])/length
            distance += delta*delta
    return _finite(distance, 'ARD feature distance overflows at the declared scales')


def _kernel(a, b, length_scales, signal_variance):
    distance = _distance_squared(a, b, length_scales)
    return signal_variance*np.exp(-.5*distance), distance


def _covariance(normalized, lengths, variance, noise):
    covariance, _ = _kernel(normalized, normalized, lengths, variance)
    with np.errstate(over='ignore', invalid='ignore'):
        covariance[np.diag_indices(len(normalized))] += noise
    return _finite(covariance, 'Observation covariance overflows at the declared scales')


def fit_gp(x, y, noise_std, *, length_scales, signal_std, prior_mean=None):
    """Fit a declared ARD squared-exponential kernel to at most 256 observations.

    Feature normalization uses only these training rows. ``length_scales`` are
    positive values in the resulting standardized coordinates; ``signal_std``
    and each ``noise_std`` use the caller's response unit. Observation noise is
    independent and nonnegative, with at least one strictly positive standard
    deviation. Singular systems are rejected without adding jitter. An omitted
    constant prior mean is estimated from the training responses and labeled.
    """
    features = _matrix(x, 'Training features', MAX_TRAINING_ROWS)
    count, width = features.shape
    responses = _vector(y, 'Training responses', count)
    noise = _vector(noise_std, 'Observation noise standard deviations', count, minimum=0)
    if not np.any(noise > 0):
        raise ValueError('At least one positive observation-noise standard deviation is required')
    noise_variance = np.array([_variance(float(v), 'Observation noise') for v in noise])
    lengths = _vector(length_scales, 'ARD length scales', width, positive=True)
    signal_variance = _variance(signal_std, 'Signal standard deviation', positive=True)
    empirical = prior_mean is None
    if empirical:
        try:
            mean = math.fsum(float(v)/count for v in responses)
        except OverflowError as exc:
            raise ValueError('Empirical training mean overflows') from exc
    else:
        mean = _number(prior_mean, 'Prior mean')
    center, scale, constant, normalized = _normalization(features)
    covariance = _covariance(normalized, lengths, signal_variance, noise_variance)
    with np.errstate(over='ignore', invalid='ignore'):
        residual = responses-mean
    _finite(residual, 'Centered responses overflow at the declared scales')
    try:
        with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
            factor = np.linalg.cholesky(covariance)
            alpha = np.linalg.solve(factor.T, np.linalg.solve(factor, residual))
    except np.linalg.LinAlgError as exc:
        raise ValueError('Observation covariance is not positive definite or is numerically singular; no jitter was added') from exc
    _finite(factor, 'Covariance factor is not finite')
    _finite(alpha, 'Posterior coefficients are not finite at the declared scales')
    return {
        'schema': SCHEMA,
        'model_type': 'ard_squared_exponential_gp',
        'training': {'x': features.tolist(), 'y': responses.tolist(), 'noise_std': noise.tolist(),
                     'count': count, 'feature_count': width},
        'normalization': {'center': center.tolist(), 'scale': scale.tolist(),
                          'constant_features': constant.tolist(), 'policy': 'training_population_mean_std'},
        'normalized_x': normalized.tolist(),
        'kernel': {'name': 'squared_exponential_ard', 'length_scales': lengths.tolist(),
                   'signal_std': float(signal_std)},
        'prior_mean': mean,
        'prior_mean_policy': 'empirical_training_mean' if empirical else 'declared_constant',
        'cholesky': factor.tolist(), 'alpha': alpha.tolist(),
        'domain': {'min': np.min(features, axis=0).tolist(), 'max': np.max(features, axis=0).tolist(),
                   'assessment': 'training_bounding_box_only'},
        'hyperparameters_optimized': False, 'added_jitter': 0.,
        'limitations': [
            'Numerical posterior uncertainty is conditional on the declared kernel and independent-noise model.',
            'Bounding-box membership is not chemical applicability, interpolation within a convex hull, or validated coverage.',
            'The model does not establish causality, material qualification or prospective experimental accuracy.',
        ],
    }


def _read_model(model):
    """Check the retained representation before using deserialized factors."""
    if not isinstance(model, dict) or model.get('schema') != SCHEMA or model.get('model_type') != 'ard_squared_exponential_gp':
        raise ValueError('Unsupported Gaussian-process model schema')
    try:
        training, normalization, kernel, domain = (model[k] for k in ('training', 'normalization', 'kernel', 'domain'))
    except KeyError as exc:
        raise ValueError('Model is missing retained training or normalization data') from exc
    if any(not isinstance(value, dict) for value in (training, normalization, kernel, domain)):
        raise ValueError('Model training, normalization, kernel and domain must be objects')
    x = _matrix(training.get('x'), 'Retained training features', MAX_TRAINING_ROWS)
    count, width = x.shape
    if type(training.get('count')) is not int or training['count'] != count or type(training.get('feature_count')) is not int or training['feature_count'] != width:
        raise ValueError('Retained model dimensions differ from its training data')
    y = _vector(training.get('y'), 'Retained training responses', count)
    noise = _vector(training.get('noise_std'), 'Retained observation noise', count, minimum=0)
    if not np.any(noise > 0):
        raise ValueError('Retained observation noise requires at least one positive entry')
    noise_variance = np.array([_variance(float(v), 'Retained observation noise') for v in noise])
    lengths = _vector(kernel.get('length_scales'), 'Retained ARD length scales', width, positive=True)
    variance = _variance(kernel.get('signal_std'), 'Retained signal standard deviation', positive=True)
    if kernel.get('name') != 'squared_exponential_ard' or model.get('added_jitter') != 0 or model.get('hyperparameters_optimized') is not False:
        raise ValueError('Unsupported retained kernel or covariance modification')
    mean = _number(model.get('prior_mean'), 'Retained prior mean')
    policy = model.get('prior_mean_policy')
    if policy not in ('empirical_training_mean', 'declared_constant'):
        raise ValueError('Unknown retained prior-mean policy')
    if policy == 'empirical_training_mean' and not math.isclose(mean, math.fsum(float(v)/count for v in y), rel_tol=1e-12, abs_tol=0):
        raise ValueError('Retained prior mean differs from the training-only empirical mean')
    center = _vector(normalization.get('center'), 'Retained centers', width)
    scale = _vector(normalization.get('scale'), 'Retained scales', width, positive=True)
    computed_center, computed_scale, constant, normalized = _normalization(x)
    if normalization.get('policy') != 'training_population_mean_std' or normalization.get('constant_features') != constant.tolist():
        raise ValueError('Retained normalization policy differs from training data')
    if not np.array_equal(center, computed_center) or not np.array_equal(scale, computed_scale):
        raise ValueError('Retained normalization differs from training-only statistics')
    retained_normalized = _matrix(model.get('normalized_x'), 'Retained normalized features', MAX_TRAINING_ROWS, width=width)
    if retained_normalized.shape != normalized.shape or not np.allclose(retained_normalized, normalized, rtol=1e-12, atol=0):
        raise ValueError('Retained normalized features differ from their source values')
    lo = _vector(domain.get('min'), 'Retained lower bounds', width)
    hi = _vector(domain.get('max'), 'Retained upper bounds', width)
    if not np.array_equal(lo, np.min(x, axis=0)) or not np.array_equal(hi, np.max(x, axis=0)):
        raise ValueError('Retained domain differs from the training bounding box')
    factor = _matrix(model.get('cholesky'), 'Retained covariance factor', MAX_TRAINING_ROWS,
                     width=count, max_columns=MAX_TRAINING_ROWS)
    if factor.shape != (count, count) or np.any(np.diag(factor) <= 0) or np.any(np.triu(factor, 1) != 0):
        raise ValueError('Retained covariance factor must be square, lower triangular and positive on its diagonal')
    alpha = _vector(model.get('alpha'), 'Retained posterior coefficients', count)
    covariance = _covariance(normalized, lengths, variance, noise_variance)
    with np.errstate(over='ignore', invalid='ignore'):
        reconstructed = factor @ factor.T
        solved = covariance @ alpha
        residual = y-mean
    _finite(reconstructed, 'Retained covariance factor reconstruction is not finite')
    _finite(solved, 'Retained posterior coefficients produce nonfinite responses')
    _finite(residual, 'Retained centered responses are not finite')
    covariance_scale = float(np.max(np.abs(covariance)))
    response_scale = max(float(np.max(np.abs(residual))), np.finfo(float).tiny)
    if not np.allclose(reconstructed, covariance, rtol=5e-11, atol=5e-13*covariance_scale):
        raise ValueError('Retained covariance factor differs from the declared kernel/noise')
    if not np.allclose(solved, residual, rtol=1e-7, atol=1e-9*response_scale):
        raise ValueError('Retained posterior coefficients differ from the declared observations')
    return x, normalized, center, scale, lengths, variance, mean, factor, alpha, lo, hi


def predict_gp(model, points, *, future_noise_std=0):
    """Predict means and conditional latent/observation uncertainty.

    Future noise is a caller-declared scalar standard deviation in response
    units. No future observation variance is inferred from the training noise.
    The only applicability flag here is membership in the raw training box;
    the caller must enforce chemistry, methods, origin and context separately.
    """
    x, normalized, center, scale, lengths, variance, mean, factor, alpha, lo, hi = _read_model(model)
    values = _matrix(points, 'Prediction points', MAX_PREDICTION_ROWS, width=x.shape[1])
    future_variance = _variance(future_noise_std, 'Future noise standard deviation')
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        candidates = (values-center)/scale
    _finite(candidates, 'Prediction normalization overflows at the declared scales')
    cross, distance = _kernel(normalized, candidates, lengths, variance)
    try:
        with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
            posterior_mean = mean+cross.T @ alpha
            whitened = np.linalg.solve(factor, cross)
            reductions = np.sum(whitened*whitened, axis=0)
            posterior_variance = variance-reductions
    except np.linalg.LinAlgError as exc:
        raise ValueError('Retained covariance factor cannot be solved') from exc
    _finite(posterior_mean, 'Posterior prediction is not finite')
    _finite(posterior_variance, 'Posterior variance is not finite')
    tolerance = 1e-10*variance
    if np.any(posterior_variance < -tolerance):
        raise ValueError('Posterior variance is substantially negative at the declared numerical scales')
    posterior_variance = np.maximum(posterior_variance, 0.)
    with np.errstate(over='ignore', invalid='ignore'):
        predictive_variance = posterior_variance+future_variance
    _finite(predictive_variance, 'Predictive variance overflows at the declared scales')
    distances = np.sqrt(np.min(distance, axis=0))
    return [{'mean': float(posterior_mean[index]),
             'epistemic_std': math.sqrt(float(posterior_variance[index])),
             'predictive_std': math.sqrt(float(predictive_variance[index])),
             'in_domain': bool(np.all(values[index] >= lo) and np.all(values[index] <= hi)),
             'nearest_training_distance': float(distances[index])}
            for index in range(len(values))]
