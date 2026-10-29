# Process-scoped composite formulation development

`CompositeDevelopment(service)` adds a bounded formulation proposal path to the existing material transformer and property-model engine. It treats supplied matrix grades, fillers, additives, morphology declarations and prospective process inputs together. It performs actual fraction accounting and finite constrained search; optional inverse screening invokes the existing multivariable material-property GP and acquisition contract. It supplies no rule-of-mixtures mechanical predictor, molecular generative model, orientation/filling solver or autonomous machine control.

The registerable kind is `composite_design_space`; the operation is `propose_composite_formulations`; generated results have kind `composite_design_proposal`. Definitions, formulations, feature tables and model decisions use the existing authoritative records. Generated proposals cannot be registered as source records through this module. The projection is available through the integrated service's `/api/composites` endpoint.

## Declare components, process variables and bounds

The following values are invented software examples, not supplier data, a recommended formulation or a processing recipe. Replace the record-ID placeholders with retained evidence:

```json
{
  "name": "Declared outdoor composite study",
  "material_id": "COMPOSITE_OUTPUT_MATERIAL_ID",
  "process": "injection_moulding",
  "basis": "mass_as_supplied",
  "components": [
    {"id":"resin","role":"matrix","grade_id":"EXACT_MATRIX_GRADE_ID","min":0.8,"max":1.0,"step":0.1},
    {"id":"filler","role":"filler","grade_id":"EXACT_FILLER_GRADE_ID","min":0,"max":0.2,"step":0.1,
     "morphology":{"kind":"short_fiber","descriptors":{
       "initial_aspect_ratio":{"value":20,"unit":"1","quantity_kind":"generic",
         "semantic_basis":"as_supplied_fiber_aspect_ratio","availability":"before_experiment"}
     }}}
  ],
  "process_parameters": {
    "nominal_temperature":{"values":[440,460],"unit":"K","quantity_kind":"absolute_temperature",
      "semantic_basis":"nominal_processing_temperature","availability":"before_experiment"}
  },
  "process_bounds":[{"key":"nominal_temperature","min":430,"max":470,"unit":"K"}],
  "source_ids":["RETAINED_COMPONENT_AND_PROCESS_SOURCE_ID"],
  "max_combinations":100,
  "max_candidates":64
}
```

Every component has an exact retained grade; its material is resolved from that grade. Roles are `matrix`, `filler` and `additive`. At least one positive matrix fraction is required. Matrix grade and output-material scientific families must match. The output material is a research identity: the operation does not assign a matrix grade to the newly proposed compound. Each generated formulation retains the supplied component-grade/material identities separately.

Supported proposal routes are injection moulding, extrusion blow moulding, injection stretch blow moulding, multilayer coextrusion blow moulding and LSR moulding. The melt routes require a thermoplastic output family; LSR requires `silicone.addition_cure`. An optional component `material_profile_id` must identify the same grade. If a matrix profile explicitly excludes the selected route, registration fails. An absent profile remains unbound; a generic thermoplastic family never establishes that conventional PTFE, UHMW-PE or any particular grade supports ordinary injection. Compounding a supported matrix with a filler also does not establish the compound's processability.

The space can retain an optional `application_profile_id`, `notes` and further `permitted_uses`. The application reference does not become a product-performance acceptance decision. Process-variable names and quantities are explicit declarations; the output lists required route parameters that remain absent. It always reports `processability_established: false` because no machine/tool capability or validated operating window is inferred from grid membership.

Fraction grids use exact decimal arithmetic, bounds in [0,1] and a positive step. The full Cartesian product is bounded by `max_combinations` (at most 10000); fractions must close exactly to one. Process grids contain 1–100 distinct finite values each. Declared process bounds can use compatible units, including absolute Celsius/Kelvin conversion; one-sided bounds remain one-sided. The closed candidate set is capped by `max_candidates` (at most 256). Exceeding that cap fails before candidate records are written rather than silently optimizing an arbitrary prefix. At most 16 supplied components and 32 process variables are accepted, subject to the existing definition's 64 scalar-input limit after generated fraction and morphology fields are counted.

## Keep mass and reference-volume meanings distinct

`basis` is either `mass_as_supplied` or `volume_as_supplied`. A supplied product is not necessarily neat polymer: optional nested `components`, `unknown_fraction` and `reactive` declarations are validated by the original formulation-accounting implementation. Unknown constituent mass remains unresolved, even when the supplied-product fraction is known.

Optional component density has this explicit contract:

```json
{
  "value":2500,
  "unit":"kg/m3",
  "basis":"material_density_not_bulk_packing",
  "conditions":{"temperature_K":298.15,"pressure_Pa":101325},
  "method_revision":"EXACT_DENSITY_METHOD_REVISION",
  "source_id":"RETAINED_DENSITY_SOURCE_ID"
}
```

The numbers above are illustrative. Units convert between supported material-density units. Bulk powder or pellet packing density is rejected for fraction conversion. All nonzero components need finite positive densities with exactly matching declared reference-condition objects before cross-basis conversion. Differing room/melt conditions, missing density or nested unknown reference conditions cannot be pooled. Conditions and sources remain declarations, not independent authentication.

