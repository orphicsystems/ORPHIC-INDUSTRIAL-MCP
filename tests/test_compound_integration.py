"""Compound identities stay visible through the shared program compiler."""
from pathlib import Path
import tempfile
import unittest

from polyforge.service import Service
from tests.compound_fixture import seed_compound_fixture
from polyforge.compound_demo import seed_compound_prediction


class CompoundProgramScopeTests(unittest.TestCase):
    def test_control_preparation_is_idempotent_and_compiles_without_measured_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            s = Service(Path(directory) / 'ledger.sqlite3')
            ids = seed_compound_prediction(s)
            before = len(s.ledger.list())
            again = seed_compound_prediction(s)
            self.assertFalse(again['created'])
            self.assertEqual(ids['program_id'], again['program_id'])
            self.assertEqual(len(s.ledger.list()), before)
            compilation = s.operate('compile_computational_program', {'program_id': ids['program_id']})['result']
            self.assertEqual(compilation['status'], 'ready', compilation['diagnostics'])
            program = s.ledger.get(ids['program_id'])['payload']
            self.assertEqual(len(program['stages']), 8)
            self.assertEqual(len(program['material_ids']), 4)
            self.assertEqual(s.ledger.list('compound_confirmation_assessment'), [])
            self.assertEqual(s.state()['physical_observations'], 0)

    def test_a_study_profile_list_cannot_hide_the_bulk_compound_material(self):
        with tempfile.TemporaryDirectory() as directory:
            s = Service(Path(directory) / 'ledger.sqlite3')
            ids = seed_compound_fixture(s)
            component_materials = [s.ledger.get(key)['payload']['material_id']
                                  for key in ids['component_grade_ids'].values()]
            def program(materials):
                return s.record('computational_program', {'name': 'Exact compound material scope control',
                    'objective': 'Retain bulk compound and ingredient identities independently.',
                    'material_ids': materials, 'source_ids': [ids['source_id']], 'stages': [{
                        'id': 'evidence', 'name': 'Import compound evidence', 'kind': 'operation',
                        'operation': 'import_compound_evidence',
                        'input': {'plan_id': ids['plan_id'], 'artifact_id': ids['artifact_id']}}]})
            omitted = program(component_materials)
            result = s.operate('compile_computational_program', {'program_id': omitted['id']})['result']
            self.assertEqual(result['status'], 'blocked')
            self.assertIn(ids['material_id'], str(result['diagnostics']))
            complete = program(component_materials + [ids['material_id']])
            result = s.operate('compile_computational_program', {'program_id': complete['id']})['result']
            self.assertEqual(result['status'], 'ready', result['diagnostics'])


if __name__ == '__main__':
    unittest.main()
