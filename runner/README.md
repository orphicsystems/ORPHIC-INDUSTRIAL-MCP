# POLYFORGE Bevy runner

A real Bevy application core with a native desktop workbench and a headless schedule runner. The same core projects immutable backend records into ECS entities keyed by stable record IDs. It communicates with the POLYFORGE service through a separate bounded-channel HTTP thread.

The Python ledger remains authoritative. The runner has no machine write adapter, controller integration or physical actuation. Scientific jobs run through the service's operation queue, independently of rendering. The displayed cure model is explicitly synthetic.

The **Digital twin & cell** tab consolidates exact machine/interface declarations, advisory process windows, recorded twin rows and gap-preserving EWMA/CUSUM plots. It opens existing source records and 3D geometry, preserves unknown clocks/quality and distinguishes frozen review time from API refresh age. Its cached Rust projection also appears as `operator_view` in headless JSON. [Operator workflow and Bevy/Godot placement](../docs/operator-visualization.md).

## Build and run

Rust 1.91.0 is pinned in `rust-toolchain.toml`. Run from the repository root:

```sh
cargo +1.91.0 test --manifest-path runner/Cargo.toml --locked -j2
cargo +1.91.0 run --manifest-path runner/Cargo.toml --locked -- --headless --once
```

Start the Python service first on loopback port 8080. Use `--endpoint http://127.0.0.1:PORT` to select another instance.

The default build excludes window/rendering dependencies. Without `--once`, it runs a polling Bevy schedule until stopped. A one-shot run prints a JSON summary with counts obtained from actual ECS entities, ledger integrity, jobs and gateway errors; request/job failure returns a nonzero exit status.

To submit and await a job:

```sh
printf '%s\n' '{"temperature_c":150,"duration_s":600,"thermal_lag_s":30}' > /tmp/polyforge-cure.json
cargo +1.91.0 run --manifest-path runner/Cargo.toml --locked -- \
  --headless --once --submit simulate_cure --input /tmp/polyforge-cure.json --wait
```

The runner waits for the job's terminal state and its retained result to appear in the workspace projection. `--timeout-seconds` bounds that wait (default 120). Inputs are JSON objects, not executable commands.

To run a frozen computational program through the same backend workflow runtime:

```sh
runner/target/debug/polyforge-runner --headless --once \
  --run-workflow WORKFLOW_PLAN_ID --wait
```

`--run-workflow` and `--submit` are mutually exclusive. The additive JSON `submitted_workflow` projection retains the run and node outcomes; rejected or failed runs return a nonzero exit code. The native **Computational programs** tab also compiles, runs and cancels plans, inspects stage calculations/checks and opens complete run evidence. Existing research, manufacturing and geometry views remain available. See [program contracts](../docs/computational-platform.md).

## Native workbench

```sh
cargo +1.91.0 run --manifest-path runner/Cargo.toml --locked --features desktop
```

The desktop feature requires a functioning native display and graphics stack (Linux X11/Vulkan or supported alternative). It provides research/manufacturing record views, an actual native 3D geometry/trajectory viewport, qualification/business records, dynamically advertised operation submission, job status/cancellation, cycle analysis, a cure-proxy plot, and an evidence/parent inspector. It does not require or perform a broad rewrite of the scientific Python workers.

Large trajectories belong in retained artifacts rather than workspace JSON; HTTP projection responses are bounded at 32 MiB. Requests have connection/overall timeouts. Credentials are not accepted in endpoint URLs. This local foundation is not an authenticated shared deployment.

## API contract

- `GET /api/state` → `{schema,records:[{id,kind,created_at,payload,parents,hash}],integrity,operations:[name],...}`
- `GET /api/jobs` → job array or `{jobs:[...]}`
- `POST /api/jobs` → `{operation,input}` request and a job projection response
- `POST /api/jobs/{id}/cancel` → updated job projection
- Job projections include `id`, `operation`, `status`, and optional `result_record_id`/`error`.

Backend operation availability and validation remain authoritative. Unsupported operations fail as job requests rather than spawning arbitrary executables.

## Geometry and retained trajectory scenes

The **Geometry & trajectories** tab renders retained `scene_geometry` records through a Bevy PBR camera into an interactive viewport. Molecular XYZ/PDB inputs are atom/point glyphs, and STL/OBJ inputs with triangles are shaded meshes. Canonical `trajectory_json` previews from the backend use the same retained-frame contract. Drag to orbit, right/middle drag to pan, use the wheel to zoom, and Reset view to frame the retained data. Inspect source opens the exact scene record and its artifact ancestry.

Scene payloads use `{artifact_id, format, unit, positions, triangles?, elements?, bounds, nature}`. Supported source units are `angstrom`, `nm`, `mm`, and `m`. The renderer normalizes coordinates only to position the camera; original coordinates and units remain in the authoritative record. Atomic glyph radii are illustrative; the runner does not infer bonds, integrate forces or calculate physical properties from the view.

Optional `frames` contain the same point identities/count and retained coordinates. Supply `time_s`, or `time` plus a consistent `time_unit`, to enable timeline playback. Playback selects stored frames using an explicitly displayed recorded-units-per-playback-second rate; it never invents/interpolates physical steps. Without a complete strictly increasing source timeline, manual frame selection remains available and autoplay is disabled.

Renderer limits are 10,000 positions per frame, 50,000 triangles, and 1,000,000 retained positions across frames; the backend parser may impose a lower retained-frame budget. Larger original files/trajectories remain retained artifacts and can be reduced to an explicitly documented preview by the backend. Native rendering uses only the bounded canonical geometry projection; the runner does not execute uploaded file contents.

The NVIDIA extension supplies Newton `trajectory_json` frames and static `openusd_projection` mesh previews through this same geometry reader. OpenUSD source units, transforms and ledger identities remain in the backend artifacts. The native renderer consumes validated canonical coordinates; it does not load arbitrary USD layers, run RTX or infer thermal deformation. See [NVIDIA reference program](../docs/nvidia-platform.md).

## Operation and lifecycle views

The operation selector reads the current backend's `operations` registry. New chemistry, molecular simulation, Bayesian modeling, gateway, qualification, cost and funding operations appear through the same structured job interface when the backend advertises them. Missing capabilities are not invented locally. Specialized sidebar actions are enabled only when advertised.

Research and qualification/business views keep model, prediction, application, release, catalog, economic and funding records selectable with their original payload and lineage. Service connectivity is distinct from physical-device status; the runner does not claim a connected machine merely because the API is reachable.

The Rust runner itself contains no native machine-control transport. Equipment integration and scientific solver availability remain versioned backend capabilities.
