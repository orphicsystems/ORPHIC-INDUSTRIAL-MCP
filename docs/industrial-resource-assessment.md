# Industrial Rust source assessment

Audit and compatible implementation, 28 October 2026 (America/Toronto).
Machine timestamps in the detailed reports use UTC.

The immediate value for POLYFORGE is original signal evidence, reproducible
statistical drift checks and diagnosable software orchestration. These extend
the materials-to-process evidence loop. They do not require replacing the OEM
press controller, the existing authoritative ledger, or the scientific workers.

Twelve uploads represent eleven named source projects. Eleven transfers were
accessible, including two byte-identical Manifold uploads: **ten unique ZIPs,
4,616 member hashes, one stored symlink reference**. The Succinct ZIP exceeded
the transfer tool's 32 MiB limit and was not present in the supplied workspace
folders; it remains uninspected. No upstream lookalike was substituted.

Archive contents were read as source data. No archive instructions, build
scripts, control runtimes or training labels were executed/imported. Exact ZIP
and cited member hashes, source paths, line references and findings are retained
in [I/O and analytics](examples/industrial-audit-io.json),
[control and protocol](examples/industrial-audit-control.json), and
[observability, graph and proof](examples/industrial-audit-evidence.json).
Those are static-audit snapshots; their original inventory limits and proposed
choices precede the implementation described below.

| Supplied project | Fit and source finding | Decision for this increment |
| --- | --- | --- |
| u-analytics | MIT Rust statistical methods. Nonfinite values can retain chart state without a signal; individual moving-range updates refit limits. Neither behavior supplies POLYFORGE's quality semantics. | Implemented independent standard EWMA/CUSUM formulas in a bounded Rust worker, with frozen baseline, explicit quality/clock masking and segmented state. No crate or source-code copying. |
| OpenTelemetry-Rust-RND | Apache-2.0 observability API/SDK. Sampling and bounded buffers can drop diagnostics; spans are not a durable process ledger. | Integrated exact released API 0.32.0 / SDK 0.32.1 under optional `diagnostics`, with private actual SDK spans and a local bounded sink. Uploaded source remains reference provenance, not the installed release. |
| rust-industrial-io | MIT Rust wrapper around native libiio, aimed at Linux IIO sensors. Examples can configure triggers, rates and attributes. It is not a PLC/Modbus adapter. | Reference for a future read-only, device-specific sensor adapter. Bind an actual IIO device/channel/unit/clock map before installing native support. Existing read-only gateway remains selected. |
| msr | MIT/Apache-2.0 experimental measurement/control workspace. Package 0.3.7 carries internal 0.3.6 pins; its Modbus example is a counter/log fixture. | Keep as measurement vocabulary/reference. It does not replace the tested POLYFORGE Modbus transport or ledger. |
| OxiCtl | Apache-2.0 control/monitoring source. RangeMonitor NaN comparison can pass and RateMonitor accepts nonpositive intervals; its first-order thermal Euler model is not a moulding solver. | Retain source evidence, use POLYFORGE's existing explicit unknown/time handling and physics workers. No control runtime installed. |
| IronPLC | MIT IEC 61131 compiler and runtime, with an offline parse/semantic-diagnostic entry point. | Best next optional tool for offline Structured Text source diagnostics. Runtime execution and replacement of the OEM controller are outside the selected addition. |
| iec60870-5 | Supplied Bohemia Automation licence requires purchase for commercial/production use. Source timestamp handling also needs repair: CP24 invalid bit is masked before testing and local host time participates in construction. | Reference only. No commercial runtime adoption or inferred licence grant. |
| tpt-protocol | MIT/Apache-2.0 telemetry protocol suite; **TPT here is not Precision Time Protocol**. Supplied daemon transport is simulation; Modbus request quantity can be normalized as a Good sample at timestamp zero. Short MBAP frames also need validation. | Retain vocabulary/codec findings. Do not adopt its normalizer or claim clock synchronization/live transport. |
| Rust-Manifold-Graph-Engine-RND | AGPL-3.0-or-later typed contracts and fixtures, not a graph database/runtime. Synthetic/Live/Replay expresses origin mode rather than good/bad/unknown sensor quality. | Retain reference contract mapping; use the existing ledger's exact identity and lineage projections. Both uploads resolve to one ZIP identity. No AGPL dependency copied in. |
| Nexus-zKVM | BSL 1.1 restricted production grant, change date 2029-02-10. Source marks the system experimental. Proof verification binds declared computation/public inputs; it does not establish physical truth. | Defer proof runtime. Exact retained input/result/binary hashes and independent replay address the current internal review requirement. |
| Succinct-Labs-zkVM-RISC-V | Bytes unavailable through the transfer tool; filename alone establishes neither implementation nor licence. | Uninspected, no adoption decision inferred. |

The new explicit `workspace_reference` inventory profile handles these larger
workspaces within 16 MiB ZIP, 32 MiB expanded, 8 MiB member, 4,096 file and 8,192
entry bounds. Symlink bytes are hashed as a separate entry type and never
followed. The earlier default profile retains its 512-file limit and link
rejection. Source paths cannot be extracted or executed through this operation.

The connected implementation uses an independent phase-II baseline for one
explicit channel. Missing/unknown-quality values and unusable clocks remain
visible; gaps reset the chart instead of joining unrelated samples. Known drift
and unresolved data each reach internal exception review, even when both occur
in one assessment. A retained successful result includes original recordings,
selection, request, exact worker binary/identity and numerical output. Replay
rechecks arithmetic and original context without executing a binary.

For the firm, this provides a reusable pattern for instrumented trials: first
bind the physical sensor and baseline to the exact machine/material/process
context, then review changes against that declared reference. The current
implemented channel contract is auxiliary position in mm/rad; pressure,
temperature and material property charts require their own typed units and
evidence bindings. Chart alarms do not qualify an outdoor resin or seal.

Local SDK spans help diagnose execution and failures without copying recipes,
sample values, record IDs or source payloads into diagnostic logs. They remain
separate from the authoritative ledger. There is no remote collector or new
external communication requirement.

The next compatible additions should follow actual demand: an identified IIO
sensor adapter, or offline IronPLC source checking. Graph engines and proof
runtimes add little to the current pilot until a concrete query workload or
external proof consumer exists. The existing materials, tooling, lab-evidence
and procurement gates continue to own the development-to-production decision.

See [the connected platform guide](industrial-platform.md),
[signal contracts](signal-drift.md), [SDK diagnostics](industrial-telemetry.md)
and [verification evidence](verification.md).
