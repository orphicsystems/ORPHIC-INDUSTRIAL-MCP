# POLYFORGE material forms, process routes and continuous production

This module supplies versioned material/form, architecture, intermediate and
process-planning contracts. A ready compiled plan means these encoded declarations
are consistent. It does not supply a constitutive model, execute equipment,
establish a process window or qualify the material or finished assembly.

## Supported route registry

The registry contains the following 18 route names. Their form/mechanism and
auxiliary requirements are explicit starting contracts, not universal manufacturer
capabilities. `supported_routes` is a source-linked declaration; it is not a
qualification certificate.

| Route | Mechanisms | Supplied forms | Required declared auxiliaries | Required process quantities | Intermediates |
| --- | --- | --- | --- | --- | --- |
| `injection_moulding` | melt | pellets, granules | temperature_control, injection_unit | melt_temperature, mould_temperature, injection_pressure | — |
| `extrusion_blow_moulding` | melt | pellets, granules | temperature_control, extrusion_head, blow_air | melt_temperature, mould_temperature, blow_pressure | parison |
| `injection_stretch_blow_moulding` | melt | pellets, granules, preform | temperature_control, preform_conditioning, stretch_rods, blow_air | preform_temperature, stretch_ratio_axial, stretch_ratio_hoop, blow_pressure | preform |
| `lsr_moulding` | reaction | liquid_components, reactive_mixture, lsr_components | metering, mixing, heated_mould | mould_temperature, cure_time, metering_ratio | reactive_mixture |
| `compression_blow_forming` | melt | pellets, granules, preform | temperature_control, compression_station, blow_air | charge_temperature, compression_pressure, blow_pressure | preform |
| `multilayer_coextrusion_blow_moulding` | melt | pellets, granules | temperature_control, coextrusion_head, blow_air | melt_temperature, mould_temperature, blow_pressure | parison |
| `thermoforming` | melt | sheet, film | sheet_heating, forming_pressure | sheet_temperature, forming_pressure | sheet |
| `twin_sheet_thermoforming` | melt | sheet | sheet_heating, forming_pressure, twin_sheet_joining | sheet_temperature, forming_pressure, joining_pressure | sheet |
| `rotational_moulding` | melt | powder, granular_powder | rotational_heating, cooling | oven_temperature, rotation_rate, heating_time | powder_charge |
| `extrusion` | melt | pellets, granules | temperature_control, extrusion_head, cooling | melt_temperature, die_temperature, line_speed | — |
| `reaction_injection_moulding` | reaction | liquid_components, reactive_mixture | metering, mixing, mould_temperature_control | mould_temperature, metering_ratio, reaction_time | reactive_mixture |
| `compression_moulding` | melt, reaction, sinter | powder, granular_powder, pellets, granules, sheet, prepreg, charge, partially_cured_body | compression_press, temperature_control | mould_temperature, compression_pressure, hold_time | — |
| `transfer_moulding` | reaction | powder, preform, charge, reactive_compound, partially_cured_body | transfer_pot, heated_mould | mould_temperature, transfer_pressure, cure_time | — |
| `sintering` | sinter | powder, granular_powder, powder_charge, green_body | sintering_oven, temperature_control | sinter_temperature, hold_time | powder_charge |
| `paste_extrusion` | sinter | paste, paste_charge, powder_with_lubricant | paste_extruder, lubricant_removal, sintering_oven | extrusion_pressure, lubricant_removal_temperature, sinter_temperature | paste_charge |
| `machining` | machining | stock, billet, rod, tube, sheet, sintered_stock | machining_spindle, workholding | cutting_speed, feed_rate | — |
| `coating` | melt, reaction | liquid_components, reactive_mixture, liquid_resin, powder, film | coating_application, thickness_control | application_temperature, coating_thickness | — |
| `lamination` | melt, reaction | film, sheet, prepreg | laminator, temperature_control | joining_temperature, joining_pressure | — |

`melt` is the thermoplastic-forming profile tag. It does not assert that every
stage is above the melting transition: preform conditioning, stretch blow and
sheet forming require their own thermal histories. Solvent-evaporation-only
coating, specialized injection of normally non-melt-processable grades and other
unlisted mechanisms are not silently represented by a different mechanism.

Conventional PTFE and UHMW-PE are not automatically accepted for ordinary
`injection_moulding`. Granular PTFE powder/sinter routes, paste processing and
machining require their explicit profiles. A genuinely different specialized
grade/process needs a separately supported contract rather than an override that
silently broadens the ordinary-injection profile.

## Source-linked material profile

Record kind: `material_profile`.

