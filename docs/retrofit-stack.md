# Retrofit stack selection

The selected increment adds an actual bounded Modbus TCP reader and a retained
auxiliary-evidence path to the existing POLYFORGE OS. It reuses the gateway
worker, domain ledger, compiler, jobs and Rust/Bevy interfaces. The mechanical
production controller remains the owner of its process and motion loops.

## Selected implementations

| Component | Delivered role and practical boundary |
| --- | --- |
| PyModbus 3.11.4 | Actual isolated TCP acquisition with function codes 1/2/3/4, explicit scalar decoding, source-map bounds and a single read deadline. No writes, arbitrary function codes, register scan or RTU transport. |
| Existing asyncua 1.1.8 worker | Existing OPC UA read-only acquisition remains available alongside Modbus. Source status and timestamps retain their protocol meaning rather than being copied onto Modbus. |
| Gateway interface/session records | Exact machine, signal, source-map and work-order binding. Separate optional vendor status/Unix-time interpretation decides whether a reading can become a numeric cycle actual. |
| Standard-library auxiliary parsers | Actual bounded parsing of `linuxcnc_status`, `machinekit_status` and `ros2_joint_state` JSON exports, including units, explicit quality, original frame order and clock domains. These are retained formats, not live device drivers. |
| Standard-library recording analysis | Known-good position statistics and eligible adjacent-source-time slew, with explicit gaps, stale/unknown clocks and declared limit breaches. RMS position is descriptive; no predictive-maintenance model is established. |
| Retrofit plan and internal roster | Distinct primary/auxiliary identities, preservation of the primary controller revision, two to five role slots and grouped review cases. Null people, quality, source clocks and bounds remain unresolved. No notification or machine action is sent. |
| Engineering archive inventory | Bounded nonextracting ZIP reads, original/member hashes, reference categories and licence declarations. No archive source, internal instructions or model/training labels are executed or imported. |
| Existing computational programs | Eight default stages expand into sixteen ordinary workflow nodes. Explicit ordered result collections join both health results; source inventories are preparation data outside the execution loop. |
| Existing ledger, artifacts and export | Original recordings/archives, replayed derived decisions, internal review JSON and portable evidence packages share the current system of record. |
| Existing Rust client, Bevy and browser | Program execution and source/result inspection use the same backend. No independent controller, scheduler or machine-authority layer is added to a visual view. |

The gateway runtime lock has fourteen distributions, including the existing
asyncua dependency tree and the one added pure-Python PyModbus package. It selects
no PyModbus extras or further PyModbus runtime dependencies. Installation uses
the normal wheel, pinned hashes and `pip check` through
`scripts/setup-gateway.sh`; details are in the
[worker contract](modbus-worker.md). The auxiliary parsers and role routing add
no controller/ROS runtime dependency.

Modbus read completion does not establish good measurement quality or source
time. Native quality remains unknown and native status/source/server timestamps
remain null. An explicitly sourced vendor status register and Unix-time register
can supply a separate acceptance interpretation. Missing evidence masks numeric
cycle actuals while preserving decoded/raw values. Sequential snapshots remain
non-atomic, including partial failures.

## Auxiliary controller and robotics choices

| Framework or interface | Current selection and next useful scope |
| --- | --- |
| LinuxCNC | A selectable auxiliary profile and explicit recorded-status format are implemented. No LinuxCNC runtime, real-time kernel, HAL component or servo driver is installed. A future retrofit can target a separate manual mill, secondary fixture or auxiliary axis with its own equipment/driver validation. Primary residual Engel/Bekum and FANUC/Siemens units remain untouched. |
| Machinekit | A separate selectable auxiliary controller family with the same bounded exported-status fields. Runtime revisions can be declared or left null, but installation/binding remains unresolved. No Machinekit process, bus or motion path is started. |
| ROS 2 | The fixed JointState recording parser is implemented. Joint types and source SI units are explicit; names are joined per frame and ROS time is not wall-clock freshness. `ros2_telemetry_bridge` selects this recording role without binding `rclpy`, robot hardware, a URDF, collision geometry or a motion planner. |
| ROS-Industrial / manufacturer robot drivers | No live driver is installed or bound. A later choice needs the actual robot/controller, supported driver, network contract, source clocks/quality and end-of-arm/tooling requirements. A telemetry recording does not authorize tending or demoulding motion. |
| open62541 | No additional C OPC UA stack is selected. The existing isolated asyncua path already supplies the current read contract. Choose another implementation for a concrete supported gateway/platform requirement while preserving the same source and acquisition identities. |
| Modbus TCP equipment gateway | The actual client can read a separately configured allowed map. Equipment routes require a declared operator-managed private network and same-machine source evidence. That declaration does not prove device authenticity, calibration or connectivity, and native Modbus has no authentication. |
| FANUC FOCAS / Siemens-specific interfaces | No manufacturer driver is installed or bound here. Select against the actual controller, firmware, supported interface and applicable SDK/licence terms. An open-source wrapper does not make a vendor SDK open source; FOCAS is not claimed to be an open-source stack. |
| Modbus RTU, serial, CAN, GPIO and discrete I/O | No transport or hardware driver is installed for this increment. Add a specific read-only device contract when an identified residual control requires it; package availability alone does not establish integration. |
| PLC/HAL/servo/motion or recipe write-back | No command path is supplied. Primary controller logic and safety loops stay local. A different future scope would need its own explicit implementation and release; an advisory review or valid recording supplies no write authority. |

