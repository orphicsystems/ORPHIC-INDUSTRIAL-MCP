# Slit-pressure and slab-cooling screen

`polyforge.moulding_screen.screen(data)` is a pure numerical helper for two
separate approximations: pressure loss through a constant rectangular slit and
late-time cooling at the centre of an infinite plane slab. It reads no ledger,
files, network, model weights or machine/controller state. The calling service
must bind the exact candidate, sources, SI material parameters, geometry and
declared allowances separately.

It does not convert reduced molecular-dynamics units or infer a resin grade's
viscosity, density, diffusivity or process limits. No filling simulation,
calibration, production permission or machine change follows a passing result.

## Explicit input

The input must contain exactly these fields, each a finite positive SI number or
explicit null. Pressure and cooling-time allowances may also be zero. Missing
keys, extra keys, booleans, strings, negative values, nonfinite numbers and
unrepresentable numeric values are rejected.

```python
from polyforge.moulding_screen import screen

result = screen({
    'length_m': 0.1,
    'width_m': 0.02,
    'gap_m': 0.001,
    'shot_volume_m3': 1e-5,
    'fill_time_s': 10.0,
    'viscosity_Pa_s': 10.0,
    'density_kg_m3': 1000.0,
    'pressure_allowance_Pa': 1e6,
    'melt_temperature_K': 500.0,
    'mould_temperature_K': 300.0,
    'ejection_temperature_K': 350.0,
    'thermal_diffusivity_m2_s': 1e-7,
    'max_cooling_time_s': 3.0,
})
```

These are declared numerical control values, not a calibrated material card or
recommended manufacturing recipe. Use null for unknown quantities; the helper
does not replace them with defaults or zeroes. Field names fix the SI units, so
there is no implicit conversion from mm, cm³, Celsius, MPa or LJ reduced units.

## Pressure approximation

Let `h` be the full gap, `w` the width, `L` the flow length, `eta` the supplied
constant Newtonian-equivalent viscosity, and `rho` the supplied density:

```text
Q = shot_volume / fill_time
mean_velocity = Q / (w*h)
wall_shear_rate = 6*Q / (w*h²)
pressure_drop = 12*eta*Q*L / (w*h³)
Re = rho*mean_velocity*(2*h) / eta
```

The hydraulic-diameter convention is explicitly `Dh = 2*h`, the wide-slit
approximation. It is not the finite-aspect-ratio diameter `2*w*h/(w+h)`.
Pressure comparison is applicable only when `w/h >= 10` and `Re <= 0.1`.
Unknown density therefore leaves the pressure comparison unresolved even when a
numerical pressure estimate can be calculated. Outside either regime, raw
formula values can remain visible, but they cannot pass or fail the declared
pressure allowance.

This assumes isothermal, incompressible, fully developed creeping flow through a
constant slit with supplied viscosity. There is no melt-front progression,
runner/gate entrance loss, shear/temperature-dependent constitutive integration,
free surface, packing, solidification feedback, viscoelasticity, wall slip or
tooling deformation. The estimate does not establish complete filling or
resistance to flash.

## Cooling approximation

The full slab thickness equals `gap_m`, with constant wall temperature and
constant thermal diffusivity. The first eigenmode for centre temperature gives:

```text
t = gap²/(pi²*alpha) * ln[(4/pi)*(Tmelt-Tmould)/(Teject-Tmould)]
Fo = alpha*t/gap²
```

Temperatures must satisfy `Tmould < Teject < Tmelt`. The helper treats the
one-mode approximation as applicable only when `Fo >= 0.1`. An early target can
produce a positive formula time while still being outside that approximation's
regime; the cooling-time allowance remains unresolved. Equal/reversed or unknown
temperatures also remain unresolved rather than being repaired.

This is an infinite-plane centre-temperature approximation. It omits edge
cooling, spatially varying mold contact, temperature-dependent properties,
latent heat/crystallization, internal heat generation and coupled flow. It does
not predict ejection strength, shrinkage, dimensions or warpage.

## Result and independent checks

The schema is `polyforge.moulding_screen/0.1`. `metrics` contains flow rate,
mean velocity, wall shear rate, pressure drop, Reynolds number, width/gap ratio,
cooling time and Fourier number; `metric_units` gives their explicit units.
`checks` has the following keys:

| Check | Meaning |
| --- | --- |
| `slit_geometry` | Width/gap applicability, at least 10 |
| `creeping_flow` | Reynolds applicability, at most 0.1 with `Dh=2*h` |
| `pressure_allowance` | Applicable pressure estimate versus supplied Pa allowance |
| `cooling_approximation` | Late-time Fourier applicability, at least 0.1 |
| `cooling_time` | Applicable slab time versus supplied maximum seconds |

Regime checks use `within`, `inapplicable`, or `unresolved`. Bound checks use
`within`, `outside`, or `unresolved`. A declared allowance is never invented.
Metric diagnostics retain missing-input dependencies and numerical
overflow/underflow/division failures. An unrepresentable derived value becomes
null while independent calculations remain available; an overflowing pressure
estimate does not discard a valid cooling check.

The overall status is `within_declared_screen` only when both applicable bound
checks are within their supplied allowances. A known applicable bound failure
gives `outside_declared_screen`, even if the other check is unresolved. All other
cases give `unresolved_screen`. These statuses apply to the declared
approximations and allowances, not manufactured-part acceptance.

Every result keeps `fill_solver_executed`, `certified_filling_established`,
`packing_or_warpage_established`, `material_calibration_established`,
`production_authorized`, and `machine_write_enabled` false. The caller retains
provenance and decides which unresolved scientific or process questions require
additional evidence.

## Verification

```sh
source scripts/env.sh
python -m unittest discover -s tests -p test_moulding_screen.py -v
```

Tests integrate an independently specified parabolic Poiseuille profile, compare
cooling with a full plane-slab Fourier series, check thickness/length/fill-time
scaling, and exercise SI contracts, unknowns, regime limits, separate bounds,
overflow/underflow and absence of authority or input mutation.
