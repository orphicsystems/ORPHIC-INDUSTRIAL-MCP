# Retained evidence and scientific CSV transformations

POLYFORGE retains original files separately from its relational record projection. `ArtifactStore` stores actual bytes by their raw SHA-256 digest and appends an `evidence_artifact` record describing the capture. Every transform links retained source content to its numerical parameters and output.

## Artifact contract

```python
store = ArtifactStore(ledger)  # defaults to ledger.path.parent / 'artifacts'
artifact = store.put(
    original_bytes,
    filename='original.csv',
    media_type='text/csv',
    parents=[source_record_id],  # optional, existing IDs only
    metadata={
        'permitted_uses':['research'],
        'nature':'physical',
        'capture_channel':'instrument',
        # Optional retained context such as instrument/calibration references.
    },
)
original = store.read(artifact['id'])
worker_path = store.path_for(artifact['id'])  # trusted backend workers only
```

- Maximum content size is 64 MiB per artifact. Original binary bytes, line endings and UTF-8 representation are retained unchanged.
- `filename` is a descriptive basename, never a storage path. Slashes, backslashes, control characters, empty names and dot-directory names are rejected. HTTP download handlers should encode the filename in `Content-Disposition` and serve untrusted files as attachments.
- `media_type` is a MIME type without parameters. Newline/header injection and overrides of owned storage/content fields are rejected.
- Metadata includes `sha256`, `size_bytes`, `filename`, `media_type`, schema/revision, `nature`, `capture_channel` and effective `permitted_uses`. No absolute filesystem paths are included in the record.
- New declarations require a nonempty explicit permitted-use list. Existing parent permissions are intersected, including an explicitly empty inherited list. Nothing widens ancestor rights.
- `require_use(id, use='research')` checks a declared transformation use. Reading retained content for inspection remains possible even if derived use permissions are empty. This metadata policy is not a user-authentication ACL or a legal rights determination.
- Captures can be physical, reported, simulation, prediction or synthetic, with matching instrument/manual/document/solver/model/synthetic-generator channels. A derived file can use the `transformation` capture channel while retaining its source nature.
- Blob publication is atomic and never replaces an existing digest. Concurrent captures of identical bytes share the blob while receiving distinct evidence records. Reads and trusted worker-path requests verify content identity and retained size. A missing or changed blob is rejected; the store does not silently repair it.

A digest detects byte corruption; it does not authenticate an instrument, an experiment, sample origin or a document's assertions.

## Measurement CSV import

Operation: `ingest_measurement_csv`.

```json
{
  "artifact_id":"evidence_artifact:...",
  "columns":{"value":"reading","uncertainty":"uncertainty","qualifier":"qualifier","specimen_id":"specimen"},
  "property":"mass",
  "unit":"mg",
  "method_revision":"balance-method/1",
  "context":{
    "conditions":{"temperature_c":23},
    "scope":{"lot_id":"lot:..."}
  },
  "permitted_use":"research"
}
```

Only `columns.value` is mandatory; uncertainty, qualifier and specimen columns are optional. A common `context.specimen_id` can replace the specimen column. An explicit static uncertainty can be supplied as `uncertainty`/`uncertainty_unit`. Predictions/simulations require `model_revision`; reported observations require `source_id`.

The source artifact establishes evidence nature. The request may repeat that nature but cannot change it. `channel` defaults to the artifact's channel and must match the scientific observation channel contract. A transformed source may therefore need an explicit valid observation capture channel and retained acquisition context.

The importer preserves embedded bounds such as `<0.1`, separate qualifier columns, raw cell text and source line numbers. Unsupported `ND` without an explicit bound, unknown units, nonfinite values and inconsistent qualifiers are rejected. Missing uncertainty is retained as missing, never inserted as zero. Canonical quantity conversion uses the existing scientific normalization contract, including absolute versus interval temperature handling.

