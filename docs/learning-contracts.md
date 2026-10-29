# POLYFORGE process learning and bounded advice

The learning subsystem turns retained cycle/inspection evidence into an immutable dataset, a transparent process model and an advisory change proposal. It has no machine-write transport. An accepted proposal records a research decision; it does not change a press setting.

The initial implementation is **univariate ordinary least squares**, not a general polymer-property predictor or a qualified closed-loop controller. Its intended first use is relating one recorded process quantity, such as pack pressure, to an inspected response such as part mass, within one machine/tool/part/recipe/grade/assembly context.

## Record kinds and operations

Client-created kinds are `dataset_snapshot`, `adjustment_envelope` and `change_disposition`. Derived kinds `process_model` and `change_proposal` are emitted only by their operations. All records use the existing append-only ledger and inherit source permissions through lineage.

### Dataset snapshot

```json
{
  "name": "Housing pressure–mass study",
  "inspection_ids": ["inspection:...", "inspection:..."],
  "feature": "pack_pressure",
  "feature_unit": "MPa",
  "property": "part_mass",
  "unit": "g",
  "holdout_lot_ids": ["lot:..."]
}
```

Supply 4–10,000 distinct inspection IDs, at least three calibration cycles and at least one held-out cycle from a different material lot. The example array is abbreviated; two entries alone are insufficient.

The service resolves `inspection → cycle → work_order → lot/grade`, checks matching feature/response units and method revisions, and stores normalized rows with inspection, cycle, work-order and lot IDs. Original values and parameters remain in the immutable ancestor records. Each row contains `x`, `y`, declared measurement `uncertainty` and a `train` or `holdout` split.

- Only completed cycles and uncensored `=` inspections are scalar fitting data.
- Select one inspection per cycle. Repeated readings cannot silently inflate the number of independent cycles.
- The supplied holdout lots are excluded in their entirety from coefficient fitting. Every listed holdout lot must actually be represented.
- Physical and synthetic evidence cannot be mixed. Inspection, cycle and work-order origin must agree.
- A dataset has one exact machine/tool/part/recipe/grade/assembly domain and one inspection-method revision.
- At least two distinct calibration feature values are required. The model is not identifiable from a constant feature.

The snapshot retains the input request, its digest, rows, domain, counts, nature and qualification state. It does not establish the correctness of manually reported measurements or the independence of unrecorded physical influences.

### Fit process model

Operation: `fit_process_model`

```json
{"dataset_id": "dataset_snapshot:..."}
```

Returns a retained `process_model` and its payload:

- `coefficients.intercept` and `.slope` for `response = intercept + slope × feature`.
- `residual_std`, estimated from calibration residuals with `n − 2` degrees of freedom.
- Calibration count, lot count, feature mean, feature sum-of-squares and RMSE.
- Held-out count, lot count, RMSE, signed bias (`actual − predicted`) and per-inspection predictions.
- Exact domain IDs and `x_min`/`x_max` from calibration inputs only.
- Method, units, algorithm revision, dataset lineage and evidence nature.

Held-out metrics are descriptive research results; no acceptance threshold is silently invented. Reusing an inspected holdout for later model development requires a new evaluation design. The unweighted fit does not use the supplied measurement uncertainties as statistical weights; their declared values remain in the dataset inventory.

The model's residual uncertainty assumes an independent constant-variance linear-error model. It does not separate lot/run/calibration variance, establish causal effects or calibrate interval coverage. A perfect analytical fit can have zero estimated residual variance; that is not proof of zero physical uncertainty.

### Adjustment envelope

```json
{
  "name": "Next housing trial envelope",
  "work_order_id": "work_order:...",
  "parameter": "pack_pressure",
  "unit": "MPa",
  "min": 30,
  "max": 54,
  "max_step": 5
}
```

An envelope must include the current prescribed recipe value. It has increasing finite bounds, a positive finite maximum step and an immutable work-order/recipe/domain identity. The initial one-feature advisory envelope is not a coupled multi-parameter process constraint system.

### Recommend adjustment

Operation: `recommend_adjustment`

```json
{
  "model_id": "process_model:...",
  "work_order_id": "work_order:...",
  "envelope_id": "adjustment_envelope:...",
  "target_value": 12,
  "target_unit": "g"
}
```

The service inverts the fitted slope to find the parameter associated with the target. A nearly zero slope, incompatible domain/origin, wrong work-order envelope, calibration-domain extrapolation, envelope violation or excessive step blocks the proposal. Values are not silently clamped to force an acceptable answer.

Both proposed and blocked outcomes are retained as `change_proposal` records. Payload fields include `status`, `reasons`, `baseline_value`, `proposed_value`, `parameter`, `parameter_unit`, `predicted_value`, `prediction_std`, target/context and exact model/envelope/work-order references. The prediction standard deviation uses residual scatter and parameter-estimation uncertainty under the model's stated assumptions; it is not a validated confidence or release interval.

Every proposal has `advisory_only: true` and `machine_write_enabled: false`. Synthetic models cannot advise a physical work order. Physical models likewise remain research models and cannot confer production qualification.

### Change disposition

```json
{
  "proposal_id": "change_proposal:...",
  "decision": "accepted",
  "actor": "Research operator",
  "reason": "Use for the next planned manual trial"
}
```

Decisions are `accepted` or `rejected`. Blocked proposals cannot be accepted. A persistent unique index allows only one disposition per proposal, including concurrent requests and restarts. A revised decision uses a new proposal instead of altering the existing receipt.

Acceptance does not submit a controller command. Controller acknowledgments and actual readback would be separate capabilities and evidence if real equipment integrations are added later.

## Synthetic manufacturing fixture

The retained enclosure demonstration supplies three lots with eight cycles each. Its final cycle per lot is rejected. Selecting the completed-cycle inspections yields **14 calibration rows across two lots and 7 held-out rows from a third lot**. With that fixed dataset, the current univariate fit produces a pressure–mass association around 0.0396 g/MPa and a held-out RMSE around 0.0616 g. These are newly executed software results on fictional data, not a measured molding response.

For a 12 g target, a baseline of 45 MPa, a 30–54 MPa envelope and maximum 5 MPa step, the demonstration proposes approximately 45.54 MPa. This number is a synthetic software illustration, not a production recipe or real Engel operating recommendation.

## Execution evidence

`python -m unittest discover -s tests -p test_learning.py -v` exercises the public learning API with real temporary SQLite storage. Tests cover an independently specified linear relation, held-out bias, pressure/mass unit conversion, blocked extrapolation and step limits, mixed-origin/censored/method/repeated-reading rejection, immutable snapshots, concurrent disposition uniqueness and complete exported genealogy.
