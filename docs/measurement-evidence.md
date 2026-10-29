# Correlated measurement evidence

POLYFORGE's existing domain service now owns three bounded measurement profiles,
with original-artifact lineage, explicit context, full joint uncertainty and
separate conformance. Standard mathematics is independently implemented in
`measurement_math.py`; no NCP runtime or new dependency is required.

## Run the connected control

```sh
source scripts/env.sh
polyforge measurement-demo
# Use the returned workflow_plan_id with the existing running API:
polyforge workflow-run WORKFLOW_PLAN_ID --wait
# Or execute the returned program through the Rust gateway:
runner/target/debug/polyforge-core run-program --program-id PROGRAM_ID \
  --request-key measurement-review-001
```

The browser **Computational programs** workspace and native Bevy program view
show the same twelve stages and twenty-four workflow nodes. Each branch performs
analysis, explicit recomputation and separate conformance. Record inspectors show
the covariance, signed budgets, source/context checks and original artifact IDs.
The Rust result includes measurement conformance in `gate_decisions`, independently
of computational success. No new machine-control action is exposed.

| Synthetic branch | Computed result | Separate declared-limit result |
| --- | --- | --- |
| Pressure calibration | 41 MPa; variance 1.21 MPa²; standard uncertainty 1.1 MPa | Declared k=2 interval lies within 38–44 MPa |
| Mean of two conditioned widths | 60 mm; variance 0.009 mm², including shared covariance | Interval overlaps the 59.85–60.15 mm limits: unresolved |
| Observed minus predicted width | 0.2 mm; variance 0.004 mm², including negative cross contributions | Entire interval lies above the −0.05–0.05 mm limits |
| Unknown width covariance | Mean remains 60 mm; covariance and uncertainty remain null | Unresolved |

These are invented software controls linked to the existing fictional housing
work order. They establish no physical observations, actual calibration, grade
properties or qualification. The assembly's rigid-body and seal material
identities both remain in the program context.

## Public operations

| Operation | Input | Retained output |
| --- | --- | --- |
| `analyze_measurement_evidence` | `model_id`, `artifact_id`, `as_of`, optional research `purpose` | `measurement_analysis` |
| `verify_measurement_analysis` | `analysis_id`, optional research `purpose` | `measurement_verification` |
| `assess_measurement_conformance` | `analysis_id`, `limits_id`, optional research `purpose` | `measurement_conformance` |

Models and limits are registered through the existing `measurement_model` and
`measurement_limits` record contracts. Jobs, workflows, CLI and MCP use the same
operation registry and authoritative ledger. `GET /api/measurement-evidence`
returns retained collections. `POST /api/measurement/demo` prepares and compiles
the synthetic program; it does not start its computation. An optional bounded
`audit_artifact_ids` list binds source-review reports to the example. Reusing the
example preserves its original bindings and rejects a changed explicit list.

## Models and original input

A model declares `name`, `profile`, ordered `input_axes` and `output_axes`,
`parameters`, exact `scope`, `method_revision`, nullable `frame_id`,
`reference_state` and `source_ids`. Each axis has `axis_id`, `quantity` and `unit`.
At most sixteen joint input axes and sixteen output axes are supported.

The scope requires a retained `material_id`; `grade_id`, `formulation_id`,
`lot_id`, `machine_id`, `work_order_id` and `specimen_id` are explicitly nullable.
Formulations reference `formulation_revision`. Known relationships are checked
through typed records, and known contradictory source declarations are refused.
Unknown optional identities are not inferred into qualified scope. Supplied
frame, method and reference-state identity are part of the model; a hot part and
a conditioned part cannot share a result merely because both have millimetre units.

Every referenced record is checked against its retained content hash before its
contents are used. This covers source and calibration declarations, material and
scope records, models, artifacts, analyses and limits. Changed payloads or record
metadata are rejected even if the numerical computation would still reproduce;
a rejected direct operation appends no derived measurement result. Hash checks
detect corruption, independently of source authenticity or physical validity.

Original input is a retained, strict UTF-8 JSON artifact of at most 1 MiB:

```json
{
  "schema": "polyforge.measurement_input/0.1",
  "model_id": "measurement_model:EXACT_ID",
  "model_hash": "EXACT_RETAINED_HASH",
  "scope": {"material_id": "material:EXACT_ID", "grade_id": null,
            "formulation_id": null, "lot_id": null, "machine_id": null,
            "work_order_id": null, "specimen_id": null},
  "axis_ids": ["width_a", "width_b"],
  "units": ["mm", "mm"],
  "values": [59.98, 60.02],
  "covariance": [[0.01, 0.008], [0.008, 0.01]],
  "covariance_basis": "full_joint_source_declared",
  "method_revision": "DECLARED_METHOD_REVISION",
  "frame_id": "DECLARED_FRAME",
  "reference_state": "DECLARED_CONDITIONING_STATE",
  "source_timestamp": "2026-10-28T12:00:00+00:00",
  "capture_timestamp": "2026-10-28T12:00:01+00:00",
  "axis_context": [
    {"quality": "good", "semantics": "declared", "calibration_status": "not_applicable", "calibration_ref": null},
    {"quality": "good", "semantics": "declared", "calibration_status": "not_applicable", "calibration_ref": null}
  ]
}
```

