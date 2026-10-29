"""Verified completed-node snapshots for explicit workflow continuation."""
from copy import deepcopy

from .ledger import canonical, digest
from .materials import derived_nature, require_use

REVISION = 'polyforge.workflow_checkpoint/0.1'
FLAGS = {'machine_write_enabled': False, 'physical_execution_authorized': False,
         'production_authorized': False, 'procurement_authorized': False,
         'external_message_sent': False, 'physical_qualification_established': False}


def intact_record(ledger, key, kind=None):
    if not isinstance(key, str) or not key.strip() or len(key) > 300:
        raise ValueError('Checkpoint reference requires a bounded record ID')
    record = ledger.get(key)
    if digest({k: v for k, v in record.items() if k not in {'sequence', 'hash'}}) != record['hash']:
        raise ValueError('Checkpoint source record hash differs from its content')
    if kind is not None and record['kind'] != kind:
        raise ValueError('Checkpoint reference requires ' + kind)
    return record


def ancestry(ledger, roots):
    pending, records = list(dict.fromkeys(roots)), {}
    while pending:
        key = pending.pop(0)
        if key in records:
            continue
        if len(records) >= 8192:
            raise ValueError('Checkpoint ancestry exceeds the 8192-record budget')
        record = intact_record(ledger, key)
        records[key] = record
        pending.extend(record['parents'])
    return records


