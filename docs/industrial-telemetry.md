# Optional local Rust software diagnostics

The `polyforge-core` CLI can emit actual OpenTelemetry SDK spans to an explicitly
selected local JSONL file. The spans describe software calls, durations and fixed
outcome codes. The existing API, ledger and returned scientific/manufacturing
decisions remain authoritative. No remote exporter or collector is configured.

## Selected SDK and build

The optional Cargo feature is `diagnostics`; existing default features remain
unchanged. Its only direct additions are exact trace-only dependencies with
`default-features: false`:

| Released crate | Selected version | crates.io archive SHA256 |
| --- | --- | --- |
| `opentelemetry` | `0.32.0` | `b0142c63252a9e054e68a4c61a5778f7b14f576274d593f8ce883d191a099682` |
| `opentelemetry_sdk` | `0.32.1` | `9b59f80e1ac4d5ff7a2db8fb6c80badb7f0f3f858211fba08dd9aaec750894f9` |

Release metadata reported both versions non-yanked, Apache-2.0, with Rust 1.75
as their minimum. The downloaded release archives matched those checksums, which
are also retained by Cargo.lock. The existing Rust 1.91 toolchain runs this path.
The uploaded RND archive supplied the implementation reference; it was not
executed or treated as an authenticated release build.

From the activated checkout:

```sh
source scripts/env.sh
cargo build --manifest-path runner/Cargo.toml --locked --offline \
  --features diagnostics --bin polyforge-core
runner/target/debug/polyforge-core --diagnostics-file /tmp/polyforge-software.jsonl \
  run-program --program-id PROGRAM_ID --request-key RESEARCH_RUN --timeout-s 120
```

The setup/build profile can select `diagnostics` alongside `desktop` for the
prepared runner. A binary compiled without this feature rejects an explicitly
selected `--diagnostics-file` before any authoritative operation, with
`diagnostics_not_compiled`. Omitting the flag initializes no SDK provider and
creates no diagnostic file.

No `opentelemetry-otlp`, stdout exporter, new HTTP client/runtime or collector is
selected. The existing reqwest 0.12 backend transport remains in use for ordinary
authorized core operations. Selecting diagnostics adds no network request.

## What gets recorded

The boundary wraps CLI `run-program`, `ingest-edge`, `assess-gate`, and each
fixed stdio request. A recognized stdio tool uses its fixed operation name;
malformed or unknown tools use `stdio_request`. This is a CLI wrapper, not an
automatic instrumentation claim for every Python worker, Bevy frame or library
consumer of `CoreClient`.

Each completed span retains:

- Schema `polyforge.software_diagnostic/0.1` and
  `authoritative_evidence: false`.
- One fixed operation name; `success`, `held` or `error`; and a fixed allowlisted
  error code, with an unknown code reduced to `operation_failed`.
- SDK-generated root trace/span identifiers. `correlation_id` equals the trace
  ID and is generated independently of caller request, record or customer IDs.
- Local wall-clock start/end Unix nanoseconds and separately measured process
  monotonic elapsed nanoseconds. These are software clocks, not machine-source
  timestamps or clock-synchronization evidence.
- Explicit service name/version, SDK language/name/version, instrumentation
  scope and API/SDK versions.

Request IDs, record/run IDs, formulation parameters, measured values, paths,
URLs, credentials, server bodies and error descriptions are not copied into
spans. Error codes and operation/status values have fixed vocabularies. No raw
request or result serialization is used as a span attribute.

The implementation constructs a private `SdkTracerProvider`, actual SDK tracer
and `SimpleSpanProcessor` with a custom `SpanExporter`. It uses an empty explicit
resource builder, explicit sampler/attribute limits and a new root context per
call. It installs no global provider, propagator or environment-selected
exporter. `OTEL_RESOURCE_ATTRIBUTES`, `OTEL_SERVICE_NAME`, exporter endpoints and
sampler settings do not supply resource data, destinations or sampling policy
for this private path.

Spans end through the SDK and are exported synchronously to the local sink.
There is no background network worker, retry queue or delayed collector flush.
The command's normal JSON response and stdio framing stay on stdout unchanged.
Diagnostic warnings use stderr and contain fixed codes rather than source data.

## Append bounds and failure behavior

The selected file must be regular. Symlink files and symlink path components,
parent traversal components and non-regular targets are rejected. New files are
created exclusively; on Unix their creation mode is 0600. Existing files are
opened in append mode, with no truncation or permission change. Existing content
must be complete diagnostic JSONL rather than unrelated or partially written
data.

Each append takes a nonblocking file lock, checks the selected path/open file
identity again, validates the existing bounded log and enforces all limits:

| Bound | Limit |
| --- | --- |
| Complete file | 1 MiB |
| Complete records | 1,024 |
| One encoded record, including newline | 2,048 bytes |

The limits include earlier records from previous processes. A busy, full,
renamed, malformed or unwritable sink produces a fixed stderr diagnostic and
does not change a successful authoritative result or a held decision. There is
no automatic rotation, deletion, repair, overwrite or truncation. A partial
filesystem write can leave an incomplete final line; later appends reject it
rather than repairing source bytes. Choose a new explicit file for a fresh log.

These checks protect the local diagnostic stream; they do not make filesystem
I/O deterministic real-time control. File locking coordinates cooperating
writers, and ordinary filesystem availability remains an operating assumption.
No machine acquisition, recipe write, physical test or customer validation is
established by a successfully exported span.

## Verification scope

`runner/tests/telemetry.rs` exercises actual SDK-exported spans and generated
correlation, explicit resource identity, environment exclusion, all command
classes, unchanged JSON stdout, no file by default, append preservation, bounds,
busy/malformed sinks, symlinks/special files and changed path identities. Local
software API fixtures verify that sink failure preserves a successful core gate
result. A separate feature-disabled check verifies explicit rejection before an
operation. These are software integration checks, not a physical or customer
pilot.

[The retrofit guide](retrofit.md) describes source clocks and operator review.
[The stack selection](retrofit-stack.md) separates optional diagnostics, graph
projections and proof research from authoritative material/process evidence.
