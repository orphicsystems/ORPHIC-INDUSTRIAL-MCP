"""Conservation, independent filling law and original-checkpoint evidence tests."""
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from polyforge.continuum import ContinuumResearch, seed_continuum_control
from polyforge.ledger import canonical
from polyforge.nvidia_worker import NvidiaWorker
from polyforge.service import Service


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'workers/nvidia/polyforge_nvidia_worker/continuum.py'
spec = importlib.util.spec_from_file_location('polyforge_continuum_numeric_under_test', SOURCE)
numeric = importlib.util.module_from_spec(spec)
spec.loader.exec_module(numeric)


def configuration(nx=16, ny=1):
    return {'profile': 'isothermal_hele_shaw',
        'geometry': {'length_m': .1, 'width_m': .02, 'gap_m': .001, 'nx': nx, 'ny': ny},
        'material': {'viscosity_Pa_s': 100., 'density_kg_m3': 1000., 'temperature_K': 473.},
        'boundary': {'inlet_pressure_Pa': 1e6, 'front_pressure_Pa': 0., 'gate_rows': list(range(ny))},
        'integration': {'max_steps': 4096, 'max_time_s': 100., 'max_fraction_step': .25}, 'device': 'cpu'}


def run_numeric(config=None, budget=512, checkpoint=None):
    return numeric.run_continuum_reference({'configuration': configuration() if config is None else config,
        'step_budget': budget, 'checkpoint': checkpoint})


