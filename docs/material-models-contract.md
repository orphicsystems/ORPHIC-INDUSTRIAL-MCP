# External material representations, benchmarks and residual models

These operations extend POLYFORGE's external benchmark path. They do not change the small, group-scoped internal GP contract or turn source-reported properties into local physical observations. All results retain exact dataset/split/representation identities, source ancestry and use restrictions. Synthetic ancestry remains synthetic.

## Representations

`build_material_representation` accepts `{dataset_id,representation,context_features?,purpose?}`. Supported representations are `{"kind":"morgan","radius":2,"n_bits":2048}` and `{"kind":"rdkit","names":["MolWt","TPSA"]}`. Valid/reconciled supplied repeat graphs are processed by the separately installed materials worker. The retained `material_representation` references a numeric NPY artifact, explicit row IDs, feature names, exact worker revision/code digest and representation-schema digest.

Optional prospective `context_features` append explicitly declared numeric conditions:

```json
[
  {"key":"temperature","unit":"K","semantic_basis":"nominal_test_temperature","availability":"before_experiment"},
  {"key":"exposure_hours","unit":"h","semantic_basis":"prescribed_weathering_exposure","availability":"before_experiment"}
]
```

The keys read `row.conditions`; they cannot select property target columns or declare after-experiment availability. Unknown values stay missing numerical features. Imputation and scaling are fitted only from labelled training rows. These declarations do not authenticate when a feature was actually known.

`import_material_representation` accepts `{dataset_id,artifact_id,row_ids,encoder,feature_names?,context_features?,purpose?}` for a retained external NPY matrix. The encoder needs `name`, `revision`, `weights_sha256`, and boolean `pretraining_exclusions_established`. Optional checkpoint/training-manifest artifacts and `source_ids` preserve asset evidence. A claimed exclusion needs a retained manifest; its status remains source-declared rather than independently authenticated. Unknown pretraining overlap is retained as a warning. If checkpoint bytes are supplied, their digest must match. No checkpoint is automatically downloaded or deserialized.

Matrices use numeric NPY versions 1/2, bounded to 64 MiB and 4096 rows/features. Object/pickle arrays, inconsistent headers, infinity and mismatched row bindings are rejected. Imported embeddings must be finite; explicitly missing computed descriptors/context features remain available for training-only handling. A repeat graph is not a complete grade, molecular-weight, morphology or formulation identity.

Dataset identity and split grouping are separate. The supplied RDKit canonical graph retains its atom maps and repeat-boundary choice. A versioned conservative grouping alias removes atom-map labels on a copy and, for connected graphs with two degree-one wildcard ends, matching boundary bond types and no explicit stereochemistry, compares a closed three-unit supercell. Splits union both supplied identity keys and these alias keys. Possible aliases remain separate rows with their original labels, names, graphs and source evidence; this heuristic never establishes grade equivalence.

Unsupported stereochemistry, connectivity or boundary bonds fall back to a map-normalized supplied graph with explicit unresolved warnings. Different periodic lengths and stereochemical boundary cuts remain unresolved; the three-unit heuristic is not complete periodic-repeat canonicalization. Legacy rows without alias metadata produce explicit split warnings, and pre-policy frozen splits must be replaced with a newly retained split before model fitting. Existing row/split artifacts are never silently rewritten.

## Fixed benchmarks

`benchmark_material_model` takes:

```json
{
  "dataset_id":"EXACT_DATASET_REVISION_ID",
  "representation_id":"EXACT_REPRESENTATION_ID",
  "split_id":"EXACT_FROZEN_SPLIT_ID",
  "property":"retained_tensile_strength",
  "model":{"kind":"ridge","alpha":1,"seed":42},
  "alpha":0.2,
  "allow_unknown_context":false
}
```

IDs are placeholders. Mean, ridge and random-forest baselines run in the isolated materials worker. Missing/quarantined/excluded labels are masked; no property values are imputed. At least four usable training rows and held-out final-test labels are required. An insufficient-data result is retained as blocked. Dataset and representation revisions must match exactly, and the split must preserve identity/group boundaries across train, validation, calibration and test.

Unknown method/measurement context blocks affected rows unless the caller explicitly permits an external screening benchmark. Such permission retains the unknowns and warnings; it does not establish condition-matched industrial performance. Fixed configurations avoid fitting model-selection parameters against the final test. Mean/row/group-balanced errors and split-conformal diagnostics remain conditional on the declared grouping and population.

Successful `benchmark_result` records retain portable numeric JSON models, prediction artifacts, worker/code/config identities, frozen training IDs and metrics. There are no model pickles. Worker failures retain a diagnostic artifact and failed result ID for the existing job runtime.

## Simulation-to-reported-experiment residuals

`fit_material_residual_model` uses the same dataset, representation, split and model fields, replacing `property` with `high_property`, `baseline_property` and:

```json
{
  "pairing_context":{
    "required_keys":["temperature","composition"],
    "evidence_ids":["RETAINED_PAIRING_SOURCE_ID"],
    "rationale":"Explain why these exact rows refer to matching material and conditions."
  }
}
```

The high target must have reported origin and the baseline simulation origin, already normalized to the same unit. Both labels share a valid row identity and must match each requested, non-null temperature and composition/formulation key. Unknown or mismatched pairs remain omitted. Strict mode also requires method/context declarations for both labels. The worker fits `high − baseline`, adds the baseline for predictions, and retains both corrected and baseline-only metrics. Source-based experiment columns remain reported evidence. Temperature differences are residual intervals, not new absolute temperatures.

`predict_material_model` takes `{model_id,representation_id,purpose?}`. The representation must match the fitted schema/encoder/context revision. A residual additionally requires `baseline_artifact_id`, containing source-backed JSON:

```json
{
  "schema":"polyforge.material_baseline_values/0.1",
  "dataset_id":"PREDICTED_DATASET_ID",
  "property":"simulation_baseline_property",
  "rows":[
    {"row_id":"EXACT_ROW_ID","identity_key":"EXACT_REPEAT_IDENTITY_KEY","value":10.0,"unit":"MPa",
     "conditions":{"temperature":"353","composition":"neat polymer"}}
  ]
}
```

Every represented row needs the matching identity, unit and explicit conditions. Prediction outputs are retained artifacts with conditional intervals/applicability diagnostics. No operation grants application qualification, material substitution, controller writes or production release.