def snapshot(manager, run_id, depth=0):
    if depth > 32:
        raise ValueError('Workflow continuation history exceeds its depth budget')
    ledger = manager.ledger
    root = intact_record(ledger, run_id, 'workflow_run')
    run = manager.get(run_id)
    for field in ('plan_id', 'request_key', 'resume_checkpoint_id', 'resume_of', 'machine_write_enabled'):
        if run.get(field) != root['payload'].get(field):
            raise ValueError('Checkpoint projected run identity differs from the original exact plan')
    if run['status'] not in {'succeeded', 'failed', 'cancelled', 'interrupted'}:
        raise ValueError('Checkpoint requires a terminal workflow with quiescent jobs')
    event = intact_record(ledger, run.get('latest_event_id'), 'workflow_event')
    if (run_id not in event['parents'] or event['payload'].get('run_id') != run_id or
            event['payload'].get('status') != run['status']):
        raise ValueError('Checkpoint terminal event identity differs')
    plan = intact_record(ledger, root['payload']['plan_id'], 'workflow_plan')
    if plan['id'] not in root['parents']:
        raise ValueError('Checkpoint source run must retain its exact plan ancestry')
    declaration = plan['payload']
    if (declaration.get('status') != 'ready' or
            # The ledger adds inherited permitted_uses after the compiler seals
            # its payload. Rights are checked against the full ancestry below;
            # they were never part of the existing workflow compiler digest.
            digest({k: v for k, v in declaration.items() if k not in {'digest', 'permitted_uses'}}) != declaration.get('digest')):
        raise ValueError('Checkpoint requires the exact intact compiled plan')
    nodes = {n['id']: n for n in declaration['nodes']}
    if set(declaration['order']) != set(nodes) or len(declaration['order']) != len(nodes):
        raise ValueError('Checkpoint plan order differs from its nodes')
    inherited = {}
    if root['payload'].get('resume_checkpoint_id'):
        original = validated_checkpoint(manager, root['payload']['resume_checkpoint_id'], depth + 1)
        if original['payload']['plan_id'] != plan['id'] or original['payload']['plan_hash'] != plan['hash']:
            raise ValueError('Inherited workflow checkpoint binds a different exact plan')
        inherited = original['payload']['completed_nodes']
    if not isinstance(run.get('nodes', {}), dict) or set(run.get('nodes', {})) - set(nodes):
        raise ValueError('Checkpoint event contains unknown plan nodes')
    for job in manager.jobs.list():
        if (isinstance(job.get('request_key'), str) and job['request_key'].startswith(run_id + '/')
                and job['status'] not in {'succeeded', 'failed', 'cancelled', 'interrupted'}):
            raise ValueError('Checkpoint cannot hide a still-running computation')
    outputs, completed, extra_roots = {}, {}, []
    for node_id in declaration['order']:
        state = run.get('nodes', {}).get(node_id, {})
        if state.get('status') != 'succeeded':
            if state.get('job_id') and manager.jobs.get(state['job_id'])['status'] not in {
                    'succeeded', 'failed', 'cancelled', 'interrupted'}:
                raise ValueError('Checkpoint cannot retain a still-running computation')
            continue
        node = nodes[node_id]
        if not set(node['depends_on']) <= set(completed):
            raise ValueError('Checkpoint successes must include every successful dependency')
        job = manager.jobs.get(state.get('job_id'))
        job_root = intact_record(ledger, job['id'], 'job')
        job_event = intact_record(ledger, job.get('latest_event_id'), 'job_event')
        result = intact_record(ledger, state.get('result_record_id'))
        inputs = deepcopy(node['input'])
        from .workflows import resolve_binding, result_value
        for field, binding in node['bindings'].items():
            inputs[field] = resolve_binding(binding, outputs)
        valid_owner = (job_root['payload'].get('request_key') == run_id + '/' + node_id or
                       inherited.get(node_id, {}).get('job_id') == job['id'])
        if (job['status'] != 'succeeded' or job_event['payload'].get('status') != 'succeeded' or
                job_event['payload'].get('job_id') != job['id'] or
                not {job_root['id'], result['id']} <= set(job_event['parents']) or
                job_event['payload'].get('result_record_id') != result['id'] or
                job['result_record_id'] != result['id'] or
                job_root['payload'].get('operation') != node['operation'] or
                canonical(job_root['payload'].get('input')) != canonical(inputs) or not valid_owner):
            raise ValueError('Checkpoint output differs from the exact successful operation/input')
        completed[node_id] = {'job_id': job['id'], 'job_event_id': job_event['id'],
                              'result_record_id': result['id']}
        outputs[node_id] = {'record': result, 'result': result_value(result)}
        extra_roots.extend([job_event['id'], result['id']])
    if run['status'] == 'succeeded' and len(completed) != len(nodes):
        raise ValueError('A succeeded workflow must have every declared node completed')
    records = ancestry(ledger, [event['id'], plan['id'], root['id']] + extra_roots)
    require_use(ledger, list(records), 'research')
    payload = {'schema': REVISION, 'run_id': run_id, 'run_hash': root['hash'],
            'terminal_event_id': event['id'], 'terminal_event_hash': event['hash'],
            'plan_id': plan['id'], 'plan_hash': plan['hash'], 'prior_status': run['status'],
            'completed_nodes': completed,
            'remaining_node_ids': [n for n in declaration['order'] if n not in completed],
            'source_record_hashes': {key: record['hash'] for key, record in records.items()},
            'purpose': 'research', 'nature': derived_nature(ledger, list(records), default='reported'),
            'qualification': 'NOT_QUALIFIED', **FLAGS}
    parents = [event['id'], plan['id']] + extra_roots
    rights = [set(records[key]['payload']['permitted_uses']) for key in set(parents)
              if 'permitted_uses' in records[key]['payload']]
    if rights:
        payload['permitted_uses'] = sorted(set.intersection(*rights))
    return payload, parents


def validated_checkpoint(manager, key, depth=0):
    record = intact_record(manager.ledger, key, 'workflow_checkpoint')
    if not isinstance(record['payload'].get('run_id'), str):
        raise ValueError('Checkpoint requires its exact source run')
    expected, parents = snapshot(manager, record['payload']['run_id'], depth)
    if canonical(record['payload']) != canonical(expected) or record['parents'] != list(dict.fromkeys(parents)):
        raise ValueError('Checkpoint does not reproduce its original completed-node snapshot')
    return record
