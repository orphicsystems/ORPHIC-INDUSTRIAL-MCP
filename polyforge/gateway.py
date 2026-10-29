"""Read-only cell acquisition and retained export import.

EUROMAP robot handshakes are not telemetry adapters. This software does not
control a machine or establish that a declared physical observation is authentic.
"""
from copy import deepcopy
import csv
from datetime import datetime, timezone
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from .ledger import canonical
from .manufacturing import Manufacturing, convert_value
from .materials import require_use
from .ledger import digest
from . import modbus_contract

KINDS = frozenset({'interface_capability', 'signal_definition', 'acquisition_session', 'acquisition_status'})
OPERATIONS = frozenset({'ingest_gateway_export', 'read_opcua', 'read_modbus', 'close_acquisition', 'apply_machine_change'})
REVISION = 'polyforge.gateway/0.1'
MAX_EXPORT_BYTES = 1024 * 1024
MAX_ROWS = 1000
MAX_SIGNALS = 64
ROOT = Path(__file__).resolve().parents[1]
_ENV_NAME = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


def _text(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{key} must be nonempty text')
    return value


def _number(value, key, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{key} must be a finite number')
    if low is not None and value < low or high is not None and value > high:
        raise ValueError(f'{key} is outside supported bounds')
    return value


def _stamp(value, key):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError('Timezone absent')
        return parsed
    except (AttributeError, ValueError) as exc:
        raise ValueError(f'{key} must be an ISO timestamp with timezone') from exc


def _now():
    return datetime.now(timezone.utc).isoformat()


def _endpoint(value):
    if not isinstance(value, str) or any(ord(c) < 32 for c in value):
        raise ValueError('endpoint must be an opc.tcp URL')
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError('Malformed OPC UA endpoint') from exc
    if (parsed.scheme != 'opc.tcp' or not parsed.hostname or not port or parsed.username is not None or
            parsed.password is not None or parsed.query or parsed.fragment):
        raise ValueError('Endpoint requires opc.tcp host/port without credentials, query or fragment')
    try:
        loopback = ipaddress.ip_address(parsed.hostname).is_loopback
    except ValueError:
        loopback = parsed.hostname.lower() == 'localhost'
    return parsed, loopback


class Gateway:
    def __init__(self, ledger, artifacts, worker_python=None):
        configured = worker_python or os.environ.get('POLYFORGE_GATEWAY_PYTHON')
        self.worker_python = Path(configured).expanduser().absolute() if configured else ROOT / '.workers/gateway/bin/python'
        self.ledger = ledger
        self.artifacts = artifacts
        self.manufacturing = Manufacturing(ledger)

    def _ref(self, data, field, kind):
        result = self.ledger.get(_text(data, field))
        if result['kind'] != kind:
            raise ValueError(f'{field} must reference {kind}')
        return result

    def record(self, kind, data, parents=None):
        if kind not in KINDS or not isinstance(data, dict):
            raise ValueError('Unsupported gateway record or invalid object')
        if parents is not None and (not isinstance(parents, list) or any(not isinstance(p, str) for p in parents)):
            raise ValueError('parents must be an array of record IDs')
        data = deepcopy(data)
        canonical(data)
        def reject_credentials(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if not isinstance(key, str):
                        raise ValueError('Gateway object keys must be text')
                    if key.lower() in {'password', 'username', 'token', 'secret', 'private_key', 'security_string', 'authorization', 'credentials'}:
                        raise ValueError('Credential values cannot be retained in gateway records; use environment-binding names')
                    reject_credentials(item)
            elif isinstance(value, list):
                for item in value:
                    reject_credentials(item)
        reject_credentials(data)
        links = list(parents or [])
        if kind in {'interface_capability', 'signal_definition'}:
            machine = self._ref(data, 'machine_id', 'machine')
            links.append(machine['id'])
            nature = machine['payload']['nature']
            data['nature'] = nature
        if kind == 'signal_definition':
            for field in ('name', 'parameter', 'quantity_kind', 'unit', 'location'):
                _text(data, field)
            if data.get('semantics') not in {'measured', 'machine_reported_actual', 'setpoint', 'derived'}:
                raise ValueError('Signal requires measured/setpoint/machine_reported_actual/derived semantics')
            _number(data.get('sample_interval_ms'), 'sample_interval_ms', 1, 86400000)
            dimensions = {'pressure': 'MPa', 'absolute_temperature': 'K', 'time': 's', 'mass': 'g',
                          'length': 'mm', 'speed': 'mm/s', 'force': 'kN', 'fraction': 'fraction', 'rotation_rate': 'rpm'}
            if data['quantity_kind'] not in dimensions:
                raise ValueError('Unsupported signal quantity_kind')
            convert_value(1, data['unit'], dimensions[data['quantity_kind']])
            if data.get('calibration_status') not in {'documented', 'unverified', 'not_applicable'}:
                raise ValueError('Explicit calibration_status required')
            if data['calibration_status'] == 'documented':
                calibration = self.ledger.get(_text(data, 'calibration_ref'))
                if calibration['kind'] not in {'source', 'evidence_artifact'}:
                    raise ValueError('Calibration must reference retained source or artifact')
                links.append(calibration['id'])
            if nature == 'physical' and data['semantics'] == 'measured' and data['calibration_status'] == 'not_applicable':
                raise ValueError('Physical measured signals need documented or explicitly unverified calibration')
        elif kind == 'interface_capability':
            if data.get('protocol') not in {'euromap63_file', 'opcua', 'modbus_tcp'} or data.get('mode') != 'read_only':
                raise ValueError('Only euromap63_file/opcua/modbus_tcp read_only capabilities are available')
            if data.get('source_kind') not in {'simulator', 'equipment'}:
                raise ValueError('source_kind must identify simulator or equipment')
            if data['source_kind'] == 'simulator' and nature != 'synthetic':
                raise ValueError('Simulator capabilities cannot declare physical evidence')
            mappings = data.get('source_mappings')
            if not isinstance(mappings, dict) or not 1 <= len(mappings) <= MAX_SIGNALS:
                raise ValueError('source_mappings must map 1–64 export keys to signal IDs')
            parameters = set()
            for key, signal_id in mappings.items():
                if not isinstance(key, str) or not key.strip() or len(key) > 128 or not isinstance(signal_id, str):
                    raise ValueError('Signal mappings require bounded text keys and record IDs')
                signal = self.ledger.get(signal_id)
                if signal['kind'] != 'signal_definition' or signal['payload']['machine_id'] != machine['id']:
                    raise ValueError('Mapped signal must belong to the interface machine')
                parameter = signal['payload']['parameter']
                if parameter in parameters:
                    raise ValueError('Two mapped signals cannot overwrite the same process parameter')
                parameters.add(parameter)
                links.append(signal_id)
            fields = data.get('cycle_fields', {'cycle_number': 'cycle_number', 'started_at': 'started_at', 'status': 'status'})
            if not isinstance(fields, dict) or set(fields) != {'cycle_number', 'started_at', 'status'}:
                raise ValueError('cycle_fields must map cycle_number, started_at and status')
            if any(not isinstance(v, str) or not v.strip() for v in fields.values()) or len(set(fields.values())) != 3 or set(fields.values()) & set(mappings):
                raise ValueError('Cycle field names must be distinct from signal source keys')
            data['cycle_fields'] = fields
            if data['protocol'] == 'opcua':
                _, local = _endpoint(data.get('endpoint'))
                nodes = data.get('node_allowlist')
                if not isinstance(nodes, dict) or set(nodes) != set(mappings):
                    raise ValueError('node_allowlist must map exactly the configured signal keys')
                if any(not isinstance(v, str) or not v.strip() or len(v) > 256 for v in nodes.values()):
                    raise ValueError('Each allowlisted OPC UA NodeId must be bounded text')
                auth = data.get('authentication', {})
                if auth:
                    if not isinstance(auth, dict) or set(auth) != {'username_env', 'password_env', 'security_env'}:
                        raise ValueError('Authentication declares username/password/security environment-binding names only')
                    if any(not isinstance(v, str) or not _ENV_NAME.fullmatch(v) for v in auth.values()):
                        raise ValueError('Authentication values must be environment-binding names, never credentials')
                if not local and not auth:
                    raise ValueError('External endpoints require an explicit authenticated route')
                if local and not auth and (nature != 'synthetic' or data['source_kind'] != 'simulator'):
                    raise ValueError('Unauthenticated loopback is only a synthetic simulator capability')
                data['authentication'] = auth
            elif data['protocol']=='modbus_tcp':
                allowed={'name','machine_id','protocol','mode','source_kind','source_mappings','cycle_fields','permitted_uses','writes_enabled',
                    'nature','endpoint','device_id','register_allowlist','signal_quality','transport_boundary','source_ids'}
                if set(data)-allowed:raise ValueError('Unsupported Modbus interface fields')
                _,local=modbus_contract.endpoint(data.get('endpoint'))
                data['device_id']=modbus_contract.integer(data.get('device_id'),'device_id',1,247)
                data['register_allowlist']=modbus_contract.registers(data.get('register_allowlist'))
                data['signal_quality']=modbus_contract.quality_rules(data.get('signal_quality'),mappings,data['register_allowlist'])
                if local and data['source_kind']=='simulator':
                    if data.get('transport_boundary')!='loopback_simulator':raise ValueError('Local simulator Modbus reads require an explicit loopback boundary')
                elif data['source_kind']!='equipment' or data.get('transport_boundary')!='operator_managed_private_network':
                    raise ValueError('Equipment Modbus routes require an explicit operator-managed private network declaration')
                sources=data.get('source_ids')
                if not isinstance(sources,list) or not 1<=len(sources)<=64 or any(not isinstance(k,str) for k in sources) or len(sources)!=len(set(sources)):
                    raise ValueError('Modbus register/status/time maps require retained source_ids')
                for key in sources:
                    source=self.ledger.get(key)
                    if source['kind'] not in {'source','claim','evidence_artifact'}:raise ValueError('Modbus map sources must be retained evidence')
                    if source['payload'].get('machine_id') is not None and source['payload']['machine_id']!=machine['id']:raise ValueError('Modbus map evidence belongs to another machine')
                    if nature=='physical' and source['payload'].get('nature')=='synthetic':raise ValueError('Synthetic maps cannot declare physical Modbus evidence')
                    links.append(key)
                require_use(self.ledger,links,'research')
                data.update(transport_security='no_native_modbus_authentication',native_timestamps_available=False,native_quality_available=False,
                    snapshot_atomic=False,function_allowlist=[1,2,3,4])
            elif 'endpoint' in data or 'authentication' in data or 'node_allowlist' in data:
                raise ValueError('File acquisition does not accept network endpoints or authentication')
            rights = data.get('permitted_uses', ['research'])
            if not isinstance(rights, list) or not rights or any(not isinstance(v, str) or not v.strip() for v in rights):
                raise ValueError('permitted_uses must be explicit nonempty names')
            data['permitted_uses'] = rights
            if data.get('writes_enabled') not in (None, False):
                raise ValueError('No gateway write capability is available')
            data['writes_enabled'] = False
            data['connection_status'] = 'unconfigured'
        elif kind == 'acquisition_session':
            order = self._ref(data, 'work_order_id', 'work_order')
            interface = self._ref(data, 'interface_id', 'interface_capability')
            if order['payload']['machine_id'] != interface['payload']['machine_id']:
                raise ValueError('Session interface and work order must use the same machine')
            if order['payload']['nature'] != interface['payload']['nature']:
                raise ValueError('Session source nature and work order disagree')
            _stamp(_text(data, 'started_at'), 'started_at')
            _number(data.get('freshness_timeout_s'), 'freshness_timeout_s', 1, 86400)
            if data.get('status', 'open') != 'open':
                raise ValueError('New acquisition sessions must start open')
            data['status'] = 'open'
            data['nature'] = order['payload']['nature']
            data['last_observed_at'] = None
            links.extend([order['id'], interface['id']])
        elif kind == 'acquisition_status':
            session = self._ref(data, 'session_id', 'acquisition_session')
            if data.get('status') not in {'open', 'completed', 'disconnected', 'stale'}:
                raise ValueError('Unsupported acquisition status')
            _stamp(_text(data, 'observed_at'), 'observed_at')
            previous = [r for r in self.ledger.list('acquisition_status') if r['payload']['session_id'] == session['id']]
            if previous and previous[-1]['payload']['status'] == 'completed' and data['status'] != 'completed':
                raise ValueError('A completed acquisition session cannot be reopened')
            data['nature'] = session['payload']['nature']
            links.append(session['id'])
            if data.get('reason') is not None and (not isinstance(data['reason'], str) or len(data['reason']) > 256):
                raise ValueError('Status reason must be bounded text')
        data['schema'] = f'polyforge.{kind}/0.1'
        data['qualification'] = 'NOT_QUALIFIED_SYNTHETIC_ONLY' if data.get('nature') == 'synthetic' else 'NOT_QUALIFIED'
        return self.ledger.append(kind, data, list(dict.fromkeys(links)))

    def _session(self, data, protocol=None):
        session = self._ref(data, 'session_id', 'acquisition_session')
        statuses = [r for r in self.ledger.list('acquisition_status') if r['payload']['session_id'] == session['id']]
        if statuses and statuses[-1]['payload']['status'] == 'completed':
            raise ValueError('Acquisition session is completed')
        interface = self.ledger.get(session['payload']['interface_id'])
        if protocol and interface['payload']['protocol'] != protocol:
            raise ValueError(f'Operation requires {protocol} capability')
        return session, interface

    def _status(self, session, status, reason, observed_at=None, parents=None):
        return self.record('acquisition_status', {'session_id': session['id'], 'status': status,
            'observed_at': observed_at or _now(), 'reason': reason}, parents)

    def _parse(self, content, format_name):
        if len(content) > MAX_EXPORT_BYTES:
            raise ValueError('Gateway export exceeds 1 MiB')
        try:
            value = content.decode('utf-8-sig')
            if format_name == 'json':
                rows = json.loads(value, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON number')))
                if isinstance(rows, dict):
                    rows = rows.get('rows')
            elif format_name == 'csv':
                reader = csv.DictReader(io.StringIO(value))
                if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
                    raise ValueError('CSV requires unique column names')
                rows = list(reader)
            elif format_name == 'xml':
                if '<!DOCTYPE' in value.upper() or '<!ENTITY' in value.upper():
                    raise ValueError('XML DTD/entity declarations are not supported')
                root = ET.fromstring(value)
                if root.tag != 'Euromap63Export':
                    raise ValueError('XML root must be Euromap63Export')
                rows = []
                for cycle in root:
                    if cycle.tag != 'Cycle':
                        raise ValueError('XML export contains unsupported elements')
                    row = dict(cycle.attrib)
                    for signal in cycle:
                        if signal.tag != 'Signal' or set(signal.attrib) != {'name', 'value'} or list(signal):
                            raise ValueError('XML signals require name/value attributes')
                        key = signal.attrib['name']
                        if key in row:
                            raise ValueError('Duplicate XML cycle field')
                        row[key] = signal.attrib['value']
                    rows.append(row)
            else:
                raise ValueError('format must be csv, json or xml')
        except (UnicodeError, json.JSONDecodeError, csv.Error, ET.ParseError) as exc:
            raise ValueError('Malformed gateway export') from exc
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS or any(not isinstance(r, dict) for r in rows):
            raise ValueError('Gateway export requires 1–1000 row objects')
        return rows

    def _cycle_data(self, row, session, interface):
        config = interface['payload']
        fields = config['cycle_fields']
        try:
            raw_number = row[fields['cycle_number']]
            if isinstance(raw_number, bool):
                raise ValueError('Boolean cycle number')
            number = int(raw_number)
            if number < 1 or str(number) != str(raw_number).strip():
                raise ValueError('Cycle number must be a positive integer')
            started = row[fields['started_at']]
            _stamp(started, 'started_at')
            status = row[fields['status']]
            if status not in {'completed', 'rejected', 'interrupted'}:
                raise ValueError('Invalid cycle status')
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError('Export row requires valid configured cycle fields') from exc
        actuals = {}
        for source, signal_id in config['source_mappings'].items():
            raw = row.get(source)
            if raw is None or raw == '':
                continue
            if isinstance(raw, bool):
                raise ValueError('Boolean signal values are unsupported')
            try:
                value = float(raw)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'Invalid numeric signal {source}') from exc
            _number(value, source)
            signal = self.ledger.get(signal_id)['payload']
            if signal['semantics'] == 'setpoint':
                continue  # retained raw; explicitly not a process actual
            actuals[signal['parameter']] = {'value': value, 'unit': signal['unit']}
        return {'work_order_id': session['payload']['work_order_id'], 'cycle_number': number, 'started_at': started,
                'actuals': actuals, 'status': status, 'nature': session['payload']['nature'],
                'capture_channel': 'synthetic_generator' if session['payload']['nature'] == 'synthetic' else 'instrument'}

    def _import(self, rows, session, interface, artifact, captured_at=None):
        # A retained edge packet keeps its original acquisition clock on replay.
        observed = _now() if captured_at is None else _stamp(captured_at, 'captured_at').isoformat()
        cycles = [self._cycle_data(row, session, interface) for row in rows]
        keys = [c['cycle_number'] for c in cycles]
        if len(set(keys)) != len(keys):
            raise ValueError('Duplicate cycle numbers within gateway export')
        imported = [self.manufacturing.record('cycle', cycle, [session['id'], artifact['id']]) for cycle in cycles]
        status = self._status(session, 'open', 'Read-only acquisition retained', observed, [artifact['id']])
        result = {'schema': 'polyforge.gateway_import/0.1', 'session_id': session['id'], 'interface_id': interface['id'],
                  'artifact_id': artifact['id'], 'cycle_ids': [r['id'] for r in imported], 'cycle_count': len(imported),
                  'captured_at': observed, 'nature': session['payload']['nature'], 'writes_enabled': False,
                  'qualification': session['payload']['qualification'], 'adapter_revision': REVISION}
        record = self.ledger.append('gateway_import', result, [session['id'], interface['id'], artifact['id'], status['id'], *result['cycle_ids']])
        return {'result': result, 'record': record}

    def ingest_gateway_export(self, data):
        session, interface = self._session(data, 'euromap63_file')
        artifact = self.artifacts.require_use(_text(data, 'artifact_id'), data.get('permitted_use', 'research'))
        if artifact['payload']['nature'] != session['payload']['nature']:
            raise ValueError('Export artifact nature must match acquisition session')
        rows = self._parse(self.artifacts.read(artifact['id']), data.get('format'))
        with self.ledger.transaction():
            return self._import(rows, session, interface, artifact)

    def read_opcua(self, data):
        session, interface = self._session(data, 'opcua')
        config = interface['payload']
        timeout = _number(data.get('timeout_s', 5), 'timeout_s', 1, 30)
        # Validate caller's cycle association before making any request.
        row = {config['cycle_fields']['cycle_number']: data.get('cycle_number'),
               config['cycle_fields']['started_at']: data.get('started_at'),
               config['cycle_fields']['status']: data.get('cycle_status')}
        association = self._cycle_data(row, session, interface)
        if any(r['payload']['work_order_id'] == association['work_order_id'] and r['payload']['cycle_number'] == association['cycle_number'] for r in self.ledger.list('cycle')):
            raise ValueError('This cycle acquisition key is already retained')
        for binding in config.get('authentication', {}).values():
            if not os.environ.get(binding):
                raise ValueError(f'Required authentication binding is not present: {binding}')
        executable = self.worker_python
        if not executable.is_file():
            raise ValueError('Read-only OPC UA worker is not installed; run scripts/setup-gateway.sh')
        request = {'endpoint': config['endpoint'], 'nodes': config['node_allowlist'],
                   'authentication': config.get('authentication', {}), 'timeout_s': timeout}
        with tempfile.TemporaryDirectory(prefix='polyforge-opcua-') as temp:
            request_path = Path(temp) / 'request.json'; response_path = Path(temp) / 'response.json'
            request_path.write_text(json.dumps(request, allow_nan=False))
            try:
                completed = subprocess.run([str(executable), '-m', 'polyforge_gateway_worker', str(request_path), str(response_path)],
                    capture_output=True, timeout=timeout+5, check=False)
                if completed.returncode or not response_path.is_file():
                    raise ValueError('OPC UA worker failed')
                snapshot = json.loads(response_path.read_text())
                if not snapshot.get('ok'):
                    raise ValueError('OPC UA connection or numeric read failed')
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                self._status(session, 'disconnected', 'OPC UA connection or read unavailable')
                raise ValueError('Read-only OPC UA acquisition failed; session recorded disconnected') from exc
        row.update(snapshot['values'])
        snapshot.update(endpoint=config['endpoint'], node_allowlist=config['node_allowlist'], cycle_association=row,
                        interface_id=interface['id'], session_id=session['id'], nature=session['payload']['nature'])
        with self.ledger.transaction():
            artifact = self.artifacts.put(json.dumps(snapshot, sort_keys=True, allow_nan=False).encode(),
                'opcua-read-snapshot.json', 'application/json', [session['id'], interface['id']],
                {'nature': session['payload']['nature'], 'capture_channel': 'synthetic_generator' if session['payload']['nature'] == 'synthetic' else 'instrument',
                 'permitted_uses': config['permitted_uses'], 'source': 'configured read-only OPC UA snapshot',
                 'acquired_at': snapshot['captured_at']})
            return self._import([row], session, interface, artifact)

    def read_modbus(self,data):
        if set(data)-{'session_id','cycle_number','started_at','cycle_status','timeout_s','purpose'}:raise ValueError('Unsupported read-only Modbus acquisition fields')
        session,interface=self._session(data,'modbus_tcp');config=interface['payload'];purpose=data.get('purpose','research')
        if purpose!='research':raise ValueError('Modbus research acquisition requires the research purpose')
        require_use(self.ledger,[session['id'],interface['id']],purpose)
        timeout=modbus_contract.number(data.get('timeout_s',5),'timeout_s',1,10)
        row={config['cycle_fields']['cycle_number']:data.get('cycle_number'),config['cycle_fields']['started_at']:data.get('started_at'),
            config['cycle_fields']['status']:data.get('cycle_status')}
        association=self._cycle_data(row,session,interface)
        if any(r['payload']['work_order_id']==association['work_order_id'] and r['payload']['cycle_number']==association['cycle_number'] for r in self.ledger.list('cycle')):
            raise ValueError('This cycle acquisition key is already retained')
        # Replay the bounded interface contract before any I/O, even for a
        # directly retained/copied record that bypassed public registration.
        _,local=modbus_contract.endpoint(config['endpoint'])
        registers=modbus_contract.registers(config['register_allowlist'])
        rules=modbus_contract.quality_rules(config['signal_quality'],config['source_mappings'],registers)
        if config.get('mode')!='read_only' or config.get('writes_enabled') is not False or config.get('function_allowlist')!=[1,2,3,4]:raise ValueError('A fixed read-only Modbus capability is required')
        if local and config['source_kind']=='simulator':
            if config.get('transport_boundary')!='loopback_simulator' or session['payload']['nature']!='synthetic':raise ValueError('Only explicitly synthetic loopback simulators use this route')
        elif config['source_kind']!='equipment' or config.get('transport_boundary')!='operator_managed_private_network':raise ValueError('Missing equipment network boundary declaration')
        device=modbus_contract.integer(config['device_id'],'device_id',1,247)
        if not self.worker_python.is_file():raise ValueError('Read-only Modbus worker is not installed; run scripts/setup-gateway.sh')
        request={'protocol':'modbus_tcp','endpoint':config['endpoint'],'timeout_s':timeout,'device_id':device,'registers':registers}
        try:
            with tempfile.TemporaryDirectory(prefix='polyforge-modbus-') as temp:
                request_path=Path(temp)/'request.json';response_path=Path(temp)/'response.json';request_path.write_text(canonical(request))
                completed=subprocess.run([str(self.worker_python),'-m','polyforge_gateway_worker',str(request_path),str(response_path)],
                    capture_output=True,timeout=timeout+5,check=False)
                if completed.returncode or not response_path.is_file() or not 1<=response_path.stat().st_size<=MAX_EXPORT_BYTES:raise ValueError('Modbus worker failed or exceeded its response bound')
                snapshot=json.loads(response_path.read_text(),parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite Modbus JSON')))
                if not isinstance(snapshot,dict) or snapshot.get('ok') is not True or snapshot.get('protocol')!='modbus_tcp':raise ValueError('Modbus connection or numeric read failed')
                if snapshot.get('register_map_sha256')!=digest(registers) or snapshot.get('device_id')!=device or any(v not in (1,2,3,4) for v in snapshot.get('function_codes_sent',[])):
                    raise ValueError('Modbus worker output differs from the exact read map')
        except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
            self._status(session,'disconnected','Modbus connection or read unavailable')
            error_artifact=self.artifacts.put(canonical({'protocol':'modbus_tcp','status':'failed','error':'Read-only Modbus acquisition unavailable',
                'request_map_sha256':digest(registers),'timeout_s':timeout}).encode(),'modbus-read-failure.json','application/json',[session['id'],interface['id']],
                {'nature':session['payload']['nature'],'capture_channel':'transformation','permitted_uses':[purpose]})
            failure=self.ledger.append('gateway_read_failure',{'schema':'polyforge.gateway_read_failure/0.1','status':'failed','protocol':'modbus_tcp',
                'session_id':session['id'],'interface_id':interface['id'],'artifact_id':error_artifact['id'],'machine_write_enabled':False},[session['id'],interface['id'],error_artifact['id']])
            error=ValueError('Read-only Modbus acquisition failed; attempt retained and session recorded disconnected');error.result_record_id=failure['id'];raise error from exc
        snapshot.update(interface_id=interface['id'],interface_hash=interface['hash'],session_id=session['id'])
        normalized,metadata,details=self.normalize_modbus_capture(snapshot,interface,session)
        row.update(normalized);snapshot.update(
            cycle_association=deepcopy(row),cycle_association_basis='caller_declared; not a read machine cycle counter',
            register_allowlist=registers,signal_quality=rules,normalized_signal_metadata=metadata,normalized_samples=details,
            nature=session['payload']['nature'],source_authenticity_established=False)
        usable_process_scalar=any(snapshot['values'].get(key) is not None and snapshot['samples'][key].get('transport_status')=='read_complete' for key in config['source_mappings'])
        if snapshot.get('status')=='no_usable_samples' or not usable_process_scalar:
            # Keep failed raw reads as evidence without claiming a completed
            # manufacturing cycle merely because the caller named one.
            artifact=self.artifacts.put(canonical(snapshot).encode(),'modbus-unavailable-snapshot.json','application/json',[session['id'],interface['id']],
                {'nature':session['payload']['nature'],'capture_channel':'transformation','permitted_uses':[purpose]})
            self._status(session,'disconnected','Modbus reads supplied no usable scalars',snapshot['captured_at'],[artifact['id']])
            failure=self.ledger.append('gateway_read_failure',{'schema':'polyforge.gateway_read_failure/0.1','status':'failed','protocol':'modbus_tcp',
                'session_id':session['id'],'interface_id':interface['id'],'artifact_id':artifact['id'],'machine_write_enabled':False},[session['id'],interface['id'],artifact['id']])
            error=ValueError('Modbus read has no usable source scalars; original failure retained');error.result_record_id=failure['id'];raise error
        with self.ledger.transaction():
            artifact=self.artifacts.put(canonical(snapshot).encode(),'modbus-read-snapshot.json','application/json',[session['id'],interface['id']],
                {'nature':session['payload']['nature'],'capture_channel':'synthetic_generator' if session['payload']['nature']=='synthetic' else 'instrument',
                    'permitted_uses':config['permitted_uses'],'acquired_at':snapshot['captured_at'],'protocol':'modbus_tcp'})
            return self._import([row],session,interface,artifact,captured_at=snapshot['captured_at'])

    def normalize_modbus_capture(self,snapshot,interface,session):
        """Reproduce scalar acceptance from the exact retained read/interface."""
        config=interface['payload'];s=session['payload']
        if config.get('protocol')!='modbus_tcp' or config.get('mode')!='read_only' or config.get('writes_enabled') is not False or s['interface_id']!=interface['id']:
            raise ValueError('Modbus capture requires an exact read-only interface/session')
        if snapshot.get('interface_id')!=interface['id'] or snapshot.get('interface_hash')!=interface['hash'] or snapshot.get('session_id')!=session['id']:
            raise ValueError('Modbus snapshot identity differs from its retained interface/session')
        registers=modbus_contract.registers(config['register_allowlist']);rules=modbus_contract.quality_rules(config['signal_quality'],config['source_mappings'],registers)
        if snapshot.get('register_map_sha256')!=digest(registers) or snapshot.get('device_id')!=config['device_id']:raise ValueError('Modbus read map differs from the retained output')
        definitions={}
        for key in config['source_mappings'].values():
            r=self.ledger.get(key)
            if r['kind']!='signal_definition' or r['payload']['machine_id']!=config['machine_id']:raise ValueError('Modbus signal belongs to another exact machine')
            definitions[key]=r['payload']
        require_use(self.ledger,[interface['id'],session['id'],*definitions],'research')
        return modbus_contract.normalize(snapshot,dict(config,signal_quality=rules),definitions,s)

    def operate(self, operation, data):
        if operation not in OPERATIONS or not isinstance(data, dict):
            raise ValueError('Unsupported gateway operation or invalid object')
        if operation == 'apply_machine_change':
            raise ValueError('No machine-write adapter is registered; supervisory application is unavailable')
        if operation == 'ingest_gateway_export':
            return self.ingest_gateway_export(data)
        if operation == 'read_opcua':
            return self.read_opcua(data)
        if operation == 'read_modbus':
            return self.read_modbus(data)
        session, _ = self._session(data)
        record = self._status(session, 'completed', 'Acquisition closed without machine control')
        return {'result': record['payload'], 'record': record}

    def state(self):
        sessions = []
        for session in self.ledger.list('acquisition_session'):
            statuses = [r for r in self.ledger.list('acquisition_status') if r['payload']['session_id'] == session['id']]
            # Buffered captures can arrive out of order. Completion is terminal;
            # otherwise freshness follows source time, with ledger order only
            # breaking ties. A late replay must not age a newer acquisition.
            completed = [r for r in statuses if r['payload']['status'] == 'completed']
            latest = (completed[-1] if completed else max(statuses,
                key=lambda r: (_stamp(r['payload']['observed_at'], 'observed_at'), r['sequence'])))['payload'] if statuses else session['payload']
            observed = latest.get('observed_at', session['payload']['started_at'])
            age = max(0, (datetime.now(timezone.utc)-_stamp(observed, 'observed_at')).total_seconds())
            status = latest['status']
            if status == 'open' and age > session['payload']['freshness_timeout_s']:
                status = 'stale'
            samples = [r for r in self.ledger.list('gateway_import') if r['payload']['session_id'] == session['id']]
            last_sample = max(samples, key=lambda r: (_stamp(r['payload']['captured_at'], 'captured_at'), r['sequence']))['payload']['captured_at'] if samples else None
            sessions.append({'session_id': session['id'], 'status': status, 'last_event_at': observed, 'last_sample_at': last_sample,
                'age_s': age, 'nature': session['payload']['nature'], 'writes_enabled': False})
        return {'interfaces': self.ledger.list('interface_capability'), 'signals': self.ledger.list('signal_definition'),
                'sessions': sessions, 'writes_enabled': False,
                'opcua_worker_installed': self.worker_python.is_file(),
                'modbus_worker_configured': self.worker_python.is_file(),
                'modbus_runtime_identity':'Pinned library/code identity is retained by actual read attempts; interpreter existence alone is not a runtime probe.'}
