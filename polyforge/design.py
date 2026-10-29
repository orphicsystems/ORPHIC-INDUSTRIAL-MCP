"""Bounded formulation grids and source-defined structural candidate screening."""
from copy import deepcopy
from datetime import date
from decimal import Decimal
from itertools import product
import math
import re

from .ledger import digest
from .science import validate_formulation

KINDS = frozenset({'design_space', 'price_snapshot'})
OPERATIONS = frozenset({'propose_formulations', 'propose_molecular_designs'})
REVISION = 'polyforge.design/0.3'


def _object(value, field):
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be an object')
    return value


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be nonempty text')
    return value


def _number(value, field, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or positive and value == 0:
        raise ValueError(f'{field} must be finite and {"positive" if positive else "nonnegative"}')
    return value


def _integer(value, field, cap):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= cap:
        raise ValueError(f'{field} must be an integer in [1,{cap}]')
    return value


class Design:
    def __init__(self, ledger, adapters=None):
        self.ledger, self.adapters = ledger, adapters

    def _ref(self, identity, kind):
        _text(identity, kind + ' reference')
        record = self.ledger.get(identity)
        if record['kind'] != kind:
            raise ValueError(f'Reference must be {kind}')
        return record

    def _grid(self, ingredient):
        _object(ingredient, 'ingredient')
        lo = Decimal(str(_number(ingredient.get('min'), 'ingredient min')))
        hi = Decimal(str(_number(ingredient.get('max'), 'ingredient max')))
        step = Decimal(str(_number(ingredient.get('step'), 'ingredient step', True)))
        if lo > hi:
            raise ValueError('Ingredient minimum exceeds maximum')
        if (hi - lo) / step > 9999:
            raise ValueError('Ingredient grid exceeds 10000 ticks')
        count = int((hi - lo) // step) + 1
        if count > 10000:
            raise ValueError('Ingredient grid exceeds 10000 ticks')
        return [lo + step * index for index in range(count)]

    def _formulation_contract(self, data):
        if data.get('basis') not in ('mass_as_supplied', 'phr'):
            raise ValueError('Design basis must be mass_as_supplied or phr')
        _number(data.get('total_amount'), 'total_amount', True)
        rows = data.get('ingredients')
        if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
            raise ValueError('ingredients must contain 1–32 supplied ingredients')
        count, grids, lineage, ids = 1, [], [], set()
        for ingredient in rows:
            _object(ingredient, 'ingredient')
            identity = _text(ingredient.get('id'), 'ingredient id')
            if identity in ids:
                raise ValueError('Duplicate ingredient id')
            ids.add(identity)
            grade = self._ref(ingredient.get('grade_id'), 'grade')
            lineage.append(grade['id'])
            grid = self._grid(ingredient)
            grids.append(grid)
            count *= len(grid)
            if count > data['max_candidates']:
                raise ValueError('Full Cartesian grid exceeds declared max_candidates enumeration budget')
        constraint = data.get('constraints', {})
        _object(constraint, 'constraints')
        if set(constraint) - {'hydride_to_vinyl'}:
            raise ValueError('Unsupported formulation constraint')
        if 'hydride_to_vinyl' in constraint:
            ratio = _object(constraint['hydride_to_vinyl'], 'hydride_to_vinyl')
            lo = _number(ratio.get('min'), 'hydride_to_vinyl min')
            hi = _number(ratio.get('max'), 'hydride_to_vinyl max')
            if lo > hi:
                raise ValueError('H:V constraint minimum exceeds maximum')
        return grids, lineage, count

    def _molecular_contract(self, data):
        candidates = data.get('candidates')
        if not isinstance(candidates, list) or not candidates or len(candidates) > data['max_candidates']:
            raise ValueError('Molecular candidates must fit declared enumeration budget')
        lineage, seen = [], set()
        for row in candidates:
            _object(row, 'structural candidate')
            material = self._ref(row.get('material_id'), 'material')
            source = self._ref(row.get('source_id'), 'source')
            representation = _text(row.get('psmiles'), 'psmiles')
            if len(representation) > 10000:
                raise ValueError('PSMILES representation exceeds 10000 characters')
            identity = (material['id'], representation)
            if identity in seen:
                raise ValueError('Duplicate structural candidate')
            seen.add(identity)
            lineage += [material['id'], source['id']]
            if 'construction_plan' in row:
                plan = _object(row['construction_plan'], 'construction_plan')
                allowed = {'monomer_artifact_id', 'start_artifact_id', 'end_artifact_id', 'connection_map', 'repeat_count'}
                if set(plan) - allowed or 'monomer_artifact_id' not in plan:
                    raise ValueError('Construction plan requires declared monomer artifact; no executable commands')
                for field in ('monomer_artifact_id', 'start_artifact_id', 'end_artifact_id'):
                    if field in plan:
                        lineage.append(self._ref(plan[field], 'evidence_artifact')['id'])
                if 'connection_map' in plan:
                    _object(plan['connection_map'], 'connection_map')
                if 'repeat_count' in plan:
                    _integer(plan['repeat_count'], 'repeat_count', 10000)
        return lineage

    def record(self, kind, data, parents=None):
        if not isinstance(kind, str) or kind not in KINDS:
            raise ValueError('Unsupported design record')
        _object(data, 'design record')
        if parents is not None and (not isinstance(parents, list) or any(not isinstance(x, str) for x in parents)):
            raise ValueError('parents must be record IDs')
        result = deepcopy(data)
        _text(data.get('name'), 'name')
        lineage = list(parents or [])
        if kind == 'price_snapshot':
            currency = data.get('currency')
            if not isinstance(currency, str) or not re.fullmatch('[A-Z]{3}', currency):
                raise ValueError('currency requires one declared uppercase ISO-style currency code')
            try:
                date.fromisoformat(data.get('as_of', ''))
            except (ValueError, TypeError) as exc:
                raise ValueError('as_of requires an ISO date') from exc
            prices = data.get('prices')
            if not isinstance(prices, list) or not prices or len(prices) > 1000:
                raise ValueError('prices must contain 1–1000 grade prices')
            seen = set()
            for row in prices:
                _object(row, 'price')
                grade = self._ref(row.get('grade_id'), 'grade')
                source = self._ref(row.get('source_id'), 'source')
                if grade['id'] in seen:
                    raise ValueError('Duplicate grade price')
                if row.get('currency', currency) != currency:
                    raise ValueError('Mixed currencies are not comparable within one snapshot')
                _number(row.get('cost_per_kg'), 'cost_per_kg')
                seen.add(grade['id'])
                lineage += [grade['id'], source['id']]
        else:
            mode = data.get('mode')
            if mode not in ('formulation', 'molecular'):
                raise ValueError('Design mode must be formulation or molecular')
            _integer(data.get('budget'), 'budget', 100 if mode == 'formulation' else 16)
            _integer(data.get('max_candidates'), 'max_candidates', 10000 if mode == 'formulation' else 16)
            if mode == 'formulation':
                _, references, count = self._formulation_contract(data)
                result['grid_combinations'] = count
            else:
                references = self._molecular_contract(data)
            lineage += references
        result.update(revision=REVISION, nature='research_candidate' if kind == 'design_space' else 'reported', qualification='NOT_QUALIFIED')
        return self.ledger.append(kind, result, list(dict.fromkeys(lineage)))

    def operate(self, op, data):
        if not isinstance(op, str) or op not in OPERATIONS:
            raise ValueError('Unsupported design operation')
        _object(data, 'design operation')
        space = self._ref(data.get('design_space_id'), 'design_space')
        expected = 'formulation' if op == 'propose_formulations' else 'molecular'
        if space['payload']['mode'] != expected:
            raise ValueError('Operation does not match design space mode')
        purpose = _text(data.get('requested_use', 'research'), 'requested_use')
        if purpose not in space['payload'].get('permitted_uses', ['research']):
            raise ValueError('Design space evidence does not permit requested use')
        if op == 'propose_formulations':
            result, lineage = self._formulations(space, data, purpose)
        else:
            result, lineage = self._molecules(space, purpose)
        result.update(design_space_id=space['id'], revision=REVISION, input_snapshot=deepcopy(data),
                      input_digest=digest(data), nature='research_candidate', qualification='NOT_QUALIFIED',
                      physical_execution_authorized=False)
        record = self.ledger.append('design_proposal', result, list(dict.fromkeys([space['id']] + lineage)))
        return {'result': record['payload'], 'record': record}

    def _formulations(self, space, data, purpose):
        spec = space['payload']
        grids, _, combinations = self._formulation_contract(spec)
        lineage, price_map, currency, price_context = [], {}, None, None
        if data.get('price_snapshot_id'):
            snapshot = self._ref(data['price_snapshot_id'], 'price_snapshot')
            if purpose not in snapshot['payload'].get('permitted_uses', ['research']):
                raise ValueError('Price evidence does not permit requested use')
            lineage.append(snapshot['id'])
            price_map = {row['grade_id']: row['cost_per_kg'] for row in snapshot['payload']['prices']}
            currency = snapshot['payload']['currency']
            price_context = {'snapshot_id': snapshot['id'], 'currency': currency, 'as_of': snapshot['payload']['as_of']}
        feasible, failures, diagnostic_counts = [], [], {}
        total = Decimal(str(spec['total_amount']))
        def rejected(index, reason):
            diagnostic_counts[reason] = diagnostic_counts.get(reason, 0) + 1
            if len(failures) < 100:
                failures.append({'grid_index': index, 'reason': reason})
        for index, amounts in enumerate(product(*grids)):
            if sum(amounts) != total:
                rejected(index, 'Supplied amounts do not close to total_amount')
                continue
            supplied = []
            for row, amount in zip(spec['ingredients'], amounts):
                if amount == 0:
                    continue
                ingredient = {key: deepcopy(row[key]) for key in ('id', 'role', 'reactive', 'components', 'unknown_fraction') if key in row}
                ingredient['amount'] = float(amount)
                supplied.append(ingredient)
            formulation = {'basis': spec['basis'], 'ingredients': supplied}
            try:
                accounting = validate_formulation(formulation)
            except ValueError as exc:
                rejected(index, str(exc))
                continue
            constraint = spec.get('constraints', {}).get('hydride_to_vinyl')
            ratio = accounting['hydride_to_vinyl_ratio']
            if constraint and (ratio is None or not constraint['min'] <= ratio <= constraint['max']):
                rejected(index, 'H:V ratio unresolved or outside declared constraint')
                continue
            missing = [row['grade_id'] for row, amount in zip(spec['ingredients'], amounts) if amount > 0 and row['grade_id'] not in price_map]
            cost = None
            if currency and not missing:
                cost = math.fsum(float(amount / total) * price_map.get(row['grade_id'], 0) for row, amount in zip(spec['ingredients'], amounts))
                if not math.isfinite(cost):
                    raise ValueError('Cost arithmetic overflow; revise price snapshot')
            candidate_digest = digest({'formulation': formulation, 'grades': [row['grade_id'] for row in spec['ingredients']]})
            feasible.append({'candidate_id': 'candidate:' + candidate_digest, 'input_hash': candidate_digest,
                             'grid_index': index, 'formulation': formulation, 'accounting': accounting,
                             'grade_ids': [row['grade_id'] for row in spec['ingredients']],
                             'cost_per_kg': cost, 'currency': currency, 'missing_price_grade_ids': list(dict.fromkeys(missing)),
                             'property_prediction': 'not_available', 'feasibility': 'encoded_constraints_only',
                             'rationale': 'Supplied-mass closure and encoded formulation constraints satisfied; physical performance requires evidence'})
        comparable = bool(feasible) and all(row['cost_per_kg'] is not None for row in feasible)
        if comparable:
            feasible.sort(key=lambda row: (row['cost_per_kg'], row['candidate_id']))
        selected = feasible[:spec['budget']]
        return {'status': 'proposed' if selected else 'no_feasible_candidate', 'selected': selected,
                'feasible_count': len(feasible), 'enumerated_count': combinations,
                'enumeration_budget': spec['max_candidates'], 'returned_count': len(selected),
                'selection_budget': spec['budget'], 'diagnostics': failures, 'diagnostic_counts': diagnostic_counts,
                'diagnostics_truncated': sum(diagnostic_counts.values()) > len(failures),
                'ranking': 'cost_ascending_one_snapshot' if comparable else 'deterministic_grid_order_cost_not_comparable',
                'price_context': price_context,
                'limitations': ['Finite declared grid only; no global optimality or property surrogate', 'No missing price or undisclosed chemistry is inferred', 'Predicted material performance and experimental confirmation remain absent']}, lineage

    def _molecules(self, space, purpose):
        spec, selected, lineage = space['payload'], [], []
        self._molecular_contract(spec)
        rows = spec['candidates'][:spec['budget']]
        for row in rows:
            descriptor = None
            error = None
            if self.adapters is None:
                error = 'Scientific adapter is unavailable'
            else:
                try:
                    response = self.adapters.operate('describe_polymer', {'psmiles': row['psmiles'], 'material_id': row['material_id'],
                        'requested_use': purpose, 'permitted_uses': space['payload'].get('permitted_uses', ['research'])})
                    descriptor = response['result']
                    lineage.append(response['record']['id'])
                except ValueError as exc:
                    error = str(exc)
                    if getattr(exc, 'result_record_id', None):
                        lineage.append(exc.result_record_id)
            identity = digest({'material_id': row['material_id'], 'psmiles': row['psmiles'], 'source_id': row['source_id']})
            selected.append({'candidate_id': 'candidate:' + identity, 'input_hash': identity, **deepcopy(row),
                             'representation_status': 'descriptor_evaluated' if descriptor else 'not_established',
                             'descriptor_result': descriptor, 'diagnostic': error,
                             'synthetic_route_feasibility': 'not_established', 'status': 'needs_evidence',
                             'executable': False, 'rationale': 'Source-defined representation screened for descriptors; route feasibility and empirical properties require separate evidence'})
        return {'status': 'needs_evidence', 'selected': selected, 'enumerated_count': len(rows),
                'unexamined_count': len(spec['candidates']) - len(rows), 'enumeration_budget': spec['max_candidates'],
                'selection_budget': spec['budget'], 'ranking': 'source_declared_order_no_performance_prediction',
                'limitations': ['No novel structure invention or reaction planner', 'Representation descriptors do not establish synthetic feasibility', 'Declared construction plans are retained references, never executed']}, lineage
