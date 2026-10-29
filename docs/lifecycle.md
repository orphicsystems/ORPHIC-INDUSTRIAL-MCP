# Product lifecycle, qualification and commercial operations

`Lifecycle(ledger)` adds persistent application, configuration, qualification,
transfer and commercial records to POLYFORGE. It does not contact equipment,
carriers, customers or funding programs. Records are source-linked declarations;
software cannot authenticate whether a reported physical measurement occurred.

The API uses the existing `POST /api/records` envelope `{kind,data,parents?}` and
`POST /api/operations/{operation}` route. Background eligibility is registered by
the enclosing service. Each operation returns `{result,record}`. Schema revision
is `polyforge.lifecycle/0.1`.

## Exact manufacturing scope

Qualification, process windows and releases bind this scope:

```json
{
  "assembly_id": "assembly:...",
  "part_id": "part:...",
  "grade_id": "grade:...",
  "machine_id": "machine:...",
  "tool_id": "tool:...",
  "recipe_id": "recipe:..."
}
```

Optional `build_configuration_id` and `sku_id` make a decision specific to those
exact revisions as well. The part must belong to the assembly and grade; the tool
must make the part; the recipe must bind that machine/tool; the machine must
declare the process. Lots referenced by evidence must have the selected grade.
An accepted decision for one scope is not inherited by another assembly or SKU.

## Record contracts

All record references are validated and retained as ancestry. `name` is required
where shown. Unknown scientific or commercial information is not silently filled
with a favorable result.

| Kind | Required fields and semantics |
| --- | --- |
| `application_profile` | `name`, `application_class`, `exposure`, `operating_conditions`, `requirements`; optional `source_ids`. Application classes: stationary_outdoor, uav, field_robot, greenhouse_robot, fluid_handling, industrial, medical, food_contact, semiconductor, other. Requirements are numerical criteria. |
| `interface_revision` | `name`, `assembly_id`, `part_ids`, `interface_type`, `requirements`. Type is mount/fluid/optical/rf/seal/electrical/mechanical. Parts must belong to the actual assembly. |
| `load_case` | `name`, `scope`, `method_revision`, `quantities` map of `{value,unit}`, `conditions`. These are declared loads, not a solver result. |
| `geometry_reference` | `name`, `artifact_id` (`evidence_artifact`), `format`, `unit`, `bounds:{x:[min,max],y:[min,max],z:[min,max]}`, `source`; optional `part_id`. Bounds are declared metadata; this contract does not parse CAD or establish dimensional truth. |
| `build_configuration` | `name`, `assembly_id`, `options`; optional `interface_ids`, `geometry_ids`. Component grades are resolved from the exact assembly. |
| `qualification_plan` | `name`, complete `scope`, nonempty `criteria`, `required_lot_count`, optional `measurement_evidence_ids`, optional `model_id`. Criteria require property/unit/method_revision, min and/or max, and explicit `conditions`. |
| `confirmation_plan` | `name`, `qualification_plan_id`, `model_id`, `candidate_id`, `new_lot_ids`. Freezes a model hash and candidate. All new lots must be absent from both calibration and inspected holdout evidence in the model's dataset ancestry. |
| `process_window` | `name`, complete `scope`, `qualification_plan_id`, `parameters:{name:{min,max,unit,tolerance?}}`. Min must be strictly below max. Status remains proposed until a separate assessment. |
| `change_assessment` | `name`, `from_revision_id`, `to_revision_id`, `rationale`; optional `affected_ids`. Distinct revisions required; requalification remains required. |
| `release_decision` | Complete `scope`, `evaluation_id`, `decision` accepted/rejected, `actor`, `responsibility`, `reason`. Accepted requires a passing physical qualification evaluation and retained measurement-capability evidence. Optional window release also requires its passing `window_assessment_id`. |
| `sku_configuration` | `name`, `assembly_id`, `options`, `claim_scope:{assembly_id,grade_ids}`; optional `interface_ids`, `geometry_ids`, `claim_ids`. Claim scope must cover the exact assembly and all its component grades. |
| `tooling_option` | `name`, `currency`, `capital_cost`, `setup_cost_per_order`, `cycle_seconds`, `amortization_good_parts`; optional `source_ids`. Values are declared assumptions, not a vendor quote by themselves. |
| `cost_snapshot` | `name`, `currency`, `yield_fraction` in (0,1], `lines:[{category,value,basis,source_id?}]`. Basis is per_started_part/per_good_part/per_order. Explicit mixed currencies are rejected. |
| `demand_evidence` | `account`, `description`, `source_id`, `status` hypothesis/inquiry/rfq/purchase_order; optional quantity. The declared evidence stage is retained; it is not independently verified. |
| `offer_revision` | `name`, `sku_id`, `quantity`, `currency`, `unit_price`, `cost_snapshot_id`; optional `tooling_option_id`, `demand_evidence_id`. A draft offer does not publish or transmit anything. |
| `service_work_order` | `name`, `scope`, `method_revision`, `role`; optional `calibration_ids`, `input_ids`, `output_ids`. No external service execution is performed. |
| `shipment_evidence` | `name`, `scope`, `role`, `source_ids`. Role is shipper/logistics_coordinator/carrier; carrier declarations also need `authorization_evidence_ids`. This records supplied documents, not transport authority or a booking. |
| `chemical_declaration` | `name`, `grade_id`, `source_id`, `regime`, `scope`, `analytes`; optional lot_id must have that grade. Analyte status is declared/not_declared/unknown/non_detect. Non-detect requires positive reporting_limit and unit, keeps `<`, and prohibits a fabricated scalar value. |
| `market_account` | `name`, `canonical_identity`, `sites:[{name,jurisdiction,role,source_id?}]`, `source_ids`; optional aliases and parent_account_id. Canonical identity is trimmed/casefolded and unique. Aliases are retained names; company relationships or demand are not inferred. |
| `supplier_alternative` | `name`, baseline_grade_id, candidate_grade_id, complete candidate `scope`, change_assessment_id; optional evidence_ids and qualification_evaluation_id. Baseline and candidate differ. The candidate's actual part/configuration must bind its grade. No automatic substitution occurs. |
| `funding_assessment` | `name`, currency, applicant legal_identity/jurisdiction, site jurisdiction/address, project name, call_revision program/revision/as_of/source_id, source_ids, criteria, allocations. Criteria use result true/false/null plus reason. Allocations use cost_key, eligible_cost, requested_support, optional other_support. Optional approved_support requires approval_evidence_id; paid_support additionally requires payment_evidence_id and cannot exceed approval. |

