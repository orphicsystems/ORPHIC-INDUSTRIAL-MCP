> Design record from the supplied architecture and subsequent product discussions. For current implemented capabilities, see implementation.md.

# Orphic Systems: implementation and utility of the supplied polymer software

## Recommendation

Use Bevy as the Rust application runner, connecting specialist components through POLYFORGE's scientific operations and evidence contracts. Orphic should own the grade/formulation/process model, customer requirements, dataset revisions, decisions and manufacturing transfer package. The external packages should perform bounded chemistry, construction, simulation, analysis or visualization jobs.

For the current firm use case, prioritize **commercial-grade selection, formulation/process learning and traceable customer deliverables**. Molecular simulation is a valuable second workstream for questions involving chain structure, interfaces and transport. It does not, by itself, provide an economical route to qualifying a seal, an enclosure, an ESD tray, or a semiconductor-equipment component.

This is an implementation recommendation from the supplied material, not an independent correctness or scientific-validation verdict. No third-party builds, installs or tests were performed for this assessment.

## How the projects fit

| Component | Proposed role | Utility for Orphic | Implementation priority |
| --- | --- | --- | --- |
| **PolyMetriX** | Python descriptor worker for explicit polymer representations; optional published-data importer | Structural screening, backbone/side-chain features, exploratory polymer–additive comparisons, features for future structure–property models | **First molecular software adapter.** Keep descriptors separate from trained property predictions. |
| **PolyConstruct** | Polymer coordinates, conformational ensembles and topology preparation | Converts a defined molecular research hypothesis into inputs for an MD study; its PolyBuild tool explicitly interfaces with GROMACS | **First construction adapter for an MD pilot.** Pick one chemistry and a parameterized force field. |
| **GROMACS** | Versioned, asynchronous atomistic simulation worker | Molecular structure, packing and transport studies; potentially temperature-series research with appropriate models | **Selective research backend.** Preserve force fields, actual solver inputs and trajectories. Do not treat a fixed-topology run as a cure-reaction model. |
| **COSMolKit** | Molecular chemistry, identity, structure inspection, descriptors and depiction through Python/Rust/WASM | Useful for monomers, additives, solvents and explicit chemical structures; later browser-side structure tools | **Optional chemistry service.** Add for an identified workflow; its API is not automatically a drop-in replacement for RDKit-dependent tools. |
| **molrs** | Molecular frames/topologies, file conversion and trajectory analysis | Reusable ingestion and analysis of atomistic research data; bridges native/Python/browser representations | **Add when trajectory workflows recur.** Distinct responsibility from the chemistry service. |
| **Bevy / Bevy MD Sim** | Bevy application runner for interactive work, headless execution, job coordination and molecular/process scenes; the uploaded MD application supplies interaction ideas | Unified research application, execution monitoring, replay, molecular interaction and presentation of retained simulation outputs | **Runner foundation from the outset.** Add richer molecular views progressively; keep the uploaded application's custom physics distinct from selected scientific workers. |
| **polymer-builder** | Exploratory chain assembly and visualization ideas | Helps explain construction workflows and prototype molecular interaction UX | **Research reference.** Its own README explicitly describes the stretching demonstration as unrealistic. |
| **Polymer** | Additional candidate whose specific role remains unassigned in this assessment | Potential utility should be mapped to a concrete construction, simulation, analysis or UI operation rather than introduced as another platform | **Defer selection.** No implementation commitment based on the filename alone. |
| **fluid-simulation** | Candidate for the separate continuum/process or visualization layer, depending on its actual model | Could support process understanding only if it represents the needed material physics and boundary conditions | **Defer selection.** Generic fluid motion or visual effects cannot be assumed to model polymer molding. |

The GROMACS recommendation describes the established engine role and PolyConstruct's documented connection to it. It is not a verdict about the exact uploaded GROMACS fork. The uploaded `Polymer` and `fluid-simulation` contents were not available through this session's file-transfer interface, so their specific implementation is deliberately not characterized.

## The business value by workstream

### 1. Commercial LSR, seals and gaskets

The immediate useful system is a grade/formulation/process comparison tool with supplier specifications, A:B metering context, actual cure and thermal histories, specimen lineage, compression/tensile/tear/compression-set results, and application-specific aging or service conditions.

Use chemistry descriptors when the relevant composition is known. For proprietary commercial A/B products, retain grade identity and disclosed attributes; molecular detail should remain unknown where it is unknown. A monomer representation does not determine filler content, inhibitor behavior, network defects or compression set.

The deliverable is a ranked set of material/process options with a clear body of supporting measurements and next experiments. Crosslink-network generation and reactive modeling would be separate future capabilities. Neither attaching monomers nor running a conventional fixed-connectivity MD trajectory establishes silicone cure kinetics.

### 2. Thermoplastics, packaging and precision parts

PolyMetriX can enrich a structure-based screening dataset. Grade descriptors, molecular-weight distribution where available, reinforcement, recycled content, drying, processing conditions and measurement methods are additional inputs. A polymer's repeat unit cannot distinguish every commercial grade or process history.

PolyConstruct and GROMACS are useful when the question is genuinely molecular: how chain architecture, additives, packing or interfaces affect a chosen molecular observable. Their outputs can become research evidence and model features.

