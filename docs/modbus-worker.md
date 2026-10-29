# Bounded read-only Modbus TCP worker

The existing isolated gateway worker now supports PyModbus **3.11.4** beside
asyncua **1.1.8**. The implementation performs actual TCP reads and explicit
scalar decoding; it exposes no write request, motion command, address scan,
arbitrary function code or serial transport. The existing OPC UA request shape
and request-file/response-file CLI remain compatible.

## Installation and source identity

Run `bash scripts/setup-gateway.sh` from the checkout. It installs the normal
worker wheel into `.workers/gateway`, verifies exact dependency hashes and runs
`pip check`. The change adds one pure-Python runtime dependency with no selected
extras or further runtime dependencies. The earlier asyncua lock entries remain
unchanged. `workers/gateway/pymodbus-release.json` records the official PyPI
release metadata and downloaded artifact identities.

Selected PyModbus wheel SHA256:
`89865929f53bd5e32b4076dde00ee86d9b8afb1686832ed74e69d55df22729c3`.
The worker response separately retains the executed wrapper/Modbus source hash
and installed PyModbus version. An installed interpreter file is not evidence
that a plant endpoint or register map has been verified.

## Fixed read contract

The service invokes the same installed module:

```sh
.workers/gateway/bin/python -m polyforge_gateway_worker REQUEST.json RESPONSE.json
```

An absent `protocol` keeps the existing OPC UA behavior. Modbus requests have
exactly `protocol`, `endpoint`, `timeout_s`, `device_id` and `registers`:

```json
{
  "protocol": "modbus_tcp",
  "endpoint": "modbus.tcp://127.0.0.1:1502",
  "timeout_s": 2,
  "device_id": 1,
  "registers": {
    "pressure": {
      "table": "holding_register",
      "address": 0,
      "data_type": "uint16",
      "byte_order": "big",
      "word_order": "big",
      "scale": 0.1,
      "offset": 0,
      "invalid_raw_values": [65535]
    }
  }
}
```

This address/map is an example; no device is installed at that example endpoint.
Register addresses are zero-based protocol addresses. A vendor's display label
such as `40001` must be resolved explicitly rather than silently treated as an
offset. Units and physical signal meaning belong to the OS signal definition,
not the register type.

| Table | Sent function code | Allowed scalar type |
| --- | --- | --- |
| `coil` | 1 | `bool`, returned as numeric 0/1 before explicit scaling |
| `discrete_input` | 2 | `bool`, returned as numeric 0/1 before explicit scaling |
| `holding_register` | 3 | `uint16`, `int16`, `uint32`, `int32`, `float32`, `float64` |
| `input_register` | 4 | Same numeric scalar types |

Every tag explicitly declares table, address, type, byte order, word order,
scale and offset. `invalid_raw_values` is optional, defaults to an empty list and
can contain at most eight finite decoded **unscaled** sentinels. Comparisons
happen before scaling. Numeric types consume one, two or four 16-bit words.
Word order reverses the sequence of 16-bit words; byte order changes bytes
within each word. Bit tables require the explicit `big` / `big` markers because
register endian transforms do not apply to bits.

The endpoint requires an explicit host and port, without credentials, query,
fragment or non-root path. Device IDs are 1–247, addresses 0–65535, and scalar
spans cannot cross the address-space boundary. There are at most 64 tags and
256 requested scalar words/bits. Scale is finite, nonzero and at most 1e9 in
absolute magnitude; offset is at most 1e12 in absolute magnitude. Request JSON is
bounded to 64 KiB and response JSON to 1 MiB. Duplicate keys, booleans in numeric
fields, nonfinite values and undeclared fields are rejected.

## Transport, clocks and quality

The client uses no retries or reconnect loop. One total network deadline of
1–10 seconds covers connecting and every allowlisted read; each read uses only
the remaining time. If the deadline or a transport failure interrupts the
snapshot, later tags remain unread and null. Successful earlier values remain
retained. Reads are sequential and the snapshot explicitly reports
`snapshot_atomic: false`.

Each sample retains raw register/bit words, its decoded unscaled value, scaled
value, read/decode outcome, function code and gateway start/completion clocks.
Protocol exceptions, short responses, declared sentinels, nonfinite decoding
and scaling overflow yield null usable values with explicit reasons. The
response distinguishes `completed`, `partial` and `no_usable_samples`; a
completed read is a transport/computation result.

Modbus TCP supplies **no native signal-quality or source/server timestamp**.
Therefore a valid read has `quality: unknown`, `status_code: null`,
`source_timestamp: null` and `server_timestamp: null`, with
`transport_status: read_complete`. Invalid reads have `quality: bad` and an
explicit transport/decode reason. `captured_at` and per-tag gateway timestamps
describe the client clock only. No timestamp is invented for the controller.

A device-specific status word may be read as another allowlisted scalar.
The parent OS can bind its explicitly sourced status rule to a measurement;
that interpretation is separate from successful TCP transport. The worker does
not interpret a status word automatically, infer calibration or label a numeric
read as good measurement quality. Raw and interpreted evidence remain distinct.

## Verified execution and boundaries

`tests/test_modbus_worker.py` uses the normally installed worker from `/tmp` and
actual local PyModbus TCP software servers. Literal register oracles exercise
all four read function codes, signed/multiword values, byte/word order, scaling,
bit reads, sentinels, nonfinite values, protocol exceptions, truncated responses,
source-clock/quality unknowns and the single total deadline. Server-side request
traces verify that only codes 1/2/3/4 are sent and no retry or write is issued.
The existing OPC UA integration tests still exercise their local asyncua server.

These local software checks do not establish any Engel, FANUC, Siemens, LinuxCNC,
Machinekit or other physical register mapping, signal calibration, credentials,
network route or plant connection. OEM controllers retain their process/motion
loops; this worker is a read-only OS data adapter. Serial Modbus RTU, GPIO, CAN,
robot motion and machine-write transports are not added by this implementation.
