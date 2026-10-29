"""Offline read-only transport queue and idempotent ledger gateway replay.

The local outbox is transport bookkeeping, never an evidence authority. Central
packet intake, gateway cycles, and their acknowledgement share the existing
ledger's SQLite transaction and immutable source lineage. No equipment or
network transport is implemented here.
"""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import time
import uuid

from .gateway import MAX_EXPORT_BYTES, MAX_ROWS, MAX_SIGNALS, REVISION as GATEWAY_REVISION, _stamp
from .ledger import canonical
from .materials import require_use


KINDS = frozenset({'edge_packet'})
OPERATIONS = frozenset({'retain_edge_packet', 'replay_edge_packet'})
OPS = OPERATIONS
REVISION = 'polyforge.edge_buffer/0.1'
PACKET_SCHEMA = 'polyforge.edge_gateway_packet/0.1'
MAX_FUTURE_S = 300
MAX_CAPTURE_AGE_S = 366*86400
MAX_OUTBOX_MESSAGES = 4096
MAX_OUTBOX_BYTES = 64*1024*1024
_HASH = re.compile(r'^[a-f0-9]{64}$')
_META = {'source_timestamp', 'server_timestamp', 'status_code', 'quality', 'calibration_status'}
_FORBIDDEN = {'password', 'username', 'token', 'secret', 'private_key', 'security_string',
              'authorization', 'credentials', 'endpoint', 'write', 'writes', 'write_parameters',
              'set_parameter', 'apply_machine_change'}


def _now():
    return datetime.now(timezone.utc)


def _text(value, name, maximum=200):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise ValueError(name+' must be bounded nonblank text')
    return value


def _hash(value, name):
    if not isinstance(value, str) or not _HASH.fullmatch(value):
        raise ValueError(name+' must be a lowercase SHA-256')
    return value


def _object(value, name, fields):
    if not isinstance(value, dict) or set(value)-set(fields):
        raise ValueError('Unsupported '+name+' fields or invalid object')
    return value


