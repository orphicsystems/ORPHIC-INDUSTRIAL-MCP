# POLYFORGE computational platform

A **computational program** connects POLYFORGE's existing engines through one immutable source, one compiled dependency graph and the existing worker runtime. Definitions, supply scenarios, models, process evidence and results retain their canonical ledger IDs. This adds composition and a shared workspace while preserving the material compiler, solver adapters and manufacturing contracts.

The browser's **Computational programs** view and Bevy's initial **Programs** tab support compilation, execution, cancellation and source/result inspection. The engine directory derives membership from the authoritative operation registry. Registered software, installed workers, connected equipment and application qualification remain separate states.

## Program source

Register `computational_program` through `POST /api/records`:

| Field | Meaning |
| --- | --- |
| `name`, `objective` | Program identity and intended computational question |
| `material_ids` | Nonempty explicit identity scope, at most 64 materials |
| `source_ids` | Nonempty sources/artifacts; use restrictions propagate |
| `evidence_ids` | Optional retained context |
| `purpose` | Frozen use purpose, default `research` |
| `stages` | 1–16 named stages before expansion |
| `supersedes`, `revision_actor`, `revision_reason` | Immutable revision preserving old programs and attempts |

Each stage has an ID, optional name, `depends_on`, optional `context_ids` and `criteria`. Dependencies order execution. They do not themselves transfer data or establish a physical relationship.

`kind:"material_research"` binds a `spec_id`. The existing eight-pass discovery compiler retains its scientific IR and diagnostics. The program expands the dataset/model/acquisition nodes and optional manual-protocol branch into the shared workflow. Research inputs and supply assessments stay frozen in that specification; an upstream calculation does not silently revise them.

`kind:"operation"` declares a registered `operation`, its `input`, and optional bindings to an explicit producer dependency:

```json
{
  "id": "reference_advice",
  "kind": "operation",
  "operation": "recommend_adjustment",
  "depends_on": ["reference_model"],
  "input": {
    "work_order_id": "EXACT_WORK_ORDER_ID",
    "envelope_id": "EXACT_ENVELOPE_ID",
    "target_value": 12,
    "target_unit": "g"
  },
  "bindings": {
    "model_id": {"stage": "reference_model", "path": ["record", "id"]}
  },
  "criteria": [
    {"path": ["status"], "equals": "proposed"},
    {"path": ["machine_write_enabled"], "equals": false}
  ]
}
```

IDs are placeholders. The original typed quantity, scope, evidence and capability contracts still apply. Bindings use the workflow's shared ports: `record` is the complete ledger result; `result` is the scientific payload, consistently unwrapped for pure validators. Recursive program operations cannot be declared as stages.

## Compilation and acceptance

`compile_computational_program` accepts `{program_id}` and retains a `program_compilation`. It checks source rights, explicit material references, dependencies, bindings, operation registration and the **32-node budget after expansion**. Ordinal internal IDs prevent collisions with user stage names. A ready result points to an ordinary `workflow_plan`; blocked diagnostics identify unresolved stages.

Every stage ends with `require_program_result`, bound to its actual output. Criteria use `path` and `equals`, with at most 16 path components. Equality uses canonical JSON representation: booleans differ from numbers, and a missing path never equals null. Research always additionally requires acquisition `status:"proposed"`; an empty custom criteria list cannot disable this check. Completion joins every terminal research branch, including a manual protocol when present.

An unmet criterion or mismatched/unresolved identity check retains a `program_result_check` and fails its job, stopping dependent work. A completed calculation with a blocked scientific result therefore remains distinct from a passed program stage. Both calculation and rejection remain inspectable.

Material checks follow explicit references, including nested resolved records, at compilation and at runtime. Unidentified pure calculations are marked `unbound`. Identity matching does not establish physical compatibility, model applicability, substitute approval or process qualification.

## Shared runtime and evidence

Submit the returned plan through `POST /api/workflows`. It uses the existing queue, worker lease, job/result records, cancellation and restart recovery. There is no second program scheduler.

`GET /api/platform` and `/api/state.platform` expose the same ledger projection: engine directory, program revisions, compilations, stage outcomes, attempts and result IDs. Stage status follows its acceptance check. Interrupted/cancelled attempts cannot leave unfinished stages appearing active. Reads acquire no worker lease and preserve the caller's record snapshot.

Export a terminal run's **`latest_event_id`** with `export_material_package` for the whole program, including sibling jobs/results, checks and ancestor artifacts. Exporting only a research decision may omit sibling computations. Packaging preserves restrictions and grants no publication or production rights.

## Executable example

```sh
source scripts/env.sh
polyforge program-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
# The same returned plan through native Bevy:
runner/target/debug/polyforge-runner --headless --once \
  --run-workflow WORKFLOW_PLAN_ID --wait
```

The idempotent fixture preserves earlier records and compiles six stages into 14 nodes:

```mermaid
flowchart LR
  A[Supplied formulation accounting] --> D[Source-constrained material discovery]
  S[Declared filler disruption] --> D
  C[Historical process-reference cycles] --> M[Process-reference model]
  M -->|exact model ID| R[Bounded process-reference advice]
  D -. accepted research result .-> R
```

The material study uses the existing synthetic 40→10 kg/day filler disruption at 100 kg/day raw input, selecting 5% filler candidates. The historical process reference has its **own exact grade, lots, work order and model domain**; it does not assert those discovery candidates were manufactured or qualified on that cell. All example inputs and observations remain synthetic, and advice sends no machine commands.

See [the retained native/backend execution](examples/computational-program-run.json), [discovery](material-discovery.md), [supply context](industry-context.md), [manufacturing](manufacturing-contracts.md), [adapters](adapters.md) and [lifecycle](lifecycle.md).


Ordered collections can bind several exact producer outputs into one list input. For example `health_ids: {"items":[{"stage":"fixture_health","path":["record","id"]},{"stage":"ros_health","path":["record","id"]}]}` retains both health results in declared order. Every producer must appear in `depends_on`; one to sixteen exact ports are allowed. Workflow lowering changes `stage` to the corresponding `node`, without flattening result data or adding implicit dependencies. An unavailable producer path fails the consumer before execution. Existing scalar bindings remain supported.
