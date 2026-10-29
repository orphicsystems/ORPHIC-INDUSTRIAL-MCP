# Parameterized family physics

The physics worker evaluates five bounded baseline models using caller-supplied
parameter cards and explicit operating histories. It does not supply material
properties or replace industrial filling, forming, multiphysics or qualification
solvers. Analytical checks verify the implementation; they do not validate an
actual material model.

`Physics(ledger).record('physics_model', card)` retains a parameter card.
`Physics(ledger).operate(operation, inputs)` returns `{result, record}` and retains
`physics_result` with ancestry through the model to its source evidence. Service
HTTP operations use the same names and inputs after the worker is registered.

## Card contract

Every card requires `name`, `model_type`, `parameters`, `domain`, `source_ids`,
`assumptions` and `nature`. Tait also requires `phase`. Source IDs must refer to
existing `source` or `observation` records. Evidence rights propagate through
ledger ancestry. References preserve provenance but do not establish parameter
truth, calibration or scientific applicability.

All numerical parameters and operating inputs are quantities in the exact form
`{"value": 400, "unit": "K"}`. Canonical units below are required, rather than
silently guessing or converting units. Temperatures use absolute kelvin. The
WLF `A2` quantity is a temperature interval in kelvin. Celsius values, even when
numerically plausible, are rejected at this boundary.

Domain dimensions use `{ "min": quantity, "max": quantity }`. Every declared
point, boundary temperature and computed cure state must stay within its card's
domain. Extrapolation is disabled. Domains have exactly the dimensions listed
below; an unimplemented dependence cannot be implied by adding another bound.

Cards declare `nature: synthetic` or `nature: prediction`. If any immediate
supporting evidence is synthetic, the retained card is synthetic. No physical
observation nature is permitted for worker outputs. Every card and result is
`NOT_QUALIFIED`; user-supplied qualification or calibration labels cannot
promote it. `UNVERIFIED_PARAMETER_CARD` means that no independent calibration
assessment has been performed by this worker.

## Models and equations

| Model type / operation | Required parameters and exact units | Required domain |
|---|---|---|
| `cross_wlf` / `evaluate_viscosity` | `D1: Pa*s`, `A1: 1`, `A2: K`, `Tref: K`, `tau_star: Pa`, `n: 1` | `temperature: K`, `shear_rate: 1/s` |
| `tait` / `evaluate_pvt` | `b1: m3/kg`, `b2: m3/(kg*K)`, `b3: Pa`, `b4: 1/K`, `C: 1`, `Tref: K` | `temperature: K`, `pressure: Pa` |
| `lumped_thermal` / `simulate_thermal_history` | `rho: kg/m3`, `cp: J/(kg*K)`, `h: W/(m2*K)`, `area: m2`, `volume: m3` | `temperature: K` |
| `kamal_sourour` / `simulate_cure_kinetics` | `A1: 1/s`, `E1: J/mol`, `A2: 1/s`, `E2: J/mol`, `m: 1`, `n: 1` | `temperature: K`, `alpha: 1` |
| `uniform_stretch` / `estimate_stretch_thickness` | Empty object `{}`; all factors supplied per evaluation | `lambda_axial: 1`, `lambda_hoop: 1`, `density_ratio: 1` |

The Cross-WLF baseline uses

```
eta0 = D1 exp[-A1 (T-Tref)/(A2 + T-Tref)]
eta = eta0 / [1 + (eta0 shear_rate/tau_star)^(1-n)]
```

`D1`, `A2`, `Tref` and `tau_star` must be positive, `A1 >= 0` and `0 < n <= 1`.
The WLF denominator must be positive throughout the temperature domain. For
`n < 1`, zero shear gives `eta = eta0`. At exactly `n = 1`, the specified equation
has denominator two, including zero shear (`x^0 = 1`), and returns `eta0/2`.
This edge is explicit in result limitations and tests. Pressure dependence is
not implemented. Results include `viscosity` and `zero_shear_parameter`.

The single-phase Tait baseline uses

```
v0 = b1 + b2 (T-Tref)
B = b3 exp[-b4 (T-Tref)]
v = v0 [1 - C log(1 + pressure/B)]
rho = 1/v
```

`b1`, `b3`, `C` and `Tref` must be positive, and `b4 >= 0`. The declared
`phase` must be `single_phase_melt` or `single_phase_solid`. Positive zero-pressure
specific volume is checked over the domain; nonpositive evaluated volume is
rejected. Results include `specific_volume`, `density` and `bulk_parameter`.
No crystallization, phase transition or shrinkage-history prediction is claimed.

