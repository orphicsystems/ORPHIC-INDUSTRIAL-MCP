# Durable read-only edge packets

POLYFORGE provides an offline SQLite outbox and a central packet-replay layer
around the existing gateway. This foundation buffers already acquired exports;
it does not poll equipment, open network connections, change PLC parameters, or
replace a machine controller. Local queue and ledger persistence write files,
while machine access remains read-only.

The implemented protocol contexts are the existing `euromap63_file` and `opcua`
capabilities. Replaying an OPC UA packet consumes retained export bytes and
performs no live OPC UA read. EUROMAP 67 robot handshakes, Modbus, serial and
additional equipment protocols are not implemented by this layer. Electrical
current is not converted into pressure or temperature; those quantities require
their actual identified sources and appropriate calibration evidence.

## Offline packet format

The normalized JSON envelope has exactly these root fields:

```json
{
  "schema": "polyforge.edge_gateway_packet/0.1",
  "session_id": "acquisition_session:...",
  "interface_id": "interface_capability:...",
  "interface_hash": "<the immutable interface record's 64-character hash>",
  "captured_at": "2026-10-28T12:00:00+00:00",
  "rows": [
    {
      "cycle_number": 9,
      "started_at": "2026-10-28T11:59:30+00:00",
      "status": "completed",
      "PackPressure": 450.0,
      "signal_metadata": {
        "PackPressure": {
          "source_timestamp": "2026-10-28T12:00:00+00:00",
          "server_timestamp": "2026-10-28T12:00:00+00:00",
          "status_code": 0,
          "quality": "good",
          "calibration_status": "not_applicable"
        }
      }
    }
  ]
}
```

The example signal is a declared machine-reported export channel, not a claim
about a calibrated cavity sensor. Actual source names and the three cycle field
names must match the frozen interface configuration. Signal values are finite
JSON numbers or null. An optional row-level `captured_at` preserves individual
capture times in a batch; otherwise the envelope capture time applies.
`signal_metadata` and `captured_at` are reserved metadata names.

Metadata can preserve the original source/server timestamps, unsigned OPC UA
status code, declared quality and calibration status. Missing metadata remains
unknown. When quality is omitted but a status code exists, its standard severity
bits determine the reported quality. An explicit unknown/bad/uncertain quality
is never overridden by a good status code.

The original packet bytes are retained exactly, including formatting. A separate
canonical JSON representation supports normalized transport; neither replaces
the original digest. Duplicate JSON keys, nonfinite or oversized numbers,
unsupported fields, credential fields and write instructions are rejected.
Endpoint configuration and authentication belong to the retained gateway
capability, where credentials are represented only by environment-binding names.

## Offline queue and forwarding seam

`EdgeOutbox` needs only a local path and the standard library. It can enqueue
packets while the central service is absent:

```python
from polyforge.edge_buffer import EdgeOutbox

queue = EdgeOutbox("/var/lib/polyforge-edge/outbox.sqlite3")
message = queue.enqueue(
    original_bytes,
    message_id="<stable globally unique message UUID>",
    session_id=session_id,
    expected_interface_hash=interface_hash,
)
```

Use the same message ID for every delivery attempt. Reusing it with changed
bytes, session or interface hash is a conflict. A restarted process reopens the
same queue and retains raw/canonical bytes, digest, state, attempt count and
acknowledgement. Stored raw digests and canonical correspondence are checked
before forwarding, so local byte corruption cannot become a new central intake.
`get(message_id)` returns one stored message; `pending()` returns
unacknowledged messages. `enqueue_artifact(artifacts, artifact_id, message_id,
session_id, expected_interface_hash, purpose="research")` checks inherited
source rights and the byte bound before reading an existing retained artifact.
Enqueuing arbitrary bytes alone grants no rights and creates no central evidence.

`forward_one(adapter)` takes an explicitly supplied callable. The callable
receives the queued message, including `raw_bytes`, `message_id`, `session_id`
and `interface_hash`. An authorized adapter uploads/retains the original bytes
through the normal central artifact path, calls `retain_edge_packet`, then
`replay_edge_packet`, and returns the central replay response. The outbox itself
contains no HTTP client, PLC endpoint, credential loader or equipment driver.
An in-process adapter is used in the tests. A future remote adapter must verify
the actual central response and preserve the same identities.

Forwarding atomically claims a pending message with a bounded lease and
increments its attempt count before calling the adapter. A failed/lost reply
returns it to pending. A process exit leaves a durable in-flight lease that can
be reclaimed after expiry; the default is 60 seconds. Concurrent forwarders
cannot normally claim the same live lease. A matching acknowledgement from an
expired attempt is still accepted, since it identifies the same central commit.
Adapter exception text may contain credentials, so the outbox retains a safe
failure type instead of copying arbitrary messages.

