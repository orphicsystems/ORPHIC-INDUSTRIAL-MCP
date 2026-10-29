# Read-only retrofit evidence and auxiliary review

[Retained run](examples/retrofit-run.json) · [Portable evidence ZIP](examples/retrofit-run-evidence.zip) · [Stack selection](retrofit-stack.md)

POLYFORGE connects bounded Modbus TCP acquisition, recorded auxiliary positions,
source-clock and quality checks, and internal operator-role assignments through
the existing materials OS. The primary Engel, Bekum, FANUC or Siemens controller
keeps its process, safety and motion responsibilities. A separately identified
auxiliary machine can carry a LinuxCNC or Machinekit profile without changing
the primary controller.

The Modbus worker performs actual read-only network requests. The auxiliary
adapters parse retained LinuxCNC/Machinekit status exports and ROS 2 JointState
recordings; they do not bind those controllers or ROS drivers. The supplied
example deliberately retains an unbound runtime, a known position breach,
missing quality, a ROS-time freshness unknown and an unassigned operator role.
Computational completion preserves those findings for review.

## Run the connected example

From the checkout:

```sh
bash scripts/setup-gateway.sh
source scripts/env.sh
polyforge retrofit-demo
polyforge serve --port 8080
```

The seed command reuses the earlier tooling/materials definitions and retains
the new program without erasing their records or programs. It creates or reuses
the three source inventories before registering the program, then returns
`program_id`, `workflow_plan_id`, `plan_id`, source/recording identities and a
fixed `as_of`. Compilation does not execute the workflow. Keep one backend
process for the selected ledger.

In another activated terminal, execute the returned plan:

```sh
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

For a running backend, `POST /api/retrofit/demo` with `{}` prepares the same
control and compiled plan. `GET /api/retrofit` returns retained retrofit inputs,
results and authority flags; `GET /api/engineering-sources` returns source
inventories. The browser and Bevy **Computational programs** workspaces use the
same backend records. The existing Rust client can also run the program:

```sh
runner/target/debug/polyforge-core --endpoint http://127.0.0.1:8080 \
  run-program --program-id PROGRAM_ID --request-key retrofit-reference-1 --timeout-s 600
```

Replace placeholders with returned IDs. The example registers a synthetic
Modbus interface at `modbus.tcp://127.0.0.1:1502`; it neither starts a server there
nor polls that address. A primary read is a separate explicit operation.

## Retain the supplied references

The default source intake first reuses permitted research artifacts with the
exact archive SHA256. Otherwise it reads `<SHA256>.zip` from
`/workspace/.cache/polyforge-engineering-inputs`, or from the directory selected
by `POLYFORGE_ENGINEERING_SOURCE_DIR`, and checks the same hash before retaining
the original bytes.

| Supplied archive | Exact SHA256 and cache filename stem |
| --- | --- |
| `composites-design-guide-master.zip` | `a1b9e4341fecf75da1fbda15c5e9fae3f2eacd469cf962d017a819427325e1a6` |
| `moldgen-main.zip` | `6502fe1e5cfe6cadb8f23de38b27958c653cb7cda31b1876d63b711306c995b3` |
| `Openpoly_benchmark-main.zip` | `83926d504ae5de19a4d186c4c86723cf21c9547deba5ea90e67100a1f416d986` |

For another retained source selection, the demo API accepts exactly three
distinct research-permitted archive artifacts:

```json
{
  "archive_artifact_ids": [
    "evidence_artifact:COMPOSITES_ARCHIVE",
    "evidence_artifact:MOLDGEN_ARCHIVE",
    "evidence_artifact:OPENPOLY_ARCHIVE"
  ]
}
```

An explicit selection is inventoried as the bytes actually provided; it is not
automatically identified as one of the default uploads. Once the demo marker
exists, a different explicit selection is rejected rather than silently
replacing its provenance.

