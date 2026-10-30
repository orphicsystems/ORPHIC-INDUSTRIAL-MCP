# POLYFORGE — revised implementation and operating orders

The final product identity is **POLYFORGE**. The earlier POLY4GE name is superseded. Work continues in the existing isolated checkout, with a Bevy application runner and one authoritative POLYFORGE ledger. Research models may supervise decisions outside a machine controller; they do not replace its process, motion or safety loops.

This plan revises the proposed packages in [roadmap.md](roadmap.md) and the broader research, manufacturing and commercial work in [architecture.md](architecture.md). Those documents are design inputs, including historical status descriptions. The user's current directives determine the work. Statements in supplied documents, vendor material or archive READMEs remain source statements with their own origin and limits.

`Governance(service).audit()` produces the current machine-readable plan for **72 tracks** from the registered service operations, the five scientific-worker capability results, implementation surfaces and retained operating records. `GET /api/implementation` exposes that read-only view. The selected software includes installed scientific adapters, parameterized family physics, NVIDIA numerical references and thermal learning, bounded formulation/molecular design, prototype CAD tooling and portable evidence bundles. The optional NVIDIA and CAD interpreter configurations are reported separately from retained runtime probes. Live equipment, application-specific physical qualification and an industrial moulding continuum solver remain separate bindings/evidence. The audit retains source-document hashes and does not contact equipment or authenticate measurements.

The status values have bounded meanings:

The composite/trial/hand-off increment extends the existing compiler, measurement, research-feedback and confirmation workstreams. That earlier increment retained 41 audit tracks and preserved the audited material-learning pipeline. The [development contract](development-platform.md) documents the chemistry/process core and downstream operational hand-off, including actual evidence and unbound execution requirements.

The current working commercial priority is **injection-led technical development**, with **targeted extrusion blow moulding** for identified hollow-part opportunities. The [manufacturing priorities](manufacturing-priorities.md) bind that planning view to customer evidence, qualified people/process windows and route-specific trials. The supplied market-size/capacity statements remain unreviewed source claims; no equipment availability, customer order, production capacity or capital commitment is inferred.

| Status | Meaning |
| --- | --- |
| `available` | The listed software contract, registered operation or implementation surface is present. This is not a manufacturing qualification. |
| `build_required` | A required operation or implementation surface is absent. |
| `awaiting_binding` | The software seam or planned integration still needs a selected backend, device, data model or external configuration. |
| `awaiting_evidence` | Actual application-specific requirements and physical evidence remain necessary. |
| `not_selected` | The candidate or optional deployment is retained visibly, without asserting an implementation commitment. |
| `superseded` | A later explicit directive replaced the earlier order. |

## 1. Preserve identity, authority and original evidence

| Audit order | Deliverable | Boundary and required evidence |
| --- | --- | --- |
| `identity` | POLYFORGE product name and current version | The final explicit identity supersedes the earlier name. |
| `earlier_identity` | Historical POLY4GE directive retained as superseded | It must not become a second current product. |
| `workspace` | Continue the existing isolated repository and reproducible runtime | Do not create another checkout merely to restart the implementation. |
| `ledger` | Append-only material, grade, lot, campaign, execution and decision records | Hash-chain integrity detects changes to recorded bytes; it does not establish that a source or experiment is true. |
| `raw_artifacts` | Retained original bytes, content identity, metadata and parent links | Original instrument, molecular, geometry and solver files remain available alongside derived records. |
| `portable_packages` | Purpose-scoped ZIP of exact ancestor records and original artifact bytes | `export_material_package` retains a downloadable manifest/file bundle; packaging does not confer publication rights or physical release. |
| `source_claims` | Source-linked claim revisions, context and interpretation boundaries | Record source identity/location, extraction method, reported conditions, units, uncertainty and missingness. Keep contradictions and assertions visible. |
| `evidence_index` | Structured evidence search and identity resolution | Search results locate evidence; exact material, grade, method and service conditions determine applicability. |
| `evidence_rights` | Inherited permitted-use metadata and checks on artifact transformation purposes | A local purpose check is not shared-user authentication, a tenancy boundary or a legal-rights conclusion. |

