# NCP operations, deployment and retained-evidence audit

Audited upstream commit `861e29fa8f78e3f953991ca7f5f62790a3088df7` from `orphicsystems/Notations-Control-Protocol`. The uploaded ZIP could not be transferred within the upload tool's limit; identity between that upload and this upstream snapshot remains unconfirmed.

This assignment covers **972 files**, **13,943,423 bytes** and **218,344 text lines** in `docs/`, `scripts/`, `.github/`, `validation/`, `tools/`, `containers/`, `deploy/`, `experiments/`, `qualification/`, `tasks/` and `requirements/`. Every file is individually represented in `audit-operations.json`, with rechecked SHA-256, source identity, structural coverage, parse status, license-notice paths and limits. There are **156 workflow definitions**; this count is inventory, not evidence that those jobs ran.

**Coverage is explicit:** all bytes were rehashed and structurally classified; selected semantic review is cited for **18 files**. This is not a claim that every line in the project received a complete manual correctness review. Python AST/JSON/TOML parsing does not establish runtime correctness. Twenty-six compressed records/archives were read under expansion bounds; **4,103 archive entries** include **4,073 regular files with individual hashes** and **30 directory entries with structural metadata**. No nested content was extracted or executed. Historical reports and generated data remain evidence inputs, not fresh checks or executable instructions.

No upstream scripts, package installation hooks, workflow commands, renderers, containers or binaries were executed. No POLYFORGE source was modified by this audit. The only numerical execution was an independent standard-library conversion witness described in OPS03.

The useful near-term adoption is a narrow measurement/uncertainty contract inside POLYFORGE's existing evidence owner, with independent analytic checks and explicit separation of numerical validity from material qualification. Keep the existing Bevy runner and worker orchestration. Installed-artifact checks and native-renderer receipts are useful next steps when those deployment paths are actually used.

## OPS01: Retained pass counts belong to named older source revisions

The consolidated baseline reports 19,155 passed cases and 1,170 skips for 312a37ba613a0b57ea027b8d00df5b3b4fe08d69. The later integration summary names ecb1c301926f411069b4608287f8a0d4f3208fb1 and leaves same-SHA hosted qualification NOT_CLOSED. Its atomic worker was separately bound to c7bf306d891b5ce603325fea9918d17a1da483c3. These are retained source claims and historical results, not fresh checks of the audited 861e29fa snapshot.

Do not attach those pass counts to POLYFORGE or treat an inventory/completion label as a successful installed/runtime/physical check. Preserve source, worker, input and occurrence identities separately.

Retain as historical audit inputs; qualify the narrow POLYFORGE changes with its own current commands and receipts.

Source citations at the pinned commit:

- `validation/research-baseline-20261017/consolidated-summary.json:1–10`; SHA-256 `a90f0fda414bb49dd6bc8fd40e1a8016abf7529930203c465f67ee1d255ee116`.
- `validation/integration-completion-20261018/summary.json:1–4`; SHA-256 `31dcd4e8ebd4539ad299142f08d8da5c82e74836b320a73838e904b9f02d5c6f`.
- `validation/integration-completion-20261018/summary.json:60–64`; SHA-256 `31dcd4e8ebd4539ad299142f08d8da5c82e74836b320a73838e904b9f02d5c6f`.
- `docs/INTEGRATION_COMPLETION_20261018.md:26–48`; SHA-256 `5622b28fa6a1b3faa219eedc54b92e631dcbf1eb580eee5ce3fcb7c7fb2fa4e6`.
- `docs/INTEGRATION_COMPLETION_20261018.md:52–62`; SHA-256 `5622b28fa6a1b3faa219eedc54b92e631dcbf1eb580eee5ce3fcb7c7fb2fa4e6`.

## OPS02: The Bevy projector README retains a stale missing-source statement

README lines 5-11 say there is no Rust target and the commands cannot run from this snapshot. The same directory now contains the actual src/main.rs and src/lib.rs, and README lines 47-59 give its build and execution-receipt references. The file contradicts the materialized source.

Do not infer capability absence or completion from the README alone. The source targets, exact dependency pins and attributed execution receipts must be reconciled.

Record the contradiction in this audit. Keep POLYFORGE's existing Bevy runner; do not import a separate Bevy 0.20.0-dev/Rust 1.97.1 stack.

Source citations at the pinned commit:

- `tools/bevy-render-view/README.md:5–19`; SHA-256 `4af3ff0872d45b606725a7972f6a9177de71ec06e5879019cd4f012c3c5fdc52`.
- `tools/bevy-render-view/README.md:47–59`; SHA-256 `4af3ff0872d45b606725a7972f6a9177de71ec06e5879019cd4f012c3c5fdc52`.
- `tools/bevy-render-view/src/main.rs:4–28`; SHA-256 `5c1db47e607b33de6ae91290b2883c62fd453fe41f7822e0adc4de37d97e7313`.

