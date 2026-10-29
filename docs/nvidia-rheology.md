# PhysicsNeMo viscosity reference

The isolated NVIDIA worker implements `train_rheology` and `predict_rheology`
using an actual PhysicsNeMo `FullyConnected` network. It learns a supervised
two-input viscosity surface from absolute temperature and positive shear rate.
The first numerical control uses fields from POLYFORGE's source-linked Cross-WLF
evaluator, with declared fictional coefficients. Neither that evaluator nor this
learner establishes measured grade rheology or a moulding process window.

This model is separate from the thermal-field learner. It has no pressure,
composition, fibre, ageing, cure or history input. It does not derive Cross-WLF
coefficients from molecular dynamics, infer an undisclosed commercial grade,
enforce constitutive physics or solve melt filling/packing/warpage. It is a
supervised MLP, without a PDE residual loss, PINN or GNN.

## Training data

`train_rheology` accepts:

```json
{
  "dataset": {
    "schema": "polyforge.rheology_dataset/0.1",
    "rows": [
      {
        "row_id": "reference-380K-10s",
        "group_id": "declared-numerical-cohort-A",
        "role": "train",
        "temperature_K": 380,
        "shear_rate_s1": 10,
        "viscosity_Pa_s": 2500
      }
    ]
  },
  "model": {"seed": 42, "width": 32, "layers": 2, "epochs": 400, "learning_rate": 0.01},
  "device": "cpu",
  "max_test_log10_rmse": 0.1
}
```

The single illustrative row is not a sufficient training dataset or a calibrated
material value. Supply 1–4096 rows with unique bounded `row_id` values and the
exact row fields above. Roles are `train`, `validation` or `test`; each row has
an explicit `group_id`. Missing viscosity is JSON `null`, never a fabricated
zero. Numerical limits are 1–3000 K, 1e-9–1e9 s⁻¹ and positive labelled viscosity
1e-12–1e15 Pa·s. NaN, infinity, booleans, zero/negative values and unknown fields
are rejected. Zero shear is unsupported because the fixed representation uses
its logarithm; no arbitrary positive floor substitutes for a zero-shear result.

Supplied groups and duplicate temperature/shear conditions form connected
effective groups. Duplicate conditions use relative tolerance 1e-10 in both
axes. A connected group cannot cross roles, even under renamed row/group IDs.
Same-role duplicates cannot inflate the independent group count. At least three
labelled effective training groups and two labelled effective test groups are
required. Both training and test labels must span noncollinear conditions in
the transformed two-dimensional input space. An input row with a missing label
does not establish coverage.

These controls prevent duplicated condition grids from masquerading as
independent numerical cohorts. They cannot authenticate independent lots,
laboratory replicates, source provenance or grade identity. The two-input task
requires one coherent, externally bound material/condition context; it cannot
distinguish two grades with different viscosities at identical inputs. The core
ledger must retain those sources, exact context, allowed use and original bytes.
Passing worker data validation alone does not create physical observations.

## Fixed representation and learning

The features are `[1000/temperature_K, log10(shear_rate_s1)]`. The target is
`log10(viscosity_Pa_s)`. Feature means/population standard deviations and the
target mean/standard deviation use labelled training rows only. Nulls are masked
without imputation. Constant target scale is represented by one; nondegenerate
two-input coverage is still required. Preprocessing and every fitted row/group
identity are retained.

The network has two inputs, one output, `tanh` activation and, by default, two
hidden layers of width 32. Full-batch Adam runs 400 epochs with seed 42 and
learning rate 0.01. Settings are bounded to width 4–64, 1–4 hidden layers,
1–2000 epochs, learning rate 1e-5–0.1 and a finite seed. A combined numerical
work budget also limits the product of rows, epochs, width² and layers.

