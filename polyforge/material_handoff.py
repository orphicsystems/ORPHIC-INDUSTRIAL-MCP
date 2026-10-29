"""Exact-scope evidence hand-off from material development to operations.

This module reads existing qualification, release and process-window evidence.
It never qualifies chemistry, authenticates measurements, releases a substitute,
changes a recipe or treats network capacity as material compatibility.
"""
from copy import deepcopy

from .ledger import canonical,digest
from .lifecycle import CORE_SCOPE,SCOPE_KINDS,convert
from .materials import require_use,derived_nature

KINDS=frozenset()
OPERATIONS=frozenset({'build_material_handoff','assess_material_substitution'})
REVISION='polyforge.material_handoff/0.1'
SOURCES={'source','evidence_artifact','claim'}
BUILD_FIELDS={'name','definition_id','scope','application_profile_id','interface_ids','source_ids',
    'qualification_plan_id','evaluation_id','release_id','window_id','window_assessment_id','purpose'}
OPTIONAL_REFS={'qualification_plan_id':'qualification_plan','evaluation_id':'qualification_evaluation',
    'release_id':'release_decision','window_id':'process_window','window_assessment_id':'process_window_assessment'}


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,limit=1000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(name+' requires bounded nonempty text')
    return value


def ids(value,name,nonempty=False,limit=64):
    if not isinstance(value,list) or len(value)>limit or nonempty and not value or any(not isinstance(v,str) or not v for v in value) or len(value)!=len(set(value)):
        raise ValueError(name+' requires bounded distinct record IDs')
    return value


