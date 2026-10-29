# NVIDIA Warp and Newton numerical references

The isolated NVIDIA worker executes two actual open-library calculations: homogeneous heat conduction in NVIDIA Warp and a rigid-box reference in Newton. These provide bounded simulation data, independent numerical tests and timestamped geometry for the existing POLYFORGE workflow/Bevy boundary. They are not a mould-filling CAE solver, a calibrated polymer model, an Engel/Bekum controller emulator or a validated robotic cell.

The worker operations are `warp_thermal` and `newton_reference`. The core service owns material/source identities, retained artifacts, purpose restrictions and application interpretation; the optional worker owns the numerical runtime. Caller code, shell commands, arbitrary scene scripts and manufacturer controller names are not executable fields.

## Heat-equation reference

`warp_thermal` accepts explicit SI values:

```json
{
  "device": "cpu",
  "grid_points": 33,
  "length_m": 0.01,
  "diffusivity_m2_s": 0.000001,
  "dt_s": 0.01,
  "steps": 400,
  "base_temperature_K": 300,
  "amplitude_K": 50,
  "mode": 1,
  "save_every": 40
}
```

The equation is `dT/dt = alpha * d²T/dx²` on `[0,L]`, with both end temperatures fixed at the declared base temperature and initial profile `Tbase + A sin(mode*pi*x/L)`. The actual Warp kernel advances a float64 explicit centered finite difference. The Fourier-number stability condition `alpha*dt/dx² <= 0.5` is mandatory; an unstable input fails before advancing.

The bounded domain permits 9–513 spatial points, modes 1–4, at least eight spatial intervals per half-wave, 1–8192 integration steps and at most 257 retained frames. Length is 1e-5–1 m, diffusivity 1e-10–1e-3 m²/s, timestep 1e-12–10 s, base temperature 0–2000 K and signed amplitude up to 1000 K. The entire possible initial profile must remain above zero kelvin. The final step is always retained even when it is not a multiple of `save_every`.

Results include spatial coordinates, actual source times/step indices, temperature frames, the final field, requested/actual device, package version and input snapshot. A continuous heat-equation eigenmode and the independent closed-form discrete eigenvalue provide separate numerical error diagnostics. Finite values, fixed boundaries and the maximum principle are checked. Refinement against the continuous solution separates discretization error from kernel execution error.

These are source-declared constant material parameters. Diffusivity is not recovered from a commercial grade name. Homogeneous conduction does not represent melt-front propagation, shear-dependent viscosity, packing, crystallization, phase change, filler orientation, shrinkage, warpage or curing. Numerical agreement with the eigenmode does not establish an actual mould geometry, coefficient, process window or material qualification.

The fields can teach a narrowly scoped thermal surrogate, provided the original case/geometry/boundary and group identities remain attached. Held-out errors refer to those declared controls; they do not validate an injection-moulding defect predictor. Timings include local setup, first-use kernel compilation when needed, execution and saved-frame transfer. They do not assert a speedup over a commercial CAE solver or a real-time guarantee.

## Rigid-body reference

`newton_reference` accepts:

```json
{
  "scene": "freefall",
  "device": "cpu",
  "mass_kg": 0.123,
  "dimensions_m": [0.04, 0.06, 0.02],
  "initial_position_m": [0.1, -0.2, 1.0],
  "gravity_m_s2": 9.81,
  "dt_s": 0.002,
  "steps": 100,
  "save_every": 5
}
```

Newton's actual model builder creates a free rigid box with explicitly calculated box inertia, locked supplied mass/inertia, identity initial orientation and zero initial linear/angular velocity. The finalized effective mass is checked against the declaration and is retained with the actual inertia. Shape creation cannot silently add a second mass contribution.

`freefall` uses `SolverSemiImplicit` without a ground/contact scene. The independent continuous reference is `p(t)=p(0)+(0,0,-g)t²/2`. The result also checks the expected first-order semi-implicit integration error and discrete position reference. Halving the timestep at fixed duration should reduce the continuous-reference position error. This is a numerical integration check, not a prediction of a dropped production part's deformation or damage.

