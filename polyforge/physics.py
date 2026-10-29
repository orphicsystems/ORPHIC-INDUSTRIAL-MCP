"""Parameterized scientific baselines; retained predictions are never qualification.

Material parameters, domains and their evidence must be supplied by the caller.
No material properties, calibration status or physical observations are invented.
"""
from copy import deepcopy
import math

KINDS = frozenset({'physics_model'})
OPERATIONS = frozenset({'evaluate_viscosity', 'evaluate_pvt', 'simulate_thermal_history',
                        'simulate_cure_kinetics', 'estimate_stretch_thickness'})
REVISION = 'polyforge.physics/0.3'
R = 8.31446261815324

# All entries use exact canonical SI spelling. Temperature is absolute kelvin;
# A2 is a temperature interval and therefore receives no temperature offset.
PARAMETERS = {
    'cross_wlf': {'D1': 'Pa*s', 'A1': '1', 'A2': 'K', 'Tref': 'K', 'tau_star': 'Pa', 'n': '1'},
    'tait': {'b1': 'm3/kg', 'b2': 'm3/(kg*K)', 'b3': 'Pa', 'b4': '1/K', 'C': '1', 'Tref': 'K'},
    'lumped_thermal': {'rho': 'kg/m3', 'cp': 'J/(kg*K)', 'h': 'W/(m2*K)', 'area': 'm2', 'volume': 'm3'},
    'kamal_sourour': {'A1': '1/s', 'E1': 'J/mol', 'A2': '1/s', 'E2': 'J/mol', 'm': '1', 'n': '1'},
    'uniform_stretch': {},
}
DOMAINS = {'cross_wlf': {'temperature': 'K', 'shear_rate': '1/s'},
           'tait': {'temperature': 'K', 'pressure': 'Pa'},
           'lumped_thermal': {'temperature': 'K'},
           'kamal_sourour': {'temperature': 'K', 'alpha': '1'},
           'uniform_stretch': {'lambda_axial': '1', 'lambda_hoop': '1', 'density_ratio': '1'}}
OP_MODELS = {'evaluate_viscosity': 'cross_wlf', 'evaluate_pvt': 'tait',
             'simulate_thermal_history': 'lumped_thermal', 'simulate_cure_kinetics': 'kamal_sourour',
             'estimate_stretch_thickness': 'uniform_stretch'}


def _object(value, field):
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be an object')
    return value


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{field} must be finite numeric')
    return float(value)


def _quantity(value, unit, field):
    _object(value, field)
    if value.get('unit') != unit:
        raise ValueError(f'{field} requires exact canonical unit {unit}')
    return _number(value.get('value'), field)


def _positive(value, field, zero=False):
    if value < 0 or (not zero and value == 0):
        raise ValueError(f'{field} must be {"nonnegative" if zero else "positive"}')
    return value


def _q(value, unit):
    if not math.isfinite(value):
        raise ValueError('Numerical overflow; parameters or operating point cannot be evaluated')
    return {'value': value, 'unit': unit}


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be nonempty text')
    return value