Mass-to-volume accounting uses `phi_i = (w_i/rho_i) / sum(w_j/rho_j)`. Volume-to-mass accounting uses `w_i = phi_i*rho_i / sum(phi_j*rho_j)`. These calculations assume additive component reference volumes and do not estimate voids, packing, final morphology or measured composite density. They are not mechanical rules of mixtures. Numerical scaling prevents overflow; unrepresentable nonzero converted fractions fail rather than silently becoming zero.

A mass-based candidate with unknown density still has known mass fractions, but its reference-volume fractions stay null. A volume-based candidate without matching densities remains in the proposal as `unresolved_mass_conversion` and does not create a mass formulation or material definition. A component explicitly declared at zero loading can have a known zero contribution without requiring an irrelevant density.

## Generate ordinary material definitions

```json
{"design_space_id":"COMPOSITE_DESIGN_SPACE_ID","max_count":4,"purpose":"research"}
```

Without a property model, the operation returns `proposed_needs_model` and an explicitly unranked grid subset. It does not optimize engineering performance. Each mass-resolved candidate links an ordinary `formulation_revision` and `material_definition`. Candidate identifiers are deterministic digests of the frozen space and declared fractions/process values; repeated executions append new records rather than editing earlier outputs.

Definitions contain process scalars plus prospective quantities `composite.mass_fraction.COMPONENT_ID`, optional `composite.volume_fraction.COMPONENT_ID`, and `component.COMPONENT_ID.DESCRIPTOR`. Morphology kinds are `short_fiber`, `long_fiber`, `particle`, `platelet` and `unreported`. Named descriptors retain units, semantic basis and before-experiment availability. Realized fiber length/orientation or other after-experiment measurements cannot be relabelled as prospective design inputs. Missing morphology stays unreported rather than becoming an assumed tensor or aspect ratio.

## Inverse screening with an existing scoped model

The optional `model_screening` object adds an exact retained `material_model` and the existing acquisition controls:

```json
{
  "design_space_id":"COMPOSITE_DESIGN_SPACE_ID",
  "max_count":2,
  "model_screening":{
    "model_id":"RETAINED_MATERIAL_GP_MODEL_ID",
    "policy":"target_probability",
    "candidate_cost":75,
    "budget":200,
    "cost_unit":"DECLARED_PLANNED_TRIAL_COST_UNIT",
    "allow_exploration":false,
    "minimum_distance":0.2,
    "binding":{
      "component_grade_ids":{"resin":"EXACT_MATRIX_GRADE_ID","filler":"EXACT_FILLER_GRADE_ID"},
      "process":"injection_moulding",
      "source_ids":["RETAINED_APPLICABILITY_EVIDENCE_SOURCE_ID"],
      "rationale":"Explain the evidence and limits for applying this exact model to these grades, morphology, preparation and process variables."
    }
  },
  "purpose":"research"
}
```

The cost is an explicit planned per-trial amount, not an inferred supplier price. `policy` can be `target_probability` or `information_gain`; optional `feature_constraints` use the existing discovery contract. The exact model schema transforms generated definitions and the existing `rank_material_candidates` operation supplies predictions, conditional uncertainty, observed/pending-vector exclusions, held-out-error gates, training-domain checks, cost budgeting and batch diversity. Its targets, methods and conditions remain fixed by that retained model. No logistics or supplier-capacity gate is silently inserted into chemical discovery.

Every varying process parameter and every varying component fraction except one closure-dependent matrix needs a matching model input. This prevents changing a decision variable that the fitted model entirely ignores. Exact component grades and process must match the retained applicability declaration. The declaration's scientific coverage is still `caller_declared_only_not_authenticated`: a two-feature filler/temperature GP does not thereby learn transfer across grades, additives, fiber morphology, orientation, interfaces or mould geometry. Output fields list fixed morphology features included in or absent from the model. Missing required transformed features remain unresolved and can block selection; no scalar feature is imputed as a fabricated physical fact.

A result with selected model-screened candidates has `status: model_screened`; no eligible model candidate gives `model_blocked`. These statuses describe software selection, not material acceptance or a processing-window qualification. Finite enumeration and greedy acquisition are not a global inverse-design optimum or synthesis-feasibility proof.

## Evidence and limits

Source, grade, material, profile, formulation, definition, schema, model, feature-table and decision ancestry is retained. Inherited use restrictions are checked before computation; a denied use does not create a partially populated proposal. Related formulation/definition/model records are written atomically. Synthetic ancestry stays synthetic, and every proposal keeps production, physical execution and machine-write authorization false.

For outdoor injection/blow parts and seals, the next evidence must still bind actual grade/formulation, compounding and preparation, machine/tool/recipe, test method, ageing/exposure, chemical contact and the exact part/interface. Fiber orientation, fiber breakage, shrinkage, warpage, interfacial adhesion, UV life and seal performance remain unresolved unless independently measured or supplied by an applicable validated model. H:V or A:B metering/cure evidence is not inferred merely by selecting the LSR route. Qualified sourcing and substitution remain downstream contracts.

Focused verification is `python -m unittest discover -s tests -p test_composites.py -v` after activating `scripts/env.sh`. It exercises independent mass/volume calculations, mismatched reference conditions, unknown composition/density, unit conversions and one-sided bounds, source rights, exact component/profile scope, finite budgets, immutable lineage and actual two-target GP inverse screening.
