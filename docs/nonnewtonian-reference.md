# Non-Newtonian channel equation reference

`check_rheology_channel` executes an actual PhysicsNeMo symbolic momentum
residual check on a prescribed analytic planar power-law flow. It returns the
complete sampled fields and independent pressure-force and volume-flux checks.
It verifies the implemented equation and numerical differentiation; it does not
train a PINN, fit a resin, solve a mould, or authorize machine settings.

The worker function is
`polyforge_nvidia_worker.symbolic_rheology.check_channel`. The registry operation
and retained research operation are both `check_rheology_channel`.

## Prescribed physical problem

The ideal reference assumes steady, isothermal, incompressible, fully developed
flow between infinite-width rigid no-slip walls at `y=-H` and `y=+H`. Velocity
`u` is axial, along `z`. The positive prescribed pressure-gradient magnitude is
`G=-dp/dz`. The scalar constitutive and momentum relations are:

```text
tau(y) = K * abs(du/dy)^(n-1) * du/dy
d(tau)/dy + G = 0
u(-H) = u(+H) = 0
```

The supplied analytic profile and volume flux per unit width are:

```text
u(y) = n/(n+1) * (G/K)^(1/n)
       * [H^((n+1)/n) - abs(y)^((n+1)/n)]

Q/width = 2*n/(2*n+1) * (G/K)^(1/n) * H^((2*n+1)/n)
```

Thus the stress must independently satisfy `tau(y)=-G*y`; its sign is positive
on the lower wall and negative on the upper wall. The wall-stress difference
balances `2*G*H`. For `n=1`, the relation becomes Newtonian flow with viscosity
`K`, the familiar parabola, and `Q/width=2*G*H^3/(3*K)`.

## Fixed API and bounds

All four material/problem parameters are explicit; none is inferred from a
resin name or appearance asset. The request accepts only these fields:

| Field | Meaning and supported bounds |
| --- | --- |
| `consistency_Pa_s_n` | `K`, consistency in Pa·s^n; `1e-6..1e9`, strictly positive |
| `flow_index` | `n`, dimensionless power-law index; `0.2..1` |
| `pressure_gradient_Pa_m` | Positive `G=-dp/dz`, in Pa/m; `1e-3..1e12` |
| `half_gap_m` | `H`, half the wall separation, in m; `1e-6..0.1` |
| `points` | Even integer `8..256`, default 64 |
| `device` | `cpu` by default, or an explicit `cuda` |

The resulting wall shear rate must lie in `1e-12..1e8` s^-1 and centreline
velocity must not exceed 100 m/s. These are numerical reference bounds, not
validated processing limits. A different `n` changes the dimensions of `K`;
equal numerical consistency values across different indices do not represent
equal material viscosities.

An even, uniformly spaced grid includes both walls and excludes `y=0`. The
ideal shear-thinning power law has divergent apparent viscosity at zero shear;
the reference does not differentiate at that singular point. It separately
reports the finite analytic centreline-velocity limit. A real grade may need a
finite low-shear plateau, temperature/pressure dependence, and a calibrated
Cross, Carreau or other rheology model.

```python
from polyforge.nvidia_worker import NvidiaWorker

result = NvidiaWorker().call("check_rheology_channel", {
    "device": "cpu",
    "consistency_Pa_s_n": 100.0,
    "flow_index": 0.5,
    "pressure_gradient_Pa_m": 1_000_000.0,
    "half_gap_m": 0.001,
    "points": 64,
})
```

## Actual symbolic evaluation and returned evidence

The worker constructs the analytic profile in Torch float64, calculates its
derivatives with automatic differentiation, and passes the profile and
coordinates through the installed `physicsnemo.sym.PDE` and
`PhysicsInformer(..., grad_method="autodiff")`. The fixed symbolic residual is
`K*n*abs(u')^(n-1)*u''+G`, equivalent to the stress-divergence equation away from
zero shear. PhysicsInformer calls its single coordinate `x`; inside this fixed
task it denotes physical cross-gap `y`. Caller equations and scripts are not
accepted.

The result schema is `polyforge.power_law_channel_reference/0.1`. It preserves:

- Prescribed parameters, normalized input snapshot, SI units and sign conventions.
- Coordinates, velocity, signed velocity gradient, nonnegative shear-rate
  magnitude, apparent viscosity, signed shear stress and momentum residual.
- Analytic centreline velocity, wall shear rate, analytic flux per width and
  trapezoidal integration of the returned velocity field.
- Maximum momentum/stress errors, pressure-force balance, no-slip wall values,
  symmetry checks, tolerances and the overall reference-validation status.
- Runtime/device identity through the normal worker wrapper, elapsed time and
  explicit simulation/qualification limits.

`verified_equation_reference` requires relative momentum residual at most
`1e-8`, pressure-force and analytic stress errors at most `1e-10`, the declared
boundary/symmetry checks, and flux quadrature error inside its grid tolerance.
Trapezoidal flux is deliberately kept as calculated. Its relative tolerance is
`3/(points-1)^2`, a conservative second-order grid bound over this index range.
This quadrature tolerance is not a physical model uncertainty or a measured
accuracy claim. A failed check retains its raw fields with `validation_failed`.

For the 64-point example above, the actual CPU run produced a maximum momentum
residual of `3.49e-10` Pa/m, or `3.49e-16` relative to `G`. Analytic `Q/width`
was `5e-5` m²/s, with trapezoidal relative error approximately `0.000336` against
the grid tolerance `0.000756`. These numbers test the analytic reference only.

CPU is available on this cloud host. An explicit CUDA request fails when CUDA
is unavailable; it never substitutes CPU. Timing includes library imports,
analytic-field construction, symbolic compilation/evaluation and transfer of
results to CPU, excluding subprocess startup. No GPU or industrial speedup is
asserted.

## Validation and practical limits

The focused suite uses the real installed PhysicsNeMo/Torch libraries, tests
the Newtonian parabola and flux, the half-index cubic limit, the lower index
bound, stress signs and pressure-force balance, second-order flux refinement,
centreline exclusion, invalid inputs and explicit unavailable-CUDA failure:

```sh
python -m unittest discover -s tests -p test_nvidia_symbolic.py -v
```

This reference includes no entrance flow, moving/free surface, mould filling,
packing, compressibility, thermal coupling, fibre orientation, shrinkage,
warpage, seal performance or ageing. It is not a substitute for measured
grade/formulation/process evidence. See
[the resource assessment](polymer-informatics-resource-assessment.md) for the
ALCHEMI, MLIP, LAMMPS/Kokkos and MaterialX integration boundaries.