Labelled validation rows select the checkpoint with the minimum standardized
log-viscosity MSE. With no labelled validation rows, the declared final epoch is
used. Test labels never affect gradients, normalization or checkpoint selection.
The complete training/validation loss history and selected epoch are returned.
Repeated tuning after inspecting a test result would need a fresh independent
test cohort.

## Metrics, gate and applicability

The response includes `status`, `model`, `metrics`, `predictions`, `training`,
`quality_gate` and `timing`. Each role's metrics contain point-wise log10 RMSE,
MAE, maximum error and R²; Pa·s RMSE/MAE; group-balanced log10 errors; counts;
per-effective-group errors and identities; and the RMSE of a cheap constant
baseline using the training mean log viscosity.

Both point-wise and group-balanced test log10 RMSE must meet
`max_test_log10_rmse`, default 0.1. A 0.1-decade error corresponds to a factor
10^0.1, approximately 1.26; an RMSE threshold is not a per-point error guarantee.
All test inputs must also lie within the labelled training domain. That domain
retains the physical axis bounds and the convex hull of the two transformed
features. Axis bounds alone do not authorize an unobserved corner outside the
hull. Missing training labels cannot widen it.

`quality_gate_failed` retains the complete numeric model, metrics and predictions.
`validated_reference_surrogate` establishes only this frozen numerical-reference
gate. It is not calibration, application qualification or production authority.
The model returns no calibrated prediction interval. Prediction rows retain
original targets, including nulls, and add `predicted_log10_viscosity_Pa_s`,
`predicted_viscosity_Pa_s` and explicit domain diagnostics. Predictions are not
clipped to the target range or silently extrapolated by the inference API.

## Portable inference

The portable model schema is `polyforge.physicsnemo_rheology_model/0.1`.
It contains the pinned framework declaration, fixed architecture and feature
contract, training-only preprocessing, numeric float32 tensor shapes/values,
training row identities, applicability hull and uncalibrated reference status.
`weights_sha256` covers numeric tensor state; `model_sha256` also covers its
architecture, preprocessing, domain and metadata. Checksums detect changed bytes;
they do not authenticate an origin or prevent an author from producing a new
model/checksum. Authoritative model lineage and permitted use belong in the
ledger.

`predict_rheology` accepts the returned `model`, a `rows` list containing exactly
`row_id`, `temperature_K` and `shear_rate_s1`, and optional `device`. It requires
a passing reference gate. Schema, tensor names/shapes/dtypes, finite bounded
numeric values, preprocessing, hull and both digests are checked before network
reconstruction. Unknown/executable fields and extrapolation are rejected before
model execution. There is no pickle, `torch.load`, supplied model class or caller
code. The fixed network is reconstructed locally and receives numeric state
through strict tensor loading.

CPU is the default in the pinned PhysicsNeMo 2.2.2 / Torch 2.10.0+cpu environment.
An explicit CUDA request fails when unavailable; it never silently runs on CPU.
Training timing excludes imports and model setup. Inference timing includes
feature tensors, network evaluation and copying results to CPU, while excluding
imports and model reconstruction. No industrial speedup is inferred from these
small numerical references.

## Verification

```sh
source scripts/env.sh
python -m unittest discover -s tests -p test_nvidia_rheology.py -v
```

The focused tests exercise actual CPU PhysicsNeMo training on Cross-WLF labels
generated through the existing evaluator, the independent 500 Pa·s analytical
reference point, an independent Arrhenius/power-law surface, numeric JSON replay
in a fresh process, train-only normalization, test-label isolation, missingness,
failed gates, duplicate-group leakage, two-input coverage, convex-hull domain
checks, CUDA failure and changed/executable/malformed model rejection.
Development tests source-load this module in the isolated worker interpreter so
they can run before its final package reinstall without mutating that environment.

See [NVIDIA integration](nvidia-platform.md), [the existing family-physics
contracts](physics.md), and [resource/licensing assessment](nvidia-resource-assessment.md)
for the surrounding evidence and runtime boundaries.
