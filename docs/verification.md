# POLYFORGE 0.3 verification

The current compound-prediction source increment is documented in its [separate verification report](compound-prediction-verification.md). The dated results below remain historical evidence for their original scopes.

Verification was performed in the selected Debian 13/Linux x86_64 cloud workspace. The dated increments below distinguish fresh checks from historical results. These checks exercise the delivered software and numerical implementations; no physical plant equipment was contacted and no material/application qualification is claimed.

The latest completion is [the NCP build and record-integrity check](#ncp-build-and-record-integrity-completion): **147 targeted Python tests, 110 Rust tests, the twelve-stage browser workflow and rebuilt-package execution passed**. The preceding full platform run passed 1,293 Python tests and fifteen browser workflows; that complete-suite result remains historical. Earlier sections preserve their original counts and evidence.

## Combined checks

| Check | Observed result |
| --- | --- |
| `python -m unittest discover -s tests -v` with selected workers installed | **769 passed**, 646.662 seconds, including actual molecular/rheology/MaterialX references, NVIDIA physics/learning/OpenUSD and earlier learning, composite, trial, hand-off and thermal execution; no skipped tests |
| `cargo +1.91.0 test --manifest-path runner/Cargo.toml --locked --features desktop -j2` | **38 passed**: 8 core, 13 geometry, 4 HTTP gateway, 13 program/runtime checks |
| Rustfmt and desktop build with locked dependencies | Passed |
| Static JavaScript syntax, all three application scripts | Passed |
| `tests/browser_smoke.py` | Passed; foundation forms, evidence, persistence, navigation and mobile layout |
| `tests/engine_browser.py` | Passed; manufacturing, held-out learning, advisory workflow and jobs |
| `tests/platform_browser.py` | Passed; raw artifacts/transforms, routes, Bayesian acquisition, qualification/quote, actual science and DAG workflow, order audit/revision, mobile layout |
| `tests/program_browser.py` | Passed; unified fixture, compile/run, six stage outputs/checks, complete run export, immutable revision, form-preserving polling, persistence and mobile layout |
| `tests/material_lab_browser.py` | Passed; nine material-learning/thermal-analysis stages, residual/baseline inspection, synthetic scope and mobile layout |
| `tests/development_browser.py` | Passed; six composite/trial/hand-off stages, deviations/censor bounds, blocked operational transfer and mobile layout |
| `tests/nvidia_browser.py` | Passed; seven actual CPU reference/twin stages, learned-model and replay inspectors, missing sample and mobile layout |
| `tests/polymer_informatics_browser.py` | Passed; nine molecular/rheology/formulation/appearance stages, explicit missing assignments, source scope and mobile layout |
| `scripts/smoke-runner.py` | Passed; real HTTP→Bevy ECS projection, successful job/result and failed-job propagation |
| Core/scientific/gateway/materials/NVIDIA and fresh installed-wheel `pip check` | All passed |
| Installed wheel run from `/tmp`, outside the checkout | Passed; latest package executes all 18 polymer-informatics nodes through normal installed workers. Earlier checks covered the 14-node NVIDIA, composite/trial/hand-off and material-learning/thermal programs, nested unknown residual pairing, packaged browser module, selected workers and MCP |
| Supplied architecture preservation | Byte-identical to the uploaded file; SHA-256 `2158b156aece529b400900df63af3532ee17e04b6338e969bfbe71b7bb4e0895` |

The check script is `bash scripts/check-platform.sh` after activating `scripts/env.sh`. Browser suites require the base environment Python with Playwright/Chromium. CI installs hashed core/materials runtimes, has a separate CPU NVIDIA job including atomistic/MaterialX tests, and exercises desktop Rust contracts; hosted GitHub CI has not been run from this workspace. The latest combined script executed all 769 Python checks without skips, then all 38 Rust checks, syntax, formatting, desktop build and real Bevy/HTTP smoke. Eight browser workflows and installed-wheel checks passed separately. A background terminal transport interruption required restarting the final combined check; the completed streamed terminal run returned exit 0. Earlier material-learning checks also identified rendering contention; heavy worker verification now precedes software-rendered native review.

## Actual integration exercises

The selected scientific worker performed PolyMetriX/RDKit descriptors, a reproducible COSMolKit conformer, linked PolyConf coordinate construction, PolyTop ITP construction, GROMACS preprocessing/integration and molrs analysis. The trajectory path retained the original TRR, extracted unwrapped coordinates, retained original frame timestamps/steps and generated an explicitly downsampled scene artifact. Source versions, inputs, output artifacts and failure logs remain linked to scientific execution records.

Native Bevy playback was exercised with **648 atoms and 11 retained GROMACS frames**. The slider reached the last source frame at approximately `2e-14 s`; Play advanced through actual frames, Pause held the same source frame and viewport across 2.2 seconds, and frame changes altered rendered coordinates. A runtime defect that rounded femtosecond-scale timestamps to zero was corrected with scientific notation and a regression check. Orbit/pan/zoom, a COSMolKit molecular scene, an OBJ triangle and source inspection were also exercised.

![Native retained GROMACS trajectory](screenshots/bevy-trajectory-03.png)

The read-only OPC UA worker was exercised against a real **local software OPC UA server**, including portable worker installation, mapped units/status, source/server timestamps and acquisition records. It was not connected to a physical Engel controller, plant network, robot or instrument.

The browser's synthetic physical-qualification attempt remained inconclusive. Its quote check compared independently calculated yield/tooling economics. Artifact checks covered corruption, purpose restrictions, path/symlink escape and atomic imports; workflow checks covered failed predecessors, bad runtime bindings, terminal-state races and retry/request-key behavior. Dataset checks covered whole-lot separation, uncertainty assumptions, pressure conversion and absolute-temperature versus interval conversion.

![Lifecycle workspace](screenshots/platform-lifecycle-03.png)

## Audit and external requirements

The implementation audit reports 41 tracks: **32 available**, **3 awaiting bindings**, **1 awaiting physical evidence**, **4 not selected** and **1 superseded**. Available denotes software, not proven industrial capability. The [retained audit report](audit-report.json) captures the reviewed work orders and plan statuses. The current registry has 80 operations and 68 registerable record kinds across 25 computational domains; operations such as `apply_machine_change` can deliberately return a denial.

The retained synthetic work-order audit found no inconsistent configurations. Historical demo inspections omit some measurement conditions, and one cycle omits a prescribed actual signal; these remain explicit missing-data findings. Their production targets and completed-cycle estimates do not become accepted-quality quantities. All three original work orders now have reviewed 0.3 plan revisions that carry these requirements forward. The final audit covers six orders, including three superseded historical revisions, with no inconsistent configurations. Historical cycles and models retain their original order IDs; missing evidence is not invented.

Outstanding external requirements are a real machine/instrument connection with supported signals/calibration; a separately selected continuum solver with material/mesh/boundary inputs; a supported bounded machine-command adapter; and a real application confirmation campaign. Shared authenticated deployment and unassigned upstream archives remain unselected. None of these can be established by passing the software suite.

The retained default workspace also executed a three-node GROMACS preparation → integration → geometry workflow successfully. A portable ZIP for that actual scene was downloaded through HTTP and every included source file matched its manifest SHA-256. The 0.3 platform fixture is idempotent, preserves existing records and retains optional-tool failures without invented successes.

## Material discovery compiler and transformer

The material-focused increment adds 65 checks over the previous 382-test baseline: 25 transformer checks, 14 independent GP-math checks, 22 compiler/model/evidence-loop checks and four real HTTP/MCP/CLI checks. All 447 tests passed together, followed by the 14 governance checks after the implementation inventory update. All three browser workflows and the real HTTP-to-Bevy job smoke also passed. The installed wheel was built and run from `/tmp` in a fresh virtual environment; its compiler → dataset → model → acquisition workflow completed successfully. No additional runtime dependency was added.

The retained workspace executed two material-research rounds through actual dependency workflows. Round 1 fit two response models from two material/process features, with nine calibration rows and three observations in a held-out preparation group, then selected two candidates with a planned cost of 150 against a 200 fictional-CAD budget. Round 2 retained new **synthetic** observations for one selected candidate in a fresh group, preserved the other selected candidate as pending, compiled a new specification/model and selected the next candidate within its explicitly supplied next-round budget. Prior records remain unchanged.

The new evidence reduced conditional posterior standard deviation at that candidate from approximately 2.781 to 0.493 MPa for the fictional strength response and from 0.3463 to 0.04953 fraction for the fictional elongation response. This demonstrates the specified GP update; it does not establish material performance or uncertainty calibration. The numerical run and IDs are retained in [the research run report](examples/material-discovery-run.json). The Bevy runner also submitted `compile_material_research` to the real backend and received a succeeded job with a retained compilation result.

![Synthetic material research response and uncertainty surfaces](examples/material-discovery-demo.png)

Contracts are in [material discovery](material-discovery.md) and [material transformer](material-transformer.md). The transformer is deterministic evidence-to-feature processing; the fitted response layer is an independent multivariable GP per target, not a pretrained neural transformer or a chemical synthesis generator.

## Material supply, trade and GIS context

This increment adds 43 checks over the 447-test material-discovery baseline: 18 numerical flow checks, 14 supply-contract/transport checks, nine discovery-context checks and two executable-fixture checks. The flow tests include an independent enumeration of minimum cuts on 64 small graphs, conservation, shared hub limits, parallel/cyclic arcs, disruptions and tiny decimal rates. Integration checks cover retained geometry and explicit bindings, unknown capacity, aggregate trade versus exact grade, every supplied ingredient, alternatives without capacity addition, inherited rights, raw input rate, exact network/destination and freshness. A larger stale alternative cannot hide a smaller fresh route.

All 490 Python checks passed after correcting queued/workflow handling of operation-local destination IDs. The 24 Rust checks, desktop build, JavaScript syntax checks, all three browser suites and real HTTP-to-Bevy job smoke also passed. The rebuilt wheel was installed into a fresh environment and run from `/tmp`; both the source-constrained discovery DAG and a single-node flow-evaluation DAG succeeded. No runtime dependency was added.

The retained workspace now contains fictional site/corridor GeoJSON, a trade aggregate, two exact-grade networks and six candidate assessments. A declared filler hub derating reduces maximum throughput from **40 to 10 kg/day**. At the frozen raw input rate of **100 kg/day**, property-only acquisition selects two 25% filler candidates; the supply gate leaves two eligible 5% candidates and selects those. The two decisions have identical property predictions. The Bevy runner separately submitted `evaluate_supply_scenario` through the real HTTP queue and received a succeeded result at 10 kg/day. IDs and outputs are in [the supply-context run report](examples/supply-context-run.json).

The ledger chain remains valid at 413 retained records with zero physical observations. The refreshed six-order audit has zero inconsistent configurations and preserves its historical missing-data findings. The backend and native Bevy workspace are running locally. These are synthetic, static research examples; no live trade/satellite feed, demand forecast, delivery promise or material substitution qualification has been established. [Contracts and industry scope](industry-context.md) describe the available software.

## Unified computational platform

The unified increment adds 28 Python checks: six pure directory checks, 19 program/compiler/result/binding checks and three actual HTTP/MCP/CLI integration checks. The combined suite passed all 518 checks. The 14 governance checks passed again after the inventory update. Rust now has 37 checks, including native projection, real workflow transport, headless success/failure/rejection, cancellation URL encoding and controls that remain available during routine polling. Rustfmt and the locked desktop build passed. The original three browser workflows and the new computational-program browser workflow all passed.

The retained workspace ran a six-stage program through the actual **Bevy `--run-workflow ... --wait`** path. All 14 nodes completed, with passed acceptance checks for formulation accounting, supply disruption, material discovery, historical cycle analysis, process-reference fitting and bounded advice. The discovery selected 5% filler candidates; the process reference retains its separate exact grade, lots, work order and model domain. It provides no evidence that the discovery candidates were manufactured or qualified.

The terminal run event was exported into a portable package. Its ancestry includes the computational program and every stage output and acceptance check, preserving the sibling computations that would be absent from an individual decision export. The ledger is valid at **517 records** with zero physical observations. The six-order audit remains free of inconsistent configurations. Inputs and IDs are recorded in [the program execution report](examples/computational-program-run.json).

The current wheel was installed into a fresh virtual environment and run from `/tmp`. Its complete 14-node program succeeded; the installed HTTP service served `/api/platform` and the packaged `programs.js` module. No runtime dependency was added. Existing records, the original architecture and the single worker-ownership contract were preserved. The local backend and rebuilt native workspace remain running.

![Unified browser workspace](screenshots/computational-program-browser-03.png)

![Unified Bevy workspace](screenshots/computational-program-bevy-03.png)

## Audited material learning and thermal follow-up

The external source-data path adds immutable dataset audits/reconciliation, conservative identity aliases, frozen grouped splits, versioned numeric representations, an isolated pinned learner, mean/ridge/random-forest benchmarks and matched simulation residuals. The thermal path adds frozen NPT protocol decks, actual bounded solver execution, provisional density-transition analysis and explicit diffusion-window analysis. The existing small internal GP and manufacturing/physical-evidence contracts remain intact.

The supplied OpenPoly and PEMD archives were retained with verified byte identities and exact table ancestry. OpenPoly has **741 rows, 585 supplied canonical repeat graphs and 571 conservative alias groups**. Its name/structure conflict remains quarantined, duplicate CO2/O2 targets remain quarantined and per-row source/method/measurement conditions remain unknown. Fifty-six rows are flagged as potential map/boundary aliases; 34 use unresolved boundary fallback. Three-unit cyclic grouping is a conservative heuristic, not full polymer canonicalization. Different periodic lengths, stereo boundaries, formulations and complete grade identity still need explicit review.

OpenPoly's predetermined Tg comparison uses the same alias-aware split and 2048-bit Morgan representation. With explicit context-unknown screening, the final test contains 67 usable labels in 47 groups:

| Fixed learner | Test MAE, K | Group-balanced test MAE, K |
| --- | ---: | ---: |
| Mean | 75.0053 | 76.7674 |
| Ridge, alpha 1 | 52.9810 | 53.3624 |
| Random forest, 32 trees/depth 8 | 45.0712 | 44.3954 |

These are source-table screening errors, not grade/process/ageing transfer claims. In particular, the forest's conditional test group coverage is approximately 0.681 at requested nominal 0.8; the result does not establish calibrated industrial uncertainty. The model configurations were fixed before this comparison; final-test results are not a tuning dataset.

PEMD retains **18 paired rows at 353 K and three DOI sources**, source-normalized conductivity in S/m and the original workbook/cached-formula conversion receipt. The frozen test has eight rows from one DOI group. Validation/calibration roles are disabled because this small example cannot support four independent roles. No interval is fabricated. Baseline MD test MAE is **0.0087412 S/m**; the ridge residual correction gives **0.0158714 S/m**, which is worse. The retained correction is a method check and is **not selected for predictive use**. Full methods/preparation context and outdoor relevance remain unresolved.

The synthetic grade/formulation/process/ageing program executed through the actual Bevy workflow client: **11 stages and all 22 task/check nodes succeeded**. It retained 96 rows in 48 chemical identity groups, a 2051-feature representation and one shared split. Its known residual control reduced test MAE from 3.5607 to 0.0002155 MPa; its synthetic density intersection is 300 K and its seeded random-walk diffusivity is approximately 9.768e-10 m2/s. These values exercise software rather than manufactured material performance. A separately scoped, actual 648-atom SPC-water NPT verification completed 40 steps in two phases and retained exact decks, density samples, trajectories and logs, explicitly without establishing equilibration.

The complete run export includes **113 ancestral records and 41 artifacts**, covering every task output and acceptance check. The workspace ledger is valid at **748 records** with zero physical observations. IDs, metrics, context policies and limitations are in [the execution report](examples/material-learning-run.json). The live local backend and native Bevy program workbench use these retained records.

Fresh integration checks also exercised the installed core wheel from `/tmp`: the complete 22-node program succeeded with the actual installed workers, and context-unknown screening still rejected matching quantities whose nested temperature values were unknown. The real-browser material-lab check compiled and executed nine analysis/learning stages, inspected residual/baseline ancestry and passed desktop/mobile behavior without browser errors. Runtime results remain predictions, simulation or synthetic controls; long-run polymer MD, physical ageing/sealing evidence and qualification remain separate requirements.

The reusable cloud draft now includes `scripts/setup-materials.sh`, interpreter activation and startup guidance. Its save was confirmed; publication in environment settings and restoration into another task have not been performed by this implementation.

![Material-learning browser program](screenshots/material-learning-program.png)

![Material-learning native Bevy program](screenshots/material-learning-bevy.png)

## Composite development, instrumented feedback and operational hand-off

Three delegated implementations were integrated into the existing service and verified together: 18 composite checks, 20 development-trial checks and 18 hand-off checks, plus a directory-layer check and three public API/MCP/CLI/program checks. These 60 checks extend the 590-test material-learning baseline to 650. No runtime dependency, second ledger or scheduler was introduced.

Composite proposals preserve exact supplied component roles/grades, unknown constituent fractions, mass/reference-volume basis, density conditions and prospective morphology/process inputs. Numerical cases independently check fraction closure and mass/volume conversion. The existing GP screens six declared mixture/process candidates and selects two under the stated 150-unit synthetic cost, while unrepresented varying model inputs and contradictory process/density scopes fail. Reference-volume arithmetic never becomes a predicted engineering composite property.

Development-trial checks retain exact candidate/formulation/grade/lot and application/process scope. The positive branch produces two uncensored, completed, in-window label bindings and one candidate dataset row in a single lot. Downstream cohort/independence checks remain active. The negative branch preserves an out-of-window actual, a rejected cycle, missing actual data and a censored pressure-decay bound. It returns `requires_review` with no automatic learning labels. Reviewed feedback records a repeat decision without changing a recipe, retraining a model or executing a machine.

Hand-off checks replay qualification/window evidence, require exact application/interface criteria and an associated responsible release, and independently assess each alternative's scope/change genealogy. Positive tests use declared physical-contract fixtures through the existing lifecycle code; they do not authenticate laboratory measurements. Source-reported, simulated, synthetic, missing or mismatched contexts cannot inherit qualified status. Supply capacity and shortfall remain independent of technical review and do not become inventory or delivery commitments.

The retained six-stage program ran through the actual Bevy client with **all 12 nodes succeeded**. Its generated composites and separate reference-grade trial remain different identities. Its downstream hand-off is **`development_only`**, with operational review readiness and substitution/production authorization false. The evidence export contains all node outputs/checks in 144 ancestral records; this software control generates no instrument files. Inputs, IDs and stage outcomes are in [the development run report](examples/development-platform-run.json).

All **748 earlier record hashes remain unchanged**, including the source-table imports, grouped benchmarks and completed original programs. The ledger is valid at **865 records**, with zero physical observations. The original material-learning program and the new development program remain available in the running backend/native workspace. The [development guide](development-platform.md) maps the chemistry/process core, reviewed feedback and downstream operational boundaries.

The reusable startup draft was updated without changing the existing installation/dependency configuration. Draft persistence was confirmed; environment publication and restoration in another task remain separate, unperformed steps.

![Composite/trial/hand-off browser program](screenshots/composite-development-browser.png)

![Composite/trial/hand-off native Bevy program](screenshots/composite-development-bevy.png)

## NVIDIA numerical research and twin replay · 2026-10-28

Fresh combined verification with `bash scripts/check-platform.sh` passed **704 Python tests** in 397.663 seconds, the original **37 Rust tests**, JavaScript syntax checks, formatting, the desktop build and Bevy runtime smoke. Native review then reproduced a rejected `openusd_projection` format. A fixture captured from the actual retained output failed before the bounded reader fix; all **38 Rust tests**, formatting, desktop rebuild and runtime smoke passed afterward. All four worker environments were present, so the NVIDIA tests executed actual libraries rather than reporting optional skips. The six prior browser workflows and the new `tests/nvidia_browser.py` also passed without browser errors. The public registry contains **88 operations and 27 computational domains**; the governance audit retains its 41 tracks and prior external-binding/evidence distinctions.

The new seven-stage program ran through the actual headless Bevy client against the retained workspace: **all 14 nodes succeeded**. Six Warp conduction cases supplied three independent training groups, one validation group and two untouched test groups. Their largest analytic-reference RMSE was **0.00782 K**. The supervised PhysicsNeMo model achieved **0.25797 K** held-out RMSE, **0.27915 K** on positive-time interior points, and maximum held-out error **0.79156 K**. These are errors on a declared homogeneous conduction family, with only two numerical test groups; they establish no polymer-grade, part-quality or plant performance. Validation selected the epoch; final test labels did not train or select the model. Another worker process reconstructed its fixed architecture from retained numeric JSON weights and performed in-domain inference.

Newton generated actual freefall poses, effective body mass/inertia and timestamped mesh frames for Bevy. OpenUSD authored an actual `.usda` scene, keeping the fictional press identity without fabricated machine CAD and the separately declared numerical reference geometry. Recorded telemetry converted 450/530 bar to 45/53 MPa, retained **one threshold breach and one missing sample**, and blocked the missing numeric USD value. Replay remains `not_live`, with no quality or maintenance model bound. No SimReady validator, physical material calibration, machine controller, plant endpoint or machine-write path was executed.

The complete run was exported through the existing evidence package operation. [The retained run report](examples/nvidia-reference-run.json) records exact program/workflow/output/package IDs, versions, worker code and wheel hashes, numerical metrics and previous program statuses. **All 869 earlier record hashes remain unchanged**; the ledger is valid at **1,011 records**, with **zero physical observations**, and all four retained computational programs remain successful. The original architecture document retains SHA256 `2158b156aece529b400900df63af3532ee17e04b6338e969bfbe71b7bb4e0895`.

The hash-locked NVIDIA setup script passed installation, dependency checking and an actual runtime probe from `/tmp`. A normal installed core wheel in a fresh environment outside the checkout compiled the 14-node program and executed an actual Warp reference through the separately installed worker. Worker imports resolve to its installed `site-packages`, with the same source hash as the retained run. The current host has **no NVIDIA GPU/CUDA driver**, and the pinned Torch profile is CPU-only; no GPU speedup is measured or asserted. The public-source assessment retains 44 independently rechecked source-file hashes and seven failed-request records, with code, weights, binary-runtime and asset licenses distinguished.

The reusable cloud draft now includes the NVIDIA setup script and complete startup/verification guidance, preserving earlier setup, network and secret settings. Its save was confirmed. Review/save and publication in environment settings, plus restoration into another task, remain separate steps. [Integration and limitations](nvidia-platform.md) describe supported operations and unbound NVIDIA resources.

![NVIDIA reference program in the browser](screenshots/nvidia-program-browser.png)

Native review used the cached Xvfb/Lavapipe software renderer after the worker tests completed. The program workbench showed the retained successful run; the OpenUSD canonical projection rendered eight actual retained vertices and twelve triangles in metres. Newton playback advanced to recorded frame 4 at `t = 0.04 s`, retaining its synthetic origin and exact trajectory artifact. This rendering check used no NVIDIA GPU and performed no new solver integration.

![NVIDIA reference program in Bevy](screenshots/nvidia-program-bevy.png)

![OpenUSD projection rendered in Bevy](screenshots/nvidia-openusd-bevy.png)

![Newton retained-frame playback in Bevy](screenshots/nvidia-newton-bevy.png)

## Molecular, rheology and compound research · 2026-10-28

The increment adds **65 Python checks** over the 704-test NVIDIA baseline: 12 atomistic references, 18 rheology-learning checks, 13 symbolic-equation checks, 14 MaterialX checks and eight core/public pipeline contracts. The final combined run passed **769 Python tests in 646.662 seconds**, **38 Rust tests**, syntax/formatting, desktop build and Bevy runtime smoke. All eight browser workflows passed; the earlier NVIDIA browser script now waits for its asynchronous replay inspector before checking content.

The normal, hash-locked NVIDIA worker now includes **ALCHEMI Toolkit-Ops 0.5.0, LAMMPS 2025.7.22.4.0, MPICH 5.0.2 and MaterialX 1.39.5**, alongside its earlier pinned frameworks. Installation, runtime probe and dependency checks passed, and the installed worker source hash matches the repository at `0e8028f566e159ac344ee36956af54c52ff25257f62314357358574d97c4de2f`. The CPU profile contains 84 locked dependencies. No pretrained interatomic-potential weights or GPU/Kokkos runtime were executed.

The new nine-stage program completed **all 18 nodes through the actual Bevy client**. A fresh core wheel installed outside the checkout also completed all 18 nodes through the normal worker boundary. The retained molecular branch integrated two eight-bead Kremer–Grest chains for 100 reduced-time steps, keeping 11 frames, reduced units, per-bead thermodynamics and explicit visualization-only length/time scales. Independent tests check straight-chain radius/end-to-end geometry, initial FENE/WCA and kinetic energies, random seeds, bounded input, saved FENE extensions and exact periodic neighbor oracles. The saved terminal MD frame had **28 directed ALCHEMI neighbors**, matching the independent minimum-image calculation. It is an unentangled numerical reference with no established equilibration, chemistry/grade identity or physical scale calibration.

A separate Cross-WLF parameter card produced **54 numerical viscosity labels**: 27 training, nine validation and 18 held-out points in three/one/two temperature cohorts. PhysicsNeMo achieved held-out **0.05639 decades RMSE** for viscosity expressed in Pa·s, versus a **0.70383** training-mean baseline; maximum point error was **0.11216 decades**. Validation selected the epoch; final test labels did not train/select it. Original censor bounds stay in the source dataset while their point targets remain null. Numerical JSON replay, combined model/tensor integrity, conservative duplicate grouping, training-only normalization and convex-hull/domain rejection passed. These reference interpolation checks establish no material-grade or manufacturing transfer accuracy.

The fixed PhysicsNeMo Sym power-law channel check verified pressure/shear force balance and momentum residuals against an analytic profile. Its declared reference used consistency 100 Pa·s^n, flow index 0.5, pressure gradient 1e6 Pa/m and half gap 0.001 m; its analytic flux per width was **5e-5 m²/s**. This checks an equation implementation, rather than training a PINN or solving a mould-filling problem. Three exact source-linked formulation/card hypotheses yielded one passing declared viscosity band, one outside the band and one unresolved assignment. A separate regression preserves per-point numerical failures and other candidate results when a validly formed card overflows.

Actual MaterialX parsing resolved trusted local standard definitions and retained document validation separately from unresolved custom categories. Original XML, typed literals, shader bindings and standard-library hashes remain available; includes, external files/URIs, supplied executable libraries, nonfinite values and oversized documents fail. Appearance inspection reports engineering properties unbound and solver parameters unchanged.

The exported run contains **93 ancestor records and 11 artifact files**, covering every output/check and original input artifact. [The execution report](examples/polymer-informatics-run.json) retains exact IDs, metrics, package/wheel/code hashes and previous program statuses. **All 1,011 earlier record hashes remain unchanged**. The workspace is valid at **1,162 records**, with zero physical observations and all five computational programs successful. The original architecture document is unchanged.

The resource assessment retains **72 independently rechecked source captures** and 32 failed discovery/request records, distinguishing operations, models, weights, applicability and licenses. [The implementation guide](polymer-informatics.md) covers the firm-facing contracts and current limits. Existing setup instructions already call the expanded NVIDIA installer; complete startup guidance was saved without changing network, secrets or earlier workflows. Draft persistence is confirmed; environment publication/restoration remain separate steps.

![Polymer-informatics browser program](screenshots/polymer-informatics-browser.png)

Native review used Xvfb/Lavapipe software rendering after all worker tests finished. Bevy displayed the successful five-program workspace, rendered the sixteen retained bead positions and played the declared trajectory to frame 2. Its displayed `4e-14 s` is the explicit visualization-only mapping of reduced time; it establishes no physical molecular timescale. The viewport does not infer chemical bonds or execute the MaterialX shader network.

![Polymer-informatics program in Bevy](screenshots/polymer-informatics-bevy.png)

![Retained bead-chain playback in Bevy](screenshots/polymer-chain-bevy.png)


## Development OS and evidence before toll procurement · 2026-10-28

This increment adds **88 Python tests** to the 769-test baseline: 17 development-gate contracts, three independent review regressions, 18 external-service contracts, 18 cell-calendar checks, 28 offline-edge cases, three connected-program/API checks and one MCP record-registration check. **All 857 unique Python tests passed, with no skips.** The initial combined command was externally terminated by SIGKILL after 573 successful tests, without an assertion failure or OOM event. The remaining 284 tests passed in 268.182 seconds against unchanged sources. The retained test-ID manifest accounts for every discovered case; this was a resumed verification, not one uninterrupted all-suite run.

JavaScript syntax, Rust formatting, **38 Rust tests**, desktop build and Bevy runtime smoke passed separately. **All nine browser workflows passed** with no browser errors, including the earlier eight and the new twelve-stage development OS flow. A normal wheel installed with hash-locked NumPy in a fresh environment ran the full public program through HTTP/MCP outside the checkout. All 65 shipped package files exactly match the current workspace source bytes.

Independent review reproduced two gate defects before the final checks: an already evaluated confirmation group could be frozen again, and a failed same-batch lab replicate could be ignored when another point passed. The fixed gate excludes already inspectable/planned groups and requires every applicable requested replicate to support the target. Tests also reject copied confirmation metrics and copied external labels by replaying their original evidence. A complete reported-data contract fixture reaches budgeted development review while all purchase, execution, production and machine-write flags remain false. Synthetic confidence, unknowns, scope mismatches and expired quotes stay held.

The retained **12-stage / 24-node** program exercises declared residual-machine bounds, prospective model confirmation, selected service disclosure, original and structured exact-batch report intake, reviewed labels with a retained non-detect, a held toll gate, protected paid capacity and original-clock offline replay/retry. Its conditional model target-probability lower bound is **0.91921**. Three perfectly covered declared confirmation groups yield a Wilson 95% lower endpoint of **0.43850**, below the frozen 0.8 requirement. The non-detect also prevents complete minimal verification. These are synthetic software controls, not a calibrated industrial material model or a laboratory result.

The calendar keeps a declared three-hour paid interval intact within four hours of press availability and leaves a two-hour research task unplanned. The offline packet preserves a good historical pressure, masks temperature without source-quality metadata, retains its original timestamp and remains stale. Two central replays return the same acknowledgement and one cycle; forwarding that receipt back to the restarted durable outbox leaves no pending control message. No PLC, provider or customer endpoint was contacted.

[The execution report](examples/development-os-run.json) retains the exact program/run/output/package IDs, source and wheel hashes, grouped metrics, blocked gate reasons, calendars, edge receipt and earlier program statuses. Its complete evidence package contains **204 ancestor records and 11 artifact files**, with every output/check and file hash verified. **All 1,162 earlier record hashes remain unchanged**. The ledger is valid at **1,369 records**, with **zero physical observations** and all **six** computational programs successful. The registry has **106 operations, 82 registerable record kinds and 33 computational domains**. Governance has **45 tracks: 36 available, three awaiting binding, one awaiting evidence, four unselected and one superseded**. Availability remains a software assessment.

The native Bevy client connected to this retained workspace, displayed the successful program and inspected its `hold_for_evidence` result and exact input lineage under Xvfb/Lavapipe software rendering. OpenUSD, molecular, thermal, rheology, benchmark, composite and qualified hand-off workflows remain available. The original architecture file retains SHA256 `2158b156aece529b400900df63af3532ee17e04b6338e969bfbe71b7bb4e0895`.

Complete startup guidance was saved and read back at configuration draft revision **8**. The setup script, network, credentials and selected dependencies were preserved. Publication and restoration in a new task remain separate from current-instance verification. [The development OS guide](development-os.md) describes the firm pilot and supported contracts; neither a passing review nor a simulation result places an order or establishes physical qualification.

![Retained development OS program in the browser](screenshots/development-os-browser.png)

![Held procurement evidence and lineage in native Bevy](screenshots/development-gate-bevy.png)

## Formulation-bound mixtures and the Rust gateway · 2026-10-28

This increment adds **57 Python tests** over the 857-test baseline: 14 actual mixture-worker/trajectory checks, 16 independent slit/cooling calculations, 11 public mix contracts, nine independent review regressions and seven live Rust/API integration checks. **All 914 unique Python tests passed, with zero failures, errors or skips**, in seven completed, bounded groups against one unchanged source snapshot. The source manifest covers 214 runtime, test, script, manifest and CI files; its aggregate SHA256 is `583f94ccf86d48e0ccbe3980595465f7cf8c42e79518fe43d37307228746f63f`. Group counts and timings are retained in [the execution report](examples/mix-simulation-run.json). This was a complete grouped verification, not an uninterrupted all-suite invocation.

All **66 Rust tests passed**, including 28 new core-gateway checks and the earlier 38 runner checks. Formatting, JavaScript syntax, locked offline desktop build and actual HTTP-to-Bevy runtime smoke passed. **All ten browser workflows passed**, including the earlier nine and the new ten-stage mixture/process program, result inspectors and mobile layout. CI configuration includes the new actual mixture and live Rust tests; hosted GitHub CI was not executed from this workspace.

The default workspace executed the new **10-stage / 20-node** program through the actual `polyforge-core` Rust gateway and existing workflow owner. LAMMPS integrated **14 beads in two polymer populations and one filler population** for 100 steps, retaining eleven frames. Explicit ingredient bindings close the declared 85% resin / 15% filler mass accounting. All six pair interactions, original image flags, coordinates, chain topology, thermodynamics and worker/code identity remain retained. The analysis uses nine post-cut frames and records contacts, chain geometry, true unwrapped MSD and provisional stress correlations/integrals. These reduced-unit diagnostics establish no equilibrium, diffusion coefficient, viscosity, chemistry or real-material property.

The independently sourced SI control produced a **36 MPa** slit pressure drop, Reynolds number **0.0075**, wall shear rate **4,500 s⁻¹** and first-mode slab cooling estimate **1.357883 s**. Its declared geometry, flow regime, cooling approximation, shot volume and machine-temperature checks passed. These are bounded scalar reference calculations with source-declared parameters; there is no established mapping from the molecular reference to SI constitutive properties or a coupled mould-filling/packing/warpage solution.

The reference screen passed its declared numerical checks while retaining **`hold_for_engineering_evidence`** and `ready_for_toll_review: false`. The explicitly simulation-required procurement assessment remains **`hold_for_evidence`**, including the failed molecular/process evidence requirement and earlier model/lab evidence gaps. Source restrictions, exact identity, complete original simulation inputs, analysis-to-simulation hashes and recomputed geometry/metrics are checked before assessment. Reordered equivalent pair tables are accepted; copied finite flags, mismatched artifacts, altered source geometry and forged ready results are rejected.

Rust supplies typed loopback ingestion, program orchestration, gate assessment and fixed stdio agent tools. It verifies canonical record bytes and artifact digests, preserves source clocks/unknown quality, and recovers the same retained program run on request-key retry without adding records. The Python domain service still owns the authoritative SQLite ledger and job/workflow queues; the ledger was not migrated to Rust. No competing database or queue was introduced. [Stack selection and boundaries](stack-selection.md) describe reused libraries and deferred integrations.

A normal core wheel, installed with hash-locked NumPy into a fresh environment, completed all ten stages through Rust from outside the checkout with no checkout on its Python import path. All **68 shipped package files** match the workspace bytes. Core wheel SHA256: `24f7a92c4d45f2460318045fd8d5c24325e8160a96beb56e23b7dffd54ac8065`. The normally installed NVIDIA worker retains its existing 84-dependency CPU profile and source hash `f17b5598bd8d843f7746812c3f17c34d74ab7083dae66f10cc8ae4aa48e13db7`. No CUDA driver, GPU/Kokkos execution or interatomic-potential weights are implied.

The complete run export contains **181 ancestor records and nine artifact files**; every stage output/check and packaged file hash was verified. **All 1,369 earlier record hashes remain unchanged**. The ledger is valid at **1,521 records**, with **zero physical observations** and all **seven computational programs successful**. The registry contains **111 operations, 85 registerable record kinds and 34 domains**. Governance has **47 tracks: 38 available, three awaiting binding, one awaiting evidence, four not selected and one superseded**. The original architecture remains byte-identical with SHA256 `2158b156aece529b400900df63af3532ee17e04b6338e969bfbe71b7bb4e0895`.

Native Bevy review connected to that retained workspace under Xvfb/Lavapipe after the heavy tests completed. It displayed the successful seven-program workspace and opened the exact combined engineering hold with input lineage and supplied/model composition fractions. This exercises the same ledger and fixed operation contracts as the browser and Rust gateway. No physical controller, provider, customer, procurement or messaging endpoint was contacted.

![Retained mixture/process program in the browser](screenshots/mix-simulation-browser.png)

![Retained mixture/process program in native Bevy](screenshots/mix-simulation-bevy.png)

![Engineering hold and exact lineage in native Bevy](screenshots/mix-simulation-gate-bevy.png)

Complete startup guidance was saved and read back at configuration draft revision **9**. The install script, network, secrets and runtime requirements remain unchanged. The running backend and native view were restarted successfully after a terminal-session reset; retained records and artifacts persisted. Environment review/save, publication and restoration into a new task remain separate from this current-instance validation. [The mix-simulation guide](mix-simulation.md) describes the delivered contracts and remaining engineering evidence.

## Prototype tooling and dimensional feedback · 2026-10-28

The tooling increment adds **73 Python tests** to the 914-test baseline: 21 public/connected tooling contracts, 18 actual CAD-worker contracts, 21 dimensional-metrology checks and 13 independent review regressions. **All 987 unique Python tests passed, with zero failures, errors or skips**, in seven completed groups against an unchanged source snapshot. The [verification manifest](examples/tooling-verification-manifest.json) records all test IDs, group membership and **259 source-file hashes**. Its aggregate source SHA256 is `1f1f0d418950af3a38a1dcfc698d6f7af46f12b0ec0fc86eba461477e95507b3`. [The retained execution report](examples/tooling-run.json) includes each group's count and timing. This was a complete grouped run, not an uninterrupted combined-script invocation.

All **66 Rust tests**, formatting, JavaScript syntax, locked offline desktop build and actual HTTP-to-Bevy smoke passed. The Rust decision-projection regression now checks a declared tooling envelope that passes while its engineering status remains held, alongside the earlier molecular and procurement holds. **All eleven browser workflows passed** without browser errors, including real STEP download/digest verification, tooling inspectors and mobile layout. The separate tooling CI job installs the actual selected CAD worker; hosted GitHub CI was not run from this workspace.

The normally installed, isolated CAD worker runs **CadQuery 2.6.1, cadquery-ocp 7.8.1.1.post1 and VTK 9.3.1**, with 40 runtime dependencies and two build dependencies hash locked. Installation, repeat installation, dependency check and a probe from outside the checkout passed. Worker source SHA256 is `4e8510972498d50885521d42e526252fe43d9b6fa4fdce878bf91a3eb2d8d6bf`. Core/molecular dependency profiles remain unchanged. The selected worker generates fixed numeric templates; it accepts no arbitrary CAD script or output path.

The retained **eight-stage / sixteen-node** program completed through the actual Rust gateway and shared job owner. CadQuery generated a nominal **60 × 40 × 18 mm** open-box housing, with 2 mm declared wall/floor, 1.5° draft and fictional 1% per-axis shrinkage relative to tool dimension. The compensated cavity footprint is **60.606061 × 40.404040 mm**. The nominal housing volume is **10,713.894139 mm³**; generated cavity and core metal volumes are **181,801.085888 mm³** and **112,611.611498 mm³**. Each is one valid solid. Actual Boolean metal intersection and polymer-gap symmetric-difference volumes were zero. Six saved STEP/STL files plus a manifest passed exact-byte hashes, STEP read-back, closed-STL and independent volume checks. Nominal product and compensated insert spaces remain distinct.

The declared full-mould envelope, press clearance/opening, CNC travel/stock, complete shot/projected area and separate nominal-wall process reference passed their bounded checks. **`engineering_status: hold_for_tooling_engineering` and `tool_cutting_authorized: false` remain explicit.** The template does not provide a complete mould base, gate/runner, cooling, venting, ejector, fastener, fixture, cutter-access or CAM/postprocessor design. Source declarations and a valid BRep establish no physical machine compatibility or mould qualification.

Original dimensional rows compare 60.02 ± 0.01 mm with the length target, 40.14 ± 0.02 mm with the width target, and a missing floor dimension/uncertainty with the floor target. Against declared ±0.1 mm tolerances, length is within, width is outside and floor remains unresolved. The overall result retains **`outside_declared_tolerance`**, every original row and temperature/method/instrument/time context. These values are synthetic controls, not CMM observations or calibration evidence. Feedback retains an opposite width delta of **−0.14 mm** for review without inferring shrinkage or changing CAD automatically.

A separate public integration test registers an explicitly reviewed width hypothesis, preserves its predecessor and assessment, demonstrates that old shot/area/process bindings block compilation, then recomputes the exact bindings and generates the revised geometry. Original CAD and record hashes stay unchanged. Independent review also reproduced contradictory material identity aliases and press/CNC evidence bound to the wrong equipment; the fixed registration checks reject each known mismatch. Purpose-restricted measurement bytes are rejected before reading, and copied passing inspection results cannot drive feedback.

The installed core wheel completed all eight stages through Rust in a fresh environment outside the checkout, using only the explicit absolute CAD-worker interpreter binding. All **73 shipped package files** match the workspace bytes. Core wheel SHA256: `ef69e6431b15ce830ac30fbb76dfd0984ce38594df3e2c49a29579379816691d`. The Rust gateway separately surfaces tooling envelope, dimensional and engineering outcomes while retaining computational success. Retrying its original request key recovered the same run and added no records.

The [downloadable full run package](examples/tooling-run-evidence.zip) contains **100 ancestor records and 12 artifact files**, including all sixteen output/check records, original CAD/measurement bytes, the SVG footprint and HTML review sheet. Every packaged file matches its manifest hash; ZIP SHA256 is `e42c7e06f0f1f91eaa7c474f5b3414b137e5629318934ddcfc5a72d371b3e668`. **All 1,521 earlier record hashes remain unchanged.** The ledger is valid at **1,665 records**, with **zero physical observations** and all **eight computational programs successful**. The current registry has **118 operations, 88 registerable record kinds and 35 domains**. Governance has **49 tracks: 40 available, three awaiting binding, one awaiting evidence, four not selected and one superseded**. The original architecture retains its previous SHA256 unchanged.

Native Bevy review displayed that eight-program workspace, rendered the actual nominal housing STL with **16 source vertices and 28 triangles in millimetres**, and opened the retained dimensional failure and exact input lineage. The headless ECS projection independently loaded all 1,665 records with valid integrity. Review used Xvfb/Lavapipe software rendering after the worker/browser tests; it performed no CAD generation in the renderer and contacted no physical equipment.

![Tooling program in the browser](screenshots/tooling-browser.png)

![Retained tooling program in native Bevy](screenshots/tooling-bevy.png)

![Actual nominal housing STL in native Bevy](screenshots/tooling-cad-bevy.png)

![Dimensional failure and exact lineage in native Bevy](screenshots/tooling-dimensions-bevy.png)

Setup and complete startup guidance were saved and read back at draft revision **10**. Installation now includes the isolated CAD worker and builds Rust before the Python setup checks. Network, secrets and runtime requirements remain unchanged. Publication and restoration into another task remain separate, unperformed actions. The [tooling guide](tooling.md) and [stack selection](tooling-stack.md) describe the implemented scope and remaining engineering work.


## Residual-cell retrofit, read-only Modbus and auxiliary evidence — 28 October 2026 (America/Toronto)

The [retained execution report](examples/retrofit-run.json) and [complete verification manifest](examples/retrofit-verification-manifest.json) identify the exact implementation and results. **1,087 unique Python tests passed with zero skips, failures or errors** against one unchanged 276-file source snapshot. This includes the 987 earlier tests and 100 additions for bounded archive intake, auxiliary formats/health, actual Modbus worker and gateway exchanges, replay/identity review, public program/API/CLI integration and ordered workflow collections. Seven completed batches cover every discovered test once; the source snapshot SHA256 is `d811041af5a47f151328412c9dfd831c32dd3c89c32f32fcc42ee605c8b52607`.

**All 69 Rust tests passed**, including three new Modbus/projection regressions. Formatting, the locked desktop build, JavaScript syntax and real Bevy ECS/HTTP smoke passed. **All twelve browser workflows passed**, covering original materials, development, mixture, tooling and the new retrofit path, downloads, inspectors, mobile layout and page-error checks. The installed core wheel also ran all eight retrofit stages through the actual Rust client from a fresh environment outside the checkout. All 78 shipped package files match the frozen workspace; wheel SHA256 is `eac710460bac9878339aa6b7cffab08907c69d5b62b485fd4dbabdf2df3dad4f`.

The gateway profile adds PyModbus 3.11.4 to the existing isolated asyncua worker: fourteen hash-locked runtime distributions and the same two build pins. Actual local TCP-server tests exercise all four allowed read function codes, mixed numeric widths/signs/endianness, coils, source scaling, partial responses, invalid/nonfinite/sentinel values, vendor-status/clock mappings, timeouts, source rights and original-clock edge replay. Successful reads never manufacture native Modbus quality or source/server timestamps. Metadata reads cannot hide failure of every process signal; that case retains a disconnected failure without a cycle.

The retained default demonstration separately read an owned local software Modbus server using four function-3 requests. Its invented **450 bar** pressure was admitted under an explicit status/Unix-time declaration. Its NaN temperature remains raw register evidence with no numeric cycle actual. The server was stopped after acquisition. Fresh review links that exact capture to the auxiliary health records; recorded clock gaps/age remain explicit. No plant controller, instrument or robot was contacted, moved or written.

The new recorded program succeeds through **eight stages and sixteen nodes**. It preserves `hold_for_equipment_binding`, a known fixture position/slew breach, missing quality, unresolved ROS-time freshness and an unassigned maintenance role. Ordered result ports join both exact health records. The original program yields eight grouped internal cases, two unassigned; the separately timed capture review retains eleven cases, including its distinct quality/clock findings. Neither result sends a notification or authorizes motion, production or procurement. LinuxCNC/Machinekit/ROS support is recorded-data parsing; their runtimes and drivers remain unbound.

All three supplied ZIPs were inventoried without extraction, code execution or label import: **237 member hashes** in total. The prior OpenPoly artifact is reused by exact SHA. The source assessment records moldgen's mesh/composite-tooling scope and different shrinkage convention, the laminate-guide scope and OpenPoly's prior quarantined-label context. Attached instruction files remain data, not agent or runtime authority.

The [full evidence ZIP](examples/retrofit-run-evidence.zip) contains **114 ancestor records and 16 artifact files**, including every program output/check, the actual software Modbus capture, both review paths, all original source ZIPs and their indices. Every file matches its retained hash; ZIP SHA256 is `3e311a05e22442955c3d866a20d92b5d10beccae04656412e69546016a973875`. The valid ledger now contains **1,813 records**, with **all 1,665 earlier record hashes preserved**, **nine successful computational programs** and **zero physical observations**. Retrying the Rust program request recovers the same run without adding records.

The registry exposes **125 operations, 90 registerable kinds and 37 domains**. Governance retains **52 tracks: 43 available, three awaiting binding, one awaiting evidence, four not selected and one superseded**. The original architecture's SHA256 remains `2158b156aece529b400900df63af3532ee17e04b6338e969bfbe71b7bb4e0895`. Native Bevy review shows the ninth program and the retained primary-controller/runtime hold from the same ledger. These software controls do not establish a physical manufacturing qualification, live synchronized twin or predictive-maintenance model.

![Retrofit program in the browser](screenshots/retrofit-browser.png)

![Nine programs in native Bevy](screenshots/retrofit-bevy.png)

![Retained equipment-binding hold in native Bevy](screenshots/retrofit-binding-bevy.png)

![Retained operator-role exceptions in native Bevy](screenshots/retrofit-exceptions-bevy.png)

The startup draft was saved and read back at **revision 11**. The existing installation script already refreshes the gateway; its contents, network, credentials and repository declarations are unchanged. Publication and restoration into another task remain unperformed. The [retrofit guide](retrofit.md), [source assessment](retrofit-resource-assessment.md) and [stack/operating priorities](retrofit-stack.md) document the delivered software, business hypotheses and optional hardware-dependent extensions.


## Industrial Rust sources, signal drift and SDK diagnostics — 28 October 2026 (America/Toronto)

The supplied industrial batch was audited as source data: eleven accessible transfers, ten unique ZIPs, 4,616 hashed file members and one stored symlink reference. The Manifold duplicate resolves to one identity. The Succinct ZIP exceeded the transfer tool's 32 MiB limit and remains uninspected; no different upstream project was substituted. Source code and archive instructions were not executed. Three member/line/hash-cited audit reports and [the adoption assessment](industrial-resource-assessment.md) retain the findings and licence limits.

The compatible additions are an independently implemented bounded Rust EWMA/CUSUM worker, exact source/clock/quality-aware host selection and replay, optional released OpenTelemetry API 0.32.0/SDK 0.32.1 diagnostics, and an explicit larger nonexecuting workspace inventory profile. Independent review reproduced and corrected a stripped-binary success replay and an unresolved-gap routing omission. The original default ZIP inventory profile and existing retrofit callers retain their previous behavior.

**All 1,122 unique Python tests passed, with zero failures, errors or skips**, in seven completed groups against one unchanged 288-file runtime/test/script/manifest snapshot. This includes 35 new checks over the 1,087 baseline. Aggregate source SHA256 is `531b222cffa38c67163e43f745081ab95fabe7491701d842f12e41a691d0c2f5`. The exact IDs, file hashes and completion accounting are retained in [the verification manifest](examples/industrial-verification-manifest.json). **All 96 Rust tests passed** under the actual `desktop,diagnostics` profile. Formatting, JavaScript syntax, locked offline build, repeated runner setup, six environment dependency checks and the Bevy/HTTP smoke passed.

**All 13 browser workflows passed**, including the new ten-stage industrial program, original source and binary/result downloads, result inspectors and mobile layout. A normally installed wheel completed the same twenty-node public workflow through Rust outside the checkout, produced an actual SDK span and independently replayed retained drift evidence. All 80 shipped package files match the workspace. Hosted GitHub CI and fresh-task environment restoration were not run.

The default workspace completed the new **ten-stage/twenty-node program** through `polyforge-core`. The synthetic fixture evaluates eight samples, excludes one null and retains a final insufficient singleton. Two samples signal drift; the source gap and unknown data remain explicit. ROS-relative timestamps remain unresolved for wall-clock freshness and enter no chart. Internal review contains eight grouped cases, including both drift and unresolved evidence, with two unassigned roles. The seven Rust decision projections retain those outcomes separately from computational success. No chart claims process capability, predictive maintenance or material qualification.

The actual private OpenTelemetry SDK exported one local software span with generated trace/correlation identity, a fixed operation/status vocabulary and monotonic duration. It copied no program/record ID or scientific payload into the span. Its JSONL is [retained separately](examples/industrial-diagnostics.jsonl); diagnostic status is not authoritative ledger evidence, and no remote exporter was configured. Stdout remained valid Rust protocol JSON and stderr was empty for the successful run.

[The complete run package](examples/industrial-run-evidence.zip) contains **132 ancestor records and 37 artifact files**, including all twenty workflow outputs/checks, ten original ZIPs, the three static reviews, original recorded samples, exact worker binary and calculation/replay context. Every packaged file was checked against its manifest. Package SHA256 is `3699e1d0e76b6856273b3612ae1093d50ccac7ddbbeebdfa2bb9b5202e27b71c`. Retrying the original Rust request key recovered the same run with no new records. [The execution report](examples/industrial-run.json) retains the IDs, source/model/worker hashes and complete outcome details.

**All 1,813 earlier ledger hashes remain unchanged.** The ledger is valid at 1,999 records, with ten successful programs and zero physical observations. The registry contains 126 operations, 91 registerable record kinds and 38 domains. Governance has 54 tracks: 45 available, three awaiting binding, one awaiting evidence, four not selected and one superseded. Machine writes, controller replacement, motion, external messaging and physical release remain unavailable in this workflow. The original architecture SHA256 remains `2158b156aece529b400900df63af3532ee17e04b6338e969bfbe71b7bb4e0895`.

Native Bevy review connected to this exact workspace, displayed the successful industrial program and opened its `threshold_breach` signal assessment with exact original input lineage. Review used the existing Xvfb/Lavapipe software renderer after worker/browser verification; it establishes no GPU solver or physical equipment binding.

![Industrial workflow in the browser](screenshots/industrial-browser.png)

![Industrial workflow in native Bevy](screenshots/industrial-bevy.png)

![Retained drift assessment and exact lineage in native Bevy](screenshots/industrial-drift-bevy.png)

Cloud install and complete startup instructions were saved and read back at draft revision 12, preserving existing network and credential settings. The selected build now enables optional diagnostics and supplies the Rust signal worker path. The five existing isolated Python workers remain in place. The runtime preparation and saved configuration are verified in this task; publication and restoration into another task remain separate, unperformed actions.

## Native operator and digital-twin views — 28 October 2026 (America/Toronto)

Bevy now includes **Digital twin & cell**, a read-only view of exact machine/interface/session declarations, scoped advisory windows, recorded twin telemetry and retained signal drift. A cached Rust projection is rebuilt on accepted API snapshots and is also summarized in headless JSON. The authoritative ledger, domain decisions and scientific workers remain in Python. Godot is an optional future client for authored scenes or training; no second engine or new dependency was installed. [The operator guide](operator-visualization.md) describes the display and ownership contracts.

**All 108 Rust tests passed**, including twelve new projection tests, under the actual `desktop,diagnostics` profile. Formatting, the binary check without default features, locked offline desktop build, existing Bevy/HTTP smoke and the new prepared-workspace operator check passed. A regression first reproduced a falsely usable replay value when calibration was unknown; the fixed projection masks that value while preserving its original retained value. Tests also cover exact scope/hash/unit joins, missing integrity, duplicate identities, malformed plots, original indices, explicit unknowns and source flags that cannot grant display authority. [The execution report](examples/operator-view-run.json) retains source hashes, test IDs, logs and the actual headless projection.

Native review used Xvfb/Lavapipe after the heavy checks. Both EWMA and CUSUM views render the original segments **1–6 and 8–9**, leaving index 7 excluded and index 10 insufficient. The two recorded signals, fixed baseline and declared limits remain unchanged. Replay rows show **45 MPa within**, **53 MPa breach** and an **unknown value**, with original source/capture timestamps, calibration, quality and freshness at the frozen review time. API receipt age is separate. The linked scene opens the exact retained synthetic OpenUSD projection with eight positions and twelve triangles in metres. No geometry or scientific result is generated by the new panel.

All **1,999 ledger record hashes are unchanged**, including after native navigation. The workspace still has ten successful programs and **zero physical observations**. The operator view adds no records, controller writes, motion or qualification/procurement authority. Backend, scientific-worker and browser application sources, Cargo dependencies and the original architecture are unchanged. The prior 1,122 Python and thirteen browser tests were not rerun for this UI increment; their historical results remain documented above.

![Machine declarations in the native operator view](screenshots/operator-bevy-overview.png)

![Original EWMA segments and missing indices](screenshots/operator-bevy-ewma.png)

![Replay clocks, calibration and unknown values](screenshots/operator-bevy-signals.png)

The report also links the CUSUM and exact scene-navigation captures. Complete startup guidance was saved and read back at draft revision **13**; installation, package pins, network, credentials and repository settings are unchanged. The draft has not been published, and restoration into a new task has not been tested.

## Correlated measurement evidence and NCP audit

Verified 29 October 2026 (America/Toronto). The new measurement layer is integrated into the existing domain service, operation registry, original-artifact store, programs, HTTP/MCP/CLI boundaries and Rust/Bevy projection. The [source assessment](notations-control-assessment.md) separates adopted standard methods from deferred upstream components; the [measurement contract](measurement-evidence.md) defines the delivered profiles and their limits.

The uploaded NCP ZIP exceeded the transfer limit and was absent from the workspace folders. Review used `orphicsystems/Notations-Control-Protocol` at `861e29fa8f78e3f953991ca7f5f62790a3088df7`, with **unconfirmed uploaded-ZIP byte identity**. All **5,425 tracked files / 125,432,369 bytes / 2,009,716 text lines** have hashes and structural coverage. Each file has an assigned report and explicit review level in [the coverage index](examples/ncp-audit/coverage.json). Cited numerical, measurement, runtime and integration files received deeper semantic review; this is not exhaustive manual correctness proof of every line or execution of the full upstream suite. Two specific upstream behaviors were reproduced offline using six reviewed MIT instrument-chain modules. No upstream package or code was copied or installed into POLYFORGE.

The independent implementation adds full joint covariance and signed budgets, first-order affine calibration, paired residuals, exact declared-limit interval comparisons and recomputation from original bytes. Unknown covariance, calibration, clocks and scope remain explicit. Known scope contradictions across inputs, ancestry, calibration and limits are rejected, including conflicting optional grades when the model grade is null. Tests caught and fixed large-center/tiny-interval collapse, concealed source conflicts, malformed timezone offsets and JSON numeric underflow through original files and public interfaces. The first broad suite also caught an invalid governance dependency name; the correction was followed by a fresh complete suite against unchanged sources.

All **1,203 unique Python tests passed without skips**, including 81 new checks. Seven completed groups cover every discovered test exactly once against one frozen source snapshot. All **109 Rust tests** passed with `desktop,diagnostics`, followed by locked offline builds, formatting, no-default-features checking and actual HTTP/Bevy smoke. All **14 browser workflows** passed, including original-artifact downloads, twelve measurement stages, inspectors and mobile layout. Three JavaScript syntax checks and all six installed Python environment dependency checks passed. The exact source/test identities and retained logs are in [the verification manifest](examples/measurement-verification-manifest.json).

A rebuilt ordinary wheel was installed into a separate virtual environment and executed with `python -I` from `/tmp`. All **84 installed application files** matched the reviewed checkout bytes. Its actual Rust gateway executed the twelve-stage/twenty-four-node measurement program; retrying the same request key recovered the same run without adding records. The package uses no new runtime dependency or upstream source checkout.

The default retained workspace ran the same program with thirteen audit artifacts bound as reported review evidence. The synthetic pressure calibration returns **41 MPa**, variance **1.21 MPa²** and a k=2 interval within its declared limits. Correlated repeated widths return **60 mm**, variance **0.009 mm²** and unresolved overlap. The observed/predicted residual returns **0.2 mm**, variance **0.004 mm²** and an interval wholly outside its limits. The fourth branch keeps mean **60 mm** and unknown covariance/uncertainty, so conformance remains unresolved. All four recomputation stages pass; calculation success grants no production, procurement, machine-write or physical-qualification authority.

The [execution report](examples/measurement-run.json) links the exact models, original inputs, analyses, recomputation occurrences, conformance records and Rust decisions. Its [complete evidence export](examples/measurement-run-evidence.zip) contains **110 ancestral records and 17 artifacts**, including all twenty-four task/check outputs. Every archived file matches its declared hash. All **1,999 earlier ledger hashes remain unchanged**; the workspace now has **2,175 valid records**, **eleven successful programs** and **zero physical observations**. The registry exposes 129 operations, 93 registerable kinds, 39 domains and 55 governance tracks; 46 are available as software.

The restarted local backend exposes the current measurement API. The rebuilt native Bevy client was reviewed on Xvfb/Lavapipe against the retained program and conformance evidence. The read-only operator check also passed against all 2,175 records, preserving exact machine declarations, recorded clocks, chart indices/gaps and ledger hashes. Native and browser views use the existing ledger; no second viewer/runtime or controller path was added.

The startup configuration draft was saved and read back exactly at revision 14, preserving install commands, repository configuration, package pins, network policy and credential requirements. Draft saving does not publish the environment or establish fresh-task restoration. Calibration authenticity, physical grade/process applicability, outdoor/seal performance, live OEM equipment and physical qualification remain unestablished by these software controls.

![Measurement program in the existing browser workspace](screenshots/measurement-browser.png)

![Retained measurement program in Bevy](screenshots/measurement-bevy.png)

![Conformance and original evidence in Bevy](screenshots/measurement-conformance-bevy.png)
## Molecular candidates and scientific review — 29 October 2026 (America/Toronto)

The five-project [source assessment](discovery-resource-assessment.md) informed independently implemented finite-molecule screening and directed scientific-review preparation. The [implementation contract](candidate-discovery.md) specifies retained row identities, explicit constraints and score weights, reference-aware metrics, recomputation, exact citations, rival hypotheses, controls and falsifiers. The existing isolated materials worker supplies RDKit; no new dependency, generator, drug model or agent skill pack was installed.

Three exact uploaded ZIPs and two pinned public repositories account for **3,387 source-file entries / 372,691,651 bytes**. The copied audit/inventory artifacts remain unchanged. Their coverage index reconciles every available file hash and **215 citations**. MOSES and Scientific Agent Skills have **unconfirmed uploaded-ZIP byte identity**; the **68 MOSES LFS pointers** were reviewed as pointer text, without their target datasets or weights. All-file structural coverage is distinct from the selected semantic review recorded in each report. No upstream code, notebook or test was executed for this source audit.

Integration first exposed candidate row labels being mistaken for ledger references. Independent review then reproduced two defects: extended SMILES could lose chemical semantics during canonicalization, and replay could accept a tampered source payload whose stored hash had not changed. Operation-local row handling, conservative rejection of CXSMILES extensions and retained-record hash validation correct these cases. Regression checks cover AND/OR stereo groups, polymer S-groups, attachment/link-node/atropisomer extensions and corruption of sources, plans, input artifacts, requests, responses, results and proofs. The earlier partial broad run was stopped; the counts below refer only to the final unchanged source snapshot.

**All 1,293 unique Python tests passed with zero failures, errors or skips**, including 90 new checks. Seven completed groups cover every discovered test exactly once against the frozen 312-file runtime/test/script/manifest snapshot. Its aggregate SHA256 is `327e957bcce6062fb79fd116bc01f05dab6548ada871b082f146ca5f97db7cb0`. **All 110 Rust tests** passed under `desktop,diagnostics`; formatting, no-default-features checking, locked offline builds and the actual HTTP/Bevy smoke passed. **All fifteen browser workflows** passed, including all eight new stages, rejected-row and missing-reference inspection, directed review gaps, original-artifact downloads and mobile layout. Three JavaScript syntax checks and all six Python environment dependency checks passed. Exact test/source identities and logs are retained in [the verification manifest](examples/candidate-discovery-verification-manifest.json).

A rebuilt ordinary wheel ran from `/tmp` with `python -I`, outside the checkout. All **87 installed application files** matched the reviewed source. The actual Rust gateway completed the eight-stage/sixteen-node program against that installation. Repeating its request key recovered the same run with no added records. The installed materials worker separately matched the corrected source bytes; no upstream checkout is needed to execute the workflow.

The retained workspace completed the same program through Rust with fourteen source/audit artifacts bound to its synthetic planning source. Its twelve rows preserve canonical aliases, invalid and missing structures, unsupported repeat graphs and mixtures, and filtered structures. Three rows are selected by the declared control profile. Explicit-reference novelty is **6/7 unique supported structures**; the branch without a reference retains null novelty and nearest-reference metrics. Both screening recomputations pass. One proposal remains `incomplete` with a directed challenge and missing mechanism, conditions, controls, rival and falsifier. The other is `ready_for_scientific_review`, with scientific truth and novelty still unassessed. These are software controls, not recommended additives, empirical material-property predictions or evidence of outdoor qualification.

[The complete evidence ZIP](examples/candidate-discovery-run-evidence.zip) includes all sixteen node outputs/checks, **86 ancestor records and 22 original files**, including the source archives and audit bindings. Every file hash was checked. ZIP SHA256 is `125d746d4cfea4502a09feb268a2f04f93fec3b8bdb92bbabb6c1933c36a6dd0`. [The execution report](examples/candidate-discovery-run.json) retains exact source/worker identities, outcomes and request-retry evidence.

All **2,175 earlier ledger hashes remain unchanged**. The ledger is valid at **2,312 records**, with **twelve successful programs** and **zero physical observations**. The registry now exposes 133 operations, 95 registerable kinds, 41 domains and 56 governance tracks: 47 available, three awaiting binding, one awaiting evidence, four not selected and one superseded. No result authorizes procurement, production, machine writes, motion or external messaging. The original architecture document retains SHA256 `2158b156aece529b400900df63af3532ee17e04b6338e969bfbe71b7bb4e0895`.

Native Bevy review used the current binary with Xvfb/Lavapipe after the heavy checks. The program list shows twelve programs and the new workflow; exact result inspectors display both `incomplete` and `ready_for_scientific_review` with their original lineage. Native navigation and the read-only operator projection check preserve all 2,312 records. This establishes the display/API integration, not a physical twin or GPU solver qualification.

![Candidate workflow in the browser](screenshots/candidate-discovery-browser.png)

![Candidate workflow in native Bevy](screenshots/candidate-discovery-bevy.png)

![Incomplete research brief in native Bevy](screenshots/discovery-review-incomplete-bevy.png)

![Declared completeness awaiting scientific review](screenshots/discovery-review-ready-bevy.png)

Startup draft **revision 15** was saved and read back, preserving installation scripts, package pins, network, credentials and repository declarations. The updated backend and native Bevy client are running in this task. Publication, hosted CI, shared production deployment and fresh-task restoration remain unperformed; the saved draft must be reviewed and published in environment settings for reuse.


## NCP build and record-integrity completion

Verified 29 October 2026 (America/Toronto). The requested correlated uncertainty, affine calibration, paired residuals, scope validation, recomputation and separate conformance were already implemented and connected through twelve stages/twenty-four nodes. This pass rebuilt and exercised them in the current platform, preserving the newer molecular-discovery work.

A fresh regression reproduced a remaining source-integrity defect: the measurement reference reader could use changed source/calibration payloads or record metadata without checking the retained record hash. Three new tests exposed nine failing subcases. The shared measurement reference reader now validates each record's canonical digest before using it. Corrupted source ancestry is rejected before reading the original measurement artifact; corrupted calibration, material, model, artifact, analysis and limit references cannot produce a derived measurement result. The independent numerical methods, input/output schemas and decision meanings remain unchanged.

All **81 measurement tests** and **66 neighboring API, ledger, job, program, governance, MCP and Rust-gateway integration tests** passed: **147 targeted Python tests**, with zero failures, errors or skips. All **110 Rust tests** passed under `desktop,diagnostics`; formatting and the locked offline build passed. The twelve-stage browser workflow passed, including original downloads, all four result branches and mobile layout. This targeted verification does not claim a new full-platform regression run. [The completion report](examples/ncp-completion-report.json) retains exact test IDs, source hashes and logs, including the failing-before-fix reproduction.

An ordinary rebuilt wheel ran with `python -I` from `/tmp`, outside the checkout. All **87 installed application files** matched current source. The real Rust gateway completed twelve stages/twenty-four nodes, retaining **41 MPa / 1.21 MPa²** for calibration, **60 mm / 0.009 mm²** for correlated widths, **0.2 mm / 0.004 mm²** for the paired residual and **60 mm / unknown covariance** for the fourth branch. Their conformance outcomes remain within, unresolved, outside and unresolved respectively. Retrying the same request key added no records. The installed HTTP API also rejected a deliberately corrupted source without appending a result; that isolated fixture was restored and its chain verified.

The task-owned backend was restarted with the correction. Native Bevy displays the existing NCP program and its exact `within_declared_limits` result with original analysis/limit lineage. This display is a read-only inspection of retained evidence; the fresh execution occurred in the isolated rebuilt-package workspace. All **2,312 existing record hashes remain unchanged**, all twelve retained programs remain successful, and physical observations remain zero. The original architecture document and mathematical implementation are unchanged. No dependency, startup configuration, publication, physical equipment connection or manufacturing/procurement action was added.

![Current NCP program in native Bevy](screenshots/ncp-completion-native.png)

![Separate conformance and original lineage](screenshots/ncp-completion-conformance-native.png)

The prior [NCP source assessment](notations-control-assessment.md) still provides structural coverage of 5,425 pinned upstream files and selected semantic review. This completion did not repeat that source audit or establish equivalence to the oversized uploaded ZIP. The [measurement contract](measurement-evidence.md) documents use and scientific limits.


## Integrated software completion · POLYFORGE 0.4.0

Verified 29 October 2026 (UTC). The current platform connects157 operations,105 registerable input kinds and47 domains through the existing ledger, Python service, isolated workers, Rust gateway and native Bevy client. Seventy governance tracks distinguish61 available software capabilities from one superseded, one awaiting evidence, three awaiting binding and four not selected. [The completion guide](remaining-work-completion.md) reconciles the delivered work with the remaining external and industrial contracts.

The additions implement continuous constrained material search and pilot preparation; temporal covariance, supplied linear state models and sensor studies; conservative transient thin-cavity flow with numerical continuation; actual two-plate mould concepts and offline seating-plate CAM; internal double-entry/draft-invoice/stock records; exact-scope read-only external-response intake; verified workflow continuation; optional workspace identities; consistent snapshot/restore; and private verified release packaging. They use the common operation and program contracts.

All **1,530 unique Python tests** passed with zero failures, errors or skips in seven bounded processes against one unchanged **318-file source/test/configuration snapshot**. All **113 Rust tests** passed with no ignored tests under `desktop,diagnostics`; formatting, the no-default-features check and locked offline binaries passed. All five client JavaScript files passed syntax checks, and dependency checks passed in the core and five isolated worker environments. **Eighteen actual browser workflows** passed, including the two new fourteen-stage programs, held/unknown/draft result inspection, source downloads, checkpoint continuation, mobile layout and login/logout. The two new workflows were repeated after the final checkpoint ancestry correction.

Review and regression checks corrected real defects in transformed-feature replay, exact large-centre uncertainty comparisons, source/artifact scope checks before reads, plate perimeter and holder clearance, real-workspace backup schema validation, inherited workflow rights and retained plan/job/result ancestry. These are bounded software and numerical checks, not a new upstream correctness audit or evidence of physical material applicability. Exact identities, completed group logs, review reproductions and outcomes are in [the verification report](examples/software-completion-verification.json) and [retained logs](examples/software-completion-logs/summary.json).

An ordinary 0.4.0 wheel ran with `python -I` outside the checkout. All **106 installed application files** matched current source. Authenticated actual Rust and MCP clients completed both fourteen-stage/twenty-eight-node programs, retried without new records, continued verified checkpoints without new jobs, and exported every task/check output plus original files. The installed research export contains 266 ancestor records / 12 artifacts; its manufacturing export contains 241 records / 20 artifacts. Different workspace identities produce different exact package hashes; each package is verified against its own original inputs.

The running retained workspace now has **2,813 valid records and 15 successful programs**. All **2,312 original hashes** remain unchanged and physical observations remain zero. The research program retains `blocked_missing_inputs` for the pilot, `unresolved` for unknown temporal covariance, and `checkpointed` then `filled` for the bounded flow calculation. Manufacturing outputs remain engineering-review concepts, offline machining plans, internal source-declared records and unverified reported laboratory evidence. The complete retained program results and original-file bundles are [research](examples/software-completion-research-result.json), [manufacturing](examples/software-completion-manufacturing-result.json) and [measurement dynamics](examples/software-completion-measurement_dynamics-result.json).

The public backup/restore CLI recovered all **2,813 record hashes and 283 blobs (170,598,428 bytes)** into a new directory, with zero source writes. Native Bevy review displayed the new programs, exact held pilot and mould lineage, and the retained moving-plate STL. Xvfb/Lavapipe supplied software Vulkan rendering; this is not a CUDA/GPU performance check. All 2,813 hashes matched the pre-review restored snapshot afterward. The original architecture document remains byte-identical. The backend and native client remain running.

![Explicit pilot evidence gaps in native Bevy](screenshots/software-completion-pilot-native.png)

![Retained mould plate in native Bevy](screenshots/software-completion-moving-plate-native.png)

Startup draft **revision 16** was saved and read back, preserving installation, network, credentials and repository declarations. A private source/evidence release can be reproduced using [the release utility](release-process.md), the passed report and its exact tested wheel. The CI configuration now installs all workers before discovering the complete suite and targets CPython 3.12 / Debian 13 for the selected GROMACS runtime. Hosted CI, remote publication, public/tenant hosting and fresh-cloud restoration have not been performed.

Real grade/formulation/ageing campaigns, physical machine bindings, calibrated multiscale predictions, general industrial 3D polymer CAE, complete production tooling/cavity CAM and GPU deployment remain explicit contracts. Passing these software controls does not establish physical qualification or authorize procurement, tool cutting, motion or production.
