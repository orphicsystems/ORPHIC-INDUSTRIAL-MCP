"""Independent dimensional tolerance, missing-context and original-row contracts."""
from copy import deepcopy
import unittest

from polyforge.tooling_metrology import assess_measurements, parse_measurements, validate_spec


HEADER = 'feature_id,value_mm,expanded_uncertainty_mm,temperature_K,method_revision,instrument_id,captured_at\n'


def spec(**changes):
    result = {'stage': 'moulded_part', 'reference_temperature_K': 293.15,
        'temperature_tolerance_K': 1., 'features': [
            {'feature_id': 'part_length_top_mm', 'lower_tolerance_mm': .125, 'upper_tolerance_mm': .25}]}
    result.update(changes)
    return result


def row(value='100', uncertainty='0.025', temperature='293.15', method='cmm/1',
        instrument='CMM-7', stamp='2026-10-28T12:00:00-04:00', feature='part_length_top_mm'):
    return ','.join([feature, value, uncertainty, temperature, method, instrument, stamp]) + '\n'


def assess(content=None, selected=None, nominals=None):
    selected = spec() if selected is None else selected
    measurements = parse_measurements(HEADER + (row() if content is None else content), selected)
    return assess_measurements(selected, measurements, {'part_length_top_mm': 100.} if nominals is None else nominals)


