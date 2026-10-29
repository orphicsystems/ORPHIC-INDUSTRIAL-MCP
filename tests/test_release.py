"""Real source-bundle round trips, identity refusal and private-file exclusions."""
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'create-release.py'
spec = importlib.util.spec_from_file_location('polyforge_create_release', SCRIPT)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.root = self.base / 'checkout'
        self.root.mkdir()
        self.output = self.base / 'release'
        self.report = self.base / 'verification.json'
        self.files = {
            'pyproject.toml': b'[project]\nname="polyforge-material-engine"\n',
            '.gitignore': b'.polyforge/\n',
            'README.md': b'Private source release\n',
            'polyforge/__init__.py': b'__version__ = "0.3.0"\n',
            'polyforge/core.py': b'def calculate(): return 42\n',
            'polyforge/static/view.html': b'<p>Local operator view</p>\n',
            'scripts/verify.sh': b'python -m unittest discover -s tests\n',
            'tests/test_control.py': b'import unittest\n',
            'workers/requirements.txt': b'numpy==2.3.5\n',
            'workers/source.json': b'{"schema":"source/0.1"}\n',
            'runner/Cargo.lock': b'version = 4\n',
            'runner/src/main.rs': b'fn main() {}\n',
            '.github/workflows/check.yml': b'name: Verify\n',
            'docs/review.md': b'This report is not a physical qualification.\n',
            'docs/evidence.bin': b'original evidence\x00\xff',
        }
        for name, raw in self.files.items():
            self.write(name, raw)
        self.mapping = {name: sha(raw) for name, raw in self.files.items()
                        if release._tested_source(name)}
        self.data = {'status': 'passed', 'source_sha256': self.mapping,
                     'python': {'passed': 12, 'skipped': 0}}
        self.save_report()

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, raw):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

    def save_report(self):
        self.report.write_text(json.dumps(self.data, sort_keys=True))

    def run_release(self, **kwargs):
        return release.create_release(self.output, self.report, root=self.root, **kwargs)

    def assert_refused(self, exception=ValueError):
        with self.assertRaises(exception):
            self.run_release()
        self.assertFalse(self.output.exists())

    def test_round_trip_retains_exact_sources_report_and_original_evidence(self):
        result = self.run_release()
        self.assertEqual(result['status'], 'passed')
        self.assertFalse(result['published'])
        archive = self.output / result['archive']
        self.assertEqual(result['archive_sha256'], sha(archive.read_bytes()))
        self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        manifest = json.loads((self.output / 'manifest.json').read_bytes())
        self.assertEqual(manifest['source_sha256'], self.mapping)
        self.assertEqual(manifest['documentation_and_evidence_sha256'],
                         {name: sha(raw) for name, raw in self.files.items()
                          if not release._tested_source(name)})
        with zipfile.ZipFile(archive) as bundle:
            for name, raw in self.files.items():
                self.assertEqual(bundle.read('source/' + name), raw)
            self.assertEqual(bundle.read('verification/report.json'), self.report.read_bytes())
            self.assertEqual(bundle.read('manifest.json'), (self.output / 'manifest.json').read_bytes())
            self.assertEqual(bundle.namelist(), sorted(bundle.namelist()))
            for info in bundle.infolist():
                self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertTrue(stat.S_ISREG(info.external_attr >> 16))
        self.assertEqual(set(manifest['authority'].values()), {False})

    def test_nested_source_map_is_accepted_and_conflicting_maps_are_refused(self):
        self.data = {'status': 'passed', 'frozen_sources_and_tests':
                     {'source_sha256': self.mapping}}
        self.save_report()
        self.run_release()
        other = self.base / 'conflict'
        self.data['source_sha256'] = {**self.mapping, 'polyforge/core.py': '0' * 64}
        self.save_report()
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            release.create_release(other, self.report, root=self.root)
        self.assertFalse(other.exists())

    def test_repeated_bundle_bytes_are_deterministic(self):
        first = self.run_release()
        second_output = self.base / 'release-two'
        second = release.create_release(second_output, self.report, root=self.root)
        self.assertEqual(first, second)
        self.assertEqual((self.output / first['archive']).read_bytes(),
                         (second_output / second['archive']).read_bytes())

    def test_changed_and_uncovered_source_are_refused_without_creating_output(self):
        self.write('polyforge/core.py', b'def calculate(): return 43\n')
        self.assert_refused()
        self.write('polyforge/core.py', self.files['polyforge/core.py'])
        self.write('workers/new-input.csv', b'x,y\n1,2\n')
        self.assert_refused()

    def test_passed_status_and_nonempty_identity_map_are_required(self):
        for data in ({'status': 'failed', 'source_sha256': self.mapping},
                     {'status': 'passed'}, {'status': 'passed', 'source_sha256': {}},
                     {'status': True, 'source_sha256': self.mapping}):
            with self.subTest(data=data):
                self.data = data
                self.save_report()
                self.assert_refused()

    def test_duplicate_keys_nonfinite_json_and_unsafe_map_paths_are_refused(self):
        for raw in (b'{"status":"passed","status":"failed"}',
                    b'{"status":"passed","number":NaN}',
                    b'{"status":"passed","number":1e999}',
                    b'{"status":"passed","source_sha256":{"../core.py":"' + b'0' * 64 + b'"}}',
                    b'{"status":"passed","source_sha256":{"/core.py":"' + b'0' * 64 + b'"}}',
                    b'{"status":"passed","source_sha256":{"core.py":"bad"}}'):
            with self.subTest(raw=raw):
                self.report.write_bytes(raw)
                self.assert_refused()

    def test_runtime_build_and_private_files_are_excluded_even_with_report_hashes(self):
        private = {
            '.polyforge/ledger.sqlite3': b'private ledger',
            '.venv/private.py': b'private environment',
            'runner/target/debug/data': b'compiled binary',
            'polyforge/__pycache__/core.pyc': b'cache',
            'workers/build/copied.py': b'build output',
            'workers/sample.egg-info/PKG-INFO': b'build metadata',
            'scripts/.env': b'TOKEN=private',
            'scripts/access.json': b'{"users":["private"]}',
            'scripts/different-name.json': b'{"schema":"polyforge.access_config/0.1","users":[]}',
            'scripts/user.token': b'private token',
            'scripts/key.pem': b'private key',
            'tests/credentials/token.json': b'{"token":"private"}',
        }
        for name, raw in private.items():
            self.write(name, raw)
            self.data['source_sha256'][name] = sha(raw)
        self.save_report()
        result = self.run_release()
        manifest = json.loads((self.output / 'manifest.json').read_bytes())
        with zipfile.ZipFile(self.output / result['archive']) as bundle:
            for name in private:
                self.assertNotIn('source/' + name, bundle.namelist())
        self.assertEqual(set(manifest['report_sources_not_bundled']), set(private))

    def test_any_selected_symbolic_link_is_refused_instead_of_followed(self):
        outside = self.base / 'outside'
        outside.write_bytes(b'private data')
        (self.root / 'polyforge' / 'link.py').symlink_to(outside)
        self.assert_refused()

    def test_symbolic_link_reports_and_nonregular_source_files_are_refused(self):
        original = self.base / 'original.json'
        self.report.rename(original)
        self.report.symlink_to(original)
        self.assert_refused(OSError)
        self.report.unlink()
        original.rename(self.report)
        import os
        os.mkfifo(self.root / 'polyforge' / 'fifo.py')
        self.assert_refused()

    def test_report_and_source_byte_budgets_are_enforced(self):
        with patch.object(release, 'MAX_REPORT_BYTES', 8):
            self.assert_refused()
        with patch.object(release, 'MAX_TOTAL_BYTES', 4):
            self.assert_refused()
        with patch.object(release, 'MAX_FILES', 2):
            self.assert_refused()

    def test_wheel_requires_exact_report_identity_and_retains_original_bytes(self):
        wheel = self.base / 'polyforge_material_engine-0.3.0-py3-none-any.whl'
        with zipfile.ZipFile(wheel, 'w') as archive:
            archive.writestr('polyforge/__init__.py', b'__version__="0.3.0"')
        with self.assertRaisesRegex(ValueError, 'wheel_sha256'):
            self.run_release(wheel=wheel)
        self.assertFalse(self.output.exists())
        self.data['wheel_sha256'] = sha(wheel.read_bytes())
        self.save_report()
        result = self.run_release(wheel=wheel)
        with zipfile.ZipFile(self.output / result['archive']) as bundle:
            self.assertEqual(bundle.read('packages/' + wheel.name), wheel.read_bytes())
        self.assertEqual(result['wheel']['sha256'], self.data['wheel_sha256'])

    def test_existing_and_racing_destinations_are_preserved(self):
        self.output.mkdir()
        marker = self.output / 'keep'
        marker.write_bytes(b'original')
        self.assert_refused_existing()
        marker.unlink()
        self.output.rmdir()
        original = release.os.mkdir

        def racing_mkdir(path, *args, **kwargs):
            if Path(path) == self.output:
                original(path, *args, **kwargs)
                (self.output / 'keep').write_bytes(b'racing destination')
            return original(path, *args, **kwargs)

        with patch.object(release.os, 'mkdir', side_effect=racing_mkdir):
            with self.assertRaises(FileExistsError):
                self.run_release()
        self.assertEqual((self.output / 'keep').read_bytes(), b'racing destination')

    def assert_refused_existing(self):
        with self.assertRaises(FileExistsError):
            self.run_release()
        self.assertEqual((self.output / 'keep').read_bytes(), b'original')

    def test_captured_verified_bytes_remain_bound_when_checkout_changes_during_archive_write(self):
        original = release._zip

        def changing_zip(path, members):
            self.write('polyforge/core.py', b'def calculate(): return 99\n')
            return original(path, members)

        with patch.object(release, '_zip', side_effect=changing_zip):
            result = self.run_release()
        with zipfile.ZipFile(self.output / result['archive']) as bundle:
            self.assertEqual(bundle.read('source/polyforge/core.py'), self.files['polyforge/core.py'])

    def test_produced_archive_is_reopened_and_checked_before_destination_creation(self):
        original = release._zip

        def corrupt_zip(path, members):
            original(path, members)
            with zipfile.ZipFile(path, 'a') as archive:
                archive.writestr('extra', b'not declared')

        with patch.object(release, '_zip', side_effect=corrupt_zip):
            self.assert_refused()

    def test_actual_command_refuses_failed_report_without_publishing(self):
        self.data['status'] = 'failed'
        self.save_report()
        completed = subprocess.run([sys.executable, str(SCRIPT), '--output-dir', str(self.output),
            '--verification-report', str(self.report)], capture_output=True, text=True)
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn('requires a passed verification report', completed.stderr)
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
