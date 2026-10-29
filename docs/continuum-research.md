# Transient thin-cavity continuum research

POLYFORGE now executes an actual transient finite-volume filling study and can
continue it from verified numerical checkpoints. The selected profile is
**isothermal Newtonian Hele–Shaw flow in a rectangular thin cavity**. It uses the
existing isolated CPU NVIDIA worker environment and NumPy, with no new runtime
dependency. Its fields and conservative transport extend the existing analytic
slit-pressure check; the calculation is still a supplied-model research study.

The profile does not implement general three-dimensional polymer filling,
packing, thermal viscosity, gas dynamics, crystallization, fibre orientation,
shrinkage or warpage. Those remain separate solver/material-data work. No numeric
result establishes that a viscosity represents an actual compound, that an
industrial mould can be filled, or that a physical part meets its requirements.

## Numerical method

The cavity has explicit length, width, gap and a rectangular `nx` × `ny` cell
mesh. The specified inlet-gate cells in the first column are initially full;
all other cells are empty. This initial liquid volume is recorded and is not
counted as injected volume. Top/bottom side walls and ungated inlet boundaries
have zero normal flux. The supplied gas/front pressure also defines the right
vent pressure. If liquid reaches the vent before all other cells fill, its
outflow is recorded separately.

On full liquid cells, the solver assembles the finite-volume pressure system
for `div((h³ / (12 μ)) grad(p)) = 0`. Pressure is solved relative to the front
pressure to avoid loss of a small driving pressure on a large absolute pressure
baseline. Full-cell neighbours use centre-to-centre transmissibilities. The
front distance into a partially filled neighbour is approximated using that
cell's scalar liquid fraction; the partial cell is a front-pressure boundary.

Face fluxes advance front-cell liquid volumes. Every step is limited by both
the declared maximum cell-fraction increment and the nearest cell-filling
event. The solver checks pressure-system residual, the pressure maximum
principle, flux conservation and cumulative liquid-volume conservation. It
retains the grid pressure/fraction fields and the complete step history.

Time integration is first-order forward Euler with event-limited steps. For a
uniform full-width gate, the one-dimensional pressure-driven front has the
independent reference law

`t_fill = 6 μ (L² − x₀²) / (h² Δp)`, with `x₀ = L/nx`.

Completed uniform-gate results retain that analytic reference and their signed
fill-time error. It measures discretization for this declared model, not material
or industrial prediction error. Nonuniform gates retain no fabricated 1D error
estimate. `mesh_error_estimated: false` remains explicit; separate mesh and
fraction-step refinement studies are needed to assess numerical error.

## Plans and operation contracts

Register a `continuum_study_plan` through the shared record API with exactly:

```json
{
  "name": "Named supplied-model study",
  "definition_id": "material_definition:EXACT_ID",
  "scope": {
    "material_id": "material:EXACT_ID",
    "grade_id": null, "formulation_id": null, "lot_id": null,
    "machine_id": null, "work_order_id": null, "specimen_id": null
  },
  "method_revision": "DECLARED_REVISION",
  "reference_state": "DECLARED_MATERIAL_STATE",
  "frame_id": "DECLARED_CAVITY_FRAME",
  "parameters": {
    "profile": "isothermal_hele_shaw",
    "geometry": {"length_m": 0.1, "width_m": 0.02, "gap_m": 0.001, "nx": 12, "ny": 3},
    "material": {"viscosity_Pa_s": 100.0, "density_kg_m3": 1000.0, "temperature_K": 473.0},
    "boundary": {"inlet_pressure_Pa": 1000000.0, "front_pressure_Pa": 0.0, "gate_rows": [0, 1, 2]},
    "integration": {"max_steps": 4096, "max_time_s": 100.0, "max_fraction_step": 0.25},
    "device": "cpu"
  },
  "source_ids": ["source:EXACT_ID"],
  "purpose": "research"
}
```

The example values are invented numerical controls, not a resin material card.
The scope uses the existing measurement identity convention; unknown optional
identities remain null. The material definition and known source/ancestor scope
must agree. Method, frame and reference-state contradictions are rejected.
Source rights are checked before reading any retained artifact. Every referenced
record hash and artifact byte hash is checked before use.