For molding and forming, Orphic still needs a separate process-model layer for rheology, PVT behavior, heat transfer, cooling/crystallization and geometry/tool/machine context. Detailed injection/blow molding work requires the appropriate continuum or commercial process solver. An attractive fluid animation does not fill that role.

The business deliverable is a material/process shortlist and a transfer package suitable for discussion with a supplier, laboratory or manufacturing partner.

### 3. Semiconductor and photonics components

The strongest early utility is evidence organization and alternate-material assessment: exact grade and lot, chemical service, operating conditions, dimensional stability, cleanliness/outgassing/extractables requirements, measurement methods and application scope.

Molecular chemistry and simulation can support targeted hypotheses. They cannot replace the application-specific evidence needed to select or qualify a PFA/PVDF/PEEK/PI/silicone component. Do not infer purity or customer qualification from a nominal chemical family.

The deliverable is an application-specific evidence dossier with explicit unresolved requirements, rather than a generic material score.

## Integration architecture

```mermaid
flowchart TD
  R[Bevy runner: interactive or headless] --> P[POLYFORGE compiler and evidence ledger]
  A[Requirements, grades, lots and formulations] --> R
  P --> C[Optional chemistry and descriptor workers]
  C --> C1[PolyMetriX / existing RDKit workflows]
  C --> C2[Optional COSMolKit]
  P --> B[PolyConstruct structure and topology preparation]
  B --> G[GROMACS simulation worker]
  G --> T[Trajectory and analysis artifacts]
  T --> M[Optional molrs analysis / conversion]
  P --> E[Manual experiments and instrument imports]
  M --> D[Dataset and model revisions]
  E --> D
  D --> N[Candidate selection and next experiments]
  N --> P
  P --> V[Scoped comparison and transfer package]
  T --> U[Bevy molecular and process views]
  U --> R
```

Keep one authoritative owner per operation. COSMolKit and molrs overlap in molecular parsing, conformers and force-field-related functionality; importing both does not require using both for every calculation. Record which backend produced each result and preserve conversions between representations.

The Bevy runner can call the current Python foundation through a versioned service or worker interface. Rust libraries can be linked selectively or exposed through isolated workers. A broad rewrite of POLYFORGE in Rust is unnecessary to obtain their utility. Existing RDKit-dependent packages can keep RDKit while COSMolKit supplies a separately named operation.

## Bevy runner design

Use one shared Rust application core with two deployment modes:

- **Interactive runner:** Bevy's window/event loop, scene rendering, picking, charts and operator controls. Display molecules, formulation relationships, experiment status, process histories and trajectory playback. Native desktop is the first complete runner target; a browser/WASM client can follow.
- **Headless runner:** a Bevy app with a schedule runner and the required non-rendering plugins, for local workers, scheduled research jobs, replay and batch operations. Rendering and GPU availability are optional capabilities.

The runner owns ephemeral ECS state and coordinates work. POLYFORGE's ledger remains authoritative for persistent material, campaign, execution and evidence revisions. Bevy entity IDs are session-local handles; attach stable domain IDs instead of persisting entity handles as scientific identity.

Suggested plugin responsibilities:

| Plugin | Responsibility |
| --- | --- |
| `WorkspacePlugin` | Material, formulation, batch, specimen and campaign views linked to persistent IDs |
| `OperationPlugin` | Typed operation requests, prerequisites, execution attempts, progress, cancellation and outcomes |
| `EvidenceBridgePlugin` | Fetch immutable records, submit result packages, retain lineage and refresh ECS projections |
| `ChemistryPlugin` | Named molecular operations through PolyMetriX/COSMolKit or existing RDKit workers |
| `MolecularJobPlugin` | PolyConstruct preparation, GROMACS dispatch and selected molrs analysis operations |
| `ProcessPlugin` | Geometry, machine/tool context, thermal histories and separately selected process-model adapters |
| `ScenePlugin` | Molecular/part rendering, picking, overlays and retained trajectory playback |
| `ReplayPlugin` | Reconstruct an execution from retained inputs, numerical settings and recorded outcomes |

Use an explicit operation flow: **receive → validate contracts → dispatch → collect → persist evidence → update views**. Display live progress separately from final persisted results.

Keep expensive Python calls, MD jobs, file parsing and trajectory analysis outside the render/update thread. Use bounded asynchronous tasks for local work and worker processes or a remote scheduler for substantial jobs. A GROMACS simulation should remain a versioned solver job with progress and output artifacts; the Bevy frame loop is not its integration timestep.

For native execution, a worker bridge can launch external programs and exchange retained files. A WASM runner must submit native solver jobs to a backend; it cannot assume local subprocess, unrestricted filesystem or GPU-compute capabilities. Both modes should use the same operation envelopes and result contracts.

Where Orphic implements its own dynamic numerical models in Bevy, give them explicit timestep, units, boundary conditions, numerical method and random seed. Scientific advancement should be independent of rendering frame rate. Record the distinction between interactive manipulation, a synthetic preview, a solver execution and a replayed trajectory.

Suggested operation components include `OperationId`, `ExecutionId`, `InputArtifactRefs`, `BackendRevision`, `ExecutionStatus`, `Progress`, `ResultArtifactRefs` and `FailureReason`. An execution can succeed, fail or be cancelled; the scientific outcome can separately fail a property criterion or remain inconclusive.

