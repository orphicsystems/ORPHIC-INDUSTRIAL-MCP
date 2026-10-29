"""Fixed, bounded Modbus TCP reads. No writes, scanning or motion commands."""
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path
import struct
import time
from urllib.parse import urlsplit

REVISION = 'polyforge.modbus_tcp_read/0.1'
MAX_TAGS = 64
MAX_WORDS = 256
FORMATS = {'uint16': ('H', 1), 'int16': ('h', 1), 'uint32': ('I', 2),
    'int32': ('i', 2), 'float32': ('f', 2), 'float64': ('d', 4), 'bool': (None, 1)}
FUNCTIONS = {'coil': 1, 'discrete_input': 2, 'holding_register': 3, 'input_register': 4}
TAG_FIELDS = {'table', 'address', 'data_type', 'byte_order', 'word_order', 'scale', 'offset'}


def _number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(name + ' must be finite numeric data')
    try:
        value = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(name + ' must be representable finite numeric data') from exc
    if not math.isfinite(value) or not low <= value <= high:
        raise ValueError(name + ' exceeds its bounded domain')
    return value


def _integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(name + ' requires a bounded integer')
    return value


def validate_request(data):
    """Return a complete numeric contract before creating a network client."""
    if not isinstance(data, dict) or set(data) != {'protocol', 'endpoint', 'timeout_s', 'device_id', 'registers'}:
        raise ValueError('Modbus request requires exactly protocol, endpoint, timeout_s, device_id and registers')
    if data['protocol'] != 'modbus_tcp':
        raise ValueError('This worker accepts only the Modbus TCP read protocol')
    endpoint = data['endpoint']
    if not isinstance(endpoint, str) or len(endpoint) > 1024 or any(ord(c) < 33 for c in endpoint):
        raise ValueError('Modbus endpoint must be a bounded host/port URI')
    try:
        parsed = urlsplit(endpoint)
        port = parsed.port
    except ValueError as exc:
        raise ValueError('Malformed Modbus endpoint') from exc
    if (parsed.scheme != 'modbus.tcp' or not parsed.hostname or port is None or not 1 <= port <= 65535
            or parsed.path not in ('', '/') or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or '%' in parsed.hostname or len(parsed.hostname) > 253):
        raise ValueError('Modbus endpoint requires explicit modbus.tcp host/port without credentials, path, query or fragment')
    timeout = _number(data['timeout_s'], 'timeout_s', 1, 10)
    device = _integer(data['device_id'], 'device_id', 1, 247)
    registers = data['registers']
    if not isinstance(registers, dict) or not 1 <= len(registers) <= MAX_TAGS:
        raise ValueError('Modbus register allowlist requires 1–64 tags')
    result = {}; total = 0
    for key, tag in registers.items():
        if (not isinstance(key, str) or not key.strip() or len(key) > 128
                or any(ord(c) < 32 for c in key)):
            raise ValueError('Modbus tags require bounded nonblank names')
        if not isinstance(tag, dict) or set(tag) - TAG_FIELDS - {'invalid_raw_values'} or not TAG_FIELDS <= set(tag):
            raise ValueError('Each Modbus tag requires exactly its declared numeric read/decode fields')
        table = tag['table']; dtype = tag['data_type']
        if not isinstance(table, str) or table not in FUNCTIONS or not isinstance(dtype, str) or dtype not in FORMATS:
            raise ValueError('Only read-only bit/register tables and fixed scalar types are supported')
        if (table in {'coil', 'discrete_input'}) != (dtype == 'bool'):
            raise ValueError('Bit tables require bool data_type; numeric tables require a register scalar type')
        address = _integer(tag['address'], 'register address', 0, 65535)
        count = FORMATS[dtype][1]
        if address + count > 65536:
            raise ValueError('Modbus scalar spans outside the register address space')
        total += count
        for field in ('byte_order', 'word_order'):
            if not isinstance(tag[field], str) or tag[field] not in {'big', 'little'}:
                raise ValueError(field + ' must explicitly be big or little')
        if dtype == 'bool' and (tag['byte_order'] != 'big' or tag['word_order'] != 'big'):
            raise ValueError('Bit tables use big/big markers; register endian changes do not apply to bits')
        scale = _number(tag['scale'], 'scale', -1e9, 1e9)
        if scale == 0:
            raise ValueError('Read scaling cannot replace the source with a zero-scale constant')
        offset = _number(tag['offset'], 'offset', -1e12, 1e12)
        invalid = tag.get('invalid_raw_values', [])
        if not isinstance(invalid, list) or len(invalid) > 8:
            raise ValueError('invalid_raw_values supports at most eight decoded numeric sentinels')
        invalid = [_number(v, 'invalid_raw_values', -1.7976931348623157e308, 1.7976931348623157e308) for v in invalid]
        if dtype == 'bool' and any(v not in (0, 1) for v in invalid):
            raise ValueError('Bit sentinels must be decoded numeric 0 or 1')
        result[key] = {'table': table, 'address': address, 'data_type': dtype, 'byte_order': tag['byte_order'],
            'word_order': tag['word_order'], 'scale': scale, 'offset': offset, 'invalid_raw_values': invalid}
    if total > MAX_WORDS:
        raise ValueError('Modbus allowlist exceeds256 requested scalar words/bits')
    return {'protocol': 'modbus_tcp', 'endpoint': endpoint, 'timeout_s': timeout, 'device_id': device, 'registers': result}


