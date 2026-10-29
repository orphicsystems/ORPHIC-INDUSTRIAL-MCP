# Read-only equipment gateway

The gateway implements retained file-export acquisition and on-demand OPC UA numeric reads. It has no PLC/machine write, robot actuation, setpoint application or machine-safety interface. A real machine remains unconnected until its actual interface, signals, work order and required authentication bindings are configured.

## Setup and isolation

```sh
scripts/setup-gateway.sh
python -m unittest discover -s tests -p test_gateway.py -v
```

The installer creates `.workers/gateway` and installs **asyncua 1.1.8** with a complete pinned dependency lock. `workers/gateway/requirements.lock` includes hashes from official PyPI release metadata, and installation uses `--require-hashes` with normal TLS verification. This environment is separate from the lightweight application environment and scientific workers.

The locally built `polyforge-gateway-worker` distribution installs the `polyforge_gateway_worker` module in that environment. The gateway invokes `python -m polyforge_gateway_worker` in an isolated subprocess with a bounded timeout. `workers/gateway/opcua_read.py` is a compatibility shim; the installed module owns the implementation. Standard packaging tools are also pinned and hash-checked; no new third-party runtime package is introduced. The core gateway uses standard-library parsers and the existing ledger, artifact store and manufacturing contracts.

For an installed backend wheel or a worker environment outside the source tree, configure the worker executable explicitly:

```sh
export POLYFORGE_GATEWAY_PYTHON=/workspace/PolyForge-Material-Engine/.workers/gateway/bin/python
```

`Gateway(..., worker_python=...)` can also select it programmatically. The source checkout defaults to its own `.workers/gateway/bin/python`. Worker invocation does not depend on a `workers/` source directory alongside the installed backend. Installed-state reporting uses the configured executable path.

## Registered records

`Gateway(ledger, artifacts)` exports `KINDS` and `OPERATIONS` for service dispatch.

### Signal definition

```json
{
  "machine_id": "machine:EXACT_ID",
  "name": "Reported pack pressure",
  "parameter": "pack_pressure",
  "quantity_kind": "pressure",
  "unit": "bar",
  "location": "Machine-reported process channel; not a cavity sensor",
  "semantics": "machine_reported_actual",
  "sample_interval_ms": 1000,
  "calibration_status": "unverified"
}
```

Supported semantics are `measured`, `machine_reported_actual`, `setpoint` and `derived`. Physical measured signals require calibration declared as `documented` or explicitly `unverified`. `documented` requires a `calibration_ref` to a retained source or evidence artifact. Supported quantity kinds are pressure, absolute temperature, time, mass, length, speed, force, fraction and rotation rate. Their units must be dimensionally compatible with the declared kind.

### Interface capability

A configured file-export adapter:

```json
{
  "machine_id": "machine:EXACT_ID",
  "protocol": "euromap63_file",
  "mode": "read_only",
  "source_kind": "equipment",
  "source_mappings": {"PackPressure": "signal_definition:EXACT_ID"},
  "cycle_fields": {
    "cycle_number": "CycleNumber",
    "started_at": "StartedAt",
    "status": "Status"
  },
  "permitted_uses": ["research"]
}
```

An OPC UA adapter uses `protocol: "opcua"`, the same signal mapping, a nonsecret `endpoint` such as `opc.tcp://configured-host:4840/`, and `node_allowlist`, mapping exactly those source keys to explicit numeric NodeIds. At most 64 mapped signals are supported. Arbitrary namespace browsing is not exposed.

For non-loopback targets, the interface must declare an authenticated route:

```json
{
  "authentication": {
    "username_env": "CELL_OPCUA_USERNAME",
    "password_env": "CELL_OPCUA_PASSWORD",
    "security_env": "CELL_OPCUA_SECURITY"
  }
}
```

These are **binding names**, never credential values. Before a read, the gateway checks only whether each required binding is present. The child process reads the values privately. `CELL_OPCUA_SECURITY` supplies asyncua's supported security-string configuration, including the operator-configured policy/mode and certificate/key locations. Endpoint URLs cannot contain user information, passwords, queries or fragments. Literal credential fields in gateway records are rejected. Worker exceptions and stderr are not copied into retained evidence because they can contain security details.

Unauthenticated loopback endpoints are limited to explicitly synthetic simulator capabilities. A simulator capability cannot declare physical evidence. An external endpoint being registered does not establish connectivity or authorization.

All interface records retain `writes_enabled: false` and `connection_status: "unconfigured"`. EUROMAP 12/67 robot handshakes are deliberately not accepted as telemetry protocol declarations.

### Acquisition session and status

Create an `acquisition_session` with:

```json
{
  "work_order_id": "work_order:EXACT_ID",
  "interface_id": "interface_capability:EXACT_ID",
  "started_at": "2026-10-28T12:00:00+00:00",
  "status": "open",
  "freshness_timeout_s": 60
}
```

