"""Bounded isothermal thin-cavity filling, with conservative FV front transport.

This is a supplied Newtonian Hele--Shaw model, not a three-dimensional polymer
filling/packing/warpage solver. It has explicit front/gas-pressure and gate
conditions and retains every computational continuation checkpoint as data.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

import numpy as np


REVISION = 'polyforge.continuum_fv/0.1'
PROFILE = 'isothermal_hele_shaw'
CHECKPOINT_SCHEMA = 'polyforge.continuum_numeric_checkpoint/0.1'
MAX_CELLS = 256
MAX_STEPS = 4096
LIMITATIONS = [
    'Isothermal Newtonian thin-cavity Hele-Shaw model with supplied viscosity and pressure; no material-law inference.',
    'The gated first column is initially filled; inlet and right vent pressures are explicit and side walls are impermeable.',
    'Partially filled cells have front pressure; front distance is approximated from their scalar volume fraction.',
    'No gas dynamics, surface tension, inertia, thermal-viscosity coupling, packing, crystallization, fibres, shrinkage or warpage.',
    'A conserved and converged numerical calculation does not establish polymer applicability, part quality or physical qualification.',
    'CPU numerical reference; no NVIDIA GPU, CUDA or industrial real-time performance claim.',
]


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _digest(value):
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _fields(value, fields, name):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(name + ' requires exactly its fixed fields')
    return value


def _number(value, name, low, high, nullable=False):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and low <= value <= high
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(name + ' is outside its finite numerical domain')
    return float(value)


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(name + ' requires a bounded integer')
    return value


def validate_configuration(raw):
    _fields(raw, {'profile', 'geometry', 'material', 'boundary', 'integration', 'device'}, 'Continuum configuration')
    if raw['profile'] != PROFILE or raw['device'] != 'cpu':
        raise ValueError('Only the explicit CPU isothermal_hele_shaw profile is supported')
    g = _fields(raw['geometry'], {'length_m', 'width_m', 'gap_m', 'nx', 'ny'}, 'Cavity geometry')
    geometry = {key: _number(g[key], key, 1e-6 if key == 'gap_m' else 1e-4,
                           .01 if key == 'gap_m' else 1.) for key in ('length_m', 'width_m', 'gap_m')}
    geometry.update(nx=_integer(g['nx'], 'nx', 4, 64), ny=_integer(g['ny'], 'ny', 1, 32))
    if geometry['nx'] * geometry['ny'] > MAX_CELLS:
        raise ValueError('Continuum mesh exceeds256 cells')
    if geometry['gap_m'] > .1 * min(geometry['length_m'], geometry['width_m']):
        raise ValueError('Gap exceeds the declared thin-cavity aspect-ratio bound')
    m = _fields(raw['material'], {'viscosity_Pa_s', 'density_kg_m3', 'temperature_K'}, 'Supplied material state')
    material = {'viscosity_Pa_s': _number(m['viscosity_Pa_s'], 'viscosity_Pa_s', 1e-4, 1e8),
                'density_kg_m3': _number(m['density_kg_m3'], 'density_kg_m3', 1., 1e5, True),
                'temperature_K': _number(m['temperature_K'], 'temperature_K', 1., 2000., True)}
    b = _fields(raw['boundary'], {'inlet_pressure_Pa', 'front_pressure_Pa', 'gate_rows'}, 'Pressure boundary')
    boundary = {key: _number(b[key], key, 0., 1e9) for key in ('inlet_pressure_Pa', 'front_pressure_Pa')}
    if boundary['inlet_pressure_Pa'] - boundary['front_pressure_Pa'] < 1e-3:
        raise ValueError('Inlet pressure must exceed front pressure by at least0.001Pa')
    rows = b['gate_rows']
    if not isinstance(rows, list) or not 1 <= len(rows) <= geometry['ny']:
        raise ValueError('Declare one or more inlet gate rows')
    for row in rows:
        _integer(row, 'Gate row', 0, geometry['ny'] - 1)
    if len(set(rows)) != len(rows):
        raise ValueError('Gate rows must be unique')
    boundary['gate_rows'] = sorted(rows)
    i = _fields(raw['integration'], {'max_steps', 'max_time_s', 'max_fraction_step'}, 'Front integration')
    integration = {'max_steps': _integer(i['max_steps'], 'max_steps', 1, MAX_STEPS),
                   'max_time_s': _number(i['max_time_s'], 'max_time_s', 1e-12, 1e9),
                   'max_fraction_step': _number(i['max_fraction_step'], 'max_fraction_step', .01, .5)}
    return {'profile': PROFILE, 'geometry': geometry, 'material': material,
            'boundary': boundary, 'integration': integration, 'device': 'cpu'}


def _identity():
    return {'solver_revision': REVISION,
            'solver_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'numpy_version': np.__version__}


def _initial(config):
    g = config['geometry']
    phi = np.zeros((g['ny'], g['nx']), dtype=float)
    phi[config['boundary']['gate_rows'], 0] = 1.
    return {'step': 0, 'time_s': 0., 'fill_fraction': phi.tolist(),
            'injected_volume_m3': 0., 'vented_volume_m3': 0., 'history': []}


def _pressure_and_flux(config, fractions):
    """FV pressure solve on filled cells and conservative fluxes to fronts."""
    g, m, boundary = config['geometry'], config['material'], config['boundary']
    nx, ny = g['nx'], g['ny']
    dx, dy, gap = g['length_m'] / nx, g['width_m'] / ny, g['gap_m']
    base = gap ** 3 / (12. * m['viscosity_Pa_s'])
    wet = [(r, c) for r in range(ny) for c in range(nx) if fractions[r, c] == 1.]
    indices = {point: i for i, point in enumerate(wet)}
    matrix = np.zeros((len(wet), len(wet)), dtype=float)
    rhs = np.zeros(len(wet), dtype=float)
    gates = set(boundary['gate_rows'])
    span = boundary['inlet_pressure_Pa'] - boundary['front_pressure_Pa']
    front_edges, inlet_edges, vent_edges = [], [], []
    directions = ((0, -1, dx, dy), (0, 1, dx, dy), (-1, 0, dy, dx), (1, 0, dy, dx))
    for point, index in indices.items():
        r, c = point
        for dr, dc, spacing, face_width in directions:
            nr, nc = r + dr, c + dc
            if nr < 0 or nr >= ny:
                continue  # Impermeable side walls.
            if nc < 0:
                if r not in gates:
                    continue
                weight = face_width / (.5 * spacing)
                matrix[index, index] += weight
                rhs[index] += weight * span
                inlet_edges.append((index, weight))
            elif nc >= nx:
                weight = face_width / (.5 * spacing)
                matrix[index, index] += weight
                vent_edges.append((index, weight))
            elif (nr, nc) in indices:
                weight = face_width / spacing
                matrix[index, index] += weight
                matrix[index, indices[nr, nc]] -= weight
            else:
                distance = (.5 + fractions[nr, nc]) * spacing
                weight = face_width / distance
                matrix[index, index] += weight
                front_edges.append((index, (nr, nc), weight))
    if not wet:
        raise ValueError('The front has no connected initial liquid cells')
    try:
        pressure = np.linalg.solve(matrix, rhs)
    except np.linalg.LinAlgError as exc:
        raise ValueError('Continuum pressure system is singular') from exc
    denominator = float(np.linalg.norm(rhs, ord=np.inf))
    residual = float(np.linalg.norm(matrix @ pressure - rhs, ord=np.inf)) / denominator
    if not np.isfinite(pressure).all() or not math.isfinite(residual) or residual > 1e-10:
        raise ValueError('Continuum pressure solve did not meet its residual bound')
    if np.min(pressure) < -span * 1e-10 or np.max(pressure) > span * (1. + 1e-10):
        raise ValueError('Continuum pressure violates its maximum principle')
    front_flux = {}
    for index, point, weight in front_edges:
        flux = base * weight * float(pressure[index])
        if flux < -max(base * span, 1e-300) * 1e-10:
            raise ValueError('Continuum front flux reversed')
        front_flux[point] = front_flux.get(point, 0.) + max(flux, 0.)
    inlet = math.fsum(base * weight * (span - float(pressure[index]))
                      for index, weight in inlet_edges)
    outlet = math.fsum(base * weight * float(pressure[index])
                       for index, weight in vent_edges)
    flux_balance = inlet - outlet - math.fsum(front_flux.values())
    if abs(flux_balance) > max(abs(inlet), 1e-300) * 1e-8:
        raise ValueError('Continuum pressure fluxes fail conservation')
    field = np.full((ny, nx), boundary['front_pressure_Pa'], dtype=float)
    for point, index in indices.items():
        field[point] = float(pressure[index]) + boundary['front_pressure_Pa']
    return field, front_flux, inlet, outlet, residual, flux_balance


def _checkpoint(config, state):
    return {'schema': CHECKPOINT_SCHEMA, 'configuration_digest': _digest(config),
            **_identity(), **deepcopy(state)}


def _simulate(config, budget, start=None):
    state = _initial(config) if start is None else deepcopy(start)
    g, integration = config['geometry'], config['integration']
    cell_volume = g['length_m'] / g['nx'] * g['width_m'] / g['ny'] * g['gap_m']
    cavity_volume = cell_volume * g['nx'] * g['ny']
    initial_volume = cell_volume * len(config['boundary']['gate_rows'])
    fractions = np.asarray(state['fill_fraction'], dtype=float)
    iterations = 0
    status = None
    while iterations < budget:
        if np.all(fractions == 1.):
            status = 'filled'
            break
        if state['step'] >= integration['max_steps']:
            status = 'step_limit'
            break
        if state['time_s'] >= integration['max_time_s']:
            status = 'time_limit'
            break
        _, fluxes, inlet, outlet, residual, flux_balance = _pressure_and_flux(config, fractions)
        rates = {point: flux / cell_volume for point, flux in fluxes.items() if flux > 0.}
        if not rates or inlet <= 0.:
            status = 'stalled'
            break
        dt = float(min(integration['max_time_s'] - state['time_s'],
                 *(min(integration['max_fraction_step'], 1. - fractions[point]) / rate
                   for point, rate in rates.items())))
        if not math.isfinite(dt) or dt <= 0. or state['time_s'] + dt == state['time_s']:
            raise ValueError('Continuum time step cannot advance at finite precision')
        for point, rate in rates.items():
            advanced = float(fractions[point] + rate * dt)
            if advanced > 1. + 1e-12:
                raise ValueError('Front transport exceeded cell capacity')
            fractions[point] = 1. if advanced >= 1. - 1e-14 else advanced
        state['time_s'] += dt
        state['step'] += 1
        iterations += 1
        state['injected_volume_m3'] += inlet * dt
        state['vented_volume_m3'] += outlet * dt
        filled_volume = math.fsum(float(v) for v in fractions.flat) * cell_volume
        balance = filled_volume - initial_volume - state['injected_volume_m3'] + state['vented_volume_m3']
        if abs(balance) > cavity_volume * 1e-8:
            raise ValueError('Continuum front transport fails volume conservation')
        state['history'].append({'step': state['step'], 'time_s': state['time_s'],
            'filled_volume_m3': filled_volume, 'fill_fraction': filled_volume / cavity_volume,
            'injected_volume_m3': state['injected_volume_m3'], 'vented_volume_m3': state['vented_volume_m3'],
            'volume_balance_error_m3': balance, 'pressure_relative_residual': residual,
            'flux_balance_error_m3_s': flux_balance})
    if status is None:
        status = ('filled' if np.all(fractions == 1.) else
                  'step_limit' if state['step'] >= integration['max_steps'] else
                  'time_limit' if state['time_s'] >= integration['max_time_s'] else 'checkpointed')
    state['fill_fraction'] = fractions.tolist()
    pressure, _, _, _, residual, _ = _pressure_and_flux(config, fractions)
    filled_volume = math.fsum(float(v) for v in fractions.flat) * cell_volume
    density = config['material']['density_kg_m3']
    balance = filled_volume - initial_volume - state['injected_volume_m3'] + state['vented_volume_m3']
    reference = None
    if status == 'filled' and len(config['boundary']['gate_rows']) == g['ny']:
        delta_p = config['boundary']['inlet_pressure_Pa'] - config['boundary']['front_pressure_Pa']
        exact_time = 6. * config['material']['viscosity_Pa_s'] * (
            g['length_m'] ** 2 - (g['length_m'] / g['nx']) ** 2) / (g['gap_m'] ** 2 * delta_p)
        reference = {'scope': 'uniform_full_width_gate_constant_viscosity',
            'initial_front_m': g['length_m'] / g['nx'], 'analytic_fill_time_s': exact_time,
            'absolute_time_error_s': state['time_s'] - exact_time,
            'relative_time_error': (state['time_s'] - exact_time) / exact_time,
            'error_scope': 'combined_discretization_not_material_model_validation'}
    return {'schema': 'polyforge.continuum_field/0.1', 'status': status,
        'configuration': config, 'configuration_digest': _digest(config), **_identity(),
        'backend': 'numpy_finite_volume_hele_shaw', 'device': 'cpu',
        'units': {'position': 'm', 'time': 's', 'pressure': 'Pa', 'volume': 'm^3',
                  'mass': 'kg', 'viscosity': 'Pa*s', 'fill_fraction': 'fraction'},
        'steps_executed': iterations, 'cumulative_steps': state['step'], 'time_s': state['time_s'],
        'mesh': {'nx': g['nx'], 'ny': g['ny'], 'dx_m': g['length_m'] / g['nx'],
                 'dy_m': g['width_m'] / g['ny'], 'gap_m': g['gap_m']},
        'fields': {'fill_fraction': fractions.tolist(), 'pressure_Pa': pressure.tolist(),
                   'front_pressure_on_partial_cells': True},
        'diagnostics': {'filled_volume_m3': filled_volume, 'initial_filled_volume_m3': initial_volume,
            'cavity_volume_m3': cavity_volume, 'fill_fraction': filled_volume / cavity_volume,
            'injected_volume_m3': state['injected_volume_m3'], 'vented_volume_m3': state['vented_volume_m3'],
            'filled_mass_kg': None if density is None else filled_volume * density,
            'volume_balance_error_m3': balance, 'relative_volume_balance_error': abs(balance) / cavity_volume,
            'pressure_relative_residual': residual, 'time_discretization': 'first_order_event_limited_forward_euler',
            'maximum_cell_fraction_increment': integration['max_fraction_step'],
            'mesh_error_estimated': False, 'uniform_gate_reference': reference, 'material_model_validated': False},
        'checkpoint': _checkpoint(config, state), 'limitations': LIMITATIONS[:],
        'industrial_moulding_solver': False, 'physical_qualification_established': False,
        'machine_write_enabled': False, 'physical_execution_authorized': False,
        'production_authorized': False, 'procurement_authorized': False}


def run_continuum_reference(data):
    _fields(data, {'configuration', 'step_budget', 'checkpoint'}, 'Continuum request')
    configuration = validate_configuration(data['configuration'])
    budget = _integer(data['step_budget'], 'step_budget', 1, 512)
    checkpoint = data['checkpoint']
    start = None
    if checkpoint is not None:
        fields = {'schema', 'configuration_digest', 'solver_revision', 'solver_code_sha256', 'numpy_version',
                  'step', 'time_s', 'fill_fraction', 'injected_volume_m3', 'vented_volume_m3', 'history'}
        _fields(checkpoint, fields, 'Numeric checkpoint')
        if (checkpoint['schema'] != CHECKPOINT_SCHEMA or checkpoint['configuration_digest'] != _digest(configuration)
                or any(checkpoint[key] != value for key, value in _identity().items())):
            raise ValueError('Checkpoint configuration or solver identity differs')
        steps = _integer(checkpoint['step'], 'Checkpoint step', 1, configuration['integration']['max_steps'])
        expected = _simulate(configuration, steps)['checkpoint']
        if _canonical(checkpoint) != _canonical(expected):
            raise ValueError('Checkpoint does not reproduce the original conservative prefix')
        start = {key: deepcopy(checkpoint[key]) for key in _initial(configuration)}
    result = _simulate(configuration, budget, start)
    result['checkpoint_prefix_recomputed'] = checkpoint is not None
    return result
