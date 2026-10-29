# Discovery resources: assessment and implemented scope

POLYFORGE now has independently implemented finite-molecule screening and directed,
source-linked scientific review preparation. The five reviewed projects inform
these bounded methods; their agent frameworks, pretrained models, dependency
environments and demonstration pipelines are not installed into the application.
The first materials pilot remains grade/formulation/process/ageing evidence for
outdoor injection-moulded, blow-moulded and LSR parts.

## Preserved sources and review coverage

The [coverage manifest](source-audits/discovery-resources/coverage.json) binds the
**15 unchanged audit/inventory files** by SHA256. Independent reconciliation checked
all five reports against their inventories, all **3,387 source-file entries /
372,691,651 bytes**, three uploaded ZIP hashes and member contents, both public Git
commit trees, and **215 finding citations**. The reports contain 66 findings.
These counts include each project's entries without deduplicating common content.

| Project and audit | Source boundary | Entries | Semantic review recorded by its audit |
| --- | --- | ---: | --- |
| [molecular-design](source-audits/discovery-resources/audit-molecular-design.md) | Exact uploaded ZIP | 35 | 29 static semantic files, 3 visual images, 3 structural data files |
| [GT4SD](source-audits/discovery-resources/audit-gt4sd.md) | Exact uploaded ZIP | 393 | Selected ranges in 28 files |
| [MOSES](source-audits/discovery-resources/audit-moses.md) | Pinned public source; uploaded ZIP equivalence unknown | 167 | 12 focused semantic files; includes 68 LFS pointers |
| [SciAgentsDiscovery](source-audits/discovery-resources/audit-sciagents.md) | Exact uploaded ZIP | 12 | 10 text/notebook files; 2 bytecode files inspected structurally |
| [Scientific Agent Skills](source-audits/discovery-resources/audit-scientific-skills.md) | Pinned public source; uploaded ZIP equivalence unknown | 2,780 | Selected ranges in 51 files |

The two public snapshots are MOSES commit
`dd7ed6ab38e23afd3ef5371d67939a1760bd8599` and Scientific Agent Skills commit
`5f2bc0341354fd5590aef76a533ada1e1e5b4e62`. Their identity relative to the supplied
ZIPs remains **unconfirmed**. The **68 Git LFS files are pointer text**, not the
referenced datasets or model weights; those target payloads were not obtained or
reviewed. The manifest preserves each declared target hash and size separately.

Every entry has accountable structural coverage; this is **not full semantic
review of every source file**. No upstream script, model, installer, notebook,
helper or test was executed for these audits. Source `SKILL.md`, `AGENTS.md`,
prompts and embedded shell instructions were reviewed as data, not enabled as
agent instructions. Preserved reports retain their original research paths and
audit-time statements; this document describes the implemented adaptation.

## What was taken into POLYFORGE

| Source idea | Independently implemented adaptation | Evidence boundary |
| --- | --- | --- |
| molecular-design descriptor, motif and candidate screening | Bounded descriptor intervals, required/forbidden SMARTS, explicit reference similarities and deterministic selection | Finite molecular ingredients only; no aromatic-only or QED default |
| GT4SD typed requests, objectives and generator/scorer separation | Immutable requests, named objectives, explicit direction/scales/weights and separate hard constraints | A score is conditional research utility, not calibrated material confidence |
| MOSES validity, uniqueness, reference novelty and diversity | Explicit cohort denominators, canonical reference identities, chirality-aware Morgan/Tanimoto and absent-reference nulls | Representation metrics; not benchmark-equivalent MOSES scores or discovery/patent novelty |
| SciAgentsDiscovery complementary proposal aspects and graph context | Authored brief sections, directed `supports`/`challenges`/`contextual` relations and separate review records | Relationships and prose remain declared interpretations |
| Scientific Agent Skills hypotheses, rivals, controls and claim appraisal | Exact source-span bindings, applicability gaps, conflicting evidence, controls/falsifiers and requirement-linked proposed tests | Structural completeness does not establish truth, lab capability or qualification |