class MaterialHandoff:
    def __init__(self,service):
        self.service=service;self.ledger=service.ledger;self.lifecycle=service.lifecycle

    def ref(self,key,kind=None):
        record=self.ledger.get(text(key,'record ID'))
        if kind and record['kind'] not in ({kind} if isinstance(kind,str) else kind):raise ValueError('Wrong material hand-off reference kind')
        return record

    def retain(self,kind,result,parents,purpose):
        parents=list(dict.fromkeys(parents));require_use(self.ledger,parents,purpose)
        payload=dict(result,revision=REVISION,purpose=purpose,nature=derived_nature(self.ledger,parents,default='reported'),
            qualification='REFERENCE_TO_EXISTING_SCOPED_EVIDENCE',physical_authenticity_established=False,
            substitution_authorized=False,production_authorized=False,machine_write_enabled=False,
            procurement_authorized=False,regulatory_certification=False)
        record=self.ledger.append(kind,payload,parents)
        return {'record':record,'result':record['payload']}

    def _replay_evaluation(self,record):
        """Re-evaluate the actual retained input parents rather than trust a pass flag."""
        if len(record['parents'])>4098:raise ValueError('Qualification replay exceeds the 4096-measurement hand-off budget')
        payload=record['payload'];parent_records=[self.ref(key) for key in record['parents']]
        request={'qualification_plan_id':payload.get('qualification_plan_id'),
            'inspection_ids':[r['id'] for r in parent_records if r['kind']=='inspection'],
            'observation_ids':[r['id'] for r in parent_records if r['kind']=='observation']}
        if payload.get('confirmation_plan_id'):request['confirmation_plan_id']=payload['confirmation_plan_id']
        replay,_=self.lifecycle.evaluate_qualification(request)
        return replay,replay=={k:v for k,v in payload.items() if k!='permitted_uses'},request['inspection_ids']+request['observation_ids']

    def _replay_window(self,record):
        if len(record['parents'])>257:raise ValueError('Process-window replay exceeds the 256-evaluation hand-off budget')
        parent_records=[self.ref(key) for key in record['parents']]
        evaluations=[r for r in parent_records if r['kind']=='qualification_evaluation']
        trustworthy=True
        for evaluation in evaluations:
            _,matches,_=self._replay_evaluation(evaluation);trustworthy=trustworthy and matches
        replay,_=self.lifecycle.evaluate_process_window({'window_id':record['payload'].get('window_id'),
            'evaluation_ids':[r['id'] for r in evaluations]})
        return replay,trustworthy and replay=={k:v for k,v in record['payload'].items() if k!='permitted_uses'}

    def _covers(self,criteria,requirement):
        """A scoped test criterion must be no weaker than the target requirement."""
        for criterion in criteria:
            if any(criterion.get(k)!=requirement.get(k) for k in ('property','method_revision','conditions')):continue
            try:
                unit=requirement['unit']
                if 'min' in requirement and ('min' not in criterion or convert(criterion['min'],criterion['unit'],unit)<requirement['min']):continue
                if 'max' in requirement and ('max' not in criterion or convert(criterion['max'],criterion['unit'],unit)>requirement['max']):continue
            except (ValueError,TypeError,KeyError):continue
            return True
        return False

    def _history(self,evidence_ids):
        histories=[]
        for key in evidence_ids:
            record=self.ref(key,{'inspection','observation'})
            measurement={k:deepcopy(record['payload'].get(k)) for k in ('property','value','unit','uncertainty','qualifier','method_revision','conditions')}
            try:
                if record['kind']=='inspection':
                    cycle=self.ref(record['payload'].get('cycle_id'),'cycle')
                    order=self.ref(cycle['payload'].get('work_order_id'),'work_order')
                    recipe=self.ref(order['payload'].get('recipe_id'),'recipe')
                    history={'measurement_id':key,'cycle_id':cycle['id'],'work_order_id':order['id'],'lot_id':order['payload'].get('lot_id'),
                        'cycle_status':cycle['payload'].get('status'),'nature':cycle['payload'].get('nature'),'capture_channel':cycle['payload'].get('capture_channel'),
                        'actuals':deepcopy(cycle['payload'].get('actuals',{})),'prescribed':deepcopy(recipe['payload'].get('parameters',{})),'measurement':measurement}
                else:
                    specimen=self.ref(record['payload'].get('specimen_id'),'specimen');execution=self.ref(specimen['payload'].get('execution_id'),'execution')
                    order=self.ref(execution['payload']['work_order_id'],'work_order') if execution['payload'].get('work_order_id') else None
                    history={'measurement_id':key,'specimen_id':specimen['id'],'execution_id':execution['id'],'lot_id':specimen['payload'].get('lot_id'),
                        'work_order_id':order['id'] if order else None,'nature':record['payload'].get('nature'),'actuals':None,
                        'prescribed':deepcopy(self.ref(order['payload']['recipe_id'],'recipe')['payload'].get('parameters',{})) if order else None,'measurement':measurement}
            except (ValueError,KeyError,TypeError) as exc:
                history={'measurement_id':key,'status':'unresolved','reason':str(exc),'actuals':None,'prescribed':None,'measurement':measurement}
            histories.append(history)
        return histories

    def _evaluate(self,data):
        if set(data)-BUILD_FIELDS:raise ValueError('Unsupported material hand-off fields')
        text(data.get('name'),'Hand-off name');purpose=data.get('purpose','research')
        definition=self.ref(data.get('definition_id'),'material_definition');d=definition['payload']
        material=self.ref(d.get('material_id'),'material')
        application=self.ref(data.get('application_profile_id'),'application_profile')
        interface_ids=ids(data.get('interface_ids'),'interface_ids',limit=32)
        interfaces=[self.ref(key,'interface_revision') for key in interface_ids]
        sources=[self.ref(key,SOURCES) for key in ids(data.get('source_ids'),'source_ids',True)]
        scope=self.lifecycle.scope(data.get('scope'),complete=False)
        if set(scope)-set(SCOPE_KINDS):raise ValueError('Hand-off scope accepts only lifecycle assembly/part/grade/machine/tool/recipe/build/SKU IDs')
        if all(scope.get(key) for key in CORE_SCOPE):scope=self.lifecycle.scope(scope,complete=True)
        records={key:self.ref(data[key],kind) for key,kind in OPTIONAL_REFS.items() if data.get(key) is not None}
        parents=[definition['id'],material['id'],application['id'],*[r['id'] for r in interfaces],*[r['id'] for r in sources],
            *[scope[key] for key in SCOPE_KINDS if key in scope],*[r['id'] for r in records.values()]]
        grade=self.ref(d['grade_id'],'grade') if d.get('grade_id') else None
        formulation=self.ref(d['formulation_id'],'formulation_revision') if d.get('formulation_id') else None
        if grade:parents.append(grade['id'])
        if formulation:parents.append(formulation['id'])
        parents=list(dict.fromkeys(parents));require_use(self.ledger,parents,purpose)
        checks=[]
        def check(code,passed,detail):checks.append({'code':code,'passed':bool(passed),'detail':detail})
        check('complete_manufacturing_scope',all(scope.get(key) for key in CORE_SCOPE),'Bind the exact assembly, part, grade, machine, tool and recipe.')
        check('exact_definition_grade',grade is not None and grade['id']==scope.get('grade_id') and grade['payload'].get('material_id')==material['id'],
            'The supplied material definition must bind the exact scope grade and material.')
        check('supplier_grade_revision',grade is not None and all(isinstance(grade['payload'].get(key),str) and grade['payload'][key].strip() for key in ('name','supplier','specification_revision')),
            'A commercial grade identity needs supplier and specification revision, not only a family name.')
        if grade:
            check('physical_grade_context',grade['payload'].get('nature')=='physical' and material['payload'].get('nature')=='physical',
                'Grade/material origins must be consistently declared physical for a qualified hand-off.')
        else:check('physical_grade_context',False,'No exact grade is bound; chemistry hypotheses stay development-only.')
        check('interface_assembly_scope',all(r['payload'].get('assembly_id')==scope.get('assembly_id') for r in interfaces),
            'Every selected interface revision must belong to the exact assembly.')
        if scope.get('build_configuration_id'):
            build=self.ref(scope['build_configuration_id'],'build_configuration')
            check('build_interfaces',set(build['payload'].get('interface_ids',[]))==set(interface_ids),
                'The selected build must retain precisely the interface revisions under review.')
        plan=records.get('qualification_plan_id');evaluation=records.get('evaluation_id');release=records.get('release_id')
        window=records.get('window_id');assessment=records.get('window_assessment_id')
        check('qualification_plan_bound',plan is not None,'A retained qualification plan is required for a qualified hand-off.')
        if plan:
            p=plan['payload']
            check('qualification_scope',p.get('scope')==scope,'Qualification and hand-off manufacturing scope must match exactly.')
            check('plan_definition_binding',p.get('definition_id')==definition['id'],'The qualification plan must explicitly identify this material definition revision.')
            check('plan_application_binding',p.get('application_profile_id')==application['id'],'The qualification plan must explicitly identify the target application revision.')
            check('plan_interface_binding',isinstance(p.get('interface_ids'),list) and len(p['interface_ids'])==len(interface_ids) and set(p['interface_ids'])==set(interface_ids),
                'The qualification plan must explicitly bind all target interface revisions, including an explicit empty list where appropriate.')
            required=[('application',application['id'],r) for r in application['payload'].get('requirements',[])]
            required.extend(('interface',i['id'],r) for i in interfaces for r in i['payload'].get('requirements',[]))
            coverage=[{'target_kind':kind,'target_id':key,'requirement':deepcopy(requirement),'covered':self._covers(p.get('criteria',[]),requirement)} for kind,key,requirement in required]
            check('application_interface_requirements',bool(required) and all(r['covered'] for r in coverage),'Plan criteria must cover every target requirement with matching method/conditions and no weaker normalized limits.')
            check('measurement_capability',bool(p.get('measurement_evidence_ids')),'Measurement capability evidence must be retained.')
        else:coverage=[]
        evidence_ids=[];physical_pass=False;replayed_evaluation=None
        if evaluation:
            try:replayed_evaluation,matches,evidence_ids=self._replay_evaluation(evaluation)
            except (ValueError,KeyError,TypeError):matches=False
            check('evaluation_reproducible',matches,'Recomputed qualification must match the retained result and actual input parents.')
            physical_pass=bool(matches and replayed_evaluation['status']=='pass' and replayed_evaluation['evidence_nature']=='physical')
            check('physical_qualification',physical_pass and evaluation['payload'].get('scope')==scope and plan is not None and evaluation['payload'].get('qualification_plan_id')==plan['id'],
                'A passing physical evaluation must belong to this exact plan and scope.')
        else:
            check('physical_qualification',False,'A reported property, simulation or source claim is not a physical qualification evaluation.')
        window_pass=False
        if window and assessment:
            try:replayed_window,matches=self._replay_window(assessment)
            except (ValueError,KeyError,TypeError):matches=False;replayed_window=None
            window_pass=bool(matches and replayed_window['status']=='pass' and replayed_window['evidence_nature']=='physical')
            check('process_window_evidence',window_pass and assessment['payload'].get('window_id')==window['id'] and plan is not None and
                window['payload'].get('qualification_plan_id')==plan['id'] and window['payload'].get('scope')==scope and assessment['payload'].get('scope')==scope,
                'The exact process window needs reproducible, physical axis-boundary coverage from the same qualification plan.')
        else:check('process_window_evidence',False,'A nominal point or proposed process window is not physical boundary coverage.')
        released=bool(release and evaluation and window and assessment and {evaluation['id'],window['id'],assessment['id']}<=set(release['parents']) and release['payload'].get('decision')=='accepted' and
            release['payload'].get('status')=='accepted_scope_recorded' and release['payload'].get('scope')==scope and
            release['payload'].get('evaluation_id')==evaluation['id'] and release['payload'].get('process_window_id')==window['id'] and
            release['payload'].get('window_assessment_id')==assessment['id'] and all(isinstance(release['payload'].get(k),str) and release['payload'][k].strip() for k in ('actor','responsibility','reason')))
        check('responsible_scoped_release',released,'An explicit responsible release must cite this exact evaluation, process window and boundary assessment.')
        nature=derived_nature(self.ledger,parents,default='reported')
        check('no_synthetic_ancestry',nature!='synthetic','Synthetic ancestry remains synthetic and cannot support an operationally qualified scope.')
        ready=all(c['passed'] for c in checks)
        qualification_checks=[c for c in checks if c['code'] not in {'process_window_evidence','responsible_scoped_release'}]
        scoped_physical=physical_pass and all(c['passed'] for c in qualification_checks)
        scoped_window=window_pass and scoped_physical and next(c['passed'] for c in checks if c['code']=='process_window_evidence')
        status='ready_for_operational_review' if ready else 'development_only' if nature=='synthetic' or not grade else 'blocked'
        process=self.ref(scope['part_id'],'part')['payload'].get('process') if scope.get('part_id') else None
        result={'schema':'polyforge.material_handoff/0.1','name':data['name'],'status':status,'ready_for_operational_review':ready,
            'definition_id':definition['id'],'definition_hash':definition['hash'],'material_id':material['id'],'grade_id':grade['id'] if grade else None,
            'formulation_id':formulation['id'] if formulation else None,'formulation_disclosure':'retained_revision' if formulation else 'not_supplied',
            'grade_specification_revision':grade['payload'].get('specification_revision') if grade else None,
            'scope':scope,'process':process,'application_profile_id':application['id'],'interface_ids':interface_ids,
            **{key:r['id'] for key,r in records.items()},'source_ids':[r['id'] for r in sources],
            'checks':checks,'blocked_reasons':[c for c in checks if not c['passed']],
            'requirement_coverage':coverage,'measurement_evidence_ids':evidence_ids,'process_histories':self._history(evidence_ids),'evidence_nature':'physical' if scoped_physical else nature,
            'physical_qualification_recorded':scoped_physical,'process_window_boundary_coverage_recorded':scoped_window,'responsible_release_recorded':released,
            'process_window':deepcopy(window['payload'].get('parameters')) if window else None,
            'application_conditions':{'exposure':deepcopy(application['payload'].get('exposure')),'operating_conditions':deepcopy(application['payload'].get('operating_conditions'))},
            'input_digest':digest(data),'limitations':['This report references retained assertions and existing scoped dispositions; it does not authenticate physical observations or grant a new release.',
                'Unknown formulation disclosure stays unknown; an exact supplier grade revision is not a recovered additive recipe.',
                'Axis-extreme process evidence does not establish untested interactions, another geometry/interface, grade, process or exposure domain.',
                'Availability, inventory, logistics and procurement remain separate operational inputs.']}
        return result,parents,purpose

    def build(self,data):
        result,parents,purpose=self._evaluate(data)
        return self.retain('material_handoff',result,parents,purpose)

    def substitute(self,data):
        if set(data)-{'preferred_handoff_id','alternative_handoff_id','change_assessment_id','supply_evaluation_id','purpose'}:raise ValueError('Unsupported material substitution fields')
        purpose=data.get('purpose','research')
        preferred=self.ref(data.get('preferred_handoff_id'),'material_handoff');alternative=self.ref(data.get('alternative_handoff_id'),'material_handoff')
        change=self.ref(data.get('change_assessment_id'),'change_assessment')
        supply=self.ref(data['supply_evaluation_id'],'supply_evaluation') if data.get('supply_evaluation_id') else None
        parents=list(dict.fromkeys([preferred['id'],alternative['id'],change['id'],*([supply['id']] if supply else [])]));require_use(self.ledger,parents,purpose)
        a=preferred['payload'];b=alternative['payload'];c=change['payload'];checks=[]
        def check(code,passed,detail):checks.append({'code':code,'passed':bool(passed),'detail':detail})
        for label,record in (('preferred',preferred),('alternative',alternative)):
            original={key:deepcopy(record['payload'][key]) for key in BUILD_FIELDS if key in record['payload']}
            original['purpose']=purpose
            try:
                replay,_,_=self._evaluate(original)
                matches=all(replay.get(key)==record['payload'].get(key) for key in ('definition_hash','scope','checks','ready_for_operational_review','process_histories'))
            except (ValueError,KeyError,TypeError):matches=False
            check(label+'_handoff_reproducible',matches,'Technical review readiness is recomputed from the original bound evidence; a copied ready flag is insufficient.')
        check('distinct_candidate_grade',a.get('grade_id') is not None and b.get('grade_id') is not None and a['grade_id']!=b['grade_id'],'An alternative must be a distinct, exact grade.')
        check('preferred_scoped_evidence',a.get('ready_for_operational_review') is True,'The preferred material must have a completed exact-scope hand-off.')
        check('alternative_scoped_evidence',b.get('ready_for_operational_review') is True,'The alternative needs its own physical qualification, window and responsible release; preferred evidence is not transferred.')
        check('exact_application_revision',a.get('application_profile_id')==b.get('application_profile_id'),'Both configurations must cover the same application revision.')
        check('same_process_route',a.get('process') is not None and a.get('process')==b.get('process'),'A different manufacturing route requires a separately selected engineering decision.')
        pairs=[(a.get('grade_id'),b.get('grade_id')),(a.get('definition_id'),b.get('definition_id')),
            (a.get('scope',{}).get('part_id'),b.get('scope',{}).get('part_id')),(a.get('scope',{}).get('assembly_id'),b.get('scope',{}).get('assembly_id'))]
        check('explicit_change_direction',any(before and after and c.get('from_revision_id')==before and c.get('to_revision_id')==after for before,after in pairs),
            'The change assessment must explicitly run from the preferred to the corresponding alternative grade/definition/part/assembly revision.')
        interfaces_a=[self.ref(key,'interface_revision') for key in a.get('interface_ids',[])];interfaces_b=[self.ref(key,'interface_revision') for key in b.get('interface_ids',[])]
        def signatures(records):return sorted(canonical({'interface_type':r['payload'].get('interface_type'),'requirements':r['payload'].get('requirements')}) for r in records)
        check('interface_requirement_match',signatures(interfaces_a)==signatures(interfaces_b),'Alternative interfaces require the same explicit type/method/condition/limit contracts, not merely a similar name.')
        affected=set(c.get('affected_ids',[]));changed_context=[]
        for key in ('assembly_id','part_id','tool_id','recipe_id','machine_id','build_configuration_id','sku_id'):
            before=a.get('scope',{}).get(key);after=b.get('scope',{}).get(key)
            if before!=after:changed_context.extend(v for v in (before,after) if v)
        if set(a.get('interface_ids',[]))!=set(b.get('interface_ids',[])):changed_context.extend(a.get('interface_ids',[])+b.get('interface_ids',[]))
        check('change_context_recorded',set(changed_context)<=affected,'The retained impact assessment must identify every changed part/assembly/tool/recipe/machine/build/SKU/interface revision.')
        supply_state={'status':'not_supplied','availability_established':False,'delivery_commitment_established':False}
        if supply:
            p=supply['payload'];matching=p.get('grade_id')==b.get('grade_id') and p.get('material_id')==b.get('material_id')
            check('supply_exact_alternative',matching,'Supply capacity evidence must name the exact alternative grade/material, not only a commodity family.')
            supply_state={'status':p.get('status','unknown'),'snapshot_as_of':p.get('snapshot_as_of'),'required_rate':deepcopy(p.get('required_rate')),
                'shortfall_rate':p.get('shortfall_rate'),'identity_matches':matching,'availability_established':False,'delivery_commitment_established':False,
                'interpretation':'A frozen static capacity scenario is not current stock, supplier commitment, transit time or material qualification.'}
        nature=derived_nature(self.ledger,parents,default='reported');check('no_synthetic_ancestry',nature!='synthetic','A synthetic demonstration cannot establish operational substitution evidence.')
        ready=all(row['passed'] for row in checks)
        result={'schema':'polyforge.material_substitution_assessment/0.1','status':'ready_for_operational_review' if ready else 'development_only' if nature=='synthetic' else 'blocked',
            'ready_for_operational_review':ready,'preferred_handoff_id':preferred['id'],'alternative_handoff_id':alternative['id'],
            'preferred_grade_id':a.get('grade_id'),'alternative_grade_id':b.get('grade_id'),'change_assessment_id':change['id'],
            'supply_evaluation_id':supply['id'] if supply else None,'supply':supply_state,'checks':checks,'blocked_reasons':[row for row in checks if not row['passed']],
            'changed_context_ids':list(dict.fromkeys(changed_context)),'input_digest':digest(data),
            'limitations':['Readiness means an operations/engineering reviewer can inspect independently scoped evidence; it is not an interchangeability claim or substitution authorization.',
                'Equal listed interface requirements do not prove identical geometry, adhesion, RF/optical behavior or every environmental failure mode.',
                'Supply status remains separate from technical evidence; unknown capacity is not invented, and a shortfall remains a shortfall.']}
        return self.retain('material_substitution_assessment',result,parents,purpose)

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Material hand-off input'));canonical(data)
        if operation=='build_material_handoff':return self.build(data)
        if operation=='assess_material_substitution':return self.substitute(data)
        raise ValueError('Unsupported material hand-off operation')

    def state(self):
        records=self.ledger.list()
        return {'schema':'polyforge.material_handoff_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in ('material_handoff','material_substitution_assessment')},
            'substitution_authorized':False,'production_authorized':False}
