# Formulation-bound molecular and process references

POLYFORGE now connects a frozen material formulation and machine-fit declaration
to an actual LAMMPS mixture, retained trajectory analysis and a separately sourced
SI pressure/cooling screen. The same program then carries that evidence into the
existing toll-development gate and internal review package.

This connection establishes traceable computation. The reduced-unit molecular
model does not supply SI viscosity, thermal diffusivity or other engineering
properties. A numerical reference screen can pass while engineering/procurement
readiness remains held. The current simulation-required gate deliberately
preserves that distinction.

## Run the connected control

```sh
bash scripts/setup-nvidia.sh
source scripts/env.sh
polyforge mix-simulation-demo
polyforge serve --port 8080
```

The seed command creates explicit synthetic controls and compiles their program;
it returns `program_id` and `workflow_plan_id`. Repeating it reuses the retained
definitions. Compilation does not execute the program. From another terminal
connected to that same backend:

```sh
source scripts/env.sh
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

The browser and Bevy **Computational programs** workspaces use the same retained
plan. The headless Rust core can also compile, submit, wait for and verify the
program through the local API:

```sh
source scripts/env.sh
cargo +1.91.0 build --manifest-path runner/Cargo.toml --locked --bin polyforge-core -j2
runner/target/debug/polyforge-core --endpoint http://127.0.0.1:8080 \
  run-program --program-id PROGRAM_ID --request-key mix-reference-1 --timeout-s 600
