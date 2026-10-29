"""Constrained composite formulation proposals using declared process context.

Composition/volume accounting is not a mechanical property model. Optional
inverse screening delegates to the existing scoped material-property GP rather
than substituting rules of mixtures for measured composite/process evidence.
"""
from copy import deepcopy
from decimal import Decimal
from itertools import product
import math

from .ledger import canonical, digest
from .materials import convert_feature_quantity, derived_nature, require_use
from .science import validate_formulation
from .processes import ROUTE_PROFILES

KINDS=frozenset({'composite_design_space'})
OPERATIONS=frozenset({'propose_composite_formulations'})
REVISION='polyforge.composites/0.1'
PROCESSES=frozenset({'injection_moulding','extrusion_blow_moulding','injection_stretch_blow_moulding',
                    'multilayer_coextrusion_blow_moulding','lsr_moulding'})
ROLES=frozenset({'matrix','filler','additive'})
MORPHOLOGIES=frozenset({'short_fiber','long_fiber','particle','platelet','unreported'})


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,maximum=300):
    if not isinstance(value,str) or not value.strip() or len(value)>maximum:raise ValueError(name+' requires bounded nonblank text')
    return value


def number(value,name,minimum=None,positive=False):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' must be finite numeric data')
    if minimum is not None and value<minimum or positive and value<=0:raise ValueError(name+' is outside its declared numeric domain')
    return float(value)


def integer(value,name,maximum):
    if isinstance(value,bool) or not isinstance(value,int) or not 1<=value<=maximum:raise ValueError(name+' exceeds its bounded integer domain')
    return value


def ids(value,name,nonempty=False,maximum=100):
    if not isinstance(value,list) or len(value)>maximum or nonempty and not value or any(not isinstance(k,str) or not k for k in value) or len(value)!=len(set(value)):
        raise ValueError(name+' requires bounded distinct record IDs')
    return value


def scalar(data,name):
    obj(data,name)
    if set(data)!={'value','unit','quantity_kind','semantic_basis','availability'}:raise ValueError(name+' requires an explicit prospective scalar contract')
    number(data['value'],name)
    for key in ('unit','quantity_kind','semantic_basis'):text(data[key],name+'.'+key)
    if data['availability']!='before_experiment':raise ValueError('Composite design inputs must be available before_experiment')
    convert_feature_quantity(data['value'],data['unit'],data['unit'],data['quantity_kind'])
    return deepcopy(data)


def explicit(value):
    if value is None or value=='':return False
    if isinstance(value,dict):return bool(value) and all(explicit(v) for v in value.values())
    if isinstance(value,list):return bool(value) and all(explicit(v) for v in value)
    return True


