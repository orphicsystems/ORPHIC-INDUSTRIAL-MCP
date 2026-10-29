# Thermal and trajectory research

POLYFORGE retains thermal protocols, their exact inputs, short numerical verification runs, density intersections and selected tracer-diffusion fits. All four operations are available through the operation API, CLI, jobs, computational programs and the existing Bevy workflow runner. `GET /api/thermal-research` returns the retained collections. Every result remains `NOT_QUALIFIED`, with `production_authorized: false` and `machine_write_enabled: false`.

These computations do not establish outdoor durability, seal compatibility, chemical resistance, glass-transition measurements or manufacturing release. A polymer's grade, additives, formulation, process history, morphology and ageing exposure still need matched evidence. The included water calculation is a solver/interface control and does not stand in for polymer physics.

## Protocol compilation and bounded NPT verification

`compile_thermal_md_protocol` accepts a name, optional exact material ID, retained coordinate and topology artifact IDs, a force-field revision, source IDs, explicit schedule, pressure, compressibility, timestep, random seed and execution profile. For example:

```json
{
  "name": "Short SPC-water NPT runtime verification",
  "coordinates_artifact_id": "<retained GRO artifact>",
  "topology_artifact_id": "<retained TOP artifact>",
  "force_field_revision": "<installed force-field revision>",
  "source_ids": ["<source covering these reference assumptions>"],
  "schedule": [
    {"temperature": {"value": 300, "unit": "K"}, "steps": 20},
    {"temperature": {"value": 305, "unit": "K"}, "steps": 20}
  ],
  "pressure": {"value": 1, "unit": "bar"},
  "compressibility": {"value": 0.000045, "unit": "1/bar"},
  "dt": {"value": 0.001, "unit": "ps"},
  "seed": 42,
  "profile": "local_verification"
}
```

The example compressibility belongs to the water reference; no water value is supplied for an unspecified material. `prepare_md` with preset `spc_water_smoke` supplies suitable water input artifacts. Passing arbitrary coordinate/topology bytes to compilation does not validate their chemistry, atom types or charge coverage.

Compilation converts absolute C/K temperatures to K, pressure from bar/Pa/kPa/MPa to bar and ps/fs timesteps to ps. Phases require exactly temperature and step count. Runtime parameter bounds are 1–1500 K, 1e-6–10000 bar, 1e-12–0.1 per bar and 0.0001–0.002 ps; the seed is an integer from 0 through 2^31−1. Missing coordinates, topology, force-field revision, assumption source or compressibility produces a retained `blocked` protocol and diagnostics. No missing physical parameter is inferred.

The `local_verification` profile permits at most three phases, 250 steps per phase and 500 total steps. A complete compilation has `status: ready`. It retains every MDP deck and SHA-256, coordinate/topology hashes, normalized schedule, assumptions and input digest. The decks explicitly set the v-rescale thermostat, c-rescale isotropic barostat, coupling constants, compressibility, seed and phase continuation behavior. They use fixed numerical settings appropriate only to the bounded reference; selecting a force-field name does not validate those settings for a polymer.

The `external_production` profile prepares up to 64 phases, each at most 10^9 steps. A complete compilation has `status: prepared_unbound` and `execution_ready: false`. This is a reviewable protocol artifact, not a bound external scheduler, checkpoint service or long-run MD executor. A 200 ns schedule is therefore never silently reduced to a short verification calculation.

`run_thermal_verification` accepts only `protocol_id` and optional `purpose`. Purpose must match the frozen protocol. It executes ready local profiles through the isolated scientific worker configured by `POLYFORGE_SCIENTIFIC_PYTHON`; use `scripts/setup-scientific.sh` to install that environment. The worker independently checks phase/resource bounds, exact deck hashes, GRO atom count (1–5000) and installed force-field includes. No shell command fields are accepted.

Successful execution retains per-phase commands and exit statuses, source/processed MDPs, TPR/GRO/TRR/EDR files, solver logs and extracted density samples with source times. It also retains the final phase's unwrapped TRR and a bounded scene preview when parsing succeeds. The preview's parent includes the original retained TRR; it is not a replacement for the full trajectory. A preview failure is explicit and does not fabricate frames. Checkpoints used between phases remain temporary; this local verifier does not provide resumable production jobs.

Nonzero solver exits retain diagnostic artifacts in a `thermal_md_verification` record with `status: failed`; the operation error exposes `result_record_id`. Successful execution means numerical completion only: `equilibration_established` remains false. The two-phase reference's few femtoseconds cannot support a transition or diffusivity claim.

## Provisional density–temperature intersection

`analyze_density_temperature` consumes a retained UTF-8 CSV artifact. Required inputs are `artifact_id`, `columns: {temperature, density, replica?}`, `units: {temperature, density}` and `direction: cooling|heating`. Supported temperature units are K/C; density units are kg/m3 or g/cm3. Optional inputs include `material_id`, source and equilibration-evidence IDs, explicit low/high fit windows, `min_r2` (default 0.95), `bootstrap_samples` (default 200, maximum 1000), `seed`, declared `origin` and `cooling_rate` in K/s or K/ps. Linked equilibration evidence is retained as a declaration; linking it does not automatically establish equilibration.