| Operation | Input | Result |
| --- | --- | --- |
| `run_continuum_study` | `{plan_id, step_budget, purpose?}` | `continuum_study_result` |
| `resume_continuum_study` | `{result_id, step_budget, purpose?}` | New `continuum_study_result` linked to the prior result |
| `verify_continuum_study` | `{result_id, purpose?}` | `continuum_study_verification` |

Each operation supports the research purpose only. A missing viscosity or
pressure produces a retained `blocked` result with named missing inputs and no
worker, fields or checkpoint. Missing density leaves mass null while allowing a
volume calculation; missing temperature remains null and does not infer a
viscosity/temperature law.

Computable studies return `checkpointed`, `filled`, `time_limit`, `step_limit`
or `stalled`. Limits and incomplete filling remain visible independently of a
successful worker execution. Only `checkpointed` results can continue under the
same exact plan. A different plan or changed execution ceiling requires a new
study rather than relabelling an old checkpoint.

## Checkpoint and replay integrity

Each successful attempt retains separate original request, response and
checkpoint JSON artifacts. Checkpoints bind the plan ID/hash, worker and
numerical-module identities, exact configuration, cumulative state/time,
injected/vented volumes and full history. They contain no executable code,
installer, caller deck, plugin or command.

The numerical worker reconstructs the entire original prefix before accepting a
checkpoint. The host also reconstructs the original plan and request lineage,
checks original artifact bindings and compares the actual recomputation with the
retained response. Coordinated changes to a result, response and checkpoint
cannot establish verification merely by recomputing their storage hashes.
Recomputation uses the same code/package identities; changed numerical/runtime
identity is an explicit mismatch.

Resume and verification preserve earlier records. A valid split execution
reproduces the same state/history as uninterrupted execution. Numerical worker
failures retain an explicit failure record, original request and diagnostics;
no successful field is invented. A verification of a blocked declaration has
`verified_blocked_declaration` and `worker_executed: false`, rather than claiming
a numerical calculation occurred.

## Current numerical budgets

| Quantity | Bound |
| --- | --- |
| Grid | `4 ≤ nx ≤ 64`, `1 ≤ ny ≤ 32`, at most 256 cells |
| Thin-cavity ratio | Gap at most one tenth of the smaller in-plane extent |
| Length/width | 0.0001–1 m |
| Gap | 0.000001–0.01 m, also subject to the ratio bound |
| Supplied viscosity | 0.0001–100,000,000 Pa·s, or explicit unknown in a blocked plan |
| Supplied pressures | 0–1,000,000,000 Pa; driving difference at least 0.001 Pa |
| Cell-fraction increment | 0.01–0.5 per step |
| Worker chunk | 1–512 steps |
| Complete plan | At most 4,096 steps and explicit physical-time ceiling |
| Continuation ancestry | At most 32 retained results |
| Host JSON artifact | At most 8 MiB |
| Device | CPU only |

These are the selected POLYFORGE profile limits. The current implementation has
no long-run external scheduler, distributed execution or GPU continuum backend.
All physical qualification, production, procurement, machine-write, motion and
external-message authority flags remain false. The evidence ledger remains the
system of record.

## Control fixture and verification

`seed_continuum_control(service)` in `polyforge.continuum` prepares a separate
synthetic plan without executing a worker. Its returned `run_input` requests
twenty steps; a continuation budget of 128 completes the control. Root platform
integration exposes these inputs through the ordinary operations/program path.

The focused tests include the independent uniform-gate law, mesh and fraction-step
refinement, transverse front evolution, per-step conservation, pressure-gauge
invariance, unknown density, time/step limits, exact interrupted/resumed equality,
source/scope/rights rejection, coordinated checkpoint forgery and an actual
installed isolated-worker run/resume/verify cycle. The host test collaborator is
explicitly distinguished from the separate actual-runtime test. Recorded test
results belong in the platform verification report.
