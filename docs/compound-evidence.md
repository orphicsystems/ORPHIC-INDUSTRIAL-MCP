# Exact compound evidence and prospective collection

`CompoundEvidence` joins the firm's existing material, grade, formulation, lot
and development-batch records to original property data. Its inputs retain exact
ingredient grades, supplied quantities, process context, test/exposure conditions,
sample identity, censoring and uncertainty. Source declarations remain source
declarations; this module does not authenticate a laboratory or qualify a part.

The evidence layer adds two registered input kinds and three operations:

| Contract | Purpose |
| --- | --- |
| `compound_profile` | Bind one exact material definition and moulding process; derive supplied component fractions from the original formulation. |
| `compound_study_plan` | Freeze selected profiles, prospective features, response-specific methods/conditions/criteria, fixed learners and independent batch partitions. |
| `import_compound_evidence` | Retain original JSON and a reproducible normalized dataset; no physical labels are invented. |
| `audit_compound_evidence` | Expose missing/censored/unsupported response rows, exact groups and training readiness separately for each property. |
| `prepare_compound_collection` | Generate blank case/context JSON and response CSV collection aids. |

All operations use the existing service, jobs, program, CLI and MCP contracts.
The component purpose is currently `research`; production, procurement, motion,
machine writes, external messages and actual material qualification remain false.

## Profiles and supplied composition

A profile accepts:

```json
{
  "name": "Exact source-backed compound revision",
  "definition_id": "material_definition:EXACT_ID",
  "process": "injection_moulding",
  "component_roles": {
    "resin": "matrix",
    "glass": "filler",
    "stabilizer": "additive"
  },
  "source_ids": ["source:ORIGINAL_RECIPE_SOURCE"]
}
```

IDs above are placeholders. `component_roles` must account for every supplied
ingredient in the definition's original `formulation_revision`. Each ingredient
needs an exact retained `grade_id`; roles are matrix, filler, additive or
elastomer. At least one positive matrix/elastomer phase is required. Supplied
fractions are computed from original amounts with rational arithmetic: a
100-part resin/25-part filler PHR declaration is 80/20 supplied mass fraction,
not 100/25 weight percent. Existing formulation accounting is revalidated.

Exact supplied grades do not disclose their internal chemistry. Missing inner
composition, explicit unknown constituent fractions and opaque supplier grades
remain marked `undisclosed_constituents`. A catalog-only material definition may
bind its exact grade with an empty role map; it receives one opaque supplied
grade component and no inferred additive chemistry. A recipe profile and opaque
catalog profile do not establish material equivalence.

Supported processes follow the existing injection, extrusion-blow,
injection-stretch-blow, multilayer coextrusion-blow and LSR routes. A study binds
one process. Query recipes must use a compatible exact role/grade catalog; a
new ingredient or grade substitution is not silently treated as interpolation.

## Frozen studies and response families

A `compound_study_plan` declares `profile_ids`, `features`, `targets`,
`partition_batches`, `independence_unit`, `models`, `alpha` and `source_ids`.
It supports at most 64 profiles, 32 numeric context features, 16 targets and
2,048 declared batch partitions. Original rows are limited to 4,096 and 8 MiB;
normalized evidence is limited to 32 MiB.

Every feature contains exactly `key`, `role`, `unit`, `quantity_kind` and `basis`.
Roles are process, ageing or test. Bases distinguish prescribed values from
`actual_before_test`; these declarations do not themselves authenticate when a
value became available. Absolute temperatures and temperature intervals require
their corresponding quantity kinds. Response/label namespaces and direct target
column names are refused as prospective features. Original component fractions
are automatically prepended as stable `comp:<role>:<grade_id>` columns.

Each target supplies its own property, unit, method revision, selected feature
keys, fixed conditions and numerical validation criteria. Missing responses for
one target do not discard usable evidence for other targets.

| Family | Required numeric context | Additional required fixed condition |
| --- | --- | --- |
| Rheology | Test temperature and shear rate | Conditioning revision |
| Mechanical | Test temperature | Conditioning revision |
| UV | Test temperature, exposure hours and irradiance | Conditioning revision and wavelength band |
| Chemical | Test temperature, immersion hours and concentration | Conditioning revision and chemical identity |
| Sealing | Test temperature, compression, pressure and dwell time | Conditioning revision and fixture revision |
| Thermal | Test temperature | Conditioning revision |

These are structural minimums, not complete scientific or regulatory test
specifications. The author must retain all method-relevant geometry, strain rate,
humidity, spectral, contact chemistry, processing and calibration context needed
for the intended application. Extra source-declared measurement conditions that
are not bound to the selected target remain an explicit eligibility gap.

Targets may additionally declare `quantity_kind`; temperature-unit responses
must explicitly distinguish an absolute transition temperature from a temperature
change. Uncertainty conversions always use interval semantics. Exact custom units
can be retained unchanged; unsupported cross-unit conversions fail explicitly.

