# Temporal uncertainty and supplied-model studies

POLYFORGE's measurement extension adds causal filtering with full temporal
covariance, explicitly supplied linear Gaussian state estimation, and bounded
observability/sensor studies. These extend the existing
[measurement contract](measurement-evidence.md) through the same ledger, original
artifact store, operation registry and program runtime. No upstream NCP code or
new dependency is installed. NumPy supplies linear solves and singular values;
the application retains their declared numerical policy and exact input identity.

The supplied physical model, its coefficients, noise assumptions and calibration
remain source declarations. These computations do not identify an unknown plant,
fit sensor noise, synchronize a live twin or authorize machine actions.

## Registered contracts

Register a `measurement_dynamics_plan` with exactly `name`, `profile`, ordered
`input_axes`, `output_axes`, `parameters`, `scope`, `method_revision`, nullable
`frame_id`, `reference_state`, `source_ids` and optional research `purpose`.
Each axis has `axis_id`, `quantity` and `unit`. The scope has the same seven
explicit fields as measurement evidence: required `material_id` and nullable
`grade_id`, `formulation_id`, `lot_id`, `machine_id`, `work_order_id`, `specimen_id`.
Typed related records and known source-ancestry contradictions are checked;
unknown identities remain null. Coefficient units are declared by their ordered
axis relationships; no physical unit conversion or dimensional model is inferred.

| Profile | Operation | Retained result |
| --- | --- | --- |
| `causal_fir` | `analyze_temporal_measurements` | `temporal_measurement_analysis` |
| `linear_gaussian_state` | `estimate_linear_state` | `state_estimation_analysis` |
| `linear_observability` | `assess_sensor_observability` | `sensor_observability_analysis` |

All three operations take `{plan_id, artifact_id, as_of, purpose?}`. The original
input is strict UTF-8 JSON, at most one MiB. It binds exactly:

```json
{
  "schema": "polyforge.measurement_dynamics_input/0.1",
  "plan_id": "measurement_dynamics_plan:EXACT_ID",
  "plan_hash": "EXACT_RETAINED_PLAN_HASH",
  "scope": {"material_id": "material:EXACT_ID", "grade_id": null,
            "formulation_id": null, "lot_id": null, "machine_id": null,
            "work_order_id": null, "specimen_id": null},
  "method_revision": "SOURCE_METHOD_REVISION",
  "frame_id": "SOURCE_FRAME",
  "reference_state": "SOURCE_CONDITIONING",
  "axis_ids": ["pressure"],
  "units": ["MPa"],
  "frames": [{
    "sample_id": "capture_1",
    "source_timestamp": "2026-10-29T12:00:00+00:00",
    "capture_timestamp": "2026-10-29T12:00:01+00:00",
    "values": [40.0],
    "axis_context": [{"quality": "good", "semantics": "declared",
      "calibration_status": "not_applicable", "calibration_ref": null}]
  }],
  "joint_covariance": [[1.0]],
  "covariance_basis": "full_joint_temporal_source_declared"
}
```

This illustrates a one-frame FIR input; longer support still requires actual
preceding frames. State and observability inputs replace `joint_covariance` and
`covariance_basis` with the exact plan's `noise_assumption`. A sensor study binds
exactly one frame representing its declared state/linearization point.

Frames remain in original order with distinct ASCII `sample_id` labels, original
source/capture clocks and every input axis. Nonincreasing known source times are
rejected. Unknown clocks, future captures, bad quality and unverified calibration
are retained as explicit checks and do not become usable measurements. Measured
axes require `documented` calibration with a retained source/artifact reference;
this declaration does not authenticate a certificate. Rights, record hashes,
plan bindings, source scope and artifact hashes are checked before use.

## Causal temporal covariance

Parameters are `{weights, sample_interval_s, time_tolerance_s}`. Weights are
ordered oldest to newest, at most sixteen entries with magnitude at most sixteen.
They may be signed and are never fitted or normalized. Output quantities/units
must match the corresponding input channel. At most four channels and 32 frames
are accepted, subject to **64 joint input axes**.

The caller supplies the complete covariance in frame-major, then channel order.
Missing off-diagonal cells are not independence. A null matrix with
`covariance_basis: unknown` remains unknown. Declared symmetry and PSD are checked
in exact decimal-rational arithmetic without jitter, eigenvalue clipping or
matrix repair.

Every usable window computes `y=A x` and `C_y=A C_x Aᵀ`. The result retains its
original support indices/sample IDs and the full covariance across eligible
output windows and channels. Initial or after-gap windows report
`insufficient_support`; samples are neither invented nor weights renormalized.
An irregular clock interval resets support according to the frozen cadence and
tolerance. A missing value stays null where a nonzero weight requires it.

Host time differences use integer microseconds and rational seconds for support
decisions, including long capture spans. Display times are floats with an explicit
rounding indicator; original ISO strings remain authoritative. Exact arithmetic
guards reject nonzero numerical outputs that would underflow to zero.

