"""Read-only Bevy operator projection check against a prepared local workspace.

Requires retained machine, envelope, twin replay and drift examples. It does not
seed data, run a solver, poll equipment or create a ledger record.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def read_state(endpoint):
    with urllib.request.urlopen(endpoint + '/api/state', timeout=30) as response:
        raw = response.read(32 * 1024 * 1024 + 1)
    assert len(raw) <= 32 * 1024 * 1024, 'Workspace response exceeds projection bound'
    return json.loads(raw)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', default='http://127.0.0.1:8080')
    parser.add_argument('--binary', type=Path, default=ROOT / 'runner/target/debug/polyforge-runner')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    endpoint = args.endpoint.rstrip('/')
    url = urllib.parse.urlsplit(endpoint)
    assert url.scheme == 'http' and url.hostname in {'127.0.0.1', 'localhost', '::1'}
    assert not (url.username or url.password or url.query or url.fragment or url.path)
    before = read_state(endpoint)
    records = {row['id']: row for row in before['records']}
    assert before['integrity']['valid'] is True
    required = ['machine', 'adjustment_envelope', 'twin_telemetry_replay', 'signal_drift_assessment']
    assert all(any(row['kind'] == kind for row in records.values()) for kind in required), \
        'Prepare the documented retained machine/window, NVIDIA twin and industrial drift examples first'
    result = subprocess.run([str(args.binary.resolve()), '--headless', '--once', '--endpoint', endpoint],
                            capture_output=True, text=True, timeout=45)
    assert result.returncode == 0, (result.returncode, result.stderr[-1000:], result.stdout[-1000:])
    output = json.loads(result.stdout)
    view = output['operator_view']
    assert view['schema'] == 'polyforge.operator_projection/0.1'
    assert view['integrity_confirmed'] is True and view['data_mode'] == 'retained_evidence'
    kinds = {'machine_count': 'machine', 'interface_count': 'interface_capability',
             'window_count': 'adjustment_envelope', 'replay_count': 'twin_telemetry_replay',
             'drift_count': 'signal_drift_assessment', 'geometry_count': 'scene_geometry'}
    for key, kind in kinds.items():
        assert view[key] == sum(row['kind'] == kind for row in records.values()), key
    for key in ('machine_write_enabled', 'motion_authorized', 'physical_connection_established',
                'physical_qualification_established', 'procurement_authorized'):
        assert view[key] is False, key
    for machine in view['machines']:
        original = records[machine['id']]['payload']
        assert machine['declared_connection_status'] == original.get('connection_status')
        assert machine['nature'] == original.get('nature', 'record')
    for drift in view['drifts']:
        original = records[drift['id']]['payload']
        for key in ('status', 'as_of', 'unit', 'sample_count', 'evaluated_sample_count',
                    'excluded_count', 'insufficient_sample_count'):
            assert drift[key] == original.get(key), (drift['id'], key)
        expected = [[row['index'] for row in segment['rows']] for segment in original['segments']
                    if segment['evaluated'] and segment['rows']]
        assert drift['plotted_segment_indices'] == expected, drift
        assert not drift['issues'], drift['issues']
    for replay in view['replays']:
        original = records[replay['id']]['payload']
        for key in ('as_of', 'mode', 'synchronization_status'):
            assert replay[key] == original.get(key), (replay['id'], key)
        assert replay['row_count'] == len(original['rows'])
        assert replay['incomplete_context_count'] == sum(row.get('replay_context_complete') is not True for row in original['rows'])
        assert replay['unknown_source_clock_count'] == sum(not row.get('source_timestamp') for row in original['rows'])
        assert replay['replay_value_count'] == sum(row.get('value') is not None and row.get('quality') == 'good'
            and row.get('freshness') == 'fresh' and row.get('replay_context_complete') is True
            and row.get('calibration_status') in {'documented', 'not_applicable'}
            and bool(row.get('source_timestamp')) for row in original['rows'])
        assert not replay['issues'], replay['issues']
    after = read_state(endpoint)
    assert {key: row['hash'] for key, row in records.items()} == {row['id']: row['hash'] for row in after['records']}
    assert before['physical_observations'] == after['physical_observations']
    report = {'schema': 'polyforge.operator_view_verification/0.1',
              'recorded_at_utc': datetime.now(timezone.utc).isoformat(),
              'status': 'passed', 'binary_sha256': hashlib.sha256(args.binary.read_bytes()).hexdigest(),
              'ledger_records_preserved': len(records), 'ledger_writes': 0,
              'physical_observations': after['physical_observations'], 'operator_view': view,
              'inspection_only': True}
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + '\n')
    print('PASS: actual Bevy/API operator projection, exact machine declarations, recorded clocks, '
          'drift indices and gaps, unknown values, false view authority and unchanged ledger')


if __name__ == '__main__':
    run()