Finish these foundations before importing observations into a reusable training dataset. Sources retain their allowed use and access route. No bulk scrape or external dataset entitlement is inferred from a reference in the architecture. Confidential customer observations must retain their own ownership and use limits.

## 2. Compile and run bounded research work

| Audit order | Deliverable | Boundary and required evidence |
| --- | --- | --- |
| `scientific_compiler` | Family-aware quantity/formulation checks, campaign plans and unsupported-case diagnostics | A ready plan is executable software work, not proof that a physical protocol is suitable. |
| `measurement_ingestion` | Raw CSV import, external dataset audit and identity reconciliation, method/condition bindings, curve-derived features and normalized process histories | Keep original rows, missing labels/conditions, source identities, units, transforms, uncertainty and specimen/lot genealogy; source-reported tables do not create local physical observations. |
| `bevy_runner` | Native interactive and headless operation/evidence workbench | Bevy ECS entities project stable ledger IDs. Expensive workers run outside the render loop. |
| `geometry_views` | Retained geometry, Newton trajectories and OpenUSD scene projections with Bevy previews | Source coordinates, units, transforms, exact ledger identities and timeline remain explicit. Missing geometry/mass stay unreported. USD export is not SimReady validation or physical qualification. |
| `polymetrix` | `describe_polymer` through the selected PolyMetriX worker | Descriptors of an explicit representation are distinct from trained grade-property predictions. |
| `polyconstruct` | `build_polymer` coordinates and `build_polymer_topology` from explicit parameterized monomer/junction artifacts | Topology assembly does not establish force-field applicability or physical polymer-grade identity. Retain the selected component's license evidence. |
| `cosmolkit` | Separately named molecular structure/chemistry analysis | Do not silently substitute one backend's chemical representation or descriptor conventions for another's. |
| `molrs` | Trajectory/structure ingestion and analysis in declared length/time units | Preserve original solver outputs alongside conversions and retain periodic/unwrapped assumptions. |
| `gromacs` | Bounded MD preparation/execution with retained topology, coordinates, force-field revision, inputs and outputs | Fixed-topology atomistic dynamics does not model curing reactions or establish manufacturing performance. Capability probes identify the installed worker; they do not establish the identity of an inaccessible uploaded fork. |

The selected PolyMetriX, PolyConstruct, COSMolKit, molrs and GROMACS backends are installed in this cloud environment. Each is reported from its actual runtime capability response. The worker environment remains separate from the lightweight service, with explicit inputs, bounded execution and retained failures. Installed software does not establish material-model applicability or physical qualification; [adapter contracts](adapters.md) retain the exact selected versions and scope.

The compiler and `market_accounts` workstreams also include [static material-flow and GIS context](industry-context.md): separate aggregate trade evidence, exact-grade networks, shared-capacity disruption analysis and optional input-rate/destination/freshness constraints in discovery. Live feeds, seasonal forecasting, routing and delivery commitments are not included in this software availability classification.

The existing `workflow_dag` workstream now includes [unified computational programs](computational-platform.md): immutable cross-engine stages, expanded scientific plans, explicit result ports, acceptance checks and a shared browser/Bevy program workspace. It reuses the existing worker owner and ledger rather than adding a second scheduler. This extended the then-current 41-track plan.

The [NVIDIA integration](nvidia-platform.md) extends the existing `parameterized_physics`, `models`, `geometry_views`, `read_only_gateway` and `workflow_dag` tracks. A separate hash-locked CPU worker runs Warp 1.18.0, Newton 1.7.0, PhysicsNeMo 2.2.2, PyTorch 2.10.0+cpu and OpenUSD 25.11. `polyforge nvidia-demo` compiles seven stages into fourteen nodes: runtime probe; six thermal cases in three training, one validation and two test groups; supervised thermal learning; portable numeric inference; a separate rigid-body trajectory; USDA export; and synthetic pressure/missing-value replay. The numerical slab, rigid box and fictional cell remain separate contexts. The current host has no NVIDIA GPU; this CPU dependency profile does not establish CUDA/RTX execution.

