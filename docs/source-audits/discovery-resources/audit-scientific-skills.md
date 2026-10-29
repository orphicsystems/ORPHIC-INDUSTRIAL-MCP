# Scientific Agent Skills: POLYFORGE integration audit

The useful contribution is a set of research and evidence contracts: linked hypotheses and rivals, source-grounded claim review, explicit chemical identity, bounded dataset auditing, and careful separation of structural checks from scientific support. Implement these within POLYFORGE’s current ledger and isolated workers. Installing the entire agent-skills collection or adding a second scientific runtime is unnecessary for the current bounded molecule-screening and research-review increment.

## Source identity and coverage

- Reviewed upstream: `https://github.com/K-Dense-AI/scientific-agent-skills` at `5f2bc0341354fd5590aef76a533ada1e1e5b4e62`.
- **Uploaded ZIP identity is unconfirmed.** The supplied archive exceeded the 32 MiB transfer limit and its bytes were not available locally. This audit does not assert that the pinned upstream snapshot is identical to the upload.
- Every one of the **2,780 files / 290,918,089 bytes** in the inventory was read, structurally scanned and SHA256 rechecked, including a final byte/hash reconciliation. The files contain 701,774 text lines and 177 skill documents.
- Selected manual semantic review covers **51 files and 4,735 text lines across explicitly recorded ranges**. The JSON file records the exact ranges. Structural coverage is not full manual semantic review of every file.
- No upstream scripts, helpers, tests, installers, models, CAD builds, skills or binary artifacts were executed or imported. No network requests or package/skill installations were performed. Source `SKILL.md`, `AGENTS.md`, shell instructions and tool declarations were treated as data.
- The [machine-readable audit](/workspace/research/discovery-resource-review/audit-scientific-skills.json) contains one hash, category, structural result and review level for every file, plus full finding citations. No POLYFORGE application files were changed by this audit.

| Structural coverage | Files | Meaning |
| --- | ---: | --- |
| Python AST | 771 | Parsed without imports or execution; function/class/import structure recorded. |
| JSON / TOML / CSV / TSV / XML | 176 | Parsed as data; parsing does not establish scientific validity. |
| Markdown / other text | 1,633 | Complete byte, line, marker and license-location scan; semantic reading only where recorded. |
| PNG / GIF | 178 | Signatures and dimensions; images were not visually reviewed. |
| Gzip fixtures | 20 | Bounded expansion with expanded-byte hashes; not used as experimental evidence. |
| Binary fixtures | 2 | Full-byte hashes and signatures; no execution or scientific decoding. |

The binary fixtures are an FCS file and an NMR time-domain file. No symlink or Git LFS placeholder was reported by the supplied inventory. All supported structural parsers completed without a recorded parse failure. Templates and synthetic test data remain examples; a populated template does not become an observation.

## Implementation order

| Priority | Adopt within the existing OS | Keep outside this increment |
| --- | --- | --- |
| 1 | Claim/source/hypothesis/rival/control links with retained source hash and exact locator; unresolved and challenged states. | A second ledger, autonomous truth scoring, or automatic scientific qualification. |
| 2 | Existing RDKit worker: explicit graph/fingerprint/chirality policy, bounded requests, one outcome per input candidate. | Drug-likeness as a polymer gate, implicit standardization, or interpreting finite molecules as qualified formulations. |
| 3 | Dataset audit coverage, missing/censored labels, experimental groups and fixed grouped benchmark diagnostics. | Automatic outlier removal, p-value-driven test selection or invented confidence percentages. |
| 4 | External report/method/scope/uncertainty linkage and prespecified applicable criteria. | Accreditation from a checklist, generic ICH thresholds or procurement release from a schema pass. |
| 5 | Add simulation/geometry provenance fields to present workers when a selected workflow needs them. | New OpenMM/pymatgen/build123d dependencies and arbitrary Python-model execution. |

## Findings

### SS01: Treat the collection as source material, not a newly enabled agent runtime

**Disposition:** `integration_boundary`.

The collection is packaged as an agent plugin. Its documentation explicitly describes skills as instructions capable of running code, installing packages, accessing networks and modifying files. Individual skill frontmatter lists host tools and optional credentials; the root package is not a passive materials dataset.

A document upload and a request to assess useful engineering methods do not activate the uploaded SKILL.md or AGENTS.md instructions. Importing the whole plugin would introduce many unrelated capabilities and service dependencies into the controlled OS.

**POLYFORGE action:** Keep the pinned source snapshot in research storage. Implement selected data contracts and deterministic checks in existing POLYFORGE modules. Do not install the collection, copy its instructions into the live skill catalog, execute bundled model/CAD code, or add OpenRouter/API credentials as a side effect of source review.

Source evidence:

- [README.md:256–276](/workspace/research/discovery-resource-review/scientific-agent-skills-source/README.md:256), SHA256 `2d4a9f2268c6ed70fc0d0d769921963da6b82966bd71c4b0225e35b0779b2447`.
- [SECURITY.md:62](/workspace/research/discovery-resource-review/scientific-agent-skills-source/SECURITY.md:62), SHA256 `bfde4efa894087783cb21d7ddf306aa70ce3025cb565a600e58e88e62ee3aec7`.
- [plugin.json:1–23](/workspace/research/discovery-resource-review/scientific-agent-skills-source/plugin.json:1), SHA256 `eb95d18854807b56e948c1fe0a439cc6dbecc78a270957d0f95948a1e7d31e8b`.
- [skills/scientific-critical-thinking/SKILL.md:1–11](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/scientific-critical-thinking/SKILL.md:1), SHA256 `563af70571b7dcd6a96bf2e303bedfdcba623b4e9f082d58f04aacbc961fdae4`.