def _integer(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(name+' must be a bounded integer')
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON packet key')
        result[key] = value
    return result


def _reject_sensitive(value, depth=0):
    if depth > 8:
        raise ValueError('Edge packet exceeds its nesting bound')
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or key.lower() in _FORBIDDEN:
                raise ValueError('Credentials, endpoints and machine writes are not edge packet fields')
            _reject_sensitive(item, depth+1)
    elif isinstance(value, list):
        for item in value:
            _reject_sensitive(item, depth+1)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            finite = math.isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ValueError('Edge numeric values must fit finite supported numbers')


def _decode(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_EXPORT_BYTES:
        raise ValueError('Raw edge packet must contain 1..1048576 bytes')
    try:
        packet = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_pairs,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite edge packet JSON')))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('Malformed edge packet JSON') from exc
    _reject_sensitive(packet)
    fields = {'schema', 'session_id', 'interface_id', 'interface_hash', 'captured_at', 'rows'}
    _object(packet, 'edge packet', fields)
    if set(packet) != fields or packet['schema'] != PACKET_SCHEMA:
        raise ValueError('Exact normalized edge packet schema and acquisition binding required')
    _text(packet['session_id'], 'session_id')
    _text(packet['interface_id'], 'interface_id')
    _hash(packet['interface_hash'], 'interface_hash')
    captured = _stamp(packet['captured_at'], 'captured_at')
    age = (_now()-captured).total_seconds()
    if age < -MAX_FUTURE_S or age > MAX_CAPTURE_AGE_S:
        raise ValueError('Packet capture is future-dated or outside the one-year transport horizon')
    rows = packet['rows']
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError('Edge packet requires 1..1000 cycle rows')
    for row in rows:
        if not isinstance(row, dict) or len(row) > MAX_SIGNALS+5:
            raise ValueError('Edge row exceeds the bounded gateway signal shape')
        for key in row:
            _text(key, 'Row key', 128)
        row_capture = _stamp(row.get('captured_at', packet['captured_at']), 'row captured_at')
        row_age = (_now()-row_capture).total_seconds()
        if (row_capture-captured).total_seconds() > MAX_FUTURE_S or row_age < -MAX_FUTURE_S or row_age > MAX_CAPTURE_AGE_S:
            raise ValueError('Row capture is outside the packet time bounds')
        metadata = row.get('signal_metadata', {})
        if not isinstance(metadata, dict) or len(metadata) > MAX_SIGNALS:
            raise ValueError('signal_metadata must be a bounded mapping')
        for key, sample in metadata.items():
            _text(key, 'Signal metadata key', 128)
            _object(sample, 'signal metadata', _META)
            for field in ('source_timestamp', 'server_timestamp'):
                if sample.get(field) is not None:
                    _stamp(sample[field], field)
            if sample.get('status_code') is not None:
                _integer(sample['status_code'], 'status_code', 0, 2**32-1)
            if 'quality' in sample and (not isinstance(sample['quality'], str) or sample['quality'] not in {'good', 'bad', 'uncertain', 'unknown'}):
                raise ValueError('Unsupported source quality declaration')
            if 'calibration_status' in sample and (not isinstance(sample['calibration_status'], str) or sample['calibration_status'] not in {'documented', 'unverified', 'not_applicable'}):
                raise ValueError('Unsupported source calibration declaration')
    return packet


def _identity(raw, message_id, session_id, expected_interface_hash):
    _text(message_id, 'message_id', 128)
    _text(session_id, 'session_id')
    _hash(expected_interface_hash, 'expected_interface_hash')
    packet = _decode(raw)
    if packet['session_id'] != session_id or packet['interface_hash'] != expected_interface_hash:
        raise ValueError('Packet session/interface binding does not match the declared intake')
    return packet, hashlib.sha256(raw).hexdigest()


class EdgeOutbox:
    """Durable bounded SQLite queue that works without a central service.

    A forward adapter is an injected callable receiving a message including raw
    bytes. It returns the central replay response. This class opens no network
    connections and cannot read or write a PLC.
    """
    def __init__(self, path, max_messages=MAX_OUTBOX_MESSAGES, max_bytes=MAX_OUTBOX_BYTES):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.max_messages = _integer(max_messages, 'max_messages', 1, MAX_OUTBOX_MESSAGES)
        self.max_bytes = _integer(max_bytes, 'max_bytes', 1, MAX_OUTBOX_BYTES)
        with self._db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS edge_outbox (
                message_id TEXT PRIMARY KEY, packet_sha256 TEXT NOT NULL,
                session_id TEXT NOT NULL, interface_hash TEXT NOT NULL, raw BLOB NOT NULL,
                canonical_packet BLOB NOT NULL, queued_at TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('pending','inflight','acknowledged')),
                attempts INTEGER NOT NULL DEFAULT 0, last_attempt_at TEXT, last_error TEXT,
                lease_token TEXT, lease_until REAL, acknowledgement TEXT)''')

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _message(row):
        result = dict(row)
        result['raw_bytes'] = bytes(result.pop('raw'))
        result['canonical_bytes'] = bytes(result.pop('canonical_packet'))
        if hashlib.sha256(result['raw_bytes']).hexdigest() != result['packet_sha256']:
            raise ValueError('Offline packet digest mismatch; corrupt bytes cannot be forwarded')
        try:
            original = json.loads(result['raw_bytes'].decode('utf-8-sig'), object_pairs_hook=_pairs)
            expected_canonical = canonical(original).encode()
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ValueError('Corrupt offline canonical packet') from exc
        if result['canonical_bytes'] != expected_canonical:
            raise ValueError('Offline canonical packet no longer matches original bytes')
        result['acknowledgement'] = json.loads(result['acknowledgement']) if result['acknowledgement'] else None
        return result

    def enqueue(self, raw_bytes, message_id, session_id, expected_interface_hash):
        # An existing ID is checked before semantic revalidation, so changed or
        # malformed replacement bytes can never overwrite a durable message.
        _text(message_id, 'message_id', 128)
        if not isinstance(raw_bytes, bytes) or not 1 <= len(raw_bytes) <= MAX_EXPORT_BYTES:
            raise ValueError('Raw edge packet must contain 1..1048576 bytes')
        sha = hashlib.sha256(raw_bytes).hexdigest()
        with self._db() as db:
            prior = db.execute('SELECT * FROM edge_outbox WHERE message_id=?', (message_id,)).fetchone()
            if prior:
                if (prior['packet_sha256'], prior['session_id'], prior['interface_hash']) != (sha, session_id, expected_interface_hash):
                    raise ValueError('Message ID conflicts with retained packet bytes or acquisition binding')
                return self._message(prior)
            packet, sha = _identity(raw_bytes, message_id, session_id, expected_interface_hash)
            encoded = canonical(packet).encode()
            size = db.execute('SELECT count(*),coalesce(sum(length(raw)+length(canonical_packet)),0) FROM edge_outbox').fetchone()
            if size[0] >= self.max_messages or size[1]+len(raw_bytes)+len(encoded) > self.max_bytes:
                raise ValueError('Offline outbox capacity reached; no packet was evicted')
            db.execute('''INSERT INTO edge_outbox(message_id,packet_sha256,session_id,interface_hash,raw,
                canonical_packet,queued_at,state) VALUES(?,?,?,?,?,?,?,'pending')''',
                (message_id, sha, session_id, expected_interface_hash, raw_bytes, encoded, _now().isoformat()))
            return self._message(db.execute('SELECT * FROM edge_outbox WHERE message_id=?', (message_id,)).fetchone())

    def enqueue_artifact(self, artifacts, artifact_id, message_id, session_id, expected_interface_hash, purpose='research'):
        source = require_use(artifacts.ledger, [artifact_id], _text(purpose, 'purpose', 100))[0]
        if source['kind'] != 'evidence_artifact' or not 1 <= source['payload'].get('size_bytes', 0) <= MAX_EXPORT_BYTES:
            raise ValueError('Edge source artifact must contain 1..1048576 bytes')
        return self.enqueue(artifacts.read(artifact_id), message_id, session_id, expected_interface_hash)

    def get(self, message_id):
        _text(message_id, 'message_id', 128)
        with self._db() as db:
            row = db.execute('SELECT * FROM edge_outbox WHERE message_id=?', (message_id,)).fetchone()
            if not row:
                raise ValueError('Unknown offline message')
            return self._message(row)

    def pending(self):
        with self._db() as db:
            return [self._message(row) for row in db.execute("SELECT * FROM edge_outbox WHERE state!='acknowledged' ORDER BY queued_at,message_id")]

    def forward_one(self, adapter, lease_seconds=60):
        if not callable(adapter):
            raise ValueError('Forwarding requires an explicit transport adapter callable')
        _integer(lease_seconds, 'lease_seconds', 1, 600)
        token = uuid.uuid4().hex
        with self._db() as db:
            row = db.execute("""SELECT * FROM edge_outbox WHERE state='pending' OR
                (state='inflight' AND lease_until<=?) ORDER BY queued_at,message_id LIMIT 1""", (time.time(),)).fetchone()
            if not row:
                return {'status': 'idle'}
            key = row['message_id']
            db.execute("""UPDATE edge_outbox SET state='inflight',attempts=attempts+1,last_attempt_at=?,
                lease_token=?,lease_until=?,last_error=NULL WHERE message_id=?""",
                (_now().isoformat(), token, time.time()+lease_seconds, key))
            message = self._message(db.execute('SELECT * FROM edge_outbox WHERE message_id=?', (key,)).fetchone())
        try:
            response = adapter(message)
            if not isinstance(response, dict) or not isinstance(response.get('result'), dict) or not isinstance(response.get('record'), dict):
                raise ValueError('Forward adapter returned no central acknowledgement')
            result, record = response['result'], response['record']
            if (record.get('kind') != 'edge_packet_ack' or result.get('status') != 'acknowledged'
                    or result.get('message_id') != key or result.get('packet_sha256') != message['packet_sha256']
                    or result.get('session_id') != message['session_id'] or result.get('interface_hash') != message['interface_hash']):
                raise ValueError('Central acknowledgement does not match the queued packet identity')
            ack = {'receipt_id': _text(record.get('id'), 'Central receipt ID'),
                   **{name: result[name] for name in ('status', 'message_id', 'packet_sha256', 'session_id', 'interface_hash')},
                   'acknowledged_at': _now().isoformat()}
            with self._db() as db:
                existing = db.execute('SELECT acknowledgement FROM edge_outbox WHERE message_id=?', (key,)).fetchone()
                if existing['acknowledgement'] and json.loads(existing['acknowledgement'])['receipt_id'] != ack['receipt_id']:
                    raise ValueError('Conflicting central acknowledgement for the same packet')
                # A matching durable central acknowledgement wins even if an
                # earlier lease expired while the transport was in flight.
                db.execute("""UPDATE edge_outbox SET state='acknowledged',acknowledgement=?,
                    lease_token=NULL,lease_until=NULL,last_error=NULL WHERE message_id=?""", (canonical(ack), key))
            return {'status': 'acknowledged', 'message_id': key, 'acknowledgement': ack}
        except Exception as exc:
            # Adapter exceptions may contain URLs or credentials. Preserve the
            # failure type and retry state without copying arbitrary messages.
            error = 'Forward adapter failed: '+type(exc).__name__[:80]
            with self._db() as db:
                db.execute("""UPDATE edge_outbox SET state='pending',lease_token=NULL,lease_until=NULL,
                    last_error=? WHERE message_id=? AND state='inflight' AND lease_token=?""", (error, key, token))
            return {'status': 'retry_pending', 'message_id': key, 'error': error}


class EdgeBuffer:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts
        self.gateway = service.gateway
        with self.ledger.connect() as db:
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS edge_packet_message_key
                ON records(json_extract(payload,'$.message_id')) WHERE kind='edge_packet'""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS edge_packet_ack_key
                ON records(json_extract(payload,'$.message_id')) WHERE kind='edge_packet_ack'""")

    def _ref(self, key, kind):
        record = self.ledger.get(_text(key, kind+' ID'))
        if record['kind'] != kind:
            raise ValueError('Edge reference must be '+kind)
        return record

    def _find(self, kind, message_id):
        with self.ledger.connect() as db:
            row = db.execute("SELECT * FROM records WHERE kind=? AND json_extract(payload,'$.message_id')=?", (kind, message_id)).fetchone()
        return self.ledger.decode(row) if row else None

    def _binding(self, session_id, expected_hash, purpose, source_ids):
        session = self._ref(session_id, 'acquisition_session')
        interface = self._ref(session['payload']['interface_id'], 'interface_capability')
        require_use(self.ledger, list(dict.fromkeys([session['id'], interface['id'], *source_ids])), purpose)
        if interface['hash'] != _hash(expected_hash, 'expected_interface_hash'):
            raise ValueError('Acquisition interface revision/hash does not match the packet')
        config = interface['payload']
        if config.get('protocol') not in {'opcua', 'euromap63_file', 'modbus_tcp'} or config.get('mode') != 'read_only' or config.get('writes_enabled') is not False:
            raise ValueError('Only existing read-only OPC UA/Modbus/file-export capabilities can receive packets')
        if {'captured_at', 'signal_metadata'} & (set(config['cycle_fields'].values()) | set(config['source_mappings'])):
            raise ValueError('Gateway fields collide with reserved edge metadata names')
        return session, interface

    def _prepare(self, packet, session, interface):
        config, rows, details = interface['payload'], [], []
        start = _stamp(session['payload']['started_at'], 'session started_at')
        if (_stamp(packet['captured_at'], 'captured_at')-start).total_seconds() < -MAX_FUTURE_S:
            raise ValueError('Packet capture predates its exact acquisition session')
        fields = set(config['cycle_fields'].values())
        mappings = config['source_mappings']
        for index, row in enumerate(packet['rows']):
            if set(row)-fields-set(mappings)-{'captured_at', 'signal_metadata'}:
                raise ValueError('Packet row contains unconfigured gateway fields')
            row_capture = row.get('captured_at', packet['captured_at'])
            capture = _stamp(row_capture, 'row captured_at')
            flat = {key: deepcopy(row.get(key)) for key in fields}
            began = _stamp(flat.get(config['cycle_fields']['started_at']), 'Cycle started_at')
            began_age = (_now()-began).total_seconds()
            if (began-capture).total_seconds() > MAX_FUTURE_S or (began-start).total_seconds() < -MAX_FUTURE_S or began_age < -MAX_FUTURE_S or began_age > MAX_CAPTURE_AGE_S:
                raise ValueError('Cycle time does not match the captured acquisition session')
            metadata = row.get('signal_metadata', {})
            if set(metadata)-set(mappings):
                raise ValueError('Signal metadata contains an unconfigured source')
            for source, signal_id in mappings.items():
                signal_record = self._ref(signal_id, 'signal_definition')
                signal = signal_record['payload']
                sample = metadata.get(source, {})
                raw = row.get(source)
                if raw is not None and (isinstance(raw, bool) or not isinstance(raw, (int, float)) or not math.isfinite(raw)):
                    raise ValueError('Normalized gateway signal values must be finite numbers or null')
                code = sample.get('status_code')
                quality = sample.get('quality')
                if quality is None:
                    quality = ('good' if code >> 30 == 0 else 'uncertain' if code >> 30 == 1 else 'bad') if code is not None else 'unknown'
                calibration = sample.get('calibration_status', signal['calibration_status'])
                reasons = []
                if raw is None:
                    reasons.append('missing_value')
                if quality != 'good' or code is not None and code >> 30 != 0:
                    reasons.append('source_quality_not_good')
                timestamp = sample.get('source_timestamp')
                age = (capture-_stamp(timestamp, 'source_timestamp')).total_seconds() if timestamp else None
                if age is None:
                    reasons.append('source_timestamp_unknown')
                elif age < 0.:
                    reasons.append('source_timestamp_future')
                elif age > session['payload']['freshness_timeout_s']:
                    reasons.append('stale_source_sample')
                if calibration == 'documented' and signal['calibration_status'] != 'documented':
                    reasons.append('unsupported_calibration_promotion')
                if signal['semantics'] == 'measured' and (calibration != 'documented' or signal['calibration_status'] != 'documented'):
                    reasons.append('measured_calibration_unverified')
                if signal['semantics'] in {'setpoint', 'derived'}:
                    reasons.append('not_a_direct_or_machine_reported_actual')
                accepted = not reasons
                if accepted:
                    flat[source] = raw
                details.append({'row_index': index, 'signal_key': source, 'signal_id': signal_id,
                    'signal_hash': signal_record['hash'], 'semantics': signal['semantics'],
                    'calibration_status': calibration, 'configured_calibration_status': signal['calibration_status'],
                    'calibration_ref': signal.get('calibration_ref'),
                    'source_timestamp': timestamp, 'server_timestamp': sample.get('server_timestamp'),
                    'status_code': code, 'source_quality': quality, 'row_captured_at': row_capture,
                    'numeric_actual_retained': accepted, 'effective_quality': 'good' if accepted else 'unknown',
                    'unknown_reasons': reasons})
            # Reuse existing cycle/quantity validation before retaining a packet.
            self.gateway._cycle_data(flat, session, interface)
            rows.append(flat)
        keys = [row[config['cycle_fields']['cycle_number']] for row in rows]
        if len(set(keys)) != len(keys):
            raise ValueError('Duplicate cycle numbers within an edge packet')
        return rows, details

    def record(self, kind, data, parents=None):
        if kind not in KINDS or parents not in (None, []):
            raise ValueError('Edge records require their original packet artifact and owned lineage')
        return self.retain(data)['record']

    def retain(self, data):
        _object(data, 'edge retention', {'session_id', 'artifact_id', 'message_id', 'expected_interface_hash', 'purpose'})
        purpose = _text(data.get('purpose', 'research'), 'purpose', 100)
        message = _text(data.get('message_id'), 'message_id', 128)
        source = self._ref(data.get('artifact_id'), 'evidence_artifact')
        with self.ledger.transaction():
            session, interface = self._binding(data.get('session_id'), data.get('expected_interface_hash'), purpose, [source['id']])
            if source['payload']['nature'] != session['payload']['nature']:
                raise ValueError('Packet artifact nature must match its acquisition session')
            if not 1 <= source['payload'].get('size_bytes', 0) <= MAX_EXPORT_BYTES:
                raise ValueError('Edge source artifact must contain 1..1048576 bytes')
            # Rights precede every read, parse, and duplicate-message lookup.
            raw = self.artifacts.read(source['id'])
            sha = hashlib.sha256(raw).hexdigest()
            previous = self._find('edge_packet', message)
            if previous:
                if (previous['payload']['packet_sha256'], previous['payload']['session_id'], previous['payload']['interface_hash']) != (sha, session['id'], interface['hash']):
                    raise ValueError('Message ID conflicts with an already retained edge packet')
                require_use(self.ledger, [previous['id']], purpose)
                return {'result': previous['payload'], 'record': previous, 'idempotent': True}
            packet, sha = _identity(raw, message, session['id'], interface['hash'])
            if packet['interface_id'] != interface['id']:
                raise ValueError('Packet interface does not belong to its exact session')
            rows, details = self._prepare(packet, session, interface)
            parents = [source['id'], session['id'], interface['id']]
            meta = {'nature': session['payload']['nature'], 'capture_channel': 'transformation',
                    'permitted_uses': [purpose], 'acquired_at': packet['captured_at']}
            normalized = self.artifacts.put(canonical({'rows': rows}).encode(), 'edge-normalized-gateway-export.json', 'application/json', parents, meta)
            quality = self.artifacts.put(canonical({'schema': 'polyforge.edge_signal_quality/0.1', 'signals': details}).encode(),
                'edge-source-quality.json', 'application/json', parents, meta)
            payload = {'schema': 'polyforge.edge_packet/0.1', 'revision': REVISION, 'status': 'retained',
                'message_id': message, 'packet_sha256': sha, 'source_artifact_id': source['id'],
                'normalized_artifact_id': normalized['id'], 'normalized_sha256': normalized['payload']['sha256'],
                'quality_artifact_id': quality['id'], 'session_id': session['id'], 'session_hash': session['hash'],
                'interface_id': interface['id'], 'interface_hash': interface['hash'], 'captured_at': packet['captured_at'],
                'received_at': _now().isoformat(), 'cycle_count': len(rows),
                'unknown_signal_count': sum(not item['numeric_actual_retained'] for item in details),
                'accepted_signal_count': sum(item['numeric_actual_retained'] for item in details),
                'nature': session['payload']['nature'], 'purpose': purpose, 'gateway_revision': GATEWAY_REVISION,
                'normalizer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'writes_enabled': False, 'machine_write_enabled': False, 'physical_authenticity_established': False,
                'qualification': session['payload']['qualification']}
            record = self.ledger.append('edge_packet', payload, parents+[normalized['id'], quality['id']])
            return {'result': record['payload'], 'record': record, 'idempotent': False}

    def replay(self, data):
        _object(data, 'edge replay', {'packet_id', 'purpose'})
        purpose = _text(data.get('purpose', 'research'), 'purpose', 100)
        packet = self._ref(data.get('packet_id'), 'edge_packet')
        require_use(self.ledger, [packet['id']], purpose)
        error = None
        try:
            with self.ledger.transaction():
                payload = packet['payload']
                session, interface = self._binding(payload['session_id'], payload['interface_hash'], purpose, [packet['id']])
                if session['hash'] != payload['session_hash'] or interface['id'] != payload['interface_id']:
                    raise ValueError('Frozen packet acquisition binding changed')
                raw = self.artifacts.read(payload['source_artifact_id'])
                if hashlib.sha256(raw).hexdigest() != payload['packet_sha256']:
                    raise ValueError('Original edge packet bytes changed')
                prior = self._find('edge_packet_ack', payload['message_id'])
                if prior:
                    if prior['payload']['packet_id'] != packet['id']:
                        raise ValueError('Central message acknowledgement conflicts with packet identity')
                    return {'result': prior['payload'], 'record': prior, 'idempotent': True}
                # A new replay may not reopen an acquisition explicitly closed
                # by its owner. Already committed acknowledgements remain valid.
                self.gateway._session({'session_id': session['id']})
                _decode(raw)  # Recheck future/maximum offline age at delivery.
                if _stamp(payload['captured_at'], 'captured_at') > _now():
                    raise ValueError('Future source capture cannot be replayed as a current acquisition')
                normalized = self.artifacts.read(payload['normalized_artifact_id'])
                if hashlib.sha256(normalized).hexdigest() != payload['normalized_sha256']:
                    raise ValueError('Normalized gateway packet bytes changed')
                rows = self.gateway._parse(normalized, 'json')
                # Link gateway cycles to the frozen packet and its masking
                # decisions, while retaining the exact normalized bytes.
                artifact = self.artifacts.put(normalized, 'edge-replayed-gateway-export.json', 'application/json',
                    [packet['id'], payload['normalized_artifact_id'], payload['quality_artifact_id']],
                    {'nature': session['payload']['nature'], 'capture_channel': 'transformation',
                     'permitted_uses': [purpose], 'acquired_at': payload['captured_at'],
                     'normalizer_sha256': payload['normalizer_sha256']})
                # The gateway source-clock hook is required: replay time must
                # never replace original acquisition time or refresh old data.
                imported = self.gateway._import(rows, session, interface, artifact, captured_at=payload['captured_at'])
                result = imported['record']['payload']
                age = (_now()-_stamp(payload['captured_at'], 'captured_at')).total_seconds()
                acknowledgement = {'schema': 'polyforge.edge_packet_ack/0.1', 'revision': REVISION,
                    'status': 'acknowledged', 'message_id': payload['message_id'], 'packet_id': packet['id'],
                    'packet_sha256': payload['packet_sha256'], 'session_id': session['id'],
                    'interface_id': interface['id'], 'interface_hash': interface['hash'],
                    'gateway_import_id': imported['record']['id'], 'cycle_ids': result['cycle_ids'],
                    'replayed_artifact_id': artifact['id'],
                    'cycle_count': result['cycle_count'], 'source_captured_at': payload['captured_at'],
                    'acknowledged_at': _now().isoformat(), 'capture_is_current': 0 <= age <= session['payload']['freshness_timeout_s'],
                    'unknown_signal_count': payload['unknown_signal_count'], 'nature': session['payload']['nature'],
                    'writes_enabled': False, 'machine_write_enabled': False, 'physical_authenticity_established': False}
                record = self.ledger.append('edge_packet_ack', acknowledgement, [packet['id'], imported['record']['id']])
                return {'result': record['payload'], 'record': record, 'idempotent': False}
        except Exception as exc:
            error = exc
        # The import transaction rolled back before a failure event is appended.
        # No partial cycles can survive an acknowledgement failure.
        with self.ledger.transaction():
            require_use(self.ledger, [packet['id']], purpose)
            failure = self.ledger.append('edge_packet_failure', {'schema': 'polyforge.edge_packet_failure/0.1',
                'revision': REVISION, 'status': 'failed', 'packet_id': packet['id'],
                'message_id': packet['payload']['message_id'], 'error_type': type(error).__name__,
                'error': str(error)[:500], 'attempted_at': _now().isoformat(), 'writes_enabled': False,
                'machine_write_enabled': False, 'nature': packet['payload']['nature']}, [packet['id']])
        raised = ValueError('Edge replay failed; retained failure '+failure['id']+': '+str(error)[:500])
        raised.result_record_id = failure['id']
        raise raised from error

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Only retain/replay read-only edge operations are available; machine writes are unavailable')
        return self.retain(deepcopy(data)) if operation == 'retain_edge_packet' else self.replay(deepcopy(data))

    def state(self):
        return {'schema': 'polyforge.edge_buffer_workspace/0.1', 'packets': self.ledger.list('edge_packet'),
            'acknowledgements': self.ledger.list('edge_packet_ack'), 'failures': self.ledger.list('edge_packet_failure'),
            'interface_bindings': [{'interface_id': record['id'], 'interface_hash': record['hash'],
                                    'protocol': record['payload']['protocol']} for record in self.ledger.list('interface_capability')],
            'writes_enabled': False, 'machine_write_enabled': False, 'transport_opens_network': False,
            'transport_queue_is_evidence_authority': False}