`audit_engineering_archive` accepts `{artifact_id, purpose?}` with research
purpose only. It checks inherited rights before reading and inventories bounded
ZIP members without extraction or execution. The original archive, per-file
hashes, categories and bounded licence declarations remain linked. Archive
README, CLAUDE, SKILL and handover text is classified as reference data, with
`runtime_instruction_authority`, `code_executed` and `imported_training_labels`
false. A licence declaration is recorded as a source declaration rather than
an automatic grant for every downstream use.

These inventories are preparation data outside the program loop. The OpenPoly
upload matches the earlier retained source exactly, so that source is reused;
no property labels are imported again. The
[resource assessment](retrofit-resource-assessment.md) separates laminate
knowledge, composite-tool mesh generation and molecular benchmarks from the
firm's injection/blow moulding, filled-resin and LSR evidence needs. Its
[machine-readable audit](examples/retrofit-source-audit.json) records the source
findings without treating them as qualified material data.

## Eight stages in the existing compiler

The default program has **eight stages and sixteen workflow nodes**, with one
operation and one explicit result check for each stage:

| Stage | Retained behavior and expected review state |
| --- | --- |
| `plan` | Preserve the exact primary controller revision and distinct auxiliary identity; retain `hold_for_equipment_binding`. |
| `fixture` | Parse the original synthetic LinuxCNC-format export and retain normalized positions beside raw samples. |
| `fixture_health` | Retain the known position/slew evidence and missing quality; the known breach yields `threshold_breach`. |
| `ros` | Parse the original JointState export by joint name and explicit joint type; preserve `ros_time`. |
| `ros_health` | Retain source freshness and quality unknowns as `unresolved`; the controller runtime remains unbound. |
| `exceptions` | Join both health results at the same frozen `as_of`, group retained findings and assign internal roles. |
| `packet` | Replay the exception report and all three ZIP inventories, then prepare the internal research review artifact. |
| `export` | Use `export_material_package` to retain a portable ZIP of the selected evidence lineage. |

The shared compiler supports an explicit ordered collection of up to sixteen
result ports. The exception stage uses this binding rather than dropping either
health result or adding a second scheduler:

```json
{
  "depends_on": ["plan", "fixture_health", "ros_health"],
  "bindings": {
    "plan_assessment_id": {"stage": "plan", "path": ["record", "id"]},
    "health_ids": {
      "items": [
        {"stage": "fixture_health", "path": ["record", "id"]},
        {"stage": "ros_health", "path": ["record", "id"]}
      ]
    }
  }
}
```

The ordered `items` become an ordinary input array after producer results are
available. Existing single-result bindings remain supported. The workflow
engine, ledger and job ownership are the same ones used by materials, tooling
and simulation programs.

## Explicit primary read interface

The isolated gateway environment uses PyModbus 3.11.4 alongside asyncua 1.1.8.
Its hash-locked runtime profile contains fourteen distributions; PyModbus adds
one pure-Python dependency with no selected extras. The setup script installs a
normal worker wheel and runs `pip check`. The worker is called through the
existing request-file/response-file boundary. See the
[Modbus worker contract](modbus-worker.md) for package identities and wire bounds.

Register a same-machine `signal_definition` first. Its quantity, unit, location,
semantics and calibration status are explicit; a numeric register address does
not supply those facts. The following is the `data` payload of an
`interface_capability` record. `POST /api/records` wraps it as
`{"kind":"interface_capability","data":...}`. The ID placeholders must refer to
retained synthetic machine, signal and map-source records.

```json
{
  "name": "Declared read-only pressure simulator",
  "machine_id": "machine:PRIMARY_ID",
  "protocol": "modbus_tcp",
  "mode": "read_only",
  "source_kind": "simulator",
  "endpoint": "modbus.tcp://127.0.0.1:1502",
  "transport_boundary": "loopback_simulator",
  "device_id": 1,
  "source_mappings": {"pressure": "signal_definition:PRESSURE_ID"},
  "register_allowlist": {
    "pressure": {
      "table": "holding_register", "address": 0, "data_type": "uint16",
      "byte_order": "big", "word_order": "big", "scale": 0.1, "offset": 0,
      "invalid_raw_values": [65535]
    },
    "device_status": {
      "table": "holding_register", "address": 1, "data_type": "uint16",
      "byte_order": "big", "word_order": "big", "scale": 1, "offset": 0
    },
    "controller_time": {
      "table": "holding_register", "address": 2, "data_type": "uint32",
      "byte_order": "big", "word_order": "big", "scale": 1, "offset": 0
    }
  },
  "signal_quality": {
    "pressure": {
      "source_key": "device_status", "good_values": [1], "bad_values": [0],
      "timestamp_key": "controller_time"
    }
  },
  "source_ids": ["source:REGISTER_MAP_ID"],
  "permitted_uses": ["research"],
  "writes_enabled": false
}
```

