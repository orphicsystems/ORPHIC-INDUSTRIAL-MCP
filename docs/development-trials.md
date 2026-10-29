# Instrumented material-development trials

The development-trial contract joins an exact material definition to an existing moulding work order, application, lot, recipe, conditioning history and ageing context. It prepares a reviewable protocol, assesses explicitly selected process/response evidence and retains a reviewed next-step decision. It uses the existing ledger, manufacturing records, specimens, observations, discovery models and job owner. It does not introduce another scheduler or operate a machine.

This is the measured-feedback side of polymer/composite development. It is separate from supply-network scenarios. A trial may inform subsequent property modelling; it does not establish an alternative resin's procurement status, physical authenticity, outdoor lifetime or release authority.

## Freeze the planned trial

Register `development_trial_plan` through the existing record endpoint. The material definition, work order, application and sources must already exist:

```json
{
  "name": "Outdoor enclosure material development / trial revision 1",
  "definition_id": "EXACT_MATERIAL_DEFINITION_ID",
  "work_order_id": "EXACT_WORK_ORDER_ID",
  "application_profile_id": "EXACT_APPLICATION_PROFILE_ID",
  "conditioning": {
    "revision": "conditioning-protocol/1",
    "conditions": {
      "temperature": {"value": 23, "unit": "C"},
      "duration": {"value": 24, "unit": "h"}
    }
  },
  "ageing": {
    "revision": "unaged-control/1",
    "conditions": {
      "regime": "unaged_control",
      "exposure": {"value": 0, "unit": "h"}
    }
  },
  "criteria": [
    {
      "id": "retained-strength",
      "property": "tensile_strength",
      "unit": "MPa",
      "method_revision": "RETAINED_TEST_METHOD_REVISION",
      "min": 30,
      "min_count": 1,
      "conditions": {"test_temperature": {"value": 23, "unit": "C"}}
    }
  ],
  "source_ids": ["RETAINED_TRIAL_AND_METHOD_SOURCE_ID"],
  "purpose": "research"
}
```

The identifiers and numerical criterion are illustrative, not a commercial grade recommendation or engineering acceptance value. Use the actual component target and method evidence. Conditioning/ageing conditions are declarations linked to sources; the software does not authenticate that the exposure occurred. Hours are not outdoor service years.

The plan freezes the candidate material/grade, optional formulation revision, application, lot and exact assembly/part/machine/tool/recipe scope. It snapshots the recipe's named quantities and development tolerances and retains the bound record hashes. Candidate material/grade conflicts and an order prebound to a different candidate are rejected. A declared candidate formulation must match an explicitly formulation-bound trial lot for the protocol to be ready. An undisclosed commercial-grade formulation remains `unreported`; it is not inferred from the polymer family.

The response conditions are normalized by adding the exact declared `conditioning` and `ageing` objects to each criterion's conditions. A conflicting copy is rejected. Imported inspections and specimen observations must retain those actual conditions in the same normalized form; the assessment never copies planned exposure onto a measurement that lacks it.

Use `null` for unknown conditioning/ageing context. Empty/unknown nested values remain unknown. Compiling an incomplete plan yields a retained blocked protocol. Responses in C/K require explicit `quantity_kind: "absolute_temperature"` or `"temperature_interval"`; measurement uncertainty always uses interval conversion.

Supported routes are injection moulding, extrusion blow moulding, injection stretch blow moulding, LSR moulding and multilayer coextrusion blow moulding. Scope validation checks declared part/tool/machine/recipe compatibility. It does not independently establish installed options, mould suitability, material-family physics, filler/fiber processing, LSR adhesion or machine condition. Use the existing process-route/physics and lifecycle contracts for those separate evaluations.

`supersedes`, `actor` and `reason` retain a new plan revision. Old plans, recipes, observations and protocol hashes remain unchanged. A revised plan must retain the application identity; a different application requires a separate plan.

## Compile without dispatching equipment

`compile_development_trial` accepts:

```json
{"plan_id": "EXACT_DEVELOPMENT_TRIAL_PLAN_ID", "purpose": "research"}
```

The derived `development_trial_protocol` has `status: ready|blocked`, diagnostics, source/context warnings, exact scope, copied recipe, response criteria and plan hash. Missing grade binding, unknown conditioning/ageing, unknown measurement context or a missing process tolerance blocks readiness. A missing explicit formulation-to-lot binding also blocks a declared formulation.

`execution_ready`, `physical_execution_authorized` and `machine_write_enabled` remain false. Ready means the declared research protocol is complete. The operation creates no cycle, specimen or observation and sends no controller setpoint, robot command or synthesis request. The configured acquisition/ingestion adapters can retain actual data separately; the trial assessment consumes that evidence afterward.

For discovery-ready physical inspections, prebind `material_definition_id` on the work order before generating observations. For physical specimen observations, prebind it on the specimen. Legacy work orders remain reviewable, but the assessment cannot retroactively invent those bindings.

## Assess process and response evidence

`assess_development_trial` accepts explicit selections:

```json
{
  "plan_id": "EXACT_DEVELOPMENT_TRIAL_PLAN_ID",
  "compilation_id": "OPTIONAL_EXACT_DEVELOPMENT_TRIAL_PROTOCOL_ID",
  "cycle_ids": ["RETAINED_CYCLE_ID"],
  "inspection_ids": ["RETAINED_INSPECTION_ID"],
  "observation_ids": [],
  "purpose": "research"
}
```

