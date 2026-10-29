"""Fixed GET retrieval and source-bound import of external service responses.

Trusted local configuration chooses transport endpoints. Scientific calls choose
only a retained binding, never a URL, credential value, method or header.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import csv
import hashlib
import http.client
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

from .external_services import REPORT_SCHEMA
from .json_input import finite_float
from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset({'external_exchange_binding'})
OPERATIONS = frozenset({'pull_external_response', 'import_external_response', 'verify_external_exchange'})
REVISION = 'polyforge.service_exchange/0.1'
CONFIG_SCHEMA = 'polyforge.external_exchange_config/0.1'
STATUS_SCHEMA = 'polyforge.external_service_status/0.1'
PROFILES = frozenset({'service_status_json', 'lab_report_json', 'lab_report_csv'})
MAX_RESPONSE = 1024*1024
MAX_CONFIG = 64*1024
CSV_COLUMNS = ('request_id', 'provider_id', 'definition_id', 'batch_id', 'report_identifier',
    'issued_on', 'source_timestamp', 'id', 'sample_id', 'criterion_id', 'property',
    'method_revision', 'unit', 'conditions_json', 'scope_json', 'performed_on', 'value',
    'qualifier', 'reported_bound', 'uncertainty', 'uncertainty_unit', 'uncertainty_basis')
FLAGS = {'physical_qualification_established': False, 'source_authenticity_established': False,
    'physical_observation_created': False, 'physical_execution_authorized': False,
    'production_authorized': False, 'procurement_authorized': False,
    'machine_write_enabled': False, 'motion_authorized': False,
    'external_message_sent': False, 'order_placed': False, 'provider_authenticated': False}
_NAME = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z', re.ASCII)
_ENV = re.compile(r'[A-Z][A-Z0-9_]{0,127}\Z', re.ASCII)
_STAMP = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)\Z')


def _object(value, name, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(name + ' requires its exact declared fields')
    return value


def _text(value, name, nullable=False, limit=400):
    if nullable and value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(name + ' requires bounded nonblank text')
    return value


def _number(value, name, nullable=False):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e15
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(name + ' requires finite bounded nonboolean data')
    return value


def _ids(value, name, maximum=64):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise ValueError(name + ' requires a bounded nonempty ID list')
    for key in value:
        _text(key, name)
    if len(set(value)) != len(value):
        raise ValueError(name + ' requires distinct IDs')
    return value[:]


def _timestamp(value, name, nullable=False):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not _STAMP.fullmatch(value):
        raise ValueError(name + ' requires an explicit timezone timestamp or null')
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError(name + ' has an invalid timestamp') from exc


def _day(value, name, nullable=False):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError(name + ' requires an ISO date')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(name + ' requires a valid ISO date') from exc


def _json(raw, maximum):
    if not isinstance(raw, bytes) or len(raw) > maximum:
        raise ValueError('External JSON exceeds its byte budget')
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate external JSON key')
            result[key] = value
        return result
    def invalid(_):
        raise ValueError('Nonfinite external JSON number')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                          parse_float=finite_float, parse_constant=invalid)
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise ValueError('External data requires bounded strict UTF-8 JSON') from exc


class _DeadlineReader(io.RawIOBase):
    def __init__(self, stream, sock, deadline):
        self.stream, self.sock, self.deadline = stream, sock, deadline

    def readable(self):
        return True

    def readinto(self, buffer):
        remaining = self.deadline-time.monotonic()
        if remaining <= 0:
            raise TimeoutError('External response deadline elapsed')
        self.sock.settimeout(remaining)
        return self.stream.readinto(buffer)

    def close(self):
        try:
            self.stream.close()
        finally:
            super().close()


class _DeadlineSocket:
    """Apply one receive deadline to headers and body, including slow streams."""
    def __init__(self, sock, deadline):
        self.sock, self.deadline = sock, deadline

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def makefile(self, mode, buffering=None):
        if mode != 'rb':
            raise ValueError('Unsupported external response stream mode')
        return io.BufferedReader(_DeadlineReader(self.sock.makefile('rb', buffering=0), self.sock, self.deadline))

    def sendall(self, value):
        remaining = self.deadline-time.monotonic()
        if remaining <= 0:
            raise TimeoutError('External request deadline elapsed')
        self.sock.settimeout(remaining)
        return self.sock.sendall(value)


class ServiceExchange:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    def _ref(self, key, kinds=None):
        record = self.ledger.get(_text(key, 'Record ID'))
        if digest({k: v for k, v in record.items() if k not in ('sequence', 'hash')}) != record['hash']:
            raise ValueError('External exchange record hash differs from its contents')
        if kinds is not None and record['kind'] not in ({kinds} if isinstance(kinds, str) else kinds):
            raise ValueError('External exchange reference has the wrong record kind')
        return record

    def _tree(self, roots, purpose):
        if purpose != 'research':
            raise ValueError('Service exchange currently supports research use only')
        require_use(self.ledger, roots, purpose)
        pending, found = list(roots), {}
        while pending:
            key = pending.pop()
            if key in found:
                continue
            if len(found) >= 4096:
                raise ValueError('External exchange ancestry exceeds its4096-record budget')
            record = self._ref(key); found[key] = record; pending.extend(record['parents'])
        return found

    def _source_scope(self, roots, request, purpose):
        """Validate declared source scope without rewriting unknown source data.

        Only source/claim/artifact declarations constrain scope here. Arbitrary
        formulation ingredient payloads retain their own domain semantics.
        A neutral artifact wrapper must not hide a conflicting ancestor source.
        """
        kinds = {'request_id': 'external_service_request', 'provider_id': 'external_service_provider',
            'definition_id': 'material_definition', 'batch_id': 'development_batch',
            'material_id': 'material', 'grade_id': 'grade', 'formulation_id': 'formulation_revision',
            'lot_id': 'lot'}
        known = {'request_id': request['id']}
        for field in ('provider_id', 'definition_id', 'batch_id'):
            known[field] = request['payload'][field]
        definition = self._ref(known['definition_id'], 'material_definition')
        batch = self._ref(known['batch_id'], 'development_batch')
        for field in ('material_id', 'grade_id', 'formulation_id'):
            if definition['payload'].get(field) is not None:
                known[field] = definition['payload'][field]
        if batch['payload'].get('lot_id') is not None:
            known['lot_id'] = batch['payload']['lot_id']

        def bind(field, key):
            _text(key, 'Declared external source scope')
            if field in known and known[field] != key:
                raise ValueError('External source scope contradicts exact ' + field)
            known[field] = key
            self._ref(key, kinds[field])

        def relationships():
            # Propagate known lot/grade relationships in validation only; never
            # fill nulls in retained declarations or report conditions.
            pending = list(known.items()); seen = set()
            while pending:
                field, key = pending.pop()
                if (field, key) in seen:
                    continue
                seen.add((field, key)); record = self._ref(key, kinds[field])
                relations = {'lot_id': ('grade_id',), 'grade_id': ('material_id',),
                    'definition_id': ('material_id', 'grade_id', 'formulation_id'),
                    'batch_id': ('definition_id', 'lot_id')}.get(field, ())
                for related in relations:
                    value = record['payload'].get(related)
                    if value is not None:
                        bind(related, value); pending.append((related, value))

        relationships()
        for record in self._tree(roots, purpose).values():
            if record['kind'] not in {'source', 'claim', 'evidence_artifact'}:
                continue
            payload = record['payload']
            for container in (payload, payload.get('scope', {})):
                if container is None:
                    continue
                if not isinstance(container, dict):
                    raise ValueError('External source scope requires an object')
                for field in kinds:
                    value = container.get(field)
                    if value is not None:
                        bind(field, value)
                alias = container.get('material_definition_id')
                if alias is not None:
                    bind('definition_id', alias)
            relationships()

    def _payload(self, value, parents, purpose):
        parents = list(dict.fromkeys(parents)); self._tree(parents, purpose)
        return dict(value, revision=REVISION, purpose=purpose, permitted_uses=['research'],
            nature=derived_nature(self.ledger, parents, default='reported'), qualification='NOT_QUALIFIED',
            bound_record_hashes={key: self._ref(key)['hash'] for key in parents}, **FLAGS), parents

    def _binding(self, raw, declared):
        p = deepcopy(raw)
        fields = {'name', 'request_id', 'profile', 'expected_sample_ids', 'expected_criterion_ids',
                  'transport_config_name', 'max_response_bytes', 'source_ids'}
        if not isinstance(p, dict) or not fields <= set(p) or set(p)-fields-{'purpose'}:
            raise ValueError('Exchange binding requires its exact declaration fields')
        p.setdefault('purpose', 'research'); _text(p['name'], 'Binding name')
        _text(p['profile'], 'Profile')
        if p['profile'] not in PROFILES:
            raise ValueError('Unsupported fixed external response profile')
        if type(p['max_response_bytes']) is not int or not 1 <= p['max_response_bytes'] <= MAX_RESPONSE:
            raise ValueError('Response byte budget must lie between1 byte and1 MiB')
        if p['transport_config_name'] is not None and (not isinstance(p['transport_config_name'], str) or not _NAME.fullmatch(p['transport_config_name'])):
            raise ValueError('Transport configuration name must be a bounded identifier or null')
        sources = _ids(p['source_ids'], 'source_ids')
        for key in sources:
            self._ref(key, {'source', 'claim', 'evidence_artifact'})
        self._tree(sources+declared, p['purpose'])
        request = self._ref(p['request_id'], 'external_service_request'); r = request['payload']
        related = [self._ref(r[field], kind) for field, kind in (
            ('provider_id', 'external_service_provider'), ('definition_id', 'material_definition'), ('batch_id', 'development_batch'))]
        if related[2]['payload']['definition_id'] != r['definition_id']:
            raise ValueError('Exchange request batch differs from exact material definition')
        if r['service'] not in related[0]['payload']['services']:
            raise ValueError('Exchange request differs from declared provider service')
        sample_ids = _ids(p['expected_sample_ids'], 'Expected samples')
        criterion_ids = _ids(p['expected_criterion_ids'], 'Expected criteria', 32)
        if set(sample_ids)-set(r['sample_ids']) or set(criterion_ids)-{method['id'] for method in r['methods']}:
            raise ValueError('Exchange expected scope exceeds its exact request')
        parents = [request['id']]+[record['id'] for record in related]+sources+declared
        self._source_scope(parents, request, p['purpose'])
        result = {'schema': 'polyforge.external_exchange_binding/0.1', 'input_snapshot': p,
            'input_digest': digest(p), 'request_id': request['id'], 'request_hash': request['hash'],
            'provider_id': r['provider_id'], 'definition_id': r['definition_id'], 'batch_id': r['batch_id'],
            'status': 'declared_read_only_exchange', 'declared_parent_ids': declared,
            'network_action': 'GET_only_when_explicitly_pulled'}
        return self._payload(result, parents, p['purpose'])

    def record(self, kind, data, parents=None):
        if kind != 'external_exchange_binding':
            raise ValueError('Unsupported service exchange declaration')
        declared = [] if parents is None or parents == [] else _ids(parents, 'Parents')
        payload, links = self._binding(data, declared)
        return self.ledger.append(kind, payload, links)

    def _frozen(self, key, purpose):
        record = self._ref(key, 'external_exchange_binding'); self._tree([key], purpose)
        p = record['payload']; expected, parents = self._binding(p['input_snapshot'], p['declared_parent_ids'])
        if canonical(p) != canonical(expected) or record['parents'] != parents or p['purpose'] != purpose:
            raise ValueError('Exchange binding differs from its frozen request and source scope')
        return record

    def _csv_report(self, raw):
        try:
            content = raw.decode('utf-8')
            reader = csv.DictReader(io.StringIO(content, newline=''), strict=True)
            if reader.fieldnames != list(CSV_COLUMNS):
                raise ValueError('External CSV requires the exact ordered columns without duplicates')
            rows = list(reader)
        except (UnicodeError, csv.Error) as exc:
            raise ValueError('External report needs strict UTF-8 CSV') from exc
        if not 1 <= len(rows) <= 256 or any(None in row or None in row.values() for row in rows):
            raise ValueError('External CSV requires1–256 complete-width rows')
        first = rows[0]
        stable = ('request_id', 'provider_id', 'definition_id', 'batch_id', 'report_identifier', 'issued_on', 'source_timestamp')
        if any(any(row[field] != first[field] for field in stable) for row in rows):
            raise ValueError('External CSV mixes report identity or source timestamps')
        report = {field: first[field] for field in stable if field != 'source_timestamp'}
        report.update(schema=REPORT_SCHEMA, measurements=[])
        for row in rows:
            measurement = {key: row[key] for key in ('id', 'sample_id', 'criterion_id', 'property', 'method_revision', 'unit', 'qualifier')}
            for column, field in (('conditions_json', 'conditions'), ('scope_json', 'scope')):
                measurement[field] = None if row[column] == '' else _json(row[column].encode(), MAX_RESPONSE)
            for field in ('value', 'reported_bound', 'uncertainty'):
                value = row[field]
                if value == '':
                    measurement[field] = None
                else:
                    parsed = _json(value.encode(), 128)
                    measurement[field] = _number(parsed, 'CSV ' + field)
            for field in ('performed_on', 'uncertainty_unit', 'uncertainty_basis'):
                measurement[field] = row[field] or None
            report['measurements'].append(measurement)
        return report, first['source_timestamp'] or None

    def _parse(self, binding, raw):
        p = binding['payload']['input_snapshot']; b = binding['payload']
        if not isinstance(raw, bytes) or len(raw) > p['max_response_bytes']:
            raise ValueError('External response exceeds the frozen byte budget')
        request = self._ref(b['request_id'], 'external_service_request')['payload']
        warnings = []; source_timestamp = None
        if p['profile'] == 'service_status_json':
            document = _json(raw, p['max_response_bytes'])
            _object(document, 'Service status', {'schema', 'request_id', 'provider_id', 'definition_id',
                'batch_id', 'sample_ids', 'method_ids', 'source_timestamp', 'status', 'provider_reference', 'details'})
            if document['schema'] != STATUS_SCHEMA:
                raise ValueError('Unsupported external service status schema')
            for key in ('request_id', 'provider_id', 'definition_id', 'batch_id'):
                if document[key] != b[key]:
                    raise ValueError('Service response differs from exact request/provider/definition/batch scope')
            if set(_ids(document['sample_ids'], 'Response samples')) != set(p['expected_sample_ids']) or set(_ids(document['method_ids'], 'Response methods', 32)) != set(p['expected_criterion_ids']):
                raise ValueError('Service response sample/method coverage differs from frozen expectations')
            if document['status'] not in ('quote_pending', 'quoted', 'scheduled', 'in_progress', 'reported', 'cancelled', 'unknown'):
                raise ValueError('Unsupported external service status value')
            _text(document['provider_reference'], 'Provider reference', nullable=True)
            details = _object(document['details'], 'Status details', {'message', 'estimated_completion'})
            _text(details['message'], 'Status message', nullable=True, limit=4000)
            _day(details['estimated_completion'], 'Estimated completion', nullable=True)
            source_timestamp = document['source_timestamp']
            normalized = document
        else:
            if p['profile'] == 'lab_report_csv':
                document, source_timestamp = self._csv_report(raw)
            else:
                document = _json(raw, p['max_response_bytes'])
            _object(document, 'External report', {'schema', 'request_id', 'provider_id', 'definition_id',
                'batch_id', 'report_identifier', 'issued_on', 'measurements'})
            if document['schema'] != REPORT_SCHEMA:
                raise ValueError('Unsupported exact external report schema')
            for key in ('request_id', 'provider_id', 'definition_id', 'batch_id'):
                if document[key] != b[key]:
                    raise ValueError('External report differs from exact request/provider/definition/batch scope')
            _text(document['report_identifier'], 'Provider report identifier', limit=200)
            issued = _day(document['issued_on'], 'Report issued_on')
            measurements = document['measurements']
            if not isinstance(measurements, list) or not 1 <= len(measurements) <= 256:
                raise ValueError('External report needs1–256 measurements')
            methods = {method['id']: method for method in request['methods']}
            seen, samples, criteria = set(), set(), set()
            for row in measurements:
                _object(row, 'External measurement', {'id', 'sample_id', 'criterion_id', 'property', 'method_revision',
                    'unit', 'conditions', 'scope', 'performed_on', 'value', 'qualifier', 'reported_bound',
                    'uncertainty', 'uncertainty_unit', 'uncertainty_basis'})
                for key in ('id', 'sample_id', 'criterion_id', 'property', 'method_revision', 'unit'):
                    _text(row[key], 'Measurement ' + key, limit=200)
                if row['id'] in seen or row['sample_id'] not in p['expected_sample_ids'] or row['criterion_id'] not in p['expected_criterion_ids']:
                    raise ValueError('External measurement row, sample or method scope differs')
                seen.add(row['id']); samples.add(row['sample_id']); criteria.add(row['criterion_id'])
                method = methods[row['criterion_id']]
                for field in ('property', 'method_revision', 'unit'):
                    if row[field] != method[field]:
                        raise ValueError('External measurement differs from exact requested ' + field)
                for field in ('conditions', 'scope'):
                    if row[field] is None:
                        warnings.append({'code': 'unknown_' + field, 'measurement_id': row['id']})
                    elif not isinstance(row[field], dict) or row[field] != method[field]:
                        raise ValueError('External measurement differs from exact requested ' + field)
                performed = _day(row['performed_on'], 'Measurement performed_on', nullable=True)
                if performed is None:
                    warnings.append({'code': 'unknown_performed_on', 'measurement_id': row['id']})
                elif performed > issued:
                    raise ValueError('Measurement follows the report issue date')
                if row['qualifier'] == '=':
                    _number(row['value'], 'Point value')
                    if row['reported_bound'] is not None:
                        raise ValueError('Exact points cannot also supply a censor bound')
                elif row['qualifier'] in ('<', '>'):
                    if row['value'] is not None:
                        raise ValueError('Censored values require a null point value')
                    _number(row['reported_bound'], 'Censor bound')
                elif row['qualifier'] != 'unreported' or row['value'] is not None or row['reported_bound'] is not None:
                    raise ValueError('Unknown qualifier or unreported values are invalid')
                if row['uncertainty'] is None:
                    warnings.append({'code': 'unknown_uncertainty', 'measurement_id': row['id']})
                elif _number(row['uncertainty'], 'Uncertainty') < 0:
                    raise ValueError('Uncertainty cannot be negative')
                for field in ('uncertainty_unit', 'uncertainty_basis'):
                    _text(row[field], field, nullable=True, limit=500)
                if row['uncertainty_unit'] is not None and row['uncertainty_unit'] != method['unit']:
                    raise ValueError('External uncertainty unit differs from its exact requested unit')
            if samples != set(p['expected_sample_ids']) or criteria != set(p['expected_criterion_ids']):
                raise ValueError('External report sample/method coverage is incomplete')
            normalized = document
        _timestamp(source_timestamp, 'Source timestamp', nullable=True)
        if source_timestamp is None:
            warnings.append({'code': 'unknown_source_timestamp'})
        return {'document': normalized, 'source_timestamp': source_timestamp,
                'issued_on': normalized.get('issued_on'), 'warnings': warnings,
                'report_profile': p['profile'] != 'service_status_json'}

    def _transport(self, binding):
        name = binding['payload']['input_snapshot']['transport_config_name']
        if name is None:
            raise ValueError('Exchange binding has no selected GET transport configuration')
        configured = os.environ.get('POLYFORGE_EXCHANGE_CONFIG')
        if not configured:
            raise ValueError('POLYFORGE_EXCHANGE_CONFIG is not configured')
        path = Path(configured)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_CONFIG:
            raise ValueError('External exchange configuration requires a regular bounded file')
        raw = path.read_bytes(); configuration = _json(raw, MAX_CONFIG)
        _object(configuration, 'Exchange transport configuration', {'schema', 'endpoints'})
        if configuration['schema'] != CONFIG_SCHEMA or not isinstance(configuration['endpoints'], dict) or not 1 <= len(configuration['endpoints']) <= 64:
            raise ValueError('Invalid exchange transport configuration schema or endpoint budget')
        if name not in configuration['endpoints']:
            raise ValueError('Named external GET endpoint is not configured')
        entry = configuration['endpoints'][name]
        _object(entry, 'GET endpoint', {'url', 'provider_id', 'request_id', 'credential_env', 'allow_loopback_http', 'timeout_seconds'})
        if entry['provider_id'] != binding['payload']['provider_id'] or entry['request_id'] != binding['payload']['request_id']:
            raise ValueError('Trusted GET endpoint binds another exact provider/request')
        url = _text(entry['url'], 'Configured GET URL', limit=2048)
        if any(c.isspace() for c in url):
            raise ValueError('Configured GET URL cannot contain whitespace')
        try:
            parsed = urlsplit(url); port = parsed.port
        except ValueError as exc:
            raise ValueError('Malformed configured GET URL') from exc
        if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.fragment or port is not None and not 1 <= port <= 65535:
            raise ValueError('Configured GET URL must have a supported origin without embedded credentials')
        if parsed.query:
            raise ValueError('External URL query parameters are unsupported; use a fixed credential-free report path')
        if type(entry['allow_loopback_http']) is not bool or type(entry['timeout_seconds']) is not int or not 1 <= entry['timeout_seconds'] <= 30:
            raise ValueError('GET transport requires explicit loopback policy and1–30 second timeout')
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError:
            address = None
        if parsed.scheme == 'http' and not (entry['allow_loopback_http'] and address is not None and address.is_loopback):
            raise ValueError('External GET requires HTTPS except explicit numeric loopback development endpoints')
        if parsed.scheme == 'https' and entry['allow_loopback_http']:
            raise ValueError('Loopback development policy is only for explicit HTTP loopback endpoints')
        if address is not None and parsed.scheme == 'https' and not address.is_global:
            raise ValueError('HTTPS external endpoint address must be public')
        env_name, credential = entry['credential_env'], None
        if env_name is not None:
            if not isinstance(env_name, str) or not _ENV.fullmatch(env_name) or env_name in {'HOME', 'PATH', 'PWD', 'USER', 'SHELL'} or env_name.startswith(('CODEX_', 'OPENAI_', 'AZURE_', 'LD_', 'PYTHON', 'GIT_')):
                raise ValueError('Provider credential requires an explicit application environment name')
            credential = os.environ.get(env_name)
            if not credential:
                raise ValueError('Configured provider credential environment binding is missing')
            _text(credential, 'Configured provider credential', limit=4096)
            if not credential.isascii() or any(c.isspace() for c in credential):
                raise ValueError('Configured provider credential must be ASCII without whitespace')
            if credential in url:
                raise ValueError('Configured provider credentials cannot appear in an external URL')
        return entry, parsed, credential, hashlib.sha256(raw).hexdigest()

    def _get(self, binding):
        entry, parsed, credential, config_hash = self._transport(binding)
        port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        if parsed.scheme == 'https':
            try:
                addresses = socket.getaddrinfo(parsed.hostname, port, type=socket.SOCK_STREAM)
            except OSError as exc:
                raise ValueError('External endpoint resolution failed') from exc
            if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
                raise ValueError('External HTTPS endpoint must resolve only to public addresses')
            target = addresses[0][4][0]
            connection = http.client.HTTPSConnection(parsed.hostname, port, timeout=entry['timeout_seconds'], context=ssl.create_default_context())
            # Pin the vetted network address while keeping certificate/SNI checks
            # against the configured hostname. Environment HTTP proxies are unused.
            def connect():
                stream = socket.create_connection((target, port), entry['timeout_seconds'])
                try:
                    connection.sock = connection._context.wrap_socket(stream, server_hostname=parsed.hostname)
                except BaseException:
                    stream.close(); raise
            connection.connect = connect
        else:
            connection = http.client.HTTPConnection(parsed.hostname, port, timeout=entry['timeout_seconds'])
        headers = {'Accept': 'text/csv' if binding['payload']['input_snapshot']['profile'] == 'lab_report_csv' else 'application/json',
                   'Accept-Encoding': 'identity', 'User-Agent': 'POLYFORGE-service-exchange/0.1'}
        if credential is not None:
            headers['Authorization'] = 'Bearer ' + credential
        target_path = (parsed.path or '/') + ('?' + parsed.query if parsed.query else '')
        limit = binding['payload']['input_snapshot']['max_response_bytes']
        try:
            deadline = time.monotonic()+entry['timeout_seconds']
            connection.connect()
            connection.sock = _DeadlineSocket(connection.sock, deadline)
            connection.request('GET', target_path, headers=headers)
            response = connection.getresponse()
            if 300 <= response.status < 400:
                raise ValueError('External GET redirects are refused')
            if response.status != 200:
                raise ValueError('External GET returned unsupported HTTP status ' + str(response.status))
            lengths = response.headers.get_all('Content-Length', [])
            if len(lengths) > 1 or lengths and (not lengths[0].isdigit() or int(lengths[0]) > limit):
                raise ValueError('External GET response Content-Length exceeds its budget or is ambiguous')
            if lengths and response.headers.get('Transfer-Encoding') is not None:
                raise ValueError('External GET has ambiguous response framing')
            if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                raise ValueError('Compressed external GET responses are unsupported')
            raw = response.read(limit+1)
            if len(raw) > limit or lengths and len(raw) != int(lengths[0]):
                raise ValueError('External GET body exceeds its budget or declared size')
            metadata = {}
            for header, key in (('ETag', 'etag'), ('Last-Modified', 'last_modified')):
                values = response.headers.get_all(header, [])
                if len(values) > 1:
                    raise ValueError('Duplicate external response identity header')
                value = values[0] if values else None
                _text(value, 'Response identity header', nullable=True, limit=1024)
                metadata[key] = value
            if metadata['last_modified'] is not None:
                try:
                    stamp = parsedate_to_datetime(metadata['last_modified'])
                    if stamp.tzinfo is None:
                        raise ValueError('Header time lacks timezone')
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError('Invalid Last-Modified response header') from exc
            if credential is not None and (credential.encode() in raw or any(value is not None and credential in value for value in metadata.values())):
                raise ValueError('Provider response echoes configured credentials; refusing retention')
            origin = parsed.scheme+'://'+('['+parsed.hostname+']' if ':' in parsed.hostname else parsed.hostname)+':'+str(port)
            metadata.update(transport='trusted_fixed_GET', transport_config_name=binding['payload']['input_snapshot']['transport_config_name'],
                config_sha256=config_hash, endpoint_origin=origin, credential_env_name=entry['credential_env'],
                http_status=200, captured_at=datetime.now(timezone.utc).isoformat(), capture_semantics='local_http_receipt')
            return raw, metadata
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            raise ValueError('External GET transport failed') from exc
        finally:
            connection.close()

    def _artifact(self, raw, name, binding, normalized=False):
        sha = hashlib.sha256(raw).hexdigest()
        role = 'normalized_external_report' if normalized else 'original_external_response'
        for record in self.ledger.list('evidence_artifact'):
            p = record['payload']
            if record['parents'] == [binding['id']] and p.get('sha256') == sha and p.get('content_role') == role:
                self._ref(record['id'], 'evidence_artifact'); self.artifacts.require_use(record['id'], 'research')
                if self.artifacts.read(record['id']) != raw:
                    raise ValueError('Retained external response differs from original bytes')
                return record
        return self.artifacts.put(raw, name, 'application/json' if normalized or name.endswith('.json') else 'text/csv',
            [binding['id']], {'nature': derived_nature(self.ledger, [binding['id']], default='reported'),
             'permitted_uses': ['research'], 'content_role': role})

    def _complete(self, binding, raw, metadata, purpose, original=None):
        parsed = self._parse(binding, raw)
        if parsed['source_timestamp'] is not None and _timestamp(parsed['source_timestamp'], 'Source') > _timestamp(metadata['captured_at'], 'Capture'):
            parsed['warnings'].append({'code': 'source_timestamp_after_capture'})
        profile = binding['payload']['input_snapshot']['profile']
        with self.ledger.transaction():
            original = original or self._artifact(raw, 'external-response.'+('csv' if profile.endswith('csv') else 'json'), binding)
            parents = [binding['id'], original['id']]; normalized = report = None
            if parsed['report_profile']:
                normalized = self._artifact(canonical(parsed['document']).encode(), 'external-response-normalized.json', binding, True)
                report = self.service.external_services.intake({'request_id': binding['payload']['request_id'],
                    'structured_artifact_id': normalized['id'], 'original_report_artifact_id': original['id'], 'purpose': purpose})
                self._ref(report['id'], 'external_service_report')
                parents += [normalized['id'], report['id']]
            result = {'schema': 'polyforge.external_exchange_receipt/0.1', 'binding_id': binding['id'],
                'binding_hash': binding['hash'], 'request_id': binding['payload']['request_id'],
                'provider_id': binding['payload']['provider_id'], 'definition_id': binding['payload']['definition_id'],
                'batch_id': binding['payload']['batch_id'], 'profile': profile,
                'status': 'reported_unverified' if parsed['report_profile'] else 'status_received_unverified',
                'original_response_artifact_id': original['id'], 'original_sha256': hashlib.sha256(raw).hexdigest(),
                'normalized_report_artifact_id': None if normalized is None else normalized['id'],
                'normalized_report_sha256': None if normalized is None else normalized['payload']['sha256'],
                'report_id': None if report is None else report['id'],
                'report_hash': None if report is None else report['hash'],
                'source_timestamp': parsed['source_timestamp'], 'issued_on': parsed['issued_on'],
                'capture_timestamp': metadata['captured_at'], 'capture_semantics': metadata['capture_semantics'],
                'transport_metadata': metadata, 'warnings': parsed['warnings'],
                'parsed_response': parsed['document'], 'read_only_retrieval_performed': metadata['transport'] == 'trusted_fixed_GET',
                'parser_identity': {'revision': REVISION, 'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
                'unknown_fields_policy': 'reject_unrecognized_fields_preserve_explicit_nulls',
                'source_authentication_status': 'unestablished'}
            payload, parents = self._payload(result, parents, purpose)
            record = self.ledger.append('external_exchange_receipt', payload, parents)
            return {'record': record, 'result': record['payload']}

    @staticmethod
    def _input(data, fields):
        if not isinstance(data, dict) or not set(fields) <= set(data) or set(data)-set(fields)-{'purpose'}:
            raise ValueError('External exchange operation requires its exact input fields')
        p = deepcopy(data); p.setdefault('purpose', 'research')
        return p

    def pull(self, data):
        p = self._input(data, {'binding_id'}); binding = self._frozen(p['binding_id'], p['purpose'])
        raw, metadata = self._get(binding)
        return self._complete(binding, raw, metadata, p['purpose'])

    def import_response(self, data):
        p = self._input(data, {'binding_id', 'artifact_id'}); binding = self._frozen(p['binding_id'], p['purpose'])
        artifact = self._ref(p['artifact_id'], 'evidence_artifact'); self._tree([artifact['id']], p['purpose'])
        self._source_scope([binding['id'], artifact['id']], self._ref(binding['payload']['request_id'], 'external_service_request'), p['purpose'])
        if artifact['payload']['size_bytes'] > binding['payload']['input_snapshot']['max_response_bytes']:
            raise ValueError('Imported external response exceeds the bound byte budget')
        raw = self.artifacts.read(artifact['id'])
        metadata = {'transport': 'retained_artifact_import', 'transport_config_name': None,
            'config_sha256': None, 'endpoint_origin': None, 'credential_env_name': None, 'http_status': None,
            'etag': None, 'last_modified': None, 'captured_at': artifact['created_at'], 'capture_semantics': 'artifact_retention'}
        return self._complete(binding, raw, metadata, p['purpose'], artifact)

    def verify(self, data):
        p = self._input(data, {'receipt_id'}); receipt = self._ref(p['receipt_id'], 'external_exchange_receipt')
        self._tree([receipt['id']], p['purpose']); r = receipt['payload']
        binding = self._frozen(r['binding_id'], p['purpose'])
        self._source_scope([receipt['id']], self._ref(binding['payload']['request_id'], 'external_service_request'), p['purpose'])
        original = self._ref(r['original_response_artifact_id'], 'evidence_artifact')
        self.artifacts.require_use(original['id'], p['purpose']); raw = self.artifacts.read(original['id'])
        parsed = self._parse(binding, raw)
        metadata = r['transport_metadata']
        _object(metadata, 'Retained transport metadata', {'transport', 'transport_config_name', 'config_sha256',
            'endpoint_origin', 'credential_env_name', 'http_status', 'etag', 'last_modified', 'captured_at', 'capture_semantics'})
        capture = _timestamp(metadata['captured_at'], 'Capture')
        for field in ('etag', 'last_modified'):
            _text(metadata[field], 'Retained response identity header', nullable=True, limit=1024)
        if metadata['transport'] not in ('trusted_fixed_GET', 'retained_artifact_import'):
            raise ValueError('Unsupported retained exchange transport')
        if metadata['transport'] == 'trusted_fixed_GET':
            if (metadata['transport_config_name'] != binding['payload']['input_snapshot']['transport_config_name']
                    or not isinstance(metadata['config_sha256'], str)
                    or not re.fullmatch(r'[a-f0-9]{64}', metadata['config_sha256'])
                    or metadata['http_status'] != 200 or metadata['capture_semantics'] != 'local_http_receipt'):
                raise ValueError('Retained GET metadata differs from its fixed transport binding')
            _text(metadata['endpoint_origin'], 'Retained endpoint origin')
            name = _text(metadata['credential_env_name'], 'Retained credential environment name', nullable=True)
            if name is not None and not _ENV.fullmatch(name):
                raise ValueError('Invalid retained credential environment name')
        elif (any(metadata[field] is not None for field in ('transport_config_name', 'config_sha256', 'endpoint_origin',
                    'credential_env_name', 'http_status', 'etag', 'last_modified'))
                or metadata['capture_semantics'] != 'artifact_retention' or metadata['captured_at'] != original['created_at']):
            raise ValueError('Retained artifact-import metadata differs from original retention')
        if parsed['source_timestamp'] is not None and _timestamp(parsed['source_timestamp'], 'Source') > capture:
            parsed['warnings'].append({'code': 'source_timestamp_after_capture'})
        parents = [binding['id'], original['id']]
        structured = report = None
        if parsed['report_profile']:
            structured = self._ref(r['normalized_report_artifact_id'], 'evidence_artifact')
            report = self._ref(r['report_id'], 'external_service_report'); report_data = report['payload']
            self.artifacts.require_use(structured['id'], p['purpose'])
            normalized = self.artifacts.read(structured['id'])
            if normalized != canonical(parsed['document']).encode() or r['normalized_report_sha256'] != hashlib.sha256(normalized).hexdigest():
                raise ValueError('External normalized report cannot reproduce original response')
            checks = {'request_id': binding['payload']['request_id'], 'provider_id': binding['payload']['provider_id'],
                'definition_id': binding['payload']['definition_id'], 'batch_id': binding['payload']['batch_id'],
                'structured_artifact_id': structured['id'], 'original_report_artifact_id': original['id'],
                'structured_sha256': structured['payload']['sha256'], 'original_report_sha256': original['payload']['sha256'],
                'report_identifier': parsed['document']['report_identifier'], 'issued_on': parsed['document']['issued_on'],
                'measurements': parsed['document']['measurements'], 'status': 'reported_unverified'}
            if any(report_data.get(key) != value for key, value in checks.items()) or r['report_hash'] != report['hash']:
                raise ValueError('Existing report intake binding differs from exact original response')
            parents += [structured['id'], report['id']]
        elif any(r[key] is not None for key in ('normalized_report_artifact_id', 'normalized_report_sha256', 'report_id', 'report_hash')):
            raise ValueError('Status responses cannot impersonate report intake')
        expected = {'binding_hash': binding['hash'], 'request_id': binding['payload']['request_id'],
            'provider_id': binding['payload']['provider_id'], 'definition_id': binding['payload']['definition_id'],
            'batch_id': binding['payload']['batch_id'], 'profile': binding['payload']['input_snapshot']['profile'],
            'status': 'reported_unverified' if parsed['report_profile'] else 'status_received_unverified',
            'original_sha256': hashlib.sha256(raw).hexdigest(), 'parsed_response': parsed['document'],
            'source_timestamp': parsed['source_timestamp'], 'issued_on': parsed['issued_on'], 'warnings': parsed['warnings'],
            'capture_timestamp': metadata['captured_at'], 'capture_semantics': metadata['capture_semantics'],
            'read_only_retrieval_performed': metadata['transport'] == 'trusted_fixed_GET',
            'parser_identity': {'revision': REVISION, 'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
            'unknown_fields_policy': 'reject_unrecognized_fields_preserve_explicit_nulls',
            'source_authentication_status': 'unestablished'}
        expected.update(schema='polyforge.external_exchange_receipt/0.1', binding_id=binding['id'],
            original_response_artifact_id=original['id'],
            normalized_report_artifact_id=None if structured is None else structured['id'],
            normalized_report_sha256=None if structured is None else structured['payload']['sha256'],
            report_id=None if report is None else report['id'], report_hash=None if report is None else report['hash'],
            transport_metadata=deepcopy(metadata))
        expected, expected_parents = self._payload(expected, parents, p['purpose'])
        if canonical(r) != canonical(expected) or receipt['parents'] != expected_parents:
            raise ValueError('External exchange receipt cannot reproduce original response and bindings')
        value, links = self._payload({'schema': 'polyforge.external_exchange_verification/0.1',
            'receipt_id': receipt['id'], 'receipt_hash': receipt['hash'], 'binding_id': binding['id'],
            'status': 'verified_computation', 'verified_result_digest': digest(r),
            'network_contacted': False, 'report_intake_reexecuted': False,
            'verification_scope': 'retained_response_parsing_and_scope_not_provider_authenticity'}, [receipt['id']], p['purpose'])
        record = self.ledger.append('external_exchange_verification', value, links)
        return {'record': record, 'result': record['payload']}

    def operate(self, operation, data):
        if operation not in OPERATIONS:
            raise ValueError('Unsupported external exchange operation')
        return {'pull_external_response': self.pull, 'import_external_response': self.import_response,
                'verify_external_exchange': self.verify}[operation](data)

    def state(self):
        selected = os.environ.get('POLYFORGE_EXCHANGE_CONFIG')
        return {'schema': REVISION, 'transport_configured': bool(selected and Path(selected).is_file()),
            'transport_policy': 'trusted_fixed_GET_only', 'collections': {kind: self.ledger.list(kind) for kind in
            ('external_exchange_binding', 'external_exchange_receipt', 'external_exchange_verification')}, **FLAGS}
