# Residual cell and small-team capacity proposals

`CellPlanning` creates bounded, deterministic calendar proposals from retained
machine, staff, task and source declarations. Known paid commitments are placed
first and remain fixed. Material development uses only the remaining feasible
declared capacity. A fully occupied paid interval therefore defers conflicting
research rather than replacing customer work.

The result is always `status: proposed_no_commitment`. It does not reserve a
press/CNC, dispatch work, change a work order, authorize production or procurement,
or send robot/PLC commands. A proposal is planning evidence, not an actual
availability guarantee, staffing qualification or purchase authority. Existing
jobs/workflows can invoke the operation; this module starts no scheduler, daemon
or live equipment connection.

## Declare exact resources

Register `cell_resource` through the existing record contract:

```json
{
  "name": "Selected residual press / declared calendar revision",
  "resource_type": "machine",
  "machine_id": "EXACT_EXISTING_MACHINE_ID",
  "capacity": 1,
  "availability": [
    {"start": "2026-11-02T08:00:00-05:00", "end": "2026-11-02T16:00:00-05:00"}
  ],
  "source_ids": ["RETAINED_CALENDAR_SOURCE_ID"],
  "purpose": "research"
}
```

Replace example IDs/dates with retained declarations. A machine resource needs
an exact existing `machine_id` and explicit capacity 1; the label does not infer
tonnage, CNC capability, speed, OEE, a qualified process window or real capacity.
Two selected resource revisions cannot count the same physical machine twice.

A `staff_pool` has no `machine_id`. Its capacity is an explicitly declared
integer 1–5 or JSON `null` when unknown. This bound supports small-team scenarios;
it does not assert that the firm employs five people. Select at most one
aggregate staff pool per plan so separate labels cannot double-count people.
Operator skills, attendance, breaks and competencies require their own source
context; the planner does not infer them from headcount.

`capacity` and `availability` must be present. Unknown staff capacity or unknown
availability is `null`; an empty availability list means no declared available
window. At most 64 windows are supported per resource. Overlapping/touching
windows merge into their time union and never multiply capacity. Every timestamp
must include an explicit UTC offset or `Z`; calculations and normalized records
use UTC. No shifts, weekends or local timezone are invented.

## Declare scoped tasks and attendance

`cell_task` has:

| Field | Contract |
| --- | --- |
| `name` | Bounded nonempty text |
| `category` | `paid_production`, `cnc_tooling` or `development` |
| `work_order_id` / `definition_id` | Exactly one existing work order or material definition; paid production requires a work order |
| `resource_requirements` | 1–16 distinct `{resource_id, units}` entries; positive integer units, exactly 1 for an exact machine |
| `duration_minutes` | Explicit finite duration 1–10080 minutes; no rate-to-duration inference |
| `earliest_start`, `deadline` | Explicit timezone-aware timestamps, with start before deadline |
| `depends_on_ids` | Explicit distinct existing `cell_task` IDs, including an empty list when none |
| `source_ids` | 1–64 retained source/artifact/claim IDs |
| `purpose` | Optional declared use, default `research` |

The task retains exact material/grade/formulation or work-order/part/machine/
tool/recipe/lot/assembly scope as applicable. A paid-production machine requirement
must match its work order. CNC tooling is a support-task category; it does not
assert that an arbitrary selected machine can perform a tooling operation.
Process suitability, setup and tool requirements remain source responsibilities.

Every placed task needs an explicit staff-pool requirement. Omitted staffing is
retained as unknown and leaves the task unplanned. Paid production also needs
its explicit machine requirement. Each required unit occupies the **entire
task interval**. This is conservative attendance accounting: the model does not
infer unattended press/CNC operation, fractional operators, task interruption,
setup/run labour phases or staff travel. Model distinct source-backed tasks when
their required resources or dependencies differ; no automatic decomposition is
performed.

## Protect paid work and propose remaining intervals

The registered operation is `plan_cell_capacity`:

```json
{
  "resource_ids": ["EXACT_PRESS_RESOURCE_ID", "EXACT_STAFF_POOL_ID"],
  "task_ids": ["PAID_CELL_TASK_ID", "DEVELOPMENT_CELL_TASK_ID"],
  "as_of": "2026-11-02T08:00:00-05:00",
  "horizon_end": "2026-11-02T16:00:00-05:00",
  "protected_commitments": [
    {
      "task_id": "PAID_CELL_TASK_ID",
      "start": "2026-11-02T08:00:00-05:00",
      "end": "2026-11-02T12:00:00-05:00",
      "source_id": "RETAINED_COMMITMENT_SOURCE_ID"
    }
  ],
  "purpose": "research"
}
```

The illustrative paid task must have a matching 240-minute duration, scope,
availability and dependency context. The horizon is explicit, positive and at
most 31 days; a request selects at most 16 resources and 64 tasks. Protected
commitments are optional, with at most one interval per selected paid task.
They are retained source declarations, not new reservations made by POLYFORGE.

Every protected interval is validated against its full duration, task bounds,
calendar availability and cumulative resource units before any plan record is
written. A commitment already in progress at `as_of` may start earlier if its
complete interval is declared available. It must end after `as_of` and within
the horizon. Expired or out-of-horizon commitments are rejected rather than
silently removed.

Conflicting, unavailable, unknown or invalid protected commitments reject the
operation atomically. A protected task's prerequisites must be selected and
receive proposed completion times before its fixed start; otherwise no plan is
appended. The existing job/workflow layer can retain the failed request/outcome.
The planner never resolves a conflict by moving, shortening or dropping paid
commitments.

For remaining tasks, the heuristic orders ready work by downstream priority,
latest permissible completion, earliest start and stable task ID. Paid work has
priority over tooling, then development. A prerequisite inherits its downstream
task's priority, so preparing a paid job can precede standalone research. Declared
dependencies propagate latest completion limits backwards. Unknown external
dependency completion is not assumed merely because a task record exists.

Each task is placed at the earliest feasible candidate time among its own
release/dependency bounds, availability starts and occupied-interval ends.
Machine and staff capacity are checked cumulatively across **every event segment
of the whole interval**, including protected work that starts after the candidate
task begins. Intervals are half-open: one task may start exactly when another
finishes. A task cannot span an availability gap or be split into separate runs.

The deterministic heuristic is not a global optimizer. A different ordering may
fit work that this proposal defers; `global_optimum_established` remains false.
It does not establish economic optimality, customer delivery or a feasible
manufacturing process from calendar arithmetic.

## Results, unknowns and evidence limits

`cell_capacity_plan` retains selected IDs and source ancestry, normalized horizon,
original protected declarations, proposed intervals/resources/scopes, unplanned
tasks with explicit reasons, counts, unknown resource fields, algorithm revision
and input digest. Common unplanned reasons include unreported capacity/calendar/
staffing, excessive required units, missing selected resources/dependencies,
expired deadlines and no feasible contiguous window. Unknowns do not become
nominal capacity or an implicit extra employee.

`as_of` is the caller's planning reference time; it is not a live calendar read
or proof that a source remains current. `calendar_freshness_established` and
`actual_capacity_established` remain false. Unreported paid work cannot be
protected, so the proposal remains conditional on complete current declarations.
Inherited permitted-use checks apply to records, sources and material/work-order
ancestry before a plan is retained. Synthetic ancestry remains synthetic.

Original work orders, recipes, cycles, resource/task records and machine state
remain unchanged. Replanning appends a new proposal. `CellPlanning.state()` is a
read-only collection projection. Dispatch, reservations, production/procurement
authorization, physical qualification and machine writes are all explicitly
false in resource/task/plan records.

## Focused checks

```sh
source scripts/env.sh
python -m unittest discover -s tests -p test_cell_planning.py -v
```

The tests cover paid-time protection, shared staff across presses, capacity
conflicts inside an interval, unit limits, calendar gaps, prerequisites,
atomic commitment rejection, unknowns and source rights, exact work-order scope,
timezone/in-progress work, deterministic results and unchanged manufacturing
records. These are synthetic calendar scenarios; no employee roster, customer
order, actual residual machine hours or purchase authority is fabricated.