The placeholder identities must resolve to the exact registered model and its
scope. This illustration is declared data, not a physical measurement. Measured
axes need documented calibration with an actual retained source/artifact
reference; `not_applicable` cannot make them usable. Unverified calibration, bad
or unknown quality, missing clocks/frame and invalid chronology prevent a
conforming result. Original values remain available for inspection. Calibration
applicability is a source-linked declaration here: this calculation does not
authenticate a certificate or derive its validity period.

Missing uncertainty is `covariance: null` with `covariance_basis: "unknown"`.
There is no omitted-entry independence default. Exact source bytes, field order
within axis arrays, units, model hash and source context are checked before use.
Duplicate JSON keys, nonfinite numbers and nonzero numeric underflow are refused.
HTTP, MCP and CLI JSON ingress also reject nonrepresentable numeric tokens before
reserializing them. Normal finite values retain the existing integer/float types;
this is not an arbitrary-precision JSON migration.

## Mathematical scope

`linear_combination` takes `parameters: {"matrix": A, "offset": b}` and computes
`y = A x + b`, `C_y = A C_x Aᵀ`. Coefficients and their dimensional interpretation
are declared model inputs. The service checks axis identities and unit labels;
it does not derive a physical model or automatically convert units.

`affine_calibration` has ordered input IDs `raw`, `gain`, `offset` and one output.
Its law is **y = gain × raw + offset**, with first-order Jacobian
`[gain, raw, 1]`. The full input covariance includes raw/coefficient and
gain/offset correlations. Nonlinear product uncertainty terms are not inferred.
This law differs from a calibration expressed as `gain × (raw − offset)`;
coefficients require an explicit convention conversion, not a renamed field.

`paired_residual` orders all observed axes before their corresponding predicted
axes. Paired quantity and unit labels must match. Its Jacobian is `[I, −I]`, using
the complete observed/predicted joint covariance. The result is a difference and
its propagated uncertainty, not a p-value, a fitted model or empirical validation.

Input numbers denote their retained decimal spellings. Exact rational arithmetic
checks symmetry and positive semidefiniteness and forms the covariance sums.
Singular PSD matrices are supported; inconsistent zero-variance cross terms,
negative directions, malformed dimensions and nonfinite values are rejected.
There is no jitter, eigenvalue clipping, symmetrization or fitted independence.
Numeric output conversion refuses overflow and nonzero underflow.

Each output retains diagonal variance terms and signed pairwise cross terms.
Negative terms are valid contributions, not negative uncertainties. The budget
does not present diagonal percentages as additive shares when correlations exist.
Final floating-point results and square roots still have normal representation
rounding; exact input validation is not a claim of arbitrary-precision outputs.

## Conformance and recomputation

Limits bind one exact model, all output axes in order, nullable lower/upper
bounds, source evidence and a declared multiplier `0 < coverage_factor ≤ 10`.
The multiplier does not establish a statistical coverage probability.

- **Within:** the entire closed uncertainty interval lies within both limits and
  measurement context is complete.
- **Outside:** the entire interval is strictly separated from the limits with
  complete context.
- **Unresolved:** interval overlap, missing values/uncertainty/limits, or
  incomplete source/calibration/clock context.

Interval endpoints are compared as exact decimal rationals so a tiny interval
around a large center cannot disappear through rounding. Records retain exact
numerator/denominator endpoint strings and an `interval_display_rounded` flag
alongside display floats. This preserves the declared numerical comparison; it
does not remove uncertainty from the model or source measurements.

Verification reopens the original artifact, reconstructs frozen declarations and
context, recomputes supported mathematics, and compares the complete scientific
payload and parents. A copied passing status or internally consistent forged
matrix cannot pass that check. Conformance performs the same replay validation
before applying limits. Verification appends a separate occurrence; it does not
rewrite the analysis or create a new physical observation.

All outputs retain `qualification: NOT_QUALIFIED` and false production,
procurement, physical-qualification and machine-write flags. Physical testing,
method applicability, model validation and the existing qualification/release
workflow remain necessary for the firm's materials decisions.

See [the source assessment](notations-control-assessment.md) and
[verification history](verification.md) for audit coverage and executed checks.
