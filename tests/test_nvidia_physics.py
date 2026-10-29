"""Actual optional Warp/Newton physics, checked against independent references."""
import math
from pathlib import Path
import unittest

from polyforge.nvidia_worker import NvidiaWorker


ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/nvidia/bin/python'


@unittest.skipUnless(WORKER.is_file(),'Optional NVIDIA worker required; scripts/setup-nvidia.sh')
class NvidiaPhysicsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker=NvidiaWorker(WORKER)

    def call(self,operation,data):
        return self.worker.call(operation,data,timeout=300)

    def thermal(self,**changes):
        data={'device':'cpu','grid_points':33,'length_m':.01,'diffusivity_m2_s':1e-6,
            'dt_s':.01,'steps':400,'base_temperature_K':300.,'amplitude_K':50.,'mode':1,'save_every':40}
        data.update(changes);return self.call('warp_thermal',data)

    def rigid(self,**changes):
        data={'scene':'freefall','device':'cpu','mass_kg':.123,'dimensions_m':[.04,.06,.02],
            'initial_position_m':[.1,-.2,1.],'gravity_m_s2':9.81,'dt_s':.002,'steps':100,'save_every':5}
        data.update(changes);return self.call('newton_reference',data)

    def test_warp_continuous_heat_eigenmode_and_discrete_solution(self):
        result=self.thermal();elapsed=4.;alpha=1e-6;length=.01
        expected=300+50*math.exp(-alpha*(math.pi/length)**2*elapsed)
        self.assertAlmostEqual(result['final_temperature_K'][16],expected,delta=.03)
        self.assertLess(result['validation']['discrete_eigenmode_max_absolute_error_K'],1e-8)
        self.assertEqual(result['backend'],'NVIDIA Warp');self.assertEqual(result['device'],'cpu')
        self.assertEqual(result['nature'],'simulation');self.assertFalse(result['physical_qualification_established'])

    def test_warp_spatial_refinement_reduces_continuous_reference_error(self):
        coarse=self.thermal();fine=self.thermal(grid_points=65,dt_s=.0025,steps=1600,save_every=160)
        self.assertAlmostEqual(coarse['timestamps_s'][-1],fine['timestamps_s'][-1])
        self.assertGreater(coarse['validation']['rmse_K']/fine['validation']['rmse_K'],3.5)

    def test_warp_boundaries_maximum_principle_and_time_axis(self):
        result=self.thermal(steps=7,save_every=3)
        self.assertEqual(result['saved_steps'],[0,3,6,7])
        self.assertEqual(result['timestamps_s'],[0.,.03,.06,.07])
        for row in result['temperature_K']:
            self.assertEqual(row[0],300.);self.assertEqual(row[-1],300.)
            self.assertGreaterEqual(min(row),300.-1e-9);self.assertLessEqual(max(row),350.+1e-9)
        maxima=[max(row) for row in result['temperature_K']]
        self.assertTrue(all(a>=b for a,b in zip(maxima,maxima[1:])))
        self.assertTrue(result['validation']['maximum_principle_satisfied'])

    def test_warp_signed_higher_mode_is_not_clipped_to_the_base_temperature(self):
        result=self.thermal(mode=2,steps=100,save_every=10)
        final=result['final_temperature_K']
        self.assertLess(min(final),300.);self.assertGreater(max(final),300.)
        for i,j in zip(final,reversed(final)):self.assertAlmostEqual(i+j,600.,places=8)
        self.assertLess(result['validation']['discrete_eigenmode_max_absolute_error_K'],1e-8)

    def test_warp_zero_amplitude_is_an_exact_steady_reference(self):
        result=self.thermal(amplitude_K=0,steps=20,save_every=5)
        self.assertTrue(all(value==300. for row in result['temperature_K'] for value in row))
        self.assertEqual(result['validation']['max_absolute_error_K'],0.)

    def test_warp_rejects_unstable_time_step_before_advancing(self):
        with self.assertRaisesRegex(ValueError,'Fourier number'):
            self.thermal(dt_s=.1)

    def test_warp_rejects_nonphysical_or_oversized_requests(self):
        for change in ({'base_temperature_K':10,'amplitude_K':50},{'steps':8193},
            {'save_every':1},{'mode':4,'grid_points':9},{'diffusivity_m2_s':0}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.thermal(**change)

    def test_reference_rejects_unknown_fields_and_arbitrary_code(self):
        with self.assertRaisesRegex(ValueError,'Unsupported thermal'):
            self.thermal(command='echo unsupported')
        with self.assertRaisesRegex(ValueError,'Unsupported rigid'):
            self.rigid(script='arbitrary')
        with self.assertRaisesRegex(ValueError,'Unregistered'):
            self.call('execute_shell',{'command':'true'})

    def test_explicit_cuda_is_never_silently_downgraded_to_cpu(self):
        probe=self.call('probe',{})
        if probe['warp_cuda_available']:
            result=self.thermal(device='cuda',steps=5,save_every=5)
            self.assertTrue(result['device'].startswith('cuda'))
        else:
            with self.assertRaisesRegex(ValueError,'CUDA was requested'):
                self.thermal(device='cuda',steps=5,save_every=5)

    def test_newton_freefall_matches_continuous_gravity_and_integrator_error(self):
        result=self.rigid();pose=result['body_poses_xyzw'][-1];t=.2
        expected=1.-.5*9.81*t*t
        self.assertAlmostEqual(pose[0],.1,places=6);self.assertAlmostEqual(pose[1],-.2,places=6)
        # Symplectic Euler has known g*t*dt/2 position error at this step size.
        self.assertAlmostEqual(pose[2],expected,delta=.0021)
        self.assertLess(result['validation']['semi_implicit_discrete_max_error_m'],2e-6)
        self.assertEqual(result['solver'],'Newton SolverSemiImplicit')
        self.assertFalse(result['collision_safety_established']);self.assertEqual(result['nature'],'simulation')

    def test_newton_half_step_reduces_freefall_position_error(self):
        coarse=self.rigid();fine=self.rigid(dt_s=.001,steps=200,save_every=10)
        expected=1.-.5*9.81*.2*.2
        a=abs(coarse['body_poses_xyzw'][-1][2]-expected);b=abs(fine['body_poses_xyzw'][-1][2]-expected)
        self.assertGreater(a/b,1.9);self.assertLess(a/b,2.1)

    def test_newton_mass_and_inertia_are_the_declared_box_properties(self):
        result=self.rigid(gravity_m_s2=0,steps=5,save_every=5)
        self.assertAlmostEqual(result['effective_mass_kg'],.123,places=7)
        inertia=result['effective_inertia_kg_m2']
        expected=[.123*(.06**2+.02**2)/12,.123*(.04**2+.02**2)/12,.123*(.04**2+.06**2)/12]
        for i,value in enumerate(expected):self.assertAlmostEqual(inertia[i][i],value,delta=1e-10)
        self.assertEqual(result['initial_linear_velocity_m_s'],[0.,0.,0.])

    def test_newton_zero_gravity_and_box_vertices_keep_actual_source_timestamps(self):
        result=self.rigid(gravity_m_s2=0,steps=7,save_every=3)
        self.assertEqual(result['saved_steps'],[0,3,6,7])
        self.assertEqual(result['timestamps_s'],[0.,.006,.012,.014])
        self.assertEqual(len(result['box_vertices_m']),4);self.assertEqual(len(result['triangles']),12)
        for pose in result['body_poses_xyzw']:
            for actual,expected in zip(pose[:3],[.1,-.2,1.]):self.assertAlmostEqual(actual,expected,places=6)
        for vertices in result['box_vertices_m']:
            self.assertEqual(len(vertices),8)
            self.assertAlmostEqual(max(v[2] for v in vertices)-min(v[2] for v in vertices),.02,places=7)

    def test_newton_ground_contact_is_retained_as_an_uncalibrated_reference(self):
        result=self.rigid(scene='part_drop',initial_position_m=[0.,0.,.3],dt_s=.002,steps=500,save_every=20)
        self.assertEqual(result['solver'],'Newton SolverXPBD')
        self.assertTrue(result['validation']['contact_seen_in_saved_frames'])
        self.assertLess(result['validation']['max_observed_ground_penetration_m'],.005)
        self.assertLess(abs(result['validation']['final_lowest_vertex_m']),.005)
        self.assertFalse(result['collision_safety_established'])

    def test_newton_rejects_unbounded_or_inconsistent_references(self):
        for change in ({'mass_kg':0},{'dimensions_m':[.04,-.06,.02]},
            {'scene':'part_drop','initial_position_m':[0.,0.,0.]},{'steps':2001},
            {'steps':1000,'dt_s':.01},{'scene':'engel_controller'}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.rigid(**change)


if __name__=='__main__':unittest.main()
