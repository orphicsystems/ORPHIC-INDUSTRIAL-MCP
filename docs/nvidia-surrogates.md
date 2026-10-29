# PhysicsNeMo thermal field reference

POLYFORGE can train and replay an actual NVIDIA PhysicsNeMo `FullyConnected`
network in the isolated NVIDIA worker. The first supported task is supervised
learning of a homogeneous, one-dimensional thermal conduction field. It is a
reference for the research pipeline; it does not predict melt filling, packing,
warpage, weathering, sealing performance, or machine settings.

The core service retains the dataset, fitted numeric model, complete prediction
fields, grouped evaluation metrics, code/package identity, and input hashes in
the existing evidence ledger. A failed reference test retains its model and raw
predictions. The core permits ordinary inference only after the frozen reference
test gate passes. That status establishes neither physical qualification nor
production authorization.

## Data and task contract

The input is `polyforge.thermal_field_dataset/0.1` with a `cases` array. Each case
has `case_id`, `group_id`, `role` (`train`, `validation`, or `test`), and these SI
fields:

| Field | Meaning |
| --- | --- |
| `length_m` | Length of the homogeneous domain, `0.00001..1` m |
| `diffusivity_m2_s` | Constant prescribed thermal diffusivity, `1e-10..1e-3` m²/s |
| `base_temperature_K` | Fixed temperature at both ends, `0..2000` K |
| `amplitude_K` | Nonzero prescribed initial amplitude, absolute value at most 1000 K |
| `mode` | Exactly `1` |
| `spatial_coordinates_m` | Strictly increasing coordinates spanning `0..length_m` |
| `timestamps_s` | Strictly increasing nonnegative times; training cases include zero |
| `temperature_K` | A timestamp-by-coordinate matrix; missing targets remain JSON `null` |

All cases describe the same initial/boundary semantics:

```text
dT/dt = alpha * d²T/dx²
T(0,t) = T(L,t) = base
T(x,0) = base + amplitude * sin(pi*x/L)
```

This task uses the exact prescribed initial condition as an input, not a value
estimated from a held-out target. Warp reference outputs can supply the labelled
fields. Analytic eigenmode fields also provide an independent test of the
learner. Other CAE geometries, boundary conditions, anisotropic composites,
temperature-dependent diffusivity, sensor histories, and experimental results
need separate task contracts and validation.

At least three independent training groups and two independent final test groups
must contain usable positive-time interior labels. Initial fields or fixed-end
temperatures alone cannot establish thermal evolution. Explicit groups cannot
cross roles. Cases sharing the effective rate `alpha/L²` are also grouped
together, within relative tolerance `1e-10`, even if their names, lengths,
temperature offsets, or amplitudes differ. This prevents the same normalized
physics appearing on both sides of the split.

## Learning and evaluation

The fixed network has three inputs, one output, `tanh` activations, two hidden
layers of width 32 by default, and full-batch Adam training for 400 epochs with
learning rate 0.01 and seed 42. The public operation accepts bounded changes to
those numerical training settings; it accepts no caller model classes or code.

Features are `[x/L, time_s, alpha/L²]`. Feature means and population standard
deviations use only labelled training cells. Null targets are masked, never
replaced by zero. The target is `(T-base)/amplitude`. The network learns the
thermal evolution through this fixed output transform:

```text
theta_hat = sin(pi*x/L) * (1 + time_s/train_max_labelled_time_s * MLP(features))
T_hat = base + amplitude * theta_hat
```

The end points are set to the prescribed base temperature exactly. The initial
profile is fixed by the transform. The maximum labelled training time supplies
the time scale. No analytic exponential decay or held-out label is used during
prediction. This is a supervised model with hard initial/boundary constraints;
there is no physics residual loss and it is not a PINN.

If positive-time interior validation labels exist, the worker selects the epoch
with the lowest validation normalized-target MSE. Otherwise it uses the fixed final epoch. The
final test labels do not affect the normalization, gradients, or checkpoint
selection. The complete training loss history and selected epoch are retained.
The final test is for evaluation of a fixed experiment; repeated user-directed
changes based on its results would require a new independent test cohort.

