"""Actual isolated RDKit screening and independent score/metric contracts."""
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKER = Path(os.environ.get('POLYFORGE_MATERIALS_PYTHON') or ROOT / '.workers/materials/bin/python')


def profile():
    return {'fingerprint': {'radius': 2, 'n_bits': 256},
            'required_smarts': [], 'forbidden_smarts': [], 'descriptor_bounds': [],
            'objectives': [],
            'selection': {'budget': 8, 'max_pair_similarity': 1., 'require_novel': False}}


def request(smiles=('CCO',), reference=()):
    return {'rows': [{'row_id': 'r' + str(i), 'smiles': value} for i, value in enumerate(smiles)],
            'reference_rows': [{'row_id': 'ref' + str(i), 'smiles': value} for i, value in enumerate(reference)],
            'profile': profile()}


class MolecularScreeningWorkerTests(unittest.TestCase):
    def call(self, data, operation='screen_molecular_candidates', error=None):
        with tempfile.TemporaryDirectory(prefix='polyforge-screen-worker-') as directory:
            completed = subprocess.run([str(WORKER), '-m', 'polyforge_materials_worker'],
                input=json.dumps({'operation': operation, 'input': data}, allow_nan=False),
                text=True, capture_output=True, cwd=directory, timeout=45)
        response = json.loads(completed.stdout)
        if error is not None:
            self.assertNotEqual(completed.returncode, 0)
            self.assertFalse(response['ok'])
            self.assertIn(error, response['error'])
            return response
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertTrue(response['ok'], response)
        return response['result']

    def test_new_fixed_operation_is_installed_and_keeps_previous_operations(self):
        result = self.call({}, 'probe')
        self.assertIn('screen_molecular_candidates', result['operations'])
        self.assertTrue({'canonicalize', 'represent', 'fit_model', 'predict_model'} <= set(result['operations']))
        self.assertEqual(result['versions']['rdkit'], '2025.9.6')
        self.assertNotEqual(Path(result['module_path']).parent, ROOT / 'workers/materials')

    def test_known_descriptors_are_molecular_calculations_not_material_predictions(self):
        result = self.call(request())
        self.assertEqual(result['schema'], 'polyforge.molecular_screening/0.1')
        row = result['rows'][0]
        self.assertAlmostEqual(row['descriptor_values']['MolWt']['value'], 46.069, places=3)
        self.assertEqual(row['descriptor_values']['MolWt']['unit'], 'g/mol')
        self.assertAlmostEqual(row['descriptor_values']['TPSA']['value'], 20.23, places=2)
        self.assertTrue(row['parsed_valid'] and row['supported'] and row['selected'])
        self.assertEqual(row['constraint_status'], 'eligible')
        self.assertIsNone(row['aggregate_score'])
        self.assertEqual(len(row['descriptor_values']), 8)
        self.assertTrue(result['fingerprint_contract']['include_chirality'])
        self.assertEqual(result['screening_code_sha256'], hashlib.sha256(
            (ROOT / 'workers/materials/polyforge_molecular_screening.py').read_bytes()).hexdigest())
        self.assertEqual(result['worker_code_sha256'], hashlib.sha256(
            (ROOT / 'workers/materials/polyforge_materials_worker.py').read_bytes()).hexdigest())
        self.assertTrue(any('material' in line.lower() for line in result['limitations']))

    def test_supplied_weight_ratios_are_preserved_without_minimum_subtraction(self):
        data = request()
        data['profile']['objectives'] = [
            {'descriptor': 'NumHDonors', 'unit': 'count', 'goal': 'target', 'target': 1, 'tolerance': 1, 'weight': 1},
            {'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'maximize', 'lower': 0, 'upper': 100, 'weight': 3}]
        original = deepcopy(data)
        result = self.call(data)
        self.assertEqual(data, original)
        self.assertEqual(result['profile'], original['profile'])
        row = result['rows'][0]
        self.assertEqual([x['normalized_weight'] for x in row['objective_scores']], [.25, .75])
        self.assertEqual(row['objective_scores'][0]['score'], 1.)
        self.assertAlmostEqual(row['aggregate_score'], .25 + .75 * 46.069 / 100, places=10)

    def test_direction_target_clipping_and_zero_weight_have_defined_meaning(self):
        data = request()
        data['profile']['objectives'] = [
            {'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'minimize', 'lower': 0, 'upper': 100, 'weight': 2},
            {'descriptor': 'NumHDonors', 'unit': 'count', 'goal': 'target', 'target': 100, 'tolerance': 1, 'weight': 0}]
        row = self.call(data)['rows'][0]
        self.assertEqual([x['normalized_weight'] for x in row['objective_scores']], [1., 0.])
        self.assertEqual(row['objective_scores'][1]['score'], 0.)
        self.assertAlmostEqual(row['aggregate_score'], 1 - 46.069 / 100, places=10)
        data['profile']['objectives'][0].update(goal='maximize', lower=0, upper=10)
        self.assertEqual(self.call(data)['rows'][0]['aggregate_score'], 1.)

    def test_canonical_aliases_and_maps_choose_smallest_id_independent_of_input_order(self):
        data = request()
        data['rows'] = [{'row_id': 'z', 'smiles': 'OCC'}, {'row_id': 'a', 'smiles': 'CCO'},
                        {'row_id': 'm', 'smiles': '[CH3:1][CH2:2][OH:3]'}]
        original = deepcopy(data)
        forward = self.call(data)
        data['rows'].reverse()
        reverse = self.call(data)
        self.assertEqual(forward['selected_ids'], ['a'])
        self.assertEqual(reverse['selected_ids'], ['a'])
        self.assertEqual([row['row_id'] for row in forward['rows']], ['z', 'a', 'm'])
        self.assertEqual([row['original_smiles'] for row in forward['rows']], [row['smiles'] for row in original['rows']])
        self.assertEqual(len({row['representation_key'] for row in forward['rows']}), 1)
        self.assertEqual({row['row_id']: row['duplicate_of'] for row in forward['rows']}, {'z': 'a', 'a': None, 'm': 'a'})
        self.assertAlmostEqual(forward['metrics']['unique_fraction'], 1 / 3)
        self.assertEqual(forward['metrics']['eligible_count'], 3)
        self.assertEqual(forward['metrics']['internal_diversity'], 0.)

    def test_stereo_isotopes_charge_and_unspecified_stereo_have_distinct_identities(self):
        data = request(('C[C@H](O)F', 'C[C@@H](O)F', 'CC(O)F', '[13CH3]CO', 'CCO', '[NH4+]', 'N'))
        result = self.call(data)
        self.assertEqual(result['metrics']['unique_supported_count'], 7)
        self.assertEqual(len({row['representation_key'] for row in result['rows']}), 7)
        self.assertIn('@', result['rows'][0]['canonical_smiles'])
        self.assertNotIn('@', result['rows'][2]['canonical_smiles'])
        self.assertIn('13', result['rows'][3]['canonical_smiles'])
        self.assertIn('+', result['rows'][5]['canonical_smiles'])

    def test_enhanced_stereo_groups_remain_unsupported_without_losing_their_identity(self):
        absolute = 'F[C@H](Cl)[C@H](Br)I'
        inputs = (absolute, absolute + ' |o1:1,3|', absolute + ' |&1:1,3|')
        result = self.call(request(inputs, reference=(absolute,)))
        self.assertEqual(result['selected_ids'], ['r0'])
        self.assertEqual(result['metrics']['parsed_valid_count'], 3)
        self.assertEqual(result['metrics']['supported_count'], 1)
        self.assertEqual(result['pairwise_similarity']['row_ids'], ['r0'])
        for row, original in zip(result['rows'][1:], inputs[1:]):
            self.assertEqual(row['original_smiles'], original)
            self.assertTrue(row['parsed_valid'])
            self.assertFalse(row['supported'])
            self.assertFalse(row['selected'])
            self.assertIn('enhanced_stereochemistry_unsupported', row['reasons'])
            for field in ('canonical_smiles', 'representation_key', 'duplicate_of',
                          'aggregate_score', 'novel_to_reference', 'nearest_reference'):
                self.assertIsNone(row[field])
            self.assertTrue(all(item['value'] is None for item in row['descriptor_values'].values()))

    def test_polymer_substance_groups_are_not_silently_screened_as_the_finite_fragment(self):
        repeat = 'CC |Sg:n:0,1::ht|'
        result = self.call(request(('CC', repeat), reference=('CC',)))
        self.assertEqual(result['selected_ids'], ['r0'])
        self.assertEqual(result['metrics']['parsed_valid_count'], 2)
        self.assertEqual(result['metrics']['supported_count'], 1)
        row = result['rows'][1]
        self.assertEqual(row['original_smiles'], repeat)
        self.assertTrue(row['parsed_valid'])
        self.assertFalse(row['supported'])
        self.assertFalse(row['selected'])
        self.assertIn('substance_groups_unsupported', row['reasons'])
        for field in ('canonical_smiles', 'representation_key', 'duplicate_of',
                      'aggregate_score', 'novel_to_reference', 'nearest_reference'):
            self.assertIsNone(row[field])
        self.assertTrue(all(item['value'] is None for item in row['descriptor_values'].values()))

    def test_enhanced_stereo_and_polymer_reference_rows_refuse_the_request(self):
        for reference in ('F[C@H](Cl)[C@H](Br)I |o1:1,3|',
                          'F[C@H](Cl)[C@H](Br)I |&1:1,3|', 'CC |Sg:n:0,1::ht|'):
            with self.subTest(reference=reference):
                self.call(request(reference=(reference,)), error='Reference row')

    def test_other_cxsmiles_extensions_cannot_enter_plain_smiles_identity_or_metrics(self):
        # These parse in the pinned RDKit, but their link-node, atom-label,
        # variable-attachment and atropisomer data are absent from MolToSmiles.
        extensions = ('CC(C)C |LN:1:1.3.0.2|', 'CC |$R1;R2$|', 'CO |m:1:0|',
                      'Fc1cccc(Br)c1-c1c(Cl)cccc1I |wU:7.6|')
        result = self.call(request(extensions + ('CC',), reference=('CC',)))
        self.assertEqual(result['selected_ids'], ['r4'])
        self.assertEqual(result['metrics']['parsed_valid_count'], 5)
        self.assertEqual(result['metrics']['supported_count'], 1)
        self.assertEqual(result['metrics']['unique_supported_count'], 1)
        self.assertEqual(result['pairwise_similarity']['row_ids'], ['r4'])
        for row, original in zip(result['rows'], extensions):
            with self.subTest(original=original):
                self.assertEqual(row['original_smiles'], original)
                self.assertTrue(row['parsed_valid'])
                self.assertFalse(row['supported'])
                self.assertFalse(row['selected'])
                self.assertIn('cxsmiles_extensions_unsupported', row['reasons'])
                for field in ('canonical_smiles', 'representation_key', 'duplicate_of',
                              'aggregate_score', 'novel_to_reference', 'nearest_reference'):
                    self.assertIsNone(row[field])
                self.assertTrue(all(item['value'] is None for item in row['descriptor_values'].values()))

    def test_other_cxsmiles_reference_extensions_refuse_the_request(self):
        for reference in ('CC(C)C |LN:1:1.3.0.2|', 'CC |$R1;R2$|', 'CO |m:1:0|',
                          'Fc1cccc(Br)c1-c1c(Cl)cccc1I |wU:7.6|'):
            with self.subTest(reference=reference):
                self.call(request(reference=(reference,)), error='Reference row')

    def test_canonical_aliases_share_exact_descriptors_and_hard_filter_decisions(self):
        # Original RDKit atom iteration differs for CCO and OCC by ~5e-17
        # in MolLogP summation. Canonical identity must use one calculation order.
        data = request(('CCO', 'OCC', '[CH3:1][CH2:2][OH:3]'))
        data['profile']['descriptor_bounds'] = [{'descriptor': 'MolLogP', 'unit': '1',
                                                'lower': -.00140000000000004, 'upper': None}]
        result = self.call(data)
        first = result['rows'][0]['descriptor_values']
        self.assertTrue(all(row['descriptor_values'] == first for row in result['rows']))
        self.assertEqual([row['constraint_status'] for row in result['rows']], ['eligible'] * 3)

    def test_invalid_missing_and_unsupported_candidates_are_separate_retained_rows(self):
        data = request((None, '', 'not a molecule', '*CC*', 'CC.O', 'CCO'))
        result = self.call(data)
        self.assertEqual(len(result['rows']), 6)
        self.assertEqual(result['metrics']['submitted_count'], 6)
        self.assertEqual(result['metrics']['parsed_valid_count'], 3)
        self.assertEqual(result['metrics']['supported_count'], 1)
        self.assertEqual(result['metrics']['validity_fraction'], .5)
        self.assertEqual(result['selected_ids'], ['r5'])
        self.assertIn('missing_smiles', result['rows'][0]['reasons'])
        self.assertIn('invalid_smiles', result['rows'][2]['reasons'])
        self.assertTrue(result['rows'][3]['parsed_valid'])
        self.assertFalse(result['rows'][3]['supported'])
        self.assertIn('*', result['rows'][3]['canonical_smiles'])
        self.assertIn('dummy_atoms_unsupported', result['rows'][3]['reasons'])
        self.assertIn('disconnected_components_unsupported', result['rows'][4]['reasons'])

    def test_invalid_or_unsupported_reference_refuses_entire_request(self):
        for reference in (None, '', 'not a molecule', '*CC*', 'CC.O', 'C' * 257):
            with self.subTest(reference=str(reference)[:30]):
                self.call(request(reference=(reference,)), error='Reference row')

    def test_required_forbidden_smarts_are_real_hard_filters(self):
        data = request(('CCO', 'CC', 'Oc1ccccc1'))
        data['profile']['required_smarts'] = [{'id': 'alcohol', 'smarts': '[OX2H]'}]
        data['profile']['forbidden_smarts'] = [{'id': 'aromatic', 'smarts': 'c1ccccc1'}]
        data['profile']['objectives'] = [{'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'maximize',
                                          'lower': 0, 'upper': 1, 'weight': 1}]
        result = self.call(data)
        self.assertEqual(result['selected_ids'], ['r0'])
        self.assertEqual(result['rows'][2]['aggregate_score'], 1.)
        self.assertIn('required_smarts_not_matched:alcohol', result['rows'][1]['reasons'])
        self.assertIn('forbidden_smarts_matched:aromatic', result['rows'][2]['reasons'])
        self.assertEqual(result['rows'][2]['constraint_status'], 'ineligible')

    def test_descriptor_bounds_are_inclusive_and_cannot_be_compensated_by_score(self):
        data = request(('CCO', 'c1ccccc1'))
        data['profile']['descriptor_bounds'] = [{'descriptor': 'MolWt', 'unit': 'g/mol', 'lower': 50, 'upper': 100}]
        result = self.call(data)
        self.assertEqual(result['selected_ids'], ['r1'])
        self.assertIn('descriptor_outside_bounds:MolWt', result['rows'][0]['reasons'])
        data['profile']['descriptor_bounds'] = [{'descriptor': 'NumHDonors', 'unit': 'count', 'lower': 1, 'upper': 1}]
        self.assertEqual(self.call(data)['selected_ids'], ['r0'])

    def test_absent_reference_stays_empty_and_reference_metrics_are_null(self):
        result = self.call(request(('CCO', 'CC')))
        self.assertEqual(result['reference_rows'], [])
        self.assertIsNone(result['metrics']['novel_fraction'])
        self.assertIsNone(result['metrics']['nearest_reference_similarity_mean'])
        for row in result['rows']:
            self.assertIsNone(row['novel_to_reference'])
            self.assertIsNone(row['nearest_reference'])
        data = request()
        data['profile']['selection']['require_novel'] = True
        self.call(data, error='explicit reference')

    def test_reference_novelty_uses_canonical_identity_and_nearest_ties_use_id(self):
        data = request(('OCC', 'CC'), reference=('CCO',))
        data['reference_rows'].append({'row_id': 'aaa', 'smiles': '[CH3:1][CH2:2][OH:3]'})
        data['profile']['selection']['require_novel'] = True
        result = self.call(data)
        self.assertEqual(result['selected_ids'], ['r1'])
        self.assertEqual(result['rows'][0]['nearest_reference'], {'row_id': 'aaa', 'similarity': 1.})
        self.assertFalse(result['rows'][0]['novel_to_reference'])
        self.assertIn('not_novel', result['rows'][0]['reasons'])
        self.assertTrue(result['rows'][1]['novel_to_reference'])
        self.assertEqual(result['metrics']['novel_fraction'], .5)
        similarities = [row['nearest_reference']['similarity'] for row in result['rows']]
        self.assertAlmostEqual(result['metrics']['nearest_reference_similarity_mean'], sum(similarities) / 2)

    def test_pairwise_matrix_and_diversity_include_diagonal_and_duplicates(self):
        result = self.call(request(('CCO', 'CC')))
        pairwise = result['pairwise_similarity']
        self.assertEqual(pairwise['row_ids'], ['r0', 'r1'])
        matrix = pairwise['matrix']
        self.assertEqual([matrix[0][0], matrix[1][1]], [1., 1.])
        self.assertEqual(matrix[0][1], matrix[1][0])
        # Pinned RDKit Morgan-256 bits: ethanol {33,38,39,80,130,222},
        # ethane {33,251}. Intersection=1, union=7 independently fixes Tanimoto.
        self.assertAlmostEqual(matrix[0][1], 1 / 7)
        # Four ordered pairs: two self-pairs and two cross-pairs.
        self.assertAlmostEqual(result['metrics']['internal_diversity'], (1 - matrix[0][1]) / 2)
        same = self.call(request(('CCO', 'OCC')))
        self.assertEqual(same['pairwise_similarity']['matrix'], [[1., 1.], [1., 1.]])
        self.assertEqual(same['metrics']['internal_diversity'], 0.)

    def test_failed_descriptor_stays_null_unresolved_and_cannot_enter_selection(self):
        data = request()
        data['profile']['objectives'] = [{'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'maximize',
                                         'lower': 0, 'upper': 100, 'weight': 1}]
        # Exercise the normally installed module and actual other RDKit
        # calculators while injecting one nonfinite calculator failure.
        script = '''
from copy import deepcopy
import json,sys
from rdkit.Chem import Descriptors
from polyforge_molecular_screening import screen_molecular_candidates
data=json.load(sys.stdin);before=deepcopy(data)
Descriptors.TPSA=lambda molecule: float('nan')
result=screen_molecular_candidates(data)
assert data==before
print(json.dumps(result,allow_nan=False))
'''
        with tempfile.TemporaryDirectory(prefix='polyforge-screen-failure-') as directory:
            completed = subprocess.run([str(WORKER), '-c', script], input=json.dumps(data),
                text=True, capture_output=True, cwd=directory, timeout=45, check=True)
        result = json.loads(completed.stdout)
        row = result['rows'][0]
        self.assertTrue(row['supported'])
        self.assertEqual(row['constraint_status'], 'unresolved')
        self.assertIsNone(row['descriptor_values']['TPSA']['value'])
        self.assertIn('descriptor_unavailable:TPSA', row['reasons'])
        self.assertIsNone(row['aggregate_score'])
        self.assertEqual(result['selected_ids'], [])

    def test_full_candidate_and_fingerprint_budgets_remain_bounded_and_row_bound(self):
        data = request()
        data['rows'] = [{'row_id': 'row_' + str(i).zfill(3), 'smiles': 'CCO'} for i in range(256)]
        data['profile']['fingerprint'].update(radius=3, n_bits=4096)
        data['profile']['selection']['budget'] = 32
        result = self.call(data)
        self.assertEqual(result['selected_ids'], ['row_000'])
        self.assertEqual(result['metrics']['submitted_count'], 256)
        self.assertEqual(result['metrics']['supported_count'], 256)
        self.assertEqual(result['metrics']['unique_fraction'], 1 / 256)
        self.assertEqual(result['pairwise_similarity']['row_ids'], [row['row_id'] for row in data['rows']])
        self.assertEqual(len(result['pairwise_similarity']['matrix']), 256)
        self.assertTrue(all(len(row) == 256 and set(row) == {1.} for row in result['pairwise_similarity']['matrix']))

    def test_json_numeric_overflow_and_boolean_objectives_are_rejected(self):
        data = request()
        data['profile']['objectives'] = [{'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'target',
                                         'target': 999.123, 'tolerance': 1, 'weight': 1}]
        encoded = json.dumps({'operation': 'screen_molecular_candidates', 'input': data}).replace('999.123', '1e9999')
        with tempfile.TemporaryDirectory(prefix='polyforge-screen-overflow-') as directory:
            completed = subprocess.run([str(WORKER), '-m', 'polyforge_materials_worker'], input=encoded,
                text=True, capture_output=True, cwd=directory, timeout=45)
        self.assertNotEqual(completed.returncode, 0)
        self.assertFalse(json.loads(completed.stdout)['ok'])
        data['profile']['objectives'][0]['target'] = True
        self.call(data, error='finite numeric')

    def test_duplicate_objectives_bounds_and_extra_implicit_filters_are_rejected(self):
        variants = []
        data = request()
        objective = {'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'target', 'target': 46, 'tolerance': 1, 'weight': 1}
        data['profile']['objectives'] = [objective, deepcopy(objective)]; variants.append(data)
        data = request()
        bound = {'descriptor': 'MolWt', 'unit': 'g/mol', 'lower': 0, 'upper': None}
        data['profile']['descriptor_bounds'] = [bound, deepcopy(bound)]; variants.append(data)
        data = request(); data['profile']['descriptor_bounds'] = [dict(bound, lower=None)]; variants.append(data)
        data = request(); data['profile']['pharmacology_filters'] = True; variants.append(data)
        for data in variants:
            with self.subTest(profile=data['profile']):
                self.call(data, error='')

    def test_diversity_greedy_selection_and_budget_exclusions_are_explicit(self):
        data = request(('CCO', 'CC', 'c1ccccc1'))
        data['profile']['selection'].update(budget=3, max_pair_similarity=0)
        result = self.call(data)
        selected = result['selected_ids']
        self.assertIn('diversity_excluded', [row['selection_reason'] for row in result['rows']])
        index = {key: i for i, key in enumerate(result['pairwise_similarity']['row_ids'])}
        for left in selected:
            for right in selected:
                if left != right:
                    self.assertEqual(result['pairwise_similarity']['matrix'][index[left]][index[right]], 0.)
        data['profile']['selection'].update(budget=1, max_pair_similarity=1)
        result = self.call(data)
        self.assertEqual(result['selected_ids'], ['r1'])  # canonical "CC" sorts first
        self.assertEqual(sum(row['selection_reason'] == 'budget_excluded' for row in result['rows']), 2)

    def test_ranked_selection_uses_descending_supplied_score(self):
        data = request(('CCO', 'CC', 'CCCC'))
        data['profile']['objectives'] = [{'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'maximize',
                                         'lower': 0, 'upper': 100, 'weight': 1}]
        data['profile']['selection']['budget'] = 2
        self.assertEqual(self.call(data)['selected_ids'], ['r2', 'r0'])

    def test_all_invalid_cohort_has_explicit_zero_denominators_and_empty_matrix(self):
        result = self.call(request((None, 'bad structure')))
        self.assertEqual(result['selected_ids'], [])
        self.assertEqual(result['metrics']['validity_fraction'], 0.)
        for key in ('unique_fraction', 'novel_fraction', 'nearest_reference_similarity_mean', 'internal_diversity'):
            self.assertIsNone(result['metrics'][key])
        self.assertEqual(result['pairwise_similarity'], {'row_ids': [], 'matrix': []})

    def test_atom_and_smiles_caps_preserve_diagnostics_without_capping_molecules(self):
        result = self.call(request(('C' * 256, 'C' * 257, 'C' * 4097)))
        self.assertTrue(result['rows'][0]['supported'])
        self.assertTrue(result['rows'][1]['parsed_valid'])
        self.assertIn('atom_budget_exceeded', result['rows'][1]['reasons'])
        self.assertEqual(result['rows'][1]['original_smiles'], 'C' * 257)
        self.assertIn('smiles_size_exceeded', result['rows'][2]['reasons'])

    def test_candidate_reference_id_namespaces_are_independent_but_each_distinct(self):
        data = request()
        data['reference_rows'] = [{'row_id': 'r0', 'smiles': 'CC'}]
        self.assertEqual(self.call(data)['reference_rows'][0]['row_id'], 'r0')
        data['rows'].append(deepcopy(data['rows'][0]))
        self.call(data, error='distinct')

    def test_missing_or_extra_fields_and_malformed_ids_fail_request(self):
        modifications = [lambda d: d.update(extra=True), lambda d: d['rows'][0].pop('smiles'),
            lambda d: d['rows'][0].update(row_id='x/y'), lambda d: d['profile'].pop('objectives'),
            lambda d: d['profile']['fingerprint'].update(include_chirality=False)]
        for change in modifications:
            data = request(); change(data)
            with self.subTest(data=data):
                self.call(data, error='requires')

    def test_invalid_smarts_units_and_duplicate_descriptor_definitions_fail(self):
        variants = []
        data = request(); data['profile']['required_smarts'] = [{'id': 'x', 'smarts': '['}]; variants.append(data)
        data = request(); data['profile']['required_smarts'] = [{'id': 'x', 'smarts': 'C' * 65}]; variants.append(data)
        data = request(); data['profile']['required_smarts'] = [{'id': 'x', 'smarts': 'C'}]
        data['profile']['forbidden_smarts'] = [{'id': 'x', 'smarts': 'O'}]; variants.append(data)
        data = request(); data['profile']['descriptor_bounds'] = [{'descriptor': 'MolWt', 'unit': 'kg/mol', 'lower': 0, 'upper': 1}]; variants.append(data)
        data = request(); data['profile']['descriptor_bounds'] = [{'descriptor': 'IC50', 'unit': '1', 'lower': 0, 'upper': 1}]; variants.append(data)
        for data in variants:
            with self.subTest(profile=data['profile']):
                self.call(data, error='')

    def test_integer_numeric_array_and_selection_budgets_are_enforced(self):
        variants = []
        for value in (True, -1, 4):
            data = request(); data['profile']['fingerprint']['radius'] = value; variants.append(data)
        for value in (255, 257, 4104):
            data = request(); data['profile']['fingerprint']['n_bits'] = value; variants.append(data)
        for value in (0, 33, True):
            data = request(); data['profile']['selection']['budget'] = value; variants.append(data)
        for value in (-.1, 1.1, True):
            data = request(); data['profile']['selection']['max_pair_similarity'] = value; variants.append(data)
        data = request(); data['profile']['selection']['require_novel'] = 1; variants.append(data)
        data = request(); data['rows'] = []; variants.append(data)
        data = request(); data['rows'] = [{'row_id': 'x'+str(i), 'smiles': 'CC'} for i in range(257)]; variants.append(data)
        for data in variants:
            with self.subTest(profile=data['profile']):
                self.call(data, error='')

    def test_objective_validation_refuses_zero_total_negative_or_unrepresentable_weights(self):
        template = {'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'target', 'target': 46, 'tolerance': 10, 'weight': 1}
        for field, value in [('weight', 0), ('weight', -1), ('weight', True), ('target', 1e101),
                              ('tolerance', 0), ('tolerance', -1)]:
            data = request(); data['profile']['objectives'] = [dict(template, **{field: value})]
            with self.subTest(field=field, value=value):
                self.call(data, error='')
        data = request(); data['profile']['objectives'] = [dict(template, weight=5e-324),
            {'descriptor': 'TPSA', 'unit': 'angstrom^2', 'goal': 'target', 'target': 20, 'tolerance': 10, 'weight': 1e100}]
        self.call(data, error='underflows')

    def test_existing_repeat_representation_is_not_replaced_by_molecule_screen(self):
        result = self.call({'rows': [{'row_id': 'repeat', 'smiles': '*CC*'}], 'require_attachment_points': 2}, 'canonicalize')
        self.assertTrue(result['rows'][0]['valid'])
        result = self.call({'rows': [{'row_id': 'ethanol', 'canonical_smiles': 'CCO'}],
                            'representation': {'kind': 'rdkit', 'names': ['MolWt']}}, 'represent')
        self.assertEqual(result['feature_names'], ['MolWt'])


if __name__ == '__main__':
    unittest.main()
