# Continuous material design and pilot preparation

POLYFORGE can search the existing frozen material Gaussian-process model over
declared continuous formulation/process features, then compile a prospective
batch/specimen/test collection plan. These are research proposals and preparation
artifacts. No optimization result qualifies a formulation or releases physical
work, purchasing, production, messages or machine changes.

## Registered contracts

| Input or operation | Meaning |
| --- | --- |
| `inverse_design_plan` | Exact material model, ordered variables/units/bounds, property objectives and constraints, optional fraction simplexes, search/selection budgets and sources |
| `material_pilot_plan` | Exact definition/requirements, process/route, machine/provider bindings or nulls, quantity, independent-group declarations and test collection specifications |
| `optimize_material_design` | `{plan_id, purpose?}` → `material_design_optimization` plus an original candidate-trace artifact |
| `verify_material_design` | `{result_id, purpose?}` → `material_design_verification` after original-plan and trace recomputation |
| `compile_material_pilot` | `{plan_id, purpose?}` → `material_pilot_compilation` plus a blank prospective CSV template |

Purpose is currently `research`. Plans retain their original declaration,
explicit parents and bound hashes. Each referenced record and ancestry hash is
checked; inherited use restrictions are enforced before any artifact bytes are
read. Unsupported declaration fields, nonfinite/bool numeric values, changed
source records and contradictory pilot source scopes are refused.

The synthetic control is prepared by
`polyforge.material_optimization_demo.seed_material_optimization(service)`. It
returns `inverse_plan_id`, `pilot_plan_id`, `model_id` and source/context IDs for
the same service/program runner. Its values and properties are invented software
controls, not engineering recipes. Seeding again reuses the retained IDs.

## Inverse-search semantics

The selected backend is the existing
`independent_multivariate_ard_gaussian_processes` model. The scientific dataset is
reconstructed through the established definition, label, method, group and
fidelity checks. Its original feature table is first recomputed read-only from
the exact retained schema and material definitions, with source/record hashes,
payload and parent identities checked. GP training values, noise and kernel declarations must match that
dataset, and held-out diagnostics are recomputed. A valid hash alone cannot make
altered diagnostics passing evidence.

Every ordered model feature must be declared as
`{feature, unit, lower, upper}`. Only prospective, identity-encoded features are
supported; units match their encoded model units exactly. Fixed features use
equal bounds. Varying bounds must stay inside the training bounding box. That box
does not establish chemical applicability or a validated processing window.

Each objective names a modeled property, exact unit, goal, weight and
`uncertainty_weight`. Maximize/minimize objectives additionally supply a positive
`lower`–`upper` scale interval; target objectives supply `target` and positive
`tolerance`. Directional utility is clipped to [0,1]. Target utility is
`max(0, 1-abs(predicted_mean-target)/tolerance)`. The uncertainty penalty is the
declared weight times predictive standard deviation divided by that objective's
scale. Nonnegative objective weights normalize by their positive sum without
shifting their ratios.

Constraints declare `{property, unit, lower, upper, max_predictive_std,
coverage_factor}` with explicit nulls for unused limits. A candidate must satisfy
the declared comparison interval `mean ± coverage_factor × predictive_std` and
any standard-deviation ceiling. The multiplier is not a claim of calibrated
coverage probability. Decimal-rational endpoint and bound comparisons preserve
nonzero uncertainty around large means; separately retained display floats may
round, with exact endpoints and a rounding flag. Constraint-violation ranking
also retains its exact rational sum. Objective/constraint properties require passing declared
held-out error gates; absent or failed gates remain visible and block selection.

Search starts from the bounds' midpoint and seeded random points. It adaptively
polls coordinate directions and bounded perturbations around the best feasible
point, shrinking the step when no improvement is found. A proposal is projected
onto its box and any declared disjoint recipe simplexes. A simplex names fraction
features whose total is explicitly one; projection respects all ingredient
bounds. Projection uses the original proposal rather than clipping it first.
Scores, constraints, original proposal phases and selection history remain in a
hashed trace artifact. The search has no global-optimality guarantee.

| Bound | Current limit |
| --- | --- |
| Model features | 1–32, with 1–8 varying |
| Objectives / constraints | At most eight of each |
| Search population | 2–32 |
| Adaptive iterations | 1–64 |
| Total evaluated candidates | At most 1,024 |
| Selected proposals | At most sixteen, with declared normalized spacing |
| Recipe simplexes | At most four disjoint groups, 2–8 fraction features each |
| Original candidate trace | At most 8 MiB |

The output is `computational_proposals` or `no_eligible_design`. Each proposal has
its feature vector, means, epistemic/predictive standard deviations, declared
objective calculations and constraint checks. Optional recipe fractions retain
their feature/ingredient mappings. They do not establish miscibility, synthesis
feasibility, safety, durability or a runnable grade. Verification repeats the
search with the same source/model/code/NumPy identities and checks every original
trace byte and retained result field.

## Prospective pilot and collection template

A pilot plan binds one existing `material_definition` and `requirement_revision`.
It declares the supported process, internal/external route, nullable exact machine
and testing provider, nullable kg quantity and whether disclosed formulation
identity is required. External providers remain the existing source-declared
`external_service_provider` records.

Each group has a local ID, development/confirmation role, nullable independent
preparation-unit ID, exact lot ID and `development_batch` ID. Repeated preparation
units or lots cannot masquerade as independent groups. Known lots and batches
must preserve the exact definition/grade, and distinct known batch masses cannot
exceed the declared pilot quantity. `minimum_groups` explicitly sets each role's
minimum; no universal experimental sample-size assumption is inserted.

Tests bind an exact criterion index and nullable method revision, unit,
conditions, ageing and calibration reference. Known source scope contradictions
and criterion method/unit mismatches are rejected. Missing grade/formulation
where required, process/machine/quantity/provider, independent groups, test
conditions, ageing, calibration or criterion coverage produce
`blocked_missing_inputs`. Complete declarations produce
`ready_for_data_collection`, with laboratory capability, accreditation,
independence authenticity and physical qualification still unestablished.

The CSV expands declared groups, planned specimens and criteria, retaining exact
record identities, methods, units, conditions and ageing JSON. Value, qualifier,
uncertainty, source timestamp and source artifact cells remain blank. Repeated
specimens from one preparation retain the same group identity. Spreadsheet
formula-like text is emitted as a literal while original declarations stay in
JSON. Preparing the CSV creates no specimens, observations, inventory
reservations, external requests or measured labels. Actual results must return
through the existing source/report/observation contracts and their genealogy
checks before they train another model.

Physical confirmation, material/process applicability, external execution and
procurement continue through the existing [development gate](development-os.md)
and [external-service contracts](external-services.md).
