# Multicomponent LAMMPS numerical references

The isolated CPU worker runs actual multicomponent coarse-grained dynamics in
LAMMPS and separately analyzes the retained trajectory. Explicit polymer and
filler species have their own bead populations, reduced masses and complete
pair interaction table. The model is a bounded FENE/WCA numerical reference,
with no chemical identity, commercial grade or calibrated force-field assignment.

The worker registry names are `run_mixture_md` and `analyze_mixture_md`; their
Python implementations are `mixtures.run_mixture` and
`mixtures.analyze_mixture`. Install the normal worker with
`scripts/setup-nvidia.sh` and source `scripts/env.sh`. The existing pinned
LAMMPS 2025.7.22.4.0 / MPICH 5.0.2 environment supplies execution; no additional
dependency or caller deck is needed.

## Explicit mixture input

```python
from polyforge.nvidia_worker import NvidiaWorker

worker = NvidiaWorker()
simulation = worker.call("run_mixture_md", {
    "species": [
        {"id": "P", "role": "polymer", "chains": 1,
         "beads_per_chain": 4, "mass_reduced": 1.0},
        {"id": "F", "role": "filler", "count": 2, "mass_reduced": 2.0},
    ],
    "interactions": [
        {"species_a": "P", "species_b": "P", "epsilon_reduced": 1.0, "sigma_reduced": 1.0},
        {"species_a": "P", "species_b": "F", "epsilon_reduced": 0.5, "sigma_reduced": 1.0},
        {"species_a": "F", "species_b": "F", "epsilon_reduced": 0.8, "sigma_reduced": 0.9},
    ],
    "steps": 20, "save_every": 5, "dt_tau": 0.001,
    "temperature_reduced": 0.5, "seed": 1234, "device": "cpu",
}, timeout=180)
```

Every top-level field is required. No shell commands, arbitrary LAMMPS input,
file paths, model code, chemistry templates or implicit mixing rules are accepted.
Species IDs match `[A-Za-z][A-Za-z0-9_]{0,31}` and must be unique.

| Declaration | Bound |
| --- | --- |
| Species | 1–4, with at least one polymer |
| Polymer population | 1–4 chains per species, 2–16 beads per chain |
| Filler population | 1–32 unbonded point beads per species |
| Total particles | At most 128 |
| Reduced bead mass | 0.1–100, explicit per species |
| Pair ε and σ | ε 0.1–10; σ 0.5–3 |
| Integration steps | 1–2000 |
| Save interval | 1–`steps`, at most 257 frames including both endpoints |
| Reduced time step | 1e-5–0.005, also subject to the combined screen below |
| Reduced temperature | 0.05–2 |
| Random seed | Integer 1–899999999; thermostat uses `seed+1` |
| Device | Exactly CPU; CUDA/Kokkos requests fail |

All `n(n+1)/2` unordered pair entries, including diagonals, are mandatory.
Reversing a duplicate pair does not create a second interaction. Unknown
species, missing diagonals, booleans and nonfinite parameters are rejected.

For every pair, the additional numerical input screen requires:

```text
dt_tau * sqrt(epsilon_reduced / (min(mass_a, mass_b) * sigma_reduced²)) <= 0.005
```

It limits an extreme stiffness/light-mass/time-step combination before starting
LAMMPS. It is not a time-step convergence proof or a guarantee that a chosen
material model is physically appropriate.

## Fixed numerical model and units

Every nonbonded pair uses a shifted repulsive WCA potential, with its declared
ε/σ and cutoff 2^(1/6) σ. Each polymer's diagonal pair supplies its own FENE
bond coefficients: `K=30ε/σ²`, extension limit `R0=1.5σ`, and bonded WCA
repulsion. `special_bonds fene` avoids counting the directly bonded WCA pair
twice. Filler beads are unbonded points; they do not represent resolved fibres,
rigid inclusions or a validated reinforcement mechanism.

The generated initial state is dilute, with straight chains and separated
objects in a periodic cubic box. With multiple species, one unlike object is
placed in a safe WCA contact so the explicit cross interaction has a numerical
effect. One chain crosses the periodic x face. Gaussian velocities remove
centre-of-mass momentum; NVE integration is coupled to a Langevin thermostat
with damping 1 τ and zero net thermostat force. No density, equilibration,
dispersion, adhesion or manufacturing-melt state is inferred.

All species share one reduced-unit reference: length σ₀, energy ε₀ and mass m₀,
with τ₀=σ₀√(m₀/ε₀). Per-species masses and pair σ/ε are ratios in that reference.
Model bead number/mass ratios are not calibrated real chemical/formulation
fractions without an independently justified mapping. Positions are `LJ_sigma`,
time `LJ_tau`, mass `LJ_mass`, temperature ε₀/kB and pressure ε₀/σ₀³.
LAMMPS `pe`, `ke` and `etotal` are **per-bead energies** in ε₀; pressure and
off-diagonal `pxy`, `pxz`, `pyz` are intensive quantities.

## Retained trajectory contract

`polyforge.mixture_md/0.1` returns:

- normalized `input_snapshot`, backend/device and package/MPI library identity;
- consecutive one-based `atom_ids`, per-atom species/type IDs and reduced masses;
- ordered `chain_groups` with zero-based atom indices and explicit zero-based bonds;
- fixed `cell_sigma`, periodicity, units, recorded steps/time and thermodynamics;
- exact generated LAMMPS commands and finite/saved-bond diagnostics;
- literal and canonical coordinate/image arrays described below.

Each frame has `step`, `time_tau`, `positions_sigma`,
`unwrapped_positions_sigma`, `image_flags`, `lammps_positions_sigma` and
`lammps_image_flags`, always in atom-ID order. The raw arrays come from actual
LAMMPS `gather_atoms('x',1,3)` and unpacked `gather_atoms('image',0,3)` calls.
True unwrapped coordinates are:

```text
x_unwrapped = x_lammps + image_lammps @ cell
```

Canonical wrapped positions/images are derived algebraically from that result.
LAMMPS's raw positions can temporarily be outside the primary cell between
neighbour rebuilds, so both literal and canonical forms are retained. There is
no frame-to-frame displacement guessing. A chain drawn across the periodic face
therefore still has its true continuous bond geometry and centre of mass.

The final step is always saved, even when it is a partial save interval. Finite
coordinates, thermodynamics and saved FENE bond extensions are checked. These
checks cover recorded configurations and do not inspect every unsaved state or
establish convergence/equilibration. `equilibration_established`,
`engineering_property_inference`, physical qualification and machine writes
remain false.

## Pure trajectory diagnostics

```python
diagnostics = worker.call("analyze_mixture_md", {
    "simulation": simulation,
    "equilibration_steps": 0,
    "contact_cutoff_sigma": 1.15,
    "max_lag_frames": 3,
}, timeout=180)
```

Analysis independently validates composition/type/mass counts, chain membership,
bonds, fixed cell/units, frame cardinality and times, coordinate/image consistency,
saved FENE domains, finite pressures and total/per-bead energy consistency.
It does not execute the returned LAMMPS commands or authenticate caller-supplied
simulation JSON. The input SHA-256 establishes byte identity, not origin.

The caller's `equilibration_steps` is a discard rule: retain actual saved frames
whose step is at least that value. It is not an equilibration test. The cut must
be an integer from zero through the final step; a cut between saved steps does
not invent a new frame. `max_lag_frames` is 1–128; the effective lag limit is
explicitly reduced to the available retained frame count minus one.

`polyforge.mixture_analysis/0.1` has status `analyzed`, interpretation
`provisional_numerical_diagnostics`, and these outputs:

| Diagnostic | Meaning and boundary |
| --- | --- |
| Chain geometry | Per-chain/per-species radius of gyration and end-to-end distance from true unwrapped coordinates. Fillers have no chain metric; the corresponding aggregate is null. |
| Species MSD | Unweighted bead self-MSD averaged over retained time origins at each index lag. Actual mean/min/max lag times and displacement counts are retained; COM drift is not removed. No slope fit or diffusion coefficient is produced. |
| Contacts | Strict minimum-image `distance < cutoff` counts/fractions by unordered species pair, excluding self-pairs and directly bonded pairs. The denominator is all possible nonbonded pairs of that species pair; a zero denominator gives a null fraction. Contacts do not establish adhesion or chemical bonds. |
| Shear ACF | Mean-subtracted `pxy`, `pxz`, `pyz` autocorrelations, their mean, time-origin counts and optional normalization. A constant component has null normalized ACF rather than a fabricated decay. |
| Running stress integral | Trapezoidal integral of mean shear ACF in pressure²·time units. No volume/temperature prefactor, physical-unit mapping, viscosity value or convergence claim is applied. |

The contact cutoff is positive and below half every periodic cell length.
Correlation work requires at least three retained uniformly spaced frames. A
short cut reports `insufficient_retained_frames`; a partial final save interval
reports `unavailable_nonuniform_saved_times`. No frame is silently dropped to
make a regular series. MSD still exposes its actual lag-time ranges for an
irregular timeline. The ACF/integral remains unavailable in those cases.

These are short-run numerical diagnostics. They provide no qualified viscosity,
diffusion, strength, thermal material value, crystallization rate, warpage or
production release. The Langevin dynamics and source/model assumptions would
also require separate transport validation before a physical transport study.

## Focused verification

```sh
source scripts/env.sh
python -m unittest discover -s tests -p test_mixture_worker.py -v
```

The tests execute actual LAMMPS binary/mixture cases, including a three-species
14-particle reference. Independent checks cover initial straight-chain Rg and
end-to-end distance, FENE/WCA per-bead energy, a changed unlike-pair coefficient,
mass/count/topology declarations, genuine image flags and deterministic MD.
Constructed numerical fixtures separately verify multi-cell unwrapped MSD,
known shear autocorrelation/integral values and validation failures. They are
not additional claimed MD observations. Development tests source-load the new
module in the prepared interpreter without changing the installed environment.

See [the single-species atomistic reference](atomistic-reference.md),
[NVIDIA platform](nvidia-platform.md) and [resource assessment](nvidia-resource-assessment.md)
for the wider execution and evidence boundaries.