The plan always distinguishes the primary machine from the auxiliary target.
A non-null runtime revision is a source declaration, not installation evidence.
The current assessment therefore retains `hold_for_equipment_binding` and false
runtime/motion flags rather than inferring hardware from a selected family name.

## Business priorities in the existing OS

The intended offer is qualified technical short-run or bridge production in
engineering resins, supported by rapid insert development and traceable
materials-to-part evidence. The software supports preparing that offer; the
synthetic examples do not establish an available production cell, qualified
customer part, order pipeline or delivery promise.

| Priority | Existing support and evidence still needed |
| --- | --- |
| Qualified short-run / bridge parts | Application, exact assembly/part/grade/machine/tool/recipe scope, qualification plans, measured process-window assessments and responsible releases already exist. Actual scoped physical confirmation and operator/equipment readiness must support a production commitment. |
| Rapid prototype inserts | The current CadQuery worker generates inspectable housing/core/cavity solids and STEP/STL exports, with declared cell-fit and dimensional evidence. This is a prototype route; gates, cooling, ejection, fixtures, CAM and cutting release remain separate engineering work. |
| Materials-to-part lineage | Existing formulation/definition, batch/lot, work-order, cycle, specimen, inspection and external-report records retain exact identities and source context. Retrofit readings add declared process evidence without filling unknown conditioning, ageing or grade composition. |
| Productive residual machine hours | The current capacity planner preserves declared protected paid work before proposing CNC tooling/development intervals, subject to machine and aggregate staff calendars. A two-to-five-slot review roster does not establish available staff hours, skills or reservations. Unknown calendars stay unknown. |
| Agent-assisted quoting | `demand_evidence`, `offer_revision`, `cost_snapshot`, `tooling_option` and `evaluate_quote` support source-linked draft offers and declared yield/cost/tool-amortization scenarios. Agents use the existing API/MCP operations; no autonomous customer contact, offer sending or order acceptance is supplied. |
| Regional response and turnaround | Account/inquiry/RFQ records, sourced supplier quotes and declared calendars can inform a reviewed proposal. Ontario/North American demand, spare capacity, repeat revenue and faster turnaround remain business hypotheses until supported by actual customer and execution evidence. |

Keep development/setup, tooling, verification and subsequent production costs
separate in proposals. A nonnegative allocated quote margin is conditional on
its declared inputs, not a realized margin or forecast. Supplier turnaround,
material/tool readiness and calendar proposals do not by themselves establish
an achievable delivery date. Useful pilot evidence includes the inquiry/RFQ
stage, quoted scope, actual setup/changeover effort, first accepted-part timing,
rejects, measured repeatability and subsequent buyer decisions.

These priorities use the existing [commercial lifecycle](lifecycle.md),
[cell planning](cell-planning.md), [development OS](development-os.md) and
[manufacturing priorities](manufacturing-priorities.md). They do not require a
second CRM, production scheduler or agent evidence store.

## Optional interfaces, views and FPGA I/O

| Option | Supported boundary and current state |
| --- | --- |
| Node-RED | Optional edge wiring or display client for a selected integration. It must use the same validated ingestion contract; a flow cannot create accepted measurements or issue controller commands merely because a node exists. No Node-RED runtime or MQTT broker is installed here. |
| Grafana with InfluxDB or TimescaleDB | Optional derived time-series views when retained trace volume warrants them. Preserve source and receive times, units, quality and original artifact links; these stores would be projections, not a replacement evidence ledger. No additional database is selected. |
| Arduino/PlatformIO or ESP-IDF | Optional firmware for identified non-safety sensors, buffering or discrete I/O. No board, wiring, electrical isolation, sample clock or firmware is bound. Version source/build/device identity alongside captures before using their readings. |
| FastAPI/Litestar, C/C++ open62541/libmodbus or custom Rust gateways | Alternative implementations for a concrete deployment/interface need. The existing local API, isolated protocol worker and Rust client already provide the selected boundary; adding a second server or ownership layer is not required for this increment. |
| Schemdraw and CadQuery/FreeCAD | Possible source-linked electrical/fixture documentation. Current CadQuery tooling remains selected; no sensor-bracket design, wiring schematic or FreeCAD automation is generated from unspecified equipment. |
| Qt/PySide, Dear PyGui or web dashboards such as Streamlit, Panel or Dash | Possible additional frontends for a defined operator need. This increment binds no additional UI framework; the existing browser and Bevy views already consume the backend. Another frontend must preserve source quality, clock domains, unknowns and scope rather than owning a second decision state. |
| Matplotlib, Plotly or pyqtgraph | Possible process/report plots when a concrete comparison helps the operator. No new live plotting or deterministic acquisition loop is bound here; plotted receive time cannot stand in for source time. |
| PyVista/VTK, Open3D or mesh viewers | Possible specialist geometry/trajectory inspection. Existing CAD and Bevy views remain selected; visual agreement does not establish dimensional, moulding, collision or machining acceptance. |
| Lattice FPGA with Yosys, nextpnr and a device-specific open flow | A possible future bounded edge counter, timestamping, buffering or non-safety I/O adapter. No FPGA, toolchain, bitstream or hardware driver is installed or bound by this implementation. |
| LiteX | A possible SoC/interconnect and firmware integration layer for a selected FPGA board. It does not supply verified machine I/O, a safety controller or a supported bitstream for every Lattice device. |