This is an implemented numerical research and scene-exchange path, not an industrial melt-flow solver, controller emulator or synchronized physical twin. Curator, NIM, Isaac Sim/Lab, Cosmos, RTX rendering and SimReady validation remain unbound; supplied ecosystem and speedup claims are assessed separately in [the source/license review](nvidia-resource-assessment.md). No additional audit tracks or physical capabilities are inferred from those references.

The remaining external inputs for an application-specific molecular study are the exact chemistry and representation; start/monomer/end-group identities and connection map; relevant composition/chain population; parameterized topology, charges and force field; coordinates/box and preparation; observable and sampling protocol; and runtime budget. None is inferred from a commercial grade name whose composition is undisclosed.

## 3. Connect process routes and the recursive research loop

| Audit order | Deliverable | Boundary and required evidence |
| --- | --- | --- |
| `extended_processes` | Material form/mechanism profiles, route compilation and intermediate genealogy | Distinguish melt processing, reactive systems, sintering and machining, including actual preparation/post-cure needs. |
| `multilayer_continuous` | Layer/interface architectures, continuous runs, production segments and material-efficiency accounting | A bonded/tie-layer structure, loose liner and laminate remain different constructions. Production populations retain time/length/lot evidence. |
| `formulation_design` | Bounded ingredient-grid proposals and source-linked molecular candidate screening | Encoded accounting/reactive constraints and declared prices are evaluated; missing prices, undisclosed chemistry and absent property predictions stay explicit. |
| `parameterized_physics` | Source-linked Cross-WLF, single-phase Tait, lumped thermal, Kamal-Sourour cure and uniform stretch baselines; actual Warp conduction and Newton rigid-body references | Caller-supplied parameters, SI units and domain bounds are required. Independent numerical checks do not establish calibration, grade properties or mould-filling physics. |
| `continuum_solver` | A separately selected industrial moulding/process backend | Awaiting a selected applicable solver, adapter, constitutive data, mesh/geometry and boundary conditions. Route validation, MD, one-dimensional conduction and rigid-body motion do not supply mould-filling/packing/warpage physics. |
| `models` | Immutable datasets, versioned numeric representations, fixed grouped inexpensive baselines, matched simulation residuals, process models and a supervised PhysicsNeMo thermal reference | Train-only preprocessing and frozen groups preserve holdouts; equivalent normalized thermal physics cannot cross roles. Numeric model replay rejects changed bytes/extrapolation. Simulation error gates are distinct from physical confirmation and release. |
| `compound_prediction_contracts` | Exact supplied recipes, batch/lot genealogy, property-specific grouped models, interpolation certificates and frozen prospective confirmation | Nine shared operations; synthetic controls cannot establish actual compound validation. See [compound prediction](compound-prediction-validation.md). |
| `actual_compound_confirmation` | Fresh independent preparations and source-backed measured outcomes for the firm's exact application | Awaiting measured firm-compound data. Reported numerical agreement is separate from source authenticity and part qualification. |
| `recursive_research` | Hypotheses, finite experiment acquisition, new-observation iterations and stopping decisions | Retain budget, model revision, uncertainty, reasons and failure/inconclusive outcomes. New data does not silently refit or replace a released model. |

The material-learning implementation follows the user's selected order: audit/reconcile external tables first; retain versioned Morgan/RDKit/embedding artifacts in an isolated learner second; compare mean/ridge/random-forest models on one frozen grouped benchmark third; fit context-matched simulation residuals before selected thermal/trajectory follow-up. These operations extend the existing ingestion, model, GROMACS, geometry and workflow workstreams. The internal small GP bounds are preserved. The [material-learning guide](material-learning.md) defines inputs, configuration, the synthetic executable control and the grade/formulation/process/ageing evidence required for an outdoor pilot.

Thermal protocols retain exact NPT decks and distinguish bounded local numerical verification from unbound external-production preparation. Density-transition and diffusion-window estimates retain their assumptions and unresolved quality gates; they do not certify equilibration or service performance. See [thermal research](thermal-research.md).

