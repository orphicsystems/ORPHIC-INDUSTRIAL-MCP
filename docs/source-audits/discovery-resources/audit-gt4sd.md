# GT4SD audit for POLYFORGE material discovery

**Recommendation:** adopt the typed capability/target-scoring concepts as small original additions to the existing discovery compiler and isolated materials worker. Keep the current evidence ledger, fixed grouped benchmarks, process constraints and Bevy projection. Do not install the full GT4SD framework or execute its remote model artifacts for this increment.

This report concerns the exact supplied `gt4sd-core-main.zip`, SHA-256 `28d118a1bad2a50e54caeed217f4298062eec647318146593a69fc81a0581f6f`, upload `sediment://file_00000000c32c81f582f9996f2b86e2c7`. No Git commit is inferred from the ZIP name.

All **393 uploaded files** (**15,622,083 bytes; 72,082 text lines**) were read, rehashed against the supplied archive inventory and structurally reviewed. The JSON report accounts for every file, parser status, symbols/imports, relevant boundary markers, license paths and review level. **284 of 285 Python files** parsed; one example has a syntax error (GT14). Eleven notebooks were parsed as JSON and code-cell syntax was checked without running cells. Seven CSVs, six JSON files and one TOML file were parsed. Four PNG headers/dimensions, one JPEG binary and one serialized pickle fixture were inspected structurally; pickle opcodes were disassembled without deserialization.

Selected semantic review with exact citations covers **28 files**. Structural completeness is not a claim of full manual correctness review of every line or model. Source examples, CI definitions and notebook outputs are not fresh passing execution evidence. No upstream imports, installation hooks, tests, generators, model loads, network requests or app modifications were performed. Only independent standard-library arithmetic witnesses were evaluated.

The most relevant fit is a transparent, bounded candidate-screening layer for already defined thermoplastic or silicone formulations. GT4SD provides useful interface conventions, but its shipped PolymerBlocks generator is untargeted small-molecule generation; AdvancedManufacturing is a catalyst-energy latent optimizer. Neither establishes mouldability, outdoor ageing, seal performance or qualified substitute grades.

## GT01: A typed capability registry is useful; importing the entire registry is not

GT4SD identifies applications by algorithm type, domain, algorithm name and application; configuration carries a version and schema. Duplicate application registrations are rejected. However the registry is populated by eagerly importing many model families, and listing available versions can access S3 and the local cache.

POLYFORGE benefits from explicit discoverable generation/scoring capabilities, but a capability list should not provision models, import unrelated runtimes or imply that every listed method is executable.

Use a small static allowlist over existing operations/workers, with operation revision, accepted material family/representation, objective schema, artifact requirements, capability status and limits. Preserve unavailable/unconfigured separately from ready. Bind exact artifact digests in each run, not just an arbitrary version label.

Source citations:

- `src/gt4sd/algorithms/registry.py:59–123`; SHA-256 `cfc7749ccc9fc428f37b4bdd09b701895508b366172bc3eb66bfe432c96c912f`.
- `src/gt4sd/algorithms/registry.py:283–386`; SHA-256 `cfc7749ccc9fc428f37b4bdd09b701895508b366172bc3eb66bfe432c96c912f`.
- `src/gt4sd/algorithms/__init__.py:24–77`; SHA-256 `f4ac88de15ae1699103f8445977ba288cbb12355ee55322b9bb5b252f0c158bc`.
- `src/gt4sd/algorithms/core.py:510–530`; SHA-256 `d0ab520dfe8059f6ff26c092e7fb58a697c5773ce57af56474716a09d2a52e0b`.

## GT02: PolymerBlocks and AdvancedManufacturing do not provide moulded-formulation discovery

PolymerBlocks explicitly ignores its target, samples an untargeted PaccMann VAE and returns RDKit-parseable small-molecule SMILES resembling monomers/catalysts. The exposed AdvancedManufacturing generator optimizes a catalyst binding-energy predictor in latent coordinates bounded to -100..100 and validates resulting SMILES.