class CompositeDevelopment:
    def __init__(self,service):
        self.service=service;self.ledger=service.ledger

    def ref(self,key,kind):
        record=self.ledger.get(text(key,'Record reference'))
        if record['kind']!=kind:raise ValueError('Composite reference must be '+kind)
        return record

    def _sources(self,values):
        values=ids(values,'source_ids',True)
        for key in values:self.ref(key,'source')
        return values

    def _density(self,value):
        if value is None:return None,[]
        obj(value,'Component density')
        if set(value)=={'unresolved'}:
            text(value['unresolved'],'Unresolved density rationale',2000);return None,[]
        if set(value)!={'value','unit','basis','conditions','method_revision','source_id'}:raise ValueError('Density needs value/unit, material-density basis, reference conditions, method and source')
        if value['basis']!='material_density_not_bulk_packing':raise ValueError('Bulk powder/pellet packing density cannot determine component reference-volume fractions')
        number(value['value'],'Component density',positive=True)
        converted=convert_feature_quantity(value['value'],value['unit'],'kg/m3')
        obj(value['conditions'],'Density reference conditions')
        if not explicit(value['conditions']):raise ValueError('Density reference conditions must be explicit')
        canonical(value['conditions']);text(value['method_revision'],'Density method revision')
        self.ref(value['source_id'],'source')
        return dict(deepcopy(value),value_kg_m3=converted),[value['source_id']]

    def _grid(self,component):
        lo=Decimal(str(number(component.get('min'),'Component minimum',0)))
        hi=Decimal(str(number(component.get('max'),'Component maximum',0)))
        step=Decimal(str(number(component.get('step'),'Component step',positive=True)))
        if lo>hi or hi>1:raise ValueError('Component fraction bounds require 0 <= min <= max <= 1')
        count=int((hi-lo)//step)+1
        if count>10000:raise ValueError('Component grid exceeds 10000 ticks')
        return [lo+step*i for i in range(count)]

    def _contract(self,data):
        allowed={'name','material_id','process','basis','components','process_parameters','process_bounds',
                 'application_profile_id','source_ids','max_combinations','max_candidates','permitted_uses','notes'}
        if set(data)-allowed:raise ValueError('Unsupported composite design-space fields')
        text(data.get('name'),'Composite design-space name');material=self.ref(data.get('material_id'),'material')
        if material['payload'].get('family') not in {'thermoplastic','silicone.addition_cure','thermoset'}:raise ValueError('Composite output material needs a supported scientific family')
        if data.get('process') not in PROCESSES:raise ValueError('Composite process must be an explicitly supported injection/blow/LSR route')
        if data['process']=='lsr_moulding' and material['payload']['family']!='silicone.addition_cure':raise ValueError('LSR proposals require an addition-cure silicone output material')
        if data['process']!='lsr_moulding' and material['payload']['family']!='thermoplastic':raise ValueError('The selected melt-moulding proposal path requires a thermoplastic output material')
        if data.get('basis') not in {'mass_as_supplied','volume_as_supplied'}:raise ValueError('Declare mass_as_supplied or volume_as_supplied fractions')
        sources=self._sources(data.get('source_ids',[]));parents=[material['id'],*sources]
        maximum=integer(data.get('max_combinations',10000),'max_combinations',10000)
        integer(data.get('max_candidates',256),'max_candidates',256)
        components=data.get('components')
        if not isinstance(components,list) or not 2<=len(components)<=16:raise ValueError('Composite design requires 2–16 declared supplied components')
        seen=set();grids=[];normalized=[];combinations=1
        for raw in components:
            row=deepcopy(obj(raw,'Composite component'))
            if set(row)-{'id','role','grade_id','material_profile_id','min','max','step','density','components','unknown_fraction','reactive','morphology'}:raise ValueError('Unsupported composite component fields')
            key=text(row.get('id'),'Component identity',100)
            if key in seen:raise ValueError('Duplicate composite component identity')
            seen.add(key)
            if row.get('role') not in ROLES:raise ValueError('Component role must be matrix, filler or additive')
            grade=self.ref(row.get('grade_id'),'grade');component_material=self.ref(grade['payload'].get('material_id'),'material')
            if row['role']=='matrix' and component_material['payload'].get('family')!=material['payload']['family']:
                raise ValueError('Matrix grade material family differs from the declared composite output family')
            row['material_id']=component_material['id'];parents.extend([grade['id'],component_material['id']])
            if row.get('material_profile_id') is not None:
                profile=self.ref(row['material_profile_id'],'material_profile');parents.append(profile['id'])
                if profile['payload'].get('grade_id')!=grade['id']:raise ValueError('Component material profile differs from the exact grade')
                if row['role']=='matrix' and data['process'] not in profile['payload'].get('supported_routes',[]):
                    raise ValueError('The declared matrix grade profile does not support the selected process route')
            density,links=self._density(row.get('density'));row['normalized_density']=density;parents.extend(links)
            grid=self._grid(row);grids.append(grid);combinations*=len(grid)
            # Reuse the original nested-composition and reactive accounting checks.
            sample={k:deepcopy(row[k]) for k in ('id','components','unknown_fraction','reactive') if k in row}
            sample['amount']=1;validate_formulation({'basis':'mass_as_supplied','ingredients':[sample]})
            morphology=row.get('morphology',{'kind':'unreported','descriptors':{}});obj(morphology,'Component morphology')
            if set(morphology)-{'kind','descriptors'} or morphology.get('kind') not in MORPHOLOGIES:raise ValueError('Unsupported component morphology declaration')
            descriptors=obj(morphology.get('descriptors',{}),'Morphology descriptors')
            if len(descriptors)>16:raise ValueError('At most 16 prospective descriptors per component')
            for name,q in descriptors.items():text(name,'Morphology descriptor key',100);scalar(q,'Morphology descriptor')
            row['morphology']=deepcopy(morphology);normalized.append(row)
        if not any(row['role']=='matrix' and row['max']>0 for row in normalized):raise ValueError('A composite design requires a positive matrix component')
        parameters=obj(data.get('process_parameters',{}),'process_parameters')
        if not parameters or len(parameters)>32:raise ValueError('Declare 1–32 prospective process parameter grids')
        parameter_grids=[]
        for key,spec in parameters.items():
            text(key,'Process parameter key',100);obj(spec,'Process parameter grid')
            if key.startswith(('composite.','component.')):raise ValueError('Process parameter key collides with reserved composite descriptor names')
            if set(spec)!={'values','unit','quantity_kind','semantic_basis','availability'}:raise ValueError('A process grid needs values and a typed prospective quantity contract')
            values=spec['values']
            if not isinstance(values,list) or not 1<=len(values)<=100 or len(values)!=len(set(values)):raise ValueError('Process grid requires 1–100 distinct values')
            for value in values:scalar(dict({k:v for k,v in spec.items() if k!='values'},value=value),'Process grid value')
            parameter_grids.append(values);combinations*=len(values)
        if len(parameters)+2*len(normalized)+sum(len(row['morphology']['descriptors']) for row in normalized)>64:
            raise ValueError('Generated fractions, morphology and process inputs exceed the material-definition 64-quantity contract')
        if combinations>maximum:raise ValueError('Full composite/process Cartesian grid exceeds max_combinations')
        bounds=data.get('process_bounds',[])
        if not isinstance(bounds,list) or len(bounds)>64:raise ValueError('process_bounds requires at most 64 declared bounds')
        for bound in bounds:
            obj(bound,'Process bound')
            if set(bound)-{'key','unit','min','max'} or bound.get('key') not in parameters or not {'min','max'}&set(bound):raise ValueError('A process bound must name a declared parameter and min/max')
            spec=parameters[bound['key']]
            for key in ('min','max'):
                if key in bound:convert_feature_quantity(number(bound[key],'Process bound'),bound.get('unit'),spec['unit'],spec['quantity_kind'])
            if bound.get('min',-math.inf)>bound.get('max',math.inf):raise ValueError('Process minimum exceeds maximum')
        if data.get('application_profile_id') is not None:parents.append(self.ref(data['application_profile_id'],'application_profile')['id'])
        if 'permitted_uses' in data:ids(data['permitted_uses'],'permitted_uses')
        if 'notes' in data:text(data['notes'],'Composite notes',10000)
        return normalized,grids,parameter_grids,combinations,list(dict.fromkeys(parents))

    def record(self,kind,data,parents=None):
        if kind not in KINDS:raise ValueError('Unsupported composite registerable record')
        data=deepcopy(obj(data,'Composite design space'));canonical(data)
        normalized,_,_,combinations,links=self._contract(data)
        links=list(dict.fromkeys(ids(parents or [],'parents')+links));require_use(self.ledger,links,'research')
        payload=dict(data,revision=REVISION,components=normalized,grid_combinations=combinations,
            nature=derived_nature(self.ledger,links,default='reported'),qualification='NOT_QUALIFIED',production_authorized=False,
            physical_execution_authorized=False,machine_write_enabled=False)
        return self.ledger.append(kind,payload,links)

    def _fractions(self,components,amounts,basis):
        supplied={row['id']:float(value) for row,value in zip(components,amounts)}
        active=[row for row in components if supplied[row['id']]>0]
        known=all(row.get('normalized_density') for row in active)
        comparable=known and len({canonical(row['normalized_density']['conditions']) for row in active})==1
        reasons=[]
        if not known:reasons.append('Component material density is unknown; the other fraction basis remains unresolved')
        elif not comparable:reasons.append('Component density reference conditions differ; no cross-context volume conversion is inferred')
        if basis=='mass_as_supplied':
            mass=supplied
            volume=None
            if comparable:
                reference=min(row['normalized_density']['value_kg_m3'] for row in active)
                raw={row['id']:supplied[row['id']]*(reference/row['normalized_density']['value_kg_m3']) if supplied[row['id']]>0 else 0. for row in components}
                if any(supplied[key]>0 and value==0 for key,value in raw.items()):raise ValueError('Reference-volume fraction underflows at the declared numeric scale')
                total=math.fsum(raw.values());volume={key:value/total for key,value in raw.items()}
        else:
            volume=supplied;mass=None
            if comparable:
                reference=max(row['normalized_density']['value_kg_m3'] for row in active)
                raw={row['id']:supplied[row['id']]*(row['normalized_density']['value_kg_m3']/reference) if supplied[row['id']]>0 else 0. for row in components}
                if any(supplied[key]>0 and value==0 for key,value in raw.items()):raise ValueError('Supplied-mass fraction underflows at the declared numeric scale')
                total=math.fsum(raw.values());mass={key:value/total for key,value in raw.items()}
        return mass,volume,reasons

    def _model_contract(self,screening,space,purpose):
        obj(screening,'model_screening')
        allowed={'model_id','policy','candidate_cost','budget','cost_unit','allow_exploration','minimum_distance','feature_constraints','binding'}
        if set(screening)-allowed:raise ValueError('Unsupported composite model-screening fields')
        model=self.ref(screening.get('model_id'),'material_model')
        binding=obj(screening.get('binding'),'Composite model applicability binding')
        if set(binding)!={'component_grade_ids','process','source_ids','rationale'}:raise ValueError('Model binding requires exact component grades, process, evidence and rationale')
        expected={row['id']:row['grade_id'] for row in space['payload']['components']}
        if binding['component_grade_ids']!=expected or binding['process']!=space['payload']['process']:raise ValueError('Model binding differs from exact component/process identities')
        sources=self._sources(binding['source_ids']);text(binding['rationale'],'Model binding rationale',10000)
        require_use(self.ledger,[model['id'],*sources],purpose)
        number(screening.get('candidate_cost'),'Candidate planned cost',positive=True)
        number(screening.get('budget'),'Acquisition budget',0);text(screening.get('cost_unit'),'Acquisition cost unit')
        if screening.get('policy') not in {'target_probability','information_gain'}:raise ValueError('Declare an existing GP acquisition policy')
        # Every varying supplied fraction/process input needs an explicit model
        # feature. Otherwise the search could change an ignored decision variable.
        schema=self.ref(model['payload']['feature_schema_id'],'feature_schema')['payload']
        features=schema['features'];components=space['payload']['components']
        closure_component=next(row['id'] for row in components if row['role']=='matrix')
        for row in components:
            if row['min']==row['max'] or row['id']==closure_component:continue
            if not any(f.get('transform')=='supplied_fraction' and f.get('ingredient_id')==row['id'] or
                       f.get('transform')=='input_quantity' and f.get('key')=='composite.mass_fraction.'+row['id'] for f in features):
                raise ValueError('A varying nonmatrix component must have a supplied-mass-fraction model feature: '+row['id'])
        for key,spec in space['payload']['process_parameters'].items():
            if len(spec['values'])>1 and not any(f.get('transform')=='input_quantity' and f.get('key')==key for f in features):
                raise ValueError('A varying process parameter must be represented in the model: '+key)
        return model,sources

    def operate(self,operation,data):
        if operation not in OPERATIONS:raise ValueError('Unsupported composite operation')
        data=deepcopy(obj(data,'Composite proposal input'));canonical(data)
        if set(data)-{'design_space_id','max_count','model_screening','purpose'}:raise ValueError('Unsupported composite proposal fields')
        space=self.ref(data.get('design_space_id'),'composite_design_space');spec=space['payload'];purpose=data.get('purpose','research')
        require_use(self.ledger,[space['id']],purpose)
        # Revalidate the original public contract rather than trusting derived fields.
        raw={k:deepcopy(v) for k,v in spec.items() if k not in {'revision','grid_combinations','nature','qualification','production_authorized','physical_execution_authorized','machine_write_enabled'}}
        for row in raw['components']:
            row.pop('material_id',None);row.pop('normalized_density',None)
        raw.pop('permitted_uses',None)
        components,grids,parameter_grids,combinations,links=self._contract(raw)
        maximum=integer(data.get('max_count',16),'max_count',16);model=None;screening=data.get('model_screening')
        parents=[space['id'],*links]
        if screening is not None:model,model_sources=self._model_contract(screening,space,purpose);parents.extend([model['id'],*model_sources])
        keys=list(spec['process_parameters']);proposals=[];rejected=[];counts={}
        def reject(index,reason):
            counts[reason]=counts.get(reason,0)+1
            if len(rejected)<100:rejected.append({'grid_index':index,'reason':reason})
        for index,values in enumerate(product(*grids,*parameter_grids)):
            amounts=values[:len(components)]
            if sum(amounts)!=Decimal(1):reject(index,'Supplied fractions do not close exactly to one');continue
            if not any(float(value)>0 and row['role']=='matrix' for row,value in zip(components,amounts)):
                reject(index,'Positive matrix fraction is required');continue
            quantities={key:dict({k:v for k,v in spec['process_parameters'][key].items() if k!='values'},value=float(value)) for key,value in zip(keys,values[len(components):])}
            outside=False
            for bound in spec.get('process_bounds',[]):
                q=quantities[bound['key']]
                lo=convert_feature_quantity(bound['min'],bound['unit'],q['unit'],q['quantity_kind']) if 'min' in bound else -math.inf
                hi=convert_feature_quantity(bound['max'],bound['unit'],q['unit'],q['quantity_kind']) if 'max' in bound else math.inf
                if not lo<=q['value']<=hi:outside=True;break
            if outside:
                reject(index,'Declared process-input bound failed');continue
            mass,volume,diagnostics=self._fractions(components,amounts,spec['basis'])
            proposals.append({'candidate_id':'composite_candidate:'+digest({'space_hash':space['hash'],'fractions':list(map(str,amounts)),'process':quantities}),
                'grid_index':index,'mass_fractions':mass,'reference_volume_fractions':volume,'process_quantities':quantities,
                'nature':derived_nature(self.ledger,[space['id']]),
                'diagnostics':diagnostics,'definition_id':None,'formulation_id':None,
                'status':'formulation_ready' if mass is not None else 'unresolved_mass_conversion'})
        if len(proposals)>spec.get('max_candidates',256):raise ValueError('Closed composite/process candidates exceed max_candidates; narrow the declared grid before generation')
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)
        with self.ledger.transaction():
            definitions=[]
            for candidate in proposals:
                mass=candidate['mass_fractions']
                if mass is None:continue
                ingredients=[];quantities=deepcopy(candidate['process_quantities'])
                for component in components:
                    key=component['id'];ingredient={k:deepcopy(component[k]) for k in ('id','grade_id','material_id','components','unknown_fraction','reactive') if k in component}
                    ingredient.update(amount=100*mass[key],role='resin' if component['role']=='matrix' else component['role'],composite_role=component['role'])
                    ingredients.append(ingredient)
                    for basis,fractions,semantic in [('mass_fraction',mass,'mass_as_supplied'),('volume_fraction',candidate['reference_volume_fractions'],'component_reference_volume')]:
                        if fractions is not None:quantities['composite.'+basis+'.'+key]={'value':fractions[key],'unit':'fraction','quantity_kind':'generic','semantic_basis':semantic,'availability':'before_experiment'}
                    for name,value in component['morphology']['descriptors'].items():quantities['component.'+key+'.'+name]=deepcopy(value)
                formulation=self.service.evidence.record('formulation_revision',{'name':spec['name']+' · '+candidate['candidate_id'][-12:],
                    'source_ids':spec['source_ids'],'nature':derived_nature(self.ledger,[space['id']],default='reported'),
                    'formulation':{'basis':'mass_as_supplied','ingredients':ingredients}},[space['id']])
                definition=self.service.materials.record('material_definition',{'name':spec['name']+' · process-input hypothesis',
                    'material_id':spec['material_id'],'formulation_id':formulation['id'],'source_ids':spec['source_ids'],'input_quantities':quantities,
                    'notes':'Composite supplied products and process inputs are declared hypotheses. Component reference-volume arithmetic does not establish mechanical/thermal/weathering properties.'},[space['id']])
                candidate.update(definition_id=definition['id'],formulation_id=formulation['id'],unknown_constituents=any(row['unresolved'] for row in formulation['payload']['accounting']['constituents']))
                definitions.append(definition['id']);parents.extend([formulation['id'],definition['id']])
            table=None;decision=None
            if model is not None and definitions:
                table=self.service.materials.operate('transform_materials',{'schema_id':model['payload']['feature_schema_id'],'definition_ids':definitions,'purpose':purpose})['record']
                request={k:deepcopy(screening[k]) for k in ('policy','budget','cost_unit','allow_exploration','minimum_distance','feature_constraints') if k in screening}
                request.update(model_id=model['id'],feature_table_id=table['id'],max_count=maximum,
                    costs={key:screening['candidate_cost'] for key in definitions},purpose=purpose)
                decision=self.service.discovery.operate('rank_material_candidates',request)['record'];parents.extend([table['id'],decision['id']])
            model_keys={f.get('key') for f in model['payload']['features'] if f.get('transform')=='input_quantity'} if model else set()
            morphology_keys=['component.'+row['id']+'.'+name for row in components for name in row['morphology']['descriptors']]
            selected=deepcopy(decision['payload']['selected']) if decision else [deepcopy(row) for row in proposals if row['definition_id']][:maximum]
            status='model_screened' if decision and selected else 'model_blocked' if model is not None else 'proposed_needs_model' if selected else 'unresolved' if proposals else 'no_feasible_candidate'
            result={'schema':'polyforge.composite_design_proposal/0.1','revision':REVISION,'status':status,'design_space_id':space['id'],
                'material_id':spec['material_id'],'process':spec['process'],'application_profile_id':spec.get('application_profile_id'),
                'unresolved_process_parameters':[key for key in ROUTE_PROFILES[spec['process']]['parameters'] if key not in spec['process_parameters']],
                'unbound_matrix_grade_profiles':[row['grade_id'] for row in components if row['role']=='matrix' and not row.get('material_profile_id')],
                'processability_established':False,
                'basis':spec['basis'],'component_scope':[{k:deepcopy(row[k]) for k in ('id','role','grade_id','material_id','material_profile_id','morphology') if k in row} for row in components],
                'enumerated_count':combinations,'closed_candidate_count':len(proposals),'candidates':proposals,'selected':selected,
                'selection_kind':'existing_scoped_GP_acquisition' if decision else 'unranked_declared_grid_subset',
                'model_id':model['id'] if model else None,'model_binding':deepcopy(screening['binding']) if model else None,
                'model_scope_validation':'caller_declared_only_not_authenticated' if model else 'unbound',
                'morphology_features_in_model':[key for key in morphology_keys if key in model_keys],
                'morphology_features_not_in_model':[key for key in morphology_keys if key not in model_keys],
                'feature_table_id':table['id'] if table else None,'discovery_decision_id':decision['id'] if decision else None,
                'diagnostics':rejected,'diagnostic_counts':counts,'diagnostics_truncated':sum(counts.values())>len(rejected),
                'nature':derived_nature(self.ledger,list(dict.fromkeys(parents))),'qualification':'NOT_QUALIFIED','production_authorized':False,
                'physical_execution_authorized':False,'machine_write_enabled':False,'input_digest':digest(data),'input_snapshot':data,
                'limitations':['Finite declared mixture/process grid; no novel molecular generator, synthesis planner or global optimum.',
                    'Reference-volume conversion assumes additive component reference volumes and no void-volume estimate; it is not a measured composite density.',
                    'Component grade/morphology and model applicability are retained declarations, not authenticated coverage or processing suitability.',
                    'Mechanical/thermal/weathering predictions require the separately scoped retained model and its observed applicability/holdout gates.',
                    'Fiber orientation, fiber breakage, shrinkage, warpage, interfacial adhesion and ageing/seal performance are unresolved unless separately measured/modeled.',
                    'No component availability/logistics optimization or material substitution/release authorization occurs in formulation discovery.']}
            record=self.ledger.append('composite_design_proposal',result,list(dict.fromkeys(parents)))
            return {'result':record['payload'],'record':record}

    def state(self):
        records=self.ledger.list()
        return {'schema':'polyforge.composite_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in ('composite_design_space','composite_design_proposal')},
            'qualification':'NOT_QUALIFIED','production_authorized':False,'physical_execution_authorized':False,'machine_write_enabled':False}
