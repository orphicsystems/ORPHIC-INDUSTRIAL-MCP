"""Offline source-bound discovery briefs and scientific-review preparation.

Authored text, cited interpretations and proposed experiments remain drafts.
The module checks retained identities and review completeness, never scientific
truth, laboratory capability, physical qualification or permission to act.
"""
from copy import deepcopy
import hashlib
import json
import math
import re

from .json_input import finite_float
from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset({'discovery_brief'})
OPERATIONS = frozenset({'compile_discovery_brief', 'review_discovery_brief'})
SECTIONS = ('hypothesis', 'mechanism', 'comparison', 'novelty', 'test_plan',
            'expected_outcomes', 'limitations')
REVISION = 'polyforge.discovery_review/0.1'
MAX_BYTES = 2 * 1024 * 1024
SCOPE_KINDS = {'material_definition_id': 'material_definition', 'material_id': 'material',
               'grade_id': 'grade', 'formulation_id': 'formulation_revision', 'machine_id': 'machine'}
SCOPE_FIELDS = tuple(SCOPE_KINDS) + ('process', 'reference_state', 'component_role')
BRIEF_FIELDS = {'name', 'question_id', 'hypothesis_id', 'screening_id',
                'selected_candidate_ids', 'sections', 'relations', 'tests'}
TEST_FIELDS = {'id', 'requirement_id', 'criterion_index', 'operation', 'method_revision',
               'unit', 'conditions', 'controls', 'rival_hypothesis', 'falsifier'}
FLAGS = {'truth_established': False, 'physical_qualification_established': False,
         'source_authenticity_established': False, 'production_authorized': False,
         'procurement_authorized': False, 'machine_write_enabled': False,
         'physical_execution_authorized': False, 'external_message_sent': False,
         'motion_authorized': False, 'controller_runtime_bound': False}


def _text(value, name, limit=300, nullable=False):
    if value is None and nullable:
        return None
    if (not isinstance(value, str) or not value.strip() or len(value) > limit or
            any(ord(c) < 32 and c not in '\n\r\t' or ord(c) == 127 for c in value)):
        raise ValueError(name + ' requires bounded nonblank text')
    return value


def _object(value, name, fields=None):
    if not isinstance(value, dict) or fields is not None and set(value) != set(fields):
        raise ValueError(name + ' requires its declared object fields')
    return value


def _ids(value, name, maximum=32, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(name + ' requires a bounded ID list')
    for key in value:
        _text(key, name)
    if len(set(value)) != len(value):
        raise ValueError(name + ' must contain distinct IDs')
    return value[:]


def _identifier(value, name):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value):
        raise ValueError(name + ' requires a bounded ASCII identifier')
    return value


def _bounded(value):
    pending = [(value, 0)]
    count = 0
    while pending:
        item, depth = pending.pop()
        count += 1
        if depth > 24 or count > 20000:
            raise ValueError('Discovery input exceeds structural bounds')
        if isinstance(item, dict):
            if any(not isinstance(key, str) for key in item):
                raise ValueError('Discovery JSON keys must be text')
            pending.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, list):
            pending.extend((v, depth + 1) for v in item)
        elif item is None or type(item) in (str, bool, int):
            pass
        elif type(item) is float and math.isfinite(item):
            pass
        else:
            raise ValueError('Discovery input must be finite JSON')
    try:
        if len(canonical(value).encode()) > MAX_BYTES:
            raise ValueError('Discovery input exceeds 2 MiB')
    except (TypeError, OverflowError, RecursionError, UnicodeError) as exc:
        raise ValueError('Discovery input must be bounded finite JSON') from exc


def _input(value, fields):
    _object(value, 'Discovery input')
    if not fields <= set(value) or set(value) - fields - {'purpose'}:
        raise ValueError('Discovery input requires exactly its declared fields')
    _bounded(value)
    result = deepcopy(value)
    result.setdefault('purpose', 'research')
    if result['purpose'] != 'research':
        raise ValueError('Discovery review supports research purpose only')
    return result


