# Compound prediction and independent confirmation

POLYFORGE now links exact supplied resin/additive/filler recipes and processing,
test and ageing conditions to separate rheology, mechanical, UV, chemical and
sealing response models. A prospective confirmation contract freezes predictions
before accepting newly retained results from independent preparations.

This completes the software path for evaluating an actual-compound study. It
does **not** supply the firm's missing experimental evidence. The supplied
workspace contains no complete, measured firm-compound dataset. Public polymer
benchmarks, molecular simulations, supplier sheets and the invented software
controls cannot establish validity for a particular manufactured formulation.

## Connected implementation

1. Retain the original recipe, ingredient grades, lots, compound batches and
   specimen identities; create a `compound_profile` for the exact process.
2. Create a `compound_study_plan` with prospective features, property-specific
   methods/units/conditions, independent train/validation/calibration/test batch
   partitions, fixed baseline/learner configurations and acceptance thresholds.
3. Use `prepare_compound_collection` to obtain blank JSON and response CSV aids.
   Unknown composition, conditions, labels and uncertainty remain unknown.
4. Retain original reports/data as artifacts. Normalize source-linked records
   into `polyforge.compound_rows/0.1`; use `import_compound_evidence` and
   `audit_compound_evidence` to inspect eligibility separately for each response.
5. `fit_compound_models` selects inexpensive fixed candidates on validation
   groups, calibrates intervals on separate groups and checks untouched final
   test groups. `verify_compound_models` reconstructs evidence and reruns the
   isolated numerical worker against the retained runtime identity.
6. Prepare fresh batch/sample records and a label-free query artifact.
   `predict_compound_properties` withholds unsupported recipes, contexts, lots
   and process/exposure combinations. Freeze a confirmation plan before
   retaining the corresponding outcome bytes.
7. Retain the new original measurement artifacts and exact-scope outcome rows.
   Assess and independently replay confirmation. Preserve property failures and
   incomplete cases rather than accepting only successful tests.

The [evidence contract](compound-evidence.md) specifies profiles, study plans,
row schema, origin declarations and standard/expanded uncertainty. The
[model contract](compound-models.md) specifies grouped learning, exact numeric
comparisons and conservative interpolation certificates.

All nine operations use the shared HTTP, jobs, CLI, MCP and program interfaces.
The Rust gateway and Bevy operator projection consume the same retained results;
there is no second qualification state or decision ledger.

## Prospective confirmation operations

| Operation | Input | Result |
| --- | --- | --- |
| `freeze_compound_confirmation` | `{name, prediction_id, source_ids, target_ids?, uncertainty_factor?, purpose?: "research"}` | `compound_confirmation_plan`: `frozen_awaiting_measurements` or `blocked_missing_bindings` |
| `assess_compound_confirmation` | `{plan_id, artifact_id, purpose?: "research"}` | `compound_confirmation_assessment`: `confirmation_criteria_met`, `confirmation_failed` or `incomplete` |
| `verify_compound_confirmation` | `{result_id, purpose?: "research"}` | `compound_confirmation_verification`: `verified_computation` after original-input replay |

Confirmation binds every case's exact profile, batch, sample, component lots,
group, features and test conditions to the retained predictions. New outcome
rows must match those bindings. Independent batches cannot be recycled from
model development or previous confirmation plans. Samples and repeated ageing
observations from one preparation do not create independent preparations.
Identical freeze requests return the original plan without another write.

The default confirmation uncertainty factor is one standard uncertainty; choose
and freeze another factor explicitly if the protocol requires it. Expanded
uncertainty is normalized only with its supplied coverage factor. A measured
interval must fit inside the prediction interval to count as covered. Missing
uncertainty or censored/non-detect responses cannot become point-label successes.
All planned groups remain in the coverage denominator; incomplete groups cannot
improve coverage. Numerical error thresholds and coverage are separate checks.

