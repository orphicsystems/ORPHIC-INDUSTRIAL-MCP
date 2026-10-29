# Material research compiler and discovery engine

POLYFORGE connects a structured material research specification to retained feature
tables, grouped property evidence, learned response models and a proposed next
experiment batch. The compiler produces a reviewable intermediate representation
(IR) and a real dependency workflow. It does not perform a physical experiment or
convert model confidence into material qualification.

The [material transformer](material-transformer.md) is the deterministic
**evidence-to-feature** component: it resolves supplied composition, quantities,
selected descriptors and explicitly bound computations into a typed representation.
It is not a trained neural transformer. The Gaussian-process (GP) models are the
learned **feature-to-response** component. Neither component claims de novo
chemical generation, a feasible synthesis route or an identified causal mechanism.

```mermaid
flowchart LR
    S[Research specification] --> C[Compiler passes and sealed IR]
    M[Material definitions and source evidence] --> T[Feature transformer]
    T --> C
    E[Grouped observations and methods] --> C
    C --> D[Dataset snapshot]
    D --> G[Independent property GPs]
    G --> A[Candidate acquisition and experiment table]
    A --> N[New retained observations]
    N --> R[Immutable specification revision]
    R --> C
```

## Public surfaces and retained records

Register a `discovery_spec` through `POST /api/records` using `{kind,data,parents?}`,
or through `Service.record`. The following operations share the synchronous HTTP,
queued-job, CLI and MCP operation surfaces described in [the API contract](api.md).
They return `{result,record}`.

| Operation | Required input and output |
| --- | --- |
| `compile_material_research` | `{spec_id,purpose?}` → `discovery_compilation` with an `ir_id`, ready/blocked status, diagnostics and an optional `workflow_plan_id` |
| `build_material_dataset` | `{feature_table_id,targets,rows,holdout_group_ids,grouping_unit,fidelity,spec_id?,purpose?}` → immutable `material_dataset` |
| `fit_material_model` | `{dataset_id,hyperparameters,purpose?}` → `material_model` containing independent property models and held-out diagnostics |
| `rank_material_candidates` | `{model_id,feature_table_id,costs,budget,cost_unit,max_count,policy,...}` → `discovery_decision`, including eligible/rejected candidates and the selected experiment table |
| `advance_material_research` | `{spec_id,decision_id,new_rows,actor,reason,next_budget,purpose?}` → a new `discovery_spec` linked to the prior specification and decision |

`GET /api/discovery` supplies the discovery-record projection. Generated tables,
datasets, models, IRs, compilations and decisions are operation outputs, not
user-editable substitutes for source evidence. No update/delete operation edits
scientific history.

Every consuming operation checks the requested `purpose` against all inherited
permitted-use declarations. An empty or conflicting declaration denies that use.
Absent declarations do not establish legal rights. Synthetic ancestry remains
synthetic; models and derived tables do not become physical measurements.

## Research specification

A draft requires `name` and one supported scientific `family`: `thermoplastic`,
`silicone.addition_cure` or `thermoset`. Registration preserves unresolved scientific
dependencies. Compilation determines whether the computational program is ready.
Unknown specification and operation fields are rejected rather than silently
ignored.

| Field | Contract |
| --- | --- |
| `feature_schema_id` | Exact immutable feature-schema revision; its ordering, units, semantics and encodings define the model inputs |
| `training_definition_ids` | Definitions whose selected observations populate calibration and held-out rows |
| `candidate_definition_ids` | Explicit unobserved material-definition pool to rank; no chemical structures or formulations are invented by this operation |
| `rows` | Evidence bindings described below; features are resolved from definitions, not supplied as an untraceable numerical matrix |
| `targets` | 1–8 unique property targets with a method, exact conditions, unit, direction and numerical bounds |
| `grouping_unit`, `holdout_group_ids` | Whole `lot`, `execution` or `source` groups reserved for held-out diagnostics |
| `fidelity` | Exactly one of `synthetic`, `physical`, `reported` or `simulation`; mixed-fidelity scalar fitting is unsupported |
| `hyperparameters` | Explicit settings for every target property; see the GP contract below |
| `costs`, `budget`, `cost_unit` | Positive cost for every candidate, a nonnegative batch budget and one shared declared cost-unit label |
| `max_count`, `policy` | Batch limit 1–16; `target_probability` or `information_gain` |
| `feature_constraints` | Optional list of at most 64 declared feature bounds, with units |
| `chemistry_constraints` | Optional supported family constraint; currently addition-cure silicone `hydride_to_vinyl` min/max |
| `allow_exploration` | Boolean, default false; controls candidates outside the observed training-feature bounding box |
| `minimum_distance` | Nonnegative batch separation in standardized ARD feature distance |
| `pending_definition_ids` | Experiments already awaiting observations; their references, rights and resolved features must be valid |
| `procedure_id` | Optional preparation/testing `procedure_revision`; only the bound manual-operator capability is supported here |
| `source_ids`, `permitted_uses`, `notes` | Source evidence, further restrictions and research context |
| `unresolved` | Up to 128 explicit unresolved questions; these keep compilation blocked |
| `supersedes`, `previous_decision_id` | Optional immutable research-revision links |

