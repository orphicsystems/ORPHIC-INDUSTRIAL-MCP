# Two-plate mould concepts and offline machining plans

POLYFORGE extends its existing source-bound housing/insert path with actual
two-plate CAD and offline prismatic machining plans. The existing material,
tooling-design, press/CNC declarations and source evidence remain linked. These
are engineering-review computations; physical cutting and moulding need their
own reviewed setup and release.

## Delivered profiles

| Profile | Actual computation | Remaining engineering |
| --- | --- | --- |
| `two_plate_open_box_direct_pin_gate/0.1` | Existing compensated cavity/core; fixed and moving plates; clearance seats with dogbone corner reliefs; four guide bores/pins; one to four ejector bores/pins; a direct floor sprue/pin gate; two straight cooling bores in each insert | Mounting, fasteners, vents, sealing, fits, surface finish, ejector actuation, strength, fatigue and thermal/flow duty |
| `prismatic_seating_plate/0.1` | Seating-pocket raster and closed perimeter finishing passes, corner-relief plunges and peck drilling of a selected fixed or moving plate; bounded metric LinuxCNC-style G-code and geometric-envelope checks | Actual G54 origin, H tool table, post/controller compatibility, feeds/speeds, cutter load/deflection, chip evacuation and machine dynamics |

This CAM profile machines the declared seating **plates**. It does not create
toolpaths for the drafted housing cavity/core or arbitrary 3D mould geometry.
The direct centre-floor gate changes the part and needs product review. Its
generated feed volume/projected area require revised complete shot, clamp and
process bindings; earlier runner assumptions remain historical source context.

## Plan and operation contracts

`mould_assembly_plan` freezes `name`, `design_id`, `cell_profile_id`, `assembly`,
`source_ids` and optional research `purpose`. `design_id` is a ready existing
`tooling_design`; the exact cell must bind its injection press profile. The
assembly explicitly declares plate dimensions, seat depth/clearance/relief,
guide diameter/clearance/edge offset, cooling diameter/offset, sprue and gate
dimensions, and ejector diameter/clearance/XY centres. All lengths are millimetres.
Null shrinkage or unsupported geometry cannot silently become a nominal value.

`generate_mould_assembly` takes `{plan_id,purpose?}` and retains a
`mould_assembly_result`. Four component STEP/STL pairs, the complete assembly
STEP, guide/ejector STEP groups, manifest and four Bevy scenes retain original
bytes, sizes and hashes. The kernel checks positive valid solids, every STEP
readback, closed/oriented STL meshes, independent plate-volume accounting and
pairwise metal interference.

`tooling_cam_plan` freezes `name`, `mould_plan_id`, `component`,
`cnc_machine_id`, `cam`, `source_ids` and optional `purpose`. `component` is
`fixed_plate` or `moving_plate`. The CAM dictionary requires the fixed
`linuxcnc_metric_absolute/0.1` postprocessor, pocket/guide/bore tools, feeds,
spindle speed, stepdown, stepover, peck increment, safe plane, breakthrough,
support gap, local XYZ travel envelope and one to eight clamp boxes. Tool
diameters match the actual CAD features; flute lengths cover their cutting
depths, and declared stickout keeps each holder at least2mm above stock at the
deepest cut. The pocket cutter radius equals the declared relief radius.

`plan_tooling_cam` takes `{plan_id,mould_result_id,purpose?}`. The actual mould
result must belong to the exact frozen mould plan. Its CAD is recomputed before
CAM, and the selected component's original STEP hash is bound to the resulting
`tooling_cam_result`. This permits normal workflow binding of a generated mould
result into a separately frozen CAM plan. The CNC identity, travel and stock
bounds must match the source-linked cell declaration.

The moving plate is explicitly flipped into its seating-face-up setup:
`X=x,Y=-y,Z=seat_face-z`. Fixed-plate setup preserves X/Y. Each toolpath retains
its moves, tool numbers, feeds, lengths and ideal motion times, plus coverage of
the declared pocket layers, corner reliefs and bore IDs. Rapid XY moves stay on
the declared safe plane. Conservative swept tool/holder boxes must fit the local
travel box and avoid every declared clamp; breakthrough must clear the declared
support. These checks can reject feasible paths. They are not a full material-
removal or machine-dynamics simulator. Ideal times exclude acceleration, tool
changes, setup and inspection.

## Integrity and replay

Every referenced record and its ancestry is hash-checked and purpose-checked.
Known definition/material/equipment contradictions are rejected. Original
request, worker response, STEP/STL/G-code and manifest files are retained under
the existing artifact store; failures retain their input and diagnostics.

`verify_tooling_completion` takes `{result_id,purpose?}`. It reconstructs frozen
plans, verifies exact retained bytes and file/scene lineage, then reruns the
fixed worker operations. Only the wall-clock timestamp in the STEP `FILE_NAME`
header is normalized for comparison. The remaining header, schema and entity
bytes stay bound. Original STEP bytes and their original SHA256 remain retained;
the normalized comparison hash is stored separately. CAD/CAM verification
appends one verification record and no replacement intermediate results.

The output `verified_computation` means recomputation agreed with the retained
calculation. It establishes no calibrated machine setup, source authenticity,
tool strength, cutting suitability, material qualification or production
release. Every output keeps machine writes, motion, cutting, procurement,
external messaging and physical-execution authority false.

## Software control

`seed_tooling_completion(service)` in `polyforge.tooling_completion` prepares
two source-linked synthetic plans without executing a tool or CAD worker. Its
160×140mm plates, 25mm backing, 2mm seats, 3mm corner reliefs and declared clamp/
tool envelopes exercise the implementation. They are not recommended shop
dimensions or cutting settings. The control's fixed-plate path contains 258
moves and reaches −27.5mm to include the declared 0.5mm breakthrough.

The corresponding tests are `tests/test_tooling_completion.py`. The pure
checks use independent plate-volume, path-length, clearance, coordinate-frame
and corruption oracles. The installed-worker integration exercises actual
CadQuery, original STEP/STL files, offline G-code and numerical replay, including
a coordinated result/response forgery. Root's platform verification records the
completed execution results and remaining physical requirements.
