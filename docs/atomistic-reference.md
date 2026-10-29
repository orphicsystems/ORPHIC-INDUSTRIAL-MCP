# Coarse-grained MD and ALCHEMI neighbour references

The isolated NVIDIA worker exposes two distinct numerical operations:
`run_polymer_md` runs actual LAMMPS bead-spring dynamics, and
`analyze_atomistic_neighbors` runs the actual NVIDIA ALCHEMI Toolkit-Ops
neighbour-list implementation. The pinned CPU profile uses LAMMPS
2025.7.22.4.0, MPICH 5.0.2 and `nvalchemi-toolkit-ops` 0.5.0.

These are numerical reference workflows. The beads have no assigned chemical
atom identities, commercial polymer grade, force-field mapping or physical unit
calibration. A geometric neighbour list has no learned interatomic potential or
energy model. Neither operation derives Cross-WLF coefficients, viscosity,
crystallization kinetics, strength, fibre orientation, process windows or
warpage. Equilibration and engineering-property inference remain explicitly
unestablished.

## Run the fixed polymer reference

```python
from polyforge.nvidia_worker import NvidiaWorker

worker = NvidiaWorker()
result = worker.call("run_polymer_md", {
    "chains": 2, "beads_per_chain": 8,
    "steps": 20, "save_every": 7,
    "dt_tau": 0.002, "temperature_reduced": 0.5,
    "seed": 90210, "device": "cpu",
}, timeout=120)
```

Install the prepared environment with `scripts/setup-nvidia.sh`; source
`scripts/env.sh` for its configured interpreter and cache paths.
`POLYFORGE_NVIDIA_PYTHON` can select a compatible prepared interpreter. Direct
worker calls return results without independently appending ledger records;
retained research must keep its exact input/source context and original outputs
through the core service.

| Input | Supported range; default |
| --- | --- |
| `chains` | Integer 1–4; 2 |
| `beads_per_chain` | Integer 2–16; 8 |
| `steps` | Integer 1–2000; 100 |
| `save_every` | Integer 1–`steps`; 10, with at most 257 saved frames |
| `dt_tau` | 1e-5–0.005 reduced time units; 0.002 |
| `temperature_reduced` | 0.05–2 in ε/kB; 0.5 |
| `seed` | Integer 1–899999999; 42 |
| `device` | Exactly `cpu`; CPU is the default |

If `steps` is below 10, explicitly choose a valid `save_every`. The saved-frame
budget is `ceil(steps/save_every)+1`, including the initial and final states.
For 20 steps and stride 7, frames are steps 0, 7, 14 and 20; times are 0, 0.014,
0.028 and 0.04 τ. No interpolated frame or invented sampling time is added.

The upper seed bound reserves `seed+1` for the Langevin thermostat while keeping
both seeds inside LAMMPS's supported Marsaglia random-generator range. The
runtime loads the pinned environment's `libmpi.so.12`, with its package version
and library SHA-256 in the result. It does not select an arbitrary system MPI.

## Model, geometry and observables

The fixed Kremer–Grest style reference has reduced bead mass 1, shifted
Weeks–Chandler–Andersen nonbonded repulsion with ε=σ=1 and cutoff 2^(1/6) σ,
and FENE bonds with spring constant 30 ε/σ² and extension limit 1.5 σ. The
LAMMPS FENE bond also supplies bonded WCA repulsion; `special_bonds fene` avoids
double-counting the directly bonded pair interaction. The exact generated
LAMMPS commands are returned for inspection.

Each chain starts straight, with spacing 0.97 σ and a separate chain position
in a cubic periodic box. Gaussian initial velocities remove centre-of-mass
momentum. NVE integration is coupled to a Langevin thermostat with damping
1 τ and zero net thermostat force. These choices are fixed reference parameters,
not fitted chemistry or a prepared manufacturing melt.

`polyforge.coarse_grained_md/0.1` returns bead/bond counts, the periodic cell,
zero-based bond indices, wrapped saved coordinates, recorded steps/time,
thermodynamic observables, per-chain radius of gyration/end-to-end distance,
model/command declarations, runtime identity, elapsed time and diagnostics.
Chain geometry analysis unwraps successive bonded displacements with the
minimum-image convention. Initial geometry has independent exact checks:

```text
Rg = 0.97 * sqrt((beads_per_chain² - 1) / 12) sigma
end-to-end = 0.97 * (beads_per_chain - 1) sigma
bonds = chains * (beads_per_chain - 1)
```

