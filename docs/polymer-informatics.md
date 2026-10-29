# Polymer informatics and rheology research

POLYFORGE connects bounded polymer simulation, geometric neighbor analysis,
source-linked rheology, a learned viscosity surface, equation verification,
candidate screening, and separate appearance inspection through the existing
ledger and computational-program runtime. Each result keeps its own source,
units, model domain, software identity, original artifacts, and outcome.

The first program uses declared numerical and synthetic controls. Its molecular
trajectory does not produce the viscosity labels: those come from an independent
Cross-WLF parameter card. Its analytic channel check uses separately prescribed
power-law parameters. Its MaterialX graph supplies appearance metadata. No
unstated conversion or fitted link joins those scientific scopes.

## Run the unified control

The additions use the existing isolated NVIDIA worker. No additional environment
is needed:

```sh
bash scripts/setup-nvidia.sh
source scripts/env.sh
polyforge polymer-informatics-demo
```

The demo retains inputs and compiles a nine-stage program with eighteen workflow
nodes, including explicit acceptance checks. It does not execute the workflow or
create physical measurements. Start the ordinary backend and execute the returned
workflow plan through the same runtime:

```sh
polyforge serve --port 8080
# In another terminal, using the returned workflow_plan_id:
polyforge workflow-run WORKFLOW_PLAN_ID --wait
```

The browser's computational-program workspace and Bevy's Programs view use these
same program and workflow IDs. The native headless runner also accepts the plan:

```sh
runner/target/debug/polyforge-runner --headless --once \
  --run-workflow WORKFLOW_PLAN_ID --wait
```

`POST /api/polymer-informatics/demo` with `{}` creates the same synthetic controls.
Repeated demo setup preserves the earlier programs and retained results. Ordinary
operations also use `POST /api/operations/{name}`, queued jobs, `polyforge operate`
or `submit`, and MCP's `materials.<operation>` names. The shared registry remains
the authority for available operation contracts.

`GET /api/polymer-informatics` projects retained molecular/rheology results;
`GET /api/material-assets` projects appearance inspections and failures. Original
data and detailed numerical fields remain retained artifacts with verified hashes.

| Stage | Actual computation | Meaning of the retained result |
| --- | --- | --- |
| Runtime probe | Installed package/code and device checks | Actual CPU/CUDA availability; no machine connection |
| Polymer reference | CPU LAMMPS Kremer–Grest bead-spring integration | Short reduced-unit numerical trajectory and observables |
| Neighbor analysis | ALCHEMI Toolkit-Ops neighbor kernel | Geometric pairs and periodic shifts checked independently |
| Rheology dataset | Existing Cross-WLF evaluator and explicit groups | Synthetic viscosity labels from a declared parameter card |
| Viscosity learner | PhysicsNeMo FullyConnected training | Held-out reference errors, complete weights and gate outcome |
| Portable inference | Fixed network reconstructed from numeric JSON | In-domain temperature/shear viscosity predictions |
| Equation check | PhysicsNeMo Sym automatic differentiation | Prescribed power-law channel residual, force and flux checks |
| Candidate screen | Exact candidate-to-card assignments | Viscosity-condition screening with unassigned cases unknown |
| Appearance inspection | Actual MaterialX parsing and validation | Typed appearance metadata with separate definition resolution |

The returned stage acceptance records distinguish a completed computation from
a passing scientific criterion. Failed quality gates retain their numerical
models, diagnostics and predictions. Downstream dependencies cannot turn failed
or missing evidence into an accepted result.

## Public operations

| Operation | Retained scope |
| --- | --- |
| `run_polymer_md_reference` | Bounded fixed-deck classical MD; no supplied commands or force-field download |
| `analyze_atomistic_neighbors` | A retained MD frame with its source units, orthorhombic cell, PBC and explicit cutoff |
| `build_rheology_dataset` | Source/condition-bound numerical viscosity rows with explicit group and role |
| `fit_rheology_surrogate` | Supervised two-input PhysicsNeMo reference learning and held-out gate |
| `predict_rheology_surrogate` | Frozen numeric model and explicitly retained inference conditions |
| `check_rheology_channel` | Fixed analytic power-law momentum equation with prescribed parameters |
| `screen_rheology_candidates` | Exact candidate and source-backed card assignment with rationale |
| `inspect_materialx_asset` | Resource-free retained appearance XML; engineering properties remain unbound |

The [local API guide](api.md) describes transport and operation entry points.
[Viscosity model contracts](nvidia-rheology.md) document exact numerical rows,
preprocessing, grouping, portable state, metrics and domains. [MaterialX asset
contracts](material-assets.md) document the appearance request and restrictions.

The seven polymer-informatics operations currently accept the `research` purpose
only. MaterialX inspection separately supports the purpose permitted by all its
sources. Source IDs name retained `source`, `claim`, or `evidence_artifact`
records; `material_id`, where accepted, names an existing `material`.

