"""POLYFORGE product, qualification, transfer and commercial contracts.

Records retain declared scope and evidence; they do not authenticate physical
measurements, grant certification, book transport, or control equipment.
"""
from copy import deepcopy
import math
import sqlite3

from .ledger import canonical, digest
from .manufacturing import convert_value

KINDS = frozenset({
    'application_profile', 'interface_revision', 'load_case', 'geometry_reference',
    'build_configuration', 'qualification_plan', 'confirmation_plan',
    'process_window', 'change_assessment', 'release_decision', 'sku_configuration',
    'tooling_option', 'cost_snapshot', 'demand_evidence', 'offer_revision',
    'service_work_order', 'shipment_evidence', 'chemical_declaration',
    'market_account', 'supplier_alternative', 'funding_assessment',
})
OPERATIONS = frozenset({
    'evaluate_qualification', 'assess_manufacturability', 'evaluate_quote',
    'evaluate_process_window', 'export_transfer_package', 'evaluate_funding',
})
REVISION = 'polyforge.lifecycle/0.1'
SCOPE_KINDS = {'assembly_id':'assembly', 'part_id':'part', 'grade_id':'grade',
               'machine_id':'machine', 'tool_id':'tool', 'recipe_id':'recipe',
               'build_configuration_id':'build_configuration', 'sku_id':'sku_configuration'}
CORE_SCOPE = ('assembly_id','part_id','grade_id','machine_id','tool_id','recipe_id')


def obj(value, name):
    if not isinstance(value, dict):
        raise ValueError(f'{name} must be an object')
    return value


def text(data, name):
    value = data.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be nonempty text')
    return value


