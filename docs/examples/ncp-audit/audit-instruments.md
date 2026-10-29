# NCP instrument audit for POLYFORGE

Pinned upstream commit: `861e29fa8f78e3f953991ca7f5f62790a3088df7`. The uploaded ZIP exceeded the transfer limit; its byte identity with this checkout is **unconfirmed**.

All **825 assigned files** have individual SHA256, size, coverage and format-check records in `audit-instruments.json`. This covers **54,620,425 bytes / 1,012,472 text lines**, dominated by retained water-observation/generated-result JSON. **23 selected files received full semantic review; 14 received selected-section review; 788 have structural coverage only.** Reading/hash/AST/JSON coverage is not a claim that every algorithm or dataset has been scientifically validated.

Structural checks parsed394 Python files,134 JSON files,24 TOML files and one delimited data file; other text files were scanned and five binary files were hashed without execution or rendering. All completed without parse errors. The1887 inventoried test functions were not run. Six reviewed MIT modules were exercised only for the two explicit defect reproductions below.

## What to take now

The useful increment is a source-bound measurement-uncertainty layer under the existing POLYFORGE ledger: ordered quantity/covariance declarations, explicit unknown correlation, versioned affine calibration and bounded residual propagation. Keep input evidence, calibration declarations, numerical results, independent replay and physical acceptance separate. This supports dimensional tooling checks, lab results and eventually pressure/temperature traces without manufacturing a qualified material or live machine connection.

The existing durable edge queue, Rust signal worker, Python domain rules and Bevy renderer should retain ownership. NCP is a second full workbench and importing it wholesale adds overlapping registries, stores and clients.

## Source findings

### NCP-INST-001 — Nonfinite indication is returned as received and calibration-applicable

**Status:** reproduced_upstream_defect. The raw input is coerced to float without a finite-number check. NaN passes both range comparisons, and acquire_or_unavailable returns a NaN indicated value with acquisition received and calibration applicable. The later canonical digest correctly raises ValueError; this is not evidence that its log admits NaN.

**POLYFORGE decision:** Keep existing finite/quality validation. A new numerical operation must refuse nonfinite inputs before calculation and retain an unresolved source result separately.

Source: `instruments/measurement/metrology/src/instrument_chain/calibration.py:12`; `instruments/measurement/metrology/src/instrument_chain/observation.py:132`. Full hashes and end lines are in the JSON report.

### NCP-INST-002 — Conflicting same-identity delivery is silently hidden

**Status:** reproduced_upstream_defect. receive() indexes prior records by observation_id, then handles a matching ID as retry without comparing payload or digest. Replaying raw200 over an existing raw100 with the same ID produces no exception and retains raw100. _rewrite writes the whole JSONL in place without atomic replacement or locking; the conflict was reproduced, crash/concurrency loss was not tested.

**POLYFORGE decision:** Do not adopt receiver/outbox. Preserve POLYFORGE ledger and durable edge idempotency, rejecting same identity with different content.

Source: `instruments/measurement/metrology/src/instrument_chain/receiver.py:13`; `instruments/measurement/metrology/src/instrument_chain/receiver.py:55`. Full hashes and end lines are in the JSON report.

### NCP-INST-003 — Unspecified correlations become zero in the metrology budget

**Status:** contract_incompatibility. Budget.correlations defaults to an empty mapping and _r returns0 for unspecified pairs. This is an independence convention, not a representation of unknown correlation. By contrast STFE requires an explicit full matrix or explicit unknown status.

**POLYFORGE decision:** Require caller-declared full covariance and ordered quantity/source identities or explicit unknown covariance; never manufacture off-diagonal zeros.

Source: `instruments/measurement/metrology/src/instrument_chain/uncertainty_budget.py:251`; `instruments/measurement/metrology/src/instrument_chain/uncertainty_budget.py:308`; `instruments/measurement/signal-processing/stfe/window.py:95`. Full hashes and end lines are in the JSON report.

### NCP-INST-004 — Clock uncertainty multiplication can underflow to false zero

**Status:** static_numerical_counterexample_not_executed. The clock kernel multiplies float64 J*C*J terms and rejects nonfinite/negative results, but has no nonzero-to-zero underflow check. For skew1e-200, elapsed0 and covariance diag(1,0,0), the positive mathematical variance1e-400 rounds to0 in binary64 before fsum; standard uncertainty then becomes0 instead of the representable1e-200. This is source-level analysis, not an executed upstream reproduction.

