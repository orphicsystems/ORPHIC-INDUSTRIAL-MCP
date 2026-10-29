# POLYFORGE research and recursive learning

The research module adds explicit hypotheses, covariance-aware Bayesian process
surrogates, cost-bounded experiment proposals and research stopping decisions.
It uses retained `dataset_snapshot` records from the manufacturing learning
contract and preserves the supplied whole-lot calibration/holdout partition.

It does not claim to reproduce the separate seed-42 implementation described in
the original architecture. It does not implement a universal materials model,
Gaussian-process kernel, causal identification, optimal experiment design or
physical qualification.

## Bayesian process model

Operation: `fit_bayesian_process_model`.

```json
{
  "dataset_id": "dataset_snapshot:UUID",
  "degree": 1,
  "prior_precision": 1.0
}
```

The result is a retained `bayesian_model` record with its dataset as a parent.
The input snapshot and digest retain the exact configuration. Supported basis
sizes are two through six coefficients (`degree` 1–5), with enough calibration
rows for the requested basis dimension.

Only calibration rows determine the feature centre, scale and posterior:

`phi_j(x) = ((x - calibration_mean) / calibration_population_std)^j`,
`j = 0 ... degree`.

The coefficient prior is zero-mean Gaussian with precision
`prior_precision * I`, which must be strictly positive. Coefficients have the
dataset target unit because the polynomial basis is dimensionless. Whitening
and Cholesky solves implement the conjugate update without explicitly inverting
the observation covariance. Nonfinite values, asymmetric/singular/indefinite
noise covariance, numerical overflow and numerically singular posterior
precision are rejected. No hidden diagonal jitter repairs an invalid matrix.

Choose one observation-noise specification:

1. **Default:** each calibration inspection's declared positive uncertainty is
   treated as its independent observation-noise standard deviation. Zero values
   require an explicit alternative; they are not replaced silently.
2. **`noise_std`:** one explicitly declared positive independent noise standard
   deviation, expressed in the target unit.
3. **`noise_floor`:** an explicitly declared positive floor applied to the
   inspection uncertainty, expressed in the target unit. It cannot accompany
   `noise_std`.
4. **`noise_covariance`:** a square symmetric positive-definite covariance matrix
   for the calibration rows in retained order, expressed in target-unit squared.
   Full matrices support at most 512 calibration rows. This option cannot
   accompany `noise_std` or `noise_floor`.

The diagonal path supports the existing dataset limit of 10,000 total rows
without constructing a dense observation covariance matrix. The finite basis
has at most six columns.

The model contains:

- `basis`, posterior `coefficients` and `posterior_covariance`;
- `prior` and `observation_noise` assumptions;
- dataset identity, domain, feature/property units and method revision;
- training counts, lot IDs, inspection IDs and residual RMSE;
- held-out predictions, RMSE, mean actual-minus-predicted error, and descriptive
  coverage of nominal normal 95% prediction intervals;
- evidence origin, `training_nature`, `output_origin: "model_prediction"`, and
  an unqualified status.

Synthetic calibration data produces `nature: "synthetic"`. Physical calibration
produces `nature: "prediction"` and `training_nature: "physical"`; model outputs
are never physical observations. Neither result authorizes release.

For a new candidate, predictive variance is posterior coefficient variance plus
a declared noise assumption. With per-inspection or full training covariance,
the future marginal-noise approximation uses the median training variance.
Held-out intervals instead use the held-out inspection uncertainty (or explicit
`noise_std`/`noise_floor`). Cross-covariance between calibration noise and future
observations is not supplied. Shared lot/calibration effects must not be inferred
as solved by this model. Interval coverage is descriptive, not calibrated.

### Optional simulation discrepancy

A baseline/residual fit additionally requires all of:

```json
{
  "dataset_id": "dataset_snapshot:UUID",
  "degree": 2,
  "prior_precision": 1.0,
  "baseline_model_id": "simulation:UUID",
  "baseline_revision": "declared-model/1",
  "baseline_values": [
    {"inspection_id": "inspection:UUID", "value": 12.0, "unit": "g"}
  ]
}
```

There must be exactly one baseline entry for every calibration **and** held-out
inspection in the dataset. The example is a schema illustration; it must be
expanded to the full dataset. Baseline units are converted explicitly and the
baseline model record is included in lineage. The result type is
`bayesian_polynomial_discrepancy`; it fits `observed - baseline` and adds each
baseline back when reporting held-out outcomes. This cannot turn simulated
numbers into physical observations.

## Experiment proposals

Operation: `propose_model_experiments`.

```json
{
  "model_id": "bayesian_model:UUID",
  "candidates": [
    {"value": 38, "unit": "MPa", "cost": 1},
    {"value": 46, "unit": "MPa", "cost": 2}
  ],
  "target": {"min": 11.8, "max": 12.2, "unit": "g"},
  "budget": 3,
  "max_count": 2,
  "exploration_weight": 1,
  "allow_exploration": false
}
```

