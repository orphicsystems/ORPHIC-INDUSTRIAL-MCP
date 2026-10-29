"""Offline, bounded molecular descriptor screening in the isolated RDKit worker.

Only caller-supplied finite molecules, SMARTS and descriptor objectives enter this
operation. It does not load reference datasets or learned models, infer bulk
material performance, or authorize synthesis, processing or procurement.
"""
from copy import deepcopy
from fractions import Fraction
import hashlib
from importlib.metadata import version
import math
from pathlib import Path
import re


SCHEMA = 'polyforge.molecular_screening/0.1'
REVISION = 'polyforge.molecular_screening/0.1'
IDENTITY_REVISION = 'rdkit.connected_molecule_map_normalized_isomeric/0.1'
MAX_ROWS = 256
MAX_ATOMS = 256
MAX_SMILES = 4096
IDENTIFIER = re.compile(r'[A-Za-z0-9_-]{1,64}', re.ASCII)
DESCRIPTORS = {
    'MolWt': 'g/mol', 'MolLogP': '1', 'TPSA': 'angstrom^2',
    'NumHDonors': 'count', 'NumHAcceptors': 'count',
    'NumRotatableBonds': 'count', 'RingCount': 'count', 'FractionCSP3': 'fraction',
}


def _fields(value, expected, name):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError(name + ' requires exactly ' + ', '.join(sorted(expected)))


