# SciAgentsDiscovery: source audit and POLYFORGE adaptation

The uploaded project is useful for organizing hypothesis generation and critique. Its graph paths and multi-agent conversations do not supply validated material properties or machine-compatible formulations. Adapt the proposal/review pattern within the existing POLYFORGE ledger and workflow services; defer the upstream runtime and external model calls.

Archive: `d6505750f43149f13221c9914c301f955ddecb4f5c45199ab563ae1d3b52907a` (33,142 bytes;12 files). This audit checked the exact local uploaded archive and all member hashes. No public checkout was substituted.

## Review coverage

All10 text/source/notebook files were read completely, including every prompt and notebook cell. Six Python files parsed as AST and two notebooks parsed as JSON. The2 cached bytecode files were read in full, hashed, and inspected through headers/printable strings; their code was not loaded or semantically validated. No upstream code or cells ran, no package was imported, and no network, installation or application edit occurred.

| File | SHA-256 | Coverage |
|---|---|---|
| `SciAgentsDiscovery-main/LICENSE.txt` | `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4` | complete_text_semantic_review |
| `SciAgentsDiscovery-main/Notebooks/SciAgents_ScienceDiscovery_GraphReasoning_automated.ipynb` | `cd9cb072bb5f34cd9f07a063e8e910e20b2564288d98e1ef20b89120fe420772` | complete_notebook_semantic_review |
| `SciAgentsDiscovery-main/Notebooks/SciAgents_ScienceDiscovery_GraphReasoning_non-automated.ipynb` | `bda37ae1eb44c3031c87839759f18c6d482e095b4944724c2a426347f8c771b5` | complete_notebook_semantic_review |
| `SciAgentsDiscovery-main/README.md` | `f31fb9e8ff70581d84eab658de9491acc91ea9ce5fdbfa92cc4c49025925c149` | complete_text_semantic_review |
| `SciAgentsDiscovery-main/ScienceDiscovery/__init__.py` | `72d56a19ef45b57155ce4c6197bd51936845e7cec17572f290c0d0cd3339ef23` | complete_source_semantic_review |
| `SciAgentsDiscovery-main/ScienceDiscovery/__pycache__/__init__.cpython-310.pyc` | `2654d50c4a8ddd32b7d18c80e01a9fde0e8defba7de9cd2f64dbbb6b25331c2d` | binary_bytes_hash_header_printable_string_inspection |
| `SciAgentsDiscovery-main/ScienceDiscovery/__pycache__/utils.cpython-310.pyc` | `a9504fd72c25ae8f4c9dad6422def9d4c517cb74dd06b6a878aeeab0af04f5ac` | binary_bytes_hash_header_printable_string_inspection |
| `SciAgentsDiscovery-main/ScienceDiscovery/agents.py` | `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21` | complete_source_semantic_review |
| `SciAgentsDiscovery-main/ScienceDiscovery/graph.py` | `10424e3ce87a1270417221fe4b5b7d2f57e3c9b12fb3f62de775eb516536d3f4` | complete_source_semantic_review |
| `SciAgentsDiscovery-main/ScienceDiscovery/llm_config.py` | `db2010f9fd2775e74b5f4782c3fca4ae005f145155a19814136b41bda2b012f2` | complete_source_semantic_review |
| `SciAgentsDiscovery-main/ScienceDiscovery/utils.py` | `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961` | complete_source_semantic_review |
| `SciAgentsDiscovery-main/setup.py` | `0810267d0f083134bd30a3d528e5782b7ea58a286c25fe191b408c457273abac` | complete_source_semantic_review |

## Findings

### SCI-001 — Generated quantitative proposals are not property evidence (high)

Scientist and expansion prompts request numerical properties, mechanisms, comparisons and novelty, while the only output handling parses general JSON or prints text. There is no property/unit/condition/uncertainty contract or per-assertion source binding in this archive.

POLYFORGE consequence: A plausible generated material property could be mistaken for a measured or validated prediction when fed into candidate ranking or procurement gates.

