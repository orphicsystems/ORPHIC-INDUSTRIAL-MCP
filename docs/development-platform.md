# Material discovery, composite development and operational hand-off

POLYFORGE keeps chemistry/process development and supply operations as different responsibilities over shared evidence. The research side proposes material definitions, predicts scoped properties and evaluates instrumented trials. The operations side considers exact grades, availability and explicitly qualified alternatives. A supply scenario cannot establish polymer compatibility; a fitted property model cannot establish stock, delivery or substitution authority.

The existing dataset audit, representation, grouped-benchmark, residual and thermal work remains available. Three additional modules connect formulation/process proposals, development feedback and evidence hand-off through the same service, jobs, computational programs, browser and Bevy runner. The catalog's `intelligence_layer` field exposes these responsibilities without claiming that every operation is a trained AI model. Scientific cure kinetics belongs to material/process development.

```mermaid
flowchart LR
    Sources[Original data and exact identities] --> Models[Typed features and scoped property models]
    Models --> Design[Constrained composite and process proposals]
    Design -->|Bind an exact grade, formulation and trial lot| Plan[Frozen development trial]
    Instruments[Retained instrument and cycle evidence] --> Assess[Process and response assessment]
    Plan --> Assess
    Assess --> Review[Reviewed research feedback]
    Review -->|Eligible labels and independent groups| Models
    Assess --> Confirmation[Physical confirmation and responsible release]
    Confirmation --> Handoff[Exact application and process hand-off]
    Handoff --> Supply[Availability scenarios and alternative review]
```

The arrows are evidence contracts. They do not dispatch synthesis, actuate a press, retrain a model automatically or transfer qualification between grades. Generated composites must acquire their own exact definition, grade/formulation/lot binding and physical evidence before reaching a qualified operational review.

## Implemented workstreams

| Responsibility | Working operation | Retained outcome |
| --- | --- | --- |
| Composite and inverse formulation development | `propose_composite_formulations` | Matrix/filler/additive fractions, exact supplied grades, morphology/process quantities, constrained candidates and optional existing GP acquisition |
| Instrumented development | `compile_development_trial`, `assess_development_trial`, `advance_development_trial` | Frozen protocol, actual-versus-prescribed deviations, negative/censored outcomes, eligible learning bindings and a reviewed next step |
| Downstream hand-off | `build_material_handoff`, `assess_material_substitution` | Exact application/interface/grade/process evidence, reproduced qualification/window checks, responsible release links and separate supply context |

The [composite contract](composite-development.md), [trial contract](development-trials.md) and [hand-off contract](material-handoff.md) give the complete payloads and limits. The public workspace projections are `GET /api/composites`, `/api/development-trials` and `/api/material-handoffs`. Registration uses the existing `POST /api/records`; all six operations are also available through queued jobs, CLI and MCP.

## Formulation and process intelligence

Composite spaces declare supplied matrix/filler/additive roles and exact grade revisions. Mass and volume fractions have different meanings. Conversion requires material density, matching reference conditions and an explicit density basis; bulk pellet/powder packing density cannot substitute for material density. Unknown constituent composition or density stays unknown. Reference-volume arithmetic does not predict measured composite density, stiffness, weather resistance or seal performance.

The finite search conserves fractions, applies declared process bounds and can screen candidates with the existing scoped multivariable GP. Varying mixture/process inputs must appear in its feature schema. Morphology descriptors remain explicit prospective inputs; omitted morphology and model-scope limitations stay visible. The caller's component/process applicability declaration is retained evidence, not authenticated coverage.

This path currently consumes the internal typed `material_model`, whose small-study bounds remain unchanged. The larger fingerprint/embedding learner from [material learning](material-learning.md) remains a separate, retained-model contract; its external-table errors are not automatically transferable to mixed formulations or moulding trials. No neural molecular generator, synthesizability planner, fiber-orientation/warpage solver or automatic molecular-stability qualification is asserted.

## Instrumented trials and learning