These capabilities do not determine supplier grade, additive/filler mass balance, cure chemistry, UV ageing, rheology or Engel/Bekum processing windows. A syntactically valid molecule is not a qualified outdoor moulding compound.

Use the generator/configuration/output separation as an architectural idea. Begin with explicit, existing material/formulation candidates and bounded composition/process variants in the current discovery compiler. Keep de novo monomer/catalyst generation a separately benchmarked research capability, not the first pilot.

Source citations:

- `src/gt4sd/algorithms/generation/polymer_blocks/core.py:46–101`; SHA-256 `ef0728f9aa73f7095e99c52cebb6abfe1ce14f7c3d02118f4b739f2df36d5021`.
- `src/gt4sd/algorithms/generation/polymer_blocks/core.py:104–148`; SHA-256 `ef0728f9aa73f7095e99c52cebb6abfe1ce14f7c3d02118f4b739f2df36d5021`.
- `src/gt4sd/algorithms/controlled_sampling/advanced_manufacturing/implementation/nccr/core.py:184–260`; SHA-256 `b7ab9ad0bd82524fe2bf3564ece7541ad5ca1c3a7d2f3546d5490fbbde1c29a5`.

## GT03: CombinedScorer alters declared weights and silently truncates mismatched lists

CombinedScorer adds min(weights) to every weight before normalizing, then pairs scorers and weights with zip. Positive declared weights [1,3] become [1/3,2/3] instead of [1/4,3/4]. All-zero weights divide by zero; no local check enforces finite nonnegative weights or exact scorer/weight cardinality.

Direct reuse could silently change the intended balance between cost, impact strength, thermal response and processability. A shortened weight list could omit an objective entirely.

Implement original normalization by positive finite sum with exact objective identities/cardinality and bounded finite nonnegative weights; require at least one positive weight. Keep hard constraints outside the compensating weighted score. Test ratios, zero weights, mismatches, nonfinite values and ordering explicitly.

Source citations:

- `src/gt4sd/properties/scores/core.py:150–192`; SHA-256 `4d7c225993cc01335703f8255507863c61a05fe57a822e789aace08eb87bf041`.

## GT04: Advanced-manufacturing objective ignores weights and its maximize direction

Objective stores weights but evaluate sums raw absolute errors without using them. When minimize=False it negates a local score variable and still returns unchanged total_score. A custom score is assigned inside the property loop and only the final assignment enters the total.

A copied optimizer could rank candidates against a different objective than the retained request and would not honor the requested maximize direction. Summing heterogeneous raw property units is also unsuitable for materials selection.

Preserve an explicit ordered objective manifest, per-target unit/tolerance/scaling, direction and raw/component/aggregate scores. Test that changing each weight/direction changes known rankings as intended and that all custom or process terms are accounted for. Keep the existing bounded learner/GP paths rather than importing this sampler.

Source citations:

- `src/gt4sd/algorithms/controlled_sampling/advanced_manufacturing/implementation/core.py:179–196`; SHA-256 `c9c8532cec1ad0d72fb71e40268a006318ecc032ac9592c8b29efebae3538f31`.
- `src/gt4sd/algorithms/controlled_sampling/advanced_manufacturing/implementation/core.py:233–274`; SHA-256 `c9c8532cec1ad0d72fb71e40268a006318ecc032ac9592c8b29efebae3538f31`.
- `src/gt4sd/algorithms/controlled_sampling/advanced_manufacturing/implementation/core.py:443–478`; SHA-256 `c9c8532cec1ad0d72fb71e40268a006318ecc032ac9592c8b29efebae3538f31`.

## GT05: Target parsing mutates caller input and one scoring list drops invalid rows

get_target_parameters aliases an input dictionary and removes each weight with parameters.pop. GuacaMol generate_batch invokes this parser for every batch, so reusing the same dictionary can lose the originally requested weights after the first call. TargetValueScorer.score_list filters invalid/empty SMILES and returns only remaining scores without source row IDs.