The NVIDIA thermal task preserves generated fields or imported missing labels, explicit diffusivity/length/time/temperature units and exact initial/boundary conditions. Its PhysicsNeMo network is supervised, with prescribed initial/end constraints; it is not a pretrained moulding transformer or PINN. Validation selects the checkpoint, positive-time interior test error gates assess thermal evolution, and failed models retain weights/predictions without passing ordinary inference. The test scope remains homogeneous first-mode conduction. See [numerical references](nvidia-physics.md) and [thermal learning](nvidia-surrogates.md).

The process contract includes injection, extrusion blow, injection stretch blow and LSR routes, plus compression blow, multilayer coextrusion blow, thermoforming/twin-sheet, rotational molding, extrusion, RIM, compression/transfer molding, sintering, paste extrusion, machining, coating and lamination. Their forms, mechanisms, required capabilities and intermediates are distinct. A PET preform and its stretch-blow operation, a PTFE powder/sinter route and a melt-processable fluoropolymer route cannot be collapsed into one process label. Typical UHMW-PE is not assigned ordinary injection molding by its polymer family alone.

Commercial A/B LSR development retains exact supplier grade, metering, conditioning, actual thermal/cure history and physical tests. Custom reactive formulation work separately needs composition, equivalents, active/as-supplied bases and evidence about network formation. The synthetic cure proxy and descriptor/MD outputs retain their origins. They do not identify a proprietary formulation or establish chemical conversion, demolding readiness or service life.

The implemented [design contracts](design.md) enumerate caller-declared grade/ingredient grids and screen supplied PSMILES candidates through PolyMetriX. They retain a proposed construction plan without executing it or establishing a synthesis route. Application-specific design still needs ingredient identities, allowed bounds/constraints, disclosed composition, source-linked price context when cost is compared, and physical performance evidence. The [physics contracts](physics.md) additionally need source-backed parameter cards, justified assumptions, temperature/shear/pressure/history or stretch inputs as applicable, calibration and independent validation. These inputs are distinct from the working software operations.

## 4. Bind one application, confirm it and prepare transfer

| Audit order | Deliverable | Boundary and required evidence |
| --- | --- | --- |
| `application_interfaces` | Application exposure/operating limits, interfaces, load cases and exact build revisions | Claims bind the tested assembly, ports, seals, mounting, fluid/optical/RF configuration and grade revisions. |
| `confirmation_contracts` | Frozen candidates/models, untouched confirmation lots, physical criteria, process-window assessment, explicit release and transfer package | Exact assembly/part/grade/machine/tool/recipe context, method, units, conditions and uncertainty must match. Both training and inspected holdout lots are excluded from new confirmation. |
| `physical_campaign` | Actual application-specific campaign and scoped responsible disposition | Awaiting the real requirements, production/metrology context and physical evidence. Software availability does not satisfy this order. |

The first application can be the reservoir closure/port/seal assembly described in the roadmap, with an outdoor enclosure as a related application. The same contracts also retain UAV/robotics spray hardware, housings, covers and soft/sealing parts; precision/semiconductor fixtures and handling parts; and medical or food-contact applications where separately scoped requirements apply. None receives a generic outdoor, IP67/IP68, chemical, UV, medical, food-contact, ESD, purity or cleanliness approval from a material-family label.

The application campaign requires:

1. Exact part/assembly revision, geometry, critical dimensions and interface configuration; intended customer/use and applicable requirement revisions.
2. Fluid/contact chemistry, temperature, pressure/vacuum/venting, environmental exposure, intended life, loads and numerical failure criteria with methods/conditions. UV hours are not converted automatically to outdoor years; trapped-fluid freezing remains an explicit assembly/load case.
3. Exact material/colour/additive/formulation grade revision, supplier, lot rules, conditioning/drying/preparation and disclosed unknowns.
4. Actual machine/controller, tool/cavity, recipe and processing-domain bounds; auxiliary, thermal and metering capability where relevant.
5. Measurement/calibration evidence, specimen genealogy, test sensitivity, uncertainty, deviations, failed results and independent experimental units.
6. Frozen model/candidate and untouched confirmation lots/setups, followed by actual physical functional results. Boundary evidence is required for a process window; a nominal passing point is insufficient.
7. Named responsible release actor and rationale, exact acceptance scope, change triggers and retained transfer/inspection records. Regulatory/customer approval remains a separate applicable requirement.

