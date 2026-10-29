# Formulation and structural candidate design

`Design(ledger, adapters=None)` implements two bounded research search paths.
Formulation search enumerates a caller-declared supplied-ingredient grid and
checks encoded accounting/chemistry constraints. Molecular screening evaluates
caller-supplied, source-linked PSMILES candidates through the registered
PolyMetriX descriptor adapter. Neither path invents physical property data or
establishes a viable chemical synthesis route.

The records are `design_space` and `price_snapshot`. The operations are
`propose_formulations` and `propose_molecular_designs`. Operations return
`{result, record}`, retaining a `design_proposal` linked to the design space,
price snapshot if used, and any descriptor result records. Existing material,
grade, source, artifact and permitted-use lineage remains exportable through
these records.

## Formulation space

A space has the following shape. Identifiers must be actual existing grade
records; these placeholder identifiers cannot be executed as-is.

```json
{
  "name": "Supplied resin/filler screening grid",
  "mode": "formulation",
  "basis": "mass_as_supplied",
  "ingredients": [
    {"id": "resin", "grade_id": "grade:actual-resin-id", "min": 80, "max": 100, "step": 10},
    {"id": "filler", "grade_id": "grade:actual-filler-id", "min": 0, "max": 20, "step": 10}
  ],
  "total_amount": 100,
  "budget": 3,
  "max_candidates": 9
}
```

`basis` is `mass_as_supplied` (amounts in grams) or `phr` (parts on a declared
resin basis). Every ingredient specifies a finite nonnegative minimum and
maximum, positive step, unique local `id`, and existing `grade_id`. At most 32
ingredients are allowed. Each ingredient can additionally carry the scientific
accounting fields `role`, `reactive`, `components`, and `unknown_fraction`.
Those fields have the same meaning as `validate_formulation`.

The grid uses decimal ticks `min + k*step <= max`; a maximum not on a tick is
not silently added. `max_candidates` bounds the complete Cartesian grid, from
1 to 10000 combinations. A larger grid is rejected before enumeration.
`budget` limits returned candidates, from 1 to 100. Enumeration checks every
grid point within its declared bound, even when fewer candidates will be
returned. This preserves the difference between search cost and selection
budget.

For each grid point:

1. Supplied amounts must sum exactly, using decimal tick arithmetic, to
   `total_amount`.
2. Zero-mass entries are omitted from the actual formulation; they do not
   introduce unknown reactive contributions or require prices.
3. `validate_formulation` checks the selected formulation, including nested
   composition, explicit unknown fractions, cycles, the declared phr basis, and
   as-supplied versus active-polymer reactive concentrations.
4. Optional encoded H:V bounds must be satisfied by a resolved reactive ratio.
   A missing or undefined ratio never passes the bounds.

For a phr design, ingredients marked `role: resin` must sum to 100 parts in an
actual candidate. The total includes other ingredients. For 100 parts resin
and 10 parts filler, filler mass fraction remains `10/110`, not `0.10`.

The supported chemistry constraint is:

```json
{"constraints": {"hydride_to_vinyl": {"min": 0.9, "max": 1.2}}}
```

These bounds are supplied by the caller; one is not imposed as a universal
silicone ratio. Unknown constraints are rejected rather than ignored. No
unencoded compatibility, processing, toxicity or property-performance
constraint is claimed to have been checked.

Each retained candidate contains its actual formulation, accounting report,
grade IDs, deterministic candidate identifier/input hash, supplied-grid index,
known cost or explicit missing cost, and selection rationale. Feasibility means
`encoded_constraints_only`. `property_prediction: not_available` preserves the
absence of a property surrogate. A formulation containing an explicitly
unknown nested composition retains that unknown rather than treating it as
zero.

Failures are recorded through reason counts and up to 100 diagnostic examples;
`diagnostics_truncated` indicates additional examples. A search with no feasible
candidate returns `no_feasible_candidate`, rather than relaxing constraints.