The result kind is `model_experiment_proposal`. Every candidate retains its
canonical value/unit, declared cost, predicted mean, epistemic and predictive
standard deviation, modelled target probability, eligibility reasons and score.
The selected list respects the total cost budget and maximum count. Costs are
declared relative costs unless the caller names another `cost_unit`; they are
not inferred prices or machine-energy measurements.

The deterministic acquisition ranks target probability plus normalized epistemic
uncertainty, divided by declared cost. This is a documented finite-grid heuristic;
it is not noisy expected improvement or a claim of optimality. Duplicate
canonical candidate values and nonpositive costs are rejected.

Out-of-domain points are ineligible by default. Explicit
`allow_exploration: true` enables research extrapolation and labels the candidate
`research_extrapolation: true`; it does not extend a qualified operating window.
A discrepancy model also requires an explicit `baseline_value` and optional
`baseline_unit` for each proposed point.

Outcomes distinguish `proposed`, `no_feasible_candidate`, and `budget_exhausted`.
No physical experiment or equipment command is dispatched.

## Research questions and hypotheses

`research_question` fields:

```json
{
  "name": "Outdoor housing material question",
  "question": "Which evidence distinguishes the competing failure explanations?",
  "requirement_refs": ["campaign:UUID"]
}
```

Requirement references may identify retained requirement sets/revisions,
campaigns, parts or qualification plans. The record remains an open research
question.

`hypothesis` fields:

```json
{
  "name": "Proposed mechanism",
  "statement": "An explicitly scoped research explanation",
  "scope": {"application": "outdoor"},
  "supporting_ids": ["claim:UUID"],
  "conflicting_ids": ["observation:UUID"]
}
```

The support/conflict labels are retained user assertions. The same evidence
cannot appear in both lists in one revision. `evaluate_hypothesis` accepts
`{"hypothesis_id":"hypothesis:UUID"}` and reports evidence presence, explicit
scope matching, unresolved context, nature and opposing evidence. It always
retains `assessment: "unreviewed"` and `truth_established: false`. This operation
does not use an LLM to adjudicate chemical or causal truth.

## Recursive research iteration

`research_iteration` is a retained record with these fields:

```json
{
  "campaign_id": "campaign:UUID",
  "model_id": "bayesian_model:UUID",
  "proposal_id": "model_experiment_proposal:UUID",
  "observation_ids": ["inspection:NEW_UUID"],
  "budget_spent": 4,
  "budget_limit": 20,
  "stop_policy": {
    "rmse_max": 0.2,
    "bias_max": 0.1,
    "coverage_min": 0.9,
    "min_new_observations": 1
  },
  "previous_iteration_id": "research_iteration:OPTIONAL_UUID"
}
```

The model may also be an existing `process_model`, with a matching
`change_proposal`. The optional previous iteration must belong to the same
campaign with nondecreasing spent budget. Observation IDs must identify new
inspection/observation records, excluding the model's existing calibration and
held-out inspections and evidence already counted in that iteration chain.

New observations must retain the model's property, method, compatible unit,
evidence origin and application context. Missing or mismatched context remains
insufficient information. Linking an observation does not refit the model;
`new_observations_used_for_fitting` is false. A revised dataset and new model
revision are separate explicit operations.

The stopping policy is an explicit research software heuristic. Outcomes use this
precedence:

1. `model_mismatch` when a supplied held-out RMSE, absolute bias or descriptive
   coverage check fails. This cannot be overridden by toy confirmation readings,
   candidate feasibility or exhausted budget.
2. `budget_exhausted` when the declared spent budget reaches its limit.
3. `no_feasible_candidate` when the selected proposal has no eligible points.
4. `insufficient_information` for blocked/unaﬀordable proposals or incomplete
   diagnostics, context, origins or observations.
5. `awaiting_measurements` when otherwise eligible research has no new observations.
6. `ready_for_confirmation` when the recorded research checks permit planning
   a distinct frozen confirmation exercise.

`rmse_max` and `bias_max` are required to reach the last state. If coverage is
required but the model has no coverage metric, the result is insufficient rather
than treated as a pass. Every iteration retains `release_authorized: false`.
Confirmation/release and actual new-lot evidence remain separate lifecycle
contracts. Inspected holdout diagnostics are development information for later
revisions; they must not be presented as untouched confirmation evidence.

## Candidate comparisons

`compare_candidates` accepts:

```json
{
  "candidate_ids": ["observation:UUID", "inspection:UUID"],
  "property": "tensile_strength",
  "unit": "MPa",
  "direction": "maximize",
  "scope": {}
}
```

It converts compatible units, preserves uncertainty and censor qualifiers, and
requires compatible method and condition context before ranking. Manufacturing
inspections derive their context through cycle/work-order lineage. Different
origins produce separate rankings and status `mixed_origins`; simulations and
physical measurements are never silently pooled. Censored bounds remain visible
and unranked. Method/condition gaps produce `context_mismatch`, with reasons.
No comparison grants material or product qualification.
