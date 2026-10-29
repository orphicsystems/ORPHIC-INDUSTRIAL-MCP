# Audited material learning and the outdoor pilot

POLYFORGE implements the requested sequence as an additional source-data path: **dataset audit and reconciliation → versioned representation → fixed grouped baselines → matched simulation residuals → selected thermal/trajectory analyses**. The internal material research compiler and its 32-feature/256-row GP contract remain available for small, explicitly scoped studies. The external path uses a separately installed learner for larger fingerprints and retained embeddings.

Both paths use the same append-only ledger, artifact store, operation registry, queued jobs, computational programs and Bevy runner. They do not convert a literature table into local physical observations or a material-family name into a qualified grade.

## Configure and execute the controls

```sh
bash scripts/setup-materials.sh
source scripts/env.sh
polyforge material-lab-demo
polyforge workflow-run WORKFLOW_PLAN_ID --wait
# The same returned plan is executable through the Bevy backend client:
runner/target/debug/polyforge-runner --headless --once \
  --run-workflow WORKFLOW_PLAN_ID --wait
```

Replace `WORKFLOW_PLAN_ID` with the retained identifier returned by the command. The default material-lab program also needs the configured scientific worker and GROMACS runtime from `scripts/setup-scientific.sh`. The service must be running for workflow submission. Use the global `--db` option consistently when selecting another ledger.

The learner lives in `.workers/materials`. `POLYFORGE_MATERIALS_PYTHON` can select another prepared interpreter. Its hash-locked environment pins NumPy 2.3.5, SciPy 1.16.3, scikit-learn 1.7.2 and RDKit 2025.9.6, including transitive dependencies. The supplied wheel hashes target Linux x86_64 with CPython 3.12. Requests use bounded JSON and numeric NPY matrices; portable fitted models contain numeric JSON rather than pickles. Child processes have timeouts and bounded matrix dimensions, and their versions/code digests remain in results. These limits isolate the software dependency path; they are not a shared-user sandbox.

The material-lab program contains 11 stages and 22 task/check nodes. It audits 96 invented grade/formulation/process/ageing rows across 48 chemical identity groups, builds Morgan and prospective context features, freezes one split, compares mean/ridge/random-forest models and fits a paired residual. Density and random-walk controls exercise separate numerical analyses. A short SPC-water NPT check verifies the solver interface with a separate material/source scope. Every invented outdoor response is synthetic; water results are simulation. None establishes polymer equilibration, durability or application qualification.

## 1. Audit and reconcile the source table

Retain the original CSV as an `evidence_artifact` with its source parents and permitted uses. `import_benchmark_dataset` accepts:

```json
{
  "artifact_id": "RETAINED_CSV_ARTIFACT_ID",
  "name": "Outdoor material evidence, source revision 1",
  "source_ids": ["RETAINED_SOURCE_ID"],
  "smiles_column": "psmiles",
  "name_column": "material_name",
  "source_column": "doi",
  "family_column": "family",
  "properties": [
    {
      "name": "retained_tensile_strength",
      "column": "strength_MPa",
      "unit": "MPa",
      "origin": "reported",
      "method_column": "method_revision"
    }
  ],
  "condition_columns": {
    "temperature": {"column": "temperature_K", "unit": "K"},
    "ageing": {"column": "exposure_h", "unit": "h"}
  },
  "context_columns": {
    "grade": "supplier_grade_revision",
    "formulation": "formulation_revision",
    "process": "process_revision",
    "conditioning": "conditioning_revision"
  },
  "purpose": "research"
}
```

The field and record names above are illustrative; the mapped CSV columns must actually exist. Omit unavailable mappings. Empty cells stay unknown. Property origins are `reported`, `simulation` or `synthetic`; this import cannot register local `physical` observations. It accepts UTF-8 CSVs up to 8 MiB, 4096 rows, 128 distinct columns and 32 mapped properties. Each row retains its logical CSV position, raw structure/value strings, source-group value, normalized values and audit issues in a separate hashed JSON artifact. Stable row IDs bind the original content hash and row position.

RDKit canonicalization requires two polymer attachment points. The canonical repeat graph is an identity key for grouping; it does not establish molecular weight, sequence distribution, tacticity, additive package, morphology or complete commercial grade identity. Invalid structures remain retained and excluded from automatic representation. Optional source-backed `{name,smiles,source_id}` identity references quarantine name/structure disagreements. Duplicate property columns with identical values and missingness are quarantined when their units/origins match. Shared repeat graphs and differing values are flagged for review, rather than blindly averaged or treated as independent chemistry.