The initial runner milestone is a complete interaction: **select campaign → inspect formulation → submit worker job → monitor progress → inspect result and provenance → replay or compare**. This can reuse the current Python backend and ledger while the Rust runner grows.

## Implementation packages in dependency order

### Package 0 — Establish the Bevy runner

Create the shared application/plugins with interactive and headless entry points, stable domain IDs and a bridge to the existing POLYFORGE API. Implement campaign selection, operation submission, job status and a result/evidence inspector first. Start molecular scenes and detailed process views as incremental plugins, without delaying the usable research workflow.

### Package 1 — Make real grade and measurement data usable

Extend the existing foundation with retained raw files, source/specification revisions, lot-specific data, process-history references, measurement conditions and transformation records. Make source permissions and customer/project ownership flow into derived datasets.

Deliver an application-specific material comparison and evidence package. This is useful to Orphic even before molecular simulation is connected.

### Package 2 — Add a polymer feature worker

Add a `describe_polymer` operation around a coherent pinned PolyMetriX package. Use a Python worker environment separate from the lightweight orchestration service.

Inputs should include a material-definition revision, an explicitly supported representation, descriptor configuration and permitted data uses. Outputs should include descriptor names/units/values, package and chemistry-backend versions, representation identity, failed/unsupported features and applicability limitations.

Store descriptors as derived features. A separate model revision turns an appropriately scoped dataset into a property prediction. The comparator's feature differences are not, by themselves, additive efficacy or blend miscibility predictions.

### Package 3 — Connect one molecular research pipeline

Add separate `build_polymer`, `prepare_simulation`, `run_simulation` and `analyze_trajectory` operations. Use PolyConstruct for construction and an independently versioned GROMACS worker for execution.

Begin with one explicit chemistry/chain architecture and a force field with the necessary parameters. Retain monomer identities, link/junction definitions, end groups, chain-length distribution, atom mapping, charges, force-field files and versions, coordinates, periodic box, composition and preparation history.

A job receipt should retain the input artifact hashes, executable revision, hardware/runtime context, seed, command/configuration, termination state, logs and output artifact identities. Run MD asynchronously with explicit resource budgets; large trajectories belong in retained object files rather than the relational record payload.

Use molrs where its formats and analysis operations simplify the selected pipeline. Preserve the original solver output alongside conversions. COSMolKit can provide chemistry operations without becoming a second simulation orchestrator.

Deliver a molecular research result linked to an exact material representation and model domain, rather than a universal property predictor.

### Package 4 — Add the learning loop

Create versioned `DatasetSnapshot`, `ModelRun`, `Prediction`, `AcquisitionDecision` and `ConfirmationPlan` records. Combine structural descriptors with grade/formulation/process context and actual observations.

Retain physical, reported, simulated and synthetic evidence as distinct sources. Group data by lot/batch/setup and define the prediction scope. Repeated readings and multiple specimens from one batch should not be presented as independent material-lot information.

Select experiments using the decision's uncertainty, cost and missing information. A literature Tg dataset is useful research input; it is not an interchangeable set of Orphic-grade measurements. A trained model must state the property, protocol, domain and uncertainty it supports.

Deliver a reasoned next-experiment queue and an auditable account of how actual evidence changed candidate selection.

### Package 5 — Expand the runner's molecular and process views

Use retained molecular structure/trajectory artifacts in the Bevy runner's views, extending to a browser client where useful. Reuse appropriate interaction ideas from the supplied Bevy application. Preserve whether a display is a prerecorded solver trajectory, a synthetic illustration or live interactive dynamics.

The process view should show actual or predicted thermal/mechanical histories against the relevant model domain. Select a continuum backend separately for a concrete manufacturing question. Molecular and continuum histories have different semantics and scales.

Deliver a clear explanation tool for researchers, manufacturing partners and customers without turning a visualization into an unsupported material-performance claim.

## Decisions to make inside implementation

- Keep the authoritative material/grade/formulation/evidence contracts in POLYFORGE.
- Pin worker packages and chemistry/force-field datasets separately; avoid a floating `main` dependency in saved computational records.
- Use Bevy for the runner and Python workers initially for the current scientific prototype and upstream ecosystem. Add native Rust or WASM scientific modules where they provide a concrete capability or performance benefit.
- Treat structure preparation, force-field parameterization, dynamics and analysis as distinct operations with explicit unsupported cases.
- Use a separately named operation when two libraries implement similar chemistry. Do not silently mix canonicalization or descriptor conventions.
- Retain a process-model interface independently of MD, so the platform can support molding, curing and manufacturing data without requiring atomistic simulations for every case.

## Specific packaging considerations from the folders

These points affect implementation choices; they are not a request for the user to perform a review.

