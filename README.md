# POLYFORGE

Orphic Systems' materials research, development and manufacturing engine. Version **0.4.0** connects scientific workers, research models, process planning, manufacturing evidence and commercial qualification through a shared ledger, browser workspace and **Bevy runner**.

The unreleased compound-prediction increment adds exact recipe/process/ageing evidence, five property-response model families and prospective independent-batch confirmation. `polyforge compound-prediction-demo` prepares a connected eight-stage synthetic control. **Actual firm-compound validation still requires measured batch-linked results.** [Implementation and measured pilot](docs/compound-prediction-validation.md) · [Increment verification](docs/compound-prediction-verification.md).

The completed software expansion adds continuous constrained inverse design, pilot evidence preparation, temporal uncertainty and state estimation, checkpointed thin-cavity flow, mould assemblies and offline plate CAM, internal accounting and stock allocations, and exact-scope external report intake. Optional workspace roles, snapshot/restore and verified local release packaging support deployment. [Delivered capabilities and remaining external milestones](docs/remaining-work-completion.md).

`polyforge research-completion-demo` and `polyforge manufacturing-completion-demo` prepare separate fourteen-stage synthetic controls for the common program runtime. They retain held pilots, unknown covariance, numerical checkpoints, draft financials and machining-review limits alongside successful calculations. Use the browser or Rust `polyforge-core run-program` to run them.

The 0.4.0 baseline verification passed **1,530 Python tests, 113 Rust tests and 18 browser workflows**, plus installed-wheel execution, native Bevy review and complete workspace recovery. [Historical evidence and limits](docs/verification.md). The compound increment has a [separate verification report](docs/compound-prediction-verification.md).

The [revised implementation plan](docs/implementation-plan.md) audits 56 workstreams. `polyforge audit-plan` reports their current status and audits retained work orders. Software availability, equipment binding and physical qualification are separate outcomes.

The industrial-source increment adds source-linked **Rust EWMA/CUSUM drift checks**, optional local **OpenTelemetry SDK diagnostics**, and larger nonexecuting ZIP inventories. `polyforge industrial-demo` compiles ten connected stages through the existing ledger and Bevy/browser program runner. [Source assessment and adoption decisions](docs/industrial-resource-assessment.md) · [Setup and connected workflow](docs/industrial-platform.md).

Bevy's **Digital twin & cell** view now brings machine declarations, advisory windows, recorded telemetry and segmented drift charts into one operator workspace, with links to original evidence and retained 3D geometry. [Native operator view and engine selection](docs/operator-visualization.md).

Correlated measurement evidence now adds full joint covariance, declared affine calibration, paired residuals and separate three-way conformance through the same programs, ledger and Bevy client. `polyforge measurement-demo` prepares a twelve-stage synthetic control. [Implemented contract](docs/measurement-evidence.md) · [NCP source audit and adoption decisions](docs/notations-control-assessment.md).

## Unified computational programs

Immutable programs connect the existing engines through named stages, exact source/material identities, explicit result bindings and separate acceptance checks. A program expands the research compiler and domain operations into one worker workflow. The browser's **Computational programs** workspace and Bevy's **Programs** tab expose compilation, execution, cancellation and retained results through the same backend.

```sh
source scripts/env.sh
polyforge program-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
# Alternatively use the same returned plan through Bevy:
runner/target/debug/polyforge-runner --headless --once --run-workflow WORKFLOW_PLAN_ID --wait
```

The synthetic example joins formulation accounting, supply constraints, material discovery and a separately scoped process-reference study. Revisions preserve earlier attempts; run exports include sibling outputs and original evidence. [Platform architecture and program contracts](docs/computational-platform.md).

## Material research, discovery and compilation

Finite-molecule candidate screening and source-linked scientific briefs are now available through the same program runner. `polyforge candidate-discovery-demo` prepares eight stages covering explicit descriptor/structure constraints, retained rejected rows, reference-aware metrics, independent recomputation and directed proposal review. The fixture distinguishes missing evidence from readiness for scientific review; it establishes no material qualification. [Contracts and firm pilot](docs/candidate-discovery.md) · [Five-project source assessment](docs/discovery-resource-assessment.md).

