"""Original-byte retention chronology cannot be reset with a new wrapper."""
from pathlib import Path
import tempfile
import unittest

from polyforge.compound_validation import CompoundValidation
from polyforge.service import Service


class CompoundChronologyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = Service(Path(self.temp.name) / 'ledger.sqlite3')
        self.v = CompoundValidation(self.s)
        self.protocol = self.s.record('source', {'title': 'Synthetic protocol metadata',
            'origin': 'local', 'nature': 'synthetic', 'content': 'Protocol context, not outcomes.',
            'permitted_uses': ['research']})

    def tearDown(self):
        self.temp.cleanup()

    def artifact(self, raw, parents):
        return self.s.artifacts.put(raw, 'control.json', 'application/json', parents,
                                    {'nature': 'synthetic', 'permitted_uses': ['research']})

    def test_new_wrapper_does_not_make_an_old_measurement_ancestor_prospective(self):
        old = self.artifact(b'old outcome bytes', [self.protocol['id']])
        frozen = self.s.ledger.append('compound_confirmation_plan', {'status': 'metadata_boundary_control'})
        wrapper = self.artifact(b'new derived wrapper', [old['id']])
        with self.assertRaisesRegex(ValueError, 'predates|already retained'):
            self.v.measurement_source(wrapper['id'], frozen, 'research')

    def test_identical_old_bytes_cannot_be_reuploaded_without_their_parent(self):
        self.artifact(b'old outcome bytes', [self.protocol['id']])
        frozen = self.s.ledger.append('compound_confirmation_plan', {'status': 'metadata_boundary_control'})
        copied = self.artifact(b'old outcome bytes', [self.protocol['id']])
        with self.assertRaisesRegex(ValueError, 'already retained'):
            self.v.measurement_source(copied['id'], frozen, 'research')

    def test_new_original_bytes_can_keep_old_textual_protocol_context(self):
        frozen = self.s.ledger.append('compound_confirmation_plan', {'status': 'metadata_boundary_control'})
        original = self.artifact(b'new original outcome bytes', [self.protocol['id']])
        self.assertEqual(self.v.measurement_source(original['id'], frozen, 'research')['id'], original['id'])

    def test_corrupted_original_measurement_bytes_cannot_replay_from_metadata_alone(self):
        frozen = self.s.ledger.append('compound_confirmation_plan', {'status': 'metadata_boundary_control'})
        original = self.artifact(b'new original outcome bytes', [self.protocol['id']])
        sha = original['payload']['sha256']
        path = self.s.artifacts.root / sha[:2] / sha
        path.chmod(0o600)
        path.write_bytes(b'changed original outcome bytes')
        with self.assertRaisesRegex(ValueError, 'hash|identity|size|digest'):
            self.v.measurement_source(original['id'], frozen, 'research')


if __name__ == '__main__':
    unittest.main()