The lumped thermal baseline solves each constant-boundary segment analytically:

```
tau = rho cp volume / (h area)
T(t+duration) = T_boundary + (T(t)-T_boundary) exp(-duration/tau)
```

All parameters must be positive. Initial and boundary temperatures must be in
domain. Results retain segment endpoints and `time_constant`. The caller must
justify the lumped/uniform-temperature assumption, including relevant Biot
behavior. No thermal conductivity, spatial mesh, phase change or reaction heat
is inferred from geometry.

The Kamal-Sourour baseline solves

```
k1 = A1 exp[-E1/(R T)]
k2 = A2 exp[-E2/(R T)]
dalpha/dt = (k1 + k2 alpha^m) (1-alpha)^n
R = 8.31446261815324 J/(mol K)
```

Prefactors, activation energies and `m` must be nonnegative, `n > 0`, and at
least one prefactor must be positive. Inputs specify `initial_alpha`, explicit
temperature history and `dt`. RK4 is run with `dt` and `dt/2`, retaining the finer
solution and endpoint discrepancy. `dt` must be positive and at most 60 s; total
coarse/fine step budget is bounded at 200000. Projection to the physical state
bound or coarse/fine difference above `1e-4` produces
`status: numerical_review_required`. This diagnostic threshold is a software
heuristic, not a material acceptance criterion. A stiff model may need a more
appropriate integrator. `alpha_state` is a predicted mathematical state, not
measured chemical conversion. No diffusion, inhibition, reaction heat or spatial
transport is included.

The uniform stretch baseline is a scalar membrane mass balance:

```
t_final = t_initial density_ratio / (lambda_axial lambda_hoop)
density_ratio = rho_initial / rho_final
```

Thickness and all factors must be positive and in the declared factor domain.
The caller explicitly supplies density ratio; incompressibility corresponds to
one. This is not a spatial blow-molding wall map, forming solver, or prediction
of anisotropy, relaxation, contact or strain-rate behavior.

## Input examples

The following numbers are fictional software examples, not material properties.
Register a source record describing their synthetic origin first, then use its
actual identifier in the card.

```json
{
  "name": "Fictional Cross-WLF analytical check",
  "model_type": "cross_wlf",
  "nature": "synthetic",
  "source_ids": ["source:replace-with-retained-source-id"],
  "assumptions": ["Invented parameters used only to verify numerical behavior"],
  "parameters": {
    "D1": {"value": 1000, "unit": "Pa*s"},
    "A1": {"value": 10, "unit": "1"},
    "A2": {"value": 100, "unit": "K"},
    "Tref": {"value": 400, "unit": "K"},
    "tau_star": {"value": 10000, "unit": "Pa"},
    "n": {"value": 0.5, "unit": "1"}
  },
  "domain": {
    "temperature": {"min": {"value": 350, "unit": "K"}, "max": {"value": 500, "unit": "K"}},
    "shear_rate": {"min": {"value": 0, "unit": "1/s"}, "max": {"value": 10000, "unit": "1/s"}}
  }
}
```

`evaluate_viscosity` takes `model_id`, `temperature` and `shear_rate` quantities.
At `400 K` and `10 1/s`, the fictional card returns `500 Pa*s`.

`evaluate_pvt` takes `model_id`, `temperature` and `pressure` quantities.

`simulate_thermal_history` takes `model_id`, `initial_temperature`, and
`segments: [{"temperature": {"value": 400, "unit": "K"}, "duration": {"value": 100, "unit": "s"}}]`.
A segment declares a constant boundary temperature, not an instantaneous jump in
material temperature.

`simulate_cure_kinetics` takes `model_id`, `initial_alpha` (unit `1`), `dt` (unit
`s`) and the same segment shape. Here each segment declares uniform material
temperature; a varying or spatial history requires an appropriate external
solver or finer, explicitly supplied piecewise history.

`estimate_stretch_thickness` takes `model_id`, `initial_thickness` (unit `m`),
`lambda_axial`, `lambda_hoop`, and `density_ratio` (unit `1`). No factors default
to one.

## Verification and limits

`python -m unittest discover -s tests -p test_physics.py -v` checks analytical
limits, first-order cure convergence, stiffness diagnostics, reference and unit
validation, domain boundaries, finite arithmetic, temperature/interval semantics,
mass conservation, provenance, permissions and prevention of qualification or
synthetic-evidence promotion. Failed evaluations append no result.

The worker does not claim any material family is physically calibrated. Actual
source-backed parameters, calibration experiments, independent validation, valid
physical assumptions and scoped confirmation remain campaign prerequisites.