Criteria freeze maximum MAE, RMSE and interval width; minimum validation, test and
calibration group counts; minimum coverage; and minimum mean-baseline improvement.
Fixed learner choices are mean, ridge and random forest, with a mandatory mean
baseline. The model layer selects using validation groups and keeps final test
results separate. No threshold is a general outdoor-service guarantee.

## Original row document

The original artifact is strict UTF-8 JSON:

```json
{
  "schema": "polyforge.compound_rows/0.1",
  "rows": [
    {
      "case_id": "specimen_A_at_exposure_1",
      "profile_id": "compound_profile:EXACT_ID",
      "batch_id": "development_batch:EXACT_ID",
      "sample_id": "specimen_A",
      "component_lot_ids": {
        "resin": "lot:EXACT_RESIN_LOT",
        "glass": "lot:EXACT_FILLER_LOT",
        "stabilizer": null
      },
      "features": {
        "test_temperature_K": {"value": 296.15, "unit": "K", "basis": "prescribed"}
      },
      "conditions": {
        "strength": {"conditioning_revision": "EXACT_CONDITIONING_REVISION"}
      },
      "responses": {
        "strength": {
          "value": null,
          "unit": "MPa",
          "qualifier": null,
          "uncertainty": null,
          "uncertainty_kind": null,
          "coverage_factor": null,
          "method_revision": null,
          "origin": "unknown",
          "source_id": null
        }
      },
      "source_ids": ["source:ORIGINAL_CONTEXT_SOURCE"]
    }
  ]
}
```

This partial illustrative row is not a complete study or a measured result.
Actual inputs must provide the study's selected feature/context declarations.
Duplicate keys, nonfinite numbers, nonzero numeric underflow, unknown fields,
wrong quantity bases and incompatible units fail explicitly.

Measured rows bind an existing batch, its exact definition/finished-grade lot,
and one declared batch sample. Supplied ingredient lots must match the exact
ingredient grades; an unknown ingredient lot remains null. Sample states and
genealogy remain source declarations rather than proof of laboratory execution.

Response origins are `measured`, `reported_measurement`, `simulation`,
`prediction`, `synthetic` or `unknown`. Original artifact and source ancestry
can defeat a contrary measured declaration: simulation/prediction evidence does
not become a measured target. Explicit synthetic response values taint the
normalized row/dataset even if surrounding source metadata omitted that marker.
Synthetic controls may exercise numerical fitting, with actual validation false.

Only exact-value `=` responses with known units, methods, selected context,
source and standard uncertainty become eligible model labels. Censored and
missing results remain in the normalized record with original snapshots and
exclusion reasons. A detection bound is not fitted as an exact observation.

`uncertainty_kind: standard` declares the supplied uncertainty as standard u.
`expanded` requires an explicit positive coverage factor k; normalization stores
u=U/k. A missing basis or missing k keeps standard uncertainty unknown. No 95%
or k=2 convention is assumed. Normalized `uncertainty` is always standard u;
`reported_uncertainty`, `reported_unit`, original kind and factor remain retained.

## Independent groups and longitudinal tests

The study partitions exact batch IDs into train, validation, calibration and test.
Shared prepared batches, finished lots and parent-batch genealogy are unioned
before role assignment. A connected group cannot cross roles. Selecting
`feedstock_lots` additionally unions shared ingredient lots and makes unknown
feedstock mappings ineligible. `compound_batch` independence remains conditional
on source feedstock; it does not establish unseen-supplier-lot generalization.

Longitudinal ageing observations on the same specimen may use distinct normalized
exposure/feature/condition/method contexts. They remain in the same batch/lot
group. Reusing the same specimen/context under another case ID is refused;
repeated rows are not averaged or counted as new independent preparations.

## Reproducibility and public read seams

Every referenced record is checked against its canonical retained hash, including
ancestry and use restrictions before original bytes are read. Known conflicting
source scopes are refused. Loading a dataset re-parses original bytes, reconstructs
profiles and batch groups, and compares the normalized artifact, metadata, parent
list and bound hashes. A freshly rehashed forged derivative does not replace this
reconstruction.

`frozen_plan`, `load`, `query`, `confirmation`, `materialize` and `view` are
read-only module seams. Query artifacts must contain empty response maps and can
leave a not-yet-created batch null. Confirmation parsing permits responses and
fresh declared batches outside the fitting partitions; the separate confirmation
module owns chronology, untouched-group checks and acceptance decisions.

`view` returns row/group/role bindings, component/context feature names, a numeric
matrix, nullable labels, property-specific exclusions, and separate feature-only
eligibility. Missing labels do not make a fully specified future query invalid.
Unknown features or conditions do not acquire calibrated predictions merely
because a numerical learner has an imputation facility.

Record-read caches are limited to one public call and one thread; they are
discarded afterward. Subsequent calls recheck source integrity. No persistent
scientific-validity or measurement-authenticity cache is introduced.

`tests/compound_fixture.py` supplies explicitly invented five-response linear
controls across 17 independent batches and 34 specimen cases. Calibration-only
perturbations exercise finite uncertainty intervals. These values are tests of
the software, never resin recommendations or physical evidence for the firm.
