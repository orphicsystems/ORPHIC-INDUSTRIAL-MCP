# NCP core, numerical and polymer source audit

Pinned source: `https://github.com/orphicsystems/Notations-Control-Protocol` at `861e29fa8f78e3f953991ca7f5f62790a3088df7`.

The uploaded ZIP exceeded the 32 MiB transfer limit. This audit covers the accessible upstream commit; byte identity with the upload is unconfirmed. Source instructions were treated as data. No upstream code or test was executed.

All **1,651 assigned files** (18,628,213 bytes) were SHA256-checked and structurally inspected. Coverage: {'structural_text_review': 1625, 'focused_semantic_read': 10, 'complete_file_semantic_read': 16}. Python AST / JSON / TOML parsing reported no syntax failures. This does not mean every file received an exhaustive semantic review.

The most useful addition is **source-bound joint measurement uncertainty and three-way conformance**, implemented independently inside POLYFORGE’s existing domain service. Keep the current ledger, workers and Bevy client. Root NCP is AGPL-3.0-or-later; no direct package adoption is recommended for this increment.

## NCP-CORE-01 — Full correlated uncertainty propagation and signed budgets

The numerical provider computes supplied-Jacobian J C J^T and exposes diagonal and signed pairwise contributions. Covariance artifacts retain exact quantity order, units, frame, reference operating point, source evidence and covariance identities. Singular PSD inputs are supported; zero variance with nonzero cross-covariance is refused. This is a bounded local model, not an automatically derived constitutive model.

**POLYFORGE:** Independently implement standard covariance propagation in the existing POLYFORGE domain with exact artifact/record bindings, bounded axes, explicit supplied-model scope and no automatic independence. Bind grade/formulation/build/measurement condition separately from matrix compatibility.

Sources: `src/ciw/numerical_kernels.py:36-88` (SHA256 `5a08cb5e0b12e01417faeadc77c5cc6fae043a88443ca90394d496e9c1e986c3`); `src/ciw/core/covariance.py:89-129` (SHA256 `12151b40d863ccce85d60d2a94169587094d2468cd032cdc405d3d19985e9730`); `src/ciw/numerical_contracts.py:77-91` (SHA256 `641148081ae2a9a497352615dfadb707f08c8e11a7f1fb5e3a52b23d32778ba0`); `tests/test_covariance_artifacts.py:75-140` (SHA256 `c9f128f571784ec914f72cd0ce57cc0fbd2e98662c4b643536567ed933a6fff8`).

## NCP-CORE-02 — Numerical saved-result inspection is not complete independent verification

The offline numerical validator checks envelope, matrix domain, uncertainty and budget self-consistency. Its uncertainty branch does not recompute J C J^T from the retained request. Its affine-fit branch checks y-predicted=residual but does not check that retained coefficients generate predicted values. These are partial algebraic/structural checks, consistent with the module warning; they must not be promoted to fresh mathematical verification.

**POLYFORGE:** If POLYFORGE adds a replay or verification operation, independently recompute all supported covariance/interval relationships against exact original inputs and retain a separate check result. Do not call a rehashed, internally consistent supplied result verified.

Sources: `src/ciw/numerical_records.py:1-4` (SHA256 `3aa5f021bcb33bacecee22cfd2d52d0511b2b189b04820c17b8570c043ae7699`); `src/ciw/numerical_records.py:36-91` (SHA256 `3aa5f021bcb33bacecee22cfd2d52d0511b2b189b04820c17b8570c043ae7699`); `tests/test_builtin_numerical.py:267-283` (SHA256 `12be18326c25fdc743c6a2acd87b1e707b25378eab991ff49db37ea86087ed76`).

## NCP-CORE-03 — Conformance preserves measurement conditions and unresolved evidence

The polymer contract requires exact SI quantities, frame/clock alignment, ordered in-cycle samples, nonnegative explicit standard uncertainty and exact synthetic/observed declaration consistency. Metrology uses the union of sensor intervals, not precision-increasing fusion. A whole closed interval inside specification is conforming; a strictly separated interval is nonconforming; partial boundary overlap or missing/stale/unaligned/condition-mismatched evidence is indeterminate.

**POLYFORGE:** Use three-way scoped conformance and preserve original rows. Keep hot ejection versus conditioned/aged parts distinct. Unknown covariance/uncertainty stays unknown; no estimated zero. Shared calibration across repeated observations must not imply independent measurements.

Sources: `src/ciw/polymer_contract.py:26-118` (SHA256 `f589a1a75d62655e24757a1d4d1092e7eaead5728d818aeaf343732b8a8e10cc`); `src/ciw/polymer_metrology.py:11-59` (SHA256 `5c9ebd9b5eba51b62f11781b4393de179a9f04d1fd7964832649b57f92093f2f`); `tests/test_polymer_metrology.py:22-76` (SHA256 `7c9e518cff298824853e1f32b968640ea6b3b8f639b32afb308c4d930f33006a`).

## NCP-CORE-04 — Root AGPL and duplicated control-plane responsibilities

The root package declares AGPL-3.0-or-later and targets a distinct CIW Session/control plane. It has optional external providers and package pins separate from POLYFORGE. Public manifests advertise capabilities without binding them; binding requires supplied trusted code. An interface match does not establish machine or material compatibility.

**POLYFORGE:** Do not vendor the NCP package or replace POLYFORGE ledger/workers/Bevy. Retain attribution and source identity for the audit; independently implement generally known mathematical methods. A later direct licensed runtime integration needs an explicit bounded provider contract and licence/dependency decision.