Mutable requests compromise reproducible candidate scoring; silently shortened output can misalign scores with candidates if callers assume positional correspondence.

Validate and copy typed requests without mutation, retain original request bytes/digest and return exactly one row per candidate with identity, score or structured refusal. Invalid chemistry should remain visible and ineligible. Add immutable-request and mixed-validity row-alignment tests.

Source citations:

- `src/gt4sd/properties/utils.py:163–191`; SHA-256 `d7bc370d622a2b881e3c14cd62288c0a2bc0c465007ece124953eb4a1e453a19`.
- `src/gt4sd/algorithms/conditional_generation/guacamol/implementation/__init__.py:115–129`; SHA-256 `a185b3e31fee799cd67af8f8fcca74d0cb21949f7cb4857cd9c614133cedbc32`.
- `src/gt4sd/properties/scores/core.py:134–147`; SHA-256 `4d7c225993cc01335703f8255507863c61a05fe57a822e789aace08eb87bf041`.

## GT06: A raw target distance is neither unit-aware utility nor calibrated confidence

PropertyPredictorScorer applies exp(-beta * (prediction-target)^2) through DistanceScorer with fixed default beta=1e-8. The property interface returns float/int; it does not carry measurement method, conditioning/ageing context, uncertainty or physical evidence state. Many available properties are small-molecule/drug descriptors or external oracles.

The same physical deviation expressed in different units receives different scores. A value close to 1 is not a probability of meeting an outdoor-service requirement. Drug-likeness, small-molecule solubility and molecular similarity are not validated surrogates for polymer UV stability, seal performance or processability.

Use declared objective units and positive scales/tolerances, retain raw prediction and uncertainty separately, and keep missing context unresolved. Reuse existing RDKit descriptors as descriptors only. Material-property models must bind exact training dataset/split, condition applicability and held-out diagnostics in the existing worker.

Source citations:

- `src/gt4sd/properties/scorer.py:37–67`; SHA-256 `829b825e90d5df6e19cfb877788848beaae4052d58dd886d16c61df5073de7ff`.
- `src/gt4sd/properties/scores/core.py:78–108`; SHA-256 `4d7c225993cc01335703f8255507863c61a05fe57a822e789aace08eb87bf041`.
- `src/gt4sd/properties/core.py:29–58`; SHA-256 `6f791a301b2e5f40f860c81266ef816fca8c5afa1d479174ce4ef16bafe573ce`.
- `src/gt4sd/properties/molecules/__init__.py:85–130`; SHA-256 `27ce0a6414a83c56e6932b952bda75cb14f5271ab3b020b654443834adaf7191`.

## GT07: Batch-level timeout and raw-string uniqueness are insufficient worker guarantees

GeneratorAlgorithm checks elapsed time only before self.generate(), deduplicates hashable items by the original item value, and can return fewer than requested results after logging. PolymerBlocks.sample contains its own while loop until at least one valid molecule appears. The outer deadline cannot interrupt a blocked inner generator or cover model-loading construction.

A candidate worker needs an externally enforced deadline and a structured partial/failed outcome. Equivalent SMILES strings can otherwise consume multiple candidate slots, while raw string equality does not resolve grade/formulation or periodic-polymer identity.

Keep POLYFORGE isolated subprocess time/output/count budgets; require positive bounded sample counts and finite iteration limits. Canonicalize molecule graphs with the existing RDKit worker, retain submitted representations and identity limitations, and deduplicate formulations by exact defined component/process identity. Report requested/generated/valid/unique/rejected counts and stop reason.

Source citations:

- `src/gt4sd/algorithms/core.py:94–116`; SHA-256 `d0ab520dfe8059f6ff26c092e7fb58a697c5773ce57af56474716a09d2a52e0b`.
- `src/gt4sd/algorithms/core.py:144–163`; SHA-256 `d0ab520dfe8059f6ff26c092e7fb58a697c5773ce57af56474716a09d2a52e0b`.
- `src/gt4sd/algorithms/core.py:189–269`; SHA-256 `d0ab520dfe8059f6ff26c092e7fb58a697c5773ce57af56474716a09d2a52e0b`.
- `src/gt4sd/algorithms/generation/polymer_blocks/implementation.py:134–149`; SHA-256 `d15c085988d797408c48b4d29681eb4a22381afb8411bf7bd37c68b71a60d311`.