class ToolingMetrologyTests(unittest.TestCase):
    def test_complete_inclusive_uncertainty_interval_inside_asymmetric_bounds(self):
        result = assess(row(value='100.125', uncertainty='.125'))
        self.assertEqual(result['status'], 'within_declared_tolerance')
        measurement = result['measurements'][0]
        self.assertEqual(measurement['limits_mm'], [99.875, 100.25])
        self.assertEqual(measurement['uncertainty_interval_mm'], [100., 100.25])
        self.assertEqual(measurement['delta_mm'], .125)
        self.assertEqual(measurement['review_correction_mm'], -.125)
        self.assertFalse(result['physical_qualification_established'])
        self.assertFalse(result['machine_write_enabled'])
        self.assertFalse(result['feedback']['cad_revision_applied'])

    def test_exact_lower_boundary_with_zero_uncertainty_is_within(self):
        self.assertEqual(assess(row(value='99.875', uncertainty='0'))['status'], 'within_declared_tolerance')

    def test_decimal_boundary_does_not_acquire_binary_rounding_failure(self):
        selected = spec(features=[{'feature_id': 'part_length_top_mm', 'lower_tolerance_mm': .1, 'upper_tolerance_mm': .1}])
        self.assertEqual(assess(row(value='100.05', uncertainty='.05'), selected)['status'], 'within_declared_tolerance')

    def test_entire_interval_outside_is_failure(self):
        result = assess(row(value='100.5', uncertainty='.125'))
        self.assertEqual(result['status'], 'outside_declared_tolerance')
        self.assertEqual(result['measurements'][0]['status'], 'outside')
        self.assertTrue(result['measurements'][0]['point_outside_declared_tolerance'])

    def test_interval_crossing_boundary_is_indeterminate_even_if_point_inside(self):
        result = assess(row(value='100.2', uncertainty='.1'))
        self.assertEqual(result['status'], 'unresolved')
        self.assertEqual(result['measurements'][0]['status'], 'indeterminate')
        self.assertIn('uncertainty_interval_crosses_declared_limit', result['measurements'][0]['reasons'])

    def test_missing_uncertainty_does_not_pass_or_fabricate_failure(self):
        result = assess(row(value='101', uncertainty=''))
        self.assertEqual(result['status'], 'unresolved')
        self.assertTrue(result['measurements'][0]['point_outside_declared_tolerance'])
        self.assertIsNone(result['measurements'][0]['uncertainty_interval_mm'])

    def test_blank_values_and_context_are_retained_as_unknown(self):
        result = assess(row(value='', uncertainty='', temperature='', method='', instrument='', stamp=''))
        measurement = result['measurements'][0]
        self.assertEqual(result['status'], 'unresolved')
        self.assertIsNone(measurement['value_mm'])
        self.assertIsNone(measurement['delta_mm'])
        self.assertIsNone(measurement['review_correction_mm'])
        self.assertEqual(measurement['raw_values']['value_mm'], '')
        self.assertIn('unknown_instrument_id', measurement['reasons'])
        self.assertIn('unknown_captured_at', measurement['reasons'])

    def test_temperature_outside_declared_context_prevents_acceptance(self):
        result = assess(row(temperature='294.151'))
        self.assertEqual(result['status'], 'unresolved')
        self.assertIn('temperature_outside_declared_context', result['measurements'][0]['reasons'])
        self.assertIsNone(result['measurements'][0]['review_correction_mm'])
        self.assertEqual(assess(row(temperature='294.15'))['status'], 'within_declared_tolerance')

    def test_unknown_reference_temperature_or_tolerance_prevents_acceptance(self):
        for key in ['reference_temperature_K', 'temperature_tolerance_K']:
            with self.subTest(key=key):
                self.assertEqual(assess(selected=spec(**{key: None}))['status'], 'unresolved')

    def test_replicates_are_not_averaged_and_one_failure_dominates(self):
        result = assess(row() + row(value='101', uncertainty='.1'))
        self.assertEqual(result['status'], 'outside_declared_tolerance')
        self.assertEqual(len(result['measurements']), 2)
        self.assertEqual(result['features'][0]['row_numbers'], [2, 3])
        self.assertEqual(result['features'][0]['replicate_count'], 2)
        self.assertEqual(len(result['feedback']['deviations']), 2)

    def test_identical_replicate_rows_are_preserved_with_distinct_source_rows(self):
        result = assess(row() + row())
        self.assertEqual(result['status'], 'within_declared_tolerance')
        self.assertEqual([r['source_line_number'] for r in result['measurements']], [2, 3])
        self.assertEqual(result['features'][0]['replicate_count'], 2)

    def test_requested_missing_feature_is_explicit_and_outside_still_dominates(self):
        selected = spec(features=spec()['features'] + [
            {'feature_id': 'part_height_mm', 'lower_tolerance_mm': .1, 'upper_tolerance_mm': .1}])
        nominals = {'part_length_top_mm': 100., 'part_height_mm': 20.}
        result = assess(row(), selected, nominals)
        self.assertEqual(result['status'], 'unresolved')
        self.assertEqual(result['features'][1]['status'], 'missing')
        self.assertEqual(assess(row(value='101'), selected, nominals)['status'], 'outside_declared_tolerance')

    def test_exact_spec_and_feature_contracts_reject_unknown_or_duplicate_fields(self):
        examples = [dict(spec(), unit='inch'), dict(spec(), stage='cnc'), dict(spec(), stage=[]),
            spec(features=[]), spec(features=spec()['features'] * 2)]
        malformed = spec(); malformed['features'][0]['nominal_mm'] = 99.; examples.append(malformed)
        for selected in examples:
            with self.subTest(selected=selected), self.assertRaises(ValueError): validate_spec(selected)

    def test_invalid_numbers_bool_nonfinite_negative_huge_and_underflow_reject(self):
        for value in [True, float('nan'), float('inf'), -1, 10**1000]:
            selected = spec(); selected['features'][0]['lower_tolerance_mm'] = value
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ValueError): validate_spec(selected)
        for cell in ['nan', 'inf', '-1', '1e1000', '1e-1000', '=1+2', '10mm', '1_00']:
            with self.subTest(cell=cell), self.assertRaises(ValueError): assess(row(value=cell))

    def test_csv_headers_columns_unrequested_features_and_control_characters_reject(self):
        examples = [HEADER.replace('value_mm,', 'feature_id,' ) + row(),
            HEADER.replace('temperature_K,', '') + row(), HEADER + row().rstrip() + ',extra\n',
            HEADER + row(feature='unrequested'), HEADER + row(method='bad\x00method'), HEADER,
            HEADER + row() + '\n']
        for content in examples:
            with self.subTest(content=repr(content[:100])), self.assertRaises(ValueError):
                parse_measurements(content, spec())

    def test_invalid_utf8_size_and_row_budget_reject(self):
        for content in [b'\xff', b'x' * (1024*1024+1), HEADER + row()*257]:
            with self.subTest(size=len(content)), self.assertRaises(ValueError): parse_measurements(content, spec())
        self.assertEqual(len(parse_measurements(HEADER + row()*256, spec())), 256)

    def test_nonblank_timestamps_require_timezone_and_valid_iso_syntax(self):
        for stamp in ['2026-10-28T12:00:00', '2026-10-28', 'yesterday', '2026-02-30T12:00:00Z']:
            with self.subTest(stamp=stamp), self.assertRaises(ValueError): assess(row(stamp=stamp))
        self.assertEqual(assess(row(stamp='2026-10-28T16:00:00Z'))['measurements'][0]['captured_at'], '2026-10-28T16:00:00Z')

    def test_original_strings_are_preserved_but_numerics_normalized(self):
        content = (HEADER + row(value=' 1.0000e2 ', stamp='2026-10-28T12:00:00-04:00')).encode()
        rows = parse_measurements(content, spec())
        self.assertEqual(rows[0]['raw_values']['value_mm'], ' 1.0000e2 ')
        self.assertEqual(rows[0]['value_mm'], 100.)
        self.assertEqual(rows[0]['row_number'], 2)
        self.assertEqual(rows[0]['captured_at'], '2026-10-28T12:00:00-04:00')

    def test_assessment_rejects_modified_normalized_rows_and_missing_nominals(self):
        rows = parse_measurements(HEADER + row(), spec()); rows[0]['value_mm'] = 101.
        with self.assertRaises(ValueError): assess_measurements(spec(), rows, {'part_length_top_mm': 100.})
        with self.assertRaises(ValueError): assess(nominals={})
        with self.assertRaises(ValueError): assess(nominals={'part_length_top_mm': True})

    def test_overflowed_derived_limits_or_uncertainty_intervals_do_not_pass(self):
        selected = spec(features=[{'feature_id': 'part_length_top_mm', 'lower_tolerance_mm': 0., 'upper_tolerance_mm': 1e308}])
        with self.assertRaises(ValueError): assess(selected=selected, nominals={'part_length_top_mm': 1e308})
        with self.assertRaises(ValueError): assess(row(value='1e308', uncertainty='1e308'))

    def test_supplied_data_is_not_mutated_and_feedback_never_infers_shrinkage(self):
        selected = spec(); original = deepcopy(selected)
        rows = parse_measurements(HEADER + row(value='100.5', uncertainty='.1'), selected); original_rows = deepcopy(rows)
        result = assess_measurements(selected, rows, {'part_length_top_mm': 100.})
        self.assertEqual(selected, original); self.assertEqual(rows, original_rows)
        self.assertTrue(result['feedback']['review_only'])
        self.assertFalse(result['feedback']['shrinkage_inferred'])
        self.assertEqual(result['feedback']['deviations'][0]['review_correction_mm'], -.5)


if __name__ == '__main__': unittest.main()