The core research path now compiles a structured material specification into **typed features → grouped property evidence → multivariable models → a proposed experiment batch → a versioned evidence update**. The compiler retains eight passes, explicit diagnostics, sealed intermediate representations and a real dependency workflow.

The material transformer resolves formulation fractions, declared quantities, actual descriptors and bound physics results with their units, composition bases and provenance. Missing composition remains unknown. Independent property Gaussian processes learn responses from multiple material/process features, retaining held-out-group diagnostics, posterior uncertainty and declared kernel/noise assumptions. Acquisition compares target probability or information gain within explicit costs, budgets, feature bounds and pending experiments.

```sh
source scripts/env.sh
polyforge discovery-demo
# Use the returned workflow_plan_id with the running backend:
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

The fixture is explicitly synthetic: two inputs (supplied filler fraction and nominal temperature), two property responses, nine calibration rows, three rows in a held-out preparation group and six unobserved candidate definitions. It exercises the software; none of its numbers is a validated grade, property, recipe or qualification. New real research uses source-linked definitions and actual scoped observations through the same contracts.

[Compiler, models and research-loop contracts](docs/material-discovery.md) · [Material transformer](docs/material-transformer.md)

The external-material learning path now follows **audit → versioned representation → frozen grouped benchmark → matched residual model**. It retains original rows, missing labels, unknown conditions and source identities; source-backed reconciliation creates another revision. An isolated learner handles Morgan fingerprints, RDKit descriptors and retained numeric embeddings beyond the internal GP's 32-feature/256-row limits. Mean, ridge and random-forest baselines share the same frozen identity/source/family split. Simulation-to-reported-experiment models require explicit matching units, identities and pairing conditions.

```sh
bash scripts/setup-materials.sh
source scripts/env.sh
polyforge material-lab-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

The material-lab program exercises 96 explicitly synthetic grade/formulation/process/ageing rows in 48 chemical identity groups, provisional density-transition and diffusion-window analyses, and a separately scoped short water NPT runtime check. It does not represent manufactured outdoor grades or seals. The first industrial pilot should bind exact grade/formulation, lot, process, conditioning and ageing evidence. See [the implementation sequence and pilot contract](docs/material-learning.md), [model contracts](docs/material-models-contract.md) and [thermal workflows](docs/thermal-research.md).

Composite development now adds declared matrix/filler/additive and process grids with optional scoped GP inverse screening. Instrumented trial protocols retain actual-versus-prescribed history, censor bounds and reviewed research feedback. A separate downstream hand-off checks exact application/interface qualification, physical process windows and release evidence before operational alternative review. `polyforge development-demo` compiles a six-stage synthetic control through the same runtime. See [the discovery/development and operations contract](docs/development-platform.md).

Discovery also accepts source-linked material-flow networks, retained site/corridor GeoJSON and explicit disruption scenarios. An optional sourcing gate binds every supplied ingredient grade to the campaign's input rate, destination and evidence age. `polyforge supply-demo` compiles a synthetic hub-disruption example through the same workflow. [Supply and cross-industry context](docs/industry-context.md) documents the static graph calculations and their distinction from live forecasting, delivery commitments and substitute qualification.

## NVIDIA numerical research and scene exchange

An isolated worker now runs actual NVIDIA Warp conduction kernels, Newton rigid-body references, a trained PhysicsNeMo thermal network and OpenUSD scene export. `polyforge nvidia-demo` compiles seven stages into fourteen workflow nodes: runtime probe, six grouped thermal cases, held-out surrogate evaluation, portable numeric inference, a separate Newton trajectory, USD export and synthetic pressure/missing-value replay. Execute the returned workflow through the same backend and Bevy program workspace.

