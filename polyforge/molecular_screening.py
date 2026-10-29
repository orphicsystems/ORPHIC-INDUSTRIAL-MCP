"""Source-bound molecular screening through the existing isolated worker.

Structures, descriptor scores and explicit-reference novelty remain research
calculations. The host binds original bytes, target context and worker identity;
it does not execute producer models, qualify materials or control equipment.
"""
from copy import deepcopy
import hashlib
import json
import math
import re

from .json_input import finite_float
from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset({'molecular_screening_plan'})
OPERATIONS = frozenset({'screen_molecular_candidates', 'verify_molecular_screening'})
REVISION = 'polyforge.molecular_screening_host/0.1'
INPUT_SCHEMA = 'polyforge.molecular_candidate_rows/0.1'
MAX_DOCUMENT = 2 * 1024 * 1024
MAX_REQUEST = 4 * 1024 * 1024
MAX_RESULT = 16 * 1024 * 1024
SOURCE_KINDS = frozenset({'source', 'claim', 'evidence_artifact'})
SCOPE_KINDS = {'material_definition_id': 'material_definition', 'material_id': 'material',
               'grade_id': 'grade', 'formulation_id': 'formulation_revision', 'machine_id': 'machine'}
CONDITIONS = ('process', 'reference_state', 'component_role')
PROCESSES = frozenset({'injection_moulding', 'extrusion_blow_moulding',
                       'injection_stretch_blow_moulding', 'lsr_moulding'})
DESCRIPTORS = {'MolWt': 'g/mol', 'MolLogP': '1', 'TPSA': 'angstrom^2',
               'NumHDonors': 'count', 'NumHAcceptors': 'count', 'NumRotatableBonds': 'count',
               'RingCount': 'count', 'FractionCSP3': 'fraction'}
FLAGS = {'procurement_authorized': False, 'production_authorized': False,
         'physical_execution_authorized': False, 'machine_write_enabled': False,
         'physical_qualification_established': False, 'source_authenticity_established': False,
         'motion_authorized': False, 'external_message_sent': False,
         'controller_runtime_bound': False, 'primary_controller_replacement_authorized': False}
IDENTITY_FIELDS = ('worker_revision', 'worker_code_sha256', 'screening_revision',
                   'screening_code_sha256', 'versions')
SCIENCE_FIELDS = ('rows', 'selected_ids', 'reference_rows', 'profile', 'metrics',
                  'pairwise_similarity', 'identity_revision', 'fingerprint_contract',
                  'metric_definitions', 'limitations')
_ROW_ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
_SHA = re.compile(r'[a-f0-9]{64}\Z')


