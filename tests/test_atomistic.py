"""Actual LAMMPS and ALCHEMI references checked against independent oracles."""
import importlib.util
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from polyforge.nvidia_worker import NvidiaWorker


ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / '.workers/nvidia/bin/python'
SOURCE = ROOT / 'workers/nvidia/polyforge_nvidia_worker/atomistic.py'


def source_module():
    spec = importlib.util.spec_from_file_location('atomistic_contracts_under_test', SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def neighbor_request(**changes):
    request = {'positions': [[.2, .5, .5], [9.7, .5, .5], [5., .5, .5], [.2, 1., .5]],
        'cell': [[10., 0., 0.], [0., 10., 0.], [0., 0., 10.]],
        'pbc': [True, False, False], 'cutoff': .8, 'length_unit': 'LJ_sigma', 'device': 'cpu'}
    request.update(changes)
    return request


def distance(first, second):
    return math.sqrt(sum((a-b)**2 for a, b in zip(first, second)))


@unittest.skipUnless(WORKER.is_file(), 'Optional NVIDIA/LAMMPS worker required; scripts/setup-nvidia.sh')
class PolymerMDReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = NvidiaWorker(WORKER)
        cls.request = {'chains': 2, 'beads_per_chain': 8, 'steps': 20, 'save_every': 7,
                       'dt_tau': .002, 'temperature_reduced': .5, 'seed': 90210, 'device': 'cpu'}
        cls.result = cls.worker.call('run_polymer_md', cls.request, timeout=120)

    def test_straight_chain_geometry_topology_and_partial_stride_times(self):
        result = self.result
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['backend'], 'LAMMPS')
        self.assertEqual(result['atom_count'], 16)
        self.assertEqual(result['bonds'], [[i, i+1] for i in range(7)]+[[i, i+1] for i in range(8, 15)])
        self.assertEqual([frame['step'] for frame in result['frames']], [0, 7, 14, 20])
        self.assertEqual([frame['time_tau'] for frame in result['frames']], [0., .014, .028, .04])
        expected_rg = .97*math.sqrt((8**2-1)/12.)
        expected_end = .97*(8-1)
        for actual in result['radius_of_gyration_sigma'][0]:
            self.assertAlmostEqual(actual, expected_rg, places=12)
        for actual in result['end_to_end_sigma'][0]:
            self.assertAlmostEqual(actual, expected_end, places=12)
        self.assertEqual(result['units']['position'], 'LJ_sigma')
        self.assertEqual(result['units']['time'], 'LJ_tau')
        self.assertFalse(result['equilibration_established'])
        self.assertFalse(result['engineering_property_inference'])
        self.assertFalse(result['physical_qualification_established'])
        self.assertFalse(result['machine_write_enabled'])
        self.assertFalse(result['kokkos_enabled'])

    def test_initial_fene_wca_and_kinetic_energies_are_per_bead(self):
        # At t=0 there are fourteen identical FENE/WCA bonds and no other
        # interactions inside the WCA cutoff: 2*0.97 exceeds 2**(1/6).
        r, spring, extension = .97, 30., 1.5
        bond_energy = -.5*spring*extension**2*math.log1p(-(r/extension)**2)
        bond_energy += 4.*(r**-12-r**-6)+1.
        expected_pe_per_bead = 14.*bond_energy/16.
        initial = self.result['observables'][0]
        self.assertAlmostEqual(initial['pe'], expected_pe_per_bead, places=11)
        self.assertAlmostEqual(initial['temp'], .5, places=12)
        # Translational degrees of freedom remove the three COM modes.
        expected_ke_per_bead = .5*(3*16-3)*initial['temp']/16.
        self.assertAlmostEqual(initial['ke'], expected_ke_per_bead, places=12)
        self.assertAlmostEqual(initial['etotal'], initial['pe']+initial['ke'], places=12)
        self.assertIn('per-bead', self.result['observable_normalization'])

    def test_saved_configurations_are_finite_and_within_fene_extension(self):
        result = self.result
        lengths = [result['cell_sigma'][axis][axis] for axis in range(3)]
        maximum = 0.
        for frame in result['frames']:
            self.assertEqual(len(frame['positions_sigma']), result['atom_count'])
            self.assertTrue(all(math.isfinite(value) for point in frame['positions_sigma'] for value in point))
            for first, second in result['bonds']:
                delta = [frame['positions_sigma'][second][axis]-frame['positions_sigma'][first][axis]
                         for axis in range(3)]
                # The independent saved-frame check uses the known large cell;
                # every valid FENE bond is shorter than its half-cell lengths.
                delta = [value-length*round(value/length) for value, length in zip(delta, lengths)]
                maximum = max(maximum, math.sqrt(sum(value*value for value in delta)))
        self.assertLess(maximum, 1.5)
        self.assertAlmostEqual(result['validation']['max_bond_length_sigma'], maximum, places=12)
        self.assertEqual(result['validation']['fene_extension_limit_sigma'], 1.5)
        for row in result['observables']:
            self.assertTrue(all(math.isfinite(row[key]) for key in ('temp', 'pe', 'ke', 'etotal', 'press')))
            self.assertAlmostEqual(row['etotal'], row['pe']+row['ke'], places=11)
        self.assertEqual(len(result['radius_of_gyration_sigma']), len(result['frames']))
        self.assertEqual(len(result['end_to_end_sigma']), len(result['frames']))
        self.assertTrue(all(value > 0. for rows in result['radius_of_gyration_sigma'] for value in rows))

    def test_fixed_seed_reproduces_the_actual_reference_trajectory(self):
        repeated = self.worker.call('run_polymer_md', self.request, timeout=120)
        self.assertEqual(repeated['frames'], self.result['frames'])
        self.assertEqual(repeated['observables'], self.result['observables'])
        self.assertEqual(repeated['radius_of_gyration_sigma'], self.result['radius_of_gyration_sigma'])
        self.assertEqual(repeated['mpi_runtime'], self.result['mpi_runtime'])
        self.assertEqual(repeated['versions']['lammps'], '2025.7.22.4.0')
        self.assertEqual(repeated['mpi_runtime']['version'], '5.0.2')
        self.assertEqual(len(repeated['mpi_runtime']['library_sha256']), 64)

    def test_unsupported_decks_chemistry_and_unbounded_inputs_fail_before_runtime(self):
        module = source_module()
        invalid = [{'commands': ['shell forbidden']}, {'deck_path': '/tmp/arbitrary.in'},
                   {'force_field': 'unassigned real polymer'}, {'chains': 5}, {'beads_per_chain': 1},
                   {'steps': 2001}, {'steps': 2000, 'save_every': 1}, {'dt_tau': 0.},
                   {'temperature_reduced': float('nan')}, {'seed': 0}, {'seed': True}, {'seed': 900000000}]
        for changes in invalid:
            with self.subTest(changes=changes), patch.object(module.ctypes, 'CDLL', side_effect=AssertionError('Must reject before MPI')):
                with self.assertRaises(ValueError):
                    module.run_polymer(dict(self.request, **changes))

    def test_highest_supported_seed_and_explicit_cuda_kokkos_boundary(self):
        result = self.worker.call('run_polymer_md', {'chains': 1, 'beads_per_chain': 2,
            'steps': 1, 'save_every': 1, 'seed': 899999999}, timeout=120)
        self.assertEqual(result['model']['seed'], 899999999)
        self.assertEqual(result['atom_count'], 2)
        self.assertEqual(result['frames'][-1]['step'], 1)
        for device in ('cuda', 'kokkos'):
            with self.assertRaisesRegex(ValueError, 'CPU only.*CUDA/Kokkos'):
                self.worker.call('run_polymer_md', dict(self.request, device=device), timeout=60)


