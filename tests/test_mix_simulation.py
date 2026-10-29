"""Public formulation/process contracts and actual installed LAMMPS execution."""
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from polyforge.mix_simulation_demo import seed_mix_simulation
from polyforge.server import make_server
from polyforge.service import Service
from polyforge.physics import PARAMETERS

ROOT=Path(__file__).resolve().parents[1]


class MixSimulationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'mix.sqlite3')
        self.ids=seed_mix_simulation(self.s)

    def tearDown(self):self.temp.cleanup()

    def payload(self,key):return deepcopy(self.s.ledger.get(self.ids[key])['payload'])

    def process_input(self,**changes):
        p=self.payload('moulding_plan_id');fields=('name','definition_id','machine_fit_id','inputs','parameter_source_ids','source_ids')
        data={k:p[k] for k in fields};data.update(changes);return data

    def plan_input(self,**changes):
        p=self.payload('plan_id');fields=('name','definition_id','machine_fit_id','representation','force_field_revision','species',
            'interactions','ingredient_bindings','composition_tolerance','parameters','display_mapping','source_ids')
        data={k:p[k] for k in fields};data.update(changes);return data

    def test_seed_and_compile_preserve_exact_formula_machine_and_all_prior_records(self):
        before={r['id']:r['hash'] for r in self.s.ledger.list()}
        self.assertFalse(seed_mix_simulation(self.s)['created'])
        self.assertEqual(before,{r['id']:r['hash'] for r in self.s.ledger.list()})
        compiled=self.s.operate('compile_mix_simulation',{'plan_id':self.ids['plan_id']})['result']
        self.assertEqual(compiled['status'],'ready_for_reference_run')
        self.assertEqual(compiled['atom_count'],14)
        fractions={r['ingredient_id']:r for r in compiled['composition']}
        self.assertAlmostEqual(fractions['resin']['model_mass_fraction'],.85)
        self.assertAlmostEqual(fractions['filler']['model_mass_fraction'],.15)
        self.assertFalse(compiled['representation_equivalence_established'])
        self.assertFalse(compiled['procurement_authorized'])
        self.assertTrue(all(self.s.ledger.get(key)['hash']==value for key,value in before.items()))

    def test_pair_omissions_duplicates_and_unsafe_species_are_rejected_before_worker(self):
        original=self.plan_input()
        variants=[]
        for pairs in (original['interactions'][:-1],original['interactions']+[original['interactions'][0]]):
            variants.append(dict(original,interactions=pairs))
        species=deepcopy(original['species']);species[0]['id']='bad; shell'
        variants.append(dict(original,species=species))
        with patch.object(self.s.mix_simulation.worker,'call',side_effect=AssertionError('invalid plan reached worker')):
            for data in variants:
                with self.subTest(data=data),self.assertRaises(ValueError):self.s.record('molecular_mix_plan',data)

    def test_combined_time_step_scale_and_numeric_overflow_are_rejected(self):
        data=self.plan_input();data['parameters']['dt_tau']=.005
        data['interactions'][0]['epsilon_reduced']=10.
        with self.assertRaisesRegex(ValueError,'time-step'):self.s.record('molecular_mix_plan',data)
        data=self.plan_input();data['species'][0]['mass_reduced']=10**400
        with self.assertRaises(ValueError):self.s.record('molecular_mix_plan',data)

    def test_unknown_si_properties_stay_unknown_and_independent_cooling_is_retained(self):
        data=self.process_input();data['inputs']['density_kg_m3']=None;data['parameter_source_ids']['density_kg_m3']=[]
        plan=self.s.record('moulding_screen_plan',data)
        result=self.s.operate('evaluate_mix_process_screen',{'plan_id':plan['id']})['result']
        self.assertEqual(result['status'],'unresolved_screen')
        self.assertIsNone(result['screen']['metrics']['reynolds_number'])
        self.assertGreater(result['screen']['metrics']['cooling_time_s'],0)
        self.assertFalse(result['molecular_to_SI_mapping_established'])

    def test_known_pressure_failure_survives_unresolved_machine_temperature(self):
        data=self.process_input();data['inputs'].update(pressure_allowance_Pa=1.,melt_temperature_K=None)
        data['parameter_source_ids']['melt_temperature_K']=[]
        plan=self.s.record('moulding_screen_plan',data)
        result=self.s.operate('evaluate_mix_process_screen',{'plan_id':plan['id']})['result']
        self.assertEqual(result['status'],'outside_declared_screen')

    def test_known_shot_or_temperature_mismatch_is_an_outside_context(self):
        for key,value in (('shot_volume_m3',1e-6),('melt_temperature_K',500.)):
            data=self.process_input();data['inputs'][key]=value
            plan=self.s.record('moulding_screen_plan',data)
            result=self.s.operate('evaluate_mix_process_screen',{'plan_id':plan['id']})['result']
            self.assertEqual(result['status'],'outside_declared_screen')

    def test_source_rights_and_explicit_si_parameter_provenance_are_required(self):
        source=self.s.record('source',{'title':'Restricted assumption','origin':'local','content':'Display only',
            'nature':'synthetic','permitted_uses':['display']})
        data=self.process_input();data['parameter_source_ids']['density_kg_m3']=[source['id']]
        with self.assertRaisesRegex(ValueError,'permit'):self.s.record('moulding_screen_plan',data)
        data=self.process_input();data['parameter_source_ids']['density_kg_m3']=[]
        with self.assertRaises(ValueError):self.s.record('moulding_screen_plan',data)

    def test_declared_si_screen_is_independent_from_the_reduced_molecular_units(self):
        result=self.s.operate('evaluate_mix_process_screen',{'plan_id':self.ids['moulding_plan_id']})['result']
        self.assertEqual(result['status'],'within_declared_screen')
        self.assertAlmostEqual(result['screen']['metrics']['pressure_drop_Pa'],36e6)
        self.assertAlmostEqual(result['screen']['metrics']['reynolds_number'],.0075)
        self.assertFalse(result['production_window_established'])
        self.assertFalse(result['molecular_to_SI_mapping_established'])

    def test_source_bound_cross_wlf_card_uses_the_declared_slit_shear_rate(self):
        q=lambda value,unit:{'value':value,'unit':unit}
        values={'D1':1000.,'A1':10.,'A2':100.,'Tref':400.,'tau_star':10000.,'n':.5}
        card=self.s.record('physics_model',{'name':'Uncalibrated Cross-WLF control','model_type':'cross_wlf','nature':'synthetic',
            'parameters':{k:q(v,PARAMETERS['cross_wlf'][k]) for k,v in values.items()},
            'domain':{'temperature':{'min':q(350.,'K'),'max':q(550.,'K')},'shear_rate':{'min':q(0.,'1/s'),'max':q(1e5,'1/s')}},
            'assumptions':['Fictional numerical coefficients, no exact-grade validation.'],'source_ids':[self.ids['source_id']]})
        data=self.process_input();data['inputs']['viscosity_Pa_s']=None;data['parameter_source_ids']['viscosity_Pa_s']=[]
        data.update(viscosity_model_id=card['id'],viscosity_binding_rationale='Declared same-candidate numerical hypothesis only.')
        plan=self.s.record('moulding_screen_plan',data)
        result=self.s.operate('evaluate_mix_process_screen',{'plan_id':plan['id']})['result']
        eta0=1000*math.exp(-10*40/140);expected=eta0/(1+math.sqrt(eta0*4500/10000))
        self.assertAlmostEqual(result['viscosity_calculation']['shear_rate_s1'],4500.)
        self.assertAlmostEqual(result['viscosity_calculation']['value_Pa_s'],expected)
        self.assertIsNone(result['viscosity_calculation']['unresolved_reason'])
        self.assertFalse(result['molecular_to_SI_mapping_established'])
        data['inputs']['melt_temperature_K']=600.
        outside=self.s.record('moulding_screen_plan',data)
        result=self.s.operate('evaluate_mix_process_screen',{'plan_id':outside['id']})['result']
        self.assertIsNone(result['viscosity_calculation']['value_Pa_s'])
        self.assertIsNotNone(result['viscosity_calculation']['unresolved_reason'])
        self.assertIsNone(result['screen']['metrics']['pressure_drop_Pa'])

    @unittest.skipUnless((ROOT/'.workers/nvidia/bin/python').is_file(),'Optional NVIDIA/LAMMPS worker required')
    def test_installed_worker_runs_twenty_public_nodes_with_a_required_held_gate(self):
        server=make_server(self.s.ledger.path,port=0)
        try:
            compiled=server.service.operate('compile_computational_program',{'program_id':self.ids['program_id']})['result']
            self.assertEqual(compiled['status'],'ready',compiled['diagnostics'])
            run=server.workflows.submit(compiled['workflow_plan_id']);deadline=time.monotonic()+90
            while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
                self.assertLess(time.monotonic(),deadline);time.sleep(.05);run=server.workflows.get(run['id'])
            self.assertEqual(run['status'],'succeeded',run)
            self.assertEqual(len(run['nodes']),20)
            def output(stage):
                node=next(row['output_node_id'] for row in compiled['stages'] if row['id']==stage)
                return self.s.ledger.get(run['nodes'][node]['result_record_id'])
            mixture=output('mixture');raw=self.s.mix_simulation._read(mixture)
            self.assertEqual(raw['backend'],'LAMMPS');self.assertEqual(raw['atom_count'],14)
            self.assertTrue(any(any(image) for image in raw['frames'][0]['image_flags']))
            analysis=self.s.mix_simulation._read(output('trajectory'))
            self.assertFalse(analysis['viscosity_inferred']);self.assertFalse(analysis['diffusion_coefficient_inferred'])
            self.assertEqual(analysis['retained_steps'][0],20)
            screening=output('mix_screen')['payload'];self.assertTrue(screening['reference_screen_passed'])
            self.assertFalse(screening['ready_for_toll_review'])
            gate=output('procurement_gate')['payload']
            self.assertIn('molecular_and_process_simulation',gate['blocked_reasons'])
            self.assertEqual(gate['simulation_requirement'],'required')
            self.assertFalse(gate['procurement_authorized'])
            fake=dict(deepcopy(screening),ready_for_toll_review=True)
            copied=self.s.ledger.append('mix_screen_assessment',fake,output('mix_screen')['parents'])
            request=deepcopy(gate['input_snapshot']);request['mix_assessment_id']=copied['id']
            self.assertFalse(self.s.operate('assess_procurement_gate',request)['result']['ready_for_toll_review'])
            self.assertTrue(self.s.ledger.verify_chain()['valid']);self.assertEqual(self.s.state()['physical_observations'],0)
        finally:server.server_close()

    @unittest.skipUnless((ROOT/'.workers/nvidia/bin/python').is_file(),'Optional NVIDIA/LAMMPS worker required')
    def test_valid_reversed_unordered_pairs_remain_equivalent_after_worker_normalization(self):
        data=self.plan_input();data['interactions'].reverse()
        for pair in data['interactions']:pair['species_a'],pair['species_b']=pair['species_b'],pair['species_a']
        plan=self.s.record('molecular_mix_plan',data);compiled=self.s.operate('compile_mix_simulation',{'plan_id':plan['id']})['record']
        run=self.s.operate('run_mix_simulation',{'compilation_id':compiled['id']})['record']
        analysis=self.s.operate('analyze_mix_simulation',{'simulation_id':run['id'],'equilibration_steps':20,'contact_cutoff_sigma':1.2,'max_lag_frames':4})['record']
        process=self.s.operate('evaluate_mix_process_screen',{'plan_id':self.ids['moulding_plan_id']})['record']
        old=self.payload('simulation_policy_id');policy=self.s.record('mix_screen_policy',{
            'name':'Same pair physics in a different declaration order','plan_id':plan['id'],'moulding_plan_id':self.ids['moulding_plan_id'],
            'min_saved_frames':old['min_saved_frames'],'max_temperature_relative_error':old['max_temperature_relative_error'],
            'max_composition_error':old['max_composition_error'],'source_ids':old['source_ids']})
        result=self.s.operate('assess_mix_screen',{'policy_id':policy['id'],'compilation_id':compiled['id'],
            'simulation_id':run['id'],'analysis_id':analysis['id'],'process_screen_id':process['id']})['result']
        self.assertTrue(result['reference_screen_passed']);self.assertFalse(result['ready_for_toll_review'])


if __name__=='__main__':unittest.main()
