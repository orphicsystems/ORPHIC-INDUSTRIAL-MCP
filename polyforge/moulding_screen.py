"""Pure constant-slit pressure and late-time plane-slab cooling screens.

Inputs are explicitly supplied SI numbers or unknowns. This module reads no
ledger, files, models, machine state or reduced-unit molecular trajectories.
"""
import math

SCHEMA = 'polyforge.moulding_screen/0.1'
FIELDS = frozenset({'length_m', 'width_m', 'gap_m', 'shot_volume_m3', 'fill_time_s',
    'viscosity_Pa_s', 'density_kg_m3', 'pressure_allowance_Pa', 'melt_temperature_K',
    'mould_temperature_K', 'ejection_temperature_K', 'thermal_diffusivity_m2_s', 'max_cooling_time_s'})
ALLOW_ZERO = {'pressure_allowance_Pa', 'max_cooling_time_s'}
METRIC_UNITS = {'flow_rate_m3_s': 'm3/s', 'mean_velocity_m_s': 'm/s',
    'wall_shear_rate_s1': '1/s', 'pressure_drop_Pa': 'Pa', 'reynolds_number': '1',
    'width_to_gap_ratio': '1', 'cooling_time_s': 's', 'fourier_number': '1'}


def screen(data):
    """Return independent numerical checks, preserving unknowns and regime limits."""
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError('Moulding screen requires exactly every declared SI field, with null for unknowns')
    inputs = {}
    for key, value in data.items():
        if value is None:
            inputs[key] = None
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(key + ' must be finite numeric SI data or null')
        try:
            numeric = float(value)
        except (ValueError, OverflowError) as exc:
            raise ValueError(key + ' must be representable finite SI data') from exc
        if not math.isfinite(numeric) or numeric < 0 or numeric == 0 and key not in ALLOW_ZERO:
            raise ValueError(key + ' must be finite and ' + ('nonnegative' if key in ALLOW_ZERO else 'positive'))
        inputs[key] = numeric
    values = dict(inputs)
    diagnostics = {}

    def calculate(name, dependencies, operation):
        missing = [key for key in dependencies if values[key] is None]
        if missing:
            values[name] = None
            diagnostics[name] = {'status': 'unresolved', 'reasons': ['unknown_input_or_metric'], 'missing': missing}
            return
        try:
            result = float(operation())
            if not math.isfinite(result) or result <= 0:
                raise ArithmeticError('Nonfinite result or positive quantity underflowed')
        except (ArithmeticError, ValueError) as exc:
            values[name] = None
            diagnostics[name] = {'status': 'unresolved', 'reasons': ['numerical_overflow_underflow_or_division'], 'detail': str(exc)}
        else:
            values[name] = result
            diagnostics[name] = {'status': 'computed', 'reasons': []}

    calculate('width_to_gap_ratio', ['width_m', 'gap_m'], lambda: values['width_m'] / values['gap_m'])
    calculate('flow_rate_m3_s', ['shot_volume_m3', 'fill_time_s'], lambda: values['shot_volume_m3'] / values['fill_time_s'])
    calculate('mean_velocity_m_s', ['flow_rate_m3_s', 'width_m', 'gap_m'],
              lambda: values['flow_rate_m3_s'] / (values['width_m'] * values['gap_m']))
    calculate('wall_shear_rate_s1', ['flow_rate_m3_s', 'width_m', 'gap_m'],
              lambda: 6 * values['flow_rate_m3_s'] / (values['width_m'] * values['gap_m']**2))
    calculate('pressure_drop_Pa', ['viscosity_Pa_s', 'flow_rate_m3_s', 'length_m', 'width_m', 'gap_m'],
              lambda: 12 * values['viscosity_Pa_s'] * values['flow_rate_m3_s'] * values['length_m'] / (values['width_m'] * values['gap_m']**3))
    calculate('reynolds_number', ['density_kg_m3', 'mean_velocity_m_s', 'gap_m', 'viscosity_Pa_s'],
              lambda: values['density_kg_m3'] * values['mean_velocity_m_s'] * (2 * values['gap_m']) / values['viscosity_Pa_s'])
    temperatures = [inputs[key] for key in ('mould_temperature_K', 'ejection_temperature_K', 'melt_temperature_K')]
    ordered = None if any(value is None for value in temperatures) else temperatures[0] < temperatures[1] < temperatures[2]
    if ordered is False:
        values['fourier_number'] = None
        diagnostics['fourier_number'] = {'status': 'unresolved', 'reasons': ['requires_mould_below_ejection_below_melt']}
    else:
        calculate('fourier_number', ['melt_temperature_K', 'mould_temperature_K', 'ejection_temperature_K'],
            lambda: math.log((4 / math.pi) * (values['melt_temperature_K'] - values['mould_temperature_K']) /
                            (values['ejection_temperature_K'] - values['mould_temperature_K'])) / math.pi**2)
    calculate('cooling_time_s', ['fourier_number', 'gap_m', 'thermal_diffusivity_m2_s'],
              lambda: values['fourier_number'] * values['gap_m']**2 / values['thermal_diffusivity_m2_s'])

    checks = {}

    def regime(name, metric, threshold, lower):
        value = values[metric]
        applicable = None if value is None else value >= threshold if lower else value <= threshold
        checks[name] = {'status': 'unresolved' if applicable is None else 'within' if applicable else 'inapplicable',
            'value': value, 'unit': METRIC_UNITS[metric], 'applicable': applicable,
            'minimum' if lower else 'maximum': threshold,
            'reasons': diagnostics[metric]['reasons'][:] if value is None else [] if applicable else ['outside_approximation_regime']}
        return applicable

    wide = regime('slit_geometry', 'width_to_gap_ratio', 10., True)
    creeping = regime('creeping_flow', 'reynolds_number', .1, False)
    late = regime('cooling_approximation', 'fourier_number', .1, True)

    def bound(name, metric, allowance, applicability, reason):
        value = values[metric]
        limit = inputs[allowance]
        reasons = []
        if value is None:
            reasons += diagnostics[metric]['reasons']
        if limit is None:
            reasons.append('unknown_declared_allowance')
        if applicability is not True:
            reasons.append(reason)
        checks[name] = {'status': 'unresolved' if reasons else 'within' if value <= limit else 'outside',
            'value': value, 'allowance': limit, 'unit': METRIC_UNITS[metric],
            'applicable': applicability, 'reasons': reasons}

    pressure_applicable = False if wide is False or creeping is False else True if wide is True and creeping is True else None
    bound('pressure_allowance', 'pressure_drop_Pa', 'pressure_allowance_Pa', pressure_applicable, 'pressure_regime_not_established')
    bound('cooling_time', 'cooling_time_s', 'max_cooling_time_s', late, 'late_time_slab_regime_not_established')
    statuses = [checks[key]['status'] for key in ('pressure_allowance', 'cooling_time')]
    status = ('outside_declared_screen' if 'outside' in statuses else
              'within_declared_screen' if statuses == ['within', 'within'] else 'unresolved_screen')
    return {'schema': SCHEMA, 'status': status, 'inputs_si': inputs,
        'metrics': {key: values[key] for key in METRIC_UNITS}, 'metric_units': dict(METRIC_UNITS),
        'checks': checks, 'diagnostics': diagnostics,
        'assumptions': [
            'Constant rectangular slit; full gap h, width w and streamwise length L.',
            'Isothermal, fully developed creeping flow of an incompressible Newtonian-equivalent fluid with constant supplied viscosity.',
            'Hydraulic diameter convention Dh=2*h, the wide-slit approximation; Reynolds=rho*mean_velocity*(2*h)/viscosity.',
            'Pressure applicability requires width/gap>=10 and Reynolds<=0.1; supplied shot volume/fill time prescribe Q.',
            'Cooling uses the infinite plane slab centre temperature with full thickness equal to gap and constant mould-wall temperature/diffusivity.',
            'First cooling eigenmode is a late-time approximation; Fo=alpha*time/gap^2 must be at least 0.1.',
            'Pressure and cooling checks are separate approximations, without coupled temperature/viscosity feedback.'],
        'limitations': [
            'Screening only: no moving melt front, free surface, entrance/gate losses, packing, solidification coupling, crystallization or warpage solution.',
            'No viscoelasticity, shear/temperature-dependent constitutive integration, fibre orientation, slip, compressibility or tooling deformation.',
            'A passing declared pressure/time bound does not establish complete filling, flash resistance, part quality or machine compatibility.',
            'SI inputs are caller supplied; no reduced-unit molecular conversion or material/machine calibration is inferred.'],
        'fill_solver_executed': False, 'certified_filling_established': False,
        'packing_or_warpage_established': False, 'material_calibration_established': False,
        'production_authorized': False, 'machine_write_enabled': False}