```sh
bash scripts/setup-nvidia.sh
source scripts/env.sh
polyforge nvidia-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

The current runtime is CPU only. The slab, box and fictional cell are declared numerical/synthetic controls; replay is recorded and read only. These results retain source identities, units, missingness, model weights and failures. They do not establish mould filling, a physical plant twin, defect prediction or qualified material performance. [Setup and public operations](docs/nvidia-platform.md) · [Physics contracts](docs/nvidia-physics.md) · [Surrogate contracts](docs/nvidia-surrogates.md) · [OpenUSD and replay](docs/digital-twins.md) · [Resource and license assessment](docs/nvidia-resource-assessment.md).

## Polymer informatics and rheology

The same worker now connects actual CPU LAMMPS reduced-unit polymer references, ALCHEMI geometric neighbors, source-linked viscosity datasets, PhysicsNeMo rheology learning, portable numeric inference, PhysicsNeMo Sym equation checks, exact candidate-to-card viscosity screening and separate MaterialX appearance inspection. `polyforge polymer-informatics-demo` compiles nine stages into eighteen workflow nodes for the existing backend and Bevy program workspace.

```sh
bash scripts/setup-nvidia.sh
source scripts/env.sh
polyforge polymer-informatics-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

The reduced-unit MD trajectory, synthetic Cross-WLF labels, analytic channel and appearance graph keep separate scientific scopes and provenance. No MLIP weights, MD-to-Pa·s calibration, constitutive mixture model or Kokkos/GPU execution is inferred. Existing bounded composite-grid/GP screening remains the inverse-design path; unassigned candidate rheology stays unknown. Low viscosity can increase flash, so a viscosity screen does not establish a qualified molding window. Machine changes remain unavailable. [Primary guide and firm pilot](docs/polymer-informatics.md) · [Rheology model contract](docs/nvidia-rheology.md) · [Appearance assets](docs/material-assets.md) · [Resource and licensing assessment](docs/polymer-informatics-resource-assessment.md).

## Evidence before outsourced development

The internal development OS now links prospective grouped model confirmation, declared residual-machine limits, exact-batch external reports and current supplier quotes before a budgeted toll-development review. External service packets disclose only selected attachments. A durable read-only edge queue preserves source clocks and quality; capacity proposals protect declared paid work and account for machine and operator hours.

