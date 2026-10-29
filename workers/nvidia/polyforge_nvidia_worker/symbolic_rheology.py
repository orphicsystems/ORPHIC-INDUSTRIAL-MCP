"""Verify a fixed analytic power-law channel equation with PhysicsNeMo Sym.

Prescribed parameters and an analytic profile verify the equation implementation.
There is no learned material, mesh solve, fitted rheology, or machine controller.
"""
import math
import time


SCHEMA = 'polyforge.power_law_channel_reference/0.1'
LIMITATIONS = [
    'Equation verification using an analytic profile and prescribed parameters; not a trained PINN or calibrated material model.',
    'Steady, isothermal, incompressible, fully developed planar flow between rigid no-slip walls; no entrance, inertia, free surface or mould geometry.',
    'Ideal power-law constitutive relation only; the zero-shear centreline is excluded from derivative evaluation.',
    'No filling, packing, cooling, warpage, fibre orientation, sealing, ageing or production qualification is established.',
]


def _number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + ' must be finite numeric data')
    value = float(value)
    if not low <= value <= high:
        raise ValueError(name + ' is outside the supported reference bounds')
    return value


def _parameters(data):
    if not isinstance(data, dict):
        raise ValueError('Channel reference input must be an object')
    allowed = {'device', 'consistency_Pa_s_n', 'flow_index', 'pressure_gradient_Pa_m', 'half_gap_m', 'points'}
    if set(data) - allowed:
        raise ValueError('Unsupported channel reference fields')
    device = data.get('device', 'cpu')
    if device not in ('cpu', 'cuda'):
        raise ValueError('Channel device must be cpu or cuda')
    parameters = {
        'consistency_Pa_s_n': _number(data.get('consistency_Pa_s_n'), 'consistency_Pa_s_n', 1e-6, 1e9),
        'flow_index': _number(data.get('flow_index'), 'flow_index', .2, 1.),
        'pressure_gradient_Pa_m': _number(data.get('pressure_gradient_Pa_m'), 'pressure_gradient_Pa_m', 1e-3, 1e12),
        'half_gap_m': _number(data.get('half_gap_m'), 'half_gap_m', 1e-6, .1),
    }
    points = data.get('points', 64)
    if isinstance(points, bool) or not isinstance(points, int) or not 8 <= points <= 256 or points % 2:
        raise ValueError('Channel points must be an even integer in 8..256')
    parameters['points'] = points
    k, n, g, h = (parameters[key] for key in ('consistency_Pa_s_n', 'flow_index', 'pressure_gradient_Pa_m', 'half_gap_m'))
    wall_shear = (g * h / k)**(1. / n)
    centreline = n / (n + 1.) * wall_shear * h
    if not math.isfinite(wall_shear) or not 1e-12 <= wall_shear <= 1e8 or not math.isfinite(centreline) or centreline > 100.:
        raise ValueError('Derived channel shear/velocity is outside the bounded numerical reference domain')
    return device, parameters, wall_shear, centreline


