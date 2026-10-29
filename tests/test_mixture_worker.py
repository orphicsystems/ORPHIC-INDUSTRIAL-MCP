"""Real mixture MD plus independent reduced-unit trajectory invariants."""
from copy import deepcopy
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'workers/nvidia/polyforge_nvidia_worker'
WORKER=ROOT/'.workers/nvidia/bin/python'


def request():
    return {'species':[{'id':'P','role':'polymer','chains':1,'beads_per_chain':4,'mass_reduced':1.},
                       {'id':'F','role':'filler','count':2,'mass_reduced':2.}],
        'interactions':[{'species_a':'P','species_b':'P','epsilon_reduced':1.,'sigma_reduced':1.},
                        {'species_a':'P','species_b':'F','epsilon_reduced':.5,'sigma_reduced':1.},
                        {'species_a':'F','species_b':'F','epsilon_reduced':.8,'sigma_reduced':.9}],
        'steps':20,'save_every':5,'dt_tau':.001,'temperature_reduced':.5,'seed':1234,'device':'cpu'}


BOOTSTRAP='''
from contextlib import redirect_stdout
import json,sys
from pathlib import Path
try:
    import polyforge_nvidia_worker
    polyforge_nvidia_worker.__path__.insert(0,sys.argv[1])
    from polyforge_nvidia_worker.mixtures import run_mixture,analyze_mixture
    data=json.load(sys.stdin)
    with redirect_stdout(sys.stderr):
        if data['operation']=='run_mixture':result=run_mixture(data['input'])
        elif data['operation']=='analyze_mixture':result=analyze_mixture(data['input'])
        else:raise ValueError('Unknown fixed test operation')
    print(json.dumps({'ok':True,'result':result},allow_nan=False))
except Exception as exc:print(json.dumps({'ok':False,'error':str(exc),'error_type':type(exc).__name__}))
'''


def call(operation,data):
    env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    run=subprocess.run([str(WORKER),'-c',BOOTSTRAP,str(SOURCE)],
        input=json.dumps({'operation':operation,'input':data},allow_nan=False),capture_output=True,text=True,env=env,timeout=180)
    if run.returncode:raise AssertionError(run.stderr[-4000:])
    response=json.loads(run.stdout)
    if not response['ok']:raise ValueError(response['error'])
    return response['result']


def analyze(simulation,**changes):
    data={'simulation':simulation,'equilibration_steps':0,'contact_cutoff_sigma':1.15,'max_lag_frames':3}
    data.update(changes)
    return call('analyze_mixture',data)


class MixtureContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('mixture_input_under_test',SOURCE/'mixtures.py')
        cls.module=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.module)

    def reject(self,data,pattern):
        with patch.object(self.module.ctypes,'CDLL',side_effect=AssertionError('Must fail before MPI')):
            with self.assertRaisesRegex(ValueError,pattern):self.module.run_mixture(data)

    def test_pair_table_requires_diagonals_completeness_and_no_reverse_duplicates(self):
        data=request();data['interactions'].pop()
        self.reject(data,'every unordered')
        data=request();data['interactions'][-1]=dict(data['interactions'][1],species_a='F',species_b='P')
        self.reject(data,'Duplicate unordered')
        data=request();data['interactions'][0]['species_a']='unknown'
        self.reject(data,'undeclared')

    def test_safe_species_and_exact_fields_exclude_decks_or_caller_code(self):
        for identity in ('P;run_1000','../P','P\nquit',''):
            data=request();data['species'][0]['id']=identity
            self.reject(data,'safe bounded')
        data=request();data['commands']=['shell forbidden']
        self.reject(data,'exact fixed')
        data=request();data['species'][0]['force_field']='invented real chemistry'
        self.reject(data,'exact fixed')

    def test_composition_bounds_require_polymer_and_at_most128_beads(self):
        data=request();data['species'][0]={'id':'P','role':'filler','count':1,'mass_reduced':1.}
        self.reject(data,'requires a polymer')
        data=request();data['species']=[{'id':'A','role':'polymer','chains':4,'beads_per_chain':16,'mass_reduced':1.},
            {'id':'B','role':'polymer','chains':4,'beads_per_chain':16,'mass_reduced':1.},
            {'id':'F','role':'filler','count':1,'mass_reduced':1.}]
        self.reject(data,'at most128')
        data=request();data['species'][1]['count']=33
        self.reject(data,'bounded integer')

    def test_finite_ranges_and_combined_timestep_screen_are_enforced(self):
        for field,value in (('dt_tau',float('nan')),('temperature_reduced',0.),('seed',900000000),('steps',2001)):
            data=request();data[field]=value
            self.reject(data,'finite|bounded')
        data=request();data['species'][0]['mass_reduced']=.1;data['interactions'][0].update(epsilon_reduced=10.,sigma_reduced=.5)
        self.reject(data,'scaled reference bound')
        data=request();data.update(steps=2000,save_every=1)
        self.reject(data,'257 saved')

    def test_explicit_gpu_request_has_no_cpu_fallback(self):
        data=request();data['device']='cuda'
        self.reject(data,'CPU only')