```sh
source scripts/env.sh
polyforge development-os-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

This twelve-stage program uses the existing backend and Bevy workspace. Its synthetic confidence stays **on hold**; the fictional paid interval stays protected and an oversized research trial remains unplanned. Lab reports retain non-detects and uncertainty. No supplier message, order, production reservation or machine command is sent. [Development OS guide and pilot sequence](docs/development-os.md) · [External service contracts](docs/external-services.md) · [Cell calendars](docs/cell-planning.md) · [Offline edge buffering](docs/edge-buffer.md).

## Formulation-bound molecular and process screens

LAMMPS now runs explicit matrix/filler populations with a complete pair table, true image-based unwrapped coordinates and retained chain/contact/MSD/stress diagnostics. Model mass accounting binds to the exact formulation and residual-machine screen. Separately sourced SI properties feed an early slit-pressure and slab-cooling check. A frozen simulation policy can require that evidence in the existing toll gate; reduced-unit references remain held for missing engineering calibration and equilibrium evidence.

```sh
source scripts/env.sh
polyforge mix-simulation-demo
runner/target/debug/polyforge-core run-program --program-id PROGRAM_ID --timeout-s 120
```

The new Rust gateway validates ingestion, verifies canonical record/artifact hashes, and orchestrates the same ledger-backed jobs through fixed CLI/stdio commands. The existing transactional SQLite store and scientific workers remain authoritative. Bevy displays the ten-stage/twenty-node control and its retained decisions. [Mix simulation contract](docs/mix-simulation.md) · [Selected stack and Rust transition](docs/stack-selection.md) · [LAMMPS model/analysis](docs/lammps-mixtures.md) · [SI process screen](docs/moulding-screen.md).

## Prototype tooling and dimensional feedback

An isolated CadQuery/OpenCASCADE worker generates a nominal open-box housing and its compensated cavity/core inserts as actual STEP and STL solids. Exact material/process bindings, declared shrinkage, complete shot/projected area, press clearance and CNC stock limits remain linked. Original dimensional CSV rows retain uncertainty, every replicate and unknown measurements. Reviewed feedback can support an immutable design revision with recomputed material/process bindings.

```sh
bash scripts/setup-tooling.sh
source scripts/env.sh
polyforge tooling-demo
runner/target/debug/polyforge-core run-program --program-id PROGRAM_ID --request-key TOOLING_RUN_KEY
```

The earlier eight-stage/sixteen-node insert program also prepares an SVG footprint, HTML review sheet and portable source/CAD package, visible through the existing browser and Bevy workbenches. Its envelope fit remains held for tooling engineering. The new [mould assembly and plate CAM profile](docs/tooling-completion.md) adds declared guides, cooling bores, gating, ejection features and offline seating-plate toolpaths; physical cutting remains unauthorized. [Tooling guide](docs/tooling.md) · [CAD worker](docs/tooling-cad-worker.md) · [Dimensional evidence](docs/tooling-metrology.md) · [Library selection](docs/tooling-stack.md).

## Residual-cell retrofit and auxiliary evidence

The gateway now reads bounded Modbus TCP register/coil maps alongside OPC UA and retained Euromap exports. Explicit vendor status and Unix-clock mappings preserve their declared meaning; unsupported quality, clocks and invalid values remain unknown. LinuxCNC, Machinekit and ROS2 JointState recordings feed unit-aware health checks and internal role assignments for a two-to-five-person rotation.

```sh
bash scripts/setup-gateway.sh
source scripts/env.sh
polyforge retrofit-demo
runner/target/debug/polyforge-core run-program --program-id PROGRAM_ID --request-key RETROFIT_RUN_KEY
```

This eight-stage/sixteen-node program reviews recorded auxiliary evidence and the three provided source archives. Its declared Modbus endpoint is not started or polled by the program. Primary OEM control stays preserved; live auxiliary runtimes and motion drivers remain unbound. [Implementation guide](docs/retrofit.md) · [Modbus contract](docs/modbus-worker.md) · [Auxiliary evidence](docs/auxiliary-telemetry.md) · [Source assessment](docs/retrofit-resource-assessment.md) · [Stack and operating priorities](docs/retrofit-stack.md).

## Start

Python 3.12+ is required; NumPy 2.3.5 is pinned and hash locked. Scientific, OPC UA/Modbus, materials-learning, NVIDIA and CAD dependencies run in separate worker environments. The pinned NVIDIA and CAD CPU profiles target Linux x86_64 and CPython 3.12.

```sh
cd /workspace/PolyForge-Material-Engine
bash scripts/setup.sh
bash scripts/setup-scientific.sh
bash scripts/setup-gateway.sh
bash scripts/setup-materials.sh
bash scripts/setup-nvidia.sh
bash scripts/setup-tooling.sh
source scripts/env.sh
polyforge serve --port 8080
```

The browser workspace is served by that local backend. To add the explicit synthetic review fixture, use `polyforge platform-demo` before starting the service. `polyforge engine-demo` preserves the earlier research/manufacturing example. Neither command contacts a machine or creates physical measurements. Existing records are retained.

The selected cloud setup has the core, all five worker environments and native runner installed. `source scripts/env.sh` selects their executables. No NVIDIA GPU is available on this host; the locked CPU profile does not establish CUDA/RTX execution. The frozen GROMACS runtime targets Debian 13/Linux x86_64; other platforms can set `POLYFORGE_SKIP_GROMACS=1` during scientific setup and supply a compatible prepared runtime through `POLYFORGE_GROMACS_ROOT`. See [adapter setup and contracts](docs/adapters.md).

## Integrated capabilities

| Area | Working software |
| --- | --- |
| Evidence | Immutable SQLite genealogy, integrity hashes, retained original bytes, controlled artifact paths, source-span claims, literal evidence search, inherited permitted uses and portable ZIP packages |
| Scientific tools | Actual PolyMetriX/RDKit descriptors, COSMolKit conformers, PolyConf coordinate construction, PolyTop topology construction, GROMACS preparation/integration and molrs trajectory analysis |
| Material design | Source-linked molecular screening and bounded formulation-grid search with explicit accounting, reactive constraints, unknown fractions and price assumptions |
| Prototype tooling | Actual CadQuery housing/core/cavity solids and STEP/STL, declared press/CNC envelope checks, exact-revision dimensional uncertainty/feedback and source-linked review packages |
| Family physics | Parameter-card Cross-WLF viscosity, single-phase Tait PVT, lumped thermal histories, Kamal–Sourour cure kinetics and uniform-stretch thickness baselines |
| Research | Raw measurement/curve imports, typed material features, grouped material datasets, OLS/Bayesian/GP models, held-out diagnostics, budgeted acquisition and immutable research updates |
| External-material learning | Audited source tables, immutable identity reconciliation, versioned fingerprints/embeddings, frozen grouped mean/ridge/forest benchmarks, portable numeric models and condition-matched simulation residuals |
| Selected thermal workflows | Frozen NPT decks, bounded local GROMACS verification, provisional density-temperature transitions and explicit unwrapped-trajectory diffusion windows |
| NVIDIA references | Actual Warp homogeneous conduction, Newton freefall/contact references, grouped PhysicsNeMo thermal learning and checked portable numeric inference |
| Polymer informatics | CPU LAMMPS reduced-unit references, checked ALCHEMI neighbors, grouped PhysicsNeMo viscosity learning, symbolic channel equation checks and exact candidate/card rheology screening |
| Appearance assets | Resource-free MaterialX document inspection with exact source/material identity, typed values and unresolved definitions; engineering properties remain independently sourced |
| Scene exchange and replay | OpenUSD projections of retained identities/geometry, Bevy previews, recorded signal replay with units, source times, quality, freshness and explicit threshold/missing-value results |
| Supply context | Separate trade aggregates and exact-grade networks, retained site/corridor geometry, shared-capacity bottlenecks, disruption/failure scenarios and optional sourcing constraints in discovery |
| Process routes | 18 distinct route contracts, material form/mechanism checks, intermediates, layers/interfaces, continuous-run segments and material-efficiency accounting |
| Manufacturing | Configured parts/assemblies, exact grades/lots, machines/tools/recipes, work orders, retained cycle outcomes, actual-versus-prescribed analysis and immutable order revisions |
| Development decisions | Frozen prospective model confirmation, grouped coverage bounds, declared machine envelopes, exact verification batches and budgeted toll-development reviews |
| External development | Provider-scoped draft service requests, source-backed quotes/minimums, exact-batch lab reports, reviewed labels and selected disclosure packets |
| Cell capacity | Whole-interval machine/staff calendars, fixed paid commitments, explicit unknown capacity and deferred research work |
| Acquisition | Retained CSV/JSON/XML export mappings and bounded, read-only OPC UA/Modbus acquisition with signal semantics, source timestamps, calibration and freshness status |
| Offline evidence | Durable bounded SQLite outbox, packet/configuration hashes, quality masking and atomic idempotent replay using original capture times |
| Qualification | Application/interface/build scope, frozen confirmation plans, untouched lots, physical evidence criteria, process windows, change assessments, responsible release and transfer packages |
| Business | SKU/tooling/cost/offer scenarios, demand-stage evidence, canonical accounts, supplier alternatives, funding assessments, service records, chemical declarations and shipment-role evidence |
| Orchestration | Bounded async jobs, retained failures/retries/cancellation, dependency workflows with explicit result bindings, CLI and MCP stdio tools |
| Computational platform | Shared engine directory, immutable programs, expanded research stages, material-context and result checks, unified history and complete evidence exports |
| Operator interfaces | Browser forms and operation workbench; native Bevy PBR geometry, molecular scenes and recorded trajectory playback, plus lifecycle/job/evidence views |

All selected scientific adapters perform real library/solver work. Their outputs retain tool versions, inputs, artifacts and origin. Molecular structure hypotheses and MD results are **predictions/simulation**, not measured material properties or application qualification. Parameterized family models require caller-supplied coefficients and justified domains; they do not constitute a filling/forming FEA solver.

## Bevy runner

Rust 1.91.0, Bevy 0.16.1 and the Cargo lockfile are pinned.

```sh
bash scripts/setup-runner.sh --desktop
source scripts/env.sh
runner/target/debug/polyforge-runner
```

The native workbench needs a display and supported graphics stack. Orbit, pan and zoom retained geometry; inspect its original units and artifact ancestry; play trajectories using their recorded timestamps. Playback selects solver frames without generating new simulation steps. See [runner instructions](runner/README.md).

Headless execution needs no display or GPU:

```sh
runner/target/debug/polyforge-runner --headless --once
runner/target/debug/polyforge-runner --headless --once \
  --submit simulate_cure --input cure.json --wait
