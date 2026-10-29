# External development services and reported evidence

POLYFORGE can prepare a local compounding, testing or moulding request, retain a
source-backed quote, build an explicitly selected attachment packet, and intake a
provider's reported results against an exact development batch. Nothing in this
path contacts a provider, sends a message, places an order, dispatches samples,
creates physical observations, releases production, or retrains a model.

Provider names, accreditation standards, minimums, prices and turnaround must come
from retained sources. An example ISO/IEC 17025 claim is not authenticated
accreditation. A quoted 1,000 kg minimum belongs to that source and request; it is
not a universal minimum or evidence of current availability. All test fixtures
use fictional providers and explicitly synthetic evidence.

## Workflow and record contracts

Register the following through the ordinary records API or
`ExternalServices(service).record(kind, data)`. Every kind requires nonempty
`source_ids` naming retained sources, claims or evidence artifacts; optional
`purpose` defaults to `research`. Fields not in the contract are rejected.

| Record kind | Required/optional fields |
| --- | --- |
| `external_service_provider` | `name`, `services`, optional `accreditation_claims` |
| `development_batch` | `name`, `definition_id`, `quantity_kg`, `samples`; optional `parent_batch_id`, `lot_id` |
| `external_service_request` | `name`, `provider_id`, `service`, `definition_id`, `batch_id`, `sample_ids`, `quantity_kg`, `methods`, `terms`, `disclosure_artifact_ids`, `accreditation_required`; optional `status` |
| `external_service_quote` | `request_id`, `quote_reference`, `quoted_on`, `valid_until`, supplier minimum fields, price fields and `turnaround_days` |
| `external_service_review` | `report_id`, `reviewer`, `reviewed_on`, `report_authenticity`, `accreditation_authenticity`, `rationale` |

Provider `services` is a nonempty subset of `compounding`, `testing`, and
`moulding`. Availability is always unverified. Each accreditation claim has:

```json
{
  "standard": "Source-declared standard; authenticity unverified",
  "scope_artifact_id": "<retained scope document>",
  "valid_from": "2026-01-01",
  "valid_until": "2026-12-31",
  "methods": [
    {"method_revision": "internal-tensile/1", "scope": {"matrix": "thermoplastic", "specimen": "bar"}}
  ]
}
```

Dates are ISO calendar dates, `YYYY-MM-DD`; unknown claim validity dates are
explicit nulls. A provider may have no accreditation claims. Claims carry exact
method revisions and source-declared scope objects, not a generic “accredited”
badge. Software cannot establish the certificate's authenticity, coverage or
issuer authority from a filename or provider assertion.

Each batch binds one immutable `material_definition`. Quantity is in kg. Samples
have exactly `{sample_id, state, quantity_kg}`; sample mass can be null. States
are `planned`, `prepared`, `dispatched`, `received`, `consumed`, `returned`, or
`unknown`. These are retained declarations, not performed actions or inventory
reservations. Known sample masses cannot exceed the batch mass.

A child batch preserves its parent's exact definition and cannot exceed its
declared mass. Sibling batches do not reserve or reconcile stock. An optional lot
requires the exact grade already bound to the definition; matching only a polymer
family is insufficient. A new formulation needs its own explicit definition and
batch, rather than silently changing an existing batch's identity.

## Draft request and source-backed quote

A request names a service declared by the selected provider and the exact
definition/batch/sample IDs. Requested mass cannot exceed the batch, and known
selected sample mass cannot exceed the requested mass. Requests remain `draft`
or `quote_only`, with `quote_only` as the default.

Requested methods contain:

```json
{
  "id": "strength",
  "property": "tensile_strength",
  "method_revision": "internal-tensile/1",
  "unit": "MPa",
  "conditions": {"temperature_C": 23, "conditioning": "dry_24h"},
  "scope": {"matrix": "thermoplastic", "specimen": "bar"},
  "min": 50,
  "max": 80
}
```

These numbers illustrate a software contract, not a material specification.
`min`/`max` are optional: a request may seek characterization without acceptance
limits. Conditions and scope require explicit objects or null. Missing or
unknown context cannot become a matched research label. Temperature quantities
require an explicit `quantity_kind` of `absolute_temperature` or
`temperature_interval`; other quantities default to `generic`.