The implementation is in [the screening host](../polyforge/molecular_screening.py),
[the existing materials worker's screening module](../workers/materials/polyforge_molecular_screening.py)
and [discovery review](../polyforge/discovery_review.py). Their registered operations
use the existing service, operation, job and evidence surfaces:

| Operation | Result |
| --- | --- |
| `screen_molecular_candidates` | Retained request/results with one outcome per submitted candidate, original identity, rejection/unsupported reasons, descriptor values, pattern-filter reasons, scores and selected IDs |
| `verify_molecular_screening` | Original-source reconstruction and an actual offline worker recomputation, bound to retained artifacts and worker identity |
| `compile_discovery_brief` | Material-scoped question/hypothesis/candidate bindings, seven authored sections, exact cited spans, directed relations and proposed discriminating tests |
| `review_discovery_brief` | Reconstructed brief, rechecked citations and screening computation, plus unresolved scope, conflicts, missing controls/falsifiers and uncovered requirements |

Screening retains explicit molecular identity and fingerprint policies. Missing
or invalid structures remain visible; canonical aliases do not erase original
source records. Mixtures, repeat-unit/wildcard structures and unsupported graph
forms remain unsupported at this finite-molecule boundary. Absent references do
not silently activate a drug dataset or fabricate novelty scores.

Review links source content hashes and exact Unicode spans to the original claims.
It preserves unknown scope and rejects known scope contradictions. Directed
relations connect declared brief sections; no replacement graph database or
autonomous graph agent is introduced. `ready_for_scientific_review` means the
declared review structure is complete. It does not mean the hypothesis is true,
the proposed tests have run, or the material meets its requirements.

Neither screening nor review authorizes procurement, experiments, production,
machine writes or external messages. Computation verification establishes the
retained calculation, not the authenticity or experimental validity of its inputs.

## Keep the existing materials workflow authoritative

Continue using [dataset reconciliation and versioned representations](material-learning.md),
[the grouped research compiler](material-discovery.md), and
[model/benchmark contracts](material-models-contract.md). Preserve source provenance,
unknown conditions, missing labels and censored observations. Use fixed grouped
baselines before considering larger learned generators. Multiple readings from
one lot, specimen or experiment must not become independent validation examples.

Material-property claims still need applicable material/formulation identity,
method, unit, conditioning/ageing, uncertainty and physical genealogy. Simulation
results remain simulations; external laboratory reports and relevant method/scope
records feed the [measurement evidence](measurement-evidence.md) and existing
development/qualification workflows. A filled checklist or a non-detect is not
an exact passing measurement. Existing simulation, tooling and Bevy views consume
OS records; the source projects' static maps and separate renderers are not added.

## What remains deferred, and why

- **Whole GT4SD, ToxSmi, MoLeR, Regression Transformer, VAE/GNN/RL and FCD/ChemNet
  runtimes.** Actual model bytes, data/model rights, compatible locked environments
  and demonstrated benefit on a fixed materials benchmark are prerequisites.
  Drug-target activity, drug-likeness and a generator's self-score are not polymer
  performance evidence. See GT02–GT11 and MD-01–MD-11 in the linked audits.
- **Default drug references and filters.** MOSES cohorts, MCF/PAINS and pharmacology
  objectives do not define the firm's material domain. References and constraints
  must be explicitly selected and retained; the LFS pointers provide no dataset
  payload evidence.
- **Autonomous literature/novelty agents, cloud retrosynthesis and external
  laboratory coordination.** SciAgentsDiscovery supplies prompt-driven proposals,
  not calibrated novelty or feasibility assessments. Its graph/model assets are
  absent from the upload. Retained source-backed review is implemented first;
  remote services and physical execution require separate explicit integrations.
- **New OpenMM/pymatgen/build123d environments from the skills collection.** Reuse
  current LAMMPS/GROMACS/NVIDIA and tooling workers. Add another scientific runtime
  only for a selected workflow with method-specific evidence; protein MD examples,
  crystalline phase diagrams and valid CAD solids do not qualify moulded polymers.

The audits also found concrete reasons to implement these methods independently:
lost censoring and misaligned molecule/score rows in molecular-design; altered
weights, ignored directions and input mutation in GT4SD; implicit references and
invalid-row dropping in MOSES; and unbound quantitative claims and report
misattribution in SciAgentsDiscovery. Their exact file/line/hash evidence is
preserved in the individual reports.

Root source licenses do not establish every model, corpus, fixture or service
right. SciAgentsDiscovery includes Apache-2.0 license text with conflicting MIT
package metadata. GT4SD embeds separately licensed source; the skills collection
has per-skill declarations. No upstream runtime source or weights were vendored
for these independently implemented additions.

## Verification boundary

This consolidation independently rechecked file counts, bytes, hashes, ZIP
members, public Git trees and citation bounds. It did not rerun the upstream
programs or turn their test definitions into passing results. The unchanged
source reports preserve their distinct structural/semantic review levels.

POLYFORGE's focused regression suites are
[screening host](../tests/test_molecular_screening.py),
[screening worker](../tests/test_molecular_screening_worker.py),
[scientific review](../tests/test_discovery_review.py) and
[public program/API integration](../tests/test_candidate_discovery_program.py). Actual application test
results belong to separately retained run evidence; this source assessment is
not itself a test-pass or physical-performance certificate.