### SS02: Adopt hypothesis, rival, falsifier and measurement links as experiment-planning records

**Disposition:** `adopt_method`.

Hypothesis templates separate observations from candidate mechanisms, predictions, rival explanations, nulls, controls, operational measurements and analysis plans. The schema validator resolves prediction, rival and source identifiers, rejects self-rivals, and labels a successful result as structurally valid for human review rather than an accepted hypothesis. Synthetic controls explicitly retain indeterminate outcomes.

For UV stabilizers, filler interfaces and seal ageing, a plausible explanation should create an experiment plan. It must not be promoted to an observed property or machine-qualified formulation. The same measured improvement may have competing causes such as base-grade variation, specimen preparation or exposure differences.

**POLYFORGE action:** Add original hypothesis records linked to current material/formulation/process/ageing revisions. Record the discriminating prediction, defined measurand and unit, conditions, rival outcome, falsifier, controls, missing information and intended analysis. Persist proposals as experimental; do not rank scientific truth from filled-out fields. Use existing artifact IDs and ledger relations instead of a second CSV evidence ledger.

Source evidence:

- [skills/hypothesis-generation/assets/hypothesis_record_template.json:27–94](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/hypothesis-generation/assets/hypothesis_record_template.json:27), SHA256 `73f080a6696c415f228b38100bb7b0f6bc89ad2c7997bf50d62b585b0bc8fe0c`.
- [skills/hypothesis-generation/assets/falsification_controls_template.json:7–62](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/hypothesis-generation/assets/falsification_controls_template.json:7), SHA256 `beea4e2be3b5abdad1014934a7c2fe1f9f00f07b3270119cfeb8134a94603e26`.
- [skills/hypothesis-generation/scripts/validate_hypothesis_schema.py:783–839](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/hypothesis-generation/scripts/validate_hypothesis_schema.py:783), SHA256 `63bc1b7752d20042c2845ecb2457448ec8e2d9bc8fe1337003b222f8f4620608`.
- [skills/hypothesis-generation/scripts/validate_hypothesis_schema.py:1009–1047](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/hypothesis-generation/scripts/validate_hypothesis_schema.py:1009), SHA256 `63bc1b7752d20042c2845ecb2457448ec8e2d9bc8fe1337003b222f8f4620608`.
- [tests/hypothesis-generation/test_scripts.py:209–245](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/hypothesis-generation/test_scripts.py:209), SHA256 `b5a9aeec82dbde180eb7b5b17f944fe9e57985414a9452308685eae031b90581`.

### SS03: Use claim-to-source relations, while separating structural validation from actual support

**Disposition:** `adopt_with_adaptation`.

The evidence audit records source types and supportive/challenging/contextual relations, cross-checks declared IDs, and reports missing challenging evidence. The claim matrix distinguishes supported, partly supported, unsupported and not assessed. Both helpers explicitly disclaim source-existence verification, truth checking and reproduction; a nonempty evidence ID can satisfy matrix structure without resolving a retained source artifact.

These are useful review states for a paper, supplier datasheet or generated research hypothesis. Neither a DOI string, a plausible citation nor a declared support label demonstrates that the cited result supports a polymer-grade or process claim.

**POLYFORGE action:** Resolve every source ID against retained source records and immutable content hashes; require page/table/figure or line locators for extracts. Keep source retrieval/integrity, source interpretation and claim support as separate fields. Preserve challenging and mixed results, missing source access, uncertain applicability and requested follow-up. An LLM summary or structural pass remains a derived research record, never a physical observation or procurement release.

Source evidence:

- [skills/hypothesis-generation/scripts/audit_evidence_ledger.py:228–297](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/hypothesis-generation/scripts/audit_evidence_ledger.py:228), SHA256 `18fc0a947fec34ea573eb824f540ce6ccb351aed5e08fc80ae476c2150aef2bb`.
- [skills/peer-review/scripts/validate_claim_evidence.py:127–192](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/peer-review/scripts/validate_claim_evidence.py:127), SHA256 `93490b289f288ed686a8eb300bf40693e7caf148b5022b180077f0db22acbe2b`.
- [skills/peer-review/scripts/audit_citations.py:110–174](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/peer-review/scripts/audit_citations.py:110), SHA256 `9521d624dce092b93f36e3c4c7dd9cab151b24d2e623d0b299adbef239100e47`.
- [skills/peer-review/assets/claim_evidence_matrix_template.csv:1–4](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/peer-review/assets/claim_evidence_matrix_template.csv:1), SHA256 `06e1215c998a978bdbbe30008040536902abe138e0f790b243ecaee1f21b7da7`.
- [tests/peer-review/test_scripts.py:168–186](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/peer-review/test_scripts.py:168), SHA256 `81eccdc30f2f782a9bea0373a19e7618e74500a21e4176724a9625e33f3ec5ce`.

### SS04: Keep reporting completeness, bias and applicability separate from evidence strength

**Disposition:** `adopt_method`.

