# POLYFORGE development operating system

POLYFORGE connects in-house materials research to a bounded outsourced-development review, a declared shop calendar and retained process evidence. The working unit is an exact material definition: grade, formulation, process and conditioning/ageing context, with source-backed results and immutable revisions. A high model score alone cannot release a trial, place an order or qualify a part.

The four modules share the existing evidence ledger, operation registry and computational-program runtime:

| Module | Retained inputs and decisions | Workspace |
| --- | --- | --- |
| Development gate | Exact machine envelope, frozen model confirmation, applicability review and bounded toll-development policy | `GET /api/development-gate` |
| External services | Provider declarations, exact batches/samples, draft requests, quotes, selected disclosure and reported test evidence | `GET /api/external-services` |
| Cell planning | Declared machine/staff calendars, protected paid commitments and proposed development slots | `GET /api/cell-planning` |
| Edge buffering | Original read-only export packets, source quality/timestamps and idempotent central replay receipts | `GET /api/edge-buffer` |

Use the [API reference](api.md) for transport and the [computational platform](computational-platform.md) for program compilation, execution and retained stage checks. These are local software workflows; supplier availability, laboratory authenticity, machine condition and physical qualification remain separate evidence questions.

## Develop and confirm in house

Begin with an application-specific question, such as a weather-resistant housing, spray fitting, seal or hollow reservoir. Record the exact formulation/process identity and property methods, units, conditioning and ageing requirements. Retain unknown conditions, failed trials, uncertainty and non-detects. Simulation and synthetic controls remain distinguishable from reported or physical evidence.

Fit and compare models using grouped data. The development gate currently supports the independent multivariate ARD Gaussian-process `material_model`; it does not automatically accept every learner or surrogate available elsewhere in POLYFORGE. Freeze a `model_confirmation_plan` before adding its confirmation evidence. The plan binds the immutable model, feature table/schema and every definition/group pair to be evaluated.

Confirmation groups must be separate from training groups, inspected holdout groups and groups already used as confirmation evidence. Reusing an earlier confirmation group does not create fresh prospective evidence. Every frozen case must be accounted for, and evidence already inspectable in the ledger before the plan was frozen is rejected. Ledger sequence establishes this software ordering; it cannot prove that a person had never seen the results or authenticate their actual measurement time.

`validate_development_model` checks exact identity, group, method, conditions and fidelity. Missing values, unknown context, incomplete features and extrapolation remain unresolved. For each target it retains point residuals, RMSE, group counts and coverage:

- A point is covered when its residual falls inside the stated comparison interval, combining model uncertainty with the greater of declared label uncertainty and future-observation noise.
- A group is covered only when all its applicable points are covered. Unresolved points prevent a complete assessment.
- The gate compares the **lower endpoint of the 95% Wilson coverage interval**, together with minimum group count and maximum RMSE, against a policy frozen in advance.

This matters for small pilots: even three independently declared groups with perfect observed coverage have a Wilson lower endpoint of about **0.4385**. They cannot meet a policy requiring a lower endpoint of 0.8. Coverage still depends on genuinely independent groups, representative conditions and defensible uncertainty; the software does not authenticate those assumptions.

An explicit `model_applicability_review` binds the exact model and candidate definition to formulation, process, conditioning and ageing context. Feature ranges or a shared polymer-family name do not establish chemical compatibility or applicability to an outdoor part. Existing failed holdout checks remain visible.

## Check necessary machine bounds

A `machine_capability_profile` binds an existing machine and its exact controller revision to either `injection_moulding` or `extrusion_blow_moulding`. Every supported limit must be declared, with null used for unknown limits.

Injection checks use clamp force, total shot volume and melt-temperature range. Extrusion-blow checks use clamp force, parison mass including flash, melt-temperature range and blow pressure. `assess_candidate_machine_fit` also needs the projected area of all cavities/runners, relevant pressure and a declared clamp margin. Necessary clamp demand is:

`0.1 × projected_area_cm2 × pressure_MPa × clamp_margin` in kN.