- **PolyMetriX:** the supplied manifest declares version 0.2.0, alpha status and Python `>=3.9,<3.13`. It brings a scientific Python/RDKit dependency stack. Use a dedicated worker with a selected coherent release. The descriptor framework and its optional datasets have separate provenance and usage contexts.
- **PolyConstruct:** the supplied root license text is GPL v3 while package manifests label the project MIT. Clarify the distributable component's license when selecting the dependency; do not assume the manifest label settles it. A worker boundary is good architecture but does not, by itself, resolve licensing obligations.
- **molrs:** the supplied package is 0.19.0, Rust edition 2024/minimum Rust 1.91, and its Python binding requires Python 3.12 with NumPy 2.x. Its README describes changing minor-release APIs. The project declares BSD-3-Clause; bundled GROMACS-derived OPLS-AA parameters carry their own LGPL notice.
- **COSMolKit:** the supplied package is a 0.5.1 release candidate with Python/Rust/WASM surfaces and MIT project licensing plus upstream notices. Its molecular-chemistry compatibility claims do not establish polymer-grade performance or API interchangeability with RDKit.
- **polymer-builder:** the supplied archive has no license file identified, and its README expressly limits the stretching demonstration. Use its ideas as a research reference until a defined supported operation and licensing path are selected.

## Outdoor-product workstream: blow-moulded bodies, injection parts and seals

The proposed agriculture, irrigation and outdoor-sensing applications provide a concrete first workstream that connects extrusion blow moulding, injection moulding and seal production. The founder-family packaging/process experience is relevant operational knowledge; the selected machine, tool, material and product still define each executable manufacturing route.

### Initial part-family shortlist

| Priority | Part family | Candidate material/grade profile | Process route | Main evidence package |
| --- | --- | --- | --- | --- |
| 1 | Closure, bulkhead fitting and sensor-port kits for a defined reservoir neck/interface | UV-stabilized injection PP or suitable PE grade; service-specific elastomer | Injection moulding plus separately moulded gasket or seal; assembly to a selected body | Interface dimensions, assembly torque, seal compression, leak/pressure/vacuum behavior as applicable, chemical exposure, thermal cycling and aged retention |
| 2 | Outdoor sensor or controller enclosure with gasketed lid and cable/port interfaces | Weatherable ASA, PC/ASA or a suitable weatherable PC grade; seal selected for actual service | Injection moulding plus seal manufacture and assembly | Complete-assembly ingress performance, impact, UV/weathering, temperature cycling, dimensional/fastener retention, cable and port configurations |
| 3 | Small service reservoir with matched closure, fittings and seal | Blow-moulding HDPE grade with documented UV stabilization, chemical resistance and environmental-stress-cracking performance; multilayer only for an identified barrier need | Extrusion blow moulding, trimming/finishing, injection-moulded accessories, seal and assembly | Actual wall-thickness distribution, pinch-off/neck quality, handling loads, leakage, chemical/permeation behavior, thermal/freeze conditions and weathering retention |
| 4 | Irrigation/sprayer manifolds, valve bodies and connectors | Service-selected UV PP, POM, suitable PA or PVDF grade | Injection moulding, insert/secondary operations where required, seal and assembly | Pressure cycling, creep and thread/interface integrity, chemical exposure, leak behavior, flow function and aged dimensional stability |
| 5 | Outdoor equipment guides, bushings and protective end parts | Suitable POM, PA or injection-grade PE; UHMW-PE assigned to a separately supported shaping route | Injection moulding for compatible grades; machining or compression/sintering route for typical UHMW-PE stock | Wear, friction, load/creep, moisture/temperature effects, retention and outdoor aging |

These are candidate grade profiles, not qualified material selections. Record an actual supplier grade and specification revision before compiling a physical campaign. Avoid assuming all grades in a polymer family share UV, chemical or low-temperature behavior.

### Recommended first campaign

Use a **reservoir closure/port/seal assembly** as the initial integration campaign. It exercises precision injection parts, seal interfaces and blow-body variation while keeping the product boundary manageable. Where an existing body and interface are available and suitable, establish the accessory and sealing workflow against that body before committing to a new reservoir tool.

Then extend the campaign to a dedicated small reservoir assembly to connect all three manufacturing streams. Keep the sensor-enclosure family as a parallel application of the same assembly/evidence model rather than a separate software platform.

The first work order should specify actual fluid/contact conditions, temperature range, pressure/vacuum/venting conditions, outdoor exposure, intended life and failure criteria; body/neck geometry and tolerances; grade and colour/additive revisions; seal geometry and material; assembly method; machine/tool envelope; and intended regulatory/customer scope. These are product inputs to be captured by the platform, not inferred from the phrase “outdoor grade.”

### Technical distinctions that affect implementation

- **Extrusion blow moulding and injection stretch blow moulding need different profiles.** HDPE service reservoirs naturally point toward an extrusion-blow route. A PET-style stretch-blow profile has distinct resin/preform, conditioning and stretch/blow requirements. PP stretch-blow applications can exist, but the routes and material settings should not be treated as interchangeable.
- **Seam and interface quality remain explicit.** Extrusion-blown bodies can contain pinch-off/weld regions. Wall distribution, necks, inserts and attached fittings can dominate failures even when the body has few assembled joints.
- **LSR is an available seal technology, not a universal chemical-seal choice.** Select the exact silicone formulation or another appropriate elastomer, such as EPDM or FKM where suitable, against the actual fluid, exposure, temperature, compression and joining requirements. Separate seals and bonded/overmoulded seals require different process records.
- **Typical UHMW-PE is not an ordinary injection-moulding material.** Route it through the appropriate supported stock-forming/machining process, or select a compatible injection grade/material for an injection part.
- **Ingress and outdoor-life claims belong to an exact assembly.** A resin, gasket or successful immersion observation cannot by itself confer IP67/IP68 on a configured product. IP68 test conditions must be specified. Preserve the tested ports, cable entries, fasteners and seals.
- **Accelerated weathering requires an interpretation.** Record exposure method, spectrum, temperature, moisture, duration and retained properties. Do not convert test hours directly into multi-year service life without an applicable correlation and field context.
- **Freezing is an assembly/load case.** Chemical resistance and a UV stabilizer do not establish survival of trapped-fluid expansion or every freeze-thaw condition.
- **Use measurement-specific outcome language.** For leakage, retain the method, sensitivity, duration and observed leak result. Analytical non-detects require their actual detection/reporting limits. “Non-detect” is not a generic UV or sealing qualification state.

