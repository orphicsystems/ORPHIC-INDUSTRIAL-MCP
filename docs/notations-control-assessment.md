# Notations Control Protocol: adoption for POLYFORGE

The useful contribution is a measurement and uncertainty layer inside the existing
materials-to-part evidence loop. POLYFORGE now independently implements full joint
covariance propagation, affine calibration, paired residual comparison, separate
conformance and recomputation of retained results. Its ledger, scientific workers,
job queue and Bevy client remain the owners of their existing responsibilities.

## Source and review coverage

The supplied `Notations-Control-Protocol-main (1).zip` exceeded the transfer tool's
32 MiB limit and was absent from the supplied workspace folders. The accessible
`orphicsystems/Notations-Control-Protocol` repository was pinned at
**861e29fa8f78e3f953991ca7f5f62790a3088df7**. Its package metadata names the
`notationsystems` repository. The upload and this pinned tree have **unconfirmed
byte identity**; the review does not claim to have read the inaccessible ZIP.

All **5,425 tracked files**, totaling **125,432,369 bytes**, were read, individually
hashed and structurally reviewed. The tree contains **2,009,716 text lines**,
including large retained datasets, vendored dependencies and historical bundles.
Every file has an assigned report and explicit coverage level in the
[coverage index](examples/ncp-audit/coverage.json). The
[complete structural inventory](examples/ncp-audit/audit-all-files.json) includes
Python AST, strict JSON and TOML checks, licence-notice locations and review
markers. Fifteen vendored TypeScript configuration files use JSON with comments;
their strict-JSON diagnostics are format differences, not established defects.

This is complete **file inventory and structural coverage**, with deeper semantic
review of cited algorithms, contracts and integration boundaries. It is not a
claim of exhaustive manual correctness review of every line or execution of the
upstream test suite. Binary and nested-archive hashes establish identity, not
runtime behavior. Source `AGENTS`, scripts, workflows and other instructions were
treated as data. Only six reviewed MIT metrology modules were executed, offline,
to reproduce two specific findings; no upstream package was installed.

The detailed reports contain **42 findings and adoption boundaries**, with exact
source paths, line references and hashes:

- [Core, polymer and numerical contracts](examples/ncp-audit/audit-core.md): 1,651 files.
- [Measurement, inference and scientific instruments](examples/ncp-audit/audit-instruments.md): 825 files.
- [Embedded applications, runtimes and historical bundles](examples/ncp-audit/audit-embedded.md): 1,977 files.
- [Operations, documentation, CI and deployment](examples/ncp-audit/audit-operations.md): 972 files.

## What to adopt

| Source contribution | Firm use case | Decision |
| --- | --- | --- |
| Full ordered covariance and signed uncertainty budgets | Shared calibration across repeated dimensions, pressure readings and external-lab measurements | Implemented in the existing OS; no assumed independence or precision gain from repeats |
| Declared affine calibration with coefficient uncertainty | Convert a recorded indication using a supplied calibration law and correlated raw/gain/offset uncertainty | Implemented for `y = gain × raw + offset`; first-order uncertainty is explicit |
| Correlated observed/predicted residuals | Compare a declared process or dimension prediction with a scoped reference | Implemented with full joint covariance; no automatic model validation or hypothesis-test claim |
| Three-way conformance | Preserve inside, outside and unresolved outcomes for conditioned parts and process evidence | Implemented with exact interval endpoint comparisons, separate from calculation success |
| Distinct input, result and verification identities | Reopen evidence and audit calculations without overwriting earlier attempts | Implemented through the existing ledger and exact original-artifact recomputation |
| Installed-artifact and native-view verification | Confirm that agents and operators use the same tested code and records | Applied through POLYFORGE's existing package, API, Rust and Bevy checks |
| Causal windows and temporal covariance | Average or filter real pressure/temperature traces while retaining source support and shared uncertainty | Later addition after a specific instrument, clock map and filtering requirement are bound |
| Local sensitivity, observability and sensor design | Decide which mould or process sensors reduce an identified uncertainty | Later pilot work requiring a supplied, validated model and actual noise assumptions |
| State estimation and cooling/water balance | Monitor an instrumented cooling circuit or thermal process | Defer runtime integration until the physical model and acquisition evidence exist |

For the outdoor housing/seal pilot, bind the exact material, grade, formulation,
lot, machine, work order, specimen and conditioning/ageing state before using
these calculations. Shared laboratory or gauge calibration should enter as
explicit covariance. Hot ejection dimensions and conditioned dimensions are
different reference states. A numerically valid result cannot qualify an outdoor
resin, an IP-rated seal or a residual machine.

## What not to import wholesale

The root NCP package declares **AGPL-3.0-or-later**. Nested projects have their own
MIT, MPL-2.0, Apache-2.0, GPL and AGPL declarations. The review retains these
component boundaries; it does not assume one licence covers all nested files.
The delivered numerical code is an independent implementation of standard
mathematics and POLYFORGE-specific evidence contracts. No upstream code or package
was copied, linked or added as a dependency.

The Frame Mapper subtree is principally a freight/commodity web application, not
a scientific coordinate-transform engine. The BIM engine has building-specific
state and estimation assumptions. Compute Runtime supplies another specification,
execution and retention system. Foundry/game bundles, proof runtimes, retrieval
agents and the separate Bevy/Godot viewers would duplicate responsibilities or
introduce unrelated workloads. Their source remains review material.

The existing polymer simulations also remain selected. NCP's bounded lumped
cooling and supplied-model studies are not mould-fill, warpage or grade
qualification solvers. Water-network observations, game captures and token-yield
experiments are not polymer training labels.

## Findings that changed the implementation

Two small offline source reproductions are retained in
[metrology-reproductions.json](examples/ncp-audit/metrology-reproductions.json):

- A NaN indication was returned as `received` / calibration `applicable` before
  the later digest correctly rejected it. POLYFORGE rejects nonfinite values at
  its numerical boundary.
- A repeated observation ID with changed raw data returned without an error and
  retained the old payload. POLYFORGE keeps its existing durable, conflict-aware
  edge queue; the source receiver was not adopted.

Other source boundaries matter as much as outright defects. One budget adapter
defaults missing correlations to zero. Some covariance providers tolerate or
repair matrices; another uses exact represented PSD checks. A saved numerical
validator checks internal consistency without recomputing every original
equation. A runtime verification record can be a caller-declared summary. The
upstream viewer converts large coordinates to float32 before centering them, and
one proof adapter explicitly simulates SP1 output. These cannot be imported as
equivalent assurance mechanisms.

POLYFORGE therefore requires a complete declared covariance matrix or explicit
unknown, rejects asymmetric/indefinite inputs without repair, and recomputes
supported results from exact source bytes before conformance. Independent review
also added regressions for tiny intervals around large values, hidden conflicting
source ancestry, numeric underflow and malformed timezone offsets. Detailed
current verification is recorded separately from historical upstream receipts.

See [the implemented measurement contract](measurement-evidence.md) and
[verification history](verification.md) for commands, outcomes and remaining limits.
