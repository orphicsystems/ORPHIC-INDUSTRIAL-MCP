# Revision-bound dimensional inspection

POLYFORGE's tooling metrology module compares original dimensional report rows
with nominal dimensions from the exact retained CAD build. It supports insert
and moulded-part observations without changing CAD, calculating CNC offsets or
inferring shrinkage from a part measurement alone.

The calling tooling service binds the frozen inspection plan, design revision,
generated-build identity, original CSV artifact, source rights and purpose.
The pure [comparison module](../polyforge/tooling_metrology.py) does not resolve
these evidence identities or authenticate a source. Supplying a nominal value
directly to the numerical function is not a substitute for that service binding.

## Frozen inspection specification

The specification contains exactly these fields:

```json
{
  "stage": "moulded_part",
  "reference_temperature_K": 293.15,
  "temperature_tolerance_K": 1.0,
  "features": [
    {
      "feature_id": "part_length_top_mm",
      "lower_tolerance_mm": 0.125,
      "upper_tolerance_mm": 0.25
    }
  ]
}
```

`stage` is `insert` or `moulded_part`. There must be 1–32 unique feature IDs,
each with finite, nonnegative asymmetric millimetre tolerances. Nominal values
come from the selected CAD build, rather than this user-supplied specification.
The parent service restricts stage-specific features to those supplied by that
build. Kelvin reference temperature and its nonnegative tolerance can be
explicit nulls, but an unknown temperature context cannot produce a passing
comparison. No coefficient of thermal expansion or temperature correction is
invented.

## Original measurement CSV

The exact ordered UTF-8 header fixes dimensions to millimetres and temperature
to Kelvin:

```csv
feature_id,value_mm,expanded_uncertainty_mm,temperature_K,method_revision,instrument_id,captured_at
part_length_top_mm,100.125,0.125,293.15,cmm-method/1,CMM-7,2026-10-28T12:00:00-04:00
```

Files are limited to 1 MiB and 1–256 data rows. Extra/missing/duplicate header
columns, extra/missing row cells, unrequested feature IDs, control characters,
overlong cells and malformed numbers/timestamps are rejected. Each nonblank
timestamp requires an explicit timezone; its original offset remains retained.
Numeric expressions, formulas, unit-bearing strings and nonfinite values are
not accepted or evaluated. Nonzero values that cannot be represented without
numeric underflow are rejected.

Blank measurement, uncertainty, temperature, method, instrument or timestamp
cells remain nulls. Each parsed row retains its original text values, data-row
number and physical source-line number. A repeated feature denotes another
replicate: identical rows and failing rows remain distinct and are never
averaged away. A requested feature with no row remains explicitly missing.
The assessment revalidates each normalized row against its original raw values;
changing a numeric value after parsing does not change the retained evidence.

The method, instrument and uncertainty are source declarations. An instrument
identifier does not prove calibration, traceability, accreditation or the
validity of its uncertainty budget. An explicit zero uncertainty is retained as
the source's declaration, rather than inferred from an empty cell.

## Conservative interval comparison

For nominal `n`, lower tolerance `a`, upper tolerance `b`, measured value `m`
and supplied expanded uncertainty `U`, the specification interval is
`[n-a, n+b]` and the observation interval is `[m-U, m+U]`.

- `within`: the entire observation interval lies inside the inclusive declared
  limits, and temperature, method, instrument and capture time are complete.
- `outside`: with complete context, the entire observation interval lies beyond
  either declared limit.
- `indeterminate`: with complete context, the observation interval overlaps a
  declared limit. A nominally inside point cannot hide an uncertainty interval
  that extends outside.
- `unresolved`: a required value/context is unknown or the measurement
  temperature lies outside the frozen temperature allowance.

Boundary-touching complete intervals are inside. Comparisons use decimal
representations of normalized numeric inputs to avoid a binary-float artefact
at an otherwise equal boundary. Derived limits and intervals must still be
representable as finite numeric output. There is no fitted tolerance expansion,
implicit guard-band adjustment or invented instrument precision.

A point outside the limits with unknown uncertainty is unresolved, not accepted
and not asserted to be a definite interval failure; its
`point_outside_declared_tolerance` flag remains true. Known valid failures
dominate missing or unresolved other rows in the overall result. Acceptance
requires every replicate for every requested feature to pass.

The overall statuses are `within_declared_tolerance`,
`outside_declared_tolerance` and `unresolved`. These describe this exact
source-declared dimensional comparison, not population capability or physical
qualification.

## Feedback remains a review input

The result retains each measured-minus-nominal `delta_mm`, uncertainty interval
and a `review_correction_mm` equal to the negative delta when the declared
context is complete. This opposite dimension delta is an annotation for review;
it is not an approved CAD dimension, CNC work offset or toolpath correction.
Unknown or incompatible context leaves the correction null.

Part dimensions alone cannot distinguish cavity error, tool wear, conditioning,
thermal history, process-window changes or material shrinkage. The module
therefore leaves `shrinkage_inferred` and `cad_revision_applied` false. A later
design revision must retain the source assessment and its own explicit geometry
and compensation assumptions. Physical execution, production qualification and
machine-write authority remain false.

The [focused tests](../tests/test_tooling_metrology.py) cover asymmetric/inclusive
limits, decimal boundaries, partial overlap, missing uncertainty/context,
retained replicates, missing requested features, source rows, malformed input,
overflow and the absence of automatic CAD or shrinkage updates.