### Bevy runner implementation

Add `PartDefinition`, `AssemblyRevision`, `ManufacturingRouteRevision`, `ExposureProfile`, `SealInterface` and `QualificationPlan` contracts linked to the existing material, lot, execution and evidence records.

The operator should be able to select an assembly and see its blow body, injected parts and seals as linked entities. Each component should expose its exact grade, process route, dimensional/interface requirements and evidence state. Use the runner to navigate:

1. A bill of materials and assembly/interface tree.
2. Geometry views, specified wall thickness and actual measured thickness maps.
3. Extrusion-blow parison/thermal history, or preform/stretch-blow history where applicable.
4. Injection fill/pack/cool histories and seal metering/cure histories where measured or modelled.
5. Assembly torque/compression, pressure or ingress observations and weathering/chemical exposure results.
6. Differences between planned settings and actual executions, with affected specimens and decisions.

All overlays must retain whether their source is a measurement, solver prediction or illustrative preview. Molding-flow, blow-forming, structural and seal-contact solvers remain separately registered capabilities; a Bevy scene alone does not supply those physical models.

### Commercial utility

The reusable deliverable is an **application-specific assembly and process evidence package**: exact configured product, material/lot rules, process histories and limits, required tests, retained observations, unresolved risks and change/requalification triggers. This can support accessory kits, replacement parts, custom enclosures, material substitution and manufacturing-transfer services.

Ontario growers, equipment makers and irrigation/sensing suppliers are target customer segments from the proposed market direction. Their actual requirements, quantities, buying commitments and tooling economics should be captured as commercial evidence; the software assessment does not establish demand or authorize equipment/tooling investment.

## UAV and field-robotics application profile

Use this as an extension of the outdoor assembly workstream. Shared material, process, seal, exposure and evidence contracts should serve irrigation hardware, field robots and UAV assemblies. Application-specific requirements belong in linked profiles rather than duplicated platforms.

### Product priorities

| Priority | Family | Candidate construction | Useful first offering |
| --- | --- | --- | --- |
| 1 | Sensor/electronics enclosure, lid, cable entry and mounting kit | Suitable weatherable ASA, PC/ASA or PC grade; service-specific gasket/boot | Configurable enclosure assembly with defined mounting, cable/port and sealing interfaces |
| 2 | Spray-fluid connector, port, nozzle body and manifold kit | Service-selected PP, POM, PA or PVDF; replaceable seal and, where useful, separate metering/wear insert | Fluid-interface assembly with retained chemical exposure, pressure/flow and serviceability information |
| 3 | Cable boots, suction cups, seals and selected compliant end-effector parts | Selected LSR/silicone or TPU formulation; appropriate moulding and finishing route | Replaceable service parts with geometry and material matched to the actual environment and duty |
| 4 | Small reservoir assembly with lid, fittings, mount and seal | Extrusion-blow HDPE grade or another justified construction, with injection-moulded accessories | A complete fluid assembly tied to capacity, mounting, venting, service fluid and load cases |
| 5 | Covers, guards, trays and selected mechanisms | Service-selected weatherable or reinforced polymer; POM/PA/PEEK only where the requirements justify them | Part-specific development after load, tolerance, temperature and unit-economics requirements are explicit |

The most coherent first offer is a **configured outdoor sensing enclosure**, including its lid, mounting interface, cable/connector interfaces and replaceable seal. The second offer is a **spray-fluid interface kit** sharing the existing reservoir/closure architecture. Both can serve ground robotics and selected UAV applications without requiring Orphic to develop an entire aircraft or robot.

### Material and product distinctions

- A weatherable housing grade must meet the actual impact, thermal, dimensional and exposure requirements. ASA, PC/ASA, PC and PBT family names do not establish every required property or service life.
- Optical apertures are distinct components or regions. A housing resin suitable outdoors need not transmit the camera or LiDAR wavelengths, preserve optical quality or resist the required cleaning/abrasion conditions.
- GNSS/radio antenna covers need a defined RF interface. Resin, reinforcement, pigment, wall thickness and coatings can affect electromagnetic performance; a visually suitable cover is not automatically a suitable radome.
- Separate nozzle bodies and plumbing from the metering/spray-generation surface where appropriate. Flow versus pressure, spray pattern, droplet behavior where relevant, chemical exposure and wear matter in addition to nominal orifice dimensions.
- LSR and TPU are different material/process families. LSR metering/cure and thermoplastic TPU drying/melt-processing should have distinct routes, parameters and defect records. Softness alone does not determine grip, suction, tear life or vibration isolation.
- Reinforcement can change stiffness, anisotropy, shrinkage, impact, surface behavior and RF performance. It should be represented as a defined grade and orientation/process context rather than a universal structural improvement.
- A reservoir process is selected from geometry, material, required wall distribution, access/features, machine envelope, tooling economics and expected volume. Tank size alone is insufficient to assume which process a particular agricultural-drone manufacturer uses.

