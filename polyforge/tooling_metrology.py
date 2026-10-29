"""Pure dimensional comparisons against a frozen tooling revision.

The caller owns exact CAD/source binding, permitted uses and the evidence ledger.
This module neither authenticates an instrument nor applies a CAD/CNC change.
"""
import csv
from datetime import datetime
from decimal import Decimal, localcontext
import io
import json
import math
import re


SCHEMA = 'polyforge.tooling_metrology/0.1'
SPEC_FIELDS = frozenset({'stage', 'reference_temperature_K', 'temperature_tolerance_K', 'features'})
FEATURE_FIELDS = frozenset({'feature_id', 'lower_tolerance_mm', 'upper_tolerance_mm'})
CSV_FIELDS = ('feature_id', 'value_mm', 'expanded_uncertainty_mm', 'temperature_K',
    'method_revision', 'instrument_id', 'captured_at')
ROW_FIELDS = frozenset(CSV_FIELDS) | {'row_number', 'source_line_number', 'raw_values'}
MAX_BYTES = 1024 * 1024
MAX_ROWS = 256
MAX_FEATURES = 32
IDENTIFIER = re.compile(r'[A-Za-z][A-Za-z0-9_.:-]{0,79}', re.ASCII)
DECIMAL_NUMBER = re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', re.ASCII)