def decode(tag, raw):
    """Decode explicit raw words/bits, retaining all failures as null results."""
    dtype = tag['data_type']; count = FORMATS[dtype][1]
    if not isinstance(raw, list) or len(raw) != count:
        return None, None, 'incomplete_or_excess_scalar_response'
    if dtype == 'bool':
        if not isinstance(raw[0], bool):
            return None, None, 'invalid_bit_response'
        decoded = float(raw[0])
    else:
        if any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 65535 for v in raw):
            return None, None, 'invalid_register_response'
        words = raw[::-1] if tag['word_order'] == 'little' else raw
        binary = b''.join(word.to_bytes(2, tag['byte_order']) for word in words)
        decoded = struct.unpack('>' + FORMATS[dtype][0], binary)[0]
        if not math.isfinite(decoded):
            return None, None, 'nonfinite_decoded_value'
    if decoded in tag['invalid_raw_values']:
        return None, decoded, 'declared_invalid_raw_value'
    try:
        scaled = decoded * tag['scale'] + tag['offset']
    except OverflowError:
        return None, decoded, 'nonfinite_scaled_value'
    if not math.isfinite(scaled):
        return None, decoded, 'nonfinite_scaled_value'
    return float(scaled), decoded, None


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def identity():
    root = Path(__file__).parent
    names = ['polyforge_gateway_worker.py', 'polyforge_modbus_read.py']
    content = b''.join(name.encode() + b'\0' + (root/name).read_bytes() for name in names)
    return {'worker_revision': REVISION, 'worker_code_sha256': sha256(content).hexdigest(),
        'pymodbus_version': version('pymodbus')}


def _sample(tag, *, reason=None, read_start=None, read_end=None, raw=None, decoded=None, value=None,
        exception_code=None, response_function_code=None):
    return {'value': value, 'raw_decoded_value': decoded,
        'raw_registers': raw if tag['data_type'] != 'bool' else None,
        'raw_bits': raw if tag['data_type'] == 'bool' else None,
        'quality': 'bad' if reason else 'unknown', 'status_code': None,
        'transport_status': reason or 'read_complete',
        'quality_semantics': 'Modbus TCP supplies no native measurement-quality metadata; a completed read is not device quality.',
        'source_timestamp': None, 'server_timestamp': None,
        'gateway_read_started_at': read_start, 'gateway_read_completed_at': read_end,
        'table': tag['table'], 'address': tag['address'], 'word_count': FORMATS[tag['data_type']][1],
        'data_type': tag['data_type'], 'function_code': FUNCTIONS[tag['table']],
        'exception_code': exception_code, 'response_function_code': response_function_code}