A separate, versioned grouping alias removes atom-map labels on a copy and compares a closed three-unit supercell where two degree-one wildcard ends, matching boundary bonds and absent stereochemistry make that construction unambiguous. Splits union these potential aliases with literal identity groups, preserving the supplied raw and canonical structures. This reduces leakage from repeat-boundary changes such as the supplied PET variants. It is a conservative grouping heuristic, not complete polymer canonicalization: different periodic lengths, stereochemical representations, copolymer sequences and unsupported boundaries still need explicit identity/family review. It does not proclaim that co-grouped rows represent equivalent grades.

Dataset/identity revision 0.2 retains this grouping metadata. A frozen split predating the alias policy is rejected for a new fit; create a new split explicitly. New splits over legacy rows warn when alias metadata is absent. Reimport the original table or reconcile identities to populate that metadata; existing dataset/model bytes remain retained.

`reconcile_benchmark_dataset` requires `{dataset_id,actor,reason,decisions,purpose?}`. Each decision binds a retained `row_id`, an `action` and a rationale. Supported actions are `exclude_row`, `set_identity`, `exclude_label`, `accept_label`, `set_source` and `set_family`. Identity/source/family changes and label acceptance need retained evidence. Accepting a missing value is rejected; reconciliation does not invent a measurement. A new dataset revision links the earlier revision and preserves raw inputs and review history. Earlier splits and representations stay bound to the earlier dataset.

Unknown source IDs are not filled from the archive title. DOI aliases are normalized for source grouping while their raw source strings remain retained. Reported methods and conditions remain declarations with their source ancestry; software audit does not authenticate them.

The supplied archive tables can be reproduced from the retained audit manifest:

```sh
python scripts/import-research-tables.py \
  --audit-root /workspace/research/polymer-discovery-audit-2026-10-28
# Explicitly permit numerical screening with unknown measurement context:
python scripts/import-research-tables.py \
  --audit-root /workspace/research/polymer-discovery-audit-2026-10-28 --benchmark
```

This adapter verifies the original ZIP digests, retains the exact table members and conversion receipt, then calls the same registered import/split/representation/model operations. PEMD's spreadsheet formulas are retained with their cached source values and are never recalculated or executed. The table's S/cm conductivity is normalized to S/m. OpenPoly has no per-row source/method/measurement conditions; those remain unknown. PEMD has only three DOI groups, so its source-held-out example disables validation/calibration roles rather than inventing groups or intervals. The explicit screening flag does not fill these gaps or permit application qualification. Reported residual error can be worse than the simulation baseline; model adoption requires the comparison, not merely a fitted status.

## 2. Retain an exact representation artifact

`build_material_representation` binds one dataset revision to Morgan fingerprints or selected RDKit descriptors. Prospective numeric context features can append explicitly declared temperature, composition or prescribed exposure, with units, semantic basis and `availability: "before_experiment"`. Targets cannot become context features. Missing context remains missing until train-only preprocessing.

`import_material_representation` accepts a retained numeric NPY matrix and exact row IDs, feature names and encoder metadata. It requires a revision and weight digest; supplied checkpoint bytes must match. Training-manifest and exclusion evidence can be retained, and unknown pretraining overlap remains visible. It does not download or execute model checkpoints. Matrices are bounded to 64 MiB and 4096 rows/features, with object/pickle arrays, infinity and invalid headers rejected. Imported embeddings must be finite.

Each representation retains matrix bytes/digest, ordered row IDs, feature schema, source ancestry and worker/encoder revision. Imputation and scaling use labelled training rows only. Columns entirely missing in training are dropped with retained preprocessing details. Property labels are never imputed. See [the detailed model contract](material-models-contract.md).

## 3. Freeze groups before comparing learners

`create_benchmark_split` accepts `{dataset_id,group_by,roles,seed,purpose?}`. `group_by` always includes `identity`, optionally `source` and/or `family`. Connected identities, sources and families remain together across roles. Missing declared source/family values block those grouping modes. An identity-only split does not establish source or family generalization.

```json
{
  "dataset_id": "EXACT_DATASET_REVISION_ID",
  "group_by": ["identity", "source"],
  "roles": {"train": 0.6, "validation": 0.15, "calibration": 0.1, "test": 0.15},
  "seed": 42
}
```