Lists are bounded to 256 distinct identities. A ready program requires nonempty
training and candidate definition lists. One material family is supported per
fitted dataset; cross-family transfer is not inferred from similar feature values.

A target binds its scientific meaning as well as its unit. The following sketch
uses **structural placeholders and invented limits; it is not executable or a
material recommendation**:

```json
{
  "name": "Illustrative property investigation",
  "family": "thermoplastic",
  "feature_schema_id": "FEATURE_SCHEMA_ID",
  "training_definition_ids": ["TRAIN_DEFINITION_IDS"],
  "candidate_definition_ids": ["CANDIDATE_DEFINITION_IDS"],
  "targets": [{
    "property": "tensile_strength",
    "unit": "MPa",
    "quantity_kind": "generic",
    "method_revision": "EXACT_RETAINED_METHOD_REVISION",
    "conditions": {"conditioning": "EXACT_RETAINED_CONDITION_OBJECT"},
    "direction": "maximize",
    "min": 25,
    "max_holdout_rmse": 8
  }]
}
```

Each target needs `min` and/or `max`; `min` must not exceed `max`. Its optional
`max_holdout_rmse` is a positive threshold in the target unit. Property identities
must be unique within the program. Measurement conditions must match the retained
condition object exactly; equivalent-looking protocols or differently encoded
conditions are not silently pooled. Temperature values require an explicit
absolute-temperature or interval kind. Uncertainty and noise use intervals and
receive no Celsius/Kelvin offset.

Feature constraints are expressed in the encoded feature's unit. For an `ln`
feature that means the dimensionless log-ratio representation, not the original
physical unit. The transformer preserves the reference quantity used in that
encoding. Supported descriptor/PVT units use the same bounded converter as the
transformer; unsupported or incompatible units remain errors.

For `hydride_to_vinyl`, the family must be `silicone.addition_cure`, each selected
definition must bind a formulation revision, and the retained accounting must
resolve the declared ratio within the specified bounds. Missing functional-group
concentrations, undefined denominators or failed constraints produce diagnostics.
The compiler does not relax the limits, infer proprietary composition or establish
network conversion from this ratio.

## Eight compiler passes

| Pass | Retained meaning |
| --- | --- |
| `resolve` | Resolve exact schema, material definitions, family and optional procedure; preserve unresolved questions and unbound capabilities |
| `quantities_and_methods` | Validate target identities, methods, condition objects, quantities and bounds |
| `chemistry` | Apply only supported declared family constraints; unresolved chemistry remains a blocker |
| `feature_transformation` | Retain training/candidate feature tables; any unresolved necessary feature produces diagnostics |
| `evidence_and_groups` | Check label bindings, evidence fidelity, methods, physical genealogy, whole-group splits and data-use purpose |
| `model_binding` | Bind explicit per-property GP/noise settings and registered discovery operations, including representable numerical scales |
| `lower_workflow` | Validate costs, budget, candidate/pending references, constraints and policy; create concrete operation nodes and result bindings |
| `seal` | Retain the IR, source/feature digests, capability snapshot, pass reports, diagnostics and inherited use restrictions |

Diagnostics include the pass, field, code and message. Blocked compilations retain
that information and have no executable workflow plan. Tables created while
checking a failed program remain evidence of the transformation attempt; they do
not imply that the research program passed.

A ready compilation retains a `discovery_ir` and a `workflow_plan`. Its core has
three actual nodes:

1. `build_material_dataset`, using the retained training table and exact labels.
2. `fit_material_model`, with `dataset_id` bound to the first node's retained record.
3. `rank_material_candidates`, with `model_id` bound to the second node's record.

An optional fourth, independent node compiles the bound manual protocol. It does
not prepare specimens, actuate equipment or authorize a physical trial. The IR
reports the physical procedure as `unbound` or `manual_review_only`.

Compilation does not run the GP or acquisition nodes. Submit the returned
`workflow_plan_id` through the workflow API/CLI to execute them. Normal job and
workflow attempt/failure/cancellation records apply. Numerical runtime failures can
still occur under the retained model assumptions; a ready plan is not a claim of
scientific success. The seal is a reproducibility/integrity record, not independent
source authentication or an approval signature.

