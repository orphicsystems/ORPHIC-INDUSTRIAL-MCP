"""Typed material definitions and deterministic evidence-to-feature transformations.

A feature table is a retained research representation, never measured property
truth. Missing values, composition unknowns, origins and source timing stay
explicit. No arbitrary expressions, code evaluation or zero imputation is used.
"""
from copy import deepcopy
import math

from .ledger import canonical, digest
from .science import convert_quantity, validate_formulation

KINDS = frozenset({'material_definition', 'feature_schema'})
OPERATIONS = frozenset({'transform_materials'})
REVISION = 'polyforge.materials/0.1'
AVAILABILITIES = frozenset({'before_experiment', 'after_experiment'})
TRANSFORMS = frozenset({'input_quantity', 'supplied_fraction', 'constituent_fraction',
                        'descriptor', 'computed_quantity', 'grade_indicator'})
MAX_ANCESTORS = 20000
# Molecular masses and molar masses are deliberately separate groups: equal
# numerical values do not establish equivalent scientific meanings.
EXTRA_UNITS = ({'count': 1.}, {'Da': 1.}, {'g/mol': 1., 'kg/mol': 1000.},
               {'angstrom^2': 1e-20, 'nm^2': 1e-18, 'm^2': 1.},
               {'m3/kg': 1., 'cm3/g': .001})
MOLECULAR_FIELDS = frozenset({'molecular_weight', 'tpsa'})
PHYSICS_FIELDS = frozenset({'viscosity', 'zero_shear_parameter', 'specific_volume',
                           'density', 'bulk_parameter', 'time_constant',
                           'final_temperature', 'final_alpha_state',
                           'final_thickness', 'areal_stretch'})


def _object(value, field):
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be an object')
    return value


def _text(value, field, limit=300):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{field} must contain 1–{limit} nonblank characters')
    return value