## GT08: Copolymer and SELFIES validators are explicitly weaker than chemistry validation

validate_copolymer has a TODO for actual validation and only removes duplicate strings. validate_selfies marks entries valid when they are not -1. SMILES validation uses RDKit parsing, but no formulation accounting, polymer attachment-point semantics or manufacturing checks are present in these functions.

The common validity flag cannot establish polymer topology, repeat-unit identity, a synthesizable formulation, or injection/blow/LSR compatibility. This is a specific source limitation rather than evidence that all GT4SD generators are invalid.

Retain POLYFORGE family-specific material definitions and RDKit attachment-point checks. Separate representation parsing, identity resolution, compositional feasibility, model applicability and process/qualification checks. Refuse unsupported polymer syntax rather than upgrading it to valid chemistry.

Source citations:

- `src/gt4sd/domains/materials/__init__.py:53–136`; SHA-256 `45ec321b8e06d5d8f4558dd34a40117425644c624b45eddb572e4c0c86a17203`.

## GT09: Regression Transformer screening uses the same model to judge its own candidates

Conditional generation runs the model to create sequences and then runs the same model to predict their properties; only predictions within tolerance are retained. Tolerance is a percentage of training property range. Missing range metadata defaults to [0,1], absent per-property tolerance defaults to 20%, and extra tolerance keys are logged and ignored.

This is model-consistency filtering, not independent confirmation. Default ranges or ignored target fields would obscure unknown units/conditions in a materials research request. It cannot establish future UV/chemical ageing behavior or procurement readiness.

Use explicit immutable target bounds/units/conditions with no silent fallbacks. If a generative model is later added, retain the generator and screening model identities, benchmark against fixed grouped baselines, label self-scoring as such, and require independent simulation/lab evidence through existing qualification paths.

Source citations:

- `src/gt4sd/algorithms/conditional_generation/regression_transformer/core.py:200–208`; SHA-256 `bd8a6e7fed595d3bd6d12b542af10a4c4649cf6137bd6cf6ceb45d792107192c`.
- `src/gt4sd/algorithms/conditional_generation/regression_transformer/implementation.py:137–204`; SHA-256 `e7de29e39c971676eff2dd9be45243e2e47ae8464cbf3a843fe319ef4e21a593`.
- `src/gt4sd/algorithms/conditional_generation/regression_transformer/implementation.py:472–562`; SHA-256 `e7de29e39c971676eff2dd9be45243e2e47ae8464cbf3a843fe319ef4e21a593`.

## GT10: Version paths and cached files do not bind exact model bytes

ensure_artifacts synchronizes all objects below a version-labelled prefix, with a local-cache fallback. sync_folder skips existing files by path existence and does not verify an expected artifact digest in this path. PolymerBlocks subsequently loads smiles_language.pkl and weights.pt using a language loader and torch.load; the uploaded source is not those pretrained model artifacts.

Installing or importing the full model workflow would introduce network/cache state and serialized model execution outside POLYFORGE's existing artifact boundary. A version string cannot establish model identity, license, training provenance or unchanged bytes.

Do not auto-fetch or deserialize upstream checkpoints. Future adapters should require an explicitly retained immutable model manifest with hashes, formats, source/license/permitted-use evidence, environment identity and bounded worker invocation. Prefer safe data-only formats where feasible; imported embeddings must keep current NPY/non-object checks.

Source citations:

- `src/gt4sd/algorithms/core.py:758–790`; SHA-256 `d0ab520dfe8059f6ff26c092e7fb58a697c5773ce57af56474716a09d2a52e0b`.
- `src/gt4sd/s3.py:126–159`; SHA-256 `5df8384660bdf60f2067c5b15ac7a7676805c4248005f22d3f3d71edb99978a1`.
- `src/gt4sd/algorithms/generation/polymer_blocks/implementation.py:65–105`; SHA-256 `d15c085988d797408c48b4d29681eb4a22381afb8411bf7bd37c68b71a60d311`.

