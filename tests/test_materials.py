"""Public material-transformer contracts against retained evidence and accounting."""
from copy import deepcopy
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from polyforge.evidence import Evidence
from polyforge.ledger import Ledger, digest
from polyforge.materials import MaterialTransformer, convert_feature_quantity, derived_nature, require_use
from polyforge.physics import Physics


class MaterialTransformerTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.ledger = Ledger(Path(self.temp.name) / 'materials.sqlite3')
        self.transformer = MaterialTransformer(self.ledger)
        self.evidence = Evidence(self.ledger)
        self.source = self.ledger.append('source', {'title': 'Declared supplier evidence', 'nature': 'reported', 'permitted_uses': ['research']})
        self.material = self.ledger.append('material', {'name': 'Analytical polymer', 'family': 'thermoplastic'}, [self.source['id']])
        self.other_material = self.ledger.append('material', {'name': 'Other polymer', 'family': 'thermoplastic'})
        self.grade = self.ledger.append('grade', {'name': 'Grade A', 'material_id': self.material['id']}, [self.material['id']])
        self.other_grade = self.ledger.append('grade', {'name': 'Grade B', 'material_id': self.other_material['id']}, [self.other_material['id']])
        self.formulation = self.evidence.record('formulation_revision', {
            'name': 'Analytical nested compound', 'source_ids': [self.source['id']],
            'formulation': {'basis': 'mass_as_supplied', 'ingredients': [
                {'id': 'base', 'amount': 80, 'components': [
                    {'id': 'polymer', 'fraction': .75}, {'id': 'filler', 'fraction': .25}]},
                {'id': 'additive', 'amount': 20}]}})

    def tearDown(self):
        self.temp.cleanup()

    def definition(self, **overrides):
        data = {'name': 'Defined material', 'material_id': self.material['id'],
                'grade_id': self.grade['id'], 'formulation_id': self.formulation['id'],
                'source_ids': [self.source['id']], 'input_quantities': {}}
        data.update(overrides)
        return self.transformer.record('material_definition', data)

    def feature(self, name='temperature', **overrides):
        data = {'name': name, 'unit': 'K', 'quantity_kind': 'absolute_temperature',
                'semantic_basis': 'setpoint', 'availability': 'before_experiment',
                'transform': 'input_quantity', 'key': 'temperature'}
        data.update(overrides)
        if data['transform'] != 'input_quantity':
            data.pop('key', None)
        return data

    def schema(self, features, **overrides):
        data = {'name': 'Feature contract', 'features': features}
        data.update(overrides)
        return self.transformer.record('feature_schema', data)

    def table(self, schema, definitions):
        return self.transformer.operate('transform_materials', {'schema_id': schema['id'],
            'definition_ids': [row['id'] for row in definitions]})

    def descriptor(self, value=28.0313, material=None, **overrides):
        data = {'backend': 'PolyMetriX', 'backend_revision': '0.2.0', 'nature': 'prediction',
                'input_snapshot': {'material_id': (material or self.material)['id'], 'psmiles': '*CC*'},
                'descriptors': [{'name': 'repeat_fragment_exact_mass', 'value': value, 'unit': 'Da'},
                                {'name': 'h_bond_acceptors', 'value': 0, 'unit': 'count'},
                                {'name': 'topological_polar_surface_area', 'value': 20, 'unit': 'angstrom^2'}]}
        data.update(overrides)
        return self.ledger.append('descriptor_result', data, [(material or self.material)['id']])

    def test_temperature_and_uncertainty_convert_with_distinct_meanings(self):
        definition = self.definition(input_quantities={'temperature': {
            'value': 25, 'unit': 'C', 'quantity_kind': 'absolute_temperature',
            'semantic_basis': 'setpoint', 'availability': 'before_experiment',
            'uncertainty': 2, 'uncertainty_unit': 'C'}})
        schema = self.schema([self.feature()])
        table = self.table(schema, [definition])
        row = table['result']['rows'][0]
        self.assertEqual(table['result']['status'], 'ready')
        self.assertAlmostEqual(row['values'][0], 298.15)
        self.assertEqual(row['feature_details']['temperature']['uncertainty'], 2)
        self.assertFalse(row['feature_details']['temperature']['uncertainty_propagated'])
        self.assertEqual(table['record']['kind'], 'material_feature_table')
        self.assertEqual(table['result']['schema_digest'], digest(schema['payload']))
        self.assertEqual(table['record']['payload']['permitted_uses'], ['research'])

    def test_nested_formulation_preserves_supplied_and_constituent_bases(self):
        definition = self.definition()
        common = {'unit': 'fraction', 'quantity_kind': 'generic', 'availability': 'before_experiment'}
        schema = self.schema([
            self.feature('supplied_base', **common, transform='supplied_fraction', semantic_basis='mass_as_supplied', ingredient_id='base'),
            self.feature('polymer', **common, transform='constituent_fraction', semantic_basis='total_formulation_mass', constituent_id='polymer'),
            self.feature('filler', **common, transform='constituent_fraction', semantic_basis='total_formulation_mass', constituent_id='filler'),
        ])
        # Remove the default input-only selector inherited from feature helper.
        for feature in schema['payload']['features']:
            self.assertNotIn('key', feature)
        values = self.table(schema, [definition])['result']['rows'][0]['values']
        for got, expected in zip(values, [.8, .6, .2]):
            self.assertAlmostEqual(got, expected)

    def test_unknown_constituents_are_missing_while_supplied_fraction_remains_known(self):
        form = self.evidence.record('formulation_revision', {'name': 'Undisclosed compound', 'formulation': {
            'basis': 'mass_as_supplied', 'ingredients': [{'id': 'base', 'amount': 100,
                'components': [{'id': 'polymer', 'fraction': .8}], 'unknown_fraction': .2}]}})
        definition = self.definition(formulation_id=form['id'])
        schema = self.schema([
            self.fraction('base', 'supplied_fraction', 'base'),
            self.fraction('polymer', 'constituent_fraction', 'polymer')])
        row = self.table(schema, [definition])['result']['rows'][0]
        self.assertEqual(row['values'], [1, None])
        self.assertFalse(row['complete'])
        self.assertIn('unknown composition', row['diagnostics'][0]['message'])

    def fraction(self, name, transform, identity):
        return {'name': name, 'unit': 'fraction', 'quantity_kind': 'generic',
                'availability': 'before_experiment', 'transform': transform,
                'semantic_basis': 'mass_as_supplied' if transform == 'supplied_fraction' else 'total_formulation_mass',
                'ingredient_id' if transform == 'supplied_fraction' else 'constituent_id': identity}

    def test_absent_ingredient_is_not_imputed_zero(self):
        schema = self.schema([self.fraction('missing', 'supplied_fraction', 'unreported')])
        result = self.table(schema, [self.definition()])['result']
        self.assertEqual(result['status'], 'partial')
        self.assertEqual(result['rows'][0]['values'], [None])
        self.assertIn('no zero', result['rows'][0]['diagnostics'][0]['message'])

    def test_declared_grade_identity_produces_true_known_zero(self):
        schema = self.schema([{'name': 'is_other_grade', 'unit': '1', 'quantity_kind': 'generic',
            'semantic_basis': 'grade_identity', 'availability': 'before_experiment',
            'transform': 'grade_indicator', 'grade_id': self.other_grade['id']}])
        self.assertEqual(self.table(schema, [self.definition()])['result']['rows'][0]['values'], [0])
        unknown = self.transformer.record('material_definition', {'name': 'Unassigned grade', 'material_id': self.material['id']})
        self.assertEqual(self.table(schema, [unknown])['result']['rows'][0]['values'], [None])

    def test_phr_normalization_is_mass_fraction_and_keeps_declared_resin_basis(self):
        formulation = self.evidence.record('formulation_revision', {'name': 'phr formulation', 'formulation': {
            'basis': 'phr', 'ingredients': [{'id': 'resin', 'amount': 100, 'role': 'resin'}, {'id': 'filler', 'amount': 20}]}})
        definition = self.definition(formulation_id=formulation['id'])
        row = self.table(self.schema([self.fraction('filler', 'supplied_fraction', 'filler')]), [definition])['result']['rows'][0]
        self.assertAlmostEqual(row['values'][0], 1/6)

    def test_source_timing_and_semantic_basis_mismatch_are_visible_missing_values(self):
        q = {'value': 320, 'unit': 'K', 'quantity_kind': 'absolute_temperature',
             'semantic_basis': 'realized_temperature', 'availability': 'after_experiment'}
        definition = self.definition(input_quantities={'temperature': q})
        result = self.table(self.schema([self.feature()]), [definition])['result']
        self.assertEqual(result['rows'][0]['values'], [None])
        q['semantic_basis'] = 'setpoint'
        result = self.table(self.schema([self.feature()]), [self.definition(input_quantities={'temperature': q})])['result']
        self.assertIn('availability', result['rows'][0]['diagnostics'][0]['message'])

    def test_real_descriptor_shape_and_units_are_preserved(self):
        descriptor = self.descriptor()
        definition = self.definition(descriptor_ids=[descriptor['id']])
        schema = self.schema([
            {'name': 'fragment_mass', 'unit': 'Da', 'quantity_kind': 'generic', 'semantic_basis': 'repeat_fragment',
             'availability': 'before_experiment', 'transform': 'descriptor', 'backend': 'PolyMetriX', 'descriptor_name': 'repeat_fragment_exact_mass'},
            {'name': 'tpsa', 'unit': 'nm^2', 'quantity_kind': 'generic', 'semantic_basis': 'repeat_fragment',
             'availability': 'before_experiment', 'transform': 'descriptor', 'backend': 'PolyMetriX', 'descriptor_name': 'topological_polar_surface_area'},
            {'name': 'acceptors', 'unit': 'count', 'quantity_kind': 'generic', 'semantic_basis': 'repeat_fragment',
             'availability': 'before_experiment', 'transform': 'descriptor', 'backend': 'PolyMetriX', 'descriptor_name': 'h_bond_acceptors'},
        ])
        row = self.table(schema, [definition])['result']['rows'][0]
        self.assertAlmostEqual(row['values'][0], 28.0313)
        self.assertAlmostEqual(row['values'][1], .2)
        self.assertEqual(row['values'][2], 0)
        self.assertIn(descriptor['id'], row['feature_details']['fragment_mass']['source_ids'])
        self.assertEqual(row['feature_details']['fragment_mass']['backend_revision'], '0.2.0')

    @unittest.skipUnless((Path(__file__).resolve().parents[1]/'.workers/scientific/bin/python').is_file(), 'Optional scientific worker not installed')
    def test_installed_polymetrix_output_flows_through_material_transformer(self):
        from polyforge.adapters import Adapters
        from polyforge.artifacts import ArtifactStore
        result = Adapters(self.ledger, ArtifactStore(self.ledger)).operate('describe_polymer', {'psmiles': '*CC*', 'material_id': self.material['id']})
        definition = self.definition(descriptor_ids=[result['record']['id']])
        schema = self.schema([{'name': 'donors', 'unit': 'count', 'quantity_kind': 'generic', 'semantic_basis': 'repeat_fragment', 'availability': 'before_experiment', 'transform': 'descriptor', 'backend': 'PolyMetriX', 'descriptor_name': 'h_bond_donors'}])
        row = self.table(schema, [definition])['result']['rows'][0]
        self.assertEqual(row['values'], [0])
        self.assertIn(result['record']['id'], row['feature_details']['donors']['source_ids'])
        self.assertEqual(row['feature_details']['donors']['backend_revision'], '0.2.0')

    def test_descriptor_ambiguity_needs_explicit_source_selector(self):
        a, b = self.descriptor(28), self.descriptor(30)
        definition = self.definition(descriptor_ids=[a['id'], b['id']])
        feature = {'name': 'mass', 'unit': 'Da', 'quantity_kind': 'generic', 'semantic_basis': 'repeat_fragment',
                   'availability': 'before_experiment', 'transform': 'descriptor', 'backend': 'PolyMetriX', 'descriptor_name': 'repeat_fragment_exact_mass'}
        row = self.table(self.schema([feature]), [definition])['result']['rows'][0]
        self.assertEqual(row['values'], [None])
        feature['record_id'] = b['id']
        self.assertEqual(self.table(self.schema([feature]), [definition])['result']['rows'][0]['values'], [30])

    def test_molecular_quantities_require_exact_material_and_have_molar_mass_units(self):
        computed = self.ledger.append('molecular_analysis', {'backend': 'COSMolKit', 'nature': 'prediction',
            'input_snapshot': {'material_id': self.material['id']}, 'molecular_weight': {'value': 46.069, 'unit': 'g/mol'}}, [self.material['id']])
        definition = self.definition(computed_ids=[computed['id']])
        feature = {'name': 'molar_mass', 'unit': 'kg/mol', 'quantity_kind': 'generic', 'semantic_basis': 'molecular_graph',
                   'availability': 'before_experiment', 'transform': 'computed_quantity', 'backend': 'COSMolKit', 'path': ['molecular_weight']}
        row = self.table(self.schema([feature]), [definition])['result']['rows'][0]
        self.assertAlmostEqual(row['values'][0], .046069)
        bad = self.ledger.append('molecular_analysis', {'input_snapshot': {'material_id': self.other_material['id']}})
        with self.assertRaisesRegex(ValueError, 'exact definition material'):
            self.definition(computed_ids=[bad['id']])

    def physics(self):
        q = lambda value, unit: {'value': value, 'unit': unit}
        physics = Physics(self.ledger)
        card = physics.record('physics_model', {'name': 'Analytical Cross baseline', 'model_type': 'cross_wlf',
            'parameters': {'D1': q(1000, 'Pa*s'), 'A1': q(0, '1'), 'A2': q(50, 'K'), 'Tref': q(400, 'K'), 'tau_star': q(1000, 'Pa'), 'n': q(1, '1')},
            'domain': {'temperature': {'min': q(400, 'K'), 'max': q(450, 'K')}, 'shear_rate': {'min': q(1, '1/s'), 'max': q(10, '1/s')}},
            'source_ids': [self.source['id']], 'assumptions': ['Analytical demonstration; no material calibration'], 'nature': 'prediction'})
        return physics.operate('evaluate_viscosity', {'model_id': card['id'], 'temperature': q(400, 'K'), 'shear_rate': q(5, '1/s')})['record']

    def test_actual_physics_result_needs_declared_material_binding(self):
        computed = self.physics()
        with self.assertRaisesRegex(ValueError, 'computed binding'):
            self.definition(computed_ids=[computed['id']])
        binding = {computed['id']: {'material_id': self.material['id'], 'rationale': 'Declared illustrative mapping; not calibrated'}}
        definition = self.definition(computed_ids=[computed['id']], computed_bindings=binding)
        feature = {'name': 'viscosity', 'unit': 'Pa*s', 'quantity_kind': 'generic', 'semantic_basis': 'model_state',
                   'availability': 'before_experiment', 'transform': 'computed_quantity', 'model_type': 'cross_wlf', 'path': ['viscosity']}
        row = self.table(self.schema([feature]), [definition])['result']['rows'][0]
        self.assertEqual(row['values'], [500])
        self.assertEqual(row['feature_details']['viscosity']['binding_validation'], 'declared_only_not_scientific_applicability')

    def test_ln_encoding_is_a_dimensionless_reference_ratio(self):
        quantity = {'value': 1000, 'unit': 'kPa', 'quantity_kind': 'generic',
                    'semantic_basis': 'setpoint', 'availability': 'before_experiment', 'uncertainty': 20}
        definition = self.definition(input_quantities={'pressure': quantity})
        feature = self.feature('pressure', key='pressure', unit='MPa', quantity_kind='generic', encoding='ln', reference={'value': 100, 'unit': 'kPa'})
        row = self.table(self.schema([feature]), [definition])['result']['rows'][0]
        self.assertAlmostEqual(row['values'][0], math.log(10))
        self.assertEqual(row['feature_details']['pressure']['encoded_unit'], '1')
        self.assertAlmostEqual(row['feature_details']['pressure']['uncertainty'], .02)
        self.assertFalse(row['feature_details']['pressure']['uncertainty_propagated'])
        definition = self.definition(input_quantities={'pressure': dict(quantity, value=0)})
        self.assertEqual(self.table(self.schema([feature]), [definition])['result']['rows'][0]['values'], [None])

    def test_ln_reference_requires_positive_known_units_and_kelvin_for_absolute_temperature(self):
        for reference in ({'value': 0, 'unit': 'K'}, {'value': 1, 'unit': 'unknown'}):
            with self.assertRaises(ValueError):
                self.schema([self.feature(encoding='ln', reference=reference)])
        with self.assertRaisesRegex(ValueError, 'kelvin'):
            self.schema([self.feature(unit='C', encoding='ln', reference={'value': 1, 'unit': 'C'})])
        definition = self.definition(input_quantities={'temperature': {'value': 0, 'unit': 'C', 'quantity_kind': 'absolute_temperature', 'semantic_basis': 'setpoint', 'availability': 'before_experiment'}})
        feature = self.feature(encoding='ln', reference={'value': 273.15, 'unit': 'K'})
        self.assertAlmostEqual(self.table(self.schema([feature]), [definition])['result']['rows'][0]['values'][0], 0)

    def test_rights_checked_through_ancestors_even_if_raw_child_omits_metadata(self):
        restricted = self.ledger.append('source', {'permitted_uses': ['training_only']})
        material = self.ledger.append('material', {'name': 'Restricted material', 'family': 'thermoplastic'}, [restricted['id']])
        definition = self.transformer.record('material_definition', {'name': 'Restricted definition', 'material_id': material['id']})
        schema = self.schema([self.fraction('base', 'supplied_fraction', 'base')])
        before = len(self.ledger.list())
        with self.assertRaisesRegex(ValueError, 'does not permit'):
            self.table(schema, [definition])
        self.assertEqual(len(self.ledger.list()), before)
        self.assertEqual(require_use(self.ledger, [definition['id']], 'training_only')[0]['id'], definition['id'])
        empty = self.ledger.append('source', {'permitted_uses': []})
        with self.assertRaises(ValueError):
            require_use(self.ledger, [empty['id']])

    def test_ancestral_synthetic_nature_is_not_promoted_by_child_labels(self):
        source = self.ledger.append('source', {'nature': 'synthetic', 'permitted_uses': ['research']})
        material = self.ledger.append('material', {'name': 'Synthetic ancestry', 'family': 'thermoplastic', 'nature': 'physical'}, [source['id']])
        definition = self.transformer.record('material_definition', {'name': 'Definition', 'material_id': material['id']})
        schema = self.schema([self.fraction('base', 'supplied_fraction', 'base')])
        self.assertEqual(definition['payload']['nature'], 'synthetic')
        self.assertEqual(derived_nature(self.ledger, [definition['id']]), 'synthetic')
        self.assertEqual(self.table(schema, [definition])['result']['nature'], 'synthetic')
        with self.assertRaises(ValueError):
            derived_nature(self.ledger, [material['id']], default='physical')

    def test_registered_definitions_keep_family_grade_and_descriptor_consistent(self):
        with self.assertRaisesRegex(ValueError, 'grade and material'):
            self.definition(grade_id=self.other_grade['id'])
        with self.assertRaisesRegex(ValueError, 'exact definition material'):
            self.definition(descriptor_ids=[self.descriptor(material=self.other_material)['id']])
        with self.assertRaises(ValueError):
            self.transformer.record('material_feature_table', {'name': 'Forged output'})

    def test_schema_rejects_unsupported_units_bad_bases_timing_duplicates_and_expressions(self):
        invalid = [self.feature(unit='invented_unit'), self.feature(availability='later'),
                   self.feature(transform='eval', expression='1+1'),
                   self.fraction('wrong', 'supplied_fraction', 'base') | {'semantic_basis': 'active_polymer'},
                   {'name': 'bad_path', 'unit': 'g/mol', 'quantity_kind': 'generic', 'semantic_basis': 'graph',
                    'availability': 'before_experiment', 'transform': 'computed_quantity', 'backend': 'COSMolKit', 'path': ['__class__']}]
        for feature in invalid:
            with self.subTest(feature=feature), self.assertRaises(ValueError):
                self.schema([feature])
        with self.assertRaisesRegex(ValueError, 'distinct'):
            self.schema([self.feature(), self.feature()])
        with self.assertRaises(ValueError):
            self.schema([self.feature(quantity_kind='generic')])

    def test_no_arbitrary_quantity_or_computed_fields(self):
        with self.assertRaises(ValueError):
            self.definition(input_quantities={'bad': {'value': 1, 'unit': 'g', 'quantity_kind': 'generic', 'semantic_basis': 'mass', 'availability': 'before_experiment', 'expression': '2+2'}})
        feature = self.feature()
        with self.assertRaises(ValueError):
            self.schema([feature | {'encoding': 'identity', 'reference': {'value': 1, 'unit': 'K'}}])
        with self.assertRaises(ValueError):
            self.definition(input_quantities={'temperature': {'value': float('nan'), 'unit': 'K', 'quantity_kind': 'absolute_temperature', 'semantic_basis': 'setpoint', 'availability': 'before_experiment'}})

    def test_duplicate_definition_rows_and_over_budget_are_rejected(self):
        definition = self.definition()
        schema = self.schema([self.feature()])
        for ids in ([definition['id'], definition['id']], []):
            with self.assertRaises(ValueError):
                self.transformer.operate('transform_materials', {'schema_id': schema['id'], 'definition_ids': ids})

    def test_restart_inputs_unchanged_and_table_contains_source_genealogy(self):
        definition = self.definition()
        schema = self.schema([self.fraction('base', 'supplied_fraction', 'base')])
        snapshots = deepcopy([self.ledger.get(key) for key in [definition['id'], schema['id']]])
        result = MaterialTransformer(Ledger(self.ledger.path)).operate('transform_materials', {'schema_id': schema['id'], 'definition_ids': [definition['id']]})
        self.assertEqual([self.ledger.get(key) for key in [definition['id'], schema['id']]], snapshots)
        ancestry = {r['id'] for r in self.ledger.package(result['record']['id'])['records']}
        self.assertTrue({self.source['id'], self.material['id'], self.formulation['id'], definition['id'], schema['id']} <= ancestry)
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_log_ratio_avoids_overflow_and_accepts_positive_kelvin_reference_in_celsius(self):
        definition = self.definition(input_quantities={'mass': {'value': 1e200, 'unit': 'g', 'quantity_kind': 'generic', 'semantic_basis': 'setpoint', 'availability': 'before_experiment'}})
        feature = self.feature('mass', key='mass', unit='g', quantity_kind='generic', encoding='ln', reference={'value': 1e-200, 'unit': 'g'})
        value = self.table(self.schema([feature]), [definition])['result']['rows'][0]['values'][0]
        self.assertAlmostEqual(value, 400 * math.log(10))
        definition = self.definition(input_quantities={'temperature': {'value': -20, 'unit': 'C', 'quantity_kind': 'absolute_temperature', 'semantic_basis': 'setpoint', 'availability': 'before_experiment'}})
        feature = self.feature(encoding='ln', reference={'value': -20, 'unit': 'C'})
        self.assertAlmostEqual(self.table(self.schema([feature]), [definition])['result']['rows'][0]['values'][0], 0)

    def test_raw_definition_cannot_hide_declared_reference_restrictions(self):
        source = self.ledger.append('source', {'permitted_uses': ['other_use']})
        definition = self.ledger.append('material_definition', {'name': 'Raw definition', 'material_id': self.material['id'], 'family': 'thermoplastic', 'source_ids': [source['id']]})
        with self.assertRaisesRegex(ValueError, 'does not permit'):
            self.table(self.schema([self.feature()]), [definition])

    def test_raw_feature_schema_cannot_override_generated_encoding_units(self):
        schema = self.schema([self.feature()])
        altered = deepcopy(schema['payload']);altered['features'][0]['encoded_unit'] = '1'
        invalid = self.ledger.append('feature_schema', altered, schema['parents'])
        with self.assertRaisesRegex(ValueError, 'normalized feature contract'):
            self.table(invalid, [self.definition()])

    def test_extra_units_do_not_equate_atomic_mass_with_molar_mass(self):
        self.assertEqual(convert_feature_quantity(1000, 'g/mol', 'kg/mol'), 1)
        self.assertAlmostEqual(convert_feature_quantity(100, 'angstrom^2', 'nm^2'), 1)
        self.assertAlmostEqual(convert_feature_quantity(1, 'cm3/g', 'm3/kg'), .001)
        with self.assertRaises(ValueError):
            convert_feature_quantity(28, 'Da', 'g/mol')


if __name__ == '__main__':
    unittest.main()