`terms` requires the four keys `confidentiality`, `ownership`, `cleanout`, and
`residual_return`, each `{text, source_id}`. These retain the stated terms and
their source. They do not establish agreement, ownership, cleanout performance,
chain of custody or entitlement to disclose a formulation.

Quote fields are:

```text
request_id, quote_reference, quoted_on, valid_until,
minimum_quantity_kg, minimum_samples,
price_amount, currency, price_basis, turnaround_days, source_ids
```

Unknown minimums, price, currency, turnaround and validity use explicit nulls.
`price_basis` is `total`, `per_kg`, `per_sample`, or `unknown`. A known amount
requires a declared three-letter currency and known basis. No foreign exchange,
invented quote, default minimum, shipping cost, tax or supplier commitment is
added. `minimum_status` is `below_supplier_minimum`, `meets_declared_minimum`, or
`unknown`, comparing only the request's mass/sample count with supplied minimums.
A quote's price and provenance remain source declarations.

## Prepare only selected disclosure

`prepare_external_service_packet` takes:

```json
{
  "request_id": "<external_service_request>",
  "artifact_ids": ["<explicit selected attachment>"],
  "format": "zip",
  "disclosure_use": "supplier_review",
  "purpose": "research"
}
```

Every selected ID must appear in the request's `disclosure_artifact_ids`
allowlist. The internal transformation purpose is checked against request/input
ancestry; the explicit disclosure use is checked against each selected
attachment's complete ancestry before any bytes are read. Preparing a packet
does not grant broader rights or authorize sending it.

JSON packets contain the limited request projection and base64 bytes for selected
attachments. ZIP packets contain `manifest.json` and fixed attachment paths such
as `attachments/0000.bin`, with verified original hashes, media types and
descriptive filenames in the manifest. Both preserve exact IDs, requested
methods, quantities and source-linked terms. They never expand a definition into
its formulation, include an ancestor-record dump, attach unselected files, or
send the result. An empty, explicitly selected attachment list is allowed.

The result is `external_service_packet` with `status: prepared_not_sent`, the
retained packet artifact ID/hash, selected IDs and disclosure purpose. Local
packet preparation and attachment-purpose checks are distinct from a future
responsible external disclosure decision.

## Intake reported results

`intake_external_service_report` takes `{request_id, structured_artifact_id,
original_report_artifact_id, purpose?}`. Both inputs must already be retained
evidence artifacts. Rights are checked before reading either artifact. The
original report bytes are verified and bound by artifact ID and SHA256; they are
not interpreted as authentic merely because they are a PDF or signed-looking
document.

The structured JSON root is exactly:

```json
{
  "schema": "polyforge.external_service_report/0.1",
  "request_id": "<exact request>",
  "provider_id": "<exact provider>",
  "definition_id": "<exact definition>",
  "batch_id": "<exact development batch>",
  "report_identifier": "provider-report-identifier/revision",
  "issued_on": "2026-10-28",
  "measurements": [
    {
      "id": "result-A",
      "sample_id": "A",
      "criterion_id": "strength",
      "property": "tensile_strength",
      "method_revision": "internal-tensile/1",
      "unit": "MPa",
      "conditions": {"temperature_C": 23, "conditioning": "dry_24h"},
      "scope": {"matrix": "thermoplastic", "specimen": "bar"},
      "performed_on": "2026-10-27",
      "value": 60,
      "qualifier": "=",
      "reported_bound": null,
      "uncertainty": 2,
      "uncertainty_unit": "MPa",
      "uncertainty_basis": "Declared expanded interval, k=2"
    }
  ]
}
```

Every row field is explicit; use null for unknown measurement date, context,
value, bound or uncertainty metadata. `=` needs a point value and null censor
bound. `<`/`>` need a null point value and numeric `reported_bound`.
`unreported` keeps both value and bound null. A censor bound never becomes a
point estimate. Measurement dates cannot follow the report date. Duplicate JSON
keys, duplicate row IDs, nonfinite values, wrong request/provider/definition/batch,
unknown sample IDs and unrequested criterion IDs are rejected.

