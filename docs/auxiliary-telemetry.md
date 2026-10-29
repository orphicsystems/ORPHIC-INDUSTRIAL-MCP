# Retained auxiliary telemetry

POLYFORGE parses explicit exported status from auxiliary LinuxCNC, Machinekit
and ROS 2 JointState sources. It preserves the original samples, position units,
quality and source clocks, then produces bounded descriptive checks for the OS's
exception-review layer. These adapters do not install a controller/ROS runtime,
read a live endpoint, send motion, or replace a primary machine controller.

The implementation is [auxiliary_samples.py](../polyforge/auxiliary_samples.py).
It uses the standard Python library. The owning OS service handles permitted
uses, exact machine/profile/source-artifact binding, retained records and role
assignments; the pure functions do not create a separate ledger or job owner.

## Channel and recording contracts

`validate_channels(channels)` accepts 1–64 distinct channel/source-name mappings.
Every channel has exactly these fields:

```json
{
  "channel_id": "fixture_x",
  "source_name": "X",
  "joint_type": "prismatic",
  "source_unit": "inch",
  "unit": "mm"
}
```

`prismatic` sources use `mm`, `m` or `inch`, with canonical `mm`. `revolute` and
`continuous` sources use `rad` or `deg`, with canonical `rad`. Joint meaning and
source units are explicit declarations; neither an axis name nor a mechanical
machine model establishes them.

`parse_recording(content, format, channels)` accepts 1 byte–1 MiB of UTF-8 JSON.
The exact envelope is:

```json
{
  "schema": "polyforge.auxiliary_recording/0.1",
  "format": "linuxcnc_status",
  "clock_domain": "system_time",
  "samples": [
    {
      "captured_at": "2026-10-28T16:00:00Z",
      "source_timestamp": "2026-10-28T16:00:00Z",
      "positions": {"X": 0.1},
      "quality": {"X": "good"}
    },
    {
      "captured_at": "2026-10-28T16:00:01Z",
      "source_timestamp": null,
      "positions": {"X": null},
      "quality": {}
    }
  ]
}
```

This is a declared exported-status schema. It does not claim that a LinuxCNC or
Machinekit native API has been polled in this cloud environment. The
`machinekit_status` format uses the same explicit sample fields. At most 256
original samples and 64 named position/quality entries per sample are accepted.
The parser rejects unknown fields, duplicate JSON keys, unsafe/nonfinite numeric
data, booleans as positions, malformed timestamps and unsupported formats.

Missing source timestamps remain null. A missing quality entry becomes
`unknown`, rather than `good`. Quality values are exactly `good`, `bad` or
`unknown`. Every reported/raw value remains available; the normalized value
used for checks is null when quality is not explicitly good or the position is
missing. Source declarations are not instrument authentication or calibration.

The returned `polyforge.auxiliary_samples/0.1` object includes original decoded
recording/sample objects, normalized frames and channels, exact epoch-nanosecond
source/capture coordinates where provided, and explicit unbound-runtime flags.
`recording_sha256` hashes the canonical decoded source object; it is not a hash
of the original file's whitespace or byte encoding. The parent OS separately
retains the original artifact bytes and their SHA256.

## ROS 2 JointState exports

`ros2_joint_state` samples have exactly `captured_at`, `quality` and `message`:

```json
{
  "captured_at": "2026-10-28T16:00:03Z",
  "quality": {"slide_joint": "good"},
  "message": {
    "header": {
      "stamp": {"sec": 1, "nanosec": 500000000},
      "frame_id": "auxiliary_base"
    },
    "name": ["slide_joint"],
    "position": [0.003],
    "velocity": [],
    "effort": []
  }
}
```

The envelope still declares its `schema`, `format`, `clock_domain` and samples.
For this example the channel's `source_name` is `slide_joint`, `joint_type` is
`prismatic`, `source_unit` is `m`, and canonical `unit` is `mm`; the known position
therefore becomes 3 mm. Angular joints explicitly use source radians. These unit
rules require the correct joint type from the source model; JointState names do
not provide a URDF or infer joint meaning.