FPGA tooling is family- and device-specific. Project IceStorm concerns iCE40;
ECP5 commonly uses Project Trellis with a matching nextpnr backend. Yosys
synthesis, place-and-route support, configuration generation and board support
must each match the chosen device, package and flow. These examples do not imply
universal support for CrossLink or Certus families or every family variant.

If selected later, retain RTL, pin/clock constraints, device/board revision,
tool versions, build settings/logs, firmware and exact bitstream hashes as
versioned source/artifact evidence. Validate decoding, buffering, reset behavior
and timing against independent bench inputs before interpreting readings.
An FPGA timestamp has its own clock domain, synchronization/drift assumptions
and reset history; it does not repair an unknown controller clock automatically.

A generic FPGA or open toolchain is not a safety-rated interlock. This possible
role concerns deterministic non-safety I/O; primary OEM safety and motion
responsibilities remain with their existing controllers. Neither a bitstream
hash nor a successful synthesis run establishes physical/customer validation.

## Supplied resources and the materials/tooling boundary

The three uploaded archives are retained engineering references. The default
demo uses exact known archive hashes, reuses the earlier OpenPoly source and
prepares all inventories before the program is registered. Original source ZIPs
and index artifacts are replayed again for the internal review packet.

| Resource | Useful application within POLYFORGE |
| --- | --- |
| `composites-design-guide-master.zip` | Laminate terminology, layup/process knowledge and classical laminate calculations can inform a separately scoped laminate branch. Its typical UD/woven/NCF systems are not short-fibre injection grades, blow-moulding materials or LSR qualification evidence. Do not turn typical laminate values into firm formulation/process labels. |
| `moldgen-main.zip` | Composite compression/layup-tool geometry, parting/draft heuristics and hardware placement are useful design references. Its mesh offsets, warning-based omitted features and uniform expansion convention need separate engineering decisions. The existing CadQuery/OpenCASCADE solid/STEP path remains selected for the firm's prototype injection inserts. No upstream application or CAD code is executed by archive intake. |
| `Openpoly_benchmark-main.zip` | The exact duplicate source remains connected to the prior benchmark/identity audit. Molecular property baselines can inform representation research, while missing grade/formulation/process/conditioning/ageing evidence remains unknown. Intake does not load weights or import training labels. |

The [resource assessment](retrofit-resource-assessment.md) records actual
algorithms, source licences/declarations, dataset grain, duplicate identification
and limitations. The [tooling stack](tooling-stack.md) retains the chosen BRep,
metrology and machining hand-off; the [material-learning guide](material-learning.md)
retains grouped benchmark and outdoor-grade pilot requirements.

This retrofit path adds operational evidence beside those modules. It does not
calculate fibre orientation, blow-mould parison behavior, LSR adhesion, UV life,
robot collisions or a production toolpath from auxiliary position recordings.
Material and process models continue to need their own exact formulation,
machine-window and external-test evidence.

## Internal review and physical deployment

The current hand-off is an internal research packet: retained source clocks,
quality and breach checks; grouped role assignments with unassigned people
visible; and original source archives/recordings in the existing export path.
It sends no email, Slack message, SMS, supplier order or machine command.

A later physical read deployment starts with the actual controller/interface
revision and a documented signal map. For Modbus, that includes zero-based
addresses, types, order/scaling, invalid sentinels and any vendor status/Unix-time
semantics. Clock and calibration evidence must support the intended use rather
than being inferred from a successful connection. For an auxiliary retrofit,
select and validate the specific secondary machine/runtime/driver independently
of the preserved primary controller.

The [retrofit guide](retrofit.md) covers commands, API payloads, exact source
cache identities, the joined workflow and review/export behavior.
[Auxiliary telemetry](auxiliary-telemetry.md), [gateway contracts](gateway.md)
and [offline edge buffering](edge-buffer.md) describe the existing source-data
boundaries. Final execution evidence belongs in the retained run report and
verification record, not an inferred installation or qualification claim.