The example is a declared map, not an installed controller map. Addresses are
zero-based protocol offsets; vendor labels such as `40001` need an explicit
translation. An equipment interface instead declares `source_kind: equipment`
and `transport_boundary: operator_managed_private_network`, with source evidence
for the exact machine/map. This declaration does not establish a network route,
device authenticity or clock synchronization. Native Modbus TCP has no
authentication.

The interface accepts only the keys shown, plus optional `cycle_fields` and
the service-owned `nature`. `cycle_fields`, when supplied, has exactly
`cycle_number`, `started_at` and `status`, mapped to three distinct export keys
that do not collide with process keys. The service derives nature from the
machine and retains read-only authority, function codes and native-quality/time
availability itself.

Every process key must have a `signal_quality` entry: either an explicit rule
with exactly `source_key`, `good_values`, `bad_values`, `timestamp_key`, or null.
A selected status key is an unscaled `uint16`, `int16` or `bool`; a selected Unix
clock is unscaled `uint32` or `float64` seconds. Either metadata key can be null.
The read allowlist contains exactly the process keys and their selected
status/clock inputs. To preserve unknown status and time, use a null rule and
omit unused metadata registers; do not invent a good code or a controller clock.

An `acquisition_session` links this interface to a same-machine, same-nature
work order, with timezone-aware `started_at`, `status: open` and an explicit
`freshness_timeout_s` of 1–86,400 seconds. The gateway's public read operation is
`POST /api/operations/read_modbus` with this exact input:

```json
{
  "session_id": "acquisition_session:SESSION_ID",
  "cycle_number": 9,
  "started_at": "2026-10-28T12:00:00Z",
  "cycle_status": "completed",
  "timeout_s": 2,
  "purpose": "research"
}
```

The date is illustrative. The four cycle/session fields are required;
`timeout_s` defaults to 5 and is bounded to 1–10 seconds, while `purpose` defaults
to research. No other input keys are accepted. The cycle association is
caller-declared metadata, not a polled cycle counter or proof that a machine
completed a cycle. Duplicate work-order/cycle keys are rejected before I/O.

The only read function codes are 1/2/3/4 for coils, discrete inputs, holding
registers and input registers. The map is bounded to 64 tags and 256 scalar
words/bits. A single deadline covers connection and sequential reads without
retries or reconnection. Partial results retain successful earlier values and
explicit unread/failed tags; `snapshot_atomic` remains false. A connection or
worker failure retains a failure artifact/result and a disconnected event. If
no process scalar was read successfully, the attempt is retained without a
manufacturing cycle, even if a status/clock register succeeded.

Transport success leaves native quality unknown and native source/server time
and status code null. The OS may separately interpret explicitly sourced vendor
status and Unix-clock registers. A numeric cycle actual is accepted only when
quality is explicitly good, source time is known and fresh, the scalar is usable
and the signal is an actual. A `measured` signal also requires documented
calibration; `machine_reported_actual` preserves its declared calibration status
without claiming a calibrated physical measurement. Setpoints and derived
values do not become actuals.

Without status or clock evidence the decoded raw reading remains retained, but
its numeric cycle actual is null. Bad/stale/future/missing conditions remain
explicit reasons. The client's capture timestamp never fills a missing
controller timestamp. Source decoding, acceptance decisions and original bytes
are retained together for replay.

## Auxiliary profiles, health and internal assignments