@unittest.skipUnless(WORKER.is_file(),'Optional LAMMPS/MPICH worker required; scripts/setup-nvidia.sh')
class MixtureRuntimeAndMetricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.input=request();cls.sim=call('run_mixture',cls.input);cls.analysis=analyze(cls.sim)

    def test_actual_composition_bonds_geometry_and_per_bead_energy(self):
        result=self.sim
        self.assertEqual(result['backend'],'LAMMPS');self.assertEqual(result['atom_count'],6)
        self.assertEqual(result['species_ids'],['P']*4+['F']*2)
        self.assertEqual(result['type_ids'],[1]*4+[2]*2)
        self.assertEqual(result['atom_masses_reduced'],[1.]*4+[2.]*2)
        self.assertEqual(result['bonds'],[[0,1],[1,2],[2,3]])
        rg=.97*math.sqrt((4**2-1)/12.)
        self.assertAlmostEqual(self.analysis['chains_by_species']['P']['mean_radius_of_gyration_sigma'][0],rg,places=12)
        self.assertAlmostEqual(self.analysis['chains_by_species']['P']['mean_end_to_end_sigma'][0],2.91,places=12)
        bond=-.5*30.*1.5**2*math.log1p(-(.97/1.5)**2)+4.*(.97**-12-.97**-6)+1.
        cross=.5*(4.*(.99**-12-.99**-6)+1.)
        self.assertAlmostEqual(result['observables'][0]['pe'],(3.*bond+cross)/6.,places=10)
        self.assertAlmostEqual(result['observables'][0]['ke'],.5*(3*6-3)*.5/6.,places=12)
        self.assertTrue(result['validation']['finite']);self.assertLess(result['validation']['max_saved_fene_extension_ratio'],1.)
        self.assertFalse(result['equilibration_established']);self.assertFalse(result['engineering_property_inference'])

    def test_actual_image_flags_preserve_chain_across_pbc_and_id_order(self):
        first=self.sim['frames'][0];length=self.sim['cell_sigma'][0][0]
        self.assertEqual(self.sim['atom_ids'],[1,2,3,4,5,6])
        self.assertEqual([row[0] for row in first['lammps_image_flags'][:4]],[0,1,1,1])
        self.assertGreater(abs(first['positions_sigma'][1][0]-first['positions_sigma'][0][0]),length/2.)
        self.assertAlmostEqual(first['unwrapped_positions_sigma'][1][0]-first['unwrapped_positions_sigma'][0][0],.97,places=12)
        for frame in self.sim['frames']:
            for i in range(6):
                for axis in range(3):
                    value=frame['lammps_positions_sigma'][i][axis]+frame['lammps_image_flags'][i][axis]*length
                    self.assertAlmostEqual(value,frame['unwrapped_positions_sigma'][i][axis],places=12)
        self.assertEqual([frame['step'] for frame in self.sim['frames']],[0,5,10,15,20])

    def test_actual_unlike_pair_coefficient_changes_its_known_initial_energy(self):
        data=request();data['interactions'][1]['epsilon_reduced']=1.
        changed=call('run_mixture',data)
        expected=.5*(4.*(.99**-12-.99**-6)+1.)/6.
        self.assertAlmostEqual(changed['observables'][0]['pe']-self.sim['observables'][0]['pe'],expected,places=11)
        repeated=call('run_mixture',self.input)
        self.assertEqual(repeated['frames'],self.sim['frames'])
        self.assertEqual(repeated['observables'],self.sim['observables'])

    def test_actual_three_species_population_and_heterogeneous_mass(self):
        species=[{'id':'matrix_short','role':'polymer','chains':1,'beads_per_chain':8,'mass_reduced':1.},
                 {'id':'matrix_long','role':'polymer','chains':1,'beads_per_chain':4,'mass_reduced':1.},
                 {'id':'filler','role':'filler','count':2,'mass_reduced':18./17.}]
        interactions=[{'species_a':a['id'],'species_b':b['id'],'epsilon_reduced':.8 if a['id']!=b['id'] and 'filler' in (a['id'],b['id']) else 1.,
                       'sigma_reduced':1.} for i,a in enumerate(species) for b in species[i:]]
        result=call('run_mixture',dict(request(),species=species,interactions=interactions,steps=100,save_every=10,dt_tau=.002,seed=42))
        self.assertEqual(result['atom_count'],14);self.assertEqual(len(result['bonds']),10)
        self.assertEqual(len(result['chain_groups']),2)
        self.assertEqual(result['atom_masses_reduced'][-2:],[18./17.]*2)
        self.assertEqual(len([c for c in result['lammps_commands'] if c.startswith('pair_coeff ')]),6)
        self.assertTrue(result['validation']['finite'])

    def test_contact_denominators_exclude_direct_bonds_and_preserve_filler_unknown_chain_metric(self):
        contacts=self.analysis['contacts'];pairs={(row['species_a'],row['species_b']):row for row in contacts['pairs']}
        self.assertEqual(pairs['P','P']['possible_pair_count'],3)
        self.assertEqual(pairs['P','F']['possible_pair_count'],8)
        self.assertEqual(pairs['P','F']['contact_counts'][0],1)
        self.assertEqual(pairs['P','F']['contact_fractions'][0],1./8.)
        self.assertFalse(contacts['includes_directly_bonded_pairs'])
        self.assertIsNone(self.analysis['chains_by_species']['F']['mean_radius_of_gyration_sigma'])

    def test_controlled_translation_uses_true_unwrapped_msd_across_multiple_cells(self):
        # A constructed numerical fixture, not an additional observed MD run.
        sim=deepcopy(self.sim);length=sim['cell_sigma'][0][0]
        total=2.*length+1.;duration=sim['frames'][-1]['time_tau']
        initial=deepcopy(sim['frames'][0]['unwrapped_positions_sigma'])
        for frame in sim['frames']:
            shift=total*frame['time_tau']/duration
            coordinates=[[point[0]+shift,point[1],point[2]] for point in initial]
            images=[[math.floor(value/length) for value in point] for point in coordinates]
            wrapped=[[value-image*length for value,image in zip(point,flags)] for point,flags in zip(coordinates,images)]
            frame.update(unwrapped_positions_sigma=coordinates,positions_sigma=wrapped,image_flags=images,
                         lammps_positions_sigma=deepcopy(wrapped),lammps_image_flags=deepcopy(images))
        result=analyze(sim,max_lag_frames=4)
        for species in ('P','F'):
            for row in result['msd_by_species'][species]['rows']:
                expected=(total*row['mean_lag_tau']/duration)**2
                self.assertAlmostEqual(row['msd_sigma2'],expected,places=9)
            self.assertAlmostEqual(result['msd_by_species'][species]['rows'][-1]['msd_sigma2'],total**2,places=9)
        self.assertFalse(result['diffusion_coefficient_inferred'])

    def test_independent_demeaned_shear_acf_and_trapezoidal_integral(self):
        sim=deepcopy(self.sim)
        for i,row in enumerate(sim['observables']):row.update(pxy=float(i),pxz=2.*i,pyz=0.)
        stress=analyze(sim)['shear_stress']
        expected=[2.,1.,-1./3.,-2.]
        for actual,value in zip(stress['components']['pxy']['acf'],expected):self.assertAlmostEqual(actual,value)
        average=[10./3.,5./3.,-5./9.,-10./3.]
        for actual,value in zip(stress['mean_shear_acf'],average):self.assertAlmostEqual(actual,value)
        self.assertAlmostEqual(stress['running_reduced_stress_integral'][-1],1./180.,places=12)
        self.assertIsNone(stress['components']['pyz']['normalized_acf'])
        self.assertFalse(stress['viscosity_inferred']);self.assertFalse(stress['volume_or_temperature_prefactor_applied'])

    def test_discard_cut_and_partial_final_frame_do_not_fabricate_equilibration(self):
        short=analyze(self.sim,equilibration_steps=16)
        self.assertEqual(short['retained_steps'],[20]);self.assertEqual(short['effective_max_lag_frames'],0)
        self.assertEqual(short['shear_stress']['status'],'insufficient_retained_frames')
        self.assertFalse(short['equilibration_established'])
        irregular=call('run_mixture',dict(request(),steps=21))
        result=analyze(irregular)
        self.assertEqual(result['retained_steps'],[0,5,10,15,20,21])
        self.assertEqual(result['shear_stress']['status'],'unavailable_nonuniform_saved_times')
        self.assertEqual(result['shear_stress']['running_reduced_stress_integral'],[])
        self.assertNotEqual(result['msd_by_species']['P']['rows'][1]['min_lag_tau'],result['msd_by_species']['P']['rows'][1]['max_lag_tau'])

    def test_analysis_rejects_false_units_shapes_topology_images_and_nonfinite_values(self):
        for defect in ('unit','count','bond','image','time','pressure','mass'):
            sim=deepcopy(self.sim)
            if defect=='unit':sim['units']['position']='m'
            elif defect=='count':sim['species_ids'][0]='F'
            elif defect=='bond':sim['bonds'].append([0,4])
            elif defect=='image':sim['frames'][0]['lammps_image_flags'][1][0]=0
            elif defect=='time':sim['frames'][1]['time_tau']+=.01
            elif defect=='pressure':sim['observables'][0]['pxy']=True
            else:sim['atom_masses_reduced'][0]=2.
            with self.subTest(defect=defect),self.assertRaises(ValueError):analyze(sim)
        with self.assertRaises(ValueError):analyze(self.sim,contact_cutoff_sigma=self.sim['cell_sigma'][0][0]/2.)
        with self.assertRaises(ValueError):analyze(self.sim,equilibration_steps=21)
        with self.assertRaises(ValueError):analyze(self.sim,max_lag_frames=True)


if __name__=='__main__':unittest.main()