def _obj(value, name, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError(name + ' requires exactly its declared fields')
    return value


def _text(value, name, maximum=300, nullable=False):
    if nullable and value is None:
        return None
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum or
            any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError(name + ' requires bounded nonblank text')
    return value


def _number(value, name, nullable=False):
    if nullable and value is None:
        return None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and abs(value) <= 1e100
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(name + ' requires finite nonboolean data within 1e100')
    return value


def _integer(value, name, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(name + ' exceeds its integer budget')
    return value


def _ids(value, name, minimum=0, maximum=16):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(name + ' requires a bounded identifier list')
    for key in value:
        _text(key, name)
    if len(set(value)) != len(value):
        raise ValueError(name + ' requires distinct identifiers')
    return value[:]


def _encoded(value, maximum=MAX_RESULT):
    try:
        raw = canonical(value).encode('utf-8')
        if len(raw) > maximum:
            raise ValueError('Molecular screening JSON exceeds its byte budget')
        return raw
    except (TypeError, RecursionError, OverflowError, UnicodeError) as exc:
        raise ValueError('Molecular screening requires bounded finite JSON') from exc


def _json(raw, maximum):
    if not isinstance(raw, bytes) or len(raw) > maximum:
        raise ValueError('Molecular JSON exceeds its byte budget')
    def pairs(rows):
        result = {}
        for key, value in rows:
            if key in result:
                raise ValueError('Duplicate molecular JSON key')
            result[key] = value
        return result
    def invalid(_):
        raise ValueError('Nonfinite molecular JSON number')
    try:
        result = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                            parse_float=finite_float, parse_constant=invalid)
        _encoded(result, maximum)
        return result
    except (UnicodeError, json.JSONDecodeError, RecursionError, OverflowError) as exc:
        raise ValueError('Strict bounded UTF-8 molecular JSON is required') from exc


def _rows(rows, minimum):
    if not isinstance(rows, list) or not minimum <= len(rows) <= 256:
        raise ValueError('Molecular rows exceed their 256-row budget')
    seen = set()
    for row in rows:
        _obj(row, 'Molecular row', {'row_id', 'smiles'})
        key = row['row_id']
        if not isinstance(key, str) or not _ROW_ID.fullmatch(key) or key in seen:
            raise ValueError('Molecular row IDs require distinct bounded ASCII identities')
        seen.add(key)
        if row['smiles'] is not None and (not isinstance(row['smiles'], str) or len(row['smiles']) > 4096):
            raise ValueError('Molecular SMILES must be bounded text or null')


def _profile(profile):
    _obj(profile, 'Screening profile', {'fingerprint', 'required_smarts', 'forbidden_smarts',
                                      'descriptor_bounds', 'objectives', 'selection'})
    fp = _obj(profile['fingerprint'], 'Fingerprint', {'radius', 'n_bits'})
    _integer(fp['radius'], 'Morgan radius', 0, 3)
    if _integer(fp['n_bits'], 'Morgan bits', 256, 4096) % 8:
        raise ValueError('Morgan bits must be divisible by eight')
    patterns = set()
    for field in ('required_smarts', 'forbidden_smarts'):
        rows = profile[field]
        if not isinstance(rows, list) or len(rows) > 8:
            raise ValueError('At most eight patterns per structural constraint are supported')
        for row in rows:
            _obj(row, 'Structural pattern', {'id', 'smarts'})
            key = row['id']
            if not isinstance(key, str) or not _ROW_ID.fullmatch(key) or key in patterns:
                raise ValueError('Pattern IDs must be distinct bounded ASCII identities')
            patterns.add(key)
            _text(row['smarts'], 'SMARTS', 256)
    for field in ('descriptor_bounds', 'objectives'):
        rows = profile[field]
        if not isinstance(rows, list) or len(rows) > 8:
            raise ValueError('At most eight descriptor criteria are supported')
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError('Descriptor criterion requires an object')
            name = row.get('descriptor')
            if not isinstance(name, str) or name not in DESCRIPTORS or name in seen or row.get('unit') != DESCRIPTORS[name]:
                raise ValueError('Descriptor identity/unit must match the distinct registered molecular descriptor')
            seen.add(name)
            if field == 'descriptor_bounds':
                _obj(row, 'Descriptor bound', {'descriptor', 'unit', 'lower', 'upper'})
                lo, hi = (_number(row[k], k, True) for k in ('lower', 'upper'))
                if lo is None and hi is None or lo is not None and hi is not None and lo > hi:
                    raise ValueError('Descriptor bounds require a known noninverted interval')
            else:
                if row.get('goal') == 'target':
                    _obj(row, 'Target objective', {'descriptor', 'unit', 'goal', 'target', 'tolerance', 'weight'})
                    _number(row['target'], 'Target')
                    if _number(row['tolerance'], 'Tolerance') <= 0:
                        raise ValueError('Target tolerance must be positive')
                elif row.get('goal') in ('maximize', 'minimize'):
                    _obj(row, 'Directional objective', {'descriptor', 'unit', 'goal', 'lower', 'upper', 'weight'})
                    if _number(row['lower'], 'Lower') >= _number(row['upper'], 'Upper'):
                        raise ValueError('Directional objective requires lower < upper')
                else:
                    raise ValueError('Unsupported descriptor objective goal')
                if _number(row['weight'], 'Weight') < 0:
                    raise ValueError('Objective weight cannot be negative')
    if profile['objectives'] and not any(row['weight'] > 0 for row in profile['objectives']):
        raise ValueError('Objectives require a positive total supplied weight')
    selection = _obj(profile['selection'], 'Selection', {'budget', 'max_pair_similarity', 'require_novel'})
    _integer(selection['budget'], 'Selection budget', 1, 32)
    if not 0 <= _number(selection['max_pair_similarity'], 'Similarity limit') <= 1:
        raise ValueError('Similarity limit must lie in [0,1]')
    if type(selection['require_novel']) is not bool:
        raise ValueError('require_novel must be boolean')


class MolecularScreening:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    def _ref(self, key, kind=None):
        record = self.ledger.get(_text(key, 'Record ID'))
        expected = {kind} if isinstance(kind, str) else kind
        if expected is not None and record['kind'] not in expected:
            raise ValueError('Unexpected molecular screening reference kind')
        identity = {key: value for key, value in record.items() if key not in ('sequence', 'hash')}
        if digest(identity) != record['hash']:
            raise ValueError('Retained molecular screening reference hash differs from its contents')
        return record

    def _rights(self, parents, purpose):
        if purpose != 'research':
            raise ValueError('Molecular screening supports research purpose only')
        require_use(self.ledger, list(dict.fromkeys(parents)), purpose)

    def _bind(self, known, field, value):
        if value is None:
            return
        _text(value, 'Scope ' + field)
        if field in known and known[field] != value:
            raise ValueError('Molecular evidence has conflicting ' + field)
        known[field] = value

    def _context(self, roots, known):
        """Resolve typed target aliases and explicit source context, not ingredients."""
        pending = list(roots)
        typed = set()
        def target(field, value):
            self._bind(known, field, value)
            record = self._ref(value, SCOPE_KINDS[field])
            if value in typed:
                return
            typed.add(value)
            pending.append(value)
            for related in SCOPE_KINDS:
                if record['payload'].get(related) is not None:
                    target(related, record['payload'][related])
            for condition in CONDITIONS:
                if record['payload'].get(condition) is not None:
                    self._bind(known, condition, record['payload'][condition])
            if field == 'machine_id' and known.get('process') not in record['payload'].get('processes', []):
                raise ValueError('Machine does not advertise the declared process')
        for field in SCOPE_KINDS:
            if field in known:
                target(field, known[field])
        seen = {}
        while pending:
            key = pending.pop(0)
            if key in seen:
                continue
            if len(seen) >= 512:
                raise ValueError('Molecular evidence ancestry exceeds 512 records')
            record = self._ref(key)
            seen[key] = record
            pending.extend(record['parents'])
            payload = record['payload']
            if record['kind'] in SOURCE_KINDS:
                containers = (payload, payload.get('scope', {}))
            else:
                # Ingredient domain records may describe a different substance;
                # only explicit source/target declarations establish this scope.
                continue
            for container in containers:
                if not isinstance(container, dict):
                    raise ValueError('Retained molecular source scope must be an object')
                for field in SCOPE_KINDS:
                    value = container.get(field)
                    if value is not None:
                        # Typed closure is independent of ancestry visit order:
                        # an earlier neutral parent cannot hide a later alias.
                        target(field, value)
                for field in CONDITIONS:
                    if container.get(field) is not None:
                        self._bind(known, field, container[field])
        # Known roots must be typed even if their own payload has no aliases.
        for field, kind in SCOPE_KINDS.items():
            if field in known:
                self._ref(known[field], kind)
        return list(seen)

    def _bound(self, payload, parents, purpose, default='prediction'):
        parents = list(dict.fromkeys(parents))
        self._rights(parents, purpose)
        result = dict(payload, revision=REVISION, purpose=purpose, permitted_uses=[purpose],
                      nature=derived_nature(self.ledger, parents, default=default),
                      qualification='NOT_QUALIFIED', process_compatibility='not_established',
                      synthesis_feasibility='not_established', computational_only=True,
                      bound_record_hashes={key: self._ref(key)['hash'] for key in parents}, **FLAGS)
        _encoded(result)
        return result, parents

    def _plan_payload(self, data, parents):
        p = deepcopy(data)
        fields = {'name', 'material_definition_id', 'process', 'machine_id', 'reference_state',
                  'component_role', 'profile', 'source_ids'}
        if not isinstance(p, dict) or not fields <= set(p) or set(p) - fields - {'purpose'}:
            raise ValueError('Molecular plan requires exactly its declared fields')
        _encoded(p, MAX_DOCUMENT)
        p.setdefault('purpose', 'research')
        _text(p['name'], 'Plan name')
        if not isinstance(p['process'], str) or p['process'] not in PROCESSES:
            raise ValueError('Unsupported molecular research process')
        if p['component_role'] not in ('additive', 'monomer', 'catalyst'):
            raise ValueError('Unsupported molecular component role')
        _text(p['reference_state'], 'Reference state', nullable=True)
        _profile(p['profile'])
        source_ids = _ids(p['source_ids'], 'Source IDs', 1)
        declared = _ids(parents, 'Declared parents')
        for key in source_ids + declared:
            self._ref(key, SOURCE_KINDS)
        definition = self._ref(p['material_definition_id'], 'material_definition')
        scope = {'material_definition_id': definition['id'],
                 'material_id': definition['payload'].get('material_id'),
                 'grade_id': definition['payload'].get('grade_id'),
                 'formulation_id': definition['payload'].get('formulation_id'),
                 'machine_id': p['machine_id'], 'process': p['process'],
                 'reference_state': p['reference_state'], 'component_role': p['component_role']}
        if scope['material_id'] is None:
            raise ValueError('Material definition requires an exact material')
        known = {key: value for key, value in scope.items() if value is not None}
        links = [definition['id']] + source_ids + declared
        links.extend(self._context(links, known))
        return self._bound(dict(p, schema='polyforge.molecular_screening_plan/0.1',
            material_definition_hash=definition['hash'], scope=scope, input_snapshot=deepcopy(p),
            input_digest=digest(p), declared_parent_ids=declared), links, p['purpose'], 'reported')

    def record(self, kind, data, parents=None):
        if not isinstance(kind, str) or kind not in KINDS:
            raise ValueError('Unsupported molecular screening input kind')
        payload, links = self._plan_payload(data, [] if parents is None else parents)
        return self.ledger.append(kind, payload, links)

    def _plan(self, key, purpose):
        record = self._ref(key, 'molecular_screening_plan')
        self._rights([key], purpose)
        try:
            payload, parents = self._plan_payload(record['payload']['input_snapshot'], record['payload']['declared_parent_ids'])
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Frozen molecular plan is incomplete') from exc
        if payload['purpose'] != purpose or record['parents'] != parents or canonical(record['payload']) != canonical(payload):
            raise ValueError('Frozen molecular plan differs from its exact retained declaration')
        return record

    def _artifact(self, key, maximum):
        record = self._ref(key, 'evidence_artifact')
        size = record['payload'].get('size_bytes')
        _integer(size, 'Artifact size', 0, maximum)
        return record

    def _document(self, artifact, plan, role, known, parents, purpose):
        original = _json(self.artifacts.read(artifact['id']), MAX_DOCUMENT)
        fields = {'schema', 'plan_id', 'plan_hash', 'material_definition_id', 'role', 'origin', 'producer', 'rows'}
        _obj(original, 'Molecular input document', fields)
        if (original['schema'] != INPUT_SCHEMA or original['plan_id'] != plan['id'] or
                original['plan_hash'] != plan['hash'] or original['material_definition_id'] != plan['payload']['material_definition_id'] or
                original['role'] != role):
            raise ValueError('Molecular input binds another plan/hash/target/role')
        if original['origin'] not in ('synthetic', 'reported', 'prediction'):
            raise ValueError('Molecular origin must be synthetic, reported or prediction')
        synthetic_parent = derived_nature(self.ledger, artifact['parents']) == 'synthetic'
        expected = 'synthetic' if synthetic_parent else original['origin']
        if artifact['payload'].get('nature') != expected:
            raise ValueError('Molecular artifact nature differs from its origin/source ancestry')
        producer = _obj(original['producer'], 'Molecular producer', {'name', 'revision', 'model_artifact_id'})
        _text(producer['name'], 'Producer name')
        _text(producer['revision'], 'Producer revision', nullable=True)
        if producer['model_artifact_id'] is not None:
            model = self._ref(producer['model_artifact_id'], 'evidence_artifact')
            parents.extend(self._context([model['id']], known))
            self._rights(parents, purpose)
        _rows(original['rows'], 1)
        return original

    def _prepare(self, data):
        p = deepcopy(data)
        fields = {'plan_id', 'candidate_artifact_id', 'reference_artifact_id'}
        if not isinstance(p, dict) or not fields <= set(p) or set(p) - fields - {'purpose'}:
            raise ValueError('Screening requires exact plan/candidate/reference artifact fields')
        p.setdefault('purpose', 'research')
        plan = self._plan(p['plan_id'], p['purpose'])
        known = {k: v for k, v in plan['payload']['scope'].items() if v is not None}
        candidate = self._artifact(p['candidate_artifact_id'], MAX_DOCUMENT)
        reference = None if p['reference_artifact_id'] is None else self._artifact(p['reference_artifact_id'], MAX_DOCUMENT)
        roots = [plan['id'], candidate['id']] + ([reference['id']] if reference else [])
        parents = self._context(roots, known)
        # Check both complete ancestries before reading either source document.
        self._rights(parents, p['purpose'])
        original = self._document(candidate, plan, 'candidates', known, parents, p['purpose'])
        original_reference = self._document(reference, plan, 'reference', known, parents, p['purpose']) if reference else None
        request = {'rows': deepcopy(original['rows']), 'reference_rows': deepcopy(original_reference['rows']) if reference else [],
                   'profile': deepcopy(plan['payload']['profile'])}
        if request['profile']['selection']['require_novel'] and reference is None:
            raise ValueError('Novelty selection requires an explicit reference artifact')
        _encoded(request, MAX_REQUEST)
        parents = list(dict.fromkeys(parents))
        self._rights(parents, p['purpose'])
        return {'input': p, 'plan': plan, 'parents': parents, 'request': request,
                'candidate': candidate, 'reference': reference}

    def _validate_output(self, response, request):
        if not isinstance(response, dict):
            raise ValueError('Molecular worker response requires an object')
        response = deepcopy(response)
        diagnostics = response.pop('diagnostics', None)
        if diagnostics is not None and (not isinstance(diagnostics, str) or len(diagnostics) > 16000):
            raise ValueError('Molecular worker diagnostics must be bounded text')
        _encoded(response)
        required = set(SCIENCE_FIELDS) | set(IDENTITY_FIELDS) | {'schema'}
        if not required <= set(response) or response['schema'] != 'polyforge.molecular_screening/0.1':
            raise ValueError('Molecular worker returned an incomplete scientific schema')
        if canonical(response['profile']) != canonical(request['profile']):
            raise ValueError('Molecular worker changed the exact screening profile')
        for field in ('identity_revision', 'worker_revision', 'screening_revision'):
            _text(response[field], 'Worker ' + field)
        for field in ('worker_code_sha256', 'screening_code_sha256'):
            if not isinstance(response[field], str) or not _SHA.fullmatch(response[field]):
                raise ValueError('Worker code SHA-256 identity is required')
        versions = response['versions']
        if (not isinstance(versions, dict) or not 1 <= len(versions) <= 32 or
                not {'rdkit', 'numpy', 'scipy', 'scikit-learn', 'polyforge-materials-worker'} <= set(versions)):
            raise ValueError('Worker versions require a bounded identity mapping')
        for key, value in versions.items():
            _text(key, 'Version package', 100); _text(value, 'Version', 100)
        rows, references = response['rows'], response['reference_rows']
        for received, supplied in ((rows, request['rows']), (references, request['reference_rows'])):
            if not isinstance(received, list) or len(received) != len(supplied):
                raise ValueError('Worker row membership/count differs from original input')
            for row, original in zip(received, supplied):
                common_fields = {'row_id', 'original_smiles', 'parsed_valid', 'supported',
                                 'canonical_smiles', 'representation_key', 'reasons'}
                if (not isinstance(row, dict) or not common_fields <= set(row) or row.get('row_id') != original['row_id'] or
                        row.get('original_smiles') != original['smiles']):
                    raise ValueError('Worker changed original row identity/order/structure')
                for flag in ('parsed_valid', 'supported'):
                    if type(row.get(flag)) is not bool:
                        raise ValueError('Worker molecular validity must be explicit boolean data')
                if row['supported']:
                    if not row['parsed_valid']:
                        raise ValueError('Supported molecules must also be parsed valid')
                    _text(row.get('canonical_smiles'), 'Canonical molecule', 4096)
                    if not isinstance(row.get('representation_key'), str) or not _SHA.fullmatch(row['representation_key']):
                        raise ValueError('Worker canonical representation identity is required')
                if received is references and not (row['parsed_valid'] and row['supported']):
                    raise ValueError('Explicit reference rows must be valid supported molecules')
        selected = _ids(response['selected_ids'], 'Selected row IDs', maximum=32)
        by_id = {row['row_id']: row for row in rows}
        if not set(selected) <= set(by_id) or len(selected) > request['profile']['selection']['budget']:
            raise ValueError('Worker selected rows exceed the supplied candidates/budget')
        for row in rows:
            row_fields = {'descriptor_values', 'constraint_status', 'objective_scores', 'aggregate_score',
                          'duplicate_of', 'novel_to_reference', 'nearest_reference', 'selected', 'selection_reason'}
            if not row_fields <= set(row):
                raise ValueError('Worker candidate result is missing declared scientific fields')
            if type(row.get('selected')) is not bool or row['selected'] != (row['row_id'] in selected):
                raise ValueError('Worker selected flags differ from selected identities')
            if row.get('constraint_status') not in ('eligible', 'ineligible', 'unresolved'):
                raise ValueError('Worker constraint status must remain explicit')
            if row['selected'] and (not row['supported'] or row['constraint_status'] != 'eligible' or row.get('duplicate_of') is not None):
                raise ValueError('Worker selected an ineligible or duplicate candidate')
            values = _obj(row.get('descriptor_values'), 'Worker descriptors', DESCRIPTORS)
            for name, unit in DESCRIPTORS.items():
                _obj(values[name], 'Descriptor value', {'value', 'unit'})
                if values[name]['unit'] != unit:
                    raise ValueError('Worker changed descriptor units')
                _number(values[name]['value'], 'Descriptor value', True)
            aggregate = _number(row['aggregate_score'], 'Aggregate score', True)
            if aggregate is not None and not 0 <= aggregate <= 1:
                raise ValueError('Worker aggregate score must lie in [0,1]')
            objectives = request['profile']['objectives'] if row['supported'] else []
            if not isinstance(row['objective_scores'], list) or len(row['objective_scores']) != len(objectives):
                raise ValueError('Worker objective score membership differs from the profile')
            for score, objective in zip(row['objective_scores'], objectives):
                _obj(score, 'Worker objective score', {'descriptor', 'goal', 'weight', 'normalized_weight', 'score'})
                if any(canonical(score[key]) != canonical(objective[key]) for key in ('descriptor', 'goal', 'weight')):
                    raise ValueError('Worker changed objective identity, direction or supplied weight')
                for key in ('normalized_weight', 'score'):
                    value = _number(score[key], 'Objective ' + key, key == 'score')
                    if value is not None and not 0 <= value <= 1:
                        raise ValueError('Normalized objective weights/scores must lie in [0,1]')
            if row.get('duplicate_of') is not None and row['duplicate_of'] not in by_id:
                raise ValueError('Worker duplicate identity is not a submitted row')
            if not isinstance(row.get('reasons'), list) or len(row['reasons']) > 64:
                raise ValueError('Worker reasons require a bounded list')
            for reason in row['reasons']:
                _text(reason, 'Worker reason', 1000)
            _text(row.get('selection_reason'), 'Selection reason', 1000)
            if not references and (row.get('novel_to_reference') is not None or row.get('nearest_reference') is not None):
                raise ValueError('Absent reference must retain unknown novelty/similarity')
            if references and row['supported']:
                if type(row['novel_to_reference']) is not bool:
                    raise ValueError('Reference novelty must be an explicit boolean')
                nearest = _obj(row['nearest_reference'], 'Nearest reference', {'row_id', 'similarity'})
                if nearest['row_id'] not in {ref['row_id'] for ref in references} or not 0 <= _number(nearest['similarity'], 'Reference similarity') <= 1:
                    raise ValueError('Nearest-reference identity or similarity is invalid')
        pairwise = _obj(response['pairwise_similarity'], 'Pairwise similarity', {'row_ids', 'matrix'})
        supported = [row['row_id'] for row in rows if row['supported']]
        if pairwise['row_ids'] != supported or not isinstance(pairwise['matrix'], list) or len(pairwise['matrix']) != len(supported):
            raise ValueError('Worker pairwise matrix identity/shape differs from supported rows')
        for line in pairwise['matrix']:
            if not isinstance(line, list) or len(line) != len(supported):
                raise ValueError('Worker pairwise matrix must be square')
            for value in line:
                if not 0 <= _number(value, 'Pairwise similarity') <= 1:
                    raise ValueError('Worker similarity must lie in [0,1]')
        for i, line in enumerate(pairwise['matrix']):
            if line[i] != 1 or any(value != pairwise['matrix'][j][i] for j, value in enumerate(line)):
                raise ValueError('Worker pairwise similarities must be symmetric with unit self-similarity')
        metrics = response['metrics']
        if not isinstance(metrics, dict):
            raise ValueError('Worker metrics require an object')
        counts = {'submitted_count': len(rows), 'parsed_valid_count': sum(r['parsed_valid'] for r in rows),
                  'supported_count': len(supported), 'unique_supported_count': len({r['representation_key'] for r in rows if r['supported']}),
                  'eligible_count': sum(r['constraint_status'] == 'eligible' for r in rows), 'selected_count': len(selected)}
        for key, value in counts.items():
            if type(metrics.get(key)) is not int or metrics[key] != value:
                raise ValueError('Worker metric counts do not match retained rows')
        fractions = ('validity_fraction', 'unique_fraction', 'novel_fraction', 'nearest_reference_similarity_mean', 'internal_diversity')
        if not set(fractions) <= set(metrics):
            raise ValueError('Worker fractional metrics must all be present, including unknowns')
        for key in fractions:
            value = _number(metrics.get(key), 'Worker metric', True)
            if value is not None and not 0 <= value <= 1:
                raise ValueError('Worker fractional metric must lie in [0,1]')
        if not references and any(metrics.get(key) is not None for key in ('novel_fraction', 'nearest_reference_similarity_mean')):
            raise ValueError('Reference-dependent metrics must remain unknown without a reference')
        if not supported and any(metrics[key] is not None for key in fractions if key != 'validity_fraction'):
            raise ValueError('Zero-denominator cohort metrics must remain unknown')
        fp = response['fingerprint_contract']
        if (not isinstance(fp, dict) or fp.get('include_chirality') is not True or
                any(canonical(fp.get(k)) != canonical(request['profile']['fingerprint'][k]) for k in ('radius', 'n_bits')) or
                fp.get('rdkit_version') != versions.get('rdkit')):
            raise ValueError('Worker fingerprint contract differs from the declared representation')
        if not isinstance(response['metric_definitions'], dict) or not isinstance(response['limitations'], list):
            raise ValueError('Worker metric definitions and limitations must be retained')
        return response, diagnostics

    def _blob(self, raw, name, parents, purpose):
        return self.artifacts.put(raw, name, 'application/json', list(dict.fromkeys(parents)),
            {'permitted_uses': [purpose], 'nature': derived_nature(self.ledger, parents), 'capture_channel': 'transformation'})

    def _failure(self, prepared, error, operation, screening_id=None):
        purpose = prepared['input']['purpose']
        parents = prepared['parents'] + ([screening_id] if screening_id else [])
        diagnostics = str(getattr(error, 'diagnostics', ''))[-16000:]
        with self.ledger.transaction():
            request = self._blob(_encoded(prepared['request'], MAX_REQUEST), 'molecular-worker-request.json', parents, purpose)
            detail = self._blob(_encoded({'error': str(error)[:4000], 'stderr': diagnostics}),
                                'molecular-worker-failure.json', parents + [request['id']], purpose)
            payload, links = self._bound({'schema': 'polyforge.molecular_screening_failure/0.1', 'status': 'failed',
                'operation': operation, 'plan_id': prepared['plan']['id'], 'scope': deepcopy(prepared['plan']['payload']['scope']),
                'screening_id': screening_id,
                'input_snapshot': prepared['input'], 'input_digest': digest(prepared['input']),
                'request_artifact_id': request['id'], 'diagnostics_artifact_id': detail['id'],
                'error': str(error)[:4000], 'error_type': type(error).__name__}, parents + [request['id'], detail['id']], purpose)
            failure = self.ledger.append('molecular_screening_failure', payload, links)
        result = ValueError(str(error))
        result.result_record_id = failure['id']
        return result

    def _invoke(self, prepared):
        response = self.service.material_ml.worker.call('screen_molecular_candidates', deepcopy(prepared['request']), timeout=120)
        return self._validate_output(response, prepared['request'])

    def _result_payload(self, prepared, response, request_artifact, response_artifact, diagnostics_artifact):
        p, plan = prepared['input'], prepared['plan']
        parents = prepared['parents'] + [request_artifact['id'], response_artifact['id']]
        if diagnostics_artifact is not None:
            parents.append(diagnostics_artifact['id'])
        payload = {key: deepcopy(response[key]) for key in SCIENCE_FIELDS}
        payload.update(schema='polyforge.molecular_screening_result/0.1',
            status='screened' if response['selected_ids'] else 'no_selected_candidate', plan_id=plan['id'], plan_hash=plan['hash'],
            material_definition_id=plan['payload']['material_definition_id'],
            material_definition_hash=plan['payload']['material_definition_hash'], scope=deepcopy(plan['payload']['scope']),
            original_candidate_artifact_id=prepared['candidate']['id'],
            original_candidate_sha256=prepared['candidate']['payload']['sha256'],
            original_reference_artifact_id=prepared['reference']['id'] if prepared['reference'] else None,
            original_reference_sha256=prepared['reference']['payload']['sha256'] if prepared['reference'] else None,
            request_artifact_id=request_artifact['id'], request_sha256=request_artifact['payload']['sha256'],
            response_artifact_id=response_artifact['id'], response_sha256=response_artifact['payload']['sha256'],
            diagnostics_artifact_id=diagnostics_artifact['id'] if diagnostics_artifact else None,
            input_snapshot=deepcopy(p), input_digest=digest(p),
            worker_identity={key: deepcopy(response[key]) for key in IDENTITY_FIELDS},
            interpretation='Encoded molecular structure/descriptor research criteria only; no material performance or IP novelty claim.')
        return self._bound(payload, parents, p['purpose'])

    def screen(self, data):
        prepared = self._prepare(data)
        try:
            response, diagnostics = self._invoke(prepared)
        except ValueError as exc:
            raise self._failure(prepared, exc, 'screen_molecular_candidates') from exc
        purpose, parents = prepared['input']['purpose'], prepared['parents']
        with self.ledger.transaction():
            request = self._blob(_encoded(prepared['request'], MAX_REQUEST), 'molecular-worker-request.json', parents, purpose)
            answer = self._blob(_encoded(response), 'molecular-worker-response.json', parents + [request['id']], purpose)
            diagnostic = self._blob(_encoded({'stderr': diagnostics}), 'molecular-worker-stderr.json',
                                    parents + [request['id']], purpose) if diagnostics else None
            payload, links = self._result_payload(prepared, response, request, answer, diagnostic)
            record = self.ledger.append('molecular_screening_result', payload, links)
        return {'record': record, 'result': record['payload']}

    def _reconstruct(self, screening_id, purpose):
        record = self._ref(screening_id, 'molecular_screening_result')
        self._rights([record['id']], purpose)
        try:
            p = record['payload']
            prepared = self._prepare(p['input_snapshot'])
            request = self._artifact(p['request_artifact_id'], MAX_REQUEST)
            answer = self._artifact(p['response_artifact_id'], MAX_RESULT)
            diagnostic = self._artifact(p['diagnostics_artifact_id'], MAX_DOCUMENT) if p['diagnostics_artifact_id'] else None
            self._rights(prepared['parents'] + [request['id'], answer['id']] + ([diagnostic['id']] if diagnostic else []), purpose)
            raw_request = self.artifacts.read(request['id'])
            if raw_request != _encoded(prepared['request'], MAX_REQUEST):
                raise ValueError('Retained molecular request differs from original source documents')
            raw_response = self.artifacts.read(answer['id'])
            response, unexpected_diagnostic = self._validate_output(_json(raw_response, MAX_RESULT), prepared['request'])
            if unexpected_diagnostic is not None or raw_response != _encoded(response):
                raise ValueError('Retained response must contain deterministic scientific JSON only')
            if diagnostic:
                detail = _obj(_json(self.artifacts.read(diagnostic['id']), MAX_DOCUMENT), 'Retained diagnostics', {'stderr'})
                if not isinstance(detail['stderr'], str) or len(detail['stderr']) > 16000:
                    raise ValueError('Retained stderr diagnostics are malformed')
            payload, parents = self._result_payload(prepared, response, request, answer, diagnostic)
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Retained molecular screening is incomplete') from exc
        if payload['purpose'] != purpose or parents != record['parents'] or canonical(payload) != canonical(p):
            raise ValueError('Retained molecular screening differs from its bound inputs/scientific response')
        return record, prepared, response

    def replay(self, screening_id, purpose='research'):
        """Read-only source reconstruction and one actual offline recomputation."""
        record, prepared, retained = self._reconstruct(screening_id, purpose)
        response, _ = self._invoke(prepared)
        if canonical(response) != canonical(retained):
            raise ValueError('Molecular replay differs from the retained worker identity or scientific result')
        return record

    def _verification_payload(self, screening, purpose):
        return self._bound({'schema': 'polyforge.molecular_screening_verification/0.1',
            'status': 'verified_computation', 'screening_id': screening['id'], 'screening_hash': screening['hash'],
            'scope': deepcopy(screening['payload']['scope']), 'worker_identity': deepcopy(screening['payload']['worker_identity']),
            'verified_result_digest': digest(screening['payload']),
            'input_snapshot': {'screening_id': screening['id'], 'purpose': purpose},
            'verification_scope': 'original_bytes_scope_and_offline_worker_recomputation_not_source_authenticity'},
            [screening['id']], purpose)

    def verify(self, data):
        if not isinstance(data, dict) or 'screening_id' not in data or set(data) - {'screening_id', 'purpose'}:
            raise ValueError('Molecular verification requires screening_id and optional research purpose')
        purpose = data.get('purpose', 'research')
        record, prepared, retained = self._reconstruct(data['screening_id'], purpose)
        try:
            response, _ = self._invoke(prepared)
        except ValueError as exc:
            raise self._failure(prepared, exc, 'verify_molecular_screening', record['id']) from exc
        if canonical(response) != canonical(retained):
            raise ValueError('Molecular replay differs from the retained worker identity or scientific result')
        payload, parents = self._verification_payload(record, purpose)
        verification = self.ledger.append('molecular_screening_verification', payload, parents)
        return {'record': verification, 'result': verification['payload']}

    def validate_verification(self, verification_id, purpose='research'):
        """Validate a retained proof and recompute once without appending records."""
        verification = self._ref(verification_id, 'molecular_screening_verification')
        self._rights([verification['id']], purpose)
        try:
            screening = self.replay(verification['payload']['screening_id'], purpose)
            payload, parents = self._verification_payload(screening, purpose)
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Retained molecular verification is incomplete') from exc
        if parents != verification['parents'] or canonical(payload) != canonical(verification['payload']):
            raise ValueError('Retained molecular verification differs from the exact screening identity')
        return {'screening': screening, 'verification': verification}

    def operate(self, operation, data):
        if not isinstance(operation, str) or operation not in OPERATIONS:
            raise ValueError('Unsupported molecular screening operation')
        _encoded(data, MAX_DOCUMENT)
        return {'screen_molecular_candidates': self.screen, 'verify_molecular_screening': self.verify}[operation](data)

    def state(self):
        return {'schema': REVISION, 'collections': {
            'plans': self.ledger.list('molecular_screening_plan'),
            'screenings': self.ledger.list('molecular_screening_result'),
            'verifications': self.ledger.list('molecular_screening_verification'),
            'failures': self.ledger.list('molecular_screening_failure')}, 'qualification': 'NOT_QUALIFIED', **FLAGS}