Qualification models must bind the same machine, tool, part, recipe, assembly and grade as the planned scope. Confirmation proposals must bind that model and cannot carry another order's context. A released operating window must have the exact release scope and the same qualification plan; a passing result for another configuration or another protocol cannot be borrowed.

## 5. Make the commercial and service work reviewable

| Audit order | Deliverable | Boundary and required evidence |
| --- | --- | --- |
| `sku_economics` | Exact configured SKU/claim scope, manufacturability screens, tooling options, cost/offer revisions and transparent economics | Separate planned yield, variable/order costs, amortized tooling, contribution and full new-tool cash assumptions. A clamp-force screen does not establish a feasible production cell. |
| `market_accounts` | Canonical account/aliases/sites/roles, demand-stage evidence and supplier alternatives | Published information and application hypotheses do not become an RFQ, order or customer approval. Alternate grades need exact-scope change assessment and requalification. |
| `funding` | Applicant/site/project/current-call criteria and support/cost allocations | Unknown eligibility stays unknown; combined support cannot over-allocate one cost. Approval and payment need retained evidence and are distinct from anticipated funding. |
| `services_shipments_chemicals` | Measurement-service work orders, scoped logistics-role evidence and chemical declarations | Service inputs/outputs/calibration remain linked. Shipper/coordinator/carrier roles differ; no shipment booking is performed. Chemical non-detects retain analytes, limits, units and source scope. |

Required commercial inputs are the actual legal account/site and purchasing/design roles; the customer requirement and permitted changes; exact SKU/quantity/configuration; supplier/tooling quotes or declared assumptions with dates/currency/bases; and actual demand-stage evidence. The firm may assess scenarios before these are complete, but it must label the assumptions.

Funding requires the legal applicant and its relevant history, project/site jurisdiction, current program/call revision and authoritative source date, explicit criterion results and explanations, cost identities, existing committed support, request allocation and any approval/payment evidence. A local source assertion is not an externally verified eligibility or cash-availability conclusion. Shared cost identifiers are needed to detect the same invoice/work package across assessments.

A measurement service additionally requires its exact method, role, instrument/calibration context, input/output artifacts and limits of interpretation. A logistics offer additionally requires the actual scope, responsible role and applicable carrier authorization evidence where a carrier role is claimed. This implementation records evidence; it does not claim carrier authority from a label, file an application or make an external booking.

## 6. Bind acquisition and expose the local workflow

| Audit order | Deliverable | Boundary and required evidence |
| --- | --- | --- |
| `read_only_gateway` | Retained EUROMAP export, bounded OPC UA acquisition and recorded scene/signal replay | Preserve measured/reported/setpoint semantics, source timestamps, calibration, freshness and missing/bad/stale samples. Replay makes no live connection; threshold comparisons are not quality or maintenance predictions. Robot handshake interfaces are not assumed to be telemetry. |
| `live_gateway_binding` | Selected physical machine/instrument connection | Awaiting actual endpoint, supported controller/protocol, signals, calibration and environment credential bindings. Current capability is local/read-only testing. |
| `bounded_commands` | Optional supported supervisory set-point transport | Awaiting a real command adapter and operating contract. `apply_machine_change` currently returns a denial. External ML does not replace the core controller. |
| `workflow_dag` | Dependency-plan compile/submit, explicit result bindings and retained attempt lineage | The dedicated workflow endpoints are separate from ordinary service operation names. Failed predecessors must not execute dependent work. |
| `mcp_interoperability` | Local stdio tools for evidence, records, registered operations and workflow integration | Local tool surfaces do not imply a live NCP, State-Ledger, GaugeLink or Industrial Twin deployment. |
| `shared_auth_deployment` | Optional future authenticated shared runtime | Not selected for the current single-owner loopback deployment. Authentication, tenancy, roles, credential management and deployment need a separate contract before shared access is claimed. |

