# Material definitions and feature transformer

`MaterialTransformer(ledger)` turns linked material/formulation/computational
records into versioned numerical feature tables. It is a deterministic compiler
component. It is not a pretrained neural transformer, a universal property model,
or evidence that a material has been synthesized or physically qualified.

The registerable kinds are `material_definition` and `feature_schema`. The
operation is `transform_materials`; its generated kind is `material_feature_table`.
Definitions, schemas and tables are immutable. Registering a generated result
through this module's record interface is rejected.

## Define a material revision

A definition requires `name` and an existing `material_id`. Its `family` is
resolved from that material; callers cannot replace it with an unrelated family.
Optional fields are:

| Field | Meaning |
| --- | --- |
| `grade_id` | An exact grade whose retained `material_id` matches the definition |
| `formulation_id` | Existing `formulation_revision`; its retained formulation is revalidated through the original accounting implementation |
| `source_ids` | Up to 100 distinct existing source records |
| `descriptor_ids` | Up to 100 `descriptor_result` records whose `input_snapshot.material_id` matches the definition |
| `computed_ids` | Up to 100 exact-material `molecular_analysis` records or explicitly bound `physics_result` records |
| `computed_bindings` | Declared material applicability for selected physics results, as described below |
| `input_quantities` | Up to 64 named scalar quantities with units, semantics and availability |
| `permitted_uses`, `notes` | Additional use restrictions and bounded notes |

Every input quantity has the following form. These are illustrative values,
not a recommended process setting:

```json
{
  "value": 25,
  "unit": "C",
  "quantity_kind": "absolute_temperature",
  "semantic_basis": "setpoint",
  "availability": "before_experiment",
  "uncertainty": 2,
  "uncertainty_unit": "C"
}
```

A quantity must name its kind and semantic basis; its availability is
`before_experiment` or `after_experiment`. The transformer checks these labels
against the selected feature contract. It does not authenticate when a value
was actually known. Uncertainty is optional, finite and nonnegative; its unit
must be compatible with the value. An absolute-temperature uncertainty is a
temperature interval and receives no Celsius offset.

A molecular result must retain the exact material binding in its input snapshot.
The physics worker's original contract does not identify a material, so a
physics result additionally requires this explicit declaration in the definition:

```json
{
  "computed_bindings": {
    "PHYSICS_RESULT_ID": {
      "material_id": "SAME_MATERIAL_ID_AS_DEFINITION",
      "rationale": "Why this parameter card is being considered for this material"
    }
  }
}
```

The result must already be in `computed_ids`. This declaration is retained with
`binding_validation: declared_only_not_scientific_applicability`. It does not
establish calibration, correct parameter values, matching processing history or
physical applicability. Existing sources, model revision, assumptions and
parameter-card status remain linked.

## Compile a feature schema

A schema has `name` and 1–32 uniquely named `features`. Each feature declares
`name`, `unit`, `quantity_kind`, `semantic_basis`, `availability` and `transform`.
The supported transformations are:

| Transform | Selector | Scientific meaning |
| --- | --- | --- |
| `input_quantity` | `key` | Read one named quantity; semantic basis, quantity kind and availability must match exactly |
| `supplied_fraction` | `ingredient_id` | Retained supplied-product mass fraction; `semantic_basis: mass_as_supplied` |
| `constituent_fraction` | `constituent_id` | Sum known constituent mass fractions across nested paths; `semantic_basis: total_formulation_mass` |
| `descriptor` | `backend`, `descriptor_name`, optional `record_id` | Select one actual linked descriptor result and preserve backend/version/source identity |
| `computed_quantity` | `backend` or `model_type`, `path`, optional `record_id` | Select one bounded scalar molecular or physics quantity |
| `grade_indicator` | `grade_id` | Explicit known-grade indicator; unit `1`, basis `grade_identity` |

Fraction features use `1`, `fraction`, `percent` or `%`. Supplied-product mass
fraction and active-polymer fraction are different semantic bases even when
both are dimensionless. A `phr` formulation is validated with its declared
resin basis before normalization to supplied mass fractions; phr is not treated
as weight percent.

