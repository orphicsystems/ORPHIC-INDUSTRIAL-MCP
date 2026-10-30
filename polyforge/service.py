"""Application operations; external equipment is deliberately not registered."""
import hashlib
from .ledger import Ledger
from . import measurement_dynamics, material_optimization, continuum, tooling_completion, commercial_operations, service_exchange
from . import compound_evidence, compound_models, compound_validation
from . import __version__
from . import science
from .artifacts import ArtifactStore
from .packages import Packages, OPERATIONS as PACKAGE_OPERATIONS
from .evidence import Evidence, KINDS as EVIDENCE_KINDS, OPERATIONS as EVIDENCE_OPERATIONS
from .governance import Governance, OPERATIONS as GOVERNANCE_OPERATIONS
from .geometry import Geometry, OPERATIONS as GEOMETRY_OPERATIONS
from .physics import Physics, KINDS as PHYSICS_KINDS, OPERATIONS as PHYSICS_OPERATIONS
from .design import Design, KINDS as DESIGN_KINDS, OPERATIONS as DESIGN_OPERATIONS
from .materials import MaterialTransformer, KINDS as MATERIAL_KINDS, OPERATIONS as MATERIAL_OPERATIONS
from .supply import Supply, KINDS as SUPPLY_KINDS, OPERATIONS as SUPPLY_OPERATIONS
from .programs import Programs, KINDS as PROGRAM_KINDS, OPERATIONS as PROGRAM_OPERATIONS
from .benchmark_data import BenchmarkData, OPERATIONS as BENCHMARK_DATA_OPERATIONS
from .material_ml import MaterialML, OPERATIONS as MATERIAL_ML_OPERATIONS
from .thermal_research import ThermalResearch, OPERATIONS as THERMAL_RESEARCH_OPERATIONS
from .composites import CompositeDevelopment, KINDS as COMPOSITE_KINDS, OPERATIONS as COMPOSITE_OPERATIONS
from .development_trials import DevelopmentTrials, KINDS as DEVELOPMENT_TRIAL_KINDS, OPERATIONS as DEVELOPMENT_TRIAL_OPERATIONS
from .material_handoff import MaterialHandoff, KINDS as HANDOFF_KINDS, OPERATIONS as HANDOFF_OPERATIONS
from .nvidia_research import NvidiaResearch, KINDS as NVIDIA_KINDS, OPERATIONS as NVIDIA_OPERATIONS
from .polymer_informatics import PolymerInformatics, KINDS as POLYMER_KINDS, OPERATIONS as POLYMER_OPERATIONS
from .material_assets import MaterialAssets, KINDS as ASSET_KINDS, OPERATIONS as ASSET_OPERATIONS
from .development_gate import DevelopmentGate, KINDS as GATE_KINDS, OPERATIONS as GATE_OPERATIONS
from .external_services import ExternalServices, KINDS as EXTERNAL_KINDS, OPERATIONS as EXTERNAL_OPERATIONS
from .cell_planning import CellPlanning, KINDS as CELL_KINDS, OPERATIONS as CELL_OPERATIONS
from .edge_buffer import EdgeBuffer, KINDS as EDGE_KINDS, OPERATIONS as EDGE_OPERATIONS
from .mix_simulation import MixSimulation, KINDS as MIX_KINDS, OPERATIONS as MIX_OPERATIONS
from .tooling import Tooling, KINDS as TOOLING_KINDS, OPERATIONS as TOOLING_OPERATIONS
from .signal_drift import SignalDrift, KINDS as SIGNAL_DRIFT_KINDS, OPERATIONS as SIGNAL_DRIFT_OPERATIONS
from .measurement_evidence import MeasurementEvidence, KINDS as MEASUREMENT_KINDS, OPERATIONS as MEASUREMENT_OPERATIONS
from .molecular_screening import MolecularScreening, KINDS as MOLECULAR_SCREENING_KINDS, OPERATIONS as MOLECULAR_SCREENING_OPERATIONS
from .discovery_review import DiscoveryReview, KINDS as DISCOVERY_REVIEW_KINDS, OPERATIONS as DISCOVERY_REVIEW_OPERATIONS
from .retrofit import Retrofit, KINDS as RETROFIT_KINDS, OPERATIONS as RETROFIT_OPERATIONS
from .engineering_sources import EngineeringSources, OPERATIONS as ENGINEERING_SOURCE_OPERATIONS
from .digital_twins import DigitalTwins, KINDS as TWIN_KINDS, OPERATIONS as TWIN_OPERATIONS
from .discovery import Discovery, KINDS as DISCOVERY_KINDS, OPERATIONS as DISCOVERY_OPERATIONS
from .processes import Processes, KINDS as PROCESS_KINDS, OPERATIONS as PROCESS_OPERATIONS
from .ingestion import Ingestion, OPERATIONS as INGESTION_OPERATIONS
from .adapters import Adapters, OPERATIONS as ADAPTER_OPERATIONS
from .research import Research, KINDS as RESEARCH_KINDS, OPERATIONS as RESEARCH_OPERATIONS
from .lifecycle import Lifecycle, KINDS as LIFECYCLE_KINDS, OPERATIONS as LIFECYCLE_OPERATIONS
from .gateway import Gateway, KINDS as GATEWAY_KINDS, OPERATIONS as GATEWAY_OPERATIONS
from .manufacturing import Manufacturing, KINDS as MANUFACTURING_KINDS, OPERATIONS as MANUFACTURING_OPERATIONS
from .learning import Learning, KINDS as LEARNING_KINDS, OPERATIONS as LEARNING_OPERATIONS