def _incomplete(value):
    if value is None or isinstance(value, str) and not value.strip():
        return True
    if isinstance(value, (dict, list)):
        children = value.values() if isinstance(value, dict) else value
        return not value or any(_incomplete(item) for item in children)
    return False


def _json(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError('Candidate artifact exceeds 2 MiB')
    def pairs(entries):
        result = {}
        for key, value in entries:
            if key in result:
                raise ValueError('Duplicate candidate JSON key')
            result[key] = value
        return result
    def invalid(_):
        raise ValueError('Nonfinite candidate JSON')
    try:
        result = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                            parse_float=finite_float, parse_constant=invalid)
        _bounded(result)
        return result
    except (UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError('Candidate artifact must be strict bounded UTF-8 JSON') from exc


class DiscoveryReview:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    def _ref(self, key, kind=None):
        record = self.ledger.get(_text(key, 'Record ID'))
        if kind is not None and record['kind'] != kind:
            raise ValueError('Discovery reference must be ' + kind)
        identity = {k: v for k, v in record.items() if k not in ('sequence', 'hash')}
        if digest(identity) != record['hash']:
            raise ValueError('Retained discovery reference hash differs from its contents')
        return record

    def _rights(self, keys, purpose):
        if purpose != 'research':
            raise ValueError('Discovery review supports research purpose only')
        require_use(self.ledger, list(dict.fromkeys(keys)), purpose)

    def _scope_sources(self, roots, scope, purpose):
        """Reject known contradictions without filling any original unknowns."""
        known, links, related = {}, [], set()
        pending = list(roots)
        def bind(field, value):
            if value is None:
                return
            _text(value, 'Declared discovery ' + field)
            if field in known and known[field] != value:
                raise ValueError('Conflicting discovery scope ' + field)
            known[field] = value
            if field in SCOPE_KINDS and value not in related:
                record = self._ref(value, SCOPE_KINDS[field])
                related.add(value)
                pending.append(value)
                # Follow exact typed aliases, not ingredient/component graphs.
                if field in ('material_definition_id', 'grade_id', 'formulation_id'):
                    for child in SCOPE_KINDS:
                        if child != field and record['payload'].get(child) is not None:
                            bind(child, record['payload'][child])
                if field == 'machine_id' and known.get('process') is not None:
                    if known['process'] not in record['payload'].get('processes', []):
                        raise ValueError('Discovery machine does not advertise the declared process')
        for field in SCOPE_FIELDS:
            bind(field, scope[field])
        seen = set()
        scoped_kinds = {'source', 'claim', 'evidence_artifact', 'hypothesis', 'research_question',
                        'requirement_revision', 'molecular_screening_plan', 'molecular_screening_result'}
        while pending:
            key = pending.pop(0)
            if key in seen:
                continue
            if len(seen) >= 1024:
                raise ValueError('Discovery ancestry exceeds 1024 records')
            seen.add(key)
            record = self._ref(key)
            links.append(key)
            pending.extend(record['parents'])
            if record['kind'] not in scoped_kinds:
                continue
            payload = record['payload']
            for container in (payload, payload.get('scope', {})):
                _object(container, 'Retained discovery source scope')
                for field in SCOPE_FIELDS:
                    bind(field, container.get(field))
            if record['kind'] == 'claim':
                pending.append(self._ref(payload.get('source_id'), 'source')['id'])
        # process may have been encountered after machine; check the final set.
        if known.get('machine_id') and known.get('process'):
            if known['process'] not in self._ref(known['machine_id'], 'machine')['payload'].get('processes', []):
                raise ValueError('Discovery machine/process contradiction')
        self._rights(links, purpose)
        return links

    def _claim(self, key, definition_id, purpose):
        claim = self._ref(key, 'claim')
        source = self._ref(claim['payload'].get('source_id'), 'source')
        self._rights([key, source['id']], purpose)
        p, s = claim['payload'], source['payload']
        content = s.get('content')
        if not isinstance(content, str) or len(content) > MAX_BYTES:
            raise ValueError('Claim source content must be bounded retained text')
        try:
            content_bytes = content.encode('utf-8')
            if len(content_bytes) > MAX_BYTES:
                raise ValueError('Claim source exceeds the 2 MiB evidence bound')
            source_hash = hashlib.sha256(content_bytes).hexdigest()
        except UnicodeError as exc:
            raise ValueError('Claim source requires valid Unicode') from exc
        if s.get('content_sha256') != source_hash or p.get('source_sha256') != source_hash:
            raise ValueError('Claim original source hash differs')
        span = _object(p.get('span'), 'Claim span', {'start', 'end', 'quote'})
        if (p.get('offset_kind') != 'unicode_codepoint' or
                type(span['start']) is not int or type(span['end']) is not int or
                not 0 <= span['start'] < span['end'] <= len(content) or
                span['quote'] != content[span['start']:span['end']] or source['id'] not in claim['parents']):
            raise ValueError('Claim original Unicode span or source ancestry differs')
        _text(p.get('text'), 'Claim interpretation', 16000)
        scope = _object(p.get('scope'), 'Claim scope')
        target = scope.get('material_definition_id')
        if target is not None and target != definition_id:
            raise ValueError('Claim binds another material definition')
        return {'claim_id': key, 'claim_hash': claim['hash'], 'source_id': source['id'],
                'source_record_hash': source['hash'], 'source_content_sha256': source_hash,
                'span': deepcopy(span), 'offset_kind': 'unicode_codepoint',
                'claim_text': p['text'], 'claim_scope': deepcopy(scope),
                'scope_state': 'scope_unknown' if target is None else 'exact_definition',
                'citation_identity': 'matched_retained_span', 'interpretation_status': 'unreviewed'}

    def _screen_context(self, screening):
        p = screening['payload']
        plan = self._ref(p.get('plan_id'), 'molecular_screening_plan')
        definition = self._ref(p.get('material_definition_id'), 'material_definition')
        d, m = definition['payload'], plan['payload']
        expected = {'material_definition_id': definition['id'], 'material_id': d.get('material_id'),
                    'grade_id': d.get('grade_id'), 'formulation_id': d.get('formulation_id'),
                    **{key: m.get(key) for key in ('machine_id', 'process', 'reference_state', 'component_role')}}
        if (m.get('material_definition_id') != definition['id'] or p.get('scope') != expected or
                m.get('scope') != expected or expected['material_id'] is None):
            raise ValueError('Screening scope differs from its exact plan and definition')
        if (p.get('plan_hash') != plan['hash'] or p.get('material_definition_hash') != definition['hash']
                or m.get('material_definition_hash') != definition['hash']):
            raise ValueError('Screening frozen plan/definition hash differs')
        _object(p['scope'], 'Screening scope', SCOPE_FIELDS)
        if expected['process'] not in {'injection_moulding', 'extrusion_blow_moulding',
                                       'injection_stretch_blow_moulding', 'lsr_moulding'}:
            raise ValueError('Unsupported discovery process')
        if expected['component_role'] not in {'additive', 'monomer', 'catalyst'}:
            raise ValueError('Unsupported molecular component role')
        _text(expected['reference_state'], 'Reference state', nullable=True)
        artifact = self._ref(p.get('original_candidate_artifact_id'), 'evidence_artifact')
        return plan, definition, artifact, expected

    def _candidate_rows(self, screening, plan, definition, artifact, selected):
        if artifact['payload'].get('size_bytes', MAX_BYTES + 1) > MAX_BYTES:
            raise ValueError('Candidate artifact exceeds 2 MiB')
        raw = self.artifacts.read(artifact['id'])
        doc = _object(_json(raw), 'Original candidates', {'schema', 'plan_id', 'plan_hash',
            'material_definition_id', 'role', 'origin', 'producer', 'rows'})
        if (doc['schema'] != 'polyforge.molecular_candidate_rows/0.1' or doc['role'] != 'candidates'
                or doc['plan_id'] != plan['id'] or doc['plan_hash'] != plan['hash']
                or doc['material_definition_id'] != definition['id']):
            raise ValueError('Original candidate artifact binds another screening plan/definition')
        originals = doc['rows']
        if not isinstance(originals, list) or not 1 <= len(originals) <= 256:
            raise ValueError('Original candidate rows must be bounded')
        original_ids = []
        for row in originals:
            _object(row, 'Original candidate row', {'row_id', 'smiles'})
            original_ids.append(_identifier(row['row_id'], 'Candidate row ID'))
            if row['smiles'] is not None and (not isinstance(row['smiles'], str) or len(row['smiles']) > 4096):
                raise ValueError('Original candidate structure must be bounded text or unknown')
        if len(set(original_ids)) != len(original_ids):
            raise ValueError('Original candidate row IDs must be distinct')
        rows = screening['payload'].get('rows')
        if not isinstance(rows, list) or len(rows) != len(originals):
            raise ValueError('Screening candidate membership differs from original rows')
        for row, original in zip(rows, originals):
            if not isinstance(row, dict) or row.get('row_id') != original['row_id'] or row.get('original_smiles') != original['smiles']:
                raise ValueError('Screening candidate identity/order differs from original rows')
        selected_ids = _ids(screening['payload'].get('selected_ids'), 'Screened selection', 32)
        if (set(selected_ids) - set(original_ids) or set(selected) - set(selected_ids) or
                any(row.get('selected') is not (row['row_id'] in selected_ids) for row in rows)):
            raise ValueError('Brief candidates must be exact originally screened selections')
        index = {row['row_id']: (i, row) for i, row in enumerate(rows)}
        return [{'row_id': key, 'original_row_index': index[key][0],
                 'original_smiles': originals[index[key][0]]['smiles'],
                 'screening_row': deepcopy(index[key][1]), 'source_artifact_id': artifact['id'],
                 'source_artifact_sha256': hashlib.sha256(raw).hexdigest()} for key in selected]

    def _build(self, data, declared_parents):
        p = _input(data, BRIEF_FIELDS)
        _text(p['name'], 'Discovery brief name')
        selected = _ids(p['selected_candidate_ids'], 'Selected candidates', 32, 1)
        for key in selected:
            _identifier(key, 'Selected candidate')
        question = self._ref(p['question_id'], 'research_question')
        hypothesis = self._ref(p['hypothesis_id'], 'hypothesis')
        screening = self._ref(p['screening_id'], 'molecular_screening_result')
        plan, definition, artifact, scope = self._screen_context(screening)
        roots = declared_parents + [question['id'], hypothesis['id'], screening['id'], plan['id'], definition['id'], artifact['id']]
        requirements = []
        for key in _ids(question['payload'].get('requirement_refs', []), 'Question requirements', 32):
            requirement = self._ref(key, 'requirement_revision')
            criteria = requirement['payload'].get('criteria')
            if not isinstance(criteria, list) or not 1 <= len(criteria) <= 128:
                raise ValueError('Question requirement needs bounded criteria')
            roots.append(key)
            for index, criterion in enumerate(criteria):
                _object(criterion, 'Requirement criterion')
                _bounded(criterion)
                for field in ('property', 'unit', 'method_revision'):
                    _text(criterion.get(field), 'Criterion ' + field)
                requirements.append({'requirement_id': key, 'requirement_hash': requirement['hash'],
                    'criterion_index': index, 'criterion_hash': digest(criterion), 'criterion': deepcopy(criterion)})
        evidence = {field: _ids(hypothesis['payload'].get(field, []), 'Hypothesis evidence', 128)
                    for field in ('supporting_ids', 'conflicting_ids')}
        if set(evidence['supporting_ids']) & set(evidence['conflicting_ids']):
            raise ValueError('Hypothesis cannot simultaneously support and conflict with one evidence record')
        roots.extend(evidence['supporting_ids'] + evidence['conflicting_ids'])
        sections = _object(p['sections'], 'Discovery sections', SECTIONS)
        claim_ids = set()
        normalized = {}
        for key in SECTIONS:
            section = _object(sections[key], 'Discovery section', {'text', 'claim_ids'})
            _text(section['text'], 'Section draft', 8000, True)
            claims = _ids(section['claim_ids'], 'Section claims', 8)
            claim_ids.update(claims)
            normalized[key] = dict(deepcopy(section), interpretation_status='unreviewed')
        relations = p['relations']
        if not isinstance(relations, list) or len(relations) > 32:
            raise ValueError('Discovery relations must be a bounded list')
        relation_ids = set()
        for row in relations:
            _object(row, 'Directed discovery relation', {'id', 'from_section', 'to_section', 'relation', 'claim_ids'})
            key = _identifier(row['id'], 'Relation ID')
            if key in relation_ids or row['from_section'] not in SECTIONS or row['to_section'] not in SECTIONS or row['from_section'] == row['to_section']:
                raise ValueError('Relations require distinct IDs and distinct existing directed endpoints')
            relation_ids.add(key)
            if row['relation'] not in ('supports', 'challenges', 'contextual'):
                raise ValueError('Unsupported attributed relation')
            claim_ids.update(_ids(row['claim_ids'], 'Relation claims', 8, 1))
        for key in evidence['supporting_ids'] + evidence['conflicting_ids']:
            if self._ref(key)['kind'] == 'claim':
                claim_ids.add(key)
        roots.extend(sorted(claim_ids))
        # All declared/inherited rights and aliases are checked before bytes or
        # citation text are interpreted; nulls in scope remain untouched.
        self._rights(roots, p['purpose'])
        links = self._scope_sources(roots, scope, p['purpose'])
        candidates = self._candidate_rows(screening, plan, definition, artifact, selected)
        citations = []
        for key in sorted(claim_ids):
            citation = self._claim(key, definition['id'], p['purpose'])
            citation['section_ids'] = [name for name in SECTIONS if key in sections[name]['claim_ids']]
            citation['relation_ids'] = sorted(row['id'] for row in relations if key in row['claim_ids'])
            citation['hypothesis_roles'] = [name for name in ('supporting_ids', 'conflicting_ids') if key in evidence[name]]
            citations.append(citation)
        tests = p['tests']
        if not isinstance(tests, list) or len(tests) > 32:
            raise ValueError('Discriminating tests must be a bounded list')
        by_criterion = {(r['requirement_id'], r['criterion_index']): r for r in requirements}
        retained_tests, test_ids = [], set()
        for test in tests:
            _object(test, 'Discriminating test', TEST_FIELDS)
            identity = _identifier(test['id'], 'Test ID')
            if identity in test_ids:
                raise ValueError('Discriminating test IDs must be distinct')
            test_ids.add(identity)
            if type(test['criterion_index']) is not int:
                raise ValueError('Criterion index must be an exact integer')
            _text(test['requirement_id'], 'Test requirement ID')
            criterion_ref = by_criterion.get((test['requirement_id'], test['criterion_index']))
            if criterion_ref is None:
                raise ValueError('Test criterion must be an exact question requirement')
            criterion = criterion_ref['criterion']
            if test['unit'] != criterion['unit'] or test['method_revision'] != criterion['method_revision']:
                raise ValueError('Test unit/method differs from the exact requirement criterion')
            if not isinstance(test['operation'], str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,127}', test['operation']):
                raise ValueError('Test operation must be a bounded registry-style name')
            if test['conditions'] is not None:
                _object(test['conditions'], 'Test conditions')
            controls = test['controls']
            if not isinstance(controls, list) or len(controls) > 8:
                raise ValueError('Test controls must be a bounded list of plans')
            for control in controls:
                _text(control, 'Control plan', 2000)
            for field in ('rival_hypothesis', 'falsifier'):
                _text(test[field], field, 8000, True)
            retained_tests.append(dict(deepcopy(test), requirement_hash=criterion_ref['requirement_hash'],
                criterion_hash=criterion_ref['criterion_hash'], criterion=deepcopy(criterion)))
        payload = {'schema': 'polyforge.discovery_brief/0.1', 'name': p['name'],
            'input_snapshot': p, 'input_digest': digest(p), 'declared_parent_ids': declared_parents[:],
            'question_id': question['id'], 'hypothesis_id': hypothesis['id'],
            'screening_id': screening['id'], 'screening_hash': screening['hash'],
            'plan_id': plan['id'], 'material_definition_id': definition['id'], 'scope': deepcopy(scope),
            'selected_candidate_ids': selected, 'candidates': candidates,
            'sections': normalized, 'relations': deepcopy(relations), 'tests': retained_tests,
            'requirements': requirements, 'hypothesis_evidence': evidence, 'citation_matrix': citations,
            'origin': 'declared_proposal'}
        return self._payload(payload, links, p['purpose'])

    def _payload(self, payload, parents, purpose):
        parents = sorted(set(parents))
        self._rights(parents, purpose)
        result = dict(payload, revision=REVISION, purpose=purpose, permitted_uses=['research'],
            bound_record_hashes={key: self._ref(key)['hash'] for key in parents},
            nature=derived_nature(self.ledger, parents, default='prediction'),
            qualification='NOT_QUALIFIED', **FLAGS)
        _bounded(result)
        return result, parents

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported discovery record kind')
        declared = _ids([] if parents is None else parents, 'Declared brief parents', 64)
        payload, links = self._build(data, declared)
        return self.ledger.append(kind, payload, links)

    def _replay_brief(self, key, purpose):
        brief = self._ref(key, 'discovery_brief')
        self._rights([key], purpose)
        try:
            payload, parents = self._build(brief['payload']['input_snapshot'], brief['payload']['declared_parent_ids'])
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Retained discovery brief inputs are incomplete') from exc
        if payload['purpose'] != purpose or brief['parents'] != parents or canonical(payload) != canonical(brief['payload']):
            raise ValueError('Retained discovery brief differs from its original inputs and citations')
        return brief

    def review(self, data):
        p = _input(data, {'brief_id', 'screening_verification_id'})
        proof = self._ref(p['screening_verification_id'], 'molecular_screening_verification')
        self._rights([p['brief_id'], proof['id']], p['purpose'])
        brief = self._replay_brief(p['brief_id'], p['purpose'])
        b = brief['payload']
        if proof['payload'].get('screening_id') != b['screening_id']:
            raise ValueError('Screening verification belongs to another exact screening')
        checked = self.service.molecular_screening.validate_verification(proof['id'], p['purpose'])
        verified_screening, verified_proof = checked['screening'], checked['verification']
        if (verified_screening['id'] != b['screening_id'] or verified_screening['hash'] != b['screening_hash']
                or verified_proof['id'] != proof['id'] or verified_proof['hash'] != proof['hash']
                or proof['payload'].get('status') != 'verified_computation'
                or proof['payload'].get('screening_hash') != b['screening_hash']
                or proof['payload'].get('verified_result_digest') != digest(verified_screening['payload'])):
            raise ValueError('Screening computational verification binding differs')
        gaps = []
        def gap(code, **context):
            gaps.append(dict(code=code, **context))
        for key, section in b['sections'].items():
            if section['text'] is None:
                gap('missing_section_text', section_id=key)
            if not section['claim_ids'] and key not in ('limitations', 'test_plan'):
                gap('uncited_section', section_id=key)
        for citation in b['citation_matrix']:
            if citation['scope_state'] == 'scope_unknown':
                gap('unscoped_citation', claim_id=citation['claim_id'])
        if b['hypothesis_evidence']['conflicting_ids']:
            gap('needs_resolution', evidence_ids=b['hypothesis_evidence']['conflicting_ids'], origin='hypothesis_conflict')
        adjacency = {key: [] for key in SECTIONS}
        for relation in b['relations']:
            adjacency[relation['from_section']].append({'edge_id': relation['id'],
                'to_section': relation['to_section'], 'relation': relation['relation']})
            if relation['relation'] == 'challenges':
                gap('needs_resolution', relation_id=relation['id'], origin='challenging_relation')
        available = set(self.service.operation_names())
        readiness = []
        for test in b['tests']:
            reasons = []
            for code, missing in (
                ('incomplete_conditions', _incomplete(test['conditions'])),
                ('missing_controls', not test['controls']),
                ('missing_rival_hypothesis', test['rival_hypothesis'] is None),
                ('missing_falsifier', test['falsifier'] is None),
                ('unavailable_operation', test['operation'] not in available)):
                if missing:
                    gap(code, test_id=test['id'])
                    reasons.append(code)
            readiness.append(dict(deepcopy(test), property=test['criterion']['property'],
                operation_registered=test['operation'] in available,
                scientific_method_status='incomplete' if reasons else 'declared_complete',
                lab_capability_established=False, test_executed=False, gaps=reasons))
        coverage = []
        for requirement in b['requirements']:
            test_ids = [t['id'] for t in b['tests'] if t['requirement_id'] == requirement['requirement_id']
                        and t['criterion_index'] == requirement['criterion_index']]
            if not test_ids:
                gap('uncovered_criterion', requirement_id=requirement['requirement_id'], criterion_index=requirement['criterion_index'])
            coverage.append(dict(deepcopy(requirement), proposed_test_ids=test_ids,
                                 coverage='planned' if test_ids else 'uncovered', requirement_met=False))
        result = {'schema': 'polyforge.discovery_review/0.1', 'input_snapshot': p, 'input_digest': digest(p),
            'brief_id': brief['id'], 'brief_hash': brief['hash'], 'screening_id': b['screening_id'],
            'question_id': b['question_id'], 'hypothesis_id': b['hypothesis_id'],
            'screening_hash': b['screening_hash'], 'screening_verification_id': proof['id'],
            'screening_verification_hash': proof['hash'], 'status': 'incomplete' if gaps else 'ready_for_scientific_review',
            'gaps': gaps, 'scope': deepcopy(b['scope']), 'material_definition_id': b['material_definition_id'],
            'selected_candidate_ids': b['selected_candidate_ids'][:], 'candidates': deepcopy(b['candidates']),
            'sections': deepcopy(b['sections']), 'citation_matrix': deepcopy(b['citation_matrix']),
            'directed_relations': deepcopy(b['relations']), 'directed_adjacency': adjacency,
            'hypothesis_evidence': deepcopy(b['hypothesis_evidence']), 'requirement_coverage': coverage,
            'test_readiness': readiness, 'origin': 'declared_proposal_review',
            'verification_scope': 'retained_molecular_descriptor_computation_not_experimental_support',
            'requirements_for_human_scientific_review': [
                'Assess whether cited source statements support the proposed interpretations.',
                'Resolve rival hypotheses, contradictory evidence and applicability gaps.',
                'Evaluate whether controls and falsifiers discriminate the hypotheses.',
                'Confirm any laboratory method and execution through the existing separate process.'],
            'source_derived_checks': {'citation_spans_revalidated': True,
                'known_scope_contradictions_rejected': True, 'brief_original_inputs_replayed': True,
                'screening_computation_reverified': True},
            'novelty_assessed': False, 'scientific_truth_assessed': False, 'physical_observations_created': 0}
        payload, parents = self._payload(result, [brief['id'], proof['id']], p['purpose'])
        record = self.ledger.append('discovery_review', payload, parents)
        return {'record': record, 'result': record['payload']}

    def operate(self, operation, data):
        if operation == 'compile_discovery_brief':
            record = self.record('discovery_brief', data)
            return {'record': record, 'result': record['payload']}
        if operation == 'review_discovery_brief':
            return self.review(data)
        raise ValueError('Unsupported discovery review operation')

    def state(self):
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in
                ('discovery_brief', 'discovery_review')}, 'qualification': 'NOT_QUALIFIED', **FLAGS}
