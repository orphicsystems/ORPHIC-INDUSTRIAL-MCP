"""Pure directory of the operation names advertised by the current service.

Module membership describes a computational contract, not worker installation,
equipment connectivity, data quality or qualification. The caller supplies the
authoritative registry; this directory never adds operations to that registry.
"""
from importlib import import_module


_FOUNDATION = frozenset({
    'validate_formulation', 'compile_campaign', 'simulate_cure',
    'propose_experiments', 'normalize_observation', 'verify_requirement',
})

# These labels describe responsibilities, not the presence of trained AI or a
# physical laboratory. Scientific kinetics remains in materials development;
# supply operations consume defined material identities and scoped evidence.
_MATERIAL_DEVELOPMENT = frozenset({
    'benchmark_data','material_learning','thermal_research','material_transformer',
    'material_discovery','physics','design','scientific_workers','processes',
    'manufacturing','process_learning','research','ingestion','gateway',
    'composite_development','development_trials','foundation','nvidia_research','digital_twins','polymer_informatics','material_assets',
    'development_gate','external_services','service_exchange','cell_planning','edge_buffer','mix_simulation','tooling','retrofit','signal_drift','measurement_evidence','molecular_screening','discovery_review','measurement_dynamics','material_optimization','continuum','tooling_completion',
    'compound_evidence','compound_models','compound_validation',
})
_SUPPLY_OPERATIONS = frozenset({'supply','material_handoff'})


def intelligence_layer(domain_id):
    if domain_id in _MATERIAL_DEVELOPMENT:
        return 'materials_and_process_development'
    if domain_id in _SUPPLY_OPERATIONS:
        return 'supply_operations'
    return 'shared_evidence_and_governance'