The result is `within_declared_machine_envelope`, `outside_declared_machine_envelope` or `insufficient_machine_data`. Passing establishes only these source-declared bounds. It does not assess tool dimensions, opening/ejection, machine condition, pressure losses, filling/packing, drying, residence time, cooling or degradation. An Engel or Bekum identity does not supply missing specifications or process evidence.

## Make outsourcing a bounded evidence decision

Keep formulation research and evidence review in house, then define a specific external compounding, testing or moulding request when the required quantity, methods and development question are clear. A `development_batch` binds the exact material definition, mass and named samples. Declared sample states do not dispatch material or reconcile physical inventory.

Provider information and accreditation remain source declarations until responsibly reviewed. Record the exact method revision, specimen/material scope, conditions, applicable dates and retained scope documents. A laboratory name or an ISO/IEC 17025 statement does not authenticate accreditation for a particular test.

Quotes retain known and unknown minimum mass, sample count, price basis, currency, turnaround and validity dates. Vendor-specific minimum quantities are not universal compounding or laboratory limits. Missing cost, lead time or terms are unknown rather than zero, free or immediately available.

`procurement_gate_policy` freezes the candidate, machine profile, model, confirmation plan, applicability review, **`verification_batch_id`**, quantity, currency, budget, lead-time bound, target-probability threshold, grouped-confirmation thresholds and required laboratory properties. `verification_batch_id` must be known to clear minimal external verification. The reviewed report must concern that exact batch; where the toll request names a batch, it must be the same batch. A passing report for a similar formulation or another lot cannot substitute.

The current gate requires an explicit **all-in quote with `price_basis: "total"`**, in the policy currency. Per-kg and per-sample quotes can be retained, but do not establish setup and other charges; they leave the gate held until a total quote is supplied. Known minimum mass/sample requirements, source-declared confidentiality, ownership, cleanout and residual-return terms, quote validity and turnaround must also satisfy the frozen policy. No implicit currency conversion or omitted-cost assumption is made.

Retain both the original laboratory report and its structured measurements. `intake_external_service_report` binds provider, request, definition, batch and report revision. `assess_external_service_report` rechecks retained bytes, exact methods/conditions/scope, uncertainties, dates and responsible authenticity review. Missing, censored or ambiguous results remain explicit.

Minimal verification requires **all applicable requested replicates** to support the modeled bounds. A failing, missing or censored replicate prevents this check from passing; one convenient passing point cannot hide the others. Passing numeric evidence must have its full declared uncertainty interval within the applicable bounds. Valid negative or borderline finite points remain available as research labels, avoiding pass-only training. None are automatically added to a training set or converted into authenticated physical observations.

`assess_procurement_gate` replays machine, confirmation and external-evidence checks against the frozen inputs. It also checks conditional model target probabilities, domain and applicability. The joint target-probability lower bound uses the Gaussian marginals and a union bound; it is conditional on the model and evidence assumptions. Synthetic ancestry and synthetic/simulation-only model confidence cannot clear real toll-development review.

The output is `hold_for_evidence` or `ready_for_toll_review`, with each blocked reason retained. An accepted `review_procurement_gate` re-evaluates the assessment at review time and records `accepted_budgeted_toll_review`. This records responsible review of a bounded development plan. Procurement, purchase-order sending, physical execution, production release, qualification and machine writes remain unauthorized.

See [external development services](external-services.md) for batch, report, quote and uncertainty contracts.

## Disclose only selected material

`prepare_external_service_packet` creates a JSON or ZIP packet from the request and an explicit subset of its disclosure allowlist. Rights for both research and the declared disclosure use are checked before selected bytes are read. The packet does not automatically collect formulation details or ancestor artifacts from the evidence graph.

The result is `prepared_not_sent`: no supplier is contacted, no quotation is requested externally and no order is placed. Internal ancestry exports and review packages can contain broader evidence; they are not a substitute for the selected supplier packet. Review the exact selected contents before any separately authorized disclosure.

