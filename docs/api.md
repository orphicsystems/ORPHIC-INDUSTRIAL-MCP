# POLYFORGE 0.4 local API

The authoritative service registry is returned by `GET /api/capabilities` and `/api/state`. Registered operations use the same inputs through synchronous HTTP, queued jobs, the CLI and MCP. Availability of software is separate from physical evidence, qualification and equipment connectivity.

The HTTP service binds to `127.0.0.1` or `localhost` and validates the `Host` header and supplied mutation `Origin`. Optional bearer identities and browser sessions enforce viewer/researcher/admin roles, including the effective operation inside queued jobs and workflows. The default private loopback workspace remains anonymous; tenant isolation is separate. A configured public HTTPS origin requires enabled access control and a reverse proxy. See [deployment operations](deployment-operations.md). Use `Content-Type: application/json` for JSON mutations. IDs used in path segments should be URL-encoded.

## HTTP routes

Successful reads return **200**. Ordinary successful mutations and synchronous operations return **201**; job/retry and workflow submission return **202**. JSON errors have `{error: string}`. Invalid GET lookups/parameters return **404**; invalid POST inputs return **422**, media-type errors **415**, body-size violations **413**, and host/origin violations **403**. Unexpected operation failures return **500**. A failed scientific worker can retain a failure receipt and return its `result_record_id` with the error; failure does not imply that no records were written.