def _integer(value, name, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(name + ' is outside its integer budget')
    return value


def _number(value, name, nullable=False):
    if nullable and value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(name + ' must be finite numeric data')
    try:
        if not math.isfinite(value) or abs(value) > 1e100:
            raise ValueError(name + ' exceeds the finite numeric domain')
    except OverflowError as exc:
        raise ValueError(name + ' exceeds the finite numeric domain') from exc
    return value


def _identifier(value, name):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(name + ' requires a bounded ASCII identifier')
    return value


def _array(value, name, minimum=0, maximum=8):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(name + ' is outside its array budget')
    return value


def _fraction(value):
    return Fraction(str(value))


def _float(value, name):
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(name + ' exceeds finite numeric output') from exc
    if not math.isfinite(result) or value != 0 and result == 0:
        raise ValueError(name + ' overflows or underflows numeric output')
    return result


def _rows(rows, name, minimum):
    _array(rows, name, minimum, MAX_ROWS)
    seen = set()
    for row in rows:
        _fields(row, {'row_id', 'smiles'}, name + ' row')
        identity = _identifier(row['row_id'], name + ' row_id')
        if identity in seen:
            raise ValueError(name + ' row_id values must be distinct')
        seen.add(identity)


def _descriptor(spec):
    name = spec['descriptor']
    if not isinstance(name, str) or name not in DESCRIPTORS or spec['unit'] != DESCRIPTORS[name]:
        raise ValueError('Descriptor and unit must match the fixed molecular registry')
    return name


def _profile(profile, reference_rows, chem):
    _fields(profile, {'fingerprint', 'required_smarts', 'forbidden_smarts',
                      'descriptor_bounds', 'objectives', 'selection'}, 'Screening profile')
    fingerprint = profile['fingerprint']
    _fields(fingerprint, {'radius', 'n_bits'}, 'Fingerprint')
    _integer(fingerprint['radius'], 'Fingerprint radius', 0, 3)
    bits = _integer(fingerprint['n_bits'], 'Fingerprint width', 256, 4096)
    if bits % 8:
        raise ValueError('Fingerprint width must be divisible by 8')
    patterns = {}
    seen = set()
    for field in ('required_smarts', 'forbidden_smarts'):
        for pattern in _array(profile[field], field):
            _fields(pattern, {'id', 'smarts'}, 'SMARTS pattern')
            key = _identifier(pattern['id'], 'SMARTS id')
            if key in seen:
                raise ValueError('SMARTS IDs must be unique across required and forbidden patterns')
            seen.add(key)
            source = pattern['smarts']
            if not isinstance(source, str) or not 1 <= len(source) <= 256:
                raise ValueError('SMARTS requires 1–256 characters')
            try:
                query = chem.MolFromSmarts(source)
            except Exception as exc:
                raise ValueError('SMARTS must parse as a bounded query') from exc
            if query is None or not 1 <= query.GetNumAtoms() <= 64:
                raise ValueError('SMARTS must parse with 1–64 query atoms')
            patterns[key] = query
    seen = set()
    for bound in _array(profile['descriptor_bounds'], 'Descriptor bounds'):
        _fields(bound, {'descriptor', 'unit', 'lower', 'upper'}, 'Descriptor bound')
        name = _descriptor(bound)
        if name in seen:
            raise ValueError('Descriptor bounds must use distinct descriptors')
        seen.add(name)
        lower = _number(bound['lower'], 'Lower descriptor bound', nullable=True)
        upper = _number(bound['upper'], 'Upper descriptor bound', nullable=True)
        if lower is None and upper is None or lower is not None and upper is not None and lower > upper:
            raise ValueError('Descriptor bounds require at least one ordered bound')
    seen = set()
    weights = []
    for objective in _array(profile['objectives'], 'Objectives'):
        if not isinstance(objective, dict):
            raise ValueError('Objective must be an object')
        goal = objective.get('goal')
        if goal == 'target':
            _fields(objective, {'descriptor', 'unit', 'goal', 'target', 'tolerance', 'weight'}, 'Target objective')
            _number(objective['target'], 'Objective target')
            if _number(objective['tolerance'], 'Objective tolerance') <= 0:
                raise ValueError('Objective tolerance must be positive')
        elif goal in ('maximize', 'minimize'):
            _fields(objective, {'descriptor', 'unit', 'goal', 'lower', 'upper', 'weight'}, 'Directional objective')
            if _number(objective['lower'], 'Objective lower') >= _number(objective['upper'], 'Objective upper'):
                raise ValueError('Objective lower must be less than upper')
        else:
            raise ValueError('Objective goal must be target, maximize or minimize')
        name = _descriptor(objective)
        if name in seen:
            raise ValueError('Objectives must use distinct descriptors')
        seen.add(name)
        weight = _number(objective['weight'], 'Objective weight')
        if weight < 0:
            raise ValueError('Objective weights must be nonnegative')
        weights.append(_fraction(weight))
    total = sum(weights, Fraction(0))
    if weights and total <= 0:
        raise ValueError('Nonempty objectives need a positive sum of weights')
    normalized = [_float(weight / total, 'Normalized objective weight') for weight in weights]
    selection = profile['selection']
    _fields(selection, {'budget', 'max_pair_similarity', 'require_novel'}, 'Selection')
    _integer(selection['budget'], 'Selection budget', 1, 32)
    if not 0 <= _number(selection['max_pair_similarity'], 'Maximum pair similarity') <= 1:
        raise ValueError('Maximum pair similarity must lie between zero and one')
    if type(selection['require_novel']) is not bool:
        raise ValueError('require_novel must be boolean')
    if selection['require_novel'] and not reference_rows:
        raise ValueError('Novelty filtering requires explicit reference rows')
    return patterns, weights, normalized


def _parse(raw, chem):
    result = {'parsed_valid': False, 'supported': False, 'canonical_smiles': None,
              'representation_key': None, 'reasons': []}
    if raw is None or isinstance(raw, str) and not raw.strip():
        result['reasons'].append('missing_smiles')
        return result, None
    if not isinstance(raw, str):
        result['reasons'].append('smiles_not_string')
        return result, None
    if len(raw) > MAX_SMILES:
        result['reasons'].append('smiles_size_exceeded')
        return result, None
    try:
        molecule = chem.MolFromSmiles(raw)
    except Exception:
        molecule = None
    if molecule is None or molecule.GetNumAtoms() == 0:
        result['reasons'].append('invalid_smiles')
        return result, None
    result['parsed_valid'] = True
    if molecule.GetNumAtoms() > MAX_ATOMS:
        result['reasons'].append('atom_budget_exceeded')
        return result, None
    # RDKit also accepts CXSMILES. Ordinary isomeric SMILES cannot retain all
    # its semantics (including enhanced stereo, link nodes and atropisomers).
    # Refuse every extension before canonicalization instead of maintaining
    # an incomplete blacklist that can silently change molecular identity.
    if molecule.HasProp('_CXSMILES_Data'):
        result['reasons'].append('cxsmiles_extensions_unsupported')
    if molecule.GetStereoGroups():
        result['reasons'].append('enhanced_stereochemistry_unsupported')
    if chem.GetMolSubstanceGroups(molecule):
        result['reasons'].append('substance_groups_unsupported')
    if result['reasons']:
        return result, None
    # A copy protects the parsed source graph; maps are labels, not chemistry.
    normalized = chem.Mol(molecule)
    for atom in normalized.GetAtoms():
        atom.SetAtomMapNum(0)
    result['canonical_smiles'] = chem.MolToSmiles(normalized, canonical=True, isomericSmiles=True)
    if len(chem.GetMolFrags(normalized)) != 1:
        result['reasons'].append('disconnected_components_unsupported')
    if any(atom.GetAtomicNum() == 0 for atom in normalized.GetAtoms()):
        result['reasons'].append('dummy_atoms_unsupported')
    if any(atom.HasQuery() for atom in normalized.GetAtoms()) or any(bond.HasQuery() for bond in normalized.GetBonds()):
        result['reasons'].append('query_atoms_or_bonds_unsupported')
    if result['reasons']:
        return result, None
    result['supported'] = True
    result['representation_key'] = hashlib.sha256(
        (IDENTITY_REVISION + '\n' + result['canonical_smiles']).encode('utf-8')).hexdigest()
    # Isomorphic source strings can traverse atoms in different orders, which
    # changes floating descriptor sums at hard-filter boundaries. Reparse the
    # same canonical graph for every alias before descriptors/fingerprints.
    canonical_molecule = chem.MolFromSmiles(result['canonical_smiles'])
    if canonical_molecule is None or canonical_molecule.GetNumAtoms() != normalized.GetNumAtoms():
        raise ValueError('Canonical molecular identity could not be retained for calculation')
    return result, canonical_molecule


def _score(value, objective):
    value = _fraction(value)
    if objective['goal'] == 'target':
        score = 1 - abs(value - _fraction(objective['target'])) / _fraction(objective['tolerance'])
    else:
        score = (value - _fraction(objective['lower'])) / (
            _fraction(objective['upper']) - _fraction(objective['lower']))
        score = max(Fraction(0), min(Fraction(1), score))
        if objective['goal'] == 'minimize':
            score = 1 - score
    return max(Fraction(0), min(Fraction(1), score))


def _similarity(left, right, data_structs):
    value = float(data_structs.TanimotoSimilarity(left, right))
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError('Fingerprint similarity is outside its finite domain')
    return value


def screen_molecular_candidates(data):
    """Screen explicit molecules without replacing any material evidence gate."""
    from rdkit import Chem, DataStructs
    from rdkit.Chem import Descriptors, rdFingerprintGenerator

    _fields(data, {'rows', 'reference_rows', 'profile'}, 'Molecular screening input')
    _rows(data['rows'], 'Candidate rows', 1)
    _rows(data['reference_rows'], 'Reference rows', 0)
    profile = data['profile']
    patterns, weights, normalized_weights = _profile(profile, data['reference_rows'], Chem)
    fingerprint = profile['fingerprint']
    generator = rdFingerprintGenerator.GetMorganGenerator(
        radius=fingerprint['radius'], fpSize=fingerprint['n_bits'], includeChirality=True)
    references = []
    reference_fingerprints = []
    for source in data['reference_rows']:
        parsed, molecule = _parse(source['smiles'], Chem)
        if not parsed['supported']:
            raise ValueError('Reference row ' + source['row_id'] + ' is missing, invalid or unsupported')
        references.append({'row_id': source['row_id'], 'original_smiles': source['smiles'], **parsed})
        reference_fingerprints.append(generator.GetFingerprint(molecule))
    reference_keys = {row['representation_key'] for row in references}
    rows = []
    fingerprints = {}
    exact_scores = {}
    for source in data['rows']:
        parsed, molecule = _parse(source['smiles'], Chem)
        row = {'row_id': source['row_id'], 'original_smiles': source['smiles'], **parsed,
               'descriptor_values': {name: {'value': None, 'unit': unit} for name, unit in DESCRIPTORS.items()},
               'constraint_status': 'unresolved' if 'missing_smiles' in parsed['reasons'] else 'ineligible',
               'objective_scores': [], 'aggregate_score': None, 'duplicate_of': None,
               'novel_to_reference': None, 'nearest_reference': None,
               'selected': False, 'selection_reason': 'constraints_not_satisfied'}
        rows.append(row)
        if molecule is None:
            continue
        fingerprint_bits = generator.GetFingerprint(molecule)
        fingerprints[source['row_id']] = fingerprint_bits
        if references:
            nearest = min(((-_similarity(fingerprint_bits, bits, DataStructs), reference['row_id'])
                           for reference, bits in zip(references, reference_fingerprints)))
            row['nearest_reference'] = {'row_id': nearest[1], 'similarity': -nearest[0]}
            row['novel_to_reference'] = row['representation_key'] not in reference_keys
        unresolved = False
        for name in DESCRIPTORS:
            try:
                value = float(getattr(Descriptors, name)(molecule))
                if not math.isfinite(value) or abs(value) > 1e100:
                    raise ValueError('Nonfinite descriptor')
            except Exception:
                row['reasons'].append('descriptor_unavailable:' + name)
                unresolved = True
            else:
                row['descriptor_values'][name]['value'] = value
        hard_failure = False
        for field, required in (('required_smarts', True), ('forbidden_smarts', False)):
            for pattern in profile[field]:
                matches = molecule.HasSubstructMatch(patterns[pattern['id']], useChirality=True)
                if matches != required:
                    hard_failure = True
                    row['reasons'].append(('required_smarts_not_matched:' if required else 'forbidden_smarts_matched:') + pattern['id'])
        for bound in profile['descriptor_bounds']:
            value = row['descriptor_values'][bound['descriptor']]['value']
            if value is not None and ((bound['lower'] is not None and value < bound['lower']) or
                                      (bound['upper'] is not None and value > bound['upper'])):
                hard_failure = True
                row['reasons'].append('descriptor_outside_bounds:' + bound['descriptor'])
        if profile['selection']['require_novel'] and row['novel_to_reference'] is False:
            hard_failure = True
            row['reasons'].append('not_novel')
        scores = []
        for objective, normalized_weight in zip(profile['objectives'], normalized_weights):
            value = row['descriptor_values'][objective['descriptor']]['value']
            score = None if value is None else _score(value, objective)
            row['objective_scores'].append({'descriptor': objective['descriptor'], 'goal': objective['goal'],
                'weight': objective['weight'], 'normalized_weight': normalized_weight,
                'score': None if score is None else _float(score, 'Objective score')})
            scores.append(score)
        if scores and not unresolved:
            aggregate = sum((score * weight for score, weight in zip(scores, weights)), Fraction(0)) / sum(weights)
            row['aggregate_score'] = _float(aggregate, 'Weighted objective score')
            exact_scores[source['row_id']] = aggregate
        row['constraint_status'] = 'ineligible' if hard_failure else 'unresolved' if unresolved else 'eligible'

    supported = [row for row in rows if row['supported']]
    representatives = {}
    for row in supported:
        key = row['representation_key']
        representatives[key] = min(representatives.get(key, row['row_id']), row['row_id'])
    for row in supported:
        representative = representatives[row['representation_key']]
        if row['row_id'] != representative:
            row['duplicate_of'] = representative
            row['reasons'].append('canonical_duplicate_of:' + representative)
            row['selection_reason'] = 'canonical_duplicate_of:' + representative
    matrix = [[_similarity(fingerprints[left['row_id']], fingerprints[right['row_id']], DataStructs)
               for right in supported] for left in supported]
    positions = {row['row_id']: index for index, row in enumerate(supported)}
    candidates = [row for row in supported if row['constraint_status'] == 'eligible' and row['duplicate_of'] is None]
    if profile['objectives']:
        candidates.sort(key=lambda row: (-exact_scores[row['row_id']], row['canonical_smiles'], row['row_id']))
    else:
        candidates.sort(key=lambda row: (row['canonical_smiles'], row['row_id']))
    selected = []
    for row in candidates:
        if len(selected) >= profile['selection']['budget']:
            reason = 'budget_excluded'
        elif any(matrix[positions[row['row_id']]][positions[key]] > profile['selection']['max_pair_similarity']
                 for key in selected):
            reason = 'diversity_excluded'
        else:
            reason = 'selected'
            selected.append(row['row_id'])
            row['selected'] = True
        row['selection_reason'] = reason
        if reason != 'selected':
            row['reasons'].append(reason)
    for row in rows:
        if row['constraint_status'] != 'eligible' and row['duplicate_of'] is None:
            row['selection_reason'] = 'unresolved' if row['constraint_status'] == 'unresolved' else 'hard_filter_excluded'
    count = len(rows)
    supported_count = len(supported)
    unique_count = len(representatives)
    nearest_mean = math.fsum(row['nearest_reference']['similarity'] for row in supported) / supported_count if supported_count and references else None
    diversity = 1. - math.fsum(value for row in matrix for value in row) / (supported_count ** 2) if supported_count else None
    novel = len(set(representatives) - reference_keys) / unique_count if unique_count and references else None
    return {'schema': SCHEMA, 'rows': rows, 'selected_ids': selected, 'reference_rows': references,
            'profile': deepcopy(profile),
            'fingerprint_contract': {'method': 'RDKit Morgan bit vector', 'radius': fingerprint['radius'],
                'n_bits': fingerprint['n_bits'], 'include_chirality': True, 'rdkit_version': version('rdkit')},
            'metrics': {'submitted_count': count, 'parsed_valid_count': sum(row['parsed_valid'] for row in rows),
                'supported_count': supported_count, 'unique_supported_count': unique_count,
                'eligible_count': sum(row['constraint_status'] == 'eligible' for row in rows), 'selected_count': len(selected),
                'validity_fraction': sum(row['parsed_valid'] for row in rows) / count,
                'unique_fraction': unique_count / supported_count if supported_count else None,
                'novel_fraction': novel, 'nearest_reference_similarity_mean': nearest_mean, 'internal_diversity': diversity},
            'metric_definitions': {
                'validity_fraction': 'RDKit-parsed valid submitted rows / all submitted rows; unsupported parsed graphs remain separate.',
                'unique_fraction': 'Distinct supported canonical identities / supported submitted rows, including duplicates in the denominator.',
                'eligible_count': 'Supported submitted rows passing encoded constraints, before canonical deduplication and greedy selection.',
                'novel_fraction': 'Unique supported canonical identities absent from the explicit reference / unique supported identities; null without reference.',
                'nearest_reference_similarity_mean': 'Mean nearest-reference Morgan Tanimoto over all supported submitted rows, including duplicates; null without reference.',
                'internal_diversity': '1 minus mean Morgan Tanimoto over all ordered supported-row pairs including diagonal and duplicates; null for no supported rows.',
                'scope': 'Declared graph/bit representation metrics; not benchmark-equivalent MOSES scores, discovery novelty or material performance.'},
            'pairwise_similarity': {'row_ids': [row['row_id'] for row in supported], 'matrix': matrix},
            'identity_revision': IDENTITY_REVISION, 'screening_revision': REVISION,
            'screening_code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'versions': {name: version(name) for name in ('numpy', 'scipy', 'scikit-learn', 'rdkit', 'polyforge-materials-worker')},
            'limitations': [
                'Finite connected molecular graphs only; polymer repeats, mixtures, dummy atoms and query graphs are retained as unsupported.',
                'CXSMILES extensions, enhanced stereochemical groups and substance-group annotations are retained as unsupported; they are never collapsed to ordinary SMILES.',
                'Canonical identity removes atom-map labels only and preserves declared stereochemistry, isotopes and charge; absent stereo stays unspecified.',
                'Descriptors and fingerprints use the reparsed canonical graph so source atom-order aliases share one numerical calculation order.',
                'Fingerprint collisions can give similarity one to different identities; novelty is only absence from the explicit canonical reference set.',
                'Descriptors, encoded constraints and scores are calculations, not measured material properties, calibration, synthesizability or processability.',
                'Selection does not authorize synthesis, procurement, physical experiments, machine changes or production.',
                'No implicit reference data, pharmacology filters, trained predictor, synthesis rules or physical qualification is supplied.']}