def check_channel(data):
    device, parameters, wall_shear, centreline = _parameters(data)
    started = time.perf_counter()
    import torch
    from sympy import Abs, Float, Function, Symbol
    from physicsnemo.sym import PDE, PhysicsInformer

    if device == 'cuda' and not torch.cuda.is_available():
        raise ValueError('CUDA was requested but is unavailable; CPU fallback is disabled')
    k, n, g, h = (parameters[key] for key in ('consistency_Pa_s_n', 'flow_index', 'pressure_gradient_Pa_m', 'half_gap_m'))

    class ChannelMomentum(PDE):
        def __init__(self):
            self.dim = 1
            # PhysicsInformer calls the single coordinate x. Here it denotes
            # the physical cross-gap coordinate y, not the axial flow direction.
            x = Symbol('x')
            u = Function('u')(x)
            # For nonzero u', d[K*abs(u')^(n-1)*u']/dy equals
            # K*n*abs(u')^(n-1)*u''. No caller equation is compiled.
            self.equations = {'momentum': Float(k) * Float(n)
                              * Abs(u.diff(x))**Float(n - 1.) * u.diff(x, 2) + Float(g)}

    with torch.enable_grad():
        coordinates = torch.linspace(-h, h, parameters['points'], dtype=torch.float64, device=device).reshape(-1, 1).requires_grad_(True)
        if bool((coordinates == 0.).any()):
            raise ValueError('The ideal power-law centreline must not be differentiated')
        profile = centreline * (1. - torch.abs(coordinates / h)**((n + 1.) / n))
        gradient = torch.autograd.grad(profile.sum(), coordinates, create_graph=True, retain_graph=True)[0]
        shear = torch.abs(gradient)
        viscosity = k * shear**(n - 1.)
        stress = viscosity * gradient
        informer = PhysicsInformer(['momentum'], ChannelMomentum(), grad_method='autodiff', device=device)
        residual = informer.forward({'coordinates': coordinates, 'u': profile})['momentum']
        arrays = (coordinates, profile, gradient, shear, viscosity, stress, residual)
        if not all(bool(torch.isfinite(array).all()) for array in arrays):
            raise ValueError('Channel reference produced nonfinite fields')
        if device == 'cuda':
            torch.cuda.synchronize()
        y, velocity, signed_shear, shear_values, viscosity_values, tau, momentum = [
            array.detach().cpu().reshape(-1).tolist() for array in arrays]

    # Independent pressure-force and integral-flow comparisons use the declared
    # parameters, not a fitted residual or a corrected/clipped field.
    analytic_flux = 2. * n / (2. * n + 1.) * wall_shear * h * h
    numerical_flux = sum((a + b) * .5 * (right - left)
                         for a, b, left, right in zip(velocity, velocity[1:], y, y[1:]))
    flux_error = abs(numerical_flux - analytic_flux) / analytic_flux
    flux_tolerance = 3. / (parameters['points'] - 1.)**2
    max_residual = max(abs(value) for value in momentum)
    relative_residual = max_residual / g
    force_residual = tau[-1] - tau[0] + 2. * g * h
    relative_force_error = abs(force_residual) / (2. * g * h)
    stress_error = max(abs(value + g * position) for value, position in zip(tau, y))
    wall_velocity = max(abs(velocity[0]), abs(velocity[-1]))
    symmetry_error = max(abs(first - second) for first, second in zip(velocity, reversed(velocity)))
    antisymmetry_error = max(abs(first + second) for first, second in zip(tau, reversed(tau)))
    passed = (relative_residual <= 1e-8 and relative_force_error <= 1e-10
              and stress_error / (g * h) <= 1e-10 and wall_velocity / centreline <= 1e-12
              and symmetry_error / centreline <= 1e-10 and antisymmetry_error / (g * h) <= 1e-10
              and flux_error <= flux_tolerance)
    return {
        'schema': SCHEMA, 'status': 'verified_equation_reference' if passed else 'validation_failed',
        'backend': 'NVIDIA PhysicsNeMo Sym', 'device': device,
        'parameters': parameters, 'input_snapshot': dict(parameters, device=device),
        'units': {'y_m': 'm', 'velocity_m_s': 'm/s', 'velocity_gradient_s_inverse': '1/s',
                  'shear_rate_s_inverse': '1/s', 'apparent_viscosity_Pa_s': 'Pa*s',
                  'shear_stress_Pa': 'Pa', 'momentum_residual_Pa_m': 'Pa/m',
                  'flux_per_width': 'm2/s', 'consistency_Pa_s_n': 'Pa*s^n'},
        'y_m': y, 'velocity_m_s': velocity, 'velocity_gradient_s_inverse': signed_shear,
        'shear_rate_s_inverse': shear_values, 'apparent_viscosity_Pa_s': viscosity_values,
        'shear_stress_Pa': tau, 'momentum_residual_Pa_m': momentum,
        'centreline_velocity_m_s': centreline, 'wall_shear_rate_s_inverse': wall_shear,
        'flux': {'analytic_m2_s': analytic_flux, 'trapezoidal_m2_s': numerical_flux,
                 'relative_error': flux_error, 'grid_tolerance': flux_tolerance,
                 'interpretation': 'Volume flow divided by channel width; trapezoidal quadrature on the returned grid.'},
        'validation': {'passed': passed, 'all_finite': True, 'centreline_evaluated': False,
                       'max_absolute_momentum_residual_Pa_m': max_residual,
                       'max_relative_momentum_residual': relative_residual, 'momentum_relative_tolerance': 1e-8,
                       'force_balance_residual_Pa': force_residual, 'force_balance_relative_error': relative_force_error,
                       'force_balance_relative_tolerance': 1e-10, 'analytic_stress_max_error_Pa': stress_error,
                       'wall_velocity_max_m_s': wall_velocity, 'velocity_symmetry_max_error_m_s': symmetry_error,
                       'stress_antisymmetry_max_error_Pa': antisymmetry_error,
                       'flux_relative_error': flux_error, 'flux_grid_tolerance': flux_tolerance},
        'equations': {'pressure_convention': 'G=-dp/dz>0; z is the axial direction and y is the cross-gap coordinate',
                      'constitutive': 'tau=K*abs(du/dy)^(n-1)*du/dy', 'momentum': 'd(tau)/dy+G=0',
                      'profile': 'u(y)=n/(n+1)*(G/K)^(1/n)*(H^((n+1)/n)-abs(y)^((n+1)/n))',
                      'flux_per_width': 'Q/width=2*n/(2*n+1)*(G/K)^(1/n)*H^((2*n+1)/n)'},
        'elapsed_s': time.perf_counter() - started,
        'timing_scope': 'Library imports, analytic field construction, symbolic residual compilation/evaluation and CPU transfer; subprocess startup excluded.',
        'nature': 'simulation', 'calibration_status': 'analytic_equation_reference_only',
        'trained_model': False, 'physical_qualification_established': False,
        'machine_write_enabled': False, 'limitations': list(LIMITATIONS),
    }
