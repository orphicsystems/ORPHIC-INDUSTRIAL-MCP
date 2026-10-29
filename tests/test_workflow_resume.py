"""Durable workflow continuation preserves successful work and exact inputs."""
from copy import deepcopy
from pathlib import Path
import tempfile
import time
import unittest

from polyforge.jobs import JobManager, TERMINAL
from polyforge.ledger import canonical
from polyforge.service import Service
from polyforge.workflows import Workflows


class RecoverableService(Service):
    unavailable = True

    def operate(self, operation, data):
        if operation == 'simulate_cure' and data.get('temperature_c') == 175 and self.unavailable:
            raise ValueError('Selected worker is temporarily unavailable')
        return super().operate(operation, data)


class WorkflowContinuationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.service = RecoverableService(Path(self.directory.name) / 'ledger.sqlite3')
        self.jobs = JobManager(self.service)
        self.workflows = Workflows(self.service, self.jobs)
        self.plan = self.workflows.compile({'name': 'Restartable research control', 'nodes': [
            {'id': 'first', 'operation': 'simulate_cure', 'input': {}},
            {'id': 'second', 'operation': 'simulate_cure', 'input': {'temperature_c': 175}, 'depends_on': ['first']},
            {'id': 'last', 'operation': 'simulate_cure', 'depends_on': ['second'],
             'bindings': {'temperature_c': {'node': 'second', 'path': ['result', 'inputs', 'temperature_c']}}},
        ]})

    def tearDown(self):
        self.workflows.close()
        self.jobs.close()
        self.directory.cleanup()

    def wait(self, run):
        deadline = time.monotonic() + 15
        while run['status'] not in TERMINAL:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.01)
            run = self.workflows.get(run['id'])
        return run

    def failed_run(self):
        run = self.wait(self.workflows.submit(self.plan['id']))
        self.assertEqual(run['status'], 'failed')
        self.assertEqual(run['nodes']['first']['status'], 'succeeded')
        return run

    def test_resume_after_restart_reuses_success_and_runs_only_remaining_nodes(self):
        failed = self.failed_run()
        checkpoint = self.workflows.checkpoint(failed['id'])
        original = deepcopy(self.service.ledger.get(failed['nodes']['first']['result_record_id']))
        self.workflows.close()
        self.jobs.close()
        self.service.unavailable = False
        self.jobs = JobManager(self.service)
        self.workflows = Workflows(self.service, self.jobs)
        resumed = self.wait(self.workflows.resume(checkpoint['id'], 'resume-once'))
        self.assertEqual(resumed['status'], 'succeeded', resumed)
        self.assertEqual(resumed['nodes']['first']['result_record_id'], original['id'])
        self.assertEqual(self.service.ledger.get(original['id']), original)
        self.assertEqual(len(self.service.ledger.list('simulation')), 3)
        self.assertEqual(len(self.service.ledger.list('job')), 4)
        before = self.service.ledger.list()
        self.assertEqual(self.workflows.resume(checkpoint['id'], 'resume-once')['id'], resumed['id'])
        self.assertEqual(self.service.ledger.list(), before)
        package = self.service.ledger.package(resumed['latest_event_id'])
        self.assertIn(checkpoint['id'], {r['id'] for r in package['records']})
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_corrupted_completed_source_cannot_be_reused(self):
        failed = self.failed_run()
        checkpoint = self.workflows.checkpoint(failed['id'])
        result = self.service.ledger.get(failed['nodes']['first']['result_record_id'])
        with self.service.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                (canonical(dict(result['payload'], forged=True)), result['id']))
        before = self.service.ledger.list()
        with self.assertRaisesRegex(ValueError, 'hash|integrity'):
            self.workflows.resume(checkpoint['id'])
        self.assertEqual(before, self.service.ledger.list())

    def test_inherited_source_rights_preserve_the_existing_compiler_seal(self):
        source = self.service.record('source', {'title': 'Synthetic rights control', 'origin': 'local',
            'nature': 'synthetic', 'content': 'Explicit inherited research rights.', 'permitted_uses': ['research']})
        plan = self.workflows.compile_plan(self.service, {'name': 'Source-linked research plan',
            'nodes': [{'id': 'calculate', 'operation': 'simulate_cure', 'input': {}}]}, [source['id']])
        run = self.wait(self.workflows.submit(plan['id']))
        checkpoint = self.workflows.checkpoint(run['id'])
        resumed = self.wait(self.workflows.resume(checkpoint['id']))
        self.assertEqual(resumed['status'], 'succeeded')
        self.assertEqual(resumed['nodes']['calculate']['result_record_id'], run['nodes']['calculate']['result_record_id'])
        self.assertEqual(len(self.service.ledger.list('simulation')), 1)
        self.assertEqual(checkpoint['payload']['permitted_uses'], ['research'])

    def test_rehashed_checkpoint_cannot_skip_failed_nodes_or_change_inputs(self):
        failed = self.failed_run()
        checkpoint = self.workflows.checkpoint(failed['id'])
        for field, value in (('remaining_node_ids', []), ('plan_hash', '0' * 64)):
            with self.subTest(field=field):
                payload = dict(checkpoint['payload'], **{field: value})
                forged = self.service.ledger.append('workflow_checkpoint', payload, checkpoint['parents'])
                before = self.service.ledger.list()
                with self.assertRaises(ValueError):
                    self.workflows.resume(forged['id'])
                self.assertEqual(before, self.service.ledger.list())

    def test_request_key_cannot_switch_checkpoint_or_start_mode(self):
        failed = self.failed_run()
        first = self.workflows.checkpoint(failed['id'])
        second = self.workflows.checkpoint(failed['id'])
        self.service.unavailable = False
        resumed = self.wait(self.workflows.resume(first['id'], 'unique-resume'))
        self.assertEqual(resumed['status'], 'succeeded')
        with self.assertRaises(ValueError):
            self.workflows.resume(second['id'], 'unique-resume')
        with self.assertRaises(ValueError):
            self.workflows.submit(self.plan['id'], 'unique-resume')

    def test_projected_event_cannot_replace_the_original_exact_plan(self):
        self.service.unavailable = False
        run = self.wait(self.workflows.submit(self.plan['id']))
        other = self.workflows.compile({'name': 'A different exact plan', 'nodes':
                                       deepcopy(self.plan['payload']['nodes'])})
        self.service.ledger.append('workflow_event', {'run_id': run['id'], 'status': 'succeeded',
            'plan_id': other['id'], 'nodes': run['nodes']}, [run['id'], run['latest_event_id']])
        before = self.service.ledger.list()
        with self.assertRaisesRegex(ValueError, 'plan|identity'):
            self.workflows.checkpoint(run['id'])
        self.assertEqual(before, self.service.ledger.list())

    def test_inherited_checkpoint_must_bind_the_same_exact_plan(self):
        failed = self.failed_run()
        checkpoint = self.workflows.checkpoint(failed['id'])
        other = self.workflows.compile({'name': 'Same inputs, separate plan identity',
                                       'nodes': deepcopy(self.plan['payload']['nodes'])})
        forged = self.service.ledger.append('workflow_run', {'plan_id': other['id'],
            'resume_checkpoint_id': checkpoint['id'], 'resume_of': failed['id'], 'request_key': None,
            'machine_write_enabled': False}, [other['id'], checkpoint['id']])
        self.service.ledger.append('workflow_event', {'run_id': forged['id'], 'status': 'interrupted',
            'nodes': {'first': deepcopy(failed['nodes']['first'])}}, [forged['id']])
        before = self.service.ledger.list()
        with self.assertRaisesRegex(ValueError, 'plan'):
            self.workflows.checkpoint(forged['id'])
        self.assertEqual(before, self.service.ledger.list())

    def test_success_event_cannot_hide_an_unfinished_node(self):
        failed = self.failed_run()
        self.service.ledger.append('workflow_event', {'run_id': failed['id'], 'status': 'succeeded',
            'nodes': failed['nodes']}, [failed['id'], failed['latest_event_id']])
        with self.assertRaisesRegex(ValueError, 'succeeded|complete'):
            self.workflows.checkpoint(failed['id'])

    def test_detached_terminal_job_event_cannot_substitute_another_result(self):
        failed = self.failed_run()
        other = self.service.operate('simulate_cure', {'temperature_c': 200})['record']
        original = failed['nodes']['first']
        self.service.ledger.append('job_event', {'job_id': original['job_id'], 'status': 'succeeded',
            'result_record_id': other['id']}, [other['id']])
        nodes = deepcopy(failed['nodes'])
        nodes['first']['result_record_id'] = other['id']
        self.service.ledger.append('workflow_event', {'run_id': failed['id'], 'status': 'failed', 'nodes': nodes},
                                   [failed['id'], failed['latest_event_id'], other['id']])
        before = self.service.ledger.list()
        self.assertTrue(self.service.ledger.verify_chain()['valid'])
        with self.assertRaisesRegex(ValueError, 'exact successful operation/input'):
            self.workflows.checkpoint(failed['id'])
        self.assertEqual(before, self.service.ledger.list())


if __name__ == '__main__':
    unittest.main()