```

Both interfaces share the backend and persistent IDs. Scientific work runs outside the rendering schedule. Use `--endpoint http://127.0.0.1:PORT` for another local backend.

## Automation and evidence

```sh
polyforge audit-plan
polyforge artifact-put measurements.csv --media-type text/csv --nature reported --use research
polyforge submit describe_polymer descriptor-input.json --wait
polyforge workflow-compile workflow.json
polyforge workflow-run WORKFLOW_PLAN_ID --wait
polyforge mcp
```

`submit`, workflow execution and MCP use the running local API. MCP speaks JSON-RPC on stdio and does not start a second ledger owner. Synchronous `operate NAME INPUT.json` is also available. Operation schemas and endpoint details are in [the API contract](docs/api.md).

Jobs have separate immutable attempt/event/result records. Retry creates another attempt; request keys reject changed input. Workflows stop dependent nodes after a failed predecessor or invalid result binding. Running Python cancellation retains a completed result rather than claiming to terminate a thread. A worker lease permits one job-owning backend per ledger; unfinished attempts become interrupted after a restart.

## Physical and deployment boundaries

The running workspace is single-user and loopback-only, without shared authentication or tenancy. Its ledger is `.polyforge/ledger.sqlite3`; raw files are retained beside it under `artifacts/`. Preserve both when backing up, with the backend stopped. `polyforge --db /path/to/ledger.sqlite3 ...` selects an isolated workspace.