## GT11: The framework would substantially expand and age the current worker environment

setup.cfg includes TensorFlow, Keras, Torch, TorchDrug, Pymatgen, PyTDC, multiple generator toolkits and transformers<4.26.0 as base dependencies. cpu_requirements constrains Torch to <=1.12.1 and related packages; README advertises Python 3.7 through 3.10. These are not the current POLYFORGE Python 3.12/RDKit/scikit-learn worker pins.

Wholesale integration is not a compatible small dependency addition. Merely importing the eager algorithm/property registries may load unrelated libraries, and source CI definitions are not evidence of compatibility with the current cloud environment.

Do not install GT4SD into the existing worker or add a replacement AI framework. Independently implement the narrow registry/scoring/request methods with existing dependencies. If a trained model later demonstrates value on the fixed pilot benchmark, isolate its separately pinned runtime and test the installed adapter seam.

Source citations:

- `setup.cfg:16–75`; SHA-256 `01ab2b631c1100f19a4507b7474af3483697653e3071647f9d6c982c18019d6c`.
- `cpu_requirements.txt:1–11`; SHA-256 `72f7b06ac3e591e5eb9565a2d7a7c7b4c6b68fb512c64be3e02c59f821cec35b`.
- `README.md:27–34`; SHA-256 `2600efd691a0d758cc93c308e40e8e02cf5b8cee50b446abc28d75129a9bd71a`.
- `src/gt4sd/algorithms/__init__.py:24–77`; SHA-256 `f4ac88de15ae1699103f8445977ba288cbb12355ee55322b9bb5b252f0c158bc`.

## GT12: Source and model permissions are separate

The root source license is MIT and requires copyright/license notice retention for copies or substantial portions. The embedded reinvent_core has its own Apache-2.0 LICENSE and attribution to MolecularAI Reinvent. README explicitly directs individual model usage to each model's original license.

Root MIT does not establish rights for model weights, remote datasets, API services or every underlying package. Optional commercial or authenticated oracles also have distinct access and use conditions.

Record exact source/archive/file hashes and attribution for the adopted concepts. Preserve notices for any later copied code and review each actual model/data artifact's declared permitted uses. This increment needs no remote models or external services.

Source citations:

- `LICENSE:1–21`; SHA-256 `5e27a4676c1d0962f5365e875e80cc5ce9e594c4b76c4db1b22cec7c96128e28`.
- `README.md:382–385`; SHA-256 `2600efd691a0d758cc93c308e40e8e02cf5b8cee50b446abc28d75129a9bd71a`.
- `src/gt4sd/algorithms/conditional_generation/reinvent/reinvent_core/LICENSE:1–10`; SHA-256 `dfd308dd6ed803bccccc7b1b65706dc87f4df6a1458ca70a6961b88fec63b6e6`.
- `src/gt4sd/algorithms/conditional_generation/reinvent/reinvent_core/README.md:24–30`; SHA-256 `6cbd82775738ce74a786caa9c6ff41879e45e45a69447f3a5e49510db61e43c9`.

## GT13: Existing tests are useful interface examples, not qualification for the firm pilot

The selected polymer and catalyst generation tests mainly exercise registry metadata, available versions and five returned items. Registry tests check typed values and duplicate registration. Scorer tests mostly compare a target-equal score with 1.0 using atol=1e-2. The tests and workflow were read, not executed; no current runtime pass claim is made.

These tests do not verify unequal weight semantics, objective direction, immutable request replay, unit-invariant scoring, external deadlines or material/process/ageing applicability for the firm. Existing source test breadth cannot substitute for those specific acceptance tests.

Add focused POLYFORGE tests with known rankings, weight ratios, direction reversals, exact row alignment, unchanged input hashes, missing/invalid values, process hard-gate failures and deterministic replay. Reuse fixed group-aware baseline evaluation before any GNN/RL/transformer adoption.