| Operation | Public request fields |
| --- | --- |
| `run_polymer_md_reference` | `source_ids`, optional `name`/`material_id`, required `parameters`; optional `display_mapping` |
| `analyze_atomistic_neighbors` | `md_simulation_id`, optional `frame_index` (default −1), `cutoff_sigma` (default 1.2), `device` |
| `build_rheology_dataset` | `name`, `source_ids`, optional `material_id`; either `model_id` + `curves`, or `artifact_id` + `label_origin` |
| `fit_rheology_surrogate` | `dataset_id`, optional `model`, `device`, `max_test_log10_rmse` |
| `predict_rheology_surrogate` | `model_id`, `rows_artifact_id`, optional `device` |
| `check_rheology_channel` | `source_ids`, optional `material_id`, required `parameters` |
| `screen_rheology_candidates` | `proposal_id`, `assignments`, `operating_points`, `viscosity_window` |

All accept optional `purpose: research`. MD parameters are `chains`,
`beads_per_chain`, `steps`, `save_every`, `dt_tau`, `temperature_reduced`, `seed`,
and `device: cpu`, with bounded defaults in the worker. A supplied display mapping
requires all four fields: `{sigma_m, tau_s, source_id, basis: visualization_only}`.
Its source must be a retained source or evidence artifact. The neighbor operation
reads one frozen MD frame; it does not accept arbitrary coordinates from an
unretained request.

Generated rheology curves have exactly `{group_id, role, temperature_K,
shear_rates_s1}` and use an existing Cross-WLF `physics_model` as `model_id`.
An imported artifact has root `{schema: polyforge.rheology_dataset/0.1, rows}`;
`label_origin` must explicitly be `reported` or `simulation_reference`. Each row
has `{row_id, group_id, role, temperature_K, shear_rate_s1, viscosity_Pa_s}`.
Optional `qualifier: <` or `>` and `reported_bound_Pa_s` retain censoring with a
null point label. Censor bounds remain in the original dataset and never become
point targets during fitting. The inference artifact instead has root `{rows}`
and rows containing only `{row_id, temperature_K, shear_rate_s1}`.

Channel parameters are `{consistency_Pa_s_n, flow_index,
pressure_gradient_Pa_m, half_gap_m, points?, device?}`. Candidate screening binds a
frozen `composite_design_proposal` through `proposal_id`; each assignment has
`{definition_id, model_id, source_ids, rationale}`. Operating points contain
`{temperature_K, shear_rate_s1}`, and the viscosity window requires
`{min_Pa_s, max_Pa_s}`. `model_id` here is an assigned Cross-WLF card, not the
learned viscosity surrogate. An operating point outside the card's source domain
retains a null viscosity with `outside_card_domain`, without clipping.

## Molecular reference and geometric neighbors

The fixed LAMMPS model uses reduced Lennard-Jones units, FENE bonded springs and
repulsive WCA nonbonded interactions. Beads are coarse-grained sites, not assigned
chemical elements or a particular ASA, PA, PP, HDPE, filled grade, or silicone.
The run retains the actual command deck, seed, step size, thermostat, bonds,
periodic cell, saved frames, finite-output and bond-extension checks, observables,
and chain radius-of-gyration/end-to-end statistics. Its short trajectory does not
establish equilibration, entanglement, viscosity, crystallization or outdoor life.

The CPU profile pins `lammps==2025.7.22.4.0` and `mpich==5.0.2`. The actual wheel
reports no Kokkos package; the reference never enables it. Kokkos acceleration
needs a separately configured compatible binary and hardware. No CUDA, GPU
speedup, MACE/AIMNet checkpoint or learned interatomic-potential execution is
claimed by this program.

ALCHEMI Toolkit-Ops 0.5.0 runs its actual naive neighbor kernel on CPU. An
independent minimum-image calculation checks directed pairs and periodic shifts.
The neighbor relation includes geometric near pairs and can include bonded
neighbors; it is neither a chemical bond assignment nor a force-field exclusion
list. No interatomic energy, force, grade property or constitutive coefficient
is inferred from a neighbor graph.

Source MD positions and time remain `LJ_sigma` and `LJ_tau`. A Bevy trajectory
projection requires explicit caller-declared `sigma_m` and `tau_s` mapping. That
mapping is for visualization and playback only; it does not calibrate an SI mass,
energy, pressure, transport property or material grade. The reduced-unit source
artifact remains authoritative for the simulation's units.

## Rheology evidence and supervised learning

The numerical dataset uses absolute temperature in K, positive shear rate in
s⁻¹, and viscosity in Pa·s. Cross-WLF labels retain their exact parameter-card
identity, assumptions, source and declared temperature/shear domain. Imported
values need their own evidence and context. A missing label remains JSON null;
there is no replacement with zero, a shader default, or a simulation estimate.

The fixed representation is `[1000/temperature_K, log10(shear_rate_s1)]`, with
`log10(viscosity_Pa_s)` as the target. Only labelled training rows fit
normalization and establish the applicability domain. Explicit groups and
duplicate temperature/shear conditions cannot cross roles. Held-out independent
groups provide test errors; validation labels can select a checkpoint, while test
labels cannot select or train it.