## Protect paid work before proposing development time

Declare machine calendars and an aggregate staff-pool calendar, with explicit capacities, availability and task durations. Unknown staffing or calendar information is not spare capacity. Capacity does not establish skills, qualified processes, OEE, production rate or unattended-operation capability.

`plan_cell_capacity` first validates and preserves source-backed protected paid commitments. It rejects invalid or conflicting protected commitments rather than moving, shortening or dropping paid work. Remaining tasks are proposed deterministically with paid production before CNC tooling before development, respecting dependencies, deadlines and simultaneous machine/staff availability.

The planner uses contiguous, nonpreemptive task intervals. It cannot split work across calendar gaps, infer changeovers or solve a globally optimal schedule. Unreported paid commitments cannot be protected automatically. A task without a feasible interval remains unplanned with its reason.

Results are `proposed_no_commitment`. They reserve no machine/staff time and dispatch no work. A proposed slot does not override a held material gate or authorize a moulding trial. See [cell planning](cell-planning.md).

## Retain evidence through disconnection

`EdgeOutbox(path)` durably queues original normalized gateway-export packet bytes in local SQLite, even when the central service is unavailable. A stable message ID, byte digest, exact acquisition session and interface-configuration hash bind each packet. Reusing an ID for different content is rejected. This transport queue is not an alternative evidence authority.

`retain_edge_packet` checks retained source rights and exact session/interface binding. `replay_edge_packet` ingests through the existing read-only gateway and commits cycles, status and acknowledgement atomically. A lost acknowledgement or concurrent retry returns the original central result without duplicating cycles in that central ledger.

Source timestamps, status, calibration and signal semantics survive forwarding. Bad, stale or unknown quality remains unknown; missing values are not zeros. Replaying historical data does not make it current. Acquisition state follows source chronology rather than arrival order; a newer disconnection survives an older packet, and terminal completion takes precedence.

The supported packet inputs are the existing read-only Euromap 63 file and OPC UA export contexts. This adds no Euromap 67, Modbus, serial or live PLC adapter. A machine-reported pressure or temperature is not evidence of a calibrated cavity sensor. No parameter-write endpoint or controller replacement is introduced. External AI remains outside the legacy controller; this foundation buffers evidence rather than controlling the machine. See [edge buffering](edge-buffer.md).

## Connected synthetic control

Create and compile the example in a separate ledger:

```sh
python -m polyforge --db /tmp/polyforge-development-os.sqlite3 development-os-demo
```

The equivalent local route is `POST /api/development-os/demo` with `{}`. Both return identifiers including `program_id` and `workflow_plan_id`; creation/compilation does not execute the plan. Submit that returned plan through `POST /api/workflows`, or use the browser/Bevy program controls connected to the same service. Read records through `/api/records/{id}` and the four workspace routes above.

The connected example has **12 stages and 24 expanded workflow nodes**. It fits a synthetic GP, freezes three new lot groups before their labels, checks a fictional machine envelope, prepares selected disclosure, assesses an exact-batch report with a retained non-detect, holds toll-development review, protects paid capacity, replays a historical buffered packet twice and exports an internal review package.

Successful software execution means the expected controls passed, including the **held** procurement gate. All suppliers, offers, laboratory results, staffing, machine limits and process signals in this example are invented. It proves neither material performance nor available manufacturing capacity. The control passed in an isolated database, in a normal installed wheel outside the checkout, and in the retained workspace. **857 Python tests, 38 Rust tests and nine browser workflows passed**; the Python check resumed after an external process interruption. See [verification details](verification.md) and [the retained execution report](examples/development-os-run.json).


Agents can retain the registered source, formulation, batch, request, quote, review and calendar contracts through `materials.register_record_revision` with `{kind,data,parents?}`. It uses the same service validation as the record workbench and HTTP API. The ten new computations are ordinary `materials.<operation>` tools and jobs. A provider packet remains a prepared local artifact; there is no message sender or purchasing tool in this workflow.