Every role fraction is explicit; zero disables a role. Training and test groups are mandatory. Insufficient independent groups block the requested split. The retained manifest freezes the dataset hash, role members, grouping and seed. Dataset reconciliation requires a new split; model runs cannot silently drop unrepresented holdout rows or resplit to improve reported errors.

`benchmark_material_model` compares fixed mean, ridge and random-forest configurations on the same dataset/representation/split. Training needs at least four usable labels and final test labels. Missing/quarantined/excluded labels are omitted with reasons. Unknown methods or conditions block affected rows unless `allow_unknown_context: true` explicitly requests external screening; the warnings remain retained. Such a screening benchmark does not support grade/process/ageing transfer.

Results retain row and group-balanced errors, prediction/model artifacts, train-only preprocessing and a separate group-based split-conformal calibration. If there are too few calibration groups for the requested finite-sample quantile, the interval remains unavailable. Do not select hyperparameters against the final test, count repeated ageing rows as independent preparations or interpret conditional intervals as service-life guarantees. GNN/RL adoption should follow demonstrated gains over these inexpensive baselines on the same frozen benchmark.

## 4. Fit residuals only for matching pairs

`fit_material_residual_model` binds a reported high target and a simulation baseline normalized to the same units. Each admitted row needs valid identity, both labels and explicit matching temperature and composition/formulation context. The caller retains pairing evidence and rationale. For outdoor parts, include grade/formulation revision, process, conditioning and ageing as required matching keys whenever those affect the target.

The worker fits `reported − simulation` and adds the baseline at prediction. Results retain both baseline-only and corrected held-out errors. Missing or mismatched pairs remain omitted. A residual model does not repair incompatible methods, identify a formulation or create an experimental observation. Prediction requires an explicit retained baseline manifest with matching row identities, units and conditions. See [residual replay inputs](material-models-contract.md#simulation-to-reported-experiment-residuals).

Thermal follow-up can freeze stepwise NPT decks and perform bounded local verification, inspect provisional density-temperature intersections, and estimate tracer diffusion over explicit unwrapped-trajectory windows. The [thermal contract](thermal-research.md) documents quality gates and what remains unresolved. External-production profiles prepare decks without binding a long-run scheduler. A linear density/MSD fit does not establish equilibration, force-field applicability, weather resistance or field lifetime.

## First pilot: outdoor moulded parts and seals

Start with one component/application and target, such as a closure/seal interface or an outdoor sensor enclosure. Retain the evidence at the level where the decision is made:

| Evidence | Pilot requirement |
| --- | --- |
| Identity | Supplier grade and colour/additive revision, actual formulation identity or explicit undisclosed fraction, lot and part/assembly revision |
| Process | Mould/tool/cavity, machine/recipe revision, actual versus prescribed process history, cure/post-cure where applicable and specimen preparation |
| Exposure | Conditioning, actual temperature/humidity/UV or chemical exposure, time/dose, fluid identity/concentration, stress and thermal cycling |
| Response | Method revision, units, uncertainty, censoring/non-detect limits, raw source/instrument bytes and exact tested interface/specimen |
| Independence | Group by related chemistry and source, then preserve actual preparation/lot genealogy for physical fitting and untouched confirmation |
| Decision | A frozen target and acceptance criterion scoped to the component, separate model selection and a responsible physical qualification disposition |

For UV ageing, exposure hours are not outdoor years. Tracer diffusion is not permeability, chemical compatibility or ionic conductivity. A polymer repeat graph is not an LSR A/B grade specification. Use the existing physical observation/lifecycle contracts for actual specimens, confirmation lots and release. The source benchmark operations intentionally cannot bypass those contracts.

The [blank pilot CSV](examples/outdoor-material-evidence.csv) and [import mapping](examples/outdoor-material-import.json) provide the collection schema; populate them with retained evidence and replace the record-ID placeholders before importing. A small single-chemistry pilot can have too few independent groups for an external benchmark. Keep it blocked or use the existing lot-scoped process/research path with its explicit scope; adding repeated ageing rows does not create independent chemistry groups.

The workspace projections are `GET /api/benchmark-data`, `/api/material-models` and `/api/thermal-research`. The browser operation/program workbenches, queued jobs, CLI, MCP and Bevy share these registered operations and retained IDs. Fresh execution evidence and environment limits are recorded in [verification](verification.md).