Action: Retain proposal sections as attributed hypothesis text. Require separate source-bound property records for numeric targets or evidence; preserve unknowns and conflicts. Never infer qualification or confidence from prose detail.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:87–123`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Requested seven proposal aspects and quantitative output.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:353–381`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Quantitative JSON requested by prompt only.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:392–409`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. General parsing and formatting, not scientific schema validation.

### SCI-002 — Graph path text loses a defensible relationship contract (high)

The loader selects a giant component and explicitly constructs nx.Graph(G). If the source graph has directed or parallel relations this coercion does not retain their full semantics. Path generation returns formatted node/edge text; this package binds no source IDs, citation spans or immutable graph/embedding versions to each traversed relationship. External graph content and GraphReasoning implementation are absent.

POLYFORGE consequence: Concept proximity or an undirected path cannot establish causal material/process applicability, chemical compatibility or the direction of a supporting claim.

Action: Adapt the graph idea to retained directed typed relations with exact evidence IDs/hashes and support/conflict/unknown labels. Preserve ordered edge IDs in paths and reject unknown or disconnected paths. Do not import the external graph as validated materials evidence.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/graph.py:4–20`; SHA-256 `10424e3ce87a1270417221fe4b5b7d2f57e3c9b12fb3f62de775eb516536d3f4`. Unversioned external asset names, graph coercion and fallback.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:224–229`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Returns display path rather than a typed evidence contract.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:361–371`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Registered tool returns only the path string.

### SCI-003 — The uploaded package is not an isolated or reproducible offline worker (high)

Package import pulls utils and agents; agents pull graph and model configuration. Graph import calls Hugging Face from_pretrained and tries to read graph and embedding assets not supplied in the ZIP. README separately requires GraphReasoning and provider APIs. The install list is unpinned apart from two lower bounds, omits GraphReasoning, and source uses wildcard imports for external behavior.

POLYFORGE consequence: Vendoring or importing the package into the service would add heavyweight external dependencies and possible network/model loading before an explicit job. No environment, model, graph or request identity is sealed.

Action: Implement the useful workflow within existing POLYFORGE records/jobs. Defer upstream runtime, dependency installation and model/API use. Any later external worker must pin code/model/data identities, load explicitly within a bounded job and retain its request/results.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/__init__.py:1–2`; SHA-256 `72d56a19ef45b57155ce4c6197bd51936845e7cec17572f290c0d0cd3339ef23`. Eager public package import.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:1–14`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Agents import graph/configuration before tool invocation.
- `SciAgentsDiscovery-main/ScienceDiscovery/graph.py:6–20`; SHA-256 `10424e3ce87a1270417221fe4b5b7d2f57e3c9b12fb3f62de775eb516536d3f4`. Import-time model/asset loading.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:43–61`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Heavy and wildcard external imports.
- `SciAgentsDiscovery-main/setup.py:13–49`; SHA-256 `0810267d0f083134bd30a3d528e5782b7ea58a286c25fe191b408c457273abac`. Dependency declarations without reproducible versions or GraphReasoning.
- `SciAgentsDiscovery-main/README.md:42–74`; SHA-256 `f31fb9e8ff70581d84eab658de9491acc91ea9ce5fdbfa92cc4c49025925c149`. External prerequisites and absent graph/embedding downloads.

### SCI-004 — Planner and reviewer roles are prompt conventions rather than enforced transitions (medium)

Planner text prohibits its own tool calls, yet both generate_path and rate_novelty_feasibility are registered for planner LLM calls. Scientist ordering and critic completeness are descriptions. GroupChat uses automatic speaker selection, repeat speakers and max_round=50, without a typed prerequisite state machine. User and novelty proxy generic code execution are explicitly disabled; that useful boundary should not be misrepresented as absent.

POLYFORGE consequence: Chat order does not guarantee that a proposal has valid context, that every required review occurred, or that tools ran with approved inputs. A speaker label is not evidence of an independent scientific review.

Action: Adapt roles into explicit existing program/job stages with frozen inputs, allowed operation names, prerequisites, immutable outputs and separate critique records. Leave procurement, machine control and physical execution outside this workflow.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:16–37`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. User code-execution disabled and planner prompt boundary.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:127–134`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Scientist ordering exists in prompt/description.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:314–322`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Novelty proxy code-execution disabled.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:356–388`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Planner tool registrations and nested novelty chat.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:398–407`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Dynamic speaker selection with no prerequisite graph.

