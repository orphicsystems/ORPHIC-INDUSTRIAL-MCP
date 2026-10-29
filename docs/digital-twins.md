# OpenUSD projections and recorded telemetry twins

The optional NVIDIA worker uses the actual OpenUSD `pxr` runtime to create in-memory USDA scenes from retained POLYFORGE geometry and exact machine/material/process identities. The ledger remains authoritative. USD is a versioned exchange/visualization projection, not a replacement evidence database or proof that an imported model has correct physical parameters.

These operations need the optional worker installed by `scripts/setup-nvidia.sh`; `POLYFORGE_NVIDIA_PYTHON` selects a prepared interpreter. OpenUSD export is CPU-capable and does not require an RTX device. The export does not start Omniverse Kit, Isaac Sim, NIM, a broker, a PLC connection or a machine controller.

## Define the exact scene and signal bindings

Register `twin_definition` through the existing record endpoint:

```json
{
  "name": "Selected research cell / scene revision 1",
  "source_ids": ["RETAINED_SOURCE_ID"],
  "work_order_id": "OPTIONAL_EXACT_WORK_ORDER_ID",
  "up_axis": "Z",
  "assets": [
    {
      "id": "Press",
      "record_id": "EXACT_MACHINE_ID",
      "geometry_id": "OPTIONAL_RETAINED_SCENE_GEOMETRY_ID",
      "translation": {"value": [0, 0, 0], "unit": "m"},
      "rotation_wxyz": [1, 0, 0, 0],
      "scale": [1, 1, 1]
    }
  ],
  "signal_bindings": [
    {
      "signal_id": "EXACT_SIGNAL_DEFINITION_ID",
      "asset_id": "Press",
      "attribute": "pack_pressure",
      "unit": "MPa"
    }
  ],
  "purpose": "research"
}
```

Replace identifiers with retained records. Omit optional reference fields instead of retaining placeholder strings. Assets can reference a machine, tool, part, material, grade or material definition. If a work order is bound, asset identities must match that exact manufacturing scope. Signals must belong to the machine represented by the asset, or to the explicitly bound work-order machine. Local asset/attribute tokens are bounded identifiers; they are not file paths, network destinations or arbitrary script names.

Geometry refers to an existing `scene_geometry` record derived from retained original bytes. Its declared length unit is converted to metres before projection; caller-supplied translation, unit quaternion and positive scale determine placement. The aggregate preview is bounded to 10,000 points and 50,000 triangles across at most 32 assets. A time-dependent geometry record uses its retained `positions` for this static snapshot; no unreported pose or thermal deformation is inferred.

`up_axis` accepts Y or Z. Its default Z is an exchange-stage convention, not authentication of source CAD alignment. The source-to-stage transforms remain caller declarations. Missing geometry produces an Xform with evidence identity, not a fabricated press enclosure. No positive mesh/collision accuracy is inferred from successful parsing.

An optional `mass` has `{value,unit,source_id}`, with kg/g units and a retained source/artifact. Only then is USD `PhysicsMassAPI` authored. Unknown mass remains absent, with an explicit diagnostic. Thermal material parameters and boundary conditions remain unreported; the software supplies no material-family fallback. Both stage length and mass units are explicitly authored as metres and kilograms. Mass metadata, geometry and placement still require physical validation for an actual dynamics model.

The definition retains hashes, source ancestry, purpose and unknowns. `supersedes`, `actor` and `reason` retain a new definition revision. `status` remains `static_definition`; `physical_twin_established`, `simready_certified`, production authorization and machine writes remain false.

## Export a snapshot

`export_twin_snapshot` accepts:

```json
{"definition_id":"EXACT_TWIN_DEFINITION_ID","purpose":"research"}
```

It retains:

- actual `.usda` text produced by the installed OpenUSD library;
- a manifest with exact definition/hash, asset/prim identities, units and signal attributes;
- a static canonical scene artifact and `scene_geometry` record when actual geometry exists;
- the worker package/code identity and source-linked unknown-physics diagnostics.

Bevy renders the canonical geometry projection and exposes the original USD/manifest as retained artifacts. It does not require or claim a native USD/RTX renderer. An export with no geometry has `scene_record_id: null` and `preview_status: geometry_unreported`.

