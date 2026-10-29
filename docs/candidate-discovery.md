# Molecular candidates and scientific review

POLYFORGE now screens explicitly supplied finite molecules and compiles their selected rows into source-linked research briefs. The existing material learner supplies the isolated RDKit runtime; the core service retains plans, original bytes, results, recomputations and proposal reviews. Rust and Bevy use the same operation/workflow boundary and display the scientific outcome separately from successful execution.

```sh
source scripts/env.sh
polyforge candidate-discovery-demo
# Run the returned workflow plan through the backend:
polyforge workflow-run WORKFLOW_PLAN_ID --wait
# Or orchestrate the returned program through the Rust gateway:
runner/target/debug/polyforge-core run-program --program-id PROGRAM_ID --timeout-s 120
```

The example is a software control: twelve invented candidate rows, an explicit two-molecule reference set, three selected rows, and two separately retained proposal-review results. It names real molecular structures solely to exercise parsing and descriptor calculations. Those names, scores and synthetic citations are not additive recommendations or evidence of outdoor performance. The program has eight stages and sixteen execution/check nodes.

## Screening contract

Register a `molecular_screening_plan` with `name`, `material_definition_id`, `process`, nullable `machine_id` and `reference_state`, `component_role`, `profile` and `source_ids`. Supported roles are additive, monomer and catalyst. The profile explicitly declares Morgan fingerprint radius/bits, required and forbidden SMARTS, descriptor bounds, weighted objectives, selection budget, pair similarity cap and whether novelty to a supplied reference is required. Known scope contradictions across retained sources are rejected; unknown conditions remain null.

`screen_molecular_candidates` accepts `plan_id`, `candidate_artifact_id`, nullable `reference_artifact_id` and optional `purpose`. Each original UTF-8 JSON artifact has exactly:

```json
{
  "schema": "polyforge.molecular_candidate_rows/0.1",
  "plan_id": "molecular_screening_plan:...",
  "plan_hash": "<exact retained plan hash>",
  "material_definition_id": "material_definition:...",
  "role": "candidates",
  "origin": "reported",
  "producer": {"name": "Named source", "revision": null, "model_artifact_id": null},
  "rows": [{"row_id": "candidate_1", "smiles": "CCO"}]
}
```

The reference artifact uses `role: reference` and binds the same plan and definition. Producer model identity is metadata; it does not load or execute model bytes. Permitted use is checked before reading input bytes. Duplicate JSON keys, nonfinite numbers and oversized documents are rejected.

The host accepts 1–256 candidate rows and 1–256 rows in a supplied reference artifact. A null `reference_artifact_id` supplies zero reference rows to the worker; an empty uploaded reference file is rejected. A document is at most 2 MiB. Each row has a unique ASCII label of at most 64 characters and SMILES of at most 4,096 characters or null. Supported chemistry is a connected, finite plain-SMILES graph with at most 256 atoms and no dummy/query atoms. CXSMILES extensions, repeat-unit graphs, disconnected mixtures and missing/invalid structures remain visible with explicit outcomes. Extended stereo or polymer-group information is never silently collapsed into ordinary SMILES. Unsupported reference chemistry rejects the reference instead of silently changing its denominator. No implicit desalting, capping or polymer-grade identity is inferred.

Canonical identity removes atom-map labels and preserves stereochemistry, isotopes and charge. Descriptor and fingerprint calculations use the canonical graph, so alternative atom orderings do not create tiny descriptor differences. Original spelling and row order remain retained. Canonical duplicates select the smallest row label as representative. The profile supports at most eight constraints or objectives per list, 256–4,096 fingerprint bits in multiples of eight, radius 0–3, and at most 32 selected molecules.

| Quantity | Unit |
| --- | --- |
| `MolWt` | g/mol |
| `MolLogP` | 1 |
| `TPSA` | angstrom², serialized `angstrom^2` |
| Donors, acceptors, rotatable bonds, rings | count |
| `FractionCSP3` | fraction |