The exact acquisition inputs are a declared equipment/source identity and controller revision; an actual supported read-only endpoint or original export; parameter-to-signal mappings with location, quantity kinds and units; measured/reported/setpoint semantics; sampling/timezone/freshness policies; calibration records or explicitly unverified status; and environment variable **names** for credentials. Secret values do not belong in ledger records. No known live endpoint or credentials are supplied by the architecture.

The [OpenUSD/replay contract](digital-twins.md) binds source geometry and declared transforms to exact asset/work-order/signal identities, retaining stage units and source-linked unknowns. Recorded gateway snapshots or cycles produce inspectable threshold/freshness results and time-sampled scene attributes; cycle association times do not become invented sensor timestamps. Missing/bad/stale numeric data are blocked, with original values/quality retained. The ledger remains authoritative. Replay reports `synchronization_status: not_live` and has no trained defect or predictive-maintenance model.

A future command binding additionally requires documented permitted set-points and units, bound machine/tool/recipe scope, controller-supported write/acknowledgment semantics, operating-envelope and maximum-step limits, responsible authorization, conflict handling and rollback/recovery policy. Registering a proposed adjustment or accepting an advisory disposition does not execute it.

## 7. Keep unselected archives visible

| Audit order | Current disposition |
| --- | --- |
| `polymer_archive` | Not selected. The supplied archive exceeds the transfer limit and its exact source identity/operation remains unassigned; the filename is not an integration contract. |
| `fluid_archive` | Not selected. The supplied archive exceeds the transfer limit and its exact model/identity remains unassigned. A generic fluid visualization is not assumed to model polymer molding. |
| `polymer_builder_reference` | Exploratory reference. The supplied README explicitly calls the stretching demonstration unrealistic, and no license was identified. It is not the default scientific backend. |

These are retained decisions, not requests for the user to repeat work. The selected PolyConstruct/GROMACS/analysis pipeline and Bevy runner can proceed independently. An additional archive becomes a backend only after a concrete supported operation, identity/version, usage rights and appropriate scientific scope are defined.

## Auditing and revising operating work orders

`audit_work_orders` accepts an optional list of work-order IDs and retains a `work_order_audit` record. It checks part/tool/grade/lot/assembly/machine/recipe consistency, optional build/SKU binding, declared origins, cycle outcomes, missing actual quantities, unit compatibility and measurement context. Missing origin stays unknown; a physical order label cannot erase synthetic material ancestry.

The report keeps **planned part quantity**, **completed-cycle count**, **rejected/interrupted counts** and **nominal cavity-output estimate** separate. The estimate is completed cycles multiplied by declared cavity count; it is not inspected production yield. `accepted_quality_quantity` remains unknown. Completing enough cycles to reach a planned target does not complete an accepted manufacturing order.

`revise_work_order` takes `{work_order_id, changes, actor, reason}`. It validates a new planned configuration and appends a new Manufacturing `work_order` whose parent and `supersedes` field identify the prior revision. Existing cycles remain bound to their original order ID. It rejects arbitrary status/actual-history edits, unchanged revisions, inconsistent grade/tool/recipe/configuration changes and missing actor/reason. Nothing in this operation edits historical records or changes a machine.

`audit_implementation` retains the current implementation report with its input-record ancestry. The read-only `.audit()` view does not append an audit. Repeating either kind of review does not create physical evidence, approve a product, widen a process window or publish a commercial offer.

## Material discovery compiler increment

The scientific_compiler, models and recursive_research orders now include the connected material research path. `material_definition` and `feature_schema` compile into provenance-bearing feature tables; a `discovery_spec` passes reference, quantity/method, chemistry, feature, evidence/group, model-binding, lowering and sealing checks. Ready compilations create actual workflow plans for grouped datasets, independent multivariable Gaussian processes and budgeted candidate acquisition. `advance_material_research` appends selected new evidence into a fresh specification while preserving inspected holdout groups and pending work.