## Linear Gaussian state estimation

Parameters explicitly declare:

- `transition`, `transition_offset`, `observation`, `observation_offset`;
- `initial_mean`, nullable `initial_covariance`, aware `initial_timestamp`;
- nullable `process_covariance`, `measurement_covariance`, and
  `process_measurement_covariance`;
- `sample_interval_s`, `time_tolerance_s`, `numerical_relative_tolerance`;
- `noise_assumption: white_joint_process_measurement_independent_of_prior`.

The input axes are measurements and output axes are states; each has at most eight
axes. The model is `x_next = F x + b + w`, `z = H x_next + d + v`.
`process_measurement_covariance` explicitly declares `C=Cov(w,v)`, including a
zero matrix when same-step independence is assumed. The joint matrix
`[[Q,C],[Cᵀ,R]]` must be PSD when all parts are supplied. The white-noise assumption
also declares independence across timesteps and from the preceding state; this
is a source assumption, not an inferred fact.

For an eligible measurement subset the implementation computes:

`P_minus = F P Fᵀ + Q`

`S = H P_minus Hᵀ + R + H C + Cᵀ Hᵀ`

`K = (P_minus Hᵀ + C) S⁻¹`

Posterior covariance uses the complete correlated-noise Joseph transformation.
Only present, usable channels enter the update; their full principal noise and
cross-covariance matrices are retained. Missing measurement covariance or unknown
cross-covariance produces an explicit prediction-only state. Unknown prior or
process covariance remains unknown. Singular/ill-conditioned innovation matrices
produce `prediction_only_singular_innovation`, without jitter or invented gains.

The declared relative numerical tolerance is in `(0,1e-6]`. Linear solves use
float64; products/covariance sums guard decimal-product underflow before output
conversion. Computed covariance symmetry uses an explicitly reported arithmetic
transpose average; declared inputs are never symmetrized. Computed negative
covariance directions are refused rather than clipped.

An unsupported clock step blocks subsequent estimates until a new plan supplies
an initial state. The filter does not assume that an unseen sequence occurred
inside a capture gap. Every row retains update/prediction/blocking status,
selected channels, innovation, gain and covariance. A model prediction is not a
physical observation or a validated cooling/pressure model.

## Observability, local sensitivity and sensor subsets

Parameters are `transition`, `sensitivity`, nullable `measurement_covariance`,
`state_scales`, `horizon`, `sensor_budget`, `relative_rank_tolerance`,
`noise_assumption: white_measurement_noise_across_time_source_declared` and
`model_scope: declared_linear | declared_local_linearization`.

Input axes are states and output axes are candidate sensors, at most eight each.
Horizon is one through eight steps. Positive state scales retain the caller's
axis-unit perturbations. The finite-horizon matrix stacks `H F^k D`; singular
values and the explicit cutoff `largest_singular_value × relative_rank_tolerance`
determine numerical rank. Local-linearization studies require a usable declared
point. No derivative or nonlinear model is fitted from that point.

With positive-definite noise covariance, every subset of the declared sensor
budget is enumerated (at most seventy subsets). Full correlated sensor noise
whitens each horizon block. Selection maximizes observable rank, then
log-determinant information when full rank is resolved, with stable index-order
tie breaking. The log determinant is twice the sum of log singular values of the
whitened matrix; forming a rounded normal-equation determinant cannot erase the
score. The displayed information matrix has an explicit flag when its float
rounding obscures that rank. A rank-deficient recommendation remains explicitly
rank deficient.
Missing/singular noise retains algebraic rank but supplies no weighted sensor
recommendation. Results are conditional on the supplied linear model, scaling,
noise and tolerance; they do not establish practical sensor sufficiency.

## Recompute and use in the materials pilot

`verify_measurement_dynamics` takes `{analysis_id, purpose?}` and reconstructs the
plan, original bytes, source/calibration context and numerical result. The result
and proof bind host/numerical code hashes, NumPy version and exact parent hashes.
Changed contexts, forged values/flags and corrupted records are rejected.
Verification establishes computational agreement under the declared model.

All results retain `qualification: NOT_QUALIFIED` and false physical qualification,
procurement, production, controller-write, motion and messaging flags. Use these
methods to design and assess a supplied sensor/measurement study, then bind real
instrument, calibration and process evidence before considering physical use.
The source graph is limited to 512 retained records; result JSON is at most two
MiB. No platform dependencies or shared-ledger ownership change is required.

`seed_measurement_dynamics(service)` in `measurement_dynamics_demo.py` prepares an
idempotent six-stage/twelve-node program and original synthetic artifacts. It
retains three correlated pressure samples (41/43 MPa filtered means, 0.9 MPa²
variance and 0.85 MPa² cross-window covariance), a scalar state posterior
(4/3 mm, 1/3 mm²), and a declared pressure/rate model selecting one pressure gauge
with rank two. The source and noise are invented controls, not plant evidence.
An additional null-covariance temporal artifact is returned for unknown-input
branches in larger integrated programs.