A constituent point feature is unresolved if any nested composition remains
explicitly unknown. Supplied-product fractions may remain known in that case.
An absent ingredient, missing grade or missing descriptor is `null` with a
diagnostic; it is never silently imputed as zero. A known grade indicator can
legitimately equal zero because that is an explicit comparison between known
identities.

Selectors must resolve to exactly one linked result. Two descriptor revisions
with the same name require an explicit `record_id`. The selected record must
belong to the definition's descriptor/computed lists; an unrelated global result
cannot be borrowed by naming it in the schema.

Molecular computed quantities use `backend: COSMolKit` and one-element paths
`["molecular_weight"]` or `["tpsa"]`. Physics selectors use `model_type` and
one supported scalar result field: `viscosity`, `zero_shear_parameter`,
`specific_volume`, `density`, `bulk_parameter`, `time_constant`,
`final_temperature`, `final_alpha_state`, `final_thickness` or `areal_stretch`.
Histories, arbitrary nested payloads, expressions and executable code are not
accepted as selectors.

### Units and encoding

The transformer reuses scientific quantity conversion and adds bounded support
for descriptor `count`, `Da`, `g/mol` ↔ `kg/mol`, area
`angstrom^2` ↔ `nm^2` ↔ `m^2`, and specific volume `m3/kg` ↔ `cm3/g`.
Atomic mass in Da and molar mass in g/mol deliberately remain different unit
groups. Unknown units are rejected, including when source and target spellings
happen to match.

`encoding` defaults to `identity`. `encoding: ln` requires an explicit positive
reference quantity with `value` and `unit`; it computes
`ln(value/reference)` and declares `encoded_unit: 1`. Absolute-temperature log
features require canonical kelvin. Celsius reference quantities may be converted
to kelvin before checking positivity. No logarithm of a dimensional value without
a reference is taken. Positive log ratios are evaluated without first forming a
potentially overflowing numerical ratio.

Feature details retain the original value/unit and declared uncertainty converted
to the feature's value unit. Input uncertainty is **not propagated** through
encodings or modeled by this transformer. That limitation is explicit, including
for log features. A later property model must state its own treatment of input
measurement error.

## Execute the transformation

```json
{
  "schema_id": "EXISTING_FEATURE_SCHEMA_ID",
  "definition_ids": ["EXISTING_MATERIAL_DEFINITION_ID"],
  "purpose": "research"
}
```

`definition_ids` contains 1–256 distinct definitions. Every input contract and
embedded reference is validated before feature evaluation. Structural errors,
unknown units, malformed values and invalid bindings raise an error without a
partial table record. Valid but absent/ambiguous evidence yields a partial table.

The operation returns `{result, record}`. The table contains:

- `status: ready | partial`, `schema_id`, `schema_digest`, `columns` and `digest`;
- ordered rows with `definition_id`, `material_id`, resolved `family`, `values`,
  `complete`, per-feature diagnostics and detailed source/unit/semantic metadata;
- origin, qualification, requested purpose, input snapshot/digest and explicit
  missing-value/uncertainty policies.

Column order is fixed by the immutable schema. Each column retains its
`encoded_unit`; each row's `values` uses that same order. A table becoming
numerically complete does not establish a physical model or product acceptance.

## Rights, origins and integration

`require_use(ledger, ids, purpose="research")` checks every declared restriction
through the entire retained ancestry, and returns the requested root records.
Explicit empty permissions or an ancestor that excludes the purpose deny the
transformation before computation. Missing permission metadata is not a new
rights grant. This local check does not replace authorization for a shared
service or determine legal ownership.

`derived_nature(ledger, ids, default="prediction")` preserves `synthetic` if any
ancestor is synthetic. Definition/schema registration uses `reported` otherwise;
feature tables use `prediction` otherwise. A transformation never emits a
physical observation. Both helpers bound ancestry traversal to 20,000 records.

The table is the material discovery model's input representation. Its property
labels must come from separately linked observations with matching methods,
conditions, material/specimen context and independent group identities. A
calculated descriptor or after-experiment response cannot acquire prospective
input status merely by being placed in a numerical column. Manufacturing's
existing one-feature process datasets remain a separate contract.