| Method / path | Request or query | Response |
| --- | --- | --- |
| GET `/api/state` | — | Product/version, all records, record kinds, registered operations, manufacturing/gateway projections, integrity and observation counts; HTTP also adds jobs/workflows |
| GET `/api/capabilities` | — | Operation registry, actual scientific-backend installation/registration results, read-only protocol adapters and machine-binding limits |
| GET `/api/platform` | — | Shared engine directory, computational programs, stage outcomes and workflow attempts; also under `/api/state.platform` |
| GET `/api/measurement-dynamics` | — | Temporal, state and sensor plans/results with full declared covariance |
| GET `/api/material-optimization` | — | Continuous inverse search, exact replay and prospective pilot evidence gaps |
| GET `/api/continuum` | — | Transient thin-cavity fields, diagnostics and numerical checkpoints |
| GET `/api/tooling-completion` | — | Mould assemblies, offline plate CAM and original-artifact verification |
| GET `/api/commercial-operations` | — | Source-declared journal, draft invoices and internal stock allocations |
| GET `/api/service-exchange` | — | Exact-request bindings, imported/read-only responses and offline verification |
| GET `/api/compound-evidence` | — | Exact recipes, frozen compound studies, normalized datasets, audits and blank collection templates |
| GET `/api/compound-models` | — | Property-specific fits, scoped predictions and numerical verification |
| GET `/api/compound-confirmation` | — | Frozen prospective plans, measured-outcome assessments and replay verification |
| GET `/api/auth/session` | — | Enabled access mode and current identity; authentication required when configured |
| POST `/api/auth/login` | `{token}` with exact Origin | HttpOnly session cookie and identity; no token in response |
| POST `/api/auth/logout` | `{}` | Revoke the current browser session |
| GET `/api/implementation` | — | Read-only implementation/directive audit and operating-order audit |
| GET `/api/manufacturing` | — | Manufacturing collections and counts |
| GET `/api/gateway` | — | Interface/signal/session projections, freshness and OPC UA/Modbus worker configuration |
| GET `/api/lifecycle` | — | Lifecycle record collections |
| GET `/api/research` | — | Research record projections |
| GET `/api/discovery` | — | Material definitions, feature schemas/tables, research specs, compilations, datasets, models and decisions |
| GET `/api/supply` | — | Trade evidence, material-flow snapshots, scenarios, retained GIS context, flow evaluations and material supply assessments |
| GET `/api/benchmark-data` | — | Audited external dataset revisions and frozen split manifests; full row data remain retained artifacts |
| GET `/api/material-models` | — | Versioned representations, baseline/residual models and prediction records |
| GET `/api/thermal-research` | — | Frozen thermal protocols, bounded verification runs, density-transition and diffusion-window results |
| GET `/api/polymer-informatics` | — | Retained reduced-unit MD, neighbor, rheology dataset/model/prediction, channel and candidate-screen collections |
| GET `/api/development-gate` | — | Frozen profiles, prospective confirmation, toll-development policies and review evidence |
| GET `/api/external-services` | — | Providers, exact batches, draft requests, quotes and reported lab evidence |
| GET `/api/cell-planning` | — | Declared resource calendars, tasks and proposed capacity plans |
| GET `/api/mix-simulation` | — | Frozen formulations/model plans, mixture trajectories/diagnostics and source-scoped process screens |
| GET `/api/tooling` | — | Frozen insert designs/cell profiles/inspection plans, CAD artifacts, fit checks and dimensional feedback |
| GET `/api/edge-buffer` | — | Retained read-only packets and immutable central acknowledgements |
| GET `/api/material-assets` | — | Retained appearance inspections and failures; engineering properties and solver parameters remain unbound |
| GET `/api/records` | `after=0&limit=200&kind=...` | `{records,cursor,has_more}`; `after` is an exclusive sequence cursor, limit 1–1000 |
| GET `/api/records/{id}/canonical` | — | Exact Python-canonical hash identity JSON bytes, with `X-Record-SHA256` header; excludes hash and sequence |
| GET `/api/records/{id}` | — | One immutable record |
| GET `/api/export/{id}` | — | Root and transitive ancestor records plus ledger integrity; JSON records, without artifact bytes |
| POST `/api/records` | `{kind,data,parents?:[id]}` | Validated new record |
| POST `/api/operations/{name}` | Operation-specific input object | Usually `{result,record}`; pure validation/search/resolution can return `{result}` only |
| GET `/api/artifacts` | `after=0&limit=200` | Paginated `evidence_artifact` records |
| GET `/api/artifacts/{id}` | — | Artifact metadata record |
| GET `/api/artifacts/{id}/content` | — | Verified original bytes as an attachment, with `X-Content-SHA256` |
| POST `/api/artifacts` | `{filename,media_type?,content_base64,parents?,metadata}` | Retained artifact record |
| POST `/api/artifacts/raw` | Raw bytes and metadata header described below | Retained artifact record |
| GET `/api/jobs` | — | `{jobs:[...]}` |
| GET `/api/jobs/{id}` | — | Job projection, latest event, outcome/result references |
| POST `/api/jobs` | `{operation,input,request_key?}` | Accepted job projection |
| POST `/api/jobs/{id}/cancel` | `{}` | Current cancellation state |
| POST `/api/jobs/{id}/retry` | `{}` | New attempt with `retry_of` |
| GET `/api/workflows` | — | `{runs:[...]}` |
| POST `/api/workflows/{run_id}/checkpoint` | `{}` | Immutable terminal/quiescent completed-node snapshot, **201** |
| POST `/api/workflows/{checkpoint_id}/resume` | `{request_key?}` | Same-plan continuation with completed results reused, **202** |
| GET `/api/composites` | — | Retained composite spaces and proposal results |
| GET `/api/development-trials` | — | Frozen trial plans/protocols, evidence assessments and reviewed feedback |
| GET `/api/material-handoffs` | — | Exact-scope material hand-offs and operational alternative assessments |
| GET `/api/workflows/{id}` | — | Run and node outcomes |
| POST `/api/workflows/compile` | `{name,nodes:[...]}` | Immutable ready/blocked `workflow_plan` |
| POST `/api/workflows` | `{plan_id,request_key?}` | Accepted workflow run |
| POST `/api/workflows/{id}/cancel` | `{}` | Current run projection |
| POST `/api/demo` | `{}` | Synthetic research fixture identifiers |
| POST `/api/manufacturing/demo` | `{}` | Synthetic manufacturing fixture identifiers |
| POST `/api/engine/demo` | `{}` | Combined synthetic research/manufacturing/learning fixture identifiers |
| POST `/api/development/demo` | `{}` | Idempotent six-stage composite/trial/hand-off controls; no physical execution |
| POST `/api/platform/demo` | `{}` | Idempotent synthetic unified-program fixture identifiers; does not execute it |
| POST `/api/material-lab/demo` | `{}` | Idempotent material-learning/thermal program controls; synthetic outdoor material data and a separate water numerical reference |
| POST `/api/compound-prediction/demo` | `{}` | Prepare and compile eight stages of explicitly invented five-property controls, blank collection and a held confirmation; no measured values accepted |
| POST `/api/mix-simulation/demo` | `{}` | Retain and compile a ten-stage/twenty-node mixture/process reference with required held toll review |
| POST `/api/tooling/demo` | `{}` | Retain and compile the eight-stage/sixteen-node CAD, declared cell-fit and dimensional-feedback control |
| POST `/api/development-os/demo` | `{}` | Twelve-stage/twenty-four-node synthetic held toll review, external report, paid calendar and historical edge control |
| POST `/api/polymer-informatics/demo` | `{}` | Nine-stage/eighteen-node CPU polymer/rheology/appearance control; compiles without physical execution |
| POST `/api/research-completion/demo` | `{}` | Fourteen-stage/twenty-eight-node material/measurement/continuum control with held pilot and unknown covariance |
| POST `/api/manufacturing-completion/demo` | `{}`; administrator if configured | Fourteen-stage/twenty-eight-node offline tooling, internal accounting/stock and report-intake control |

