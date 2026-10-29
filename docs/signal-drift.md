# Source-linked auxiliary signal drift

POLYFORGE can assess an explicitly selected auxiliary position channel using
EWMA and two-sided standardized CUSUM charts. This is advisory numerical
evidence over an original retained recording. The assessment does not establish
machine health, process capability, a qualified material, maintenance needs or
permission to control equipment.

The original OEM press controller remains the process controller. LinuxCNC,
Machinekit and ROS exports are data formats; this module installs none of their
runtimes and binds no robot motion or collision model. All retrofit authority
flags remain false.

## Frozen declaration

`signal_drift_plan` accepts these fields and an optional `purpose`, currently
restricted to `research`:

```json
{
  "name": "Auxiliary fixture X drift",
  "retrofit_plan_id": "retrofit_plan:<retained-id>",
  "stream": "fixture",
  "channel_id": "fixture_x",
  "unit": "mm",
  "baseline": {
    "target": 0,
    "sigma": 1,
    "basis": "source_declared_phase_ii",
    "context": "Declared reference population and operating conditions",
    "source_ids": ["source:<retained-baseline-declaration>"]
  },
  "chart": {"lambda": 0.2, "l_factor": 3, "k": 0.5, "h": 4},
  "min_segment_samples": 2,
  "source_ids": ["source:<retained-method-declaration>"]
}
```

The channel and its canonical unit must match the exact frozen retrofit stream:
millimetres for a declared prismatic channel, radians for an angular channel.
Existing source-unit conversion occurs in the original auxiliary parser.

The center and spread are source declarations. The assessment never estimates,
autotunes or fits them to the samples being evaluated. Either value may be
explicitly `null`; it remains unknown and blocks kernel execution. The source
context and rights are retained, without claiming physical validation or source
authentication.

The accepted numeric domains are:

| Parameter | Domain |
|---|---|
| `target` | Finite, absolute value at most `1e12`, or `null` |
| `sigma` | Finite `1e-12` through `1e12`, or `null` |
| `lambda` | Finite `1e-6` through `1` |
| `l_factor`, `h` | Finite, greater than zero and at most `100` |
| `k` | Finite `0` through `100` |
| `min_segment_samples` | Integer `2` through `64` |

Boolean values are not numeric parameters. Unknown fields, empty baseline
context, missing source IDs, a different channel/unit, and incompatible explicit
machine/source context are rejected. The plan freezes source and retrofit
hashes, the exact stream/channel/health policy, and primary/auxiliary machine
identities. Changing a declaration requires a new plan.

## Original data and contiguous segments

`assess_signal_drift` accepts exactly `plan_id`, `recording_id`, `as_of`, and
optional `purpose`. Here `plan_id` identifies a `signal_drift_plan`;
`retrofit_plan_id` is retained separately in the result.

Before analysis, the host checks rights and exact plan/stream identity. It then
replays the original auxiliary artifact and checks the normalized artifact
against those original bytes. It runs `analyze_recording` with the frozen health
policy and the supplied timezone-aware review timestamp.

Every original source index and selected-channel value, raw value, declared
unit, quality, source timestamp, capture timestamp and raw sample remains in the
selection artifact. The original index is one-based because the existing
auxiliary parser numbers original source samples from one.

Missing values, bad or unknown exporter quality, unavailable source clocks,
non-wall ROS clocks, future/stale timestamps, out-of-order source/capture
timestamps, duplicate source timestamps and values outside the kernel domain
cannot enter a chart. Both source freshness and capture freshness must be known.
Receipt time never substitutes for source time. Unknown freshness or gap policy
also remains unresolved.

Ordering checks retain the prior admissible timestamp high water. A backwards
frame cannot make a previously seen source timestamp eligible again. Rejected
future timestamps do not advance that high water or invalidate every later
valid timestamp. Equal
capture timestamps remain possible for a batch export; source timestamps must
advance independently.

Invalid samples end the active segment. A source-gap breach ends the segment;
an otherwise valid sample after the gap can start a new segment. Chart state
resets independently for every segment. Short segments remain visible and
unresolved. Samples are never sorted, interpolated, imputed, averaged across an
invalid frame or silently discarded.

Known position-range or slew breaches remain in the exact health context. They
do not turn good numeric values into unknowns and do not exclude those values
from drift analysis. Unrelated channel quality/limit unknowns do not contaminate
the selected channel. A drift assessment's status describes its selected chart
evidence, not the entire health report.

The host sends at most 64 qualifying segments and 1,024 values to the numerical
kernel. The current original-recording parser already limits a recording to 256
frames. If the qualifying-segment budget is exceeded, all original segments
remain retained and the result is unresolved; no subset is silently selected.

## Numerical worker

The in-house Rust binary is `polyforge-signal-worker`. The default checkout path
is `runner/target/debug/polyforge-signal-worker`; an operator can configure an
explicit binary through `POLYFORGE_SIGNAL_WORKER`. No plan or operation field can
select an executable, shell command, argument, filesystem path or code.