### Airborne and ground-robot duty

Add an `ApplicationProfile` with explicit distinctions between airborne UAV, mobile field robot, greenhouse robot and stationary outdoor sensing. Share exposure contracts while retaining different mechanical and operational load cases.

For an airborne configuration, record mass and centre-of-gravity contributions, mounting loads, vibration/shock, retention of covers and accessories, fluid slosh/venting where present, thermal behavior, relevant optical/RF interfaces and the exact vehicle/payload configuration. Structural parts and fluid assemblies should not inherit suitability from a stationary housing campaign.

For ground robots, capture mounting stiffness, cable movement and strain relief, repeated wash-down/chemical exposure, service access, snag/impact loads, grit/abrasion and gripper/contact duty as relevant. A soft or consumable part needs an actual cycle/load/contact profile.

Ingress/weathering results stay attached to the tested assembly and exposure. Preserve the method, exposure and retained properties rather than using “UV non-detect” as a generic result. Use measurement-specific leakage outcomes with their sensitivity and duration.

### Runner and contract extensions

The existing Bevy assembly tree can support both markets. Add or extend:

- `ApplicationProfile`: vehicle/platform class, intended service, exposure and operating conditions.
- `InterfaceRevision`: mounts, cable entries, fluid ports, sensor/optical windows and RF apertures.
- `LoadCaseRevision`: vibration, shock, pressure, retention, fluid state and mechanical/thermal duty.
- `BuildConfiguration`: exact parts, grades, seals, inserts, fasteners and geometry revisions.
- `CompatibilityClaim`: exact interface/platform configuration, supporting evidence and declared limits.

Show a selected housing or fluid assembly with its seal interfaces, mass allocation, mounting references, geometry, material/process revisions and evidence state. Keep actual observations, solver results and illustrative previews distinguishable. A fit demonstration or attractive Bevy scene does not establish sealing, spray efficacy, optical alignment or flight-load suitability.

The operator sequence is **choose application profile → configure assembly/interfaces → assign grade/process → plan or import work → review results by requirement → export a scoped customer/manufacturing package**. This reuses the runner, operation system and ledger already proposed for the reservoir workstream.

### Manufacturing economics and customer approach

Injection moulding is attractive for repeatable quantities and geometry that justify tooling; it should not be assumed to be the economical first process for every low-volume robotics part. Represent tooling cost, expected volume, configuration breadth, revision risk and unit cost in the commercial record. Printed or machined fit prototypes can support development, with their evidence explicitly scoped to their different material/process.

Treat the named OEMs, distributors and Ontario robotics companies as user-proposed account targets. Build the offer around exact required interfaces, service problems, annual quantities, acceptance requirements and purchasing channels. A large installed platform population does not, by itself, establish an accessible replacement-part market or a supported compatibility claim.

The reusable commercial output is a configured part/assembly plus its interface definition, material/process specification, traceability and scoped supporting evidence. This supports custom development, repeat supply, service kits and manufacturing transfer without presuming OEM affiliation or customer qualification.

## Engel-first injection-cell strategy

Use Engel as the preferred candidate platform for the initial injection cell, following the proposed short-run, technical-part business model. Treat the proposed 80–150 ton class as a search bracket rather than a completed machine selection. Record clamp force in kN and distinguish machine model, controller generation, installed options, condition and tooling envelope.

Tie-bar-less access can simplify tool access and changeovers on a suitably configured machine. The usefulness of a particular used/refurbished machine still depends on the selected mould, injection unit, utilities, controls, installed data interface and support arrangements. Retrofit capability, parts supply, resale value and North American service should not be represented as guaranteed attributes of every machine bearing the brand.

### Define the first cell from representative work

Use the outdoor sensing enclosure/closure-interface family as the first reference workload: enclosure body and lid or closure, mounting/cable/port features, and a replaceable separately manufactured seal. Add fluid fittings as a second reference workload. Prefer an initial tooling strategy that supports revision and repeatable short runs, such as a suitable standard mould base and exchangeable inserts where geometry and process permit.

For each representative tool, specify:

- Actual part and runner volume/mass, cavity count and material grade.
- Projected area across all cavities and runners, cavity-pressure basis and required clamp-force margin.
- Mould dimensions, weight, clamping/support requirements, opening stroke, daylight, part removal and ejector requirements.
- Screw/injection-unit size, usable shot range, injection pressure/rate, plasticizing capacity and material residence-time limits.
- Cooling, heating, dryer/material handling, hot-runner or cold-runner controls, air/core pulls, sensors, removal and inspection needs.
- Dimensional/appearance requirements, expected cycle and setup time, expected run length and commercial demand scenario.

A useful first sizing relation is **clamp force = projected area × cavity-pressure estimate × engineering margin**, with consistent units. It is not sufficient by itself to select a press. Hydraulic pressure, displayed injection pressure and actual cavity pressure are different quantities and must not be substituted without a documented relationship.