## Price snapshot and cost comparison

Register a `price_snapshot` separately:

```json
{
  "name": "Source-linked quotation snapshot",
  "currency": "CAD",
  "as_of": "2026-10-28",
  "prices": [
    {"grade_id": "grade:actual-resin-id", "cost_per_kg": 10, "source_id": "source:actual-quotation-id"},
    {"grade_id": "grade:actual-filler-id", "cost_per_kg": 2, "source_id": "source:actual-quotation-id"}
  ]
}
```

The displayed numbers are fictional software examples. Prices require actual
retained grade and source references, a finite nonnegative cost per kilogram,
a declared three-uppercase-letter currency code, and an ISO as-of date. A grade
appears at most once. Mixed currencies in one snapshot are rejected; no
currency conversion, freight, yield, labor, margin or future price inference
is performed.

Invoke `propose_formulations` with `design_space_id` and optional
`price_snapshot_id`. A candidate cost per kilogram is the supplied-mass-weighted
sum of grade costs. A missing positive-mass ingredient price leaves candidate
cost `null` and lists the missing grade. Explicit zero prices remain known
zero. Cost ranking is applied only when every feasible candidate has a complete
cost under the same single snapshot/currency/context. Otherwise the output
retains deterministic grid order and reports cost as not comparable. Selection
is not silently biased toward the subset with known prices.

## Structural candidate screening

A molecular design space has `mode: molecular`, `name`, `budget`,
`max_candidates`, and an explicit nonempty `candidates` array:

```json
{
  "name": "Supplied repeat-fragment hypotheses",
  "mode": "molecular",
  "budget": 1,
  "max_candidates": 4,
  "candidates": [
    {"material_id": "material:actual-id", "psmiles": "*CC*", "source_id": "source:actual-id"}
  ]
}
```

Both budgets are bounded at 16, because every screened candidate can invoke an
actual scientific worker process. Empty structures, nonexistent sources,
non-material references and duplicate material/representation pairs are
rejected. The operation is `propose_molecular_designs` with `design_space_id`.
It evaluates the first `budget` supplied candidates and explicitly counts
unexamined candidates. It does not generate new structures or rank predicted
physical performance.

If the scientific adapter is installed, `describe_polymer` runs through the
existing adapter contract and retains its descriptor evidence and revisions.
Successful descriptor evaluation is reported as `descriptor_evaluated`; an
unavailable or failed adapter remains `not_established`, with its diagnostic.
Failed worker receipts are linked when available. Representation screening and
descriptors are distinct from synthesis feasibility: every candidate reports
`synthetic_route_feasibility: not_established`, `status: needs_evidence`, and
`executable: false`. No result becomes a lab recipe or equipment command.

A candidate may retain a `construction_plan` containing declared
`monomer_artifact_id`, optional start/end artifact IDs, `connection_map`, and
`repeat_count`. Artifact references must exist. The plan is retained only;
this search does not invoke a polymer construction operation, validate a
reaction mechanism, or execute the plan. Command fields are rejected.

## Evidence, rights and validation

A requested use defaults to `research`; it must be permitted by the retained
design-space evidence and price evidence. Descriptor calls carry the same
permitted-use restriction. Derived ledger permissions intersect all parent
permissions. Outputs have `nature: research_candidate`,
`qualification: NOT_QUALIFIED`, and `physical_execution_authorized: false`.
They remain proposals requiring empirical evidence and separately authorized
execution.

Run `python -m unittest discover -s tests -p test_design.py -v`. Checks cover
mass and phr closure, exact decimal grids, nested unknowns/cycles, reactive
constraints, incomplete prices, one-context ranking, enumeration/return budgets,
source and grade lineage, permissions, immutable/deterministic inputs, and
structural-versus-route boundaries. When the optional worker exists, a real
PolyMetriX repeat-fragment descriptor run also checks the integrated path.