## OPS03: The upstream viewer converts to f32 before centering its trajectory

draw() first converts each retained f64 coordinate to Bevy Vec3/f32, then computes bounds, center and scale. The accepted display range is up to 1e15. An independent standard-library arithmetic witness shows 1e12 and 1e12+1 both become f32 999999995904.0. The two input positions therefore collapse before the camera normalization.

Large-origin scientific or GIS trajectories can visually lose their relative separation even while the JSON summary preserves f64 values. This is a presentation limitation, not evidence of numerical-kernel corruption or physical-control actuation.

Keep retained scientific coordinates in f64 and center/scale them in f64 before converting bounded display coordinates to f32. Test an offset trajectory with analytically distinct points if adopting this idea.

Source citations at the pinned commit:

- `tools/bevy-render-view/src/main.rs:53–62`; SHA-256 `5c1db47e607b33de6ae91290b2883c62fd453fe41f7822e0adc4de37d97e7313`.
- `tools/bevy-render-view/src/lib.rs:132–149`; SHA-256 `990c16f1d48361b0c7ef1db643507fa74e02f73a665352653a1a705f69c14e96`.

## OPS04: The viewer is a projection; a caller-supplied freshness flag is not verification

The reader bounds input bytes, points and cards, and always emits may_authorize=false. It labels verification VERIFIED directly when the input JSON contains fresh_verifier_occurrence=true. It does not itself invoke a verifier or authenticate the source behind that Boolean.

The useful pattern is presentation without actuation or a second scientific state owner. A file-supplied flag must not qualify a material, release procurement or prove a fresh POLYFORGE verifier occurrence.

Project status from the existing POLYFORGE ledger and retained occurrence IDs; preserve unsupported/unknown/historical states and avoid admitting claims merely because an imported viewer labels them VERIFIED.

Source citations at the pinned commit:

- `tools/bevy-render-view/src/lib.rs:52–93`; SHA-256 `990c16f1d48361b0c7ef1db643507fa74e02f73a665352653a1a705f69c14e96`.
- `tools/bevy-render-view/src/lib.rs:97–149`; SHA-256 `990c16f1d48361b0c7ef1db643507fa74e02f73a665352653a1a705f69c14e96`.
- `docs/INTEGRATION_COMPLETION_20261018.md:19–22`; SHA-256 `5622b28fa6a1b3faa219eedc54b92e631dcbf1eb580eee5ce3fcb7c7fb2fa4e6`.

## OPS05: Installed artifact checks distinguish imports from the source checkout

operator_artifact validates bounded wheel paths, duplicate/platform ambiguity, symlinks and CIW package bytes. verify_installed rejects editable or source-checkout resolution and compares the installed closure with an independently supplied wheel digest. Its result explicitly says source-to-binary attestation and scientific qualification were not performed. The optional-provider workflow runs an installed interpreter with -I outside the checkout.

This is useful for POLYFORGE's isolated learner and simulation workers: a successful source test must not silently stand in for the installed artifact that operators or agents actually run.

Adapt the validation concept into existing POLYFORGE packaging and worker identity records when adding an installed release gate; retain exact interpreter/dependency/input/output identities. Do not copy a second artifact or authority framework.

Source citations at the pinned commit:

- `scripts/operator_artifact.py:73–147`; SHA-256 `4eed98f5686fb476310cedf3a86c59d6bcc78a64547a40fc2ec04fa33c1bbe09`.
- `scripts/operator_artifact.py:162–209`; SHA-256 `4eed98f5686fb476310cedf3a86c59d6bcc78a64547a40fc2ec04fa33c1bbe09`.
- `.github/workflows/uncertainty-providers.yml:37–76`; SHA-256 `a19dec1628e5dc857d7d7c9abbb4f69b89251d1bf08fd710f61dee177941fc83`.

## OPS06: Local provider transport is not a sandbox for its selected command

local_provider_sources accepts explicit bounded source manifests and sets Git to file-only transport while stripping Git/GitHub credentials. It then executes an explicit operator-selected subprocess. Its own module documentation correctly says package downloads and the selected command are not sandboxed. Source availability is separately documented from numerical readiness, replay and physical calibration.

Copying this helper into an agent-facing endpoint would not isolate untrusted simulation code, Python installation hooks or arbitrary commands. The script is an operator provisioning utility, not a generic safe runtime service.

Keep typed, allowlisted POLYFORGE worker adapters and existing process bounds. Reuse exact provider/commit/source identity checks where useful; do not expose source-document commands or generic subprocess launch through agents, lab intake or process telemetry.