The trial binds an exact material definition, grade, optional disclosed formulation, application, lot and work-order scope. A compounded definition requires matching lot formulation identity; undisclosed commercial-grade composition remains unreported. Conditioning, ageing and response methods/units stay explicit. The protocol freezes recipe quantities and tolerances, but `execution_ready` remains false because no actuation adapter is bound.

Assessment consumes selected original cycles, inspections and specimen observations. It distinguishes prescribed values from actual readings, rejected/interrupted cycles from completed cycles, and missing values/censor bounds from point labels. Eligible scalar labels require matching definition/lot/method/conditions, complete in-window process actuals, explicit uncertainty and the existing discovery lineage checks. Replicates are not silently averaged into independent training groups.

Reviewed feedback exposes eligible bindings to `build_material_dataset` or `advance_material_research`. Those operations still enforce cohort size, grouping, fidelity, fresh evidence and held-out/confirmation requirements. An out-of-window result can remain useful evidence, but it cannot silently label the nominal process definition; retain a reviewed definition of the actual process context first.

## Application-first pilot

Use one component/application and a fixed response method before expanding the search. The following are development scopes, not selected commercial grades or predicted acceptance values:

The [current commercial-development priority](manufacturing-priorities.md) leads with technical injection work and treats extrusion blow moulding as a targeted hollow-part route. That prioritisation leaves both scientific routes supported and keeps buyer demand, machine readiness and qualified process windows separate.

| Part family | Material/process questions to retain | Evidence needed before transfer |
| --- | --- | --- |
| Outdoor enclosure or radome | Exact UV-stabilized resin/additive grade; filler, morphology, moulding temperature/pressure and geometry | Alignment/impact, relevant optical/RF or ingress requirements, retained properties after specified exposure |
| Spray nozzle, valve or fitting | Exact PP/PA/POM or other selected grade, filler/loading, orifice and sealing-surface process history | Chemical/fluid identity and concentration, dimensional consistency, pressure/flow and sealing evidence |
| Blow-moulded reservoir or hollow cover | Exact HDPE/PP or selected grade, multilayer construction, parison/stretch history and wall distribution | Impact/leak/stress-cracking and chemical/UV exposure at the actual wall/assembly scope |
| Rigid body plus LSR/TPU seal | Separate rigid and soft grades, formulation/cure/post-cure, interface and sequence | Adhesion/compression-set/sealing results through specified temperature, UV and chemical cycles |
| Recyclate or alternative feedstock | Exact feedstock/lot, disclosed and unknown fractions, contamination and process variation | Independent-lot durability/process evidence and fresh confirmation of the selected application |

A material-family name does not specify a stabilizer package, elastomer mix, manufacturing window or service lifetime. Source-reported values and simulation remain useful research evidence; qualified transfer requires the application's actual scoped confirmation and responsible release.

## Review a complete software control

```sh
source scripts/env.sh
polyforge development-demo
# With the local service running, use the returned plan:
polyforge workflow-run WORKFLOW_PLAN_ID --wait
# The same plan can run through Bevy:
runner/target/debug/polyforge-runner --headless --once \
  --run-workflow WORKFLOW_PLAN_ID --wait
```

`POST /api/development/demo` adds/reuses the same source-linked synthetic program; compile it through `compile_computational_program`. The six stages create model-screened composite proposals, compile a separate reference-grade trial, distinguish clean feedback from deviations/non-detects, record a reviewed repeat decision and retain a development-only hand-off. There is no claim that a generated composite was manufactured in the reference trial. The unchanged material-lab program remains a separate 22-node learning/thermal control.

Hand-off readiness requires the exact application/interface requirements, a reproduced passing physical evaluation, physical process-window boundary evidence and the corresponding responsible release. Its result is `ready_for_operational_review`, not substitution authorization. An alternative needs its own evidence and explicit change genealogy. Static capacity/shortfall results remain separate from technical readiness, current inventory, delivery commitments and procurement decisions.