## Grouped material evidence

A dataset row has the following **non-executable structural shape**:

```json
{
  "definition_id": "MATERIAL_DEFINITION_ID",
  "group_id": "INDEPENDENT_GROUP_RECORD_ID",
  "observations": {
    "tensile_strength": "RETAINED_OBSERVATION_OR_INSPECTION_ID"
  }
}
```

The dataset requires 4–256 rows, at least three calibration rows, variation in the
calibration features and at least one entirely held-out group. Every selected
definition must have a complete feature vector. Only `before_experiment` columns
are eligible for prospective models; realized after-experiment quantities cannot
be inserted as nominal inputs. Availability declarations are retained contracts,
not independent authentication of historical measurement timing.

Each row binds exactly the target-property identities. Every label must be an
existing `observation` or `inspection` with an exact value (`qualifier: =`), finite
value, explicit nonnegative uncertainty, matching property/method/conditions and
`scope.material_definition_id`. Censored bounds are not converted into scalar
labels. A label cannot be reused for another row. At most one property vector per
material/group pair is accepted; repeated readings require explicit pooling
outside this contract.

Physical evidence additionally requires:

- A physical inspection belongs to a completed physical cycle and physical work
  order. Its group is the actual work-order lot, and the order already binds the
  exact material definition.
- A physical observation belongs to a specimen and completed physical execution.
  Its group matches the specimen's lot or that execution; specimen method,
  conditions and exact material-definition binding must agree.
- The actual lot's grade resolves to the definition's material. If the definition
  selects a grade, the actual grade must be that exact grade.

A reported dataset must group by `source`, and every reported label's retained
`source_id` must be that group. Synthetic and simulation labels carry their exact
`scope.group_id`; simulation observation registration also retains its declared
model revision. Synthetic ancestry cannot be promoted to a nonsynthetic training
claim.

Entire selected groups are held out. This prevents explicit within-group
train/holdout leakage; it does not establish independence between lots or setups,
control confounding, or make multiple specimens independent experiments. The
snapshot retains the grouping rule and source hashes for inspection.

## Learned multivariate property models

Each property has an independent ARD squared-exponential GP. The inputs can be
multivariate; no cross-property covariance is learned. A model record preserves
the dataset, feature-schema identity and digest, family/fidelity, target contracts,
training/held-out groups, raw training arrays, normalization, kernel parameters,
Cholesky factors, coefficients and NumPy version.

`hyperparameters` must name exactly the target properties. For each property:

| Setting | Meaning |
| --- | --- |
| `length_scales` | One strictly positive value per standardized feature, in schema order |
| `signal_std` | Positive quantity in the property unit; an assumed kernel amplitude |
| `future_noise_std` | Positive quantity in the property unit; assumed independent noise for a proposed future measurement |
| `noise_floor` | Optional nonnegative quantity, default zero; effective training noise is the maximum of retained observation uncertainty and this declared floor |
| `prior_mean` | Optional absolute property quantity; omission uses and labels the empirical calibration-response mean |

At least one effective calibration noise standard deviation must be positive.
Scales must be numerically representable. Fitting adds no jitter, optimizes no
hyperparameters and silently repairs no covariance matrix. Singular systems are
reported as failures.

Feature centers and population standard deviations use **calibration rows only**.
Constant-feature scales are one, with a zero-width training bound. Held-out
responses do not set the prior mean, normalization or posterior. Serialized GP
factors, normalization and coefficients are checked against their retained
training/kernel/noise before prediction.

Held-out reports preserve predictions, actual values, residuals, RMSE, bias and
95% interval coverage. Their uncertainty combines latent posterior variance with
the held-out label uncertainty/noise floor. A declared RMSE gate that fails blocks
candidate acquisition. An omitted gate stays unspecified rather than automatically
passing. These metrics are descriptive diagnostics, not untouched confirmation or
established interval calibration.

Uncertainty is conditional on the declared kernel and independent-noise model.
Feature uncertainty is retained by the transformer but is not propagated into the
GP. Within-group response covariance and shared effects are not modeled. The
training bounding box and nearest-training distance are limited applicability
screens; they are not chemical feasibility, a convex-hull test or validation of a
material family.

## Acquisition, constraints and budget

Candidate features must use the exact fitted schema identity and digest. Each
candidate needs a positive cost in the declared `cost_unit`; all batch costs and
the budget share that label. No currency conversion or implicit price source is
provided.

Two policies have separate purposes:

- `target_probability` computes each property's probability of satisfying the
  declared min/max under its predictive normal distribution. The joint value is
  the product of independent marginal probabilities; the acquisition score is
  that value divided by candidate cost.