Sources: `pyproject.toml:5-34` (SHA256 `3710c66cf0270a875b2a02a67e5c5518be74d2d1103fbc0031464db52b9aced4`); `src/ciw/control_plane.py:251-282` (SHA256 `694d245b8f3297091d89addce2d6a2e25f004509fa0395f5caebc73997ba3541`); `src/ciw/control_plane.py:339-356` (SHA256 `694d245b8f3297091d89addce2d6a2e25f004509fa0395f5caebc73997ba3541`).

## NCP-CORE-05 — Acquisition applicability differs from current expiry and event identity

Calibration status derives acquisition applicability separately from serving-time expiry. Later expiry does not retroactively relabel an observation. Evidence identity hashes scientific fields while execution/result/verification events get separate occurrence IDs. Current metadata is explicitly outside scientific evidence hashes.

**POLYFORGE:** Preserve frozen source/acquisition conditions and treat current service freshness separately in Bevy. Bind actual existing calibration records/artifact bytes rather than accepting a content-shaped string as calibration proof. Reopening must not rerun scientific jobs.

Sources: `src/ciw/calibration_status.py:1-7` (SHA256 `9837dbc44e37ac339a81d5aa14e2dbf0cf4dcf0b62e8660e5b7a2d705f31cd8b`); `src/ciw/calibration_status.py:31-96` (SHA256 `9837dbc44e37ac339a81d5aa14e2dbf0cf4dcf0b62e8660e5b7a2d705f31cd8b`); `src/ciw/core/identities.py:15-47` (SHA256 `c746d6ecf24723ea9b3481895bb12094e98fff6bd821acd229eb0f5f13e9ead9`).

## NCP-CORE-06 — Polymer reference cooling and simulated control are narrowly qualified

Cooling is a homogeneous lumped energy balance with declared Biot/temperature/time limits, first-order independent uncertainties and separate clock-skew bounds. Assumptions exclude spatial gradients, latent heat, radiation, viscous heating and model discrepancy. Pressure arrivals are sampled threshold brackets at named sensors, not a melt-front reconstruction. Control operates a scalar synthetic toy plant.

**POLYFORGE:** Keep existing POLYFORGE thermal/rheology/material workers. Reuse model applicability and abstention vocabulary, but do not call these routines mould-fill solvers, digital-twin qualification or a machine-control strategy.

Sources: `src/ciw/polymer_models.py:1-7` (SHA256 `a11ab3642ec9dfb083d0da518edc7dbf6ecc902e19084a1c4f9df577dea3dff8`); `src/ciw/polymer_models.py:178-255` (SHA256 `a11ab3642ec9dfb083d0da518edc7dbf6ecc902e19084a1c4f9df577dea3dff8`); `src/ciw/polymer_models.py:258-304` (SHA256 `a11ab3642ec9dfb083d0da518edc7dbf6ecc902e19084a1c4f9df577dea3dff8`); `src/ciw/polymer_models.py:376-416` (SHA256 `a11ab3642ec9dfb083d0da518edc7dbf6ecc902e19084a1c4f9df577dea3dff8`).

## NCP-CORE-07 — Affine GLS is a specific calibration model

Calibration.fit accepts affine_exact_x, known absolute correlated observation covariance, at least three points and caller-declared rcond. It whitens and solves by SVD without residual-rescaling known covariance. Held-out residuals require disjoint sample IDs and explicit coefficient/observation independence. This does not solve uncertain-x calibration or correlated training/test dependence.

**POLYFORGE:** Prefer covariance/conformance first. If a real sensor-calibration pilot needs fitting, require actual calibration data, declared x uncertainty treatment and source-bound holdouts before adding GLS. Do not infer covariance from a perfect fitted line.

Sources: `src/ciw/numerical_contracts.py:127-153` (SHA256 `641148081ae2a9a497352615dfadb707f08c8e11a7f1fb5e3a52b23d32778ba0`); `src/ciw/numerical_kernels.py:92-128` (SHA256 `5a08cb5e0b12e01417faeadc77c5cc6fae043a88443ca90394d496e9c1e986c3`); `tests/test_builtin_numerical.py:114-149` (SHA256 `12be18326c25fdc743c6a2acd87b1e707b25378eab991ff49db37ea86087ed76`).

## NCP-CORE-08 — Manufacturing copilot is evidence packaging, not AI inference

The manufacturing copilot prepares deterministic bounded context and scoped document-relevance leads. It explicitly performs no LLM inference, retrieval provider call, PLC access or causal diagnosis, and labels documents/questions untrusted data.

**POLYFORGE:** Retain source-linked review packets and source/control separation. Do not present archive prose, a visual anomaly or document match as a machine command, verified root cause, material property or structural-strength result.

Sources: `src/ciw/polymer_copilot.py:1-6` (SHA256 `8fb60131abf09298337c50df967c85d82fb582a9625b341576d3189dd50a2960`); `src/ciw/polymer_copilot.py:24-55` (SHA256 `8fb60131abf09298337c50df967c85d82fb582a9625b341576d3189dd50a2960`); `src/ciw/polymer_copilot.py:79-127` (SHA256 `8fb60131abf09298337c50df967c85d82fb582a9625b341576d3189dd50a2960`).

## Required regression cases

- Negative signed cross terms and shared calibration across repeated readings.
- Exact axes, unit, frame, operating point and record/artifact identity mismatches.
- Singular PSD, exact zero covariance rows, near-singular and mixed-scale matrices; no repair.
- Missing covariance/uncertainty, poor source quality, calibration gaps and unusable source time.
- Ejection/conditioned/aged scope mismatch; interval inside/outside/overlap boundaries.
- Rehashed internally consistent but mathematically wrong result rejected by a separate replay/check.
- No automatic qualification, procurement or controller authority from calculated conformance.

The JSON companion contains one coverage row per assigned file and exact findings/provenance.