Outcome artifacts and their original measurement-source artifacts must first be
retained **after** the frozen plan. An older file ancestor, even behind another
record type, disqualifies a prospective measurement source. Re-uploading the
same bytes without their original parent does not reset that history. Keep
original measurement bytes separate from older raw protocol/calibration files;
bind older context through the study rather than disguising a derived file as
new original data. Older textual protocol metadata may remain contextual.

Scope checks follow source ancestry through typed records. Ingredient data
sheets may support study context, but cannot be used as finished-compound
response evidence. Explicit conflicting grade/material/method/condition scopes
fail; explicit unknown method or conditions remain eligibility gaps.

Retention order establishes chronology **inside this ledger**. It cannot prove
that an experiment was externally blinded, that an operator did not see its
results earlier, or that a laboratory/report is authentic. Do not interpret a
new timestamp, content hash or numerical replay as external accreditation.

## First measured pilot

Select one actual application and exact commercial grade or formulation. For
an outdoor enclosure, for example, define the resin/filler/stabilizer package,
processing route, component lots, specimen geometry, conditioning and exposure
protocol before collecting data. An LSR seal requires its own compound/cure and
fixture-specific evidence; enclosure data cannot qualify it.

| Response | Evidence to bind to each batch/specimen |
| --- | --- |
| Rheology | Measured viscosity versus temperature/shear rate; instrument/method revision and uncertainty; relevant drying and melt history |
| Mechanical | Tensile/impact or the selected response; geometry, strain/loading rate, conditioning and test temperature |
| UV/weathering | Spectrum, irradiance, exposure duration, temperature/humidity/cycling and measured retained property against its defined baseline |
| Chemical | Exact chemical/concentration, immersion or contact conditions, duration, temperature and measured uptake, change or failure response |
| Sealing | Compound/cure, rigid mating material, fixture/surface geometry, compression, pressure, dwell/temperature and measured leak or compression-set response |

The numerical contract enforces structural minimums, not a complete test
standard. Retain application-relevant extra variables and method/calibration
evidence. Acceptance limits must come from the intended customer/application
and test protocol; the invented control's thresholds are not recommendations.
Choose group counts and precision for the intended validation claim. Minimum
software group counts do not establish adequate industrial statistical power.

If only one recipe is measured, the resulting model is conditional on that
recipe. It does not establish the effect of changing filler/stabilizer loading.
Varying compositions, ingredient-lot populations and process/ageing conditions
need their own independent representative evidence and confirmation scope.
Property intervals are marginal; five passing intervals do not establish joint
five-property reliability, accelerated-to-field lifetime, an IP rating or a
qualified production process.

Numerically passing non-synthetic source-declared outcomes can set
`reported_prediction_validation_passed`. Source authenticity remains
unestablished, and `actual_compound_validation_established` remains false.
Physical qualification, procurement, production, machine changes and external
communications are separate decisions; none is authorized by these operations.
The implementation audit keeps actual compound confirmation in
`awaiting_evidence` until appropriate reported confirmation exists. Synthetic
passing controls cannot close that track.

## Run the software control

```bash
source scripts/env.sh
polyforge compound-prediction-demo
runner/target/debug/polyforge-core run-program --program-id PROGRAM_ID --request-key COMPOUND_CONTROL_KEY --timeout-s 600
```

Use the returned program ID. The same program is available in the browser and
Bevy Programs workspaces. Its eight stages import/audit 34 invented rows from
17 preparation groups, fit five heads, verify the fit and predictions, prepare
blank collection files and retain a confirmation hold for missing fresh-batch
bindings. Every recipe, measurement, threshold and batch is explicitly invented.
The control-preparation command does not create prospective outcome labels.
A successful program means its declared computational checks and expected hold
were reproduced. It does not mean actual-compound validation succeeded.

Read the [verification evidence](compound-prediction-verification.md) for the
executed checks and current physical-data gap.