### SCI-005 — Novelty and feasibility scores are unvalidated literature opinions (medium)

The novelty assistant requests 1–10 scores from search results and is told to retry failures. The HTTP request has no timeout; query is provided as a one-element set, no explicit result limit is supplied, and the function returns a dict on success or a string on failure despite its str annotation. Retrieved raw bytes, query identity, date, source rights and item hashes are not retained. max_turns=10 bounds chat turns, not a hanging requests.get call.

POLYFORGE consequence: An apparent high score or no retrieved match cannot establish originality, process feasibility or safe procurement. Unstructured API failures can become part of the narrative.

Action: Defer novelty scoring. If authorized later, retain bounded search attempts/results as sources with coverage limitations; distinguish retrieval failure from no matches. Use explicit experimental feasibility checks against retained material/process constraints.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:298–310`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Score and retry instructions.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:324–354`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Search transport and heterogeneous return handling.
- `SciAgentsDiscovery-main/ScienceDiscovery/agents.py:373–388`; SHA-256 `08a90d583f4320a3cfc4570ee28c5b43f3dcf466855119bc59a354037b5b4e21`. Chat summary returned as novelty result.

### SCI-006 — Malformed or incomplete generated JSON has no reliable retained failure outcome (medium)

convert_response_to_JSON greedily extracts from the first opening brace to the last closing brace and calls json.loads outside the later guarded parse. A response with no object returns an empty string; the later handler prints failure, keeps res_dict=None, then unconditionally calls json_to_formatted_text which subscripts required keys. Missing keys also fail during formatting. Expansion iterates the first seven inserted keys rather than a validated declared field list.

POLYFORGE consequence: A bad model reply can terminate work after paid calls and discard structured failure context; unknown/missing fields are not preserved or explicitly diagnosed.

Action: Accept exact bounded schemas, reject duplicate/nonfinite/unsupported fields, retain original reply bytes and failure diagnostics, and preserve each stage outcome in the OS. For the offline first increment, accept authored proposal data instead of generating it.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:107–122`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Greedy extraction and unguarded strict parse.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:125–148`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Unconditional expected-key formatting.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:392–409`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Malformed response still formatted after catch.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:440–443`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Seven-key truncation by insertion order.

### SCI-007 — Path sampling and requested parameters are not reproducible inputs (medium)

create_path and develop_qa_over_path use random.sample without a local seed or retained RNG state. Several exposed parameters are replaced with fixed values: second_hop=False, top_k=5 in the randomized branch, and fixed verbatim/save_files settings. LLM cache_seed=42 does not seed Python random or pin remote model aliases.

POLYFORGE consequence: A retained request may not reconstruct the selected graph context or reveal that requested settings were ignored, preventing meaningful comparison of hypotheses.

Action: Use deterministic bounded paths over a frozen relation snapshot, or explicitly retain RNG algorithm/seed and effective parameters if stochastic exploration is introduced. Store graph and path identities alongside each proposal.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:153–219`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Unseeded endpoint sampling and overridden path parameters.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:235–303`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Duplicated parameter/sampling behavior.
- `SciAgentsDiscovery-main/ScienceDiscovery/llm_config.py:3–35`; SHA-256 `db2010f9fd2775e74b5f4782c3fca4ae005f145155a19814136b41bda2b012f2`. Cache seeds and non-versioned model aliases.

### SCI-008 — Automated notebook can misattribute tool arguments in its saved report (medium)

Inside a loop over chat_history[i], the report reads the tool name from entry i but the arguments from chat_history[1]. Every successful formatting iteration therefore pairs the current tool with fixed second-message arguments. If that entry lacks tool_calls the broad catch drops into a content-only fallback.

POLYFORGE consequence: A displayed research report can associate the wrong request with a result, undermining evidence provenance and reproducibility.