Critical-thinking guidance starts with the question, independent experimental unit and evidence location; distinguishes missing reporting from evidence that a procedure was not performed; and separates reporting completeness, risk of bias and certainty. It warns that fit/convergence does not identify a mechanism and that checklist counts are not a quality score. The evidence hierarchy reference says clinical design hierarchies are not universal.

Materials evidence can otherwise acquire false confidence when many fields are present or when multiple papers reuse the same samples. A vendor chart with no ageing conditions is not automatically a negative result, and a clinical appraisal checklist is not a universal polymer qualification rubric.

**POLYFORGE action:** Use explicit review concerns with observation, source locator, consequence, uncertainty and remedy. For POLYFORGE, assess material identity, formulation/lot, specimen preparation, process history, conditioning, ageing method, independent replicates, measurement uncertainty and transferability to injection/blow/LSR conditions. Keep unreported, not assessed, not applicable and demonstrated failure distinct. Do not turn checklist completion into a calibrated confidence percentage.

Source evidence:

- [skills/scientific-critical-thinking/SKILL.md:30–49](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/scientific-critical-thinking/SKILL.md:30), SHA256 `563af70571b7dcd6a96bf2e303bedfdcba623b4e9f082d58f04aacbc961fdae4`.
- [skills/scientific-critical-thinking/references/evidence_hierarchy.md:1–15](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/scientific-critical-thinking/references/evidence_hierarchy.md:1), SHA256 `534fbe991ecfb2d162f755004dc528118ce74a78862917c2911595a522d76e6c`.
- [tests/peer-review/test_scripts.py:140–163](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/peer-review/test_scripts.py:140), SHA256 `81eccdc30f2f782a9bea0373a19e7618e74500a21e4176724a9625e33f3ec5ce`.

### SS05: Finite-molecule screening needs explicit graph identity and fingerprint policies

**Disposition:** `adopt_method`.

The RDKit guidance preserves source structures and versioned canonical isomeric SMILES, explains tautomer/protonation/salt/stereo limits, and warns that fingerprint similarity 1.0 is not identity. Chirality is optional in the supplied search; descriptors, QED and motif alerts are described as research heuristics. The source tests distinguish stereoisomers, tautomers, charge states and isotope changes.

The existing isolated RDKit worker is suitable for bounded ingredient or monomer screening. A finite molecular graph, drug-likeness score or substructure match does not establish polymer architecture, formulation compatibility, UV lifetime, chemical resistance, processing performance or synthesizability.

**POLYFORGE action:** Keep original input identity, sanitized graph, canonicalization policy, actual RDKit version, fingerprint family/dimension/radius/chirality and source revision in output artifacts. Refuse unsupported polymer/wildcard or ambiguous representations at this finite-molecule boundary. Make salt/tautomer/charge transformations explicit derived revisions rather than implicit normalization. Use domain-specific requested descriptor/SMARTS conditions, not drug-likeness gates, for materials screening.

Source evidence:

- [skills/rdkit/SKILL.md:65–85](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/SKILL.md:65), SHA256 `9f32d5d229bc1a5bac3e57de5fb87895cdb85dcc99132c57373905db0e1a941e`.
- [skills/rdkit/scripts/similarity_search.py:39–99](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/scripts/similarity_search.py:39), SHA256 `fa935d7cb14f9aa601c15ae2daec539513a397727946b2b62126b77dcf1b52a6`.
- [skills/rdkit/scripts/substructure_filter.py:76–105](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/scripts/substructure_filter.py:76), SHA256 `3a737d874bab1007409aea7398d001602142cf54f8fc64b080109da91ac6b513`.
- [tests/rdkit/test_semantics.py:35–111](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/rdkit/test_semantics.py:35), SHA256 `2d89710fd6673a1cc617ec66bede58a06af5d138f56334dc30d59a432946febf`.

### SS06: Preserve an explicit outcome for every submitted candidate; do not copy invalid-row dropping

**Disposition:** `adopt_with_adaptation`.

The shared RDKit reader retains one-based physical source indices but logs invalid/empty structures to stderr and skips them. The property and filtering helpers operate on surviving molecules. The source regression explicitly expects input IDs 2 and 5 after rejecting an intervening invalid record. The reader has no local byte, atom or candidate-count budget; the fingerprint helper accepts positive dimensions without a maximum in that function.

Source-index preservation is valuable, but omission is an unsuitable worker response contract for audit trails: a later consumer may confuse rejected, unprocessed and absent inputs. These CLIs were not designed as a bounded multi-tenant service contract.

**POLYFORGE action:** Keep one result row per submitted candidate ID with accepted/rejected/unsupported status and a stable reason. Enforce byte, molecule, atom, bond, pattern, fingerprint and runtime budgets before expensive operations. Reject malformed query patterns explicitly; do not let invalid queries appear as successful empty searches. Preserve deterministic order and separate duplicate identity from invalid input.

Source evidence:

- [skills/rdkit/scripts/_common.py:1–62](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/scripts/_common.py:1), SHA256 `b9de71f55294e9587b42173a49f688f03808678fdf085604fd0a3b3d1ec4fafc`.
- [skills/rdkit/scripts/molecular_properties.py:24–128](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/scripts/molecular_properties.py:24), SHA256 `93deadbda64b763d5ff07e88f48de57968e8f2cf1ed210898899bc73f173806a`.
- [skills/rdkit/scripts/similarity_search.py:39–138](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/scripts/similarity_search.py:39), SHA256 `fa935d7cb14f9aa601c15ae2daec539513a397727946b2b62126b77dcf1b52a6`.
- [skills/rdkit/scripts/substructure_filter.py:76–175](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/scripts/substructure_filter.py:76), SHA256 `3a737d874bab1007409aea7398d001602142cf54f8fc64b080109da91ac6b513`.
- [tests/rdkit/test_semantics.py:148–159](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/rdkit/test_semantics.py:148), SHA256 `2d89710fd6673a1cc617ec66bede58a06af5d138f56334dc30d59a432946febf`.

### SS07: Carry bounded EDA coverage and experimental grouping into dataset audits

**Disposition:** `adopt_method`.

EDA documentation separates executable bounded profiling from metadata-only and reference-only formats. It preserves raw data and flags rather than removes outliers. The leakage wrapper accepts entity/group/split/time fields and explicitly states that overlap is not proof of leakage and lack of detected overlap is not proof of independence.

The first pilot depends on grade/formulation/process/ageing data with unknown conditions and missing labels. Repeated specimens from one batch, multiple measurements from the same sample and train/test reuse must not be mistaken for independent evidence. A scan of a prefix cannot establish complete dataset cleanliness.

**POLYFORGE action:** Extend existing audit artifacts with rows examined, total-known/unknown count, truncation/limit status, format capability, missing-token policy, unit/condition availability and candidate/lot/specimen/experiment groups. Retain missingness and censoring rather than imputing unknown process conditions. Freeze grouped splits by an explicitly chosen leakage unit and report overlaps as diagnostics requiring design context.

Source evidence:

- [skills/exploratory-data-analysis/SKILL.md:23–37](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/exploratory-data-analysis/SKILL.md:23), SHA256 `955c4cefa49106dd03b55cbd62603bab2d2fb678e627dd452ba62040c7128484`.
- [skills/exploratory-data-analysis/SKILL.md:78–130](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/exploratory-data-analysis/SKILL.md:78), SHA256 `955c4cefa49106dd03b55cbd62603bab2d2fb678e627dd452ba62040c7128484`.
- [skills/exploratory-data-analysis/scripts/missingness_leakage_audit.py:83–115](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/exploratory-data-analysis/scripts/missingness_leakage_audit.py:83), SHA256 `28458714e80ee31db636c0265ba21e1623ba27816d31e236fdc9b873a5b78ffc`.
- [tests/exploratory-data-analysis/test_scripts.py:141–187](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/exploratory-data-analysis/test_scripts.py:141), SHA256 `31a029c041059c48377f5d312f96fa212c6a3e0f6384f952a5caa48c16240dc7`.

### SS08: Use statistical diagnostics as diagnostics, not automatic model or qualification selectors

**Disposition:** `adopt_method`.

Statistical guidance requires a prespecified estimand, experimental unit, dependence structure, contrasts and multiplicity plan. It rejects selecting tests solely from normality p-values. The assumption helpers preserve missing positions, reject degenerate/infinite inputs, label non-rejection carefully and suppress a binary Shapiro verdict for large samples. Source tests exercise those distinctions.

A few correlated moulding cycles or many snapshots from one simulation do not supply many independent trials. A non-significant difference is not equivalent process performance, and a descriptor model score is not a probability that a resin will meet a customer requirement.

**POLYFORGE action:** Reuse current fixed grouped baselines and residual-model workflow. Record independent units, pairing, repeated measures, exclusion/missingness decisions, effect estimates and intervals. Use process-specific tolerance/equivalence criteria only when explicitly defined. Keep diagnostic results and benchmark uncertainty separate from release criteria; do not automate test choice or outlier deletion from a p-value.

Source evidence:

- [skills/statistical-analysis/SKILL.md:54–81](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/statistical-analysis/SKILL.md:54), SHA256 `e112848726b3713267cac65e4e2c15491a0a26ee1ed628db01195f7e43f97997`.
- [skills/statistical-analysis/SKILL.md:120–126](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/statistical-analysis/SKILL.md:120), SHA256 `e112848726b3713267cac65e4e2c15491a0a26ee1ed628db01195f7e43f97997`.
- [skills/statistical-analysis/scripts/assumption_checks.py:1–100](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/statistical-analysis/scripts/assumption_checks.py:1), SHA256 `3e37a4e04407b5f040f103962ed0e73935d114d3892ee45b5a06a1da42c10341`.
- [skills/statistical-analysis/scripts/assumption_checks.py:203–250](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/statistical-analysis/scripts/assumption_checks.py:203), SHA256 `3e37a4e04407b5f040f103962ed0e73935d114d3892ee45b5a06a1da42c10341`.
- [tests/statistical-analysis/test_scripts.py:205–263](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/statistical-analysis/test_scripts.py:205), SHA256 `88657439719a9148e9ee0fdd1bb7aeae40e8ebc0e4a7635d9e1b58f04da8f15d`.

### SS09: Adopt trajectory and force-field provenance; defer the protein-focused OpenMM workflow

**Disposition:** `defer_runtime_adopt_contract`.

The molecular-dynamics skill is centered on OpenMM/MDAnalysis protein and small-molecule examples. Its review claims are synthetic smoke checks, not GPU performance or physical convergence. References require atom ordering, units, box vectors and molecule integrity, preserve original periodic coordinates for contact analysis, and limit histogram free-energy interpretation to the sampling assumptions. Ligand preparation describes charges and force fields as explicit model choices.