async def read_modbus(data):
    """Read exactly the allowlisted scalars under one total time budget."""
    request = validate_request(data)
    from pymodbus.client import AsyncModbusTcpClient
    endpoint = urlsplit(request['endpoint']); timeout = request['timeout_s']
    deadline = time.monotonic() + timeout
    client = AsyncModbusTcpClient(endpoint.hostname, port=endpoint.port, timeout=timeout,
        retries=0, reconnect_delay=0)
    values = {}; samples = {}; used_functions = []; interrupted = None
    try:
        connected = await asyncio.wait_for(client.connect(), timeout=max(.001, deadline-time.monotonic()))
        if not connected:
            raise ConnectionError('Modbus TCP connection failed')
        methods = {'holding_register': client.read_holding_registers, 'input_register': client.read_input_registers,
            'coil': client.read_coils, 'discrete_input': client.read_discrete_inputs}
        for key, tag in request['registers'].items():
            if interrupted is not None:
                values[key] = None; samples[key] = _sample(tag, reason=interrupted)
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                interrupted = 'read_deadline_exceeded'
                values[key] = None; samples[key] = _sample(tag, reason=interrupted)
                continue
            start = _stamp();count = FORMATS[tag['data_type']][1]
            try:
                used_functions.append(FUNCTIONS[tag['table']])
                response = await asyncio.wait_for(methods[tag['table']](tag['address'], count=count,
                    device_id=request['device_id']), timeout=remaining)
                end = _stamp()
                if response.isError():
                    code = getattr(response, 'exception_code', None)
                    function = getattr(response, 'function_code', None)
                    samples[key] = _sample(tag, reason='protocol_exception', read_start=start, read_end=end,
                        exception_code=code if isinstance(code, int) else None,
                        response_function_code=function if isinstance(function, int) else None)
                    values[key] = None
                    continue
                if tag['data_type'] == 'bool':
                    bits = getattr(response, 'bits', None)
                    raw = bits[:count] if isinstance(bits, list) else None
                else:
                    raw = getattr(response, 'registers', None)
                value, decoded, reason = decode(tag, raw)
                samples[key] = _sample(tag, reason=reason, read_start=start, read_end=end, raw=raw, decoded=decoded, value=value)
                values[key] = value
            except (TimeoutError, asyncio.TimeoutError):
                interrupted = 'read_deadline_exceeded';values[key] = None
                samples[key] = _sample(tag, reason=interrupted, read_start=start, read_end=_stamp())
            except Exception:
                # Do not retain network endpoints, stack traces or vendor exception strings.
                # PyModbus can convert wait_for cancellation into ModbusIOException.
                # The shared monotonic deadline still determines whether time expired.
                interrupted = 'read_deadline_exceeded' if time.monotonic() >= deadline else 'transport_error'
                values[key] = None
                samples[key] = _sample(tag, reason=interrupted, read_start=start, read_end=_stamp())
    finally:
        client.close()
    completed = sum(sample['transport_status'] == 'read_complete' for sample in samples.values())
    return {'ok': True, 'protocol': 'modbus_tcp', 'captured_at': _stamp(),
        'status': 'completed' if completed == len(samples) else 'partial' if completed else 'no_usable_samples',
        'values': values, 'samples': samples, 'device_id': request['device_id'],
        'time_semantics': 'captured_at and per-tag gateway times are client read clocks; Modbus source/server timestamps remain unknown.',
        'clock_basis': 'gateway_read_completion', 'snapshot_atomic': False, 'native_quality_available': False,
        'requested_tag_order': list(request['registers']), 'function_codes_sent': used_functions,
        'register_map_sha256': sha256(json.dumps(request['registers'], sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest(),
        'machine_write_enabled': False, **identity()}