This extends the existing 41 workstreams. It leaves manufacturing dataset semantics intact. The transformer is deterministic typed representation processing; the learned GP response layer does not imply a pretrained neural transformer, a chemical synthesis route, a causal mechanism or physical qualification. Contracts and executable synthetic commands are in [material discovery](material-discovery.md) and [material transformer](material-transformer.md).


## Development evidence, external services and residual capacity · 2026-10-28

Four additional workstreams connect the existing materials pipeline to bounded toll-development review, external service evidence, residual-cell capacity proposals and offline read-only capture. The earlier 41 workstreams retain their scope and binding/evidence distinctions. The current total is 45.

`development-os-demo` compiles twelve stages into twenty-four nodes in the existing runtime: declared machine fit, frozen prospective model confirmation, selected service disclosure, exact-batch report intake/review, a held toll gate, a recorded hold, protected paid capacity, original-clock edge retention/replay/retry and an internal evidence package. The existing molecular, rheology, composite, benchmark and qualified material hand-off programs remain available.

The procurement check uses conditional model probability together with a lower confidence bound on grouped confirmation coverage, explicit RMSE limits, exact formulation/process/ageing applicability, an identified verification batch, source-backed minimal lab evidence, machine limits and a current all-in quote. Unknown costs, minimums, conditions or machine demands keep the review held. It supports the existing small GP model contract; a neural surrogate or molecular reference does not acquire procurement authority by being installed. Synthetic examples cannot pass the gate. A ready result permits a responsible bounded-development review; sending an order and releasing production are separate actions.

External testing and toll-compounding claims remain source declarations. No vendor name proves accreditation or capacity, and no universal compounding minimum is assumed. The original PLC stays the real-time controller. Software does not establish process safety, real machine availability, certified material properties or commercial profit. See [the implemented OS contract](development-os.md).


## Molecular mixtures and Rust evidence boundary · 2026-10-28

Two further workstreams bring the total to 47: formulation-bound molecular/process screens and a typed Rust validation/ingestion/orchestration gateway. The [implemented mixture contract](mix-simulation.md) composes an actual multicomponent LAMMPS reference, retained trajectory diagnostics, a separately sourced SI slit/cooling screen and the existing procurement evidence checks. A required uncalibrated molecular screen keeps the toll review held. The [stack selection](stack-selection.md) records which libraries are reused and which require a concrete future contract.

Rust owns the new fixed ingestion/orchestration boundary and verifies canonical record/artifact bytes. Existing Python domain validation, the transactional SQLite evidence store and the bounded job/workflow owner remain authoritative. This is an incremental transition, not a completed database rewrite. It adds no competing ledger or queue, new mechanical machinery, machine commands, provider messages, bookings or accounting integration. The previous programs, lab/batch/calendars, read-only edge path and original architecture design input remain preserved.


## Prototype tooling and dimensional development

Two additional workstreams bring the current total to **49**: `prototype_tooling` and `dimensional_tooling_feedback`. The [tooling module](tooling.md) adds actual fixed-template CadQuery/OpenCASCADE housing, cavity and core solids, source-bound shrinkage, complete shot/projected-area compatibility, separate nominal-wall process screening and declared press/CNC envelopes. Original STEP/STL bytes and manifest, three Bevy scenes, dimensional CSV evidence, an SVG footprint and HTML review sheet share the existing ledger/jobs/program runtime.

The eight-stage/sixteen-node control retains a known outside-tolerance dimension and a missing measurement, with review-only correction feedback. Explicit immutable design revisions can bind that assessment; geometry changes rerun exact material/machine/process checks. Every supplied replicate and uncertainty/context remains inspectable. The [library assessment](tooling-stack.md) selects one functioning CAD kernel rather than installing several competing front ends. Full mould-base, gate/runner, cooling, venting, ejection, fastener and fixture engineering, CAM/postprocessing and physical cutting release remain unbound. Existing molecular, learning, manufacturing and external-service programs stay intact.


## Residual-cell augmentation and engineering sources

Three additional available software tracks retain original engineering ZIP inventories (`engineering_source_audits`), bounded actual Modbus reads with explicit vendor quality/clock mappings (`read_only_modbus`), and recorded auxiliary review with internal operator-role assignments (`auxiliary_retrofit`). The equipment-binding, physical-evidence and motion-command requirements remain separately visible. See [retrofit implementation](retrofit.md) and [the operating priorities and stack](retrofit-stack.md).

