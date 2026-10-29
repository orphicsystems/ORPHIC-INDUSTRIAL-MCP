# POLYFORGE scientific adapters

This increment registers real optional computational workers for PolyMetriX, PolyConstruct/PolyConf, COSMolKit, molrs and GROMACS. The application backend remains independent of their scientific dependency stack. Jobs invoke a named Python worker module in `.workers/scientific`; no endpoint accepts arbitrary Python, shell commands or local input paths.

## Setup and reproducibility

```sh
scripts/setup-scientific.sh
```

The scientific environment targets CPython3.12 on Linux x86_64 for the frozen wheel hashes. All77 scientific/build dependencies are pinned with configured-package-index SHA256 artifact hashes in `workers/scientific/requirements.lock`; bootstrap build tools have a separate hash lock. Pip checksums and TLS verification remain enabled. `pip check` completes without broken requirements.

PolyConf1.0 and PolyTop1.0 are installed from exact upstream Git commit `ccaecfc21ba28e9514fb6cdd6cd14f7d5b1a8b91` of OMaraLab/polyconstruct, using the existing HTTPS Git authentication route. The cache is a dependency checkout outside project repository membership. Builds use the pinned tracked Git tree; setup refuses to reset a cache at a different revision.

The selected versions are PolyMetriX0.2.0, RDKit2025.9.6, COSMolKit0.5.0, molcrafts-molrs0.19.0, PolyConf1.0/PolyTop1.0 and MDAnalysis2.10.0. These are functional installed packages, not assertions about the exact larger uploaded archives or every upstream feature.

The scientific worker is installed as `polyforge-scientific-worker` from `workers/pyproject.toml`; the backend invokes `python -m polyforge_scientific_worker`. Set `POLYFORGE_SCIENTIFIC_PYTHON` to another explicitly prepared worker interpreter when using an installed backend wheel outside this checkout.

GROMACS2025.2 is extracted into `/workspace/.cache/polyforge-gromacs` from frozen Debian13 package URLs/hashes obtained from the signed APT index. It uses the compatible base system's runtime libraries. `workers/scientific/gromacs-lock.json` retains exact versions and SHA256 values. No system package installation or privilege escalation is required. `POLYFORGE_GROMACS_ROOT` can select an equivalent prepared runtime; `POLYFORGE_SKIP_GROMACS=1` skips its installation where unsupported. GPU execution is not registered.

## Operation contracts

All operations return a retained result record and named evidence-artifact references. Inputs have exact snapshots/digests; outputs name backend/package versions, worker/adapter code digests, units, calculation scope and limitations. Source artifact permitted uses are checked before computation and flow into results. Synthetic inputs remain explicitly synthetic.

| Operation | Input | Result |
| --- | --- | --- |
| `describe_polymer` | `psmiles` with exactly two connection points | Five actual PolyMetriX/RDKit fragment descriptors, labelled units and backend versions |
| `analyze_structure` | `smiles`, optional `seed` (default42), `generate_conformer` | COSMolKit graph descriptors, Morgan bits, SVG depiction and seeded ETKDGv3 conformer XYZ/scene artifacts |
| `build_polymer` | `start_artifact_id`, `monomer_artifact_id`, `repeat_count`1–64, `connection_map` P/Q/R/S, `joins`; optional `dummy_names` and `end_artifact_id` | Actual PolyConf coordinate construction, retained PDB/XYZ/scene files, atom/residue counts and explicit unparameterized status |
| `build_polymer_topology` | `monomer_artifact_id`, `repeat_count`1–64, explicit `junctions` from/to bonding/leaving atom names, `force_field_revision`, optional `topology_format` gromos/amber/opls/charmm and `seed` | Actual PolyTop parameter-topology assembly, retained ITP, explicit charge policy and atom/bond counts |
| `analyze_trajectory` | `artifact_id`, `format` json/trr, `length_unit` nm/angstrom/m, `time_unit` ps/fs/s, positive `time_step`, `unwrapped:true`, optional `max_lag` | Actual molrs MSD curve, lag times, units and retained output artifact |
| `prepare_md` | `preset:'spc_water_smoke'`, optional bounded `steps`, `dt_ps`, `seed`; or `provided_topology` with coordinate/topology artifact IDs and `force_field_revision` | Actual GROMACS grompp TPR plus original GRO/TOP/MDP and logs |
| `run_md` | `prepared_id` referencing a retained successful preparation | Actual single-thread CPU mdrun outputs: coordinates, raw and unwrapped TRR, energy file and complete logs |