def _identifier(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError('feature_id must be a bounded ASCII identifier')
    return value


def _number(value, field, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(field + ' must be a finite number')
    try:
        result = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(field + ' must be representable finite data') from exc
    if not math.isfinite(result) or result < 0 or positive and result == 0:
        raise ValueError(field + ' must be finite and ' + ('positive' if positive else 'nonnegative'))
    return result


def validate_spec(spec):
    """Validate an exact nullable-temperature, asymmetric millimetre specification."""
    if not isinstance(spec, dict) or set(spec) != SPEC_FIELDS:
        raise ValueError('Inspection specification requires exactly the declared fields')
    if not isinstance(spec['stage'], str) or spec['stage'] not in {'insert', 'moulded_part'}:
        raise ValueError('Inspection stage must be insert or moulded_part')
    result = {'stage': spec['stage']}
    for key in ('reference_temperature_K', 'temperature_tolerance_K'):
        result[key] = None if spec[key] is None else _number(spec[key], key)
    features = spec['features']
    if not isinstance(features, list) or not 1 <= len(features) <= MAX_FEATURES:
        raise ValueError('Inspection specification requires 1–32 features')
    result['features'] = []
    seen = set()
    for feature in features:
        if not isinstance(feature, dict) or set(feature) != FEATURE_FIELDS:
            raise ValueError('Each inspection feature requires exactly its ID and asymmetric tolerances')
        feature_id = _identifier(feature['feature_id'])
        if feature_id in seen:
            raise ValueError('Inspection feature IDs must be unique')
        seen.add(feature_id)
        result['features'].append({'feature_id': feature_id,
            'lower_tolerance_mm': _number(feature['lower_tolerance_mm'], 'lower_tolerance_mm'),
            'upper_tolerance_mm': _number(feature['upper_tolerance_mm'], 'upper_tolerance_mm')})
    return result


def _cell_number(cell, field):
    value = cell.strip()
    if not value:
        return None
    if not DECIMAL_NUMBER.fullmatch(value):
        raise ValueError(field + ' must be a decimal number or blank')
    try:
        result = float(value)
        decimal = Decimal(value)
    except (ValueError, ArithmeticError) as exc:
        raise ValueError(field + ' must be a numeric millimetre/Kelvin value or blank') from exc
    if not math.isfinite(result) or not decimal.is_finite() or decimal < 0 or decimal != 0 and result == 0:
        raise ValueError(field + ' must be finite, representable and nonnegative')
    return result


def _row(raw, row_number, source_line_number, requested):
    if not isinstance(raw, dict) or set(raw) != set(CSV_FIELDS):
        raise ValueError('Measurement raw values require exactly the CSV columns')
    for value in raw.values():
        if not isinstance(value, str) or len(value) > 256 or any(ord(c) < 32 for c in value):
            raise ValueError('CSV cells must be bounded text without control characters')
    feature_id = _identifier(raw['feature_id'].strip())
    if feature_id not in requested:
        raise ValueError('Measurement feature is not requested by this inspection specification')
    result = {'row_number': row_number, 'source_line_number': source_line_number,
        'raw_values': dict(raw), 'feature_id': feature_id}
    for key in ('value_mm', 'expanded_uncertainty_mm', 'temperature_K'):
        result[key] = _cell_number(raw[key], key)
    for key in ('method_revision', 'instrument_id', 'captured_at'):
        result[key] = raw[key].strip() or None
    if result['captured_at'] is not None:
        try:
            stamp = datetime.fromisoformat(result['captured_at'].replace('Z', '+00:00'))
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError('Timezone required')
        except (ValueError, OverflowError) as exc:
            raise ValueError('captured_at must be an ISO timestamp with explicit timezone or blank') from exc
    return result


def parse_measurements(content, spec):
    """Parse bounded original UTF-8 CSV bytes; blank cells remain explicit unknowns.

    Identical or differing replicates remain distinct source rows. The exact
    header fixes dimensional units to mm and temperature to K; no unit guessing
    or expression evaluation is performed.
    """
    selected = validate_spec(spec)
    if isinstance(content, bytes):
        if len(content) > MAX_BYTES:
            raise ValueError('Measurement CSV exceeds 1 MiB')
        try:
            content = content.decode('utf-8')
        except UnicodeError as exc:
            raise ValueError('Measurement CSV must be UTF-8') from exc
    elif isinstance(content, str):
        try:
            if len(content.encode('utf-8')) > MAX_BYTES:
                raise ValueError('Measurement CSV exceeds 1 MiB')
        except UnicodeError as exc:
            raise ValueError('Measurement CSV must be UTF-8') from exc
    else:
        raise ValueError('Measurement CSV requires bytes or text')
    requested = {feature['feature_id'] for feature in selected['features']}
    reader = csv.reader(io.StringIO(content, newline=''), strict=True)
    result = []
    try:
        if next(reader, None) != list(CSV_FIELDS):
            raise ValueError('Measurement CSV requires the exact ordered header: ' + ','.join(CSV_FIELDS))
        while True:
            source_line = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                break
            if len(values) != len(CSV_FIELDS):
                raise ValueError('Measurement CSV row has missing or extra columns')
            if len(result) >= MAX_ROWS:
                raise ValueError('Measurement CSV exceeds 256 rows')
            result.append(_row(dict(zip(CSV_FIELDS, values)), len(result) + 2, source_line, requested))
    except csv.Error as exc:
        raise ValueError('Malformed measurement CSV') from exc
    if not result:
        raise ValueError('Measurement CSV requires at least one source row')
    return result


def _derived(value, field):
    try:
        result = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(field + ' is not representable') from exc
    if not math.isfinite(result) or value != 0 and result == 0:
        raise ValueError(field + ' overflows or underflows numeric output')
    return result


def _decimal(value):
    # Compare normalized decimal inputs without introducing a binary-float
    # boundary error, e.g. 100.05 + .05 versus the declared limit 100.1.
    return Decimal(str(value))


def _status(statuses, *, overall=False):
    if 'outside' in statuses:
        return 'outside_declared_tolerance' if overall else 'outside'
    if statuses and all(status == 'within' for status in statuses):
        return 'within_declared_tolerance' if overall else 'within'
    return 'unresolved'


def assess_measurements(spec, measurements, nominal_features):
    """Compare all retained replicates against exact-build nominal millimetres.

    A pass requires every requested feature, complete declared context and its
    entire supplied expanded-uncertainty interval within inclusive limits.
    No instrument calibration, population capability or process release follows.
    """
    selected = validate_spec(spec)
    requested = {feature['feature_id'] for feature in selected['features']}
    if not isinstance(nominal_features, dict) or any(feature not in nominal_features for feature in requested):
        raise ValueError('Exact-build nominal features must include every requested feature')
    nominals = {feature: _number(nominal_features[feature], 'nominal ' + feature, positive=True) for feature in requested}
    if not isinstance(measurements, list) or not 1 <= len(measurements) <= MAX_ROWS:
        raise ValueError('Assessment requires 1–256 parsed measurement rows')
    rows = []
    previous_source_line = 1
    for index, row in enumerate(measurements, 2):
        if not isinstance(row, dict) or set(row) != ROW_FIELDS:
            raise ValueError('Assessment requires complete parsed rows with original raw values')
        source_line = row['source_line_number']
        if isinstance(source_line, bool) or not isinstance(source_line, int) or source_line <= previous_source_line:
            raise ValueError('Measurement source line numbers must increase')
        previous_source_line = source_line
        normalized = _row(row['raw_values'], index, source_line, requested)
        try:
            same = json.dumps(row, sort_keys=True, allow_nan=False) == json.dumps(normalized, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError('Parsed measurement is not finite JSON data') from exc
        if not same:
            raise ValueError('Parsed measurement differs from its original raw values or row identity')
        rows.append(normalized)

    feature_results = []
    checks = []
    deviations = []
    with localcontext() as context:
        context.prec = 40
        for feature in selected['features']:
            feature_id = feature['feature_id']
            nominal = _decimal(nominals[feature_id])
            lower = nominal - _decimal(feature['lower_tolerance_mm'])
            upper = nominal + _decimal(feature['upper_tolerance_mm'])
            limits = [_derived(lower, 'Lower dimensional limit'), _derived(upper, 'Upper dimensional limit')]
            feature_rows = []
            for row in rows:
                if row['feature_id'] != feature_id:
                    continue
                check = dict(row, nominal_mm=nominals[feature_id], limits_mm=limits[:],
                    delta_mm=None, uncertainty_interval_mm=None, review_correction_mm=None,
                    point_outside_declared_tolerance=None, temperature_delta_K=None)
                reasons = []
                for key in ('value_mm', 'expanded_uncertainty_mm', 'temperature_K',
                        'method_revision', 'instrument_id', 'captured_at'):
                    if row[key] is None:
                        reasons.append('unknown_' + key)
                for key in ('reference_temperature_K', 'temperature_tolerance_K'):
                    if selected[key] is None:
                        reasons.append('unknown_' + key)
                if row['temperature_K'] is not None and selected['reference_temperature_K'] is not None:
                    delta_temperature = _decimal(row['temperature_K']) - _decimal(selected['reference_temperature_K'])
                    check['temperature_delta_K'] = _derived(delta_temperature, 'Temperature delta')
                    if selected['temperature_tolerance_K'] is not None and abs(delta_temperature) > _decimal(selected['temperature_tolerance_K']):
                        reasons.append('temperature_outside_declared_context')
                context_reasons = [reason for reason in reasons if reason not in {'unknown_value_mm', 'unknown_expanded_uncertainty_mm'}]
                if row['value_mm'] is not None:
                    measured = _decimal(row['value_mm'])
                    delta = measured - nominal
                    check['delta_mm'] = _derived(delta, 'Dimension delta')
                    check['point_outside_declared_tolerance'] = measured < lower or measured > upper
                    if not context_reasons:
                        check['review_correction_mm'] = _derived(-delta, 'Review-only opposite dimension delta')
                    if row['expanded_uncertainty_mm'] is not None:
                        uncertainty = _decimal(row['expanded_uncertainty_mm'])
                        low, high = measured - uncertainty, measured + uncertainty
                        check['uncertainty_interval_mm'] = [_derived(low, 'Uncertainty lower endpoint'), _derived(high, 'Uncertainty upper endpoint')]
                if reasons:
                    check['status'] = 'unresolved'
                elif low >= lower and high <= upper:
                    check['status'] = 'within'
                elif high < lower or low > upper:
                    check['status'] = 'outside'
                    reasons.append('uncertainty_interval_outside_declared_limits')
                else:
                    check['status'] = 'indeterminate'
                    reasons.append('uncertainty_interval_crosses_declared_limit')
                check['reasons'] = reasons
                check['context_status'] = 'unresolved' if context_reasons else 'complete_as_declared'
                feature_rows.append(check)
                checks.append(check)
                deviations.append({'feature_id': feature_id, 'row_number': row['row_number'],
                    'delta_mm': check['delta_mm'], 'review_correction_mm': check['review_correction_mm'],
                    'uncertainty_interval_mm': check['uncertainty_interval_mm'],
                    'context_status': check['context_status'], 'measurement_status': check['status']})
            feature_results.append({'feature_id': feature_id, 'nominal_mm': nominals[feature_id],
                'limits_mm': limits, 'replicate_count': len(feature_rows),
                'row_numbers': [row['row_number'] for row in feature_rows],
                'status': _status([row['status'] for row in feature_rows]) if feature_rows else 'missing',
                'reasons': [] if feature_rows else ['requested_feature_has_no_measurement']})

    return {'schema': SCHEMA, 'stage': selected['stage'], 'unit': 'mm',
        'status': _status([feature['status'] for feature in feature_results], overall=True),
        'measurement_count': len(checks), 'features': feature_results, 'measurements': checks,
        'feedback': {'basis': 'opposite_observed_dimension_delta_only', 'review_only': True,
            'cad_revision_applied': False, 'shrinkage_inferred': False, 'deviations': deviations},
        'physical_qualification_established': False, 'production_authorized': False,
        'physical_execution_authorized': False, 'machine_write_enabled': False,
        'limitations': [
            'Method/instrument identities and expanded uncertainty are source declarations; calibration and traceability are not established.',
            'All requested source replicates are retained and compared individually; no averaging or population-capability inference is performed.',
            'Temperature must be known and within the frozen declared context; no thermal-expansion correction is invented.',
            'Review correction is only the negative observed dimension delta, not a CNC offset, compensated CAD dimension or shrinkage estimate.',
            'Dimensional conformity does not establish process capability, service durability, physical qualification or production release.']}
