# Source-bound external service exchange

POLYFORGE can import retained provider responses or explicitly retrieve a response with a fixed HTTP GET. This closes the software hand-off between an internal external-service request and the existing reported-result intake. Retrieval and replay establish what bytes were received and how they were parsed; neither authenticates a laboratory, establishes accreditation, nor qualifies a physical material.

The declaration kind is `external_exchange_binding`. It requires exactly `name`, `request_id`, `profile`, `expected_sample_ids`, `expected_criterion_ids`, `transport_config_name`, `max_response_bytes`, and `source_ids`, with optional `purpose` defaulting to `research`. The request, provider, material definition, batch, sample IDs and criterion IDs are exact retained references. The source scope is checked against those identities and the material/grade/formulation/lot relationships that are known. Explicit source nulls stay null. Conflicting source or artifact declarations remain invalid even behind a neutral wrapper, and are refused before bytes are read or a request is sent.

The three operations are:

| Operation | Input | Result |
| --- | --- | --- |
| `pull_external_response` | `binding_id`, optional `purpose` | `external_exchange_receipt` after one explicitly requested GET |
| `import_external_response` | `binding_id`, `artifact_id`, optional `purpose` | `external_exchange_receipt` without network use |
| `verify_external_exchange` | `receipt_id`, optional `purpose` | `external_exchange_verification` from retained originals, without network use or repeated report intake |

Profiles are fixed: `service_status_json`, `lab_report_json`, and `lab_report_csv`. Status JSON uses `polyforge.external_service_status/0.1`; reports use the existing `polyforge.external_service_report/0.1` contract. CSV requires the exact ordered `CSV_COLUMNS` exported by the module. Unknown fields, duplicate JSON keys, nonfinite or underflowing JSON numbers, malformed CSV widths and contradictory known method/unit/condition/scope data are rejected. Unknown conditions, source timestamps, measurement dates and uncertainties remain explicit nulls with warnings. Censored results retain their qualifier and bound rather than becoming point values.

Reports pass into the existing `external_service_report` and `external_report_measurement` collections with status `reported_unverified`. Matching report identities and bytes reuse the existing intake. A changed report with the same provider report identity requires a new revision identifier. Provider authenticity, accreditation review and research-label assessment remain separate existing steps; receipt verification does not perform them.

## Configured GET transport

`POLYFORGE_EXCHANGE_CONFIG` names a regular local JSON file, bounded to 64 KiB. Its schema is `polyforge.external_exchange_config/0.1` and its `endpoints` object maps up to 64 names to exact endpoint declarations:

```json
{
  "schema": "polyforge.external_exchange_config/0.1",
  "endpoints": {
    "provider_report": {
      "url": "https://provider.example/reports/fixed-report-id",
      "provider_id": "external_service_provider:REPLACE_WITH_RETAINED_ID",
      "request_id": "external_service_request:REPLACE_WITH_RETAINED_ID",
      "credential_env": "POLYFORGE_PROVIDER_EXCHANGE_TOKEN",
      "allow_loopback_http": false,
      "timeout_seconds": 10
    }
  }
}
```

This is a configuration example, not an available provider integration. The operator supplies a real endpoint and credentials separately. The binding selects only the endpoint name. Callers cannot supply URLs, methods, arbitrary headers or credential values. HTTPS endpoints must resolve to public addresses; the vetted address is pinned for connection while certificate and SNI checks use the configured hostname. Explicit numeric loopback HTTP is supported only when configured for development. Redirects, URL query parameters, embedded credentials and compressed bodies are refused. Credentials are read from an explicitly named application environment variable and sent only as a bearer header. A response that echoes the configured credential is refused before retention.

The response budget is at most 1 MiB, and each endpoint declares a 1–30 second transport timeout. Content lengths and framing are checked; a receive deadline also covers slow streamed headers and bodies. The operating system's DNS resolver remains outside that receive deadline. No proxy environment variables are used. There is no polling daemon or automatic outbound request: pulling is an explicit operation.

Receipts retain raw response bytes and SHA-256, normalized report bytes where relevant, the frozen binding and source hashes, parser code identity, configuration-file hash, response ETag and Last-Modified, local capture time, source time when supplied, and separate capture semantics. Imports use artifact-retention time instead of pretending to have contacted a provider. Credentials are never retained. Replay revalidates scope and hashes before reading bytes, then compares the entire reproduced receipt, normalized report and existing intake binding. It does not reread configuration, contact the provider or create duplicate measurements.

All outputs keep physical qualification, production, procurement, machine writes, motion, external messages, orders and provider authentication false. The GET connection itself is separately reported as `read_only_retrieval_performed`; it does not imply any external commercial action.

## Software control and validation

`seed_service_exchange_control(service)` prepares an idempotent, explicit synthetic request, provider, sample and response artifact plus two computational-program stages: import and verification. Its `transport_config_name` is null, so the control contacts no provider and supplies no real laboratory evidence.

The focused suite includes actual numeric-loopback HTTP requests, credential-header delivery, redirect refusal, framing and size limits, a slow streamed response, offline verification, JSON/CSV censoring and null preservation, exact request/method/unit binding, duplicate-intake prevention, original-byte corruption and freshly hashed receipt forgery. Review also reproduced five failing scope subcases before adding source-scope preflight; those now reject conflicting source wrappers before raw reads or retention.