```json
{
  "grade_id": "grade:UUID",
  "polymer_family": "HDPE",
  "supplied_form": "pellets",
  "mechanism": "melt",
  "supported_routes": ["injection_moulding", "extrusion_blow_moulding"],
  "source_ids": ["source:UUID"],
  "assumptions": []
}
```

`mechanism` is one of `melt`, `reaction`, `sinter`, `machining`. The actual grade
and source records must exist. Sources may be retained `source` or
`evidence_artifact` records. Optional `properties` use explicit quantity objects
or `{ "unresolved": true }`. Missing chemistry, composition and properties remain
missing; the family name does not generate values or grade-wide performance.

## Material architecture

Record kind: `material_architecture`; topology is `multilayer`, `coating`, `liner`,
`assembly` or `blend`.

```json
{
  "name": "Declared body and liner",
  "topology": "liner",
  "layers": [
    {
      "id": "body",
      "grade_id": "grade:BODY_UUID",
      "function": "structural body",
      "thickness": {"value": 1.5, "unit": "mm"}
    },
    {
      "id": "liner",
      "unresolved": true,
      "function": "supplier liner; composition and thickness undisclosed"
    }
  ],
  "interfaces": [
    {"from": "body", "to": "liner", "joining": "unresolved", "requirements": []}
  ]
}
```

A layer has a retained grade or explicitly unresolved identity. Thickness is
optional, but its absence stays unknown. Explicit thicknesses convert to mm;
`known_thickness_mm`, `unknown_thickness_layer_ids` and `thickness_closure` retain
what can be accounted for. An optional `total_thickness` must close against all
known layers; it never fills an undisclosed layer's remainder automatically.
`thickness_tolerance` may explicitly name the allowed closure tolerance.

IDs and directed interfaces must be unique and acyclic. Multilayer/coating/liner
interfaces must follow every ordered adjacent pair. Assembly interfaces may
branch but cannot contain a directed cycle. Multiple layers can use the same
grade with distinct layer IDs; they are distinct physical layers.

A `blend` instead requires a `formulation` accepted by
`science.validate_formulation`. Layers and interfaces cannot also represent the
same blend mass. Supplied/active bases, nested fractions and explicit unresolved
composition remain in `normalized_formulation`; no filler or additive is counted
twice merely because it is present in a purchased ingredient.

## Declared route and intermediate

Record kind: `process_route`.

```json
{
  "name": "Housing injection route",
  "material_profile_id": "material_profile:UUID",
  "route": "injection_moulding",
  "intermediate_types": [],
  "required_capabilities": [],
  "conditions": {
    "melt_temperature": {"min": 200, "max": 230, "unit": "C"},
    "mould_temperature": {"value": 35, "unit": "C"},
    "injection_pressure": {"unresolved": true, "unit": "MPa"}
  }
}
```

A condition has a value, coherent min/max bounds, or an explicit unresolved state.
Unresolved drafts are retained and block compilation where necessary. Required
parameters are checked for compatible quantity kinds: pressure cannot be given
in temperature units; absolute temperatures and intervals differ; durations,
ratios and the applicable geometric/speed quantities must be positive.

`metering_ratio` requires `basis: "as_supplied_mass_A_to_B"` or
`"as_supplied_volume_A_to_B"`. This commercial component ratio is not a reactive
H:V or chemical-equivalent ratio.

`intermediate` records require `name`, `type`, `grade_id`, nonempty `source_ids`
and a nonempty quantified/unresolved `state` object. Supported types include
parison, preform, sheet, film, powder charge, reactive mixture, partially cured
body, green body, paste charge, stock, part, extrudate and laminate. State does
not become an authenticated physical measurement merely through registration.

## Manufacturing compilation

Operation: `compile_manufacturing_plan`.

```json
{
  "route_id": "process_route:UUID",
  "machine_id": "machine:UUID",
  "tool_id": "tool:UUID",
  "architecture_id": "material_architecture:OPTIONAL_UUID",
  "layer_profile_ids": {"liner": "material_profile:OPTIONAL_UUID"}
}
```

Compilation checks:

- material profile supported route, supplied form and transformation mechanism;
- machine-declared process and `additional_capabilities: ["..."]`;
- required intermediates and process-parameter quantities/bounds;
- explicit tool binding where the route needs one, including tool/part/grade;
- architecture identities, closure, joining and exact profile revisions for
  distinct jointly processed grades;
- explicit multilayer architecture for multilayer coextrusion blow moulding.

For a jointly processed architecture, every bound layer profile must support the
selected route and match its mechanism/form requirements. A mixed-process product
assembly still needs separate component process plans; one route does not make
an injection body and an LSR seal simultaneously.

