import copy
from pathlib import Path
import tempfile
import unittest

from polyforge.adapters import Adapters, ROOT
from polyforge.artifacts import ArtifactStore
from polyforge.design import Design
from polyforge.ledger import Ledger


class DesignFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = Ledger(Path(self.temp.name) / 'design.sqlite3')
        self.design = Design(self.ledger)
        self.source = self.ledger.append('source', {'title': 'Fictional research inputs', 'nature': 'synthetic', 'permitted_uses': ['research']})
        self.material = self.ledger.append('material', {'name': 'Hypothetical resin'}, [self.source['id']])
        self.grades = [self.ledger.append('grade', {'name': name}, [self.material['id']]) for name in ('resin', 'filler')]

    def spec(self, **changes):
        data = {'name': 'Bounded hypothetical mixture', 'mode': 'formulation', 'basis': 'mass_as_supplied',
                'ingredients': [{'id': 'a', 'grade_id': self.grades[0]['id'], 'min': 0, 'max': 100, 'step': 50},
                                {'id': 'b', 'grade_id': self.grades[1]['id'], 'min': 0, 'max': 100, 'step': 50}],
                'total_amount': 100, 'budget': 10, 'max_candidates': 9}
        data.update(changes)
        return data

    def space(self, **changes):
        return self.design.record('design_space', self.spec(**changes))

    def prices(self, values, **changes):
        data = {'name': 'Fictional prices', 'currency': 'CAD', 'as_of': '2026-10-28',
                'prices': [{'grade_id': self.grades[index]['id'], 'cost_per_kg': price, 'source_id': self.source['id']} for index, price in enumerate(values)]}
        data.update(changes)
        return self.design.record('price_snapshot', data)

    def propose(self, space, **changes):
        return self.design.operate('propose_formulations', {'design_space_id': space['id'], **changes})

    def molecular(self, **changes):
        data = {'name': 'Supplied structural hypotheses', 'mode': 'molecular', 'budget': 1, 'max_candidates': 16,
                'candidates': [{'material_id': self.material['id'], 'source_id': self.source['id'], 'psmiles': '*CC*'}]}
        data.update(changes)
        return self.design.record('design_space', data)


