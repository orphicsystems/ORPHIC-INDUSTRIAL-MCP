# Tooling stack selection

The tooling layer uses one actual parametric CAD backend and the same evidence,
program and operator interfaces already used by materials development. CadQuery
produces inspectable STEP/STL geometry; POLYFORGE retains its assumptions and
results before a separate machining decision. The current implementation is a
bounded prototype insert concept, not a complete mould-design or CAM application.

## Selected and reused

| Component | Delivered role |
| --- | --- |
| CadQuery | Actual fixed-template housing/core/cavity generation using parametric lofts and Boolean operations. Pinned in a separately installed, hash-locked worker. No uploaded script is evaluated. |
| OpenCASCADE through CadQuery's OCP binding | Actual BRep kernel, solid validity checks, Boolean complementarity and STEP export/read-back. This is the selected native binding; a second `pythonocc` installation is unnecessary for these operations. |
| Existing Python numerical/domain layer | Independent analytic drafted-loft volume/projected-area expectations, explicit anisotropic shrinkage, source-qualified machine-fit comparisons and exact record validation. Existing NumPy/statistical/scientific modules remain available without moving CAD into them. |
| Bounded saved-STL validation and existing geometry parser | Direct checks of generated triangle bytes, closure, orientation, enclosed volume and bounds; import of three millimetre scene records. These are checks of generated fixed geometry, not a general mesh-repair product. |
| Existing CSV and ledger modules | Original inspection bytes, exact design/stage/feature identity, every replicate, uncertainty/context preservation and immutable dimensional assessments. |
| HTML and resource-free SVG | Actual revision-linked review sheet and declared insert/cavity footprint. Both are retained source artifacts and included in existing evidence packages. |
| Existing browser, Rust gateway and Bevy | Shared program execution, source inspectors, retained CAD mesh views and engineering/dimensional decisions. The Python service remains the ledger/domain and job owner. |

The [CAD worker guide](tooling-cad-worker.md) lists pinned runtime versions,
input bounds, export checks and reproducibility limits. CadQuery's dependency
profile includes additional declared packages; incidental installation does not
mean POLYFORGE has bound every package's GUI, optimization or server capability.

## Related libraries and next selection criteria

| Library/tool | Current selection and when it would be useful |
| --- | --- |
| Build123d | Not separately installed or integrated. It offers another parametric interface to a related kernel; choose it for a concrete template/assembly requirement that cannot be maintained clearly through the selected CadQuery contract. Preserve existing geometry identities and exported evidence during any migration. |
| FreeCAD Python | No full FreeCAD application binding is installed. Select a specific supported workbench/runtime when a user needs interactive editable documents, a richer mould assembly or drawings with defined feature/history semantics. Availability of STEP does not imply a FreeCAD document was generated. |
| `pythonocc` | No additional wrapper is installed. The current OCP binding already performs the required OpenCASCADE solids and exchanges. A lower-level API should be selected for a defined missing geometry/analysis operation rather than a duplicate kernel stack. |
| Trimesh / PyMesh | No general repair pipeline is selected. Current shapes come from fixed valid BReps, and saved meshes are checked directly without silently changing them. External damaged meshes need a separately defined import/repair contract that retains original bytes, units, topology changes, tolerances and failures. |
| Schemdraw / Diagrams | Not installed for this path. The retained SVG is a simple insert footprint, not a process/cooling schematic. Select a schematic package when actual circuits, channels or process connections have defined engineering inputs and a useful validation contract. |
| `python-docx`, ReportLab, WeasyPrint | No new DOCX/PDF renderer is bound. The delivered review sheet is HTML and the portable package contains original CAD, SVG, measurements and evidence. Select a renderer if a customer requires a specified document format, with reproducible fonts/layout and source-linked content checks. |
| Matplotlib / Plotly | No separate tooling chart layer is needed for the current footprint and dimension table. Add measured sections, process curves or tolerance visualizations when they clarify a defined result; do not present a decorative cooling pattern as engineered channel placement. |
| NumPy / SciPy | Existing numerical tools remain available. The current shrinkage and envelope computations use explicit formulas and assumptions, not a discovered shrinkage law or optimized gate/cooling design. A new sizing/optimization model needs calibrated inputs, regime checks and independent validation before it can constrain tooling. |
| Pandas | No additional dataframe layer is required for the bounded dimensional CSV. The original row grain, exact revision, uncertainty, source clock and missing context already remain in ledger-linked records. Adopt a dataframe when an identified larger data workflow requires it without flattening those identities. |
| FreeCAD Path or another CAM system | Not selected or executed. The delivered STEP can be an input to a separately chosen CAM workflow after fixture, cutter, collision, machine/postprocessor and inspection requirements are established. No toolpath, G-code or machining authorization follows from CAD export. |

## The machining hand-off

A usable hand-off starts with exact revision-bound CAD and explicit material and
machine assumptions. The current tooling package supplies those records, a
declared envelope assessment and dimensional feedback. It leaves all downstream
cutting decisions open for engineering work: stock condition, corner radii,
tool/holder reach, fixture access, feeds/speeds, coolant, operations, postprocessor,
collision/simulation checks and responsible release.

The generated inserts also omit the wider mould system: gate/runner and venting
geometry, cooling design, ejection, alignment, fasteners, mounting/nozzle
interfaces and plate stiffness. The declared full-mould envelope and runner
quantity are inputs to bounded checks, not substitutes for those features.
An external full-production mould shop may use exported files under a separately
agreed scope, but this installation neither selects a vendor nor sends a package.

The current template concerns single-cavity injection-moulded open-box housings.
It does not model blow-mould parisons, neck tooling, stretch rods, complex
parting surfaces, slides/lifters, multi-cavity balance or LSR tooling behavior.
Those need their own process-compatible templates, evidence and validation.

## Evidence and authority

Dimensional feedback remains a review input. A width deviation can come from
tool error, shrinkage, conditioning or process history; the software does not
identify a cause from a part dimension alone. Every proposed design change is a
new explicit reviewed record, and changed area/shot/process geometry must be
reconciled with the original material/machine constraints.

The existing Rust/Bevy boundary and authoritative Python ledger remain unchanged.
There is no duplicate CAD evidence store or uncontrolled machine interface.
Source declarations, metrology completeness and a valid solid do not establish
physical calibration, mould qualification or permission to cut. No physical CNC,
press or CMM endpoint is bound by this tooling increment.

[The tooling guide](tooling.md) covers operations, source-bound inputs, revision
feedback and review packages. [Verification](verification.md) and
[the retained run report](examples/tooling-run.json) contain the integrated
execution evidence; final counts belong there rather than in a library list.