```

Use the returned IDs, not the literal placeholders. The CLI and service must
refer to the same ledger. `POST /api/mix-simulation/demo` creates the control
definitions; compile its returned program through
`compile_computational_program` before submitting a workflow.
`GET /api/mix-simulation` exposes the retained mix collections.

The connected example has **ten stages and twenty workflow nodes**, with one
operation and one acceptance check per stage:

| Stage | Result |
| --- | --- |
| Compile mixture | Freeze supplied-mass accounting, explicit species/interactions and exact machine-fit context. |
| Molecular run | Actual CPU LAMMPS multicomponent FENE/WCA dynamics and source trajectory. |
| Trajectory | Retain chain geometry, MSD/contact and provisional shear-stress diagnostics. |
| SI process screen | Evaluate separately declared slit pressure and plane-slab cooling inputs. |
| Mix assessment | Record a numerical reference pass and the unresolved engineering mapping. |
| Model confirmation | Evaluate the existing frozen prospective GP confirmation cohort. |
| External report assessment | Reassess the exact retained report and responsible review. |
| Procurement gate | Enforce the frozen simulation requirement alongside existing evidence/budget checks. |
| Gate disposition | Record the expected held review. |
| Evidence package | Export the linked source, molecular/process, validation and review records for internal use. |

A successful workflow means its stated software checks passed, including the
expected **hold**. Rust `run-program` reports computational success and separate
`gate_decisions`; a succeeded workflow does not mean a purchase or production
release was authorized.

## Three model populations and mass accounting

The control contains fourteen model beads:

| Model species | Population | Reduced mass per bead | Ingredient binding |
| --- | --- | --- | --- |
| `matrix_short` | One chain of 8 beads | 1 | `resin` |
| `matrix_long` | One chain of 4 beads | 1 | `resin` |
| `filler` | 2 unbonded point beads | 18/17 for this control | `filler` |

The labels are model tokens, not identified molecular species or a measured
molecular-weight distribution. Twelve unit-mass matrix beads contribute model
mass 12. Two filler beads at 18/17 contribute 36/17, giving the declared 15%
filler and 85% resin model-mass fractions. The filler mass is chosen to close
that numerical accounting, not inferred from a real filler chemistry.

All six unordered pair interactions are explicit, including diagonals. The
control uses σ=1, ε=0.8 for matrix/filler pairs and ε=1 otherwise. It runs 100
steps of 0.002 τ at reduced temperature 0.5, saving eleven frames with seed 42.
The analysis discards saved steps below 20, uses contact cutoff 1.2 σ and up to
four frame lags. These settings are software controls, not process conditions
or proof of equilibrium. [Exact worker model, bounds and diagnostics](lammps-mixtures.md).

## Freeze the core records

Register records through `POST /api/records` or the existing
`materials.register_record_revision` MCP tool. All mix operations currently use
`purpose: research` and enforce inherited permitted uses.

`molecular_mix_plan` requires `name`, `source_ids`, exact `definition_id` and
`machine_fit_id`, `representation: coarse_grained_reference`, a declared
`force_field_revision`, `species`, `interactions`, `ingredient_bindings`,
`composition_tolerance` and explicit `parameters`. Parameters are `steps`,
`save_every`, `dt_tau`, `temperature_reduced`, `seed` and `device: cpu`.

Every model species binds exactly once to a supplied ingredient. The compiler
requires a `mass_as_supplied` formulation, represents every ingredient and
compares each supplied mass fraction with the sum of bound model bead masses
divided by total model mass. Missing additives, unknown fractions, excessive
composition error or unresolved/outside machine fit block reference execution.
Mass closure leaves `representation_equivalence_established` and
`engineering_parameterization_established` false.

The optional `display_mapping` has exactly `sigma_m`, `tau_s`, `source_id` and
`basis: visualization_only`. The control's 1e-9 m / 1e-12 s display scales allow
a Bevy trajectory preview; they do not calibrate physical length/time or convert
MSD/stress into engineering properties. Without that mapping, the source run is
retained without inventing a physical-unit preview.

`moulding_screen_plan` binds the same exact definition and machine fit, all SI
`inputs`, and a `parameter_source_ids` list for every input. Each known numeric
parameter needs retained source/calculation evidence. Explicit nulls retain
unknowns and may produce an unresolved screen. Typed material/definition evidence
must match the selected candidate. Supported exact-point external parameter
records also require matching property, canonical unit and value.

An optional source-linked Cross-WLF `viscosity_model_id` requires a null supplied
viscosity and an explicit `viscosity_binding_rationale`. It evaluates that card
at the screen's melt temperature and calculated wall shear rate within its
declared domain. The value remains source-declared/unvalidated; it is not a
spatial non-Newtonian flow integration or an MD-derived coefficient.

`mix_screen_policy` freezes `plan_id`, `moulding_plan_id`, `min_saved_frames`,
`max_temperature_relative_error` and `max_composition_error`, with sources.
Both plans must use the same exact material and machine-fit revision. The
temperature-deviation threshold is a numerical reference criterion; it does not
establish equilibrium or statistical sampling adequacy.

## Public operations and provenance

| Operation | Input, besides optional `purpose` |
| --- | --- |
| `compile_mix_simulation` | `{plan_id}` |
| `run_mix_simulation` | `{compilation_id}` |
| `analyze_mix_simulation` | `{simulation_id, equilibration_steps, contact_cutoff_sigma, max_lag_frames}` |
| `evaluate_mix_process_screen` | `{plan_id}` referring to a `moulding_screen_plan` |
| `assess_mix_screen` | `{policy_id, compilation_id, simulation_id, analysis_id, process_screen_id}` |

The operations share the existing synchronous API, bounded jobs, dependency
workflows, CLI and MCP transport. They retain `mix_simulation_compilation`,
`mixture_simulation`, `mixture_analysis`, `mix_process_screen` and
`mix_screen_assessment` records. No additional queue or database is introduced.

Frozen source hashes, exact definition/formulation/machine-fit IDs, complete
worker inputs, package/code identity and original JSON artifacts remain linked.
Execution replays the compilation before invoking LAMMPS. Analysis verifies the
source artifact bytes and independently checks coordinate/image/time/topology
contracts. Assessment replays compilation/process calculations and checks that
the analysis SHA-256 refers to the exact molecular artifact. Earlier runs and
failed attempts remain retained; no result overwrites its sources.

True unwrapped coordinates use actual LAMMPS image flags, not frame-to-frame
guessing. Literal raw coordinates/images, canonical wrapped coordinates/images,
recorded times, masses, species, chains, bonds and shear pressures remain in the
source result. Geometry playback is a projection of that evidence. A supplied
equilibration cut and an attractive scene cannot establish physical authenticity.

## Separate SI slit and cooling screens

The SI plan explicitly supplies every field:

```text
length_m, width_m, gap_m, shot_volume_m3, fill_time_s,
viscosity_Pa_s, density_kg_m3, pressure_allowance_Pa,
melt_temperature_K, mould_temperature_K, ejection_temperature_K,
thermal_diffusivity_m2_s, max_cooling_time_s
```

For full slit gap `h`, width `w` and length `L`, the screen uses
`Q=shot_volume/fill_time`, `wall_shear_rate=6Q/(w*h²)` and
`pressure_drop=12*viscosity*Q*L/(w*h³)`. Its wide-slit creeping-flow regime
requires `w/h >= 10` and Reynolds number `rho*mean_velocity*(2h)/viscosity <= 0.1`.
Cooling uses a constant-property, constant-wall-temperature plane slab with full
thickness `h`; its first-eigenmode approximation requires Fourier number at
least 0.1 and `mould < ejection < melt` temperature ordering.

The pressure/time results are compared with explicit source-declared allowances.
The complete shot must match the machine-fit's all-cavity/runner volume, and melt
temperature must lie within its declared window. Unknowns and inapplicable
regimes remain unresolved. [Equations, assumptions and tests](moulding-screen.md).

These scalar checks solve no moving melt front, free surface, gate loss,
packing, crystallization, coupled thermal/rheological field or warpage. They do
not establish successful filling or a qualified process window. SI viscosity,
density and diffusivity come from separate declared sources, not from the
reduced-unit trajectory. `molecular_to_SI_mapping_established` remains false.

## Engineering and procurement hold

`assess_mix_screen` computes `reference_screen_passed` from composition closure,
retained frames, declared temperature deviation, finite molecular output,
retained analysis and the source-declared process screen. It then separately
records the missing engineering parameterization, equilibrium/sampling and
molecular-to-constitutive mapping. Its current result is always
`hold_for_engineering_evidence` with `ready_for_toll_review: false`.

The existing `procurement_gate_policy` can freeze an optional
`simulation_policy_id`. An assessment then supplies the exact
`mix_assessment_id`; its policy, candidate and machine fit must match, and the
result is replayed. An unconfigured policy does not silently acquire a simulation
requirement, and evidence cannot be supplied as an after-the-fact substitute for
that frozen choice. The connected control selects the requirement explicitly.

The current reduced reference cannot clear that required gate, even if every
reference check passes. Engineering use still needs an exact grade/formulation
force-field/coarse-graining assignment, equilibrium/sampling and independent
replicas, measured property/process calibration, a validated constitutive
mapping and external qualification evidence. Existing model confirmation,
all-in quote/budget, exact-batch laboratory and responsible-review requirements
also remain in force. [Development OS and gates](development-os.md).

Procurement, production, physical-execution and machine-write authority flags
remain false. A held result is a concrete review outcome, not a failed
attempt to run software. No provider order, machine setpoint or purchase is sent.

The [stack-selection guide](stack-selection.md) explains the incremental Rust
boundary, existing Python scientific workers and single authoritative SQLite
ledger. Final test counts and retained executions belong in
[verification.md](verification.md).

The retained [ten-stage execution report](examples/mix-simulation-run.json)
records exact inputs, output hashes, trajectory diagnostics, SI calculations,
held reviews, Rust request-key recovery and the complete evidence export. The
final verification passed 914 Python tests, 66 Rust tests and ten browser
workflows; native Bevy inspection showed the same engineering hold and lineage.