The model compares point-wise and group-balanced held-out log-viscosity errors
with an explicit threshold and reports a cheap constant baseline. Inference
requires a passing frozen reference gate and conditions inside both the training
axis bounds and the convex hull of transformed inputs. It rejects unsupported
extrapolation. Portable state contains bounded numeric tensor values, fixed
architecture, training-only preprocessing, domain and digests; no pickle,
`torch.load`, caller model class or arbitrary checkpoint is accepted.

This learner has temperature and shear inputs only. It cannot distinguish two
grades at identical conditions or model filler fraction, fibre orientation,
pressure, cure, thermal history, ageing, moisture or composition interactions.
Its held-out numerical gate supplies neither calibrated uncertainty nor measured
grade qualification. Keep a coherent exact material/formulation/process context
with each dataset and model, and collect independent measurements before relying
on predictions for a firm's component.

## Equation verification and manufacturing interpretation

The symbolic task verifies steady, isothermal, incompressible, fully developed
planar power-law flow between rigid no-slip walls. It supplies consistency, flow
index, pressure gradient and half-gap explicitly. Actual PhysicsNeMo Sym
automatic differentiation evaluates the analytic profile's momentum residual;
independent stress/pressure-force, symmetry, wall-velocity and integrated-flux
comparisons provide separate checks. The ideal zero-shear centreline is excluded
from derivative evaluation.

This is an equation implementation check. It does not train a PINN, fit a
constitutive law, use the viscosity MLP as a PDE solver, or simulate an arbitrary
mold, filling front, packing cycle, cooling field, fibre orientation or warpage.

Low viscosity can help a melt fill a thin feature, but it can also increase flash
through parting-line gaps or inadequate closure. Flash depends on the mold,
clamping, pressure, temperature, velocity, venting and material behavior together.
A viscosity band or successful channel equation cannot guarantee flash-free
parts, wall-thickness control, sealing or dimensional acceptance. The platform
does not automatically change an Engel/Bekum recipe or controller setting.

## Inverse design and the firm's first useful pilot

The existing [bounded composite formulation grid and optional grouped GP
screening](development-platform.md) remain the inverse-design path. Matrix,
filler type/loading, additives, fraction basis, process conditions, unknowns and
source-backed property evidence stay explicit. The rheology increment screens
those candidates only where an exact candidate-to-parameter-card assignment and
rationale exist. Similar material names or a shared resin family cannot supply
missing assignments, mixture viscosity, fibre interactions or an additive effect.
Unassigned candidates remain unknown.

A useful first firm trial is an outdoor housing/nozzle grade or an overmolded
seal with a small set of source-backed candidate formulations. Retain the exact
grade/formulation and lot, conditioning/moisture, ageing/exposure, test method,
temperature/shear conditions and uncertainty. Use measured rheology to constrain
the processing hypothesis, then relate actual-versus-prescribed machine history
to measured part outcomes. Confirm UV/chemical durability, impact, dimensions and
seal performance through their own application-specific evidence.

Molecular or geometric references can test infrastructure and future scientific
extensions. They do not replace that grade/formulation/process/ageing evidence.
Qualification and downstream substitution still use exact application/interface,
process-window and release records in the existing development and hand-off
contracts.

## Appearance, resources and verification

MaterialX 1.39.5 inspects typed appearance nodes, shader/material connections,
declared units and colour spaces. Native validation and unresolved definitions
are separate outcomes. The original XML and package/definition identities are
retained. Resource-free preflight rejects external textures, includes, DTDs,
entities, supplied implementation libraries and executable/path references. The
asset does not supply thermal, mechanical, rheological or sensor-calibration
parameters and does not become a physics-model card.

See [the resource/licensing assessment](polymer-informatics-resource-assessment.md)
for ALCHEMI code versus model weights, MACE/AIMNet applicability, LAMMPS/Kokkos
build and licensing boundaries, PhysicsNeMo's maintained symbolic API, and
PhysicalAI-SimReady-Materials appearance assets. Code availability or element
coverage does not establish checkpoint rights or polymer-domain accuracy.
Attached source documents remain reference material, with no runtime instruction
authority.

Focused checks use the existing CPU worker:

```sh
source scripts/env.sh
python -m unittest discover -s tests -p test_atomistic.py -v
python -m unittest discover -s tests -p 'test_nvidia*.py' -v
python -m unittest discover -s tests -p test_material_assets.py -v
```

The NVIDIA CPU CI job runs those checks alongside retained OpenUSD/replay tests.
Local verification results and run measurements are recorded separately in the
project's [verification record](verification.md); this guide does not infer
unmeasured industrial performance from vendor examples or control-program timing.

The retained CPU control completed all eighteen nodes through Bevy and again
from an installed core wheel outside the checkout. Its 54 Cross-WLF reference
points produced a held-out error of 0.05639 decades in viscosity expressed in
Pa·s across two numerical temperature cohorts, compared with 0.70383 for the
training-mean baseline. These are interpolation checks on declared coefficients,
not independent material/grade qualification. The saved MD frame had 28 directed
ALCHEMI neighbours. Three exact formulation/card hypotheses produced one passing
declared viscosity band, one outside the band, and one unresolved assignment.
Numerical failures are retained per screening point without discarding other
candidate results. [Exact run, model and package identities](examples/polymer-informatics-run.json).