def number(value, name, minimum=None, positive=False):
    if isinstance(value, bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    if minimum is not None and value < minimum or positive and value <= 0:
        raise ValueError(f'{name} is outside the permitted range')
    return float(value)


def integer(value, name):
    if isinstance(value,bool) or not isinstance(value,int) or value < 1:
        raise ValueError(f'{name} must be a positive integer')
    return value


def strings(value, name, nonempty=True):
    if not isinstance(value,list) or nonempty and not value or any(not isinstance(x,str) or not x for x in value):
        raise ValueError(f'{name} must be an array of record IDs/text')
    if len(set(value)) != len(value):
        raise ValueError(f'{name} cannot contain duplicates')
    return value


def convert(value, unit, target):
    # Exact declared units remain comparable even for a protocol-specific unit;
    # conversion across unit names requires the supported quantity conversion.
    number(value,'value')
    if unit == target and isinstance(unit,str) and unit:
        return float(value)
    return convert_value(value,unit,target)


class Lifecycle:
    def __init__(self, ledger):
        self.ledger = ledger
        with ledger.connect() as db:
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS lifecycle_account_identity ON records(json_extract(payload, '$.canonical_identity')) WHERE kind = 'market_account'")

    def ref(self, key, expected=None):
        if not isinstance(key,str) or not key:
            raise ValueError('Record ID must be nonempty text')
        record = self.ledger.get(key)
        if expected and record['kind'] not in ({expected} if isinstance(expected,str) else expected):
            raise ValueError(f'{key} must reference {expected}')
        return record

    def refs(self, values, name, expected=None, nonempty=True):
        return [self.ref(key,expected) for key in strings(values,name,nonempty)]

    def scope(self, value, complete=False):
        scope = deepcopy(obj(value,'scope'))
        if complete:
            for key in CORE_SCOPE:
                text(scope,key)
        for key, kind in SCOPE_KINDS.items():
            if key in scope:
                self.ref(scope[key],kind)
        if complete:
            part = self.ref(scope['part_id'],'part')['payload']
            assembly = self.ref(scope['assembly_id'],'assembly')['payload']
            tool = self.ref(scope['tool_id'],'tool')['payload']
            recipe = self.ref(scope['recipe_id'],'recipe')['payload']
            machine = self.ref(scope['machine_id'],'machine')['payload']
            if part['grade_id'] != scope['grade_id']:
                raise ValueError('Scope grade does not belong to part')
            if scope['part_id'] not in {c['part_id'] for c in assembly['components']}:
                raise ValueError('Scope part is not in assembly')
            if tool['part_id'] != scope['part_id'] or recipe['tool_id'] != scope['tool_id'] or recipe['machine_id'] != scope['machine_id']:
                raise ValueError('Scope machine/tool/recipe/part binding differs')
            if tool.get('process') != part.get('process') or part.get('process') not in machine.get('processes',[]):
                raise ValueError('Scope process route is incompatible')
            for key in ('build_configuration_id','sku_id'):
                if key in scope and self.ref(scope[key])['payload']['assembly_id'] != scope['assembly_id']:
                    raise ValueError('Build/SKU scope belongs to another assembly')
        canonical(scope)
        return scope

    def _scope_parents(self, scope):
        return [scope[k] for k in SCOPE_KINDS if k in scope]

    def _assembly_grades(self, assembly_id):
        assembly = self.ref(assembly_id,'assembly')
        return sorted({self.ref(c['part_id'],'part')['payload']['grade_id'] for c in assembly['payload']['components']})

    def _require_model_scope(self, model, scope):
        domain=obj(model['payload'].get('domain'),'model domain')
        if any(domain.get(key)!=scope[key] for key in CORE_SCOPE):
            raise ValueError('Model domain differs from qualification scope or lacks its exact context')
        if any(key in domain and domain[key]!=scope.get(key) for key in SCOPE_KINDS):
            raise ValueError('Model domain differs from qualification build/SKU scope')

    def _require_candidate_scope(self, candidate, model, scope):
        if candidate['kind']=='part':
            if candidate['id']!=scope['part_id']:
                raise ValueError('Frozen candidate differs from qualification part')
            return
        data=candidate['payload']
        if data.get('model_id')!=model['id']:
            raise ValueError('Confirmation candidate belongs to another or unbound model')
        contexts=[data]
        if 'domain' in data:
            contexts.append(obj(data['domain'],'candidate domain'))
        if 'scope' in data:
            contexts.append(obj(data['scope'],'candidate scope'))
        if data.get('work_order_id'):
            order=self.ref(data['work_order_id'],'work_order')['payload']
            lot=self.ref(order.get('lot_id'),'lot')['payload']
            contexts.append(dict(order,grade_id=lot.get('grade_id')))
        if any(key in context and context[key]!=scope.get(key)
               for context in contexts for key in SCOPE_KINDS):
            raise ValueError('Confirmation candidate domain differs from qualification scope')

    def _criteria(self, criteria):
        if not isinstance(criteria,list) or not criteria:
            raise ValueError('criteria must be a nonempty array')
        ids=set()
        for index, criterion in enumerate(criteria):
            obj(criterion,'criterion')
            for key in ('property','unit','method_revision'):
                text(criterion,key)
            criterion.setdefault('id',f'criterion-{index+1}')
            if not isinstance(criterion['id'],str) or criterion['id'] in ids:
                raise ValueError('Criterion IDs must be unique text')
            ids.add(criterion['id'])
            if 'min' not in criterion and 'max' not in criterion:
                raise ValueError('Criterion requires min or max')
            for key in ('min','max'):
                if key in criterion:number(criterion[key],key)
            if criterion.get('min',-math.inf)>criterion.get('max',math.inf):
                raise ValueError('Criterion min exceeds max')
            obj(criterion.get('conditions'),'criterion conditions')
        return criteria

    def record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported lifecycle record kind')
        data=deepcopy(obj(data,'record data'))
        canonical(data)
        links=list(strings(parents,'parents',False)) if parents is not None else []
        def ref(field, expected=None):
            record=self.ref(text(data,field),expected);links.append(record['id']);return record
        def refs(field, expected=None, nonempty=True):
            records=self.refs(data.get(field,[]),field,expected,nonempty);links.extend(r['id'] for r in records);return records
        def scoped(complete=False):
            data['scope']=self.scope(data.get('scope'),complete);links.extend(self._scope_parents(data['scope']))
        if kind=='application_profile':
            for field in ('name','application_class'):text(data,field)
            if data['application_class'] not in ('stationary_outdoor','uav','field_robot','greenhouse_robot','fluid_handling','industrial','medical','food_contact','semiconductor','other'):
                raise ValueError('Unsupported application class')
            obj(data.get('exposure'),'exposure');obj(data.get('operating_conditions'),'operating_conditions')
            self._criteria(data.get('requirements'))
            refs('source_ids',{'source','evidence_artifact','claim'},False)
        elif kind=='interface_revision':
            text(data,'name');ref('assembly_id','assembly')
            parts=refs('part_ids','part')
            actual={c['part_id'] for c in self.ref(data['assembly_id'])['payload']['components']}
            if not {r['id'] for r in parts} <= actual:raise ValueError('Interface references a part outside the assembly')
            if data.get('interface_type') not in ('mount','fluid','optical','rf','seal','electrical','mechanical'):
                raise ValueError('Unsupported interface type')
            self._criteria(data.get('requirements'))
        elif kind=='load_case':
            text(data,'name');text(data,'method_revision');scoped()
            quantities=obj(data.get('quantities'),'quantities')
            if not quantities:raise ValueError('Load case requires quantities')
            for entry in quantities.values():
                obj(entry,'load quantity');number(entry.get('value'),'quantity value');text(entry,'unit')
            obj(data.get('conditions'),'conditions')
        elif kind=='geometry_reference':
            text(data,'name');ref('artifact_id','evidence_artifact');text(data,'source')
            if data.get('format') not in ('stl','obj','ply','step','iges','gltf','glb','xyz','json_mesh'):
                raise ValueError('Unsupported geometry format')
            if data.get('unit') not in ('mm','cm','m','angstrom','nm'):
                raise ValueError('Geometry requires explicit length unit')
            bounds=obj(data.get('bounds'),'bounds')
            for axis in ('x','y','z'):
                pair=bounds.get(axis)
                if not isinstance(pair,list) or len(pair)!=2:raise ValueError('Bounds require min/max for each axis')
                number(pair[0],'bound');number(pair[1],'bound')
                if pair[0]>pair[1]:raise ValueError('Geometry bounds reversed')
            if data.get('part_id'):ref('part_id','part')
        elif kind in ('build_configuration','sku_configuration'):
            text(data,'name');ref('assembly_id','assembly');obj(data.get('options'),'options')
            data['grade_ids']=self._assembly_grades(data['assembly_id'])
            refs('interface_ids','interface_revision',False)
            refs('geometry_ids','geometry_reference',False)
            for key in data.get('interface_ids',[]):
                if self.ref(key)['payload']['assembly_id']!=data['assembly_id']:raise ValueError('Configuration interface belongs to another assembly')
            if kind=='sku_configuration':
                claim_scope=obj(data.get('claim_scope'),'claim_scope')
                if claim_scope.get('assembly_id')!=data['assembly_id'] or sorted(claim_scope.get('grade_ids',[]))!=data['grade_ids']:
                    raise ValueError('SKU claims must bind exact assembly and all configured grades')
                refs('claim_ids',{'claim','release_decision'},False)
                for claim_id in data.get('claim_ids',[]):
                    scope=self.ref(claim_id)['payload'].get('scope',{})
                    if scope.get('assembly_id')!=data['assembly_id']:
                        raise ValueError('Claim does not cover the configured assembly')
                    if 'grade_id' in scope and scope['grade_id'] not in data['grade_ids']:
                        raise ValueError('Claim grade does not cover configuration')
        elif kind=='qualification_plan':
            text(data,'name');scoped(True);self._criteria(data.get('criteria'))
            integer(data.get('required_lot_count'),'required_lot_count')
            refs('measurement_evidence_ids',{'source','evidence_artifact','service_work_order'},False)
            if data.get('model_id'):
                self._require_model_scope(ref('model_id',{'process_model','bayesian_model'}),data['scope'])
            data['status']='planned';data['regulatory_certification']=False
        elif kind=='confirmation_plan':
            text(data,'name');plan=ref('qualification_plan_id','qualification_plan')
            model=ref('model_id',{'process_model','bayesian_model'})
            candidate=ref('candidate_id',{'part','change_proposal','model_experiment_proposal','experiment_proposal'})
            self._require_model_scope(model,plan['payload']['scope'])
            self._require_candidate_scope(candidate,model,plan['payload']['scope'])
            if plan['payload'].get('model_id') and plan['payload']['model_id']!=model['id']:
                raise ValueError('Confirmation model differs from qualification model')
            lots=refs('new_lot_ids','lot')
            used=self._model_lots(model['id'])
            if used & {r['id'] for r in lots}:raise ValueError('Confirmation lots overlap inspected training/holdout model evidence')
            expected=plan['payload']['scope']['grade_id']
            if any(r['payload']['grade_id']!=expected for r in lots):raise ValueError('Confirmation lot grade differs from qualification scope')
            if len(lots)<plan['payload']['required_lot_count']:raise ValueError('Not enough new confirmation lots')
            data['scope']=plan['payload']['scope'];data['status']='frozen';data['frozen_model_hash']=model['hash']
            data['inspected_lot_ids']=sorted(used)
        elif kind=='process_window':
            text(data,'name');scoped(True);plan=ref('qualification_plan_id','qualification_plan')
            if plan['payload']['scope']!=data['scope']:raise ValueError('Window and qualification scopes differ')
            parameters=obj(data.get('parameters'),'parameters')
            if not parameters:raise ValueError('Process window requires parameter bounds')
            for bound in parameters.values():
                obj(bound,'bound');number(bound.get('min'),'min');number(bound.get('max'),'max');text(bound,'unit')
                number(bound.get('tolerance',0),'tolerance',0)
                if bound['min']>=bound['max']:raise ValueError('A nominal point is not a process window')
            data['boundary_policy']='each_axis_extreme';data['status']='proposed'
        elif kind=='change_assessment':
            text(data,'name');before=ref('from_revision_id');after=ref('to_revision_id')
            if before['id']==after['id']:raise ValueError('Change requires distinct revisions')
            refs('affected_ids',None,False);text(data,'rationale')
            data['requalification_required']=True;data['status']='impact_recorded'
        elif kind=='release_decision':
            text(data,'actor');text(data,'responsibility');text(data,'reason');scoped(True)
            evaluation=ref('evaluation_id','qualification_evaluation')['payload']
            if data.get('decision') not in ('accepted','rejected'):raise ValueError('Release decision must be accepted or rejected')
            if evaluation['scope']!=data['scope']:raise ValueError('Release scope differs from evaluated configuration')
            if data['decision']=='accepted':
                if evaluation['status']!='pass' or evaluation['evidence_nature']!='physical':
                    raise ValueError('Release requires passing physical evidence')
                plan=self.ref(evaluation['qualification_plan_id'],'qualification_plan')
                if plan['payload'].get('model_id') and not evaluation.get('confirmation_plan_id'):
                    raise ValueError('Model-driven release requires untouched frozen confirmation evidence')
                if not plan['payload'].get('measurement_evidence_ids'):
                    raise ValueError('Release requires retained measurement capability evidence')
                if data.get('process_window_id'):
                    window=ref('process_window_id','process_window')
                    assessment=ref('window_assessment_id','process_window_assessment')['payload']
                    if (window['payload']['scope']!=data['scope'] or assessment.get('scope')!=data['scope'] or
                            window['payload']['qualification_plan_id']!=plan['id'] or
                            assessment.get('qualification_plan_id')!=plan['id']):
                        raise ValueError('Release window must have the exact scope and qualification plan')
                    if assessment['window_id']!=window['id'] or assessment['status']!='pass':
                        raise ValueError('Window release requires physical boundary coverage')
            data['status']='accepted_scope_recorded' if data['decision']=='accepted' else 'rejected'
            data['regulatory_certification']=False;data['machine_write_enabled']=False
        elif kind=='tooling_option':
            text(data,'name');text(data,'currency')
            for field in ('capital_cost','setup_cost_per_order'):number(data.get(field),field,0)
            number(data.get('cycle_seconds'),'cycle_seconds',positive=True)
            integer(data.get('amortization_good_parts'),'amortization_good_parts')
            refs('source_ids',{'source','evidence_artifact','claim'},False)
        elif kind=='cost_snapshot':
            text(data,'name');text(data,'currency')
            yield_fraction=number(data.get('yield_fraction'),'yield_fraction',positive=True)
            if yield_fraction>1:raise ValueError('yield_fraction cannot exceed one')
            lines=data.get('lines')
            if not isinstance(lines,list) or not lines:raise ValueError('Cost snapshot requires cost lines')
            for line in lines:
                obj(line,'cost line');text(line,'category');number(line.get('value'),'cost value',0)
                if line.get('basis') not in ('per_started_part','per_good_part','per_order'):
                    raise ValueError('Cost line basis must be explicit')
                if line.get('currency',data['currency'])!=data['currency']:raise ValueError('Mixed currencies require a separate explicit conversion')
                if line.get('source_id'):links.append(self.ref(line['source_id'],{'source','evidence_artifact','claim'})['id'])
            data['assumption_status']='declared_cost_assumptions'
        elif kind=='demand_evidence':
            text(data,'account');text(data,'description');ref('source_id',{'source','evidence_artifact','claim'})
            if data.get('status') not in ('hypothesis','inquiry','rfq','purchase_order'):
                raise ValueError('Demand status must retain the actual evidence stage')
            if 'quantity' in data:integer(data['quantity'],'quantity')
            data['independently_verified']=False
        elif kind=='offer_revision':
            text(data,'name');ref('sku_id','sku_configuration');text(data,'currency')
            integer(data.get('quantity'),'quantity');number(data.get('unit_price'),'unit_price',0)
            cost=ref('cost_snapshot_id','cost_snapshot')
            if cost['payload']['currency']!=data['currency']:raise ValueError('Offer/cost currencies differ')
            if data.get('tooling_option_id'):
                tool=ref('tooling_option_id','tooling_option')
                if tool['payload']['currency']!=data['currency']:raise ValueError('Offer/tooling currencies differ')
            if data.get('demand_evidence_id'):ref('demand_evidence_id','demand_evidence')
            data['status']='draft_offer';data['publication_status']='not_published'
        elif kind=='service_work_order':
            text(data,'name');scoped();text(data,'method_revision');text(data,'role')
            refs('calibration_ids',{'source','evidence_artifact'},False)
            refs('input_ids',None,False);refs('output_ids',None,False)
            data['status']='recorded';data['external_execution_performed']=False
        elif kind=='shipment_evidence':
            text(data,'name');scoped()
            if data.get('role') not in ('shipper','logistics_coordinator','carrier'):
                raise ValueError('Shipment role must be explicit')
            refs('source_ids',{'source','evidence_artifact','claim'})
            if data['role']=='carrier':refs('authorization_evidence_ids',{'source','evidence_artifact'})
            data['booking_performed']=False;data['authority_verified']=False
        elif kind=='chemical_declaration':
            text(data,'name');grade=ref('grade_id','grade');ref('source_id',{'source','evidence_artifact','claim'})
            text(data,'regime');obj(data.get('scope'),'scope')
            if data.get('lot_id'):
                lot=ref('lot_id','lot')
                if lot['payload']['grade_id']!=grade['id']:raise ValueError('Declaration lot and grade differ')
            analytes=data.get('analytes')
            if not isinstance(analytes,list) or not analytes:raise ValueError('Declaration requires analyte entries')
            for analyte in analytes:
                obj(analyte,'analyte');text(analyte,'name')
                if analyte.get('status') not in ('declared','not_declared','unknown','non_detect'):
                    raise ValueError('Unknown chemical declaration status')
                if analyte['status']=='non_detect':
                    number(analyte.get('reporting_limit'),'reporting_limit',positive=True);text(analyte,'unit')
                    if analyte.get('value') is not None:raise ValueError('Non-detect retains its bound, never an imputed value')
                    analyte['qualifier']='<'
                elif 'value' in analyte:
                    number(analyte['value'],'analyte value');text(analyte,'unit')
            data['compliance_status']='declaration_recorded_not_certified'
        elif kind=='market_account':
            text(data,'name')
            data['canonical_identity']=text(data,'canonical_identity').strip().casefold()
            strings(data.get('aliases',[]),'aliases',False)
            sites=data.get('sites')
            if not isinstance(sites,list) or not sites:raise ValueError('Market account requires site/role context')
            for site in sites:
                obj(site,'site');text(site,'name');text(site,'jurisdiction');text(site,'role')
                if site.get('source_id'):links.append(self.ref(site['source_id'],{'source','evidence_artifact','claim'})['id'])
            refs('source_ids',{'source','evidence_artifact','claim'})
            if data.get('parent_account_id'):ref('parent_account_id','market_account')
            data['demand_status']='hypothesis';data['legal_identity_verified']=False
            if any(r['payload']['canonical_identity']==data['canonical_identity'] for r in self.ledger.list('market_account')):
                raise ValueError('Canonical market account already exists; reuse the retained account ID')
        elif kind=='supplier_alternative':
            text(data,'name');baseline=ref('baseline_grade_id','grade');candidate=ref('candidate_grade_id','grade')
            if baseline['id']==candidate['id']:raise ValueError('Supplier alternative requires a distinct candidate grade')
            scoped(True)
            if data['scope']['grade_id']!=candidate['id']:raise ValueError('Alternative scope must bind the actual candidate grade')
            change=ref('change_assessment_id','change_assessment')
            if change['payload']['to_revision_id'] not in (candidate['id'],data['scope']['part_id'],data['scope']['assembly_id']):
                raise ValueError('Change assessment does not identify candidate configuration')
            refs('evidence_ids',None,False)
            data['status']='candidate_under_review';data['automatic_substitution']=False
            if data.get('qualification_evaluation_id'):
                evaluation=ref('qualification_evaluation_id','qualification_evaluation')['payload']
                if evaluation['scope']!=data['scope']:raise ValueError('Alternative qualification scope differs')
                if evaluation['status']=='pass' and evaluation['evidence_nature']=='physical':
                    data['status']='candidate_scope_evidence_recorded'
        elif kind=='funding_assessment':
            text(data,'name');text(data,'currency')
            applicant=obj(data.get('applicant'),'applicant');text(applicant,'legal_identity');text(applicant,'jurisdiction')
            site=obj(data.get('site'),'site');text(site,'jurisdiction');text(site,'address')
            project=obj(data.get('project'),'project');text(project,'name')
            call=obj(data.get('call_revision'),'call_revision')
            for key in ('program','revision','as_of'):text(call,key)
            links.append(self.ref(call.get('source_id'),{'source','evidence_artifact','claim'})['id'])
            refs('source_ids',{'source','evidence_artifact','claim'})
            criteria=data.get('criteria')
            if not isinstance(criteria,list) or not criteria:raise ValueError('Funding assessment requires explicit criteria')
            for criterion in criteria:
                obj(criterion,'criterion');text(criterion,'name');text(criterion,'reason')
                if criterion.get('result') not in (True,False,None) or isinstance(criterion.get('result'),(str,int,float)) and not isinstance(criterion.get('result'),bool):
                    raise ValueError('Funding criterion result must be true, false or null')
                if criterion.get('source_ids'):links.extend(r['id'] for r in self.refs(criterion['source_ids'],'criterion source IDs',{'source','evidence_artifact','claim'}))
            allocations=data.get('allocations')
            if not isinstance(allocations,list) or not allocations:raise ValueError('Funding allocation assumptions required')
            seen=set()
            for allocation in allocations:
                obj(allocation,'allocation');key=text(allocation,'cost_key')
                if key in seen:raise ValueError('Cost allocation is duplicated within assessment')
                seen.add(key)
                for field in ('eligible_cost','requested_support'):
                    number(allocation.get(field),field,0)
                number(allocation.get('other_support',0),'other_support',0)
                allocation.setdefault('other_support',0)
            if 'approved_support' in data:
                number(data['approved_support'],'approved_support',0)
                ref('approval_evidence_id',{'source','evidence_artifact'})
                if data['approved_support']>sum(a['requested_support'] for a in allocations):
                    raise ValueError('Approved support exceeds recorded request')
            if 'paid_support' in data:
                number(data['paid_support'],'paid_support',0)
                ref('payment_evidence_id',{'source','evidence_artifact'})
                if 'approved_support' not in data or data['paid_support']>data['approved_support']:
                    raise ValueError('Paid support requires bounded retained approval')
            data['status']='eligibility_assessment_only';data['eligibility_verified']=False
        try:
            return self.ledger.append(kind,data,list(dict.fromkeys(links)))
        except sqlite3.IntegrityError as exc:
            if kind=='market_account':
                raise ValueError('Canonical market account already exists; reuse the retained account ID') from exc
            raise

    def _model_lots(self, model_id):
        lots=set()
        for record in self.ledger.package(model_id)['records']:
            if record['kind'] in ('dataset_snapshot','model_dataset'):
                lots.update(row['lot_id'] for row in record['payload'].get('rows',[]) if row.get('lot_id'))
        return lots

    def _measurement(self, record):
        payload=record['payload']
        if record['kind']=='inspection':
            cycle=self.ref(payload.get('cycle_id'),'cycle')
            if cycle['payload'].get('status') not in ('completed','rejected'):
                return None,'Inspection belongs to an interrupted/incomplete cycle'
            order=self.ref(cycle['payload'].get('work_order_id'),'work_order')
            scope={key:order['payload'].get(key) for key in CORE_SCOPE if key!='grade_id'}
            lot=self.ref(order['payload'].get('lot_id'),'lot')
            scope['grade_id']=lot['payload']['grade_id']
            for key in ('build_configuration_id','sku_id'):
                if key in order['payload']:scope[key]=order['payload'][key]
            origins=[payload.get('nature'),cycle['payload'].get('nature'),order['payload'].get('nature')]
            for key in ('machine_id','grade_id'):
                if self.ref(scope[key])['payload'].get('nature')=='synthetic':origins.append('synthetic')
            if lot['payload'].get('nature')=='synthetic':origins.append('synthetic')
        elif record['kind']=='observation':
            specimen=self.ref(payload.get('specimen_id'),'specimen')
            execution=self.ref(specimen['payload'].get('execution_id'),'execution')
            if execution['payload'].get('status')!='completed':return None,'Observation execution is incomplete'
            order_id=execution['payload'].get('work_order_id')
            if not order_id:return None,'Observation lacks a bound manufacturing work order'
            order=self.ref(order_id,'work_order');lot=self.ref(specimen['payload'].get('lot_id'),'lot')
            if order['payload']['lot_id']!=lot['id']:return None,'Specimen and work-order lots differ'
            scope={key:order['payload'].get(key) for key in CORE_SCOPE if key!='grade_id'}
            scope['grade_id']=lot['payload']['grade_id']
            for key in ('build_configuration_id','sku_id'):
                if key in order['payload']:scope[key]=order['payload'][key]
            origins=[payload.get('nature'),execution['payload'].get('nature'),order['payload'].get('nature')]
        else:
            return None,'Evidence must be an inspection or observation'
        grade=self.ref(scope['grade_id'],'grade')
        material=self.ref(grade['payload'].get('material_id'),'material')
        machine=self.ref(scope['machine_id'],'machine')
        if any(r['payload'].get('nature')=='synthetic' for r in (grade,material,machine,lot)):
            origins.append('synthetic')
        if any(origin!='physical' for origin in origins):return None,'Only consistently physical evidence can qualify a product'
        if payload.get('qualifier','=')!='=':return None,'Censored evidence is not an exact confirmation measurement'
        if 'uncertainty' not in payload:return None,'Measurement uncertainty is required'
        number(payload['value'],'measurement value');number(payload['uncertainty'],'uncertainty',0)
        return {'scope':scope,'lot_id':lot['id'],'conditions':payload.get('conditions'),
                'property':payload.get('property'),'method_revision':payload.get('method_revision'),
                'unit':payload.get('unit'),'value':payload['value'],'uncertainty':payload['uncertainty'],
                'record_id':record['id'],'cycle_id':payload.get('cycle_id')},None

    def evaluate_qualification(self, data):
        plan=self.ref(data.get('qualification_plan_id'),'qualification_plan')
        p=plan['payload'];scope=p['scope']
        evidence_ids=strings(data.get('inspection_ids',[]),'inspection_ids',False)+strings(data.get('observation_ids',[]),'observation_ids',False)
        evidence=self.refs(evidence_ids,'evidence IDs',{'inspection','observation'},False)
        confirmation=None;confirmation_lots=None
        if data.get('confirmation_plan_id'):
            confirmation=self.ref(data['confirmation_plan_id'],'confirmation_plan')
            if confirmation['payload']['qualification_plan_id']!=plan['id']:
                raise ValueError('Confirmation plan belongs to another qualification plan')
            model=self.ref(confirmation['payload']['model_id'],{'process_model','bayesian_model'})
            self._require_model_scope(model,scope)
            self._require_candidate_scope(self.ref(confirmation['payload']['candidate_id']),model,scope)
            confirmation_lots=set(confirmation['payload']['new_lot_ids'])
        if p.get('model_id') and confirmation is None:
            confirmation_lots=set()
        ignored=[];measurements=[]
        for record in evidence:
            try:measurement,reason=self._measurement(record)
            except (ValueError,KeyError,TypeError) as exc:measurement,reason=None,str(exc)
            if measurement is None:ignored.append({'evidence_id':record['id'],'reason':reason});continue
            if measurement['scope']!=scope:
                ignored.append({'evidence_id':record['id'],'reason':'Exact assembly/part/grade/machine/tool/recipe/build scope differs'});continue
            if confirmation_lots is not None and measurement['lot_id'] not in confirmation_lots:
                ignored.append({'evidence_id':record['id'],'reason':'Evidence lot is outside frozen confirmation plan'});continue
            measurements.append(measurement)
        results=[]
        for criterion in p['criteria']:
            checks=[]
            for measurement in measurements:
                if any(measurement[key]!=criterion[key] for key in ('property','method_revision','conditions')):continue
                try:
                    value=convert(measurement['value'],measurement['unit'],criterion['unit'])
                    # Uncertainty is an interval, so never use absolute-temperature offsets.
                    if measurement['unit'] in ('C','degC','°C','K') and criterion['unit'] in ('C','degC','°C','K'):
                        uncertainty=measurement['uncertainty']
                    else:uncertainty=convert(measurement['uncertainty'],measurement['unit'],criterion['unit'])
                except ValueError:continue
                if ('min' in criterion and value+uncertainty<criterion['min']) or ('max' in criterion and value-uncertainty>criterion['max']):status='fail'
                elif ('min' not in criterion or value-uncertainty>=criterion['min']) and ('max' not in criterion or value+uncertainty<=criterion['max']):status='pass'
                else:status='inconclusive'
                checks.append({'evidence_id':measurement['record_id'],'lot_id':measurement['lot_id'],
                               'status':status,'value':value,'uncertainty':uncertainty,'unit':criterion['unit']})
            lots={r['lot_id'] for r in checks if r['status']=='pass'}
            status='fail' if any(r['status']=='fail' for r in checks) else ('pass' if checks and all(r['status']=='pass' for r in checks) and len(lots)>=p['required_lot_count'] else 'inconclusive')
            results.append({'criterion':criterion,'status':status,'independent_lot_count':len(lots),'measurements':checks})
        status='fail' if any(r['status']=='fail' for r in results) else ('pass' if results and all(r['status']=='pass' for r in results) else 'inconclusive')
        payload={'schema':'polyforge.qualification_evaluation/0.1','revision':REVISION,
                 'qualification_plan_id':plan['id'],'confirmation_plan_id':confirmation['id'] if confirmation else None,
                 'scope':scope,'status':status,'criteria':results,'ignored_evidence':ignored,
                 'evidence_nature':'physical' if measurements else 'unestablished',
                 'regulatory_certification':False,'release_granted':False,
                 'policy':'Exact-context declared-uncertainty screening; physical authenticity and legal certification are not established by software.'}
        return payload,[plan['id'],*[r['id'] for r in evidence],*([confirmation['id']] if confirmation else [])]

    def assess_manufacturability(self, data):
        part=self.ref(data.get('part_id'),'part');tool=self.ref(data.get('tool_id'),'tool');machine=self.ref(data.get('machine_id'),'machine')
        reasons=[]
        if tool['payload'].get('part_id')!=part['id']:reasons.append('Tool does not make the selected part')
        if tool['payload'].get('process')!=part['payload'].get('process'):reasons.append('Tool and part process routes differ')
        if part['payload'].get('process') not in machine['payload'].get('processes',[]):reasons.append('Machine does not declare the selected process')
        clamp={'status':'inconclusive'}
        if part['payload'].get('process')=='injection_moulding':
            area=data.get('projected_area');pressure=data.get('cavity_pressure');available=machine['payload'].get('clamp_force_kn')
            if isinstance(area,dict) and isinstance(pressure,dict) and available is not None:
                if area.get('basis')!='all_cavities_and_runners':raise ValueError('Projected-area denominator must include all cavities and runners')
                units={'mm2':1e-6,'mm^2':1e-6,'cm2':1e-4,'cm^2':1e-4,'m2':1.,'m^2':1.}
                if area.get('unit') not in units:raise ValueError('Unsupported projected area unit')
                a=number(area.get('value'),'projected area',positive=True)*units[area['unit']]
                p=convert(number(pressure.get('value'),'cavity pressure',positive=True),pressure.get('unit'),'Pa')
                margin=number(data.get('margin'),'engineering margin',minimum=1)
                required=a*p*margin/1000
                clamp={'status':'pass' if required<=available else 'fail','required_kn':required,'available_kn':available,
                       'area_m2':a,'cavity_pressure_pa':p,'margin':margin}
                if clamp['status']=='fail':reasons.append('Required clamp force exceeds declared machine capability')
        result={'revision':REVISION,'status':'incompatible' if reasons else ('screen_pass' if clamp['status']=='pass' else 'insufficient_information'),
                'part_id':part['id'],'tool_id':tool['id'],'machine_id':machine['id'],'clamp_screen':clamp,'reasons':reasons,
                'unassessed':['Mould dimensions, weight, opening and ejection','Injection-unit shot range, pressure/rate and residence time','Material preparation, cooling, installed options and actual equipment condition'],
                'qualification':'NOT_QUALIFIED','input_snapshot':deepcopy(data)}
        return result,[part['id'],tool['id'],machine['id']]

    def evaluate_quote(self, data):
        offer=self.ref(data.get('offer_id'),'offer_revision');p=offer['payload']
        cost=self.ref(p['cost_snapshot_id'],'cost_snapshot');c=cost['payload'];quantity=p['quantity']
        started=quantity/c['yield_fraction']
        variable=order_cost=0.
        breakdown=[]
        for line in c['lines']:
            count=started if line['basis']=='per_started_part' else quantity if line['basis']=='per_good_part' else 1
            amount=count*line['value'];breakdown.append(dict(line,applied_quantity=count,total=amount))
            if line['basis']=='per_order':order_cost+=amount
            else:variable+=amount
        capital=setup=amortized=0.;amortization_quantity=None
        parents=[offer['id'],cost['id']]
        if p.get('tooling_option_id'):
            tool=self.ref(p['tooling_option_id'],'tooling_option');t=tool['payload'];parents.append(tool['id'])
            capital=t['capital_cost'];setup=t['setup_cost_per_order'];amortization_quantity=t['amortization_good_parts']
            amortized=capital/amortization_quantity*quantity
        revenue=p['unit_price']*quantity
        allocated=variable+order_cost+setup+amortized
        contribution=revenue-(variable+order_cost+setup)
        result={'revision':REVISION,'offer_id':offer['id'],'sku_id':p['sku_id'],'currency':p['currency'],'good_quantity':quantity,
                'expected_started_quantity':started,'yield_fraction':c['yield_fraction'],'breakdown':breakdown,
                'variable_cost':variable,'order_cost':order_cost,'setup_cost':setup,'allocated_tooling_cost':amortized,
                'amortization_good_parts':amortization_quantity,'allocated_total_cost':allocated,'allocated_unit_cost':allocated/quantity,
                'revenue':revenue,'contribution_before_tooling_amortization':contribution,'allocated_profit':revenue-allocated,
                'scenario_cash_outlay_including_new_tool':variable+order_cost+setup+capital,
                'status':'nonnegative_allocated_margin' if revenue>=allocated else 'negative_allocated_margin',
                'assumptions':'Declared yield/cost/volume/tool-amortization scenario; no demand forecast, tax, funding or financing eligibility determination.'}
        return result,parents

    def evaluate_process_window(self, data):
        window=self.ref(data.get('window_id'),'process_window');p=window['payload']
        evaluations=self.refs(data.get('evaluation_ids',[]),'evaluation_ids','qualification_evaluation')
        evidence=set();ignored=[]
        for evaluation in evaluations:
            q=evaluation['payload']
            if (q['status']!='pass' or q['evidence_nature']!='physical' or q['scope']!=p['scope'] or
                    q['qualification_plan_id']!=p['qualification_plan_id']):
                ignored.append(evaluation['id']);continue
            for criterion in q['criteria']:
                evidence.update(row['evidence_id'] for row in criterion['measurements'] if row['status']=='pass')
        cycles={}
        for key in evidence:
            record=self.ref(key)
            if record['kind']=='inspection':
                cycle=self.ref(record['payload']['cycle_id'],'cycle');cycles[cycle['id']]=cycle
        coverage={}
        for parameter,bound in p['parameters'].items():
            seen=[]
            for cycle in cycles.values():
                quantity=cycle['payload'].get('actuals',{}).get(parameter)
                if not isinstance(quantity,dict):continue
                try:value=convert(quantity['value'],quantity['unit'],bound['unit'])
                except (ValueError,KeyError):continue
                seen.append(value)
            tolerance=bound.get('tolerance',0)
            coverage[parameter]={'unit':bound['unit'],'observed_values':seen,
                                 'min_covered':any(abs(v-bound['min'])<=tolerance for v in seen),
                                 'max_covered':any(abs(v-bound['max'])<=tolerance for v in seen)}
        status='pass' if coverage and all(c['min_covered'] and c['max_covered'] for c in coverage.values()) else 'inconclusive'
        return {'revision':REVISION,'window_id':window['id'],'qualification_plan_id':p['qualification_plan_id'],'scope':p['scope'],'status':status,
                'coverage':coverage,'ignored_evaluations':ignored,'boundary_policy':'each_axis_extreme',
                'limitations':['Axis-extreme evidence is the declared policy; untested interactions and service domains remain outside scope.'],
                'evidence_nature':'physical' if cycles else 'unestablished','regulatory_certification':False},[window['id'],*[r['id'] for r in evaluations]]

    def evaluate_funding(self, data):
        assessments=self.refs(data.get('assessment_ids',[]),'assessment_ids','funding_assessment')
        currencies={r['payload']['currency'] for r in assessments}
        if len(currencies)!=1:raise ValueError('Funding comparisons require one currency or an explicit external conversion')
        costs={};criteria=[];documented_approved=documented_paid=0.
        for record in assessments:
            p=record['payload']
            criteria.extend({'assessment_id':record['id'],**criterion} for criterion in p['criteria'])
            documented_approved+=p.get('approved_support',0)
            documented_paid+=p.get('paid_support',0)
            for a in p['allocations']:
                item=costs.setdefault(a['cost_key'],{'eligible_cost':a['eligible_cost'],'requested_support':0.,'other_support':0.,'basis_conflict':False,'assessment_ids':[]})
                item['basis_conflict'] |= item['eligible_cost']!=a['eligible_cost']
                item['requested_support']+=a['requested_support']
                # Other support is a declared total already committed to this cost,
                # not another request being summed; retain the conservative maximum.
                item['other_support']=max(item['other_support'],a.get('other_support',0))
                item['assessment_ids'].append(record['id'])
        for item in costs.values():
            item['combined_support']=item['requested_support']+item['other_support']
            item['overallocated']=item['combined_support']>item['eligible_cost']
        failed=any(c['result'] is False for c in criteria)
        unknown=any(c['result'] is None for c in criteria)
        conflicts=any(c['basis_conflict'] or c['overallocated'] for c in costs.values())
        status='blocked' if failed or conflicts else 'insufficient_information' if unknown else 'criteria_indicated'
        return {'revision':REVISION,'status':status,'currency':next(iter(currencies)),
                'criteria':criteria,'cost_allocations':costs,'documented_approved_support':documented_approved,
                'documented_paid_support':documented_paid,'cash_availability_verified':False,
                'eligibility_verified':False,'application_submitted':False,
                'policy':'Source-linked declared applicant/site/call criteria and allocation screen; no legal eligibility, approval or payment authenticity determination.'},[r['id'] for r in assessments]

    def operate(self, operation, data):
        data=deepcopy(obj(data,'operation data'));canonical(data)
        if operation=='evaluate_qualification':result,parents=self.evaluate_qualification(data);kind='qualification_evaluation'
        elif operation=='assess_manufacturability':result,parents=self.assess_manufacturability(data);kind='manufacturability_assessment'
        elif operation=='evaluate_quote':result,parents=self.evaluate_quote(data);kind='quote_assessment'
        elif operation=='evaluate_process_window':result,parents=self.evaluate_process_window(data);kind='process_window_assessment'
        elif operation=='evaluate_funding':result,parents=self.evaluate_funding(data);kind='funding_evaluation'
        elif operation=='export_transfer_package':
            root=self.ref(data.get('root_id'),{'assembly','qualification_plan','release_decision','sku_configuration','process_window','confirmation_plan'})
            package=self.ledger.package(root['id'])
            result={'revision':REVISION,'root_id':root['id'],'package':package,'status':'released_scope_recorded' if root['kind']=='release_decision' and root['payload']['decision']=='accepted' else 'draft',
                    'binary_artifacts_included':False,'artifact_ids':[r['id'] for r in package['records'] if r['kind']=='evidence_artifact'],
                    'regulatory_certification':False}
            parents=[root['id']];kind='transfer_package'
        else:raise ValueError('Unsupported lifecycle operation')
        record=self.ledger.append(kind,result,list(dict.fromkeys(parents)))
        return {'result':result,'record':record}

    def state(self):
        return {kind:self.ledger.list(kind) for kind in sorted(KINDS)}