Action: Use existing immutable job/request/result records and export exact call IDs and input/output hashes. Do not adopt this transcript-to-report loop.

Evidence:
- `SciAgentsDiscovery-main/Notebooks/SciAgents_ScienceDiscovery_GraphReasoning_automated.ipynb:90–105`; SHA-256 `cd9cb072bb5f34cd9f07a063e8e910e20b2564288d98e1ef20b89120fe420772`. Fixed index1 arguments within variable-index tool loop.

### SCI-009 — Timestamp-named reports can overwrite and are not authoritative run artifacts (medium)

markdown_to_pdf chooses filenames at one-second resolution and opens Markdown with mode w. Calls with the same prefix in the same second target identical .md/.pdf paths. research_generation writes CSV by the same PDF stem and returns None; it does not return a structured run manifest or lineage identity.

POLYFORGE consequence: Concurrent or rapid jobs can lose outputs, and a PDF/CSV path alone cannot prove the source inputs or computational outcome.

Action: Use POLYFORGE content-addressed artifacts and existing jobs for every authored proposal/review/report. Render reports from retained records; rendering should not be the evidence store.

Evidence:
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:94–104`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. Second-resolution filenames and destructive file mode.
- `SciAgentsDiscovery-main/ScienceDiscovery/utils.py:510–518`; SHA-256 `6c43aff8cac09512011f0ac93273bed6cd8aecfaa91fa33349916b460b5cf961`. CSV output follows report path and function returns no result contract.

### SCI-010 — Package license metadata contradicts the supplied license (medium)

LICENSE.txt contains Apache License Version2.0 while setup.py advertises the MIT classifier. No separate MIT license or NOTICE file is present among the twelve uploaded members. External graph/model/dependency terms cannot be inferred from this source license.

POLYFORGE consequence: Treating the package as uniformly MIT would lose the supplied Apache notices/redistribution obligations and misstate provenance.

Action: Record the archive license as Apache-2.0 with conflicting MIT metadata noted. Prefer independent standard workflow implementation. If code/text is later copied, retain applicable license/attribution/change notices and assess external assets separately.

Evidence:
- `SciAgentsDiscovery-main/LICENSE.txt:1–5`; SHA-256 `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`. Supplied Apache-2.0 identity.
- `SciAgentsDiscovery-main/LICENSE.txt:89–128`; SHA-256 `c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`. Redistribution and modification notice terms.
- `SciAgentsDiscovery-main/setup.py:53–58`; SHA-256 `0810267d0f083134bd30a3d528e5782b7ea58a286c25fe191b408c457273abac`. Conflicting MIT classifier.

### SCI-011 — The archive has no retained execution or test evidence (medium)

All twelve entries were inspected: no test suite, lockfile, graph, embeddings, model weights or output reports are included. Both notebooks have five code cells and zero retained outputs. Their non-null execution counts are metadata only. Cached bytecode headers refer to earlier source sizes (__init__36 versus current74 bytes; utils18902 versus current22433 bytes). The bytecode was read and structurally inspected, not loaded or executed.

POLYFORGE consequence: This upload supports a source audit and design inspiration, not a claim that the whole system runs, discovers verified materials, or outperforms a baseline in POLYFORGE.

Action: Exclude stale bytecode from integration. Verify independently implemented contracts with offline domain tests; benchmark any later scientific model against fixed grouped baselines before extending automation.

Evidence:
- `SciAgentsDiscovery-main/Notebooks/SciAgents_ScienceDiscovery_GraphReasoning_automated.ipynb:63–73`; SHA-256 `cd9cb072bb5f34cd9f07a063e8e910e20b2564288d98e1ef20b89120fe420772`. Main chat cell has no execution count/output.
- `SciAgentsDiscovery-main/Notebooks/SciAgents_ScienceDiscovery_GraphReasoning_non-automated.ipynb:88–104`; SHA-256 `bda37ae1eb44c3031c87839759f18c6d482e095b4944724c2a426347f8c771b5`. Main discovery cell has no execution count/output.

## Recommended adaptation

Use existing `research_question`, `hypothesis` and `evaluate_hypothesis` for scoped support/conflict assertions; the current contract explicitly leaves truth unestablished (`polyforge/research.py:164–196,549–570`). Existing Programs already supplies bounded operation stages, dependencies, bindings and qualification boundaries (`polyforge/programs.py:94–125`). Source content hashes and usage permissions are retained by `Service.record` (`polyforge/service.py:146–155`).

Add only the missing brief/context/review contracts, under these owners:

1. Freeze an exact candidate/evidence context. Bind existing material-definition IDs and hashes, requirements, source rights and explicit unknown grade/formulation/process/ageing conditions. Use directed typed relations with source/citation identities and support/conflict/unknown labels. Retain ordered edge IDs for any selected path.

2. Retain an authored hypothesis brief. The seven aspects are useful headings; they are draft assertions, not measurements. Keep quantitative property evidence in existing structured records. Require falsifiable criteria and explicit missing evidence.

3. Retain a separate critique/check result. Distinguish complete review from truth, feasibility, originality or physical qualification. Recompute deterministic checks from frozen inputs; never trust a caller-supplied review-ready flag.

4. Compile proposed evidence checks through existing Programs/Jobs. A later model or simulation requires its existing dataset, process, worker and scope prerequisites. A suggested test is neither an executed test nor authorization to procure, run machinery or contact external parties.

5. Close the loop with new lab and process evidence. Update the hypothesis/review revision without rewriting its original sources or turning prior opinions into physical observations.

**First pilot:** Outdoor moulded housing and LSR interface: compare existing exact grade/formulation candidates for UV-aged impact retention, sealing behaviour and shrinkage/process compatibility. Record conditioning, exposure and machine/window context; leave missing targets/uncertainties null rather than inventing property values.

Required regression cases: unknown and conflicting scope; directed-path validation; missing or changed source identity; purpose restrictions; unsupported quantitative draft claims; forged review outcomes; bounded cycles/disconnected paths; and failed jobs that cannot authorize procurement or qualification.

## Adopt / adapt / defer

| Decision | Component | Application |
|---|---|---|
| adopt | Seven complementary proposal aspects | Independently implement optional authored brief sections linked to an existing hypothesis; do not copy opinion text into property evidence. |
| adapt | Graph context and hypothesis paths | Use scoped directed evidence relations and immutable paths over existing ledger/source identities; no new global graph database required. |
| adapt | Planner/ontologist/scientist/critic separation | Explicit deterministic program stages and separate review records with frozen inputs; these names do not establish independent scientific validation. |
| adapt | Scientific critique and simulation/experiment priorities | Retain falsifiable questions, conflicting evidence and proposed registered operation/test dependencies appropriate to moulded polymers rather than unconditional synthetic-biology priority. |
| adapt | Human-readable reports | Render from existing exact OS artifacts/job records; preserve per-call inputs/results and source hashes. |
| defer | OpenAI/AG2 autonomous generation, external graph model loads and Semantic Scholar search | Not needed for this offline increment; any later worker requires explicit configuration, reproducible assets, bounded requests and separately retained external evidence. |
| defer | Novelty/feasibility numeric ratings and discovery-performance claims | No calibrated benchmark or verified property model is supplied; keep these opinions unassessed and separate from all release gates. |
| defer | Vendoring source, stale bytecode and whole dependency environment | Use an independent implementation of standard workflow ideas; preserve source audit attribution and Apache/MIT metadata discrepancy. |

## Licensing and readiness limits

The supplied license is Apache-2.0; setup metadata says MIT. Retain that discrepancy instead of relabeling the package MIT. No upstream code has been copied for this audit. External graph, embedding, model and dependency rights are outside the supplied license evidence.

There is no upstream test suite, lockfile, graph dataset, model weight or retained notebook result in this archive. Non-null notebook execution counters do not prove successful execution. The two bytecode headers reference older source sizes and should be excluded from any build. Source inspection supports the findings above; it does not establish scientific accuracy, a discovery performance advantage, or production readiness.

The machine-readable report includes all exact citations/excerpts, source hashes, per-file coverage levels and the proposed bounded contract: `audit-sciagents.json`.
