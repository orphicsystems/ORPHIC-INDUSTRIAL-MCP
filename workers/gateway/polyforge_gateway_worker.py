"""Isolated read-only OPC UA / Modbus TCP worker; no writes are exposed."""
import argparse
import asyncio
from datetime import datetime, timezone
from importlib.metadata import version
import json
import math
import os
from pathlib import Path

MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON keys are not accepted')
        result[key] = value
    return result


def load_request(path):
    with path.open('rb') as handle:
        raw = handle.read(MAX_REQUEST_BYTES + 1)
    if len(raw) > MAX_REQUEST_BYTES:
        raise ValueError('Gateway worker request exceeds64KiB')
    value = json.loads(raw, object_pairs_hook=unique_object,
        parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    if not isinstance(value, dict):
        raise ValueError('Gateway request must be an object')
    return value


async def read(request):
    from asyncua import Client
    client = Client(request['endpoint'], timeout=request['timeout_s'])
    bindings = request.get('authentication', {})
    if bindings:
        # Only binding names travel in requests or retained evidence.
        await client.set_security_string(os.environ[bindings['security_env']])
        client.set_user(os.environ[bindings['username_env']])
        client.set_password(os.environ[bindings['password_env']])
    async with client:
        nodes = [client.get_node(node) for node in request['nodes'].values()]
        samples = await asyncio.gather(*(node.read_data_value() for node in nodes))
        output = {}
        source_samples = {}
        for key, sample in zip(request['nodes'], samples):
            value = sample.Value.Value
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('Only finite numeric signal values are supported')
            output[key] = value
            source_samples[key] = {'value': value, 'status_code': sample.StatusCode.value,
                'source_timestamp': sample.SourceTimestamp.isoformat() if sample.SourceTimestamp is not None else None,
                'server_timestamp': sample.ServerTimestamp.isoformat() if sample.ServerTimestamp is not None else None}
        return {'ok': True, 'captured_at': datetime.now(timezone.utc).isoformat(), 'values': output, 'samples': source_samples,
                'time_semantics': 'captured_at is client read completion; source/server timestamps retain their own clocks',
                'worker_revision': 'polyforge.opcua_read/0.1', 'asyncua_version': version('asyncua')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('request', type=Path)
    parser.add_argument('response', type=Path)
    args = parser.parse_args()
    try:
        request = load_request(args.request)
        protocol = request.get('protocol', 'opcua')
        if protocol == 'modbus_tcp':
            from polyforge_modbus_read import read_modbus, validate_request
            request = validate_request(request)
            action = read_modbus(request)
        elif protocol == 'opcua':
            action = read(request)
        else:
            raise ValueError('Only named read-only OPC UA and Modbus TCP protocols are available')
        result = asyncio.run(asyncio.wait_for(action, timeout=request['timeout_s'] + 2))
    except Exception as exc:
        # Exceptions can contain server/user/certificate details. Do not echo them.
        result = {'ok': False, 'error_type': type(exc).__name__, 'error': 'Read-only gateway connection, validation or numeric read failed'}
    raw = json.dumps(result, allow_nan=False)
    if len(raw.encode()) > MAX_RESPONSE_BYTES:
        raw = json.dumps({'ok': False, 'error_type': 'OutputBound', 'error': 'Gateway response exceeds1MiB'})
    args.response.write_text(raw)


if __name__ == '__main__':
    main()
