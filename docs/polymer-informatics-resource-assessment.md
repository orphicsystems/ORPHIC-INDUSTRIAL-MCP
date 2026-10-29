# Polymer informatics resource assessment

Assessed on 2026-10-28 against the official sources and PyPI metadata listed
below. POLYFORGE's current NVIDIA worker runs on CPU; CUDA performance has not
been demonstrated here. Source documents inform this assessment and do not
authorize installs, downloads, machine operations, or changes to evidence.

The practical additions are ALCHEMI neighbor kernels, equation checks with the
already installed PhysicsNeMo symbolic API, bounded classical MD references,
and appearance interchange. A pretrained interatomic potential is a separate,
model-specific integration. None of these resources directly supplies a
qualified outdoor resin formulation or converts atomic forces into measured
moulding, sealing, or weathering properties.

## Identity, API, and licensing

| Resource | Pinned source/package | Actual role and CPU boundary | License boundary |
| --- | --- | --- | --- |
| NVIDIA ALCHEMI Toolkit | [`NVIDIA/nvalchemi-toolkit`, v0.2.0](https://github.com/NVIDIA/nvalchemi-toolkit/tree/4dfe3723def34df3fadb245981081ccf8c94c257); `nvalchemi-toolkit==0.2.0`, import `nvalchemi` | GPU-first simulation, batching, MLIP wrappers, training and dynamics framework; bring a model, rather than receive a polymer foundation model | Apache-2.0 code; wrapped models and their weights keep separate terms |
| NVIDIA ALCHEMI Toolkit-Ops | [`NVIDIA/nvalchemi-toolkit-ops`, v0.5.0](https://github.com/NVIDIA/nvalchemi-toolkit-ops/tree/6702138e404d40ea79dec62f68c2fa67e858580e); `nvalchemi-toolkit-ops==0.5.0`, import `nvalchemiops` | Warp neighbor lists, MD/optimization and interaction primitives. The naive neighbor route supports CPU; some tiled routes require CUDA | Apache-2.0 |
| MACE | [`ACEsuit/mace`, v0.3.17](https://github.com/ACEsuit/mace/tree/e37c8583a8b1b586e5888fa6dca86e8f591e2606); `mace-torch==0.3.17` | Atomistic energy/force models and training. Standard PyTorch/ASE evaluation can use CPU; accelerated GPU backends are optional | MIT code; model weights vary, including MIT and Academic Software License (ASL) |
| AIMNet2 | [`isayevlab/aimnetcentral`, v0.2.5](https://github.com/isayevlab/aimnetcentral/tree/5b2e833120a18839c9b4744ca3075508d5f300a0); `aimnet==0.2.5` | Molecular/periodic energies, forces, charges, stress and Hessians. CPU inference is documented; compiled training requires CUDA | MIT code; a checkpoint's own weights/distribution terms must be retained separately |
| LAMMPS / Kokkos | [`lammps/lammps`, stable_22Jul2025_update4](https://github.com/lammps/lammps/tree/611ca3b7f8525ba802373b04f9e3d632d515f7e3); PyPI `lammps==2025.7.22.4.0` | Classical/selected ML atomistic simulation. Kokkos Serial/OpenMP are CPU backends; CUDA/HIP support must be selected at build time | LAMMPS GPL-2.0; bundled Kokkos Apache-2.0 with LLVM exceptions |
| PhysicsNeMo symbolic API | [`NVIDIA/physicsnemo`, v2.2.2](https://github.com/NVIDIA/physicsnemo/tree/072465a1a56817f180f64dee8a4069a1612b2d9e); existing `nvidia-physicsnemo==2.2.2` | Symbolic PDE residual evaluation using the installed `physicsnemo.sym`; actual CPU import and analytic residual execution confirmed | Apache-2.0 |
| PhysicalAI-SimReady-Materials | [`NVIDIA-Omniverse/PhysicalAI-SimReady-Materials`, v0.2.0](https://github.com/NVIDIA-Omniverse/PhysicalAI-SimReady-Materials/tree/8f80fbd1e5e2fe1d861a1a7589748341f216d17d) | USD/MaterialX/OpenPBR appearance and nonvisual sensor-response assets; CPU document processing is separate from renderer/sensor execution | MIT-0 materials and textures |
| MaterialX | [`AcademySoftwareFoundation/MaterialX`, v1.39.5](https://github.com/AcademySoftwareFoundation/MaterialX/tree/7b64921ef1d42f2d57871e9d2c43dc11f041f26b); `MaterialX==1.39.5` | Material/look-development graph interchange and validation. CPU Python graph construction needs no RTX renderer | Apache-2.0 |

The package named `alchemi` on PyPI is an unrelated project. The historical
`isayevlab/AIMNet2` repository points new development to `aimnetcentral`;
`aimnet2calc` examples from the older repository do not describe the current API.

## Smallest useful CPU integrations

### ALCHEMI topology reference

Ops 0.5.0 requires Python `>=3.11,<3.15`, NumPy and Warp `>=1.16`. Its Torch
extra requires Torch `>=2.10`; these numerical dependencies fit the existing
Torch 2.10 / Warp 1.18 worker. Avoid CUDA/JAX extras for the CPU pilot. Package
metadata compatibility is not a performance or whole-library correctness test.

The pinned [neighbor API](https://github.com/NVIDIA/nvalchemi-toolkit-ops/blob/6702138e404d40ea79dec62f68c2fa67e858580e/nvalchemiops/torch/neighbors/__init__.py)
exposes:

```python
from nvalchemiops.torch.neighbors import neighbor_list

neighbors, counts = neighbor_list(
    positions, cutoff, method="naive", max_neighbors=capacity,
    return_neighbor_list=False,
)
```

For this nonperiodic call, outputs are an int32 neighbor matrix and per-atom
counts. Periodic calls additionally return integer image shifts. COO mode
returns edge indices and a row pointer. Use a bounded atom count, explicit
coordinate/cutoff units, checked capacity, no self-pairs, and an independent
distance-based reference. Include cutoff-edge, translated/rotated, empty-neighbor,
overflow and unsupported-CUDA tests. A neighbor relation is geometry; it does
not establish a chemical bond or an interatomic energy.

The full toolkit additionally requires Torch `>=2.8`, PhysicsNeMo `>=2.0`,
NumPy `<2.4`, TensorDict, Zarr and other data/runtime dependencies. Its MACE
extra pins `mace-torch==0.3.15`, so installing the newest standalone MACE into
that wrapper would be an untested compatibility change. Its
[`DemoModel`](https://github.com/NVIDIA/nvalchemi-toolkit/blob/4dfe3723def34df3fadb245981081ccf8c94c257/nvalchemi/models/demo.py)
explicitly lacks translation/rotation invariance and is not intended for
production; a successful demo is a plumbing check, not a molecular prediction.

### PhysicsNeMo rheology equation reference

The separate `NVIDIA/physicsnemo-sym` repository is
[archived and upstreamed](https://github.com/NVIDIA/physicsnemo-sym/blob/0c5f18c31d03d46ec0cc3ef4ccbf761a956dd38c/README.md).
For new work use `physicsnemo.sym`, already included in pinned PhysicsNeMo 2.2.2.
Its `sym` extra adds SymPy `>=1.12`; the existing worker already has SymPy 1.14.
Old examples using `Key`, `Arch` or supplied `NavierStokes` classes must be
migrated to string keys, normal Torch modules and inline SymPy equations.

The actual imports `from physicsnemo.sym import PDE, PhysicsInformer` succeeded
on this CPU host. A 20-point analytic half-channel check using
`PhysicsInformer(..., grad_method="autodiff", device="cpu")` produced a maximum
dimensionless residual of `2.22e-16` for
`d[-(-u')^(1/2)]/dx + 1 = 0`, `u=(1-x^3)/3`, away from the centreline.
The source and probe are retained in the research directory. This verifies an
equation implementation; it is neither a trained PINN nor a calibrated melt model.

A suitable public first task is fully developed planar power-law flow with
prescribed consistency, flow index, pressure gradient and half-gap. Preserve the
velocity, shear rate, stress, momentum residual, boundary values and an
independent volumetric-flux check. Parameter fitting comes later and needs
measured shear-viscosity data, temperature/pressure conditions, identifiability
checks and held-out conditions. Cross/WLF or other grade-specific models must
not be inferred from an appearance asset or from an MLIP's atomic energy.

### LAMMPS reference and Kokkos boundary

Start with a fixed, bounded classical reference and declared potential/units;
compare conservation, force/energy derivatives, time-step sensitivity and
repeatability before adding a grade-specific force field. A reduced-unit
Lennard-Jones/FENE demonstration does not report SI resin properties.

The [pinned Kokkos guide](https://github.com/lammps/lammps/blob/611ca3b7f8525ba802373b04f9e3d632d515f7e3/doc/src/Speed_kokkos.rst)
supports CPU Serial/OpenMP execution. It requires a compiled `KOKKOS` package;
installing a Python module does not establish which accelerator styles exist.
Inspect `lammps.has_package("KOKKOS")`/build configuration first. CPU OpenMP
builds use `PKG_KOKKOS=on` and `Kokkos_ENABLE_OPENMP=on`; execution explicitly
enables Kokkos, for example `-k on t 2 -sf kk`. A CUDA build additionally needs
the CUDA toolkit, compatible GPU architecture and appropriate MPI support.
It cannot be assumed on this CPU host.

The PyPI wheel metadata identifies its distributor as the unofficial
`njzjz/lammps-wheel` project and documents matching MPICH requirements. Preserve
the wheel digest, LAMMPS source/version, actual enabled packages and MPI identity.
LAMMPS permits commercial/internal use under its GPL; distribution of binaries
or modified code carries the corresponding obligations. Kokkos does not remove
the LAMMPS license or supply a force field.

## MLIP selection is a separate scientific decision

MACE's 89-element MP-family models were trained principally on inorganic bulk
crystal trajectories. Element coverage is not coverage of polymer chain
statistics, fillers/interfaces, melt rheology or chemical ageing. The
[foundation-model list](https://github.com/ACEsuit/mace-foundations/blob/16a9f178706ce053f3ca8531efbab00a305d0854/README.md)
labels several MP/MPA models MIT, while OMAT, MATPES, OMOL and MH variants have
ASL terms. MACE-OFF23 is closer to organic chemistry but its
[weights license](https://github.com/ACEsuit/mace-off/blob/91a78c5a9c300d1104700d9352c8bfe449227737/LICENSE.md)
limits use to academic noncommercial purposes. This firm's product R&D falls
outside that grant unless separate rights are obtained. The MIT MACE code
license does not change those weights terms.

AIMNet's current
[model guide](https://github.com/isayevlab/aimnetcentral/blob/5b2e833120a18839c9b4744ca3075508d5f300a0/docs/models/guide.md)
lists organic/elemental-organic families covering H, B, C, N, O, F, Si, P, S,
Cl, As, Se, Br and I. The reactive family is limited to H/C/N/O and net-neutral
systems. Other families have different charge/spin and reference-theory scopes.
These are relevant to selected monomers, oligomers, additives and silicone
fragments, but do not establish filled-grade or bulk outdoor performance.

The maintained API is `from aimnet.calculators import AIMNet2Calculator`, with
an explicit `device="cpu"` for this pilot. Energies are eV, forces eV/Å,
stress eV/Å³ and Hessians eV/Å². The
[registry](https://github.com/isayevlab/aimnetcentral/blob/5b2e833120a18839c9b4744ca3075508d5f300a0/aimnet/calculators/model_registry.yaml)
pins model digests, but named aliases can initiate external weight downloads.
No model weights were downloaded in this assessment. Code MIT terms were
verified; checkpoint-specific distribution/model-card terms were not conclusively
established here and must accompany any selected checkpoint. Local approved
checkpoints, fixed family/member/digest and explicit units are preferable to
unresolved aliases in reproducible jobs. Do not expose generic checkpoint loading
to arbitrary caller bytes.

Before adopting any MLIP, retain its training/reference-theory scope and validate
energies, finite-difference forces, rigid-motion invariance, relevant conformers,
density/pressure/temperature windows and independent reference structures. Atomic
simulation outputs remain simulation evidence. Viscosity needs finite-time and
size analysis; Tg depends on thermal history/cooling rate; UV life and seal
qualification require their own experimental evidence.

## Appearance and inverse-design integration

PhysicalAI-SimReady-Materials supplies 1,705 appearance materials, including 146
plastic appearances. USD `UsdShade`, MaterialX/OpenPBR 1.1 graphs, textures and
Lidar/RADAR/ultrasonic metadata support scene rendering and sensor tests. The
library's declared requirements include OpenUSD 24.08 and MaterialX
1.38.10-OpenPBR. Newer installed packages require actual document/runtime checks;
the library's source archive contains its documentation, while category release
archives contain the assets. No category archives were downloaded here.

CPU MaterialX APIs such as `createDocument`, `readFromXmlString`, `validate` and
`writeToXmlString` provide a small useful interchange seam. Keep appearances
linked to evidence/material IDs, with engineering property records remaining
authoritative. A name such as “plastic” or a visually convincing shader does not
provide density, a Cross-WLF law, fibre orientation, UV resistance or measured
sensor calibration. Bevy can consume a documented subset of appearance
parameters; complete MaterialX/OpenPBR rendering requires an actual compatible
renderer.

For inverse design, retain the existing grade/formulation/process/ageing feature
and evidence structure. Represent matrix identity, filler type and loading,
additives, fraction basis and processing conditions explicitly; unknown values
remain unknown. Start with bounded candidate enumeration and inexpensive grouped
surrogate baselines using measured application targets. Record proposed
candidates, infeasibility/rejection reasons, model/domain checks, uncertainty
limits and the next experiment. Keep molecular screening, continuum rheology,
geometry rendering and procurement substitution connected by IDs and provenance,
with a separate validation result at each hand-off. ALCHEMI's MD/training pipeline
is useful infrastructure, not a ready-made grade inverse-design or qualification
engine.

## Retained source evidence

Raw public source bytes, PyPI metadata, exact Git refs, SHA-256/size/time manifests,
failed-source requests and the CPU symbolic probe are retained under
`/workspace/research/polymer-informatics-2026-10-28/`.
`source-manifest.json` consolidates successful and failed HTTP captures.
`pins.json`, `official-refs.json` and `peeled-refs.json` distinguish annotated tag
objects from their actual source commits. This assessment changed no environment,
dependencies, shared application code or default evidence ledger.