A `retrofit_plan` freezes the primary machine/controller revision, optional
same-machine read interface, distinct auxiliary machine, auxiliary controller
family, nullable runtime revision, selected recording streams, roster and five
exception routes. Its policy is exactly `preserve_oem_controller`. LinuxCNC or
Machinekit profiles apply to a secondary mill, fixture or auxiliary axis, rather
than replacing primary Engel/Bekum or FANUC/Siemens control. A declared version
is not an installation or equipment-binding check.

The fixed stream formats are `linuxcnc_status`, `machinekit_status` and
`ros2_joint_state`, with one to four streams per plan. Their real parsers accept
bounded retained JSON, preserve originals and normalize explicitly mapped joint
types/units. ROS JointState positions join by names in each frame; standard
JointState has no quality certificate, so exporter-supplied quality remains an
explicit declaration. ROS time is retained separately from wall-clock capture
time. No ROS runtime, HAL, GPIO, servo interface, motion planner or controller
driver is installed by these adapters.

Health policies freeze freshness, maximum source-time gap and per-channel
position/slew bounds. Null bounds stay unknown. Missing quality masks normalized
positions while preserving raw values; analysis never sorts, interpolates or
bridges an excluded middle sample. A known eligible breach remains visible
alongside unknowns. These are descriptive recording checks, not a trained
predictive-maintenance model or live machine-state determination. The
[auxiliary telemetry contract](auxiliary-telemetry.md) supplies complete JSON,
unit, clock and statistical semantics.

`retrofit_operator_roster` has two to five distinct role slots. Each slot has
exactly `role` and `assignee`; the person is optional through explicit null:

```json
{
  "name": "Declared internal review rotation",
  "source_ids": ["source:ROSTER_ID"],
  "slots": [
    {"role": "setup_lead", "assignee": "Declared setup reviewer"},
    {"role": "cell_operator", "assignee": null}
  ]
}
```

The plan's `routes` has exactly `equipment_binding`, `sample_quality`,
`source_clock`, `limit_breach` and `source_data`, each naming a roster role.
`route_retrofit_exceptions` accepts `plan_assessment_id`, one to four distinct
`health_ids`, the common `as_of`, optional `gateway_import_id` and optional
research `purpose`. It replays the exact plan and recording results, accepts at
most one result per selected stream and exposes omitted streams as cases.
Unbound equipment remains an equipment-binding case.

Repeated findings are grouped by category, reason code, origin result and
signal/channel/stream. Each case retains its first detail, occurrence count and
sample indices; all original checks remain linked. Known breaches are routed
for review alongside quality/clock unknowns. A null assignee stays an
`unassigned_role`. These are retained internal assignments, with no outbound
notification, person contacted, reserved machine hours or machine action.

The optional primary capture review currently accepts the exact Modbus
`gateway_import` contract. It replays original read normalization and cycle
values, then checks source age again against the report's `as_of`. Without an
explicit selected capture, `primary_read_capture_not_selected` remains visible.

## Replay and export the review

The five retrofit operations are `assess_retrofit_plan`,
`ingest_auxiliary_recording`, `analyze_auxiliary_health`,
`route_retrofit_exceptions` and `prepare_retrofit_review_packet`. They use
research purpose only, inherit source rights and retain immutable input/parent
identities. Original recordings and derived normalization artifacts are checked
again before downstream decisions.

The packet operation takes `report_id`, `archive_audit_ids` and optional research
`purpose`. It replays the report, inventories the original ZIP bytes again,
compares exact source/index identities and requires the nonexecution/no-label
flags. It retains `retrofit-internal-review.json` with internal-research scope.
The existing export operation packages its source lineage and original artifact
bytes; no new evidence store or disclosure channel is added.

All results remain `NOT_QUALIFIED`. Primary-controller replacement, motion,
machine writes, physical execution, production, procurement, external messaging,
physical qualification and bound-controller runtime flags remain false. The
program's accepted outcomes describe the intended software checks, including
holds and unknowns. Future physical integrations need a selected equipment,
driver, source map and deployment validation rather than treating this recorded
control as installed hardware.