class Physics:
    def __init__(self, ledger):
        self.ledger = ledger

    def _sources(self, source_ids):
        if not isinstance(source_ids, list) or not source_ids or len(source_ids) > 100 or any(not isinstance(x, str) for x in source_ids) or len(set(source_ids)) != len(source_ids):
            raise ValueError('source_ids must contain 1–100 distinct evidence IDs')
        records = []
        for identity in source_ids:
            if not isinstance(identity, str):
                raise ValueError('source_ids must contain evidence IDs')
            record = self.ledger.get(identity)
            if record['kind'] not in {'source', 'observation'}:
                raise ValueError('Physics parameter evidence must reference source or observation')
            records.append(record)
        return records

    def _validate(self, data):
        _object(data, 'physics model')
        _text(data.get('name'), 'name')
        kind = data.get('model_type')
        if not isinstance(kind, str) or kind not in PARAMETERS:
            raise ValueError('Unsupported physics model_type')
        params = _object(data.get('parameters'), 'parameters')
        if set(params) != set(PARAMETERS[kind]):
            raise ValueError(f'{kind} requires exactly these parameters: {", ".join(PARAMETERS[kind])}')
        p = {k: _quantity(params[k], unit, k) for k, unit in PARAMETERS[kind].items()}
        domain = _object(data.get('domain'), 'domain')
        if set(domain) != set(DOMAINS[kind]):
            raise ValueError('Declare exactly the supported domain dimensions for this model')
        ranges = {}
        for key, unit in DOMAINS[kind].items():
            bounds = _object(domain.get(key), f'domain.{key}')
            lo = _quantity(bounds.get('min'), unit, f'domain.{key}.min')
            hi = _quantity(bounds.get('max'), unit, f'domain.{key}.max')
            if lo > hi:
                raise ValueError(f'domain.{key} minimum exceeds maximum')
            if key == 'temperature':
                _positive(lo, 'absolute temperature')
            elif key in {'shear_rate', 'pressure', 'alpha'}:
                _positive(lo, key, zero=True)
            else:
                _positive(lo, key)
            if key == 'alpha' and hi > 1:
                raise ValueError('Cure alpha domain must be within [0,1]')
            ranges[key] = (lo, hi)
        assumptions = data.get('assumptions')
        if not isinstance(assumptions, list) or not assumptions or any(not isinstance(x, str) or not x.strip() for x in assumptions):
            raise ValueError('Explicit nonempty assumptions required')
        if data.get('nature') not in ('synthetic', 'prediction'):
            raise ValueError('Model nature must be synthetic or prediction, never physical')
        if kind == 'cross_wlf':
            for key in ('D1', 'A2', 'Tref', 'tau_star', 'n'):
                _positive(p[key], key)
            _positive(p['A1'], 'A1', zero=True)
            if p['n'] > 1:
                raise ValueError('Cross n must lie in (0,1]')
            if ranges['temperature'][0] - p['Tref'] + p['A2'] <= 0:
                raise ValueError('WLF denominator must be positive throughout declared domain')
        elif kind == 'tait':
            for key in ('b1', 'b3', 'C', 'Tref'):
                _positive(p[key], key)
            _positive(p['b4'], 'b4', zero=True)
            if data.get('phase') not in ('single_phase_melt', 'single_phase_solid'):
                raise ValueError('Tait requires single_phase_melt or single_phase_solid; no phase change')
            if any(p['b1'] + p['b2'] * (t - p['Tref']) <= 0 for t in ranges['temperature']):
                raise ValueError('Tait zero-pressure specific volume must stay positive')
        elif kind == 'lumped_thermal':
            for key in p:
                _positive(p[key], key)
        elif kind == 'kamal_sourour':
            for key in ('A1', 'A2', 'E1', 'E2', 'm'):
                _positive(p[key], key, zero=True)
            _positive(p['n'], 'n')
            if p['A1'] == p['A2'] == 0:
                raise ValueError('At least one Arrhenius prefactor must be positive')
        return p, ranges

    def record(self, kind, data, parents=None):
        if not isinstance(kind, str) or kind not in KINDS:
            raise ValueError('Unsupported physics record kind')
        self._validate(data)
        if parents is not None and (not isinstance(parents, list) or any(not isinstance(x, str) for x in parents)):
            raise ValueError('parents must be a list of record IDs')
        sources = self._sources(data.get('source_ids'))
        result = deepcopy(data)
        # Synthetic evidence cannot become non-synthetic through a model label.
        if any(r['payload'].get('nature') == 'synthetic' for r in sources):
            result['nature'] = 'synthetic'
        result.update(revision=REVISION, qualification='NOT_QUALIFIED',
                      calibration_status='UNVERIFIED_PARAMETER_CARD',
                      evidence_notice='Evidence links retain provenance; they do not authenticate parameters or establish model validity')
        return self.ledger.append(kind, result, list(dict.fromkeys(list(parents or []) + data['source_ids'])))

    def _point(self, data, key, unit, ranges):
        value = _quantity(data.get(key), unit, key)
        if key in ranges and not ranges[key][0] <= value <= ranges[key][1]:
            raise ValueError(f'{key} outside declared applicability domain; extrapolation is disabled')
        return value

    def _segments(self, data, ranges):
        segments = data.get('segments')
        if not isinstance(segments, list) or not segments or len(segments) > 1000:
            raise ValueError('segments must contain 1–1000 explicit temperature/duration segments')
        result = []
        total = 0
        for row in segments:
            _object(row, 'segment')
            temperature = self._point(row, 'temperature', 'K', ranges)
            duration = _positive(_quantity(row.get('duration'), 's', 'duration'), 'duration')
            total += duration
            if total > 31536000:
                raise ValueError('History must not exceed one year')
            result.append((temperature, duration))
        return result

    def operate(self, op, data):
        if not isinstance(op, str) or op not in OPERATIONS:
            raise ValueError('Unsupported physics operation')
        _object(data, 'physics input')
        model = self.ledger.get(data.get('model_id'))
        if model['kind'] != 'physics_model' or model['payload']['model_type'] != OP_MODELS[op]:
            raise ValueError('Operation requires matching physics_model')
        card = model['payload']
        p, ranges = self._validate(card)
        self._sources(card['source_ids'])
        try:
            result = self._evaluate(op, data, card, p, ranges)
        except (OverflowError, ZeroDivisionError) as exc:
            raise ValueError('Numerical overflow or undefined denominator; revise parameter card') from exc
        result.update(model_id=model['id'], model_revision=REVISION, input_snapshot=deepcopy(data),
                      nature=card['nature'], channel='model' if card['nature'] == 'prediction' else 'synthetic_generator',
                      qualification='NOT_QUALIFIED', assumptions=card['assumptions'], domain=card['domain'],
                      source_ids=card['source_ids'], calibration_status=card['calibration_status'])
        record = self.ledger.append('physics_result', result, [model['id']])
        return {'result': record['payload'], 'record': record}

    def _evaluate(self, op, data, card, p, ranges):
        if op == 'evaluate_viscosity':
            temp = self._point(data, 'temperature', 'K', ranges)
            shear = self._point(data, 'shear_rate', '1/s', ranges)
            delta = temp - p['Tref']
            eta0 = p['D1'] * math.exp(-p['A1'] * delta / (p['A2'] + delta))
            if eta0 <= 0:
                raise ValueError('Viscosity underflow; supplied parameters cannot be evaluated')
            # For n=1, the equation specified here has denominator 2 even at zero shear.
            power = (eta0 * shear / p['tau_star']) ** (1 - p['n'])
            eta = eta0 / (1 + power)
            if eta <= 0:
                raise ValueError('Viscosity underflow; supplied parameters cannot be evaluated')
            return {'viscosity': _q(eta, 'Pa*s'), 'zero_shear_parameter': _q(eta0, 'Pa*s'),
                    'equation': 'eta0=D1*exp(-A1*(T-Tref)/(A2+T-Tref)); eta=eta0/(1+(eta0*shear/tau_star)^(1-n))',
                    'limitations': ['Pressure dependence omitted', 'n=1 yields eta0/2 under this exact equation']}
        if op == 'evaluate_pvt':
            temp = self._point(data, 'temperature', 'K', ranges)
            pressure = self._point(data, 'pressure', 'Pa', ranges)
            delta = temp - p['Tref']
            v0 = p['b1'] + p['b2'] * delta
            modulus = p['b3'] * math.exp(-p['b4'] * delta)
            if modulus <= 0:
                raise ValueError('Tait modulus underflow')
            volume = v0 * (1 - p['C'] * math.log1p(pressure / modulus))
            if volume <= 0:
                raise ValueError('Tait specific volume is nonpositive; invalid parameter/domain combination')
            return {'specific_volume': _q(volume, 'm3/kg'), 'density': _q(1 / volume, 'kg/m3'),
                    'bulk_parameter': _q(modulus, 'Pa'), 'phase': card['phase'],
                    'limitations': ['Single-phase compressibility only; no crystallization, shrinkage history or phase transition']}
        if op == 'simulate_thermal_history':
            segments = self._segments(data, ranges)
            initial = self._point({'temperature': data.get('initial_temperature')}, 'temperature', 'K', ranges)
            tau = p['rho'] * p['cp'] * p['volume'] / (p['h'] * p['area'])
            _positive(tau, 'thermal time constant')
            temp, time = initial, 0.
            history = [{'time': _q(0., 's'), 'temperature': _q(temp, 'K')}]
            for boundary, duration in segments:
                temp = boundary + (temp - boundary) * math.exp(-duration / tau)
                time += duration
                history.append({'time': _q(time, 's'), 'temperature': _q(temp, 'K'),
                                'boundary_temperature': _q(boundary, 'K')})
            return {'history': history, 'time_constant': _q(tau, 's'),
                    'final_temperature': _q(temp, 'K'), 'method': 'exact lumped-capacitance exponential per constant boundary segment',
                    'limitations': ['Uniform internal temperature assumed; Biot applicability must be independently justified', 'No phase change, reaction heat or spatial finite elements']}
        if op == 'simulate_cure_kinetics':
            segments = self._segments(data, ranges)
            initial = self._point({'alpha': data.get('initial_alpha')}, 'alpha', '1', ranges)
            dt = _positive(_quantity(data.get('dt'), 's', 'dt'), 'dt')
            if dt > 60:
                raise ValueError('RK4 dt must be at most 60 s; finer convergence must still be checked')
            steps = sum(math.ceil(duration / dt) for _, duration in segments)
            if steps * 2 > 200000:
                raise ValueError('RK4 request exceeds 200000-step coarse/fine budget')

            def integrate(step):
                alpha, time, clipped = initial, 0., 0
                history = [{'time': _q(0., 's'), 'alpha_state': _q(alpha, '1')}]
                for temperature, duration in segments:
                    k1 = p['A1'] * math.exp(-p['E1'] / (R * temperature))
                    k2 = p['A2'] * math.exp(-p['E2'] / (R * temperature))
                    nsteps = math.ceil(duration / step)
                    delta = duration / nsteps
                    def rate(a):
                        a = max(0., min(1., a))
                        return (k1 + k2 * a ** p['m']) * (1 - a) ** p['n']
                    for _ in range(nsteps):
                        k_1 = rate(alpha)
                        k_2 = rate(alpha + .5 * delta * k_1)
                        k_3 = rate(alpha + .5 * delta * k_2)
                        k_4 = rate(alpha + delta * k_3)
                        raw = alpha + delta / 6 * (k_1 + 2 * k_2 + 2 * k_3 + k_4)
                        if not math.isfinite(raw):
                            raise ValueError('Nonfinite cure state; revise kinetics and integration step')
                        clipped += int(raw > 1)
                        alpha = min(1., raw)
                    time += duration
                    history.append({'time': _q(time, 's'), 'alpha_state': _q(alpha, '1'), 'temperature': _q(temperature, 'K')})
                return history, clipped
            coarse, clipped_coarse = integrate(dt)
            fine, clipped_fine = integrate(dt / 2)
            difference = max(abs(a['alpha_state']['value'] - b['alpha_state']['value']) for a, b in zip(coarse, fine))
            if any(not ranges['alpha'][0] <= x['alpha_state']['value'] <= ranges['alpha'][1] for x in fine):
                raise ValueError('Predicted cure state leaves declared alpha applicability domain')
            review = difference > 1e-4 or clipped_coarse + clipped_fine > 0
            return {'history': fine, 'final_alpha_state': fine[-1]['alpha_state'],
                    'status': 'numerical_review_required' if review else 'evaluated',
                    'diagnostics': {'coarse_fine_max_alpha_difference': difference, 'coarse_dt': _q(dt, 's'),
                                    'retained_dt': _q(dt / 2, 's'), 'boundary_projection_steps': clipped_coarse + clipped_fine},
                    'method': 'Kamal-Sourour with constant-temperature segments; bounded RK4, retained half-step solution',
                    'limitations': ['Alpha is a model state, not measured chemical conversion', 'No diffusion limitation, inhibition, reaction heat or spatial transport', 'Coarse/fine agreement is a numerical diagnostic, not physical validation']}
        if op == 'estimate_stretch_thickness':
            thickness = _positive(_quantity(data.get('initial_thickness'), 'm', 'initial_thickness'), 'initial_thickness')
            axial = self._point(data, 'lambda_axial', '1', ranges)
            hoop = self._point(data, 'lambda_hoop', '1', ranges)
            ratio = self._point(data, 'density_ratio', '1', ranges)
            final = thickness * ratio / (axial * hoop)
            if final <= 0 or not math.isfinite(axial * hoop):
                raise ValueError('Stretch arithmetic overflow or thickness underflow')
            return {'final_thickness': _q(final, 'm'), 'areal_stretch': _q(axial * hoop, '1'),
                    'equation': 't_final=t_initial*(rho_initial/rho_final)/(lambda_axial*lambda_hoop)',
                    'limitations': ['Uniform membrane mass balance only; not a blow-molding wall map', 'Density ratio must be explicitly supplied; incompressibility means ratio=1', 'No temperature, strain-rate, anisotropy, contact or relaxation model']}
        raise ValueError('Unsupported operation')
