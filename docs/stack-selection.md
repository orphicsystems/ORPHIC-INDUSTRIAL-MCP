# Selected stack and incremental Rust boundary

POLYFORGE uses the installed numerical libraries where they already perform
bounded work, with one authoritative transactional SQLite evidence store and
the existing browser/Bevy workspace. The new mixture path makes LAMMPS the primary
engine for explicit multicomponent coarse-grained references. GROMACS remains a
complementary selected engine for its existing prepared molecular/thermal tasks.

Rust now provides an actual typed ingestion/orchestration boundary and native
runner. The Python service still owns the ledger, domain decisions, rights checks
and job/workflow queues; isolated Python interpreters bind the scientific
libraries and native solvers. There has been no wholesale Rust database/ledger
migration, second evidence store or replacement of the working scientific stack.

## Installed and reused now

| Component | Delivered role and boundary |
| --- | --- |
| LAMMPS + MPICH | Actual CPU, fixed FENE/WCA single-species and multicomponent runs, explicit masses/pairs, image-based coordinates, source thermodynamics and retained diagnostics. No arbitrary deck, inferred polymer force field or engineering calibration. [Mixture worker](lammps-mixtures.md). |
| GROMACS | Existing bounded SPC-water reference, preparation/execution of explicitly supplied compatible topology/coordinates, frozen thermal decks and selected NPT/trajectory follow-up. A supplied topology/force-field revision is required for a new chemical system; a commercial grade name cannot generate one. [Adapters](adapters.md), [thermal workflows](thermal-research.md). |
| CadQuery / OpenCASCADE | Isolated actual nominal housing and compensated insert solids, STEP read-back, closed STL checks and existing Bevy projections; source-bound shrinkage and declared cell fit. No full mould system, CAM or cutting release. [Tooling guide](tooling.md), [CAD/CAM library selection](tooling-stack.md). |
| molrs | Actual selected trajectory/MSD ingestion and analysis with declared units and unwrapped-coordinate requirements. Retains original solver outputs; an MSD curve is not automatically a diffusion coefficient or a material property. |
| NumPy | Typed numeric transformations, small grouped GP/statistical computations and bounded deterministic analysis. Numerical arrays retain units, missingness and evidence context. |
| RDKit / selected PolyMetriX, PolyConstruct and COSMolKit integrations | Explicit representation descriptors, fingerprints, chemistry/conformer work and source-parameterized construction/topology tasks. These do not identify an undisclosed commercial formulation or supply validated grade properties. |
| scikit-learn | Existing isolated mean/ridge/random-forest baselines and matched residual learning, with frozen grouped splits, train-only preprocessing and portable model contracts. [Material learning](material-learning.md). |
| PyTorch / PhysicsNeMo | Actual supervised thermal/rheology references and selected equation checks. Trained numeric models, error/domain gates and grouped evidence remain explicit; this is not pretrained manufacturing expertise. [Thermal](nvidia-surrogates.md), [rheology](nvidia-rheology.md). |
| Warp / Newton / ALCHEMI Toolkit-Ops | Actual thermal kernels, bounded rigid-body references and independently checked geometric neighbour lists. CPU execution is selected here; model/device availability and physical applicability are distinct. [NVIDIA platform](nvidia-platform.md). |
| OpenUSD / MaterialX | Retained scene/material-asset exchange and inspection, with source identities, units and unknown physics preserved. Shading and scene metadata are not engineering material cards or authenticated twins. [Digital twins](digital-twins.md), [material assets](material-assets.md). |
| Rust / Bevy | Native evidence/program/geometry views plus the typed `polyforge-core` API client described below. Scientific work remains outside the render loop. |
| asyncua / PyModbus | Existing bounded read-only OPC UA and Modbus TCP acquisition, exercised against a local test server, and retained packet/export semantics. No physical Engel/Bekum connection or machine-write capability is inferred. [Gateway](gateway.md). |
| Existing jobs/workflows / SQLite | Bounded scientific jobs, attempts, failures, dependency bindings, cancellation/retry records and one backend owner over the existing evidence ledger. No distributed broker is needed for the current runtime. |

The source-scoped [mix pipeline](mix-simulation.md) connects formulation/model
mass accounting, the LAMMPS reference, pure trajectory diagnostics, separate SI
slit/cooling inputs and the frozen development gate. A reference pass and a held
engineering/procurement decision coexist. Library installation cannot close an
unmeasured physical calibration gap.

## Alternatives deferred until a concrete contract needs them

These dispositions concern selected application integrations. A package may
exist transitively in an isolated environment without being a supported domain
operation. No capability is inferred solely from an import or a library name.

