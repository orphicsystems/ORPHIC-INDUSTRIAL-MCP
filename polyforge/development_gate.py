"""Prospective model evidence and budgeted toll-development review gates.

Conditional model confidence is not material qualification. All commitments,
external orders, equipment actions and production releases remain separate.
"""
from copy import deepcopy
from datetime import date,datetime,timezone
import math

from .discovery_models import predict_gp
from .ledger import canonical,digest
from .discovery import _convert
from .materials import derived_nature,require_use

KINDS=frozenset({'machine_capability_profile','model_confirmation_plan','model_applicability_review',
                 'procurement_gate_policy','procurement_gate_review'})
OPERATIONS=frozenset({'assess_candidate_machine_fit','validate_development_model','assess_procurement_gate','review_procurement_gate'})
REVISION='polyforge.development_gate/0.1'
SOURCES={'source','evidence_artifact','claim'}
PROCESSES={'injection_moulding','extrusion_blow_moulding'}
UNITS={'clamp_force':'kN','shot_volume':'cm3','melt_temperature':'K','parison_mass':'g','blow_pressure':'MPa'}
LIMITS={'injection_moulding':{'clamp_force','shot_volume','melt_temperature'},
        'extrusion_blow_moulding':{'clamp_force','parison_mass','melt_temperature','blow_pressure'}}
FLAGS={'procurement_authorized':False,'purchase_order_sent':False,'production_authorized':False,
       'physical_execution_authorized':False,'machine_write_enabled':False,'physical_authenticity_established':False}


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,cap=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>cap:raise ValueError(name+' requires bounded text')
    return value


def number(value,name,minimum=None,maximum=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' must be finite numeric')
    if minimum is not None and value<minimum or maximum is not None and value>maximum:raise ValueError(name+' exceeds its bounded domain')
    return float(value)


def ids(value,name,required=False,maximum=256):
    if not isinstance(value,list) or len(value)>maximum or required and not value or any(not isinstance(v,str) or not v for v in value) or len(set(value))!=len(value):raise ValueError(name+' needs bounded distinct IDs')
    return value


def known(value):
    if value is None:return False
    if isinstance(value,str):return value.strip().lower() not in {'','unknown','unreported','unconfigured','n/a','na'}
    if isinstance(value,dict):return bool(value) and all(known(v) for v in value.values())
    if isinstance(value,list):return bool(value) and all(known(v) for v in value)
    return True


def stamp(value):
    try:
        d=datetime.fromisoformat(value.replace('Z','+00:00'))
        if d.utcoffset() is None:raise ValueError('Timezone missing')
        return d.astimezone(timezone.utc)
    except (ValueError,AttributeError) as exc:raise ValueError('as_of needs an ISO timestamp with timezone') from exc


def wilson_lower(successes,total,z=1.959963984540054):
    if not total:return None
    p=successes/total;z2=z*z
    return max(0.,(p+z2/(2*total)-z*math.sqrt(p*(1-p)/total+z2/(4*total*total)))/(1+z2/total))