class FormulationSearchTests(DesignFixture):
    def test_cartesian_search_closure_and_no_property_claim(self):
        space = self.space()
        result = self.propose(space)['result']
        self.assertEqual(result['enumerated_count'], 9)
        self.assertEqual(result['feasible_count'], 3)
        self.assertEqual(result['diagnostic_counts']['Supplied amounts do not close to total_amount'], 6)
        self.assertTrue(all(sum(row['amount'] for row in c['formulation']['ingredients']) == 100 for c in result['selected']))
        self.assertTrue(all(c['property_prediction'] == 'not_available' for c in result['selected']))
        self.assertEqual(result['qualification'], 'NOT_QUALIFIED')
        self.assertEqual(result['nature'], 'research_candidate')
        self.assertFalse(result['physical_execution_authorized'])

    def test_complete_prices_rank_by_one_currency_snapshot(self):
        space, prices = self.space(), self.prices([10, 2])
        result = self.propose(space, price_snapshot_id=prices['id'])['result']
        self.assertEqual([c['cost_per_kg'] for c in result['selected']], [2, 6, 10])
        self.assertEqual(result['ranking'], 'cost_ascending_one_snapshot')
        self.assertEqual(result['price_context']['currency'], 'CAD')
        self.assertEqual(result['price_context']['as_of'], '2026-10-28')

    def test_missing_price_never_becomes_zero_or_rank(self):
        result = self.propose(self.space(), price_snapshot_id=self.prices([10])['id'])['result']
        self.assertEqual(result['ranking'], 'deterministic_grid_order_cost_not_comparable')
        self.assertEqual([c['cost_per_kg'] for c in result['selected']], [None, None, 10])
        self.assertEqual(result['selected'][0]['missing_price_grade_ids'], [self.grades[1]['id']])

    def test_zero_price_is_known_zero(self):
        result = self.propose(self.space(), price_snapshot_id=self.prices([0, 2])['id'])['result']
        self.assertEqual(result['selected'][0]['cost_per_kg'], 0)
        self.assertEqual(result['ranking'], 'cost_ascending_one_snapshot')

    def test_no_price_snapshot_retains_unknown_cost(self):
        result = self.propose(self.space())['result']
        self.assertTrue(all(c['cost_per_kg'] is None for c in result['selected']))
        self.assertIsNone(result['price_context'])

    def test_return_budget_does_not_hide_enumeration_count(self):
        result = self.propose(self.space(budget=1))['result']
        self.assertEqual(result['returned_count'], 1)
        self.assertEqual(result['feasible_count'], 3)
        self.assertEqual(result['enumerated_count'], 9)

    def test_exact_decimal_ticks_and_total_closure(self):
        data = self.spec(total_amount=.3, max_candidates=16)
        for ingredient in data['ingredients']:
            ingredient.update(min=0, max=.3, step=.1)
        space = self.design.record('design_space', data)
        result = self.propose(space)['result']
        self.assertEqual(result['enumerated_count'], 16)
        self.assertEqual(result['feasible_count'], 4)

    def test_phr_requires_actual_resin_role_and_100_parts(self):
        data = self.spec(basis='phr', total_amount=110, max_candidates=3)
        data['ingredients'][0].update(min=100, max=100, role='resin')
        data['ingredients'][1].update(min=0, max=20, step=10)
        result = self.propose(self.design.record('design_space', data))['result']
        self.assertEqual(result['feasible_count'], 1)
        self.assertAlmostEqual(result['selected'][0]['accounting']['ingredients'][1]['mass_fraction'], 10 / 110)
        del data['ingredients'][0]['role']
        result = self.propose(self.design.record('design_space', data))['result']
        self.assertEqual(result['status'], 'no_feasible_candidate')
        self.assertIn('role=resin', str(result['diagnostics']))

    def test_hydride_constraint_uses_accounting_not_equal_parts(self):
        data = self.spec(constraints={'hydride_to_vinyl': {'min': 1.9, 'max': 2.1}})
        data['ingredients'][0]['reactive'] = {'basis': 'active_polymer', 'active_fraction': .5, 'hydride_mol_per_kg': 0, 'vinyl_mol_per_kg': 2}
        data['ingredients'][1]['reactive'] = {'basis': 'as_supplied', 'hydride_mol_per_kg': 2, 'vinyl_mol_per_kg': 0}
        result = self.propose(self.design.record('design_space', data))['result']
        self.assertEqual(result['feasible_count'], 1)
        self.assertEqual(result['selected'][0]['accounting']['hydride_to_vinyl_ratio'], 2)

    def test_unresolved_ratio_cannot_pass_constraint(self):
        result = self.propose(self.space(constraints={'hydride_to_vinyl': {'min': .8, 'max': 1.2}}))['result']
        self.assertEqual(result['status'], 'no_feasible_candidate')
        self.assertIn('unresolved', str(result['diagnostics']))

    def test_nested_unknown_is_retained(self):
        data = self.spec()
        data['ingredients'][0].update(components=[{'id': 'known', 'fraction': .7}], unknown_fraction=.3)
        result = self.propose(self.design.record('design_space', data))['result']
        last = result['selected'][-1]
        self.assertTrue(any(c['unresolved'] for c in last['accounting']['constituents']))
        self.assertAlmostEqual(sum(c['mass_fraction'] for c in last['accounting']['constituents']), 1)

    def test_nested_cycle_is_diagnostic_not_feasible(self):
        data = self.spec()
        data['ingredients'][0]['components'] = [{'id': 'a', 'fraction': 1}]
        result = self.propose(self.design.record('design_space', data))['result']
        self.assertEqual(result['feasible_count'], 1)  # Pure b avoids the invalid a component.
        self.assertIn('cycle', str(result['diagnostics']))

    def test_enumeration_bounds_reject_before_run(self):
        for changes in ({'max_candidates': 8}, {'max_candidates': 10001}, {'budget': 101}, {'budget': True}, {'total_amount': 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.space(**changes)

    def test_invalid_ranges_and_unknown_constraints_rejected(self):
        for fields in ({'step': 0}, {'step': 1e-300}, {'min': 100, 'max': 0}, {'min': float('nan')}):
            data = self.spec()
            data['ingredients'][0].update(fields)
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.design.record('design_space', data)
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            self.space(constraints={'invented_performance': {'min': 10}})

    def test_wrong_grade_reference_rejected(self):
        data = self.spec()
        data['ingredients'][0]['grade_id'] = self.material['id']
        with self.assertRaisesRegex(ValueError, 'grade'):
            self.design.record('design_space', data)

    def test_ids_and_search_are_deterministic_inputs_immutable(self):
        data = self.spec()
        before = copy.deepcopy(data)
        space = self.design.record('design_space', data)
        a, b = self.propose(space), self.propose(space)
        self.assertEqual(data, before)
        self.assertEqual(a['result']['selected'], b['result']['selected'])
        self.assertEqual(a['result']['input_digest'], b['result']['input_digest'])

    def test_all_source_lineage_and_rights_remain_exportable(self):
        space, prices = self.space(), self.prices([10, 2])
        output = self.propose(space, price_snapshot_id=prices['id'])
        ids = {record['id'] for record in self.ledger.package(output['record']['id'])['records']}
        self.assertTrue({self.source['id'], self.material['id'], prices['id'], space['id'], *(g['id'] for g in self.grades)} <= ids)
        self.assertEqual(output['result']['permitted_uses'], ['research'])
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_missing_rights_block_run(self):
        restricted = self.ledger.append('source', {'title': 'Restricted', 'permitted_uses': ['display']})
        grade = self.ledger.append('grade', {'name': 'restricted grade'}, [restricted['id']])
        data = self.spec()
        data['ingredients'][0]['grade_id'] = grade['id']
        space = self.design.record('design_space', data)
        with self.assertRaisesRegex(ValueError, 'permit'):
            self.propose(space)

    def test_mixed_price_currency_and_duplicate_grade_rejected(self):
        row = {'grade_id': self.grades[0]['id'], 'cost_per_kg': 10, 'source_id': self.source['id']}
        for prices in ([dict(row, currency='USD')], [row, row], [dict(row, cost_per_kg=-1)]):
            with self.subTest(prices=prices), self.assertRaises(ValueError):
                self.prices([], prices=prices)


class MolecularDesignTests(DesignFixture):
    def test_unavailable_descriptor_never_claims_validity_or_route(self):
        space = self.molecular()
        output = self.design.operate('propose_molecular_designs', {'design_space_id': space['id']})
        row = output['result']['selected'][0]
        self.assertEqual(row['representation_status'], 'not_established')
        self.assertEqual(row['synthetic_route_feasibility'], 'not_established')
        self.assertFalse(row['executable'])
        self.assertEqual(row['status'], 'needs_evidence')
        self.assertEqual(row['psmiles'], '*CC*')

    def test_only_supplied_structures_and_bound_candidates(self):
        for changes in ({'max_candidates': 17}, {'budget': 17}, {'candidates': []}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.molecular(**changes)
        for candidate in ({'material_id': self.material['id'], 'source_id': self.source['id']},
                          {'material_id': self.material['id'], 'source_id': self.source['id'], 'psmiles': ''}):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                self.molecular(candidates=[candidate])

    def test_mode_mismatch_fails(self):
        with self.assertRaisesRegex(ValueError, 'mode'):
            self.propose(self.molecular())

    def test_construction_plan_cannot_embed_command(self):
        candidate = {'material_id': self.material['id'], 'source_id': self.source['id'], 'psmiles': '*CC*',
                     'construction_plan': {'command': 'echo no'}}
        with self.assertRaisesRegex(ValueError, 'Construction plan'):
            self.molecular(candidates=[candidate])

    @unittest.skipUnless((ROOT / '.workers/scientific/bin/python').is_file(), 'Scientific worker is not installed')
    def test_actual_polymetrix_screening_has_separate_route_boundary(self):
        adapters = Adapters(self.ledger, ArtifactStore(self.ledger))
        design = Design(self.ledger, adapters)
        space = self.molecular()
        output = design.operate('propose_molecular_designs', {'design_space_id': space['id']})
        row = output['result']['selected'][0]
        self.assertEqual(row['representation_status'], 'descriptor_evaluated', row['diagnostic'])
        values = {v['name']: v['value'] for v in row['descriptor_result']['descriptors']}
        self.assertAlmostEqual(values['repeat_fragment_exact_mass'], 28.0313, places=3)
        self.assertEqual(row['synthetic_route_feasibility'], 'not_established')
        self.assertFalse(row['executable'])
        self.assertIn('descriptor_result', {r['kind'] for r in self.ledger.package(output['record']['id'])['records']})


if __name__ == '__main__':
    unittest.main()