@unittest.skipUnless(WORKER.is_file(), 'Optional NVIDIA/ALCHEMI worker required; scripts/setup-nvidia.sh')
class AlchemiNeighborReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = NvidiaWorker(WORKER)
        cls.request = neighbor_request()
        cls.result = cls.worker.call('analyze_atomistic_neighbors', cls.request, timeout=120)

    def test_periodic_triangle_graph_shifts_and_csr_are_independently_known(self):
        result = self.result
        # Node 1 wraps through the x face; nodes 0,1,3 form a .5,.5,sqrt(.5)
        # triangle, while node 2 remains isolated. There are no chemical bonds.
        expected = [[0, 1], [0, 3], [1, 0], [1, 3], [3, 0], [3, 1]]
        shifts = [[-1, 0, 0], [0, 0, 0], [1, 0, 0], [1, 0, 0], [0, 0, 0], [-1, 0, 0]]
        self.assertEqual(result['directed_pairs'], expected)
        self.assertEqual(result['periodic_shifts'], shifts)
        self.assertEqual(result['neighbor_ptr'], [0, 2, 4, 4, 6])
        self.assertEqual(result['directed_pair_count'], 6)
        self.assertEqual(result['undirected_pair_count'], 3)
        for (first, second), shift in zip(result['directed_pairs'], result['periodic_shifts']):
            shifted = [self.request['positions'][second][axis]+10.*shift[axis] for axis in range(3)]
            actual = distance(self.request['positions'][first], shifted)
            self.assertAlmostEqual(actual, math.sqrt(.5) if {first, second} == {1, 3} else .5, places=12)
        self.assertEqual(result['backend'], 'NVIDIA ALCHEMI Toolkit-Ops')
        self.assertEqual(result['versions']['nvalchemi-toolkit-ops'], '0.5.0')
        self.assertFalse(result['engineering_property_inference'])
        self.assertFalse(result['physical_qualification_established'])

    def test_nonperiodic_graph_removes_wrapped_edges(self):
        result = self.worker.call('analyze_atomistic_neighbors', neighbor_request(pbc=[False, False, False]), timeout=120)
        self.assertEqual(result['directed_pairs'], [[0, 3], [3, 0]])
        self.assertEqual(result['neighbor_ptr'], [0, 1, 1, 1, 2])
        self.assertEqual(result['periodic_shifts'], [[0, 0, 0], [0, 0, 0]])

    def test_strict_cutoff_and_distinct_coincident_particles_remain_geometric(self):
        request = neighbor_request(positions=[[0., 0., 0.], [1., 0., 0.], [.5, 0., 0.]],
                                   pbc=[False, False, False], cutoff=1.)
        result = self.worker.call('analyze_atomistic_neighbors', request, timeout=120)
        self.assertEqual(result['directed_pairs'], [[0, 2], [1, 2], [2, 0], [2, 1]])
        self.assertNotIn([0, 1], result['directed_pairs'])
        request['positions'] = [[0., 0., 0.], [0., 0., 0.], [2., 0., 0.]]
        result = self.worker.call('analyze_atomistic_neighbors', request, timeout=120)
        self.assertEqual(result['directed_pairs'], [[0, 1], [1, 0]])
        self.assertTrue(all(first != second for first, second in result['directed_pairs']))

    def test_half_cell_cutoff_applies_only_to_periodic_axes(self):
        for cutoff in (5., 5.1):
            with self.assertRaisesRegex(ValueError, 'below half'):
                self.worker.call('analyze_atomistic_neighbors', neighbor_request(cutoff=cutoff), timeout=120)
        result = self.worker.call('analyze_atomistic_neighbors', neighbor_request(pbc=[False, False, False], cutoff=10.), timeout=120)
        self.assertEqual(result['directed_pair_count'], 12)
        self.assertEqual(result['undirected_pair_count'], 6)

    def test_cardinality_finiteness_cell_units_and_unknown_fields_are_bounded(self):
        requests = [neighbor_request(positions=[[0., 0., 0.]]),
            neighbor_request(positions=[[0., 0., 0.]]*129),
            neighbor_request(positions=[[True, 0., 0.], [1., 0., 0.]]),
            neighbor_request(cell=[[10., .1, 0.], [0., 10., 0.], [0., 0., 10.]]),
            neighbor_request(pbc=[1, 0, 0]), neighbor_request(length_unit='unknown'),
            neighbor_request(commands=['forbidden'])]
        for request in requests:
            with self.subTest(request=request), self.assertRaises(ValueError):
                self.worker.call('analyze_atomistic_neighbors', request, timeout=120)
        # Nonfinite numbers are rejected at the public JSON boundary itself.
        with self.assertRaises(ValueError):
            self.worker.call('analyze_atomistic_neighbors', neighbor_request(cutoff=float('inf')), timeout=120)

    def test_explicit_cuda_does_not_fall_back_to_cpu(self):
        with self.assertRaisesRegex(ValueError, 'CUDA.*unavailable'):
            self.worker.call('analyze_atomistic_neighbors', neighbor_request(device='cuda'), timeout=120)


if __name__ == '__main__':
    unittest.main()