LAMMPS `units lj` normalizes `pe`, `ke` and `etotal` as **per-bead energies**
in ε. They are not the total energy of all chains. Initial kinetic energy per
bead is `0.5 * (3N-3) * temperature / N`, with three centre-of-mass translational
degrees of freedom removed. Temperature is in ε/kB, pressure in ε/σ³, positions
in σ and time in τ. A physical conversion requires an independently justified
mapping of σ, ε and bead mass; it is not inferred from a polymer family name.

The worker checks finite coordinates/observables and maximum bond length across
saved configurations against 1.5 σ. This saved-frame diagnostic does not inspect
every unsaved intermediate configuration or prove equilibration. Scalar pressure,
finite energy and a short stable trajectory are not viscosity estimates or
engineering validation. The return flags include `equilibration_established:
false`, `engineering_property_inference: false` and
`physical_qualification_established: false`.

No external deck, shell/LAMMPS command list, caller force field, chemistry or
arbitrary file path is accepted. Explicit CUDA/Kokkos requests fail; the result
reports `kokkos_enabled: false` even if the installed LAMMPS distribution contains
that optional package. CPU execution is not a GPU throughput or real-time claim.

## Compute a geometric neighbour graph

```python
graph = worker.call("analyze_atomistic_neighbors", {
    "positions": [[0.2, 0.5, 0.5], [9.7, 0.5, 0.5],
                  [5.0, 0.5, 0.5], [0.2, 1.0, 0.5]],
    "cell": [[10.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 10.0]],
    "pbc": [True, False, False],
    "cutoff": 0.8, "length_unit": "LJ_sigma", "device": "cpu",
}, timeout=120)
```

All six input fields are required. Supply 2–128 three-dimensional positions,
an explicit positive orthorhombic 3×3 cell, three boolean periodicity flags,
positive cutoff, source length unit and device. Positions are finite bounded
coordinates; no automatic wrapping or unit conversion changes the original
input. Supported length labels are `LJ_sigma`, `m`, `nm` and `angstrom`.
Coordinates, cell and cutoff must share the declared unit. Coordinates are
bounded to ±1e6, cell diagonals to 1e-12–1e6, and cutoff to 1e-12–1e6 in that
unit. Off-diagonals must be zero; triclinic cells are not supported. Along each
periodic axis, the absolute coordinate divided by cell length must not exceed
1e6 image cells. Source coordinates may lie outside the primary cell within
those bounds; returned integer shifts preserve their original placement.

For each periodic axis, cutoff must be **strictly below half its cell length**.
That restriction does not apply to nonperiodic axes. The operation calls
`nvalchemiops.torch.neighbors.neighbor_list` with float64 coordinates and the
bounded `naive` method. It independently compares the returned directed graph
with an exhaustive minimum-image distance calculation, including strict
`distance < cutoff` semantics, and verifies the reported image shifts.

The example has a triangle among nodes 0, 1 and 3, with node 2 isolated: six
directed pairs, three undirected pairs and CSR pointers `[0, 2, 4, 4, 6]`.
Turning periodicity off leaves only the 0↔3 pair. A pair exactly at cutoff is
excluded. Distinct coincident particles can be geometric neighbours; that does
not establish a viable force-field configuration or chemical bond.

`polyforge.atomistic_neighbors/0.1` returns sorted directed pairs, matching
integer periodic shifts, neighbour pointers, directed/undirected counts, source
unit/cutoff and validation/runtime identity. A shift applies to the second
particle: `displacement = position[j] - position[i] + shift @ cell`. Every
non-self pair appears in both directions. Bonded neighbours are included; no
chemical bond/exclusion table is inferred. The graph supplies neither forces nor
an interatomic potential.

CPU is the selected tested device. An explicit CUDA request fails when Torch
CUDA is unavailable; it never silently changes to CPU. Unknown fields, nonfinite
values, invalid units/cells, excessive cardinality and invalid periodic cutoffs
are rejected.

## Focused checks

```sh
source scripts/env.sh
python -m unittest discover -s tests -p test_atomistic.py -v
```

The focused tests run actual public worker operations and independently check
initial chain geometry, bead/bond counts, partial-stride time records, FENE/WCA
and kinetic per-bead normalization, saved-frame finiteness/bond bounds,
deterministic seed reproduction, the highest valid random seed, forbidden inputs
and the CPU/Kokkos boundary. ALCHEMI tests use analytically known periodic and
nonperiodic graphs, image shifts/CSR, exact cutoff/coincident-particle semantics,
half-cell/cardinality/finite/schema checks and explicit CUDA failure.

See [NVIDIA platform](nvidia-platform.md), [the separate viscosity
learner](nvidia-rheology.md) and [resource assessment](nvidia-resource-assessment.md)
for the broader execution and interpretation boundaries.