An accepted release records a responsible person's scoped engineering decision.
It never becomes regulatory certification, general product qualification, machine
control authorization or independent authentication merely because it is hashed.

## Qualification evaluation

`evaluate_qualification` input:

```json
{
  "qualification_plan_id": "qualification_plan:...",
  "inspection_ids": ["inspection:..."],
  "observation_ids": [],
  "confirmation_plan_id": "confirmation_plan:..."
}
```

The confirmation field is optional for a plan with no model. A model-bound plan
cannot pass without its frozen, untouched-lot confirmation evidence.

The operation resolves manufacturing inspections through cycles, work orders and
lots. It compares exact configuration, property, method, conditions and compatible
units. It requires consistent physical origin, finite values and uncertainty, and
uncensored `=` measurements. A specimen observation additionally needs its
completed execution to bind an actual work order. Evidence without enough context
is retained in `ignored_evidence` with a reason and cannot supply a pass.

For each applicable measurement, the rule is conservative value ± the supplied
uncertainty. A fully outside interval fails, a fully inside interval passes, and
boundary overlap is inconclusive. Every criterion needs passing evidence from the
plan's number of distinct lots. Repeated readings or cycles cannot manufacture
extra independent lots. A known failed applicable measurement dominates other
passing readings. Rejected cycles can retain genuine failed measurements;
interrupted cycles cannot establish a completed-part confirmation.

Result kind is `qualification_evaluation`: pass/fail/inconclusive per criterion,
explicit scope, lot counts, actual evidence IDs, ignored reasons and physical
origin state. It grants no release by itself. Measurement-capability evidence is a
separate prerequisite for an accepted `release_decision`.

## Process-window assessment

`evaluate_process_window` takes `{window_id,evaluation_ids:[...]}`. It considers
only passing physical qualification evaluations at the exact window scope, then
checks inspected cycles' actual parameter histories for the specified minimum and
maximum of each axis, within the declared tolerance. Nominal-only evidence yields
inconclusive. The declared policy is `each_axis_extreme`; it does not establish
untested multivariate interactions or unrelated service domains.

## Manufacturability screen

`assess_manufacturability` takes part_id, tool_id, machine_id and optional:

```json
{
  "projected_area": {
    "value": 100,
    "unit": "cm2",
    "basis": "all_cavities_and_runners"
  },
  "cavity_pressure": {"value": 50, "unit": "MPa"},
  "margin": 1.2
}
```

This yields 600 kN required clamp force. The declared projected area already
includes all cavities/runners; cavity count is not multiplied a second time.
Hydraulic pressure is not substituted for cavity pressure. Process mismatches or
insufficient declared clamp force produce incompatible. A numeric screen pass
still lists unassessed tool envelope, shot/injection capacity, residence,
preparation, cooling and actual machine condition.

## Quote and funding operations

`evaluate_quote` takes `{offer_id}`. Started quantity is good quantity/yield.
Per-started, per-good and per-order costs retain distinct denominators. Tooling
capital amortization uses the declared good-part horizon. Setup, allocated cost,
revenue, contribution before tooling amortization, allocated profit and scenario
cash outlay including a new tool are shown separately. Currency conversion, demand
forecasts, taxes, financing and funding eligibility are not invented.

`evaluate_funding` takes `{assessment_ids:[...]}` in one currency. It evaluates
only the declared criteria: false criteria, conflicting cost bases, or combined
support above the same cost's eligible amount block the scenario; unknown criteria
remain insufficient information. `other_support` means the already-committed
total for a cost, so the conservative maximum is retained across assessments while
new requests are summed. Duplicate cost keys within an assessment are rejected.
Source-linked approved/paid amounts remain documented claims, not verified cash
availability, legal eligibility or an application submission.

## Transfer package

`export_transfer_package` takes `{root_id}` where root is an assembly, SKU,
qualification/confirmation plan, process window or release decision. It retains a
complete ancestor snapshot, integrity report and artifact IDs. Binary files remain
in the artifact store and are not embedded by this operation. An assembly-only
export is a draft: it does not silently collect unrelated descendant test results.
Use the release decision as root for the decision plus evaluated evidence package.

## Verification scope

`python -m unittest discover -s tests -p test_lifecycle.py` exercises physical and
synthetic evidence boundaries, exact assemblies/grades, uncertainty and independent
lots, frozen holdout exclusion, process-window endpoints, clamp units, yield/tooling
costs, censored declarations, canonical account identity, funding allocation and
source-backed approval requirements. These are software fixtures, not physical
experiments or third-party certifications.
