# POLYFORGE manufacturing contracts

The manufacturing module adds a persistent assembly → cell/tool/recipe → work order → cycle → inspection path to the existing research ledger. These are records and descriptive operations; no machine controller, robot, OPC UA server or physical sensor connection is provided by this module.

## Record schema

Create records through the existing `POST /api/records` envelope `{ "kind": "...", "data": {...} }`, or `Manufacturing(ledger).record(kind, data)` in Python. IDs are immutable ledger identities. Correct-kind references are retained automatically as lineage parents.

| Kind | Required fields |
| --- | --- |
| `part` | `name`, `family`, `grade_id`, `process`; optional `requirements` array |
| `assembly` | `name`, `application_profile`, `components: [{part_id, quantity}]`; optional `interfaces` array |
| `machine` | `name`, `manufacturer`, `model`, `controller_revision`, `processes`, `nature`, `interfaces: [{protocol, mode: "read_only"}]`; optional `clamp_force_kn` |
| `tool` | `name`, `part_id`, positive `cavity_count`, `process` |
| `recipe` | `name`, `machine_id`, `tool_id`, nonempty `parameters` quantity object |
| `work_order` | `name`, `assembly_id`, `part_id`, `machine_id`, `tool_id`, `recipe_id`, `lot_id`, positive `target_quantity`, `nature` |
| `cycle` | `work_order_id`, positive `cycle_number`, timezone-aware ISO `started_at`, `actuals` quantity object, `status`, `nature`, `capture_channel` |
| `inspection` | `cycle_id`, `property`, `value`, `unit`, nonnegative `uncertainty`, `method_revision`, `nature`; `qualifier` defaults to `=` and may be `<` |

`grade` and `lot` use the existing service contracts. A part's family must match the material referenced by its grade. A work order must bind the same part, tool, recipe and machine; its lot must belong to the part's exact grade. A selected part must be included in the selected assembly.

The manufacturing registry shares the 18 explicit process identifiers in [process routes](processes.md), including `injection_moulding`, `extrusion_blow_moulding`, `injection_stretch_blow_moulding` and `lsr_moulding`. They remain distinct capabilities. In particular, a thermoplastic injection machine declaration does not automatically provide LSR or blow-moulding capability.

A parameter object has this form:

```json
{
  "pack_pressure": {"value": 45, "unit": "MPa", "tolerance": 2},
  "melt_temperature": {"value": 230, "unit": "C", "tolerance": 3},
  "cycle_time": {"value": 30, "unit": "s", "tolerance": 2}
}
```

Tolerance is optional, nonnegative, and expressed in the same unit as the prescribed parameter. Missing tolerance is reported as unknown; it does not become zero. Recipe values and actual values can use supported compatible units. Pressure, mass, time, length, speed, force, fraction, rpm and absolute Celsius/Kelvin conversions are supported. Arbitrary or incompatible units are rejected. This is a small explicit unit vocabulary, not a general dimensional-analysis engine.

Cycle `status` is `completed`, `rejected` or `interrupted`. Rejected cycles remain data. The pair `(work_order_id, cycle_number)` is unique, enforced by a partial SQLite index across concurrent requests. A different execution or experiment should use a distinct work order; an acquisition retry cannot duplicate the same cycle key.

Cycle `actuals` can be empty to retain a recorded cycle with missing process signals. A missing actual value remains missing rather than becoming a zero. The recorded actual quantities still need their source-specific physical meaning; a machine-reported zone temperature is not automatically a measured melt temperature.

## Evidence nature and connection state

`nature` is `physical` or `synthetic`. Synthetic cycles require capture channel `synthetic_generator`; physical cycles require `manual` or `instrument`. The nature must agree across the work order, cycle and inspection. A synthetic machine, grade or lot cannot support a physical work-order declaration.

Machine records always have `writes_enabled: false` and `connection_status: "not_connected"`. Interface entries document a proposed or supplied read-only capability; they do not establish connectivity. Write interface declarations are rejected. No actuation operation exists in this module.

Records remain `NOT_QUALIFIED`; synthetic observations explicitly remain `NOT_QUALIFIED_SYNTHETIC_ONLY`. Manual physical entry is an assertion of externally performed work, not authenticated instrument evidence or automatic acceptance.

## Cycle analysis operation

Submit `POST /api/operations/analyze_cycles` with:

```json
{"work_order_id": "work_order:EXACT_ID"}
```

The result returns:

- Work-order and recipe identity, evidence nature and qualification boundary.
- Cycle count and completed/rejected/interrupted counts.
- Every cycle's prescribed-versus-actual deltas, missing parameters and unprescribed actual channels.
- Per-parameter actual minimum/maximum/mean, count, missing count and mean deviation in the recipe's unit.
- Per-value tolerance assessment where a tolerance was explicitly prescribed.

The retained `cycle_analysis` record links the exact order, recipe and cycles evaluated. Its export includes the transitive assembly, part, machine, tool, grade and lot ancestry.

This is a descriptive comparison. Stable machine data does not establish finished-product performance, a trained defect predictor, a valid operating window or a release decision.

## Synthetic manufacturing example

`seed_manufacturing(service)` creates one explicit fictional outdoor sensor housing assembly with an injection-moulded body and an LSR seal component. Only the body has an execution fixture; the demonstration does not claim that the injection machine can make the seal.

The example includes:

- Fictional housing and seal grades.
- A candidate Engel-style machine profile labelled synthetic, unselected and disconnected.
- One body tool and prescribed recipe.
- Three synthetic material lots and work orders.
- Eight cycles per work order with pack pressure spanning 30–60 MPa.
- Twenty-four synthetic mass inspections and declared measurement uncertainty.
- One rejected cycle per work order and one missing temperature signal.

The mass relation is invented for software and process-learning demonstrations. It is not calibrated to a material, machine, tool or physical process. The recipe is not a manufacturing recommendation.

The helper returns `assembly_id`, `machine_id`, `part_id`, `part_ids`, `recipe_id`, `tool_id`, `grade_id`, `lot_ids`, `work_order_ids`, `cycle_ids`, `inspection_ids` and `created`. A completed seed is serially idempotent and repeats return the same identities.

## Scope boundaries

Machine integration needs an actual versioned interface adapter, installed option mapping, signal semantics, clocks and acquisition provenance. A productive physical campaign additionally needs actual materials, equipment, tooling, procedures, measurement capability, acceptance criteria and authorized operation. These record contracts prepare that path without inventing those capabilities.