Those provenance rules fit the existing LAMMPS/GROMACS/NVIDIA simulation interfaces. The supplied protein/water force fields and short smoke examples are not validated force fields for HDPE/PP, filled engineering resins, crosslinked LSR, rheology or outdoor ageing.

**POLYFORGE action:** Record topology/atom-map and force-field/charge-model hashes, engine/build, units, boundary conditions, ensembles, time step, seed, preparation/equilibration/production stages, analysis window and replicate/block uncertainty in existing simulation artifacts. Keep predicted quantities and proxies distinct from measured lab properties. Defer any OpenMM dependency or new force-field route until an actual formulation-specific validation case exists.

Source evidence:

- [skills/molecular-dynamics/SKILL.md:21–51](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/molecular-dynamics/SKILL.md:21), SHA256 `1efb31165ec1477b37c31394ba04b5fb280d44db8907afdf2a956e48487f1136`.
- [skills/molecular-dynamics/references/mdanalysis_analysis.md:1–22](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/molecular-dynamics/references/mdanalysis_analysis.md:1), SHA256 `cdeb94230969b89a3e046de3edf964469ef5b23c695c8aed58045876fabbcccf`.
- [skills/molecular-dynamics/references/mdanalysis_analysis.md:55–82](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/molecular-dynamics/references/mdanalysis_analysis.md:55), SHA256 `cdeb94230969b89a3e046de3edf964469ef5b23c695c8aed58045876fabbcccf`.
- [skills/molecular-dynamics/references/mdanalysis_analysis.md:153–159](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/molecular-dynamics/references/mdanalysis_analysis.md:153), SHA256 `cdeb94230969b89a3e046de3edf964469ef5b23c695c8aed58045876fabbcccf`.
- [skills/molecular-dynamics/references/system_preparation.md:38–73](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/molecular-dynamics/references/system_preparation.md:38), SHA256 `4fd12453719685cfc406544fb2bbd573225019a407403ad250f90ca37e56e615`.

### SS10: Use composition/units and conversion-loss contracts for future inorganic fillers

**Disposition:** `defer_runtime_adopt_contract`.

Pymatgen guidance separates finite molecules from periodic structures, makes coordinate/energy units explicit, preserves occupancy and oxidation-state context and tracks transformations as new artifacts. The phase-diagram helper requires total energy per entry in eV with declared provenance; the converter flags losses such as periodicity and site properties. Compatible calculation conditions are scientific requirements beyond checking a provenance string.

This can support future crystalline filler screening, but a convex-hull result is conditional on supplied structures/energies and does not establish polymer composite stability, interface adhesion, UV performance or mouldability. XYZ export can discard information required to reproduce a material calculation.

**POLYFORGE action:** Use typed composition/structure/energy records with units, coordinate convention, calculation method and parent/digest links. Preserve conversion-loss notices. Only add a pymatgen worker for a concrete inorganic-filler workflow with compatible energies and separately reviewed data/API terms. Do not route the current finite-molecule campaign into a new universal materials framework.

Source evidence:

- [skills/pymatgen/SKILL.md:65–94](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/pymatgen/SKILL.md:65), SHA256 `4a106d7682cd9881765700d534cb419458ba407935a59168547da1ae6ea4b6b1`.
- [skills/pymatgen/scripts/phase_diagram_generator.py:46–139](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/pymatgen/scripts/phase_diagram_generator.py:46), SHA256 `2deeae612bae443c643078ddecea37000aeb88b6982a39522985d93436c38208`.
- [skills/pymatgen/scripts/structure_converter.py:28–76](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/pymatgen/scripts/structure_converter.py:28), SHA256 `eead5fd4e7c18a050c226f9ecdcc8ae97fa570d9e0269421f1142013deaf92d8`.

### SS11: CAD model files cross an execution boundary; adopt dimensional evidence, not arbitrary Python upload

**Disposition:** `defer_runtime_adopt_contract`.

The lab-hardware CAD workflow imports Python model files and calls build(). Generation reads parameter overrides and interfaces; a warning notes that static INTERFACES data may precede overrides. Validation guidance binds current model hashes, post-override dimensions, mating references and manufacturing checks, and says geometric validity does not establish functional fit.

POLYFORGE already has a tooling worker. Treating an uploaded Python CAD model as ordinary evidence would execute user-supplied code and could disconnect reported interfaces from actual geometry. A valid STEP solid also does not certify a mould insert for clamp loads, pressure, cooling or CNC accessibility.

**POLYFORGE action:** Continue to use allowlisted typed tooling templates and isolated execution. Bind model/template revision, parameters, units, material/process assumptions, generated STEP hash and measured/assumed interface tolerances. Mark unverified standards or missing vendor dimensions as unresolved. Defer build123d and arbitrary-model execution; retain a clear distinction between geometry, manufacturability, fit and production qualification.

Source evidence:

- [skills/lab-hardware-cad/SKILL.md:47–51](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/lab-hardware-cad/SKILL.md:47), SHA256 `d3e9c67c3f08bfd7c6bb6c91d6ccc6621a72d2f47248965b4db4e1e296426b18`.
- [skills/lab-hardware-cad/SKILL.md:74–105](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/lab-hardware-cad/SKILL.md:74), SHA256 `d3e9c67c3f08bfd7c6bb6c91d6ccc6621a72d2f47248965b4db4e1e296426b18`.
- [skills/lab-hardware-cad/scripts/gen.py:111–146](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/lab-hardware-cad/scripts/gen.py:111), SHA256 `145410e14a8e7559c988b70775af4521dde38b905635380f29193f1a6f668481`.
- [skills/lab-hardware-cad/references/validation.md:6–63](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/lab-hardware-cad/references/validation.md:6), SHA256 `2f246a8ed468f4d899618f4cf95452b235280af27bd8f5ceb7ec25e07497a567`.
- [skills/lab-hardware-cad/references/validation.md:74–102](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/lab-hardware-cad/references/validation.md:74), SHA256 `2f246a8ed468f4d899618f4cf95452b235280af27bd8f5ceb7ec25e07497a567`.

### SS12: Method-validation planning is useful; generic thresholds are not polymer qualification evidence

**Disposition:** `adopt_contract`.

Analytical-method guidance chooses the governing method/framework and acceptance criteria before analysis, retains unavailable values as null and says no default acceptance criteria apply. Detection-limit calculations report the approach, distinguish estimates from confirmatory data and warn that no findings only concerns the checks run. Its numerical constants and examples include pharmaceutical ICH methods, not universal materials requirements.

For external polymer labs, a non-detect, lower detection limit, quantitation limit and missing measurement are different states. A calibration fit or source helper exit code cannot decide that a lab result meets an outdoor material requirement. The source arithmetic was inspected, not independently executed or qualified here.

**POLYFORGE action:** Attach method/revision, measurand, units, specimen/lot/preparation, conditions, raw/report artifact hashes, uncertainty and censoring/LOD/LOQ to current measurement records. Store prespecified customer/method-specific criteria and actual confirmation records separately from calculated screening limits. Preserve non-detects as censored observations rather than zero. Do not import ICH clinical acceptance thresholds into polymer property gates.

Source evidence:

- [skills/analytical-method-validation/SKILL.md:22–42](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/analytical-method-validation/SKILL.md:22), SHA256 `7c2cd278bd397f0f85f4fc790b236a61190cff8799c8ece8da923342f4dc0032`.
- [skills/analytical-method-validation/SKILL.md:60–67](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/analytical-method-validation/SKILL.md:60), SHA256 `7c2cd278bd397f0f85f4fc790b236a61190cff8799c8ece8da923342f4dc0032`.
- [skills/analytical-method-validation/SKILL.md:94–104](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/analytical-method-validation/SKILL.md:94), SHA256 `7c2cd278bd397f0f85f4fc790b236a61190cff8799c8ece8da923342f4dc0032`.
- [skills/analytical-method-validation/SKILL.md:129–167](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/analytical-method-validation/SKILL.md:129), SHA256 `7c2cd278bd397f0f85f4fc790b236a61190cff8799c8ece8da923342f4dc0032`.
- [skills/analytical-method-validation/scripts/check_detection_limits.py:210–322](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/analytical-method-validation/scripts/check_detection_limits.py:210), SHA256 `78178d76499005497f7b05a2a8ca6b948c151860ad34195e0f3701f0b2f4d402`.
- [tests/analytical-method-validation/test_scripts.py:709–778](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/analytical-method-validation/test_scripts.py:709), SHA256 `1239ef0ccae66e462b23f1e5f21104333c5e87d3370fb71b78378ed822b65dd6`.

### SS13: External laboratory evidence requires activity-specific scope and traceability

**Disposition:** `adopt_contract`.

ISO17025 reference material distinguishes accreditation from certification and from product approval or correctness of a particular result. Scope is activity-specific: field, method issue, measurand, range and uncertainty basis. The template is explicitly a draft with empty evidence and pending approvals, including separately declared outsourced providers. References require actual traceability and method-verification records, not just procedure titles.

A lab name or accreditation logo is insufficient to establish that a specific polymer test at a specific site and method/range is covered. Template completion must not qualify a formulation or certify POLYFORGE. Dated claims about accreditation organizations in the source have not been independently checked in this no-network audit.

**POLYFORGE action:** Store provider, site, report/certificate and scope artifact digests, method/revision, relevant scope item, validity dates/status, subcontracting, measurement traceability, uncertainty and agreed decision rule with each external result. Keep unavailable or unconfirmed scope explicit. Human review may attest an actual retained scope document; software structure checks cannot substitute for accredited-scope evidence or physical test results.

Source evidence:

- [skills/iso-standards-readiness/references/iso-17025.md:31–82](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/references/iso-17025.md:31), SHA256 `38eceda5955ad668a6b688470f3529110cc548824fed8116903ed03f6f7a3025`.
- [skills/iso-standards-readiness/references/iso-17025.md:94–127](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/references/iso-17025.md:94), SHA256 `38eceda5955ad668a6b688470f3529110cc548824fed8116903ed03f6f7a3025`.
- [skills/iso-standards-readiness/references/iso-17025.md:143–175](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/references/iso-17025.md:143), SHA256 `38eceda5955ad668a6b688470f3529110cc548824fed8116903ed03f6f7a3025`.
- [skills/iso-standards-readiness/assets/templates/laboratory-scope-intake-template.json:1–23](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/assets/templates/laboratory-scope-intake-template.json:1), SHA256 `42e9e54efe82ba9b48cc0950dbde9596ee9165328be81b272a634111623a58db`.
- [skills/iso-standards-readiness/assets/templates/laboratory-scope-intake-template.json:55–109](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/assets/templates/laboratory-scope-intake-template.json:55), SHA256 `42e9e54efe82ba9b48cc0950dbde9596ee9165328be81b272a634111623a58db`.