Optional common fields are `material_id`, `requested_use` (default research) and explicit `permitted_uses`. Unknown fields are rejected. `run_md` accepts a prepared record, not an arbitrary caller-supplied TPR/path/command. MD preparation is bounded to1–1000steps, timestep0.0001–0.002ps and supplied coordinate systems of at most5000atoms. The bounded template uses NVE, fixed connectivity and a declared cutoff; it is not a general validated polymer-force-field setup wizard.

The `provided_topology` mode allows single-line includes of installed force-field `.itp` files only. Absolute paths, traversal and arbitrary preprocessor directives are rejected. The controller launches no shell. Worker timeouts terminate the owned process group, including a solver subprocess. Worker diagnostics and numerical failures are retained as permission-linked artifacts. Failures retain a failed execution record and solver logs when available; `AdapterExecutionError.result_record_id` identifies that retained failure for the queue.

## Molecular geometry and trajectories

COSMolKit and PolyConf return `coordinate_artifact_id` pointing to XYZ coordinates in angstrom and `scene_artifact_id` pointing to a small JSON molecular scene with positions/elements/bonds and an explicit unit. Import these artifacts through the geometry operation for Bevy display. A conformer or constructed coordinate file is a computational hypothesis, not an authenticated physical material structure.

JSON trajectory input has `positions` shaped frames×atoms×3. The molrs adapter requires2–200frames, at most5000atoms and at most100000atom-frames. MSD does not silently assume wrapped coordinates are unwrapped. GROMACS outputs include explicit `trjconv -pbc nojump` unwrapping; the resulting TRR is selected as the primary trajectory artifact. Time intervals are explicit caller inputs and output units are retained. No diffusion coefficient or manufacturing property is inferred automatically.

## Scientific boundary

- Repeat-fragment descriptors do not supply molecular-weight distributions, supplier composition, network architecture or commercial-grade properties.
- PolyConf construction does not generate an independently validated force field or establish reaction chemistry. Its licence text/manifests are inconsistent GPL/MIT declarations; preserve the pinned upstream notices and settle distribution terms before shipping that component in a proprietary product.
- COSMolKit molecular calculations do not establish polymer rheology, cure, purity, sealing or optical/RF assembly performance.
- The default MD reference is216SPC-water molecules. It demonstrates actual numerical preparation/execution and file provenance. It is explicitly not a polymer material prediction, production recipe or physical validation.
- A custom topology is the user's declared model. Successful preprocessing and integration do not establish parameter applicability, convergence or empirical accuracy.
- No output is promoted to physical qualification. Actual material/grade/process evidence remains a separate requirement.

## Executed software evidence

`tests/test_adapters.py` contains13 focused contract and integration checks. With the scientific environment installed, actual operations exercise PolyMetriX, COSMolKit seeded conformers, PolyConf two-unit coordinate construction, PolyTop two-unit topology assembly, molrs analytic displacement data, and GROMACS preprocessing→two-step integration→unwrapped TRR→molrs analysis. The known displacement example returns MSD0,1,4 in nm² for unit displacement steps. A separate bounded-water execution completes with retained solver artifacts; no physical experiments are claimed.

When the optional worker is absent, the actual-tool tests are explicitly skipped and capabilities report unavailable. Missing packages or command failures never become successful synthetic substitutes.

## Time-resolved Bevy preview

`run_md` optionally retains `trajectory_preview_artifact_id`: canonical JSON with actual TRR coordinates and frame times. `frames[].time_s` is the native TRR `time` field in picoseconds converted to seconds; source time/step are retained. Positions have explicit `unit: nm` and `nature: simulation`. The preview is bounded to2000atoms,120frames and100000atom-frames, with source counts, selected frame indices and atom indices identifying downsampling. Raw and unwrapped TRR remain retained; the preview artifact explicitly depends on its unwrapped TRR artifact. Known SPC reference topology supplies O/H identities and bonds only for that exact preset; other models do not acquire invented element identities. A parser/preview failure is reported as `preview_status: unavailable` with its reason while preserving successful raw solver outputs.
