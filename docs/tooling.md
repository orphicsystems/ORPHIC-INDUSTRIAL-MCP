# Prototype tooling and dimensional feedback

[Retained execution report](examples/tooling-run.json) · [Download the CAD and review evidence](examples/tooling-run-evidence.zip) · [Verification](verification.md#prototype-tooling-and-dimensional-feedback--2026-10-28)

POLYFORGE connects an exact material definition, sourced shrinkage assumptions,
machine-fit record and separate process screen to actual parametric CAD. The
delivered template generates one open-box housing and its compensated core and
cavity insert solids. It then checks declared cell dimensions, compares original
dimensional reports and retains a review package through the existing OS.

This is a concrete rapid-insert research path for the firm's housing and
encasement work. It does not generate a complete production mould or CNC program.
The source-linked material, process, metrology and engineering gaps remain visible
even when CAD generation and the computational workflow succeed.

## Run the connected example

From `/workspace/PolyForge-Material-Engine`:

```sh
bash scripts/setup-tooling.sh
source scripts/env.sh
polyforge tooling-demo
polyforge serve --port 8080
```

The setup script installs the isolated, hash-locked CadQuery worker. Activation
selects it through `POLYFORGE_TOOLING_PYTHON`. The seed command retains an explicit
synthetic control, reuses its definitions on repetition and returns `program_id`
and a compiled `workflow_plan_id`. Compilation is retained separately and does
not execute the program. Preserve the existing ledger and artifacts; use one
backend process for that ledger.

From another activated terminal, execute the returned plan:

```sh
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

Use the returned ID in place of the placeholder. For an already running backend,
`POST /api/tooling/demo` creates/reuses the same control and returns its compiled
plan. `GET /api/tooling` returns retained tooling collections and authority flags.
The browser and native Bevy **Computational programs** workspaces use those same
records. The new program needs no independent dashboard or job owner.

The existing Rust gateway can compile, run and verify it through the same API:

```sh
runner/target/debug/polyforge-core --endpoint http://127.0.0.1:8080 \
  run-program --program-id PROGRAM_ID --request-key tooling-reference-1 --timeout-s 600
```

This example contains **eight stages / sixteen workflow nodes**: one computation
and one stated result check per stage.

| Stage | Retained behavior |
| --- | --- |
| Runtime | Probe the actual installed CadQuery/OpenCASCADE worker and retain software/code identity. |
| Compilation | Freeze exact material, machine, process, geometry and shrinkage context. |
| CAD | Generate actual housing/core/cavity BReps, STEP/STL files and three millimetre scene previews. |
| Cell fit | Compare declared full-mould envelope and insert stock against the selected press/CNC profile. |
| Dimensions | Compare every original measurement row against the exact generated design revision. |
| Feedback | Retain deviations and an explicitly review-required proposal without changing CAD. |
| Review package | Prepare the linked HTML review sheet and SVG footprint. |
| Evidence export | Produce the existing portable ZIP with source records and original artifact bytes. |

The synthetic dimensional control deliberately includes an outside-tolerance
width and an unknown floor measurement. Its workflow checks expect those
outcomes. Computational success therefore does not mean dimensional acceptance,
qualified tooling or authority to machine a part. Rust reports the retained
engineering/dimensional decisions separately from computational success.

## Freeze the three input record types

Use `POST /api/records` or the existing
`materials.register_record_revision` MCP tool to register inputs. Tooling
operations currently support `purpose: research` only. Source rights are checked
before reads or execution, and each input record freezes its parent record hashes.
Derived results are created by named operations rather than registered as inputs.

### `tooling_design`

A design supplies `name`, `source_ids`, exact `definition_id`, `machine_fit_id`
and `process_screen_id`, with
`process_binding_basis: nominal_wall_slit_reference`. The selected material and
machine fit must be the same identities used by that process screen, and the
press route must be `injection_moulding`.

`cad_input` contains the fixed `part`, `shrinkage_fraction`, `stock` and `mesh`
objects described in [the CAD worker guide](tooling-cad-worker.md). Shrinkage
is explicit per X/Y/Z axis, relative to tool size:
`tool_dimension = nominal_part_dimension / (1 - shrinkage_fraction)`.
An explicit null axis preserves an unknown assumption and blocks ready
compilation; no generic grade shrinkage is substituted.

`review_inputs` contains exactly:

```text
mould_assembly_mm: [x, y, z]
required_opening_mm
runner_projected_area_mm2
runner_volume_cm3
cavity_pressure_MPa
clamp_safety_factor
```

These values are source declarations and may retain explicit unknowns. The
full mould assembly is a separately declared envelope; it is not inferred from
the generated insert pair. `parameter_source_ids` has a nonempty source-ID list
for each group: `part`, `shrinkage_fraction`, `stock`, `mesh`, `review_inputs`.
Typed evidence carrying another material or exact definition is rejected.

The compiler independently calculates drafted-loft volumes and compensated
projected area. Cavity area plus the declared runner area must match the frozen
machine-fit requirement; compensated polymer volume plus runner volume must
match its complete shot. Cavity pressure and clamp margin must also match.
The separate slit reference must use nominal part length, width and wall
thickness. Changing housing width therefore requires reviewing and recomputing
those exact fit/process bindings; a copied passing fit cannot support new CAD.

This identity check does not establish that a constant-slit model describes a
real three-dimensional housing fill. The separately sourced process calculation
and [material-mix simulation](mix-simulation.md) retain their existing assumptions
and engineering evidence requirements.

### `tooling_cell_profile`

The cell profile supplies `name`, `source_ids`, an exact
`machine_profile_id` and `cnc_machine_id`. The first identifies the selected
injection press capability profile; the second is a declared machine supporting
the `machining` route. Separate sourced `press_limits` and `cnc_limits` groups
carry these fields:

| Group | Exact fields |
| --- | --- |
| `press_limits` | `platen_mm: [x,y]`, `tie_bar_mode`, `tie_bar_clearance_mm: [x,y]`, `mould_height_mm: [minimum,maximum]`, `opening_stroke_mm` |
| `cnc_limits` | `travel_mm: [x,y,z]`, `max_stock_mm: [x,y,z]`, `supported_stock_materials` |

`parameter_source_ids` supplies distinct, nonempty source-ID lists under the
`press_limits` and `cnc_limits` keys.

`tie_bar_mode` is `tie_bar_less`, `clearance_required` or `unknown`. A sourced
tie-bar-less declaration uses `[null,null]` for clearance axes and marks those
checks not applicable. Unknown mode is unresolved rather than assumed open.
Unknown dimension axes remain explicit nulls. Source records that declare
another machine/profile cannot supply the selected equipment's limits.

Fit checks compare the full declared mould envelope with platen, tie-bar and
mould-height limits; opening must cover the declared requirement and at least
the generated core projection. Each insert's full stock envelope is checked
against CNC travel and maximum stock in a fixed XY orientation, with a declared
supported material. Existing material/machine and process-screen outcomes are
also retained. A known outside result dominates unresolved checks.

Results are `within_declared_envelope`, `outside_declared_envelope` or
`unresolved_envelope`. All retain `engineering_status:
hold_for_tooling_engineering`. These checks do not verify actual equipment
dimensions, fixtures, tool reach, mounting/nozzle interfaces or machine alignment.

### `tooling_inspection_plan`

The plan supplies `name`, `source_ids`, exact `design_id` and a frozen `spec`.
The stage is `insert` or `moulded_part`, with explicit reference temperature,
temperature allowance and 1–32 named features with asymmetric millimetre
tolerances. Nominal dimensions are resolved from the exact CAD build rather
than supplied in a measurement file.

Moulded-part features use the nominal `part_*` dimensions. Insert-stage features
use compensated cavity/core/tool or stock dimensions. Nominal product geometry
and compensated insert geometry cannot be exchanged to obtain a passing result.
See [the dimensional inspection guide](tooling-metrology.md) for exact feature
rules, limits and uncertainty behavior.

## Public computations

These operations share the existing synchronous API, bounded jobs, dependency
workflows, CLI and MCP transport. The listed inputs omit optional `purpose`.

| Operation | Inputs |
| --- | --- |
| `probe_tooling_runtime` | `{source_ids}` |
| `compile_tooling_design` | `{design_id}` |
| `generate_tooling_geometry` | `{compilation_id, runtime_probe_id?}` |
| `assess_tooling_fit` | `{geometry_id, cell_profile_id}` |
| `assess_tooling_inspection` | `{plan_id, geometry_id, artifact_id}` |
| `propose_tooling_revision` | `{assessment_id}` |
| `build_tooling_review_package` | `{geometry_id, fit_assessment_id, inspection_assessment_id, feedback_proposal_id}` |

The operations retain `tooling_runtime_probe`, `tooling_compilation`,
`tooling_geometry`, `tooling_fit_assessment`, `tooling_inspection_assessment`,
`tooling_revision_proposal` and `tooling_review_package`. Worker execution failures
retain a diagnostic artifact and `tooling_execution_failure` result.

The connected program selects its runtime probe explicitly. Generation checks
that the retained probe and actual run agree on versions, worker revision and
code hash. It replays compilation, compares the worker's complete inputs and
analytic geometry expectations, and verifies fixed file names, byte sizes and
SHA256 digests before retaining outputs. Later fit, metrology and package
operations replay their source bindings and original artifacts.

## Geometry, records and operator views

The worker generates actual BRep solids through loft/cut/fuse operations.
`part.step` and `part.stl` describe the nominal finished housing. `cavity.step`,
`cavity.stl`, `core.step` and `core.stl` describe the compensated insert assembly.
`manifest.json` records inputs, software identity, checks and six file digests.
The original worker response is also retained without discarding its source
artifact bytes.

Each BRep must be a valid single solid. The actual Boolean gap between the two
metal solids must match the compensated polymer housing without metal overlap.
STEP files are read back; saved STL meshes are checked for finite bounded
vertices, complete triangles, closure and positive enclosed volume consistent
with the BRep. Millimetre previews are imported into the existing scene contract.
Bevy renders those three retained source scenes without running CAD in the
render schedule or inventing new physics.

The template supports part lengths/widths/heights of 1–300 mm, wall/floor
0.5–100 mm with valid remaining interior, draft 0–5 degrees and per-axis shrinkage
fractions 0–0.1. Stock is at most 500 mm in X/Y, needs at least 5 mm metal margin
per side and 5–100 mm backing per insert. Assembled insert height is at most
500 mm. Unknown shrinkage is retained by the OS but cannot reach the fully
numeric CAD worker. Tessellation is bounded; zero draft remains an explicit
no-pull-clearance warning. [Worker bounds and geometry checks](tooling-cad-worker.md)
give the exact contract.

## Dimensional evidence and reviewed revisions

Upload the original UTF-8 CSV as an evidence artifact, retaining source rights,
design/inspection identity and its original bytes. Its header is exactly:

```csv
feature_id,value_mm,expanded_uncertainty_mm,temperature_K,method_revision,instrument_id,captured_at
```

Blank fields remain unknown. Every original row and replicate remains available;
failing rows are not averaged away and absent requested features remain missing.
Assessment uses the measured expanded-uncertainty interval against inclusive
asymmetric specification bounds. A pass requires every replicate of every
requested feature to fit fully inside its limits with complete method,
instrument, timestamp and compatible temperature context. An interval crossing
a limit is indeterminate; a required unknown stays unresolved. Known complete
failures dominate unresolved other rows. Instrument names do not establish
calibration or source authenticity.

`propose_tooling_revision` replays the exact assessment and retains its deviations
as review input. It leaves `new_design_id: null`, `automatic_geometry_update:
false` and `shrinkage_inferred: false`. A measured width error alone cannot
distinguish material shrinkage from cavity error, wear, conditioning or process
history, and cannot become a CNC offset automatically.

A responsible geometric change is a new `tooling_design` with `supersedes_id`,
`feedback_assessment_id`, `revision_actor` and `revision_reason`, plus complete
new dimensions and source assumptions. For example, an explicitly reviewed width
revision remains a separate record with its old design, original measurements
and feedback preserved. Its machine-fit area/shot and nominal-wall process
reference must be recalculated when those dimensions change. The prior CAD,
inspection and review package continue to identify the earlier revision.

The design's `feedback_assessment_id` identifies the source inspection assessment.
The review package's `feedback_proposal_id` instead identifies the exact
reproducible proposal generated from that assessment. Neither field applies a
dimension correction or grants cutting authority.

## Review sheets and evidence transfer

`build_tooling_review_package` requires one exact geometry, its reproducible cell
fit and inspection, and the matching feedback proposal. It retains an HTML
review sheet with dimensions, source assumptions, checks, unknowns and engineering
gaps. A resource-free SVG shows the declared stock and compensated cavity
footprint. It is a footprint schematic, not an engineered cooling, runner,
ejector or machining drawing, and contains no GD&T or surface-finish specification.

The existing `export_material_package` operation packages these records and
original artifact bytes in the portable evidence ZIP. The program's final export
is rooted at its review package. To include every workflow-stage output and
result check as well, use **Run evidence** in the browser or native program
workbench, which exports the retained workflow evidence through the same package
mechanism. File hashes and source rights remain part of the transfer contract;
an export does not authorize disclosure outside those rights.

The Python domain service and authoritative transactional SQLite ledger continue
to own all evidence and job/workflow state. Rust provides the existing typed
loopback gateway and Bevy projection. There is no new ledger, queue, controller,
CAD script host or independent agent decision system.

## Engineering work still required

The generated sharp-corner concept omits gates/runners, cooling, vents, ejection,
fasteners, alignment features and a complete mould base. A declaration of a runner
volume or mould envelope does not generate or validate those features. There is
no cutter/holder/fixture collision check, core reach analysis, CNC postprocessor,
G-code, stock heat treatment or finish/tolerance qualification. Sharp internal
corners also require an actual cutter-radius/access design before machining.

Actual grade/formulation shrinkage, process behavior, equipment limits and CMM
traceability need their own evidence. The delivered example contains synthetic
measurements and machine declarations; it is not a physical press/CNC/CMM
connection or qualified moulded-part campaign. Tool-cutting, purchasing,
physical-execution, production and machine-write flags remain false.

[Stack selection](tooling-stack.md) explains the selected CAD implementation and
deferred CAD/CAM/documentation libraries. [Verification](verification.md) and
[the retained execution report](examples/tooling-run.json) record the final
integrated checks and example artifacts without replacing these boundaries.
