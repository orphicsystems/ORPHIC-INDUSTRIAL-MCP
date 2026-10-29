# NVIDIA numerical research and twin projections

POLYFORGE connects an isolated NVIDIA worker to the existing material research
ledger, computational programs and Bevy runner. The implemented CPU path runs
actual Warp thermal kernels, Newton rigid-body integration, a trained PhysicsNeMo
network and OpenUSD scene authoring. Original inputs, numerical fields, model
weights, geometry, telemetry and failures remain retained evidence artifacts.

The current cloud host has no NVIDIA GPU or usable CUDA driver. The pinned
environment is a CPU reference profile for Linux x86_64 and CPython 3.12; it does
not install a CUDA PyTorch build. Explicit CUDA requests fail when unavailable.
A later GPU deployment needs its own compatible dependency/driver profile and
runtime verification.

## Install and execute the reference program

```sh
bash scripts/setup.sh
bash scripts/setup-nvidia.sh
source scripts/env.sh
polyforge nvidia-demo
polyforge serve --port 8080
```

`nvidia-demo` creates the explicitly synthetic controls and compiles their
computational program. It returns `program_id` and `workflow_plan_id`; compilation
does not execute simulation or learning. Repeating the seed command reuses the
retained control definitions. With that backend running, execute its returned
plan from another terminal:

```sh
source scripts/env.sh
polyforge workflow-run WORKFLOW_PLAN_ID --wait
# The same retained plan can be submitted through the Bevy runner:
runner/target/debug/polyforge-runner --headless --once \
  --run-workflow WORKFLOW_PLAN_ID --wait
```

The existing **Computational programs** workspace also compiles/runs the program
and exposes each stage's retained results. Bevy renders canonical geometry and
the actual timestamped Newton trajectory; it does not require a native USD or
RTX renderer. Playback selects retained frames rather than advancing a solver.

The program has seven stages and fourteen workflow nodes: one operation and one
result check per stage. The thermal slab, rigid box and fictional cell are
separate declared reference contexts.

| Stage | Actual execution and retained result |
| --- | --- |
| Runtime | Probe package/code identity, Warp devices, Torch CUDA availability and OpenUSD version. |
| Thermal fields | Six Warp conduction cases on a 2 mm homogeneous slab, with 33 grid points and 400 steps of 0.005 s per case. Distinct effective diffusivities form three training groups, one validation group and two test groups. |
| Surrogate | Train a PhysicsNeMo `FullyConnected` network using training-only preprocessing. Validation selects the checkpoint; the untouched test groups assess its reference error and applicability gate. |
| Inference | Reconstruct the fixed network from retained numeric JSON weights in another worker process and predict a declared in-domain case. |
| Rigid reference | Newton freefall of a declared 0.123 kg box, retaining effective mass/inertia, poses, time stamps and a Bevy trajectory. |
| Scene snapshot | OpenUSD authors an actual USDA file and an identity/unit manifest from the frozen scene definition and retained source geometry. |
| Telemetry replay | Replay three fictional pressure snapshots: 45 MPa, a 53 MPa threshold excursion and a missing value. Retain original source/capture times, quality and explicit missingness. |

The thermal diffusivities, geometry and pressure samples are declared software
controls. None is a measured resin grade, machine CAD, controller emulator or
physical production trial. A passed result check establishes its stated software
criterion only.

## Versioned execution boundary

`scripts/setup-nvidia.sh` installs a separate `.workers/nvidia` environment using
hash-locked build and runtime dependencies, installs the local worker package,
runs `pip check` and probes the actual runtime. The selected versions are:

| Component | Pinned runtime |
| --- | --- |
| NVIDIA Warp | `warp-lang==1.18.0` |
| Newton | `newton==1.7.0` |
| NVIDIA PhysicsNeMo | `nvidia-physicsnemo==2.2.2` |
| PyTorch / torchvision | `2.10.0+cpu` / `0.25.0+cpu` |
| OpenUSD | `usd-core==25.11` |

The lockfiles and [dependency manifest](../workers/nvidia/dependency-manifest.json)
retain exact download identities. `POLYFORGE_NVIDIA_PYTHON` selects a prepared
interpreter; `POLYFORGE_NVIDIA_CACHE` selects the Warp kernel cache. Source
`scripts/env.sh` for the configured cloud paths. A configured interpreter path
alone does not prove that a backend or device runs: retain a runtime probe and
the actual operation result.

The fixed JSON worker registry accepts `probe`, `warp_thermal`,
`newton_reference`, `train_thermal`, `predict_thermal` and `export_usd`. It accepts
no caller Python, shell commands, model classes or executable checkpoints.
Requests/results are bounded to 64 MiB, execution time to at most 600 seconds,
and numerical/training work has tighter per-operation limits. Threads are
bounded. Timeout terminates the owned subprocess group. Worker stdout is the
JSON protocol; diagnostic stderr is returned separately.

## Public research and scene contracts

Use the core operations when work must enter the ledger. The same operation
names work through `POST /api/operations/{name}`, queued jobs, CLI submission and
MCP's `materials.{name}` tools.

