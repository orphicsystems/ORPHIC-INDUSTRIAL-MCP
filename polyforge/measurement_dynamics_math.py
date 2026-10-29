"""Bounded supplied-model temporal uncertainty, filtering and sensor studies.

Input covariances are checked in their declared decimal representation, without
repair or default independence. Linear-state and SVD calculations use float64;
their declared numerical policy is retained. These methods do not fit a physical
model, identify noise, calibrate an instrument or establish an operating release.
"""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations
import math

import numpy as np


REVISION = 'polyforge.measurement_dynamics_math/0.1'
MAX_FRAMES = 32
MAX_JOINT_AXES = 64
MAX_STATES = 8
MAX_SENSORS = 8
MAX_ABS = 1e50


def number(value, name, nullable=False):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and abs(value) <= MAX_ABS
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(name + ' requires finite nonboolean numeric data within 1e50')
    return value


def integer(value, name, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(name + ' exceeds its integer budget')
    return value


def fields(value, name, expected):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError(name + ' requires exactly its declared fields')
    return value


def vector(value, name, count, nullable=False):
    if not isinstance(value, list) or len(value) != count:
        raise ValueError(name + ' differs from its declared dimension')
    return [number(item, name, nullable) for item in value]


def matrix(value, name, rows, columns):
    if not isinstance(value, list) or len(value) != rows:
        raise ValueError(name + ' differs from its declared dimension')
    return [vector(row, name + ' row', columns) for row in value]


def _fraction(value):
    return Fraction(str(value))


def _times(value, count):
    if not isinstance(value, list) or len(value) != count:
        raise ValueError('Timestamp count differs from ordered frames')
    result = []
    for stamp in value:
        # Host clock differences use integer microseconds / 1e6. Keeping that
        # rational internally avoids a long capture span erasing a small gap.
        if isinstance(stamp, Fraction):
            if abs(stamp) > MAX_ABS:
                raise ValueError('Timestamp difference exceeds the numeric domain')
            result.append(stamp)
        else:
            result.append(number(stamp, 'Timestamp', nullable=True))
    return result


def _shown_time(stamp):
    if stamp is None:
        return None, False
    display = _float(stamp, 'Relative timestamp')
    return display, _fraction(display) != _fraction(stamp)


def _float(value, name):
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(name + ' exceeds finite output') from exc
    if not math.isfinite(result) or value != 0 and result == 0:
        raise ValueError(name + ' overflows or underflows finite output')
    return result


def covariance(value, count):
    """Exact-decimal symmetric PSD check, supporting singular declared input."""
    integer(count, 'Covariance dimension', 1, MAX_JOINT_AXES)
    if value is None:
        return None
    selected = matrix(value, 'Covariance', count, count)
    work = [[_fraction(item) for item in row] for row in selected]
    if any(work[i][j] != work[j][i] for i in range(count) for j in range(i)):
        raise ValueError('Covariance must be exactly symmetric')
    for pivot in range(count):
        diagonal = work[pivot][pivot]
        if diagonal < 0:
            raise ValueError('Covariance must be positive semidefinite')
        if diagonal == 0:
            if any(work[row][pivot] != 0 for row in range(pivot + 1, count)):
                raise ValueError('Zero covariance pivot cannot retain cross covariance')
            continue
        for row in range(pivot + 1, count):
            for col in range(row, count):
                updated = work[row][col] - work[row][pivot] * work[col][pivot] / diagonal
                work[row][col] = updated
                work[col][row] = updated
    return selected


def _linear_means(values, rows):
    result = []
    for row in rows:
        selected = [(index, coefficient) for index, coefficient in enumerate(row) if coefficient != 0]
        if any(values[index] is None for index, _ in selected):
            result.append(None)
        else:
            result.append(_float(sum((_fraction(coefficient) * _fraction(values[index])
                for index, coefficient in selected), Fraction(0)), 'Linear temporal value'))
    return result


def _propagate(rows, c):
    if c is None:
        return None
    selected = [[(i, _fraction(value)) for i, value in enumerate(row) if value != 0] for row in rows]
    result = [[0.] * len(rows) for _ in rows]
    for i, left in enumerate(selected):
        for j in range(i, len(rows)):
            exact = sum((a * _fraction(c[k][l]) * b for k, a in left for l, b in selected[j]), Fraction(0))
            value = _float(exact, 'Propagated temporal covariance')
            result[i][j] = result[j][i] = value
    return result


def _matmul(left, right, name):
    """Sum declared decimal products before bounded float conversion."""
    return [[_float(sum((_fraction(a) * _fraction(right[k][j])
                for k, a in enumerate(row)), Fraction(0)), name)
             for j in range(len(right[0]))] for row in left]


def _sum_matrices(parts, name):
    return [[_float(sum((_fraction(part[i][j]) for part in parts), Fraction(0)), name)
             for j in range(len(parts[0][0]))] for i in range(len(parts[0]))]


def _affine_means(values, rows, offsets, name):
    result = []
    for row, offset in zip(rows, offsets):
        active = [(i, coefficient) for i, coefficient in enumerate(row) if coefficient != 0]
        result.append(None if any(values[i] is None for i, _ in active) else _float(
            _fraction(offset) + sum((_fraction(coefficient) * _fraction(values[i])
                                    for i, coefficient in active), Fraction(0)), name))
    return result


def causal_fir(values, timestamps, weights, joint_covariance, sample_interval_s, time_tolerance_s):
    """Causal index-ordered FIR; reset support at unknown or irregular clocks.

    Weights are ordered oldest to newest and are neither normalized nor fitted.
    The full frame-major covariance propagates across both channels and output
    windows. Initial/after-gap windows do not fabricate or renormalize samples.
    """
    if not isinstance(values, list):
        raise ValueError('Temporal values require an ordered frame list')
    count = integer(len(values), 'Temporal frame count', 1, MAX_FRAMES)
    if not isinstance(values[0], list):
        raise ValueError('Temporal values require ordered channel arrays')
    channels = integer(len(values[0]), 'Temporal channels', 1, 4)
    integer(count * channels, 'Temporal joint axis count', 1, MAX_JOINT_AXES)
    selected = [vector(row, 'Temporal values', channels, nullable=True) for row in values]
    times = _times(timestamps, count)
    if not isinstance(weights, list):
        raise ValueError('FIR weights require an ordered array')
    window = integer(len(weights), 'FIR support length', 1, 16)
    w = vector(weights, 'FIR weights', window)
    if any(abs(x) > 16 for x in w):
        raise ValueError('FIR coefficient magnitude exceeds sixteen')
    dt = number(sample_interval_s, 'Sample interval')
    tolerance = number(time_tolerance_s, 'Time tolerance')
    if dt <= 0 or tolerance < 0 or tolerance >= dt:
        raise ValueError('Temporal interval must be positive with tolerance below one interval')
    c = covariance(joint_covariance, count * channels)
    known_times = [value for value in times if value is not None]
    if any(_fraction(right) <= _fraction(left) for left, right in zip(known_times, known_times[1:])):
        raise ValueError('Causal timestamps must be strictly increasing')
    flattened = [value for row in selected for value in row]
    frames, transformed_rows, order = [], [], []
    start = 0
    for index, stamp in enumerate(times):
        previous = times[index - 1] if index else None
        gap = bool(index and (stamp is None or previous is None or
            abs(_fraction(stamp) - _fraction(previous) - _fraction(dt)) > _fraction(tolerance)))
        if stamp is None:
            start = index + 1
        elif gap:
            start = index
        support = list(range(index - window + 1, index + 1)) if stamp is not None and index - start + 1 >= window else []
        shown_time, rounded_time = _shown_time(stamp)
        row = {'frame_index': index, 'source_time_s': shown_time, 'source_time_display_rounded': rounded_time, 'gap_before': gap,
            'support_indices': support, 'weight_sum': _float(sum(map(_fraction, w), Fraction(0)), 'Weight sum')}
        if not support:
            row.update(status='insufficient_support', values=[None] * channels,
                       covariance=None, standard_uncertainties=None)
        else:
            coefficients = [[0.] * (count * channels) for _ in range(channels)]
            for source_index, coefficient in zip(support, w):
                for axis in range(channels):
                    coefficients[axis][source_index * channels + axis] = coefficient
            means = _linear_means(flattened, coefficients)
            propagated = _propagate(coefficients, c)
            row.update(status='computed' if propagated is not None and all(x is not None for x in means) else 'unresolved',
                       values=means, covariance=propagated,
                       standard_uncertainties=None if propagated is None else [math.sqrt(propagated[j][j]) for j in range(channels)])
            transformed_rows.extend(coefficients)
            order.extend({'frame_index': index, 'axis_index': axis} for axis in range(channels))
        frames.append(row)
    return {'status': 'computed' if all(row['status'] == 'computed' for row in frames if row['support_indices'])
            and transformed_rows else 'unresolved',
        'frames': frames, 'covariance_output_order': order,
        'joint_output_covariance': _propagate(transformed_rows, c),
        'covariance_input_order': 'frame_major_then_axis_order',
        'method': 'explicit_causal_fir_full_joint_temporal_covariance',
        'coefficient_normalization_performed': False}


STATE_FIELDS = {'transition', 'transition_offset', 'observation', 'observation_offset',
    'initial_mean', 'initial_covariance', 'initial_time_s', 'process_covariance',
    'measurement_covariance', 'process_measurement_covariance', 'sample_interval_s',
    'time_tolerance_s', 'noise_assumption', 'numerical_relative_tolerance'}


def validate_state_model(model):
    fields(model, 'Linear state model', STATE_FIELDS)
    f = model['transition']
    if not isinstance(f, list):
        raise ValueError('Transition requires a square matrix')
    n = integer(len(f), 'State count', 1, MAX_STATES)
    matrix(f, 'Transition', n, n)
    h = model['observation']
    if not isinstance(h, list):
        raise ValueError('Observation requires a rectangular matrix')
    m = integer(len(h), 'Measurement count', 1, MAX_SENSORS)
    matrix(h, 'Observation', m, n)
    vector(model['transition_offset'], 'Transition offset', n)
    vector(model['observation_offset'], 'Observation offset', m)
    vector(model['initial_mean'], 'Initial mean', n, nullable=True)
    covariance(model['initial_covariance'], n)
    q = covariance(model['process_covariance'], n)
    r = covariance(model['measurement_covariance'], m)
    cross = model['process_measurement_covariance']
    if cross is not None:
        cross = matrix(cross, 'Process/measurement covariance', n, m)
    if q is not None and r is not None and cross is not None:
        joint = [q[i] + cross[i] for i in range(n)]
        joint += [[cross[i][j] for i in range(n)] + r[j] for j in range(m)]
        covariance(joint, n + m)
    number(model['initial_time_s'], 'Initial time')
    dt = number(model['sample_interval_s'], 'Sample interval')
    tolerance = number(model['time_tolerance_s'], 'Time tolerance')
    if dt <= 0 or not 0 <= tolerance < dt:
        raise ValueError('State time tolerance must lie below its positive sample interval')
    if model['noise_assumption'] != 'white_joint_process_measurement_independent_of_prior':
        raise ValueError('Declare the supplied white joint-noise and prior independence assumption')
    relative = number(model['numerical_relative_tolerance'], 'Numerical relative tolerance')
    if not 0 < relative <= 1e-6:
        raise ValueError('Declare a numerical relative tolerance within (0, 1e-6]')
    return n, m


def _computed_covariance(value):
    """Record computed symmetry normalization; never repair declared input."""
    if not np.isfinite(value).all():
        raise ValueError('Computed covariance exceeds finite output')
    asymmetry = float(np.max(np.abs(value - value.T)))
    symmetric = (value + value.T) / 2
    # Small negative directions are not clipped. A caller can revise a badly
    # conditioned numerical study instead of receiving invented precision.
    if np.linalg.eigvalsh(symmetric).min() < 0:
        raise ValueError('Computed covariance has a negative numerical direction')
    return symmetric, asymmetry


def _finite_array(value, name):
    result = np.asarray(value, dtype=float)
    if not np.isfinite(result).all():
        raise ValueError(name + ' exceeds finite output')
    return result


def linear_gaussian_state(model, measurements, timestamps):
    """Supplied linear Gaussian filter with explicit correlated noise.

    The caller declares Cov(process noise, measurement noise), including an
    explicit zero matrix when independence is assumed. Unknown covariance stays
    unknown; unknown measurement uncertainty never produces a Kalman update.
    A clock gap blocks further states until another plan supplies an initial
    state. Missing measurements retain a model prediction with an explicit status.
    """
    n, m = validate_state_model(model)
    if not isinstance(measurements, list):
        raise ValueError('Measurements require ordered frames')
    count = integer(len(measurements), 'State frames', 1, MAX_FRAMES)
    values = [vector(row, 'Measurement', m, nullable=True) for row in measurements]
    times = _times(timestamps, count)
    known = [value for value in times if value is not None]
    if any(_fraction(b) <= _fraction(a) for a, b in zip(known, known[1:])):
        raise ValueError('State timestamps must be strictly increasing')
    h = np.asarray(model['observation'], dtype=float)
    offset, zoffset = model['transition_offset'], model['observation_offset']
    mean = deepcopy(model['initial_mean'])
    p = None if model['initial_covariance'] is None else np.asarray(model['initial_covariance'], dtype=float)
    q = None if model['process_covariance'] is None else np.asarray(model['process_covariance'], dtype=float)
    r = None if model['measurement_covariance'] is None else np.asarray(model['measurement_covariance'], dtype=float)
    cross = None if model['process_measurement_covariance'] is None else np.asarray(model['process_measurement_covariance'], dtype=float)
    previous_time = model['initial_time_s']
    blocked, frames = False, []
    for index, (z, stamp) in enumerate(zip(values, times)):
        if stamp is None or previous_time is None or abs(_fraction(stamp) - _fraction(previous_time)
                - _fraction(model['sample_interval_s'])) > _fraction(model['time_tolerance_s']):
            blocked = True
        previous_time = stamp
        shown_time, rounded_time = _shown_time(stamp)
        row = {'frame_index': index, 'source_time_s': shown_time, 'source_time_display_rounded': rounded_time, 'selected_measurement_indices': [],
               'gain': None, 'innovation': None, 'innovation_covariance': None,
               'computed_covariance_symmetry_residual': None}
        if blocked:
            row.update(status='blocked_time_support', mean=None, covariance=None)
            frames.append(row)
            continue
        predicted = _affine_means(mean, model['transition'], offset, 'State prediction')
        pp = None if p is None or q is None else _finite_array(_sum_matrices([
            _propagate(model['transition'], p.tolist()), q.tolist()], 'State prediction covariance'),
            'State prediction covariance')
        if pp is not None:
            pp, asymmetry = _computed_covariance(pp)
            row['computed_covariance_symmetry_residual'] = asymmetry
        selected = [j for j, value in enumerate(z) if value is not None]
        row['selected_measurement_indices'] = selected
        status = 'updated'
        if any(value is None for value in predicted):
            status = 'prediction_only_unknown_prior_state'
        elif pp is None:
            status = 'prediction_only_unknown_covariance'
        elif r is None:
            status = 'prediction_only_unknown_measurement_covariance'
        elif cross is None:
            status = 'prediction_only_unknown_cross_covariance'
        elif not selected:
            status = 'prediction_only_missing_measurements'
        if status != 'updated':
            mean, p = predicted, pp
        else:
            hh = h[selected, :]
            rr = r[np.ix_(selected, selected)]
            cc = cross[:, selected]
            residual_rows = [[-value for value in row] for row in hh.tolist()]
            residual_offsets = [_float(_fraction(z[j]) - _fraction(zoffset[j]), 'Innovation offset') for j in selected]
            innovation = _finite_array(_affine_means(predicted, residual_rows, residual_offsets, 'Innovation'), 'Innovation')
            hc = _matmul(hh.tolist(), cc.tolist(), 'Innovation cross covariance')
            innovation_cov = _finite_array(_sum_matrices([
                _propagate(hh.tolist(), pp.tolist()), rr.tolist(), hc, list(map(list, zip(*hc)))],
                'Innovation covariance'), 'Innovation covariance')
            innovation_cov = (innovation_cov + innovation_cov.T) / 2
            eigenvalues = np.linalg.eigvalsh(innovation_cov)
            threshold = model['numerical_relative_tolerance'] * max(float(np.max(np.abs(eigenvalues))), 1e-300)
            row.update(innovation=innovation.tolist(), innovation_covariance=innovation_cov.tolist())
            if eigenvalues.min() <= threshold:
                status = 'prediction_only_singular_innovation'
                mean, p = predicted, pp
            else:
                numerator = _sum_matrices([_matmul(pp.tolist(), hh.T.tolist(), 'Gain covariance'), cc.tolist()],
                                          'Gain covariance')
                gain = np.linalg.solve(innovation_cov, np.asarray(numerator).T).T
                mean = _affine_means(innovation.tolist(), gain.tolist(), predicted, 'Posterior mean')
                kh = _matmul(gain.tolist(), hh.tolist(), 'Posterior transform')
                a = [[_float(Fraction(int(i == j)) - _fraction(kh[i][j]), 'Posterior transform')
                      for j in range(n)] for i in range(n)]
                transform = [a[i] + [-value for value in gain[i].tolist()] for i in range(n)]
                joint = [pp[i].tolist() + cc[i].tolist() for i in range(n)]
                joint += [[cc[i][j] for i in range(n)] + rr[j].tolist() for j in range(len(selected))]
                posterior = np.asarray(_propagate(transform, joint), dtype=float)
                p, asymmetry = _computed_covariance(posterior)
                row.update(gain=gain.tolist(), computed_covariance_symmetry_residual=asymmetry)
        row.update(status=status, mean=deepcopy(mean), covariance=None if p is None else p.tolist())
        frames.append(row)
    return {'status': 'computed' if all(row['status'] == 'updated' for row in frames) else 'unresolved',
        'frames': frames, 'final_mean': frames[-1]['mean'], 'final_covariance': frames[-1]['covariance'],
        'method': 'supplied_linear_gaussian_with_declared_joint_process_measurement_noise',
        'noise_assumption': model['noise_assumption'],
        'computed_covariance_symmetry_normalization': 'arithmetic_average_of_computed_transpose_only',
        'declared_covariance_repair_performed': False,
        'numerical_relative_tolerance': model['numerical_relative_tolerance']}


OBSERVABILITY_FIELDS = {'transition', 'sensitivity', 'measurement_covariance', 'state_scales',
    'horizon', 'sensor_budget', 'relative_rank_tolerance', 'noise_assumption'}


def validate_sensor_model(model):
    fields(model, 'Sensor study', OBSERVABILITY_FIELDS)
    f = model['transition']
    if not isinstance(f, list):
        raise ValueError('Transition requires a matrix')
    n = integer(len(f), 'State count', 1, MAX_STATES)
    matrix(f, 'Transition', n, n)
    h = model['sensitivity']
    if not isinstance(h, list):
        raise ValueError('Sensitivity requires a matrix')
    m = integer(len(h), 'Sensor count', 1, MAX_SENSORS)
    matrix(h, 'Sensitivity', m, n)
    covariance(model['measurement_covariance'], m)
    if any(scale <= 0 for scale in vector(model['state_scales'], 'State scales', n)):
        raise ValueError('State scales must be positive in their declared axis units')
    integer(model['horizon'], 'Observability horizon', 1, 8)
    integer(model['sensor_budget'], 'Sensor budget', 1, m)
    relative = number(model['relative_rank_tolerance'], 'Relative rank tolerance')
    if not 0 < relative <= 1e-2:
        raise ValueError('Relative rank tolerance must lie in (0, .01]')
    if model['noise_assumption'] != 'white_measurement_noise_across_time_source_declared':
        raise ValueError('Declare temporal white-noise assumptions for sensor information')
    return n, m


def _rank(work, tolerance):
    singular = np.linalg.svd(work, compute_uv=False)
    if not np.isfinite(singular).all():
        raise ValueError('Sensitivity singular values exceed finite output')
    cutoff = _float(_fraction(float(singular[0])) * _fraction(tolerance), 'Numerical rank cutoff') if len(singular) else 0.
    rank = int(np.count_nonzero(singular > cutoff))
    return rank, singular.tolist(), cutoff


def sensor_observability(model):
    """Finite-horizon observability and exhaustive bounded sensor-subset study.

    State scales and relative SVD tolerance are caller declared. Full sensor
    noise covariance is used for whitening; missing/singular noise preserves
    algebraic rank but supplies no weighted recommendation.
    """
    n, m = validate_sensor_model(model)
    f = np.asarray(model['transition'], dtype=float)
    h = np.asarray(model['sensitivity'], dtype=float)
    scales = np.diag(model['state_scales'])
    powers = [np.eye(n).tolist()]
    for _ in range(1, model['horizon']):
        powers.append(_matmul(powers[-1], f.tolist(), 'Transition power'))
    scaled = [_matmul(_matmul(h.tolist(), power, 'Observability matrix'), scales.tolist(),
                      'Scaled observability matrix') for power in powers]
    work = _finite_array(np.vstack(scaled), 'Observability matrix')
    rank, singular, cutoff = _rank(work, model['relative_rank_tolerance'])
    result = {'status': 'computed', 'rank': rank,
        'observability_status': 'observable' if rank == n else 'rank_deficient',
        'state_count': n, 'scaled_observability_matrix': work.tolist(),
        'singular_values': singular, 'rank_cutoff': cutoff,
        'state_scales': deepcopy(model['state_scales']),
        'relative_rank_tolerance': model['relative_rank_tolerance'],
        'sensor_subsets': [], 'selected_sensor_indices': None, 'selected_information': None,
        'selection_criterion': 'highest_observable_rank_then_logdet_information_when_full_rank',
        'noise_assumption': model['noise_assumption'], 'empirical_noise_estimated': False}
    if model['measurement_covariance'] is None:
        return dict(result, status='unresolved', recommendation_status='unknown_noise_covariance')
    r = np.asarray(model['measurement_covariance'], dtype=float)
    try:
        np.linalg.cholesky(r)
    except np.linalg.LinAlgError:
        return dict(result, status='unresolved', recommendation_status='singular_noise_covariance')
    best = None
    for subset in combinations(range(m), model['sensor_budget']):
        hs = h[list(subset), :]
        rs = r[np.ix_(subset, subset)]
        chol = np.linalg.cholesky(rs)
        subscaled = [_matmul(_matmul(hs.tolist(), power, 'Observability subset'), scales.tolist(),
                            'Scaled observability subset') for power in powers]
        whitened = _finite_array(np.vstack([np.linalg.solve(chol, block) for block in subscaled]),
                                'Whitened observability')
        subrank, sub_singular, _ = _rank(whitened, model['relative_rank_tolerance'])
        information = _finite_array(_matmul(whitened.T.tolist(), whitened.tolist(), 'Sensor information'), 'Sensor information')
        # Score the original whitened matrix, avoiding the condition-number
        # squaring and determinant cancellation from rounded normal equations.
        logdet = 2 * math.fsum(math.log(value) for value in sub_singular[:n]) if subrank == n else None
        if logdet is not None and not math.isfinite(logdet):
            raise ValueError('Sensor information log determinant exceeds finite output')
        row = {'sensor_indices': list(subset), 'rank': subrank,
               'logdet_information': logdet, 'information': information.tolist(),
               'logdet_method': 'twice_sum_log_whitened_singular_values',
               'information_display_may_obscure_rank': bool(subrank == n and np.linalg.eigvalsh(information).min() <= 0)}
        result['sensor_subsets'].append(row)
        key = (subrank, logdet if logdet is not None else -math.inf)
        if best is None or key > best[0]:
            best = (key, row)
    assert best is not None
    result.update(selected_sensor_indices=best[1]['sensor_indices'], selected_information=best[1]['information'],
                  recommendation_status='full_rank_subset' if best[1]['rank'] == n else 'no_full_rank_subset')
    return result
