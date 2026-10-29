# Material evidence hand-off to operations

POLYFORGE keeps chemistry/formulation/process development upstream of supply-network analysis. Molecular and mixture features, property prediction, candidate proposals, ageing and instrumented development trials belong to the materials engine. A network's declared capacity does not establish chemical compatibility, sealing performance or a manufacturing process window.

The two operations here pass **existing exact-scope evidence** downstream for a human operations/engineering review. They do not create a qualification, approve a substitute or send a machine/procurement command. The “kinetic” operational framing should not be confused with chemical reaction or cure kinetics, which remain part of the material/process models.

## Build a material hand-off

`build_material_handoff` accepts:

```json
{
  "name": "Outdoor component / retained grade revision",
  "definition_id": "MATERIAL_DEFINITION_ID",
  "scope": {
    "assembly_id": "ASSEMBLY_ID",
    "part_id": "PART_ID",
    "grade_id": "GRADE_ID",
    "machine_id": "MACHINE_ID",
    "tool_id": "TOOL_ID",
    "recipe_id": "RECIPE_ID"
  },
  "application_profile_id": "APPLICATION_PROFILE_ID",
  "interface_ids": ["INTERFACE_REVISION_ID"],
  "source_ids": ["SOURCE_ID"],
  "qualification_plan_id": "QUALIFICATION_PLAN_ID",
  "evaluation_id": "QUALIFICATION_EVALUATION_ID",
  "release_id": "RELEASE_DECISION_ID",
  "window_id": "PROCESS_WINDOW_ID",
  "window_assessment_id": "PROCESS_WINDOW_ASSESSMENT_ID",
  "purpose": "research"
}
```

The IDs are placeholders. The five qualification/release/window references are optional: absent evidence creates a retained blocked or development-only report, not fabricated evidence. `scope` may be incomplete to describe a research candidate, but provided scope references must be valid lifecycle IDs and full bindings must satisfy the existing assembly/part/grade/machine/tool/recipe compatibility checks. Optional `build_configuration_id` and `sku_id` use the existing lifecycle scope contract. `interface_ids` must be an explicit list; `[]` declares that no interfaces are included in this requested hand-off. Source IDs reference retained sources/artifacts/claims with inherited permitted uses.

The operation emits a derived `material_handoff`, rather than registering a new mutable qualification record. Its checks require:

- The exact material-definition revision and grade/material identity, including the supplier's specification revision. A supplied formulation revision stays bound through that definition. Without disclosed formulation bytes, `formulation_disclosure` remains `not_supplied`; the tool does not reconstruct an additive recipe from a supplier grade name.
- Complete manufacturing scope and selected interfaces belonging to that assembly. A selected build must bind exactly those interfaces.
- An explicit qualification-plan binding to the same definition, application and interface revisions. Existing lifecycle plans retain these top-level fields: `definition_id`, `application_profile_id` and `interface_ids`. They are **not extra fields in the manufacturing `scope`**. A legacy plan missing them cannot silently acquire application/interface coverage.
- Qualification criteria covering every selected application and interface requirement: the same property, method and conditions, with no weaker minimum/maximum after supported unit conversion. A mass-only pass cannot establish an untested UV, sealing or chemical-exposure requirement.
- A passing physical qualification evaluation recomputed from its actual retained inspection/observation parents, matching the frozen stored scientific result. Existing independent-lot, uncertainty, censoring, source-origin, scope and untouched model-confirmation policies remain active.
- A process-window assessment recomputed from its retained evaluation parents and actual cycle values. A nominal set point is insufficient; the existing declared policy requires coverage of every axis extreme. Copied pass flags without physical input ancestry are rejected.
- An accepted responsible release referencing that exact evaluation, process window and boundary assessment. The hand-off is a reference to this disposition, not a new release.

`process_histories` retains linked cycles/orders/lots, actual quantities, prescribed recipe quantities and measurement values/uncertainties/qualifiers/methods/conditions. Observation histories without recorded cycle signals keep actuals unknown. Malformed or missing genealogy stays unresolved. No nominal recipe value is substituted for a missing actual measurement.

The result status is `ready_for_operational_review`, `blocked` or `development_only`; `checks` and `blocked_reasons` explain each condition. Synthetic ancestry remains synthetic even if a copied field claims a physical pass. `evidence_nature` describes retained declarations; `physical_authenticity_established` remains false. Permitted-use restrictions apply before the report is retained.

Replay is bounded to 4096 measurement inputs per qualification and 256 evaluations per process-window assessment. Interfaces are limited to 32 and source IDs to 64. A larger unsupported replay cannot be promoted to a positive result.

## Assess an alternative without authorizing substitution

`assess_material_substitution` accepts:

```json
{
  "preferred_handoff_id": "PREFERRED_HANDOFF_ID",
  "alternative_handoff_id": "ALTERNATIVE_HANDOFF_ID",
  "change_assessment_id": "CHANGE_ASSESSMENT_ID",
  "supply_evaluation_id": "OPTIONAL_SUPPLY_EVALUATION_ID",
  "purpose": "research"
}
```

Omit `supply_evaluation_id` when no supply scenario is selected. The operation recomputes both hand-offs from their original bound evidence. A copied `ready_for_operational_review` flag is insufficient. The two candidates need distinct exact grades, their own released physical scopes, the same application revision and the same declared manufacturing route. Their interface type/method/condition/limit contracts must match. Corresponding interface records can be different revisions for the alternative assembly, but those changes must be identified explicitly.

The existing `change_assessment` must run from preferred to alternative corresponding grade/definition/part/assembly revisions. Its `affected_ids` must identify every changed assembly, part, machine, tool, recipe, build, SKU and interface revision. This retains impact scope; equal listed interface requirements do not prove identical geometry, optical/RF properties, adhesion or every environmental failure mode. A changed process route or application revision requires its own separately selected engineering decision.

Optional supply evidence must identify the exact alternative grade and material. A family-level commodity network cannot supply that identity. The result keeps the original static supply status, snapshot date, requested rate and shortfall separately. **Technical review readiness can coexist with a capacity shortfall.** It must not be read as “ready to procure/use.” Missing capacity is not filled, and declared throughput never becomes committed stock, transit time or a delivery promise. `availability_established` and `delivery_commitment_established` stay false.

Every hand-off/substitution result keeps `substitution_authorized`, `production_authorized`, `procurement_authorized`, `machine_write_enabled` and `regulatory_certification` false. Existing lifecycle responsibility, new change/release dispositions, real supplier commitments and physical evidence remain the governing actions. These operations do not transmit messages, book transport or alter the machine controller.

The shared Programs/job runtime can compose these reports after material development. The standalone projection is `GET /api/material-handoffs`; the computational registry classifies them as downstream operational hand-off operations. The core learner/discovery work remains independent of that projection.