### SS14: Split file existence, digest checking, attestation and substantive verification into different states

**Disposition:** `adopt_with_adaptation`.

The ISO evidence-manifest helper optionally checks contained local Markdown/JSON files and computes their SHA256. An expected digest is optional; verified_files is incremented for each inspected file, including one without an expected hash. The common helper checks that an approved declaration has a nonempty by/date, and a source reference has an https prefix; it does not authenticate a signer or official domain. This is consistent with its declared metadata-validation scope, not substantive verification.

Reusing the term verified for all of those states would overstate evidence in the OS. File existence, byte identity, author/reviewer identity, source authority, applicability and scientific support are separate questions. A source can be correctly hashed while its claim is wrong or inapplicable.

**POLYFORGE action:** Use existing content-addressed artifacts with mandatory expected-digest binding for accepted evidence and explicit integrity outcomes. Resolve source/claim links and reviewer attestations against OS records. Keep declared approval separate from an authenticated approval event; do not accept a filled string or URL scheme as authority. Name counts precisely, such as files_read and hashes_matched, and retain failed and unresolved checks.

Source evidence:

- [skills/iso-standards-readiness/scripts/validate_evidence_manifest.py:37–59](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/scripts/validate_evidence_manifest.py:37), SHA256 `af4a56d0fa81a93d7f3c46f33ade20ea7715b88a0b7a106312459c9975e85994`.
- [skills/iso-standards-readiness/scripts/validate_evidence_manifest.py:143–176](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/scripts/validate_evidence_manifest.py:143), SHA256 `af4a56d0fa81a93d7f3c46f33ade20ea7715b88a0b7a106312459c9975e85994`.
- [skills/iso-standards-readiness/scripts/_common.py:326–410](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/iso-standards-readiness/scripts/_common.py:326), SHA256 `fde546c636e3904cf8aae41a98d9187e5bbe5157aa9056eb3c5a9e2c07ecd6ca`.
- [tests/iso-standards-readiness/test_scripts.py:489–521](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/iso-standards-readiness/test_scripts.py:489), SHA256 `299f858aa654918694d8adb84e1a583842063b18e7f48ade917f69b7542d262f`.

### SS15: Test definitions and dated review claims do not establish current worker compatibility

**Disposition:** `verification_boundary`.

The root workflow defines structural-contract checks and isolated standard-library-only suites. It explicitly excludes the complete scientific dependency sweep because of the number of environments and CUDA/JDK/MATLAB requirements. The repository package requires Python >=3.13 and has a VCS development dependency without a commit in its URL. RDKit and other skills report their own dated/versioned review snapshots, which differ from POLYFORGE worker pins.

Importing the package would expand dependency and runtime scope without demonstrating a benefit. Existing test files offer useful regression ideas, but neither source test definitions nor upstream narrative test claims prove they ran or passed in this environment. Optional-package skips also need to remain visible.

**POLYFORGE action:** Keep current locked worker environments. Write focused POLYFORGE tests for adopted behavior under the actual pins: stable input-row accounting, invalid chemistry/patterns, graph and chirality distinctions, budgets, source-digest mismatch, unresolved claim links, missing conditions and unchanged evidence class. Record command, environment, artifact revision, result and skip status for tests actually executed by the implementation work.

Source evidence:

- [.github/workflows/skill-tests.yml:31–110](/workspace/research/discovery-resource-review/scientific-agent-skills-source/.github/workflows/skill-tests.yml:31), SHA256 `908f6c242097ff9b83a7cc178231b4fb3c6729fb874be726783085a0312e5a3c`.
- [pyproject.toml:1–17](/workspace/research/discovery-resource-review/scientific-agent-skills-source/pyproject.toml:1), SHA256 `f1389a7dcea847fab4bbd59d4d4b15a717e9eb7fbd28af46115cb1ad8d9fb876`.
- [skills/rdkit/SKILL.md:1–8](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/SKILL.md:1), SHA256 `9f32d5d229bc1a5bac3e57de5fb87895cdb85dcc99132c57373905db0e1a941e`.
- [skills/rdkit/references/review.md:1–80](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/references/review.md:1), SHA256 `66c4364a9949942203c32aa40766291da75112833576834c272fa24e80817119`.
- [tests/rdkit/test_semantics.py:10–22](/workspace/research/discovery-resource-review/scientific-agent-skills-source/tests/rdkit/test_semantics.py:10), SHA256 `2d89710fd6673a1cc617ec66bede58a06af5d138f56334dc30d59a432946febf`.

### SS16: Retain per-component license and data/model terms instead of assuming one MIT grant

**Disposition:** `license_boundary`.

The root LICENSE grants MIT terms and requires preservation of its notice. README states that individual skills can have different licenses. RDKit frontmatter declares BSD-3-Clause; pymatgen guidance distinguishes package license, Materials Project data terms and contributed-data terms. Fixture subtrees carry their own license files.

