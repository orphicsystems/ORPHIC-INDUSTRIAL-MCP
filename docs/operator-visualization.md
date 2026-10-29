# Bevy operator and digital-twin views

Bevy is POLYFORGE's selected native operator client. The **Digital twin & cell**
tab brings machine declarations, advisory windows, recorded twin telemetry and
signal drift together. The existing **Geometry & trajectories** view renders
retained LAMMPS, NVIDIA and molecular outputs and CadQuery STL previews, with
STEP files retained as evidence. The browser remains an additional client of the same OS.

The authoritative ledger, domain rules and isolated scientific workers currently
run in Python. Rust supplies the validated gateway boundary, numerical signal
worker, ECS projection and native renderer. Bevy consumes the local HTTP/JSON API;
this increment does not claim a Rust-only data path or migrate ledger ownership.

| Layer | Current responsibility |
| --- | --- |
| OEM press controller and selected secondary motion system | Physical process and motion authority; not replaced by a visual client |
| Gateway and scientific workers | Original capture, units, quality, clocks, simulation and analysis |
| POLYFORGE domain service and ledger | Exact identities, immutable evidence, process/qualification/procurement decisions |
| Rust operator projection | Bounded display data with exact typed scope joins and explicit unresolved context |
| Bevy / browser | Inspection, charts, retained geometry and existing authorized workflow controls |

Godot with godot-rust remains an optional future client. It is justified if
training scenarios, animation, authored scene interaction or complex UI layout
need its editor workflow. A second engine should consume the same versioned OS
API, preserving evidence IDs and source semantics. It would not become another
ledger or add machine-control authority. No Godot runtime or dependency is added
by this increment. Relative engine footprint depends on renderer features,
assets and packaging; no comparative performance claim has been measured here.

## Using the native view

With the local backend running:

```sh
source scripts/env.sh
cargo +1.91.0 build --manifest-path runner/Cargo.toml --locked \
  --features desktop,diagnostics --bins -j2
runner/target/debug/polyforge-runner
```

Open **Digital twin & cell**, then choose all retained scopes or an exact machine
ID. Record titles open the existing evidence inspector. The view provides:

- Machine/interface declarations and original controller revisions. Acquisition
  session status and last recorded observations remain source records; an open
  session does not establish an active physical connection.
- Every retained drift assessment for the selected primary or auxiliary machine.
  EWMA and standardized CUSUM views use original indices and separate polylines
  for each retained segment. Missing values, gaps and short segments are never
  bridged. Hover reveals the retained values and flags; unavailable indices stay
  unavailable. The baseline is displayed, not refitted.
- Advisory process windows bound to the exact work order, recipe and machine.
  Units, unknown limits and unresolved joins remain visible. This panel has no
  set-point or release action.
- Recorded twin rows with source and capture clocks, retained and usable replay
  values, units, quality, calibration, threshold status and context completeness.
  The displayed freshness belongs to the frozen review time, never the current
  screen-refresh time. Rows are paged without discarding later samples.
- Direct links to the retained twin scene and the existing geometry viewer.
  A separate list keeps all geometry sources and their original units accessible;
  sharing a scene does not imply a material or machine relationship.

The API receipt age appears separately at the top of the panel. A failed refresh
keeps the prior evidence visible with a warning. Backend polling is scheduled
after a 750 ms minimum interval, with network work on a separate thread. This is
a polling client, not a deterministic real-time control system or a claim of
750 ms source-sensor latency.

## Data and display contract

`operator::OperatorWorkspace` is rebuilt once for each accepted snapshot and
cached as a Bevy resource. The render loop uses that projection rather than
reconstructing the ledger relationships each frame. Missing/false backend
integrity or ambiguous record IDs makes the operator projection unavailable.
The backend integrity declaration does not authenticate physical observations.

Typed joins use exact IDs. Advisory windows reconcile their work-order and
recipe machine scope; twin replays bind the definition's retained hash, machine
assets, signal identity and output unit. A sensor declared in bar may have a
retained replay in MPa only through its explicit twin binding. Names are not used
as identity joins. Unresolved references retain their record and issue; they are
not silently attached to another machine.

Finite, good-quality replay values need the declared source clock, acceptable
calibration status, fresh-at-review state and complete bound replay context.
Unknown values are never replaced by zero. The original retained value remains
separate from its eligibility for replay. Origin labels remain explicit;
synthetic records are not measurements.

Drift plots validate cardinalities, finite numeric domains, original indices,
segment IDs and recorded result flags. A malformed series leaves the record and
status inspectable but produces no partial chart. The view never reruns the
worker, recomputes an acceptance decision or infers a material property from
particle coordinates. The existing numerical/replay owner remains the
[source-linked drift module](signal-drift.md).

The projection accepts at most 65,536 records, 4,096 rows per twin replay, and
64 chart segments / 1,024 original chart indices. The current recording contract
has a smaller 256-frame bound. Oversized projections report the limitation rather
than silently selecting a subset. Geometry retains the existing viewer's own
validated size/time bounds. CPU calculations, CUDA/RTX execution and appearance
materials remain distinct capabilities.

The headless runner adds a compact `operator_view` object to its existing JSON
summary. It contains counts, machine declarations, replay review times and
unknown-data counts, and drift statuses and plotted segment indices. It grants
no write, motion, physical connection, qualification or procurement authority.

```sh
runner/target/debug/polyforge-runner --headless --once
python scripts/check-operator-view.py --report /tmp/operator-review.json
```

The second command checks the actual Bevy client against a prepared local
workspace containing the documented machine/window, NVIDIA twin and industrial
drift examples. It performs read-only requests and checks that ledger hashes are
unchanged. It does not seed examples, execute a scientific worker or contact
equipment. `scripts/smoke-runner.py` also verifies the new projection against an
isolated backend while retaining its existing job success/failure checks.

Pressure, temperature, FPGA acquisition or new live interfaces should enter
through the OS's typed gateway and clock/quality contracts first. The position
drift chart currently supports retained mm/rad data. A new source protocol or
physical endpoint is not implied by the presence of a visual panel.