A supplied compilation must belong to the exact plan hash. Cycles must belong to the trial work order; inspection cycles must be explicitly selected. Observation specimens must retain the exact trial lot, completed execution, work-order binding, method and conditions. Conflicting material/grade/process/lot scope is retained with an exclusion reason rather than silently mixed into the trial. All selected evidence, including ignored records, remains ancestral evidence of the assessment.

Process values are converted to the frozen prescription's units before computing signed deviations. Missing/incompatible actuals remain unresolved. Completed, rejected and interrupted cycle counts remain separate. Explicitly out-of-tolerance values yield `outside_declared_window`; no selected cycles or missing actuals/tolerances yield `inconclusive`.

Response screening compares the declared uncertainty interval with the criterion. It retains exact responses, uncertainty overlap, missing responses and method/conditioning/ageing mismatches. A non-detect such as `<0.05` is retained as a reporting bound with `value: null` in the comparison, not as zero or as an exact observation. Censor bounds remain ineligible for scalar model updates. Responses from rejected/interrupted cycles remain visible, with their negative process outcome, and cannot become completed-trial scalar labels.

The derived `development_trial_assessment` keeps separate process and response outcomes. Its overall status is:

| Status | Meaning |
| --- | --- |
| `blocked` | Planned protocol lacks the required explicit context |
| `requires_review` | Process outcomes/deviations or response intervals lie outside the declared research bounds |
| `inconclusive` | Evidence, uncertainty, actual process context or eligible learning bindings are incomplete |
| `ready_for_research_update` | Complete within-window process evidence and within-bound responses supply eligible research labels |

These are development outcomes, not qualification dispositions. Even a `ready_for_research_update` result may contain too little independent evidence for a model fit or confirmation. Synthetic ancestry remains synthetic. Physical origin and specimen/instrument declarations are not independent authenticity checks.

One assessment accepts at most 256 selected cycles, 1024 total response records and 8192 criterion-response checks. A plan has at most 32 criteria and 64 prescribed process parameters. Unknown operation/plan fields and requested evidence uses outside inherited permitted uses are rejected.

## Reuse the evidence in the existing research engine

`learning_handoff.eligible_labels` retains each uncensored, completed, process-window-matched label with its exact material definition, lot group, fidelity, method, units, conditions and observation binding. It invokes the existing discovery label checks; physical fixtures additionally reuse the existing lifecycle measurement-lineage checks. The hand-off does not convert an inspection's origin or synthesize a specimen.

`learning_handoff.discovery_row_candidates` emits the existing `build_material_dataset` row shape only when one unique usable label exists for every selected property:

```json
{
  "definition_id": "EXACT_MATERIAL_DEFINITION_ID",
  "group_id": "EXACT_ACTUAL_LOT_ID",
  "observations": {"tensile_strength": "EXACT_UNCENSORED_OBSERVATION_ID"}
}
```

Multiple replicates for one property remain explicit in `ambiguous_replicates`. They are not averaged, selected arbitrarily or emitted as repeated independent GP rows. Retained `process_inspection_ids` expose eligible inspections for the existing process-dataset path. Missing or out-of-window process actuals remain retained but cannot automatically label a frozen nominal-process definition; explicitly represent their actual process context before reusing them in another study.

To fit a material model, combine reviewed rows across actual definitions/lots with a complete typed feature table, exact target method/conditions, an explicitly chosen target direction and bounds, a consistent fidelity and an untouched held-out group. Call `build_material_dataset`, then the existing `fit_material_model`/acquisition path. Existing requirements still apply: at least four evidence rows, varying prospective features, no reused labels, whole-group separation and exact physical lineage where applicable. Repeated readings do not create independent lots. Source-reported observations need source grouping and therefore do not become automatic lot-grouped trial labels.

For an active discovery decision, use the reviewed row candidates as explicit new rows through `advance_material_research`. That API still verifies selected candidate identities, newer evidence, fresh groups, budgets and prior-data exclusion. The trial contract does not bypass those checks or silently retrain a model.

## Record the reviewed feedback decision

`advance_development_trial` accepts:

```json
{
  "assessment_id": "EXACT_DEVELOPMENT_TRIAL_ASSESSMENT_ID",
  "actor": "RESPONSIBLE_RESEARCHER",
  "reason": "Source-backed interpretation and next-step rationale",
  "decision": "revise",
  "next_plan_id": "EXACT_REVISED_DEVELOPMENT_TRIAL_PLAN_ID"
}
```

Decisions are `revise`, `repeat`, `stop` and `request_confirmation`. Revision needs an explicit next plan; a repeat references the current plan unless another is supplied. The next plan must retain the application identity. Optional `previous_iteration_id` links a bounded review chain and rejects an already reviewed assessment or reused cycle/measurement evidence in that chain.

The immutable `development_trial_iteration` records the assessment, actor/reason, next plan and eligible evidence hand-off. It neither executes the plan nor schedules physical confirmation, updates a model, changes a recipe or creates a release. A request for confirmation remains a request; use the existing untouched-lot confirmation, qualification and responsible-release contracts for the actual disposition.

The workspace projection is `GET /api/development-trials`. Registered operations are available through existing jobs, computational programs, CLI/MCP and Bevy. Focused contracts are exercised by `python -m unittest discover -s tests -p test_development_trials.py -v` after activating `scripts/env.sh`.
