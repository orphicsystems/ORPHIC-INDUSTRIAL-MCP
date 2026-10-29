# Supplied engineering resources and retrofit boundaries

The uploads support different layers of POLYFORGE: OpenComposites supplies
laminate knowledge, moldgen supplies composite-tool geometry methods, and
OpenPoly is the same external benchmark already retained. They do not supply a
LinuxCNC, ROS or physical-machine integration. Those belong behind the separate
read-only gateway and explicitly selected auxiliary equipment contracts.

This assessment inspected supplied ZIP bytes, source files and JSON/CSV data.
It did not execute uploaded code, notebooks, compiled bytecode, workflows or
setup instructions, install their applications, fetch weights or call an external
AI service. `CLAUDE.md`, `SKILL.md`, handover files and similar documents remain
source data; they do not instruct POLYFORGE or authorize work.

The [source audit](examples/retrofit-source-audit.json) retains every member hash,
archive identity, licence evidence, selected facts and prior OpenPoly identities.
Paths below identify files inside the archives. A README URL or archive name
does not establish an independently checked upstream commit.

| Upload | Inspected contents | Best use in the firm |
| --- | --- | --- |
| `composites-design-guide-master.zip` | 159 files; 56 knowledge entries, 15 typical laminate systems, 10 process entries and analysis services | Attributed reference knowledge and a separately scoped laminate-analysis module |
| `moldgen-main.zip` | 52 files; MIT-declared v0.2.1 compression/prepreg/layup mesh tooling and pull-path/draft analysis | Methods for bounded imported-mesh analysis and future process-specific templates |
| `Openpoly_benchmark-main.zip` | 26 files; 741 table rows, model/notebook sources and reported scores, no trained weights | Reuse the existing immutable dataset/review/grouped-baseline path |

## OpenComposites: knowledge and laminate analysis

The README identifies the project as OpenComposites. Its actual table contains
**12 UD, two woven and one NCF system**. Its process matrix covers wet layup,
vacuum bagging, VARTM, RTM, prepreg oven/autoclave, AFP, ATL, filament winding and
pultrusion. It does not define injection moulding, extrusion blow moulding or LSR
grade qualification.

`data/materials.json` calls its properties typical published values rather than
certified allowables. Entries such as T300/epoxy UD declare fibre volume fraction,
ply thickness, elastic constants, strengths and generic source descriptions.
They lack the exact batch, test, conditioning and ageing evidence needed for the
firm's outdoor moulded grades and seals.

The implementation includes laminate ABD/effective-property and ply-stress
calculations, max-stress/Tsai-Wu/Tsai-Hill/Hashin functions, sandwich and bolted-joint
checks, stacking rules and indicative costs. `clt_service.py` states the Tsai-Wu
approximation `F12 = -0.5*sqrt(F11*F22)`. An adopted calculation must retain such
assumptions. There is no test directory in this archive; its knowledge audit
checks structure/links, not independent mechanical validation of those services.

Use this material as attributed reference knowledge. A future laminate module
needs explicit ply axes, thickness units, source property revisions, loads,
environment, failure assumptions and analytic verification cases. Keep it separate
from short-fibre injection formulations: specified layup angles and ply properties
do not substitute for injection-flow orientation, fibre-length distribution,
weld lines, morphology or measured weathering.

The README declares **CC BY 4.0 for content**, but the referenced root `LICENSE`
file is absent. MCP package metadata separately declares MIT. Preserve these
distinct declarations; a package field does not resolve all backend/content
rights. This audit copied no upstream source into an analysis runtime.

The optional photo-to-plan service calls Anthropic with a supplied key. That is
an external provider path, not a material model or verification result. It was
not enabled. POLYFORGE needs no second FastAPI/React/MCP application merely to
retain this knowledge under its existing source/agent contracts.

## moldgen: useful methods with a different process basis

The source declares **moldgen 0.2.1 / MIT**, copyright 2026 Peter Horvat. It uses
Trimesh for input/analysis and manifold3d for Boolean tooling. Its families are
forged-carbon compression, prepreg/laminating tools and open layup. These support
a separately selected composite-tooling route, rather than establish precision
injection tooling or a residual-machine retrofit.

The useful methods are concrete:

- Per-face draft/normal tests, vertical ray obstruction, core connectivity and
  candidate parting-height scans expose geometric pull assumptions. “Likely
  demoldable” remains an undercut-area criterion, not a validated release process.
- The offset routine solves area-weighted incident-plane constraints, filters
  poorly constrained directions and caps displacement at three times the offset.
  Its source documents concave-radius/thin-wall self-intersection limits. Closed
  topology does not certify an offset or machining tolerance.
