"""Versioned external representations and independently split material learners.

The lean service owns evidence, scope and immutable artifacts. Optional numerical
learners execute in a separately pinned worker. Benchmark predictions and
simulation-to-reported-experiment corrections never become physical labels.
"""
import base64
from copy import deepcopy
import hashlib
import json
import math
import re

import numpy as np

from .ledger import canonical, digest
from .materials import derived_nature, require_use
from .ml_worker import decode_matrix as _decode_numeric_matrix, encode_matrix

KINDS = frozenset()
OPERATIONS = frozenset({'build_material_representation', 'import_material_representation',
    'benchmark_material_model', 'fit_material_residual_model', 'predict_material_model'})
REVISION = 'polyforge.material_models/0.1'
ELIGIBLE_IDENTITIES = frozenset({'valid', 'reconciled'})
ROLES = ('train', 'validation', 'calibration', 'test')
MAX_ROWS = 4096
MAX_FEATURES = 4096


def obj(value, name):
    if not isinstance(value, dict):
        raise ValueError(name + ' must be an object')
    return value


def text(value, name, limit=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(name + ' requires bounded nonempty text')
    return value


def identifiers(value, name, maximum=MAX_ROWS):
    if (not isinstance(value, list) or len(value) > maximum
            or any(not isinstance(v, str) or not v for v in value)
            or len(set(value)) != len(value)):
        raise ValueError(name + ' requires distinct bounded identifiers')
    return value


def finite(value, name):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError(name + ' must be a finite number')
    return float(value)


def decode_matrix(content, missing=True):
    """Use the shared bounded, non-pickle numeric wire format."""
    array = _decode_numeric_matrix(content)
    if not missing and not np.isfinite(array).all():
        raise ValueError('Representation contains nonfinite values')
    return array


def explicit_condition(value):
    """An enclosing quantity/container must not hide an unknown value."""
    if value is None or value == '':
        return False
    if isinstance(value, dict):
        return bool(value) and all(explicit_condition(v) for v in value.values())
    if isinstance(value, list):
        return bool(value) and all(explicit_condition(v) for v in value)
    return True


class MaterialML:
    def __init__(self, service, worker=None):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts
        self._configured_worker = worker

    @property
    def worker(self):
        if self._configured_worker is None:
            from .ml_worker import MaterialsWorker
            self._configured_worker = MaterialsWorker()
        return self._configured_worker

    def ref(self, identity, kind=None):
        record = self.ledger.get(text(identity, 'record ID'))
        kinds = {kind} if isinstance(kind, str) else kind
        if kinds and record['kind'] not in kinds:
            raise ValueError('Wrong material learner reference kind')
        return record

    def dataset(self, identity, purpose):
        record, rows = self.service.benchmark_data.load(identity, purpose=purpose)
        require_use(self.ledger, [record['id']], purpose)
        return record, rows

    def _blob(self, content, filename, media, parents, purpose, nature):
        return self.artifacts.put(content, filename, media, list(dict.fromkeys(parents)),
            {'permitted_uses': [purpose], 'nature': nature, 'capture_channel': 'transformation'})

    def _retain(self, kind, payload, parents):
        payload = dict(payload, revision=REVISION, qualification='NOT_QUALIFIED',
                       production_authorized=False, physical_execution_authorized=False,
                       machine_write_enabled=False)
        record = self.ledger.append(kind, payload, list(dict.fromkeys(parents)))
        return {'result': record['payload'], 'record': record}

    def _call(self, operation, data, parents, purpose):
        try:
            return self.worker.call(operation, data)
        except ValueError as exc:
            nature = derived_nature(self.ledger, parents)
            diagnostic = getattr(exc, 'diagnostics', '')
            with self.ledger.transaction():
                blob = self._blob(canonical({'error': str(exc), 'stderr': diagnostic}).encode(),
                    'materials-worker-failure.json', 'application/json', parents, purpose, nature)
                failure = self._retain('material_worker_failure', {
                    'schema': 'polyforge.material_worker_failure/0.1', 'status': 'failed', 'operation': operation,
                    'error': str(exc), 'error_type': type(exc).__name__, 'input_digest': digest(data),
                    'diagnostics_artifact_id': blob['id'], 'purpose': purpose, 'nature': nature}, parents + [blob['id']])
            error = ValueError(str(exc))
            error.result_record_id = failure['record']['id']
            raise error from exc

    def _context_features(self, value):
        if not isinstance(value, list) or len(value) > 64:
            raise ValueError('context_features supports at most 64 declared numeric inputs')
        seen = set()
        for feature in value:
            if (not isinstance(feature, dict) or set(feature) != {'key', 'unit', 'semantic_basis', 'availability'}
                    or feature.get('availability') != 'before_experiment'):
                raise ValueError('Context features need key, unit, semantic_basis and before_experiment availability')
            for key in ('key', 'unit', 'semantic_basis'):
                text(feature.get(key), 'Context feature ' + key, 200)
            if feature['key'] in seen:
                raise ValueError('Context feature keys must be unique')
            seen.add(feature['key'])
        return deepcopy(value)

    def _append_context(self, matrix, row_ids, rows, features):
        if not features:
            return matrix, [], []
        by_id = {r['row_id']: r for r in rows}
        columns = []; missing = []
        for feature in features:
            column = []
            for identity in row_ids:
                value = by_id[identity].get('conditions', {}).get(feature['key'])
                if isinstance(value, dict):
                    if set(value) - {'value', 'unit', 'quantity_kind'} or not {'value', 'unit'} <= value.keys() or value['unit'] != feature['unit']:
                        raise ValueError('Context quantity must use the declared feature unit exactly')
                    value = value['value']
                if value is None or value == '':
                    column.append(float('nan'))
                    missing.append({'row_id': identity, 'feature': feature['key'], 'reason': 'Explicit context input is unknown'})
                    continue
                if isinstance(value, str):
                    try:
                        value = float(value)
                    except ValueError as exc:
                        raise ValueError('Context features require explicit numeric values') from exc
                column.append(finite(value, 'Context feature'))
            columns.append(column)
        if matrix.shape[1] + len(columns) > MAX_FEATURES:
            raise ValueError('Combined representation exceeds the 4096-feature budget')
        combined = np.column_stack([matrix, np.asarray(columns, dtype=np.float64).T])
        return combined, ['context:' + f['key'] for f in features], missing

    def _representation(self, data, imported=False):
        allowed = {'dataset_id', 'context_features', 'purpose'} | ({'artifact_id', 'row_ids', 'encoder', 'feature_names'} if imported else {'representation'})
        if set(data) - allowed:
            raise ValueError('Unsupported representation input fields')
        purpose = data.get('purpose', 'research')
        dataset, rows = self.dataset(data.get('dataset_id'), purpose)
        available = {r['row_id']: r for r in rows if r.get('identity_status') in ELIGIBLE_IDENTITIES and r.get('canonical_smiles')}
        features = self._context_features(data.get('context_features', []))
        mappings = dataset['payload'].get('column_mapping', {})
        context_columns = dict(mappings.get('condition_columns', {}), **mappings.get('context_columns', {}))
        target_columns = {p.get('column') for p in dataset['payload']['properties']}
        for feature in features:
            mapping = context_columns.get(feature['key'])
            column = mapping.get('column') if isinstance(mapping, dict) else mapping
            if column is not None and column in target_columns:
                raise ValueError('A prospective context feature cannot read a property target column')
        parents = [dataset['id']]; warnings = []; extra = {}
        if imported:
            artifact = self.ref(data.get('artifact_id'), 'evidence_artifact'); parents.append(artifact['id'])
            require_use(self.ledger, parents, purpose)
            row_ids = identifiers(data.get('row_ids'), 'Representation row_ids')
            if not row_ids or not set(row_ids) <= available.keys():
                raise ValueError('Imported matrix rows must bind existing valid identities from this dataset')
            matrix = decode_matrix(self.artifacts.read(artifact['id']), missing=False)
            if matrix.shape[0] != len(row_ids):
                raise ValueError('Matrix row count differs from its explicit row identity binding')
            encoder = deepcopy(obj(data.get('encoder'), 'Encoder provenance'))
            allowed_encoder = {'name', 'revision', 'weights_sha256', 'weights_artifact_id',
                               'pretraining_exclusions_established', 'training_manifest_artifact_id', 'source_ids', 'notes'}
            if set(encoder) - allowed_encoder:
                raise ValueError('Unsupported encoder provenance fields')
            text(encoder.get('name'), 'Encoder name'); text(encoder.get('revision'), 'Encoder revision')
            if not isinstance(encoder.get('weights_sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', encoder['weights_sha256']):
                raise ValueError('Encoder weights require a declared SHA-256 identity')
            if not isinstance(encoder.get('pretraining_exclusions_established'), bool):
                raise ValueError('Declare whether pretraining exclusions have evidence')
            for field in ('weights_artifact_id', 'training_manifest_artifact_id'):
                if encoder.get(field):
                    record = self.ref(encoder[field], 'evidence_artifact'); parents.append(record['id'])
                    require_use(self.ledger, [record['id']], purpose)
                    self.artifacts.read(record['id'])
                    if field == 'weights_artifact_id' and record['payload']['sha256'] != encoder['weights_sha256']:
                        raise ValueError('Encoder checkpoint artifact does not match its declared digest')
            for key in identifiers(encoder.get('source_ids', []), 'Encoder sources', 64):
                source = self.ref(key)
                if source['kind'] not in {'source', 'evidence_artifact'}:
                    raise ValueError('Encoder sources require original text/artifacts')
                parents.append(key)
            if encoder['pretraining_exclusions_established'] and not encoder.get('training_manifest_artifact_id'):
                raise ValueError('A claimed pretraining exclusion needs a retained training/exclusion manifest')
            if not encoder['pretraining_exclusions_established']:
                warnings.append('Pretraining overlap with benchmark identities is unknown; held-out independence from encoder training is not established.')
            names = data.get('feature_names', ['embedding:' + str(i) for i in range(matrix.shape[1])])
            if not isinstance(names, list) or len(names) != matrix.shape[1] or any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(names):
                raise ValueError('Feature names must bind every matrix column distinctly')
            spec = {'kind': 'external_embedding', 'encoder': encoder}
            versions = {}; extra = {'original_matrix_artifact_id': artifact['id'],
                'checkpoint_bytes_verified': bool(encoder.get('weights_artifact_id')),
                'pretraining_exclusion_evidence': 'source_declared_manifest' if encoder['pretraining_exclusions_established'] else 'unknown'}
        else:
            spec = deepcopy(obj(data.get('representation'), 'Representation specification'))
            if spec.get('kind') not in {'morgan', 'rdkit'}:
                raise ValueError('Build supports morgan fingerprints or declared RDKit scalar descriptors')
            row_ids = [r['row_id'] for r in rows if r['row_id'] in available]
            if not row_ids:
                raise ValueError('No valid or reconciled polymer identities are available for representation')
            response = self._call('represent', {'rows': [{'row_id': key, 'canonical_smiles': available[key]['canonical_smiles']} for key in row_ids], 'representation': spec}, parents, purpose)
            if response.get('row_ids') != row_ids:
                raise ValueError('Worker changed the representation row identity/order')
            encoded = obj(response.get('matrix'), 'Worker matrix')
            try:
                content = base64.b64decode(encoded['content_base64'], validate=True)
            except (ValueError, TypeError, KeyError) as exc:
                raise ValueError('Worker returned invalid numeric matrix bytes') from exc
            matrix = decode_matrix(content)
            if matrix.shape[0] != len(row_ids) or list(matrix.shape) != encoded.get('shape'):
                raise ValueError('Worker matrix shape differs from its manifest')
            names = response.get('feature_names')
            if not isinstance(names, list) or len(names) != matrix.shape[1] or len(set(names)) != len(names):
                raise ValueError('Worker must identify every representation feature distinctly')
            versions = response.get('versions', {})
            spec = response.get('representation', spec)
            extra.update(worker_revision=response.get('worker_revision'), worker_code_sha256=response.get('worker_code_sha256'))
        require_use(self.ledger, parents, purpose)
        matrix, extra_names, missing = self._append_context(matrix, row_ids, rows, features)
        names = list(names) + extra_names
        if len(set(names)) != len(names):
            raise ValueError('Appended context names collide with representation columns')
        spec = dict(spec, context_features=features)
        schema = {'representation': spec, 'feature_names': names, 'versions': versions,
                  'worker_code_sha256': extra.get('worker_code_sha256'), 'context_transform_revision': REVISION}
        content = encode_matrix(matrix)
        nature = derived_nature(self.ledger, parents)
        with self.ledger.transaction():
            blob = self._blob(content, 'material-representation.npy', 'application/x-npy', parents, purpose, nature)
            payload = {'schema': 'polyforge.material_representation/0.1', 'status': 'ready',
                'dataset_id': dataset['id'], 'dataset_hash': dataset['hash'], 'row_ids': row_ids,
                'matrix_artifact_id': blob['id'], 'matrix_sha256': blob['payload']['sha256'],
                'shape': list(matrix.shape), 'dtype': str(matrix.dtype), 'feature_names': names,
                'representation': spec, 'representation_schema_digest': digest(schema), 'versions': versions,
                'missing_feature_values': int(np.isnan(matrix).sum()), 'context_diagnostics': missing,
                'warnings': warnings, 'nature': nature, 'purpose': purpose, 'input_digest': digest(data), **extra,
                'interpretation': 'Versioned numeric research representation. Repeat-graph identity does not establish grade, molecular-weight, morphology or application equivalence.'}
            return self._retain('material_representation', payload, parents + [blob['id']])

    def _load_representation(self, identity, purpose, dataset=None):
        record = self.ref(identity, 'material_representation'); payload = record['payload']
        require_use(self.ledger, [record['id']], purpose)
        if dataset and (payload['dataset_id'] != dataset['id'] or payload['dataset_hash'] != dataset['hash']):
            raise ValueError('Representation must bind this exact dataset revision and hash')
        matrix = decode_matrix(self.artifacts.read(payload['matrix_artifact_id']))
        row_ids = identifiers(payload['row_ids'], 'Retained representation rows')
        if list(matrix.shape) != payload['shape'] or len(row_ids) != matrix.shape[0]:
            raise ValueError('Retained representation matrix differs from its row/shape manifest')
        artifact = self.ref(payload['matrix_artifact_id'], 'evidence_artifact')
        if artifact['payload']['sha256'] != payload['matrix_sha256']:
            raise ValueError('Retained representation matrix identity changed')
        return record, matrix, row_ids

    def _target(self, dataset, name):
        text(name, 'Property name', 200)
        matches = [p for p in dataset['payload']['properties'] if p['name'] == name]
        if len(matches) != 1:
            raise ValueError('Property must identify exactly one retained dataset target')
        return matches[0]

    def _context_known(self, label, row):
        conditions = label.get('conditions', row.get('conditions', {}))
        known = isinstance(conditions, dict) and bool(conditions) and all(explicit_condition(v) for v in conditions.values())
        return isinstance(label.get('method'), str) and bool(label['method'].strip()) and known

    def _pairing(self, data):
        pairing = deepcopy(obj(data.get('pairing_context'), 'Residual pairing_context'))
        if set(pairing) != {'required_keys', 'evidence_ids', 'rationale'}:
            raise ValueError('Residual pairing needs required_keys, evidence_ids and rationale')
        keys = identifiers(pairing['required_keys'], 'Required pairing keys', 32)
        if (not set(keys).intersection({'temperature', 'temperature_K', 'test_temperature', 'test_temperature_K'})
                or not set(keys).intersection({'composition', 'formulation', 'concentration', 'li_eo_ratio', 'Li_EO'})):
            raise ValueError('Pairing must explicitly match temperature and composition/formulation context')
        evidence = identifiers(pairing['evidence_ids'], 'Pairing evidence', 64)
        if not evidence:
            raise ValueError('A residual pairing declaration requires retained source evidence')
        for key in evidence:
            if self.ref(key)['kind'] not in {'source', 'evidence_artifact'}:
                raise ValueError('Pairing evidence requires source text or original artifacts')
        text(pairing['rationale'], 'Pairing rationale', 10000)
        return pairing

    def _fit(self, data, residual=False):
        common = {'dataset_id', 'representation_id', 'split_id', 'model', 'alpha', 'allow_unknown_context', 'purpose'}
        if set(data) - common - ({'high_property', 'baseline_property', 'pairing_context'} if residual else {'property'}):
            raise ValueError('Unsupported material benchmark fields')
        purpose = data.get('purpose', 'research')
        dataset, rows = self.dataset(data.get('dataset_id'), purpose)
        representation, matrix, matrix_rows = self._load_representation(data.get('representation_id'), purpose, dataset)
        split = self.service.benchmark_data.load_split(data.get('split_id'), dataset['id'], purpose=purpose)
        parents = [dataset['id'], representation['id'], split['id']]
        target = self._target(dataset, data.get('high_property' if residual else 'property'))
        if target.get('origin') not in {'reported', 'simulation', 'synthetic'}:
            raise ValueError('External benchmark labels cannot be local physical observations')
        baseline = self._target(dataset, data.get('baseline_property')) if residual else None
        pairing = self._pairing(data) if residual else None
        if residual:
            if target.get('origin') != 'reported' or baseline.get('origin') != 'simulation':
                raise ValueError('Residual calibration requires separately declared reported high labels and simulation baselines')
            if target['unit'] != baseline['unit']:
                raise ValueError('Residual labels and baseline must already use the same normalized unit')
            parents.extend(pairing['evidence_ids'])
        require_use(self.ledger, parents, purpose)
        allow = data.get('allow_unknown_context', False)
        if not isinstance(allow, bool):
            raise ValueError('allow_unknown_context must be explicitly true or false')
        model = deepcopy(obj(data.get('model'), 'Fixed model configuration'))
        if model.get('kind') not in {'mean', 'ridge', 'random_forest'}:
            raise ValueError('Choose the mean, ridge or random_forest fixed baseline')
        alpha = finite(data.get('alpha', .2), 'Calibration alpha')
        if not 0 < alpha < 1:
            raise ValueError('Calibration alpha must be strictly between zero and one')
        by_id = {r['row_id']: r for r in rows}
        roles = deepcopy(split['payload']['roles'])
        if set(roles) != set(ROLES):
            raise ValueError('Split must declare train, validation, calibration and test roles')
        assigned = [key for role in ROLES for key in roles[role]]
        if len(assigned) != len(set(assigned)) or not set(assigned) <= by_id.keys():
            raise ValueError('Frozen split contains duplicate or unknown rows')
        if not set(assigned) <= set(matrix_rows):
            raise ValueError('A benchmark representation must cover every frozen split row; declare a new audited cohort/split for a reduced dataset')
        selected = [key for key in matrix_rows if key in set(assigned)]
        indices = [i for i, key in enumerate(matrix_rows) if key in set(assigned)]
        if not selected:
            raise ValueError('Split has no rows in its exact representation')
        roles = {role: [key for key in roles[role] if key in set(selected)] for role in ROLES}
        groups = {key: split['payload']['groups'][key] for key in selected}
        labels = []; baselines = []; omissions = []; unknown = []
        for key in selected:
            row = by_id[key]; label = row.get('labels', {}).get(target['name'], {})
            reason = None
            if label.get('status') != 'usable' or label.get('value') is None:
                reason = 'Target is missing, quarantined or excluded'
            elif label.get('unit') != target['unit'] or label.get('origin') != target['origin']:
                raise ValueError('A row target differs from its retained unit/origin contract')
            elif not self._context_known(label, row):
                unknown.append(key)
                if not allow:
                    reason = 'Method or measurement context is unknown'
            base_value = None
            if residual and reason is None:
                low = row.get('labels', {}).get(baseline['name'], {})
                if (low.get('status') != 'usable' or low.get('value') is None
                        or low.get('unit') != target['unit'] or low.get('origin') != 'simulation'):
                    reason = 'A matching usable simulation baseline is absent'
                else:
                    if not self._context_known(low, row):
                        if key not in unknown:unknown.append(key)
                        if not allow:reason = 'Simulation protocol method or context is unknown'
                    high_context = label.get('conditions', row.get('conditions', {}))
                    low_context = low.get('conditions', row.get('conditions', {}))
                    for field in pairing['required_keys']:
                        h = high_context.get(field); l = low_context.get(field)
                        if not explicit_condition(h) or not explicit_condition(l) or canonical(h) != canonical(l):
                            reason = 'Pairing context is unknown or mismatched: ' + field
                            break
                    if reason is None:
                        base_value = finite(low['value'], 'Simulation baseline')
            labels.append(None if reason else finite(label['value'], 'Benchmark target'))
            baselines.append(base_value)
            if reason:
                omissions.append({'row_id': key, 'reason': reason})
        admitted = {key for key, value in zip(selected, labels) if value is not None}
        diagnostics = []
        if len(admitted.intersection(roles['train'])) < 4:
            diagnostics.append('At least four usable training labels/pairs are required')
        if not admitted.intersection(roles['test']):
            diagnostics.append('A fixed final test role needs usable held-out labels/pairs')
        nature = derived_nature(self.ledger, parents)
        payload = {'schema': 'polyforge.material_residual_model/0.1' if residual else 'polyforge.benchmark_result/0.1',
            'status': 'blocked' if diagnostics else 'fitted', 'diagnostics': diagnostics,
            'dataset_id': dataset['id'], 'dataset_hash': dataset['hash'], 'representation_id': representation['id'],
            'representation_schema_digest': representation['payload']['representation_schema_digest'],
            'split_id': split['id'], 'split_hash': split['hash'], 'property': target['name'], 'unit': target['unit'],
            'target_origin': target['origin'], 'model_config': model, 'model_kind': 'residual' if residual else 'direct',
            'allow_unknown_context': allow, 'unknown_context_row_ids': unknown, 'omitted_rows': omissions,
            'baseline_property': baseline['name'] if residual else None, 'pairing_context': pairing,
            'nature': nature, 'purpose': purpose, 'input_digest': digest(data),
            'benchmark_scope': 'External source-reported/computational benchmark; not application-matched physical evidence.',
            'warnings': deepcopy(representation['payload'].get('warnings', []))+deepcopy(split['payload'].get('warnings', [])),
            'interpretation': 'Fixed group-held-out numerical model comparison. Predictions, conditional intervals and source declarations do not establish material qualification or manufacturing suitability.'}
        if unknown:
            payload['warnings'].append('Unknown method/context is retained; explicitly permitted benchmark use cannot establish application-conditioned performance.')
        if diagnostics:
            return self._retain('material_residual_model' if residual else 'benchmark_result', payload, parents)
        request = {'matrix_content': base64.b64encode(encode_matrix(matrix[indices])).decode(),
            'row_ids': selected, 'labels': labels, 'roles': roles, 'groups': groups, 'model': model, 'alpha': alpha}
        if residual:
            request['baseline_values'] = baselines
        response = self._call('fit_model', request, parents, purpose)
        fitted = obj(response.get('model'), 'Worker fitted numeric model')
        predictions = response.get('predictions')
        if not isinstance(predictions, list) or any(not isinstance(p, dict) or p.get('row_id') not in selected for p in predictions):
            raise ValueError('Worker predictions must identify retained benchmark rows')
        canonical(response)
        payload.update(metrics=response.get('metrics', {}), baseline_metrics=response.get('baseline_metrics'),
            calibration=response.get('calibration', {}), training=response.get('training', {}),
            versions=response.get('versions', {}), row_ids=selected,
            worker_revision=response.get('worker_revision'), worker_code_sha256=response.get('worker_code_sha256'),
            portability_check=response.get('portability_check'),
            training_input_sha256=hashlib.sha256(encode_matrix(matrix[indices])).hexdigest())
        with self.ledger.transaction():
            model_blob = self._blob(canonical(fitted).encode(), 'material-model.json', 'application/json', parents, purpose, nature)
            prediction_blob = self._blob(canonical(predictions).encode(), 'benchmark-predictions.json', 'application/json', parents, purpose, nature)
            payload.update(model_artifact_id=model_blob['id'], model_sha256=model_blob['payload']['sha256'],
                predictions_artifact_id=prediction_blob['id'], predictions_sha256=prediction_blob['payload']['sha256'])
            return self._retain('material_residual_model' if residual else 'benchmark_result', payload,
                parents + [model_blob['id'], prediction_blob['id']])

    def _predict(self, data):
        if set(data) - {'model_id', 'representation_id', 'baseline_artifact_id', 'purpose'}:
            raise ValueError('Unsupported retained-model prediction fields')
        purpose = data.get('purpose', 'research')
        fitted = self.ref(data.get('model_id'), {'benchmark_result', 'material_residual_model'})
        source = fitted['payload']
        if source.get('status') != 'fitted' or not source.get('model_artifact_id'):
            raise ValueError('Prediction needs a successfully fitted retained model')
        representation, matrix, row_ids = self._load_representation(data.get('representation_id'), purpose)
        if representation['payload']['representation_schema_digest'] != source['representation_schema_digest']:
            raise ValueError('Prediction representation differs from the fitted schema/encoder/context revision')
        parents = [fitted['id'], representation['id']]
        require_use(self.ledger, parents, purpose)
        model_artifact = self.ref(source['model_artifact_id'], 'evidence_artifact')
        if model_artifact['payload']['sha256'] != source['model_sha256']:
            raise ValueError('Retained model bytes differ from their fitted identity')
        model = json.loads(self.artifacts.read(model_artifact['id']))
        request = {'model': model, 'matrix_content': base64.b64encode(encode_matrix(matrix)).decode(), 'row_ids': row_ids}
        if source['model_kind'] == 'residual':
            baseline_artifact = self.ref(data.get('baseline_artifact_id'), 'evidence_artifact'); parents.append(baseline_artifact['id'])
            require_use(self.ledger, parents, purpose)
            baseline = obj(json.loads(self.artifacts.read(baseline_artifact['id'])), 'Baseline prediction manifest')
            if (baseline.get('schema') != 'polyforge.material_baseline_values/0.1'
                    or baseline.get('dataset_id') != representation['payload']['dataset_id']
                    or baseline.get('property') != source['baseline_property']):
                raise ValueError('Residual prediction baseline must bind this dataset and the trained baseline property')
            _, rows = self.dataset(representation['payload']['dataset_id'], purpose)
            by_id = {row['row_id']: row for row in rows}
            entries = baseline.get('rows')
            if not isinstance(entries, list) or len(entries) > MAX_ROWS:
                raise ValueError('Baseline rows require an explicit bounded identity mapping')
            mapping = {}
            for entry in entries:
                obj(entry, 'Baseline row'); key = entry.get('row_id')
                if key in mapping or key not in row_ids:
                    raise ValueError('Baseline rows contain duplicate or unbound identities')
                if entry.get('identity_key') != by_id[key]['identity_key'] or entry.get('unit') != source['unit']:
                    raise ValueError('Baseline row identity or unit differs from the predicted dataset')
                context = obj(entry.get('conditions'), 'Baseline conditions')
                candidate = by_id[key]
                expected_low = obj(candidate.get('labels', {}).get(source['baseline_property'], {}).get('conditions', candidate.get('conditions', {})), 'Candidate baseline conditions')
                expected_high = obj(candidate.get('labels', {}).get(source['property'], {}).get('conditions', candidate.get('conditions', {})), 'Candidate target conditions')
                for field in source['pairing_context']['required_keys']:
                    if (not explicit_condition(context.get(field)) or not explicit_condition(expected_low.get(field)) or not explicit_condition(expected_high.get(field))
                            or canonical(context[field]) != canonical(expected_low[field])
                            or canonical(context[field]) != canonical(expected_high[field])):
                        raise ValueError('Prediction baseline condition/composition does not match the candidate')
                mapping[key] = finite(entry.get('value'), 'Prediction baseline')
            if set(mapping) != set(row_ids):
                raise ValueError('Residual predictions require a source-backed baseline for every represented row')
            request['baseline_values'] = [mapping[key] for key in row_ids]
        elif data.get('baseline_artifact_id') is not None:
            raise ValueError('A direct model must not receive a residual baseline')
        response = self._call('predict_model', request, parents, purpose)
        canonical(response); nature = derived_nature(self.ledger, parents)
        with self.ledger.transaction():
            blob = self._blob(canonical(response.get('predictions', [])).encode(), 'material-predictions.json', 'application/json', parents, purpose, nature)
            payload = {'schema': 'polyforge.material_model_predictions/0.1', 'status': 'predicted',
                'model_id': fitted['id'], 'representation_id': representation['id'], 'row_ids': row_ids,
                'property': source['property'], 'unit': source['unit'], 'predictions_artifact_id': blob['id'],
                'calibration': response.get('calibration', {}), 'versions': response.get('versions', {}),
                'worker_revision': response.get('worker_revision'), 'worker_code_sha256': response.get('worker_code_sha256'),
                'nature': nature, 'purpose': purpose, 'input_digest': digest(data),
                'interpretation': 'Retained model predictions within its declared representation contract; applicability and physical qualification remain separate.'}
            return self._retain('material_model_predictions', payload, parents + [blob['id']])

    def state(self):
        kinds = ('material_representation', 'benchmark_result', 'material_residual_model', 'material_model_predictions', 'material_worker_failure')
        records = self.ledger.list()
        return {'schema': 'polyforge.material_model_workspace/0.1',
            'collections': {kind: [r for r in records if r['kind'] == kind] for kind in kinds},
            'production_authorized': False, 'qualification': 'NOT_QUALIFIED'}

    def operate(self, operation, data):
        data = deepcopy(obj(data, 'Material learner input')); canonical(data)
        if operation == 'build_material_representation':
            return self._representation(data)
        if operation == 'import_material_representation':
            return self._representation(data, imported=True)
        if operation == 'benchmark_material_model':
            return self._fit(data)
        if operation == 'fit_material_residual_model':
            return self._fit(data, residual=True)
        if operation == 'predict_material_model':
            return self._predict(data)
        raise ValueError('Unsupported material learner operation')