A physical row without an existing specimen becomes a retained `measurement_import` row with `status: awaiting_lineage`; **no physical observation is fabricated**. A reported row without a source likewise awaits linkage. When physical lineage is provided, the importer requires a physical execution, exact specimen method/conditions and matching lot scope. Source capture/normalization alone does not establish authenticity or calibration.

Valid linked rows create ordinary `observation` records with source artifact and specimen/source references. The import receipt retains all rows, normalized observation IDs, unresolved counts, the source SHA, input snapshot and transform revision. Observation writes and the receipt share a ledger transaction.

## Curve feature derivation

Operation: `derive_curve_features`.

```json
{
  "artifact_id":"evidence_artifact:...",
  "time_column":"time",
  "value_column":"signal",
  "time_unit":"min",
  "value_unit":"g",
  "output_value_unit":"g",
  "baseline":{"mode":"constant","value":2,"unit":"g"},
  "filter":{"method":"moving_average","window":3}
}
```

Time is normalized to seconds, and signal units are explicitly converted. Temperature-valued signals require `quantity_kind: absolute_temperature` or `temperature_interval`; a constant baseline on an absolute temperature produces a temperature difference. Time coordinates must increase strictly. Irregular intervals remain irregular, and no gap is silently filled.

Supported baseline modes are `none` and `constant`. Supported filters are `none` and an odd sample-count moving average. The moving average uses truncated edge windows and is explicitly sample-based rather than time-weighted.

Outputs include initial/final values, derived and raw extrema, trapezoidal area, a time-weighted mean, units, duration and sampling-step statistics. A separately retained `curve-derived.csv` contains source line, time, raw value, baseline-corrected value and derived value. The `transform_run` receipt links original/output hashes, parameter/input snapshots, code revision and assumptions. Raw extrema remain distinct from smoothed extrema.

Trapezoidal area assumes linear interpolation between samples. Its unit is the declared signal unit multiplied by seconds. No cure conversion, DSC enthalpy, torque fraction, modulus or product qualification is inferred. Point uncertainty and uncertainty propagation are not implemented by this bounded transform; the original file remains available for a future method-specific analysis.

## Process CSV normalization

Operation: `normalize_process_csv`.

```json
{
  "artifact_id":"evidence_artifact:...",
  "work_order_id":"work_order:...",
  "columns":{
    "cycle_number":"cycle",
    "started_at":"timestamp",
    "status":"outcome",
    "actuals":{
      "pack_pressure":{"column":"pressure","unit":"bar"},
      "melt_temperature":{"column":"temperature","unit":"C"}
    }
  }
}
```

`cycle_number`, `started_at` and at least one named actual signal are required. Omit the status column to use the request's `status`, defaulting to `completed`. Timestamps must include a timezone. Positive cycle IDs must fit a signed 64-bit integer. Physical and synthetic source/work-order origins must match; channel rules are the same as direct manufacturing imports.

Empty actual-signal cells are retained as missing, not zero. Completed, rejected and interrupted outcomes are retained. Original values/units remain in the cycle and are converted by cycle analysis when compared with a compatible prescribed recipe.

The entire cycle batch and its `process_import` receipt share one ledger transaction. A late invalid timestamp, duplicate acquisition key or incompatible signal rolls back every new cycle in that batch. The original source artifact remains retained. Successful cycle records link the source artifact, source line and work order; ancestry includes machine, tool, recipe and material/assembly context.

## CSV boundaries

CSV input must be UTF-8 (a UTF-8 BOM is accepted) with distinct nonempty column names, consistent row widths and at most 100,000 data rows. Fully blank lines are explicitly listed as skipped. Parsing does not execute formulas, code, macros or instructions in the file. Operations require an explicitly permitted use, `research` by default.

All outputs remain unqualified, with synthetic outputs additionally marked `NOT_QUALIFIED_SYNTHETIC_ONLY`. Transformation receipts describe software actions, not physical manufacturing or measurement capability.