# Keep membership at the module's existing OPERATIONS seam instead of copying
# operation lists into another service registry. Imports are deferred so this
# directory can be imported while Service and its modules are being initialized.
_DOMAINS = (
    ('compound_evidence', 'Exact compound experimental evidence',
     'Frozen ingredient grades and amounts, process and exposure context, original response provenance and independent batch grouping.', 'compound_evidence'),
    ('compound_models', 'Compound response models',
     'Independent property heads, fixed grouped baselines, calibrated uncertainty and conservative mixture/process applicability.', 'compound_models'),
    ('compound_validation', 'Prospective compound prediction confirmation',
     'Freeze predictions for fresh preparations before outcomes, compare exact source-bound measurements and retain unresolved evidence.', 'compound_validation'),
    ('service_exchange', 'Bounded external report exchange',
     'Exact-request JSON/CSV import and configured read-only GET capture with retained original bytes and offline verification.', 'service_exchange'),
    ('tooling_completion', 'Mould assembly and offline machining plans',
     'Exact two-plate research assemblies, supported prismatic toolpaths and source-bound offline code verification.', 'tooling_completion'),
    ('commercial_operations', 'Internal journal, draft invoices and stock allocations',
     'Balanced source-declared accounts, exact invoice arithmetic and transactional internal reservation/release records.', 'commercial_operations'),
    ('measurement_dynamics', 'Temporal uncertainty and supplied-model estimation',
     'Full temporal covariance, causal support, declared linear state/noise models and bounded sensor observability.', 'measurement_dynamics'),
    ('material_optimization', 'Continuous material design and physical-pilot preparation',
     'Seeded constrained inverse search over exact learned models and source-bound specimen/test collection plans.', 'material_optimization'),
    ('continuum', 'Transient thin-cavity continuum research',
     'Mass-conserving isothermal finite-volume filling fields, numerical diagnostics and verified checkpoint continuation.', 'continuum'),
    ('molecular_screening', 'Molecular candidate screening',
     'Original candidate cohorts, explicit structural and descriptor constraints, frozen-reference diversity and reproducible screening.', 'molecular_screening'),
    ('discovery_review', 'Scientific discovery review',
     'Scoped draft hypotheses, directed source citations and discriminating test plans for separate scientific review.', 'discovery_review'),
    ('measurement_evidence', 'Correlated measurement evidence',
     'Source-bound full joint covariance, affine calibration, paired residuals, reproducible arithmetic and separate three-way conformance.', 'measurement_evidence'),
    ('signal_drift', 'Fixed-baseline signal drift',
     'Source-bound auxiliary signal eligibility, retained gaps and independent Rust EWMA/CUSUM diagnostics with frozen phase-II reference values.', 'signal_drift'),
    ('engineering_sources', 'Engineering source inventories',
     'Original ZIP byte identity, bounded member hashes and source/instruction separation without execution or label import.', 'engineering_sources'),
    ('retrofit', 'Residual-cell retrofit and auxiliary evidence',
     'Preserved OEM controller boundaries, recorded LinuxCNC/Machinekit/ROS2 telemetry, advisory limits and internal operator-role exception assignments.', 'retrofit'),
    ('tooling', 'Prototype tooling and dimensional evidence',
     'Source-bound CadQuery inserts, declared press/CNC envelopes, retained STEP/STL and exact-revision dimensional feedback.', 'tooling'),
    ('mix_simulation', 'Formulation-bound molecular and process screens',
     'Explicit LAMMPS mixtures, retained trajectory diagnostics and separately sourced SI slit/cooling checks before development review.', 'mix_simulation'),
    ('development_gate', 'Evidence before toll development',
     'Frozen prospective model confirmation, declared machine limits and budgeted toll-development review without ordering authority.', 'development_gate'),
    ('external_services', 'External development evidence',
     'Exact-batch compounding, testing and moulding requests, selected disclosure packets and reviewed source reports.', 'external_services'),
    ('cell_planning', 'Residual cell capacity',
     'Calendar proposals protect declared paid work and account for whole-interval machine and operator capacity.', 'cell_planning'),
    ('edge_buffer', 'Offline cell evidence',
     'Durable read-only packet buffering and idempotent replay retain source timestamps, configuration and signal quality.', 'edge_buffer'),
    ('polymer_informatics', 'Polymer molecular and rheology research',
     'Reduced-unit molecular references, ALCHEMI neighbor graphs, scoped rheology learning and source-bound formulation screening.', 'polymer_informatics'),
    ('material_assets', 'Material appearance evidence',
     'Retained MaterialX appearance inspection with explicit standard definitions and no inferred engineering properties.', 'material_assets'),
    ('nvidia_research', 'NVIDIA physics and reference models',
     'Actual Warp/Newton references and scoped PhysicsNeMo thermal learning through an isolated worker.', 'nvidia_research'),
    ('digital_twins', 'Scene projections and telemetry replay',
     'Versioned OpenUSD projections and recorded signal overlays with explicit source quality and freshness.', 'digital_twins'),
    ('composite_development', 'Composite formulation development',
     'Declared matrix/filler/additive and process grids with optional scoped property-model screening.', 'composites'),
    ('development_trials', 'Instrumented development trials',
     'Frozen candidate/process trial plans, actual-versus-prescribed evidence and reviewed research feedback.', 'development_trials'),
    ('material_handoff', 'Qualified material hand-off',
     'Exact application/process evidence for downstream alternative review; availability remains a separate decision.', 'material_handoff'),
    ('benchmark_data', 'External data and identity audit',
     'Retained external tables, reviewed identity revisions and fixed grouped split manifests.', 'benchmark_data'),
    ('material_learning', 'Material representations and benchmarks',
     'Versioned array representations, isolated baseline learners and paired residual models.', 'material_ml'),
    ('thermal_research', 'Thermal and trajectory research',
     'Explicit thermal protocols, bounded NPT verification and provisional density/diffusion analyses.', 'thermal_research'),
    ('material_transformer', 'Material transformer',
     'Typed features from declared quantities, compositions and retained computations.', 'materials'),
    ('material_discovery', 'Material discovery',
     'Research compilation, grouped property models and bounded candidate acquisition.', 'discovery'),
    ('supply', 'Material supply context',
     'Source-linked trade and GIS context, static flow scenarios and supplied-grade coverage.', 'supply'),
    ('physics', 'Material and process physics',
     'Parameterized viscosity, PVT, thermal, cure and stretch calculations.', 'physics'),
    ('design', 'Candidate design',
     'Bounded formulation and molecular candidate proposals with declared constraints.', 'design'),
    ('scientific_workers', 'Scientific workers',
     'Registered molecular descriptors, polymer construction and simulation adapters.', 'adapters'),
    ('geometry', 'Geometry and retained scenes',
     'Geometry imported from original artifacts with explicit units and provenance.', 'geometry'),
    ('processes', 'Manufacturing routes',
     'Material-form and process-route compilation with explicit efficiency accounting.', 'processes'),
    ('manufacturing', 'Manufacturing evidence',
     'Retained cycles and actual-versus-prescribed process analysis.', 'manufacturing'),
    ('process_learning', 'Process learning and advice',
     'Process models and bounded recommendations without machine commands.', 'learning'),
    ('research', 'Evidence-driven research',
     'Bayesian process models, experiment proposals and source-linked hypothesis checks.', 'research'),
    ('evidence', 'Evidence and definitions',
     'Source claims, evidence retrieval, canonical definitions and manual protocol compilation.', 'evidence'),
    ('ingestion', 'Measurement and process imports',
     'Retained measurement and cycle imports with inspectable curve transformations.', 'ingestion'),
    ('lifecycle', 'Qualification and lifecycle',
     'Scoped qualification, manufacturability, commercial and transfer assessments.', 'lifecycle'),
    ('gateway', 'Read-only cell acquisition',
     'Mapped exports, OPC UA and allowlisted read-only Modbus acquisition, session closure and explicit machine-write denial.', 'gateway'),
    ('packages', 'Portable evidence packages',
     'Purpose-scoped packages of retained ancestor records and original artifact bytes.', 'packages'),
    ('governance', 'Implementation and order governance',
     'Implementation audits, operating-order audits and immutable order revisions.', 'governance'),
    ('foundation', 'Scientific foundation',
     'Formulation and campaign contracts, synthetic controls and observation normalization.', None),
)


def catalog(operation_names):
    """Return nonempty domains covering each supplied operation exactly once.

    Domain IDs and their operation lists have stable ascending order. Unknown
    registered operations remain visible in ``platform``; known operations that
    the caller omits are never advertised. Each call returns independent plain
    dictionaries/lists and performs no capability, worker or network probes.
    """
    if isinstance(operation_names, (str, bytes)):
        raise ValueError('The operation registry must be an iterable of names')
    registered = set(operation_names)
    if any(not isinstance(name, str) or not name.strip() for name in registered):
        raise ValueError('Registered operation names must be nonempty text')
    remaining = set(registered)
    domains = []
    for identity, name, description, module_name in _DOMAINS:
        members = (getattr(import_module('.' + module_name, __package__), 'OPERATIONS')
                   if module_name is not None else _FOUNDATION)
        operations = sorted(remaining.intersection(members))
        if operations:
            domains.append({'id': identity, 'name': name, 'description': description,
                            'intelligence_layer': intelligence_layer(identity),
                            'operations': operations})
            remaining.difference_update(operations)
    if remaining:
        domains.append({'id': 'platform', 'name': 'Computational platform',
                        'intelligence_layer': intelligence_layer('platform'),
                        'description': 'Program orchestration, shared result checks and other registered operations.',
                        'operations': sorted(remaining)})
    return sorted(domains, key=lambda domain: domain['id'])