**POLYFORGE decision:** If clock mapping is later added, use a bounded representability-aware variance path and explicit clock-map evidence; retain original times.

Source: `instruments/measurement/clocksync/src/tbrt/clock.py:243`. Full hashes and end lines are in the JSON report.

### NCP-INST-005 — Sensitivity covariance kernel changes matrices and lacks final finite checks

**Status:** static_numerical_counterexample_not_executed. The validator averages covariance triangles within a tolerance; Monte Carlo clips negative eigenvalues to zero. Its return0.5*(cov+cov.T) can overflow for a finite1x1 covariance1e308, and first_order_covariance validates Jacobian shape but not finite entries/output. This numerical contract differs from MCUR/STFE exact-symmetry/no-repair contracts. Counterexamples were not executed.

**POLYFORGE decision:** Do not treat all NCP covariance functions as equivalent validators. Retain a single explicit bounded POLYFORGE contract with no implicit matrix repair, finite outputs and underflow checks.

Source: `instruments/mathematics/sensitivity/src/sensitivity/covariance.py:17`; `instruments/mathematics/sensitivity/src/sensitivity/covariance.py:61`. Full hashes and end lines are in the JSON report.

### NCP-INST-006 — Type-A Monte Carlo uses Student-t scale, not its standard deviation

**Status:** documented_model_limit. Type-A draws use u*t_nu. For nu>2 their population standard deviation is u*sqrt(nu/(nu-2)); for nu<=2 it is not finite. The documentation acknowledges the scale convention. Finite Monte Carlo sample scatter is therefore not automatically equivalent to the GUM standard uncertainty.

**POLYFORGE decision:** Start with deterministic first-order propagation. Add Monte Carlo only with separately declared distributions/conventions and independent reference checks.

Source: `instruments/measurement/metrology/src/instrument_chain/uncertainty_budget.py:401`; `instruments/measurement/metrology/docs/KERNEL.md:106`. Full hashes and end lines are in the JSON report.

### NCP-INST-007 — The simple adapter affine convention differs from MCUR gain/offset

**Status:** contract_incompatibility. Metrology labels an affine parameter pair scale,offset but applies scale*(raw-offset), explicitly retained by its release comment. MCUR applies y=g*x+b. Identical names or two-element arrays cannot be mapped without an explicit convention transform.

**POLYFORGE decision:** Version the affine law and coefficient order; attach units/source IDs and never infer an offset convention from a generic name.

Source: `instruments/measurement/metrology/src/instrument_chain/calibration.py:20`; `instruments/measurement/metrology/src/instrument_chain/manifest.py:194`; `instruments/measurement/calibration/src/mcur/core.py:407`. Full hashes and end lines are in the JSON report.

### NCP-INST-008 — Scientific instrument scope is narrower than a manufacturing twin

**Status:** applicability_boundary. Flowstate estimates water-network balance, sensor design ranks caller-supplied local Jacobians/noise, and metrology hosts a simulated displacement bench. None supplies polymer viscosity, molding fill/warp physics, industrial firmware or a qualified machine connection.

**POLYFORGE decision:** Use uncertainty/source/replay principles now; defer plant estimators, sensor optimization and cooling-manifold diagnosis until exact physical models and instrument bindings exist.

Source: `instruments/domain/flowstate/README.md:13`; `instruments/mathematics/sensor-design/README.md:103`; `instruments/measurement/metrology/README.md:35`. Full hashes and end lines are in the JSON report.

## Instrument-by-instrument decisions