class Service:
    def __init__(self, path):
        self.ledger = Ledger(path)
        self.manufacturing = Manufacturing(self.ledger)
        self.learning = Learning(self.ledger)
        self.artifacts = ArtifactStore(self.ledger)
        self.packages = Packages(self.ledger,self.artifacts)
        self.ingestion = Ingestion(self.ledger,self.artifacts)
        self.adapters = Adapters(self.ledger,self.artifacts)
        self.benchmark_data = BenchmarkData(self.ledger,self.artifacts)
        self.material_ml = MaterialML(self,worker=self.benchmark_data.worker)
        self.thermal_research = ThermalResearch(self.ledger,self.artifacts,self.adapters)
        self.research = Research(self.ledger)
        self.lifecycle = Lifecycle(self.ledger)
        self.gateway = Gateway(self.ledger,self.artifacts)
        self.geometry = Geometry(self.ledger,self.artifacts)
        self.physics = Physics(self.ledger)
        self.design = Design(self.ledger,self.adapters)
        self.materials = MaterialTransformer(self.ledger)
        self.supply = Supply(self.ledger,self.artifacts)
        self.discovery = Discovery(self)
        self.processes = Processes(self.ledger)
        self.evidence = Evidence(self.ledger)
        self.governance = Governance(self)
        self.programs = Programs(self)
        self.composites = CompositeDevelopment(self)
        self.development_trials = DevelopmentTrials(self)
        self.material_handoff = MaterialHandoff(self)
        self.nvidia_research = NvidiaResearch(self)
        self.digital_twins = DigitalTwins(self,worker=self.nvidia_research.worker)
        self.polymer_informatics = PolymerInformatics(self,worker=self.nvidia_research.worker)
        self.material_assets = MaterialAssets(self,worker=self.nvidia_research.worker)
        self.development_gate = DevelopmentGate(self)
        self.external_services = ExternalServices(self)
        self.cell_planning = CellPlanning(self)
        self.edge_buffer = EdgeBuffer(self)
        self.mix_simulation = MixSimulation(self,worker=self.nvidia_research.worker)
        self.tooling = Tooling(self)
        self.retrofit = Retrofit(self)
        self.engineering_sources = EngineeringSources(self)
        self.signal_drift = SignalDrift(self)
        self.measurement_evidence = MeasurementEvidence(self)
        self.molecular_screening = MolecularScreening(self)
        self.discovery_review = DiscoveryReview(self)
        self._extensions = []
        for name, module, class_name in (
                ('measurement_dynamics', measurement_dynamics, 'MeasurementDynamics'),
                ('material_optimization', material_optimization, 'MaterialOptimization'),
                ('continuum', continuum, 'ContinuumResearch'),
                ('tooling_completion', tooling_completion, 'ToolingCompletion'),
                ('commercial_operations', commercial_operations, 'CommercialOperations'),
                ('service_exchange', service_exchange, 'ServiceExchange'),
                ('compound_evidence', compound_evidence, 'CompoundEvidence'),
                ('compound_models', compound_models, 'CompoundModels'),
                ('compound_validation', compound_validation, 'CompoundValidation')):
            instance = getattr(module, class_name)(self)
            setattr(self, name, instance)
            self._extensions.append((module, instance))

    def state(self):
        records = self.ledger.list()
        return {'schema':'polyforge.workspace/0.1', 'product':'POLYFORGE', 'version':__version__, 'records':records,
                'manufacturing':self.manufacturing.state(),
                'gateway':self.gateway.state(),
                'operations':sorted(self.operation_names()),
                'record_kinds':sorted(self.record_kinds()),
                'platform':self.programs.state(records=records),
                'integrity':self.ledger.verify_chain(),
                'capabilities':['simulation','manual_protocol','manufacturing_records','cycle_analysis','process_learning','advisory_recommendations','raw_artifacts','scientific_adapters','parameterized_physics','candidate_design','bayesian_research','process_routes','qualification_contracts','commercial_assessments','read_only_acquisition','source_claims','portable_packages','geometry','material_transformer','material_discovery_compiler','multivariate_property_models','static_material_supply_scenarios','computational_programs','unified_engine_directory','external_dataset_audit','versioned_material_representations','fixed_grouped_benchmarks','simulation_residual_models','thermal_trajectory_research','prospective_development_confirmation','outsourced_development_evidence','budgeted_toll_development_review','residual_cell_capacity_proposals','offline_read_only_edge_buffer','formulation_bound_molecular_mixtures','source_bound_moulding_screens','revision_bound_tooling_design','dimensional_tooling_feedback','read_only_modbus_tcp','auxiliary_retrofit_recordings','internal_exception_role_assignments','nonexecuting_engineering_archive_audit','fixed_baseline_signal_drift','correlated_measurement_evidence','molecular_candidate_screening','evidence_bound_discovery_review','measurement_dynamics','continuous_material_optimization','material_pilot_compilation','checkpointed_continuum_research','workflow_continuation','offline_mould_assembly_cam','internal_journal_and_inventory','read_only_external_response_exchange','exact_compound_evidence','compound_property_models','prospective_compound_confirmation'],
                'machine_write_enabled':False,
                'qualification':'NOT_QUALIFIED',
                'physical_observations':sum(r['kind']=='observation' and r['payload'].get('nature')=='physical' for r in records)}

    def operation_names(self):
        return {op for module, _ in self._extensions for op in module.OPERATIONS} | set(MOLECULAR_SCREENING_OPERATIONS) | set(DISCOVERY_REVIEW_OPERATIONS) | set(MEASUREMENT_OPERATIONS) | set(SIGNAL_DRIFT_OPERATIONS) | set(RETROFIT_OPERATIONS) | set(ENGINEERING_SOURCE_OPERATIONS) | set(TOOLING_OPERATIONS) | set(MIX_OPERATIONS) | set(GATE_OPERATIONS) | set(EXTERNAL_OPERATIONS) | set(CELL_OPERATIONS) | set(EDGE_OPERATIONS) | set(POLYMER_OPERATIONS) | set(ASSET_OPERATIONS) | set(NVIDIA_OPERATIONS) | set(TWIN_OPERATIONS) | set(COMPOSITE_OPERATIONS) | set(DEVELOPMENT_TRIAL_OPERATIONS) | set(HANDOFF_OPERATIONS) | set(BENCHMARK_DATA_OPERATIONS) | set(MATERIAL_ML_OPERATIONS) | set(THERMAL_RESEARCH_OPERATIONS) | set(PROGRAM_OPERATIONS) | set(SUPPLY_OPERATIONS) | set(MATERIAL_OPERATIONS) | set(DISCOVERY_OPERATIONS) | set(DESIGN_OPERATIONS) | set(PACKAGE_OPERATIONS) | set(PHYSICS_OPERATIONS) | set(GOVERNANCE_OPERATIONS) | set(EVIDENCE_OPERATIONS) | set(PROCESS_OPERATIONS) | set(GEOMETRY_OPERATIONS) | set(INGESTION_OPERATIONS) | set(ADAPTER_OPERATIONS) | set(RESEARCH_OPERATIONS) | set(LIFECYCLE_OPERATIONS) | set(GATEWAY_OPERATIONS) | set(MANUFACTURING_OPERATIONS) | set(LEARNING_OPERATIONS) | {
            'validate_formulation','compile_campaign','simulate_cure','propose_experiments',
            'normalize_observation','verify_requirement',
        }

    def record_kinds(self):
        return {kind for module, _ in self._extensions for kind in module.KINDS} | set(MOLECULAR_SCREENING_KINDS)|set(DISCOVERY_REVIEW_KINDS)|set(MEASUREMENT_KINDS)|set(SIGNAL_DRIFT_KINDS)|set(RETROFIT_KINDS)|set(TOOLING_KINDS)|set(MIX_KINDS)|set(GATE_KINDS)|set(EXTERNAL_KINDS)|set(CELL_KINDS)|set(EDGE_KINDS)|set(POLYMER_KINDS)|set(ASSET_KINDS)|set(NVIDIA_KINDS)|set(TWIN_KINDS)|set(COMPOSITE_KINDS)|set(DEVELOPMENT_TRIAL_KINDS)|set(HANDOFF_KINDS)|set(PROGRAM_KINDS)|set(SUPPLY_KINDS)|set(MATERIAL_KINDS)|set(DISCOVERY_KINDS)|set(DESIGN_KINDS)|set(PHYSICS_KINDS)|set(EVIDENCE_KINDS)|set(PROCESS_KINDS)|set(RESEARCH_KINDS)|set(LIFECYCLE_KINDS)|set(GATEWAY_KINDS)|set(MANUFACTURING_KINDS)|set(LEARNING_KINDS)|{'material','grade','lot','source','campaign','execution','specimen','claim'}

    def implementation_audit(self):
        return self.governance.audit()

    def reference(self, data, field, kind):
        key = data.get(field)
        if not key:
            raise ValueError(f'{field} required')
        record = self.ledger.get(key)
        if record['kind'] != kind:
            raise ValueError(f'{field} must reference {kind}')
        return record

    def record(self, kind, data, parents=None):
        for module, instance in self._extensions:
            if kind in module.KINDS:
                return instance.record(kind, data, parents)
        for kinds, module in ((MOLECULAR_SCREENING_KINDS,self.molecular_screening),(DISCOVERY_REVIEW_KINDS,self.discovery_review),(MEASUREMENT_KINDS,self.measurement_evidence),(SIGNAL_DRIFT_KINDS,self.signal_drift),(RETROFIT_KINDS,self.retrofit),(TOOLING_KINDS,self.tooling),(MIX_KINDS,self.mix_simulation),(GATE_KINDS,self.development_gate),(EXTERNAL_KINDS,self.external_services),(CELL_KINDS,self.cell_planning),(EDGE_KINDS,self.edge_buffer),(NVIDIA_KINDS,self.nvidia_research),(TWIN_KINDS,self.digital_twins),(COMPOSITE_KINDS,self.composites),(DEVELOPMENT_TRIAL_KINDS,self.development_trials),(HANDOFF_KINDS,self.material_handoff),(PROGRAM_KINDS,self.programs),(SUPPLY_KINDS,self.supply),(MATERIAL_KINDS,self.materials),(DISCOVERY_KINDS,self.discovery),(DESIGN_KINDS,self.design),(PHYSICS_KINDS,self.physics),(EVIDENCE_KINDS,self.evidence),(PROCESS_KINDS,self.processes),(RESEARCH_KINDS,self.research),(LIFECYCLE_KINDS,self.lifecycle),(GATEWAY_KINDS,self.gateway)):
            if kind in kinds:
                return module.record(kind,data,parents)
        if kind in MANUFACTURING_KINDS:
            return self.manufacturing.record(kind,data,parents)
        if kind in LEARNING_KINDS:
            return self.learning.record(kind,data,parents)
        if not isinstance(data,dict):
            raise ValueError('Record data must be an object')
        if parents is not None and (not isinstance(parents,list) or any(not isinstance(x,str) for x in parents)):
            raise ValueError('parents must be a list of record IDs')
        data = dict(data)
        links = list(parents or [])
        def ref(field, target):
            record = self.reference(data, field, target)
            links.append(record['id'])
            return record
        def required(*fields):
            for field in fields:
                if data.get(field) is None or data.get(field) == '':
                    raise ValueError(f'{field} required')
        if kind == 'source':
            required('title','content','origin','permitted_uses')
            if data['origin'] not in ('literature','supplier','local'):
                raise ValueError('Unsupported source origin')
            if not isinstance(data['permitted_uses'], list) or not data['permitted_uses'] or any(not isinstance(x,str) or not x for x in data['permitted_uses']):
                raise ValueError('Nonempty permitted_uses required')
            if not isinstance(data['content'],str):
                raise ValueError('Source content must be text')
            data['content_sha256'] = hashlib.sha256(data['content'].encode()).hexdigest()
            data['assessment'] = 'unreviewed'
        elif kind == 'material':
            required('name','family')
        elif kind == 'grade':
            required('name','supplier','specification_revision')
            ref('material_id','material')
        elif kind == 'lot':
            required('name')
            ref('grade_id','grade')
        elif kind == 'campaign':
            required('name','family','formulation','requirements','adapter')
            # Keep unresolved scientific drafts, but reject structurally invalid data.
            if not isinstance(data['requirements'],list) or not isinstance(data['formulation'],dict):
                raise ValueError('requirements must be a list and formulation an object')
            data['status'] = 'draft'
        elif kind == 'execution':
            plan = ref('plan_id','compiled_plan')
            if plan['payload']['status'] != 'ready':
                raise ValueError('Execution requires a ready compiled plan')
            required('status','nature')
            if data['status'] not in ('pending','running','completed','failed','interrupted'):
                raise ValueError('Unknown execution status')
            if data['nature'] not in ('physical','synthetic'):
                raise ValueError('Execution nature must be physical or synthetic')
            if data['nature']=='physical' and plan['payload']['plan'].get('adapter') != 'manual_protocol':
                raise ValueError('Physical execution requires a manual protocol plan')
        elif kind == 'specimen':
            required('name','method_revision','conditions')
            if not isinstance(data['conditions'],dict):
                raise ValueError('conditions must be an object')
            execution = ref('execution_id','execution')
            if execution['payload']['status'] != 'completed':
                raise ValueError('Specimen requires completed execution')
            ref('lot_id','lot')
        elif kind == 'claim':
            required('text','scope')
            source = ref('source_id','source')
            data['nature'] = 'reported'
            data['assessment'] = 'unreviewed'
            data['permitted_uses'] = source['payload']['permitted_uses']
        else:
            raise ValueError('Unsupported record kind')
        return self.ledger.append(kind, data, list(dict.fromkeys(links)))

    def operate(self, operation, data):
        for module, instance in self._extensions:
            if operation in module.OPERATIONS:
                return instance.operate(operation, data)
        if not isinstance(data,dict):
            raise ValueError('Operation input must be an object')
        for names, module in ((MOLECULAR_SCREENING_OPERATIONS,self.molecular_screening),(DISCOVERY_REVIEW_OPERATIONS,self.discovery_review),(MEASUREMENT_OPERATIONS,self.measurement_evidence),(SIGNAL_DRIFT_OPERATIONS,self.signal_drift),(RETROFIT_OPERATIONS,self.retrofit),(ENGINEERING_SOURCE_OPERATIONS,self.engineering_sources),(TOOLING_OPERATIONS,self.tooling),(MIX_OPERATIONS,self.mix_simulation),(GATE_OPERATIONS,self.development_gate),(EXTERNAL_OPERATIONS,self.external_services),(CELL_OPERATIONS,self.cell_planning),(EDGE_OPERATIONS,self.edge_buffer),(POLYMER_OPERATIONS,self.polymer_informatics),(ASSET_OPERATIONS,self.material_assets),(NVIDIA_OPERATIONS,self.nvidia_research),(TWIN_OPERATIONS,self.digital_twins),(COMPOSITE_OPERATIONS,self.composites),(DEVELOPMENT_TRIAL_OPERATIONS,self.development_trials),(HANDOFF_OPERATIONS,self.material_handoff),(BENCHMARK_DATA_OPERATIONS,self.benchmark_data),(MATERIAL_ML_OPERATIONS,self.material_ml),(THERMAL_RESEARCH_OPERATIONS,self.thermal_research),(PROGRAM_OPERATIONS,self.programs),(SUPPLY_OPERATIONS,self.supply),(MATERIAL_OPERATIONS,self.materials),(DISCOVERY_OPERATIONS,self.discovery),(DESIGN_OPERATIONS,self.design),(PACKAGE_OPERATIONS,self.packages),(PHYSICS_OPERATIONS,self.physics),(GOVERNANCE_OPERATIONS,self.governance),(EVIDENCE_OPERATIONS,self.evidence),(PROCESS_OPERATIONS,self.processes),(GEOMETRY_OPERATIONS,self.geometry),(INGESTION_OPERATIONS,self.ingestion),(ADAPTER_OPERATIONS,self.adapters),(RESEARCH_OPERATIONS,self.research),(LIFECYCLE_OPERATIONS,self.lifecycle),(GATEWAY_OPERATIONS,self.gateway)):
            if operation in names:
                return module.operate(operation,data)
        if operation in MANUFACTURING_OPERATIONS:
            return self.manufacturing.operate(operation,data)
        if operation in LEARNING_OPERATIONS:
            return self.learning.operate(operation,data)
        if operation == 'validate_formulation':
            return {'result':science.validate_formulation(data)}
        if operation == 'compile_campaign':
            parents = []
            if data.get('campaign_id'):
                campaign = self.reference(data,'campaign_id','campaign')
                inputs = campaign['payload']
                parents.append(campaign['id'])
            else:
                inputs = data
            result = science.compile_campaign(inputs)
            record = self.ledger.append('compiled_plan', result, parents)
        elif operation == 'simulate_cure':
            result = science.simulate_cure(data)
            parents = []
            if data.get('plan_id'):
                plan = self.reference(data,'plan_id','compiled_plan')
                if plan['payload']['status']!='ready':
                    raise ValueError('Simulation requires ready plan')
                contract = plan['payload']['plan']
                if contract.get('adapter') != 'simulation' or contract['input_snapshot'].get('family') != 'silicone.addition_cure':
                    raise ValueError('Cure simulation is not bound to this plan')
                parents.append(plan['id'])
            record = self.ledger.append('simulation',result,parents)
        elif operation == 'propose_experiments':
            result = science.propose_experiments(data)
            record = self.ledger.append('proposal',result)
        elif operation == 'normalize_observation':
            result = science.normalize_observation(data)
            parents = []
            if data.get('specimen_id'):
                specimen = self.reference(data,'specimen_id','specimen')
                parents.append(specimen['id'])
                execution = self.ledger.get(specimen['payload']['execution_id'])
                if data['nature']=='physical' and execution['payload']['nature']!='physical':
                    raise ValueError('Synthetic specimen cannot support physical observation')
                if data['method_revision'] != specimen['payload']['method_revision']:
                    raise ValueError('Specimen and observation methods differ')
                if data.get('scope',{}).get('lot_id') != specimen['payload']['lot_id']:
                    raise ValueError('Observation scope lot must match specimen lot')
                if data.get('conditions') != specimen['payload']['conditions']:
                    raise ValueError('Observation conditions must match specimen')
                result['conditions'] = specimen['payload']['conditions']
            elif data['nature']=='physical':
                raise ValueError('Physical observation requires specimen')
            if data.get('source_id'):
                source = self.reference(data,'source_id','source')
                parents.append(source['id'])
                result['permitted_uses'] = source['payload']['permitted_uses']
            record = self.ledger.append('observation',result,parents)
        elif operation == 'verify_requirement':
            result, parents = self.verify(data)
            record = self.ledger.append('decision',result,parents)
        else:
            raise ValueError('Unsupported operation')
        return {'result':result, 'record':record}

    def verify(self, data):
        campaign = self.reference(data,'campaign_id','campaign')
        compiled = science.compile_campaign(campaign['payload'])
        if compiled['status'] != 'ready':
            raise ValueError('Verification requires a valid compiled campaign')
        observations = [self.ledger.get(key) for key in data.get('observation_ids',[])]
        if any(r['kind'] != 'observation' for r in observations):
            raise ValueError('Verification requires observation records')
        outcomes = []
        for criterion in campaign['payload']['requirements']:
            matches = []
            for record in observations:
                obs = record['payload']
                if obs.get('nature') != 'physical' or obs.get('qualifier','=')!='=':
                    continue
                if any(obs.get(key)!=criterion.get(key) for key in ('property','method_revision')):
                    continue
                try:
                    for bound in ('min','max'):
                        if bound in criterion:
                            science.convert_quantity(criterion[bound],criterion['unit'],obs['unit'],criterion.get('quantity_kind','generic'))
                except ValueError:
                    continue
                if criterion.get('conditions') is None or obs.get('conditions') != criterion['conditions']:
                    continue
                # Scope must explicitly include material lot and formulation context.
                if not criterion.get('scope') or obs.get('scope') != criterion['scope']:
                    continue
                if obs.get('uncertainty') is None:
                    continue
                specimen = self.ledger.get(obs['specimen_id'])
                execution = self.ledger.get(specimen['payload']['execution_id'])
                plan = self.ledger.get(execution['payload']['plan_id'])
                if campaign['id'] not in plan['parents']:
                    continue
                matches.append(record)
            status = 'inconclusive'
            if matches:
                statuses = []
                for record in matches:
                    obs = record['payload']; value = obs['value']; uncertainty = obs['uncertainty']
                    bounds = {k:science.convert_quantity(criterion[k],criterion['unit'],obs['unit'],criterion.get('quantity_kind','generic')) for k in ('min','max') if k in criterion}
                    if ('min' in bounds and value+uncertainty < bounds['min']) or ('max' in bounds and value-uncertainty > bounds['max']):
                        statuses.append('fail')
                    elif ('min' not in bounds or value-uncertainty >= bounds['min']) and ('max' not in bounds or value+uncertainty <= bounds['max']):
                        statuses.append('pass')
                    else:
                        statuses.append('inconclusive')
                status = 'fail' if 'fail' in statuses else ('pass' if all(s=='pass' for s in statuses) else 'inconclusive')
            outcomes.append({'criterion':criterion,'status':status,'evidence_ids':[r['id'] for r in matches]})
        status = 'fail' if any(x['status']=='fail' for x in outcomes) else ('pass' if outcomes and all(x['status']=='pass' for x in outcomes) else 'inconclusive')
        return ({'status':status,'criteria':outcomes,'production_status':'NOT_QUALIFIED',
                 'policy':'Conservative value ± declared uncertainty screening; no regulatory or release approval.'},
                [campaign['id']]+[r['id'] for r in observations])