The host sends one bounded JSON request on standard input and reads one bounded
response. It uses no shell or arguments. Execution is limited to ten seconds;
response bytes are limited to one MiB and retained binary bytes to 32 MiB.
Absent, failing, oversized or invalid workers produce retained unresolved
evidence. Python does not silently calculate a replacement result.

The exact worker contracts are:

```json
{
  "schema": "polyforge.signal_analysis_request/0.1",
  "policy": {"target": 0, "sigma": 1, "lambda": 0.2, "l_factor": 3, "k": 0.5, "h": 4},
  "segments": [{"id": 0, "indices": [1, 2], "values": [0, 0]}]
}
```

```json
{
  "schema": "polyforge.signal_analysis_result/0.1",
  "sample_count": 2,
  "segments": [{"id": 0, "rows": [
    {"index": 1, "segment_id": 0, "sample_ordinal": 0,
     "ewma": 0, "lcl": -0.6, "ucl": 0.6, "ewma_signal": false,
     "cusum_upper": 0, "cusum_lower": 0, "cusum_signal": false},
    {"index": 2, "segment_id": 0, "sample_ordinal": 1,
     "ewma": 0, "lcl": -0.7683749084919419, "ucl": 0.7683749084919419,
     "ewma_signal": false, "cusum_upper": 0, "cusum_lower": 0, "cusum_signal": false}
  ]}],
  "algorithm_revision": "polyforge.ewma_cusum/0.1",
  "kernel_source_sha256": "203a954a678818e9876c85f6e5767891fdbd4530bf6b5173372de7359705caf4",
  "computational_only": true
}
```

Each actual result row contains `index`, `segment_id`, zero-based
`sample_ordinal`, `ewma`, `lcl`, `ucl`, `ewma_signal`, `cusum_upper`,
`cusum_lower`, and `cusum_signal`. Segments reset ordinal zero and all chart
state. The host validates exact row counts, ordering, schema, source identity,
types, finite values and signal flags.

For a source-declared target `mu` and spread `sigma`, each segment starts with
`z0 = mu` and `C+ = C- = 0`. With ordinal `j` starting at zero:

```text
z = lambda * x + (1 - lambda) * previous_z
width = L * sigma * sqrt(lambda / (2 - lambda) * (1 - (1-lambda) ** (2*(j+1))))
limits = mu +/- width
d = (x - mu) / sigma
C+ = max(0, previous_C+ + d - k)
C- = max(0, previous_C- - d - k)
```

EWMA signals strictly outside the finite-sample limits; CUSUM signals only when
either accumulator is strictly greater than `h`. These are chart limits, not
part specification limits or process-capability indices. The Rust kernel uses
a fused EWMA update and stable `log1p`/`expm1` variance evaluation; a positive
width that underflows to zero is a numerical-domain failure, not a passing chart.

The host independently verifies the arithmetic, including an exact fused
multiply-add equivalent when Python lacks `math.fma`. Small platform differences
in derived floating values have a bounded tolerance; original indices and
Boolean signals must match exactly.

## Retention and replay

An assessment retains:

- Exact original and normalized recording IDs/hashes, plan/source/machine
  identities, baseline, chart settings, review time and frozen health-policy hash.
- Full replayed health and selected-sample/segment artifacts, including every
  exclusion, reset, insufficient segment and contextual health check.
- Exact request/result bytes when a worker was invoked, an identity manifest
  with the pinned source digest and algorithm revision, and the actual binary
  bytes/hash when available.
- Chart rows, per-sample signal checks, evaluated/excluded/insufficient counts,
  limitations and all false control/qualification authority flags.

`SignalDrift.replay(record_or_id, purpose='research')` reproduces the source
context, selection and summary. It checks retained artifact identities and
independently verifies result arithmetic. It does not rerun a current binary or
read a Rust checkout. A normal installed Python wheel can therefore assess with
an explicit configured worker and replay its retained evidence later. A digest
establishes byte identity; it does not authenticate a device or certify a binary.

`threshold_breach` means at least one selected chart row signals drift. Known
drift remains visible beside exclusions or insufficient segments.
`unresolved` means no known drift and at least one unresolved input, segment or
worker condition. `within_declared_limits` means the evaluated chart has no
signals and no unresolved chart conditions. It never grants production,
procurement, machine-write or physical-execution authority.

The existing retrofit exception workflow may consume replayed assessments and
assign cases to internal operator roles. This creates retained review records,
without notifications, messages or equipment actions.

## Focused verification

Run `python -m unittest discover -s tests -p test_signal_drift.py -v`.
Source-only tests cover hand-calculated limits/CUSUM boundaries, small-lambda
variance, masking, gaps, clocks, baseline bounds and forged outputs. Actual
binary tests run when the configured/default worker exists and otherwise skip;
the Rust-enabled build job should build the worker first. Actual integrations
check known drift, exact retained binary identity, independent reset segments,
unrelated-channel unknowns, replay without a checkout, and rejection of forged
passing summaries or numerical result artifacts.
