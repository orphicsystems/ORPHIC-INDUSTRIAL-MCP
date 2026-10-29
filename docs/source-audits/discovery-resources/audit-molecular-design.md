# Molecular-design audit for POLYFORGE

**Recommendation:** implement a bounded, source-bound molecular screening interface on the existing RDKit/Morgan worker. Keep the uploaded project’s staged propose/screen/review pattern and standard structural primitives; defer its pretrained drug models, remote retrosynthesis calls and static UI runtime.

Exact uploaded archive: SHA-256 `7227a30ef0a2e36a7d6e753dae1f998b950c4f3854a49b1e69a9c26d9027963f`. **35 files, 552,397 expanded bytes; every file hash and size matches the retained inventory.** The README names GT4SD/molecular-design; no upstream commit was inferred.

## Coverage

29 files received full static semantic reads, including all 14 Python modules. Three generated-data files received complete byte/literal inspection and structural checks; three images were visually reviewed. All Python was AST-parsed without importing or running it. No archive code, browser scripts, installs, network calls, model downloads or product edits occurred. External dependencies/weights and the claimed experimental results were not audited.

The [complete JSON report](audit-molecular-design.json) includes every path, full SHA-256, review level, detailed findings, source line bounds, adoption decision and proposed interface. Structural checks are not semantic validation of every compound or corpus claim.

## Implementation order

1. Screen retained candidate/reference identities with explicit structural requirements, descriptor intervals and schema-compatible Morgan similarities. Preserve invalid, rejected and unresolved rows with reasons. Do not impose aromaticity or QED by default.
2. Select small research batches deterministically. Bind IDs, structures and scores together; preserve source/grade/formulation/context even when canonical graphs coincide.
3. Later, accept source-bound reaction graphs and summarize actual edges, cycles, depth and reactants. Missing connectivity and feasibility stay unknown; remote submission is separate.

Inputs need exact artifact/definition IDs and hashes, immutable row IDs, descriptor units, fingerprint radius/width/chirality/version, finite budgets and inherited permitted uses. Outputs retain input snapshots, schema digests, worker provenance and evidence parents. They remain research proposals with no procurement, physical execution, controller writes or qualification.

Current integration seams: `polyforge/design.py` supplies bounded source-defined candidates; `benchmark_data.py` and `material_ml.py` own audited identity/representation artifacts; the materials worker computes RDKit/Morgan features; `discovery.py` supplies explicit target and acquisition contracts. Keep `polymer_informatics.py` rheology/process evidence distinct from fragment similarity.

## Principal findings

- **MD-01 — The implemented loop targets drug-like small molecules, not polymer/process qualification.** Drug-target screening, QED and mandatory aromaticity do not define outdoor polymer, seal or moulding performance. Keep the staged research loop, replace objectives and require existing grade/process evidence. [Source: README.md:6](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/README.md:6), SHA-256 `954bb9ef3f1bb787…`.

- **MD-02 — Censored measurements and assay context are destroyed during data preparation.** The affinity parser erases inequality qualifiers and mishandles exponent notation; clipping and median aggregation discard assay context. Keep original lexical values, censoring, conditions and sources in POLYFORGE’s existing audit path. [Source: scripts/helpers/utils.py:17](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/helpers/utils.py:17), SHA-256 `90c11b17416d8ba6…`.

- **MD-03 — Generator iteration is neither bounded nor fully reproducible.** MoLeR retries/samples without a termination budget. NumPy randomness and set ordering are not controlled by its model seed. Any future adapter needs bounded attempts/time, deterministic ordering and complete seeds/hashes. [Source: scripts/moler_generate_toxsmi.py:67](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/moler_generate_toxsmi.py:67), SHA-256 `49872ac4e1442e27…`.

- **MD-04 — Linker selection can bind a score or ID to the wrong molecule.** Linker fallback sorts molecules but retains IDs/scores in original order; fewer than ten candidates can select all via [-0:]. Use keyed records and permutation/tie tests. [Source: scripts/moler_generate_toxsmi.py:225](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/moler_generate_toxsmi.py:225), SHA-256 `49872ac4e1442e27…`.