- `information_gain` sums each property's Gaussian latent-observation information
  estimate, `log(hypot(epistemic_std, future_noise_std)) - log(future_noise_std)`,
  and divides by cost. The result is in nats under the declared independent-noise
  assumptions. It is not mechanism discrimination or a causal experiment design.

The decision retains every candidate, mean, latent/predictive uncertainty, domain
flag, nearest-training distance, marginal probability and information estimate.
It records explicit reasons for unresolved features, a different family, violated
feature bounds, failed held-out gates, observed feature vectors or pending work.
Unless `allow_exploration` is true, an out-of-box candidate is ineligible. Allowing
exploration does not validate extrapolation.

Pending definitions are transformed under the fitted schema. Both their identities
and equivalent feature-vector aliases are excluded. Already observed feature
vectors include inspected held-out data. Batch selection also excludes duplicate
vectors even when `minimum_distance` is zero. Distance uses calibration
normalization and the first target model's ARD lengths; it is a declared numerical
separation screen, not a chemical distance metric.

Pareto flags compare eligible predicted means using each target's maximize/minimize
direction. They do not establish a physically feasible Pareto frontier, and the
flag itself does not replace the selected acquisition policy. Selection greedily
orders score per cost, then applies batch-size, diversity and budget bounds.
Budget accounting uses decimal representations of supplied costs without an
overspend tolerance; a zero budget selects no positive-cost experiment. This is
not a joint batch optimizer or an optimal knapsack solution.

A decision returns `proposed` when a batch is selected and
`no_eligible_candidates` otherwise. Its experiment table retains definition,
material, formulation revision, planned input quantities, target measurement
contracts and cost. Every row remains `physical_execution_authorized: false`;
responsible preparation/testing and physical evidence remain separate work.

## Supply context

Supply context can constrain acquisition independently of its property score. `supply_assessment_ids` attach exact-candidate assessments; `supply_policy:"observe"` is the default. `"require_declared_capacity"` also freezes a positive `supply_required_rate`, exact grade-to-network/destination `supply_destinations`, explicit `supply_reference_date` and nonnegative `max_supply_age_days`. Every candidate needs an assessment at that input rate, and all known supplied ingredients need destination bindings. Unresolved grades, wrong destinations, insufficient declared capacity and stale/future-dated snapshots cannot satisfy the gate. The compiler lowers the same fields into acquisition; the research update removes completed candidates' assessments while retaining the remaining context. See [supply contracts](industry-context.md) for the schema and synthetic disruption example. These are research constraints, not delivery promises or application qualification.

## Advance using new evidence

`advance_material_research` requires the prior specification, one of its retained
decisions, new evidence rows, an actor/reason and an explicit `next_budget`.
Observations must concern selected candidate definitions, use fresh groups outside
all previous calibration and inspected held-out groups, and have been retained
after the decision. The engine revalidates old and new evidence through the full
dataset contract before recording the revision.

The new specification appends the observations and selected definitions to its
training pool, removes completed candidates and their costs, preserves held-out
groups and carries selected-but-unobserved candidates into the pending list. It
links `supersedes` and `previous_decision_id` and records actor/reason and the new
budget. It does not mutate the original dataset, model, decision or specification.

Compile and execute that new revision to fit an updated model. Reused held-out
diagnostics have already been inspected; they do not become a fresh confirmation
campaign. The engine does not automatically claim a discovery, stop for material
qualification or authorize production when predicted targets are satisfied.

## Run the executable software example

The CLI creates a bounded, fully synthetic two-feature/two-property fixture and
compiles it. It returns a `spec_id`, `compilation_id`, `compilation_status`,
`workflow_plan_id` and diagnostics. Existing fixture records are reused on repeat;
the CLI can retain a new compilation without rewriting the original source data.

```sh
source scripts/env.sh
polyforge --db /tmp/polyforge-discovery.sqlite3 discovery-demo
polyforge --db /tmp/polyforge-discovery.sqlite3 serve --port 8086
```

In a second activated terminal, replace `WORKFLOW_PLAN_ID` with the actual ID
returned by `discovery-demo`, then execute the plan:

```sh
polyforge workflow-run WORKFLOW_PLAN_ID --endpoint http://127.0.0.1:8086 --wait
```

The fixture declares supplied filler fraction and nominal temperature as inputs,
12 synthetic material/evidence rows in four groups, one whole held-out group, two
invented response properties and six unobserved candidate definitions. The actual
three-node computation builds the dataset, fits the response GPs and retains a
ranked candidate decision. All compositions, methods, conditions, observations,
limits and costs are invented software controls. No material has been synthesized,
no manufacturing recipe has been established and no physical result is validated
by executing this example.
