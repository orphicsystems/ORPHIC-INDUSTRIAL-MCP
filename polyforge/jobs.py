"""Durable operation attempts with bounded local workers and immutable outcomes.

Workers execute registered research operations only. No machine-control backend is
registered. Cancellation never claims to terminate a thread already computing.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import threading
import os

from .ledger import canonical

OPERATIONS = frozenset({
    'validate_formulation', 'compile_campaign', 'simulate_cure',
    'propose_experiments', 'analyze_cycles', 'fit_process_model',
    'recommend_adjustment',
})
TERMINAL = frozenset({'succeeded', 'failed', 'cancelled', 'interrupted'})


def input_record_ids(operation,inputs):
    """Top-level ledger references, excluding explicit operation-local IDs."""
    local = {
        'evaluate_supply_scenario': {'destination_node_id'},
        'import_material_representation': {'row_ids'},
        'retain_edge_packet': {'message_id'},
        'compile_discovery_brief': {'selected_candidate_ids'},
        'freeze_compound_confirmation': {'target_ids'},
    }.get(operation, set())
    references=[]
    for key,value in inputs.items():
        if key in local:continue
        if key.endswith('_id') and isinstance(value,str):references.append(value)
        elif key.endswith('_ids') and isinstance(value,list):references.extend(value)
    return references


class JobManager:
    def __init__(self, service, workers=2, capacity=32):
        if isinstance(workers,bool) or not isinstance(workers,int) or not 1<=workers<=8 or isinstance(capacity,bool) or not isinstance(capacity,int) or not 1<=capacity<=1024:
            raise ValueError('Worker count and capacity must be bounded positive integers')
        self.service = service
        self.ledger = service.ledger
        self.capacity = capacity
        self.lock = threading.RLock()
        self.closed = False
        self.futures = {}
        self._lease = open(str(self.ledger.path) + '.worker.lock', 'a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self._lease.seek(0)
                if not self._lease.read(1):
                    self._lease.write(b'0'); self._lease.flush()
                self._lease.seek(0)
                msvcrt.locking(self._lease.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._lease.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self._lease.close()
            raise ValueError('Another backend owns this ledger worker lease') from exc
        try:
            # Threads and authentication do not survive task/server restarts. Do not
            # silently re-execute a previously accepted scientific operation.
            for job in self.list():
                if job['status'] not in TERMINAL:
                    self._event(job['id'], 'interrupted', error='Worker process restarted; submit a new attempt')
            self.executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='polyforge-worker')
        except Exception:
            self._lease.close()
            raise

    def list(self):
        roots = {r['id']:dict(r['payload'], id=r['id'], created_at=r['created_at'],
                              status='queued', latest_event_id=None)
                 for r in self.ledger.list('job')}
        for event in self.ledger.list('job_event'):
            key = event['payload']['job_id']
            if key in roots:
                roots[key].update(event['payload'], latest_event_id=event['id'],
                                  updated_at=event['created_at'])
        return list(roots.values())

    def get(self, job_id):
        for job in self.list():
            if job['id'] == job_id:
                return job
        raise ValueError(f'Unknown job: {job_id}')

    def _event(self, job_id, status, **fields):
        job = self.get(job_id)
        parents = [job_id]
        if job['latest_event_id']:
            parents.append(job['latest_event_id'])
        if fields.get('result_record_id'):
            parents.append(fields['result_record_id'])
        self.ledger.append('job_event', dict(job_id=job_id, status=status, **fields), parents)
        return self.get(job_id)

    def submit(self, operation, inputs, request_key=None, retry_of=None):
        if operation not in (self.service.operation_names() if hasattr(self.service,'operation_names') else OPERATIONS):
            raise ValueError('Operation is not registered for background execution')
        if not isinstance(inputs, dict):
            raise ValueError('Job input must be an object')
        canonical(inputs)
        if request_key is not None and (not isinstance(request_key, str) or not request_key.strip()):
            raise ValueError('request_key must be nonempty text')
        with self.lock:
            if self.closed:
                raise ValueError('Worker manager is closed')
            if request_key:
                for job in self.list():
                    if job.get('request_key') == request_key:
                        if job['operation'] != operation or job['input'] != inputs:
                            raise ValueError('request_key already names a different operation/input')
                        return job
            if sum(j['status'] not in TERMINAL for j in self.list()) >= self.capacity:
                raise ValueError('Worker queue is full')
            parents = []
            for record_id in input_record_ids(operation,inputs):
                self.ledger.get(record_id)
                parents.append(record_id)
            if retry_of:
                prior = self.get(retry_of)
                if prior['status'] not in TERMINAL:
                    raise ValueError('Retry requires a terminal attempt')
                parents.append(retry_of)
            root = self.ledger.append('job', {
                'operation':operation, 'input':deepcopy(inputs),
                'request_key':request_key, 'retry_of':retry_of,
                'runner_revision':'polyforge.local-worker/0.2',
                'machine_write_enabled':False,
            }, list(dict.fromkeys(parents)))
            job_id = root['id']
            self._event(job_id, 'queued')
            self.futures[job_id] = self.executor.submit(self._run, job_id)
            return self.get(job_id)

    def _run(self, job_id):
        with self.lock:
            job = self.get(job_id)
            if job['status'] in TERMINAL:
                return
            self._event(job_id, 'running')
        try:
            response = self.service.operate(job['operation'], job['input'])
            result_record = response.get('record')
            if result_record is None:
                # Pure validators need a retained outcome when run as a job.
                result_record = self.ledger.append('operation_result', {
                    'operation':job['operation'], 'result':response['result'],
                }, [job_id])
            with self.lock:
                current = self.get(job_id)
                if current['status'] in TERMINAL:
                    return
                cancelled = current.get('cancellation_requested', False)
                self._event(job_id, 'cancelled' if cancelled else 'succeeded',
                            result_record_id=result_record['id'],
                            cancellation_requested=cancelled,
                            computation_finished=True)
        except Exception as exc:
            with self.lock:
                current = self.get(job_id)
                if current['status'] not in TERMINAL:
                    self._event(job_id, 'failed', error=str(exc),
                                error_type=type(exc).__name__, computation_finished=True,
                                **({'result_record_id':getattr(exc,'result_record_id',None) or getattr(exc,'record_id',None)} if (getattr(exc,'result_record_id',None) or getattr(exc,'record_id',None)) else {}))

    def cancel(self, job_id):
        with self.lock:
            job = self.get(job_id)
            if job['status'] in TERMINAL:
                return job
            if job['status'] == 'queued':
                future = self.futures.get(job_id)
                if future:
                    future.cancel()
                return self._event(job_id, 'cancelled', cancellation_requested=True,
                                   computation_started=False)
            return self._event(job_id, 'running', cancellation_requested=True,
                               message='Waiting for the active computation; its result will be retained')

    def retry(self, job_id):
        with self.lock:
            job = self.get(job_id)
            return self.submit(job['operation'], job['input'], retry_of=job_id)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            for job in self.list():
                if job['status'] not in TERMINAL:
                    self.cancel(job['id'])
        try:
            self.executor.shutdown(wait=True)
        finally:
            self._lease.close()