`part_drop` adds Newton's ground plane, collision pipeline and `SolverXPBD` with five iterations. It retains observed contacts and lowest-vertex/penetration diagnostics over saved frames. Contact material parameters use the pinned library defaults and remain uncalibrated. They do not establish friction, restitution, floor compliance, guarding, robot clearance or collision safety for the shop.

Both scenes use Z-up metres and seconds. Inputs are bounded to positive mass 1e-5–1000 kg, dimensions 1e-4–10 m, positions within ±100 m, gravity 0–30 m/s², timestep 1e-5–0.01 s, at most 2000 steps and at most five seconds of simulated time. At most 257 frames may be retained. A contact-mode box must begin above the ground plane. Arbitrary velocity, torque, robot/controller or scene-script fields are unsupported.

Output includes the actual seven-value body poses `(x,y,z,qx,qy,qz,qw)`, recorded timestamps/step indices, declared box dimensions, effective mass/inertia, transformed eight-vertex geometry and twelve triangles. Bevy or OpenUSD adapters can project those retained frames without generating new physics. No force, state or frame is invented by the renderer.

## Devices, origin and provenance

`device: "cpu"` is the default. Explicit `"cuda"` requests require a usable Warp CUDA device and fail clearly when one is absent; there is no automatic downgrade. CPU execution uses the same installed library rather than pretending to emulate an NVIDIA GPU. CUDA execution/scaling is unverified until exercised on a compatible driver/device.

The shared worker protocol appends exact package versions and a digest of its Python implementation. Both operations return `nature: "simulation"`, an unvalidated numerical-reference calibration status, and false physical-qualification/machine-write flags. Source declarations remain separate from instrument authenticity. A simulated rigid box or heat field cannot qualify a grade, create a machine process window or authorize a controller command.

NVIDIA Warp is Apache-2.0 software. Newton is an Apache-2.0 Linux Foundation community project initiated by Disney Research, Google DeepMind and NVIDIA; it is not Isaac Sim or a vendor controller model. The project README confirms the `newton` PyPI coordinate. Pinned source references:

- [NVIDIA Warp](https://github.com/NVIDIA/warp)
- [Newton v1.7.0 README](https://github.com/newton-physics/newton/blob/v1.7.0/README.md)
- [Newton model builder](https://github.com/newton-physics/newton/blob/v1.7.0/newton/_src/sim/builder.py)
- [Newton semi-implicit solver](https://github.com/newton-physics/newton/blob/v1.7.0/newton/_src/solvers/semi_implicit/solver_semi_implicit.py)
- [Newton shape/contact example](https://github.com/newton-physics/newton/blob/v1.7.0/newton/examples/basic/example_basic_shapes.py)

## Executed reference checks

In the selected CPU-only environment, `python -m unittest discover -s tests -p test_nvidia_physics.py -v` passed all **15 checks** in 89.636 seconds using the installed NVIDIA worker and pinned dependencies. Cases covered actual Warp heat integration, continuous/discrete eigenmode agreement, spatial refinement, fixed boundaries, maximum principle, signed modes and steady state; actual Newton gravity/refinement, mass/inertia, zero-gravity geometry/timestamps and ground contact; and invalid/unstable/resource-bound inputs. An explicit CUDA request failed without selecting CPU.

For the free-fall case at 0.2 s with a 0.002 s timestep, Newton returned z=0.80183810 m from an initial z=1 m, against continuous z=0.8038 m. The 0.00196190 m error agrees with the expected first-order symplectic-Euler error of 0.001962 m; agreement with the closed-form discrete integration was within 1.74e-7 m. The initial test tolerance mistakenly omitted a factor of two in that error allowance; the corrected oracle retains the stricter discrete-reference and timestep-refinement checks. No solver implementation was changed to hide a numerical failure.

These results establish this reference implementation's numerical behavior. CUDA throughput, industrial moulding accuracy, actual shop geometry/contact properties and physical qualification remain unverified.