| Candidate | Reason to defer; a useful adoption trigger |
| --- | --- |
| ASE | The current fixed bead construction and selected coordinate/topology adapters already provide their required inputs. Add ASE when an exact atomistic construction/conversion task needs its object model, with explicit element/structure and unit contracts. |
| MDAnalysis | The selected molrs/GROMACS and mixture analyzers cover current retained trajectories. Add it for a specific unsupported trajectory format/observable, with verified topology, PBC/time/units and independent numerical checks. |
| OVITO / VMD | Useful optional external scientific inspection tools, but the product already has Bevy evidence/trajectory views. Select a reproducible analysis/export task before adding another visualization dependency; do not execute supplied scripts as a generic adapter. |
| PyVista | No selected spatial CAE mesh/field workflow currently requires a second 3D stack. Consider it when a concrete mesh/volume result needs a validated parser and view that the existing geometry projection does not provide. |
| OpenMM | There are already two selected MD engines. Choose another only for a defined force field, chemistry, observable and runtime profile; engine availability does not assign polymer parameters. |
| pymatgen | The present pilot concerns polymer/formulation/process/ageing evidence, rather than a selected crystalline lattice problem. Add a defined crystal/material-structure contract when needed. |
| FastAPI | The existing local HTTP service, clients and lifecycle checks already operate. A framework rewrite is not required for the mixture engine; select it for an identified deployment/API requirement with preserved contracts. |
| Pydantic | Existing domain validators and Rust serde types enforce the delivered contracts. A new schema layer should solve a specific validation/schema-maintenance need rather than duplicate rules; incidental dependency installation is not adoption. |
| Celery / Redis | The current bounded local queue/workflow owner retains attempts and outcomes in the existing ledger. Distributed execution needs an explicit ownership, idempotency and recovery contract before a broker is useful. |
| A new dashboard framework | Browser and Bevy already expose the same programs, records, source artifacts and gate outcomes. Add a focused view to those interfaces before introducing another stateful application or duplicate evidence store. |
| Isaac Sim/Lab, NIM, Cosmos, Curator and RTX services | Not bound by the current CPU integration. Each needs a selected task, runtime/data/assets/license profile and, where applicable, suitable GPU resources. They are not obtained implicitly by installing PhysicsNeMo/OpenUSD. [Resource assessment](nvidia-resource-assessment.md). |

Original source bytes and format identities remain extensible through explicit
adapters. A new parser/solver should define units, topology/geometry, time,
conditions, missingness, version, bounded execution and retained failure/output
contracts. Extensibility does not mean that arbitrary uploads, force fields,
caller Python, shell commands or unvalidated scene assets become executable.

## What Rust-first means in the delivered implementation

The actual implementation is [runner/src/core.rs](../runner/src/core.rs), with
[the `polyforge-core` binary](../runner/src/bin/polyforge-core.rs). It uses typed
Rust/serde validation, strict finite JSON with duplicate-key rejection, bounded
reads, fixed operations and a credential-free loopback HTTP(S) origin. It sends
domain writes through the same authoritative API as the browser and Bevy.

The CLI provides `ingest-edge`, `run-program`, `assess-gate` and `stdio`:

- `ingest-edge` validates an explicitly scoped packet/interface/session,
  retains original bytes through the API and invokes the existing edge replay
  contract. It verifies acknowledgement, normalized/quality artifacts and
  retained cycle references; it does not read or write a PLC directly.
- `run-program` compiles/submits the existing computational program, follows
  retained workflow events, verifies exact stage output/check bindings and
  returns computational success separately from material/procurement gates.
- `assess-gate` invokes the existing research procurement assessment and verifies
  the returned decision/authority flags. A held assessment is a held business
  outcome, not a transport failure or purchasing instruction.
- `stdio` accepts newline-delimited `{id, tool, arguments}` requests for fixed
  `ingest_edge`, `run_program` and `assess_gate` tools. Requests cannot select an
  arbitrary endpoint, operation, shell command or path.

Canonical record bytes are retrieved from the API and checked against their
recorded SHA-256, identity, kind and parent declarations. Artifact bytes are
checked against retained size/digest metadata. These checks detect byte
corruption or inconsistent returned bindings relative to the recorded ledger;
they do not authenticate a source, operator, laboratory result or remote service.

Rust owns no separate database. The Python service remains the transactional
ledger/domain owner, and the same queues execute scientific workers. The local
SQLite edge outbox is a durable transport buffer, not a second evidence authority.
No Rust-native scientific solver or new controller is implied by this boundary.

Further Rust work can replace a well-defined implementation behind these same
contracts when useful, with compatibility and recovery checks. It should preserve
exact identities, ledger transactions, source rights and immutable history.
There is no reason to copy ledger state into a new store merely to call the
application Rust-first.

## Equipment, external services and financial boundaries

Current equipment support is read-only OPC UA and Modbus TCP, plus retained supported export/
edge-packet contexts. The existing gateway worker adds pinned PyModbus without another service. MQTT, serial, S7 and FOCAS adapters remain unbound. LinuxCNC/Machinekit/ROS2 support currently covers recorded auxiliary formats and internal exception review; see [retrofit stack and operating priorities](retrofit-stack.md). Robot handshake interfaces are not assumed to be telemetry; the
core press controller retains its process, motion and safety loops. Neither
Rust nor an AI model supplies an unimplemented machine-write transport.

Provider profiles, service requests, report intake and disclosure packets are
retained local evidence/contracts. No provider, email, carrier booking or payment
API credentials are bound, and no message, order or shipment booking is sent.
[External-service contracts](external-services.md) and [edge buffering](edge-buffer.md)
describe the actual boundaries.

Commercial/financial functionality remains source-backed SKU, tooling, cost,
quote, budget, supplier/funding and demand-stage scenarios. The evidence ledger
is not an accounting general ledger, invoicing/payment connector, bank feed,
inventory reservation or ERP integration. Declared prices and terms remain
assumptions/evidence until separately established. A calendar proposal does not
commit labour or machine hours, and a toll-review gate does not place a purchase.

Runtime receipts and final verification counts belong in
[verification.md](verification.md); this selection guide does not substitute
library names for those results or for physical material/process evidence.
