"""Scientific JSON input must not gain exactness through numeric underflow."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from polyforge.json_input import loads_finite_json


class ScientificJsonTests(unittest.TestCase):
    def test_nonzero_underflow_overflow_and_nonfinite_are_refused(self):
        for token in ['1e-400', '-1e-400', '0.0001e-400', '1e400', '-1e400', 'NaN', 'Infinity', '-Infinity']:
            with self.subTest(token=token), self.assertRaises(ValueError):
                loads_finite_json('{"value":' + token + '}')

    def test_true_zero_and_representable_small_numbers_preserve_existing_types(self):
        data = loads_finite_json('[0e-400,-0e-400,5e-324,0.1,2,true,null]')
        self.assertEqual(data[:4], [0., -0., 5e-324, .1])
        self.assertIs(type(data[4]), int)
        self.assertIs(data[5], True)
        self.assertIsNone(data[6])

    def test_cli_rejects_nonzero_underflow_before_operation_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'input.json'
            path.write_text('{"analysis_id":"missing","extra":1e-400}')
            result = subprocess.run([sys.executable, '-m', 'polyforge', '--db', str(Path(directory) / 'cli.db'),
                                     'operate', 'verify_measurement_analysis', str(path)],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 2)
            self.assertIn('representable finite numeric domain', result.stderr)
            self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
