"""Bounded arithmetic for source-declared measurement models.

These are independent implementations of standard covariance formulas. They do
not fit a calibration, infer independence, validate an instrument or establish a
physical acceptance decision. Numbers denote their retained decimal spelling;
PSD and intermediate sums are evaluated exactly with rational arithmetic. Only
the final representable numerical results and square roots are rounded to floats.
"""
from fractions import Fraction
import math


MAX_AXES = 16
MAX_OUTPUTS = 16
MAX_ABS_INPUT = 1e150


def _dimension(value, name, maximum=MAX_AXES):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(name + ' must be an integer from 1 to ' + str(maximum))
    return value


def _number(value, name, nullable=False):
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(name + ' must be finite numeric data')
    try:
        if not math.isfinite(value) or abs(value) > MAX_ABS_INPUT:
            raise ValueError(name + ' exceeds the finite numeric input domain')
    except OverflowError as exc:
        raise ValueError(name + ' exceeds the finite numeric input domain') from exc
    # Preserve integers and declared decimal float spellings without a lossy
    # intermediate float conversion (notably for retained large integer values).
    return value


def _fraction(value):
    return Fraction(str(value))


def _output(value, name):
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(name + ' is outside representable numeric output') from exc
    if not math.isfinite(result) or value != 0 and result == 0:
        raise ValueError(name + ' overflows or underflows numeric output')
    return result


def _vector(values, name, dimension=None, nullable=False):
    if not isinstance(values, list):
        raise ValueError(name + ' must be a bounded array')
    if dimension is None:
        _dimension(len(values), name + ' length')
    elif len(values) != dimension:
        raise ValueError(name + ' length differs from its declared axis count')
    return [_number(value, name + ' entry', nullable) for value in values]


def _jacobian(value):
    if not isinstance(value, list):
        raise ValueError('Jacobian must be a bounded rectangular matrix')
    _dimension(len(value), 'Jacobian output count', MAX_OUTPUTS)
    if not isinstance(value[0], list):
        raise ValueError('Jacobian rows must be arrays')
    width = _dimension(len(value[0]), 'Jacobian input count')
    return [_vector(row, 'Jacobian row', width) for row in value]


def validate_covariance(covariance, dimension):
    """Retain a full symmetric PSD matrix, or None for unknown covariance.

    An exact rational Schur-complement test admits singular PSD inputs and
    rejects negative pivots or a nonzero covariance beside a zero variance.
    It does not add a tolerance, symmetrize, clip eigenvalues or add jitter.
    """
    _dimension(dimension, 'Covariance dimension')
    if covariance is None:
        return None
    if not isinstance(covariance, list) or len(covariance) != dimension:
        raise ValueError('Covariance must be square with the declared axis count')
    result = [_vector(row, 'Covariance row', dimension) for row in covariance]
    matrix = [[_fraction(value) for value in row] for row in result]
    if any(matrix[i][j] != matrix[j][i]
           for i in range(dimension) for j in range(i)):
        raise ValueError('Covariance must be exactly symmetric in its declared decimals')
    for pivot in range(dimension):
        diagonal = matrix[pivot][pivot]
        if diagonal < 0:
            raise ValueError('Covariance must be positive semidefinite')
        if diagonal == 0:
            if any(matrix[row][pivot] != 0 for row in range(pivot + 1, dimension)):
                raise ValueError('A zero covariance pivot cannot have a nonzero cross term')
            continue
        for row in range(pivot + 1, dimension):
            for col in range(row, dimension):
                updated = matrix[row][col] - matrix[row][pivot] * matrix[col][pivot] / diagonal
                matrix[row][col] = updated
                matrix[col][row] = updated
    return result


def _unknown():
    return {'covariance': None, 'standard_uncertainties': None,
            'budgets': None, 'status': 'unresolved'}