`required_capabilities` can add auxiliary requirements. A name prefixed with
`physics:` or `solver:` is explicitly blocked because this module registers no
external physics solvers. `require_physics_model: true` on a route also blocks
until an actual model adapter is supplied. The result always reports the
route-specific `physics_models` as unregistered.

The retained `manufacturing_plan` includes diagnostics, a stable digest of its
plan, and exact input record hashes. `status` is ready/blocked for encoded
contracts only. `execution_authorized` and `machine_write_enabled` are always
false; qualification remains unqualified (explicitly synthetic for a synthetic
machine context).

## Continuous runs and time/lot associations

`continuous_run` fields:

```json
{
  "name": "Recorded line run",
  "machine_id": "machine:UUID",
  "route_id": "process_route:UUID",
  "grade_id": "grade:UUID",
  "lot_ids": ["lot:UUID"],
  "started_at": "2026-01-01T00:00:00Z",
  "ended_at": "2026-01-01T01:00:00Z",
  "nature": "physical",
  "feed_intervals": [
    {
      "lot_id": "lot:UUID",
      "started_at": "2026-01-01T00:00:00Z",
      "ended_at": "2026-01-01T01:00:00Z"
    }
  ]
}
```

`grade_ids` may replace the single `grade_id` for multiple declared grades. Every
lot must belong to a declared grade, and the route profile grade must be included.
The machine must declare the route. Timestamps require timezones, end follows
start, and feed intervals stay within the retained run. An absent end denotes an
open run. A synthetic machine/lot cannot support a physical run.

`production_segment` requires `run_id`, `started_at`, `ended_at`, nonempty
`lot_ids`, `output_form` and `mapping_basis`. The segment lies within the run and
its lots are a subset of the run's lots.

For `mapping_basis: "recorded"`, nonempty `source_ids` retain the actual mapping
record. Precision is `recorded_interval_association`; no exact molecular ancestry
or mixing fraction is inferred.

For `mapping_basis: "transport_lag_model"`, require:

```json
{
  "lag_assumptions": {
    "lag": {"value": 60, "unit": "s"},
    "uncertainty": {"value": 10, "unit": "s"},
    "model_revision": "declared-transport-model/1"
  }
}
```

The estimated input interval is output start minus lag minus uncertainty through
output end minus lag plus uncertainty. Retained feed intervals supply possible
input lots. Missing feed logs, uncovered input-time gaps, omitted possible lots
or an interval outside the known run make genealogy `underdetermined`, rather
than inventing a sharp changeover. Otherwise the association is `estimated`.
`exact_genealogy` is always false in this module.

## Material efficiency and recovery accounting

Operation: `assess_material_efficiency`.

```json
{
  "boundary": "one moulding campaign",
  "input_basis": "gross_processed",
  "input_mass": {"value": 100, "unit": "g"},
  "accepted": {"value": 80, "unit": "g"},
  "runner_trim": {"value": 10, "unit": "g"},
  "startup": {"value": 5, "unit": "g"},
  "changeover": {"value": 2, "unit": "g"},
  "reject": {"value": 3, "unit": "g"},
  "recovered": {"value": 8, "unit": "g"},
  "inventory_change": {"value": 0, "unit": "g"},
  "recovery_source_categories": ["runner_trim", "reject"],
  "recovery_disposition": "retained"
}
```

All masses are explicit and converted to g. Missing fields remain unknown and
produce a blocked assessment, never implicit zero. `accepted`, `runner_trim`,
`startup`, `changeover` and `reject` represent mutually exclusive generated
streams. Recovered material is a **subset** of named loss streams, never an extra
output added to them. Recovery cannot exceed its sources.

With `input_basis: "gross_processed"`, accounted mass is accepted plus the four
loss streams plus other inventory change. The example closes at 100 g, accepted
yield is 0.8, and unrecovered/discarded loss is 12 g. Recovery is not added again.

With `input_basis: "external_net"` and
`recovery_disposition: "reused_within_boundary"`, internally recirculated mass is
subtracted once from the generated-stream total. Other dispositions are
`retained` or `exported`. `inventory_change` explicitly excludes recovered stock
already counted in generated streams, preventing a second inventory credit.

`closure_tolerance` can supply an explicit mass tolerance; absent that, only a
reported floating-point bookkeeping tolerance is used. Underdetermined data,
nonpositive input or a closure mismatch gives `status: "blocked"` with reasons
and no `accepted_yield`. These calculations do not establish recyclability,
permitted regrind content, equivalent material quality or a qualified process.
