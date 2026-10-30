"""Read-only implementation/order audits and immutable operating-order revisions.

Availability describes software and retained assertions. It never authenticates
physical evidence, establishes qualification, or authorizes machine commands.
"""
from collections import Counter
from copy import deepcopy
import hashlib
from pathlib import Path

from .ledger import canonical
from .manufacturing import convert_value

OPERATIONS = frozenset({'audit_work_orders', 'revise_work_order', 'audit_implementation'})
REVISION = 'polyforge.governance/0.1'
ROOT = Path(__file__).resolve().parents[1]
STATUSES = frozenset({'available', 'build_required', 'awaiting_binding',
                      'awaiting_evidence', 'not_selected', 'superseded'})
REVISION_FIELDS = frozenset({'name', 'assembly_id', 'part_id', 'machine_id', 'tool_id',
                           'recipe_id', 'lot_id', 'target_quantity', 'nature', 'notes',
                           'build_configuration_id', 'sku_id'})


def _text(data, field):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field} must be nonempty text')
    return value


class Governance:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger

    def _work_orders(self, records, selected=None):
        by_id = {r['id']: r for r in records}
        orders = [r for r in records if r['kind'] == 'work_order']
        if selected is not None:
            if (not isinstance(selected, list) or len(selected) > 1000 or
                    any(not isinstance(key, str) or not key for key in selected) or
                    len(set(selected)) != len(selected)):
                raise ValueError('work_order_ids must contain at most 1000 distinct record IDs')
            for key in selected:
                if key not in by_id or by_id[key]['kind'] != 'work_order':
                    raise ValueError('Every selected ID must reference a work_order')
            orders = [by_id[key] for key in selected]
        superseded = {r['payload'].get('supersedes') for r in records if r['kind'] == 'work_order'}
        reports = [self._order_report(order, records, by_id, superseded) for order in orders]
        return {'schema': 'polyforge.work_order_audit/0.1', 'revision': REVISION,
                'orders': reports,
                'summary': {'order_count': len(reports),
                            'inconsistent_orders': sum(r['audit_status'] == 'inconsistent' for r in reports),
                            'orders_with_missing_data': sum(r['missing_data_count'] > 0 for r in reports),
                            'superseded_orders': sum(r['revision_status'] == 'superseded' for r in reports)},
                'physical_authenticity_established': False, 'machine_write_enabled': False,
                'policy': 'Targets are plans; completed cycles supply a nominal cavity-output estimate, never an accepted-quality count.'}

    def _order_report(self, order, records, by_id, superseded):
        data = order['payload']; checks = []; missing = []
        def check(code, passed, detail, ids=()):
            checks.append({'code': code, 'status': 'pass' if passed else 'fail',
                           'detail': detail, 'record_ids': list(ids)})
        def ref(field, kind, payload=data):
            key = payload.get(field)
            record = by_id.get(key) if isinstance(key, str) else None
            if not record or record['kind'] != kind:
                check('reference_' + field, False, f'{field} must reference {kind}')
                missing.append({'record_id': order['id'], 'field': field})
                return None
            return record
        assembly = ref('assembly_id', 'assembly'); part = ref('part_id', 'part')
        machine = ref('machine_id', 'machine'); tool = ref('tool_id', 'tool')
        recipe = ref('recipe_id', 'recipe'); lot = ref('lot_id', 'lot')
        grade = ref('grade_id', 'grade', part['payload']) if part else None
        material = ref('material_id', 'material', grade['payload']) if grade else None
        if assembly and part:
            components = assembly['payload'].get('components', [])
            if not isinstance(components, list):
                components = []
            check('assembly_part', any(isinstance(c, dict) and c.get('part_id') == part['id'] for c in components),
                  'The produced part must belong to the exact assembly.', (assembly['id'], part['id']))
        if part and tool:
            check('tool_part', tool['payload'].get('part_id') == part['id'],
                  'The tool must make this part revision.', (tool['id'], part['id']))
            check('tool_process', tool['payload'].get('process') == part['payload'].get('process'),
                  'Tool and part process routes must match.', (tool['id'], part['id']))
        if recipe and machine and tool:
            check('recipe_bindings', recipe['payload'].get('machine_id') == machine['id'] and
                  recipe['payload'].get('tool_id') == tool['id'],
                  'The prescribed recipe must bind the same machine and tool.', (recipe['id'], machine['id'], tool['id']))
        if part and machine:
            processes = machine['payload'].get('processes', [])
            check('machine_process', isinstance(processes, list) and part['payload'].get('process') in processes,
                  'The machine declaration must include the part process.', (machine['id'], part['id']))
        if lot and grade:
            check('lot_grade', lot['payload'].get('grade_id') == grade['id'],
                  'The lot must have the exact part grade.', (lot['id'], grade['id']))
        for field, kind in (('build_configuration_id', 'build_configuration'), ('sku_id', 'sku_configuration')):
            if field in data:
                configuration = ref(field, kind)
                if configuration and assembly:
                    check(field + '_assembly', configuration['payload'].get('assembly_id') == assembly['id'],
                          'The configuration must bind the exact assembly.', (configuration['id'], assembly['id']))
        nature = data.get('nature', 'unknown')
        check('order_origin', nature in ('physical', 'synthetic'), 'Order origin must be explicit.')
        origins = {name: record['payload'].get('nature', 'unknown') if record else 'unknown'
                   for name, record in (('machine', machine), ('lot', lot), ('grade', grade), ('material', material))}
        if nature == 'physical':
            check('physical_context_origin', all(value != 'synthetic' for value in origins.values()),
                  'Synthetic context cannot support a physical operating order.')
            for name, value in origins.items():
                if value not in ('physical', 'synthetic'):
                    missing.append({'record_id': order['id'], 'field': name + '.nature', 'state': 'unknown'})
        quantity = data.get('target_quantity')
        valid_quantity = isinstance(quantity, int) and not isinstance(quantity, bool) and quantity > 0
        check('planned_target', valid_quantity, 'The target is a positive planned part quantity.')
        cycles = [r for r in records if r['kind'] == 'cycle' and r['payload'].get('work_order_id') == order['id']]
        cycle_ids = {r['id'] for r in cycles}
        inspections = [r for r in records if r['kind'] == 'inspection' and r['payload'].get('cycle_id') in cycle_ids]
        outcomes = Counter(r['payload'].get('status', 'unknown') for r in cycles)
        parameters = recipe['payload'].get('parameters', {}) if recipe else {}
        if not isinstance(parameters, dict):
            parameters = {}
        if not parameters:
            missing.append({'record_id': recipe['id'] if recipe else order['id'], 'field': 'parameters'})
        for cycle in cycles:
            p = cycle['payload']
            check('cycle_origin', p.get('nature') == nature,
                  'Cycle and work-order origins must match.', (cycle['id'], order['id']))
            check('cycle_outcome', p.get('status') in ('completed', 'rejected', 'interrupted'),
                  'Interrupted/rejected outcomes remain distinct from completed cycles.', (cycle['id'],))
            actuals = p.get('actuals', {})
            if not isinstance(actuals, dict):
                actuals = {}
            for parameter, prescribed in parameters.items():
                actual = actuals.get(parameter)
                if not isinstance(actual, dict) or 'value' not in actual or 'unit' not in actual:
                    missing.append({'record_id': cycle['id'], 'field': 'actuals.' + parameter})
                    continue
                try:
                    convert_value(actual['value'], actual['unit'], prescribed['unit'])
                except (ValueError, KeyError, TypeError):
                    check('actual_quantity_units', False, 'Actual and prescribed quantities must have compatible units.', (cycle['id'],))
            if not any(r['payload'].get('cycle_id') == cycle['id'] for r in inspections):
                missing.append({'record_id': cycle['id'], 'field': 'inspection_evidence'})
        for inspection in inspections:
            p = inspection['payload']
            check('inspection_origin', p.get('nature') == nature,
                  'Inspection and order origins must match.', (inspection['id'], order['id']))
            for field in ('property', 'unit', 'uncertainty', 'method_revision', 'conditions'):
                if field not in p or p[field] is None:
                    missing.append({'record_id': inspection['id'], 'field': field})
            if p.get('qualifier', '=') != '=':
                missing.append({'record_id': inspection['id'], 'field': 'uncensored_value', 'state': 'censored'})
        cavities = tool['payload'].get('cavity_count') if tool else None
        valid_cavities = isinstance(cavities, int) and not isinstance(cavities, bool) and cavities > 0
        if not valid_cavities:
            missing.append({'record_id': tool['id'] if tool else order['id'], 'field': 'cavity_count'})
        estimate = outcomes['completed'] * cavities if valid_cavities else None
        failed = any(item['status'] == 'fail' for item in checks)
        evidence_ids = [order['id'], *[r['id'] for r in (assembly, part, machine, tool, recipe, lot, grade, material) if r],
                        *[r['id'] for r in cycles], *[r['id'] for r in inspections]]
        return {'work_order_id': order['id'], 'name': data.get('name'), 'nature': nature,
                'operating_status': 'planned', 'revision_status': 'superseded' if order['id'] in superseded else 'current',
                'supersedes': data.get('supersedes'), 'checks': checks,
                'audit_status': 'inconsistent' if failed else ('missing_data' if missing else 'context_consistent'),
                'grade_origin': {'grade_id': grade['id'] if grade else None,
                                 'nature': origins['grade'], 'material_nature': origins['material'],
                                 'supplier': grade['payload'].get('supplier') if grade else None,
                                 'specification_revision': grade['payload'].get('specification_revision') if grade else None,
                                 'authenticity_established': False},
                'declared_context_origins': origins,
                'target_quantity': quantity, 'target_basis': 'planned_parts',
                'cycle_count': len(cycles), 'cycle_outcomes': dict(outcomes),
                'completed_cycle_output_estimate': estimate, 'output_estimate_unit': 'nominal_cavity_opportunities',
                'output_estimate_assumptions': 'Completed-cycle count × declared cavity count; cavity fill, scrap and acceptance are unestablished.',
                'accepted_quality_quantity': None, 'quality_acceptance_established': False,
                'missing_data': missing, 'missing_data_count': len(missing),
                'evidence_ids': list(dict.fromkeys(evidence_ids)), 'machine_write_enabled': False}

    def audit(self):
        """Read the current plan and implementation without appending records."""
        return self._implementation_report(self.ledger.list())

    def _implementation_report(self, records):
        operations = set(self.service.operation_names())
        capabilities = deepcopy(self.service.adapters.capabilities())
        inventory = Counter(r['kind'] for r in records)
        orders = []
        def track(key, title, priority, dependencies=(), expected=(), paths=(), kinds=(), status=None, blockers=(), extra=()):
            dependencies=(dependencies,) if isinstance(dependencies,str) else dependencies
            expected=(expected,) if isinstance(expected,str) else expected
            paths=(paths,) if isinstance(paths,str) else paths
            absent = sorted(set(expected) - operations)
            missing_paths = [path for path in paths if not (ROOT / path).is_file()]
            if status is None:
                status = 'build_required' if absent or missing_paths else 'available'
            elif status == 'available' and (absent or missing_paths):
                status = 'build_required'
            details = [{'type': 'implementation', 'path': path, 'present': path not in missing_paths} for path in paths]
            details += [{'type': 'operation_registration', 'name': op, 'registered': op in operations} for op in expected]
            details += [{'type': 'retained_records', 'kind': kind, 'count': inventory[kind],
                         'authenticity_established': False} for kind in kinds]
            details += list(extra)
            unresolved = [blockers] if isinstance(blockers,str) else list(blockers)
            if absent:
                unresolved.append('Unregistered operations: ' + ', '.join(absent))
            if missing_paths:
                unresolved.append('Missing implementation files: ' + ', '.join(missing_paths))
            orders.append({'id': key, 'title': title, 'priority': priority, 'status': status,
                           'dependencies': list(dependencies), 'operations': list(expected),
                           'blockers': unresolved, 'evidence': details})
        track('identity', 'Apply the final POLYFORGE identity', 0, paths=('polyforge/__init__.py',),
              extra=({'type': 'user_directive', 'value': 'POLYFORGE', 'authority': 'final explicit identity'},))
        track('earlier_identity', 'Earlier POLY4GE identity', 0, status='superseded', dependencies=('identity',),
              extra=({'type': 'user_directive', 'value': 'POLY4GE', 'superseded_by': 'POLYFORGE'},))
        track('workspace', 'Use the existing isolated repository workspace', 0, paths=('pyproject.toml', 'runner/Cargo.toml'),
              extra=({'type': 'runtime', 'repository_root': str(ROOT), 'new_checkout_required': False},))
        track('ledger', 'Keep POLYFORGE evidence and domain revisions authoritative', 0, paths=('polyforge/ledger.py',),
              kinds=('material', 'grade', 'lot'),
              extra=({'type': 'integrity', 'result': self.ledger.verify_chain(), 'authenticity_established': False},))
        track('raw_artifacts', 'Retain original files and immutable artifact identities', 0, ('ledger',),
              paths=('polyforge/artifacts.py',), kinds=('evidence_artifact',),
              status=None if hasattr(self.service, 'artifacts') else 'build_required')
        track('source_claims', 'Separate sources, extracted claims and interpretations', 0, ('raw_artifacts',),
              expected=('register_claim',), paths=('polyforge/evidence.py',), kinds=('source', 'claim'))
        track('evidence_index', 'Retrieve evidence with exact identity and context filters', 1, ('source_claims',),
              expected=('search_evidence', 'resolve_definition'), paths=('polyforge/evidence.py',))
        track('scientific_compiler', 'Compile family-aware campaigns and sealed material-research workflows', 0, ('ledger',),
              expected=('validate_formulation', 'compile_campaign', 'compile_material_research', 'transform_materials','propose_composite_formulations'),
              paths=('polyforge/science.py', 'polyforge/materials.py', 'polyforge/discovery.py', 'polyforge/supply.py','polyforge/composites.py'),
              kinds=('campaign', 'compiled_plan', 'material_definition', 'feature_schema', 'discovery_spec', 'discovery_ir', 'discovery_compilation','composite_design_space','composite_design_proposal'))
        track('measurement_ingestion', 'Import measurements and process histories without losing originals', 1,
              ('raw_artifacts', 'scientific_compiler'),
              expected=('ingest_measurement_csv', 'derive_curve_features', 'normalize_process_csv', 'import_benchmark_dataset', 'reconcile_benchmark_dataset', 'create_benchmark_split','compile_development_trial','assess_development_trial'),
              paths=('polyforge/ingestion.py','polyforge/benchmark_data.py','polyforge/development_trials.py'), kinds=('observation', 'inspection', 'transform_run','benchmark_dataset','benchmark_split','development_trial_plan','development_trial_assessment'))
        track('compound_prediction_contracts', 'Model exact compound recipes, process histories and property-specific exposure conditions', 1,
              ('measurement_ingestion','models','raw_artifacts'),
              expected=('import_compound_evidence','audit_compound_evidence','prepare_compound_collection',
                        'fit_compound_models','predict_compound_properties','verify_compound_models',
                        'freeze_compound_confirmation','assess_compound_confirmation','verify_compound_confirmation'),
              paths=('polyforge/compound_evidence.py','polyforge/compound_models.py','polyforge/compound_validation.py',
                     'tests/test_compound_evidence.py','tests/test_compound_models.py','tests/test_compound_confirmation.py'),
              kinds=('compound_profile','compound_study_plan','compound_dataset','compound_model_fit','compound_confirmation_assessment'),
              extra=({'type':'boundary','value':'Exact ingredient grades/fractions, independent preparation groups, fixed validation-only model selection and calibrated conditional predictions do not establish physical validity. Missing/censored responses and unsupported mixture/process combinations remain withheld.'},))
        compound_confirmations = [r for r in records if r['kind']=='compound_confirmation_assessment'
            and r['payload'].get('nature')!='synthetic' and r['payload'].get('reported_prediction_validation_passed') is True]
        track('actual_compound_confirmation', 'Confirm compound predictions against fresh exact-scope measured evidence', 2,
              ('compound_prediction_contracts','physical_campaign'),
              status='available' if compound_confirmations else 'awaiting_evidence',
              kinds=('compound_confirmation_plan','compound_confirmation_assessment'),
              blockers=() if compound_confirmations else ('No accepted non-synthetic prospective compound prediction confirmation is retained. Exact grade/formulation, batches, process/exposure/method/uncertainty and independent results are required.',),
              extra=({'type':'boundary','value':'A source-reported numerical confirmation is conditional on declared provenance and population. It does not authenticate a laboratory, prove external blinding or grant part qualification/production release.'},))
        for name, key, expected in (
                ('PolyMetriX', 'polymetrix', ('describe_polymer',)),
                ('PolyConstruct', 'polyconstruct', ('build_polymer',)),
                ('COSMolKit', 'cosmolkit', ('analyze_structure',)),
                ('molrs', 'molrs', ('analyze_trajectory',)),
                ('GROMACS', 'gromacs', ('prepare_md', 'run_md','compile_thermal_md_protocol','run_thermal_verification','analyze_density_temperature','analyze_diffusion_window'))):
            capability = next((c for c in capabilities if c.get('name') == name), None)
            ready = bool(capability and capability.get('installed') and
                         capability.get('adapter_registered', capability.get('registered', False)))
            status = 'build_required' if set(expected) - operations else ('available' if ready else 'awaiting_binding')
            track(key, name + ' bounded scientific worker', 1, ('raw_artifacts', 'scientific_compiler'),
                  expected=expected, paths=('polyforge/adapters.py', 'workers/scientific_worker.py'), status=status,
                  blockers=() if ready else ('Configure the pinned scientific worker and required backend data; no backend is inferred from an upload filename.',),
                  extra=({'type': 'backend_capability', 'value': capability},))
        track('bevy_runner', 'Use Bevy for interactive and headless execution views', 0, ('ledger', 'scientific_compiler'),
              paths=('runner/src/main.rs', 'runner/src/lib.rs'),
              extra=({'type': 'boundary', 'value': 'ECS projections are session-local; the Python ledger retains authoritative IDs.'},))
        track('geometry_views', 'Retain geometry, timed trajectories, OpenUSD scenes and separate appearance assets', 1, ('raw_artifacts', 'bevy_runner'),
              expected=('import_geometry','export_twin_snapshot','inspect_materialx_asset'),
              paths=('polyforge/geometry.py', 'runner/src/geometry.rs','polyforge/digital_twins.py','workers/nvidia/polyforge_nvidia_worker/usd.py',
                     'polyforge/material_assets.py','workers/nvidia/polyforge_nvidia_worker/materialx_asset.py'),
              kinds=('scene_geometry','twin_definition','twin_snapshot','material_appearance_asset','material_appearance_failure'),
              extra=({'type':'boundary','value':'OpenUSD is a source-linked scene projection; missing geometry/physical properties remain unknown. Export does not establish SimReady validation or a physical twin.'},
                     {'type':'boundary','value':'MaterialX validates resource-free appearance documents and retains unresolved categories. Appearance identity does not bind density, rheology, conductivity, strength, solver parameters or qualification.'}))
        track('models', 'Fit process, material, residual, thermal and viscosity models with frozen grouped benchmarks', 1, ('measurement_ingestion',),
              expected=('fit_process_model', 'fit_bayesian_process_model', 'build_material_dataset', 'fit_material_model',
                        'build_material_representation','import_material_representation','benchmark_material_model','fit_material_residual_model','predict_material_model',
                        'build_nvidia_thermal_dataset','fit_nvidia_thermal_surrogate','predict_nvidia_thermal_surrogate',
                        'build_rheology_dataset','fit_rheology_surrogate','predict_rheology_surrogate'),
              paths=('polyforge/learning.py', 'polyforge/research.py', 'polyforge/discovery_models.py', 'polyforge/discovery.py',
                     'polyforge/material_ml.py','polyforge/ml_worker.py','workers/materials/polyforge_materials_worker.py',
                     'polyforge/nvidia_research.py','polyforge/nvidia_worker.py','workers/nvidia/polyforge_nvidia_worker/surrogate.py',
                     'polyforge/polymer_informatics.py','workers/nvidia/polyforge_nvidia_worker/rheology.py'),
              kinds=('dataset_snapshot', 'process_model', 'bayesian_model', 'material_feature_table', 'material_dataset', 'material_model',
                     'material_representation','benchmark_result','material_residual_model','material_model_predictions',
                     'nvidia_thermal_dataset','nvidia_thermal_surrogate','nvidia_thermal_predictions',
                     'rheology_dataset','rheology_surrogate','rheology_predictions'),
              extra=({'type':'worker_configuration','configured':self.service.material_ml.worker.worker_python.is_file(),
                      'setup_script':'scripts/setup-materials.sh','physical_accuracy_established':False},
                     {'type':'worker_configuration','engine':'nvidia_reference','configured':self.service.nvidia_research.worker.worker_python.is_file(),
                      'setup_script':'scripts/setup-nvidia.sh','dependency_profile':'cpu_reference',
                      'device_availability':'requires_retained_runtime_probe','physical_accuracy_established':False},
                     {'type':'boundary','value':'PhysicsNeMo learns bounded homogeneous conduction and two-input viscosity references. Train-only preprocessing, grouped holdouts and applicability checks do not establish industrial material performance or calibrated uncertainty.'},
                     {'type':'boundary','value':'Viscosity models retain temperature/shear units, missing targets and exact source context. Reduced-unit MD, atomic neighbors and appearance assets do not generate Pa*s labels or grade-specific constitutive parameters.'}))
        track('continuous_material_design', 'Search bounded continuous formulations against a frozen, replayed material model', 1,
              ('models','formulation_design'),
              expected=('optimize_material_design','verify_material_design'),
              paths=('polyforge/material_optimization.py','tests/test_material_optimization.py'),
              kinds=('inverse_design_plan','material_design_optimization','material_design_verification'),
              extra=({'type':'boundary','value':'Adaptive coordinate/perturbation search is bounded to eight varying features and 1024 evaluations. Exact source-table/model replay and declared uncertainty constraints do not establish global optimality, synthesizability, chemical applicability, calibrated coverage or production qualification.'},))
        track('prospective_material_pilot', 'Prepare exact material pilot groups, tests and blank prospective collection templates', 1,
              ('continuous_material_design','external_development_services','development_procurement_gate'),
              expected=('compile_material_pilot',),
              paths=('polyforge/material_optimization.py','polyforge/material_optimization_demo.py'),
              kinds=('material_pilot_plan','material_pilot_compilation'),
              extra=({'type':'boundary','value':'Missing machine, grade/formulation, quantity, independent groups, provider or test context remains blocked. Complete declarations prepare data collection only; no specimens, observations, inventory reservations, external execution or procurement are created.'},))
        track('recursive_research', 'Retain hypotheses, next experiments and recursive stopping decisions', 1, ('models',),
              expected=('propose_model_experiments', 'evaluate_hypothesis', 'compare_candidates', 'rank_material_candidates', 'advance_material_research','advance_development_trial'),
              paths=('polyforge/research.py', 'polyforge/discovery.py','polyforge/development_trials.py'), kinds=('research_iteration', 'model_experiment_proposal', 'discovery_decision','development_trial_iteration'))
        track('confirmation_contracts', 'Freeze candidates, exclude inspected lots and evaluate exact physical scopes', 1, ('models',),
              expected=('evaluate_qualification', 'evaluate_process_window', 'export_transfer_package','build_material_handoff','assess_material_substitution'),
              paths=('polyforge/lifecycle.py','polyforge/material_handoff.py'), kinds=('confirmation_plan', 'qualification_evaluation', 'release_decision','material_handoff','material_substitution_assessment'))
        track('development_procurement_gate', 'Require prospective model, machine, batch, lab and quote evidence before toll-development review', 1,
              ('confirmation_contracts','formulation_design'),
              expected=('assess_candidate_machine_fit','validate_development_model','assess_procurement_gate','review_procurement_gate'),
              paths=('polyforge/development_gate.py','tests/test_development_gate.py','tests/test_development_os.py'),
              kinds=('machine_capability_profile','model_confirmation_plan','development_model_validation','procurement_gate_assessment','procurement_gate_review'),
              extra=({'type':'boundary','value':'Conditional GP confidence and source/reviewer declarations support bounded development review only. Synthetic evidence stays held; orders, physical qualification and production release are separate.'},))
        track('external_development_services', 'Track exact batches, selected disclosure and source-backed external-service evidence', 1,
              ('source_claims','raw_artifacts'),
              expected=('prepare_external_service_packet','intake_external_service_report','assess_external_service_report'),
              paths=('polyforge/external_services.py','tests/test_external_services.py'),
              kinds=('external_service_provider','development_batch','external_service_request','external_service_quote','external_service_review','external_service_assessment'),
              extra=({'type':'boundary','value':'Provider identity, accreditation scope, quotes, minimums and terms remain source declarations. No outreach, purchase, shipment or automatic model training occurs.'},))
        track('formulation_bound_mixtures', 'Bind molecular mixtures and separate SI process screens before development review', 1,
              ('formulation_design','parameterized_physics','development_procurement_gate'),
              expected=('compile_mix_simulation','run_mix_simulation','analyze_mix_simulation','evaluate_mix_process_screen','assess_mix_screen'),
              paths=('polyforge/mix_simulation.py','polyforge/moulding_screen.py','workers/nvidia/polyforge_nvidia_worker/mixtures.py',
                     'workers/nvidia/polyforge_nvidia_worker/trajectory_metrics.py','tests/test_mix_simulation.py'),
              kinds=('molecular_mix_plan','moulding_screen_plan','mix_screen_policy','mixture_simulation','mixture_analysis','mix_process_screen','mix_screen_assessment'),
              extra=({'type':'boundary','value':'Actual reduced-unit LAMMPS references and trajectory diagnostics are not calibrated engineering properties. SI pressure/cooling inputs remain separately sourced, and a simulation-required toll review stays held until engineering mapping and evidence exist.'},))
        track('prototype_tooling', 'Generate revision-bound CAD inserts and review declared press/CNC limits', 1,
              ('raw_artifacts','geometry_views','formulation_bound_mixtures'),
              expected=('probe_tooling_runtime','compile_tooling_design','generate_tooling_geometry','assess_tooling_fit','build_tooling_review_package'),
              paths=('polyforge/tooling.py','polyforge/tooling_contract.py','polyforge/tooling_worker.py','workers/tooling/polyforge_tooling_worker/cad.py','tests/test_tooling.py'),
              kinds=('tooling_design','tooling_cell_profile','tooling_geometry','tooling_fit_assessment','tooling_review_package'),
              extra=({'type':'boundary','value':'Fixed-template CadQuery/OpenCASCADE solids and STEP/STL exports are prototype concepts. Shrinkage and equipment envelopes remain sourced declarations. Separate two-plate assembly and seating-plate CAM profiles do not supply complete industrial mould engineering, arbitrary 3D toolpaths or cutting authority.'},))
        track('mould_assembly', 'Generate and replay a source-bound two-plate mould concept', 1,
              ('prototype_tooling','geometry_views'),
              expected=('generate_mould_assembly','verify_tooling_completion'),
              paths=('polyforge/tooling_completion.py','workers/tooling/polyforge_tooling_worker/assembly.py','tests/test_tooling_completion.py'),
              kinds=('mould_assembly_plan','mould_assembly_result','tooling_completion_verification'),
              extra=({'type':'boundary','value':'The open-box direct-pin-gate profile generates CAD solids and checks volumes, STEP/STL readback and metal interference. Fastening, vents, actuation, strength, full thermal/flow duty, machine suitability and physical cutting remain engineering review.'},))
        track('offline_plate_cam', 'Generate bounded seating-plate machining plans with geometric clearance checks', 1,
              ('mould_assembly',),expected=('plan_tooling_cam','verify_tooling_completion'),
              paths=('workers/tooling/polyforge_tooling_worker/cam.py','polyforge/tooling_completion.py'),
              kinds=('tooling_cam_plan','tooling_cam_result','tooling_completion_verification'),
              extra=({'type':'boundary','value':'Prismatic plate pockets, reliefs and bores produce retained metric G-code for offline review. Swept tool/holder boxes check declared clamps and travel only; drafted-cavity CAM, actual work/tool offsets, controller compatibility, cutting loads and machine dynamics are unestablished. No motion or cutting is authorized.'},))
        track('dimensional_tooling_feedback', 'Bind original dimensional rows and uncertainty to exact tooling revisions', 1,
              ('prototype_tooling','measurement_ingestion'),expected=('assess_tooling_inspection','propose_tooling_revision'),
              paths=('polyforge/tooling_metrology.py','tests/test_tooling_metrology.py'),
              kinds=('tooling_inspection_plan','tooling_inspection_assessment','tooling_revision_proposal'),
              extra=({'type':'boundary','value':'Every replicate and unknown context is retained. Dimensional agreement does not authenticate metrology, infer calibrated shrinkage, automatically change CAD or release machining/production.'},))
        track('rust_evidence_gateway', 'Validate ingestion and orchestrate the existing ledger-backed runtime through Rust', 1,
              ('ledger','read_only_gateway','workflow_dag'),
              paths=('runner/src/core.rs','runner/src/bin/polyforge-core.rs','runner/tests/core.rs','tests/test_core_gateway.py'),
              extra=({'type':'boundary','value':'The Rust loopback gateway verifies canonical record/artifact bytes and uses fixed typed API commands. The current transactional SQLite store and domain/job service remain authoritative; no second ledger, queue, full database migration, external sender or PLC write is introduced.'},))
        track('residual_cell_capacity', 'Protect declared paid work and account for machine and two-to-five-person capacity', 1,
              ('ledger','sku_economics'),expected=('plan_cell_capacity',),
              paths=('polyforge/cell_planning.py','tests/test_cell_planning.py'),kinds=('cell_resource','cell_task','cell_capacity_plan'),
              extra=({'type':'boundary','value':'A deterministic calendar proposal is not an authenticated calendar, optimal shop schedule, reservation or dispatch.'},))
        track('offline_edge_evidence', 'Buffer read-only captures and replay them once with original clocks and quality', 1,
              ('live_gateway_binding','raw_artifacts'),expected=('retain_edge_packet','replay_edge_packet'),
              paths=('polyforge/edge_buffer.py','tests/test_edge_buffer.py'),kinds=('edge_packet','edge_packet_ack'),
              extra=({'type':'boundary','value':'Local SQLite outbox and injected forwarding adapter do not establish PLC connectivity. Legacy controllers retain their real-time and safety logic; writes remain unavailable.'},))
        track('physical_campaign', 'Qualify a selected real part, grade, process and application', 2,
              ('measurement_ingestion', 'confirmation_contracts'), status='awaiting_evidence',
              kinds=('application_profile', 'qualification_plan', 'inspection', 'observation', 'release_decision'),
              blockers=('Bind exact service limits, geometry, grade/lot revisions, machine/tool/recipe, measurement capability and untouched physical confirmation lots.',
                        'Retained physical declarations and accepted dispositions do not authenticate experiments or confer regulatory certification.'))
        track('extended_processes', 'Compile route-specific forms, mechanisms and intermediate genealogy', 1, ('scientific_compiler',),
              expected=('compile_manufacturing_plan',), paths=('polyforge/processes.py',),
              kinds=('material_profile', 'process_route', 'intermediate'))
        track('multilayer_continuous', 'Preserve layer interfaces, continuous runs and production segments', 1, ('extended_processes',),
              expected=('assess_material_efficiency',), paths=('polyforge/processes.py',),
              kinds=('material_architecture', 'continuous_run', 'production_segment'))
        track('formulation_design', 'Search bounded formulations and screen exact candidate rheology assignments', 1, ('scientific_compiler',),
              expected=('propose_formulations','propose_molecular_designs','screen_rheology_candidates'),
              paths=('polyforge/design.py','polyforge/composites.py','polyforge/polymer_informatics.py'),
              kinds=('design_space','price_snapshot','rheology_candidate_screen'),
              extra=({'type':'boundary','value':'The bounded composite grid/GP and separately registered continuous search supply research proposals. Rheology screening requires an exact candidate-to-source-backed-card assignment and rationale; missing assignments stay unknown. Low viscosity can increase flash and does not establish filling or sealing performance.'},))
        track('parameterized_physics', 'Evaluate source-linked family models and NVIDIA thermal/rigid numerical references', 1, ('raw_artifacts',),
              expected=('evaluate_viscosity','evaluate_pvt','simulate_thermal_history','simulate_cure_kinetics','estimate_stretch_thickness',
                        'probe_nvidia_runtime','run_nvidia_thermal','run_nvidia_rigid',
                        'run_polymer_md_reference','analyze_atomistic_neighbors','check_rheology_channel'),
              paths=('polyforge/physics.py','polyforge/nvidia_research.py','workers/nvidia/polyforge_nvidia_worker/physics.py',
                     'polyforge/polymer_informatics.py','workers/nvidia/polyforge_nvidia_worker/atomistic.py',
                     'workers/nvidia/polyforge_nvidia_worker/symbolic_rheology.py'),
              kinds=('physics_model','physics_result','nvidia_runtime_probe','nvidia_thermal_simulation','nvidia_rigid_simulation','nvidia_execution_failure',
                     'polymer_md_reference','atomistic_neighbor_analysis','rheology_channel_reference'),
              extra=({'type':'boundary','value':'Warp integrates bounded one-dimensional conduction; Newton integrates a declared rigid body. Numerical reference checks do not establish melt flow, machine/controller emulation, calibrated grade physics or collision safety.'},
                     {'type':'boundary','value':'LAMMPS runs a fixed reduced-unit Kremer-Grest reference on CPU. ALCHEMI supplies geometric neighbors; no MLIP weights or MD-to-SI rheology calibration are bound. Kokkos support must be reported by the actual binary.'},
                     {'type':'boundary','value':'PhysicsNeMo Sym verifies a prescribed analytic power-law channel equation, force balance and flux. This is not a trained PINN, filling solve or measured melt qualification.'}))
        track('portable_packages', 'Export immutable records and original artifact bytes in one purpose-scoped package', 1, ('raw_artifacts',),
              expected=('export_material_package',),paths=('polyforge/packages.py',))
        track('continuum_solver', 'Bind a separately selected molding or multiphysics solver', 2,
              ('extended_processes', 'geometry_views'), status='awaiting_binding',
              blockers=('General industrial polymer filling, packing and warpage require an applicable solver, calibrated constitutive data, geometry/mesh and boundary conditions. The available isothermal Newtonian rectangular thin-cavity profile does not supply those general capabilities.'))
        track('thin_cavity_filling', 'Execute and continue conservative transient thin-cavity filling studies', 1,
              ('parameterized_physics','raw_artifacts'),
              expected=('run_continuum_study','resume_continuum_study','verify_continuum_study'),
              paths=('polyforge/continuum.py','workers/nvidia/polyforge_nvidia_worker/continuum.py','tests/test_continuum.py'),
              kinds=('continuum_study_plan','continuum_study_result','continuum_study_verification'),
              extra=({'type':'boundary','value':'CPU finite-volume isothermal Newtonian Hele-Shaw flow is limited to a rectangular cavity, 256 cells, 512 steps per chunk and 4096 total steps. Verified checkpoints replay their full prefix. Mass conservation and mesh-reference checks do not establish grade rheology, thermal filling, packing, fibre orientation, shrinkage or warpage.'},))
        track('engineering_source_audits', 'Inventory original engineering archives as nonexecuting reference data', 1, ('raw_artifacts',),
              expected=('audit_engineering_archive',),paths=('polyforge/engineering_sources.py','tests/test_engineering_sources.py'),
              kinds=('engineering_source_audit',),
              extra=({'type':'boundary','value':'Archive instructions and code have no runtime authority. License declarations retain their original scope; inventory does not authorize reuse, execute code or import property labels.'},))
        track('correlated_measurement_evidence', 'Retain full joint measurement uncertainty and separate conformance', 1,
              ('raw_artifacts','measurement_ingestion'),
              expected=('analyze_measurement_evidence','assess_measurement_conformance','verify_measurement_analysis'),
              paths=('polyforge/measurement_evidence.py','polyforge/measurement_math.py','tests/test_measurement_evidence.py'),
              kinds=('measurement_model','measurement_limits','measurement_analysis','measurement_conformance','measurement_verification'),
              extra=({'type':'boundary','value':'Exact declared axes, units, source bytes, context and full covariance are required. Unknown covariance/calibration stays unresolved. Affine calibration propagates first-order uncertainty; numerical replay and interval conformance do not authenticate a sensor, certify a grade or authorize machine/production/procurement actions.'},))
        track('temporal_measurement_models', 'Propagate causal temporal filters and full cross-window covariance', 1,
              ('correlated_measurement_evidence',),
              expected=('analyze_temporal_measurements','verify_measurement_dynamics'),
              paths=('polyforge/measurement_dynamics.py','polyforge/measurement_dynamics_math.py','tests/test_measurement_dynamics.py'),
              kinds=('measurement_dynamics_plan','temporal_measurement_analysis','measurement_dynamics_verification'),
              extra=({'type':'boundary','value':'Declared causal FIR weights support at most four channels, 32 frames and 64 joint axes. Unknown covariance, unusable clocks or insufficient support remain unresolved; no independence, calibration or missing samples are invented.'},))
        track('supplied_state_estimation', 'Estimate linear Gaussian states under explicitly supplied joint-noise assumptions', 1,
              ('temporal_measurement_models',),
              expected=('estimate_linear_state','verify_measurement_dynamics'),
              paths=('polyforge/measurement_dynamics.py','polyforge/measurement_dynamics_math.py'),
              kinds=('state_estimation_analysis',),
              extra=({'type':'boundary','value':'At most eight state and sensor axes use the declared transition, observation, prior and joint process/measurement covariance. Missing or singular noise remains prediction-only or unresolved. This does not identify an unknown plant, fit its noise or validate a live process model.'},))
        track('sensor_observability', 'Assess finite-horizon observability and correlated-noise sensor subsets', 1,
              ('supplied_state_estimation',),
              expected=('assess_sensor_observability','verify_measurement_dynamics'),
              paths=('polyforge/measurement_dynamics.py','polyforge/measurement_dynamics_math.py'),
              kinds=('sensor_observability_analysis',),
              extra=({'type':'boundary','value':'Declared linear/local-linear models use at most eight states/sensors, eight horizon steps and seventy subsets. Numerical rank and information depend on supplied scales, noise and tolerance; a recommendation is not practical sensor sufficiency or instrument qualification.'},))
        track('molecular_candidate_discovery', 'Screen finite molecular candidates and prepare source-bound scientific reviews', 1,
              ('models','source_claims','workflow_dag'),
              expected=('screen_molecular_candidates','verify_molecular_screening','compile_discovery_brief','review_discovery_brief'),
              paths=('polyforge/molecular_screening.py','polyforge/discovery_review.py','workers/materials/polyforge_molecular_screening.py'),
              kinds=('molecular_screening_plan','molecular_screening_result','molecular_screening_verification','discovery_brief','discovery_review'),
              extra=({'type':'boundary','value':'Finite-molecule graph, descriptor, similarity and reference-novelty calculations are research screens. Directed cited draft relations and discriminating test plans do not establish synthesis, polymer processability, patent novelty, laboratory readiness or physical qualification.'},))
        track('fixed_baseline_signal_drift', 'Evaluate retained signal drift against frozen source-declared references', 1,
              ('auxiliary_retrofit','raw_artifacts'),expected=('assess_signal_drift',),
              paths=('polyforge/signal_drift.py','runner/src/signal_analysis.rs','runner/src/bin/polyforge-signal-worker.rs'),
              kinds=('signal_drift_plan','signal_drift_assessment'),
              extra=({'type':'boundary','value':'Rust EWMA/CUSUM calculations use finite eligible source samples and reset across gaps. Missing quality/clocks/baselines stay unresolved. Declared statistical references do not establish calibration, process capability, physical qualification or predictive maintenance.'},))
        track('rust_software_diagnostics', 'Correlate Rust gateway software execution through an optional local SDK sink', 1,
              ('ledger',),paths=('runner/src/telemetry.rs','runner/tests/telemetry.rs'),
              extra=({'type':'boundary','value':'Optional OpenTelemetry traces are software diagnostics, separate from the authoritative ledger and stdout protocol. No remote collector, customer contact, raw process/formulation payload export or physical correctness follows from a span.'},))
        track('read_only_modbus', 'Read allowlisted Modbus registers with explicit quality and clock mappings', 1, ('read_only_gateway',),
              expected=('read_modbus',),paths=('polyforge/modbus_contract.py','workers/gateway/polyforge_modbus_read.py','tests/test_modbus_gateway.py'),
              kinds=('interface_capability','gateway_import'),
              extra=({'type':'boundary','value':'Only function codes 1–4 are available. Modbus supplies no native quality, authentication or source clock. Explicit vendor status/time mappings retain their declared basis; unknown or stale signals remain masked from cycle actuals.'},))
        track('auxiliary_retrofit', 'Preserve primary OEM control and review auxiliary recordings with role assignments', 1,
              ('read_only_gateway','engineering_source_audits','workflow_dag'),
              expected=('assess_retrofit_plan','ingest_auxiliary_recording','analyze_auxiliary_health','route_retrofit_exceptions','prepare_retrofit_review_packet'),
              paths=('polyforge/retrofit.py','polyforge/auxiliary_samples.py','tests/test_retrofit_review.py'),
              kinds=('retrofit_plan','retrofit_operator_roster','auxiliary_recording','auxiliary_health_assessment','retrofit_exception_report','retrofit_review_packet'),
              extra=({'type':'boundary','value':'LinuxCNC, Machinekit and ROS2 JointState support is a recorded-data contract. No live controller runtime, motion driver, GPIO, robot or predictive-maintenance model is bound. Exception cases remain internal with missing assignees visible.'},))
        track('read_only_gateway', 'Read retained exports, OPC UA and Modbus observations and replay frozen scene signals', 1, ('measurement_ingestion',),
              expected=('ingest_gateway_export', 'read_opcua', 'read_modbus', 'close_acquisition','replay_twin_telemetry'),
              paths=('polyforge/gateway.py','polyforge/digital_twins.py'),
              kinds=('interface_capability', 'signal_definition', 'acquisition_session','twin_telemetry_replay','digital_twin_failure'),
              extra=({'type':'boundary','value':'Recorded replay preserves source times, units, quality, calibration and missingness; threshold comparisons are not a live synchronized twin, defect forecast or predictive-maintenance model.'},))
        track('live_gateway_binding', 'Bind the selected physical machine or instrument', 2, ('read_only_gateway',), status='awaiting_binding',
              blockers=('No selected live controller endpoint, credentials or signal/calibration map is supplied; current acquisition is local/read-only test capability.',
                        'Bind the actual controller revision, supported protocol, source semantics, units, timestamp policy and environment credential names.'))
        track('bounded_commands', 'Supervise external advice without replacing machine control', 3, ('models', 'live_gateway_binding'),
              status='awaiting_binding', expected=('recommend_adjustment', 'apply_machine_change'),
              blockers=('apply_machine_change is a registered denial; no machine-write adapter is implemented.',
                        'A future supported interface needs exact set-point mapping, bounded envelope, responsible authorization, acknowledgment and rollback semantics; controller safety loops remain authoritative.'))
        track('application_interfaces', 'Bind loads, environmental exposure, interfaces and exact configuration claims', 1,
              ('geometry_views', 'confirmation_contracts'), paths=('polyforge/lifecycle.py',),
              kinds=('application_profile', 'interface_revision', 'load_case', 'build_configuration', 'change_assessment'))
        track('sku_economics', 'Evaluate exact SKUs, tooling, yield, contribution and cash assumptions', 1,
              ('application_interfaces',), expected=('assess_manufacturability', 'evaluate_quote'), paths=('polyforge/lifecycle.py',),
              kinds=('sku_configuration', 'tooling_option', 'cost_snapshot', 'offer_revision'))
        track('market_accounts', 'Retain account/site identity, demand stage, alternatives and static material-flow scenarios', 1,
              ('source_claims', 'sku_economics'), expected=('import_supply_geojson','evaluate_supply_scenario','assess_material_supply'),
              paths=('polyforge/lifecycle.py','polyforge/supply.py','polyforge/supply_flow.py'),
              kinds=('market_account','demand_evidence','supplier_alternative','trade_flow_evidence','material_flow_snapshot','supply_scenario','supply_geo_context','supply_evaluation','material_supply_assessment'))
        track('funding', 'Assess source-backed applicant/site/call criteria and prevent cost double counting', 1,
              ('market_accounts',), expected=('evaluate_funding',), paths=('polyforge/lifecycle.py',), kinds=('funding_assessment',))
        track('services_shipments_chemicals', 'Record service evidence, logistics roles and chemical declaration limits', 1,
              ('application_interfaces', 'source_claims'), paths=('polyforge/lifecycle.py',),
              kinds=('service_work_order', 'shipment_evidence', 'chemical_declaration'))
        track('internal_commercial_ledger', 'Retain exact-decimal journals, draft invoices and atomic internal stock holds', 1,
              ('sku_economics','raw_artifacts'),
              expected=('post_journal_entry','reverse_journal_entry','assess_journal_balance','generate_draft_invoice',
                        'reserve_internal_stock','release_internal_stock','assess_internal_stock','verify_commercial_operation'),
              paths=('polyforge/commercial_operations.py','polyforge/commercial_operations_demo.py','tests/test_commercial_operations.py'),
              kinds=('commercial_account','draft_invoice_plan','internal_stock_declaration','commercial_journal_entry','internal_stock_reservation'),
              extra=({'type':'boundary','value':'Exact decimal arithmetic, balanced-entry checks, immutable reversals and transactional holds act on source-declared internal records. No bank posting, payment, tax filing, external invoice delivery, authenticated inventory/WMS position or supplier order is established.'},))
        track('read_only_external_exchange', 'Import exact-scope service responses and use trusted read-only provider endpoints', 1,
              ('external_development_services','raw_artifacts'),
              expected=('pull_external_response','import_external_response','verify_external_exchange'),
              paths=('polyforge/service_exchange.py','polyforge/service_exchange_demo.py','tests/test_service_exchange.py'),
              kinds=('external_exchange_binding','external_exchange_receipt','external_exchange_verification'),
              extra=({'type':'boundary','value':'Named trusted GET configuration and bounded JSON/CSV preserve raw responses and exact request, provider, sample, criterion, method and unit bindings. Offline replay verifies interpretation, not provider identity, accreditation or physical measurements. No request, order, shipment or message is sent; real endpoint/credentials remain deployment bindings.'},))
        track('evidence_rights', 'Propagate declared data-use limits and enforce artifact transformation purposes', 0,
              ('raw_artifacts', 'source_claims'), paths=('polyforge/ledger.py', 'polyforge/artifacts.py'),
              extra=({'type': 'boundary', 'value': 'Local purpose checks and inherited metadata are not authentication, tenancy or a legal-rights determination.'},))
        track('workflow_dag', 'Compile unified computational programs and retain dependency attempts', 1, ('scientific_compiler',),
              expected=('compile_computational_program','require_program_result'),
              paths=('polyforge/workflows.py','polyforge/programs.py','polyforge/catalog.py','polyforge/nvidia_demo.py',
                     'polyforge/polymer_informatics_demo.py','polyforge/development_os_demo.py','polyforge/mix_simulation_demo.py','tests/test_workflows.py','tests/test_programs.py'),
              kinds=('workflow_plan','workflow_run','computational_program','program_compilation','program_result_check'),
              extra=({'type': 'dedicated_surface', 'compile': 'POST /api/workflows/compile', 'submit': 'POST /api/workflows'},
                     {'type':'reference_program','command':'polyforge nvidia-demo','stage_count':7,'workflow_node_count':14,
                      'scope':'CPU numerical/learning controls, separate rigid-body geometry and recorded synthetic replay; no physical execution.'},
                     {'type':'reference_program','command':'polyforge polymer-informatics-demo','stage_count':9,'workflow_node_count':18,
                      'scope':'Separate CPU reduced-unit MD, neighbor, synthetic rheology, equation, exact-card candidate screening and appearance controls; no inferred mixture model or physical execution.'},
                     {'type':'reference_program','command':'polyforge development-os-demo','stage_count':12,'workflow_node_count':24,
                      'scope':'Synthetic prospective confirmation, exact-batch external report, held toll gate, protected paid time and idempotent historical edge replay; no external action or physical execution.'},
                     {'type':'reference_program','command':'polyforge mix-simulation-demo','stage_count':10,'workflow_node_count':20,
                      'scope':'Formulation-bound multicomponent LAMMPS references, image-based trajectory diagnostics, separate SI slit/cooling screens and a required held molecular/process gate; no material calibration or physical release.'}))
        track('workflow_continuation', 'Resume verified completed-node snapshots without replacing earlier attempts', 1,
              ('workflow_dag','evidence_rights'),
              paths=('polyforge/workflow_checkpoint.py','polyforge/workflows.py','tests/test_workflow_resume.py'),
              kinds=('workflow_checkpoint',),
              extra=({'type':'dedicated_surface','checkpoint':'POST /api/workflows/<run_id>/checkpoint',
                      'resume':'POST /api/workflows/<checkpoint_id>/resume'},
                     {'type':'boundary','value':'A terminal, quiescent exact-plan snapshot validates original jobs, inputs, outputs, ancestry and rights. It reuses only completed work and preserves earlier attempts. Checkpoint integrity is not scientific truth, a distributed scheduler or physical execution.'}))
        track('mcp_interoperability', 'Expose the evidence and operation contracts through local MCP', 1,
              ('evidence_index', 'workflow_dag'), paths=('polyforge/mcp.py', 'tests/test_mcp.py'),
              extra=({'type': 'boundary', 'value': 'A local stdio interface is not a connected NCP, State-Ledger, GaugeLink or Industrial Twin deployment.'},))
        track('workspace_access_control', 'Offer hashed-token workspace roles and expiring browser sessions', 1,
              ('evidence_rights','mcp_interoperability'),
              paths=('polyforge/access.py','polyforge/http_access.py','polyforge/static/login.html','polyforge/static/session.js',
                     'runner/src/credentials.rs','tests/test_http_access.py','tests/test_client_access.py'),
              extra=({'type':'boundary','value':'Optional viewer/researcher/admin authorization covers effective queued/workflow operations and browser Origin checks. Default loopback remains anonymous until explicitly configured. Authentication does not partition tenants, authenticate evidence, configure a TLS proxy or grant machine authority.'},))
        track('workspace_recovery', 'Snapshot and restore exact ledger and referenced artifact bytes into a new workspace', 1,
              ('ledger','raw_artifacts'),
              paths=('polyforge/workspace_backup.py','tests/test_workspace_backup.py'),
              extra=({'type':'boundary','value':'A validated SQLite snapshot and bounded ZIP restore preserve hashes and require atomic no-replacement promotion. This is local backup/recovery, not remote storage, encryption/key management, retention scheduling or a hosted disaster-recovery service.'},))
        track('local_release_artifacts', 'Package source and evidence against a frozen passed verification report', 1,
              ('workspace_recovery',),
              paths=('scripts/create-release.py','tests/test_release.py'),
              extra=({'type':'boundary','value':'A local deterministic release bundle binds tested source and optional wheel hashes, with separately hashed documentation. It does not run hosted CI, sign or publish a release, provision secrets, or prove fresh-environment restoration.'},))
        track('shared_auth_deployment', 'Select hosted access, tenant partitioning and public deployment operations', 3,
              ('workspace_access_control','workspace_recovery'), status='not_selected',
              blockers=('Optional single-workspace identity and roles are implemented; tenant partitioning, actual TLS/DNS/proxy hosting, account provisioning, remote backup policy and fresh deployment/restore verification require a selected deployment contract.'))
        track('polymer_archive', 'Assign a concrete role to the Polymer archive', 3, status='not_selected',
              blockers=('The archive exceeds the 32 MiB transfer limit; exact source identity and a useful operation remain unassigned.'))
        track('fluid_archive', 'Assign a concrete role to the fluid-simulation archive', 3, status='not_selected',
              blockers=('The archive exceeds the 32 MiB transfer limit; exact model/identity is unassigned and cannot establish polymer molding capability.'))
        track('polymer_builder_reference', 'Retain polymer-builder as an exploratory reference', 3, status='not_selected',
              blockers=('The supplied README explicitly calls its stretching demonstration unrealistic; no license was identified and it is not a default scientific backend.'))
        design_inputs = []
        for path in ('docs/roadmap.md', 'docs/architecture.md'):
            source = ROOT / path
            design_inputs.append({'path': path, 'sha256': hashlib.sha256(source.read_bytes()).hexdigest() if source.is_file() else None,
                                  'role': 'design_input', 'runtime_instruction_authority': False})
        work_orders = self._work_orders(records)
        return {'schema': 'polyforge.implementation_audit/0.1', 'product': 'POLYFORGE', 'version': '0.4.0',
                'revision': REVISION, 'orders': orders, 'design_inputs': design_inputs,
                'directives': {'identity': 'POLYFORGE', 'superseded_identity': 'POLY4GE',
                               'runner': 'Bevy', 'evidence_authority': 'POLYFORGE ledger',
                               'workspace': 'existing isolated checkout',
                               'evidence_policy': 'Preserve origin, unknowns and censored limits.',
                               'controller_policy': 'External research/ML supervision does not replace controller safety or process loops.'},
                'operation_names': sorted(operations), 'scientific_backends': capabilities,
                'status_counts': dict(Counter(row['status'] for row in orders)),
                'workspace_record_counts': dict(sorted(inventory.items())), 'work_order_audit': work_orders,
                'qualification': 'NOT_ESTABLISHED_BY_AUDIT', 'physical_experiments_claimed': 0,
                'machine_write_enabled': False,
                'limitations': ['Available means the listed software contracts or implementation surface is present; physical capability, authenticity and certification are separate.',
                                'The audit does not contact equipment, inspect credential values, check market demand, submit funding applications, or book transport.']}

    def operate(self, operation, data):
        if operation not in OPERATIONS or not isinstance(data, dict):
            raise ValueError('Unsupported governance operation or invalid object')
        canonical(data)
        if operation == 'revise_work_order':
            unknown = set(data) - {'work_order_id', 'changes', 'actor', 'reason'}
            if unknown:
                raise ValueError('Unsupported work-order revision fields: ' + ', '.join(sorted(unknown)))
            old = self.ledger.get(_text(data, 'work_order_id'))
            if old['kind'] != 'work_order':
                raise ValueError('work_order_id must reference a work_order')
            actor = _text(data, 'actor'); reason = _text(data, 'reason')
            changes = data.get('changes')
            if not isinstance(changes, dict) or not changes:
                raise ValueError('changes must be a nonempty object')
            if set(changes) - REVISION_FIELDS:
                raise ValueError('Only planned work-order configuration fields can be revised')
            revised = deepcopy(old['payload'])
            revised.update(deepcopy(changes))
            if all(old['payload'].get(key) == value for key, value in changes.items()):
                raise ValueError('Revision must change a planned work-order field')
            revised['supersedes'] = old['id']
            revised['revision'] = {'actor': actor, 'reason': reason, 'prior_work_order_id': old['id'], 'policy': REVISION}
            records = self.ledger.list()
            preview = self._order_report({'id': '<pending-work-order>', 'payload': revised}, records,
                                         {r['id']: r for r in records}, set())
            if preview['audit_status'] == 'inconsistent':
                failures = ', '.join(c['code'] for c in preview['checks'] if c['status'] == 'fail')
                raise ValueError('Revised work-order context is inconsistent: ' + failures)
            # Manufacturing validates the new domain atomically before append;
            # prior cycles remain permanently bound to the old work-order ID.
            record = self.service.manufacturing.record('work_order', revised, [old['id']])
            result = {'revision': REVISION, 'prior_work_order_id': old['id'], 'work_order_id': record['id'],
                      'status': 'planned_revision_recorded', 'historical_cycles_reassigned': False,
                      'actor': actor, 'reason': reason, 'machine_write_enabled': False}
            return {'result': result, 'record': record}
        permitted = {'work_order_ids'} if operation == 'audit_work_orders' else set()
        if set(data) - permitted:
            raise ValueError('Unsupported audit input fields')
        records = self.ledger.list()
        if operation == 'audit_work_orders':
            result = self._work_orders(records, data.get('work_order_ids'))
            parents = list(dict.fromkeys(key for row in result['orders'] for key in row['evidence_ids']))
            record = self.ledger.append('work_order_audit', result, parents)
        else:
            result = self._implementation_report(records)
            record = self.ledger.append('implementation_audit', result, [r['id'] for r in records])
        return {'result': result, 'record': record}