Every frame is joined by its current `name` array, so reordered names cannot
reorder mapped channels. Extra joints remain listed in the retained sample and
unmapped-name metadata. Position, velocity and effort arrays must be empty or
match the name count. An empty position array leaves positions unknown.
Names cannot duplicate, source seconds must be int32, and nanoseconds must be
integers in 0–999,999,999. Source stamp fields are preserved without conversion
to a capture timestamp. Declared ROS time, including simulation time, cannot be
treated as wall-clock freshness.

No `rclpy`, ROS-Industrial driver, motion planner, robot model or hardware
connection is bound by parsing this exported message format. The quality map is
additional exporter metadata; standard JointState itself does not supply a good
quality certificate.

## Frozen checks and descriptive statistics

`validate_policy(policy, channels)` freezes exactly the selected channel IDs:

```json
{
  "freshness_s": 10,
  "max_sample_gap_s": 2,
  "limits": {
    "fixture_x": {"min": -10, "max": 10, "max_abs_slew_per_s": 5}
  }
}
```

Each position/slew limit and either time bound may be null to preserve an
unknown. Missing or reversed declarations are rejected; null is not an
unlimited passing bound. Known time bounds are positive and at most one day.
Position bounds use the canonical channel units. The absolute slew bound uses
canonical position units per **declared source-clock second**.

`analyze_recording(recording, policy, as_of)` requires an explicit timezone-aware
ISO `as_of`. It replays normalized values from the original decoded recording
and rejects independently altered frames. Analysis retains all checks and
reason codes, per-channel counts, mean, root mean square, minimum/maximum and
maximum absolute adjacent-source-time slew. The RMS is the ordinary RMS of
retained position values, not a vibration severity or condition-monitoring
model. Statistics include only known explicitly good samples; quality-excluded
values remain in the source record.

Slew uses only adjacent original samples with known good positions, positive
source-time intervals and a satisfied declared maximum gap. It never sorts,
interpolates, bridges a bad/missing middle sample or skips a long gap. Duplicate
or out-of-order source times remain explicit unresolved checks. Out-of-order
capture times also remain visible. Fractional ISO timestamps preserve up to
nine digits, and ROS seconds/nanoseconds remain exact integer coordinates.

The clock domains are `system_time`, `ros_time` and `unknown`:

- `system_time` permits declared source age to be compared with `as_of`; stale,
  future or source-after-capture timestamps remain unresolved. The declaration
  does not prove clock synchronization or authenticate the machine.
- `ros_time` and `unknown` retain receive age from capture timestamps while
  source freshness stays unresolved. Relative source-time gaps/slew may still
  be described under their declared clock basis.
- Missing source time cannot be repaired using capture time. A recently
  delivered old sample stays old, and a fresh receive timestamp does not make
  unknown source freshness pass.

The analysis status is `threshold_breach` when any eligible observed position or
slew breaches a known bound; otherwise any missing quality, unknown clock,
unknown bound, invalid interval or missing signal leaves `unresolved`. Only a
complete declared window can return `within_declared_limits`. A known breach
is retained alongside unrelated unknowns, rather than lost in an average.
Historical breaches are observations about this recording, not a live stop or
current controller-state claim.

The parent exception layer can route retained reason codes to declared operator
roles. This module does not contact a person, assign real personnel, reserve
machine time or initiate a machine action. Every result keeps
`controller_runtime_bound`, `source_authenticity_established`,
`predictive_maintenance_established`, `machine_write_enabled`,
`physical_execution_authorized` and `production_authorized` false.

## Verification

`tests/test_auxiliary_samples.py` covers independent unit and RMS/slew oracles,
explicit good/bad/unknown quality, missing values, clock-domain distinctions,
exact nanosecond intervals, stale/future/out-of-order timestamps, gaps without
interpolation, policy unknowns, ROS name reordering/array contracts, and altered
normalized-record rejection. It uses only retained synthetic exports, without
claiming a live LinuxCNC, Machinekit or ROS runtime.