There is no update/delete route. Revisions, dispositions, events and retries append records. A completed computation may return a blocked plan, failed criterion or inconclusive scientific outcome. The demo routes create synthetic software fixtures.

## Limits and artifact transport

| Boundary | Limit |
| --- | --- |
| Ordinary HTTP JSON request | 1 MiB; JSON object required (`{}` is valid) |
| JSON artifact-upload request | 16 MiB, including base64 expansion and metadata |
| Raw artifact content / artifact store | 64 MiB per file |
| Raw-upload metadata header | 16,384 characters |
| Record page | 1–1000 records, default 200 |
| Local worker queue | Default 2 workers and capacity 32; Python construction bounds are 1–8 workers and capacity 1–1024 |
| Workflow plan / active runs | 1–32 nodes; at most 8 nonterminal runs |
| Portable-package source budget | 128 MiB summed retained source-artifact sizes; generated ZIP must also fit the 64 MiB artifact limit |
| MCP request line | 4,194,304 characters in the stdio text reader |
| MCP HTTP-result projection | 32 MiB; download large artifact bytes through their content route |

For a raw upload, set `Content-Type: application/octet-stream`, `Content-Length`, and `X-Artifact-Metadata` containing standard base64-encoded UTF-8 JSON:

```json
{
  "filename": "original.csv",
  "media_type": "text/csv",
  "parents": [],
  "metadata": {
    "nature": "reported",
    "capture_channel": "document",
    "permitted_uses": ["research"]
  }
}
```

Choose the actual evidence nature/channel; uploading bytes does not authenticate their content. Metadata requires explicit permitted uses. Filenames are descriptive basenames, never storage paths. Artifact reads verify retained size and hash; transformations check their requested purpose. See [artifacts and CSV contracts](artifacts.md).

`/api/state` returns the full projection; use paginated records for larger ledgers. The server has no general response-size cap, while native/MCP clients bound the projections they consume.

## Operation and record-contract index

All operations below are registered by the current service. The five selected scientific backends—PolyMetriX, PolyConstruct, COSMolKit, molrs and GROMACS—are installed in this cloud environment; capability discovery reports the actual runtime configuration. Their scientific inputs and limitations remain explicit.