Target desirability is `max(0, 1 - abs(value-target)/tolerance)`. Minimize/maximize objectives use the explicit lower/upper interval and clip to [0,1]. Nonnegative weights normalize by their positive sum without shifting their values. Candidates sort by descending weighted score, canonical structure and row label. Selection deduplicates structures and applies the declared pair-similarity cap greedily; it does not claim global optimization.

Metrics retain their denominators: parsed validity over submitted rows; unique canonical structures over supported rows; novelty over unique supported structures relative to the exact supplied references; nearest-reference similarity over supported rows; internal diversity over all ordered supported pairs including diagonal and duplicate rows. Fingerprints include chirality. Without references, novelty and nearest-reference values are null. These are explicit MOSES-inspired diagnostics, not a reproduced MOSES drug benchmark or estimates of polymer processability, toxicity, compatibility or synthesis feasibility.

The result retains original input identities/hashes, the worker request and response as separate artifacts, plus diagnostics when emitted, all row outcomes, metrics, scope and exact worker/module/version identities. `verify_molecular_screening` recomputes from original inputs using the same bounded worker and compares computation and identity. Changed bytes, contradictory bindings and forged result/response pairs fail replay. Verification establishes computational agreement, not source authenticity or empirical validity.

## Research brief and review contract

`compile_discovery_brief` binds an existing `research_question`, `hypothesis`, exact screening and selected **local row labels**. It requires seven named sections: hypothesis, mechanism, comparison, novelty, test plan, expected outcomes and limitations. Each section retains text or null and its cited claim IDs. Uncited sections are review gaps except for limitations and test plan. Claim spans are rechecked against exact source Unicode text, hashes and scope. Relations retain direction and one of `supports`, `challenges` or `contextual`; a citation link is not automatically treated as scientific support.

Proposed tests bind a frozen requirement revision and criterion index, operation, method revision, unit, conditions, controls, rival hypothesis and falsifier. Unknown method conditions and unavailable operations remain explicit gaps. The review checks every required criterion for planned coverage. It neither runs the test nor establishes laboratory capability or accreditation scope.

`review_discovery_brief` accepts `brief_id`, `screening_verification_id` and optional `purpose`. It revalidates original brief inputs and citations, checks the exact verification binding and recomputes the screening once without adding another intermediate record. Missing sections, uncited interpretations, unknown citation scope, challenging/conflicting evidence, missing controls/conditions/rivals/falsifiers or uncovered criteria produce `incomplete`. A complete declaration produces `ready_for_scientific_review`. Both retain `scientific_truth_assessed: false`, `novelty_assessed: false` and `qualification: NOT_QUALIFIED`.

The fixture's incomplete branch retains a missing mechanism, a directed challenge and four missing test details. Its complete branch has declared coverage and controls; human scientific assessment remains necessary. Neither branch creates physical observations or enables compounding procurement, production, external messages, machine writes or motion.

## Firm pilot and integration boundaries

Use this layer to document candidate monomers/additives and competing hypotheses for a specific matrix/grade/formulation, then plan discriminating formulation, rheology and ageing tests. The existing grouped material benchmarks, residual models, LAMMPS/process screens, external-lab intake and production gates remain the route to evidence about outdoor moulded parts and seals. A molecular similarity score does not substitute for those measurements.

No upstream generator, drug model, literature agent or skill pack is installed. Their selected concepts are independently implemented using the existing dependency set. Original model-generated candidates can enter as explicitly identified prediction artifacts. Additional generation runtimes should first meet isolated execution, identity, licensing, frozen benchmark and failure-budget contracts.

HTTP exposes `GET /api/molecular-screening`, `GET /api/discovery-review` and idempotent `POST /api/candidate-discovery/demo` with optional `audit_artifact_ids` (at most sixteen retained research-readable artifacts). Preparation compiles the program without running it. Existing HTTP jobs, MCP tools, CLI workflows, browser inspectors and Rust/Bevy orchestration expose all four registered operations. Whole-run exports include every output/check and original artifact ancestry.

See [the five-project assessment](discovery-resource-assessment.md) for source coverage and adoption decisions, and [verification](verification.md) for executed checks and their limits.