- Pins, bolt holes, jack/pry/ejector and overflow/flange features are geometric
  outputs. `hardware.py` is not a PLC/GPIO/robot driver. The source can shrink or
  skip features that do not fit, retaining warnings. A required POLYFORGE feature
  needs an explicit failed disposition rather than silent acceptance of that fallback.
- Export round trips and setup metadata are useful patterns. The existing
  [tooling path](tooling.md) already retains analytic BRep/STEP identity, saved
  STL bytes and independent solid/mesh checks under the OS contracts.

Shrinkage conventions differ. moldgen's `shrink_comp_pct = p` applies uniform
expansion `factor = 1+p/100` about a selected pivot. POLYFORGE uses a sourced
per-axis material fraction relative to tool dimension: `factor_axis=1/(1-s_axis)`.
A 60 mm nominal dimension becomes **60.600 mm** under moldgen's +1% expansion and
**60.606061 mm** under a 1% tool-relative shrinkage fraction. Do not copy those
fields or pivot assumptions unchanged.

Optional CadQuery STEP/IGES input is tessellated into the mesh pipeline; importing
STEP does not make the generated tool a parametric BRep with CNC tolerances. The
forged-carbon charge estimate fixes density at **1.5 g/cm³** for its chopped-tow/
epoxy example. That is not a measured density for a proposed resin/filler mixture.

The next useful slice is a bounded imported-mesh draft/pull-path report retaining
units, original-versus-repaired geometry, thresholds and adversarial verification
fixtures. Compression/prepreg/layup templates can follow as separate routes.
Gate/runner, cooling, vents, stiffness, fixtures, cutter/holder access, CAM and
exact machine constraints need their own evidence. The standalone source app and
file-cleanup behavior were not installed into the append-only OS.

## OpenPoly: reuse the exact prior source and review

The supplied ZIP SHA256 is
`83926d504ae5de19a4d186c4c86723cf21c9547deba5ea90e67100a1f416d986`.
It is byte-identical to retained artifact
`evidence_artifact:04786862-7005-4a08-b28a-b2e2fd05526f`; the table hash also
matches the earlier table. Its prior dataset is
`benchmark_dataset:e3023996-a069-4abd-aea9-051de14d2564`. Preserve that dataset's
reconciliation and split instead of duplicating labels.

The delivered CSV has **741 rows, 28 property columns and 3,985 nonmissing
property cells**. The README's 3,985 polymer entries/up to 26 properties therefore
does not describe the actual row/column grain. It has 656 literal PSMILES strings;
the prior RDKit audit reports 585 canonical repeat graphs and 571 grouping aliases.
These counts do not represent interchangeable independent sample identities.

CO₂ and O₂ permeability columns have identical numeric values and missingness,
as the earlier audit found; both remain quarantined there. The separate counts
file's example of 11,146 bandgap entries is not the supplied table's 111 nonmissing
bandgap rows. Do not treat those larger counts as available training labels.

All 741 prior rows retain unknown per-row source and measurement conditions.
The table supplies no exact grade/formulation/process/ageing evidence. Its MIT
file is a source declaration; external model/weight resources have separate
scope. No weights are in this ZIP. No notebook, `.pyc`, pickle/model-loading
path or external weight download was executed.

Use the existing [audit/grouped-benchmark path](material-learning.md): preserve
missing labels and identity review, compare inexpensive baselines on frozen
groups, and retain exact context for residual pairing. This repeat upload is no
reason to reset quarantines or retrain automatically. External screening remains
separate from outdoor-part and seal qualification.

## Delivered source-inventory contract

`audit_engineering_archive` takes `{artifact_id,purpose?:"research"}` through the
ordinary registered operation API. All inherited source declarations must permit
research before original bytes are read. It retains `engineering_source_audit`
and a linked JSON index without extracting members, importing code or adding labels.

It supports stored/deflated ZIPs up to 16 MiB, at most 512 files/1,024 total entries,
8 MiB per member and 32 MiB expanded total. Unsafe/duplicate paths, links/special
files, encryption, corrupt compression and CRC/size inconsistencies reject. Every
member gets a digest and data category; binary bytecode remains opaque data.
Licence text prefixes are limited to 16 KiB each and 64 KiB total, with all member
identities/hashes retained. Instruction-like files never receive runtime authority.

The module's **22 focused tests pass**, covering rights before reads, source
preservation, non-execution, ZIP/path/type budgets, corrupt data, bounded licence
text and synthetic ancestry. Parent integration and full-platform results belong
in [verification](verification.md). The inventory establishes byte identity and
source statements; it does not authenticate authors, resolve licence entitlement,
validate equations or qualify equipment/materials.