Successful USD export establishes a well-formed exchange artifact. It does not establish SimReady Foundation validation, correct collision boundaries, heat transfer, tolerances, sensor mounting or qualified physics. No SimReady validator has been invoked by this operation.

## Replay retained signals without making a connection

`replay_twin_telemetry` accepts exactly one source selection: `cycle_ids` or `artifact_ids`:

```json
{
  "definition_id": "EXACT_TWIN_DEFINITION_ID",
  "artifact_ids": ["RETAINED_OPCUA_SNAPSHOT_1", "RETAINED_OPCUA_SNAPSHOT_2"],
  "as_of": "2026-10-28T14:00:00-04:00",
  "freshness_timeout_s": 60,
  "thresholds": [
    {"signal_id": "EXACT_SIGNAL_DEFINITION_ID", "unit": "MPa", "max": 50}
  ],
  "purpose": "research"
}
```

The date/threshold are illustrative. Use an explicit historical reference time and a source-backed threshold. At most 256 strictly increasing frames, 64 bindings and 4096 frame/field samples are supported. Units, source timestamps, quality, calibration and each threshold result remain inspectable.

### Existing OPC UA snapshot artifacts

The artifact path consumes the original successful JSON snapshots produced by POLYFORGE's existing read-only gateway. The snapshots must retain exact session/interface parents; their session, work order, machine and evidence nature must agree with the frozen twin. The interface's retained source-key-to-signal mapping determines which values are bound. A raw sample with a conflicting explicit unit or semantics is rejected.

The gateway sample's OPC UA status code supplies good/uncertain/bad quality. Its actual `source_timestamp` determines age relative to the declared `as_of`; capture and server times do not substitute for it. Missing source timestamps remain `unknown`. Future, stale and regressing source timestamps remain flagged. A replay frame after `as_of`, missing timezone or out-of-order capture sequence is rejected. Replay can review completed acquisition sessions because it makes no new connection.

Numeric readings are converted to the frozen binding's unit, including absolute C/K conversion. Calibration status comes from the exact retained signal definition, never from a caller's optimistic sample flag. Source/calibration declarations remain assertions; the operation does not authenticate an instrument or recover measurement uncertainty.

### Existing manufacturing cycles

The cycle path uses retained `actuals`, exact work-order/machine scope and existing cycle outcomes. `started_at` is retained as a cycle association time. It is not invented as a sensor source timestamp, so freshness/quality remain unreported and threshold comparisons are explicitly unverified. Rejected/interrupted outcomes remain visible. A setpoint signal is not populated from a cycle's actual-value field.

This path is useful for reviewing retained process history. It does not create a new sensor trace, physical observation or live operational twin. Original cycles and gateway snapshot bytes remain unchanged.

## Time-sampled USD semantics

Replay authors numeric visualization attributes at the exact retained relative frame times. Missing/bad/uncertain/stale/future/out-of-order numeric readings use explicit USD value blocks. The raw converted source reading is also retained in a discrete `:reported_value` string sample, accompanied by source timestamp, quality, freshness, calibration and threshold status. Bad or stale source readings remain available for audit even when their numeric visualization projection is blocked.

USD stage interpolation is runtime reader policy; selecting `Held` is not serialized as a universal file constraint. External readers must select held interpolation or read exact authored samples before treating numeric attributes as recorded data. The discrete source-value strings do not acquire interpolated numbers between samples. The replay's JSON rows and original ledger/artifacts remain authoritative; interpolated visualization values cannot become new physical evidence.

The scene preview remains static geometry. Sensor temperature/pressure is not automatically converted into part deformation, a thermal field or robot movement. A separate validated model and explicit coupling would be needed for that behavior.

## What threshold testing establishes

Threshold output distinguishes `breach`/`within`, unverified comparisons, missing readings and setpoints that were not evaluated as actuals. `verified_context_breach_count` means the declared replay quality/timestamp/calibration context was complete; it is not physical authenticity, a qualified defect predictor or a maintenance disposition.

The result is `mode: recorded_replay`, `synchronization_status: not_live` and `prediction_status: no_quality_or_maintenance_model_bound`. It cannot forecast sink marks, flash, weld lines, long-term quality or component failure merely from an abnormal reading. No controller setpoint, robot path, MQTT message, OPC UA write or NIM deployment is emitted. Source restrictions propagate through definitions, snapshots and replay artifacts.