def propagate_covariance(jacobian, covariance):
    """Evaluate J C Jᵀ and signed per-output variance budgets.

    The caller supplies the Jacobian and full joint input covariance in the same
    exact axis order. No missing off-diagonal entry implies independence. Null
    covariance stays unknown even for an all-zero Jacobian.
    """
    selected = _jacobian(jacobian)
    width = len(selected[0])
    declared = validate_covariance(covariance, width)
    if declared is None:
        return _unknown()
    j = [[_fraction(value) for value in row] for row in selected]
    c = [[_fraction(value) for value in row] for row in declared]
    count = len(j)
    transformed = [[Fraction(0) for _ in range(count)] for _ in range(count)]
    for row in range(count):
        for col in range(row, count):
            value = sum((j[row][i] * c[i][k] * j[col][k]
                         for i in range(width) for k in range(width)), Fraction(0))
            transformed[row][col] = value
            transformed[col][row] = value
    numeric = [[_output(value, 'Propagated covariance') for value in row] for row in transformed]
    uncertainties = []
    budgets = []
    for output, coefficients in enumerate(j):
        variance = transformed[output][output]
        if variance < 0:
            # Exact PSD inputs and exact multiplication cannot reach this branch.
            raise ValueError('Propagated covariance has a negative variance')
        uncertainties.append(math.sqrt(numeric[output][output]))
        diagonal_terms = [_output(coefficients[i] ** 2 * c[i][i], 'Diagonal budget term')
                          for i in range(width)]
        cross_terms = [{'i': i, 'j': k,
                        'value': _output(2 * coefficients[i] * coefficients[k] * c[i][k],
                                         'Signed cross budget term')}
                       for i in range(width) for k in range(i + 1, width)]
        budgets.append({'diagonal_terms': diagonal_terms, 'cross_terms': cross_terms,
                        'total_variance': numeric[output][output]})
    return {'covariance': numeric, 'standard_uncertainties': uncertainties,
            'budgets': budgets, 'status': 'computed'}


def linear_combination(values, matrix, offset, covariance):
    """Evaluate y=A x+b and its exact linear covariance transformation."""
    selected = _jacobian(matrix)
    inputs = _vector(values, 'Linear input values', len(selected[0]), nullable=True)
    offsets = _vector(offset, 'Linear offsets', len(selected))
    result = propagate_covariance(selected, covariance)
    means = []
    for row, constant in zip(selected, offsets):
        if any(coefficient != 0 and value is None for coefficient, value in zip(row, inputs)):
            means.append(None)
        else:
            exact = _fraction(constant) + sum((_fraction(coefficient) * _fraction(value)
                for coefficient, value in zip(row, inputs) if coefficient != 0), Fraction(0))
            means.append(_output(exact, 'Linear output value'))
    result.update(values=means, jacobian=selected)
    if any(value is None for value in means):
        result['status'] = 'unresolved'
    return result


def affine_calibration(raw, gain, offset, joint_covariance):
    """Nominal y=g*x+b and first-order full [x,g,b] uncertainty.

    The nominal product is evaluated exactly in the declared decimal values.
    Uncertainty is first-order at that point; omitted nonlinear product terms are
    not inferred. This function does not fit or authenticate a calibration.
    """
    raw = _number(raw, 'Calibration raw value', nullable=True)
    gain = _number(gain, 'Calibration gain', nullable=True)
    offset = _number(offset, 'Calibration offset', nullable=True)
    declared = validate_covariance(joint_covariance, 3)
    jacobian = [[gain, raw, 1]]
    result = _unknown() if raw is None or gain is None else propagate_covariance(jacobian, declared)
    value = None if raw is None or gain is None or offset is None else _output(
        _fraction(gain) * _fraction(raw) + _fraction(offset), 'Calibrated output value')
    result.update(values=[value], jacobian=jacobian,
                  uncertainty_method='first_order_supplied_joint_covariance')
    if value is None:
        result['status'] = 'unresolved'
    return result


def residual_comparison(observed, predicted, joint_covariance):
    """Retain observed-predicted differences and full joint covariance.

    Input covariance order is all observed axes followed by all predicted axes.
    No inverse, standardized score, significance threshold or acceptance rule is
    supplied by this numerical operation.
    """
    measured = _vector(observed, 'Observed values', nullable=True)
    reference = _vector(predicted, 'Predicted values', len(measured), nullable=True)
    count = len(measured)
    _dimension(2 * count, 'Residual joint input count')
    jacobian = [[int(row == col) for col in range(count)] +
                [-int(row == col) for col in range(count)] for row in range(count)]
    result = propagate_covariance(jacobian, joint_covariance)
    values = [None if actual is None or expected is None else
              _output(_fraction(actual) - _fraction(expected), 'Residual value')
              for actual, expected in zip(measured, reference)]
    result.update(values=values, jacobian=jacobian)
    if any(value is None for value in values):
        result['status'] = 'unresolved'
    return result