An accepted acknowledgement must match the message ID, exact packet digest,
session and interface hash and identify an `edge_packet_ack` record. Original
bytes remain in the outbox after acknowledgement. The queue is transport
bookkeeping; the central evidence ledger remains authoritative.

## Central retention and exactly-once replay

`EdgeBuffer(service)` exposes `KINDS`, `OPERATIONS`/`OPS`, `record`, `operate`
and `state`. Packet records are derived through the retention operation; callers
cannot inject their own replay status or lineage:

```python
retained = edge.operate("retain_edge_packet", {
    "session_id": session_id,
    "artifact_id": original_artifact_id,
    "message_id": stable_message_id,
    "expected_interface_hash": interface_hash,
    "purpose": "research"
})
acknowledged = edge.operate("replay_edge_packet", {
    "packet_id": retained["record"]["id"],
    "purpose": "research"
})
```

The interface hash is `interface_record["hash"]`, binding the exact immutable
record revision, not a newly selected interface with similar settings. The
packet also records the exact acquisition-session hash. Source-use rights are
checked across ancestry before reading/processing bytes or returning an existing
packet. The source artifact's evidence nature must match the session.

Central retention keeps the original artifact, a filtered normalized gateway
export, the normalizer's source hash and a quality/provenance artifact. Gateway
cycles link back to the frozen packet and its masking decisions. Bad, uncertain, missing, future-dated
or stale source samples do not enter cycle actuals. Staleness is measured at the
original row capture time using the session's configured freshness timeout.
Setpoints and derived values remain raw evidence and are not promoted to direct
actuals. Measured channels require documented calibration; packet metadata
cannot upgrade an unverified configured signal. Machine-reported actuals keep
their configured semantics and do not become calibrated sensor observations.
Missing values are omitted, never replaced by zero.

Unique message indexes live in the existing ledger database. The acknowledgement
lookup, existing gateway `_import`, cycle creation, acquisition status and
`edge_packet_ack` append share one `Ledger.transaction()`. Concurrent retries
return the original acknowledgement and cycle IDs. If any stage fails, all
cycles/status/import/acknowledgement from that attempt roll back before an
`edge_packet_failure` event is appended. This includes an acknowledgement write
failure after cycle creation. Different message IDs cannot bypass the existing
work-order/cycle-number uniqueness constraint.

Exactly-once replay is scoped to this central ledger and stable message identity;
it is not a distributed transaction across arbitrary independent servers. If the
central commit succeeds but the reply is lost, the next attempt finds the same
ledger acknowledgement and the outbox can complete without creating new cycles.

## Source time, capacity and evidence limits

Replay passes original `captured_at` through the gateway's source-clock hook.
Cycle start times and sample timestamps remain unchanged; receive, attempt and
acknowledgement times are separate bookkeeping. A good historical sample can
remain a historical actual. Importing it today does not make the capture current
or reset an old session's freshness. A completed session is never reopened for
a new replay; a previously committed acknowledgement remains idempotently
retrievable after closure.

Acquisition state follows source chronology rather than delivery order. A late
historical packet keeps its own original import timestamp, while session
freshness and `last_sample_at` continue to reflect the greatest retained source
event/sample time. A newer disconnection event therefore survives an older
packet replay; later source data can establish a newer open event. Terminal
completion takes precedence even if another retained event has a later source
timestamp. Ledger order only breaks equal-time ties and does not turn an old
capture into a fresh one.

Each packet is at most 1 MiB with 1–1000 rows and at most the gateway's 64 mapped
signals per row. New captures/rows are bounded to a 366-day history and at most
five minutes ahead of the receiving clock. A future envelope can be queued in
that clock-skew window, but cannot be replayed into acquisition status until its
capture time is no longer future. Any source sample later than its row capture
is retained as unknown. New cycle times must also fit the exact session/time
window. None of these checks authenticates a device clock or observation.

The default outbox holds at most 4096 messages and a 64 MiB budget for combined
raw/canonical packet bytes, plus SQLite/acknowledgement bookkeeping. Capacity
produces explicit backpressure; no packet is silently evicted. Acknowledged
rows remain retained, so long-running operation requires deliberate queue
archival/rotation after central acknowledgements have been checked. No automatic
pruning or external queue service is implemented.

The focused tests cover real SQLite restart and lease recovery, lost replies,
concurrent intake/replay/forwarding, rollback after an acknowledgement failure,
source-time preservation and out-of-order/disconnection/completion precedence,
rights before reads, exact configuration bindings,
calibration/status handling, bounded inputs and absence of live machine access:

```sh
python -m unittest discover -s tests -p test_edge_buffer.py -v
```

Hashes establish retained byte/configuration identity, not authenticity,
calibration adequacy, product qualification or manufacturing permission. Every
edge result keeps machine writes disabled.