An unexpected method, property or condition remains reported evidence and is
identified during assessment. It cannot masquerade as the requested context.
Intake creates `external_service_report` and individual
`external_report_measurement` records, classified as reported external results.
Synthetic ancestry stays synthetic; other results remain reported. Neither
classification creates an `observation`, physical inspection or release record.

Repeating intake with the same request, provider report identifier, exact source
artifact IDs/bytes and purpose returns the existing report without duplicate
measurements. Changed sources require a new explicit report revision identifier.
Supplying identical bytes through a new evidence identity does not silently
replace the original provenance.

## Assessment and explicit responsible review

`assess_external_service_report` takes `{report_id, as_of, manual_review_id?,
purpose?}`. It rechecks both report originals and accreditation-scope artifacts.
The report must exist by the explicit ISO-date `as_of`.

The assessment matches each measurement's property, exact method revision,
conditions and scope to the request. Compatible units are converted explicitly;
uncertainty conversions use temperature intervals rather than temperature
offsets. Known uncertainty requires its numeric value, unit and declared basis.
Criterion comparisons use the declared value ± uncertainty interval; this is not
a calibrated statistical confidence claim. Fully inside limits gives a numeric
pass, wholly outside gives fail, and overlapping/missing/censored evidence stays
inconclusive. Missing requested sample/method results remain explicit nulls.

Source-declared accreditation coverage requires the exact reported method and
scope, with the performed-on date inside the claim's inclusive validity dates.
Unknown dates or uncovered scopes remain uncovered. This comparison does not
authenticate the certificate or establish that a provider actually performed
the work within an accredited system.

A separate `external_service_review` binds the exact report, responsible reviewer,
review date, source evidence and rationale. `report_authenticity` and
`accreditation_authenticity` each use `accepted`, `unconfirmed`, or `rejected`.
The assessment retains these as responsible manual dispositions; reviewer identity
and document authenticity are not authenticated by software.

Eligible research labels require an accepted report review, exact known context,
an uncensored value and declared uncertainty. If the request requires
accreditation, source-claim scope/date coverage and an accepted accreditation
review are also needed. Valid negative and borderline point measurements remain
eligible rather than selecting only successful candidates. Their reported or
synthetic nature is retained.

The assessment retains an `external-research-labels.json` artifact with exact
measurement/report/definition/batch/sample IDs, group ID, conditions, value,
uncertainty and units. `research_labels_artifact_id` and its SHA256 locate this
export; the same labels appear in `eligible_research_labels`. It grants no
automatic training authority. Any subsequent dataset inclusion, real calibrated
research gate, procurement gate or model fit remains an explicit operation.

A lab report alone never qualifies a moulded assembly. Existing
[lifecycle qualification](lifecycle.md) still requires exact application/build,
physical confirmation, process-window and responsible release evidence.
Existing `service_work_order` records retain instrument/service/calibration
context; these new drafts, batches, quote and report records cover the outsourced
development seam without replacing those contracts. See also the
[development and hand-off guide](development-platform.md).

## Bounds and checks

The current bounds are 64 source IDs/samples, 32 requested methods/disclosure
attachments, 16 accreditation claims with 32 scoped methods each, and 256 report
measurement rows. Structured report JSON is at most 1 MiB; selected packet
attachments, the original report and the summed assessment scope documents each
have a 16 MiB budget. Context objects have at most 32 entries and 16,000 canonical
JSON characters. Batch mass is positive and at most 1,000,000 kg; that software
bound is not a supplier minimum or recommended development quantity.

All actions remain advisory and explicitly unqualified. Focused tests run without
optional scientific workers:

```sh
source scripts/env.sh
python -m unittest discover -s tests -p test_external_services.py -v
```

The tests exercise exact identity and dates, source-declared scope, wrong methods,
censoring, uncertainty conversions, negative/borderline research labels,
source-priced minimums, selected JSON/ZIP disclosure, rights before bytes,
idempotent reporting, responsible review, artifact integrity and absence of
physical observation, release, communication or retraining side effects.