| Public operation | Main inputs and scope |
| --- | --- |
| `probe_nvidia_runtime` | Empty object; retain installed package/code identity and device availability. |
| `run_nvidia_thermal` | Retained `source_ids`, optional exact `material_id`, and explicit SI `parameters`; retain a Warp reference field and validation diagnostics. |
| `run_nvidia_rigid` | The same source context plus declared scene, body mass/dimensions, gravity and integration budget; retain Newton output and canonical trajectory geometry. |
| `build_nvidia_thermal_dataset` | Named, grouped cases with frozen train/validation/test roles, or one retained thermal-field JSON artifact. Missing imported labels remain null. |
| `fit_nvidia_thermal_surrogate` | Exact `dataset_id`, bounded model settings, device and test error criterion; retain weights, predictions, metrics and selected epoch, including failed gates. |
| `predict_nvidia_thermal_surrogate` | Exact passing `model_id` and retained `cases_artifact_id`; reject extrapolation and changed model bytes. |
| `export_twin_snapshot` | Frozen `definition_id`; retain USDA, manifest and static canonical geometry where source geometry exists. |
| `replay_twin_telemetry` | Frozen `definition_id`, retained cycle IDs or gateway artifacts, historical `as_of`, freshness bound and optional explicit thresholds; make no connection. |

`run_nvidia_rigid` currently requires `purpose: research` because its retained
geometry-preview transformation has that purpose contract. A nonresearch request
is rejected before Newton execution; the core does not widen source rights to
create a preview. Other transformations also enforce their inherited permitted
uses before reading or executing source inputs.

`GET /api/nvidia` and `GET /api/digital-twins` return their retained collections.
`POST /api/nvidia/demo` creates the idempotent control definitions and returns
their IDs; compile the returned program through
`compile_computational_program` before submitting its workflow. Register a
`twin_definition` through the existing `POST /api/records` contract. General API
and artifact/download contracts are documented in [api.md](api.md).

The core retains input digests, exact record/hash ancestry, permitted-use checks,
artifact hashes, package versions and worker source identity. Numerical outputs
are simulation/prediction evidence with inherited source nature. They do not
create physical observations or qualify parts. A later batch failure keeps the
completed case bindings and diagnostic failure record. A failed surrogate test
keeps its model and predictions, while ordinary inference requires a passing
frozen reference gate. Existing models and source bytes remain unchanged.

## Scientific and operational limits

Warp solves constant-diffusivity, one-dimensional heat conduction with fixed
end temperatures and a prescribed sine-mode initial field. Its explicit scheme
rejects unstable time steps and reports analytic/discrete reference errors,
finiteness and maximum-principle checks. It does not include temperature-dependent
material behaviour, latent heat, flow, shear heating, fibre orientation, packing,
cooling geometry or warpage. [Exact numerical contracts](nvidia-physics.md).

The learned reference is a supervised MLP with hard initial/end constraints. It
is not a pretrained moulding model, neural transformer or PINN. Equivalent
normalized physics (`diffusivity/length²`) cannot cross split roles; positive-time
interior labels must establish dynamics. Its domain and error gate concern this
conduction family, with no calibrated prediction interval or material-property
qualification. [Learning, grouping and portable model contracts](nvidia-surrogates.md).

Newton also supports a bounded box/ground contact reference. Freefall errors are
checked against independent gravity integration; contact remains an uncalibrated
rigid-body reference. These operations do not emulate an Engel/Bekum controller,
demoulding robot, polymer deformation or collision-certified production cell.

OpenUSD holds scene projections with explicit units, source transforms and exact
ledger identities. Unknown geometry/mass/thermal parameters remain unreported;
export does not infer machine meshes or authenticate physical properties. No
SimReady validator has run. The scene projection is not an authoritative evidence
database. [Definition, export and replay contracts](digital-twins.md).

Replay distinguishes measured/reported actuals from setpoints, preserves signal
source time and calibration declarations, and blocks missing/bad/stale numeric
samples in USD. Threshold excursions are explicit comparisons, not a trained
anomaly model, defect forecast or predictive-maintenance result. It returns
`synchronization_status: not_live`. Machine writes and physical release remain
unavailable.

PhysicsNeMo Curator, NIM, Isaac Sim/Lab, Cosmos, RTX rendering and SimReady
validation are not bound by this implementation. The supplied ecosystem claims,
upstream APIs and separate source/runtime/weights/assets licensing are assessed
in [NVIDIA resource assessment](nvidia-resource-assessment.md). No 1,000× solver
speedup is asserted. A useful industrial next dataset must bind exact
grade/formulation, geometry, process, solver or instrument, units, conditions and
independent physical outcomes before a new task or qualified process surrogate
can be established.

## Checks

```sh
source scripts/env.sh
python -m unittest discover -s tests -p 'test_nvidia*.py' -v
python -m unittest discover -s tests -p test_digital_twins.py -v
```

The CPU NVIDIA CI job installs the locked optional environment and runs these
tests, including real library execution and the fourteen-node public
HTTP/MCP/program path. The general suite can run without the optional worker;
its execution-dependent tests then report skips. Runtime measurements and full
verification evidence belong in [verification.md](verification.md).

The retained CPU run completed all fourteen nodes through Bevy. Its learned
reference had 0.258 K held-out RMSE on two numerical test groups, with 0.279 K
RMSE on positive-time interior points. [The run report](examples/nvidia-reference-run.json)
retains exact inputs/output IDs, package/code identities and validation metrics.
These reference errors are not an industrial accuracy or solver-speed claim.