- **MD-05 — Prediction task semantics and output schemas are inconsistent.** Generation forces sigmoid for all checkpoints; optional no-predictor and remainder-one batch paths have inconsistent frames. Prediction is renamed IC50 without conversion. Freeze task/unit/output semantics explicitly. [Source: scripts/moler_generate_toxsmi.py:95](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/moler_generate_toxsmi.py:95), SHA-256 `49872ac4e1442e27…`.

- **MD-06 — Evaluation helpers can report metrics for fabricated labels and ambiguous checkpoints.** Inference invents zero labels and computes metrics against them; checkpoint selection takes the first glob match. Keep missing labels null, exact artifact identities, and existing grouped calibration/test roles. [Source: scripts/inference_dataset.py:23](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/inference_dataset.py:23), SHA-256 `09a9ff9b17cae09f…`.

- **MD-07 — Small RDKit descriptor and substructure primitives are the useful narrow seam.** Standard RDKit descriptors, directed substructure tests, Murcko scaffolds and Morgan similarity are useful. Current materials worker already provides the representation foundation; add a retained structural screen rather than a second runtime. [Source: scripts/helpers/properties.py:11](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/helpers/properties.py:11), SHA-256 `eff2bc46007b45e5…`.

- **MD-08 — Similarity and motif helpers need stronger explicit contracts.** Tanimoto cache omits radius, algebraic similarity lacks denominator guards, invalid substructure queries can crash, and libpqr is a stub. Require complete representation schemas, bounded valid inputs and explicit empty-vector semantics. [Source: scripts/helpers/utils.py:50](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/helpers/utils.py:50), SHA-256 `90c11b17416d8ba6…`.

- **MD-09 — Retrosynthesis availability and connectivity are not validated feasibility.** Route feasibility comes from a display color; disconnected reactions receive invented depths. Filename-only caching can bind stale routes to changed candidates. Adapt explicit route summaries later, with feasibility unknown. [Source: scripts/helpers/rxn_analyser.py:43](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/scripts/helpers/rxn_analyser.py:43), SHA-256 `2f777efc9eee00de…`.

- **MD-10 — Regression Transformer defaults optimize a pharmaceutical heuristic rather than requested materials targets.** RT increases all properties and hard-codes QED/aromatic objectives; its sample/output paths lack empty-run contracts. Defer the model until there are explicit materials targets and a fixed baseline comparison. [Source: config/rt_conf.json:1](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/config/rt_conf.json:1), SHA-256 `c77eb3e8bfd4ad7d…`.

- **MD-11 — The container and CI execute an external-service research demonstration, not an isolated tested library.** Container/CI run a network-dependent training/generation/RXN demonstration with mixed pinned/unpinned packages. The test script is an evaluation CLI, not unit tests. Keep archive inert and use the isolated worker registry. [Source: Dockerfile:1](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/Dockerfile:1), SHA-256 `470f519cf7ae83d3…`.

- **MD-12 — TMap assets are a precomputed visual reference and unsafe as a generic evidence renderer.** Static map contains 832 points and 831 drawn edges, not an implemented evidence-graph learner. Template has external scripts, eval and label-to-innerHTML paths; adapt only the visual concept into Bevy with validated data. [Source: assets/mac1.js:1](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/assets/mac1.js:1), SHA-256 `dccfb54589354654…`.

- **MD-13 — MIT source rights do not establish pretrained model, corpus or service rights.** MIT covers the uploaded source with notice preservation. It does not supply exact dataset/model/service rights. The iCLA concerns contributions, and no contribution is required for internal use. [Source: LICENSE:1](/workspace/research/discovery-resource-review/molecular-design/molecular-design-main/LICENSE:1), SHA-256 `69e973e62a94a1e0…`.

## Tests that matter

- Candidate/score permutations and ties cannot misbind IDs; small/empty populations have explicit outcomes.
- Mixed fingerprint schemas, malformed vectors, invalid structures and oversized matching tasks reject.
- Required/forbidden patterns respect their declared matching direction; no structural match proves performance.
- Unknown/censored labels remain unknown/censored; generated inference never receives fabricated validation metrics.
- Restricted sources reject before artifact reads or worker calls; every excluded row remains traceable.
- A future generator must beat the existing inexpensive baselines on fixed grouped data before its scores inform a material-development decision.
