# Industrial source and signal workflow

POLYFORGE connects the supplied industrial-source assessment to the existing
materials, retrofit and evidence system through ten stages/twenty workflow
nodes. Scientific and commercial records stay under the current Python domain
service and SQLite ledger; Rust supplies the numerical worker and validated API
boundary. Bevy and the browser show the same retained program results.

From the checkout:

```sh
bash scripts/setup-runner.sh --desktop
source scripts/env.sh
polyforge industrial-demo
runner/target/debug/polyforge-core \
  --diagnostics-file /tmp/polyforge-industrial-diagnostics.jsonl \
  run-program --program-id PROGRAM_ID --request-key INDUSTRIAL_REVIEW --timeout-s 120
```

Use the program ID returned by `industrial-demo`; the backend must be running
as described in the README. The setup profile builds all binaries with optional
`diagnostics` and `desktop`. `POLYFORGE_SIGNAL_WORKER` selects the absolute
worker path; `scripts/env.sh` supplies the checkout binary. Normal wheel
installations can select that path explicitly. No sixth Python environment,
external collector or machine credential is needed.

Preparation reuses the exact ten source ZIPs already retained in the ledger, or
reads hash-matched `<sha>.zip` files from
`/workspace/.cache/polyforge-industrial-inputs` (override:
`POLYFORGE_INDUSTRIAL_SOURCE_DIR`). `POST /api/industrial/demo` can instead take
`{"archive_artifact_ids":[ten distinct existing research-permitted ZIP IDs]}`.
It seeds and compiles; it does not start hardware. A subsequent preparation is
idempotent, preserves earlier program/evidence histories and rejects a different
source list for the same seeded example.

| Stage | Retained outcome |
| --- | --- |
| Plan | Exact primary/auxiliary machines, original OEM controller policy and equipment-binding hold |
| Fixture ingest | Original recorded source clocks, values, quality and normalized position units |
| Fixture health | Declared absolute limits, source gap and missing-value evidence |
| ROS ingest | Original JointState bytes and explicit ROS-relative clock |
| ROS health | Unknown wall-clock freshness preserved |
| Fixture drift | Actual Rust EWMA/CUSUM calculation over contiguous eligible segments |
| ROS drift | No invented wall-clock mapping; unresolved assessment |
| Exceptions | Ordered health and chart inputs, known drift plus unresolved samples, internal roles |
| Packet | Exact assessments, original evidence and all ten nonexecuting source inventories |
| Export | Portable internal research evidence package |

The fixture is intentionally synthetic. Its fixed center is zero and sigma is
one millimetre; eight of ten values enter the worker, one null remains excluded
and a final single-sample segment remains insufficient. The intended outcome
contains two signalled samples, a gap and unknown evidence together. ROS samples
remain unresolved. Successful computation does not clear equipment binding,
maintenance, material qualification, procurement or production release.

`GET /api/signal-drift` exposes plans and results. Register
`signal_drift_plan`, then call `assess_signal_drift` with exact `plan_id`,
`recording_id` and timezone-aware `as_of`. The operation is available through the
ordinary HTTP/jobs/agent registry. Its source, numerical bounds and immutable
replay contract are in [signal-drift.md](signal-drift.md).

`route_retrofit_exceptions` optionally accepts `signal_assessment_ids` (up to
eight distinct monitor plans) in addition to the existing health inputs. Each
assessment must match the exact retrofit plan and review time. Known drift and
unresolved source checks are routed independently. The review packet supports
up to sixteen source audits. All existing callers that omit drift inputs retain
their earlier behavior.

Rust `run-program` includes signal assessments in `gate_decisions`, separately
from computational success. Bevy Programs and the browser Computational programs
view display the workflow and exact result inspectors. To include all sibling
acceptance checks in a portable package, export the completed run's
`latest_event_id`, or use **Export run evidence** in the browser.

Optional diagnostics use actual OpenTelemetry SDK spans in a private local
JSONL sink. Stdout remains the CLI/stdio JSON protocol. A missing/failed sink
reports a fixed stderr diagnostic without changing the authoritative operation.
The trace contains fixed operation/status codes and generated correlation IDs,
not input/result payloads. See [industrial-telemetry.md](industrial-telemetry.md).

`scripts/check-platform.sh` builds the actual Rust worker before Python
integration tests. The selected checks include `test_workspace_sources.py`,
`test_signal_drift.py`, `test_signal_drift_review.py`,
`test_industrial_program.py`, Rust signal/telemetry suites, and
`PYTHONPATH=. python tests/industrial_browser.py` with base Python/Playwright.
The [source assessment](industrial-resource-assessment.md) distinguishes the
compatible additions from unselected control, graph and proof runtimes.
