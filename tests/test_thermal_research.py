"""Independent thermal intersections, timestamp/units and diffusive-window checks."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from polyforge.artifacts import ArtifactStore
from polyforge.ledger import Ledger
from polyforge.thermal_research import ThermalResearch,npt_deck


def q(value,unit):return {'value':value,'unit':unit}


class ThermalResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.ledger=Ledger(Path(self.temp.name)/'ledger.sqlite3');self.store=ArtifactStore(self.ledger)
        self.service=ThermalResearch(self.ledger,self.store)
        self.source=self.ledger.append('source',{'title':'Synthetic thermal controls','content':'Invented numerical controls only.','nature':'synthetic','permitted_uses':['research']})

    def tearDown(self):self.temp.cleanup()

    def artifact(self,value,name='capture.json',nature='synthetic',rights=None,parents=None):
        if not isinstance(value,bytes):value=value.encode() if isinstance(value,str) else json.dumps(value).encode()
        return self.store.put(value,name,'application/json' if name.endswith('.json') else 'text/plain',parents or [self.source['id']],
            {'nature':nature,'permitted_uses':rights or ['research']})

    def protocol(self,**changes):
        coords=self.artifact('water\n3\n    1SOL     OW    1   0.000   0.000   0.000\n    1SOL    HW1    2   0.100   0.000   0.000\n    1SOL    HW2    3   0.000   0.100   0.000\n1 1 1\n','water.gro')
        top=self.artifact('[ system ]\nSynthetic water reference\n','topol.top')
        data={'name':'Explicit NPT verification control','coordinates_artifact_id':coords['id'],'topology_artifact_id':top['id'],
            'force_field_revision':'Invented reference/1','source_ids':[self.source['id']],
            'schedule':[{'temperature':q(300,'K'),'steps':5},{'temperature':q(310,'K'),'steps':5}],
            'pressure':q(100000,'Pa'),'compressibility':q(4.5e-5,'1/bar'),'dt':q(1,'fs'),'seed':42,'profile':'local_verification'}
        data.update(changes);return self.service.operate('compile_thermal_md_protocol',data)

    def density_rows(self,replicas=1,parallel=False,celsius=False):
        lines=['temperature,density,replica']
        for replica in range(replicas):
            offset=(replica-(replicas-1)/2)*.6
            for temperature in list(range(300,350,10))+list(range(360,410,10)):
                slope=.3 if temperature<350 or parallel else .8
                density=1000-slope*(temperature-350)+(offset if temperature<350 else -offset)
                lines.append(f'{temperature-273.15 if celsius else temperature},{density/1000 if celsius else density},r{replica}')
        return '\n'.join(lines)+'\n'

    def density(self,content=None,**changes):
        artifact=self.artifact(content or self.density_rows(),'density.csv')
        data={'artifact_id':artifact['id'],'columns':{'temperature':'temperature','density':'density','replica':'replica'},
              'units':{'temperature':'K','density':'kg/m3'},'direction':'cooling','seed':11,'bootstrap_samples':40}
        data.update(changes);return self.service.operate('analyze_density_temperature',data)

    def trajectory(self,seed=3,replicas=1):
        rng=np.random.default_rng(seed);captures=[]
        # Independent 3D Gaussian increments: expected tracer D = 1e-9 m2/s.
        for replica in range(replicas):
            increments=rng.normal(scale=np.sqrt(2*1e-9*1e-12)*1e9,size=(255,128,3))
            positions=np.concatenate([np.zeros((1,128,3)),np.cumsum(increments,axis=0)])
            captures.append({'id':f'r{replica}','positions':positions.tolist(),'timestamps':list(range(256))})
        return {'replicas':captures,'length_unit':'nm','time_unit':'ps','unwrapped':True}

    def diffusion(self,payload=None,**changes):
        artifact=self.artifact(payload or self.trajectory())
        data={'artifact_id':artifact['id'],'unwrapped':True,'fit_window':{'min':q(4,'ps'),'max':q(20,'ps')},'max_lag':24}
        data.update(changes);return self.service.operate('analyze_diffusion_window',data)

    def test_protocol_retains_exact_decks_inputs_units_and_resource_boundaries(self):
        result=self.protocol()['result'];self.assertEqual(result['status'],'ready');self.assertTrue(result['execution_ready'])
        self.assertEqual(result['pressure_bar'],1);self.assertEqual(result['dt_ps'],.001);self.assertEqual(result['scheduled_duration_ps'],.01)
        deck=self.store.read(result['mdp_decks'][0]['artifact_id'])
        self.assertEqual(hashlib.sha256(deck).hexdigest(),result['mdp_decks'][0]['sha256'])
        self.assertEqual(deck.decode(),npt_deck(300,1,4.5e-5,5,.001,42,False))
        self.assertIn(b'pcoupl = c-rescale',deck);self.assertIn(b'tcoupl = v-rescale',deck)
        self.assertIn(b'continuation = yes',self.store.read(result['mdp_decks'][1]['artifact_id']))
        self.assertFalse(result['equilibration_established']);self.assertEqual(result['nature'],'synthetic')
        self.assertFalse(result['production_authorized'])

    def test_missing_parameters_are_blocked_not_invented_and_external_profile_is_unbound(self):
        result=self.protocol(force_field_revision=None,compressibility=None)['result']
        self.assertEqual(result['status'],'blocked');self.assertFalse(result['execution_ready']);self.assertIsNone(result['compressibility_per_bar'])
        result=self.protocol(profile='external_production',schedule=[{'temperature':q(300,'K'),'steps':200000000}])
        self.assertEqual(result['result']['status'],'prepared_unbound');self.assertIsNone(result['result']['executor'])
        with self.assertRaises(ValueError):self.service.operate('run_thermal_verification',{'protocol_id':result['record']['id']})

    def test_protocol_rejects_unbounded_or_ambiguous_inputs(self):
        for changes in ({'profile':'automatic'},{'schedule':[{'temperature':q(300,'K'),'steps':501}]},{'dt':q(0,'ps')},
                        {'pressure':q(-1,'bar')},{'seed':True},{'compressibility':q(1,'Pa')},{'command':'gmx'}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.protocol(**changes)
        protocol=self.protocol()
        with self.assertRaisesRegex(ValueError,'unbound'):self.service.operate('run_thermal_verification',{'protocol_id':protocol['record']['id']})

    def test_known_two_regime_intersection_and_absolute_temperature_density_conversion(self):
        result=self.density()['result'];self.assertEqual(result['status'],'estimated');self.assertAlmostEqual(result['candidate_temperature']['value'],350,places=9)
        converted=self.density(self.density_rows(celsius=True),units={'temperature':'C','density':'g/cm3'})['result']
        self.assertAlmostEqual(converted['candidate_temperature']['value'],350,places=8)
        self.assertEqual(converted['candidate_temperature']['unit'],'K');self.assertIsNone(converted['interval'])
        self.assertFalse(converted['equilibration_established'])

    def test_compiler_cannot_mark_worker_rejected_parameter_domains_ready(self):
        for changes in ({'schedule':[{'temperature':q(.5,'K'),'steps':5}]},
                        {'pressure':q(1e-7,'bar')},{'compressibility':q(1e-13,'1/bar')}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.protocol(**changes)
        result=self.protocol(schedule=[{'temperature':q(1,'K'),'steps':1}],
            pressure=q(1e-6,'bar'),compressibility=q(1e-12,'1/bar'))['result']
        self.assertEqual(result['status'],'ready')

    def test_explicit_windows_and_independent_declared_replica_uncertainty(self):
        result=self.density(self.density_rows(replicas=2),windows={'low':[q(300,'K'),q(340,'K')],'high':[q(360,'K'),q(400,'K')]})['result']
        self.assertEqual(result['status'],'estimated');self.assertAlmostEqual(result['candidate_temperature']['value'],350)
        self.assertEqual(len(result['replica_ids']),2);self.assertIsNotNone(result['interval'])
        self.assertLessEqual(result['interval']['min'],350);self.assertGreaterEqual(result['interval']['max'],350)

    def test_parallel_insufficient_or_wrong_order_density_regimes_remain_unresolved(self):
        parallel=self.density(self.density_rows(parallel=True))['result'];self.assertEqual(parallel['status'],'unresolved');self.assertIsNone(parallel['candidate_temperature'])
        sparse=self.density('temperature,density,replica\n300,1000,r0\n310,999,r0\n320,998,r0\n')['result']
        self.assertEqual(sparse['status'],'unresolved')
        with self.assertRaises(ValueError):self.density(windows={'low':[q(300,'K'),q(370,'K')],'high':[q(360,'K'),q(400,'K')]})

    def test_missing_density_values_remain_recorded_unknown_rows(self):
        result=self.density(self.density_rows()+'420,,r0\n')['result']
        self.assertEqual(result['status'],'estimated');self.assertEqual(result['missing_rows'],[{'source_row':12,'reason':'Missing temperature or density remains unknown'}])
        self.assertNotIn(12,result['used_source_rows'])

    def test_actual_random_walk_msd_estimates_known_diffusion_with_si_units(self):
        result=self.diffusion()['result'];self.assertEqual(result['status'],'estimated',result['diagnostics'])
        self.assertAlmostEqual(result['diffusion_coefficient']['value']/1e-9,1,delta=.15)
        self.assertEqual(result['diffusion_coefficient']['unit'],'m2/s');self.assertIsNone(result['interval'])
        self.assertEqual(result['uncertainty_status'],'unavailable')

    def test_replica_uncertainty_and_units_are_explicit(self):
        payload=self.trajectory(replicas=3);result=self.diffusion(payload)['result']
        self.assertEqual(result['status'],'estimated',result['diagnostics']);self.assertIsNotNone(result['interval'])
        for replica in payload['replicas']:
            replica['positions']=(np.asarray(replica['positions'])*1e-9).tolist();replica['timestamps']=(np.asarray(replica['timestamps'])*1e-12).tolist()
        payload.update(length_unit='m',time_unit='s')
        converted=self.diffusion(payload)['result']
        self.assertAlmostEqual(result['diffusion_coefficient']['value'],converted['diffusion_coefficient']['value'],places=20)

    def test_ballistic_or_stationary_trajectory_does_not_claim_diffusivity(self):
        for positions in (np.arange(30)[:,None,None]*np.ones((30,3,3)),np.zeros((30,3,3))):
            result=self.diffusion({'positions':positions.tolist(),'timestamps':list(range(30)),'length_unit':'nm','time_unit':'ps','unwrapped':True},max_lag=20)['result']
            self.assertEqual(result['status'],'unresolved');self.assertIsNone(result['diffusion_coefficient'])

    def test_irregular_timestamp_wrapping_or_selection_mismatch_is_rejected(self):
        payload=self.trajectory();payload['replicas'][0]['timestamps'][10]+=.2
        with self.assertRaisesRegex(ValueError,'Irregular'):self.diffusion(payload)
        payload=self.trajectory();payload['unwrapped']=False
        with self.assertRaisesRegex(ValueError,'wrapped'):self.diffusion(payload)
        with self.assertRaises(ValueError):self.diffusion(unwrapped=False)
        with self.assertRaises(ValueError):self.diffusion(atom_indices=[0,0])
        with self.assertRaises(ValueError):self.diffusion(dimensions=[True])

    def test_existing_molrs_curve_is_reused_without_reinventing_time_or_selection(self):
        coefficient=3e-10;times=np.arange(10,dtype=float)
        record=self.ledger.append('trajectory_analysis',{'nature':'simulation','input_snapshot':{'unwrapped':True},
            'curve':{'lag_times':times.tolist(),'mean_squared_displacement':(6*coefficient*1e6*times).tolist(),'time_unit':'ps','value_unit':'nm^2'}},[self.source['id']])
        data={'analysis_id':record['id'],'unwrapped':True,'fit_window':{'min':q(1,'ps'),'max':q(8,'ps')}}
        result=self.service.operate('analyze_diffusion_window',data)['result']
        self.assertEqual(result['status'],'estimated');self.assertAlmostEqual(result['diffusion_coefficient']['value'],coefficient,places=22)
        self.assertTrue(any('caller-declared' in text for text in result['limitations']))
        with self.assertRaises(ValueError):self.service.operate('analyze_diffusion_window',dict(data,dimensions=[0]))

    def test_rights_and_synthetic_ancestry_survive_declared_origin(self):
        artifact=self.artifact(self.density_rows(),'density.csv',rights=['display'])
        before=len(self.ledger.list())
        with self.assertRaises(ValueError):self.service.operate('analyze_density_temperature',{'artifact_id':artifact['id']})
        self.assertEqual(len(self.ledger.list()),before)
        result=self.density(origin='reported')['result'];self.assertEqual(result['nature'],'synthetic')
        self.assertTrue(self.ledger.verify_chain()['valid'])


if __name__=='__main__':unittest.main()
