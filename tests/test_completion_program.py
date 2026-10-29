"""Connected material/temporal/transient controls use the actual program runtime."""
from pathlib import Path
import tempfile
import time
import unittest

from polyforge.completion_demo import seed_research_completion,seed_manufacturing_completion
from polyforge.server import make_server


class ResearchCompletionProgramTests(unittest.TestCase):
    def test_actual_manufacturing_program_retains_cad_cam_drafts_and_exact_internal_books(self):
        with tempfile.TemporaryDirectory() as directory:
            server = make_server(Path(directory) / 'ledger.sqlite3', port=0)
            try:
                service = server.service
                ids = seed_manufacturing_completion(service)
                self.assertFalse(seed_manufacturing_completion(service)['created'])
                compiled = service.operate('compile_computational_program', {'program_id': ids['program_id']})['result']
                self.assertEqual(compiled['status'], 'ready', compiled['diagnostics'])
                self.assertEqual(len(compiled['stages']), 14)
                run = server.workflows.submit(compiled['workflow_plan_id'])
                deadline = time.monotonic() + 180
                while run['status'] not in {'succeeded', 'failed', 'interrupted', 'cancelled'}:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.03)
                    run = server.workflows.get(run['id'])
                self.assertEqual(run['status'], 'succeeded', run)
                self.assertEqual(len(run['nodes']), 28)
                outputs = {stage['id']: service.ledger.get(run['nodes'][stage['output_node_id']]['result_record_id'])['payload']
                           for stage in compiled['stages']}
                self.assertFalse(outputs['mould']['tool_cutting_authorized'])
                self.assertFalse(outputs['plate_cam']['tool_cutting_authorized'])
                self.assertEqual(outputs['commercial_invoice']['totals']['total'], '22.71')
                self.assertTrue(outputs['commercial_balance']['balanced'])
                self.assertEqual(outputs['commercial_stock']['available_quantity'], '6')
                self.assertEqual(outputs['exchange_import']['status'], 'reported_unverified')
                self.assertEqual(outputs['exchange_verify']['status'], 'verified_computation')
                checkpoint = server.workflows.checkpoint(run['id'])
                resumed = server.workflows.resume(checkpoint['id'])
                deadline = time.monotonic() + 20
                while resumed['status'] not in {'succeeded', 'failed', 'interrupted', 'cancelled'}:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.03)
                    resumed = server.workflows.get(resumed['id'])
                self.assertEqual(resumed['status'], 'succeeded', resumed)
                self.assertEqual(service.state()['physical_observations'], 0)
                self.assertTrue(service.ledger.verify_chain()['valid'])
            finally:
                server.server_close()

    def test_actual_fourteen_stage_program_preserves_physical_gaps_and_continuation(self):
        with tempfile.TemporaryDirectory() as directory:
            server = make_server(Path(directory) / 'ledger.sqlite3', port=0)
            try:
                service = server.service
                ids = seed_research_completion(service)
                self.assertFalse(seed_research_completion(service)['created'])
                compiled = service.operate('compile_computational_program', {'program_id': ids['program_id']})['result']
                self.assertEqual(compiled['status'], 'ready', compiled['diagnostics'])
                self.assertEqual(len(compiled['stages']), 14)
                run = server.workflows.submit(compiled['workflow_plan_id'])
                deadline = time.monotonic() + 120
                while run['status'] not in {'succeeded', 'failed', 'interrupted', 'cancelled'}:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.03)
                    run = server.workflows.get(run['id'])
                self.assertEqual(run['status'], 'succeeded', run)
                self.assertEqual(len(run['nodes']), 28)
                outputs = {stage['id']: service.ledger.get(run['nodes'][stage['output_node_id']]['result_record_id'])['payload']
                           for stage in compiled['stages']}
                self.assertEqual(outputs['pilot']['status'], 'blocked_missing_inputs')
                self.assertEqual(outputs['filling']['status'], 'checkpointed')
                self.assertEqual(outputs['filling_resume']['status'], 'filled')
                self.assertEqual(outputs['filling_verify']['status'], 'verified_computation')
                self.assertFalse(outputs['inverse']['procurement_authorized'])
                self.assertEqual(service.state()['physical_observations'], 0)
                self.assertTrue(service.ledger.verify_chain()['valid'])
            finally:
                server.server_close()


if __name__ == '__main__':
    unittest.main()