```json
{
  "artifact_id": "<retained density CSV>",
  "columns": {"temperature": "temperature_K", "density": "density_kg_m3", "replica": "replica"},
  "units": {"temperature": "K", "density": "kg/m3"},
  "direction": "cooling",
  "windows": {
    "low": [{"value": 250, "unit": "K"}, {"value": 290, "unit": "K"}],
    "high": [{"value": 310, "unit": "K"}, {"value": 350, "unit": "K"}]
  },
  "min_r2": 0.99,
  "bootstrap_samples": 200,
  "seed": 42,
  "origin": "simulation"
}
```

CSV size is bounded to 4 MiB and 10000 rows. Missing temperature/density/replica cells remain recorded omissions; invalid nonfinite or nonpositive values fail. The fit averages captures at each temperature and needs at least six distinct states, with at least three temperatures per regime. Explicit windows must be ordered and disjoint. Without windows, a bounded scan considers splits between observed states and retains the accepted fit with least squared error.

Acceptance requires distinguishable negative slopes, greater expansion in the high-temperature regime, each regime meeting the declared R² threshold, and an intersection inside the gap between observed regimes. Otherwise the retained result is `unresolved` with reasons and no candidate temperature. An accepted result is `estimated`, with a candidate in K, actual fit temperatures, coefficients, R², source rows and artifact hash. It is a provisional two-regime intersection, not an authenticated Tg measurement.

An interval is available only when at least two declared replicas and sufficient successful replica-bootstrap draws exist. It is explicitly conditional on those labels; repeated windows from one run are not authenticated independent preparations. A single capture has unavailable independent-replica uncertainty. Cooling rate, force-field applicability, morphology and equilibration remain separately scoped.

## Selected tracer-diffusion window

`analyze_diffusion_window` accepts exactly one retained trajectory `artifact_id` or an existing `trajectory_analysis` record ID, plus `unwrapped: true` and an explicit `fit_window` of positive time quantities. Optional fields select coordinate axes (`dimensions`, default `[0,1,2]`), atom indices, supported length/time units, `max_lag`, fit thresholds, source/material context and origin.

Trajectory JSON supports:

```json
{
  "length_unit": "nm",
  "time_unit": "ps",
  "unwrapped": true,
  "replicas": [
    {"id": "independent-preparation-1", "positions": [[[0,0,0]]], "timestamps": [0]}
  ]
}
```

The abbreviated shape above is illustrative: each actual replica needs 6–512 frames, 1–2000 atoms, three coordinates per atom and no more than 500000 atom-frames. A single capture may put positions/timestamps directly in the top-level object. Retained scene previews with `frames: [{positions, time_s}]` are also accepted. There may be at most 32 replicas, with distinct IDs; JSON size is bounded to 32 MiB. Length units are m/nm/angstrom and time units s/ns/ps/fs. Conflicting declarations fail. Wrapped coordinates are rejected; periodic-cell unwrapping is not inferred from positions.

Actual timestamps must be finite, strictly increasing and uniformly spaced. Irregular sampling requires a separate explicit resampling step; the analysis never invents an average interval. Atom and axis selections must exist and be distinct. `max_lag` is between four and the lesser of 128 and frame count minus one. The analysis computes the all-time-origin mean squared displacement for each selected lag and converts length/time to SI units.

An existing `trajectory_analysis` MSD curve keeps its declared units and caller-declared sampling interval. Axes or atoms cannot be reselected from that already-reduced total curve. Its result explicitly warns that consistency with original trajectory timestamps has not been re-established.

Each replica needs at least four positive lag/MSD points in the requested fit window. Acceptance requires positive linear slope, the declared R² threshold (default 0.95) and a log–log slope within `alpha_bounds` (default `[0.8,1.2]`). All supplied replicas must pass; a ballistic, stationary or otherwise rejected replica leaves the complete result `unresolved`. Accepted diffusion is `slope/(2*d)` in m2/s for the selected number of dimensions. Results retain the requested and actual fit ranges, curves, intercepts, R² and log–log slopes. No center-of-mass drift correction or molecular grouping is silently applied.

Three or more declared replicas permit a conditional bootstrap interval for their mean diffusion coefficient. Fewer replicas leave uncertainty unavailable. This tracer estimate is not sorption, permeability, ionic conductivity, chemical compatibility or weathering performance.

## Evidence and verification

All operations enforce inherited permitted uses and preserve synthetic ancestry, even when a caller asks for a reported or simulation origin. No operation may create a physical observation or authorize production. Retained records and artifacts can be exported through the ordinary evidence package paths.

Focused verification:

```sh
source scripts/env.sh
python -m unittest discover -s tests -p 'test_thermal*.py' -v
```

The checks include independently constructed density intersections with unit conversion, unresolved parallel/sparse regimes, known Gaussian random-walk diffusion in SI units, rejection of ballistic/stationary motion and irregular timestamps, replica intervals, provenance restrictions, protocol bounds/hash freezes, actual short GROMACS NPT execution and retained nonzero solver failures. The real-worker checks require the scientific environment and otherwise explicitly skip.