class DevelopmentGate:
    def __init__(self,service):self.service=service;self.ledger=service.ledger

    def ref(self,key,kinds=None):
        record=self.ledger.get(text(key,'Record ID'))
        if kinds and record['kind'] not in ({kinds} if isinstance(kinds,str) else kinds):raise ValueError('Development gate reference has wrong kind')
        return record

    def sources(self,value):
        for key in ids(value,'source_ids',True,64):self.ref(key,SOURCES)
        return value[:]

    def rights(self,parents,purpose='research'):
        if purpose!='research':raise ValueError('Development review currently supports the research purpose')
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)

    def retain(self,kind,payload,parents,purpose='research'):
        parents=list(dict.fromkeys(parents));self.rights(parents,purpose)
        record=self.ledger.append(kind,dict(payload,revision=REVISION,purpose=purpose,
            nature=derived_nature(self.ledger,parents,default='reported'),qualification='NOT_QUALIFIED',**FLAGS),parents)
        return {'record':record,'result':record['payload']}

    def _hashes(self,parents):return {key:self.ref(key)['hash'] for key in dict.fromkeys(parents)}

    def _model(self,key):
        model=self.ref(key,'material_model');data=model['payload']
        if data.get('model_type')!='independent_multivariate_ard_gaussian_processes':raise ValueError('Unsupported development confidence model')
        return model,self.ref(data['dataset_id'],'material_dataset')

    def _inspected_groups(self,grouping_unit):
        """A group is not fresh after its outcomes or frozen plan are retained.

        This checks record identity, not the authenticity of independence. A
        repeated evaluation uses its original plan instead of claiming a new
        prospective cohort from already inspectable evidence.
        """
        records=self.ledger.list();by_id={r['id']:r for r in records};used=set()
        for record in records:
            p=record['payload']
            if record['kind'] in {'model_confirmation_plan','material_dataset'} and p.get('grouping_unit')==grouping_unit:
                used.update(row['group_id'] for row in p.get('cases',p.get('rows',[])))
            if record['kind'] not in {'observation','inspection'}:continue
            scope=p.get('scope',{})
            if isinstance(scope,dict) and scope.get('group_id'):used.add(scope['group_id'])
            if grouping_unit=='source' and p.get('source_id'):used.add(p['source_id'])
            specimen=by_id.get(p.get('specimen_id'),{}).get('payload',{})
            if grouping_unit=='execution' and specimen.get('execution_id'):used.add(specimen['execution_id'])
            if grouping_unit=='lot':
                if specimen.get('lot_id'):used.add(specimen['lot_id'])
                cycle=by_id.get(p.get('cycle_id'),{}).get('payload',{})
                order=by_id.get(cycle.get('work_order_id'),{}).get('payload',{})
                if order.get('lot_id'):used.add(order['lot_id'])
        return used

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported development gate record')
        data=deepcopy(obj(data,'Gate record'));canonical(data);purpose=data.get('purpose','research')
        common={'source_ids','purpose'};links=list(ids([] if parents is None else parents,'parents'))
        if kind=='procurement_gate_review':return self.review(data)['record']
        links+=self.sources(data.get('source_ids'));text(data.get('name'),'Name')
        if kind=='machine_capability_profile':
            if set(data)-common-{'name','machine_id','controller_revision','process','limits','notes'}:raise ValueError('Unsupported machine profile fields')
            machine=self.ref(data.get('machine_id'),'machine');links.append(machine['id']);process=data.get('process')
            if process not in PROCESSES or process not in machine['payload']['processes']:raise ValueError('Machine profile must bind a supported exact machine process')
            if data.get('controller_revision')!=machine['payload'].get('controller_revision'):raise ValueError('Profile controller revision differs from the declared machine')
            limits=obj(data.get('limits'),'Machine limits')
            if set(limits)!=LIMITS[process]:raise ValueError('Declare every supported machine limit explicitly, using null for unknown')
            for key,value in limits.items():
                if value is None:continue
                if not isinstance(value,dict) or set(value)!={'min','max','unit'} or value['unit']!=UNITS[key]:raise ValueError('Machine limit needs canonical min/max/unit')
                for field in ('min','max'):
                    if value[field] is not None:number(value[field],key+'.'+field,0)
                if value['min'] is not None and value['max'] is not None and value['min']>value['max']:raise ValueError('Machine limits reversed')
                if key=='melt_temperature' and value['min'] is not None and value['min']<=0:raise ValueError('Melt temperatures require absolute kelvin')
            clamp=limits['clamp_force']
            if clamp is not None and clamp['max'] is not None and machine['payload'].get('clamp_force_kn') is not None and clamp['max']>machine['payload']['clamp_force_kn']:raise ValueError('Profile clamp limit contradicts the exact declared machine')
            data.update(status='source_declared_machine_envelope',binding_status='not_authenticated',machine_hash=machine['hash'])
        elif kind=='model_confirmation_plan':
            if set(data)-common-{'name','model_id','feature_table_id','cases'}:raise ValueError('Unsupported confirmation plan fields')
            model,dataset=self._model(data.get('model_id'));table=self.ref(data.get('feature_table_id'),'material_feature_table')
            self._table(model,table);cases=data.get('cases');seen=set();used=set(model['payload']['training_group_ids']+model['payload']['inspected_holdout_group_ids'])|self._inspected_groups(dataset['payload']['grouping_unit'])
            if not isinstance(cases,list) or not 1<=len(cases)<=128:raise ValueError('Confirmation needs1–128 frozen cases')
            table_ids={r['definition_id'] for r in table['payload']['rows']}
            for case in cases:
                if not isinstance(case,dict) or set(case)!={'definition_id','group_id'}:raise ValueError('Confirmation cases require exact definition/group')
                definition=self.ref(case['definition_id'],'material_definition');group=self.ref(case['group_id'],dataset['payload']['grouping_unit'])
                pair=(definition['id'],group['id'])
                if pair in seen or group['id'] in used:raise ValueError('Confirmation cases duplicate or reuse inspected training/holdout groups')
                if definition['id'] not in table_ids:raise ValueError('Confirmation case lacks frozen features')
                seen.add(pair);links.extend(pair)
            if table_ids!={c['definition_id'] for c in cases}:raise ValueError('Freeze exactly the confirmation definitions in its feature table')
            links += [model['id'],dataset['id'],table['id']]
            data.update(status='frozen_prospective_record_contract',model_hash=model['hash'],feature_table_hash=table['hash'],
                grouping_unit=dataset['payload']['grouping_unit'],fidelity=model['payload']['fidelity'],
                targets={key:deepcopy(value['target']) for key,value in model['payload']['models'].items()})
        elif kind=='model_applicability_review':
            if set(data)-common-{'name','model_id','definition_id','process','conditions','decision','actor','responsibility','rationale','evidence_ids'}:raise ValueError('Unsupported applicability review fields')
            model,_=self._model(data.get('model_id'));definition=self.ref(data.get('definition_id'),'material_definition')
            if data.get('process') not in PROCESSES:raise ValueError('Review process unsupported')
            for key in ('actor','responsibility','rationale'):text(data.get(key),key)
            if data.get('decision') not in {'accepted','unresolved','rejected'}:raise ValueError('Explicit applicability decision required')
            obj(data.get('conditions'),'Application conditions')
            if data['decision']=='accepted':
                required={'formulation_id','process','conditioning','ageing'}
                if not required<=set(data['conditions']) or not known(data['conditions']):raise ValueError('Accepted applicability needs explicit known formulation/process/conditioning/ageing context')
                if data['conditions']['formulation_id']!=definition['payload'].get('formulation_id') or data['conditions']['process']!=data['process']:raise ValueError('Applicability conditions must bind the exact formulation/process')
            for key in ids(data.get('evidence_ids'),'Applicability evidence',True):links.append(self.ref(key)['id'])
            links += [model['id'],definition['id']]
            data.update(model_hash=model['hash'],definition_hash=definition['hash'],status='responsible_applicability_review_recorded',review_authenticity_established=False)
        else:
            allowed={'name','definition_id','process','machine_profile_id','model_id','confirmation_plan_id','application_review_id','verification_batch_id','simulation_policy_id',
                'quantity_kg','currency','max_cost_amount','max_lead_days','min_target_probability','min_validation_groups',
                'min_coverage_lower_bound','max_validation_rmse','required_lab_properties'}
            if set(data)-common-allowed:raise ValueError('Unsupported procurement policy fields')
            definition=self.ref(data.get('definition_id'),'material_definition');profile=self.ref(data.get('machine_profile_id'),'machine_capability_profile');model,_=self._model(data.get('model_id'))
            if data.get('process')!=profile['payload']['process']:raise ValueError('Procurement process differs from machine profile')
            number(data.get('quantity_kg'),'Toll quantity',1e-9,1e6);number(data.get('max_cost_amount'),'Budget cap',0,1e9)
            text(data.get('currency'),'Currency',3)
            if len(data['currency'])!=3 or not data['currency'].isupper():raise ValueError('Explicit three-letter currency required')
            number(data.get('max_lead_days'),'Lead days',0,3650);number(data.get('min_target_probability'),'Conditional probability threshold',0,1)
            if type(data.get('min_validation_groups')) is not int or not 1<=data['min_validation_groups']<=128:raise ValueError('Validation group minimum needs1–128')
            number(data.get('min_coverage_lower_bound'),'Coverage lower threshold',0,1)
            errors=obj(data.get('max_validation_rmse'),'Validation error limits')
            if set(errors)!=set(model['payload']['models']):raise ValueError('An explicit error limit for every modeled property is required')
            for key,item in errors.items():
                if not isinstance(item,dict) or set(item)!={'value','unit'} or item['unit']!=model['payload']['models'][key]['target']['unit']:raise ValueError('Validation error limits need the exact modeled response unit')
                number(item['value'],'Validation RMSE limit',0)
            properties=ids(data.get('required_lab_properties'),'Required minimal lab properties',True,32)
            if not set(properties)<=set(model['payload']['models']):raise ValueError('Minimal lab properties must be modeled targets')
            links += [definition['id'],profile['id'],model['id']]
            for key,expected in (('confirmation_plan_id','model_confirmation_plan'),('application_review_id','model_applicability_review')):
                if data.get(key) is not None:links.append(self.ref(data[key],expected)['id'])
            if data.get('verification_batch_id') is not None:
                batch=self.ref(data['verification_batch_id'],'development_batch');links.append(batch['id'])
                if batch['payload']['definition_id']!=definition['id']:raise ValueError('Verification batch must bind the exact candidate definition')
            if data.get('simulation_policy_id') is not None:
                simulation=self.ref(data['simulation_policy_id'],'mix_screen_policy');links.append(simulation['id'])
                simulation_fit=self.ref(simulation['payload']['machine_fit_id'],'candidate_machine_fit')
                if simulation['payload']['definition_id']!=definition['id'] or simulation_fit['payload']['profile_id']!=profile['id']:raise ValueError('Simulation policy must bind the same exact candidate and machine profile')
            data['simulation_requirement']='required' if data.get('simulation_policy_id') else 'not_configured_in_this_review'
            data.update(status='frozen_toll_development_policy',model_hash=model['hash'],definition_hash=definition['hash'],stage='toll_compounding')
        self.rights(links,purpose);data['bound_record_hashes']=self._hashes(links)
        return self.retain(kind,data,links,purpose)['record']

    def _table(self,model,table):
        if table['payload']['schema_id']!=model['payload']['feature_schema_id'] or table['payload']['schema_digest']!=model['payload']['feature_schema_digest']:raise ValueError('Features require the exact fitted schema revision')

    def _sealed(self,record,purpose):
        self.rights([record['id']],purpose)
        for key,value in record['payload'].get('bound_record_hashes',{}).items():
            if self.ref(key)['hash']!=value:raise ValueError('Frozen development evidence changed')

    def machine_fit(self,data,retain_result=True):
        if set(data)-{'profile_id','definition_id','requirements','source_ids','purpose'}:raise ValueError('Unsupported machine-fit fields')
        purpose=data.get('purpose','research');profile=self.ref(data.get('profile_id'),'machine_capability_profile');definition=self.ref(data.get('definition_id'),'material_definition');p=profile['payload']
        self._sealed(profile,purpose);parents=[profile['id'],definition['id'],*self.sources(data.get('source_ids'))];self.rights(parents,purpose)
        req=deepcopy(obj(data.get('requirements'),'Candidate process requirements'));process=p['process'];checks=[]
        pressure='cavity_pressure' if process=='injection_moulding' else 'blow_pressure';amount='shot_volume' if process=='injection_moulding' else 'parison_mass'
        if set(req)!={'projected_area',pressure,'clamp_margin',amount,'melt_temperature'}:raise ValueError('Declare all process-specific machine demands explicitly, with null for unknown')
        values={};unknown=[]
        for key,unit in (('projected_area','cm2'),(pressure,'MPa'),(amount,UNITS[amount])):
            q=req[key]
            if q is None:values[key]=None;unknown.append(key);continue
            required={'value','unit','basis'} if key in {'projected_area',amount} else {'value','unit'}
            if not isinstance(q,dict) or set(q)!=required or q['unit']!=unit:raise ValueError('Candidate machine demand has incorrect unit/shape')
            if 'basis' in q and q['basis']!=('parison_including_flash' if key=='parison_mass' else 'all_cavities_and_runners'):raise ValueError('Projected area and shot demands require the complete declared production basis')
            values[key]=number(q['value'],key,1e-12,1e9)
        margin=None if req['clamp_margin'] is None else number(req['clamp_margin'],'Clamp margin',1,100)
        force=None if margin is None or values['projected_area'] is None or values[pressure] is None else .1*values['projected_area']*values[pressure]*margin
        demanded={'clamp_force':None if force is None else (force,force),amount:None if values[amount] is None else (values[amount],values[amount])}
        if process=='extrusion_blow_moulding':demanded['blow_pressure']=None if values[pressure] is None else (values[pressure],values[pressure])
        temp=req['melt_temperature']
        if temp is not None:
            if not isinstance(temp,dict) or set(temp)!={'min','max','unit'} or temp['unit']!='K':raise ValueError('Candidate melt window needs min/max absolute kelvin')
            lo=number(temp['min'],'Melt minimum',1e-12,1e6);hi=number(temp['max'],'Melt maximum',lo,1e6);temp=(lo,hi)
        demanded['melt_temperature']=temp
        for key,demand in demanded.items():
            limit=p['limits'][key];resolved=demand is not None and limit is not None and limit['min'] is not None and limit['max'] is not None
            checks.append({'dimension':key,'unit':UNITS[key],'required':list(demand) if demand else None,'limit':limit,
                'status':'unknown' if not resolved else 'within' if limit['min']<=demand[0]<=demand[1]<=limit['max'] else 'outside'})
        statuses={c['status'] for c in checks};status='outside_declared_machine_envelope' if 'outside' in statuses else 'insufficient_machine_data' if 'unknown' in statuses else 'within_declared_machine_envelope'
        payload={'schema':'polyforge.candidate_machine_fit/0.1','status':status,'profile_id':profile['id'],'profile_hash':profile['hash'],
            'machine_id':p['machine_id'],'definition_id':definition['id'],'definition_hash':definition['hash'],'process':process,
            'requirements':req,'required_clamp_force_kN':force,'checks':checks,'input_digest':digest(data),
            'unassessed':['Tool dimensions, opening, ejection and condition','Pressure loss, fill/pack dynamics, residence time, drying, cooling and degradation'],
            'manufacturability_established':False}
        return self.retain('candidate_machine_fit',payload,parents,purpose) if retain_result else {'result':payload}

    def _confirmation(self,data):
        if set(data)-{'plan_id','rows','purpose'}:raise ValueError('Unsupported model-confirmation input')
        purpose=data.get('purpose','research');plan=self.ref(data.get('plan_id'),'model_confirmation_plan');self._sealed(plan,purpose);p=plan['payload'];model,_=self._model(p['model_id']);table=self.ref(p['feature_table_id'],'material_feature_table')
        parents=[plan['id'],model['id'],table['id']];rows=data.get('rows');planned={(c['definition_id'],c['group_id']) for c in p['cases']}
        if not isinstance(rows,list) or len(rows)!=len(planned):raise ValueError('Confirmation must account for every frozen case')
        supplied={};features={r['definition_id']:r for r in table['payload']['rows']};properties={};invalid=[]
        for row in rows:
            if not isinstance(row,dict) or set(row)!={'definition_id','group_id','observations'}:raise ValueError('Confirmation rows require exact case and evidence map')
            pair=(row['definition_id'],row['group_id'])
            if pair not in planned or pair in supplied:raise ValueError('Confirmation cases differ from the frozen plan')
            observations=obj(row['observations'],'Confirmation evidence')
            if set(observations)-set(p['targets']):raise ValueError('Unexpected confirmation property')
            supplied[pair]=row
            for key,value in observations.items():parents.append(self.ref(value,{'inspection','observation'})['id'])
        self.rights(parents,purpose)
        for key,item in model['payload']['models'].items():
            results=[];groups={}
            for pair,row in supplied.items():
                detail={'definition_id':pair[0],'group_id':pair[1],'evidence_id':row['observations'].get(key)}
                try:
                    feature=features[pair[0]]
                    if not feature['complete']:raise ValueError('Confirmation features remain unresolved')
                    if not detail['evidence_id']:raise ValueError('Confirmation point label is missing')
                    evidence=self.ref(detail['evidence_id'],{'inspection','observation'})
                    if evidence['sequence']<=plan['sequence']:raise ValueError('Confirmation evidence was already inspectable before the plan froze')
                    label=self.service.discovery._label(evidence,item['target'],pair[0],pair[1],p['grouping_unit'],p['fidelity'])
                    pred=predict_gp(item['gp'],[feature['values']],future_noise_std=item['hyperparameters']['future_noise_std'])[0]
                    if not pred['in_domain']:raise ValueError('Confirmation point outside the observed feature bounding box')
                    sigma=math.hypot(pred['epistemic_std'],max(label['uncertainty'],item['hyperparameters']['future_noise_std']))
                    residual=label['value']-pred['mean'];covered=abs(residual)<=1.959963984540054*sigma
                    if not math.isfinite(sigma) or not math.isfinite(residual):raise ValueError('Confirmation numerical scales overflow')
                    detail.update(status='evaluated',actual=label['value'],predicted=pred['mean'],uncertainty=label['uncertainty'],
                        unit=item['target']['unit'],residual=residual,comparison_std=sigma,covered_95=covered)
                    groups.setdefault(pair[1],[]).append(covered)
                except (ValueError,OverflowError,ZeroDivisionError) as exc:
                    detail.update(status='unresolved',reason=str(exc));groups.setdefault(pair[1],[]).append(None);invalid.append(dict(detail,property=key))
                results.append(detail)
            valid=[r for r in results if r['status']=='evaluated'];eligible={g:all(values) for g,values in groups.items() if all(v is not None for v in values)}
            success=sum(eligible.values());n=len(eligible)
            properties[key]={'unit':item['target']['unit'],'count':len(valid),'planned_group_count':len(groups),'known_group_count':n,
                'covered_group_count':success,'coverage_95':success/n if n else None,'coverage_wilson_95_lower':wilson_lower(success,n),
                'rmse':math.hypot(*(r['residual'] for r in valid))/math.sqrt(len(valid)) if valid else None,'points':results}
        result={'schema':'polyforge.development_model_validation/0.1','status':'requires_review' if invalid else 'evaluated',
            'plan_id':plan['id'],'plan_hash':plan['hash'],'model_id':model['id'],'model_hash':model['hash'],'fidelity':p['fidelity'],
            'properties':properties,'unresolved':invalid,'evaluation_input':deepcopy(data),'input_digest':digest(data),
            'coverage_basis':'Entire declared group covered for each target; Wilson95 lower bound assumes independent declared groups.',
            'uncertainty_basis':'GP epistemic variance plus maximum of future-noise and reported measurement variance; no double counting.',
            'independence_authenticity_established':False,'limitations':['Prospective record order does not authenticate when a laboratory measurement was performed or inspected.',
                'Group declarations, Gaussian assumptions and dataset applicability require responsible review.']}
        result['computed_digest']=digest(result)
        return result,parents,purpose

    def validate(self,data):
        result,parents,purpose=self._confirmation(data)
        return self.retain('development_model_validation',result,parents,purpose)

    def assess(self,data):
        allowed={'policy_id','feature_table_id','machine_fit_id','validation_id','quote_id','external_assessment_id','mix_assessment_id','as_of','purpose'}
        if set(data)-allowed:raise ValueError('Unsupported procurement assessment fields')
        purpose=data.get('purpose','research');as_of=stamp(data.get('as_of'));policy=self.ref(data.get('policy_id'),'procurement_gate_policy');self._sealed(policy,purpose);p=policy['payload']
        model,_=self._model(p['model_id']);definition=self.ref(p['definition_id'],'material_definition');parents=[policy['id'],model['id'],definition['id']];checks=[]
        def check(code,passed,detail):checks.append({'code':code,'passed':bool(passed),'detail':detail})
        check('evidence_fidelity',model['payload']['fidelity'] in {'physical','reported'},model['payload']['fidelity'])
        table=self.ref(data.get('feature_table_id'),'material_feature_table');parents.append(table['id']);self.rights(parents,purpose);self._table(model,table)
        feature=next((r for r in table['payload']['rows'] if r['definition_id']==definition['id']),None);predictions={};probabilities=[]
        check('complete_candidate_features',feature is not None and feature['complete'],'Exact candidate feature row required')
        if feature and feature['complete']:
            for key,item in model['payload']['models'].items():
                pred=predict_gp(item['gp'],[feature['values']],future_noise_std=item['hyperparameters']['future_noise_std'])[0];target=item['target'];sigma=pred['predictive_std']
                cdf=lambda value:.5*(1+math.erf(value/math.sqrt(2)))
                if sigma==0:probability=float(target.get('min',-math.inf)<=pred['mean']<=target.get('max',math.inf))
                else:
                    upper=cdf((target['max']-pred['mean'])/sigma) if 'max' in target else 1.
                    lower=cdf((target['min']-pred['mean'])/sigma) if 'min' in target else 0.
                    probability=max(0.,min(1.,upper-lower))
                probabilities.append(probability)
                predictions[key]=dict(pred,unit=target['unit'],target_probability=probability)
        lower_probability=max(0.,1-math.fsum(1-v for v in probabilities)) if probabilities else None
        check('conditional_target_probability',lower_probability is not None and lower_probability>=p['min_target_probability'],{'union_bound':lower_probability,'required':p['min_target_probability']})
        check('candidate_model_domain',bool(predictions) and all(v['in_domain'] for v in predictions.values()),'Bounding box only; chemical applicability is separately reviewed')
        check('material_family',model['payload']['family']==definition['payload']['family'],'Exact family plus separate applicability review required')
        check('known_model_target_conditions',all(known(item['target']['conditions']) for item in model['payload']['models'].values()),'Measurement conditions cannot be inferred from a probability')
        check('original_holdout_gates',all(item.get('gate_passed') is not False for item in model['payload']['holdout'].values()),'Previously failed declared error gates remain visible')
        applicability=None
        if p.get('application_review_id'):
            applicability=self.ref(p['application_review_id'],'model_applicability_review');parents.append(applicability['id']);self._sealed(applicability,purpose);a=applicability['payload']
            applicable=a['model_id']==model['id'] and a['model_hash']==model['hash'] and a['definition_id']==definition['id'] and a['definition_hash']==definition['hash'] and a['process']==p['process'] and a['decision']=='accepted' and known(a['conditions'])
        else:applicable=False
        check('responsible_applicability_review',applicable,applicability['id'] if applicability else 'Missing exact grade/formulation/process/ageing applicability review')
        fit=None
        if data.get('machine_fit_id'):
            fit=self.ref(data['machine_fit_id'],'candidate_machine_fit');parents.append(fit['id']);self.rights(parents,purpose);f=fit['payload']
            machine_ok=f['definition_id']==definition['id'] and f['definition_hash']==definition['hash'] and f['profile_id']==p['machine_profile_id'] and f['process']==p['process'] and f['status']=='within_declared_machine_envelope'
            # Replay numerical dimensions instead of trusting a retained pass flag.
            if machine_ok:
                replay=self.machine_fit({'profile_id':f['profile_id'],'definition_id':definition['id'],'requirements':f['requirements'],'source_ids':policy['payload']['source_ids'],'purpose':purpose},retain_result=False)
                machine_ok=replay['result']['status']==f['status'] and canonical(replay['result']['checks'])==canonical(f['checks'])
        else:machine_ok=False
        check('declared_machine_limits',machine_ok,fit['id'] if fit else 'Machine fit missing')
        validation=None;valid_metrics=False
        if data.get('validation_id'):
            validation=self.ref(data['validation_id'],'development_model_validation');parents.append(validation['id']);self.rights(parents,purpose);v=validation['payload']
            replay,expected,_=self._confirmation(v['evaluation_input'])
            authentic=all(canonical(v.get(key))==canonical(value) for key,value in replay.items()) and set(expected)<=set(validation['parents']) and v['plan_id']==p.get('confirmation_plan_id') and v['model_hash']==model['hash']
            check('validation_reproducible',authentic,'Replayed immutable model, frozen cases and observation genealogy')
            valid_metrics=authentic and v['status']=='evaluated' and v['fidelity'] in {'physical','reported'}
            for key,value in v['properties'].items():
                passed=value['known_group_count']>=p['min_validation_groups'] and value['coverage_wilson_95_lower'] is not None and value['coverage_wilson_95_lower']>=p['min_coverage_lower_bound'] and value['rmse'] is not None and value['rmse']<=p['max_validation_rmse'][key]['value']
                check('validation_'+key,passed,{'groups':value['known_group_count'],'coverage_lower':value['coverage_wilson_95_lower'],'rmse':value['rmse'],'policy_rmse':p['max_validation_rmse'][key]});valid_metrics &= passed
        check('prospective_model_evidence',valid_metrics,validation['id'] if validation else 'Missing independent frozen confirmation evidence')
        quote=None;request=None;cost=None;commercial=False
        if data.get('quote_id'):
            quote=self.ref(data['quote_id'],'external_service_quote');request=self.ref(quote['payload']['request_id'],'external_service_request');parents.extend([quote['id'],request['id']]);self.rights(parents,purpose);q=quote['payload'];r=request['payload']
            valid_date=q.get('valid_until') is not None and date.fromisoformat(q['quoted_on'])<=as_of.date()<=date.fromisoformat(q['valid_until'])
            if q.get('price_amount') is not None:
                if q['price_basis']=='total':cost=q['price_amount']
            minima=q['minimum_quantity_kg'] is not None and q['minimum_samples'] is not None and r['quantity_kg']>=q['minimum_quantity_kg'] and len(r['sample_ids'])>=q['minimum_samples']
            commercial=r['definition_id']==definition['id'] and r['service']=='compounding' and r['quantity_kg']==p['quantity_kg'] and minima and q['currency']==p['currency'] and cost is not None and cost<=p['max_cost_amount'] and valid_date and q['turnaround_days'] is not None and q['turnaround_days']<=p['max_lead_days']
            check('external_request_terms',all(known(t['text']) for t in r['terms'].values()),'Source-declared confidentiality, ownership, cleanout and residual return; no legal authentication')
        check('quoted_minimum_cost_and_dates',commercial,{'quote_id':quote['id'] if quote else None,'assessed_total':cost,'currency':p['currency'],'budget':p['max_cost_amount']})
        lab=None;lab_ok=False
        if data.get('external_assessment_id'):
            lab=self.ref(data['external_assessment_id'],'external_service_assessment');parents.append(lab['id']);self.rights(parents,purpose);e=lab['payload'];report=self.ref(e['report_id'],'external_service_report');parents.append(report['id'])
            lab_input={'report_id':report['id'],'manual_review_id':e.get('manual_review_id'),'as_of':as_of.date().isoformat(),'purpose':purpose}
            replay=self.service.external_services.assess(lab_input,retain_result=False)
            replayed=all(canonical(e.get(key))==canonical(replay[key]) for key in
                ('report_id','request_id','definition_id','batch_id','manual_review_id','measurements','eligible_research_labels',
                 'report_authenticity_status','accreditation_authenticity_status'))
            check('external_evidence_reproducible',replayed,'Replayed original report bytes, methods, scope, uncertainty and manual review')
            same=replayed and report['payload']['definition_id']==definition['id'] and report['payload']['batch_id']==p.get('verification_batch_id') and p.get('verification_batch_id') is not None and date.fromisoformat(report['payload']['issued_on'])<=as_of.date() and date.fromisoformat(e['as_of'])<=as_of.date()
            if request is not None and request['payload'].get('batch_id') is not None:
                same &= report['payload']['batch_id']==request['payload']['batch_id']
            pass_ids={m['measurement_id'] for m in e['measurements'] if m['numeric_status']=='pass' and m['eligible_research_label']}
            supported_points={key:set() for key in p['required_lab_properties']}
            for row in e['eligible_research_labels']:
                key=row['property'];target=model['payload']['models'].get(key,{}).get('target')
                if row['measurement_id'] not in pass_ids or target is None or row['method_revision']!=target['method_revision'] or canonical(row['conditions'])!=canonical(target['conditions']):continue
                try:
                    value=_convert(row['value'],row['unit'],target['unit'],target['quantity_kind'])
                    uncertainty=_convert(row['uncertainty'],row['unit'],target['unit'],target['quantity_kind'],interval=True)
                    if key in supported_points and target.get('min',-math.inf)<=value-uncertainty and value+uncertainty<=target.get('max',math.inf):supported_points[key].add(row['measurement_id'])
                except ValueError:continue
            lab_request=self.ref(report['payload']['request_id'],'external_service_request')
            supported=set()
            for key,points in supported_points.items():
                target=model['payload']['models'][key]['target']
                criteria={method['id'] for method in lab_request['payload']['methods']
                    if method['property']==key and method['method_revision']==target['method_revision']
                    and canonical(method['conditions'])==canonical(target['conditions'])}
                relevant=[item['measurement_id'] for item in e['measurements'] if item['criterion_id'] in criteria]
                # Every applicable requested replicate must support the bound.
                # Failures, unknowns and non-detects remain research evidence;
                # they cannot be silently dropped by selecting a passing row.
                if relevant and all(identity in points for identity in relevant):supported.add(key)
            lab_ok=same and set(p['required_lab_properties'])<=supported and e.get('manual_review_id') is not None
        check('minimal_external_verification',lab_ok,lab['id'] if lab else 'Missing reviewed exact-batch minimal external evidence')
        if data.get('mix_assessment_id') and not p.get('simulation_policy_id'):raise ValueError('Simulation evidence must be selected in the frozen procurement policy')
        if p.get('simulation_policy_id'):
            mix_ok=False;detail='Missing required molecular/process simulation screen'
            if data.get('mix_assessment_id'):
                mixture=self.ref(data['mix_assessment_id'],'mix_screen_assessment');parents.append(mixture['id']);self.rights(parents,purpose)
                e=mixture['payload'];replayed,_,_=self.service.mix_simulation._assessment(e['input_snapshot'])
                reproducible=all(canonical(e.get(key))==canonical(value) for key,value in replayed.items())
                mix_ok=reproducible and e['policy_id']==p['simulation_policy_id'] and e['definition_id']==definition['id'] and e['machine_fit_id']==data.get('machine_fit_id') and e['ready_for_toll_review'] is True
                detail={'assessment_id':mixture['id'],'reproducible':reproducible,'status':e['status'],
                    'reference_screen_passed':e['reference_screen_passed'],'blocked_reasons':e['blocked_reasons']}
            check('molecular_and_process_simulation',mix_ok,detail)
        self.rights(parents,purpose);synthetic=derived_nature(self.ledger,parents)=='synthetic';check('no_synthetic_ancestry',not synthetic,'Synthetic controls cannot clear real toll procurement review')
        ready=all(c['passed'] for c in checks)
        return self.retain('procurement_gate_assessment',{'schema':'polyforge.procurement_gate_assessment/0.1','status':'ready_for_toll_review' if ready else 'hold_for_evidence',
            'policy_id':policy['id'],'definition_id':definition['id'],'model_id':model['id'],'predictions':predictions,
            'conservative_conditional_target_probability':lower_probability,'checks':checks,'blocked_reasons':[c['code'] for c in checks if not c['passed']],
            'ready_for_toll_review':ready,'input_snapshot':deepcopy(data),'input_digest':digest(data),'as_of':data['as_of'],
            'simulation_requirement':p.get('simulation_requirement','not_configured_in_this_review'),
            'confidence_basis':'Gaussian posterior marginals with a union bound; confirmation coverage is conditional on declared independent groups.',
            'limitations':['Passing permits responsible review of a bounded development plan, not a purchase, certified property or production release.',
                'Supplier terms, laboratory authenticity, model applicability and machine limits remain source/reviewer declarations.']},parents,purpose)

    def review(self,data):
        if set(data)-{'assessment_id','decision','actor','responsibility','reason','source_ids','as_of','purpose'}:raise ValueError('Unsupported procurement review fields')
        assessment=self.ref(data.get('assessment_id'),'procurement_gate_assessment');purpose=data.get('purpose','research');parents=[assessment['id'],*self.sources(data.get('source_ids'))]
        for key in ('actor','responsibility','reason'):text(data.get(key),key)
        decision=data.get('decision')
        if decision not in {'accepted','hold','rejected'}:raise ValueError('Explicit procurement review decision required')
        self.rights(parents,purpose)
        if decision=='accepted':
            reviewed_at=stamp(data.get('as_of'))
            replay=self.assess(dict(assessment['payload']['input_snapshot'],as_of=reviewed_at.isoformat()));parents.append(replay['record']['id'])
            if not replay['result']['ready_for_toll_review'] or derived_nature(self.ledger,parents)=='synthetic':raise ValueError('A held or synthetic procurement gate cannot be accepted')
        return self.retain('procurement_gate_review',dict(data,schema='polyforge.procurement_gate_review/0.1',
            status='accepted_budgeted_toll_review' if decision=='accepted' else 'held' if decision=='hold' else 'rejected',
            assessment_hash=assessment['hash'],definition_id=assessment['payload']['definition_id'],review_acceptance_recorded=decision=='accepted',
            physical_qualification_established=False),parents,purpose)

    def state(self):
        kinds=KINDS|{'candidate_machine_fit','development_model_validation','procurement_gate_assessment'};records=self.ledger.list()
        return {'schema':'polyforge.development_gate_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in sorted(kinds)},**FLAGS}

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Development gate input'));canonical(data)
        methods={'assess_candidate_machine_fit':self.machine_fit,'validate_development_model':self.validate,
            'assess_procurement_gate':self.assess,'review_procurement_gate':self.review}
        if operation not in methods:raise ValueError('Unsupported development gate operation')
        return methods[operation](data)