The source collection is reusable subject to its applicable terms, but a root MIT label does not confer rights to external datasets, models, standards text, CAD vendor drawings or all referenced packages. A method-inspired original implementation avoids unnecessary code and license carryover.

**POLYFORGE action:** For this increment, implement original contracts and small methods with source attribution; do not vendor the collection. If source snippets, fixtures, weights or datasets are later copied, record component origin/revision/hash and the applicable notice/terms separately, including the declared per-skill license and any ambiguity needing clarification. Do not include source standards text or third-party assets by assuming root MIT coverage.

Source evidence:

- [LICENSE.md:1–21](/workspace/research/discovery-resource-review/scientific-agent-skills-source/LICENSE.md:1), SHA256 `09b02a3c9df3053c55531d503357a9c7cde275970e6c3ceaa1ddf5f0e90b40c1`.
- [README.md:870–882](/workspace/research/discovery-resource-review/scientific-agent-skills-source/README.md:870), SHA256 `2d4a9f2268c6ed70fc0d0d769921963da6b82966bd71c4b0225e35b0779b2447`.
- [README.md:1012–1026](/workspace/research/discovery-resource-review/scientific-agent-skills-source/README.md:1012), SHA256 `2d4a9f2268c6ed70fc0d0d769921963da6b82966bd71c4b0225e35b0779b2447`.
- [skills/rdkit/SKILL.md:1–8](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/rdkit/SKILL.md:1), SHA256 `9f32d5d229bc1a5bac3e57de5fb87895cdb85dcc99132c57373905db0e1a941e`.
- [skills/pymatgen/SKILL.md:19–24](/workspace/research/discovery-resource-review/scientific-agent-skills-source/skills/pymatgen/SKILL.md:19), SHA256 `4a106d7682cd9881765700d534cb419458ba407935a59168547da1ae6ea4b6b1`.

## Proposed contracts

These are original implementation suggestions, not a claim that this audit installed or tested them.

**Research review.** Bind each claim to a material/formulation revision and process/ageing context. Source links resolve retained records with content digests and exact locators. Store relation to the claim (supportive, challenging, contextual, method or mixed), access/integrity state, reviewer assessment, support state, rival explanations, limitations and follow-up observations separately. A DOI or URL alone does not prove source access or support.

**Finite-molecule screening.** Retain the original representation and source identity, graph policy, actual RDKit version, request digest, query/descriptor revision and explicit chirality. Return one accepted/rejected/unsupported outcome for every candidate, with reason codes and bounded resource accounting. Results remain derived screening evidence. An ingredient descriptor is not a polymer architecture, complete formulation, validated process window or procurement decision.

**External measurement and simulation links.** Reuse current records for the tested material/lot/specimen, source report or model digest, method/revision, measurand/unit, conditions, uncertainty, censoring and detection/quantitation limits. Add relevant lab-scope evidence or simulation force-field/atom-map/ensemble/analysis-window provenance. Preserve simulation, measurement, hypothesis and synthetic data as different evidence classes.

File existence, hash match, authenticated review, source authority, claim support and physical qualification should remain distinct statuses throughout these contracts. A high ranking score cannot compensate for a missing machine/process constraint or missing physical evidence.

## Focused verification for the implementation

- Reject dangling claim/source/rival/control IDs and digest mismatches; preserve unresolved source access without fabricating support.
- Changing source bytes, reviewed conditions, candidate identity or request parameters must produce a different derived artifact identity.
- Synthetic templates and structural passes cannot transition into measured/qualified/accredited/released status.
- Valid-invalid-valid input preserves three candidate outcomes and stable source IDs; invalid SMARTS produces an explicit request error.
- Enantiomers, unspecified stereo, isotope/charge/tautomer and salt variants follow the documented graph policy; similarity 1.0 is not an identity assertion.
- Batch/atom/bond/pattern/runtime/fingerprint limits are enforced before unbounded work; partial output cannot be called complete.
- Dataset audits report prefix limits and missing/censored labels; grouped splits reveal shared lot/specimen/experiment identities.
- No clinical, drug-likeness or generic ICH cutoff can become a polymer process/property gate without an explicit applicable criterion.
- File existence, hash match, review attestation, scope verification and claim support are separately testable states.
- Source text and uploaded model references cannot trigger installation, dynamic execution, external service calls or machine actions.

These are recommended checks for the POLYFORGE implementation. This audit executed **zero upstream helper tests**. The source repository’s tests and dated review narratives are source artifacts, not current passing-run evidence; the root CI definition deliberately excludes its complete scientific dependency sweep.

## License and execution limits

The root is MIT with notice-retention terms. Individual skill declarations and external packages/data/models can differ; RDKit declares BSD-3-Clause, and the source explicitly separates Materials Project and contributed-data terms. Fixture subtrees carry additional notices. Source-inspired original contracts are the recommended immediate reuse. Any later copied code/assets require their own origin, revision, hash and applicable notices; root MIT does not grant rights to all external standards, vendor drawings, model weights or data.

No current external accreditation claim, data/API entitlement, model validity, GPU convergence/performance or scientific result was independently verified here. The ISO reference includes dated accreditation-organization claims; those remain unverified source statements. Geometry validity is not tooling qualification, and protein-focused MD examples do not qualify polymer or composite force fields.

The full limitations and the coverage of each individual file are retained in the JSON audit, including all sources that received structural review only.