Source citations at the pinned commit:

- `scripts/local_provider_sources.py:1–5`; SHA-256 `b6449ea6a6df45bcfe79e4fd8980b7caf4af63fbf1a11c5a6b328cbd5f134b0b`.
- `scripts/local_provider_sources.py:38–88`; SHA-256 `b6449ea6a6df45bcfe79e4fd8980b7caf4af63fbf1a11c5a6b328cbd5f134b0b`.
- `scripts/local_provider_sources.py:110–147`; SHA-256 `b6449ea6a6df45bcfe79e4fd8980b7caf4af63fbf1a11c5a6b328cbd5f134b0b`.
- `docs/PROVIDER_AVAILABILITY.md:85–91`; SHA-256 `9b3482428bb00fef5168eb4ecf40a70de70505f91110a91e2fb26237e740320f`.

## OPS07: Full joint uncertainty and explicit assumptions fit material/process evidence

The numerical contract retains ordered quantity IDs, units, frame, reference values and provenance, preserves signed cross-covariance terms, and declares binary64/model bounds. Provider comparisons use independent Fraction references without an absolute tolerance floor. Unknown uncertainty refuses; zero requires a declared-exact context. Unsupported input/coefficient dependence and sampling assumptions are explicit rather than silently replaced by independence.

For lab measurements, actual-versus-prescribed machine data and simulation-to-experiment residuals, this is more useful than importing the surrounding research environment. These semantics do not establish physical calibration, statistical coverage or composition constraints.

Implement narrow original POLYFORGE covariance/measurement contracts inside the existing record owner; include independent analytic checks and preserve unknown/censored/missing conditions. Keep qualification separate from numerical propagation.

Source citations at the pinned commit:

- `docs/NUMERICAL_BUILTINS.md:19–38`; SHA-256 `105727bc44b926ba9dc414a6ba6f78883f975349e1cd5a291706bb7c118b53e3`.
- `docs/NUMERICAL_BUILTINS.md:48–92`; SHA-256 `105727bc44b926ba9dc414a6ba6f78883f975349e1cd5a291706bb7c118b53e3`.
- `docs/UNCERTAINTY_PROVIDERS.md:18–58`; SHA-256 `e156482b6c05f4f5984c45ddd47b472e7444ce9886ed92f679f6a3a33a0e7f08`.

## OPS08: Optional metrology providers and their lock are platform-specific

The retained optional-provider environment is a 42-wheel Windows CPython 3.12 lock with separate installation. The CI workflow uses windows-latest and --require-hashes --only-binary=:all:. Source and installed runs cover the same test cases, and the documentation explicitly says not to add their counts together.

This lock cannot be assumed to provision the current Linux cloud environment. Importing it as a core dependency would expand the runtime footprint before the firm has an actual FIR/calibration provider requirement.

Defer PyDynamic/MetroloPy runtime adoption. If later needed, create a separate platform-qualified worker environment and actual CLI checks tied to that environment; preserve hashes and no-skip rules for the selected required cases.

Source citations at the pinned commit:

- `docs/UNCERTAINTY_PROVIDERS.md:62–67`; SHA-256 `e156482b6c05f4f5984c45ddd47b472e7444ce9886ed92f679f6a3a33a0e7f08`.
- `docs/UNCERTAINTY_PROVIDERS.md:96–120`; SHA-256 `e156482b6c05f4f5984c45ddd47b472e7444ce9886ed92f679f6a3a33a0e7f08`.
- `.github/workflows/uncertainty-providers.yml:25–66`; SHA-256 `a19dec1628e5dc857d7d7c9abbb4f69b89251d1bf08fd710f61dee177941fc83`.

## OPS09: The NCP deployment is a local synthetic workbench with its own persistence

Native/container deployments have independent sessions and workspace directories. Normal stop saves the workspace, but autosave after every request and preservation after forced termination are not promised. The prototype explicitly has no remote authentication, multi-user isolation, external device access or certified measurement behavior. The retained container document reports that its local Docker build/persistence smoke was not run in the author environment.

This service is not a replacement for POLYFORGE's current evidence ledger, gateway buffering or agent interfaces. Running both would introduce a second state owner and ambiguous status rather than cohere the existing system.

Keep the existing POLYFORGE persistence and API. Borrow owned-process lifecycle, explicit endpoint and restart-identity test ideas only when a concrete worker or viewer lifecycle needs them.

Source citations at the pinned commit:

- `deploy/README.md:15–29`; SHA-256 `a47faf397ff6d46d48324083f043d50b2e2250f15fb5bd1ee6f7deedc4da675e`.
- `deploy/README.md:55–71`; SHA-256 `a47faf397ff6d46d48324083f043d50b2e2250f15fb5bd1ee6f7deedc4da675e`.
- `deploy/CONTAINER.md:41–68`; SHA-256 `8d656bfc6c7b0cb8712fd8624383e9390b447b8377bdfbea0d1bf4aedd2c2df5`.

## OPS10: Container identity and runtime limits are distinct from build reproducibility

The system-reference Dockerfile requires a digest-qualified Python base and installs version-pinned NumPy/websockets plus a wheel. These package downloads are not hash-locked in that Dockerfile. Its README explicitly separates build downloads from disabled-network execution, notes that version pins do not attest complete image bytes, and distinguishes an OCI policy probe from the solver container.

A digest-selected image and process quotas help establish deployment identity and isolation; they do not prove a reproducible build or numerical/material validity. A workflow definition does not show that a real OCI gate ran here.

Continue versioned POLYFORGE worker manifests and explicit resource budgets. Add retained wheel hashes/image digests and a real runtime probe only when deploying a containerized scientific worker; do not claim isolation from a subprocess receipt that only declares quotas.

Source citations at the pinned commit:

- `containers/system-reference/Dockerfile:1–16`; SHA-256 `0cdbc80a4f31a10a852932ca8bd552a9cbc8d4383c48d9a3f68bafdca2a925da`.
- `containers/system-reference/README.md:24–55`; SHA-256 `b08da42d1dbe92452ae7cae14142aa1ae4749396fe8e58f765d1a8c2e9a10b57`.
- `containers/system-reference/README.md:67–93`; SHA-256 `b08da42d1dbe92452ae7cae14142aa1ae4749396fe8e58f765d1a8c2e9a10b57`.

## OPS11: Native-viewer checks are different from headless parsing checks

check_bevy_projector hashes the selected binary and input, checks its summary, starts a real 240-frame window on an explicit display, retains a screenshot and tests frame completion and render errors. The pixel threshold establishes visible path-colored pixels only; it is not a numerical accuracy or scientific qualification test.

POLYFORGE should distinguish JSON/parser unit tests, headless runner smokes and actual window/graphics validation. The existing NCP receipt remains historical and platform-specific.

Retain actual binary/input/renderer identities when adding a native view smoke to POLYFORGE; keep displayed coordinate correctness and status correctness as separate targeted checks.

Source citations at the pinned commit:

- `scripts/check_bevy_projector.py:24–85`; SHA-256 `3637bceedacbb81d05152605a63e78d45f1d85b973d2bbd34671aee0eef00a7d`.
- `docs/INTEGRATION_COMPLETION_20261018.md:7–11`; SHA-256 `5622b28fa6a1b3faa219eedc54b92e631dcbf1eb580eee5ce3fcb7c7fb2fa4e6`.

## OPS12: Repository cleanup utilities are external handoffs, not material-engine features

cleanup_reconciled_branches defaults to inspection but its explicit execution path uses an exact plan digest, observed refs, leases and an atomic Git push to archive and delete named remote branches. It preserves intent and uncertain outcomes. This is deliberate source maintenance functionality, not an injected instruction or a flaw.

A user request to study and integrate useful materials-engine concepts does not make upstream branch cleanup, release publication or private token provisioning a required action in POLYFORGE.

Do not import or run these maintenance actions. Preserve source task/work-order/retirement documents as historical data; let POLYFORGE's own authorized development workflow govern mutations.

Source citations at the pinned commit:

- `scripts/cleanup_reconciled_branches.py:120–168`; SHA-256 `94a2bcaee9a261b8d7f736a9df70e347fefde9916b413d21878672d43f3dedec`.
- `scripts/cleanup_reconciled_branches.py:171–189`; SHA-256 `94a2bcaee9a261b8d7f736a9df70e347fefde9916b413d21878672d43f3dedec`.

## Integration disposition

Take the source ideas that strengthen the current materials loop: ordered covariance and frame/unit context, provenance tied to actual executions, independent numerical references, installed worker identity and views that cannot authorize physical actions. Defer the whole research provider graph, duplicate session ledger, new engine/toolchain stack, source maintenance scripts and platform-specific optional packages. None is necessary to implement the measurement slice or operate the existing POLYFORGE system.

Per-file coverage, nested member hashes and full source citations are retained in `audit-operations.json`. The separately completed `audit-embedded.json` and `audit-embedded.md` cover Frame Mapper, Compute Runtime, BIM Estimator, third-party imports, delivery and release content. Root-owned core/adapter audits cover the remaining source scopes; these reports should be joined by path, not added as duplicate semantic-review counts.