The gateway has been exercised against an actual local OPC UA and Modbus software servers. No physical Engel, robot, instrument or plant endpoint has been contacted. Machine writes remain unavailable; accepting advice does not change a recipe or controller. A real connection requires a selected controller/endpoint, signal mapping, calibration and environment credential bindings.

Physical confirmation, customer/regulatory approval, actual supplier prices and demand, current funding eligibility and carrier authority require their own evidence. Synthetic inputs cannot pass physical qualification. A separate continuum solver and physical machine-write adapter remain unbound. Unselected uploaded projects remain visible in the implementation audit; the working GROMACS integration does not assert that an inaccessible uploaded fork was reproduced.

## Checks and contracts

```sh
source scripts/env.sh
bash scripts/check-platform.sh
```

Optional browser checks use the base environment Python with Playwright and Chromium, outside the backend venv:

```sh
python tests/browser_smoke.py
python tests/engine_browser.py
python tests/platform_browser.py
python tests/program_browser.py
python tests/material_lab_browser.py
python tests/development_browser.py
```

![Native Bevy trajectory workspace](docs/screenshots/bevy-trajectory-03.png)

See [recorded verification](docs/verification.md), [current implementation](docs/implementation.md), [workspace guide](docs/workspace.md), [scientific adapters](docs/adapters.md), [NVIDIA integration](docs/nvidia-platform.md), [physics](docs/physics.md), [design](docs/design.md), [research](docs/research.md), [process routes](docs/processes.md), [gateway](docs/gateway.md), [lifecycle](docs/lifecycle.md), and [artifacts](docs/artifacts.md).

The [original supplied architecture](docs/architecture.md) is preserved unchanged as a design input. Its historical execution claims are distinct from this implementation's checks. The [roadmap](docs/roadmap.md) remains the broader product record; the revised plan and current implementation describe the delivered scope.
