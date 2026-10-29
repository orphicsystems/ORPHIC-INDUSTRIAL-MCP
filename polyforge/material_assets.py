"""Retained MaterialX appearance documents, separate from engineering models.

An appearance asset can name an existing material identity. It cannot populate a
physics-model card, establish constitutive properties, or authorize production.
"""
from copy import deepcopy
import hashlib

from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset()
OPERATIONS = frozenset({'inspect_materialx_asset'})
REVISION = 'polyforge.material_assets/0.1'
MAX_XML_BYTES = 1024 * 1024


def text(value, name, maximum=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(name + ' needs bounded nonblank text')
    return value


def record_ids(value):
    if (not isinstance(value, list) or not 1 <= len(value) <= 64 or
            any(not isinstance(key, str) or not key for key in value) or len(set(value)) != len(value)):
        raise ValueError('source_ids needs 1–64 distinct retained record IDs')
    return value


def limits():
    return {'qualification': 'NOT_QUALIFIED', 'engineering_properties_bound': False,
            'solver_parameters_changed': False, 'physical_qualification_established': False,
            'production_authorized': False, 'machine_write_enabled': False,
            'physical_execution_authorized': False}


class MaterialAssets:
    def __init__(self, service, worker=None):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts
        self._worker = worker

    @property
    def worker(self):
        if self._worker is None:
            from .nvidia_worker import NvidiaWorker
            self._worker = NvidiaWorker()
        return self._worker

    def ref(self, key, kinds):
        record = self.ledger.get(text(key, 'Record ID'))
        if record['kind'] not in kinds:
            raise ValueError('Material appearance reference has the wrong record kind')
        return record

    def _retain(self, kind, payload, parents, purpose):
        parents = list(dict.fromkeys(parents))
        require_use(self.ledger, parents, purpose)
        payload = dict(payload, revision=REVISION, purpose=purpose,
                       nature=derived_nature(self.ledger, parents, default='reported'), **limits())
        record = self.ledger.append(kind, payload, parents)
        return {'result': record['payload'], 'record': record}

    def _failure(self, exc, parents, purpose, data, artifact):
        diagnostic = {'schema': 'polyforge.material_appearance_failure/0.1',
                      'error': str(exc), 'worker_stderr': getattr(exc, 'diagnostics', '')}
        with self.ledger.transaction():
            nature = derived_nature(self.ledger, parents, default='reported')
            report = self.artifacts.put(canonical(diagnostic).encode(), 'materialx-inspection-failure.json',
                'application/json', parents, {'nature': nature, 'capture_channel': 'transformation',
                                            'permitted_uses': [purpose]})
            result = self._retain('material_appearance_failure', {
                'schema': 'polyforge.material_appearance_failure/0.1', 'status': 'failed',
                'operation': 'inspect_materialx_asset', 'artifact_id': artifact['id'],
                'artifact_sha256': artifact['payload']['sha256'], 'error': str(exc),
                'diagnostic_artifact_id': report['id'], 'input_digest': digest(data)},
                parents + [report['id']], purpose)
        error = ValueError(str(exc))
        error.result_record_id = result['record']['id']
        raise error from exc

    def inspect(self, data):
        if set(data) - {'artifact_id', 'source_ids', 'material_id', 'name', 'purpose'}:
            raise ValueError('Unsupported MaterialX appearance inspection fields')
        purpose = text(data.get('purpose', 'research'), 'Purpose', 100)
        name = text(data.get('name', 'MaterialX appearance asset'), 'Appearance name')
        sources = record_ids(data.get('source_ids'))
        artifact = self.ref(data.get('artifact_id'), {'evidence_artifact'})
        for key in sources:
            self.ref(key, {'source', 'evidence_artifact', 'claim'})
        parents = list(dict.fromkeys([artifact['id']] + sources))
        material = None
        if data.get('material_id') is not None:
            material = self.ref(data['material_id'], {'material'})
            parents.append(material['id'])
        # Check inherited declarations before touching retained bytes or the worker.
        require_use(self.ledger, parents, purpose)
        try:
            if artifact['payload']['size_bytes'] > MAX_XML_BYTES:
                raise ValueError('MaterialX appearance XML exceeds 1 MiB')
            raw = self.artifacts.read(artifact['id'])
            if len(raw) > MAX_XML_BYTES:
                raise ValueError('MaterialX appearance XML exceeds 1 MiB')
            try:
                xml = raw.decode('utf-8')
            except UnicodeError as exc:
                raise ValueError('MaterialX appearance XML must be UTF-8') from exc
            response = self.worker.call('inspect_materialx', {'xml': xml}, timeout=120)
            if response.get('xml_sha256') != hashlib.sha256(raw).hexdigest():
                raise ValueError('MaterialX worker XML digest differs from retained bytes')
            validation = response.get('document_validation')
            if not isinstance(validation, dict) or type(validation.get('valid')) is not bool:
                raise ValueError('MaterialX worker did not return explicit document validation')
            resolution = response.get('definition_resolution')
            if not isinstance(resolution, dict) or type(resolution.get('complete')) is not bool:
                raise ValueError('MaterialX worker did not return explicit definition resolution')
            if response.get('engineering_properties_bound') is not False or response.get('solver_parameters_changed') is not False:
                raise ValueError('MaterialX inspection cannot bind engineering properties or solver parameters')
            canonical(response)
        except ValueError as exc:
            return self._failure(exc, parents, purpose, data, artifact)
        with self.ledger.transaction():
            nature = derived_nature(self.ledger, parents, default='reported')
            report = self.artifacts.put(canonical(response).encode(), 'materialx-appearance-inspection.json',
                'application/json', parents, {'nature': nature, 'capture_channel': 'transformation',
                                            'permitted_uses': [purpose]})
            payload = {'schema': 'polyforge.material_appearance_asset/0.1',
                'status': ('appearance_document_invalid' if not validation['valid'] else
                           'appearance_document_valid' if resolution['complete'] else 'appearance_document_unresolved'),
                'name': name, 'artifact_id': artifact['id'], 'artifact_sha256': artifact['payload']['sha256'],
                'source_ids': sources, 'material_id': material['id'] if material else None,
                'material_hash': material['hash'] if material else None,
                'material_binding_status': 'declared_identity_only' if material else 'unbound',
                'inspection_artifact_id': report['id'], 'inspection_sha256': report['payload']['sha256'],
                'scope': 'software_appearance_document_only', 'input_digest': digest(data),
                'document_validation': validation, 'definition_resolution': resolution,
                **{key: deepcopy(response.get(key)) for key in (
                    'materialx_version', 'materialx_package_version', 'document_version',
                    'standard_library', 'nodes', 'node_graphs', 'material_bindings', 'unknown_categories',
                    'unknown_types', 'versions', 'worker_revision', 'worker_code_sha256')},
                'limitations': [
                    'MaterialX describes rendering appearance; document validation does not establish physical accuracy.',
                    'Shader labels and appearance units are not density, conductivity, elasticity, rheology, or strength evidence.',
                    'Existing physics-model cards and their exact source/domain requirements remain independent.',
                    'No shader execution, resource fetching, rendering, or appearance-to-USD binding was performed.']}
            return self._retain('material_appearance_asset', payload, parents + [report['id']], purpose)

    def operate(self, operation, data):
        if operation not in OPERATIONS or not isinstance(data, dict):
            raise ValueError('Unsupported material appearance operation/input')
        data = deepcopy(data)
        canonical(data)
        return self.inspect(data)

    def state(self):
        records = self.ledger.list()
        return {'schema': 'polyforge.material_appearance_workspace/0.1',
                'collections': {kind: [record for record in records if record['kind'] == kind]
                    for kind in ('material_appearance_asset', 'material_appearance_failure')},
                'scope': 'software_appearance_document_only', **limits()}