| Module | Operations | Contract reference |
| --- | --- | --- |
| Scientific foundation | `validate_formulation`, `compile_campaign`, `simulate_cure`, `propose_experiments`, `normalize_observation`, `verify_requirement` | Foundation notes below |
| Evidence | `search_evidence`, `resolve_definition`, `register_claim`, `compile_lab_protocol` | Evidence notes below |
| Manufacturing | `analyze_cycles` | [Manufacturing](manufacturing-contracts.md) |
| Forms, routes and continuous production | `compile_manufacturing_plan`, `assess_material_efficiency` | [Process contracts](processes.md) |
| Process learning and advice | `fit_process_model`, `recommend_adjustment` | [Learning contracts](learning-contracts.md) |
| Recursive research | `fit_bayesian_process_model`, `propose_model_experiments`, `evaluate_hypothesis`, `compare_candidates` | [Research contracts](research.md) |
| Material transformer | `transform_materials` | [Material representations and transforms](material-transformer.md) |
| Material research compiler and learning | `compile_material_research`, `build_material_dataset`, `fit_material_model`, `rank_material_candidates`, `advance_material_research` | [Discovery compiler, models and research loop](material-discovery.md) |
| External dataset audit | `import_benchmark_dataset`, `reconcile_benchmark_dataset`, `create_benchmark_split` | [Dataset identity, missingness and pilot contract](material-learning.md) |
| Material representations and baselines | `build_material_representation`, `import_material_representation`, `benchmark_material_model`, `fit_material_residual_model`, `predict_material_model` | [Representations, grouped benchmarks and residuals](material-models-contract.md) |
| Selected thermal research | `compile_thermal_md_protocol`, `run_thermal_verification`, `analyze_density_temperature`, `analyze_diffusion_window` | [Thermal and trajectory contracts](thermal-research.md) |
| Molecular/process bridge | `compile_mix_simulation`, `run_mix_simulation`, `analyze_mix_simulation`, `evaluate_mix_process_screen`, `assess_mix_screen` | [Exact model/formulation/process contracts](mix-simulation.md) |
| Prototype tooling | `probe_tooling_runtime`, `compile_tooling_design`, `generate_tooling_geometry`, `assess_tooling_fit`, `assess_tooling_inspection`, `propose_tooling_revision`, `build_tooling_review_package` | [Exact CAD/revision contracts](tooling.md), [dimensional CSV and uncertainty](tooling-metrology.md) |
| Development gate | `assess_candidate_machine_fit`, `validate_development_model`, `assess_procurement_gate`, `review_procurement_gate` | [Development OS, frozen model/machine/batch/quote contracts](development-os.md) |
| External development | `prepare_external_service_packet`, `intake_external_service_report`, `assess_external_service_report` | [Exact-batch service evidence and selected disclosure](external-services.md) |
| Residual capacity | `plan_cell_capacity` | [Declared calendars and protected paid work](cell-planning.md) |
| Offline acquisition | `retain_edge_packet`, `replay_edge_packet` | [Local outbox and idempotent source-timed replay](edge-buffer.md) |
| Polymer informatics | `run_polymer_md_reference`, `analyze_atomistic_neighbors`, `build_rheology_dataset`, `fit_rheology_surrogate`, `predict_rheology_surrogate`, `check_rheology_channel`, `screen_rheology_candidates` | [Program, source/units and engineering boundaries](polymer-informatics.md); [rheology models](nvidia-rheology.md) |
| Material appearance | `inspect_materialx_asset` | [Retained resource-free MaterialX appearance](material-assets.md) |
| Material supply context | `import_supply_geojson`, `evaluate_supply_scenario`, `assess_material_supply` | [Trade/GIS/network records and discovery binding](industry-context.md) |
| Computational platform | `compile_computational_program`, `require_program_result` | [Program source, bindings, checks and runtime](computational-platform.md) |
| Parameterized physics | `evaluate_viscosity`, `evaluate_pvt`, `simulate_thermal_history`, `simulate_cure_kinetics`, `estimate_stretch_thickness` | [Physics cards and models](physics.md) |
| Candidate design | `propose_formulations`, `propose_molecular_designs` | [Formulation and molecular design](design.md) |
| CSV ingestion/derivation | `ingest_measurement_csv`, `derive_curve_features`, `normalize_process_csv` | [Artifacts and transforms](artifacts.md) |
| Scientific adapters | `describe_polymer`, `build_polymer`, `build_polymer_topology`, `analyze_structure`, `analyze_trajectory`, `prepare_md`, `run_md` | [Installed adapters](adapters.md) |
| Geometry | `import_geometry` | [Bevy geometry projection](../runner/README.md#geometry-and-retained-trajectory-scenes) |
| Gateway | `ingest_gateway_export`, `read_opcua`, `close_acquisition`, `apply_machine_change` | [Gateway contracts](gateway.md); `apply_machine_change` is a registered denial, without a write adapter |
| Product and commercial lifecycle | `evaluate_qualification`, `evaluate_process_window`, `assess_manufacturability`, `evaluate_quote`, `evaluate_funding`, `export_transfer_package` | [Lifecycle contracts](lifecycle.md) |
| Portable evidence | `export_material_package` | Portable package notes below |
| Governance | `audit_work_orders`, `revise_work_order`, `audit_implementation` | [Revised orders and audit contracts](implementation-plan.md#auditing-and-revising-operating-work-orders) |

`GET /api/state` supplies `record_kinds` for validated record registration. Core kinds are `source`, `material`, `grade`, `lot`, `campaign`, `execution`, `specimen` and `claim`; each linked module defines its additional record types. Derived result kinds are created by operations rather than arbitrary `/api/records` payloads. Records retain `sequence`, `id`, `kind`, `created_at`, `payload`, `parents`, `previous_hash` and `hash`.

### Foundation notes

- `validate_formulation` accepts `{basis,ingredients}` with `mass_as_supplied` in grams or `phr` on an explicit 100-part resin basis. Nested known fractions plus declared unknown must close; reactive concentrations retain as-supplied versus active-polymer semantics. Undefined chemistry stays undefined.
- `compile_campaign` accepts `{campaign_id}` or a full campaign with `name,family,adapter,formulation,requirements`. Families are `silicone.addition_cure`, `thermoplastic` and `thermoset`; backends are `simulation` and `manual_protocol`. It retains diagnostics and an exact input snapshot. `ready` is a software-plan status.
- `simulate_cure` and `propose_experiments` use the explicitly fictional cure proxy. The finite grid has at most 2500 temperature/duration pairs and 100 selected points; its cost proxy is not manufacturing cost or Bayesian optimization. Parameterized source-linked physics uses the separate [physics operations](physics.md).
- `normalize_observation` requires origin/channel, property, value, unit and method revision, retaining bounds, uncertainty and inputs. Physical records require existing specimen/execution/lot lineage and matching conditions; reported records require a source; predictions/simulations require a model revision.
- `verify_requirement` takes `{campaign_id,observation_ids}` and evaluates physical, uncensored evidence using compatible units, exact method/context and supplied uncertainty. It returns pass/fail/inconclusive while keeping production `NOT_QUALIFIED`. Application-specific confirmation and responsible release use the [lifecycle contracts](lifecycle.md).

### Evidence notes

`search_evidence` takes `{query,limit?,kinds?}`: literal-phrase FTS5 or substring fallback, query length 1–500 characters, limit 1–200. It searches source/claim/question/hypothesis records; retrieval does not verify their assertions. `resolve_definition` takes a `material_id`, `grade_id` or `lot_id`, returning canonical material/grade context, supplied representations and ancestry.

`register_claim` takes `{text,source_id,scope,span:{start,end,quote},...}`. Unicode-codepoint offsets and the quote must match the retained source exactly; the reported claim remains unreviewed. Core `/api/records` claim registration retains a reported source-linked assertion but does not require this anchored-span contract.

Evidence record kinds include `formulation_revision`, `procedure_revision` and `requirement_revision`, each with a name and optional source IDs. A formulation revision validates its `formulation`; a procedure declares bounded `{operation,parameters}` steps and `required_capabilities`; a requirement declares numerical criteria with property/unit/method. `compile_lab_protocol` takes `{procedure_id,available_capabilities?}` and binds only the manual-operator backend, returning ready/blocked without actuating equipment.

### Portable packages

`export_material_package` takes `{record_id,requested_use?:"research"}`. It verifies ledger integrity and artifact-purpose permissions, then retains a ZIP artifact containing `manifest.json`, ancestor records and original ancestor artifact bytes. Its result includes `package_artifact_id` and `download_path`. The lifecycle `export_transfer_package` operation instead retains a scoped record-link closure; the raw `GET /api/export/{id}` returns JSON ancestry. Packaging does not grant publication rights, physical qualification or release.

## Queued jobs and dependency workflows

Jobs accept any operation in the current service registry. A repeated `request_key` returns the same attempt only when operation and input match; a conflicting reuse is rejected. Retries require a terminal attempt and create a distinct ID. Statuses are `queued`, `running`, `succeeded`, `failed`, `cancelled` and `interrupted`. Export the job's `latest_event_id` to retain request/event/result ancestry together.

Cancellation records intent; it does not claim immediate termination of a running Python computation. A completed computation can retain its result while the final attempt is cancelled. Restart marks unfinished attempts interrupted rather than silently repeating them. One backend owns the ledger worker lease.

Workflow nodes have `{id,operation,input,depends_on?,bindings?}`. A binding is `{field:{node,path:[key_or_index,...]}}`; its producer must be a declared dependency, and the field must not already be supplied in input. Compilation rejects cycles, unresolved dependencies and unregistered operations through blocked diagnostics. Execution retains each job/result; a failed predecessor blocks dependent work. Workflow `request_key` reuse is scoped to the same compiled plan. These compile/submit/read/cancel routes are dedicated workflow surfaces, not ordinary service operations.

## MCP and CLI

The optional NVIDIA worker adds `GET /api/nvidia` and `GET /api/digital-twins` retained collections, and `POST /api/nvidia/demo` seeds the explicit synthetic seven-stage program. `polyforge nvidia-demo` also compiles it, returning its workflow plan. The ordinary jobs, programs, MCP and Bevy interfaces execute that same plan.

Its operations are `probe_nvidia_runtime`, `run_nvidia_thermal`, `run_nvidia_rigid`, `build_nvidia_thermal_dataset`, `fit_nvidia_thermal_surrogate`, `predict_nvidia_thermal_surrogate`, `export_twin_snapshot` and `replay_twin_telemetry`. Record a `twin_definition` through the existing records API. Probe results retain actual package/code identity and CPU/CUDA availability; capability reads do not launch a runtime probe.

Numerical runs take `{name?,source_ids,material_id?,parameters,purpose?}` with the bounded SI contracts in [NVIDIA physics](nvidia-physics.md). Rigid previews currently support the research purpose. Dataset creation accepts generated `{case_id,group_id,role,parameters}` cases or one retained `artifact_id` containing the exact thermal-field schema, preserving null labels. Fitting takes `{dataset_id,model?,device?,max_test_rmse_K?,purpose?}`. Inference takes `{model_id,cases_artifact_id,device?,purpose?}` and rejects extrapolation or a failed reference gate. Full fields, numeric model weights, diagnostics and failures are retained artifacts with source permissions and hashes.

Twin definitions bind exact ledger records, optional retained geometry, declared transforms and signal identities. Exports produce actual `.usda` and a manifest; absent machine CAD and physical properties remain unknown. Replay accepts retained cycle IDs or gateway snapshot artifact IDs, a timezone-aware `as_of`, explicit freshness timeout and optional unit-aware thresholds. It preserves quality, timestamps, censoring/unknowns and blocks unavailable numeric samples. It does not read an endpoint, actuate machinery or predict maintenance/part defects. See [integration guide](nvidia-platform.md), [surrogate contract](nvidia-surrogates.md) and [digital twins](digital-twins.md).

`polyforge polymer-informatics-demo` and `POST /api/polymer-informatics/demo` compile the separate nine-stage/eighteen-node control described in [polymer informatics](polymer-informatics.md). Its seven operations are listed above. All preserve source context and declared units; reduced-unit MD/neighbor geometry is not calibrated SI rheology, and the analytic channel check is not a filling solver or trained PINN. Viscosity screening needs an exact candidate-to-source-backed-card assignment and rationale; missing assignments stay unknown and no controller changes follow.

These seven operations currently accept `purpose: research` only. MD takes `{source_ids,material_id?,name?,parameters,display_mapping?}`; the optional display mapping requires `{sigma_m,tau_s,source_id,basis:"visualization_only"}`. Neighbor analysis takes `{md_simulation_id,frame_index?,cutoff_sigma?,device?}` and consumes the exact retained MD frame. Dataset creation takes `{name,source_ids,material_id?,model_id,curves}` or an `artifact_id` plus explicit `label_origin: reported|simulation_reference`; imported roots use `{schema:"polyforge.rheology_dataset/0.1",rows}`. Rows retain identities, roles, K, s⁻¹, Pa·s, null labels and optional censor qualifiers/bounds. Fitting takes `{dataset_id,model?,device?,max_test_log10_rmse?}`. Inference takes `{model_id,rows_artifact_id,device?}` with retained source root `{rows:[{row_id,temperature_K,shear_rate_s1}]}` and requires a passing gate and in-domain conditions.

Channel checks take `{source_ids,material_id?,parameters}` with prescribed consistency, flow index, pressure gradient and half-gap. Candidate screening takes `{proposal_id,assignments,operating_points,viscosity_window}`; each assignment has `{definition_id,model_id,source_ids,rationale}`, and `model_id` is an exact Cross-WLF card. Out-of-card-domain points retain null values. Full input fields and source/units boundaries are in [the primary guide](polymer-informatics.md#public-operations), with [numerical rheology model contracts](nvidia-rheology.md).

`inspect_materialx_asset` takes `{artifact_id,source_ids,material_id?,name?,purpose?}`. It checks inherited purpose declarations before reading bytes or invoking the MaterialX worker, retains exact XML and inspection digests, and produces a `material_appearance_asset`. `material_id` names an exact existing `material`, without binding engineering properties. Native-invalid documents remain `appearance_document_invalid`; native-valid unknown categories/types remain `appearance_document_unresolved`. Missing literals stay null. Unsafe resource/executable XML or worker failure retains `material_appearance_failure` and raises an error carrying `result_record_id`. The asset never writes physics-model cards or solver parameters. See [appearance inputs and limits](material-assets.md).

Start the local HTTP service, then run:

```sh
python -m polyforge mcp --endpoint http://127.0.0.1:8080
```

The stdio bridge uses one JSON-RPC 2.0 message per line, supports `initialize`, `ping`, `tools/list` and `tools/call`, and advertises POLYFORGE 0.3.0. It supports protocol versions `2024-11-05`, `2025-03-26` and `2025-06-18`. Notifications have no response. Tool failures return MCP `isError: true`; successful calls include text and structured content.

`materials.<operation>` exposes each registered operation. Additional tools are `materials.register_record_revision`, `materials.register_grade_or_lot`, `materials.record_execution`, `materials.submit_computation`, `materials.read_job`, `materials.compile_workflow`, `materials.run_workflow` and `materials.read_workflow`; `materials.export_material_package` uses the portable-package operation. Aliases `materials.ingest_measurements` and `materials.derive_properties` map to measurement import and curve derivation. `register_record_revision` takes `{kind,data,parents?}` and uses the same validated record registry; derived results such as procurement assessments cannot be forged through it. The service contracts remain authoritative; tools do not accept executable shell text or create a live external integration.

CLI entry points include `operate NAME INPUT.json`, `submit NAME INPUT.json --wait`, `workflow-compile INPUT.json`, `workflow-run PLAN_ID --wait`, `artifact-put FILE`, `artifact-get ID --output FILE`, `material-lab-demo`, `polymer-informatics-demo`, `development-os-demo`, `mix-simulation-demo`, `tooling-demo`, `export RECORD_ID`, `integrity` and `audit-plan`. The material-lab, polymer-informatics and development-OS commands retain and compile synthetic/numerical control programs; execution uses the returned plan through the ordinary workflow runtime or Bevy. Use `python -m polyforge --help` for options. Remote submission/workflow/MCP commands use `--endpoint`; direct ledger/artifact commands use the global `--db` option. `artifact-get` creates a new output file and does not overwrite an existing one.


The Rust `polyforge-core` gateway exposes fixed `ingest-edge`, `run-program`, `assess-gate` and newline-delimited `stdio` commands. It uses the same loopback API, validates strict JSON and source bindings, verifies exact canonical-record and original artifact hashes, and never executes caller shell text. A computationally successful program can contain held engineering/procurement decisions. Direct `assess-gate` returns exit 2 for a retained hold. See [the typed core and stack contract](stack-selection.md).

A procurement policy may freeze `simulation_policy_id`; its assessment must supply the exact matching `mix_assessment_id`. The OS replays source, geometry, trajectory and process checks. Reduced-unit diagnostics do not satisfy engineering readiness through a copied success flag. Earlier documentary review policies retain their explicit scope; none grants purchasing or physical-execution authority.


Tooling records are `tooling_design`, `tooling_cell_profile` and `tooling_inspection_plan`. Designs bind an exact material definition, reproducible machine fit and separately sourced nominal-wall slit screen, with per-group parameter evidence and immutable parent hashes. The fixed CadQuery template exports nominal part geometry and compensated cavity/core geometry in millimetres. `generate_tooling_geometry` accepts `{compilation_id,runtime_probe_id?,purpose?}`; a selected probe must match the actual worker code/version identity.

`assess_tooling_inspection` takes `{plan_id,geometry_id,artifact_id,purpose?}` and reads the original CSV after exact-revision and permitted-use checks. All requested replicates, uncertainty and unknown context remain retained. `propose_tooling_revision` takes `{assessment_id,purpose?}` and produces review-only feedback. An explicit new design can reference `supersedes_id` and `feedback_assessment_id`, with `revision_actor` and `revision_reason`; changed part dimensions require corresponding material/process bindings.

`build_tooling_review_package` requires `{geometry_id,fit_assessment_id,inspection_assessment_id,feedback_proposal_id,purpose?}`. It replays the exact fit, inspection and feedback, retaining an SVG footprint, HTML review sheet and CAD file references. The ordinary portable package operation or full program-run evidence export supplies a ZIP with original sources. All tooling outputs keep `tool_cutting_authorized: false`; a declared envelope or dimensional pass is not machining or production release. Rust program results surface tooling engineering/dimensional outcomes in `gate_decisions` separately from computational completion. See [the tooling guide](tooling.md).


## Residual-cell retrofit and source inventories

`GET /api/retrofit` returns declared plans, operator rosters, original/normalized recordings, health assessments, exception reports and internal review packets. `GET /api/engineering-sources` returns nonexecuting ZIP inventories. `POST /api/retrofit/demo` accepts `{}` to use retained/cached supplied sources or `{archive_artifact_ids:[id1,id2,id3]}` to select three existing research-permitted ZIPs; it seeds and compiles eight stages/sixteen nodes. It does not poll a machine. `polyforge retrofit-demo` exposes the same preparation through the CLI.

The ordinary operations are `audit_engineering_archive`, `read_modbus`, `assess_retrofit_plan`, `ingest_auxiliary_recording`, `analyze_auxiliary_health`, `route_retrofit_exceptions` and `prepare_retrofit_review_packet`. They use the same API, jobs and `materials.<operation>` agent tools. The two registerable input kinds are `retrofit_plan` and `retrofit_operator_roster`; derived evidence cannot be registered as an input. Exact schemas and selected-source examples are in [retrofit.md](retrofit.md), [modbus-worker.md](modbus-worker.md) and [auxiliary-telemetry.md](auxiliary-telemetry.md).

Modbus supports read functions 1–4 only. Interface registration freezes the device/register map, value semantics, optional vendor-status/Unix-clock tags and transport declaration. Read requests provide only an existing session, declared cycle association and bounded timeout. A successful transport read does not provide native source quality/time; normalized cycle actuals require the declared evidence. Rust edge ingestion accepts the same read-only Modbus interface and preserves its source clocks.

Rust program results project retrofit plan, health, exception and packet decisions separately from computational success, including the retained runtime/motion/controller-replacement/message flags when present. Ordered collected bindings use `{items:[{stage,path},...]}` in programs and `{items:[{node,path},...]}` in workflows; every producer must be an explicit dependency. Lists preserve source order and are limited to sixteen ports. No nested collections or implicit dependencies are accepted.


## Molecular candidate screening and scientific review

`molecular_screening_plan` and `discovery_brief` are validated registerable inputs.
`screen_molecular_candidates`, `verify_molecular_screening`,
`compile_discovery_brief` and `review_discovery_brief` use the existing job,
workflow and MCP operation registry. `selected_candidate_ids` in brief compilation
are local candidate row labels, not global ledger references. Read-only state is
available at `GET /api/molecular-screening` and `GET /api/discovery-review`.
`POST /api/candidate-discovery/demo` accepts `{}` or
`{audit_artifact_ids:[...]}` (at most sixteen artifacts) and prepares eight stages
without running them. [Full schemas, numerical profile and scientific boundaries](candidate-discovery.md).

## Correlated measurement evidence

`measurement_model` and `measurement_limits` register source-bound declarations.
`analyze_measurement_evidence`, `verify_measurement_analysis` and
`assess_measurement_conformance` use the same operation/job/MCP registry and
append separate analysis, verification and conformance records. Read collections
at `GET /api/measurement-evidence`. `POST /api/measurement/demo` accepts `{}` or
`{audit_artifact_ids:[...]}` and prepares twelve stages/twenty-four nodes without
starting execution. [Full contracts and numerical limits](measurement-evidence.md).

HTTP JSON input, MCP stdin and CLI JSON files reject nonfinite values and
nonzero tokens that would underflow to zero before domain validation. Normal
finite JSON integers/floats retain their previous types. Original measurement
artifacts additionally require duplicate-free JSON and exact axis/model/context
bindings. No calibration, source authenticity or physical release follows from
a successful numerical check.

## Industrial signal evidence and local diagnostics

`POST /api/industrial/demo` accepts `{}` or `{archive_artifact_ids:[ten distinct retained ZIP IDs]}` and prepares ten stages/twenty nodes. `polyforge industrial-demo` uses the same idempotent preparation. `GET /api/signal-drift` lists frozen `signal_drift_plan` inputs and derived assessments. `assess_signal_drift` accepts `{plan_id,recording_id,as_of,purpose?}`, where `plan_id` is the signal plan and its exact retrofit plan remains a separate binding. [Full signal schema](signal-drift.md).

`audit_engineering_archive` accepts optional `profile`, either the unchanged `bounded_source` default or explicit `workspace_reference`. The latter permits 4,096 files / 8,192 entries and hashes stored symlink bytes without following them; the shared compressed/expanded/member limits remain 16 / 32 / 8 MiB. The profile and limits are retained and replayed. `route_retrofit_exceptions` accepts optional `signal_assessment_ids` with up to eight distinct monitors; drift and unresolved source checks produce independent internal cases. Review packets accept up to sixteen archive audit IDs.

The Rust CLI's optional `--diagnostics-file` is local configuration, not a remote API input or record field. With Cargo feature `diagnostics`, actual SDK spans append to that explicit bounded JSONL path; stdout and authoritative results remain unchanged. A feature-disabled binary rejects the selected flag before execution. Signal assessments appear in Rust `gate_decisions`, retaining their unresolved/breach status separately from computational completion. See [the connected guide](industrial-platform.md) and [diagnostic contract](industrial-telemetry.md).