def _number(value, field, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{field} must be finite numeric data')
    if minimum is not None and value < minimum:
        raise ValueError(f'{field} must be at least {minimum}')
    return float(value)


def _ids(value, field, cap=1000):
    if not isinstance(value, list) or len(value) > cap or any(not isinstance(x, str) or not x for x in value) or len(set(value)) != len(value):
        raise ValueError(f'{field} must contain at most {cap} distinct record IDs')
    return value


def _ancestry(ledger, ids):
    roots = _ids(list(ids) if isinstance(ids, (list, tuple)) else ids, 'record IDs', MAX_ANCESTORS)
    pending = list(roots)
    found = {}
    while pending:
        key = pending.pop()
        if key in found:
            continue
        if len(found) >= MAX_ANCESTORS:
            raise ValueError('Material evidence exceeds the 20000-record ancestry budget')
        record = ledger.get(key)
        found[key] = record
        pending.extend(record['parents'])
    return found


def require_use(ledger, ids, purpose='research'):
    """Check all inherited declarations, then return requested root records.

    Absence of a declaration is not a new grant of rights. An explicit empty or
    conflicting declaration is restrictive and therefore denies the requested use.
    """
    _text(purpose, 'purpose', 100)
    roots = _ids(list(ids) if isinstance(ids, (list, tuple)) else ids, 'record IDs', MAX_ANCESTORS)
    ancestors = _ancestry(ledger, roots)
    for record in ancestors.values():
        payload = record['payload']
        if 'permitted_uses' not in payload:
            continue
        uses = payload['permitted_uses']
        if not isinstance(uses, list) or any(not isinstance(x, str) or not x for x in uses):
            raise ValueError(f'Malformed permitted uses in {record["id"]}')
        if purpose not in uses:
            raise ValueError(f'Evidence {record["id"]} does not permit requested use: {purpose}')
    return [ancestors[key] for key in roots]


def derived_nature(ledger, ids, default='prediction'):
    """Any synthetic ancestor keeps a derived representation synthetic."""
    if default not in {'prediction', 'reported', 'simulation'}:
        raise ValueError('Derived material nature cannot be a physical observation')
    return 'synthetic' if any(r['payload'].get('nature') == 'synthetic' for r in _ancestry(ledger, ids).values()) else default


def convert_feature_quantity(value, source, target, quantity_kind='generic'):
    """Bounded scientific units plus the exact supported descriptor units."""
    _number(value, 'quantity value')
    _text(source, 'source unit', 80); _text(target, 'target unit', 80)
    if source in {'C', 'K', 'degC', '°C'} or target in {'C', 'K', 'degC', '°C'}:
        return convert_quantity(value, source, target, quantity_kind)
    if quantity_kind in {'absolute_temperature', 'temperature_interval'}:
        raise ValueError('Temperature quantity kind requires temperature units')
    for group in EXTRA_UNITS:
        if source in group and target in group:
            result = value * group[source] / group[target]
            return _number(result, 'converted feature quantity')
    return _number(convert_quantity(value, source, target, quantity_kind), 'converted feature quantity')


def _quantity(data, field):
    _object(data, field)
    allowed = {'value', 'unit', 'quantity_kind', 'semantic_basis', 'availability',
               'uncertainty', 'uncertainty_unit'}
    if set(data) - allowed:
        raise ValueError(f'Unsupported {field} quantity fields')
    value = _number(data.get('value'), field + '.value')
    for key in ('unit', 'quantity_kind', 'semantic_basis'):
        _text(data.get(key), field + '.' + key)
    if data.get('availability') not in AVAILABILITIES:
        raise ValueError(f'{field}.availability must declare before_experiment or after_experiment')
    convert_feature_quantity(value, data['unit'], data['unit'], data['quantity_kind'])
    if 'uncertainty' in data:
        uncertainty = _number(data['uncertainty'], field + '.uncertainty', 0)
        uncertainty_unit = data.get('uncertainty_unit', data['unit'])
        kind = 'temperature_interval' if data['quantity_kind'] == 'absolute_temperature' else data['quantity_kind']
        convert_feature_quantity(uncertainty, uncertainty_unit, data['unit'], kind)
    elif 'uncertainty_unit' in data:
        raise ValueError('uncertainty_unit requires an uncertainty value')


class _MissingFeature(ValueError):
    """Valid but unavailable evidence becomes an explicit missing table value."""


class MaterialTransformer:
    def __init__(self, ledger):
        self.ledger = ledger

    def _ref(self, key, kinds):
        _text(key, 'record reference')
        record = self.ledger.get(key)
        expected = {kinds} if isinstance(kinds, str) else kinds
        if record['kind'] not in expected:
            raise ValueError(f'Reference must be one of {sorted(expected)}')
        return record

    def _definition(self, data):
        allowed = {'name', 'material_id', 'grade_id', 'formulation_id', 'source_ids',
                   'descriptor_ids', 'computed_ids', 'computed_bindings', 'input_quantities',
                   'notes', 'permitted_uses'}
        if set(data) - allowed:
            raise ValueError('Unsupported material definition fields: ' + ', '.join(sorted(set(data) - allowed)))
        _text(data.get('name'), 'name')
        material = self._ref(data.get('material_id'), 'material')
        family = _text(material['payload'].get('family'), 'material family')
        lineage = [material['id']]
        if 'grade_id' in data:
            grade = self._ref(data['grade_id'], 'grade')
            if grade['payload'].get('material_id') != material['id']:
                raise ValueError('Definition grade and material differ')
            lineage.append(grade['id'])
        if 'formulation_id' in data:
            formulation = self._ref(data['formulation_id'], 'formulation_revision')
            # Revalidate the retained formulation rather than trusting copied
            # accounting values from an independently inserted raw record.
            validate_formulation(formulation['payload'].get('formulation'))
            lineage.append(formulation['id'])
        sources = _ids(data.get('source_ids', []), 'source_ids', 100)
        for key in sources:
            self._ref(key, 'source')
        lineage.extend(sources)
        descriptors = _ids(data.get('descriptor_ids', []), 'descriptor_ids', 100)
        for key in descriptors:
            record = self._ref(key, 'descriptor_result')
            if record['payload'].get('input_snapshot', {}).get('material_id') != material['id']:
                raise ValueError('Descriptor must bind the exact definition material')
        lineage.extend(descriptors)
        computed = _ids(data.get('computed_ids', []), 'computed_ids', 100)
        bindings = _object(data.get('computed_bindings', {}), 'computed_bindings')
        if set(bindings) - set(computed):
            raise ValueError('Computed bindings may only identify selected computed_ids')
        for key in computed:
            record = self._ref(key, {'molecular_analysis', 'physics_result'})
            if record['kind'] == 'molecular_analysis':
                if record['payload'].get('input_snapshot', {}).get('material_id') != material['id']:
                    raise ValueError('Molecular computation must bind the exact definition material')
            else:
                self._ref(record['payload'].get('model_id'), 'physics_model')
                binding = _object(bindings.get(key), 'physics computed binding')
                if set(binding) != {'material_id', 'rationale'} or binding.get('material_id') != material['id']:
                    raise ValueError('Physics results require an explicit same-material computed binding')
                _text(binding.get('rationale'), 'physics binding rationale', 2000)
        lineage.extend(computed)
        quantities = _object(data.get('input_quantities', {}), 'input_quantities')
        if len(quantities) > 64:
            raise ValueError('At most 64 input quantities are supported')
        for key, quantity in quantities.items():
            _text(key, 'input quantity key', 100)
            _quantity(quantity, 'input_quantities.' + key)
        if 'notes' in data:
            _text(data['notes'], 'notes', 10000)
        if 'permitted_uses' in data:
            _ids(data['permitted_uses'], 'permitted_uses', 100)
        result = deepcopy(data)
        result.update(family=family, source_ids=list(sources), descriptor_ids=list(descriptors),
                      computed_ids=list(computed), computed_bindings=deepcopy(bindings),
                      input_quantities=deepcopy(quantities))
        return result, lineage

    def _schema(self, data):
        allowed = {'name', 'features', 'source_ids', 'permitted_uses', 'notes'}
        if set(data) - allowed:
            raise ValueError('Unsupported feature schema fields')
        _text(data.get('name'), 'name')
        features = data.get('features')
        if not isinstance(features, list) or not 1 <= len(features) <= 32:
            raise ValueError('A feature schema requires 1–32 explicit features')
        fields = {'input_quantity': {'key'}, 'supplied_fraction': {'ingredient_id'},
                  'constituent_fraction': {'constituent_id'},
                  'descriptor': {'backend', 'descriptor_name', 'record_id'},
                  'computed_quantity': {'backend', 'model_type', 'path', 'record_id'},
                  'grade_indicator': {'grade_id'}}
        seen = set(); normalized = []; lineage = []
        for index, original in enumerate(features):
            feature = deepcopy(_object(original, f'features.{index}'))
            name = _text(feature.get('name'), 'feature name', 100)
            if name in seen:
                raise ValueError('Feature names must be distinct')
            seen.add(name)
            transform = feature.get('transform')
            if transform not in TRANSFORMS:
                raise ValueError('Unsupported material feature transform')
            common = {'name', 'unit', 'quantity_kind', 'semantic_basis', 'availability',
                      'transform', 'encoding', 'reference'}
            if set(feature) - common - fields[transform]:
                raise ValueError('Unsupported feature selector fields')
            for key in ('unit', 'quantity_kind', 'semantic_basis'):
                _text(feature.get(key), 'feature ' + key)
            convert_feature_quantity(1, feature['unit'], feature['unit'], feature['quantity_kind'])
            if feature.get('availability') not in AVAILABILITIES:
                raise ValueError('Feature availability must be explicit')
            encoding = feature.setdefault('encoding', 'identity')
            if encoding not in {'identity', 'ln'}:
                raise ValueError('Feature encoding must be identity or ln')
            if encoding == 'ln':
                if feature['quantity_kind'] == 'absolute_temperature' and feature['unit'] != 'K':
                    raise ValueError('ln absolute temperature encoding requires canonical kelvin')
                reference = _object(feature.get('reference'), 'ln reference')
                if set(reference) != {'value', 'unit'}:
                    raise ValueError('ln reference must declare only value and unit')
                value = convert_feature_quantity(_number(reference.get('value'), 'ln reference'),
                                                 reference.get('unit'), feature['unit'], feature['quantity_kind'])
                if value <= 0:
                    raise ValueError('ln reference must be strictly positive')
                feature['encoded_unit'] = '1'
            else:
                if 'reference' in feature:
                    raise ValueError('Only ln encoding accepts a reference quantity')
                feature['encoded_unit'] = feature['unit']
            if transform == 'input_quantity':
                _text(feature.get('key'), 'input quantity selector')
            elif transform in {'supplied_fraction', 'constituent_fraction'}:
                required_basis = 'mass_as_supplied' if transform == 'supplied_fraction' else 'total_formulation_mass'
                if feature['semantic_basis'] != required_basis or feature['unit'] not in {'1', 'fraction', 'percent', '%'}:
                    raise ValueError('Fraction feature must declare its exact supported mass basis and fraction unit')
                _text(feature.get('ingredient_id' if transform == 'supplied_fraction' else 'constituent_id'), 'fraction identity')
            elif transform == 'descriptor':
                _text(feature.get('backend'), 'descriptor backend')
                _text(feature.get('descriptor_name'), 'descriptor name')
            elif transform == 'computed_quantity':
                if bool(feature.get('backend')) == bool(feature.get('model_type')):
                    raise ValueError('Computed feature requires exactly one backend or model_type selector')
                if feature.get('backend') not in {None, 'COSMolKit'}:
                    raise ValueError('Only COSMolKit molecular quantities are supported')
                if feature.get('model_type') is not None:
                    _text(feature['model_type'], 'physics model_type')
                path = feature.get('path')
                if isinstance(path, str):
                    path = [path]
                supported = MOLECULAR_FIELDS if feature.get('backend') else PHYSICS_FIELDS
                if not isinstance(path, list) or len(path) != 1 or not isinstance(path[0], str) or path[0] not in supported:
                    raise ValueError('Computed path must identify one supported scalar quantity field')
                feature['path'] = path
            else:
                grade = self._ref(feature.get('grade_id'), 'grade')
                if feature['semantic_basis'] != 'grade_identity' or feature['unit'] != '1':
                    raise ValueError('Grade indicator requires unit1 and grade_identity basis')
                lineage.append(grade['id'])
            if 'record_id' in feature:
                record = self._ref(feature['record_id'], 'descriptor_result' if transform == 'descriptor' else {'molecular_analysis', 'physics_result'})
                lineage.append(record['id'])
            normalized.append(feature)
        sources = _ids(data.get('source_ids', []), 'source_ids', 100)
        for key in sources:
            self._ref(key, 'source')
        lineage.extend(sources)
        if 'permitted_uses' in data:
            _ids(data['permitted_uses'], 'permitted_uses', 100)
        if 'notes' in data:
            _text(data['notes'], 'notes', 10000)
        result = deepcopy(data)
        result.update(features=normalized, source_ids=list(sources))
        return result, lineage

    def record(self, kind, data, parents=None):
        if not isinstance(kind, str) or kind not in KINDS:
            raise ValueError('Unsupported material-transformer record kind')
        data = deepcopy(_object(data, 'material record'))
        canonical(data)
        lineage = list(_ids([] if parents is None else parents, 'parents'))
        result, references = self._definition(data) if kind == 'material_definition' else self._schema(data)
        lineage = list(dict.fromkeys(lineage + references))
        # Registration preserves restrictive declarations; purpose is enforced
        # when a transformation consumes these records.
        result.update(revision=REVISION, nature=derived_nature(self.ledger, lineage, 'reported'),
                      qualification='NOT_QUALIFIED', input_digest=digest(data))
        return self.ledger.append(kind, result, lineage)

    def _extract(self, definition, feature):
        payload = definition['payload']; transform = feature['transform']
        source_ids = [definition['id']]
        extra = {}
        if transform == 'input_quantity':
            quantity = payload.get('input_quantities', {}).get(feature['key'])
            if quantity is None:
                raise _MissingFeature('Named input quantity is absent')
            for key in ('semantic_basis', 'quantity_kind', 'availability'):
                if quantity.get(key) != feature[key]:
                    raise _MissingFeature('Input quantity ' + key + ' differs from the feature contract')
            value, unit = quantity['value'], quantity['unit']
            if 'uncertainty' in quantity:
                kind = 'temperature_interval' if feature['quantity_kind'] == 'absolute_temperature' else feature['quantity_kind']
                extra['uncertainty'] = convert_feature_quantity(quantity['uncertainty'], quantity.get('uncertainty_unit', unit), feature['unit'], kind)
                extra['uncertainty_unit'] = feature['unit']
        elif transform in {'supplied_fraction', 'constituent_fraction'}:
            if not payload.get('formulation_id'):
                raise _MissingFeature('Definition has no formulation revision')
            formulation = self._ref(payload['formulation_id'], 'formulation_revision')
            accounting = validate_formulation(formulation['payload']['formulation'])
            source_ids.append(formulation['id'])
            if transform == 'constituent_fraction':
                if any(row['unresolved'] for row in accounting['constituents']):
                    raise _MissingFeature('Nested unknown composition blocks point constituent fractions')
                identity = feature['constituent_id']
                matches = [row for row in accounting['constituents'] if row['id'] == identity]
            else:
                identity = feature['ingredient_id']
                matches = [row for row in accounting['ingredients'] if row['id'] == identity]
            if not matches:
                raise _MissingFeature('Named ingredient/constituent is absent; no zero imputation')
            value = math.fsum(row['mass_fraction'] for row in matches)
            unit = 'fraction'
            extra['composition_basis'] = feature['semantic_basis']
            extra['accounting_revision'] = accounting['revision']
        elif transform == 'descriptor':
            matches = []
            for key in payload.get('descriptor_ids', []):
                record = self._ref(key, 'descriptor_result')
                if feature.get('record_id', key) != key or record['payload'].get('backend') != feature['backend']:
                    continue
                for item in record['payload'].get('descriptors', []):
                    if item.get('name') == feature['descriptor_name']:
                        matches.append((record, item))
            if len(matches) != 1:
                raise _MissingFeature('Descriptor selector is absent or ambiguous; select one source record')
            record, quantity = matches[0]
            source_ids.append(record['id'])
            value, unit = quantity.get('value'), quantity.get('unit')
            extra.update(backend=record['payload'].get('backend'), backend_revision=record['payload'].get('backend_revision'))
        elif transform == 'computed_quantity':
            matches = []
            for key in payload.get('computed_ids', []):
                if feature.get('record_id', key) != key:
                    continue
                record = self._ref(key, {'molecular_analysis', 'physics_result'})
                if feature.get('backend'):
                    if record['kind'] != 'molecular_analysis' or record['payload'].get('backend') != feature['backend']:
                        continue
                else:
                    if record['kind'] != 'physics_result':
                        continue
                    card = self._ref(record['payload'].get('model_id'), 'physics_model')
                    if card['payload'].get('model_type') != feature['model_type']:
                        continue
                quantity = record['payload'].get(feature['path'][0])
                if quantity is not None:
                    matches.append((record, quantity))
            if len(matches) != 1:
                raise _MissingFeature('Computed quantity selector is absent or ambiguous; select one source record')
            record, quantity = matches[0]
            _object(quantity, 'computed scalar quantity')
            source_ids.append(record['id'])
            value, unit = quantity.get('value'), quantity.get('unit')
            if record['kind'] == 'physics_result':
                extra['declared_material_binding'] = payload['computed_bindings'][record['id']]
                extra['binding_validation'] = 'declared_only_not_scientific_applicability'
            extra['computed_kind'] = record['kind']
        else:
            if not payload.get('grade_id'):
                raise _MissingFeature('Definition has no grade identity')
            source_ids.append(payload['grade_id'])
            value, unit = int(payload['grade_id'] == feature['grade_id']), '1'
        _number(value, 'source feature value')
        normalized = convert_feature_quantity(value, unit, feature['unit'], feature['quantity_kind'])
        encoded = normalized
        if feature['encoding'] == 'ln':
            reference = feature['reference']
            reference_value = convert_feature_quantity(reference['value'], reference['unit'], feature['unit'], feature['quantity_kind'])
            if normalized <= 0:
                raise _MissingFeature('ln encoding requires a strictly positive source value')
            encoded = math.log(normalized) - math.log(reference_value)
        detail = dict(value=normalized, encoded_value=_number(encoded, 'encoded feature'), unit=feature['unit'],
                      encoded_unit=feature['encoded_unit'], source_value=value, source_unit=unit,
                      source_ids=list(dict.fromkeys(source_ids)), quantity_kind=feature['quantity_kind'],
                      semantic_basis=feature['semantic_basis'], availability=feature['availability'],
                      encoding=feature['encoding'], uncertainty_propagated=False, **extra)
        return encoded, detail

    def compute_table(self, data):
        """Reconstruct the exact transform payload/parents without ledger writes."""
        if not isinstance(data, dict):
            raise ValueError('Unsupported material transformation')
        canonical(data)
        if set(data) - {'schema_id', 'definition_ids', 'purpose'}:
            raise ValueError('Unsupported transform_materials input fields')
        schema = self._ref(data.get('schema_id'), 'feature_schema')
        definitions = _ids(data.get('definition_ids'), 'definition_ids', 256)
        if not definitions:
            raise ValueError('At least one material definition is required')
        purpose = data.get('purpose', 'research')
        roots = [schema['id'], *definitions]
        require_use(self.ledger, roots, purpose)
        # Recheck scientific structure and embedded references before evaluating
        # any row. This also catches raw records inserted outside registration.
        clean_schema = {k: deepcopy(v) for k, v in schema['payload'].items()
                        if k not in {'revision', 'nature', 'qualification', 'input_digest'}}
        for feature in clean_schema.get('features', []):
            if isinstance(feature, dict):
                feature.pop('encoded_unit', None)
        checked_schema, schema_links = self._schema(clean_schema)
        if schema['payload'].get('features') != checked_schema['features']:
            raise ValueError('Retained feature schema differs from its normalized feature contract')
        roots.extend(schema_links)
        checked_definitions = []
        for key in definitions:
            definition = self._ref(key, 'material_definition')
            clean = {k: deepcopy(v) for k, v in definition['payload'].items()
                     if k not in {'family', 'revision', 'nature', 'qualification', 'input_digest'}}
            checked, references = self._definition(clean)
            if definition['payload'].get('family') != checked['family']:
                raise ValueError('Retained definition family differs from material family')
            roots.extend(references)
            checked_definitions.append(definition)
        roots = list(dict.fromkeys(roots))
        require_use(self.ledger, roots, purpose)
        rows = []
        for definition in checked_definitions:
            values = []; details = {}; diagnostics = []
            for feature in checked_schema['features']:
                try:
                    value, detail = self._extract(definition, feature)
                except _MissingFeature as exc:
                    value = None
                    detail = {'value': None, 'encoded_value': None, 'unit': feature['unit'],
                              'encoded_unit': feature['encoded_unit'], 'source_ids': [definition['id']],
                              'semantic_basis': feature['semantic_basis'], 'availability': feature['availability'],
                              'diagnostic': str(exc), 'uncertainty_propagated': False}
                    diagnostics.append({'feature': feature['name'], 'code': 'unresolved_feature', 'message': str(exc)})
                values.append(value); details[feature['name']] = detail
            rows.append({'definition_id': definition['id'], 'material_id': definition['payload']['material_id'],
                         'family': definition['payload']['family'], 'values': values, 'complete': not diagnostics,
                         'diagnostics': diagnostics, 'feature_details': details})
        nature = derived_nature(self.ledger, roots)
        result = {'schema': 'polyforge.material_feature_table/0.1', 'revision': REVISION,
                  'status': 'ready' if all(row['complete'] for row in rows) else 'partial',
                  'schema_id': schema['id'], 'schema_digest': digest(schema['payload']),
                  'columns': deepcopy(checked_schema['features']), 'rows': rows,
                  'row_count': len(rows), 'complete_count': sum(row['complete'] for row in rows),
                  'nature': nature, 'qualification': 'NOT_QUALIFIED_SYNTHETIC_ONLY' if nature == 'synthetic' else 'NOT_QUALIFIED',
                  'input_origins': {record['id']: record['payload'].get('nature', 'unspecified') for record in require_use(self.ledger, roots, purpose)},
                  'input_snapshot': deepcopy(data), 'input_digest': digest(data), 'purpose': purpose,
                  'missing_value_policy': 'Explicit null and diagnostics; no zero imputation',
                  'uncertainty_policy': 'Declared source uncertainty retained in feature units; not propagated through encodings or modeled',
                  'limitations': ['A deterministic typed representation is not an empirical material property prediction.',
                                 'Feature availability is a declared contract, not independent timestamp authentication.',
                                 'Computed descriptors and material bindings do not establish physical model applicability.']}
        result['digest'] = digest(result)
        # Ledger.append historically adds this inherited declaration after the
        # transform digest is formed. Reproduce that final payload in the pure
        # seam as well, preserving existing retained payload/digest semantics.
        rights = [set(record['payload']['permitted_uses']) for record in
                  (self.ledger.get(key) for key in roots) if 'permitted_uses' in record['payload']]
        if rights:
            result['permitted_uses'] = sorted(set.intersection(*rights))
        return result, roots

    def operate(self, operation, data):
        if operation != 'transform_materials':
            raise ValueError('Unsupported material transformation')
        result, roots = self.compute_table(data)
        record = self.ledger.append('material_feature_table', result, roots)
        return {'result': record['payload'], 'record': record}
