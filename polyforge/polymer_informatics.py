"""Scoped atomistic, constitutive and formulation research in the shared ledger.

Reduced-unit beads, constitutive cards and appearance assets remain distinct
evidence domains. No microscopic-to-moulding calibration is inferred.
"""
from copy import deepcopy
import hashlib
import math
from pathlib import Path

from . import physics
from .ledger import canonical,digest
from .materials import derived_nature,require_use
from .nvidia_research import NvidiaResearch,obj,text,number,json_bytes

KINDS=frozenset()
OPERATIONS=frozenset({'run_polymer_md_reference','analyze_atomistic_neighbors','build_rheology_dataset',
    'fit_rheology_surrogate','predict_rheology_surrogate','check_rheology_channel','screen_rheology_candidates'})
REVISION='polyforge.polymer_informatics/0.1'
DATASET='polyforge.rheology_dataset/0.1'
ROW_FIELDS={'row_id','group_id','role','temperature_K','shear_rate_s1','viscosity_Pa_s'}


class PolymerInformatics(NvidiaResearch):
    def retain(self,kind,payload,parents,purpose,default='simulation'):
        return super().retain(kind,dict(payload,pipeline_revision=REVISION),parents,purpose,default)

    def purpose(self,data):
        if data.get('purpose','research')!='research':raise ValueError('Polymer numerical references currently support the research purpose only')
        return 'research'

    def md(self,data):
        if set(data)-{'name','source_ids','material_id','parameters','display_mapping','purpose'}:raise ValueError('Unsupported polymer MD inputs')
        purpose=self.purpose(data);parents,_=self.context(data);mapping=data.get('display_mapping')
        if mapping is not None:
            obj(mapping,'Display mapping')
            if set(mapping)!={'sigma_m','tau_s','source_id','basis'} or mapping['basis']!='visualization_only':raise ValueError('MD display mapping requires explicit visualization_only scales and their source')
            for key in ('sigma_m','tau_s'):
                value=number(mapping[key],key,True)
                if not 1e-15<=value<=1e-3:raise ValueError('Visualization scale outside supported bounds')
            source=self.ref(mapping['source_id'])
            if source['kind'] not in {'source','evidence_artifact'}:raise ValueError('Visualization scale needs retained source evidence')
            parents.append(source['id']);parents=list(dict.fromkeys(parents));require_use(self.ledger,parents,purpose)
        response=self.invoke('run_polymer_md',deepcopy(obj(data.get('parameters'),'MD parameters')),parents,purpose,180)
        nature=derived_nature(self.ledger,parents,default='simulation')
        blob=self.blob(canonical(response).encode(),'coarse-grained-polymer-md.json',parents,purpose,nature);parents.append(blob['id'])
        scene=None
        if mapping is not None:
            trajectory={'unit':'m','frames':[{'time_s':f['time_tau']*mapping['tau_s'],
                'positions':[[v*mapping['sigma_m'] for v in p] for p in f['positions_sigma']]} for f in response['frames']],
                'display_mapping':mapping,'interpretation':'Declared visualization mapping of reduced units; no physical time or length calibration.'}
            preview=self.blob(canonical(trajectory).encode(),'coarse-grained-display-trajectory.json',parents,purpose,nature)
            scene=self.service.geometry.operate('import_geometry',{'artifact_id':preview['id'],'format':'trajectory_json','unit':'m'})['record']
            parents.extend([preview['id'],scene['id']])
        payload={'schema':'polyforge.polymer_md_reference/0.1','status':response['status'],
            'name':text(data.get('name','Coarse-grained polymer reference'),'MD name'),'source_ids':data['source_ids'],
            'material_id':data.get('material_id'),'parameters':data['parameters'],'artifact_id':blob['id'],'artifact_sha256':blob['payload']['sha256'],
            'backend':response['backend'],'backend_version':response['backend_version'],'device':response['device'],'units':response['units'],
            'atom_count':response['atom_count'],'validation':response['validation'],'elapsed_s':response['elapsed_s'],
            'display_mapping':mapping,'scene_id':scene['id'] if scene else None,'physical_scale_calibration_established':False,
            'equilibration_established':False,'engineering_property_inference':False,'kokkos_enabled':False,
            'input_digest':digest(data),'limitations':response['limitations'],**self.provenance(response)}
        return self.retain('polymer_md_reference',payload,parents,purpose)

    def neighbors(self,data):
        if set(data)-{'md_simulation_id','frame_index','cutoff_sigma','device','purpose'}:raise ValueError('Unsupported atomistic neighbor inputs')
        purpose=self.purpose(data);run=self.ref(data.get('md_simulation_id'),'polymer_md_reference');parents=[run['id']]
        require_use(self.ledger,parents,purpose);raw=self.artifacts.read(run['payload']['artifact_id'])
        if hashlib.sha256(raw).hexdigest()!=run['payload']['artifact_sha256']:raise ValueError('Frozen MD source bytes changed')
        source=json_bytes(raw);index=data.get('frame_index',-1)
        if isinstance(index,bool) or not isinstance(index,int) or not -len(source['frames'])<=index<len(source['frames']):raise ValueError('Choose a retained MD frame index')
        frame=source['frames'][index]
        request={'positions':frame['positions_sigma'],'cell':source['cell_sigma'],'pbc':source['pbc'],
            'cutoff':data.get('cutoff_sigma',1.2),'length_unit':'LJ_sigma','device':data.get('device','cpu')}
        response=self.invoke('analyze_atomistic_neighbors',request,parents,purpose,180)
        nature=derived_nature(self.ledger,parents);blob=self.blob(canonical(response).encode(),'alchemi-neighbor-graph.json',parents,purpose,nature)
        return self.retain('atomistic_neighbor_analysis',{'schema':'polyforge.atomistic_neighbor_analysis/0.1','status':response['status'],
            'md_simulation_id':run['id'],'material_id':run['payload'].get('material_id'),'source_frame_step':frame['step'],'source_time_tau':frame['time_tau'],
            'artifact_id':blob['id'],'backend':response['backend'],'device':response['device'],'length_unit':'LJ_sigma','cutoff_sigma':request['cutoff'],
            'directed_pair_count':response['directed_pair_count'],'validation':response['validation'],'engineering_property_inference':False,
            'input_digest':digest(data),'limitations':response['limitations'],**self.provenance(response)},parents+[blob['id']],purpose)

    def rows(self,rows):
        if not isinstance(rows,list) or not 1<=len(rows)<=4096:raise ValueError('Rheology datasets support1–4096 rows')
        ids=set();roles={};conditions={};counts={r:0 for r in ('train','validation','test')};censored=0;missing=0
        for row in rows:
            obj(row,'Rheology row')
            if set(row)-ROW_FIELDS-{'qualifier','reported_bound_Pa_s'} or not ROW_FIELDS<=set(row):raise ValueError('Rheology rows require exact identity, role, kelvin, inverse-second and Pa*s label fields')
            key=text(row['row_id'],'row_id',100);group=text(row['group_id'],'group_id',100);role=row['role']
            if key in ids:raise ValueError('Rheology row IDs must be distinct')
            ids.add(key)
            if role not in counts:raise ValueError('Frozen rheology roles must be train, validation or test')
            if group in roles and roles[group]!=role:raise ValueError('Rheology group crosses frozen roles')
            roles[group]=role;counts[role]+=1
            temp=number(row['temperature_K'],'temperature_K',True);shear=number(row['shear_rate_s1'],'shear_rate_s1',True)
            if not 1<=temp<=3000 or not 1e-9<=shear<=1e9:raise ValueError('Rheology condition outside supported domain')
            condition=(temp,shear)
            if condition in conditions and conditions[condition]!=role:raise ValueError('Duplicate rheology condition crosses frozen roles')
            conditions[condition]=role
            label=row['viscosity_Pa_s'];qualifier=row.get('qualifier','=' if label is not None else 'unreported')
            if qualifier not in {'=','<','>','unreported'}:raise ValueError('Unsupported viscosity qualifier')
            if qualifier in {'<','>'}:
                bound=number(row.get('reported_bound_Pa_s'),'reported_bound_Pa_s',True)
                if label is not None or not 1e-12<=bound<=1e15:raise ValueError('Censored viscosity needs a bounded report and a null point label')
                censored+=1
            elif 'reported_bound_Pa_s' in row:raise ValueError('A viscosity bound needs an explicit censor qualifier')
            if label is not None:
                value=number(label,'viscosity_Pa_s',True)
                if qualifier!='=' or not 1e-12<=value<=1e15:raise ValueError('Point viscosities must be bounded uncensored values')
            else:missing+=1
        return counts,roles,censored,missing

    def physics_card(self,key,parents,purpose):
        card=self.ref(key,'physics_model')
        if card['payload']['model_type']!='cross_wlf':raise ValueError('Rheology reference requires a Cross-WLF physics_model')
        parents.append(card['id']);parents[:]=dict.fromkeys(parents);require_use(self.ledger,parents,purpose)
        p,ranges=self.service.physics._validate(card['payload']);self.service.physics._sources(card['payload']['source_ids'])
        return card,p,ranges

    def evaluate_card(self,card,p,ranges,request):
        try:return self.service.physics._evaluate('evaluate_viscosity',request,card['payload'],p,ranges)['viscosity']['value']
        except (OverflowError,ZeroDivisionError) as exc:raise ValueError('Constitutive evaluation overflowed; revise the source parameter card and domain') from exc

    def build_dataset(self,data):
        allowed={'name','source_ids','material_id','model_id','curves','artifact_id','label_origin','purpose'}
        if set(data)-allowed:raise ValueError('Unsupported rheology dataset fields')
        purpose=self.purpose(data);parents,_=self.context(data)
        generated='model_id' in data
        if generated==('artifact_id' in data):raise ValueError('Choose one Cross-WLF model/curve reference or one retained rheology artifact')
        if generated:
            if 'label_origin' in data or 'artifact_id' in data:raise ValueError('Generated rheology origin is simulation_reference')
            card,p,ranges=self.physics_card(data['model_id'],parents,purpose);curves=data.get('curves');rows=[]
            if not isinstance(curves,list) or not 1<=len(curves)<=64:raise ValueError('Rheology needs1–64 declared temperature curves')
            for curve in curves:
                obj(curve,'Rheology curve')
                if set(curve)!={'group_id','role','temperature_K','shear_rates_s1'}:raise ValueError('Curves require group, frozen role, temperature and shear-rate grid')
                group=text(curve['group_id'],'curve group',80);rates=curve['shear_rates_s1']
                if not isinstance(rates,list) or not 1<=len(rates)<=64:raise ValueError('Curve needs1–64 explicit shear rates')
                for index,shear in enumerate(rates):
                    row={'row_id':group+':'+str(index),'group_id':group,'role':curve['role'],'temperature_K':curve['temperature_K'],
                        'shear_rate_s1':shear,'viscosity_Pa_s':None}
                    self.rows([row])
                    request={'model_id':card['id'],'temperature':{'value':row['temperature_K'],'unit':'K'},'shear_rate':{'value':shear,'unit':'1/s'}}
                    value=self.evaluate_card(card,p,ranges,request)
                    rows.append(dict(row,viscosity_Pa_s=value))
            origin='simulation_reference'
        else:
            if 'curves' in data:raise ValueError('Imported rheology binds original rows rather than generated curves')
            source=self.ref(data['artifact_id'],'evidence_artifact');parents.append(source['id']);require_use(self.ledger,parents,purpose)
            raw=self.artifacts.read(source['id'])
            if len(raw)>4*1024*1024:raise ValueError('Rheology source exceeds4MiB')
            dataset=obj(json_bytes(raw),'Rheology source')
            if set(dataset)!={'schema','rows'} or dataset['schema']!=DATASET:raise ValueError('Exact rheology dataset JSON schema required')
            rows=dataset['rows'];origin=data.get('label_origin')
            if origin not in {'reported','simulation_reference'}:raise ValueError('Imported rheology needs explicit reported or simulation_reference label_origin')
        counts,groups,censored,missing=self.rows(rows);dataset={'schema':DATASET,'rows':rows}
        nature=derived_nature(self.ledger,parents,default='simulation' if generated else 'reported')
        blob=self.blob(canonical(dataset).encode(),'rheology-dataset.json',parents,purpose,nature)
        return self.retain('rheology_dataset',{'schema':DATASET,'status':'retained','name':text(data.get('name'),'Rheology dataset name'),
            'material_id':data.get('material_id'),'model_id':data.get('model_id'),'source_ids':data['source_ids'],
            'dataset_artifact_id':blob['id'],'dataset_sha256':blob['payload']['sha256'],'row_count':len(rows),'role_counts':counts,
            'group_roles':groups,'censored_row_count':censored,'missing_point_label_count':missing,'label_origin':origin,
            'units':{'temperature':'K','shear_rate':'1/s','viscosity':'Pa*s'},'physics_revision':physics.REVISION if generated else None,
            'physics_implementation_sha256':hashlib.sha256(Path(physics.__file__).read_bytes()).hexdigest() if generated else None,
            'micro_to_macro_calibration_established':False,'input_digest':digest(data)},parents+[blob['id']],purpose,default='simulation' if generated else 'reported')

    def fit(self,data):
        if set(data)-{'dataset_id','model','device','max_test_log10_rmse','purpose'}:raise ValueError('Unsupported rheology fit fields')
        purpose=self.purpose(data);dataset=self.ref(data.get('dataset_id'),'rheology_dataset');parents=[dataset['id']]
        require_use(self.ledger,parents,purpose);raw=self.artifacts.read(dataset['payload']['dataset_artifact_id'])
        if hashlib.sha256(raw).hexdigest()!=dataset['payload']['dataset_sha256']:raise ValueError('Frozen rheology dataset bytes changed')
        fields=json_bytes(raw);self.rows(fields['rows'])
        # Censor bounds remain in the original dataset; they are never point targets.
        rows=[{key:deepcopy(row[key]) for key in ROW_FIELDS} for row in fields['rows']]
        request={'dataset':{'schema':DATASET,'rows':rows},'model':data.get('model',{}),'device':data.get('device','cpu'),
            'max_test_log10_rmse':data.get('max_test_log10_rmse',.1)}
        response=self.invoke('train_rheology',request,parents,purpose,600);nature=derived_nature(self.ledger,parents)
        weights=self.blob(canonical(response['model']).encode(),'physicsnemo-rheology-model.json',parents,purpose,nature)
        predictions=self.blob(canonical(response['predictions']).encode(),'physicsnemo-rheology-validation.json',parents,purpose,nature)
        return self.retain('rheology_surrogate',{'schema':'polyforge.rheology_surrogate/0.1','status':response['status'],
            'dataset_id':dataset['id'],'dataset_hash':dataset['hash'],'material_id':dataset['payload'].get('material_id'),
            'model_artifact_id':weights['id'],'model_sha256':weights['payload']['sha256'],'predictions_artifact_id':predictions['id'],
            'backend':'NVIDIA PhysicsNeMo FullyConnected','device':data.get('device','cpu'),'metrics':response['metrics'],
            'training':response['training'],'quality_gate':response['quality_gate'],'timing':response['timing'],
            'calibration_status':'not_established','point_label_transform':'Censor bounds remain retained; only uncensored point labels train the model.',
            'training_input_digest':digest(request),'input_digest':digest(data),'limitations':response['limitations'],**self.provenance(response)},
            parents+[weights['id'],predictions['id']],purpose,default='prediction')

    def predict(self,data):
        if set(data)-{'model_id','rows_artifact_id','device','purpose'}:raise ValueError('Unsupported rheology inference fields')
        purpose=self.purpose(data);model=self.ref(data.get('model_id'),'rheology_surrogate');source=self.ref(data.get('rows_artifact_id'),'evidence_artifact');parents=[model['id'],source['id']]
        require_use(self.ledger,parents,purpose)
        if model['payload']['status']!='validated_reference_surrogate':raise ValueError('Rheology inference requires a passing frozen reference gate')
        raw=self.artifacts.read(model['payload']['model_artifact_id'])
        if hashlib.sha256(raw).hexdigest()!=model['payload']['model_sha256']:raise ValueError('Frozen rheology model bytes changed')
        inputs=self.artifacts.read(source['id'])
        if len(inputs)>4*1024*1024:raise ValueError('Rheology inference source exceeds4MiB')
        inputs=json_bytes(inputs)
        if not isinstance(inputs,dict) or set(inputs)!={'rows'}:raise ValueError('Rheology inference source needs exact rows root')
        response=self.invoke('predict_rheology',{'model':json_bytes(raw),'rows':inputs['rows'],'device':data.get('device','cpu')},parents,purpose,180)
        nature=derived_nature(self.ledger,parents);blob=self.blob(canonical(response).encode(),'physicsnemo-rheology-predictions.json',parents,purpose,nature)
        return self.retain('rheology_predictions',{'schema':'polyforge.rheology_predictions/0.1','status':'predicted','model_id':model['id'],
            'material_id':model['payload'].get('material_id'),'rows_artifact_id':source['id'],'predictions_artifact_id':blob['id'],
            'calibration_status':'not_established','input_digest':digest(data),**self.provenance(response)},parents+[blob['id']],purpose,default='prediction')

    def channel(self,data):
        if set(data)-{'source_ids','material_id','parameters','purpose'}:raise ValueError('Unsupported non-Newtonian channel inputs')
        purpose=self.purpose(data);parents,_=self.context(data)
        response=self.invoke('check_rheology_channel',obj(data.get('parameters'),'Channel parameters'),parents,purpose,180)
        nature=derived_nature(self.ledger,parents);blob=self.blob(canonical(response).encode(),'power-law-channel-reference.json',parents,purpose,nature)
        return self.retain('rheology_channel_reference',{'schema':'polyforge.rheology_channel_reference/0.1','status':response['status'],
            'material_id':data.get('material_id'),'source_ids':data['source_ids'],'artifact_id':blob['id'],'backend':response['backend'],
            'device':response['device'],'parameters':response['parameters'],'validation':response['validation'],'units':response['units'],
            'flux':response['flux'],'input_digest':digest(data),'limitations':response['limitations'],**self.provenance(response)},parents+[blob['id']],purpose)

    def screen(self,data):
        if set(data)-{'proposal_id','assignments','operating_points','viscosity_window','purpose'}:raise ValueError('Unsupported candidate viscosity screening fields')
        purpose=self.purpose(data);proposal=self.ref(data.get('proposal_id'),'composite_design_proposal');parents=[proposal['id']]
        require_use(self.ledger,parents,purpose);assignments=data.get('assignments');points=data.get('operating_points');window=obj(data.get('viscosity_window'),'Viscosity window')
        if not isinstance(assignments,list) or len(assignments)>32 or not isinstance(points,list) or not 1<=len(points)<=16:raise ValueError('Screening supports up to32 explicit assignments and1–16 operating points')
        if set(window)!={'min_Pa_s','max_Pa_s'}:raise ValueError('Viscosity window requires explicit Pa*s limits')
        lo=number(window['min_Pa_s'],'min_Pa_s',True);hi=number(window['max_Pa_s'],'max_Pa_s',True)
        if lo>=hi or hi>1e15:raise ValueError('Viscosity window must be ordered and bounded')
        for point in points:
            if not isinstance(point,dict) or set(point)!={'temperature_K','shear_rate_s1'}:raise ValueError('Operating point requires explicit K and1/s')
            self.rows([dict(point,row_id='point',group_id='point',role='train',viscosity_Pa_s=None)])
        candidates=[c for c in proposal['payload']['candidates'] if c.get('definition_id')]
        if len(candidates)>32:raise ValueError('Candidate viscosity screening requires a frozen proposal of at most32 definitions')
        known={c['definition_id'] for c in candidates};bindings={}
        for assignment in assignments:
            if not isinstance(assignment,dict) or set(assignment)!={'definition_id','model_id','source_ids','rationale'}:raise ValueError('Each candidate/card assignment needs exact identities, source evidence and rationale')
            key=text(assignment['definition_id'],'Assigned definition ID')
            if key not in known or key in bindings:raise ValueError('Assignments must bind distinct definitions in the exact frozen proposal')
            text(assignment['rationale'],'Assignment rationale',4000)
            definition=self.ref(key,'material_definition');sources,_=self.context({'source_ids':assignment['source_ids']});parents.extend([definition['id'],*sources])
            card,p,ranges=self.physics_card(assignment['model_id'],parents,purpose);bindings[key]=(assignment,card,p,ranges)
        require_use(self.ledger,parents,purpose);results=[]
        for candidate in candidates:
            key=candidate['definition_id'];item={'candidate_id':candidate['candidate_id'],'definition_id':key,'formulation_id':candidate['formulation_id']}
            if key not in bindings:item.update(status='unresolved_rheology_assignment',point_results=[],passes_declared_viscosity_window=False)
            else:
                assignment,card,p,ranges=bindings[key];values=[];outside=False;numerical_failure=False
                for point in points:
                    request={'model_id':card['id'],'temperature':{'value':point['temperature_K'],'unit':'K'},'shear_rate':{'value':point['shear_rate_s1'],'unit':'1/s'}}
                    # Unsupported conditions remain explicit, without clipping to the card.
                    if not ranges['temperature'][0]<=point['temperature_K']<=ranges['temperature'][1] or not ranges['shear_rate'][0]<=point['shear_rate_s1']<=ranges['shear_rate'][1]:
                        values.append(dict(point,status='outside_card_domain',viscosity_Pa_s=None));outside=True;continue
                    try:value=self.evaluate_card(card,p,ranges,request)
                    except ValueError as exc:
                        values.append(dict(point,status='numerical_evaluation_failed',viscosity_Pa_s=None,error=str(exc)))
                        outside=True;numerical_failure=True;continue
                    values.append(dict(point,status='evaluated',viscosity_Pa_s=value,within_declared_window=lo<=value<=hi))
                passed=not outside and all(v.get('within_declared_window') for v in values)
                item.update(status='numerical_evaluation_failed' if numerical_failure else 'passes_declared_model_window' if passed else 'outside_declared_model_window',point_results=values,
                    passes_declared_viscosity_window=passed,assignment=assignment,model_hash=card['hash'],binding_status='caller_declared_unvalidated')
            results.append(item)
        return self.retain('rheology_candidate_screen',{'schema':'polyforge.rheology_candidate_screen/0.1','status':'research_screen_complete',
            'proposal_id':proposal['id'],'candidates':results,'viscosity_window':window,'operating_points':points,
            'passing_count':sum(r['passes_declared_viscosity_window'] for r in results),'unresolved_count':sum(r['status']=='unresolved_rheology_assignment' for r in results),
            'numerical_failure_count':sum(r['status']=='numerical_evaluation_failed' for r in results),
            'physics_revision':physics.REVISION,'input_digest':digest(data),'manufacturability_established':False,
            'micro_to_macro_calibration_established':False,'limitations':['Exact candidate/card assignments are source-linked unverified hypotheses, not mixture-property inference.',
                'A viscosity band alone does not establish filling, flash resistance, strength, warpage or process qualification. Lower viscosity can increase flash susceptibility.']},parents,purpose,default='prediction')

    def state(self):
        kinds=('polymer_md_reference','atomistic_neighbor_analysis','rheology_dataset','rheology_surrogate','rheology_predictions','rheology_channel_reference','rheology_candidate_screen')
        records=self.ledger.list()
        return {'schema':'polyforge.polymer_informatics_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in kinds},
            'physical_qualification_established':False,'micro_to_macro_calibration_established':False,'machine_write_enabled':False}

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Polymer informatics input'));canonical(data)
        methods={'run_polymer_md_reference':self.md,'analyze_atomistic_neighbors':self.neighbors,'build_rheology_dataset':self.build_dataset,
            'fit_rheology_surrogate':self.fit,'predict_rheology_surrogate':self.predict,'check_rheology_channel':self.channel,'screen_rheology_candidates':self.screen}
        if operation not in methods:raise ValueError('Unsupported polymer informatics operation')
        return methods[operation](data)
