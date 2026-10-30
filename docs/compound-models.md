# Exact-compound research models

`CompoundModels` connects frozen compound recipes, process and exposure/test
features to separate property-response learners. It uses the existing isolated
materials worker and portable numeric JSON models. No new model architecture,
force field, dependency environment or machine interface is introduced.

A fitted model and a reproduced calculation are distinct from an experimentally
validated compound. The supplied five-family fixture is explicitly synthetic.
Every output retains `actual_compound_validation_established: false`,
`qualification: NOT_QUALIFIED` and false production, procurement, physical
execution, machine-write and external-message authority. Prospective independent
confirmation is a separate operation.

## Public operations

| Operation | Input | Retained result |
| --- | --- | --- |
| `fit_compound_models` | `{dataset_id, purpose?: "research"}` | `compound_model_fit`, with a separate target head, original numerical traces, selection and error/calibration gates |
| `predict_compound_properties` | `{fit_id, artifact_id, purpose?: "research"}` | `compound_property_prediction`, with one retained outcome for every query/target pair |
| `verify_compound_models` | `{result_id, purpose?: "research"}` | `compound_model_verification` after reconstructing original evidence and rerunning the isolated worker |

Inputs use existing exact ledger IDs. The dataset and query contracts are in
[compound evidence](compound-evidence.md). The optional purpose currently accepts
research only. The model layer does not infer ingredient equivalence, substitute
another grade or fill missing labels or future process measurements.

## Fixed, grouped fitting

The study plan freezes mean, ridge and/or random-forest configurations before
fitting. The mean model is always retained as a baseline. Every target receives
its own label/feature eligibility mask, preserving missing, censored, mismatched
method/unit and unknown-context rows with reasons. One missing response does not
remove a usable observation from other response heads.

Fitting requires at least four complete labelled training rows in three
independent groups and the plan's minimum complete validation-group count. The
existing worker fits preprocessing on labelled training rows only. Missing
feature values cannot silently become calibrated query predictions: the host
excludes such rows from eligible labels and withholds corresponding queries.

Candidate selection minimizes **validation group-balanced MAE**, using exact
decimal-rational residual statistics so tiny errors cannot become a false tie.
Exact ties use the fixed configuration order. Final-test outcomes do not select a model. The
selected model is then checked against the study's predeclared:

- independent validation, calibration and final-test group counts;
- final-test MAE and RMSE;
- improvement in final-test group-balanced MAE over the mean baseline;
- availability of the finite-sample group conformal quantile;
- maximum prediction-interval width;
- final-test independent-group coverage of complete reported measurement
  uncertainty intervals.

The conformal radius comes from each calibration group's maximum absolute
point-label residual. Its finite-sample rank is computed by the existing worker.
Too few groups produce an unavailable radius, never infinity or a fabricated
confidence interval. Calibration assumes exchangeable independent groups from
the declared population. Each property's interval is marginal; separate
five-property intervals do not establish a joint all-properties success
probability or a field-lifetime guarantee. Calibration does not establish
generalization to another chemical system, ingredient lot, process or ageing
method.

Coverage is assessed separately from point-label calibration. The complete
reported measurement interval must lie inside the model interval for each
eligible row; a group is covered only if all of its eligible rows are covered.
These comparisons use exact decimal-rational endpoints from the retained mean,
calibration radius, measurement and normalized uncertainty. Display rounding
cannot erase a narrow interval around a large value. Reported uncertainty and
its source basis are not authenticated by these calculations. Input/process
measurement uncertainty is not analytically propagated through the learner;
residual intervals are conditional on the represented input/measurement regime.
A different instrument or input-noise population requires its own evidence.

MAE and group-MAE criteria use exact decimal-rational residuals. The RMSE
criterion compares exact mean squared error with the squared declared bound;
squaring tiny representable residuals cannot silently yield a passing zero.
Displayed RMSE is computed after scaling, and exact statistics plus any display
underflow remain retained separately from the original worker response.

A head may be fitted while failing its acceptance gates. The result exposes
`criteria_passed`, every criterion outcome and its original metrics. Such a head
cannot emit an accepted query prediction. Overall results distinguish all-head
fitting, partial fitting and missing-evidence blocks; none is material approval.

## Query applicability

Queries support one to 256 cases. Each target requires the same exact feature
schema, process/ingredient-grade catalog, method and fixed conditions as the
frozen study. Unknown feature values, conditions, calibration or failed
retrospective gates produce explicit withheld outcomes with null predictions.

A study whose independent unit is the compound batch is conditional on the
observed ingredient lots. Its queries must retain a complete role/grade/lot
mapping found in eligible training evidence; a different or unknown feedstock
lot cannot borrow that calibrated interval. The separately selected
`feedstock_lots` grouping instead tests across mapped ingredient-lot groups.
Neither mode authenticates a supplier lot or establishes population equivalence.

A training bounding box alone does not establish support. The host first checks
all original feature bounds, including constant axes. It then searches for a
convex combination of labelled training feature vectors. Accepted combinations
must have nonnegative rational weights that sum to one and reproduce **every
retained binary floating-point feature coordinate exactly**. Thus an unobserved
corner inside individual feature ranges is not silently accepted.

This is a conservative bounded witness search, not a complete high-dimensional
convex-hull algorithm: at most 128 candidate vertices, 16 active certificate
weights and 256 search iterations are used. If it cannot certify support, the
query stays withheld even when a larger search might find a witness. No
numerical tolerance relaxes the final exact-coordinate certificate. A witness
establishes feature interpolation only; it does not prove chemical applicability
or physical feasibility.

Each predicted row retains its exact case/profile/batch/sample identity,
feature values, unit, method, conditions and applicability certificate.
`interval_radius` preserves the selected finite calibration radius separately
from rounded display `lower_bound` and `upper_bound`. It is available to the
prospective confirmation path without subtracting rounded endpoints.

## Provenance and reproducibility

The host validates record hashes and inherited use restrictions for both model
and query roots before reading scientific artifacts. A malformed or restricted
query cannot trigger model replay as an incidental side effect. Original
worker requests, responses and selected/candidate numeric models remain
separate content-addressed artifacts with exact record/content hashes and
ancestry. API-state results carry compact model descriptors rather than
repeating forest arrays.

Verification reconstructs the original evidence and feature matrices, reruns
fixed workers with their retained code/package identity, repeats model selection
and checks, and reconstructs predictions and convex certificates. Changed
source/model/trace content, incomplete candidate traces and freshly rehashed
forgeries cannot pass merely because their new hashes are internally valid.
Verification reads no provider endpoint and creates no new measurement.

Worker failures retain their exact input and a failure receipt. A library,
runtime or numerical failure is not replaced with another learner. Failed or
unavailable property heads remain visible to the common program runner and the
Rust/Bevy result projections.

## Validation still required for the firm

Real compound validity requires independently prepared batches with exact
resin/additive/filler identities and amounts, process history, property-specific
methods and exposure conditions, reported uncertainty and untouched confirmation
measurements. Current available firm records do not provide that complete
physical evidence set. The software control demonstrates numerical and
integration behavior; it does not supply missing experimental results.