The interface and work order must identify the same machine and evidence nature. Session status events are immutable `acquisition_status` records with `session_id`, `status`, timezone-aware `observed_at` and optional bounded `reason`. Statuses are open, completed, disconnected and stale. A completed session cannot be reopened. `state()` reports freshness and last retained sample separately from the Bevy rendering schedule.

## File-export acquisition

`ingest_gateway_export` accepts `{session_id, artifact_id, format}` with format `csv`, `json` or `xml`; the referenced interface must be `euromap63_file`. The source artifact must permit the requested use (`research` by default) and have the same physical/synthetic nature as the session.

This is a **bounded mapping of exports from a configured host/MES or export converter**, not an implementation of the complete EUROMAP 63 file-job/request/report protocol. CSV/JSON/XML are the documented import representations below; they are not claimed to be universal vendor-native EUROMAP 63 encodings.

With the default cycle-field names, JSON is a list of row objects or `{ "rows": [...] }`:

```json
{
  "rows": [
    {
      "cycle_number": 9,
      "started_at": "2026-10-28T12:00:00+00:00",
      "status": "completed",
      "PackPressure": 450
    }
  ]
}
```

CSV uses the configured cycle-field and signal-source names as headers. XML has this limited form:

```xml
<Euromap63Export>
  <Cycle cycle_number="9" started_at="2026-10-28T12:00:00+00:00" status="completed">
    <Signal name="PackPressure" value="450"/>
  </Cycle>
</Euromap63Export>
```

Signal units come from the retained signal definition, not a guessed column name. Missing or blank signals remain missing. Setpoint channels remain in the original artifact and are explicitly excluded from cycle `actuals`; they are not silently relabelled as actual measurements. Unknown unmapped export columns remain available in the original artifact but are not interpreted as process signals.

Exports are limited to 1 MiB and 1–1,000 rows. Nonfinite numbers, invalid cycle metadata, duplicate cycle keys, incompatible units, invalid XML and DTD/entity declarations are rejected. The complete batch imports inside one ledger transaction: a failing later row rolls back all new cycles, statuses and import results. Source artifacts already retained remain intact.

Each imported cycle links the original artifact and acquisition session in addition to its manufacturing genealogy. A `gateway_import` result retains interface, artifact, cycle IDs, evidence nature and adapter revision.

## OPC UA snapshot acquisition

`read_opcua` accepts:

```json
{
  "session_id": "acquisition_session:EXACT_ID",
  "cycle_number": 9,
  "cycle_status": "completed",
  "started_at": "2026-10-28T12:00:00+00:00",
  "timeout_s": 5
}
```

The cycle association is explicit caller-supplied metadata. Reading numeric nodes alone does not detect that a physical cycle started or completed. A deployment must associate these requests with the actual supported cycle/job interface. The read operation does not manufacture cycle events or infer machine completion from UI timing.

The worker reads only configured NodeIds, returns finite numeric values with client capture time, per-node status codes and available source/server timestamps, and disconnects. Source/server timestamps retain their own clock semantics; synchronization is not assumed. The raw JSON snapshot, NodeId mapping, endpoint identity and cycle association are retained as an artifact. A transactional import then creates the linked cycle and acquisition result. Worker/connection failures record a disconnected status without creating a successful cycle or acquisition artifact. Timeouts are bounded to 1–30 seconds plus fixed process overhead.

This is on-demand sampling. A production polling/event service can schedule the operation at the signal's supported acquisition rate, independently of rendering. The current gateway does not claim a continuous real-time subscription or deterministic within-cycle control loop.

## Closing and control boundary

`close_acquisition` accepts `{session_id}` and records completion. `apply_machine_change` always rejects: **no machine-write adapter is registered**. Supported machine acknowledgments or readbacks must not be inferred from a recommendation, transmission attempt, imported file or Bevy action.

A future supervisory adapter needs its own documented machine capability, operating-mode/timing rules, parameter envelopes and actual controller acknowledgment/readback evidence. That capability is intentionally absent from this read-only gateway.

## Executed software evidence

The gateway suite exercises real file imports, whole-batch rollback, raw artifact retention, source/quantity/lineage checks, missing data, setpoint separation, credential-field rejection, close/freshness behavior and write rejection. It also starts a separate local asyncua test server and runs the isolated client against an allowlisted numeric node, retaining the resulting snapshot and imported synthetic cycle. A stopped server produces a disconnected event and no successful cycle. A regression test overrides the backend root to an empty installed-package layout while selecting the installed worker through `POLYFORGE_GATEWAY_PYTHON`; the actual numeric read still succeeds.

The server is explicitly synthetic and loopback-only. No Engel controller, plant network, robot or customer instrument was contacted or qualified. Physical record labels are declarations of externally acquired observations; the gateway software does not authenticate a person's truthfulness, establish calibration, or qualify a product.
