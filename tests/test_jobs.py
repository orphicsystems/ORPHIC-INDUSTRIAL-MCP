import tempfile
import threading
import time
import unittest
from pathlib import Path

from polyforge.jobs import JobManager, TERMINAL
from polyforge.ledger import Ledger
from polyforge.service import Service


def wait_for(manager, key):
    deadline = time.monotonic()+10
    while time.monotonic()<deadline:
        job=manager.get(key)
        if job['status'] in TERMINAL:
            return job
        time.sleep(.01)
    raise AssertionError('Operation did not finish')


class JobsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.service=Service(Path(self.temp.name)/'ledger.sqlite3')
        self.manager=JobManager(self.service, workers=1)

    def tearDown(self):
        self.manager.close()
        self.temp.cleanup()

    def test_scientific_operation_retains_job_result_and_outcome_lineage(self):
        job=self.manager.submit('simulate_cure', {'temperature_c':150, 'duration_s':600})
        outcome=wait_for(self.manager,job['id'])
        self.assertEqual(outcome['status'],'succeeded')
        result=self.service.ledger.get(outcome['result_record_id'])
        self.assertEqual(result['payload']['nature'],'synthetic')
        package=self.service.ledger.package(outcome['latest_event_id'])
        self.assertTrue({job['id'],result['id']}.issubset({r['id'] for r in package['records']}))

    def test_bad_input_is_retained_as_failed_attempt(self):
        job=self.manager.submit('simulate_cure', {'temperature_c':-500})
        failed=wait_for(self.manager,job['id'])
        self.assertEqual(failed['status'],'failed')
        self.assertIn('temperature_c',failed['error'])
        retry=self.manager.retry(job['id'])
        self.assertNotEqual(retry['id'],job['id'])
        self.assertEqual(retry['retry_of'],job['id'])
        self.assertEqual(wait_for(self.manager,retry['id'])['status'],'failed')

    def test_unknown_operation_and_nonfinite_input_do_not_append(self):
        for operation, data in [('set_machine_pressure',{}),('simulate_cure',{'x':float('nan')})]:
            with self.assertRaises(ValueError):
                self.manager.submit(operation,data)
        self.assertEqual(self.service.ledger.list(),[])

    def test_idempotency_reuses_same_request_and_rejects_changed_payload(self):
        job=self.manager.submit('simulate_cure',{}, request_key='one')
        self.assertEqual(self.manager.submit('simulate_cure',{},request_key='one')['id'],job['id'])
        with self.assertRaises(ValueError):
            self.manager.submit('simulate_cure',{'temperature_c':140}, request_key='one')

    def test_pure_validator_job_has_retained_result(self):
        job=self.manager.submit('validate_formulation',{'basis':'mass_as_supplied','ingredients':[{'id':'a','amount':100}]})
        outcome=wait_for(self.manager,job['id'])
        self.assertEqual(outcome['status'],'succeeded')
        self.assertEqual(self.service.ledger.get(outcome['result_record_id'])['payload']['result']['status'],'valid')

    def test_restart_marks_unfinished_job_interrupted_without_reexecution(self):
        self.manager.close()
        # Simulate a process dying after the request was retained, without an orderly close.
        root=self.service.ledger.append('job',{'operation':'simulate_cure','input':{}})
        recovered=JobManager(self.service)
        try:
            self.assertEqual(recovered.get(root['id'])['status'],'interrupted')
            self.assertEqual(self.service.ledger.list('simulation'),[])
        finally:
            recovered.close()


class ControlledService:
    """A real worker boundary with controllable completion for scheduling tests."""
    def __init__(self,path):
        self.ledger=Ledger(path)
        self.started=threading.Event()
        self.release=threading.Event()

    def operate(self,operation,data):
        self.started.set()
        if not self.release.wait(timeout=5):
            raise ValueError('Test operation was not released')
        record=self.ledger.append('simulation',{'nature':'synthetic','value':data.get('value',1)})
        return {'result':record['payload'],'record':record}


class CancellationTests(unittest.TestCase):
    def test_cancel_queue_and_active_result_without_false_termination(self):
        with tempfile.TemporaryDirectory() as temp:
            service=ControlledService(Path(temp)/'ledger.sqlite3')
            manager=JobManager(service,workers=1,capacity=2)
            try:
                active=manager.submit('simulate_cure',{})
                self.assertTrue(service.started.wait(2))
                queued=manager.submit('simulate_cure',{'value':2})
                with self.assertRaises(ValueError):
                    manager.submit('simulate_cure',{'value':3})
                self.assertEqual(manager.cancel(queued['id'])['status'],'cancelled')
                cancellation=manager.cancel(active['id'])
                self.assertEqual(cancellation['status'],'running')
                self.assertTrue(cancellation['cancellation_requested'])
                service.release.set()
                result=wait_for(manager,active['id'])
                self.assertEqual(result['status'],'cancelled')
                self.assertTrue(result['computation_finished'])
                self.assertTrue(result['result_record_id'])
                self.assertEqual(len(service.ledger.list('simulation')),1)
            finally:
                service.release.set()
                manager.close()

class LeaseTests(unittest.TestCase):
    def test_second_backend_cannot_interrupt_active_owner_and_can_recover_after_close(self):
        with tempfile.TemporaryDirectory() as temp:
            service=Service(Path(temp)/'ledger.sqlite3')
            first=JobManager(service)
            try:
                root=service.ledger.append('job',{'operation':'simulate_cure','input':{}})
                with self.assertRaisesRegex(ValueError,'owns'):
                    JobManager(service)
                self.assertEqual(first.get(root['id'])['status'],'queued')
            finally:
                first.close()
            recovered=JobManager(service)
            try:
                self.assertEqual(recovered.get(root['id'])['status'],'cancelled')
            finally:
                recovered.close()
