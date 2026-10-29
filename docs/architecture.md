# Orphic Systems — Materials Discovery and Formulation Architecture

**Design revision:** 0.6  
**Prepared:** 2026-10-27, America/Toronto  
**Updated:** 2026-10-27, America/Toronto  
**Scope:** scientific research, polymer design, formulation, simulation, experimental learning, and manufacturing transfer for plastics, silicones, and other polymeric materials; manufacturing profiles for injection molding, blow molding, and the additional forming and curing routes required by engineering and semiconductor materials.

**Status:** architecture and implementation specification, now accompanied by a bounded standalone Python reference core. Section 17 records implemented evidence normalization, fictional cure simulation, sequential discrepancy calibration and software verification. All demonstration observations and material parameters are synthetic; no physical experiment, qualified process or deployed discovery capability is claimed. Integration with State-Ledger, NCP, and GaugeLink uses the previously described responsibilities of those systems; their current code was not audited or modified. Architecture choices and physical campaign definitions remain recommendations. Published findings and executed software results are identified separately.

**Current application focus:** packaging made from PET, HDPE, PP, PS, and LDPE; precision and semiconductor-equipment components involving PFA, PTFE, FEP, PVDF, PEEK, PI, PAI, PEI, LCP, PC, POM, PP, HDPE, and PVC/CPVC; electronic packaging involving epoxy molding compounds, polyimides, silicones, and cyanate ester systems; and multilayer or sheet-based structures with application-specific barrier, tie, dissipative, or structural layers, including EVOH and PETG where supported. Section 12 adds the manufacturing architecture, including adjacent forming processes. The shared scientific and evidence contracts remain applicable across these domains.

The manufacturing design unit is **a specified part or assembly, a material grade/formulation, a tool and machine configuration, a process route, and its acceptance evidence**. Material-family names are catalog entry points; qualification belongs to the exact grade, form, process, and intended service.

Section 13 adds a silicone and specialty-polymer workstream covering LSR molding, seals/gaskets, compounding, medical and food-contact qualification, data rights, supplier alternatives and a proposed commercial pilot. It treats Notation/Bespoke Polymer as a future development option rather than an existing production or certification capability.

Section 14 adds Ottawa–Kanata photonics and electronics to the commercial research ranking, with source-qualified account hypotheses, manufacturing-capability checks, scoped qualification requirements, funding eligibility and a proposed first pilot. It preserves the packaging, high-purity, silicone and formulation workstreams. The ranking allocates discovery effort; it does not establish customer demand or authorize a facility investment.

Section 15 adds direct-sale catalog products and configurable families: cable-entry parts, enclosures, connector accessories, wire management, ESD packaging and sensor housings. It defines SKU/configuration claims, tooling and inventory decisions, channel economics and a proposed catalog pilot on the shared scientific platform.

Section 16 evaluates the Kanata supply memo and adds measurement/fixture services, a role-defined Orphic logistics/evidence service, chemical-declaration records and a demand-led manufacturing sequence. It corrects economic-data denominators and funding assumptions while keeping each service or product tied to demonstrable capability.

Section 17 specifies the chemical-engineering research, development and production program: family-specific physics, scientific data transformation, mixture and process experiments, recursive simulation/testing, uncertainty and production transfer. It records the companion reference implementation and its held-out synthetic model failure as well as the passing software checks.

## 1. Intended system

Build a materials research system that translates a performance requirement into a traceable sequence of research questions, candidate materials, formulations, computations, experiments, and verification decisions. The resulting product should be a **material definition plus a process specification and an evidence package**.

The system has five cooperating capabilities:

| Capability | Responsibility | Output |
|---|---|---|
| Research engine | Retrieve sources, extract claims, compare results, identify missing evidence, formulate competing hypotheses | Source-linked knowledge and research questions |
| Scientific compiler | Resolve scientific meaning, check quantities and constraints, bind operations to available capabilities | Versioned intermediate representations and executable plans |
| Formulation and design engine | Search ingredient choices, molecular structures, quantities, and processing conditions | Feasible candidates, predictions, and tradeoffs |
| Experimental learning engine | Select informative measurements, collect observations, compare hypotheses, update models | New evidence, updated models, revised uncertainty |
| Manufacturing transfer engine | Evaluate lots, equipment, scale, process variability, and application performance | Qualified operating windows and scoped acceptance decisions |

An LLM is useful for research language, extraction, explanation, and proposing structured work. Scientific calculations, constraint checking, job execution, and verification should run through typed tools with retained inputs and outputs.

### Evidence that the components are practical

The following are bounded precedents, each with a specific demonstrated scope:

| Precedent | Published capability | Boundary |
|---|---|---|
| CRIPT | A polymer data model connecting materials, processing, computations, and data | A data model does not supply validated predictive models for every chemistry. [CRIPT (2023/02), data model](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=935334) |
| XDL | Compilation of chemical procedures with a compatible hardware graph | Polymer mixing, extrusion, molding, and testing require supported operations and equipment bindings. [XDL (accessed 2026/10), compilation](https://croningroup.gitlab.io/chemputer/xdl/usage/compile_xdl.html) |
| Polybot | Automated formulation, coating, postprocessing, and optimization of electronic polymer films | Evidence concerns the investigated films, equipment, and measurements. [Polybot (2025/02), abstract and results](https://www.nature.com/articles/s41467-024-55655-3) |
| SPACIER | Molecular simulation integrated with Bayesian polymer design and experimental confirmation for optical polymers | A demonstration for specific materials and optical properties. [SPACIER (2025/01), abstract](https://www.nature.com/articles/s41524-024-01492-3) |
| Autonomous Formulation Lab | Automated preparation and structural measurement of liquid formulations, guided by active learning | Demonstrates a formulation research loop within its experimental domain. [AFL (2025/06), abstract](https://www.nist.gov/publications/autonomous-agent-soft-material-structural-optimization-and-discovery) |

These results support engineering a modular system. They do not establish universal prediction of arbitrary industrial polymer performance.

## 2. The scientific object: a material in context

### 2.1 Proposed foundational rules

1. A structural representation describes a material at a declared level of detail.
2. A formulation specifies ingredients and amounts on explicit bases.
3. A process transforms material state and produces an actual batch.
4. A specimen is a physical sample with preparation and conditioning history.
5. A measured property belongs to a specimen, method, and set of conditions.
6. A prediction belongs to a model revision, input snapshot, and applicability domain.
7. A verification decision belongs to specified evidence and a criterion revision.

A useful model interface is

\[
p(y\mid s,d,c,h,q,e,\mathcal D),
\]

where \(s\) denotes chemistry, \(d\) molecular/architectural distributions, \(c\) formulation composition, \(h\) processing history, \(q\) measurement protocol, \(e\) environmental or operating conditions, and \(\mathcal D\) the retained training evidence. This is a proposed interface; it does not assert that all inputs are observable or that a model can identify every physical mechanism.

For dynamic processing, a complementary state-space representation is

\[
z_{t+1}=F_{\theta}(z_t,u_t,e_t)+\eta_t,
\qquad
y_k=H_{\theta}(z_{t_k},q_k)+\epsilon_k.
\]

Here \(z\) can include latent cure state, morphology, thermal state, or dispersion; \(u\) is the applied process; and \(H\) describes the observation. A family module defines the actual equations, variables, identification assumptions, and validation domain. Recording a variable does not make it identifiable from available measurements.

### 2.2 Representation layers

CRIPT explicitly addresses distributions, microstructure, and process history in polymer data. BigSMILES provides a polymer-oriented notation for stochastic structures. Generative BigSMILES adds information for generating molecular ensembles, including molecular-weight distributions and connection probabilities. [CRIPT (2023/02), introduction and data model](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=935334); [BigSMILES (2019/09), original paper](https://dspace.mit.edu/entities/publication/65f370c7-97e8-483c-80a8-9a92b6b73006); [Generative BigSMILES (2024/01 issue), abstract](https://pubs.rsc.org/en/content/articlehtml/2024/dd/d3dd00147d).

Use those representations as fields within a larger material record:

| Layer | Recommended fields |
|---|---|
| Molecular constituents | Monomers, repeat units, end groups, reactive functionality, chemical identifiers |
| Polymer ensemble | Molecular-weight distributions, copolymer composition, sequence information, branching, tacticity, topology, assumptions |
| Supplied ingredient | Supplier, grade, specification revision, known composition, carriers, fillers, active concentration |
| Physical lot | Lot identifier, certificate, receipt/storage history, incoming measurements |
| Formulation | Ingredient revisions, amounts, denominator, nested ingredient composition, intentional unknowns |
| Processing | Ordered operations, equipment, actual time series, deviations, thermal and mechanical history |
| Specimen and measurement | Geometry, orientation, conditioning, method revision, calibration, raw data, uncertainty |

Preserve different representations of the same intended material, with their conversion procedures and limitations. A repeat-unit string, an ensemble generator, a coarse-grained configuration, and a commercial grade record have different semantics.

Recent fragment-based research reports prediction across small molecules, homopolymers, and component-defined polyester, epoxy, and vitrimer formulations. It supports investigating representations beyond one repeat unit, within its reported benchmarks. [CGMNet (2026/10), abstract](https://www.nature.com/articles/s41524-026-02357-7).

## 3. Shared architecture

```mermaid
flowchart TD
    R["Literature and supplier sources"] --> E["Material registry and evidence ledger"]
    Q["Performance requirements"] --> C["Scientific compiler"]
    E --> C
    C --> M["Models and simulation workers"]
    C --> O["Formulation and experiment optimizer"]
    M --> O
    O --> P["Validated experiment plans"]
    P --> N["NCP execution"]
    N --> L["Laboratory and manufacturing"]
    L --> V["Observations and verification"]
    V --> E
    E --> O
```

The diagram separates semantic responsibilities. Initial deployment can use one service plus isolated workers; distribution should follow workload and operational requirements. The canonical contracts should be the same in either deployment.

### 3.1 Extension of the existing substrate

| Existing architectural role | Proposed materials extension |
|---|---|
| State-Ledger | Material and formulation revisions, immutable observations, claims, lineage, verification receipts |
| NCP | Research operations, compilation, job dispatch, worker status, MCP/CLI tools, execution records |
| GaugeLink | Instrument acquisition with device/configuration/calibration references |
| Python scientific workers | Extraction, chemistry representations, model training, optimization, simulation preparation, analysis |
| Rust kernel/services | Contract validation, deterministic constraint checks, digests, execution transitions, scheduling interfaces |
| Industrial Twin | Equipment configuration, process context, simulated state, batch and specimen views |
| Existing ingestion/indexing system | Papers, permitted datasets, supplier documents, raw measurements, technical search |

GaugeLink retains its acquisition role. Equipment actuation is a separately registered capability with its own adapter and execution semantics. A disconnected instrument, a simulation failure, an interrupted physical operation, and a scientifically unsuccessful experiment should have distinct outcomes.

### 3.2 Storage and authority

Recommended storage responsibilities:

- A ledger-controlled relational store holds identities, revisions, relationships, campaign state, and acceptance decisions.
- Retained object files hold original documents, instrument exports, curves, spectra, images, simulation trajectories, and model artifacts.
- Search indexes, embeddings, graph projections, and analytical tables are rebuildable views.
- Workers receive immutable input snapshots and return result packages for validation and ingestion.

Use the existing authoritative store where it meets these contracts. PostgreSQL plus retained object storage is a suitable proposed implementation target; a graph projection can support scientific traversal without becoming a competing source of record.

For interchange, map provenance to W3C PROV-O and quantities to QUDT where practical. PROV-O defines interoperable provenance concepts; QUDT distinguishes quantity kinds, units, and dimensions. Formulation denominators and measurement protocols still require domain fields. [PROV-O (2013/04), abstract](https://www.w3.org/TR/prov-o/); [QUDT (accessed 2026/10), overview](https://www.qudt.org/pages/QUDToverviewPage.html).

## 4. Identity and evidence contracts

### 4.1 Core entities

| Entity | Meaning | Required links |
|---|---|---|
| MaterialDefinition | Intended chemical/ensemble definition | Representations, assumptions, source claims |
| MaterialGrade | Commercial or internally specified product | Definition, supplier, specification revision |
| MaterialLot | Actual received or produced material | Grade, lot evidence, inventory state |
| FormulationRevision | Designed ingredient combination | Ingredient revisions, amounts, quantity bases |
| ProcedureRevision | Intended processing or measurement procedure | Operations, endpoints, required capabilities |
| RequirementRevision | Performance and commercial objectives | Methods, conditions, acceptance criteria |
| CampaignRevision | Search domain and learning strategy | Requirements, permitted inputs, budgets, models |
| CompiledPlan | Bound, validated executable plan | Compiler revision, capability snapshot, dependencies |
| Execution | One actual attempt | Plan, runtime, actual inputs, receipts, deviations |
| MaterialBatch / Specimen | Actual outputs and samples | Parent lots/batches, preparation, labels, conditioning |
| EvidenceArtifact | Retained source, raw data, or derived result | Content identity, origin, acquisition/ingestion times |
| Claim | Interpreted assertion with scope | Supporting/conflicting evidence, assumptions |
| Verification | Evaluation against a criterion | Evidence revisions, criterion, evaluator, result |

### 4.2 Identities that must remain separate

`operation_id` identifies the intended activity; `plan_revision_id` identifies its compiled implementation; `execution_id` identifies an attempt; `evidence_id` identifies retained content; `claim_id` identifies an assertion; and `verification_id` identifies an assessment.

A retry creates another execution. Reanalysis creates another derived result. A corrected extraction supersedes a claim revision while retaining the original source. A verification references the exact evidence it evaluated.

Maintain three independent evidence dimensions:

| Dimension | Examples |
|---|---|
| Origin | Literature report, supplier specification, local measurement, simulation, model prediction, explicit assumption |
| Assessment | Unreviewed, checked, reproduced, rejected, inconclusive |
| Applicability | Particular composition, process, test conditions, lot population, equipment, and scale |

Simulation output remains simulation output after review. A local measurement can be authentic and still lack the context needed for a proposed comparison. A content digest establishes content identity; it cannot establish chemical truth or sample authenticity.

AiiDA distinguishes data-production provenance from workflow provenance. Its data lineage is acyclic, while workflow relationships can contain cycles. Preserve this distinction when representing iterative discovery. [AiiDA (accessed 2026/10), provenance concepts](https://aiida.readthedocs.io/projects/aiida-core/en/stable/topics/provenance/concepts.html).

## 5. The scientific compiler

### 5.1 Inputs and intermediate representations

The compiler accepts forms, structured files, or natural-language proposals and resolves them into linked, typed records:

`RequirementSpec`, `MaterialSpec`, `FormulationSpec`, `ProcedureSpec`, `MeasurementSpec`, `CampaignSpec`, and `ExecutionPlan`.

A requirement such as “a flexible, durable, economical silicone” must become explicit property targets, test methods, operating conditions, cost definitions, and priority rules before optimization can interpret success. Missing information can remain unresolved in a research draft; executable plans require their necessary dependencies to be bound.

### 5.2 Compiler passes

| Pass | Work performed | Reviewable result |
|---|---|---|
| Parse and resolve | Extract fields; resolve aliases, grades, methods, and versions | Structured draft with source spans |
| Type and quantity check | Check quantity kind, unit, basis, denominator, missing values | Diagnostics with explicit conversions |
| Chemistry and formulation check | Apply family rules and documented compatibility constraints | Feasible domain and unresolved chemistry |
| Evidence and model check | Check available support, applicability, assumptions, missing observations | Evidence requirements and model eligibility |
| Design planning | Construct candidate search, simulations, tests, and dependency structure | Campaign and operation plan |
| Backend binding | Match software/hardware capabilities to required operations | Supported lowering or explicit unsupported operation |
| Schedule and package | Allocate resources and produce concrete jobs or manual protocols | Execution package and specimen plan |
| Seal | Record inputs, contracts, versions, assumptions, and digests | Reproducible plan manifest |

Quantity validation must go beyond dimensional analysis. Total formulation mass fraction and active-polymer mass fraction are both dimensionless but use different denominators. “phr” requires a declared resin/rubber basis. Matching MPa units does not make measurements from different protocols interchangeable.

### 5.3 Example campaign object

The following is an **illustrative schema sketch**. The targets and identifiers are invented examples, and the unresolved references make it unsuitable for execution. It is not a validated formulation or a laboratory recipe.

```yaml
schema: orphic.materials.campaign/0.1
id: example:campaign:elastomer
status: draft
material_family: silicone.addition_cure
catalog_snapshot_ref: example:catalog:revision-1
requirement:
  objectives:
    - property: tensile_strength
      target: {min: 5.0, unit: MPa}
      measurement_spec_ref: example:measurement:tensile-r1
    - property: elongation_at_break
      target: {min: 300.0, unit: percent}
      measurement_spec_ref: example:measurement:tensile-r1
    - property: material_cost_per_mass
      direction: minimize
      unit: CAD_per_kg
      price_snapshot_ref: example:prices:r1
search_space:
  ingredient_set_ref: example:ingredient-catalog:r1
  composition_basis: mass_as_supplied
  composition_constraint: sum_mass_fractions_equals_one
  process_domain_ref: example:process-domain:r1
  family_constraint_ref: example:silicone-constraints:r1
evidence_policy:
  preserve_origin: true
  require_model_revision_for_predictions: true
  require_specimen_lineage_for_measurements: true
execution:
  adapter: manual_lab_protocol
  capability_snapshot_ref: unresolved
```

The compiler should generate clear messages such as “measurement protocol unresolved,” “functional-group concentration missing,” or “selected optimizer cannot express this constraint.” These messages identify the dependency to resolve. They should not quietly relax the specification.

### 5.4 Outputs

Supported outputs can include computational job bundles, experiment tables, material procurement lists, specimen labels, human-readable procedures, test plans, and machine instructions for qualified adapters. XDL provides a useful compilation precedent for compatible chemical operations. Its operation coverage should be checked explicitly before using it as a backend. [XDL (accessed 2026/10), compilation](https://croningroup.gitlab.io/chemputer/xdl/usage/compile_xdl.html).

**Compilation establishes conformity to encoded contracts. Material performance requires empirical evidence under the intended conditions.**

## 6. Material-family modules

Use a common interface with distinct family schemas, models, procedures, and acceptance criteria. The fields below are proposed adapter requirements, not assertions that one model can predict all listed outcomes.

| Family module | Recommended design variables and state | Candidate outputs and observations |
|---|---|---|
| Thermoplastic compounds | Resin grade, molecular/grade descriptors, blend fractions, fillers, additives, drying, compounding, molding, cooling | Flow behavior, tensile/impact response, dimensional change, morphology, aging |
| Silicone elastomers | Functional-group distribution, base and crosslinker grades, filler, catalyst/inhibitor specification, cure history | Cure progression, viscosity, modulus, elongation, tear, compression response, aging |
| Other thermosets | Reactive equivalents, conversion, cure program, filler, network descriptors | Cure kinetics, thermal response, shrinkage, fracture and mechanical behavior |
| Coatings, adhesives, sealants | Binder, carrier, additives, substrate preparation, application and drying/cure | Adhesion, rheology, film formation, durability |
| New-polymer synthesis | Monomer structures, feasible reaction families, catalysts, chain architecture, intended ensemble | Route candidates, synthesized distributions, characterization, performance |

Silicone cure mechanisms should have distinct subprofiles. Manufacturer documentation distinguishes platinum-catalyzed addition chemistry and peroxide-based curing, so one undifferentiated “silicone ratio” field would lose essential context. [Gelest Vinyl Silicones (accessed 2026/10), overview](https://technical.gelest.com/brochures/reactive-silicones/vinyl-functional-polymers/).

### 6.1 Silicone quantity semantics

For an addition-cure profile, define \(q_{H,i}\) and \(q_{V,i}\) as moles of reactive Si–H and vinyl groups per unit mass of ingredient \(i\), **as supplied**. Given ingredient masses \(m_i\), accounting gives

\[
r_{H:V}=\frac{\sum_i m_i q_{H,i}}{\sum_i m_i q_{V,i}}.
\]

The compiler must verify the basis of each concentration. Convert from active-polymer basis when necessary, and avoid applying the active fraction twice. Undefined or zero reactive-vinyl totals require an explicit diagnostic for this ratio.

A commercial A:B mass ratio is a different quantity. Gelest describes nominal hydrosilylation stoichiometry and formulation-dependent departures in filled systems; therefore \(r_{H:V}=1\) must not become a universal correctness rule. [Gelest Hydride Silicones (accessed 2026/10), addition cure](https://technical.gelest.com/brochures/reactive-silicones/hydride-functional-polymers/).

The ratio calculation checks material accounting. Network structure, cure conversion, and final performance still require suitable models and measurements. Preserve terminal versus pendant functionality, supplied filler content, catalyst product versus active metal concentration, and actual thermal history as distinct fields.

### 6.2 Nested formulations

An ingredient may itself be a formulation: a filled silicone base, catalyst dispersion, additive masterbatch, or resin solution. Represent this recursively, with declared composition and unknown fractions. Do not double-count a filler already contained in a purchased base. Missing supplier composition must remain missing; a compatible model can use grade identity without inventing molecular detail.

The nested composition graph must be acyclic. On a declared basis, known constituent fractions plus an explicitly represented unresolved remainder must close within the stated tolerance or bounds. An unresolved fraction is never implicitly zero. Keep supplied-product composition and active-component composition distinct during expansion.

### 6.3 Formulation design and new chemistry

Provide two search backends behind the same campaign contract:

- **Formulation/process search:** select known ingredients, quantities, and process settings.
- **Molecular/route search:** propose chemical structures and synthetic routes, then connect resulting material definitions to formulation and process evaluation.

For molecular search, retain synthetic feasibility as a separate assessment from representation validity. A syntactically valid structure is only one necessary property of a useful candidate. A 2025 ROP study is a relevant precedent for coupling virtual forward synthesis, property prediction, and experimental follow-up within a specified chemistry. [Kern et al. (2025/06), abstract and workflow](https://www.nature.com/articles/s41524-025-01683-6).

## 7. Scientific models and decisions

### 7.1 Use a portfolio of models

| Model class | Proposed responsibility | Qualification requirement |
|---|---|---|
| Deterministic accounting and constraints | Mass closure, concentration bases, reactive equivalents, inventory and equipment bounds | Unit-aware known-answer checks and explicit tolerances |
| Empirical statistical models | Predict responses within experimentally covered formulation/process domains | Prospective error, uncertainty calibration, and comparison with simpler baselines |
| Molecular and coarse-grained simulation | Investigate candidate mechanisms or estimate selected observables | Force-field/representation coverage, numerical diagnostics, comparison with appropriate measurements |
| Process/continuum models | Flow, cure, heat transfer, deformation, and equipment-dependent responses | Identifiable parameters, observed boundary conditions, domain validation |
| Learned structural models | Reuse molecular/ensemble features where supported by data | Family-aware evaluation and applicability assessment |
| Research LLM | Source extraction, question formulation, tool planning, explanation | Traceable source support and deterministic checking of structured outputs |

RDKit supplies molecular parsing, descriptors, and substructure operations. RadonPy automates polymer MD workflows; LAMMPS provides particle-simulation capabilities. These are reusable technical foundations, with scientific validity determined by the chosen model and application. [RDKit (accessed 2026/10), getting started](https://www.rdkit.org/docs/GettingStartedInPython.html); [RadonPy (accessed 2026/10), README](https://github.com/RadonPy/RadonPy); [LAMMPS (accessed 2026/10), overview](https://docs.lammps.org/Intro_overview.html).

Select computational effort by the scientific decision. A descriptor calculation, a surrogate prediction, an MD trajectory, and a manufacturing trial answer different questions. Preserve the possibility that a simulation is uninformative for the target property.

### 7.2 Formulation optimization

Let \(x=(z,w,p)\), where \(z\) selects ingredient identities, \(w\) specifies composition, and \(p\) specifies the process. For total mass fractions,

\[
w_i\geq0,\qquad \sum_i w_i=1.
\]

Define a feasible set \(\mathcal F\) from the canonical family, inventory, and equipment constraints. Model the required outcomes jointly where justified, and compare candidates using a Pareto set or an explicitly approved utility. An illustrative objective is

\[
\min_{x\in\mathcal F}
\bigl(\operatorname{cost}(x),\operatorname{cycle\ time}(x),
-\operatorname{durability}(x)\bigr),
\]

subject to property requirements expressed under fixed methods and conditions. If using a probability-of-compliance constraint, define the required joint event and validate its predictive calibration; do not assume independent properties without support.

BoTorch provides noisy multiobjective acquisition functions, including qLogNEHVI. BayBE documents mixture constraints and limitations in mixed discrete/continuous constraint support. These libraries should receive lowered versions of canonical constraints, followed by independent validation of every returned candidate. [BoTorch (accessed 2026/10), multiobjective optimization](https://botorch.org/docs/multi_objective); [BayBE (accessed 2026/10), constraints](https://emdgroup.github.io/baybe/latest/components/constraints.html).

An optimizer must not weaken a requirement because its chosen backend lacks a representation. Reject that lowering, reparameterize with equivalence checks, or use a capable backend. If a candidate is projected or repaired, assign a new candidate identity and reevaluate it.

### 7.3 Scientific discovery

Add a hypothesis object containing the proposed mechanism, supporting and conflicting evidence, alternatives, predicted observations, discriminating interventions, and criteria for updating confidence.

For example, suppose a formulation has low measured stiffness. Candidate explanations could include conversion, network architecture, dispersion, specimen preparation, or a test artifact. The system should plan measurements that distinguish those explanations. The example defines an investigation structure; it makes no claim that one explanation is established for a particular batch.

An information-directed decision can be written as

\[
x^*=\arg\max_{x\in\mathcal F}
\frac{\mathbb E_y\!\left[
\operatorname{Ent}(H\mid\mathcal D)-\operatorname{Ent}(H\mid\mathcal D,x,y)
\right]}{c(x)},
\]

where \(H\) is the hypothesis variable, \(\operatorname{Ent}(\cdot)\) denotes entropy, and \(c(x)>0\) is the declared experiment cost. The expectation is over the predictive distribution \(p(y\mid x,\mathcal D)\). The notation describes an intended decision rule; a practical implementation may use an approximation or a simpler discriminating-experiment heuristic.

Product improvement, uncertainty reduction, and mechanism discrimination should remain separate decision objectives. A successful predictor does not by itself establish a causal mechanism.

### 7.4 Record why an experiment was selected

Create a versioned `DecisionRecord` with the data snapshot, candidate pool, model and feature revisions, acquisition objective, constraints, pending experiments, selected batch, and rationale. This supports asynchronous work and preserves the information available at decision time.

Nominal recipe variables available before execution and realized conditions observed afterward must be labeled separately. A model used to select the next experiment cannot claim prospective accuracy using future measurements that were unavailable during selection.

## 8. Research ingestion and knowledge

Connect the materials system to the existing ingestion architecture through a versioned source registry. Suggested source classes are papers, permitted datasets, supplier technical documents, certificates, internal notebooks, raw instrument files, and simulation results.

Every extracted claim should retain the source revision, location, material identity, reported conditions, original unit, normalized unit, extraction method, and uncertainty or missingness. Keep source statements distinct from the engine's interpretations. Index contradictory findings as relationships between claims, rather than silently choosing one value.

Use structured filters for chemistry, method, processing, and conditions alongside semantic retrieval. An embedding match can locate a passage; structured records determine whether its result applies to the current question.

Two concrete integration distinctions:

- PoLyInfo contains literature-derived polymer information, including processing and measurement conditions. Its website prohibits bulk downloading/scraping and offers a dataset-access route; plan the connector around permitted access. [PoLyInfo (accessed 2026/10), database and access notice](https://polymer.nims.go.jp/).
- Polymer Genome describes itself as a polymer-property prediction platform. Register it as a prediction service if usable under its access terms, and preserve the prediction origin. [Polymer Genome (accessed 2026/10), platform description](https://www.polymergenome.org/).

Broad source ingestion can progress alongside family-specific experimental qualification. Each source retains its access route, revision, extraction quality, and authorized uses.

## 9. Laboratory execution, learning, and manufacturing

### 9.1 A complete campaign loop

1. Freeze a requirement revision, search domain, and initial evidence snapshot.
2. Compile the campaign into supported computations and experiments.
3. Select a batch with a retained decision record, including references and replicates appropriate to the scientific question.
4. Record actual ingredient lots, amounts, operations, deviations, and instrument receipts.
5. Preserve lineage through batch splitting, blending, rework, aliquots, specimens, conditioning, and destructive tests.
6. Retain raw observations and create derived properties through versioned analysis procedures.
7. Assess data quality and applicability before forming a new training dataset revision.
8. Train candidate models, compare them against retained baselines, and promote only those meeting declared criteria.
9. Update claims, hypotheses, and proposed experiments.
10. Confirm selected materials using evidence reserved for the claimed application or transfer domain.

“Failed to cure,” “not measured,” “below detection,” “instrument fault,” and “aborted run” have different meanings. Preserve those states. A property undefined because no usable specimen formed should not be replaced with an invented numerical value.

### 9.2 Physical execution semantics

Compute retries and physical-operation retries need different handling. Following an interrupted dispense, heat, or mix operation, reconcile receipts and observed equipment state before deciding how to continue. Record uncertain completion explicitly.

Before execution, recheck required capabilities, calibration/configuration references, inventory allocations, and dependencies. Keep model-directed planning separate from low-level equipment control; supported controllers execute their validated procedures.

### 9.3 Verification layers

| Layer | Question answered |
|---|---|
| Contract validation | Are the data and quantity meanings well formed? |
| Feasibility validation | Does the candidate satisfy declared constraints? |
| Execution validation | Did the operation complete, and what actually occurred? |
| Measurement validation | Is the observation traceable and interpretable for its method? |
| Model validation | How accurate and calibrated is the prediction for its claimed domain? |
| Product acceptance | Does the measured material meet the intended requirement? |
| Transfer validation | Does the result hold under the new lot, equipment, scale, or environment? |

State the independence actually achieved: a separate calculation implementation, a held-out experiment, a separate assessor, or external replication. A separate software service is not automatically an independent scientific confirmation.

Each product-acceptance criterion must specify the decision rule, treatment of measurement uncertainty, replicate or population basis, and handling of inconclusive evidence. A noisy point estimate crossing a threshold is insufficient unless the declared rule explicitly justifies that decision. Separate uncertainty about a measured specimen from uncertainty about future batches.

Holdouts should match the claim. Later lots test lot robustness; future campaigns test temporal/campaign generalization; unseen chemistry tests family transfer. Group related specimens to avoid treating descendants of one batch as independent formulation trials. Keep final confirmation evidence out of optimization and model selection.

### 9.4 Manufacturing is another operating domain

Simulation, bench, pilot, and production should initially have distinct domain labels, with their own biases, observables, and process histories. They may support a calibrated multifidelity model, but they do not automatically form a single ladder of accuracy.

A proposed manufacturing package should contain the material specification, acceptable ingredient grades, formulation revision, processing window, measurement methods, quality criteria, supported equipment/domain, and transfer evidence. Preserve actual lot and batch histories after release so that new production observations can trigger investigation, recalibration, or a revised operating window.

## 10. Implementation plan and deliverables

### 10.1 Build and audit together

Run the following tracks around one contract set. Dependency order remains explicit, while ingestion, family modeling, and verification development proceed concurrently.

| Track | Concrete deliverable | Evidence of completion |
|---|---|---|
| Canonical contracts | Versioned schemas, identities, quantity types, family extension interfaces | Invalid bases and broken lineage are detected; valid examples round-trip without meaning loss |
| Source and inventory integration | Source registry, permitted imports, grades/lots, source-linked extraction | A retrieved claim resolves to its source and a physical ingredient resolves to its lot evidence |
| Scientific compiler | Parse/check/lower pipeline and capability registry | A specified campaign produces reviewable jobs and diagnostics for unsupported operations |
| Family adapters | Thermoplastic, silicone, and other reactive-system profiles | Each profile declares its variables, constraints, methods, and unsupported cases |
| Computational workers | Descriptor, surrogate, optimizer, simulation, and analysis adapters | Every result names inputs, model/software revision, applicability, and numerical diagnostics |
| Experimental loop | Manual protocol backend, instrument import, specimen lineage, dataset revisions | A real campaign can connect selection, actual execution, measurements, analysis, and update |
| Manufacturing transfer | Process domain records, lot/equipment models, confirmation plans | A transfer claim is assessed using observations from the declared new domain |
| Operator interface | Research, formulation, campaign, evidence, and process views | The operator can trace a displayed claim to supporting observations and its criterion |

Do not measure progress by the number of generated candidates alone. Track source coverage, resolved context, feasible proposals, verified raw-data linkage, predictive calibration, confirmed specification compliance, useful hypothesis discrimination, and robustness under the intended transfer conditions.

### 10.2 Proposed operations

Expose these through NCP's existing operation interfaces and MCP/CLI surfaces:

```text
materials.search_evidence
materials.resolve_definition
materials.register_grade_or_lot
materials.validate_formulation
materials.compile_campaign
materials.propose_experiments
materials.submit_computation
materials.record_execution
materials.ingest_measurements
materials.derive_properties
materials.evaluate_hypothesis
materials.verify_requirement
materials.compare_candidates
materials.export_material_package
```

Names are proposed interfaces. Each operation should return identifiers and structured records, with human-readable summaries as an additional view. Submission, acquisition, and actuation remain separate capabilities.

### 10.3 Operator workspace

Provide a requirements editor, ingredient/formulation table, process editor, source-linked research view, candidate comparison with uncertainty, experiment queue, specimen lineage view, and evidence inspector. A useful candidate card shows predicted outcomes, domain coverage, violated or unresolved constraints, needed experiments, and measured results where available.

The manufacturing view should display process histories against the model's supported domain, with differences linked to the exact batch and subsequent measurements. User-visible terms should describe material and experiment decisions rather than implementation internals.

### 10.4 Completion boundary

The design is implementable as a modular platform, with scientific qualification established per family, property, process, and operating domain. Completion of a production capability requires actual adapters, data, validated models, experiments, and transfer evidence. This document specifies those contracts and acceptance boundaries; it does not claim that the resulting platform has already been built.

## 11. Source register

Sources were checked for this design on 2026-10-27. Documentation may change; implementation manifests should retain the exact adopted revisions. Labels refer to publication dates where known and access date for living documentation. Descriptions above state the specific evidence used; the architectural synthesis is a proposal.

- **[CRIPT, 2023/02]** Walsh, D. J., et al. “Community Resource for Innovation in Polymer Technology (CRIPT): A Scalable Polymer Material Data Structure.” *ACS Central Science*. [NIST record](https://www.nist.gov/publications/community-resource-innovation-polymer-technology-cript-scalable-polymer-material-data); [author manuscript](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=935334).
- **[BigSMILES, 2019/09]** Lin, T.-S., et al. “BigSMILES: A Structurally-Based Line Notation for Describing Macromolecules.” *ACS Central Science*. [MIT record](https://dspace.mit.edu/entities/publication/65f370c7-97e8-483c-80a8-9a92b6b73006).
- **[Generative BigSMILES, 2024/01 issue]** Schneider, L., Walsh, D., Olsen, B., and de Pablo, J. “Generative BigSMILES: an extension for polymer informatics, computer simulations & ML/AI.” *Digital Discovery*. First published online 2023-11-17. [Article](https://pubs.rsc.org/en/content/articlehtml/2024/dd/d3dd00147d).
- **[CGMNet, 2026/10]** He, J., Mahajan, S., Straight, N., and Li, Y. “Fragment-based representation learning for polymers and heterogeneous formulations.” *npj Computational Materials*, early online article. [Article](https://www.nature.com/articles/s41524-026-02357-7).
- **[Kern et al., 2025/06]** Kern, J., Su, Y.-L., Gutekunst, W., and Ramprasad, R. “An informatics framework for the design of sustainable, chemically recyclable, synthetically accessible, and durable polymers.” *npj Computational Materials*. [Article](https://www.nature.com/articles/s41524-025-01683-6).
- **[Polybot, 2025/02]** Wang et al. “Autonomous platform for solution processing of electronic polymers.” *Nature Communications*. [Article](https://www.nature.com/articles/s41467-024-55655-3).
- **[SPACIER, 2025/01]** Nanjo, S., et al. “SPACIER: on-demand polymer design with fully automated all-atom classical molecular dynamics integrated into machine learning pipelines.” *npj Computational Materials*. [Article](https://www.nature.com/articles/s41524-024-01492-3).
- **[AFL, 2025/06]** Martin, T., McDannald, A., Kusne, A., and Beaucage, P. “An Autonomous Agent for Soft Material Structural Optimization and Discovery.” [NIST publication record](https://www.nist.gov/publications/autonomous-agent-soft-material-structural-optimization-and-discovery); [DOI](https://doi.org/10.1021/acs.chemmater.5c00860).
- **[Gelest Vinyl Silicones, accessed 2026/10]** Gelest. “Vinyl-Functional Silicones.” [Technical documentation](https://technical.gelest.com/brochures/reactive-silicones/vinyl-functional-polymers/).
- **[Gelest Hydride Silicones, accessed 2026/10]** Gelest. “Hydride-Functional Silicones.” [Technical documentation](https://technical.gelest.com/brochures/reactive-silicones/hydride-functional-polymers/).
- **[PoLyInfo, accessed 2026/10]** National Institute for Materials Science. “Polymer Database (PoLyInfo).” [Official database and access notice](https://polymer.nims.go.jp/).
- **[Polymer Genome, accessed 2026/10]** Ramprasad Research Group. “Polymer Genome: Predict.” [Platform](https://www.polymergenome.org/).
- **[RDKit, accessed 2026/10]** RDKit contributors. “Getting Started with the RDKit in Python.” [Documentation](https://www.rdkit.org/docs/GettingStartedInPython.html).
- **[RadonPy, accessed 2026/10]** RadonPy developers. “RadonPy.” [Official repository](https://github.com/RadonPy/RadonPy).
- **[LAMMPS, accessed 2026/10]** LAMMPS developers. “Overview of LAMMPS.” [Documentation](https://docs.lammps.org/Intro_overview.html).
- **[BoTorch, accessed 2026/10]** BoTorch developers. “Multi-Objective Bayesian Optimization.” [Documentation](https://botorch.org/docs/multi_objective).
- **[BayBE, accessed 2026/10]** BayBE developers. “Constraints.” [Documentation checked](https://emdgroup.github.io/baybe/latest/components/constraints.html); [stable documentation entry point](https://emdgroup.github.io/baybe/stable/). The checked constraints URL is the development/latest documentation; production adoption requires a pinned supported release.
- **[XDL, accessed 2026/10]** Cronin Group. “Compile XDL.” [Documentation](https://croningroup.gitlab.io/chemputer/xdl/usage/compile_xdl.html).
- **[AiiDA, accessed 2026/10]** AiiDA team. “Provenance: Concepts.” [Documentation](https://aiida.readthedocs.io/projects/aiida-core/en/stable/topics/provenance/concepts.html).
- **[PROV-O, 2013/04]** W3C. “PROV-O: The PROV Ontology.” [Recommendation](https://www.w3.org/TR/prov-o/).
- **[QUDT, accessed 2026/10]** QUDT. “QUDT Ontologies Overview.” [Documentation](https://www.qudt.org/pages/QUDToverviewPage.html).

## 12. Manufacturing extension: packaging, precision parts, and semiconductor materials

### 12.1 The manufacturing objective

The user's clarified scope centers on polymers and plastics manufactured by injection molding, blow molding, and related forming methods. It also includes high-performance plastics for semiconductor equipment and reactive materials for electronic packaging. These are application and process profiles within the same scientific substrate.

The proposed decision object is

\[
x=(m,f,g,t,r,u),
\]

where \(m\) is a material grade and relevant lot information; \(f\) the formulation; \(g\) the part/assembly geometry; \(t\) the tooling and machine configuration; \(r\) the process route; and \(u\) the processing program. Models estimate part quality, manufacturability, and service performance within a declared domain. Physical trials establish the observations used for qualification.

The final manufacturing package contains the material/formulation specification, part and tool revisions, supported machines, processing window, inspection plan, accepted evidence, and scope of applicability. Research can improve any of these linked elements, including chemistry, recycled-content strategy, geometry, tooling, processing, and measurement.

The initial application profiles are:

| Profile | User-specified material families | Intended product categories |
|---|---|---|
| Containers and closures | PET, HDPE, PP, PS, LDPE | Bottles, jars, caps, fitments, food and personal-care containers |
| Precision equipment components | PEEK, PI, PAI, PEI, PC, POM, PP, HDPE, PVC/CPVC and relevant fluoropolymers | Fixtures, carriers, structural parts, fluid-handling components |
| Semiconductor fluid service | PFA, PTFE, FEP, PVDF and application-specific alternatives | Tubing, valves, linings, wet-process components |
| Electronic packaging | Epoxy molding compounds, polyimides, silicones, cyanate ester systems | Encapsulation, dielectrics, bonding, substrates, thermal interfaces where supported by the formulation |

These categories preserve the requested scope. They are not blanket suitability decisions for every listed material, product, or service condition. Silgan's catalog confirms commercial packaging examples across PET, HDPE, PP, PS, and LDPE. [Silgan Products (accessed 2026/10)](https://www.silganplastics.com/products/).

### 12.2 Separate process routes under a common interface

| Process profile | Intermediate object and process logic | Proposed optimization variables |
|---|---|---|
| Injection molding | A filled and packed cavity followed by cooling/ejection, or a reactive molding cycle where applicable | Injection profile, switchover, hold/pack program, cooling, tool temperature, gates/runners, material preparation |
| Extrusion blow molding | Extruded hollow parison, capture/pinch-off, inflation, cooling and downstream operations | Melt state, extrusion rate, die-gap/parison program, timing, blow sequence, cooling |
| Injection blow molding | Preform injection on a core rod followed by transfer and inflation | Preform and neck geometry, injection history, core condition, transfer, blowing |
| Injection stretch blow molding | Injection-molded preform, thermal conditioning/reheat, deliberate stretching and inflation | Preform design, spatial temperature profile, stretch trajectory, preblow/blow sequence |
| Compression/transfer molding | Charge or compound placement, flow/consolidation, and applicable cure/thermal history | Charge, pressure/displacement trajectory, temperature, cure or consolidation state |
| Extrusion and fabricated assemblies | Profile/tube/sheet formation, cooling, joining, and finishing | Die design, throughput, rheology, thermal history, dimensions, joining procedure |
| Powder forming and sintering | Grade-specific powder preparation, forming, thermal consolidation, finishing | Powder state, forming conditions, thermal cycle, density/defect assessment |
| Coating, dispensing, lamination, cure | Applied film, bondline, encapsulant, laminate, or interface | Surface preparation, quantity/thickness, placement, cure, interfaces, inspection |
| Machining | Material stock with lineage, geometry removal, finishing and cleaning | Stock condition, machining sequence, dimensional and surface verification |

Silgan describes EBM from an extruded parison and lists LDPE, HDPE, and PP among typical resins. Jomar documents IBM products in PP, HDPE, PS and LDPE. Nissei ASB describes the injection, conditioning, stretch-blow and take-out stages of one-step processing. [Silgan EBM (accessed 2026/10), process description](https://www.silganplastics.com/technologies/extrusion-blow-molding/); [Jomar IBM (accessed 2026/10), products](https://jomarcorp.com/injection-blow-molding); [Nissei ASB (accessed 2026/10), one-step process](https://www.nisseiasb.co.jp/en/solutions/1step/).

Route support is a conditional relationship among grade, supplied form, part, equipment, and operating domain. An IBM record does not imply deliberate axial stretch; an ISBM record does. A general “blow moldable” boolean loses necessary meaning.

### 12.3 Injection-molding model and data requirements

Add a `MaterialProcessingCard` that can reference rheology, pressure–volume–temperature data, thermal properties, and relevant orientation, crystallization, or cure models. Retain the measured datasets and fitted-parameter revisions behind each card.

Autodesk documents thermoplastic viscosity models with temperature, shear-rate, and pressure dependence; pvT models; and distinct reactive-viscosity/cure models. Its fill/pack/cool/warp workflow makes the dependency between these analyses explicit. [Autodesk Models (accessed 2026/10), model definitions](https://help.autodesk.com/cloudhelp/2017/ENU/MoldflowInsight/files/GUID-EC0F471C-A2C5-4461-9C83-B62B85936166.htm); [Autodesk Workflows (2026 documentation), analysis sequence](https://help.autodesk.com/cloudhelp/2026/ENU/MoldflowAdviser-CLC-Tutorials/files/GUID-BCD638F5-F3BC-4DC8-AA4F-876BFA6BC43B.html).

Compile the supported analysis sequence against the exact geometry and boundary conditions. Proposed inputs include:

- Part CAD/mesh revision, units, cavities, nominal wall sections, assembly interfaces and critical dimensions.
- Tool revision, gate/runner configuration, vents, cooling circuits, relevant surface state, and sensor locations.
- Machine screw/barrel configuration and usable injection, flow, clamp, and temperature capabilities.
- Ingredient and compound lots, material preparation, nominal recipe and actual blend/condition evidence.
- Requested process profile and actual measured execution history.

Store MFR/MFI with its load, temperature, method, and units. It should not automatically become a complete viscosity curve. Beaumont's technical discussion distinguishes melt-flow-index measurements from the wider rheological behavior needed in molding. [Beaumont (2015/04), melt flow index](https://www.beaumontinc.com/viscosity-part-2-melt-flow-index/).

Proposed responses include part mass, filling balance, sink/short-shot/flash observations, dimensional deviation, warpage, cycle time, and application-specific functions. A closure profile can add sealing, torque, tamper features, and hinge behavior; a precision component can add tolerances, wear, electrical role, and service-state distortion. These targets require defined tests and acceptance rules.

### 12.4 Blow-molding model and data requirements

For EBM, make the parison a versioned intermediate representation with geometry, thickness, temperature, and the available information about its deformation before inflation. Represent the die-gap program and extrusion history separately from the final bottle geometry.

For IBM, preserve injection-stage material history, core/preform geometry, neck finish, transfer and blowing conditions. For ISBM, preserve preform geometry and a spatial thermal description where supported. One-step retained-heat conditioning and separately cooled/reheated preforms need distinct histories. Nissei's process documentation explicitly describes retained injection heat and preform thermal conditioning. [Nissei ASB (accessed 2026/10), injection and conditioning stations](https://www.nisseiasb.co.jp/en/solutions/1step/).

PET preparation should distinguish supplier/as-received condition, dryer setpoints, actual material moisture, and time/history between drying and melting. Novatec describes moisture-related degradation during PET melt processing. Store limits from the applicable grade instructions rather than assigning one universal setting to all PET. [Novatec (reviewed 2026/08), resin drying guidance](https://www.novatec.com/knowledge-center/plastic-drying-knowledge-center/resin-types/).

Proposed bottle/closure responses include:

- Part mass and a wall-thickness map tied to the part coordinate system.
- Neck/finish geometry, capacity, sealing surface, and assembly fit.
- Leak, top-load, burst, drop, squeeze/recovery, or barrier outcomes where relevant to the product.
- Optical and surface observations, elapsed time after manufacture, conditioning, and service exposure.

Treat the closure, liner and container as an assembly when their interactions determine acceptance. A thickness prediction alone cannot establish every assembly or service property.

Accuform's B-SIM is an example of a forming-simulation backend for parison/preform deformation and final wall-thickness distribution. Any adopted adapter should retain the exact software version, material parameters, mesh, conditions, and validation evidence. [Accuform B-SIM (accessed 2026/10), capabilities](https://www.b-sim.com/WebPages/EN/ProductBSIM.html).

### 12.5 Extended manufacturing contracts

Add these records while retaining the original material and evidence identities:

| Record | Required distinctions |
|---|---|
| `ApplicationRequirement` | Function, service environment, critical quality characteristics, test conditions, decision rules |
| `PartDesignRevision` | Geometry, units, coordinate frame, tolerances, assembly interfaces |
| `ToolRevision` | Cavities/stations, geometry, gates or die, cooling, vents, sensor positions |
| `MachineCapabilitySnapshot` | Installed configuration, control modes, supported limits, actual interfaces |
| `MaterialProcessingCard` | Grade/formulation, data sources, fitted constitutive models, applicability ranges |
| `ProcessRouteRevision` | Ordered stages, intermediate objects, allowed transformations, dependencies |
| `ProcessRecipeRevision` | Requested profiles, endpoints, settings, machine/tool binding |
| `ProductionExecution` | Actual attempts, histories, material usage, deviations, counts, outcomes |
| `CycleCavityRecord` | Cycle, shot/station, cavity, tool/machine revision, linked parts or tracked lots |
| `InspectionRecord` | Part/specimen/lot mapping, measurement procedure, raw evidence, uncertainty |
| `QualificationRecord` | Criteria, evidence, uncertainty rule, supported material/process/service domain |

Retain four distinct kinds of value: commanded settings, measured machine signals, estimated material states, and measured part outcomes. For example, barrel-temperature setpoint, measured barrel temperature, estimated melt temperature, and part temperature are separate fields.

Likewise, hydraulic, plastic/specific, and cavity pressure must have different semantic types even if their numerical units match. RJG explains these pressure locations and their relationships; a conversion at the machine does not supply a direct cavity measurement. [RJG (accessed 2026/10), pressure definitions](https://rjginc.com/hydraulic-specific-and-cavity-pressure/).

A signal record should carry quantity kind, units, sensor/source location, sampling/time basis, quality flags, calibration/configuration reference, and any conversion model. Align traces to the actual cycle/cavity where supported, and preserve missing or ambiguous lineage explicitly.

For a PET container, genealogy may pass through resin lot, compound/preform lot, preform injection cavity, storage/conditioning, blow station, final container lot, and inspected samples. Preserve only the granularity actually observed; do not invent a one-to-one preform-to-bottle mapping when the line only tracks batches.

### 12.6 Research and optimization across manufacturing scales

Keep molecular models, forming models, finished-part models, and statistical production models as compatible workers. Each model declares its inputs, outputs, assumptions, domain, and evidence of validity.

The selection loop can investigate material substitution, additive or filler combinations, process robustness, geometry changes, tool changes, degradation mechanisms, or service failures. A hypothesis record should connect a mechanism to predicted observations and a discriminating trial. Operational anomaly detection may suggest an investigation; it does not by itself establish the cause.

Optimize cost, energy, time, scrap and service performance against explicit quality requirements. For manufacturing comparisons, define the accounting boundary and report quantities per accepted part where useful. A lower raw-resin price is only one input to the total result.

Use campaign-aware trials, controls, replication and sequential optimization. Separate calibration data from confirmation data. Splits by material lot, tool, machine or time should match the generalization claim. Preserve the distinction between formulation optimization and machine/process optimization, while permitting their joint exploration.

The scientific compiler can issue concrete diagnostics such as:

- A requested route lacks a supporting grade/form/process record.
- A material card lacks the properties needed for the selected simulation.
- A proposed setting exceeds the selected machine or tool capability.
- A pressure signal has an unresolved physical meaning.
- A drying history exists but the required material-state measurement is missing.
- A part inspection cannot be joined reliably to its production population.
- A candidate model is being evaluated using information unavailable at decision time.

### 12.7 Execution architecture and operator outputs

NCP should coordinate research, model execution, trial plans, recipe revisions and evidence. GaugeLink or appropriate machine-data adapters should acquire available measurements. Existing equipment controllers should retain their real-time execution responsibilities. Any recipe write or actuation capability should have a distinct interface, supported parameter domain, and retained execution record.

Provide the operator with a candidate comparison, applicable material evidence, simulation results, a machine/tool-bound trial plan, actual-versus-prescribed process history, part-quality observations, and qualification status. The compiler's output should be reviewable before a physical trial.

Build the manufacturing extension in parallel tracks: material/grade registry; part/tool/machine registry; injection and blow process adapters; forming-analysis workers; production acquisition; application-specific inspection; and model/qualification evaluation. Advance semiconductor-specific profiles through the same contracts as their required forming, cleaning, and test capabilities become available.

### 12.8 Material form and transformation mechanism

The compiler should resolve a material to its supplied form and transformation mechanism before selecting a process worker. A chemical-family label alone cannot establish this mapping.

| Material profile | Published distinction | Consequence for the proposed engine |
|---|---|---|
| PFA | Chemours identifies melt-processing routes including extrusion and injection molding, with grades selected for processing behavior. | Resolve the exact grade and intended operation; retain melt/rheology and contamination evidence. |
| Conventional granular PTFE | Chemours describes preforming, sintering above the melting point, and fabrication of stock shapes. | Use a powder/forming/sintering profile where applicable. Do not map conventional PTFE automatically to an ordinary thermoplastic injection cycle, and do not describe PTFE as incapable of melting. |
| PVDF | Arkema makes chemical resistance conditional on concentration, temperature, time, pressure, stress and other exposure factors; coating and melt-processed behavior can differ. | Attach compatibility evidence to the service envelope and product form. Avoid a universal strong-acid/strong-base suitability flag. |
| PEEK | Victrex distinguishes granules for injection/extrusion, powders for compression, and finer powders for coatings or related uses. | Bind the material form to suitable equipment and processing capability; retain the resulting physical history. |
| Polyimide | DuPont's Vespel SP/SCP grades do not melt and support machined/direct-formed parts. | Keep these grades separate from films, precursor solutions, and explicitly melt-processable grades in the broader polyimide family. |
| Epoxy molding compounds | Sumitomo Bakelite identifies transfer and compression molding for semiconductor encapsulation. | Use a reactive flow/cure profile with filler, interface, shrinkage and package geometry inputs. |
| Silicone electronic materials | Dow documents distinct silicone products for bonding and thermal-interface functions; ME-1800 is both thermally and electrically conductive. | Identify the exact fluid, paste, gel, adhesive or elastomer system and cure mechanism where relevant. Thermal conduction and electrical insulation are separate requirements. |
| Cyanate ester systems | Arxada identifies thermoset resins used in laminates, IC substrates, films, adhesives and encapsulation. | Model formulation, cure, dielectric behavior and interfaces. Thermal stability does not alone establish suitability as a heat-transfer interface. |

Primary technical sources: [Chemours PTFE (accessed 2026/10), processing](https://www.teflon.com/en/products/resins/ptfe-granular); [Chemours PFA (accessed 2026/10), processing and grades](https://www.teflon.com/en/products/resins/pfa-resins); [Arkema Kynar (accessed 2026/10), chemical-resistance factors](https://hpp.arkema.com/cms/render/live/en/sites/hpp_extremematerials_arkema/home/product-families/kynar-fluoropolymer-family/chemical-resistance-fuel-resistance.html); [Victrex (accessed 2026/10), processing by material form](https://www.victrex.com/en/i-need-information/process-material); [DuPont Vespel S Line Design Handbook (accessed 2026/10), SP/SCP behavior](https://www.dupont.com/content/dam/dupont/amer/us/en/vespel/public/documents/en/DuPont%20Vespel%C2%AE%20S%20Line%20Design%20Handbook.pdf); [Sumitomo Bakelite SUMIKON EME (accessed 2026/10), applications](https://www.sumibe.co.jp/english/product/it-materials/epoxy/sumikon-eme/index.html); [Dow ME-1800 (accessed 2026/10), product properties](https://www.dow.com/en-us/pdp.dowsil-me-1800-adhesive.504113z.html); [Arxada (accessed 2026/10), composite materials](https://www.arxada.com/en/composite-materials).

The ontology should distinguish a polymer family, a supplier grade, a filled compound, a reactive formulation, a supplied physical form, and a finished multilayer/assembled structure. These are related entities, not interchangeable names for one material. A polymer matrix with a functional filler does not inherit every property of either ingredient without evidence.

### 12.9 Semiconductor application requirements and evidence

The following are proposed requirement profiles. Which tests, limits, conditions and standards apply must come from the intended component, customer specification and adopted qualification plan. They are not universal semiconductor limits.

| Requirement class | Proposed fields and evidence |
|---|---|
| Fluid chemistry and compatibility | Chemical identities and mixture composition, concentrations, temperature/time history, pressure and cycling, mechanical load, joining/lining configuration, measured degradation or dimensional changes |
| Extractables and trace contamination | Sample and lot, contact medium, extraction conditions, wetted area and liquid volume, target analytes, blank/control results, analytical method, detection/quantification limits, reporting basis and uncertainty |
| Particle contribution | Component condition, cleaning history, fluid or air environment, flow/contact/abrasion history, size-resolved counts and sampling method, background measurement, repeatability |
| Electrical dissipation | Intended electrical role, surface/volume resistance or resistivity with units, electrode/test geometry, conditioning, humidity, temperature, grounding/contact configuration, aging and cleaning dependence |
| Electrical insulation and signal behavior | Dielectric strength under a defined geometry and method, permittivity/loss at specified frequency and conditions, leakage where relevant; kept separate from ESD dissipation |
| Outgassing and vacuum service | Temperature, pressure, exposure duration, specimen preparation, mass/species measurement and relevant surface-contamination evidence |
| Thermal service and heat transfer | Mechanical performance over time and load at temperature, cycling; separately, thermal conductivity direction/temperature and assembly thermal resistance at specified bondline/contact conditions |
| Mechanical and dimensional service | Creep, wear, fatigue or dimensional retention as applicable; surface finish, tolerances, contact stresses and actual assembly configuration |
| Fluid containment | Seal design, mating components, joint preparation, assembly state, leak-test method and limit, pressure/time/temperature, cycling and permeation assessment where required |
| Electronic package reliability | Cure state and history, voids, adhesion/delamination, dimensional stress/warpage, moisture exposure and electrical or thermal function under the adopted qualification sequence |

Treat “high purity,” “ESD safe,” “low outgassing,” “chemical resistant,” and “high temperature” as searchable descriptions that must resolve to scoped claims and observations. A non-detect analytical result is a censored result under a particular method and limit; it is not proof of zero release. A measured leak below a threshold is not a universal guarantee across other seals, liquids, pressures, temperatures or aging histories.

Store a `ServiceEnvelopeRevision` and an `AcceptanceCriterionRevision` for each required behavior. A `QualificationDecision` names the exact evidence, decision rule, tested population and supported domain. Predictions, supplier declarations, customer qualification, and observations from a local trial remain distinguishable evidence types. The model can learn from all of them with appropriate labels and uncertainty; it must not silently promote one type into another.

Cleaning, joining, finishing, packaging and storage are operations in the route. They can change the evidence needed for a final component even when the bulk resin and shaping operation are unchanged. This extends the original material-history model through delivery of the finished part.

### 12.10 Machine integration and execution boundaries

Use capability-specific adapters behind NCP and GaugeLink. EUROMAP's official OPC UA overview identifies common type definitions (83), injection-molding-machine/MES exchange (77), peripherals (82), and extruders (84). These are integration candidates where the installed equipment implements the relevant specification and features. [EUROMAP (accessed 2026/10), OPC UA overview](https://www.euromap.org/i40/OPCUA).

For each machine integration, record the actual model/firmware, interface and namespace revisions, supported nodes/operations, physical units, sampling behavior, timestamp meaning, quality flags and write capabilities. A published companion specification does not establish that a particular installed machine exposes every operation. Discover and validate the actual capability set.

The proposed responsibilities are:

| Component | Responsibility |
|---|---|
| Research and formulation tools | Source interpretation, hypotheses, candidate generation, constraints and predictions |
| Scientific compiler | Typed requirements, material/route resolution, missing-evidence diagnostics, computational and experimental plans |
| NCP | Durable orchestration of supported research, simulation, analysis, acquisition and execution jobs |
| State-Ledger | Versioned identities, evidence lineage, model/recipe revisions, decisions and execution records |
| GaugeLink and industrial adapters | Acquisition of instrument/machine observations with units, calibration, timestamps and quality context |
| Industrial Twin | Geometry, equipment and process-state views tied to model versions and observations; simulations with declared validity |
| OEM controllers and laboratory equipment | Their supported physical execution and real-time control responsibilities |

A compiled campaign should name what is computational, what is a proposed physical trial, what needs an operator action, and what is supported automated execution. Reviewable plans, approved recipes, actual execution records and acceptance decisions have different identities and lifecycles. The LLM is not the real-time control loop.

### 12.11 Layered structures, assemblies and continuous production

Add a `MaterialArchitectureRevision` alongside the formulation tree. A homogeneous blend, a multilayer wall, a coated surface, a loose liner inside a tank, and a mechanically assembled component require different topology and interface records even when they contain the same polymer names.

For a multilayer structure, retain layer order, intended function, material grade/formulation, thickness or thickness map, permitted exposed surfaces and interface requirements. An `InterfaceDefinition` identifies whether layers are coextruded, bonded, welded, mechanically retained or intentionally unbonded. Candidate generation must evaluate the required processing overlap and interface performance; a list of attractive bulk properties is insufficient to establish a manufacturable combination.

Extend production identity beyond a molding cycle. Proposed records include `ContinuousRun`, `TimeSegment`, `WebOrProfileSegment`, `RollOrCoil`, `CutPartBatch`, and `AssemblyBatch`, using only the identification granularity actually available. Record material changeovers, residence-time or transport-lag models when supported, and uncertainty in mapping a feed lot to a downstream segment. A final inspection should retain the production population it actually represents.

Add intermediate types for molten dose, preform, parison, sheet/web, powder charge, extruded profile, applied film, reactive mixture and partially cured body. Each route consumes and produces the relevant intermediate types with explicit state variables. Reuse common operations while keeping distinct physics and boundary conditions.

### 12.12 Additional forming profiles requested for the engine

These profiles extend the original injection and blow-molding modules. The process descriptions are supported by the sources in the table; the state variables and model contracts are proposed engineering requirements.

| Process module | Transformation and proposed state/model contract | Primary process reference |
|---|---|---|
| Compression preform and blowing | Continuous melt supply, cut dose, compression preform, transfer/conditioning and inflation. Retain dose mass/temperature, compression trajectory, preform geometry/thermal state, blow/stretch schedule and cooling. SACMI calls its implementation Compression Blow Forming (CBF). | [SACMI, plastic containers (accessed 2026/10)](https://sacmi.com/en-US/closures-preforms-containers/plastic-containers) |
| Multilayer coextrusion blow molding | Separate melt streams form an ordered parison layer stack before inflation. Retain each stream's material/rheology, thermal and flow history, tie layers, interfacial behavior and final thickness maps. Validate barrier and adhesion for the actual product. | [Bekum, multilayer technology (accessed 2026/10)](https://www.bekum.com/us/en/technologies/multi-layer/) |
| Vacuum/pressure thermoforming | Heat a defined sheet, form through a pressure differential with applicable plug/prestretch/contact steps, cool and trim. Retain the incoming sheet history, spatial temperatures, sag, tool contact, draw, final thickness and trim yield. Uniform wall thickness is a design objective, not an inherent result or restriction to a single geometry class. | [ACRYLITE, thermoforming guide (accessed 2026/10)](https://www.acrylite.co/resources/fabrication-manuals/thermoforming-acrylite-acrylic-sheet) |
| Twin-sheet thermoforming | Heat and form two identified sheets in corresponding mold halves and join under heat and pressure. Retain both forming histories, seam/interface geometry, joining conditions and cooling. Test seam strength and containment where those functions are required. | [GEISS, twin-sheet process (accessed 2026/10)](https://www.geiss-ttt.com/en/machining_processes_overview/thermoforming_processes/twin-sheet-process-2/) |
| Rotational molding | Charge material, rotate and heat the mold, consolidate the material and cool. Retain powder/grade, charge mass, rotation, internal/mold temperature history, coalescence, cooling, dimensions, voids and residual-stress evidence. Cooling can introduce residual stresses. | [Association Francophone du Rotomoulage, design principles (2026/09)](https://rotomoulage.org/en/design-principles-for-rotomoulded-parts-from-fundamental-rules-to-advanced-numerical-approaches/) |
| Profile/tube/sheet extrusion | Feed and melt processing, die flow, downstream sizing/calibration, cooling, haul-off and cutting or winding. Index measurements by time and physical segment. Model die exit, drawdown and downstream dimensional evolution. | [KraussMaffei, profile extrusion (accessed 2026/10)](https://www.kraussmaffei.com/en/our-processes/profile-extrusion) |
| Reaction injection molding | Meter and mix reactive components, fill, react and demold, with post-cure where applicable. Retain equivalent basis, component state, mixing, conversion, heat generation, viscosity and gelation; model expansion only for foamed formulations. Mixing pressure and cavity pressure are different quantities. | [Covestro, reaction injection molding (accessed 2026/10)](https://solutions.covestro.com/en/highlights/articles/theme/processing-technology/reaction-injection-molding-foam) |

Do not encode universal rankings for tooling cost, cycle time, waste or precision. Compare declared part geometry, production volume, equipment, cavities, trimming/joining, yield, maintenance and costs. For example, eliminating an injection-gate feature does not establish zero startup loss or zero rejects. SACMI itself describes reduced material waste during compression-molding color changes. [SACMI, compression molding (accessed 2026/10)](https://sacmi.com/en-US/closures-preforms-containers/compression-moulding).

For material efficiency, retain separately runner/trim mass, startup and changeover loss, rejected-product mass, recovered material, and accepted-product mass. If recovered material is reused, record its composition and thermal history as an ingredient input. Economic and environmental comparisons need a declared accounting boundary; they should not inherit a favorable label from the process name.

### 12.13 Evidence review of the proposed semiconductor component mappings

The engine should preserve the following evidence distinctions. A documented commercial example establishes that a supplier describes that construction or route; it does not independently qualify a new grade, tool, component, service or manufacturing site. Statements that a particular mapping was not established describe the sources reviewed for this design, not proof that no such product exists.

| Requested component or construction | Evidence found and recommended catalog treatment |
|---|---|
| Fluoropolymer chemical bottles and microdosing containers | Savillex documents injection-molded preforms followed by **two-step stretch blow molding** for its bottles, with a particular PFA bottle/closure test. This supports the route example. It does not establish all proposed PVDF IBM, photoresist or microdosing combinations. Preserve those end uses as separately assessable requirements. [Savillex technical note (accessed 2026/10)](https://www.savillex.com/Image/GetDocument/en/129). |
| Multilayer PC/IDP FOUP windows | Entegris specifies PC or barrier material for FOUP shell/door parts, carbon-filled PEEK or another barrier material for wafer-contact regions, and a separate elastomer seal. That does not establish a coextruded PC/IDP window. Keep the exact window proposal as a development hypothesis with optical, ESD, contamination and cleaning tests. [Entegris Spectra FOUP (accessed 2026/10)](https://www.entegris.com/shop/en/USD/products/wafer-handling/wafer-processing/300-mm-front-opening-unified-pods-%28foups%29/Spectra-FOUPs/p/SpectraFOUPs?variant=spectra). |
| PFA barrier with HDPE structural support | A historical patent discloses blow molding a **PFA / adhesive-blend / HDPE** three-layer structure. A current Edlon page instead lists **HDPE with a loose PFA or PTFM liner**. These are distinct engineered constructions. The direct, unsupported two-layer claim should not become a route rule; nor should the system declare every PFA/HDPE combination impossible. [US4948642A (1990), Example I](https://patents.google.com/patent/US4948642A/en); [Edlon/GMM Pfaudler day tanks (accessed 2026/10)](https://www.gmmpfaudler.com/fluoropolymers/semiconductor/ultra-high-purity-fluid-handling-products/ultra-pure-lined-daytanks-and-vessels). |
| Profile-extruded carbon-filled PEEK retaining rings or cassette tracks | Ensinger documents extruded tube materials for CMP retaining rings and describes its relevant grades as pure polymers. Carbon-filled PEEK wafer-contact regions have a separate documented FOUP application. Keep stock extrusion, machining, filler system and component role distinct; the exact proposed profile-to-finished-track mapping remains unestablished here. [Ensinger CMP rings (accessed 2026/10)](https://www.ensingerplastics.com/en-gb/semiconductor/cmp-retaining-rings); [Entegris Spectra FOUP](https://www.entegris.com/shop/en/USD/products/wafer-handling/wafer-processing/300-mm-front-opening-unified-pods-%28foups%29/Spectra-FOUPs/p/SpectraFOUPs?variant=spectra). |
| Cable carriers and drag chains | Igus describes triflex R as assembled injection-molded links. A long product is not necessarily an extruded profile. Represent carrier links, covers, tubing, cables and final assembly with their actual routes. Cleanroom qualification is an additional component/assembly requirement. [Igus, Robotic Cable Management Made Easy (accessed 2026/10)](https://blog.igus.ca/wp-content/uploads/2023/04/5-Robotic-Cable-Management-Made-Easy-White-Paper-CA.pdf). |
| Thermoformed semiconductor transport trays | Dou Yee documents static-dissipative PETG thermoformed trays for semiconductor transport; its catalog also identifies conductive/antistatic HIPS/PS trays. This is a useful documented product/process starting point, with electrical behavior and cleanliness scoped to grade, forming and test conditions. [Dou Yee PETG tray](https://www.douyee.com/c/products/item/795/thermoformed-trays); [Dou Yee tray catalog (2015 document, accessed 2026/10)](https://www.douyee.com/CMS/Uploads/Files/Catalogues/ESD201306EN_S2DANNY1_20150615174338539.pdf). |
| Twin-sheet equipment shrouds and panels | Universal Plastics identifies twin-sheet shrouds, covers and enclosures. This supports the general process/component pairing. Suitability for a specific semiconductor tool, including particles, chemical exposure, vibration or enclosure performance, remains a separate development and qualification task. [Universal Plastics twin sheet (accessed 2026/10)](https://www.universalplastics.com/twin-sheet-thermoforming/). |
| Rotationally molded semiconductor chemical tanks | Yodogawa documents PFA rotomolded tanks for high-purity chemical supply in semiconductor and display manufacturing. This is a documented application, with a particular construction. Weldless construction should not be converted into a claim of zero stress, no failure modes, or unconditional suitability for every chemical and pressure. [Yodogawa CS tanks (accessed 2026/10)](https://www3.yodogawa.co.jp/yodogawa/eng/products/18.html). |
| FEP-lined bulk/ISO transport tanks | Daikin documents FEP melt forming and pipe lining, which supports including FEP lining processes in the platform. The specific ISO-tank construction, transport use, grade and qualification need their own product evidence; they are not established by the pipe-lining example. [Daikin NEOFLON FEP (accessed 2026/10)](https://www.daikinchemicals.com/solutions/products/fluoropolymers/neoflon-fep.html). |

Store `manufacturer_product_description`, `manufacturer_test`, `patent_disclosure`, `local_experiment`, `customer_qualification`, and `development_hypothesis` as distinct evidence classes. A patent example is a research lead and process disclosure; it does not establish present production availability or a new product's qualification.

For unestablished but plausible routes, emit a development plan: resolve material grades and forms, assess forming/interface feasibility, identify required data, simulate within supported domains, fabricate controlled specimens, and test the actual service requirements. Missing evidence should produce a precise research task instead of an invented fact or an automatic rejection of the idea.

### 12.14 Additional grade and qualification profiles

**FEP:** include a melt-processing/lining profile with grade and physical-form resolution. Daikin lists melt-forming uses including tubing, film and pipe lining. Keep the shaping method, lining attachment, joined assembly and service qualification separate. [Daikin NEOFLON FEP (accessed 2026/10)](https://www.daikinchemicals.com/solutions/products/fluoropolymers/neoflon-fep.html).

**PAI:** retain molding/extrusion/compression grades and any required cure operation. Syensqo describes a post-cure step for Torlon PAI to optimize mechanical and chemical-resistance properties. A molded but uncured part and a finished post-cured part are different material states in the route. [Syensqo Torlon PAI FAQ (accessed 2026/10)](https://www.syensqo.com/en/brands/torlon-pai/faq).

**PEI and functional PC/POM compounds:** SABIC documents PEI semiconductor applications and distinct electrically modified compounds. Mitsubishi Chemical documents a CNT-filled POM grade for electronic fixtures. These support exact-grade candidates, rather than treating base PEI, PC or POM names as sufficient for ESD, contamination or temperature qualification. [SABIC, Optimizing Performance in Semiconductor Production (accessed 2026/10)](https://materialfinder.sabic-specialties.com/document-download/89694dbd-38d8-ef11-b914-f08d251f2d7d); [Mitsubishi Chemical, Semitron CNT POM-C (accessed 2026/10)](https://www.mcam.com/en/products/shapes/advanced/semitron/semitron-cnt-pom-c).

**Plasma/vacuum service:** add plasma chemistry, power, frequency, direct/indirect exposure, geometry, temperature, duration, erosion and particle measurements where relevant. Mitsubishi Chemical's vacuum-chamber comparison differentiates named materials and exposure conditions. It supports a condition-specific profile, not general interchangeability of PEEK, PI and PAI. Keep glass transition, melting, heat-deflection temperature, relative thermal index and qualified service limits as different property types. [Mitsubishi Chemical, Vacuum Chamber Solutions (accessed 2026/10)](https://www.mcam.com/mam/39426/MCG-SEMI-Vacuum-Chamber-Solutions-EN-LIT-220829.pdf).

**High-purity fluid qualification:** the official SEMI F57 abstract identifies separate metallic, ionic, organic-carbon and other requirements and emphasizes UPW-based testing. It also states that all possible chemical-stream test conditions are outside its scope. Link the adopted full revision and actual test evidence before making compliance claims. The abstract is evidence for the standard's identity and scope, not a source for unobserved numerical acceptance limits. [SEMI F57 official abstract, listed revision F57-0622 (accessed 2026/10)](https://store-us.semi.org/products/f05700-semi-f57-specification-for-polymer-materials-and-components-used-in-ultrapure-water-and-liquid-chemical-distribution-systems).

Chemical attack, absorption, permeation and joint leakage are different performance questions. Entegris' PFA technical discussion describes absorption and permeation as condition-dependent phenomena. Preserve separate measurements and models for these outcomes. [Entegris Materials Information (accessed 2026/10), absorption and permeation](https://www.entegris.com/en/home/resources/technical-information/material-propertiesandsafety/materials-information.html).

### 12.15 Development campaigns and production deliverables

Use several representative campaigns to exercise the common architecture while retaining a distinct scientific scope for each:

| Campaign | Candidate variables | Evidence and resulting package |
|---|---|---|
| PET or HDPE package with a PP closure | Grade/lot, formulation where permitted, bottle/preform/parison geometry, neck/closure design, injection and blow programs | Dimensional and wall-thickness data, assembly seal/function, applicable mechanical/barrier tests, accepted-part throughput and cost; qualified package and process window |
| Semiconductor transport tray | PS/PETG or other supported sheet grade, electrical modification, layer structure, sheet history, forming/trim geometry | Pocket dimensions and fit, thickness distribution, electrical behavior, particles/cleanliness and cleaning durability; sheet/route/test specification |
| High-purity fluid component | PFA/FEP/PVDF or other justified exact grades, extruded/molded/lined construction, joint/seal geometry, cleaning and conditioning | Compatibility, extractables, particles, dimensions, pressure/leak/permeation and service-aging evidence as specified; finished-component qualification |
| Wafer-handling or test fixture | Appropriate PEEK/PI/PAI/PEI/POM/PC compounds, stock or molding route, finishing, grounding/contact design | Dimensional retention, wear/particles, electrical function, applicable vacuum/thermal performance; grade/form/route/assembly package |
| Electronic encapsulant, substrate or thermal interface | Resin/curative system, filler grade/size distribution/loading, interfaces, mixing/dispensing/molding/cure | Rheology/cure, voids, adhesion, package deformation and relevant thermal/electrical/moisture reliability; formulation and application-specific process package |

The model portfolio should be justified by these tasks. Use measured property cards and empirical baselines where they are adequate; use rheological/thermal/structural/cure simulation where supported; and investigate molecular or coarse-grained simulation for questions whose scale and assumptions fit it. Models at different scales exchange declared quantities with uncertainty. A molecular descriptor does not directly supply a validated industrial process window.

For each campaign, define a baseline, an objective, hard requirements, uncertainty/decision rules, a feasible experiment space and a confirmation plan. Use mixture-aware constraints for formulations and topology constraints for layers/assemblies. Select trials for improvement and for resolving important uncertainty. Preserve failed and inconclusive trials with their context; a process fault should not silently become a negative intrinsic-material label.

Proposed compiler stages are:

1. Resolve the product, service envelope, material family/grade/form and required outputs.
2. Type-check quantities, property meanings, composition bases, topology and identities.
3. Resolve candidate process routes and their intermediate states.
4. Bind supported machine/tool capabilities and computational models.
5. Identify missing evidence, model-domain gaps and discriminating experiments.
6. Emit a campaign manifest, simulation jobs, trial/measurement plans and traceability requirements.
7. Ingest actual execution and measurement records and derive properties with retained methods.
8. Assess hypotheses and acceptance criteria, update the models, and issue a scoped manufacturing package when supported.

Use explicit statuses such as `research_candidate`, `feasibility_assessed`, `trial_planned`, `trial_completed`, `qualification_inconclusive`, and `qualified_within_domain`. A candidate may be a valid research subject while lacking the evidence needed for a production release. Keep that distinction visible to both the operator and the optimizer.

The production package should contain versioned material/grade and permitted substitutions, formulation or layer/assembly definition, part/tool revisions, machine/configuration scope, processing and finishing instructions, measurement and sampling plan, supported service conditions, acceptance evidence, and change/requalification criteria. Production observations then feed further research through new dataset and model revisions; a model update should not silently rewrite an existing released recipe or its qualification decision.

### 12.16 Implementation acceptance for this extension

Build and review the shared contracts, process adapters, application profiles and user-facing evidence views concurrently. The first software demonstration should be able to compile one injection/blow packaging campaign and one semiconductor campaign through the same core contracts, producing different route-specific jobs and tests.

Useful acceptance cases include:

- Distinguish PET preform injection from its later stretch-blow operation and connect the available physical genealogy.
- Distinguish requested pressure, hydraulic/plastic/cavity pressure measurements, and derived state estimates.
- Resolve conventional PTFE to its supported form/route and identify a missing post-cure in a PAI profile.
- Keep PFA/HDPE tie-layer coextrusion, a loose liner and a bonded laminate as separate constructions.
- Preserve an analytical non-detect with its detection limit and conditions instead of converting it to zero.
- Maintain different electrical requirements for a dissipative handling tray and an insulating encapsulant.
- Distinguish a vendor product description, a historical patent, a local trial and customer acceptance.
- Bind a part, tray, profile segment or assembly to the actual production population and inspection evidence.
- Produce a concrete research plan for an unestablished route and a scoped release package only when its declared evidence criteria are satisfied.

This revision expands the architecture and its evidence basis. No commercial grade was selected for an actual user part; no numeric production recipe, trained model, live machine integration or physical qualification has been produced in this design task.

## 13. Silicone and specialty-polymer development and production

### 13.1 Strategic premise and evidence boundary

The user's thesis is that an instrumented silicone/formulation business can capture value through its formulation, process and quality-data loop, with Notation supporting a future Bespoke Polymer operation. The architecture should preserve this as a testable commercial and scientific opportunity.

The proposed unit of competitive advantage is a **repeatably qualified material–process–component capability**: appropriate materials, useful formulation knowledge, tooling, controlled manufacture, interpretable measurements, customer acceptance and reliable delivery. Its value must be demonstrated for a chosen application and customer population.

| Proposition | Assessment for this design | Evidence needed |
|---|---|---|
| A small automated shop can win selected specialty work | Plausible, conditional opportunity | Comparable customer specifications, actual quotations, development lead times, responsiveness, qualification outcomes and accepted-part economics |
| Low volume implies high margin | Unestablished | Recovery of development, tooling, setup, cleaning, inspection, documentation, idle capacity and quality costs |
| Formulation is always the bottleneck | Too broad as an architectural rule | Campaign-level waiting time and failure analysis across formulation, tooling, cure, measurement, customer review and supply |
| Proprietary data and ML shorten development | Testable hypothesis | Prospective comparison with an expert/DOE baseline, independent preparation batches and later-lot performance |
| Certification and customer qualification are one relationship-based gate | Requires separation by actor, role, product and jurisdiction | QMS scope, applicable authorizations, test evidence, customer supplier approval and documented responsibilities |
| Qualified silicone inputs are difficult to substitute | A supply/qualification question to resolve per input | Exact grade/site/source map, application support, technical equivalence evidence and change assessment |

Automation and low-volume capability are already offered by established competitors: Freudenberg Medical describes silicone production from low to high volume, automated high-cavitation molding, tooling and testing. This is evidence of incumbent capability, not comparative pricing or superiority. [Freudenberg Medical, medical molding (accessed 2026/10)](https://www.freudenbergmedical.com/technologies/medical-molding).

The commercial hypothesis should therefore be stated in measurable terms: improve the time and total cost required to reach an accepted specification, then sustain performance and delivery across lots and setups. Commodity versus specialty labels alone do not determine this outcome.

### 13.2 Two silicone development modes

**Commercial LSR processing:** select an exact supplied system, preserve its specified A:B ratio and mass/volume basis, and optimize permitted processing and additive choices. The internal composition of supplier parts may be unknown. Package ratio is not a measured Si–H:vinyl equivalent ratio.

**Custom reactive formulation:** define known base-polymer functionality, crosslinker, catalyst/inhibitor and reinforcing ingredients, then use the composition/equivalent accounting in Section 6. Track supplied concentration and active-content conversions without double counting. Material accounting alone does not predict network formation or final properties.

WACKER's processing guide describes metering/mixing and temperature-controlled delivery to a heated mold for LSR processing. This is a curing transformation, with a different thermal-state model from ordinary thermoplastic melt/cool processing. [WACKER, Solid and Liquid Silicone Rubber—Material and Processing Guidelines (accessed 2026/10)](https://www.wacker.com/h/medias/6709-EN.pdf).

Post-cure must be explicit and grade/application-specific. WACKER's selection guide identifies grades intended for specified non-post-cured applications. That supports a conditional requirement, not a rule that all silicone parts require—or can omit—post-cure. [WACKER, selection guide (accessed 2026/10), LR 5040 profile](https://www.wacker.com/h/medias/6858-EN.pdf).

For a supported reactive-flow worker, useful proposed model interfaces are

\[
\frac{d\alpha}{dt}=f(T,\alpha,\text{formulation}),
\qquad
\eta=g(T,\dot\gamma,\alpha,\text{history}),
\]

where \(\alpha\) is a model-defined cure state and \(\eta\) a viscosity response under specified conditions. These are interface templates, not fitted constitutive equations. Each material profile must define its actual equations, calibration data and domain. A cure-meter torque response is an observation of the material's behavior; identifying it with chemical conversion requires a justified model.

### 13.3 Proposed LSR data and measurement contracts

Extend the existing shared records rather than creating a competing material database:

| Contract | Silicone-specific fields |
|---|---|
| Material/formulation revision | Commercial system or custom formulation; cure family; supplier/ingredient revisions; permitted-source constraints; specified A:B ratio and basis; permitted additives; known and unknown functional-group information |
| Compounding execution | Actual ingredient lot IDs and dispensed quantities; addition sequence; metering evidence; mixer configuration; time/temperature/shear history; degassing where used; age/storage; contacted materials; deviations; link to the formulation revision |
| MaterialProcessingCard extension | Rheology and cure datasets, estimator/model revisions, applicability, relevant thermal/pressure behavior and supported material-state ranges |
| Molding execution | Tool/cavity, delivery/mixer/runner conditions, residence history, injection program, vent/vacuum state, mold temperatures, measured pressure/temperature traces and demold timing |
| Post-treatment execution | Post-cure specification or justified omission; actual thermal exposure; cleaning, surface treatment, sterilization where applicable, conditioning and packaging |
| Measurement record | Specimen, method/revision, instrument/calibration, geometry, conditioning, temperature, rate/frequency/strain or dwell, raw observations, derived metric and uncertainty |
| Application verification | Dimensions, sealing/function, aging, relevant contact-media compatibility and appropriate medical/food/cleanliness evidence tied to the finished part |

Potential cure inhibition makes contacted materials relevant inputs. Dow identifies several chemical categories that can inhibit platinum-catalyzed silicone curing and recommends compatibility assessment. Primers, pigments, release agents and cleaning residues should therefore be identifiable in a trial record. Do not infer inhibition from every member of a broad chemical family without specific evidence. [Dow, Platinum-Catalyzed Silicone Inhibitors (accessed 2026/10)](https://www.dow.com/en-us/faq/platinum-catalyzed-silicone-inhibitors.html).

Keep the following measurement meanings explicit:

- Cure-meter curves retain instrument design and test conditions. ASTM D5289's public scope notes that different designs can produce different torque and cure-time results. [ASTM D5289 public description (accessed 2026/10)](https://store.astm.org/standards/d5289).
- A reported \(t_{90}\) retains its curve-analysis definition; it is not automatically a measured 90% chemical conversion or a production demold time.
- Durometer hardness retains scale, geometry, conditioning and measurement timing. ASTM D2240 describes an empirical indentation measurement without a simple universal conversion to fundamental material properties. [ASTM D2240 public description (accessed 2026/10)](https://store.astm.org/standards/d2240).
- Compression set retains the exact method, deformation or force basis, time, temperature and recovery conditions. ASTM D395 distinguishes methods and emphasizes static-stress applications; assembly leakage, stress relaxation and dynamic function may require additional evidence. [ASTM D395 public description (accessed 2026/10)](https://store.astm.org/standards/d395).

These references identify method scope; implementing a particular test requires authorized access to the adopted method revision and a controlled local procedure. Preserve source permissions when retaining external standards or using source content in model workflows.

### 13.4 Discovery campaigns and ML validation

**Campaign A: commercial LSR seal or gasket.** Start from a defined geometry, service conditions and supplier system. Investigate an allowed processing envelope while retaining the specified composition contract. Evaluate actual process traces, fill/flash/void outcomes, dimensions after conditioning, defined mechanical tests and assembly sealing. Include reference runs and independent later-lot or later-setup confirmation. The objective is reliable accepted-part performance and throughput.

**Campaign B: custom silicone compound.** Within one defined cure family, investigate known base/crosslinker and reinforcing-ingredient choices and relevant catalyst/inhibitor descriptors. Couple flow/cure requirements to the targeted tear, compression response, aging or other performance. Track each independent preparation, raw curves and unsuccessful outcomes. A material that meets one mechanical target but cannot be processed reliably should remain visibly infeasible for that route.

A 2026 silicone study reports a model trained on 55 curated literature observations and evaluation of seven new formulations. Predictions were useful for tensile strength and Shore A hardness in the investigated range, while elongation prediction was weak. This supports bounded, property-specific ML assistance; it does not establish universal development-time savings. [Xing et al., Machine Learning-Guided Design of MQ Silicone Resin Reinforced Addition-Curing Silicone Rubber (2026), author abstract](https://pubmed.ncbi.nlm.nih.gov/42797114/).

Proposed validation approach:

1. Establish repeatability, data completeness and an expert/DOE baseline before evaluating an optimizer.
2. Begin with models whose complexity is supported by the number of independent formulations and preparations.
3. Split data by batch, lot, source study, tool or time according to the claim; many logged cycles of one formulation are not many independent formulation discoveries.
4. Assess each output separately, including failure classification and uncertainty calibration.
5. Compare model-selected trials prospectively against the retained baseline, including experiment cost, elapsed time and unsuccessful trials.
6. Reserve confirmation evidence and record the model and data revisions available at each decision.

High predictive fit on historical data is one diagnostic. The commercial result of interest is a reproducible improvement in reaching and sustaining an accepted specification.

### 13.5 Medical and food-contact qualification branches

The applicable path depends on product/intended use, company activity, jurisdiction and effective date. The platform must resolve these inputs rather than treating every silicone business as subject to one universal certificate.

**Medical component supplier, finished-device contractor, and legal manufacturer are distinct roles.** Health Canada's definition of manufacturer includes sale under the person's own name/mark and responsibility for specified device activities. FDA's registration table distinguishes component-only suppliers to finished-device manufacturers from contract manufacturers of finished devices. A ready-for-use component/accessory may require a different assessment. [Health Canada, manufacturer definition (accessed 2026/10)](https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/application-new-amended-licence/definitions.html); [FDA, registration categories (accessed 2026/10)](https://www.fda.gov/medical-devices/device-registration-and-listing/who-must-register-list-and-pay-fee).

| Qualification/authorization object | Meaning and scope |
|---|---|
| QMS credential | Organization/site, activities, standard/edition, issuer, dates and status. It does not itself approve a material or finished device. |
| Canadian device authorization | Ordinary Class II–IV licensing uses the relevant ISO 13485 QMS certificate from an MDSAP-recognized auditing organization. Device and establishment licences remain separate. |
| FDA QMS compliance | QMSR took effect February 2, 2026, incorporating ISO 13485:2016 with FDA provisions. FDA does not require or issue a third-party ISO conformance certificate. |
| FDA registration/listing | Establishment/activity records; FDA explicitly states these do not establish approval, clearance or authorization. |
| Medical biological-evaluation conclusion | An assessment tied to the applicable body-contact device, its final finished state, processing, intended contact and supporting evidence. |
| U.S. food-contact basis | Applicable constituent authorizations/restrictions and finished-article/use conditions; 21 CFR 177.2600 is relevant to specified repeated-use rubber articles. |
| Canadian food-packaging opinion | A voluntary chemical-safety assessment/letter of no objection for a specified submission and use, subject to the applicable pathway; not a blanket legal approval. |

Official scope references: [Health Canada, MDSAP/QMS requirements](https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/quality-systems-13485/requirements-recognition-process-mdsap-auditing-organizations-profile/guidance-document.html); [Health Canada, MDL/MDEL overview](https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/about-medical-devices.html); [FDA, QMSR FAQ](https://www.fda.gov/medical-devices/quality-management-system-regulation-qmsr/quality-management-system-regulation-frequently-asked-questions); [FDA, registration/listing reminders](https://www.fda.gov/medical-devices/device-registration-and-listing/important-reminders-about-registration-and-listing). Accessed 2026/10; preserve the adopted source revisions and effective dates in implementation.

FDA's biological-evaluation guidance considers direct/indirect body contact and the device's final finished form, including manufacturing/sterilization history and exposure. Supplier material statements can support the assessment but do not establish a finished-device conclusion by themselves. Representative-article or bridging rationales need their own evidence. [FDA, ISO 10993-1 guidance (2023), Sections III and V](https://www.fda.gov/media/142959/download).

For U.S. repeated-use rubber food-contact articles, resolve the exact composition, permitted constituent basis, finished condition and applicable extraction/use requirements. A base resin declaration does not by itself qualify a modified finished article. [21 CFR 177.2600, current eCFR text accessed 2026/10](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-177/subpart-C/section-177.2600).

For Canadian food packaging, Health Canada describes voluntary submissions and letters of no objection tied to composition/intended use, and states that these letters are not legal approvals. Some special food categories have additional evaluation requirements. This packaging pathway should not be generalized to every conceivable food-contact silicone product. [Health Canada, Packaging Materials (accessed 2026/10)](https://www.canada.ca/en/health-canada/services/food-nutrition/food-safety/packaging-materials.html).

Add `RegulatoryRoleAssessment`, `QMSCredential`, `DeviceAuthorization`, `FoodContactBasis`, `BiologicalEvaluation`, and `QualityAgreement` records with source revisions, scope, rationale and responsible review. Keep customer supplier qualification as its own decision. The compiler can organize evidence, identify gaps and track change impact; it cannot issue an external regulator's or customer's decision.

### 13.6 Quality records, data rights and Notation integration

Extend NCP's campaign workflow and State-Ledger's evidence identities to material receipt, compounding, molding, conditioning, inspection, deviations and disposition. GaugeLink/industrial adapters retain observed signals. A proposed experiment, model recommendation, controlled process specification and released lot remain separate objects.

For quality use, record who reviewed a conclusion, which criterion/procedure revision applied, which equipment and calibration supported the observation, and which records were corrected or superseded. Qualification is a retained decision over evidence, not a property that appears automatically when enough records exist.

The proprietary-data strategy needs explicit commercial rights. Proposed rights fields include:

- Background supplier/shop know-how and pre-existing models.
- Customer drawings, formulations, specifications and tooling rights.
- Ownership and permitted use of new results or improvements.
- Access to raw measurements and production/quality records.
- Permission for model training, cross-customer use and derivative models.
- Retention, export, confidentiality and termination obligations.

Use customer/project-scoped data and model permissions. Anonymization alone does not establish permission to reuse confidential information. The Canadian Intellectual Property Office describes trade-secret protection in terms of secrecy, commercial value and reasonable protective measures. Recording a recipe in a database is not sufficient by itself. [CIPO, What is a trade secret? (accessed 2026/10)](https://ised-isde.canada.ca/site/canadian-intellectual-property-office/en/what-intellectual-property/what-trade-secret).

If Notation provides software and Bespoke Polymer operates a future lab/manufacturing business, specify their respective operational, customer and data/IP responsibilities. This is a proposed relationship, not an assertion that either entity currently holds particular licences, credentials or production capabilities.

### 13.7 Supply visibility and alternate-material development

WACKER documents an integrated silicone production chain and material loops. This supports investigating upstream dependencies, but it does not quantify the concentration or availability of independently qualified medical LSR grades. No grade-specific market-share estimate is established by this review. [WACKER Annual Report 2025, Products and Services](https://reports.wacker.com/2025/annual-report/management-report/governance/products-services.html).

Track supplier parent, actual producer/site, grade and specification revision, application support, delivery channel, lead-time history, minimum order, shelf life, lot variation, change notifications and common upstream dependencies. Two distributors of the same grade/source may provide logistics alternatives without independent material production.

Supplier support is a separate procurement fact. Dow's medical application policy illustrates that supported uses and supplier assessment requirements can be application-specific. Its policy should not be generalized to other suppliers or conflated with another company's healthcare product portfolio. [Dow, applications policies (accessed 2026/10)](https://www.dow.com/en-us/support/product-safety.html).

An alternate-grade campaign should compare the relevant composition/specification evidence, rheology, cure, molding behavior, dimensions and application performance through the intended processing and post-treatment sequence. Record the actual change assessment and required customer/regulatory actions. Do not infer either automatic interchangeability or an automatic new filing from a supplier name change alone. Health Canada's significant-change guidance treats impact on device characteristics as relevant within its device-licensing scope. [Health Canada, types of significant changes (accessed 2026/10)](https://www.canada.ca/en/health-canada/services/drugs-health-products/medical-devices/application-information/guidance-documents/interpret-significant-change-medical-device/types-changes.html).

Proposed alternate states are `identified`, `samples_available`, `technically_characterized`, `process_evaluated`, `application_assessed`, and `approved_for_defined_use`. Preserve dependencies and the actual decision authority at each state.

### 13.8 Economics and the proposed Lambda position

For this workstream, interpret the user's \(\Lambda\) as potential value captured through a difficult-to-replace capability. No monopoly rent or numerical value is established. Candidate sources of customer value include reduced development delay, fewer failed trials, improved performance, lower accepted-part cost, better documentation and reduced disruption. Pricing power depends on customer alternatives, switching/qualification costs, data rights and the value the supplier can actually retain.

A proposed program-economics model is

\[
\Pi_{\mathrm{program}} =
R_{\mathrm{development}} + Q_{\mathrm{accepted}}P_{\mathrm{unit}}
- C_{\mathrm{development}}
- C_{\mathrm{tooling}}
- C_{\mathrm{production}}
- C_{\mathrm{qualification/QA}}
- C_{\mathrm{delivery}}
- C_{\mathrm{allocated}}.
\]

Define the accounting boundary and allocate each cost once. Production costs must include rejected output and changeovers; allocated costs should declare treatment of occupancy, equipment, utilization and capital. Distinguish quoted, estimated and actual values. This is a decision model, not an accounting-standard definition or an earnings forecast.

For stable runs, accepted output can be calculated from active cavities, actual cycles and accepted yield. Avoid applying yield again if it has already been incorporated in an aggregate efficiency measure. Full scheduling also needs setup, cleaning, maintenance, inspection, post-treatment and queue constraints.

Compare three business scenarios: one-off custom formulation jobs; recurring qualified niche components; and standardized high-volume work. Measure development-fee recovery, repeat order probability, accepted throughput, utilization and issue-resolution effort for each. The most attractive scenario should follow evidence rather than a universal assumption that low-volume jobs are highly profitable.

### 13.9 Proposed pilot and expansion criteria

Treat this as a staged option for a future Bespoke Polymer initiative. Partner capacity can supply physical trials while Notation's shared contracts and analysis are developed; ownership of a complete production facility is not assumed.

| Workstream | Concrete pilot output | Evidence for expansion |
|---|---|---|
| Customer/application | One narrowly specified seal/gasket or other component family, defined requirements and commercial responsibilities | Credible paid demand and clear acceptance criteria |
| Materials/supply | Primary material profile plus a documented alternate candidate and source dependencies | Supported application, reproducible supply/specification evidence and a feasible alternate evaluation path |
| Measurement | Controlled cure/rheology, dimensions and application-relevant mechanical/function tests | Repeatability sufficient to distinguish candidate differences; traceable raw data |
| Process | Instrumented mixing/molding/post-treatment records using a pilot cell or capable partner | Reproducibility across lots/setups, known startup/changeover loss and retained actual process histories |
| Learning | Prospective comparison of model-guided trials with the baseline workflow | Improvement in time/cost to accepted specification, with property-specific uncertainty and independent confirmation |
| Qualification | Role-specific evidence package, applicable quality arrangements and customer review | Actual acceptance for the defined use, with changes and unresolved obligations visible |
| Commercial | Program-level costs and customer-value evidence | Repeatable contribution and credible utilization after development, quality and capacity costs |

The core measurements can be owned or obtained through qualified partners according to the chosen work. Specialized biological, extractables or other application testing should be commissioned against a defined question and method; collecting a broad panel without a requirement is not a substitute for a qualification plan.

Useful pilot metrics are quote-to-accepted-specification time, first-pass acceptance, cost per accepted part, repeatability across setups/lots, development-fee recovery, model error/calibration by property, documentation rework, on-time delivery and recurring customer demand. Any claim of faster qualification should distinguish reduced internal preparation/rework from an external reviewer's elapsed time.

### 13.10 Implementation acceptance cases

The silicone workstream should demonstrate that it can:

- Preserve a supplier's A:B mass/volume contract without inferring undisclosed reactive stoichiometry.
- Generate a custom-formulation equivalent calculation only from sufficiently defined ingredient information.
- Keep raw rheology/cure data and method-dependent derived metrics distinct from model-estimated chemical state.
- Apply a grade/application-specific post-cure requirement and retain its actual execution or supported omission.
- Link measured seal performance to the formulation, preparation, molding, conditioning and assembly population.
- Distinguish medical material evidence, QMS credentials, establishment records, device authorization and customer acceptance.
- Track the exact food-contact composition/use basis, including changes to pigments, additives and post-treatment.
- Respect customer data/model-use rights and preserve the commercial ownership of inputs and results.
- Evaluate an alternate supplier/grade through a scoped change and qualification process.
- Report prospective technical and economic results without treating historical model fit or accumulated record count as proof of a business advantage.

This extension specifies a research and operating model. It does not claim that a medical/food-contact part has been qualified, a regulatory filing completed, supplier equivalence established, or the commercial thesis validated.

## 14. Ottawa–Kanata market entry and commercial qualification

**Evidence date: October 27, 2026, America/Toronto.** This section incorporates the user's buyer, certification, competitor and funding research. Public company facts, inferred applications, customer requirements, and proposed strategy are kept distinct. No buyer interview, RFQ, paid order, certification, grant award or machine capability is established by this research.

### 14.1 Strategic assessment

Retain Ottawa–Kanata photonics and electronics as the leading **prospecting hypothesis** for a future Bespoke Polymer initiative. Its attraction is a concentration of relevant development and manufacturing activities that can be investigated with a focused application offer. The supplied Ontario Semiconductor and Hardtech Directory is useful for identifying organizations and locations; it is not evidence of outsourced polymer demand. [KNBA, Ontario Semiconductor and Hardtech Company Directory (2026)](https://www.kanatanorthba.com/wp-content/uploads/2026/05/KNBA-Ontario-semiconductor-directory.pdf).

The proposed first offer is responsive development and supply of defined assembly fixtures, handling parts, instrument components and qualified short-run polymer parts. Optical alignment features, connector mating interfaces, sealed product housings and high-reliability production components should be assessed against their own requirements.

The proposition to test is: **a capable local team can reduce the customer's time and total cost to an accepted part, including design changes and retained qualification evidence.** Low purchase cost for a used press, low production volume and local geography do not independently establish this outcome.

The research establishes relevant organizations, capabilities and investment signals. It does not establish their current purchasing budgets, dissatisfaction with incumbent suppliers, accepted resin grades, allowable processes, supplier-onboarding effort or willingness to pay for development. These missing facts remain explicit inputs to the commercial experiment.

### 14.2 Proposed ranking alongside the other targets

The following is an analytical ranking for the next customer-discovery effort. It is not a measured revenue forecast, win probability or a claim that one sector always has higher margins.

| Rank / track | Target | Proposed entry work | Main decision that could change the rank |
|---|---|---|---|
| 1 | Ottawa–Kanata photonics and optical-instrument firms | Assembly/test fixtures, handling supports, instrument internals, protective parts and tightly scoped development components | A named site confirms an outsourced part, acceptance criteria, procurement route and an economic reason to switch or add a supplier |
| 2, parallel channel | Established molders, including the user's Adventec, Onward, QM Group and Silcotech candidates | Tooling support, trials, commissioning, overflow and component development where actual competence and subcontracting permission match | Partner demand, approved subcontractor rules, capability evidence and retained margin; quality certification may still be a prerequisite |
| 3 | Electronics manufacturing services, beginning with relevant local sites | Assembly fixtures, carriers, reusable handling pieces and ESD packaging matched to the handling environment | Existing packaging supplier, proprietary tray/tool ownership, product-performance requirements and local buying authority |
| 4 | Hammond and other enclosure producers | A specific overflow, tooling, localization or second-source program | Verified sourcing opportunity and accepted economics; importing alone does not establish an available program |
| 5 | Defence and space accounts | A defined component or production aid with known contractual and access requirements | Actual controlled-content status, supplier flowdowns, qualification cost and commercial demand; progression is milestone-driven |
| Later technical collaboration | IBM Bromont / C2MI | Packaging materials, assembly processes and targeted formulation or reliability research | A matched technical project and partner roles, rather than a generic assumption of molded-part purchasing |
| Parallel longer-term platform | Silicone/LSR, medical/food-contact specialty parts and custom compounding from Section 13 | A bounded formulation/process/quality-data campaign | A paid application, data rights and qualification path that justify the dedicated capability |
| Continuing platform coverage | Commodity packaging and high-purity semiconductor fluid components from Section 12 | Existing process-family research and future qualified programs | Specific demand and capability evidence; these domains remain in scope |

The molder names are user-supplied partnership candidates. This review does not establish that any is seeking overflow help, will accept an uncertified subcontractor, or has offered work. First-revenue strategy should follow demonstrated shop/team capabilities as well as market access.

### 14.3 Account evidence and application hypotheses

All applications in the final column below are **our hypotheses**. They must not become customer requirements, approved materials or sales forecasts without new evidence.

| Account / group | Published evidence | Initial investigation and qualification boundary |
|---|---|---|
| OZ Optics | Ottawa manufacturing/R&D, optical components and instruments; internal CNC and cleanroom capabilities | Polymer-specific fixtures, supports and handling parts. Identify an unmet need despite its in-house machining capability. [Company overview](https://www.ozoptics.com/company/company_overview.html) |
| santec Canada, formerly JGR Optics | Santec announced the JGR name change in December 2022 and lists a Kanata manufacturing company | Instrument/test components and assembly aids; map current purchasing identity. [Name change](https://inst.santec.com/news/jgr-optotest-namechange); [group locations](https://www.santec.com/en/about/office/index.html) |
| Artaflex Ottawa | Its official site identifies a Kanata location and a high-mix electronics contract-manufacturing business | Assembly fixtures and handling/ESD carrier needs at the actual site. [Ottawa location](https://artaflex.com/contact/ottawa/) |
| Jabil Ottawa | September 2024 announcement describes photonics NPI expansion, including fiber attachment and die/flip-chip/wire bonding | Development fixtures and transfer carriers; determine local versus global supplier approval. [Company announcement](https://investors.jabil.com/news/news-details/2024/Jabil-Expands-Silicon-Photonics-Capabilities-to-Enable-Next-Generation-AI-and-Data-Center-Technologies/default.aspx) |
| Ranovus | Ontario's August 20, 2025 announcement describes over C$100 million of investment to expand Ottawa optical-semiconductor manufacturing | A strategic packaging-development/handling prospect. The announced investment is not a polymer RFQ. [Ontario announcement](https://news.ontario.ca/en/release/1006340/ontario_welcomes_over_100_million_investment_in_the_critical_technologies_sector) |
| Enablence | Its August 26, 2026 company release separates Ottawa design, Fremont fabrication/specialized assembly and Vietnam volume assembly | Investigate development needs and production procurement separately. [Company release index](https://www.enablence.com/press-releases); [company-issued release reproduction](https://www.stockwatch.com/News/Item/U-311744-U!ENAFF-20260826/U/ENAFF) |
| Hammond | Its FY2025 AIF identifies injection molding, Cheektowaga plastic-case manufacturing and worldwide resale sourcing | Investigate a specific sourcing or capacity problem. The alleged Shenzhen plastic-enclosure substitution opportunity was not verified. [AIF, March 10, 2026](https://www.hammfg.com/files/news/2026/2026-03-10-annual-information-form-2025.pdf?v=1773437656) |

Suggested account-discovery order is OZ Optics, santec Canada and Artaflex as concrete component/assembly hypotheses, with Jabil and Ranovus pursued as strategic accounts in parallel. This ordering is a judgment about useful discovery questions, not an assertion of easier procurement or greater willingness to buy.

Retain Nanometrics as an adjacent instrumentation prospect; Nokia, Ciena and Adtran as potential development/design accounts; Celestica and Kontron as site-specific EMS prospects; and Leonardo DRS, Nanowave, Allen Vanguard and MDA as potential defence/space accounts. The user's proposed component needs remain unconfirmed. A headquarters, R&D office, assembly plant and legal purchasing entity are different objects; verify the site function before assigning an opportunity.

**Entity resolution matters:** the supplied directory lists JGR and santec separately at the same Kanata address. Retain historical names as aliases and avoid counting them as two independent customers. Preserve site-level records even when a corporate parent is shared.

**Competition changes the thesis:** Plastiques Gagnon advertises LCP/PEEK/PEI capability, tolerances up to ±10 micrometres, ISO 7 production, and prototypes/small batches as well as volume work. These are supplier claims, not a guarantee for every part. They are sufficient to reject a blanket assumption that established molders will not take short runs. [Plastiques Gagnon, electronics capabilities](https://www.plastiquesgagnon.com/en-ca/industries-electronics).

C2MI describes advanced assembly infrastructure and a collaborative bio-based epoxy project. That provides a concrete research-adjacency signal for the original formulation engine, while leaving buying or partnership interest unproven. [C2MI, institutional history](https://www.c2mi.ca/en/about/our-story/).

### 14.4 Translate the entry strategy into a feasible manufacturing capability

A material family does not specify a first product. The requirements should decide whether a job needs PEI, LCP, PEEK, an ESD compound, a simpler engineering polymer, silicone, metal or a hybrid construction. A customer-approved grade is a constraint until its owner authorizes a change.

For this market, keep four application classes separate:

| Application class | Proposed evidence focus | Initial route comparison |
|---|---|---|
| Assembly/test fixture or handling support | Functional geometry, contact surfaces, wear, dimensional stability and any required cleanliness/ESD behavior | Machining, additive manufacture, purchased standard components and molding |
| Instrument housing, cover, bracket or cable-management component | Fit, impact, flame/property requirements if applicable, fastening, finish and environmental service | Machining, forming and molding, with accepted appearance/material limitations |
| Optical alignment or connector-related component | Datum scheme, dimensional change, assembly performance and the applicable optical/mechanical/environmental requirements | Specialized molding, precision machining, inserts and other customer-approved constructions |
| ESD tray or carrier | Protective electrical behavior in its actual use, geometry, handling, cleaning, wear and packaging-system compatibility | Machining, thermoforming and molding using suitably evidenced material/process options |

These are recommended review categories, not claims about the current BOM of any named company.

**Used presses can be viable, but must be evaluated as a complete production cell.** Victrex describes conventional injection-machine use for PEEK while emphasizing drying, cleanliness and high-temperature control; its guide also addresses barrel/shot sizing and tool construction. [Victrex, PEEK processing considerations](https://www.victrex.com/en/blog/2019/five-factors-to-consider-when-moulding-peek); [Victrex, injection molding guide, machine/tool chapters](https://cdn.victrex.com/-/media/downloads/technical-guides/victrex_injection-molding-brochure_jan2022.pdf).

A proposed pre-purchase capability assessment should cover:

- Actual machine condition, controller support, serviceability and available process records.
- Shot and plasticizing-unit fit for the intended part plus runner system; residence-time and startup-loss implications.
- Controlled barrel/nozzle temperature capability, mold heating/cooling, available utilities and compatible auxiliaries.
- Actual injection/packing repeatability, clamp/tool fit, screw/check-ring condition and required motion/control behavior.
- Drying and moisture verification, material segregation, cleaning/purge history and grade-change practice.
- Tool geometry, venting, thermal behavior, wear, repairability, replaceable inserts and expected qualified life.
- Suitable dimensional/electrical/functional metrology and its repeatability.
- Installation, commissioning, maintenance, qualification and downtime costs.

These checks are proposed engineering diligence, not an assertion that a particular used press is unsuitable. They should be performed against the selected material/part/tool envelope, with physical capability evidence where needed.

**Add LCP as a distinct thermoplastic processing profile.** Celanese's design guide highlights flow-dependent properties, gate/geometry effects, weld lines and machine/check-ring behavior. Model these explicitly rather than assigning LCP one isotropic property or copying a PEEK process window. [Celanese, Vectra LCP design guide, processing and design chapters](https://www.celanese.com/-/media/Engineered%20Materials/Files/Product%20Technical%20Guides/LCP-027_VectraLCPDesignGuideTG_AM_0613.pdf).

**Bridge tooling is a route-specific choice.** Evaluate modular bases, replaceable cavities, tool material, finishing, thermal control and limited-life tooling against the required tolerance, thermal cycling, filler abrasion, inspection burden and expected order changes. A cheap initial cavity can become expensive if it creates repeat trials, maintenance or an unaccepted part. Conversely, a short-run tool may be entirely appropriate for a validated limited requirement.

Compare total program cost for each feasible route using Section 13.8's accounting boundary. Include development and revisions, tool manufacture/repair, setup and changeovers, rejected material, inspection, qualification, outsourced operations, delivery and allocated capacity costs. Show accepted-part cost and time to first accepted delivery separately. The cheapest machine purchase is only one input.

### 14.5 Qualification is a set of scoped decisions

Replace a universal sector-to-certificate ladder with a requirement profile tied to the customer, supplied item, intended use, supplier role, site, jurisdiction, contract and adopted standard revision.

| Object | Verified scope or correction | Required architecture distinction |
|---|---|---|
| ISO 9001 | Organization QMS certification is not universally mandatory. ISO's current page lists ISO 9001:2026, published September 16, 2026, and directs certificate holders to their certification body for transition arrangements. [ISO](https://www.iso.org/standard/9001) | Customer-required edition, certificate scope/site/status and transition requirements remain explicit |
| UL Yellow Card | Recognition concerns the exact polymer material and reported properties/conditions. It does not alone approve a finished enclosure. [UL program](https://www.ul.com/services/ul-solutions-yellow-card-plastics-recognition-program) | Grade, producer, color/thickness scope, recognized property and reference must be distinct from the finished product's acceptance |
| UL 746D / QMMY2 | Material-identity traceability through fabrication; final equipment acceptability remains separate. The program includes molded, potted and encapsulated parts. [Active scope](https://www.shopulstandards.com/ProductDetail.aspx?UniqueKey=33903); [UL leaflet](https://code-authorities.ul.com/wp-content/uploads/sites/2/2017/01/QMMY2-The-UL-Fabricated-Parts-Program.pdf) | Fabrication traceability recognition does not establish part performance or recognize an arbitrary new formulation |
| Telcordia GR-326 | The official catalog concerns single-mode optical connectors and jumper assemblies, not all photonic polymer components. [Ericsson catalog](https://telecom-info.njdepot.ericsson.net/site-cgi/ido/docs.cgi?ID=SEARCH&DOCUMENT=GR-326) | Preserve the assembly, adopted edition, complete test sequence, exposure details and acceptance criteria; three environmental conditions are not a complete qualification |
| ANSI/ESD S20.20 | Facility ESD-control-program certification; the association describes annual complete audits. [ESDA facility program](https://www.esda.org/certification/eosesd-association-esd-facility-certification/) | Facility control is separate from a tray/carrier's protective properties |
| ANSI/ESD S541 | Packaging properties and referenced evaluation methods; current public catalog lists S541-2026. [ESDA S541](https://www.esda.org/store/standards/product/463/ansiesd-s541-2026/) | Use the customer-adopted packaging requirements and finished-item evidence; “antistatic” alone is insufficient |
| AS9100 | Aerospace/space/defence QMS framework supplements other requirements. Applicability and timing depend on the procurement chain. [IAQG 9100](https://iaqg.org/standard/9100-qms-requirements-for-aviation-space-and-defense-organizations/) | An industry label or a calendar milestone does not establish the required certification; independently track its adopted revision |
| Medical qualification | Supplier, finished-device contractor and legal-manufacturer roles differ | Apply Section 13.5; selling to a medical company is not itself a complete regulatory classification |
| High-purity qualification | SEMI F57 scope and cleanroom particle classification address different questions | Apply Section 12.14 and specify intended use, product cleanliness and relevant methods; do not use a generic “ISO 7/8 plus F57” approval |

The QMMY2 leaflet describes quarterly visits, but it is an older program document. Current scope, inspection cadence, fees and contractual requirements should come from the applicable UL procedure/proposal. It also explicitly places recognition on the traceability system rather than specific parts. Custom hot compounding and pellet supply require their own applicable recognition assessment; the UL 746D scope does not cover every such operation.

The user's certification cost/time figures remain unverified planning estimates. Quotes depend on scope, sites, headcount, existing system maturity and the work required. Quality processes should be developed early, while certification milestones should follow actual customer and business requirements. Molder subcontracting does not bypass contractual quality requirements.

**Controlled Goods Program:** registration can be required before examining controlled technical information, including qualifying bid documents. The official registration page includes security assessments for designated/authorized individuals and owners holding at least 20% of voting shares or interests. [PSPC, CGP registration](https://www.canada.ca/en/public-services-procurement/services/industrial-security/controlled-goods/about-program/register.html). CanadaBuys also states that not all defence-related drawings or statements of work are controlled. [CanadaBuys, controlled goods](https://canadabuys.canada.ca/en/buyer-s-portal/buyer-s-guide/plan/contract-security-and-privacy-requirements/controlled-goods).

The engine should therefore record the actual document classification and authorized handling requirements before technical content is admitted to a retrieval corpus, model context or external worker. This is a content-specific requirement; the buyer's sector alone is not a classification. CGP, contract security, export requirements and customer supplier approval are separate assessments.

Public scope pages establish the distinctions above. Executing standards-based tests requires authorized access to the adopted procedure and customer criteria; source permissions remain part of the evidence record.

### 14.6 Funding: project location, entity history and eligible work

Funding should be assessed for the actual operating entity, facility location, staffing history, project, costs and application date. A customer's location does not determine where an equipment investment takes place. No program eligibility or award for Notation or Bespoke Polymer is established here.

| Program | Verified screening criteria / correction | Proposed planning treatment |
|---|---|---|
| NRC IRAP | Incorporated, for-profit Canadian business, up to 500 FTE, innovation/commercialization capacity; basic criteria do not impose three operating years. Assessment and funding are discretionary. [NRC](https://nrc.canada.ca/en/support-technology-innovation/financial-support-technology-innovation) | Potential early R&D discussion; not an assured equipment or startup grant |
| SR&ED | Canadian scientific/technological advancement through systematic investigation; routine QC, commercial production and ordinary data collection are excluded. [CRA eligibility](https://www.canada.ca/en/revenue-agency/services/scientific-research-experimental-development-tax-incentive-program/sred-eligibility.html) | Assess actual experimental work and expenditure rules; retain evidence from the start |
| Ontario Together Trade Fund | Ordinary criteria include three years of substantive operations/statements, at least five employees and at least C$200,000 of eligible project costs, alongside trade/project conditions. [Guidelines](https://www.ontario.ca/page/ontario-together-trade-fund-program-guidelines) | Outside a normal newly formed company's base case; discretionary exceptions are not a financing plan |
| Eastern Ontario Development Fund | Ottawa is an eligible geography; three years and staffing/investment/job criteria still apply. [EODF](https://www.ontario.ca/page/eastern-ontario-development-fund) | Relevant regional screen if the project/facility is in Ottawa |
| Southwestern Ontario Development Fund | Three years and other staffing/investment/job criteria, with southwestern geography. [SWODF](https://www.ontario.ca/page/southwestern-ontario-development-fund) | Relevant if the operating investment is in its region, even when buyers are elsewhere |
| FedDev direct business funding | Current stream lists three years incorporated/registered and 5–500 FTE; it supports commercialization/productivity/scale-up rather than basic research. [Eligibility](https://feddev-ontario.canada.ca/en/funding-southern-ontario/funding-businesses-southern-ontario-who-can-apply) | Later-stage candidate for this stream; do not generalize to every FedDev-supported initiative |
| FABrIC Challenges | Current August 2026 guide requires at least three FTE for the year preceding the full proposal, technical fit and other conditions; capital purchases are ineligible for this funding. [Challenge guide](https://fabricinnovation.ca/wp-content/uploads/2026/08/FABrIC_Challenge_Guide_EN.pdf) | A normal plastics shop does not qualify simply by serving semiconductor customers; hiring three staff now does not satisfy the history rule |
| Canada Small Business Financing Program | Most startups can apply within program limits; new/used equipment and other eligible costs can be financed, with the lender making the credit decision. [ISED FAQ](https://ised-isde.canada.ca/site/canada-small-business-financing-program/en/frequently-asked-questions-small-businesses) | Possible production-asset financing, carrying debt cost and approval risk; not a grant |
| Starter Company Plus | Provincial program advertises mentoring and grants up to C$5,000, subject to applicant criteria and local delivery. [Ontario](https://www.ontario.ca/page/starter-company-plus) | Small supplementary possibility; a current local intake and user eligibility were not established |

The statement that only IRAP and SR&ED can be considered at startup is too broad. Equally, a public program's existence does not establish availability to this company or cash in time for a purchase.

**Current SR&ED treatment needs versioning.** CRA reports 2026 legislative changes restoring qualifying capital-expenditure treatment after December 15, 2024. Deduction eligibility, ITC eligibility, equipment use and recapture are separate questions; the updated instructions distinguish used property from property eligible for the ITC. A general production press must not automatically be treated as an R&D credit. [CRA updates and updated Form T661 instructions](https://www.canada.ca/en/revenue-agency/services/scientific-research-experimental-development-tax-incentive-program/sred-updates.html).

IRAP and tax credits cannot simply be added against the same gross expenditure as independent recoveries. CRA explains that other R&D assistance reduces the ITC that can be earned. Claiming tax incentives also requires the claim/expenditure process even when optional pre-claim approval of work is used. [CRA, SR&ED incentives and other assistance](https://www.canada.ca/en/revenue-agency/services/scientific-research-experimental-development-tax-incentive-program/what-are-sred-tax-incentives.html).

For the engine, retain separate project-cost classifications: experimental work, directly supporting work, routine engineering/production, capital and other costs. A formulation model or data pipeline may contribute to eligible research, but the label “AI” or “discovery engine” does not establish a technological uncertainty. Record the actual knowledge gap, hypotheses, work performed, failures and conclusions, with time/cost attribution and assistance received.

Use an unassisted launch cash-flow scenario alongside conditional award/claim scenarios. Track approval status, reimbursement timing, refundable versus nonrefundable treatment, matching funds, debt service and double-counting constraints. This is a proposed planning discipline, not a tax-eligibility determination.

### 14.7 Architecture addition: compile a commercial requirement into a justified technical plan

The scientific engine should continue to serve formulation and discovery, while accepting a commercial requirement as one source of a research objective. The commercial front end must preserve what has actually been learned about an opportunity.

| Proposed record | Purpose |
|---|---|
| Account and Site | Corporate identity, aliases, parent, physical site and functions; separate design and purchasing authority |
| OpportunityEvidence | Published facts, inferred needs, customer statements, RFQ/order evidence, dates and source permissions |
| RequirementRevision | Part/function, CAD/drawings, material locks, service, batch/volume assumptions, quality criteria, allowed changes and buyer approval |
| QualificationApplicability | Supplied item, intended use, supplier role, jurisdiction, contractual flowdowns, standards/editions, evidence and responsible authority |
| CapabilityAssessment | Material/part/tool/machine/auxiliary/metrology fit, supporting trial evidence and remaining limits |
| RouteAndQuoteScenario | Feasible manufacturing route, costs, capacity, delivery assumptions, development fees and sensitivities |
| FundingAssessment | Legal entity, project location, history, staffing, program/version, costs, application status and cash timing |
| PilotDecision | Chosen application, hypotheses, commercial/technical acceptance criteria, observed results and continuation decision |

These extend the existing identities and evidence contracts; they need not become eight separate software services.

An opportunity can progress through published lead, application hypothesis, customer-confirmed need, scoped requirement, qualified opportunity, quote, paid pilot and repeat order. Each transition retains its evidence. A public investment announcement must not jump directly to the confirmed-need state.

Recommended compiler passes for a commercial campaign are:

1. Resolve company/site/alias and retain each assertion's source and status.
2. Parse the actual requirement; distinguish fixed grade/design constraints from variables the customer allows us to investigate.
3. Assess qualification and information-handling applicability, retaining unresolved questions.
4. Compare feasible routes and bind each to actual equipment/tool/metrology capability.
5. Evaluate program cost, delivery, capacity and supplier/qualification dependencies.
6. Identify a technical uncertainty or evidence gap that can be addressed through an appropriate trial or study.
7. Compile the experimental plan with retained material, model, source and acceptance revisions.
8. Evaluate observations and prepare a scoped customer review or production-release package.

Missing requirements can produce a conditional plan and a precise diagnostic. They must not produce a fabricated tolerance, certification conclusion, material approval or production commitment. A recommendation is distinct from customer approval, and a successful experiment is distinct from a released production process.

Notation's proposed shared systems retain their established responsibilities: NCP coordinates plans and work, State-Ledger retains identities/evidence/decisions, and GaugeLink or validated industrial adapters acquire available observations. Customer data/model-use rights from Section 13.6 apply to every account. Shared scientific representations do not authorize mixing confidential customer datasets.

For early build-to-print work, the most useful learning variables may be tooling, process windows, metrology and change management while the resin grade is fixed. Formulation research remains available when there is a real mandate to change the material. This lets near-term parts work contribute to the broader research platform without silently altering customer specifications.

### 14.8 Proposed first commercial and technical pilot

**Pilot concept:** a reusable assembly/handling fixture or carrier for a photonics or electronics operation. This is an illustrative application, not a requirement published by any named company.

The pilot should produce a reviewable requirement, route comparison, controlled trial, inspection evidence, cost record and customer acceptance decision. The part's actual exposure and ESD/cleanliness requirements determine whether a simple route is feasible; the label “fixture” does not guarantee low risk or easy qualification.

| Stage | Concrete output | Evidence needed to progress |
|---|---|---|
| Define the job | Drawing or functional description; datum/contact scheme; batch expectations; allowed materials/processes; required service/cleaning; buyer/site and acceptance authority | A real customer need and agreement on what acceptable means |
| Compare routes | Machining/additive/forming/molding alternatives as relevant, including partner capacity | Feasible capability and honest total-program estimates |
| Establish measurement | Dimensional/functional and applicable electrical/cleanliness methods, with repeatability evidence | Measurement can distinguish the expected candidate differences |
| Run a bounded trial | Material lot, tool/setup, process observations, specimens, defects and inspection results linked to one execution | Evidence that the proposed route can meet the defined requirement |
| Confirm repeatability | Independent setup/lot or other confirmation appropriate to the claim | Customer-agreed evidence of repeatable acceptance |
| Evaluate commercial result | Development-fee recovery, time to accepted delivery, accepted-part cost, rework, payment terms and follow-on demand | A reason to repeat the work or invest in additional capability |
| Transfer or expand | Scoped operating package, change triggers, trained responsibilities and a capacity decision | A retained approval rather than an assumed next calendar phase |

Suggested discovery questions are: What is the existing part or failure/problem? Who owns the drawing and approves changes? Which site buys it? What batch size and revision frequency matter? What is the present lead time and total cost? What acceptance evidence is required? Are material/process alternatives allowed? Will the buyer pay for development, tooling and testing? What would make the first order recur?

These questions are prepared for future conversations; no customer has been contacted as part of this research.

Do not purchase a press solely because the cluster exists. A facility investment becomes concrete when the target application family, machine envelope, actual or credibly contracted workload, cash-flow assumptions and customer qualification path support it. Partner production can provide early technical and commercial evidence.

Measure the initial advantage as time from an agreed requirement to an accepted part, change-turnaround time, first-pass acceptance, repeatability, full program cost and recurring demand. Model-prediction accuracy is useful only when it improves those technical and business decisions within its validated domain.

### 14.9 Implementation acceptance cases and completion boundary

The proposed extension should demonstrate that it can:

- Deduplicate JGR/santec while retaining name and site history.
- Separate Ottawa design activity from production and purchasing elsewhere.
- Keep a directory listing or expansion announcement in the published-evidence state until demand is established.
- Preserve a customer-approved grade and require a new assessment for formulation changes.
- Reject a material-family-only machine-fit conclusion and retain actual tool/auxiliary/metrology constraints.
- Distinguish QMS, material recognition, fabrication traceability, ESD product performance, legal access and customer approval.
- Keep GR-326 applicability tied to the actual assembly and complete adopted requirements.
- Retain standard editions and transition rules rather than globally substituting a new edition into every derivative scheme.
- Apply regional funding geography to the investment site, staffing/history tests to the legal applicant, and costs to the actual project.
- Prevent grant/tax-credit double counting and separate a funding hypothesis from approved cash.
- Compare the proposed used-press/bridge-tooling route against credible alternatives using actual acceptance and cost evidence.
- Report prospective pilot results without treating accumulated sensor records or a fitted model as proof of a commercial advantage.

Revision 0.4 adds research, decision models and implementation requirements. It does not implement the engine, qualify a part, validate a used press, certify a company, secure financing or establish an order pipeline.

## 15. Direct-sale catalog products and configurable families

This addition preserves the custom photonics strategy and adds the user's six catalog categories as a separate commercialization track. The shared research/manufacturing platform can support both, but catalog sales require SKU control, published product claims, inventory and channel economics in addition to a successful molding process.

The proposed initial position is a small set of well-specified mechanical accessories or configurable component families serving an identified installation or assembly problem. No sales volume, pricing, distributor access or margin has been established. Ease of molding, ease of qualifying and ease of selling are separate ranking dimensions.

### 15.1 Evaluate the six proposed product groups

| User category | Candidate scope | Material/process boundary | Initial priority, conditional on demand |
|---|---|---|---|
| Cable glands, grommets and strain reliefs | Split ordinary edge-protection bushings/grommets from cable anchorage and sealing assemblies | Nylon, TPE and other elastomers may be appropriate, but exact grade and single-/multi-material construction follow required performance | Plain fit/edge-protection parts can be early candidates; complete rated glands and strain reliefs need a more demanding evidence path |
| Small enclosures and junction boxes | Distinguish instrument/project cases, DIN-mounted cases and boxes for electrical installations | ABS, PC or blends are candidates; grade, color, wall thickness, lid/seal/hardware and actual intended use matter | Configurable cases or mounting inserts can be investigated early; electrical-junction claims require their own applicable classification |
| Connector accessories | Dust caps, protective plugs, boots, backshells and fiber covers | These do not share one material or qualification burden; fit, repeated use, cleanliness, cable support and environmental claims differ | Simple protective accessories can be early candidates; precision, sealing or electrical functions increase qualification effort |
| Wire management | Clips, guides, standoffs, spacers, PCB supports, edge guards and cable ties | Do not reduce the entire group to nylon. Required load, mounting, conditioning and environment govern selection | Application-specific clips/supports are candidates; generic commodity ties require a distinct volume/channel case |
| ESD trays and storage boxes | Stocked sizes or a configurable family for defined handling/transport conditions | Exact compound, geometry and finished-item electrical/protective evidence matter | A focused family can be considered once product performance and repeat demand are demonstrated |
| Sensor enclosure blanks and cable-exit caps | Open shell, assembled empty enclosure, configured enclosure and finished sensor are distinct products | Ingress claims attach to an evaluated configuration and permitted installations | Configurable mechanical components can precede a broader rated enclosure line; supported IP67 assemblies remain possible |

This is a proposed technical/commercial investigation order, not a claim that any listed item is always easy, unregulated or profitable. Actual intended use governs requirements; relabeling an installation product as a generic accessory does not remove its obligations.

A reasonable first comparison is between three narrowly defined offers: an application-specific support/clip, a protective connector accessory, and a configurable enclosure insert or case variant. Choose the pilot with the clearest paid demand, manageable geometry and test burden, viable manufacturing route and repeatable margin. Do not launch all six product groups simultaneously simply because they can be molded.

### 15.2 Catalog competition and differentiation

A catalog business must be compared with the customer's actual alternatives: standard products, modifications of stocked products, distributor inventory, internal fabrication and custom suppliers.

Hammond already offers enclosure modifications with a typical minimum order of 25 units, varying with product/service. Its presence means that small-batch customization alone is not evidence of an uncontested market. [Hammond, modification services](https://www.hammfg.com/electronics/small-case/mods).

Its 1554 catalog also distinguishes ABS and polycarbonate variants with different material, environmental and certification statements. This is a useful example of why a product-family name does not grant every variant the same rating. [Hammond, 1554 product family](https://www.hammfg.com/electronics/small-case/plastic/1554).

Other official catalogs provide useful baselines: Heyco specifies cable-diameter and panel-interface ranges for its liquid-tight strain-relief family; Caplugs offers standard, conductive and dissipative connector protection; and R.H. Murphy describes custom ESD trays in terms of part/process geometry, electrical properties and temperature requirements. These show the importance of fit and functional specification, without establishing unmet demand for a new supplier. [Heyco, strain-relief family](https://www.heyco.com/products/liquid-tight-cordgrips/nylon-cordgrips/heyco-liquid-tight-strain-relief-bushings/); [Caplugs, connector caps](https://www.caplugs.com/c/connector-caps); [R.H. Murphy, ESD trays](https://www.rhmurphy.com/products/esd-trays/).

Proposed differentiation hypotheses include a specific mounting geometry, an underserved interface/size, a documented material/function requirement, convenient configuration, faster revision turnaround, reliable availability or a useful assembly kit. Each should be tested against competitor offers and customer willingness to pay. “Locally made,” “AI-designed,” and “short-run” are descriptors until their customer value is demonstrated.

A small catalog can contain configured-to-order products. It need not begin with large finished-goods inventories. Purchased or partner-produced blanks plus controlled secondary operations may provide an early route, with original/authorized designs and truthful sourcing/claims. Owning every mold is a subsequent investment choice.

The roles of an organization can differ by program: Hammond or an established molder may be a competitor, a potential sourcing partner, a possible customer or several of these. Store the role on the specific commercial relationship rather than assigning one universal label to the company.

### 15.3 Product claims belong to an exact configuration

Represent each advertised property as a claim with scope and evidence. Material-family names, a successful mold fill, a facility certificate and a certification mark on a supplier's resin are not interchangeable evidence.

**Cable glands and strain reliefs.** IEC 62444 addresses complete cable glands as supplied. UL 514B covers specified conduit/cable fittings and installation contexts. Select the applicable requirements for the actual product and destination market rather than assigning them to every grommet. [IEC 62444 scope](https://webstore.iec.ch/en/publication/7034); [UL 514B scope](https://www.shopulstandards.com/ProductDetail.aspx?productId=UL514B). Proposed configuration fields include body/nut/seal revisions, thread, panel interface, compatible cable range/type and required installation conditions.

**Instrument case versus electrical junction box.** An enclosure intended for a circuit-board prototype is not automatically qualified for building wiring or other mains applications. As a concrete jurisdictional distinction, UL 50's current scope excludes Canadian junction, cutout and pull boxes and points to CSA C22.2 No. 40. [UL 50 scope](https://www.shopulstandards.com/ProductDetail.aspx?productId=UL50). The actual classification and installation must determine the appropriate pathway. UL material-flammability recognition remains separate from enclosure, environmental and end-product conformity.

**IP67 sensor housings.** IEC 60529 classifies protection provided by enclosures. An assembled empty enclosure can legitimately have an ingress rating within its evaluated scope. A bare open shell has a different supplied configuration, and adding holes, cable exits, a different lid/seal or a customer assembly does not automatically preserve the claim. [IEC 60529 scope](https://webstore.iec.ch/en/publication/2452).

Hammond's 1550 example ties its IP67 statement to a specified gasket and installation conditions. That is an example of configuration-dependent evidence, not a transferable test result or assembly specification for a new polymer design. [Hammond, 1550 gasket/rating conditions](https://www.hammfg.com/electronics/small-case/diecast/1550).

A justified test family or representative worst-case configuration may support multiple variants; the system should retain that coverage rationale. It should not imply that every sold unit must undergo a destructive qualification test, nor that one prototype test automatically covers all variants.

**Cable ties and fixing devices.** UL describes UL 62275 requirements for cable ties and associated fixing devices used in electrical installations, including suitability for defined use and environmental/mechanical conditions. Ordinary PCB supports and other accessories need their own applicable assessment. [UL, cable-tie application guide](https://www.ul.com/thecodeauthority/knowledge/cable-ties-cable-management-electrical-installations).

**ESD trays and boxes.** Apply the product/facility distinctions in Section 14.5. Store the evaluated packaging geometry, conditioning, measurements, acceptance criteria and intended environment. Compound color, a carbon filler or S20.20 facility certification does not itself establish the finished product's protective performance.

For every family, review material/grade/color changes, new additives, tool/cavity or geometry changes, seals, hardware, assembly instructions and manufacturing changes for their effect on existing claims. A newly optimized formulation is a candidate until the relevant change assessment and validation have been completed.

### 15.4 Product, SKU and offer records

The following proposed records extend the existing architecture. They can be implemented in shared storage and workflows rather than separate services.

| Record | Meaning and required distinctions |
|---|---|
| ProductFamily | Shared purpose/interfaces, intended use and permitted variation; distinct from a blanket approval |
| SKURevision | Specific geometry/drawing, grade/color, bill of materials, functional requirements and revision |
| ConfigurationRule | Allowed option combinations, incompatible selections and review triggers |
| ProductClaim | Exact claim wording, standard/edition, configuration coverage, supporting evidence, limits, release authority and status |
| ToolCavityMapping | Tool/base/insert/cavity revisions able to manufacture the specified SKU revision |
| ChannelOffer | Sales channel, package quantity, price/discount rules, lead time, instructions, authorized claims and service/return terms |
| InventoryLot | Manufacturing genealogy, inspected/released revision, quantity, location and disposition |
| DemandObservation | Inquiry, paid sample, order, repeat order, cancellation, return and stated reason |

One SKU can have several channel offers without becoming several physical products. Conversely, products that look alike but have different grades, electrical properties or rated configurations must not be merged solely by appearance or dimensions.

Customer-facing information should help the buyer decide: dimensional drawing, compatibility range, intended use, material/property description, supported ratings and conditions, installation instructions, pack size and delivery promise. Internal model versions and evidence identifiers belong in the engineering system unless they serve an actual buyer need.

Product data must use the same controlled revision as production and inventory. The engine should be able to identify which lot was shipped against which offer and which version of a claim applied. Returns and failure reports then become evidence for quality investigation, design changes or revised configuration limits.

### 15.5 Tooling strategy and SKU breadth

Compare dedicated molds, interchangeable inserts in shared bases, family molds, controlled modification of blanks and qualified external production. The decision should depend on the actual geometry, material/process compatibility, order mix, tool life, inspection cost and change frequency.

For family molds, explicitly model the quantities of different parts produced together. If the sales mix differs from the cavity output mix, lower tooling cost may be offset by unwanted inventory or repeated changeovers. A family name is not proof that all variants can share a thermal/process window or production cycle.

The proposed configuration compiler should resolve a customer selection into an allowed SKU/BOM/tool route and identify the claim scope that applies. It should return an engineering review when a selection falls outside the released family. An unusual option must not silently acquire the ratings of the closest standard SKU.

Launch a bounded product family and expand after repeat demand. Too many material, color, thread, size and package combinations can consume working capital even when each cavity is inexpensive. The relevant measure is usable capacity and stock supporting actual orders, not the number of designs in a catalog.

### 15.6 Economics: contribution, inventory and cash

The catalog model is a planning proposal, not a margin forecast. For SKU \(s\), define unit contribution as:

\[
m_s = r_s - v_s.
\]

Here \(r_s\) is net revenue per original unit shipped, after discounts and expected refunds, excluding sales tax. \(v_s\) contains the incremental material/conversion cost adjusted for accepted yield, packaging, fulfillment, channel/payment fees and expected return handling, replacement and support costs. Refunds already reflected in \(r_s\) must not be subtracted again in \(v_s\).

Period operating break-even requires:

\[
\sum_s q_s m_s \ge F.
\]

\(F\) represents the relevant period's fixed operating costs. Treat labor and machine cost consistently between variable and fixed categories. A single-SKU tooling-payback shortcut is meaningful only with positive contribution, a stated fixed-investment allocation and credible demand; it does not prove the operation's overall profitability.

Cash recovery adds working capital and investment timing. A simplified pre-tax, pre-financing comparison is:

\[
\sum_t\left(\sum_s q_{s,t}m_{s,t} - F_t^{\mathrm{cash}} - \Delta WC_t\right) \ge I.
\]

In this cash comparison, \(F_t^{\mathrm{cash}}\) excludes noncash depreciation and amortization, financing and income taxes. Upfront investment \(I\) excludes any working capital already counted in \(\Delta WC_t\), including initial inventory when it is included there. Use cash-consistent contribution inputs.

Keep tooling cash outlay distinct from accounting amortization so the same investment is not counted twice. A full financing case adds the applicable tax, debt and payment timing. Unsold inventory, distributor/customer terms, supplier minimums, returns and rejected production can create cash pressure even when a unit price appears attractive.

Maintain separate direct-sale and distributor scenarios with actual quoted terms. Distributor access, discount, inventory expectations, packaging requirements and demand are unresolved until supported. The funding assessments in Section 14.6 apply to the legal entity and actual costs; a catalog launch does not automatically convert ordinary commercial work into R&D.

### 15.7 Proposed catalog pilot and relation to the discovery engine

The first pilot should select a few closely related SKUs only after a specific customer or user group supplies evidence of need. Begin with paid samples or defined small orders, assess accepted delivery and repeat demand, then choose whether to stock, add cavities, bring production in-house or expand configurations.

| Pilot decision | Evidence to collect |
|---|---|
| What problem does this SKU solve? | Installation/interface requirements, current alternatives and the reason customers would choose it |
| Can it be supplied as described? | Defined configuration, measured fit/function, manufacturing repeatability and applicable claim evidence |
| Can customers choose it correctly? | Clear dimensions, compatibility, instructions, package quantity and observed support/return issues |
| Is it commercially repeatable? | Actual contribution after channel costs, repeat orders, delivery performance and inventory aging |
| Does tooling or stock expansion pay? | Confirmed demand mix, realistic yield/utilization, setup burden, cash commitments and alternative routes |
| Does a new formulation help? | A requirement not met by the approved material/process, permitted design freedom and a scoped experimental campaign |

Catalog demand and return data can identify research questions. For example, repeated failures under a defined cleaning exposure may justify a material/process study; excessive fitting variation may justify tooling/metrology work. The research question should follow the evidence rather than forcing each SKU into a new-chemistry project.

Build-to-print custom work, configurable catalog products and formulation research share the material/process/evidence substrate. They retain different authorities: the customer approves a custom specification, the product owner releases a catalog claim, and the research team evaluates experimental hypotheses. A scientifically promising result becomes a sales claim only through the appropriate product-validation and release process.

Customer-specific designs should become reusable catalog IP only when the relevant rights permit it. Preserve the data/model permissions already specified in Section 13.6.

### 15.8 Acceptance cases

The catalog extension should demonstrate that it can:

- Keep a plain grommet's fit/edge-protection evidence distinct from a complete gland's anchorage or sealing claim.
- Distinguish an open housing shell, an evaluated empty enclosure and a finished sensor assembly.
- Resolve a product-family rating to supported SKU/configuration variants and expose unsupported modifications.
- Keep resin recognition separate from electrical-enclosure, ESD and ingress performance.
- Apply destination-market and intended-use distinctions without assuming every mechanical accessory requires every certificate.
- Map SKU revisions to actual tool/cavity, material lots, production and shipped inventory.
- Represent a manufacturer as a supplier, competitor or potential buyer according to the specific program.
- Compare family-tool savings against incompatible demand mixes and unwanted inventory.
- Separate net revenue, variable cost, fixed cost, upfront investment and working capital without double counting.
- Feed genuine field/production evidence into research while preserving commercial rights and release authority.

This section defines product and commercial workflows for a possible future catalog. It does not claim that a product is certified, an IP/ESD rating established, a storefront launched, a mold built or a customer order secured.

## 16. Measurement services, Orphic logistics and the Kanata supply memo

This section assesses the user's proposed three-lane sequence: Notation measurement/fixture services, Orphic logistics/evidence services, and Bespoke Polymer handling products and precision parts. It updates commercial sequencing while retaining the polymer discovery/compiler architecture and Sections 12–15. Dates and current program observations are assessed as of October 27, 2026, America/Toronto.

**Recommended direction:** prioritize a narrow, demonstrably deliverable measurement/fixture offer; develop a role-defined logistics monitoring pilot with capable partners; and advance polymer products through demand and qualification evidence before committing to a multi-press cell. These are recommendations, not claims of existing commercial capability or authorization to file applications.

### 16.1 Correct the supply-gap evidence

KNBA reports 802 companies in the study and 30,978 direct jobs. Its C$17.9 billion figure is modeled 2025 output across Canada, including direct, indirect and induced effects. The 48.3% and 0.6% figures come from a technology-subsector breakdown; the latter is the output share of “VARs and Parts Suppliers,” not local sourcing penetration. These figures do not measure polymer purchasing or an unmet supply gap. [KNBA, Economic Impact Analysis 2026, printed pages 5 and 11](https://www.kanatanorthba.com/wp-content/uploads/2026/05/KNBA-Economic-Impact-Analysis-2026.pdf).

The import values are traceable, with a dataset distinction:

| 2024 imports from China | Canadian Importers Database concentration-table total | Separate Trade Data Online total shown by ISED |
|---|---:|---:|
| HS 392690, residual plastic-article category | C$599,096,000 | C$568,096,360 |
| HS 853669, electrical plugs/sockets at no more than 1,000 V | C$135,422,000 | C$135,974,558 |

ISED explains that raw CID data differ from processed/revised TDO data. These are national product-category totals; they are not Kanata polymer demand, and complete electrical connectors are not equivalent to their plastic components. [ISED, HS 392690 China](https://ised-isde.canada.ca/app/ixb/cid-bdic/exportingCountries.html?countryCode=553&hsCode=392690); [ISED, HS 853669 China](https://www.ised-isde.canada.ca/app/ixb/cid-bdic/exportingCountries.html?countryCode=553&hsCode=853669).

The hardware directory is a prospecting source, not a supplier census. It includes CAPLINQ's encapsulants/thermal-interface activities even though it does not readily expose an injection-molder category. [KNBA, semiconductor directory](https://www.kanatanorthba.com/wp-content/uploads/2026/05/KNBA-Ontario-semiconductor-directory.pdf). A missing category does not prove absent suppliers or unmet demand.

Add a MarketEvidence record with geography, denominator, period, industry/product classification, dataset/version, currency and evidence type. Keep economic output, GDP, sales, purchaser spend, imports and obtainable revenue distinct. A market-gap hypothesis should cite the actual job, incumbent alternative, qualification problem and buyer economics that support it.

### 16.2 Three lanes, one evidence platform

| Lane | Proposed first offer | What must be true before a paid delivery | Trigger for expansion |
|---|---|---|---|
| Notation measurement and fixture work | Defined test/analysis campaign, fixture design and inspection/evidence package | Suitable methods, instruments or qualified partners, competent execution, agreed uncertainty/acceptance scope and data rights | Repeatable paid work and a reusable validated method family |
| Orphic shipment monitoring and coordination | Shipment requirement plan, partner handoff, condition/custody evidence and exception reporting | Legal roles, partner responsibilities, actual shipment/data classification, agreed service limits and workable monitoring | Demonstrated delivery value and readiness for any expanded forwarding, custody or controlled-data role |
| Bespoke Polymer parts/catalog | One customer-backed fixture, tray/carrier, accessory or other bounded product family | Defined use, customer or product requirements, feasible route, qualification evidence and unit/program economics | Repeated demand supporting tooling, dedicated equipment, controlled production or a broader catalog |

These lanes can share customer relationships and scientific representations. They should have separate offers, cost records, contracts, decision authorities and evidence of readiness. Brand names do not establish separate legal entities, and separate corporations do not automatically share registrations, customer data rights or tax limits.

The proposed commercial loop is to learn a specific customer problem through an appropriately scoped service, establish a repeatable technical solution, and evaluate whether a recurring product or qualified process is justified. Avoid treating every service customer as a future parts buyer or every dataset as reusable formulation IP.

### 16.3 Make the measurement-and-fixture offer concrete

A useful initial service description is: **a defined engineering question answered by a controlled measurement or test campaign, accompanied by the fixture definition, observations, uncertainty evaluation and scoped conclusion.** The work must be deliverable with actual capability. A software architecture or an instrument connection alone is not proof of laboratory competence.

ISO/IEC 17025 addresses laboratory competence, impartiality and consistent operation. Where a customer requires accredited results, the laboratory's actual accredited scope must cover the required work, whether internal or subcontracted. [ISO/IEC 17025 scope](https://www.iso.org/standard/66912.html). Do not present an engineering report as an accredited laboratory report without that basis.

NIST defines metrological traceability through a documented calibration chain and emphasizes that traceability alone does not establish fitness for purpose. [NIST, metrological traceability policy](https://www.nist.gov/calibrations/traceability). The engine should therefore distinguish an instrument's calibration evidence from the uncertainty and adequacy of the actual measurement result.

Proposed first work-order template:

| Element | Required content |
|---|---|
| Question and measurand | Defined quantity/function, specimen population and decision the result will inform |
| Requirement | Customer criterion, units, test conditions and the agreed treatment of uncertainty near acceptance limits |
| Method and fixture | Controlled procedure, fixture/datum definition, mounting/alignment, preparation and relevant environmental conditions |
| Capability | Instrument ranges/resolution, calibration evidence, acquisition behavior, operator competence and partner scope where used |
| Trial structure | Samples, repeats/reference checks, condition sequence and basis for any population inference |
| Data | Raw observations, timestamps/quality flags, specimen/lot identity, deviations and retained transformation/analysis versions |
| Uncertainty | Measurement model, significant contributors, correlations where relevant, evaluation method and reporting convention |
| Conclusion | Results and limitations; scoped conformance decision only when the agreed decision rule supports it |
| Deliverable | Fixture files where contracted, inspection/test report, relevant raw data and authorized evidence references |

The GUM framework is a basis for evaluating measurement uncertainty; implementation should retain the adopted edition and method rather than copying one universal percentage. [BIPM, JCGM publications](https://www.bipm.org/en/committees/jc/jcgm/publications). Instrument resolution, fixture alignment/compliance, repeatability, drift, environmental influence and calibration contributions can matter differently for different measurements.

Three illustrative applications connect this service to the polymer strategy:

1. **Retention or insertion behavior:** a defined clip, cap or cable-entry interface; measure the relevant force/displacement response using a supported fixture and method.
2. **Dimensional fit and repeatability:** a fixture, carrier or enclosure interface; relate observations to drawing datums, conditioning and the actual production population.
3. **Condition-exposure assessment:** a specified component or packaging configuration; compare appropriate before/after measurements under an agreed exposure plan, using partner laboratories where required.

These are examples for capability and customer review, not claims that the necessary instruments, methods or qualified personnel are already available.

GaugeLink can acquire supported observations; NCP can coordinate the campaign; State-Ledger can preserve revisions and evidence. Equipment controllers and responsible operators retain physical test execution. A retained data hash supports record integrity; it does not prove calibration, correct fixture setup, sensor placement or sample representativeness.

Keep measurement uncertainty, production variation and a machine-learning model's predictive uncertainty separate. A narrow confidence interval from repeated readings does not erase systematic error, and many readings of one specimen do not establish lot-to-lot performance.

**Testbed access:** Area X.O advertises RTK, C-V2X and 5G/precommercial connectivity capabilities. DND identifies Area X.O and NRC facilities in the DIANA network and describes competitive selection for supported innovators. These are possible facilities/partners to investigate; they do not establish access, free capacity, polymer-testing suitability or customer demand. [Area X.O, connectivity](https://areaxo.com/connectivity/); [DND, DIANA network announcement](https://www.canada.ca/en/department-national-defence/news/2024/03/canadian-test-centres-and-accelerators-join-nato-diana-network.html).

### 16.4 Define Orphic's actual role before a controlled-freight offer

Orphic can be investigated as a shipment-planning, monitoring and evidence service built around established operators. The operating role must follow actual contracts and activities rather than a software label.

| Role | Proposed responsibility boundary |
|---|---|
| Software/data service | Requirements capture, permitted tracking/condition data, evidence organization and agreed alerts |
| Coordination service | Customer/partner handoffs and exception handling within the contracted authority |
| Contracting freight forwarder | Arranges transport and fulfills applicable forwarding/reporting responsibilities |
| Performing carrier / warehouse | Physical movement, custody, handling and storage within its scope |
| Licensed customs broker | Authorized customs activities within its licence and client authorization |
| Importer / exporter / consignor | Retains its own declarations, classification and other applicable responsibilities |
| Controlled-data service provider | Access, storage and operations assessed against the actual data and required safeguards |

CBSA defines a freight forwarder by causing goods to be transported for another party. Applicable reporting obligations can arise without truck ownership or physical custody. [CBSA, D3-3-1](https://www.cbsa-asfc.gc.ca/publications/dm-md/d3/d3-3-1-eng.html). The engine must not decide legal role merely from asset ownership.

CBSA also distinguishes general authorized representation from customs accounting/payment undertaken as an agent under section 32, which requires a licensed customs broker. Importers retain responsibility for their transactions. [CBSA, licensed customs brokers](https://www.cbsa-asfc.gc.ca/services/cb-cd/menu-eng.html). A partner licence is not an Orphic licence, and an evidence packet is not itself a submitted customs declaration.

Proposed shipment records should identify:

- Contracting legal entities and authorized roles.
- Goods, packaging configuration, destination and service requirements.
- Shipper, consignee, importer/exporter, forwarder, carrier, broker and custody parties.
- Value/insurance conditions separately from ESD, cleanliness and environmental requirements.
- Controlled-goods, export/import-control and dangerous-goods assessments as distinct classifications.
- Permitted data/documents and recipient/access scope.
- Approved route/service, monitoring plan, escalation authority and customer acceptance rules.
- Actual custody events, sensor records, deviations, exception decisions and delivery evidence.

**Condition monitoring is not proof of cargo protection by itself.** A proposed lane qualification should consider the actual packaging, sensor calibration and placement, environmental limits, logging interval, clock behavior, missing data, handoffs and available responses to excursions. Package-air temperature is not automatically product temperature; one logger does not establish uniform conditions throughout a load. These are engineering requirements to validate for the chosen service.

Similarly, a temperature-controlled vehicle does not establish ESD protection or cleanroom compatibility. Those properties need an appropriate package/handling system and product-specific requirements. A receiving environment's particle classification does not automatically describe the delivered article's surface or molecular cleanliness.

Use initial pilots to evaluate a bounded, agreed service. A software replay can verify data handling and alert logic, but actual lane performance requires an appropriately authorized physical trial or operational evidence. Do not describe a replay as a validated transport service.

**Controlled goods/data:** the current registration page requires a demonstrated access need and reports delays beyond the 32-business-day service standard. [PSPC, registration](https://www.canada.ca/en/public-services-procurement/services/industrial-security/controlled-goods/about-program/register.html). The registration guideline says the certificate is non-transferable. [PSPC, registration guideline](https://www.canada.ca/en/public-services-procurement/services/industrial-security/controlled-goods/about-program/register/guideline-program-registration.html).

Prepare the application around the actual eligible legal person, sites, activities and anticipated controlled access. If Notation, Orphic and Bespoke are brands of one entity, assess that entity's scope. If they are separate entities, do not assume one registration follows work between them. Filing before a future corporation exists is not a substitute for registering the eventual applicant.

PSPC's cloud guidance makes actual access and provider operations relevant to controlled-data handling. [PSPC, controlled-data cloud guidance](https://www.canada.ca/en/public-services-procurement/services/industrial-security/controlled-goods/program-requirements/guidance-using-providing-cloud-solutions.html). Classify the documents and data before routing them into a research corpus, shared model context, support workflow or external service. High value, ESD sensitivity and semiconductor use are not sufficient classifications by themselves.

Transport Canada's rules assign dangerous-goods classification responsibility to the consignor. [Transport Canada, Part 2](https://tc.canada.ca/en/dangerous-goods/part-2). Applicable batteries, chemicals or other contents require their own assessment; not every semiconductor shipment is dangerous goods. No blanket exemption or registration requirement for every courier is asserted here.

### 16.5 The tray/precision-parts lane has product-specific gates

The proposed combination of incorporation, ISO 9001, S20.20, UL94 materials, RoHS/REACH declarations and two or three presses is not a universal tray-qualification package. Sections 14–15 already distinguish the organization, facility, material, product and intended use.

A tray-family requirement should specify the actual article/part carried, contact locations, pocket/stacking/robotic interfaces, temperature/cleaning exposure, ESD/cleanliness behavior, dimensional limits, reuse/durability, traceability and customer acceptance. These inputs may support molding, thermoforming, machining, inserts or a partner-produced solution. The correct route and press count follow the requirement and capacity model.

The initial ESD product should use a defined grade/construction with appropriate evidence. A custom conductive/dissipative formulation is a separate research campaign when justified, with permitted design freedom and new validation. Do not let the formulation optimizer silently change a released product.

**RoHS:** the directive addresses in-scope electrical/electronic equipment. A passive shipping tray is not automatically EEE because it carries electronics. Customer material restrictions may still apply contractually. [European Commission, RoHS](https://environment.ec.europa.eu/topics/waste-and-recycling/rohs-directive_en).

**REACH:** relevant article obligations depend on substances, concentration, applicable restrictions, market and supply-chain role. Candidate List communication and Annex XVII restrictions are distinct; a blanket declaration should not hide the assessed scope. [ECHA, substances in articles](https://echa.europa.eu/regulations/reach/candidate-list-substances-in-articles); [ECHA, restrictions](https://echa.europa.eu/information-restricted-substances).

Add a ChemicalDeclaration record with exact article/grade/color, issuer, date, substance/list revision, applicable requirements/exemptions, evidence basis, intended market and responsible importer/customer role. Changes in ingredients, supplier declarations or applicable lists trigger a scoped review. Do not use a universal company-wide “REACH certified” flag.

**Equipment sequencing:** compare partner capacity, one suitable cell and a multi-cell operation. Account for actual demand, incompatible materials/contamination constraints, shot/machine fit, tooling, auxiliaries, maintenance, inspection and staffing. A second or third press requires a quantified production or continuity justification; it is not a certificate.

The user's proposed family commissioning support can be incorporated as a named commissioning workstream with defined availability, responsibilities, training and acceptance evidence. It does not replace machine-specific verification or the staffing needed for ongoing production. Preserve this as a planning input rather than an established staffed capability.

Clean production requirements should be designed before a product that depends on them is sold. Physical clean-area investment can be staged or obtained through a capable partner. A calendar date such as month 18 does not override an earlier customer's required production environment.

### 16.6 Correct the funding assumptions for this sequence

| Mechanism | Verified scope | Consequence for the proposed roadmap |
|---|---|---|
| ISC Challenge Stream, Phase 1 | Normally up to C$150,000 and six months for selected feasibility proposals; some calls vary. Must address a published challenge and applicant criteria. [ISED](https://ised-isde.canada.ca/site/innovative-solutions-canada/en/challenges) | Identify a matching open call before preparing an application; ordinary test services are not automatically funded |
| IDEaS Competitive Projects, Component 1a | Up to C$250,000 over six months for a selected defence/security challenge solution at the relevant maturity. [DND](https://www.canada.ca/en/department-national-defence/programs/defence-ideas/element/competitive-projects.html) | The stream and specific challenge matter; later phases are separate decisions |
| Ontario Made Manufacturing Investment Tax Credit | Current CRA guidance lists 15% for the specified period after May 14, 2025 and before 2030; qualifying CCPC treatment is refundable, while the expanded non-CCPC treatment is non-refundable. [CRA](https://www.canada.ca/en/revenue-agency/services/tax/businesses/topics/corporations/provincial-territorial-corporation-tax/ontario-provincial-corporation-tax/ontario-made-manufacturing-investment-tax-credit-en.html) | Assess legal entity, asset, Ontario use and timing; a credit is not an upfront purchase discount |
| OTTF | Ordinary three-year operating-history and other eligibility requirements remain as detailed in Section 14.6 | Do not include an assumed award in a newly formed operation's base capital budget |
| IRAP / SR&ED | Actual innovation/experimental-work and expenditure criteria remain as detailed in Section 14.6 | Separate routine service delivery/commissioning/QC from eligible research questions and costs |

Ontario states the manufacturing-credit amendments were implemented November 27, 2025. [Ontario, manufacturing investment credits](https://www.ontario.ca/page/ontario-made-manufacturing-investment-tax-credit-and-expanded-ontario-made-manufacturing). The measure is not merely an unpassed proposal.

The annual manufacturing-credit investment limit is C$20 million, shared among associated corporations. Current rules distinguish pre-2026 Class 53 machinery from qualifying Class 43(a) property after 2025. Used machinery is not subject to a universal new-only rule for this credit, but transaction, exclusion, use and timing conditions still apply. Review the actual asset rather than borrowing SR&ED's separate used-property treatment. [CRA, Schedule 572 instructions](https://www.canada.ca/content/dam/cra-arc/formspubs/pbg/t2sch572/t2sch572-26e.pdf).

A service-only measurement instrument does not become eligible manufacturing machinery merely because its customers are manufacturers. The tax assessment must follow actual use and the applicable asset rules.

Retain gross capital cash needs, financing, expected credit/assistance, qualifying-cost adjustments and cash-receipt dates separately. Associated entities, other assistance, disposals and changes of use can affect calculations. No applicant eligibility, live-challenge match, award or tax-credit entitlement is established by this architecture.

### 16.7 Replace calendar commitments with evidence milestones

The user's month ranges are useful planning horizons. They should not imply that customer demand, accreditation, registration, funding or equipment readiness will occur on schedule.

| Planning horizon | Proposed work | Evidence required for the next commitment |
|---|---|---|
| Months 0–3 | Select one measurement/fixture service; establish capability/partner scope; prepare a bounded paid pilot and its deliverables. Define Orphic roles and a non-overclaimed monitoring offer. Identify the actual legal entity and controlled-access need. Screen live challenge calls. | An agreed customer problem, competent deliverability, actual responsibilities and a funded operating plan |
| Months 3–9 | Deliver/review pilots; assess repeat demand, method repeatability and actual contribution. Complete entity/registration work when applicable. Build the required QMS and supplier relationships. Develop one product-family requirement and route comparison. | Repeatable customer value, credible workload, qualification path and cost/cash evidence |
| Months 9–18 | Consider tooling or a first cell when the defined product family justifies it; qualify product/process and complete the credentials the actual customer requires. | Accepted production evidence, utilization case and sufficient working capital; expand press count only with additional justification |
| Month 18 onward, or earlier if required | Consider additional controlled production, clean-area or aerospace-QMS scope | A program that needs the capability and can support its cost; no blanket wait until this date if an earlier product depends on it |

The broker/forwarder relationship must be ready before an offered cross-border service relies on it; it cannot be deferred until after the service is sold. Likewise, the appropriate legal entity must exist and be eligible before its applications and contracts are undertaken. These are dependencies, not fixed month assignments.

ISO 9001, S20.20 and AS9100 timing should follow contractual need and operational readiness. The cleanroom and product-cleanliness distinction remains as stated in Sections 12 and 14. Production and service offers should be honest about their current scope at every stage.

### 16.8 Shared architecture and reviewable first work orders

The shared platform can treat all three lanes as evidence-producing campaigns:

1. Define the requirement and responsible parties.
2. Resolve method, material/process or transport options against actual capability.
3. Identify applicable qualification, access and commercial constraints.
4. Compile an authorized plan with retained versions.
5. Capture observations and actual execution.
6. Evaluate against the agreed criteria, including uncertainty where relevant.
7. Release a scoped result or identify the next experiment/change.

Proposed additions to the shared model are MeasurementCapability, MethodRevision, UncertaintyBudget, MeasurementDecisionRule, LegalEntityRole, ShipmentRequirement, LaneQualification, CustodyEvent, ConditionObservation and ChemicalDeclaration. Reuse the existing evidence and verification identities rather than introducing an unrelated ledger for each business line.

NCP coordinates the workflow; GaugeLink and other validated adapters capture observations; State-Ledger preserves source/configuration/result lineage; relevant scientific workers support analysis; the Industrial Twin represents the tested physical configuration within its validated scope. Human and external authorities retain their actual review, certification, declaration and release responsibilities.

Proposed first work orders are concrete without inventing unavailable customer specifications:

| Work order | Required inputs | Reviewable output |
|---|---|---|
| Measurement/fixture pilot | Real sample/interface and question, available instruments/partners, required range/tolerance, data rights and customer criterion | Quoted scope, controlled fixture/method, uncertainty plan, raw-data structure and report template; actual test report after authorized execution |
| Orphic monitoring pilot | Named principal/partners, actual role allocation, goods/data classification, package/lane and condition limits | Responsibility matrix, monitoring/evidence plan, exception procedure and a scoped pilot result |
| Polymer family pilot | Customer-backed requirement or paid catalog demand, approved material/design freedoms, route/equipment options | Design/material/process comparison, qualification plan, economics and capacity decision; production only after the applicable release |

A shipment-monitoring dataset can inform package or material questions only when the observed exposure is linked to the real package/part configuration and a relevant performance outcome. Similarly, a fixture campaign can support formulation/process learning only when specimen/material history and data-use rights are known. Commercial adjacency does not by itself make the datasets scientifically interchangeable.

### 16.9 Acceptance cases and completion boundary

The proposed extension should demonstrate that it can:

- Store output, GDP, imports, supplier-category output and actual purchasing demand with the correct denominators.
- Retain CID versus TDO dataset/version distinctions instead of silently choosing a convenient market number.
- Produce a measurement result with a supported uncertainty evaluation and distinguish it from calibration evidence and a model prediction.
- Match a required accredited service to the actual provider scope without treating software traceability as laboratory accreditation.
- Distinguish operational monitoring from forwarding, custody, brokerage and importer responsibilities.
- Apply controlled-data classification to actual content/access and map registrations to the correct legal person.
- Keep commercial value, ESD, cleanliness, environmental, dangerous-goods and controlled-goods requirements separate.
- Qualify one tray/product family through its actual use and evidence rather than a generic certificate bundle.
- Assess chemical declarations by article, market, substance/list revision and responsible role.
- Screen challenge funding against an actual call and keep tax credits distinct from approved cash or generic startup grants.
- Justify each production-capacity addition with demand, qualified process capability and cash-flow evidence.
- Preserve the earlier silicone, packaging, precision-material and catalog workstreams as connected options.

Revision 0.5 adds a verified commercial-sequencing and service architecture. It does not claim that market demand has been proven, laboratory/transport capability validated, controlled-goods registration filed, a funding proposal submitted, a machine purchased or an industrial service launched.

## 17. Chemical engineering research, recursive experimentation and production transfer

**Revision:** 0.1 — companion to architecture revision 0.6  
**Scope:** polymer and silicone research, formulation, processing, simulation, testing and production transfer.  
**Implementation status:** a bounded Python reference core is implemented and exercised. All numerical demonstration results use invented material parameters and synthetic observations. No physical material, manufacturing process, certification or production release has been established.

### 17.1. Program decision

Build the engine around a **material–process–structure–performance relationship with retained evidence**. Its deliverable is an exact material definition, an applicable process window, a measurement package and a scoped decision.

The program has four initial campaign types:

| Campaign | First question | Initial design freedom | Principal output |
|---|---|---|---|
| Fixed-grade thermoplastic part | Can this exact purchased grade make this geometry reproducibly? | Permitted process conditions, then controlled geometry/tool changes | Material card with provenance, process model and dimensional/functional evidence |
| Commercial LSR part | Can the supplier-defined system fill, cure and meet the part requirement? | Metering accuracy, permitted thermal/fill/cure history and finishing | Cure/flow characterization and a process-development dossier |
| Custom formulation or compound | Which feasible composition and preparation history meet the requirements? | Declared ingredient proportions and process variables | Formulation revision, mixing procedure, property tradeoffs and confirmation plan |
| Packaging and hollow parts | Which intermediate and forming history produce the required wall structure and service performance? | Preform/parison geometry, thermal history and permitted forming controls | Intermediate-state model, thickness/structure map and container tests |

These are parallel scientific definitions. The first physical campaign should use one exact commercial grade and a simple, instrumentable geometry, chosen against the available laboratory and customer requirement. That establishes a working measurement and data path before adding chemistry changes, multiple machines or multilayer interfaces.

The existing packaging, semiconductor, photonics, high-purity and specialty-silicone opportunities remain application requirements. They do not supply material parameters or demonstrate that a particular process is suitable.

### 17.2. The chemical engineering model

Represent a result as

\[
y=f(c,s_0,u(t),g,e;\theta)+\delta+\epsilon.
\]

Here, \(c\) is composition or the exact grade; \(s_0\) is incoming state; \(u(t)\) is actual process history; \(g\) is geometry; \(e\) is the measurement/service environment; \(\theta\) is the model parameter set; \(\delta\) is model discrepancy; and \(\epsilon\) is observation variation.

A grade label alone leaves important state variables unresolved. The campaign must identify which of moisture, molecular distributions, prior heat exposure, dispersion, orientation, crystallinity or cure state matter to its question. Unknown variables remain unknown; they are not populated from a generic value without a traceable assumption.

Use a model hierarchy:

| Level | Appropriate work | Evidence needed before stronger claims |
|---|---|---|
| Accounting and constraints | Mass closure, active content, equivalent ratios, admissible materials, machine capability | Identified bases, supplier restrictions, equipment limits |
| Reduced physics | Thermal balances, residence-time summaries, cure kinetics, simple rheological fits | Relevant measured curves and numerical checks |
| Detailed process simulation | Fill/pack/cool/warp, extrusion, stretching, coupled cure/flow or package stress | Grade-specific parameter provenance, geometry, boundary conditions and solver verification |
| Statistical surrogate | Fast predictions, residual correction, candidate ranking and uncertainty | Grouped training/evaluation design and applicability checks |
| Molecular or mesoscale models | Structure/property hypotheses, interfacial interactions and network effects | An appropriate representation, force field/model assumptions and observable validation targets |
| Production model | Process window, drift, variation and acceptance | Independent lots/setups, measurement capability and the exact release scope |

Use the cheapest model that can resolve the current decision. A more detailed simulation is useful only when its parameters and boundary conditions can be supported.

CRIPT offers a primary precedent for linking material, process, computation and data records, including preparation and characterization history. Our record contracts are an implementation proposal, not a claim of direct CRIPT compatibility. [S1]

### 17.3. Thermoplastic research and process development

The first thermoplastic campaign holds the grade, material specification and part geometry fixed. Changing conductive filler, pigment, stabilizer, blend ratio or regrind policy can change the material or qualification scope; such a change needs an explicit campaign revision.

The physical model should follow the sequence:

1. Incoming material and moisture/history.
2. Viscosity across relevant temperature, shear and pressure conditions.
3. Density/specific volume, heat capacity, conductivity and applicable phase transitions.
4. Filling, packing, gate freeze and cooling.
5. Orientation, crystallinity where applicable, residual stress, shrinkage and warpage.
6. Finished-part mechanical, electrical, dimensional and service behavior.

Cross-WLF is one candidate viscosity model. Autodesk documents its temperature, shear-rate and pressure dependencies and fitted coefficients. This is a model family to characterize, not a universal material card. [S2]

**Property-level provenance is essential.** Autodesk's material documentation states that some properties can be assigned from a comparable generic grade where the selected material was not tested. Therefore, each coefficient set needs a source, method, measurement/borrowing status and applicability range. A material-card filename alone cannot establish that every property was measured for the chosen grade. [S3]

Proposed initial work package:

| Work package | Measurements or input | Decision |
|---|---|---|
| Reference condition | Lot identity, conditioning, machine/tool configuration, repeat parts | Can the measurement and process repeat adequately? |
| Material characterization | Rheology, thermal analysis, moisture and pVT where needed | Which constitutive parameters are identifiable and supported? |
| Process screening | Actual temperature, pressure, screw position and timing; part mass and dimensions | Which variables dominate quality and variation? |
| Simulation calibration | Fill/pressure/temperature and dimensional observations | Which physics parameters or boundary conditions need correction? |
| Independent validation | New lots and setup episodes excluded from fitting | Does prediction transfer to the intended population? |
| Window confirmation | Selected nominal and boundary conditions with functional testing | Is there an adequate operating region rather than one favorable shot? |

For an ESD carrier, electrical measurements on the finished geometry remain their own response channel. Add conditioning, electrode arrangement, measurement locations, wear and particulate requirements when applicable. A mechanical simulation or a conductive ingredient does not establish finished-part ESD performance.

For PEEK, LCP, PEI and other engineering resins, use the chosen grade's processing and characterization evidence. The engine should not dispatch every material through the same temperature range, isotropic shrinkage model or machine capability assumption.

### 17.4. Commercial silicone and custom formulation are distinct campaigns

#### Commercial LSR

Start with the supplier-defined A/B system, its ratio basis, permitted additives and finishing requirements. Preserve component-lot genealogy. Some pairing rules are supplier-specific: WACKER's guide states that its LSR A and B components should share a batch number because the cure systems are matched within a batch. That becomes a binding rule for a campaign using the applicable supplier system, not a universal assumption about every silicone. [S4]

Measure the actual metered amounts, time since mixing, mixing conditions, material and tool temperatures, pressure/fill history, cure response and finished-part properties.

A candidate cure model may have the form

\[
\dot{\alpha}=(k_1(T)+k_2(T)\alpha^m)(1-\alpha)^n,
\qquad
k_j(T)=A_j\exp[-E_j/(RT)].
\]

Induction or diffusion limitations may require additional terms. Autodesk documents an nth-order/Kamal-type family with induction and reaction-heat information; its use in software does not demonstrate suitability for a particular compound. [S5]

A coupled energy balance can include conduction, flow, viscous heating and reaction heat:

\[
\rho C_p\frac{DT}{Dt}
=\nabla\cdot(k\nabla T)+\Phi+\rho\Delta H_r\dot{\alpha},
\]

where \(\Delta H_r>0\) is the magnitude of exothermic heat release under this sign convention. The campaign declares omitted terms and justifies simplifications.

Keep separate observables for cure torque, characteristic torque times, calorimetric conversion, gelation, demolding strength, hardness, tensile/tear behavior and compression set. A torque-derived t90 is not automatically 90% chemical conversion. ASTM's public description also notes that different cure-meter designs can produce different torque and time responses, requiring compound- and condition-specific correlation before pooling their results. [S6]

#### Custom silicone and other reactive formulations

Here the optimizer may vary authorized composition. The search needs:

- Ingredient-definition revisions, actual lots and internal disclosure status.
- As-supplied amounts and active-content evidence.
- Reactive functionality per unit mass when available.
- Polymer molecular/functional descriptors, filler surface treatment and dispersion.
- Catalyst/inhibitor variables where authorized and identifiable.
- Mixing order, energy/history, temperature, residence and degassing.
- Cure and final-property measurements under defined methods.

Distinguish mass and functionality accounting:

\[
m_{\mathrm{active}}=f_{\mathrm{active}}m_{\mathrm{supplied}},
\qquad
c_{H,\mathrm{supplied}}=f_{\mathrm{active}}c_{H,\mathrm{active}},
\]

provided the active fraction accounts for the relevant functionality. The mass required as supplied is \(m_{\mathrm{active}}/f_{\mathrm{active}}\), not multiplied by the fraction.

A reactive-equivalent ratio can then be calculated as

\[
r_{H:V}=\frac{\sum_i m_i c_{H,i}}{\sum_i m_i c_{V,i}}.
\]

Every concentration must use compatible mass bases. Unknown equivalents remain unresolved. Gelest's supplier tables illustrate that hydride materials have different equivalent weights and functionality; an A:B mass ratio cannot replace this accounting. [S7]

Epoxy molding compounds, underfills and cyanate-ester systems require their own chemistry, filler-flow, adhesion, thermal-expansion and package-stress models. They should share evidence infrastructure with LSR without sharing fitted cure parameters.

For thermoplastic compounding, add residence-time distribution, distributive/dispersive mixing, degradation, shear heating and filler orientation. Screw speed alone does not describe an equivalent mixing history across different extruders.

### 17.5. Packaging, fluoropolymers and adjacent manufacturing routes

For hollow parts, retain the intermediate:

**incoming material → preform or parison state → forming history → final structure → service tests.**

Extrusion blow molding needs parison thickness/temperature, sag, die behavior, pinch-off and blowing/cooling. Injection blow molding needs the injected intermediate and transfer history. Stretch blow molding adds deformation and thermal history relevant to orientation and crystallization.

A shear-flow characterization does not automatically supply extensional behavior. Accuform's B-SIM description includes viscoelastic response, preform/parison temperature, parison sag and heat transfer when predicting thickness. This supports the required model distinctions, not a prediction-accuracy claim for a selected container. [S8]

Initial outputs should include thickness maps, mass, critical neck dimensions and the relevant leak, pressure, top-load, drop or barrier results. Multilayer work additionally needs layer continuity, interface adhesion and a justified relationship between structure and barrier performance.

Other routes remain separate process modules: sheet and twin-sheet thermoforming, profile/tube extrusion, rotational molding, powder forming/sintering, machining, welding and bonding. Material and process compatibility must be established at the grade and equipment level.

For high-purity fluid components, add wetted-surface identity, blanks and sampling controls, extractables/leachables, particles, exposure conditions, aging and joining/cleaning history. A result below an assay's detection or reporting limit does not establish zero contamination. Prior high-purity architecture requirements remain in Sections 12–13 of the canonical document.

### 17.6. Data transformation is a scientific operation

The data path is:

**retained source → extracted claim or acquired signal → semantic validation → linked material/execution/specimen → derived features → dataset snapshot → model → decision.**

A transformation records input hashes, source locations, code and parameter versions, units, exclusions, uncertainty assumptions and output hashes. Original signals and source documents remain available.

| Transformation | Required context | Example failure to prevent |
|---|---|---|
| Unit conversion | Quantity kind and dimensional meaning | Adding 273.15 to a temperature difference |
| Composition conversion | Denominator and supplied/active basis | Treating 10 phr as 10 wt% |
| Curve feature extraction | Baseline/filtering, sampling, geometry and algorithm revision | Treating a smoothed or undersampled peak as an observed peak |
| DSC processing | Sample mass, thermal program, integration and baseline method | Treating integrated heat as conversion without a justified total reaction enthalpy |
| Rheology fitting | Instrument geometry, corrections and fitted domain | Extrapolating one flow-index value into a viscosity surface |
| Process alignment | Clock synchronization, sample rate and event definitions | Aligning sensor streams by row number |
| Metrology transformation | Datum, fixture, conditioning and software revision | Confusing fixture deformation with part warpage |
| Assay processing | Qualifier, bound, method and extraction conditions | Replacing a censored result with zero |
| Dataset assembly | Groups, allowed uses and evidence origins | Mixing predicted values into physical validation |

NIST distinguishes absolute temperature conversion from temperature-interval conversion: 25 °C is 298.15 K, while a 25 °C difference is a 25 K difference. [S9]

For a recipe containing only 100 parts polymer and 10 parts filler, filler mass fraction is 10/110, or 9.0909 wt%. Additional ingredients change that denominator. Proprietary commercial A/B ingredients can have known supplied masses while their internal chemistry remains undisclosed.

Use twelve linked record types: SourceEvidence, MaterialDefinition, FormulationRevision, MaterialLot, ProcessPlan, ProcessExecution, Specimen, Observation, TransformRun, DatasetSnapshot, ModelRun and DecisionRecord. These are proposed contracts. The v0.1 code implements only the bounded quantity, formulation and observation normalization described below.

Evidence has two axes. Its nature is direct physical observation, reported claim, simulation, model prediction or synthetic demonstration; its capture channel identifies an instrument, manual entry, document extraction, solver or synthetic generator. A published physical result stays a reported claim until its evidential role is established. No file conversion can turn a simulated value into a physical measurement.

Attach permissions and permitted uses to source evidence and propagate them to derived artifacts. Cross-customer or cross-project learning requires the relevant data rights. JSON labels and hashes support traceability; they do not authenticate whether a person truthfully reported an instrument result.

### 17.7. Design experiments around independent units

Separate formulation, prepared batch, lot pairing, setup, shot, cavity/part, specimen and repeated reading.

Repeated readings estimate measurement behavior. Parts from one shot or batch are not independent material lots. When composition, temperature stabilization or tooling is hard to change, the experimental design needs appropriate blocking or restricted randomization.

NIST's design guidance treats mixture fractions and process factors as a combined space, and its split-plot guidance describes the distinct experimental units and error terms caused by restricted randomization. [S10, S11]

For an initial real campaign:

1. Define the measurand, conditions and required decision precision.
2. Check measurement repeatability and retained calibration evidence.
3. Establish reference controls and independent replication.
4. Use a feasible screening design to identify important variables.
5. Fit the smallest model supported by those experiments.
6. Reserve groups and later runs for prediction checks.
7. Select further experiments to resolve uncertainty or improve a candidate.
8. Freeze the final candidate and confirmation protocol.

The number of runs follows the effect size, variance, model complexity, blocking and required confidence. The demonstration's six initial observations and twelve update rounds are software settings, not a laboratory sample-size recommendation.

### 17.8. Recursive simulation and testing

The recursion operates on hypotheses and evidence:

1. Compile the requirement and permitted design space.
2. Check deterministic feasibility and identify missing information.
3. Run appropriate simulations and preserve failures.
4. Predict responses and separate their uncertainties.
5. Select the next measurement, experiment or simulation by its decision value and cost.
6. Execute through an available, separately authorized capability.
7. Ingest actual results, including failed property tests and process failures.
8. Compare predictions with observations, update admissible models and record the changed decision.
9. Stop, escalate or create a new campaign revision when the evidence demands it.
10. Confirm independently before making a manufacturing claim.

A proposed experiment can target a mechanism rather than the current optimum. For example, a cure failure may require a comparison of substrate/contact conditions against metering variation; adding more temperature points may not distinguish those explanations.

Use uncertainty appropriate to the question:

\[
s_{\mathrm{new\ part}}^2
=s_{\mathrm{mean}}^2+\sigma_{\mathrm{lot}}^2+\sigma_{\mathrm{run}}^2
\]

under a declared independence approximation. Predicting a new measurement adds measurement uncertainty. Shared calibration and lot effects require covariance terms. NIST's uncertainty guidance also distinguishes how uncertainty is evaluated from a simplistic random/systematic labeling. [S12]

A residual model can be written as

\[
y_{\mathrm{physical}}(x)=f_{\mathrm{simulation}}(x)+\delta(x)+\epsilon.
\]

The discrepancy term acknowledges that calibrated simulation can remain inadequate. Kennedy and O'Hagan's primary calibration work explicitly addresses model inadequacy as well as parameter uncertainty. [S13]

Additional cheap simulation cannot establish the missing simulation-to-reality relationship. A full multi-fidelity optimizer chooses the source or fidelity as well as the candidate; the current reference implementation does not do that. [S14]

Support explicit outcomes: awaiting measurements, no feasible candidate, insufficient information, model mismatch, budget exhausted, ready for confirmation, confirmation failed and confirmation completed. A stopping rule for research is distinct from a release rule.

### 17.9. Implemented reference core and actual result

The code package contains:

| Component | Implemented behavior |
|---|---|
| contracts.py | Explicit quantity conversion, supplied-mass/phr closure, uncertainty units, censoring, identity fields and evidence-channel consistency |
| physics.py | Invented first-order cure-dose model, uniform-temperature baseline and lumped thermal-lag comparison |
| adaptive.py | Six-feature Bayesian discrepancy fit with diagonal or full observation covariance; explicit candidate acquisition |
| workflow.py | Initial design, sequential updates, reference repeats, independent holdout lots, frozen model/candidate, diagnostic confirmation and output digests |
| CLI | Synthetic demo and strict JSON normalization commands |
| Tests | 45 fresh checks covering analytical limits, scientific data boundaries, covariance, replay, holdout separation and output preservation |

The fictional model computes

\[
D=\int_0^t k(T_s(\tau))\,d\tau,\qquad
\eta=\log D,\qquad
\alpha=1-\exp(-D).
\]

The baseline assumes instantaneous heating. The comparison uses a lumped heating time constant. A six-feature residual model learns on eta. The model is deliberately incomplete: it omits flow, reaction heat, autocatalysis, diffusion limitations, inhibition, spatial gradients and actual material properties.

Its alpha is a mathematical proxy. It is not measured chemical conversion, torque fraction, durometer, demolding readiness or a real production recipe. The transformed value at mean eta is not the expected alpha.

**Seed-42 demonstration:**

| Item | Recorded result |
|---|---:|
| Candidate process points | 195 |
| Initial synthetic observations | 6 |
| Sequential rounds | 12 |
| Total calibration observations | 18 across 3 synthetic lots |
| Held-out validation observations | 27 across 3 different synthetic lots |
| Diagnostic confirmation observations | 9 across 3 further synthetic lots |
| Validation RMSE in eta, uncorrected baseline | 1.23347 |
| Validation RMSE after initial calibration | 0.29649 |
| Validation RMSE after sequential updates | 0.26858 |
| Descriptive coverage of nominal 95% model intervals | 77.8% |
| Mean prediction error in eta | −0.16859 |
| Diagnostic confirmation readings above toy threshold | 9/9 |
| Physical measurements | 0 |
| Production status | NOT_QUALIFIED_SYNTHETIC_ONLY |

**The model needs revision.** Error decreased, but interval coverage and bias triggered the declared demonstration review rules. Those rules are explicit software heuristics, not validated statistical acceptance criteria. The passing toy readings do not override the diagnostic failure.

This run is retained. A revised model must treat inspected holdout results as development information and obtain new independent evaluation evidence. We have not tuned the example against its held-out results to manufacture a favorable coverage result.

The current acquisition is a documented custom finite-grid rule combining modeled feasibility, cost and exploration. It is not noisy expected improvement, full multi-fidelity Bayesian optimization or a proof of optimal experimental design.

The runtime was Python 3.12.14 and NumPy 2.3.5. The core dependency is NumPy 2.x; tests use the standard library. Source normalization does not require an external database or model service.

### 17.10. Production transfer and monitoring

Production qualification attaches to a defined scope:

**material/formulation revision + supplier/lot rules + tool/cavity + machine configuration + preparation and process window + inspection method + intended use.**

The transfer package should contain material specifications, process parameters and actual-history limits, measurement procedures, independent confirmation, traceability, handling/finishing requirements, deviation rules and the responsible approval.

A nominal point is not an operating window. Study variation and relevant boundaries. Establish measurement capability before interpreting process capability. Analyze stability and distribution assumptions before relying on capability indices; a pooled average can hide separate cavity, lot or setup behavior.

Scale-up asks whether the relevant physical history transfers: residence distribution, shear/mixing, thermal gradients, cure/crystallization, cooling and geometry. Copying settings between machines does not answer that question.

After a qualified process is established, production data can detect drift and propose investigations. Research models remain versioned. Automatic retraining should not silently replace a released process model or widen an accepted operating window.

Changes to grade, additive, supplier, tool, cavity, machine, software, conditioning or test method receive an impact assessment and the necessary scoped requalification. Product-specific regulatory or customer requirements remain separate conditions; prediction quality does not grant them.

### 17.11. Integration with Notation's architecture

Retain the existing responsibilities:

| System | Materials-program role |
|---|---|
| State-Ledger | Accepted evidence, content identities, model/dataset revisions and scoped decisions |
| NCP | Compile work requests, dispatch available research/simulation/test operations and retain outcomes |
| GaugeLink | Read-only instrument acquisition with configuration, timestamps and calibration references |
| Industrial Twin | Tool/machine/geometry context, process histories and simulation views |
| Scientific workers | Deterministic calculations, curve fitting, simulation adapters, uncertainty and experiment selection |

An LLM can assist with source extraction, hypothesis formulation and explanation. Typed calculations and evidence checks determine whether a candidate or claim satisfies a contract.

Start integration through small operations: evidence import, quantity/formulation validation, transformation execution, model fitting, candidate suggestion, confirmation-plan generation and release-scope assessment. The current package supplies a reference for a subset; it does not implement NCP, State-Ledger or GaugeLink adapters.

Detailed molding and multiphysics tools should be connected through versioned input/output adapters when available. Building the scientific record and comparison layer creates value without recreating an industrial finite-element solver.

### 17.12. Concrete next work packages

| Order | Work package | Deliverable and completion condition |
|---|---|---|
| 1 | Select one actual grade, part/specimen and decision | Campaign contract with numerical requirements, methods, permitted variables and source-backed bounds |
| 2 | Establish the measurement path | Instrument export, original files, units, method revisions, specimen genealogy and repeatability results |
| 3 | Characterize material and reference process | Relevant raw curves, fitted parameters with provenance, numerical-verification report and uncertainty inventory |
| 4 | Run the first planned physical campaign | Valid experimental units, blocks/replicates, deviations, failures and complete linked observations |
| 5 | Compare simulation and reality | Residuals, grouped prediction errors, model revision and next-experiment rationale |
| 6 | Freeze and confirm | Untouched lots/setups, fixed protocol, measured functional outcomes and a scoped decision |
| 7 | Transfer and monitor | Controlled process window, inspection/traceability package and change triggers |

The first missing inputs for a physical campaign are the actual material grade/formulation, geometry or specimen design, intended service and acceptance limits, available machine/tool/instruments, and permitted processing domain. Those are campaign inputs, not reasons to postpone the software and scientific groundwork completed here.

### 17.13. Primary source register

All source descriptions below are limited to the stated primary-source evidence. The proposed architecture, campaign choices and reference implementation are our engineering design.

- **S1 — CRIPT:** [NIST-hosted original data-model paper](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=935334).
- **S2 — Thermoplastic viscosity:** [Autodesk Cross-WLF model documentation](https://help.autodesk.com/cloudhelp/2026/ENU/MoldflowInsight-CLC-Ref-Materials/files/sim-math-models/MFLO_CROSSWLF_VISCOSITY_MODEL.html).
- **S3 — Material property provenance:** [Autodesk pVT material dialog](https://help.autodesk.com/cloudhelp/2026/ENU/MoldflowInsight-CLC-Materials/files/materials-for-inj-molding/part-materials/thermoplastics-materials/MFLO-TPLASTIC-DLG-PVT-TAB.html).
- **S4 — Supplier-defined silicone processing:** [WACKER material and processing guide](https://www.wacker.com/h/medias/6709-EN.pdf), particularly printed pages 51–52.
- **S5 — Reactive kinetics:** [Autodesk nth-order kinetics model](https://help.autodesk.com/cloudhelp/2023/ENU/MoldflowInsight-CLC-Ref-Materials/files/sim-math-models/GUID-2652FE01-C9A1-4D4B-B38F-D53393A485C7.html).
- **S6 — Cure-meter comparability:** [ASTM D5289 public description](https://store.astm.org/standards/d5289). The licensed full procedure was not ingested or reproduced.
- **S7 — Reactive equivalents:** [Gelest hydride-functional silicone tables](https://technical.gelest.com/brochures/reactive-silicones/hydride-functional-polymers/).
- **S8 — Blow-forming model variables:** [Accuform B-SIM technical description](https://www.b-sim.com/WebPages/EN/ProductBSIM.html).
- **S9 — Units and temperature intervals:** [NIST SI conversion guide](https://www.nist.gov/pml/special-publication-811/nist-guide-si-appendix-b-conversion-factors/nist-guide-si-appendix-b9).
- **S10 — Joint mixture/process experiments:** [NIST experimental-design handbook](https://www.itl.nist.gov/div898/handbook/pri/section5/pri565.htm).
- **S11 — Nested variation and split plots:** [NIST experimental-design handbook](https://www.itl.nist.gov/div898/handbook/pri/section5/pri55.htm).
- **S12 — Uncertainty classification:** [NIST TN 1297](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-2-classification-components-uncertainty).
- **S13 — Model discrepancy:** [Kennedy and O'Hagan, author-hosted abstract](https://www.tonyohagan.co.uk/academic/abs/calib.html).
- **S14 — Multi-fidelity optimization:** [Kandasamy et al., ICML 2017](https://proceedings.mlr.press/v70/kandasamy17a.html).

