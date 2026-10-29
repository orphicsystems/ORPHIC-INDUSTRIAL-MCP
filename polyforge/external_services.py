"""Source-linked outsourced development drafts and reported laboratory evidence.

These records neither contact a provider nor authenticate accreditation, create
physical observations, qualify an assembly, place an order, or retrain a model.
"""
from copy import deepcopy
from datetime import date
import base64
import hashlib
import io
import json
import math
import re
import zipfile

from .ledger import canonical, digest
from .materials import convert_feature_quantity, derived_nature, require_use

KINDS = frozenset({'external_service_provider', 'development_batch', 'external_service_request',
                   'external_service_quote', 'external_service_review'})
OPERATIONS = frozenset({'prepare_external_service_packet', 'intake_external_service_report',
                        'assess_external_service_report'})
REVISION = 'polyforge.external_services/0.1'
REPORT_SCHEMA = 'polyforge.external_service_report/0.1'
SERVICES = {'compounding', 'testing', 'moulding'}
SOURCES = {'source', 'claim', 'evidence_artifact'}
STATES = {'planned', 'prepared', 'dispatched', 'received', 'consumed', 'returned', 'unknown'}
MAX_PACKET = 16 * 1024 * 1024
MAX_REPORT = 1024 * 1024


def text(value, name, maximum=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(name + ' needs bounded nonblank text')
    return value


def obj(value, name, maximum=32):
    if not isinstance(value, dict) or len(value) > maximum:
        raise ValueError(name + ' needs a bounded object')
    if len(canonical(value)) > 16000:
        raise ValueError(name + ' exceeds its context budget')
    return value


def number(value, name, minimum=None, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not -1e15 <= value <= 1e15:
        raise ValueError(name + ' must be finite bounded numeric data')
    if not math.isfinite(value) or minimum is not None and value < minimum or positive and value <= 0:
        raise ValueError(name + ' is outside its domain')
    return float(value)


def ids(value, name, required=False, maximum=64):
    if (not isinstance(value, list) or len(value) > maximum or required and not value or
            any(not isinstance(key, str) or not key for key in value) or len(set(value)) != len(value)):
        raise ValueError(name + ' needs bounded distinct IDs')
    return value


def day(value, name, nullable=False):
    if value is None and nullable:
        return None
    try:
        if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
            raise ValueError('Date format')
        return date.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(name + ' needs an ISO calendar date') from exc


def known(value):
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip().lower() not in {'', 'unknown', 'unreported', 'n/a'}
    if isinstance(value, dict):
        return bool(value) and all(known(item) for item in value.values())
    if isinstance(value, list):
        return bool(value) and all(known(item) for item in value)
    return True


def context(value, name):
    return None if value is None else deepcopy(obj(value, name))


def limits():
    return {'qualification': 'NOT_QUALIFIED', 'production_authorized': False,
            'physical_authenticity_established': False, 'accreditation_authenticated': False,
            'external_action_performed': False, 'order_placed': False, 'message_sent': False,
            'machine_write_enabled': False, 'automatic_retraining_performed': False}


def convert(value, source, target, kind='generic'):
    number(value, 'measurement quantity')
    if source == target and source not in {'C', 'K', 'degC', '°C'}:
        text(source, 'unit', 80)
        return float(value)
    return convert_feature_quantity(value, source, target, kind)


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate report JSON keys are ambiguous')
        result[key] = value
    return result


class ExternalServices:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    def ref(self, key, kinds=None):
        record = self.ledger.get(text(key, 'Record ID'))
        if kinds and record['kind'] not in ({kinds} if isinstance(kinds, str) else kinds):
            raise ValueError('External-service reference has the wrong record kind')
        return record

    def sources(self, values):
        return [self.ref(key, SOURCES)['id'] for key in ids(values, 'source_ids', True)]

    def retain(self, kind, payload, parents, purpose):
        parents = list(dict.fromkeys(parents))
        require_use(self.ledger, parents, purpose)
        payload = dict(payload, revision=REVISION, purpose=purpose,
                       nature=derived_nature(self.ledger, parents, default='reported'), **limits())
        return self.ledger.append(kind, payload, parents)

    def record(self, kind, data, parents=None):
        if kind not in KINDS or not isinstance(data, dict):
            raise ValueError('Unsupported external-service record/input')
        data = deepcopy(data)
        canonical(data)
        purpose = text(data.get('purpose', 'research'), 'Purpose', 100)
        links = self.sources(data.get('source_ids')) + ids(parents or [], 'parents')
        common = {'source_ids', 'purpose'}
        if kind == 'external_service_provider':
            if set(data) - common - {'name', 'services', 'accreditation_claims'}:
                raise ValueError('Unsupported provider fields')
            text(data.get('name'), 'Provider name')
            services = ids(data.get('services'), 'services', True, 3)
            if set(services) - SERVICES:
                raise ValueError('Provider services must be compounding, testing or moulding')
            claims = data.get('accreditation_claims', [])
            if not isinstance(claims, list) or len(claims) > 16:
                raise ValueError('At most16 source-declared accreditation claims')
            for claim in claims:
                if not isinstance(claim, dict) or set(claim) != {'standard', 'scope_artifact_id', 'valid_from', 'valid_until', 'methods'}:
                    raise ValueError('Accreditation claim needs standard, scope artifact, dates and exact methods')
                text(claim['standard'], 'Claimed standard', 200)
                links.append(self.ref(claim['scope_artifact_id'], 'evidence_artifact')['id'])
                start = day(claim['valid_from'], 'Accreditation valid_from', True)
                end = day(claim['valid_until'], 'Accreditation valid_until', True)
                if start and end and start > end:
                    raise ValueError('Accreditation dates must be ordered')
                methods = claim['methods']
                if not isinstance(methods, list) or not 1 <= len(methods) <= 32:
                    raise ValueError('Accreditation claim needs1–32 exact method scopes')
                for method in methods:
                    if not isinstance(method, dict) or set(method) != {'method_revision', 'scope'}:
                        raise ValueError('Accreditation method needs exact revision and scope')
                    text(method['method_revision'], 'Accredited method', 200)
                    context(method['scope'], 'Accreditation scope')
            data.update(accreditation_claims=claims, status='source_declared_profile', provider_availability_verified=False,
                        accreditation_status='source_declared_unverified')
        elif kind == 'development_batch':
            if set(data) - common - {'name', 'definition_id', 'quantity_kg', 'samples', 'parent_batch_id', 'lot_id'}:
                raise ValueError('Unsupported development batch fields')
            text(data.get('name'), 'Batch name')
            definition = self.ref(data.get('definition_id'), 'material_definition')
            links.append(definition['id'])
            quantity = number(data.get('quantity_kg'), 'Batch quantity_kg', positive=True)
            if quantity > 1e6:
                raise ValueError('Batch quantity exceeds bounded development scope')
            samples = data.get('samples')
            if not isinstance(samples, list) or not 1 <= len(samples) <= 64:
                raise ValueError('Batch needs1–64 declared samples')
            names = set()
            for sample in samples:
                if not isinstance(sample, dict) or set(sample) != {'sample_id', 'state', 'quantity_kg'}:
                    raise ValueError('Sample needs local ID, declared state and nullable kg')
                key = text(sample['sample_id'], 'Sample ID', 100)
                if key in names or sample['state'] not in STATES:
                    raise ValueError('Sample IDs must be unique and states explicit')
                names.add(key)
                if sample['quantity_kg'] is not None:
                    number(sample['quantity_kg'], 'Sample quantity', minimum=0)
            if sum(sample['quantity_kg'] or 0 for sample in samples) > quantity + 1e-9:
                raise ValueError('Known sample quantities exceed batch mass')
            if data.get('parent_batch_id') is not None:
                parent = self.ref(data['parent_batch_id'], 'development_batch')
                links.append(parent['id'])
                if parent['payload']['definition_id'] != definition['id'] or quantity > parent['payload']['quantity_kg']:
                    raise ValueError('Child batch must preserve exact definition and not exceed parent mass')
                if data.get('lot_id') is not None and parent['payload'].get('lot_id') not in (None, data['lot_id']):
                    raise ValueError('Child batch lot differs from parent')
            if data.get('lot_id') is not None:
                lot = self.ref(data['lot_id'], 'lot')
                links.append(lot['id'])
                if definition['payload'].get('grade_id') != lot['payload']['grade_id']:
                    raise ValueError('A batch lot needs the exact definition grade binding')
            data.update(status='declared_development_batch', inventory_reservation_performed=False)
        elif kind == 'external_service_request':
            allowed = common | {'name', 'provider_id', 'service', 'definition_id', 'batch_id', 'sample_ids',
                'quantity_kg', 'methods', 'terms', 'disclosure_artifact_ids', 'accreditation_required', 'status'}
            if set(data) - allowed:
                raise ValueError('Unsupported external service request fields')
            text(data.get('name'), 'Request name')
            provider = self.ref(data.get('provider_id'), 'external_service_provider')
            definition = self.ref(data.get('definition_id'), 'material_definition')
            batch = self.ref(data.get('batch_id'), 'development_batch')
            links.extend([provider['id'], definition['id'], batch['id']])
            if data.get('service') not in provider['payload']['services']:
                raise ValueError('Requested service is not declared by this provider')
            if batch['payload']['definition_id'] != definition['id']:
                raise ValueError('Request batch and exact material definition differ')
            samples = ids(data.get('sample_ids'), 'Requested sample IDs', True)
            available = {sample['sample_id']: sample for sample in batch['payload']['samples']}
            if set(samples) - set(available):
                raise ValueError('Request sample is outside exact batch')
            quantity = number(data.get('quantity_kg'), 'Requested quantity_kg', positive=True)
            if quantity > batch['payload']['quantity_kg'] or sum(available[key]['quantity_kg'] or 0 for key in samples) > quantity + 1e-9:
                raise ValueError('Requested sample/batch quantities differ')
            if type(data.get('accreditation_required')) is not bool:
                raise ValueError('accreditation_required must be explicitly true or false')
            if data.get('status', 'quote_only') not in {'draft', 'quote_only'}:
                raise ValueError('External requests remain draft or quote_only')
            methods = data.get('methods')
            if not isinstance(methods, list) or not 1 <= len(methods) <= 32:
                raise ValueError('Request needs1–32 exact method/condition specifications')
            seen = set()
            for method in methods:
                if not isinstance(method, dict) or set(method) - {'id', 'property', 'method_revision', 'unit', 'quantity_kind', 'conditions', 'scope', 'min', 'max'}:
                    raise ValueError('Unsupported requested method fields')
                for field in ('id', 'property', 'method_revision', 'unit'):
                    text(method.get(field), 'Method ' + field, 200)
                if method['id'] in seen:
                    raise ValueError('Requested method IDs must be unique')
                seen.add(method['id'])
                if 'conditions' not in method or 'scope' not in method:
                    raise ValueError('Method conditions/scope require explicit object or null')
                context(method['conditions'], 'Requested conditions')
                context(method['scope'], 'Requested scope')
                kind_name = method.get('quantity_kind', 'generic')
                if kind_name not in {'generic', 'absolute_temperature', 'temperature_interval'}:
                    raise ValueError('Unsupported method quantity kind')
                if method['unit'] in {'C', 'K', 'degC', '°C'} and kind_name == 'generic':
                    raise ValueError('Temperature methods need an explicit quantity kind')
                for field in ('min', 'max'):
                    if field in method:
                        number(method[field], 'Requested ' + field)
                        if kind_name == 'absolute_temperature':
                            convert(method[field], method['unit'], method['unit'], kind_name)
                if method.get('min', -1e15) > method.get('max', 1e15):
                    raise ValueError('Requested criterion bounds must be ordered')
            terms = obj(data.get('terms'), 'Source-linked service terms')
            if set(terms) != {'confidentiality', 'ownership', 'cleanout', 'residual_return'}:
                raise ValueError('Declare confidentiality, ownership, cleanout and residual-return terms')
            for label, term in terms.items():
                if not isinstance(term, dict) or set(term) != {'text', 'source_id'}:
                    raise ValueError('Each term needs text and one retained source')
                text(term['text'], label + ' term', 4000)
                links.append(self.ref(term['source_id'], SOURCES)['id'])
            disclosure = ids(data.get('disclosure_artifact_ids'), 'Disclosure artifact allowlist', maximum=32)
            links.extend(self.ref(key, 'evidence_artifact')['id'] for key in disclosure)
            data.update(status=data.get('status', 'quote_only'), terms_authenticity_established=False)
        elif kind == 'external_service_quote':
            allowed = common | {'request_id', 'quote_reference', 'quoted_on', 'valid_until',
                'minimum_quantity_kg', 'minimum_samples', 'price_amount', 'currency', 'price_basis', 'turnaround_days'}
            if set(data) - allowed:
                raise ValueError('Unsupported external quote fields')
            request = self.ref(data.get('request_id'), 'external_service_request')
            links.append(request['id'])
            text(data.get('quote_reference'), 'Supplier quote reference', 200)
            quoted = day(data.get('quoted_on'), 'quoted_on')
            until = day(data.get('valid_until'), 'Quote valid_until', True)
            if until and until < quoted:
                raise ValueError('Quote validity ends before its issue date')
            required = {'minimum_quantity_kg', 'minimum_samples', 'price_amount', 'currency', 'price_basis', 'turnaround_days', 'valid_until'}
            if not required <= set(data):
                raise ValueError('Unknown quote minimum, price, currency, turnaround and validity require explicit nulls')
            for field in ('minimum_quantity_kg', 'price_amount', 'turnaround_days'):
                if data[field] is not None:
                    number(data[field], field, minimum=0)
            minimum_samples = data['minimum_samples']
            if minimum_samples is not None and (type(minimum_samples) is not int or not 0 <= minimum_samples <= 1000000):
                raise ValueError('minimum_samples needs a bounded nonnegative integer or null')
            if data['currency'] is not None and (not isinstance(data['currency'], str) or not re.fullmatch(r'[A-Z]{3}', data['currency'])):
                raise ValueError('Quote currency needs an explicit three-letter code or null')
            if data['price_basis'] not in {'total', 'per_kg', 'per_sample', 'unknown'}:
                raise ValueError('Quote price basis must be explicit')
            if data['price_amount'] is not None and (data['currency'] is None or data['price_basis'] == 'unknown'):
                raise ValueError('A known quote price needs currency and basis')
            checks = [None if data['minimum_quantity_kg'] is None else request['payload']['quantity_kg'] >= data['minimum_quantity_kg'],
                      None if minimum_samples is None else len(request['payload']['sample_ids']) >= minimum_samples]
            data.update(provider_id=request['payload']['provider_id'], status='source_declared_quote',
                minimum_status='below_supplier_minimum' if False in checks else 'unknown' if None in checks else 'meets_declared_minimum',
                price_authenticity_established=False)
        else:
            if set(data) - common - {'report_id', 'reviewer', 'reviewed_on', 'report_authenticity', 'accreditation_authenticity', 'rationale'}:
                raise ValueError('Unsupported responsible review fields')
            report = self.ref(data.get('report_id'), 'external_service_report')
            links.append(report['id'])
            text(data.get('reviewer'), 'Responsible reviewer', 200)
            text(data.get('rationale'), 'Review rationale', 4000)
            reviewed = day(data.get('reviewed_on'), 'reviewed_on')
            if reviewed < day(report['payload']['issued_on'], 'Report issue date'):
                raise ValueError('Responsible review precedes the report')
            for field in ('report_authenticity', 'accreditation_authenticity'):
                if data.get(field) not in {'accepted', 'unconfirmed', 'rejected'}:
                    raise ValueError('Review needs explicit accepted/unconfirmed/rejected dispositions')
            data.update(status='responsible_manual_review_declared', reviewer_identity_authenticated=False)
        return self.retain(kind, data, links, purpose)

    def packet(self, data):
        if set(data) - {'request_id', 'artifact_ids', 'format', 'disclosure_use', 'purpose'}:
            raise ValueError('Unsupported packet inputs')
        purpose = text(data.get('purpose', 'research'), 'Purpose', 100)
        use = text(data.get('disclosure_use'), 'Explicit disclosure use', 100)
        request = self.ref(data.get('request_id'), 'external_service_request')
        selected = ids(data.get('artifact_ids'), 'Selected attachment IDs', maximum=32)
        if set(selected) - set(request['payload']['disclosure_artifact_ids']):
            raise ValueError('Packet selection exceeds the request disclosure artifact allowlist')
        fmt = data.get('format', 'json')
        if fmt not in {'json', 'zip'}:
            raise ValueError('Service packet format must be json or zip')
        parents = [request['id']] + selected
        require_use(self.ledger, parents, purpose)
        require_use(self.ledger, selected, use)
        attachments = [self.ref(key, 'evidence_artifact') for key in selected]
        if sum(a['payload']['size_bytes'] for a in attachments) > MAX_PACKET:
            raise ValueError('Selected service packet attachments exceed16MiB')
        p = request['payload']
        manifest = {'schema': 'polyforge.external_service_packet/0.1', 'request_id': request['id'], 'request_hash': request['hash'],
            'provider_id': p['provider_id'], 'service': p['service'], 'definition_id': p['definition_id'], 'batch_id': p['batch_id'],
            'sample_ids': p['sample_ids'], 'quantity_kg': p['quantity_kg'], 'methods': p['methods'], 'terms': p['terms'],
            'disclosure_use': use, 'attachments': [], 'formula_or_ancestor_expansion_performed': False,
            'send_authorized': False, 'order_placed': False}
        blobs = []
        for index, artifact in enumerate(attachments):
            raw = self.artifacts.read(artifact['id'])
            descriptor = {key: artifact['payload'][key] for key in ('sha256', 'filename', 'media_type', 'size_bytes')}
            descriptor.update(artifact_id=artifact['id'], path='attachments/' + str(index).zfill(4) + '.bin')
            manifest['attachments'].append(descriptor)
            blobs.append(raw)
        if fmt == 'json':
            for descriptor, raw in zip(manifest['attachments'], blobs):
                descriptor['content_base64'] = base64.b64encode(raw).decode('ascii')
            content = canonical(manifest).encode()
        else:
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
                archive.writestr(zipfile.ZipInfo('manifest.json'), canonical(manifest).encode())
                for descriptor, raw in zip(manifest['attachments'], blobs):
                    archive.writestr(zipfile.ZipInfo(descriptor['path']), raw)
            content = stream.getvalue()
        with self.ledger.transaction():
            nature = derived_nature(self.ledger, parents, default='reported')
            artifact = self.artifacts.put(content, 'external-service-packet.' + fmt,
                'application/zip' if fmt == 'zip' else 'application/json', parents,
                {'nature': nature, 'capture_channel': 'transformation', 'permitted_uses': [purpose]})
            return self.retain('external_service_packet', {'schema': manifest['schema'], 'status': 'prepared_not_sent',
                'request_id': request['id'], 'packet_artifact_id': artifact['id'], 'packet_sha256': artifact['payload']['sha256'],
                'selected_artifact_ids': selected, 'disclosure_use': use, 'format': fmt,
                'formula_or_ancestor_expansion_performed': False, 'input_digest': digest(data)}, parents + [artifact['id']], purpose)

    def intake(self, data):
        if set(data) - {'request_id', 'structured_artifact_id', 'original_report_artifact_id', 'purpose'}:
            raise ValueError('Unsupported report intake fields')
        purpose = text(data.get('purpose', 'research'), 'Purpose', 100)
        request = self.ref(data.get('request_id'), 'external_service_request')
        structured = self.ref(data.get('structured_artifact_id'), 'evidence_artifact')
        original = self.ref(data.get('original_report_artifact_id'), 'evidence_artifact')
        parents = list(dict.fromkeys([request['id'], structured['id'], original['id']]))
        require_use(self.ledger, parents, purpose)
        if structured['payload']['size_bytes'] > MAX_REPORT or original['payload']['size_bytes'] > MAX_PACKET:
            raise ValueError('Report intake exceeds1MiB structured or16MiB original evidence')
        raw = self.artifacts.read(structured['id'])
        self.artifacts.read(original['id'])
        try:
            report = json.loads(raw, object_pairs_hook=unique_json_object,
                parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite report JSON')))
        except (ValueError, UnicodeError) as exc:
            raise ValueError('External report needs finite UTF-8 structured JSON') from exc
        allowed = {'schema', 'request_id', 'provider_id', 'definition_id', 'batch_id', 'report_identifier', 'issued_on', 'measurements'}
        if not isinstance(report, dict) or set(report) != allowed or report['schema'] != REPORT_SCHEMA:
            raise ValueError('Exact external_service_report/0.1 schema is required')
        p = request['payload']
        for key in ('request_id', 'provider_id', 'definition_id', 'batch_id'):
            expected = request['id'] if key == 'request_id' else p[key]
            if report[key] != expected:
                raise ValueError('External report differs from exact request/provider/definition/batch binding')
        text(report['report_identifier'], 'Provider report identifier', 200)
        issued = day(report['issued_on'], 'Report issued_on')
        measurements = report['measurements']
        if not isinstance(measurements, list) or not 1 <= len(measurements) <= 256:
            raise ValueError('External report needs1–256 measurement rows')
        seen = set()
        criteria = {method['id'] for method in p['methods']}
        for row in measurements:
            fields = {'id', 'sample_id', 'criterion_id', 'property', 'method_revision', 'unit', 'conditions', 'scope',
                      'performed_on', 'value', 'qualifier', 'reported_bound', 'uncertainty', 'uncertainty_unit', 'uncertainty_basis'}
            if not isinstance(row, dict) or set(row) != fields:
                raise ValueError('Measurement rows need exact sample/method/context/value/uncertainty fields, using null for unknowns')
            for key in ('id', 'sample_id', 'criterion_id', 'property', 'method_revision', 'unit'):
                text(row[key], 'Measurement ' + key, 200)
            if row['id'] in seen or row['sample_id'] not in p['sample_ids'] or row['criterion_id'] not in criteria:
                raise ValueError('Measurement row ID, sample or requested criterion binding differs')
            seen.add(row['id'])
            context(row['conditions'], 'Reported conditions')
            context(row['scope'], 'Reported scope')
            performed = day(row['performed_on'], 'Measurement performed_on', True)
            if performed and performed > issued:
                raise ValueError('Measurement date follows report issue date')
            qualifier = row['qualifier']
            if qualifier not in {'=', '<', '>', 'unreported'}:
                raise ValueError('Unknown measurement qualifier')
            if qualifier == '=':
                number(row['value'], 'Reported point value')
                if row['reported_bound'] is not None:
                    raise ValueError('An exact point cannot also be a censor bound')
            elif qualifier in {'<', '>'}:
                if row['value'] is not None:
                    raise ValueError('Censored measurements require a null point value')
                number(row['reported_bound'], 'Reported censor bound')
            elif row['value'] is not None or row['reported_bound'] is not None:
                raise ValueError('Unreported measurement values and bounds must remain null')
            if row['uncertainty'] is not None:
                number(row['uncertainty'], 'Reported uncertainty', minimum=0)
            for key in ('uncertainty_unit', 'uncertainty_basis'):
                if row[key] is not None:
                    text(row[key], key, 500)
        identity = {'request_id': request['id'], 'provider_id': p['provider_id'], 'report_identifier': report['report_identifier']}
        identity_digest = digest(identity)
        content_digest = digest({'structured_artifact_id': structured['id'], 'original_report_artifact_id': original['id'],
            'structured_sha256': structured['payload']['sha256'], 'original_sha256': original['payload']['sha256'], 'purpose': purpose})
        with self.ledger.transaction():
            for existing in self.ledger.list('external_service_report'):
                if existing['payload'].get('report_identity_digest') == identity_digest:
                    if existing['payload'].get('content_digest') != content_digest:
                        raise ValueError('Provider report identity already exists with changed source bytes; retain a new report revision identifier')
                    return existing
            result = self.retain('external_service_report', {'schema': REPORT_SCHEMA, 'status': 'reported_unverified', **identity,
                'definition_id': p['definition_id'], 'batch_id': p['batch_id'], 'sample_ids': p['sample_ids'], 'issued_on': report['issued_on'],
                'structured_artifact_id': structured['id'], 'structured_sha256': structured['payload']['sha256'],
                'original_report_artifact_id': original['id'], 'original_report_sha256': original['payload']['sha256'],
                'measurements': measurements, 'report_identity_digest': identity_digest, 'content_digest': content_digest,
                'report_authenticity_status': 'unestablished', 'input_digest': digest(data)}, parents, purpose)
            for row in measurements:
                self.retain('external_report_measurement', dict(row, report_id=result['id'], request_id=request['id'],
                    provider_id=p['provider_id'], definition_id=p['definition_id'], batch_id=p['batch_id'],
                    classification='reported_external_result', physical_observation_created=False), [result['id']], purpose)
            return result

    def coverage(self, provider, method, performed_on):
        if not known(method['scope']) or performed_on is None:
            return {'status': 'unknown_scope_or_date', 'scope_artifact_ids': []}
        performed = day(performed_on, 'Measurement date')
        matches = []
        for claim in provider['payload']['accreditation_claims']:
            start = day(claim['valid_from'], 'Claim start', True)
            end = day(claim['valid_until'], 'Claim end', True)
            if start is None or end is None or not start <= performed <= end:
                continue
            if any(item['method_revision'] == method['method_revision'] and item['scope'] == method['scope'] for item in claim['methods']):
                matches.append(claim['scope_artifact_id'])
        return {'status': 'source_claim_covers_method_scope_date' if matches else 'no_covering_source_claim',
                'scope_artifact_ids': list(dict.fromkeys(matches)), 'authenticated': False}

    def assess(self, data, retain_result=True):
        if set(data) - {'report_id', 'manual_review_id', 'as_of', 'purpose'}:
            raise ValueError('Unsupported external report assessment fields')
        purpose = text(data.get('purpose', 'research'), 'Purpose', 100)
        report = self.ref(data.get('report_id'), 'external_service_report')
        r = report['payload']
        request = self.ref(r['request_id'], 'external_service_request')
        provider = self.ref(r['provider_id'], 'external_service_provider')
        as_of = day(data.get('as_of'), 'Assessment as_of')
        if day(r['issued_on'], 'Report issue') > as_of:
            raise ValueError('Report is issued after assessment as_of')
        parents = [report['id'], request['id'], provider['id']]
        review = None
        if data.get('manual_review_id') is not None:
            review = self.ref(data['manual_review_id'], 'external_service_review')
            if review['payload']['report_id'] != report['id'] or day(review['payload']['reviewed_on'], 'Review date') > as_of:
                raise ValueError('Manual review has another report or is after as_of')
            parents.append(review['id'])
        require_use(self.ledger, parents, purpose)
        scopes = {claim['scope_artifact_id'] for claim in provider['payload']['accreditation_claims']}
        if sum(self.ref(key, 'evidence_artifact')['payload']['size_bytes'] for key in scopes) > MAX_PACKET:
            raise ValueError('Accreditation scope evidence exceeds16MiB assessment budget')
        # Reverify both retained originals before assessing copied result metadata.
        for key in ('structured_artifact_id', 'original_report_artifact_id'):
            self.artifacts.read(r[key])
        for key in scopes:
            self.artifacts.read(key)
        methods = {method['id']: method for method in request['payload']['methods']}
        results = []
        labels = []
        for measurement in self.ledger.list('external_report_measurement'):
            row = measurement['payload']
            if row['report_id'] != report['id']:
                continue
            parents.append(measurement['id'])
            method = methods[row['criterion_id']]
            reasons = []
            for key in ('property', 'method_revision', 'conditions', 'scope'):
                if row[key] != method[key]:
                    reasons.append(key + '_mismatch')
            if not known(row['conditions']) or not known(row['scope']):
                reasons.append('unknown_conditions_or_scope')
            if row['performed_on'] is None:
                reasons.append('unknown_measurement_date')
            if row['qualifier'] != '=':
                reasons.append('censored_or_missing_point_value')
            if row['uncertainty'] is None or not known(row['uncertainty_basis']) or not known(row['uncertainty_unit']):
                reasons.append('unknown_uncertainty_or_basis')
            value = uncertainty = None
            numeric = 'inconclusive'
            if not reasons:
                try:
                    quantity_kind = method.get('quantity_kind', 'generic')
                    value = convert(row['value'], row['unit'], method['unit'], quantity_kind)
                    interval_kind = 'temperature_interval' if quantity_kind == 'absolute_temperature' else quantity_kind
                    uncertainty = convert(row['uncertainty'], row['uncertainty_unit'], method['unit'], interval_kind)
                    if ('min' in method and value + uncertainty < method['min']) or ('max' in method and value - uncertainty > method['max']):
                        numeric = 'fail'
                    elif ('min' not in method or value - uncertainty >= method['min']) and ('max' not in method or value + uncertainty <= method['max']):
                        numeric = 'pass' if 'min' in method or 'max' in method else 'reported_point_without_limits'
                    else:
                        reasons.append('uncertainty_interval_overlaps_limit')
                except ValueError:
                    reasons.append('incompatible_units')
            coverage = self.coverage(provider, row, row['performed_on'])
            accreditation_ok = not request['payload']['accreditation_required'] or coverage['status'] == 'source_claim_covers_method_scope_date'
            if not accreditation_ok:
                reasons.append('required_accreditation_claim_scope_uncovered')
            review_ok = bool(review and review['payload']['report_authenticity'] == 'accepted' and
                (not request['payload']['accreditation_required'] or review['payload']['accreditation_authenticity'] == 'accepted'))
            # Overlapping acceptance limits do not invalidate an otherwise scoped
            # research point; retain negative and borderline labels without bias.
            blocking = [reason for reason in reasons if reason != 'uncertainty_interval_overlaps_limit']
            eligible = value is not None and uncertainty is not None and not blocking and review_ok
            item = {'measurement_id': measurement['id'], 'criterion_id': row['criterion_id'], 'sample_id': row['sample_id'],
                'numeric_status': numeric, 'value': value, 'uncertainty': uncertainty, 'unit': method['unit'],
                'qualifier': row['qualifier'], 'reported_bound': row['reported_bound'], 'reasons': reasons,
                'claimed_accreditation_coverage': coverage, 'eligible_research_label': eligible}
            results.append(item)
            if eligible:
                labels.append({'measurement_id': measurement['id'], 'report_id': report['id'], 'definition_id': r['definition_id'],
                    'batch_id': r['batch_id'], 'sample_id': row['sample_id'], 'group_id': r['batch_id'], 'property': row['property'],
                    'method_revision': row['method_revision'], 'conditions': row['conditions'], 'scope': row['scope'],
                    'value': value, 'uncertainty': uncertainty, 'unit': method['unit'], 'nature': row['nature'],
                    'classification': 'reported_external_result', 'automatic_training_authorized': False})
        for method in methods.values():
            for sample_id in request['payload']['sample_ids']:
                if not any(item['criterion_id'] == method['id'] and item['sample_id'] == sample_id for item in results):
                    results.append({'measurement_id': None, 'criterion_id': method['id'], 'sample_id': sample_id,
                        'numeric_status': 'inconclusive', 'value': None, 'uncertainty': None, 'unit': method['unit'],
                        'qualifier': 'unreported', 'reported_bound': None, 'reasons': ['requested_result_not_reported'],
                        'eligible_research_label': False})
        parents = list(dict.fromkeys(parents))
        payload = {'schema': 'polyforge.external_service_assessment/0.1',
            'status': 'research_evidence_assessed', 'report_id': report['id'], 'request_id': request['id'],
            'definition_id': r['definition_id'], 'batch_id': r['batch_id'], 'as_of': data['as_of'],
            'manual_review_id': review['id'] if review else None, 'measurements': results, 'eligible_research_labels': labels,
            'report_authenticity_status': 'responsible_manual_' + review['payload']['report_authenticity'] if review else 'unestablished',
            'accreditation_authenticity_status': 'responsible_manual_' + review['payload']['accreditation_authenticity'] if review else 'unestablished',
            'assessment_scope': 'reported_external_research_evidence_only', 'physical_observation_created': False,
            'assembly_qualification_established': False, 'input_digest': digest(data)}
        if not retain_result:
            return payload
        with self.ledger.transaction():
            label_artifact = self.artifacts.put(canonical({'schema': 'polyforge.external_research_labels/0.1',
                'report_id': report['id'], 'definition_id': r['definition_id'], 'batch_id': r['batch_id'],
                'labels': labels, 'automatic_training_authorized': False, 'physical_observation_created': False}).encode(),
                'external-research-labels.json', 'application/json', parents,
                {'nature': derived_nature(self.ledger, parents, default='reported'),
                 'capture_channel': 'transformation', 'permitted_uses': [purpose]})
            return self.retain('external_service_assessment', dict(payload,
                research_labels_artifact_id=label_artifact['id'], research_labels_sha256=label_artifact['payload']['sha256']),
                parents + [label_artifact['id']], purpose)

    def operate(self, operation, data):
        if operation not in OPERATIONS or not isinstance(data, dict):
            raise ValueError('Unsupported external-service operation/input')
        data = deepcopy(data)
        canonical(data)
        record = {'prepare_external_service_packet': self.packet, 'intake_external_service_report': self.intake,
                  'assess_external_service_report': self.assess}[operation](data)
        return {'record': record, 'result': record['payload']}

    def state(self):
        kinds = KINDS | {'external_service_packet', 'external_service_report', 'external_report_measurement', 'external_service_assessment'}
        records = self.ledger.list()
        return {'schema': 'polyforge.external_services_workspace/0.1',
                'collections': {kind: [row for row in records if row['kind'] == kind] for kind in sorted(kinds)}, **limits()}