The selected injection unit can be as important as the clamp class. Oversizing a shot relative to a small part can increase residence-time and control problems; insufficient pressure/rate or plasticizing capacity can exclude a tool even when it fits physically.

### Keep process capabilities explicit

1. **Thermoplastic injection:** the initial general-purpose route, configured for the actual selected grades and tools. Specify drying, screw/barrel suitability, wear, cooling and control requirements for those grades.
2. **LSR injection:** a separately registered capability requiring the appropriate metering/mixing/injection equipment, thermal arrangement, mould/cold-runner configuration and venting/vacuum where needed. An ordinary thermoplastic press is not assumed to gain production LSR capability through a minor generic retrofit.
3. **Overmoulding or multi-component work:** requires its own injection/tooling configuration, substrate handling, adhesion and process definition. Initial separate gaskets can reduce the number of coupled process decisions while preserving the intended assembly function.
4. **Blow moulding:** remains a separate machine/process capability or supplier route. Injection-cell ownership and prior blow-moulding experience do not by themselves create an extrusion-blow production cell.

### Cell economics and practical footprint

Evaluate the installed cell rather than only the used-press price. Include tooling, refurbishment and support, transport/rigging, rated electrical supply, heating/cooling, material drying and handling, compressed air as applicable, mould handling/storage, inspection equipment and working space.

For short-run work, estimate total job economics from engineering, tool changes, material preparation/changeover, startup scrap, production, inspection and documentation. A quick cycle does not guarantee an economical low-volume order. Keep service-parts availability and future resale as evidenced assumptions in the acquisition model rather than relying on an unsupported brand-level forecast.

The acquisition work package should include a representative tool/material acceptance demonstration, the installed option/interface list, service/condition information and explicit support scope. These are normal supplier-delivery requirements; this advisory work does not make an equipment purchase or assert that a particular used press has been accepted.

### Process-data and Bevy integration

Create a `MachineConfigurationRevision` containing model/serial identity, clamp and injection-unit configuration, controller/software revision, installed options, sensor calibration references and supported interfaces. Link it to `ToolRevision`, `RecipeRevision` and actual `ProcessExecution` records.

Use the machine's supported interface as installed. Depending on controller generation and licensed options, that may be an OPC UA/EUROMAP interface, an older supported exchange/export path or an approved retrofit. Do not assume every used machine exposes a modern interface simply because newer equipment supports one.

Begin with data acquisition and recipe/execution reconciliation. The press controller retains real-time machine actuation and interlocks. The Bevy runner coordinates the research/manufacturing work order, displays process data and routes evidence; any future write/control integration is a separately defined capability.

Useful retained records include:

- Work order, tool/cavity configuration, material and colour/additive revision, physical lot, preparation/drying and operator/setup references.
- Prescribed recipe with units and parameter meanings.
- Available actual cycle values and time series, with acquisition source, sample rate, timestamps, units and missing-data status.
- Cycle identifier, shot/specimen mapping, rejects, deviations, interruptions and changes.
- Measured dimensions, mass, appearance and application-specific assembly outcomes, linked to the affected shots/specimens.

Machine signals should retain their physical meaning. A barrel-zone temperature is not automatically the actual melt temperature, and a machine estimate is not automatically a calibrated cavity measurement. Record setpoint, machine-reported actual, derived value and independently acquired measurement distinctly.

In Bevy, show the selected cell/tool, work order, grade/lot, setup and recipe revision, cycle stream, deviations and part/assembly outcomes. Plot actual-versus-prescribed histories where they are meaningfully comparable. Preserve data gaps and failed cycles as explicit records. Product sealing, UV/weathering, optical/RF or chemical performance remains linked to actual product evidence rather than inferred from a stable machine cycle.

The first cell-integration milestone is **select job → bind machine/tool/material → retain prescribed recipe → acquire cycles → associate inspected parts → review deviations and outcomes → export a repeatable job/assembly package**.

### External software, robotics and ML retrofit architecture

Use an external edge/gateway layer between the installed machine interfaces and POLYFORGE/Bevy. Preserve the press controller's closed-loop motion, injection, clamp and thermal control, and preserve the configured robot/machine safety system. External software acquires data, coordinates work and, where a documented capability exists, submits bounded supervisory recipe changes.

#### Interface roles

| Interface category | Role in the proposed cell | Boundary to retain |
| --- | --- | --- |
| EUROMAP 63 | Legacy host/MES exchange, commonly file-based | Not an assumption of high-rate streaming, universal read/write access or deterministic control timing |
| EUROMAP 12 / 67 or corresponding supported robot interface | Defined machine/handling-device signals, sequencing and safety-related integration | Not a general-purpose process telemetry or ML control API; integrate the actual machine/robot electrical and safety configuration |
| OPC UA with the applicable machine information model, such as EUROMAP 77 for machine/MES communication | Structured machine status, parameters, jobs and supported exchange operations | Available nodes, update rates, permissions and writable operations depend on the installed implementation/options |
| Retrofitted sensors and acquisition | Additional measurements such as suitable cavity pressure, temperature or other process signals | Retain calibration, physical quantity, location, units, bandwidth, sampling, clocks and missing-data behavior |
| Supported machine write/recipe interface | Supervisory changes accepted by the controller under the defined operating conditions | Expose only documented writable parameters and supported timing/modes; no assumption that read access implies write access |

