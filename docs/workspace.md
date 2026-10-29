# POLYFORGE operator workspace

The browser client shares the same record ledger and scientific operation API as the Bevy runner. The product identity is POLYFORGE; the internal `polyforge` Python package and existing schema names remain compatible.

## Research

Existing campaign creation, formulation accounting, campaign compilation, fictional cure simulation, experiment proposals, source retention, observation import, and provenance exports remain available.

## Manufacturing

- Register parts with exact material-grade and process references.
- Configure assemblies from retained parts and quantities.
- Register specific machine/controller/process/interface capabilities; registration does not establish a live connection or write capability.
- Bind work orders to retained recipes, tools, assemblies and lots. The backend checks compatibility.
- Record cycles and part-mass inspections with explicit capture origin.
- Plot retained pack pressure against the prescribed recipe and inspect cycle/measurement ancestry.
- Submit cycle analysis as an asynchronous worker job.

The **Load manufacturing example** action explicitly creates fictional outdoor-enclosure and seal records, a synthetic machine configuration, three material lots and 24 cycles with synthetic mass observations. It does not connect equipment or imply physical production.

Tools and recipes can be registered through the record workbench; selecting a record kind supplies an editable schema example with available retained IDs.

## Process learning

1. Select a work order defining the manufacturing scope.
2. Create a dataset from compatible completed part-mass inspections. Reserve an entire lot for held-out evaluation.
3. Submit a process-model job. The model card displays coefficients, observed feature range, calibration residual and held-out RMSE.
4. Define the permitted pressure range and maximum step for a work order.
5. Request a target-mass recommendation using a retained model and envelope.
6. Inspect proposed or blocked outcomes and their reasons. Accept or reject an advisory proposal with an actor and rationale.

Acceptance records a disposition. It does not transmit a machine command or change the recipe. Models and examples retain their evidence nature and qualification status.

## Worker jobs

The job view uses `/api/jobs` to show queued, running and terminal attempts. Supported jobs can be cancelled or retried as a distinct attempt. A successful job links to its retained result; failures retain their error status.

Polling updates job and result panels without reconstructing open editors or work forms. Connection interruptions preserve the displayed records and user-entered fields. Scientific work and process records remain available in the evidence inspector and JSON ancestry exports.

## Browser smoke check

`python tests/engine_browser.py` runs an isolated browser workflow when Playwright and Chromium are available. It owns a temporary ledger/server and does not alter the current research workspace.

## v0.3 scientific platform

The browser extension in `engine.js` and `engine.css` adds explicit working views while preserving the original research, manufacturing, learning and job flows:

- **Materials & routes:** declare source-linked grade/form/mechanism profiles, retain process routes and layered architectures, compile manufacturing plans, record continuous-run/segment genealogy and account for material/recovery streams. The 18 route contracts keep unsupported physics and missing data explicit.
- **Scientific tools:** configure PolyMetriX descriptors, COSMolKit molecular analysis, PolyConstruct coordinate construction, molrs trajectory analysis and GROMACS preparation/execution. Capability cards report the backend's actual installed/registered state and version. Geometry import retains parsed scene records for the Bevy runner; the browser does not invent a 3D simulation.
- **Sources & artifacts:** retain original file bytes with nature, capture channel and permitted uses; inspect/download originals; submit measurement CSV import, curve transforms, process-cycle import and geometry parsing. Browser uploads are limited to 10 MiB so base64 requests fit the API's bounded JSON envelope.
- **Research loop:** create source-linked questions and hypotheses, fit covariance-aware Bayesian process models from retained dataset snapshots, propose cost-bounded experiments, compare compatible candidates and retain explicit research iterations/stopping inputs.
- **Qualification & offers:** create exact-scope qualification plans, select evidence for evaluation, freeze confirmation candidates/new lots, propose process windows and record release dispositions. Synthetic or insufficient evidence remains inconclusive and cannot authorize release. The draft quote form creates a SKU, cost snapshot, tooling scenario and offer, then evaluates yield/cost denominators; it sends nothing externally.
- **Workflows:** compile dependency nodes with explicit result bindings, start a new run, inspect node outcomes and request cancellation. The default example is bounded GROMACS preparation followed by execution of that exact retained preparation.
- **Cell acquisition:** register source signal definitions and read-only interface capabilities, open a work-order-bound session, import retained exports or explicitly read configured/allowlisted OPC UA signals. Endpoint/NodeId/credential values are not accepted by the read form. No machine-write operation is available.
- **Implementation plan:** audit retained operating-order context and create immutable planned revisions without reassigning historical cycles; render the service's revised work-package manifest, including priority, dependencies, implemented operations, delivery evidence and remaining external prerequisites. It does not infer completion from a static marketing label.

The general operation dialog discovers registered operation names from service state/capabilities and provides editable inputs for additional operations. The lifecycle workbench exposes all supported lifecycle record contracts with retained IDs and explicit assumptions. More common qualification and quote paths have dedicated forms.

The audited material-learning operations use that dialog and the existing **Computational programs** view. `polyforge material-lab-demo` retains/compiles a synthetic grade/formulation/process/ageing program with versioned fingerprints, one frozen grouped split, inexpensive benchmarks, paired residuals and selected thermal analyses. Its water NPT reference has a separate source/material scope. The native Bevy program view exposes the same completed stages, original results and evidence package. See [the pilot guide](material-learning.md) for source imports, unresolved identity/context and the blank evidence collection template.

Result polling refreshes retained-result containers, workflow status and acquisition state without replacing open editors. Fast jobs also refresh results immediately so terminal states cannot be missed between polls.

`python tests/platform_browser.py` exercises the isolated v0.3 browser workflow when Playwright/Chromium and the corresponding backend are installed. Real optional scientific operations are exercised only when capabilities report their backends registered. No dependency installation, arbitrary equipment discovery or external connection is performed by the browser check.
