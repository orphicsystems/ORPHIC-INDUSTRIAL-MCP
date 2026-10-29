"""Adversarial retained-result review with real CPU reference source execution.

Copied ledger records below deliberately model inconsistent derived evidence;
they are not represented as genuine measurements or authenticated worker output.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from polyforge.ledger import canonical, digest
from polyforge.mix_simulation import MixSimulation
from polyforge.service import Service

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / '.workers/nvidia/bin/python'
BOOTSTRAP = '''
from contextlib import redirect_stdout
import json,sys
sys.path.insert(0,sys.argv[1])
try:
 data=json.load(sys.stdin)
 with redirect_stdout(sys.stderr):
  from polyforge_nvidia_worker.mixtures import run_mixture,analyze_mixture
  from polyforge_nvidia_worker import identity
  result={'run_mixture_md':run_mixture,'analyze_mixture_md':analyze_mixture}[data['operation']](data['input'])
  result.update(identity())
 print(json.dumps({'ok':True,'result':result},allow_nan=False))
except Exception as exc:
 print(json.dumps({'ok':False,'error':str(exc)}))
'''


class SourceWorker:
    """Run actual new worker source before optional normal-wheel reinstall."""
    worker_python = WORKER

    def call(self, operation, data, timeout=180):
        env = os.environ.copy()
        env.update(OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([str(WORKER), '-c', BOOTSTRAP, str(ROOT / 'workers/nvidia')],
            input=json.dumps({'operation': operation, 'input': data}, allow_nan=False), capture_output=True,
            text=True, env=env, timeout=timeout)
        if result.returncode:
            raise ValueError(result.stderr[-4000:])
        response = json.loads(result.stdout)
        if not response['ok']:
            raise ValueError(response['error'])
        return response['result']


@unittest.skipUnless(WORKER.is_file(), 'Optional CPU worker required for real mixture audit fixtures')
class MixSimulationReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.s = Service(Path(self.temp.name) / 'mix-review.sqlite3')
        self.mix = MixSimulation(self.s, worker=SourceWorker())
        self.source = self.s.record('source', {'title': 'Synthetic mixture integrity fixture',
            'content': 'Invented mixture, machine, SI properties and reference tests, not engineering calibration.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research']})
        self.material = self.s.record('material', {'name': 'Synthetic filled polymer', 'family': 'thermoplastic', 'nature': 'synthetic'}, [self.source['id']])
        self.formulation = self.s.record('formulation_revision', {'name': '80/20 supplied-mass control', 'source_ids': [self.source['id']],
            'formulation': {'basis': 'mass_as_supplied', 'ingredients': [{'id': 'resin', 'amount': 80}, {'id': 'filler', 'amount': 20}]}})
        self.definition = self.new_definition('Original exact definition')
        self.machine = self.s.record('machine', {'name': 'Synthetic machine', 'manufacturer': 'Fictional', 'model': 'Unbound',
            'controller_revision': 'fixture/1', 'processes': ['injection_moulding'], 'interfaces': [], 'nature': 'synthetic', 'clamp_force_kn': 800})
        profile = self.s.record('machine_capability_profile', {'name': 'Declared machine profile', 'machine_id': self.machine['id'],
            'controller_revision': 'fixture/1', 'process': 'injection_moulding', 'source_ids': [self.source['id']], 'limits': {
                'clamp_force': {'min': 0, 'max': 800, 'unit': 'kN'}, 'shot_volume': {'min': 1, 'max': 100, 'unit': 'cm3'},
                'melt_temperature': {'min': 400, 'max': 600, 'unit': 'K'}}})
        self.fit = self.s.operate('assess_candidate_machine_fit', {'profile_id': profile['id'], 'definition_id': self.definition['id'],
            'source_ids': [self.source['id']], 'requirements': {'projected_area': {'value': 20, 'unit': 'cm2', 'basis': 'all_cavities_and_runners'},
                'cavity_pressure': {'value': 5, 'unit': 'MPa'}, 'clamp_margin': 1.5, 'shot_volume': {'value': 10, 'unit': 'cm3', 'basis': 'all_cavities_and_runners'},
                'melt_temperature': {'min': 450, 'max': 520, 'unit': 'K'}}})['record']
        self.plan_input = {'name': 'Bound reference plan', 'definition_id': self.definition['id'], 'machine_fit_id': self.fit['id'],
            'source_ids': [self.source['id']], 'representation': 'coarse_grained_reference', 'force_field_revision': 'fixture/FENE-WCA/1',
            'species': [{'id': 'A', 'role': 'polymer', 'mass_reduced': 1, 'chains': 1, 'beads_per_chain': 4},
                        {'id': 'B', 'role': 'filler', 'mass_reduced': 1, 'count': 1}],
            'interactions': [{'species_a': a, 'species_b': b, 'epsilon_reduced': 1, 'sigma_reduced': 1} for a, b in (('A', 'A'), ('A', 'B'), ('B', 'B'))],
            'ingredient_bindings': [{'ingredient_id': 'resin', 'species_ids': ['A']}, {'ingredient_id': 'filler', 'species_ids': ['B']}],
            'composition_tolerance': 1e-8, 'parameters': {'steps': 20, 'save_every': 5, 'dt_tau': .001,
                'temperature_reduced': .5, 'seed': 42, 'device': 'cpu'}}
        self.si_inputs = {'length_m': .1, 'width_m': .02, 'gap_m': .001, 'shot_volume_m3': 1e-5, 'fill_time_s': 10,
            'viscosity_Pa_s': 10, 'density_kg_m3': 1000, 'pressure_allowance_Pa': 1e6, 'melt_temperature_K': 500,
            'mould_temperature_K': 300, 'ejection_temperature_K': 350, 'thermal_diffusivity_m2_s': 1e-7, 'max_cooling_time_s': 3}
        self.process_input = {'name': 'Separate source-declared SI reference', 'definition_id': self.definition['id'], 'machine_fit_id': self.fit['id'],
            'source_ids': [self.source['id']], 'inputs': self.si_inputs, 'parameter_source_ids': {key: [self.source['id']] for key in self.si_inputs}}

    def tearDown(self):
        self.temp.cleanup()

    def new_definition(self, name):
        return self.s.record('material_definition', {'name': name, 'material_id': self.material['id'],
            'formulation_id': self.formulation['id'], 'source_ids': [self.source['id']]})

    def blob(self, body, parents=None, uses=None):
        raw = canonical(body).encode()
        return self.s.artifacts.put(raw, 'fixture-worker-result.json', 'application/json',
            parents if parents is not None else [self.source['id']],
            {'nature': 'synthetic', 'permitted_uses': uses or ['research']})

    def ready(self):
        self.plan = self.mix.record('molecular_mix_plan', self.plan_input)
        self.compilation = self.mix.operate('compile_mix_simulation', {'plan_id': self.plan['id']})['record']
        self.run = self.mix.operate('run_mix_simulation', {'compilation_id': self.compilation['id']})['record']
        self.analysis = self.mix.operate('analyze_mix_simulation', {'simulation_id': self.run['id'], 'equilibration_steps': 0,
            'contact_cutoff_sigma': 1.2, 'max_lag_frames': 2})['record']
        self.process_plan = self.mix.record('moulding_screen_plan', self.process_input)
        self.process = self.mix.operate('evaluate_mix_process_screen', {'plan_id': self.process_plan['id']})['record']
        self.policy = self.mix.record('mix_screen_policy', {'name': 'Permissive numerical reference checks', 'plan_id': self.plan['id'],
            'moulding_plan_id': self.process_plan['id'], 'source_ids': [self.source['id']], 'min_saved_frames': 3,
            'max_temperature_relative_error': 10, 'max_composition_error': 1e-8})

    def assessment(self, **changes):
        data = {'policy_id': self.policy['id'], 'compilation_id': self.compilation['id'], 'simulation_id': self.run['id'],
            'analysis_id': self.analysis['id'], 'process_screen_id': self.process['id']}
        data.update(changes)
        return self.mix.operate('assess_mix_screen', data)

    def copied(self, record, changes, extra_parents=()):
        return self.s.ledger.append(record['kind'], dict(deepcopy(record['payload']), **changes), list(dict.fromkeys(record['parents'] + list(extra_parents))))

    def replaced_results(self, mutate_simulation=None, mutate_analysis=None):
        molecular = json.loads(self.s.artifacts.read(self.run['payload']['artifact_id']))
        if mutate_simulation:
            mutate_simulation(molecular)
        raw = self.blob(molecular, [self.run['id']])
        run = self.copied(self.run, {'artifact_id': raw['id'], 'artifact_sha256': raw['payload']['sha256']}, [raw['id']])
        diagnostic = json.loads(self.s.artifacts.read(self.analysis['payload']['artifact_id']))
        diagnostic['simulation_sha256'] = digest(molecular)
        if mutate_analysis:
            mutate_analysis(diagnostic)
        blob = self.blob(diagnostic, [run['id']])
        analysis = self.copied(self.analysis, {'simulation_id': run['id'], 'artifact_id': blob['id'], 'artifact_sha256': blob['payload']['sha256']}, [run['id'], blob['id']])
        return run, analysis

    def test_actual_reference_can_pass_while_engineering_gate_remains_held(self):
        self.ready()
        result = self.assessment()['result']
        self.assertTrue(result['reference_screen_passed'])
        self.assertEqual(result['status'], 'hold_for_engineering_evidence')
        self.assertFalse(result['ready_for_toll_review'])
        for reason in ('engineering_parameterization', 'equilibrium_and_sampling', 'molecular_to_process_mapping'):
            self.assertIn(reason, result['blocked_reasons'])
        for flag in ('procurement_authorized', 'production_authorized', 'physical_execution_authorized', 'machine_write_enabled'):
            self.assertIs(result[flag], False)

    def test_identical_formula_does_not_substitute_another_definition_identity(self):
        other = self.new_definition('Another revision with identical numerical composition')
        with self.assertRaises(ValueError):
            self.mix.record('molecular_mix_plan', dict(self.plan_input, definition_id=other['id']))

    def test_copied_fit_cannot_change_machine_process_or_profile_identity(self):
        for change in ({'machine_id': 'another-machine'}, {'process': 'extrusion_blow_moulding'}, {'profile_hash': '0' * 64}):
            forged = self.copied(self.fit, change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.mix.record('molecular_mix_plan', dict(self.plan_input, machine_fit_id=forged['id']))

    def test_missing_ingredients_and_wrong_species_mass_block_reference_compilation(self):
        for change in ('omit_filler', 'wrong_mass'):
            data = deepcopy(self.plan_input)
            if change == 'omit_filler':data['ingredient_bindings'] = [{'ingredient_id': 'resin', 'species_ids': ['A', 'B']}]
            else:data['species'][1]['mass_reduced'] = 2
            plan = self.mix.record('molecular_mix_plan', data)
            compiled = self.mix.operate('compile_mix_simulation', {'plan_id': plan['id']})
            self.assertEqual(compiled['result']['status'], 'blocked')
            with patch.object(self.mix.worker, 'call', side_effect=AssertionError('blocked compilation reached worker')):
                with self.assertRaises(ValueError):
                    self.mix.operate('run_mix_simulation', {'compilation_id': compiled['record']['id']})

    def test_typed_parameter_source_cannot_belong_to_another_definition(self):
        other = self.new_definition('Different typed-source candidate')
        measurement = self.s.ledger.append('external_report_measurement', {'definition_id': other['id'], 'property': 'density',
            'value': 1000, 'unit': 'kg/m3', 'nature': 'synthetic'}, [other['id']])
        data = deepcopy(self.process_input)
        data['parameter_source_ids']['density_kg_m3'] = [measurement['id']]
        with self.assertRaises(ValueError):
            self.mix.record('moulding_screen_plan', data)

    def test_restricted_replacement_artifact_rejects_before_bytes(self):
        self.ready()
        restricted = self.s.record('source', {'title': 'Display only replacement', 'content': 'Restricted fixture',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['display']})
        artifact = self.s.artifacts.put(b'{}', 'restricted.json', 'application/json', [restricted['id']],
            {'nature': 'synthetic', 'permitted_uses': ['display']})
        forged = self.copied(self.run, {'artifact_id': artifact['id'], 'artifact_sha256': artifact['payload']['sha256']})
        read = self.s.artifacts.read
        def guarded(key):
            if key == artifact['id']:raise AssertionError('restricted bytes were touched before rights denial')
            return read(key)
        with patch.object(self.s.artifacts, 'read', side_effect=guarded):
            with self.assertRaises(ValueError):
                self.mix.operate('analyze_mix_simulation', {'simulation_id': forged['id'], 'equilibration_steps': 0,
                    'contact_cutoff_sigma': 1.2, 'max_lag_frames': 2})

    def test_analysis_artifact_must_bind_exact_simulation_digest(self):
        self.ready()
        run, analysis = self.replaced_results(mutate_analysis=lambda body: body.update(simulation_sha256='0' * 64))
        with self.assertRaises(ValueError):
            self.assessment(simulation_id=run['id'], analysis_id=analysis['id'])

    def test_changed_frozen_worker_input_cannot_pass_reference_screen(self):
        self.ready()
        run, analysis = self.replaced_results(mutate_simulation=lambda body: body['input_snapshot'].update(seed=43))
        with self.assertRaises(ValueError):
            self.assessment(simulation_id=run['id'], analysis_id=analysis['id'])

    def test_finite_flag_cannot_replace_valid_retained_particle_geometry(self):
        self.ready()
        run, analysis = self.replaced_results(mutate_simulation=lambda body: body['frames'][0].update(positions_sigma=[]))
        with self.assertRaises(ValueError):
            self.assessment(simulation_id=run['id'], analysis_id=analysis['id'])


if __name__ == '__main__':
    unittest.main()