Terminal-strip access is an engineered I/O integration route, not an unrestricted software interface. Robot handshakes, safety circuits, process measurements and recipe commands should remain explicitly different capabilities.

#### Deployment layers

1. **Machine/robot layer:** existing controllers, approved sequencing and interlocks.
2. **Edge gateway:** installed-interface adapters, sensor acquisition, timestamp/identifier mapping, buffering, disconnect reporting and supported command submission.
3. **POLYFORGE operations and ledger:** canonical machine/tool/recipe/material revisions, cycle/part lineage, job state, measurements, proposals and accepted changes.
4. **Model workers:** feature preparation, inference, uncertainty/domain assessment and versioned recommendations.
5. **Bevy runner:** cell/work-order views, live process histories, recommendations, permitted operator actions and execution/evidence replay.

Long-running acquisition and inference remain independent of rendering. The frame loop is not a machine-control clock. A stopped UI or lost network connection must not redefine the press controller's behavior; gateway/controller handling of a disconnect is part of the registered interface contract.

#### Incremental ML use

Begin with **data acquisition and descriptive monitoring**: cycle consistency, material/setup associations, defects, missing signals and inspection outcomes. Then add model recommendations for a defined part/tool/grade/domain while retaining the prescribed recipe and actual outcomes.

Only add supervisory application of changes through a specifically supported command path. An allowed-change envelope should include the relevant machine, tool, material and recipe revisions; operating mode and cycle phase; writable parameter names/units; coupled process constraints; maximum change and change rate; model/domain applicability; and expected acknowledgment/readback behavior.

Parameter bounds alone are insufficient when several settings jointly define an acceptable process. The controller continues to enforce its own limits and interlocks. A model recommendation, command transmission, controller acceptance and observed parameter change are distinct events.

For an initial application, favour recommendations between stable cycles or controlled job/setup changes where the machine supports them. Keep rapid within-cycle control in the appropriate controller or specifically engineered real-time subsystem. Do not attempt to reproduce injection-pressure or clamp-control loops in the Bevy schedule.

Useful future records include `InterfaceCapabilityRevision`, `ModelRevision`, `ChangeProposal`, `AllowedChangeEnvelope`, `ChangeDisposition`, `CommandAttempt`, `ControllerAcknowledgment` and `RecipeReadback`. Retain rejected/expired proposals, failed writes, stale inputs and disconnected states. A successfully transmitted command is not automatically an applied or scientifically beneficial change.

Each proposal should name its target, predicted effect and uncertainty, input snapshot, model revision and reason. Its outcome links to actual subsequent cycles, inspected parts and assembly/property evidence. Scientific benefit is evaluated against the specified product outcomes, not inferred solely from a more stable machine signal.

#### Bevy runner behavior

Display the controller-reported operating mode and data freshness, the selected tool/material/recipe domain, available read/write capabilities and the source of each signal. Present proposed changes separately from accepted recipes and applied settings. Show controller acknowledgment/readback and the affected cycle/part range in the evidence inspector.

The first useful ML milestone is an auditable **recommendation-to-outcome loop** on one stable tool/grade/application. More extensive robotics or parameter automation can then reuse that foundation without replacing the core machine controller.

These interface descriptions are architectural distinctions, not a claim that a particular used Engel has all of the options or permissions installed.

## Source basis and boundaries

The supplied folders for PolyMetriX, PolyConstruct, polymer-builder, Bevy MD Sim, molrs and COSMolKit were available for this source-based recommendation. The duplicate polymer-builder, PolyConstruct and Bevy archive pairs were byte-identical. Their archive comments identify these snapshots:

| Folder | Archive-comment revision |
| --- | --- |
| polymer-builder | `0e1f0c3fdb6bb92833107af2745faa44eefcaed9` |
| PolyConstruct | `ccaecfc21ba28e9514fb6cdd6cd14f7d5b1a8b91` |
| PolyMetriX | `5b89d4e7487959cfa2f7a47e876cb4066d630d2d` |
| Bevy MD Sim | `3539dae6b7eb8956bfb854f42f4aed2fe54191f9` |
| molrs | `aa4c935c3d8f7f31a33df21df2bcf118fbdd973d` |
| COSMolKit | `444c11ce2726e998200503ccbcc561a05eaa2df4` |

The GROMACS, Polymer and fluid-simulation ZIPs exceeded the file-transfer tool's 32 MiB per-file limit; the exact supplied contents, including their internal READMEs, were unavailable to this session. No follow-up access work is being assigned to the user. The architectural recommendation stands, with those exact-component characterizations left open rather than invented.

Useful source locations in the extracted folders:

- PolyMetriX: `README.md`, `pyproject.toml`, `docs/datasets.md`, `src/polymetrix/featurizers/comparator.py`.
- PolyConstruct: `README.md`, `LICENSE`, root and component `pyproject.toml` files.
- polymer-builder: `README.md`, `requirements.txt`, `assemble.py`, `stretch.py`.
- Bevy MD Sim: `README.md`, `Cargo.toml`.
- molrs: `README.md`, `Cargo.toml`, `molrs-python/pyproject.toml`, `molrs/src/ff/params/oplsaa.rs`.
- COSMolKit: `README.md`, `Cargo.toml`, `python/pyproject.toml`, `VALIDATION.md`, third-party notices.