The first commercial emphasis remains short-run/bridge injection in exact engineering resins, rapid inserts and materials-to-part evidence. Proposed regional demand, lead times and competitive advantages are hypotheses to test through the existing demand, quote, service and calendar records. They do not establish qualified production, orders or available machine hours. Optional FPGA I/O, serial/MQTT/S7/FOCAS bridges, robots and secondary controllers require selected devices and evidenced interfaces; a framework name does not bind those capabilities.


## Industrial sources, fixed-baseline drift and software diagnostics · 2026-10-28

Two additional software tracks provide independent bounded Rust EWMA/CUSUM checks over exact auxiliary recordings (`fixed_baseline_signal_drift`) and optional local OpenTelemetry SDK traces (`rust_software_diagnostics`). Frozen baseline declarations, source clocks/quality, gap resets, retained worker binary/result identity and independent replay feed the same internal exception review. The ten-stage program preserves both drift alerts and unresolved source evidence.

The explicit larger workspace inventory hashes all ten accessible unique Rust source ZIPs without executing their contents or following links. The duplicated Manifold source is counted once; Succinct remains uninspected after the transfer limit. Licence/implementation findings and selected versus deferred integrations are recorded in [the source assessment](industrial-resource-assessment.md). Primary machinery, robot/IIO device bindings and material qualification remain separate evidence requirements. See [the workflow guide](industrial-platform.md).


## Measurement evidence and molecular candidate review · 2026-10-29

The [correlated measurement layer](measurement-evidence.md) adds declared joint covariance, source-linked affine calibration, paired residuals, original-input recomputation and within/outside/unresolved interval comparisons. Unknown uncertainty and scope remain explicit; computed conformance does not establish physical qualification. This brought the preceding plan to 55 tracks.

The `molecular_candidate_discovery` track now provides finite-molecule descriptor/SMARTS screening, explicit weighted objectives and reference metrics, exact worker replay, and directed source-linked scientific briefs with controls, rivals and falsifiers. It reuses the existing isolated RDKit worker, materials/model contracts and program runner. The [implementation guide](candidate-discovery.md) and [five-project assessment](discovery-resource-assessment.md) distinguish delivered standard methods from deferred generators, models and agent frameworks. Grade/formulation/process/ageing evidence remains the first pilot; molecular scores and declared brief completeness do not grant qualification or procurement authority.

The current 56-track audit reports 47 available, three awaiting binding, one awaiting evidence, four not selected and one superseded. Query `/api/implementation` for current retained evidence and counts after later changes. [Final verification](verification.md) records the executed checks and remaining physical/environment boundaries.


## Remaining software integration · 29 October 2026

Version 0.4.0 adds fourteen separately bounded tracks and connects the research and manufacturing additions through the existing operation/program/runtime path. The current checkout audit has 70 tracks: 61 available, three awaiting binding, one awaiting evidence, four not selected and one superseded. Availability describes software and selected runtime presence; it does not establish plant connectivity or physical qualification.

Delivered additions include continuous constrained inverse search, prospective pilot evidence templates, temporal covariance/state/sensor calculations, conservative transient thin-cavity filling and numerical continuation, two-plate mould concepts and offline seating-plate CAM, internal double-entry/draft-invoice/stock records, bounded external response intake and replay, verified workflow continuation, optional workspace identities, snapshot/restore and verified local release packaging. Both new synthetic controls contain 14 stages / 28 task/check nodes. The original programs and records remain separate and retained.

[The completion guide](remaining-work-completion.md) reconciles delivered scope against remaining contracts. General industrial 3D polymer CAE, complete production tooling/cavity CAM, calibrated material models, real lab/grade/lot evidence, physical controller binding, GPU deployment, public/tenant hosting, external commerce and publication are explicitly separate. Implemented reference methods and draft records do not count as completing those contracts. [Verification](verification.md) records fresh executed checks and retained source identities.