class ContinuumNumericalTests(unittest.TestCase):
    def test_uniform_gate_converges_to_independent_hele_shaw_fill_law(self):
        errors = []
        for nx in (8, 16, 32):
            config = configuration(nx)
            result = run_numeric(config)
            self.assertEqual(result['status'], 'filled')
            # Integrate dx/dt=h^2*DeltaP/(12*mu*x) from the explicit initial
            # filled-column front x0=L/nx to L. This oracle is independent.
            exact = 6 * 100 * (.1 ** 2 - (.1 / nx) ** 2) / (.001 ** 2 * 1e6)
            errors.append(abs(result['time_s'] - exact) / exact)
            self.assertAlmostEqual(result['diagnostics']['uniform_gate_reference']['analytic_fill_time_s'], exact)
            self.assertLess(result['diagnostics']['relative_volume_balance_error'], 1e-12)
            self.assertEqual(result['fields']['fill_fraction'], [[1.] * nx])
        self.assertGreater(errors[0], errors[1])
        self.assertGreater(errors[1], errors[2])
        self.assertLess(errors[-1], .008)

    def test_fraction_step_refinement_reduces_the_time_discretization_error(self):
        config = configuration(12)
        exact = 6 * 100 * (.1 ** 2 - (.1 / 12) ** 2) / (.001 ** 2 * 1e6)
        errors = []
        for fraction in (.5, .25, .125):
            config['integration']['max_fraction_step'] = fraction
            result = run_numeric(config)
            errors.append(abs(result['time_s'] - exact))
            self.assertEqual(result['diagnostics']['time_discretization'], 'first_order_event_limited_forward_euler')
        self.assertGreater(errors[0], errors[1])
        self.assertGreater(errors[1], errors[2])

    def test_nonuniform_gate_produces_transverse_front_and_conserves_every_step(self):
        config = configuration(12, 5)
        config['boundary']['gate_rows'] = [2]
        result = run_numeric(config, 20)
        phi = np.asarray(result['fields']['fill_fraction'])
        self.assertGreater(np.max(np.abs(phi[2] - phi[0])), .01)
        np.testing.assert_allclose(phi[0], phi[4], atol=1e-12, rtol=0)
        self.assertEqual(result['status'], 'checkpointed')
        cavity = .1 * .02 * .001
        for row in result['checkpoint']['history']:
            self.assertLess(abs(row['volume_balance_error_m3']) / cavity, 1e-10)
            self.assertLess(row['pressure_relative_residual'], 1e-10)
        self.assertTrue(np.isfinite(result['fields']['pressure_Pa']).all())

    def test_exact_resume_matches_uninterrupted_fields_history_and_mass(self):
        config = configuration(12, 3)
        config['boundary']['gate_rows'] = [1]
        first = run_numeric(config, 15)
        resumed = run_numeric(config, 25, first['checkpoint'])
        direct = run_numeric(config, 40)
        self.assertEqual(resumed['checkpoint'], direct['checkpoint'])
        self.assertEqual(resumed['fields'], direct['fields'])
        self.assertEqual(resumed['diagnostics'], direct['diagnostics'])
        self.assertTrue(resumed['checkpoint_prefix_recomputed'])
        self.assertEqual(resumed['steps_executed'], 25)

    def test_pressure_gauge_shift_does_not_change_flow_or_conservation(self):
        config = configuration(12, 3)
        zero = run_numeric(config, 20)
        config['boundary']['inlet_pressure_Pa'] += 1e8
        config['boundary']['front_pressure_Pa'] += 1e8
        shifted = run_numeric(config, 20)
        self.assertEqual(zero['checkpoint']['fill_fraction'], shifted['checkpoint']['fill_fraction'])
        self.assertEqual(zero['checkpoint']['time_s'], shifted['checkpoint']['time_s'])
        self.assertEqual(zero['diagnostics'], shifted['diagnostics'])
        np.testing.assert_allclose(np.asarray(zero['fields']['pressure_Pa']) + 1e8,
                                   shifted['fields']['pressure_Pa'], atol=1e-7, rtol=0)

    def test_missing_density_is_unknown_mass_in_a_computable_volume_study(self):
        config = configuration()
        config['material']['density_kg_m3'] = None
        config['material']['temperature_K'] = None
        result = run_numeric(config, 10)
        self.assertIsNone(result['diagnostics']['filled_mass_kg'])
        self.assertGreater(result['diagnostics']['filled_volume_m3'], 0)
        self.assertFalse(result['diagnostics']['material_model_validated'])

    def test_time_and_step_limits_are_explicit_terminal_results(self):
        config = configuration()
        config['integration']['max_time_s'] = 1e-4
        result = run_numeric(config)
        self.assertEqual(result['status'], 'time_limit')
        self.assertEqual(result['time_s'], 1e-4)
        self.assertLess(result['diagnostics']['fill_fraction'], 1)
        config = configuration()
        config['integration']['max_steps'] = 3
        result = run_numeric(config)
        self.assertEqual(result['status'], 'step_limit')
        self.assertEqual(result['cumulative_steps'], 3)

    def test_tampered_checkpoint_is_rejected_by_original_prefix_recomputation(self):
        original = run_numeric(configuration(), 10)['checkpoint']
        mutations = [lambda x: x['fill_fraction'][0].__setitem__(1, .123),
                     lambda x: x.__setitem__('time_s', x['time_s'] + .01),
                     lambda x: x['history'][0].__setitem__('injected_volume_m3', 9.),
                     lambda x: x.__setitem__('solver_code_sha256', '0' * 64)]
        for mutate in mutations:
            bad = deepcopy(original); mutate(bad)
            with self.subTest(checkpoint=bad):
                with self.assertRaisesRegex(ValueError, 'Checkpoint'):
                    run_numeric(configuration(), 10, bad)

    def test_budgets_fields_physics_and_unavailable_gpu_refuse_before_solving(self):
        mutations = [lambda c: c.__setitem__('device', 'cuda'),
            lambda c: c.__setitem__('script', 'execute nothing'),
            lambda c: c['material'].__setitem__('viscosity_Pa_s', None),
            lambda c: c['material'].__setitem__('viscosity_Pa_s', True),
            lambda c: c['geometry'].__setitem__('nx', 10 ** 400),
            lambda c: c['geometry'].__setitem__('gap_m', .01),
            lambda c: c['boundary'].__setitem__('gate_rows', [0, 0]),
            lambda c: c['boundary'].__setitem__('inlet_pressure_Pa', 0.),
            lambda c: c['integration'].__setitem__('max_fraction_step', float('nan'))]
        for mutate in mutations:
            config = configuration(); mutate(config)
            with self.subTest(config=config):
                with patch.object(numeric.np.linalg, 'solve', side_effect=AssertionError('Invalid data reached solve')):
                    with self.assertRaises(ValueError):
                        run_numeric(config)


class InProcessNumericWorker:
    """Explicit host-contract collaborator using the real numerical function.

    Actual subprocess isolation/installed dispatch is exercised separately below.
    """
    def __init__(self):
        self.calls = []

    def call(self, operation, data, timeout=180):
        if operation != 'run_continuum_reference':
            raise ValueError('Unexpected worker operation')
        self.calls.append(deepcopy(data))
        result = numeric.run_continuum_reference(data)
        result.update(worker_revision='explicit-in-process-numerical-contract-fixture',
            worker_code_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            versions={'numpy': np.__version__})
        return result


class ContinuumEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.temp.name) / 'study.db')
        self.ids = seed_continuum_control(self.service)
        self.worker = InProcessNumericWorker()
        self.domain = ContinuumResearch(self.service, self.worker)

    def tearDown(self):
        self.temp.cleanup()

    def run_study(self, budget=20):
        return self.domain.operate('run_continuum_study', {'plan_id': self.ids['plan_id'], 'step_budget': budget})

    def test_original_request_response_checkpoint_scope_and_verification_are_retained(self):
        original = self.run_study()
        p = original['result']
        self.assertEqual(p['status'], 'checkpointed')
        for label in ('request', 'response', 'checkpoint'):
            raw = self.service.artifacts.read(p[label + '_artifact_id'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), p[label + '_sha256'])
        before = deepcopy(original['record'])
        verification = self.domain.operate('verify_continuum_study', {'result_id': before['id']})
        self.assertEqual(verification['result']['status'], 'verified_computation')
        self.assertEqual(self.service.ledger.get(before['id']), before)
        self.assertFalse(p['industrial_moulding_solver'])
        for key in ('machine_write_enabled', 'physical_execution_authorized', 'procurement_authorized', 'physical_qualification_established'):
            self.assertIs(p[key], False)
        self.assertEqual(self.service.state()['physical_observations'], 0)

    def test_host_resumes_from_exact_original_prefix_and_retains_both_attempts(self):
        first = self.run_study(20)
        resumed = self.domain.operate('resume_continuum_study', {'result_id': first['record']['id'], 'step_budget': 128})
        self.assertEqual(resumed['result']['status'], 'filled')
        self.assertEqual(resumed['result']['resume_of'], first['record']['id'])
        self.assertIn(first['record']['id'], resumed['record']['parents'])
        self.assertEqual(self.service.ledger.get(first['record']['id']), first['record'])
        verified = self.domain.operate('verify_continuum_study', {'result_id': resumed['record']['id']})
        self.assertEqual(verified['result']['status'], 'verified_computation')
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_unknown_viscosity_blocks_without_invoking_or_fabricating_a_worker(self):
        original = self.service.ledger.get(self.ids['plan_id'])['payload']['input_snapshot']
        original['parameters']['material']['viscosity_Pa_s'] = None
        plan = self.domain.record('continuum_study_plan', original)
        result = self.domain.operate('run_continuum_study', {'plan_id': plan['id'], 'step_budget': 10})
        self.assertEqual(result['result']['status'], 'blocked')
        self.assertEqual(result['result']['missing_inputs'], ['viscosity_Pa_s'])
        self.assertIsNone(result['result']['response_artifact_id'])
        self.assertIsNone(result['result']['numerical_result'])
        verified = self.domain.operate('verify_continuum_study', {'result_id': result['record']['id']})
        self.assertEqual(verified['result']['status'], 'verified_blocked_declaration')
        self.assertFalse(verified['result']['worker_executed'])
        self.assertEqual(self.worker.calls, [])

    def test_unfinished_declared_limits_cannot_be_resumed_under_a_new_plan(self):
        completed = self.run_study(128)
        self.assertEqual(completed['result']['status'], 'filled')
        with self.assertRaisesRegex(ValueError, 'checkpointed'):
            self.domain.operate('resume_continuum_study', {'result_id': completed['record']['id'], 'step_budget': 10})

    def test_known_scope_contradiction_rejected_and_unknown_scope_preserved(self):
        original = self.service.ledger.get(self.ids['plan_id'])['payload']['input_snapshot']
        self.assertIsNone(original['scope']['grade_id'])
        other = self.service.record('material', {'name': 'Other matrix', 'family': 'PP'})
        contradictory = self.service.record('source', {'title': 'Other material', 'content': 'Declared other scope.',
            'material_id': other['id'], 'nature': 'synthetic', 'origin': 'local', 'permitted_uses': ['research']})
        original['source_ids'].append(contradictory['id'])
        with self.assertRaisesRegex(ValueError, 'material_id'):
            self.domain.record('continuum_study_plan', original)

    def test_changed_source_record_is_rejected_before_artifact_read_or_worker(self):
        first = self.run_study()
        source = self.service.ledger.get(self.ids['source_id'])
        with self.service.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                (canonical(dict(source['payload'], content='Changed after retention.')), source['id']))
        calls = len(self.worker.calls)
        with patch.object(self.service.artifacts, 'read', side_effect=AssertionError('Corrupt source reached bytes')):
            with self.assertRaisesRegex(ValueError, 'hash'):
                self.domain.operate('verify_continuum_study', {'result_id': first['record']['id']})
        self.assertEqual(len(self.worker.calls), calls)

    def test_restricted_source_ancestry_cannot_reach_worker(self):
        restricted = self.service.record('source', {'title': 'Restricted fixture', 'content': 'Not for research.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['internal_only']})
        original = self.service.ledger.get(self.ids['plan_id'])['payload']['input_snapshot']
        original['source_ids'] = [restricted['id']]
        with self.assertRaisesRegex(ValueError, 'research'):
            self.domain.record('continuum_study_plan', original)
        self.assertEqual(self.worker.calls, [])

    def test_worker_failure_retains_request_and_explicit_failure_without_result(self):
        with patch.object(self.worker, 'call', side_effect=ValueError('Declared worker failure')):
            with self.assertRaisesRegex(ValueError, 'Declared worker failure') as caught:
                self.run_study()
        record = self.service.ledger.get(caught.exception.result_record_id)
        self.assertEqual(record['kind'], 'continuum_execution_failure')
        self.assertEqual(record['payload']['status'], 'failed')
        self.assertIsNotNone(record['payload']['request_artifact_id'])
        self.assertEqual(self.service.ledger.list('continuum_study_result'), [])
        self.assertFalse(record['payload']['physical_execution_authorized'])

    def test_worker_cannot_grant_physical_authority_in_a_success_payload(self):
        original_call = self.worker.call
        def corrupt(operation, data, timeout=180):
            response = original_call(operation, data, timeout)
            response['physical_qualification_established'] = True
            return response
        with patch.object(self.worker, 'call', side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, 'authority'):
                self.run_study()
        self.assertEqual(self.service.ledger.list('continuum_study_result'), [])

    def test_bound_plan_hash_corruption_is_rejected_before_worker(self):
        with self.service.ledger.connect() as database:
            database.execute('UPDATE records SET created_at=? WHERE id=?',
                ('2000-01-01T00:00:00+00:00', self.ids['plan_id']))
        with self.assertRaisesRegex(ValueError, 'hash'):
            self.run_study()
        self.assertEqual(self.worker.calls, [])

    def test_malformed_result_identifier_is_a_domain_error_before_worker(self):
        for identity in ([], {}, True, None):
            with self.subTest(identity=identity):
                with self.assertRaises(ValueError):
                    self.domain.operate('verify_continuum_study', {'result_id': identity})
        self.assertEqual(self.worker.calls, [])

    def test_forged_missing_or_malformed_bound_hashes_refuse_before_worker(self):
        original = self.run_study()
        calls = len(self.worker.calls)
        for bindings in ({}, []):
            with self.subTest(bindings=bindings):
                payload = deepcopy(original['result'])
                payload['bound_record_hashes'] = bindings
                forged = self.service.ledger.append('continuum_study_result', payload, original['record']['parents'])
                with self.assertRaisesRegex(ValueError, 'hash'):
                    self.domain.operate('verify_continuum_study', {'result_id': forged['id']})
        self.assertEqual(len(self.worker.calls), calls)

    def test_coordinated_rehashed_result_response_and_checkpoint_forgery_fails_replay(self):
        original = self.run_study()
        p = original['result']
        plan = self.service.ledger.get(p['plan_id'])
        request = self.service.ledger.get(p['request_artifact_id'])
        response = json.loads(self.service.artifacts.read(p['response_artifact_id']))
        response['fields']['fill_fraction'][0][1] = .123
        response['checkpoint']['fill_fraction'][0][1] = .123
        changed_response = self.domain._blob(response, 'forged-response.json', [plan['id'], request['id']], 'research')
        checkpoint = self.domain._checkpoint_document(plan, response, request, changed_response)
        changed_checkpoint = self.domain._blob(checkpoint, 'forged-checkpoint.json', [changed_response['id'], plan['id']], 'research')
        payload, parents = self.domain._result_payload(plan, p['input_snapshot'], response,
            [request, changed_response, changed_checkpoint], [plan['id']])
        forged = self.service.ledger.append('continuum_study_result', payload, parents)
        before = len(self.service.ledger.list('continuum_study_verification'))
        with self.assertRaisesRegex(ValueError, 'does not reproduce'):
            self.domain.operate('verify_continuum_study', {'result_id': forged['id']})
        self.assertEqual(len(self.service.ledger.list('continuum_study_verification')), before)

    def scoped_clone(self, original, extra_sources=None, own_scopes=None):
        """Coherently rebind unchanged numerical bytes to new artifact ancestry."""
        extra_sources = extra_sources or {}
        own_scopes = own_scopes or {}
        p = original['result']
        plan = self.service.ledger.get(p['plan_id'])
        request_data = json.loads(self.service.artifacts.read(p['request_artifact_id']))
        response_data = json.loads(self.service.artifacts.read(p['response_artifact_id']))
        def blob(label, data, parents):
            return self.service.artifacts.put(canonical(data).encode(), label + '-scoped.json', 'application/json',
                parents + extra_sources.get(label, []),
                {'nature': 'synthetic', 'capture_channel': 'transformation', 'permitted_uses': ['research'],
                 **({'scope': own_scopes[label]} if label in own_scopes else {})})
        context = [plan['id']] + ([] if p['resume_of'] is None else [p['resume_of']])
        request = blob('request', request_data, context)
        response = blob('response', response_data, [request['id']])
        checkpoint = blob('checkpoint', self.domain._checkpoint_document(plan, response_data, request, response),
                          [response['id'], plan['id']])
        payload, parents = self.domain._result_payload(plan, p['input_snapshot'], response_data,
            [request, response, checkpoint], context)
        record = self.service.ledger.append('continuum_study_result', payload, parents)
        return {'record': record, 'result': record['payload']}

    def scope_source(self, scope, title='Scoped numerical provenance'):
        return self.service.record('source', {'title': title, 'content': 'Declared test provenance.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'], 'scope': scope})

    def test_every_original_artifact_scope_is_checked_before_any_bytes_or_worker(self):
        original = self.run_study()
        other = self.service.record('material', {'name': 'Other scoped matrix', 'family': 'PA'})
        wrong = self.scope_source({'material_id': other['id']})
        claim = self.service.operate('register_claim', {'source_id': wrong['id'],
            'text': 'Declared test provenance.', 'scope': {'material_id': other['id']},
            'span': {'start': 0, 'end': len('Declared test provenance.'), 'quote': 'Declared test provenance.'}})['record']
        cases = [(label, {'extra_sources': {label: [wrong['id']]}})
                 for label in ('request', 'response', 'checkpoint')]
        cases += [('claim_ancestor', {'extra_sources': {'checkpoint': [claim['id']]}}),
                  ('artifact_scope', {'own_scopes': {'checkpoint': {'material_id': other['id']}}})]
        calls = len(self.worker.calls)
        for label, kwargs in cases:
            forged = self.scoped_clone(original, **kwargs)
            for operation in ('verify_continuum_study', 'resume_continuum_study'):
                data = {'result_id': forged['record']['id']}
                if operation == 'resume_continuum_study':
                    data['step_budget'] = 10
                with self.subTest(label=label, operation=operation):
                    before = self.service.ledger.list()
                    with patch.object(self.service.artifacts, 'read',
                                      side_effect=AssertionError('Contradictory scope reached artifact bytes')) as read:
                        with self.assertRaisesRegex(ValueError, 'material_id'):
                            self.domain.operate(operation, data)
                        read.assert_not_called()
                    self.assertEqual(self.service.ledger.list(), before)
        self.assertEqual(len(self.worker.calls), calls)

    def test_unknown_plan_grade_cannot_hide_cross_artifact_grade_conflicts(self):
        original = self.run_study()
        grades = [self.service.record('grade', {'name': name, 'material_id': self.ids['material_id'],
                   'supplier': 'Synthetic supplier', 'specification_revision': '1'}) for name in ('Grade A', 'Grade B')]
        sources = [self.scope_source({'grade_id': grade['id']}, grade['payload']['name']) for grade in grades]
        self.assertIsNone(original['result']['scope']['grade_id'])
        calls = len(self.worker.calls)
        for left, right in (sources, sources[::-1]):
            forged = self.scoped_clone(original, extra_sources={'request': [left['id']], 'checkpoint': [right['id']]})
            with self.subTest(first=left['id']):
                with patch.object(self.service.artifacts, 'read',
                                  side_effect=AssertionError('Cross-artifact grade conflict reached bytes')) as read:
                    with self.assertRaisesRegex(ValueError, 'grade_id'):
                        self.domain.operate('verify_continuum_study', {'result_id': forged['record']['id']})
                    read.assert_not_called()
        self.assertEqual(len(self.worker.calls), calls)

    def test_consistent_artifact_grade_provenance_preserves_unknown_declared_scope(self):
        original = self.run_study()
        grade = self.service.record('grade', {'name': 'Consistent optional grade', 'material_id': self.ids['material_id'],
            'supplier': 'Synthetic supplier', 'specification_revision': '1'})
        source = self.scope_source({'grade_id': grade['id']})
        consistent = self.scoped_clone(original, extra_sources={'request': [source['id']], 'checkpoint': [source['id']]})
        verification = self.domain.operate('verify_continuum_study', {'result_id': consistent['record']['id']})
        self.assertEqual(verification['result']['status'], 'verified_computation')
        self.assertIsNone(consistent['result']['scope']['grade_id'])
        self.assertFalse(verification['result']['physical_qualification_established'])

    def test_frozen_definition_and_plan_source_grades_constrain_artifact_ancestry(self):
        grades = [self.service.record('grade', {'name': name, 'material_id': self.ids['material_id'],
            'supplier': 'Synthetic supplier', 'specification_revision': '1'}) for name in ('Definition grade', 'Other grade')]
        sources = [self.scope_source({'grade_id': grade['id']}, grade['payload']['name']) for grade in grades]
        for mode in ('definition', 'plan_source'):
            declaration = self.service.ledger.get(self.ids['plan_id'])['payload']['input_snapshot']
            if mode == 'definition':
                definition = self.service.record('material_definition', {'name': 'Grade-bound continuum definition',
                    'material_id': self.ids['material_id'], 'grade_id': grades[0]['id'],
                    'source_ids': [self.ids['source_id']], 'input_quantities': {}})
                declaration['definition_id'] = definition['id']
            else:
                declaration['source_ids'].append(sources[0]['id'])
            plan = self.domain.record('continuum_study_plan', declaration)
            original = self.domain.operate('run_continuum_study', {'plan_id': plan['id'], 'step_budget': 2})
            self.assertIsNone(original['result']['scope']['grade_id'])
            forged = self.scoped_clone(original, extra_sources={'checkpoint': [sources[1]['id']]})
            calls = len(self.worker.calls)
            with self.subTest(mode=mode):
                with patch.object(self.service.artifacts, 'read',
                                  side_effect=AssertionError('Frozen optional grade conflict reached bytes')) as read:
                    with self.assertRaisesRegex(ValueError, 'grade_id'):
                        self.domain.operate('verify_continuum_study', {'result_id': forged['record']['id']})
                    read.assert_not_called()
                self.assertEqual(len(self.worker.calls), calls)

    def test_resumed_artifact_scope_refuses_before_earlier_prefix_bytes(self):
        first = self.run_study(2)
        resumed = self.domain.operate('resume_continuum_study', {'result_id': first['record']['id'], 'step_budget': 2})
        other = self.service.record('material', {'name': 'Other continuation matrix', 'family': 'PA'})
        source = self.scope_source({'material_id': other['id']})
        forged = self.scoped_clone(resumed, extra_sources={'checkpoint': [source['id']]})
        calls = len(self.worker.calls)
        with patch.object(self.service.artifacts, 'read',
                          side_effect=AssertionError('Contradictory continuation reached earlier prefix bytes')) as read:
            with self.assertRaisesRegex(ValueError, 'material_id'):
                self.domain.operate('verify_continuum_study', {'result_id': forged['record']['id']})
            read.assert_not_called()
        self.assertEqual(len(self.worker.calls), calls)


class ActualInstalledContinuumWorkerTests(unittest.TestCase):
    def test_actual_isolated_installed_worker_and_host_resume_verify(self):
        with tempfile.TemporaryDirectory() as directory:
            service = Service(Path(directory) / 'installed.db')
            ids = seed_continuum_control(service)
            domain = ContinuumResearch(service, NvidiaWorker())
            first = domain.operate('run_continuum_study', ids['run_input'])
            resumed = domain.operate('resume_continuum_study', {'result_id': first['record']['id'], 'step_budget': 128})
            self.assertEqual(first['result']['status'], 'checkpointed')
            self.assertEqual(resumed['result']['status'], 'filled')
            identity = resumed['result']['worker_identity']
            self.assertEqual(identity['solver_code_sha256'], hashlib.sha256(SOURCE.read_bytes()).hexdigest())
            self.assertEqual(identity['versions']['polyforge-nvidia-worker'], '0.1.0')
            verification = domain.operate('verify_continuum_study', {'result_id': resumed['record']['id']})
            self.assertEqual(verification['result']['status'], 'verified_computation')
            self.assertTrue(service.ledger.verify_chain()['valid'])
            self.assertEqual(service.state()['physical_observations'], 0)


if __name__ == '__main__':
    unittest.main()
