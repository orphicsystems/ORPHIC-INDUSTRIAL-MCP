# Fixed CadQuery tooling worker

The isolated worker constructs a single-cavity open-box housing concept and two
insert solids using actual CadQuery 2.6.1 / OpenCASCADE 7.8.1 BRep lofts, Boolean
cuts and fusions. It exports three STEP files, three STL files and a manifest.
The parent OS retains their exact bytes, input revisions and source assumptions.
The worker accepts no Python script, imported CAD, output path or CAM program.

## Installation and protocol

Run `bash scripts/setup-tooling.sh` from the checkout. It installs the exact
CPython 3.12 / Linux x86_64 wheel profile in `.workers/tooling`, checks dependencies
and probes the normally installed package from `/tmp`. All **40 runtime wheels**
and two build wheels have SHA256 locks verified against their PyPI metadata.
The runtime includes CadQuery's declared OCP, VTK and supporting dependencies;
their presence does not start a GUI or network service. It changes neither the
backend NumPy environment nor the selected molecular workers.

The worker reads one strict JSON request on stdin and writes an `ok` result/error
envelope on stdout. `probe` accepts an empty input object; `generate_insert_pair`
requires exactly this fixed structure:

```json
{
  "part": {"length_mm": 60, "width_mm": 40, "height_mm": 15,
           "wall_mm": 2, "floor_mm": 2, "draft_deg": 1},
  "shrinkage_fraction": [0.02, 0.015, 0.01],
  "stock": {"length_mm": 90, "width_mm": 70,
            "cavity_backing_mm": 10, "core_backing_mm": 10,
            "material": "aluminium"},
  "mesh": {"linear_tolerance_mm": 0.05, "angular_tolerance_rad": 0.1}
}
```

Unknown fields, duplicate JSON keys at any depth, null/nonfinite/boolean numeric
values and unregistered operations fail. Input is bounded to 64 KiB and output to
16 MiB, with at most 8 MiB of exported bytes. Each saved STL is bounded to 10,000
vertices / 50,000 triangles. No caller filenames or filesystem paths are used.

## Coordinate and shrinkage convention

Nominal finished-part top dimensions are `length_mm` and `width_mm`, at nominal
`z=height_mm`. The outside floor starts at `z=0`; the inside floor starts at
`floor_mm`. Both rectangular lofts expand toward the `+Z` pull direction. At the
outside bottom the length and width are reduced by `2*height*tan(draft)`. At the
inside bottom they are reduced from `length-2*wall` / `width-2*wall` by
`2*(height-floor)*tan(draft)`. Nominal walls and floor remain explicit.

Each supplied shrinkage fraction is relative to its tool dimension:
`tool_dimension=nominal_dimension/(1-shrinkage_fraction)`. XYZ compensation is
applied independently to the nominal loft coordinates. Compensated draft angles
therefore change when horizontal and vertical scale factors differ. The worker
reports both nominal and compensated draft; it does not infer a grade's shrinkage.

`part.step` / `part.stl` contain the **nominal finished housing**. The cavity and
core exports contain the **compensated insert assembly**, with the tool parting
plane at compensated height. The cavity block extends from negative cavity
backing to that plane; the core plate extends above it and is fused to the male
inner loft. Distinct geometry-space labels prevent the compensated polymer gap
from being mistaken for the finished product.

Part dimensions are 1–300 mm; wall/floor 0.5–100 mm with a positive cavity;
draft 0–5 degrees; shrinkage 0–0.1. Inner and outer bottom dimensions must remain
at least 1 mm. Stock length/width is at most 500 mm and needs at least 5 mm margin
per side around the compensated cavity. Each backing is 5–100 mm and assembled
height at most 500 mm. Zero draft is accepted as a mathematical control with
`zero_draft_no_pull_clearance`, never as proof of release. The selected stock
labels are aluminium and soft steel; neither label establishes hardness or
machinability of an actual stock lot.

## Saved geometry checks

All exported shapes must be one valid positive-volume BRep solid. The code also
computes the actual Boolean polymer gap between the assembled metal solids,
checks zero-volume metal interference and compares that gap with the independently
constructed compensated housing by symmetric-difference volume. Reports include
nominal/compensated polymer volume, actual bounds and compensated projected area.

Every STEP is re-imported and checked for one valid solid with the original
volume. Saved binary STL bytes are parsed independently: finite coordinates,
complete triangle count, every undirected edge shared by exactly two triangles,
positive oriented enclosed volume and agreement with the BRep volume within
0.05%. The parser reports bounds from the actual saved float32 coordinates.
It rejects incomplete, degenerate, nonclosed and oversized meshes. This does
not infer manufacturing tolerances from STL tessellation accuracy.

The manifest includes complete numeric inputs, software/code identity, metrics
and the six exported file digests. The response adds the manifest as a seventh
artifact, with exact bytes encoded in base64. STEP writer metadata can vary;
geometric reproducibility does not assert byte-identical timestamped STEP output.

## Verification and engineering boundary

`tests/test_tooling_worker.py` exercises actual installed CAD execution from
outside the checkout. Independent rectangular-shell and prismoid integration
oracles check the nominal volume, anisotropic scaling and insert plates. Other
checks cover Boolean complementarity, exact file hashes, STEP millimetre units,
STL closure/volume/bounds, worker identity, repeatability, geometry budgets and
strict input rejection. Run it after installing the selected worker.

This is a sharp-corner research concept. It includes no gate, runner, cooling
channel, vent, ejector, fastener, alignment system, mould base or plate stiffness
analysis. The core/cavity cavity corners also lack cutter-access radii. There is
no tool selection, fixture, collision/access check, cutting parameter, surface
finish, heat treatment, CAM/G-code or machine command. A valid BRep is not a
production mould or authorization to cut an insert. The OS's sourced machine,
material/process and inspection records retain those engineering distinctions.