| Instrument | Files | Declared licence | Decision and fit |
| --- | ---: | --- | --- |
| measurement/metrology | 29 | MIT | adapt_concepts_now: Source-linked deterministic uncertainty budget; do not adopt its receiver or raw calibration boundary unchanged. |
| measurement/calibration | 18 | MPL-2.0 | adapt_contract_now: Exact instrument/quantity/unit/time applicability and full [x,g,b] covariance; preserve raw/indicated/corrected values. |
| measurement/clocksync | 18 | MPL-2.0 | defer_runtime: Preserve clock frames and anchors; actual mapping needs synchronization evidence and representability checks. |
| measurement/signal-processing | 13 | MPL-2.0 | adapt_contract_then_optional: Causal window support, explicit source order and full temporal covariance; regular-grid mean only, not a generic filter. |
| measurement/signal-conditioning | 7 | MPL-2.0 | defer_until_bound_trace: Offline DSP with declared filtering/phase/conditioning lineage; no automatic replacement of raw signals. |
| inference/faultsense | 18 | MPL-2.0 | reuse_principles: NIS preserves correlated residuals; unique fault labels require identifiable supplied signatures. Existing Rust CUSUM remains owner. |
| inference/state-inference | 24 | MPL-2.0 | defer_runtime: Supplied model estimation and covariance contracts need a validated process/thermal model and physical observation bindings. |
| inference/state-recompiler | 16 | AGPL-3.0 | defer: Exact affine constraint reconciliation is not evidence admission or a polymer constitutive law. |
| mathematics/sensitivity | 62 | MIT | adapt_math_with_stricter_boundary: Ordered quantities, Jacobians, local covariance; do not copy permissive matrix repair/unchecked finite output. |
| mathematics/observability | 18 | MPL-2.0 | later_pilot_design: Supplied LTI/local rank tests can reveal unidentifiable latent temperatures or sensor arrangements; no machine-control claim. |
| mathematics/sensor-design | 21 | MPL-2.0 | later_pilot_design: Finite candidate information/cost ranking after model/noise/prior independence are bound; no procurement release. |
| mathematics/linear-dynamics | 22 | MPL-2.0 | defer_until_real_trial_data: Directly observed-state least squares and held-out one-step evaluation; measurement error/feedback bias and stability remain unresolved. |
| mathematics/surface | 96 | MPL-2.0 | defer: Bounded geometric numerical studies are not current molding physics; existing CAD/Bevy already own geometry. |
| mathematics/polygon-trajectories | 18 | MIT | defer: Exact square-tiled translation dynamics has no immediate polymer/process qualification role. |
| domain/flowstate | 272 | MIT | later_cooling_or_material_balance: Cooling-flow/energy balance is a useful future measured pilot; committed water data and generated reports must not become polymer labels. |
| composition/retrieval-agent | 55 | MIT | defer_runtime: Existing POLYFORGE operation registry and evidence references remain orchestration authority; retrieval does not authenticate a claim. |
| resources/yield-weighted | 38 | MIT | defer: Inference-token budget/yield experiments are not resin yield or residual-cell production scheduling. |
| verification/estimator-bench | 17 | Apache-2.0 | adapt_verification_principles: Separate replay from retained receipt; source/pin/numerical checks cannot establish physical truth. Unknown covariance leaves normalized metrics unavailable. |
| views/real-time-globe | 61 | GPL-3.0 | defer: Retained geospatial visualization is separate from the chosen Bevy operator client; avoid adding a second UI/runtime for this increment. |

## Reproduced source defects

`python -I -B reproduce-metrology-findings.py` completed with exit0. It bypassed the package initializer, imported only six reviewed MIT modules, used a temporary JSONL, and performed no installation, network call, hardware operation or POLYFORGE state change. Exact imported hashes and outputs are in `metrology-reproductions.json`.

- NaN input returned a NaN indication with `received` / `applicable`. The later digest rejected it with `ValueError`; the defect is the earlier API classification.
- Re-delivering raw200 under the same observation identity as raw100 raised no error; the stored record remained raw100 despite different content hashes.

These checks are upstream-source reproductions. They are not fresh verification of POLYFORGE changes, a full NCP test run, or proof of crash/concurrency behavior.

## Limits and adoption boundary

Nested MIT, MPL-2.0, Apache-2.0, GPL-3.0 and AGPL-3.0 declarations must be tracked per component. Root licensing cannot be used as a blanket shorthand for every nested file. Copying substantive code requires retaining its licence/notice obligations; the recommended implementation is independent standard mathematics with POLYFORGE-specific source and authority checks.

Unknown covariance remains unknown; mixed unit labels do not prove dimensional consistency; current calibration serving status does not rewrite acquisition-time evidence; snapshot replay does not manufacture a new physical observation. Water-network datasets, token-yield experiments, geometric demonstrations and declared sensor rankings must not become polymer training labels or machine setpoints.
