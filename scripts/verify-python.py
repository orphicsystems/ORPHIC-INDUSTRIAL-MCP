#!/usr/bin/env python3
"""Run every discovered Python test once in bounded, source-frozen processes."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]


def source_hashes(output):
    spec = importlib.util.spec_from_file_location('polyforge_release_inventory', ROOT / 'scripts/create-release.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    files, _ = module._inventory(ROOT, output)
    return {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items() if module._tested_source(name)}


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


def group(identity):
    module = identity.split('.')[0]
    if module.startswith('test_nvidia_'):
        return '04_nvidia_physics' if module in {'test_nvidia_physics', 'test_nvidia_research', 'test_nvidia_rheology'} else '05_thermal_models'
    if module <= 'test_catalog':
        return '01_foundation'
    if module <= 'test_governance':
        return '02_development'
    if module < 'test_nvidia':
        return '03_models'
    if module < 'test_thermal':
        return '06_platform'
    return '07_thermal_workflows'


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--batch', help=argparse.SUPPRESS)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    tests = list(cases(unittest.defaultTestLoader.discover(str(ROOT / 'tests'))))
    identities = sorted(t.id() for t in tests)
    if not identities or len(identities) != len(set(identities)):
        raise ValueError('Discovery requires nonempty, distinct test identities')
    if args.batch:
        manifest = json.loads((output / 'manifest.json').read_text())
        if manifest['source_sha256'] != source_hashes(output) or manifest['test_ids'] != identities:
            raise ValueError('Verification sources or test discovery changed')
        if args.batch not in manifest['groups']:
            raise ValueError('Unknown verification batch')
        selected = [t for t in tests if group(t.id()) == args.batch]
        selected_ids = [t.id() for t in selected]
        started = time.monotonic()
        result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(selected))
        unchanged = manifest['source_sha256'] == source_hashes(output)
        passed = result.wasSuccessful() and not result.skipped and result.testsRun == len(selected) and unchanged
        report = {'status': 'passed' if passed else 'failed', 'test_ids': selected_ids,
                  'tests_run': result.testsRun, 'seconds': time.monotonic() - started,
                  'skips': len(result.skipped), 'failures': len(result.failures), 'errors': len(result.errors),
                  'source_unchanged': unchanged}
        write(output / (args.batch + '.json'), report)
        return 0 if passed else 1
    output.mkdir(parents=True, exist_ok=False)
    manifest = {'source_sha256': source_hashes(output), 'test_ids': identities,
                'groups': {name: sorted(i for i in identities if group(i) == name)
                           for name in sorted({group(i) for i in identities})}}
    write(output / 'manifest.json', manifest)
    reports = {}
    for name, selected in manifest['groups'].items():
        print(f'{name}: {len(selected)} tests', flush=True)
        with (output / (name + '.log')).open('w') as log:
            process = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--output-dir', str(output),
                                      '--batch', name], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        path = output / (name + '.json')
        reports[name] = json.loads(path.read_text()) if path.is_file() else {'status': 'failed', 'test_ids': []}
        if process.returncode != 0:
            write(output / 'summary.json', {'status': 'failed', 'failed_batch': name, 'log': str(output / (name + '.log'))})
            print(f'FAILED: see {output / (name + ".log")}', flush=True)
            return 1
    covered = [identity for report in reports.values() for identity in report['test_ids']]
    if sorted(covered) != identities or len(covered) != len(set(covered)) or manifest['source_sha256'] != source_hashes(output):
        raise ValueError('Final coverage or frozen source verification differs')
    summary = {'status': 'passed', 'unique_python_tests': len(covered), 'skips': 0, 'failures': 0, 'errors': 0,
               'source_sha256': manifest['source_sha256'],
               'batches': {name: {k: value[k] for k in ('status', 'tests_run', 'seconds', 'skips')}
                           for name, value in reports.items()}}
    write(output / 'summary.json', summary)
    print(json.dumps({k: v for k, v in summary.items() if k != 'source_sha256'}, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