Source citations:

- `src/gt4sd/algorithms/generation/tests/test_polymer_blocks.py:83–126`; SHA-256 `104e5a4bfaeeb3962e66429187242b39f256adc24bc89f65b8bb7fd1aab6e794`.
- `src/gt4sd/algorithms/controlled_sampling/tests/test_advanced_manufacturing.py:93–142`; SHA-256 `b50aeb9aad67a742fd6d5a3cf70a88e864cb6cb7ec121f6113d93589b99ed1d4`.
- `src/gt4sd/algorithms/tests/test_registry.py:59–76`; SHA-256 `2ae7e8a53a14254894caa7c87beb48596ec056481cf01d8e7d17421e11d0a3fd`.
- `src/gt4sd/algorithms/tests/test_registry.py:130–134`; SHA-256 `2ae7e8a53a14254894caa7c87beb48596ec056481cf01d8e7d17421e11d0a3fd`.
- `src/gt4sd/properties/tests/test_properties_scorer.py:94–107`; SHA-256 `4e60240ccae6b922dfb52fb9733fd55e0607113e8bfd5b101e3064601783af26`.

## GT14: One example Python file fails static syntax parsing

All 285 .py files were parsed without import or execution. 284 parsed successfully; examples/granular/ae_mlp_example/example_test_ae_and_mlp.py defines create_z0(model_combiner, datasets, batch_size=500, pickel_z0), placing a required argument after a defaulted argument at line 12.

This particular example is not runnable as written. It is not evidence that the independently parsed package source or all GT4SD tests fail.

Do not copy the example as a workflow. The defect is retained in per-file parse status; no upstream repair or runtime work is necessary for the narrow POLYFORGE adoption.

Source citations:

- `examples/granular/ae_mlp_example/example_test_ae_and_mlp.py:1–20`; SHA-256 `7d89c19b610cf3fc24ea775ad167191e45fe26d409f50f471a90ec9508d91541`.

## Concrete implementation order

1. **Original deterministic candidate/objective manifest.** Extend current discovery/learning records with explicit candidate identities, source/model/representation revisions, declared property/method/condition/unit targets, bounds/scales/direction/weights, applicability and unresolved inputs. Do not accept executable property callbacks or dynamic module names.
2. **Reuse isolated RDKit/scikit-learn worker.** Use existing canonicalize/represent/predict operations. Preserve one output row per input identity and actual version/artifact hashes. A descriptor, prediction, candidate score and physical observation remain separate evidence classes.
3. **Transparent bounded screening.** Require finite compatible-unit objectives and exact aligned identities; normalize weights by positive sum, retain all component scores, make missing targets ineligible and preserve rejection reasons. Deterministic tie-breaks and Pareto/comparative output should accompany any aggregate.
4. **Runnable formulation/process candidates.** Use explicit existing grade/formulation revisions or declared bounded variants. Enforce composition basis/closure, family chemistry constraints, machine shot/tonnage/temperature limits, blow-melt suitability and LSR functional-group/cure context via existing domain checks; unknown conditions remain blockers. Do not let high soft scores compensate for these hard limits.
5. **Evidence before generative complexity.** Evaluate fixed grouped mean/ridge/random-forest and current GP baselines on grade/formulation/process/ageing evidence. Add generative RT/VAE/RL only after selected artifacts, actual model license, training-overlap review and independent held-out improvement exist. Their proposals remain experimental and cannot release procurement or actuate equipment.

The existing owners are `polyforge/discovery.py`, `polyforge/discovery_models.py`, `polyforge/learning.py` and `workers/materials/polyforge_materials_worker.py`. Their current contracts already distinguish evidence from predictions and support retained representations and fixed grouped learner comparisons. Extend them instead of importing a second discovery framework.

The companion `audit-gt4sd.json` contains exact per-file hashes/review levels, parser details, complete findings and independent arithmetic witnesses. No source code was copied and no new runtime or model dependency was introduced by this audit.