Metrics include point-wise MAE, RMSE, maximum error and R², plus group-balanced
MAE/RMSE and the number of labelled cells, cases, and independent groups. A
separate positive-time interior evaluation prevents exact initial/boundary cells
from hiding weak evolution predictions. The reference gate requires both total
and positive-time interior test RMSE to meet `max_test_rmse_K` (default 5 K), and
all test inputs to lie inside the training domain. It records failures without
discarding their fields or weights. Errors are conditional on this simulation
family; the worker returns no calibrated prediction interval.

## Portable numeric model and replay

`train_thermal` returns `model`, `metrics`, `predictions`, `training`,
`quality_gate`, and `timing`. The model schema is
`polyforge.physicsnemo_thermal_model/0.1`. It contains the fixed architecture,
training-only preprocessing, explicit domain bounds, initial/boundary output
transform, tensor shapes and numeric values, and a SHA-256 of the numeric state.
It uses neither pickle nor `torch.load`. A fixed architecture is constructed
locally and state keys, shapes, values, digest, feature contract, and version are
checked before loading. The checksum detects changed bytes; authoritative model
provenance and authorization remain in the ledger.

`predict_thermal` accepts that model and `cases` with the same prescribed input
fields and axes, omitting target temperatures. `group_id` and `role` may be
included as metadata. A later time subset inside the domain is supported. The
worker rejects extrapolation in physical length, diffusivity, temperature offset,
amplitude, effective rate, or time; it does not clip the inputs or outputs. The
domain uses training cases with dynamic labels and includes the known prescribed
initial condition at time zero even if its targets are null. A missing value remains missing
in the retained source matrix while the predicted matrix remains complete.

The registry operations are fixed:

```python
from polyforge.nvidia_worker import NvidiaWorker

worker = NvidiaWorker()  # .workers/nvidia/bin/python or POLYFORGE_NVIDIA_PYTHON
fitted = worker.call("train_thermal", {
    "dataset": dataset,
    "model": {"seed": 42, "width": 32, "layers": 2,
              "epochs": 400, "learning_rate": 0.01},
    "device": "cpu", "max_test_rmse_K": 5.0,
}, timeout=600)
replayed = worker.call("predict_thermal", {
    "model": fitted["model"], "cases": unlabelled_cases, "device": "cpu",
})
```

Core research operations should be used when results must be retained in the
evidence ledger: `build_nvidia_thermal_dataset`,
`fit_nvidia_thermal_surrogate`, and `predict_nvidia_thermal_surrogate`.

## Runtime limits and measurements

The pinned runtime uses `nvidia-physicsnemo==2.2.2` and Torch 2.10.0. CPU is the
default. An explicit CUDA request fails if CUDA is unavailable; it never silently
changes device. GPU execution has not been demonstrated on this CPU-only cloud
host. The worker limits a request to 64 cases and 50,000 field cells, 4 hidden
layers, width 64, 2,000 epochs, and a bounded training work budget. Model tensors
are bounded numeric JSON. The worker and core impose their additional wire,
artifact, and subprocess limits.

Training time excludes imports and model construction. Inference time includes
feature tensor creation, forward evaluation, and copying predictions to CPU.
Imports, process startup, and model reconstruction are excluded and can dominate
small requests. Warp reference elapsed times include their separately declared
setup/JIT/execution scope. Comparing those unlike timings would not establish a
solver speedup. There is no assumed 1,000× claim or industrial performance
guarantee.

The focused tests exercise real CPU learning, fresh-worker numeric JSON replay,
the prescribed initial/end constraints, masked labels, train-only normalization,
test-label isolation, failed-gate retention, equivalent-physics leakage rejection,
nondegenerate dynamics cohorts, explicit CUDA failure, domain bounds, and
malformed/executable checkpoint rejection:

```sh
python -m unittest discover -s tests -p test_nvidia_surrogate.py -v
```

Framework API source:
[PhysicsNeMo v2.2.2 FullyConnected implementation](https://github.com/NVIDIA/physicsnemo/blob/072465a1a56817f180f64dee8a4069a1612b2d9e/physicsnemo/models/mlp/fully_connected.py).
See [NVIDIA resource assessment](nvidia-resource-assessment.md) for source,
weights, runtime, hardware, and licensing boundaries across the wider ecosystem.
