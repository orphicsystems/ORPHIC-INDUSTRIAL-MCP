"""Isolated numeric polymer representations and reproducible baseline learners.

Only a fixed operation registry is executable. Models are portable numeric JSON;
matrix artifacts are bounded NPY without objects or pickle. All model outputs are
predictions, never physical observations or material/application qualification.
"""
import base64
from contextlib import redirect_stdout
from decimal import Decimal,ROUND_CEILING
import hashlib
from importlib.metadata import version
import io
import json
import math
from pathlib import Path
import sys

import numpy as np

from polyforge_molecular_screening import screen_molecular_candidates

REVISION='polyforge.materials_worker/0.2'
GROUPING_REVISION='rdkit.conservative_periodic_alias/0.1'
MODEL_SCHEMA='polyforge.materials_numeric_model/0.1'
MAX_ROWS=4096
MAX_FEATURES=4096
MAX_BYTES=64*1024*1024
MAX_WIRE=128*1024*1024
ROLES=('train','validation','calibration','test')


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def fields(value,allowed,name):
    obj(value,name)
    if set(value)-set(allowed):raise ValueError('Unsupported '+name+' fields: '+', '.join(sorted(set(value)-set(allowed))))


def number(value,name):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(name+' must be finite numeric data')
    return float(value)


def integer(value,name,minimum,maximum):
    if isinstance(value,bool) or not isinstance(value,int) or not minimum<=value<=maximum:raise ValueError(name+' is outside its integer budget')
    return value


def identity(value,name='row_id'):
    if not isinstance(value,str) or not value or len(value)>256:raise ValueError(name+' must be bounded nonempty text')
    return value


def row_ids(values,count=None):
    if not isinstance(values,list) or not 1<=len(values)<=MAX_ROWS:raise ValueError('row_ids require 1–4096 identifiers')
    result=[identity(value) for value in values]
    if len(set(result))!=len(result) or count is not None and len(result)!=count:raise ValueError('row_ids must be distinct and match the matrix')
    return result


def versions():
    return {name:version(name) for name in ('numpy','scipy','scikit-learn','rdkit','polyforge-materials-worker')}


def matrix_bytes(content):
    if not isinstance(content,bytes) or len(content)>MAX_BYTES:raise ValueError('Matrix bytes exceed 64 MiB')
    handle=io.BytesIO(content)
    try:
        fmt=np.lib.format.read_magic(handle)
        if fmt==(1,0):shape,fortran,dtype=np.lib.format.read_array_header_1_0(handle,max_header_size=4096)
        elif fmt==(2,0):shape,fortran,dtype=np.lib.format.read_array_header_2_0(handle,max_header_size=4096)
        else:raise ValueError('Only NPY v1/v2 are supported')
    except (ValueError,EOFError,TypeError) as exc:raise ValueError('Valid bounded numeric NPY required') from exc
    if len(shape)!=2 or any(isinstance(v,bool) or not isinstance(v,int) for v in shape) or not 1<=shape[0]<=MAX_ROWS or not 1<=shape[1]<=MAX_FEATURES or dtype.kind not in 'biuf' or dtype.itemsize>8:
        raise ValueError('Matrix shape/dtype outside numeric 4096×4096 budget')
    offset=handle.tell()
    if int(shape[0])*int(shape[1])*dtype.itemsize!=len(content)-offset:raise ValueError('Matrix body length differs from header')
    matrix=np.frombuffer(content,dtype=dtype,offset=offset).reshape(shape,order='F' if fortran else 'C')
    if np.isinf(matrix).any():raise ValueError('Matrix infinity is not a missing-feature encoding')
    return matrix


def decode_matrix(encoded):
    if not isinstance(encoded,str) or len(encoded)>MAX_BYTES*4//3+8:raise ValueError('Bounded base64 matrix required')
    try:raw=base64.b64decode(encoded,validate=True)
    except (ValueError,TypeError) as exc:raise ValueError('Invalid matrix base64') from exc
    return matrix_bytes(raw)


def encode_matrix(matrix):
    handle=io.BytesIO();np.save(handle,np.asarray(matrix,dtype=np.float32),allow_pickle=False);raw=handle.getvalue();matrix_bytes(raw)
    return {'format':'npy','dtype':'float32','shape':list(matrix.shape),'content_base64':base64.b64encode(raw).decode(),
            'missing_feature_encoding':'IEEE754 NaN; target missingness is separate JSON null'}


def grouping_alias(molecule):
    """Co-group possible boundary/map aliases without changing supplied identity.

    A three-unit closed supercell is a conservative grouping heuristic. It is not
    a minimal periodic repeat, a stereochemical boundary canonicalizer, or proof
    that two commercial polymers/grades are interchangeable.
    """
    from rdkit import Chem
    molecule=Chem.Mol(molecule)
    for atom in molecule.GetAtoms():atom.SetAtomMapNum(0)
    method='map_normalized_supplied_graph'
    graph=Chem.MolToSmiles(molecule,canonical=True,isomericSmiles=True)
    warnings=[]
    stars=[atom.GetIdx() for atom in molecule.GetAtoms() if atom.GetAtomicNum()==0]
    stereo=(any(atom.GetChiralTag()!=Chem.ChiralType.CHI_UNSPECIFIED for atom in molecule.GetAtoms())
            or any(bond.GetStereo()!=Chem.BondStereo.STEREONONE for bond in molecule.GetBonds()))
    if stereo:
        warnings.append('Explicit stereochemistry is preserved; periodic boundary equivalence is unresolved.')
    elif len(Chem.GetMolFrags(molecule))!=1 or len(stars)!=2 or any(molecule.GetAtomWithIdx(i).GetDegree()!=1 for i in stars):
        warnings.append('Cyclic alias grouping requires one connected graph with two degree-one wildcard ends; periodic equivalence is unresolved.')
    else:
        ends=[molecule.GetAtomWithIdx(i).GetNeighbors()[0].GetIdx() for i in stars]
        bonds=[molecule.GetBondBetweenAtoms(i,j).GetBondType() for i,j in zip(stars,ends)]
        if bonds[0]!=bonds[1]:
            warnings.append('Boundary bond types differ; periodic equivalence is unresolved.')
        else:
            try:
                size=molecule.GetNumAtoms();combined=Chem.Mol(molecule)
                for _ in range(2):combined=Chem.CombineMols(combined,molecule)
                closed=Chem.RWMol(combined)
                for copy in range(3):closed.AddBond(copy*size+ends[1],((copy+1)%3)*size+ends[0],bonds[0])
                for index in sorted((copy*size+i for copy in range(3) for i in stars),reverse=True):closed.RemoveAtom(index)
                Chem.SanitizeMol(closed)
                graph=Chem.MolToSmiles(closed,canonical=True,isomericSmiles=True)
                method='three_unit_cyclic_supercell'
            except Exception:
                warnings.append('The cyclic supercell could not be sanitized; periodic equivalence is unresolved.')
    key=hashlib.sha256((GROUPING_REVISION+'\n'+method+'\n'+graph).encode()).hexdigest()
    return {'grouping_alias_key':key,'grouping_alias_revision':GROUPING_REVISION,
            'grouping_alias_method':method,'grouping_warnings':warnings}


def canonicalize(data):
    from rdkit import Chem
    fields(data,{'rows','require_attachment_points'},'canonicalize')
    rows=data.get('rows');required=data.get('require_attachment_points',2)
    if required not in (None,2) or isinstance(required,bool):raise ValueError('Attachment-point requirement must be 2 or null')
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:raise ValueError('Canonicalization supports 1–4096 rows')
    row_ids([row.get('row_id') if isinstance(row,dict) else None for row in rows]);result=[]
    for row in rows:
        fields(row,{'row_id','smiles'},'canonical row');raw=row.get('smiles');warnings=[];canonical=None;points=None;valid=False;alias={
            'grouping_alias_key':None,'grouping_alias_revision':GROUPING_REVISION,'grouping_alias_method':None,'grouping_warnings':['Invalid supplied graph has no grouping alias.']}
        if not isinstance(raw,str) or not raw.strip() or len(raw)>4096:warnings.append('Missing or oversized SMILES')
        else:
            try:mol=Chem.MolFromSmiles(raw)
            except Exception:mol=None
            if mol is None:warnings.append('RDKit rejected the supplied structure')
            elif mol.GetNumAtoms()>512:warnings.append('Fragment exceeds 512 atoms')
            else:
                canonical=Chem.MolToSmiles(mol,canonical=True,isomericSmiles=True)
                points=sum(atom.GetAtomicNum()==0 for atom in mol.GetAtoms());valid=required is None or points==required
                if valid:alias=grouping_alias(mol)
                if not valid:warnings.append('Supplied repeat graph does not have the required two attachment points')
        result.append({'row_id':row['row_id'],'canonical_smiles':canonical,'valid':valid,'attachment_points':points,'warnings':warnings,**alias})
    return {'rows':result,'identity_revision':'rdkit.canonical_supplied_graph/0.2','grouping_revision':GROUPING_REVISION,'versions':versions(),
            'limitations':['Canonical supplied molecular graph identity is retained separately from conservative map/boundary grouping.',
                           'Cyclic grouping is a three-unit heuristic, not complete periodic-repeat canonicalization; different periodic lengths and stereochemical boundary cuts remain unresolved.',
                           'Neither supplied graph nor grouping establishes sequence, molecular-weight, grade or condition equivalence.']}


def represent(data):
    from rdkit import Chem,DataStructs
    from rdkit.Chem import Descriptors,rdFingerprintGenerator
    fields(data,{'rows','representation'},'represent');rows=data.get('rows');config=obj(data.get('representation'),'representation')
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:raise ValueError('Representation supports 1–4096 rows')
    keys=row_ids([r.get('row_id') if isinstance(r,dict) else None for r in rows]);molecules=[]
    for row in rows:
        fields(row,{'row_id','canonical_smiles'},'representation row');raw=row.get('canonical_smiles')
        if not isinstance(raw,str) or not raw or len(raw)>4096:raise ValueError('A valid bounded canonical structure is required')
        mol=Chem.MolFromSmiles(raw)
        if mol is None or mol.GetNumAtoms()>512:raise ValueError('Representation requires a valid fragment within 512 atoms')
        molecules.append(mol)
    if config.get('kind')=='morgan':
        fields(config,{'kind','radius','n_bits'},'Morgan configuration')
        radius=integer(config.get('radius',2),'radius',0,4);bits=integer(config.get('n_bits',2048),'n_bits',32,4096)
        if bits%8:raise ValueError('Morgan width must be divisible by 8')
        generator=rdFingerprintGenerator.GetMorganGenerator(radius=radius,fpSize=bits,includeChirality=True)
        matrix=np.zeros((len(rows),bits),dtype=np.float32)
        for index,mol in enumerate(molecules):DataStructs.ConvertToNumpyArray(generator.GetFingerprint(mol),matrix[index])
        names=[f'morgan_{index}' for index in range(bits)];config={'kind':'morgan','radius':radius,'n_bits':bits,'include_chirality':True}
    elif config.get('kind')=='rdkit':
        fields(config,{'kind','names'},'RDKit descriptor configuration')
        calculators=dict(Descriptors.descList)
        names=config.get('names',['MolWt','TPSA','NumHDonors','NumHAcceptors','NumRotatableBonds','FractionCSP3','RingCount','MolLogP'])
        if not isinstance(names,list) or not 1<=len(names)<=MAX_FEATURES or len(set(names))!=len(names) or any(name not in calculators for name in names):raise ValueError('Choose distinct registered RDKit descriptor names')
        matrix=np.full((len(rows),len(names)),np.nan,dtype=np.float32)
        for i,mol in enumerate(molecules):
            for j,name in enumerate(names):
                try:value=float(calculators[name](mol))
                except Exception:continue
                if math.isfinite(value) and abs(value)<=np.finfo(np.float32).max:matrix[i,j]=value
        config={'kind':'rdkit','names':names}
    else:raise ValueError('Representation kind must be morgan or rdkit')
    return {'row_ids':keys,'feature_names':names,'representation':config,'matrix':encode_matrix(matrix),
            'missing_feature_counts':np.isnan(matrix).sum(axis=0).tolist(),'versions':versions(),
            'limitations':['Repeat-fragment representation is not bulk morphology, formulation, weathering or process evidence.']}


def inspect_matrix(data):
    fields(data,{'matrix_content'},'inspect_matrix');matrix=decode_matrix(data.get('matrix_content'))
    return {'shape':list(matrix.shape),'dtype':str(matrix.dtype),'missing_features':int(np.isnan(matrix).sum()),'finite_values':int(np.isfinite(matrix).sum())}


def labels(values,count,name):
    if not isinstance(values,list) or len(values)!=count:raise ValueError(name+' must align with row_ids')
    return np.asarray([np.nan if value is None else number(value,name) for value in values],dtype=float)


def partitions(data,keys):
    supplied=obj(data.get('roles'),'roles');fields(supplied,ROLES,'roles');groups=obj(data.get('groups'),'groups')
    if set(groups)!=set(keys):raise ValueError('One explicit group is required for every representation row')
    for value in groups.values():identity(value,'group')
    assignment={};group_roles={}
    for role in ROLES:
        values=supplied.get(role,[])
        if not isinstance(values,list) or len(set(values))!=len(values):raise ValueError('Role rows must be distinct identifiers')
        for key in values:
            if key not in groups or key in assignment:raise ValueError('Every role row must be known and assigned once')
            group=groups[key]
            if group in group_roles and group_roles[group]!=role:raise ValueError('A group cannot cross train/validation/calibration/test roles')
            group_roles[group]=role;assignment[key]=role
    if set(assignment)!=set(keys):raise ValueError('Every representation row needs exactly one role')
    return assignment,groups


def preprocess_fit(matrix,selected):
    subset=np.asarray(matrix[selected],dtype=float);kept=np.flatnonzero(np.any(np.isfinite(subset),axis=0))
    medians=np.asarray([np.median(subset[np.isfinite(subset[:,j]),j]) for j in kept],dtype=float)
    chosen=subset[:,kept];chosen=np.where(np.isnan(chosen),medians,chosen)
    means=np.mean(chosen,axis=0);scales=np.std(chosen,axis=0);scales=np.where(scales>0,scales,1.)
    return {'kept_indices':kept.tolist(),'medians':medians.tolist(),'means':means.tolist(),'scales':scales.tolist(),
            'train_min':np.min(chosen,axis=0).tolist(),'train_max':np.max(chosen,axis=0).tolist()}


def preprocess(matrix,settings):
    chosen=np.asarray(matrix[:,settings['kept_indices']],dtype=float)
    chosen=np.where(np.isnan(chosen),np.asarray(settings['medians']),chosen)
    result=(chosen-np.asarray(settings['means']))/np.asarray(settings['scales'])
    if not np.isfinite(result).all():raise ValueError('Preprocessed matrix is not finite')
    return result


def metrics(keys,truth,predictions,assignment,groups,quantile):
    result={}
    for role in ROLES:
        indices=[i for i,key in enumerate(keys) if assignment[key]==role and np.isfinite(truth[i]) and np.isfinite(predictions[i])]
        if not indices:result[role]={'count':0,'group_count':0,'mae':None,'rmse':None,'r2':None,'group_balanced_mae':None,'coverage':None,'group_coverage':None};continue
        actual=truth[indices];pred=predictions[indices];error=pred-actual;denominator=float(np.sum((actual-np.mean(actual))**2));by_group={}
        for i,e in zip(indices,error):by_group.setdefault(groups[keys[i]],[]).append(float(abs(e)))
        result[role]={'count':len(indices),'group_count':len(by_group),'mae':float(np.mean(np.abs(error))),
            'rmse':float(np.sqrt(np.mean(error**2))),'r2':None if len(indices)<2 or denominator==0 else float(1-np.sum(error**2)/denominator),
            'group_balanced_mae':float(np.mean([np.mean(values) for values in by_group.values()])),
            'coverage':None if quantile is None else float(np.mean(np.abs(error)<=quantile)),
            'group_coverage':None if quantile is None else float(np.mean([max(values)<=quantile for values in by_group.values()]))}
    return result


def fit_model(data):
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import Ridge
    fields(data,{'matrix_content','row_ids','labels','roles','groups','model','alpha','baseline_values'},'fit_model')
    matrix=decode_matrix(data.get('matrix_content'));keys=row_ids(data.get('row_ids'),matrix.shape[0]);truth=labels(data.get('labels'),len(keys),'labels')
    assignment,groups=partitions(data,keys);config=obj(data.get('model'),'model configuration')
    kind=config.get('kind');seed=integer(config.get('seed',42),'seed',0,2**31-1)
    if kind not in {'mean','ridge','random_forest'}:raise ValueError('Learner must be mean, ridge or random_forest')
    fields(config,{'kind','seed'}|({'alpha','fit_intercept'} if kind=='ridge' else {'n_estimators','max_depth','min_samples_leaf'} if kind=='random_forest' else set()),'model configuration')
    baseline=labels(data['baseline_values'],len(keys),'baseline_values') if 'baseline_values' in data else None
    with np.errstate(over='ignore',invalid='ignore'):response=truth if baseline is None else truth-baseline
    if np.isinf(response).any():raise ValueError('Residual labels exceed the finite numeric range')
    selected=np.asarray([i for i,key in enumerate(keys) if assignment[key]=='train' and np.isfinite(response[i])],dtype=int)
    if len(selected)<3:raise ValueError('A learner needs at least three labelled training rows with a baseline when residual fitting')
    settings=preprocess_fit(matrix,selected);x=preprocess(matrix,settings);y=response[selected]
    if kind!='mean' and not settings['kept_indices']:raise ValueError('No feature has an observed training value')
    if kind=='mean':fitted={'intercept':float(np.mean(y))};normalized={'kind':kind,'seed':seed}
    elif kind=='ridge':
        alpha=number(config.get('alpha',1.),'Ridge alpha');intercept=config.get('fit_intercept',True)
        if alpha<0 or alpha>1e9 or not isinstance(intercept,bool):raise ValueError('Invalid Ridge alpha/intercept')
        estimator=Ridge(alpha=alpha,fit_intercept=intercept,solver='svd');estimator.fit(x[selected],y)
        fitted={'coefficients':estimator.coef_.tolist(),'intercept':float(estimator.intercept_)};normalized={'kind':kind,'seed':seed,'alpha':alpha,'fit_intercept':intercept}
    else:
        count=integer(config.get('n_estimators',32),'n_estimators',1,64);depth=integer(config.get('max_depth',8),'max_depth',1,12);leaf=integer(config.get('min_samples_leaf',2),'min_samples_leaf',1,32)
        estimator=RandomForestRegressor(n_estimators=count,max_depth=depth,min_samples_leaf=leaf,random_state=seed,n_jobs=1);estimator.fit(x[selected],y)
        fitted={'trees':[{'children_left':tree.tree_.children_left.tolist(),'children_right':tree.tree_.children_right.tolist(),
             'feature':tree.tree_.feature.tolist(),'threshold':tree.tree_.threshold.tolist(),'value':tree.tree_.value[:,0,0].tolist()} for tree in estimator.estimators_]}
        normalized={'kind':kind,'seed':seed,'n_estimators':count,'max_depth':depth,'min_samples_leaf':leaf}
    alpha=number(data.get('alpha',.2),'Conformal alpha')
    if not 0<alpha<1:raise ValueError('Conformal alpha must lie strictly between zero and one')
    model={'schema':MODEL_SCHEMA,'kind':kind,'input_features':int(matrix.shape[1]),'preprocessing':settings,'parameters':normalized,'fitted':fitted,
           'residual':baseline is not None,'conformal':None,'versions':versions(),
           'training':{'row_ids':[keys[i] for i in selected],'groups':sorted({groups[keys[i]] for i in selected}),
             'preprocessing_fit_row_ids':[keys[i] for i in selected],'dropped_feature_indices':[i for i in range(matrix.shape[1]) if i not in settings['kept_indices']]}}
    raw=predict_numeric(model,matrix)
    reference=np.full(len(keys),np.mean(y)) if kind=='mean' else estimator.predict(x)
    replay_error=float(np.max(np.abs(raw-reference)))
    if not np.allclose(raw,reference,rtol=1e-10,atol=1e-10):raise ValueError('Portable numeric replay differs from the fitted library model')
    with np.errstate(over='ignore',invalid='ignore'):predicted=raw if baseline is None else raw+baseline
    if np.isinf(predicted).any():raise ValueError('Combined predictions exceed the finite numeric range')
    scores={}
    for i,key in enumerate(keys):
        if assignment[key]=='calibration' and np.isfinite(truth[i]) and np.isfinite(predicted[i]):scores.setdefault(groups[key],[]).append(float(abs(truth[i]-predicted[i])))
    maximum=sorted(max(values) for values in scores.values());rank=int(((Decimal(len(maximum))+1)*(1-Decimal(str(alpha)))).to_integral_value(rounding=ROUND_CEILING))
    quantile=maximum[rank-1] if 1<=rank<=len(maximum) else None
    calibration={'alpha':alpha,'unit':'group','method':'split_conformal_max_absolute_residual','group_count':len(maximum),'rank':rank,'quantile':quantile,
        'reason':None if quantile is not None else 'Insufficient independent calibration groups for the requested finite-sample quantile',
        'assumptions':'Exchangeable independent groups; no guarantee for domain shift or application qualification.'}
    model['conformal']=calibration
    rows=prediction_rows(model,matrix,keys,raw,baseline)
    for i,row in enumerate(rows):row.update(role=assignment[keys[i]],y_true=None if not np.isfinite(truth[i]) else float(truth[i]))
    return {'status':'fitted','model':model,'predictions':rows,'metrics':metrics(keys,truth,predicted,assignment,groups,quantile),
            'baseline_metrics':None if baseline is None else metrics(keys,truth,baseline,assignment,groups,None),
            'calibration':calibration,'training':model['training'],'portability_check':{'max_absolute_error':replay_error,'reference':'actual fitted learner prediction'},'versions':versions(),
            'limitations':['Point estimates and split-conformal intervals depend on the declared grouping/population assumptions.',
                           'Missing target values are excluded; feature preprocessing uses only labelled training rows.',
                           'No model output is a physical observation, material approval or manufacturing release.']}


def validate_model(model,width):
    fields(model,{'schema','kind','input_features','preprocessing','parameters','fitted','residual','conformal','versions','training'},'numeric model')
    if model.get('schema')!=MODEL_SCHEMA or model.get('kind') not in {'mean','ridge','random_forest'} or not isinstance(model.get('residual'),bool):raise ValueError('Unsupported portable numeric model')
    integer(model.get('input_features'),'input_features',1,MAX_FEATURES)
    if model['input_features']!=width:raise ValueError('Model feature width differs from its fitted representation')
    settings=obj(model.get('preprocessing'),'preprocessing');fields(settings,{'kept_indices','medians','means','scales','train_min','train_max'},'preprocessing')
    kept=settings.get('kept_indices')
    if not isinstance(kept,list) or any(isinstance(v,bool) or not isinstance(v,int) or not 0<=v<width for v in kept) or kept!=sorted(set(kept)):raise ValueError('Invalid fitted feature selectors')
    for name in ('medians','means','scales','train_min','train_max'):
        values=settings.get(name)
        if not isinstance(values,list) or len(values)!=len(kept):raise ValueError('Preprocessing arrays must match the retained features')
        for value in values:number(value,'Fitted '+name)
    if any(value<=0 for value in settings['scales']) or any(lo>hi for lo,hi in zip(settings['train_min'],settings['train_max'])):raise ValueError('Invalid fitted scaling/domain bounds')
    fitted=obj(model.get('fitted'),'fitted numeric parameters')
    if model['kind']=='mean':fields(fitted,{'intercept'},'mean');number(fitted.get('intercept'),'intercept')
    elif model['kind']=='ridge':
        fields(fitted,{'coefficients','intercept'},'ridge');number(fitted.get('intercept'),'intercept');coeff=fitted.get('coefficients')
        if not isinstance(coeff,list) or len(coeff)!=len(kept):raise ValueError('Ridge coefficients differ from retained feature width')
        for value in coeff:number(value,'Ridge coefficient')
    else:
        fields(fitted,{'trees'},'forest');trees=fitted.get('trees')
        if not isinstance(trees,list) or not 1<=len(trees)<=64 or not kept:raise ValueError('Invalid numeric forest')
        for tree in trees:
            fields(tree,{'children_left','children_right','feature','threshold','value'},'tree');count=len(tree.get('feature',[]))
            if not 1<=count<=8191 or any(not isinstance(tree.get(key),list) or len(tree[key])!=count for key in ('children_left','children_right','feature','threshold','value')):raise ValueError('Invalid bounded tree arrays')
            for i,(left,right,feature,threshold,value) in enumerate(zip(tree['children_left'],tree['children_right'],tree['feature'],tree['threshold'],tree['value'])):
                if any(isinstance(v,bool) or not isinstance(v,int) for v in (left,right,feature)):raise ValueError('Tree indexes must be integers')
                number(threshold,'threshold');number(value,'tree value')
                if left==-1 and right==-1:
                    if feature!=-2:raise ValueError('Invalid leaf feature marker')
                elif not i<left<count or not i<right<count or not 0<=feature<len(kept):raise ValueError('Tree must be acyclic with valid feature and child indexes')
    calibration=model.get('conformal')
    if calibration is not None:
        obj(calibration,'calibration');quantile=calibration.get('quantile')
        if quantile is not None and number(quantile,'Conformal quantile')<0:raise ValueError('Negative conformal radius')
    return model


def predict_numeric(model,matrix):
    validate_model(model,matrix.shape[1]);x=preprocess(matrix,model['preprocessing']);fitted=model['fitted']
    if model['kind']=='mean':result=np.full(matrix.shape[0],fitted['intercept'],dtype=float)
    elif model['kind']=='ridge':result=x@np.asarray(fitted['coefficients'])+fitted['intercept']
    else:
        x=np.asarray(x,dtype=np.float32);outputs=[]
        for tree in fitted['trees']:
            pred=[]
            for row in x:
                node=0
                for _ in range(len(tree['feature'])):
                    if tree['children_left'][node]==-1:break
                    # sklearn casts X to float32, then compares the scalar as a
                    # double with its stored double threshold. NumPy 2 scalar
                    # promotion can otherwise round that threshold to float32.
                    node=tree['children_left'][node] if float(row[tree['feature'][node]])<=tree['threshold'][node] else tree['children_right'][node]
                pred.append(tree['value'][node])
            outputs.append(pred)
        result=np.mean(np.asarray(outputs,dtype=float),axis=0)
    if not np.isfinite(result).all():raise ValueError('Model returned nonfinite predictions')
    return result


def prediction_rows(model,matrix,keys,raw,baseline):
    quantile=(model.get('conformal') or {}).get('quantile');settings=model['preprocessing'];chosen=np.asarray(matrix[:,settings['kept_indices']],dtype=float);result=[]
    for i,key in enumerate(keys):
        base=None if baseline is None or not np.isfinite(baseline[i]) else float(baseline[i]);prediction=float(raw[i]) if baseline is None else (None if base is None else float(raw[i]+base))
        if prediction is not None and not math.isfinite(prediction):raise ValueError('Combined prediction is not finite')
        missing=int(np.isnan(chosen[i]).sum());inside=not missing and bool(np.all(chosen[i]>=np.asarray(settings['train_min'])) and np.all(chosen[i]<=np.asarray(settings['train_max'])))
        row={'row_id':key,'prediction':prediction,'lower_bound':None if prediction is None or quantile is None else prediction-quantile,
             'upper_bound':None if prediction is None or quantile is None else prediction+quantile,'in_training_range':inside,'missing_feature_count':missing}
        if baseline is not None:row.update(baseline=base,residual_prediction=float(raw[i]))
        result.append(row)
    return result


def predict_model(data):
    fields(data,{'model','matrix_content','row_ids','baseline_values'},'predict_model');matrix=decode_matrix(data.get('matrix_content'));keys=row_ids(data.get('row_ids'),matrix.shape[0]);model=obj(data.get('model'),'model')
    validate_model(model,matrix.shape[1])
    if model['residual'] and 'baseline_values' not in data:raise ValueError('Residual prediction requires an explicit aligned baseline')
    if not model['residual'] and 'baseline_values' in data:raise ValueError('A direct model cannot silently become a residual model')
    baseline=labels(data['baseline_values'],len(keys),'baseline_values') if model['residual'] else None
    raw=predict_numeric(model,matrix)
    return {'predictions':prediction_rows(model,matrix,keys,raw,baseline),'calibration':model.get('conformal'),'versions':versions()}


def probe(data):
    if data:raise ValueError('Probe takes no model instructions')
    return {'versions':versions(),'module_path':str(Path(__file__).resolve()),'operations':sorted(OPERATIONS),'matrix_limits':{'rows':MAX_ROWS,'features':MAX_FEATURES,'bytes':MAX_BYTES},
            'model_kinds':['mean','ridge','random_forest'],'qualification':'NOT_QUALIFIED'}


OPERATIONS={'probe':probe,'canonicalize':canonicalize,'represent':represent,'inspect_matrix':inspect_matrix,'fit_model':fit_model,'predict_model':predict_model,
            'screen_molecular_candidates':screen_molecular_candidates}


def main():
    try:
        raw=sys.stdin.buffer.read(MAX_WIRE+1)
        if len(raw)>MAX_WIRE:raise ValueError('Materials worker request exceeds 128 MiB')
        request=json.loads(raw,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite JSON number')))
        if not isinstance(request,dict) or set(request)!={'operation','input'} or request['operation'] not in OPERATIONS:raise ValueError('Registered materials operation and input are required')
        data=obj(request['input'],'input')
        with redirect_stdout(sys.stderr):result=OPERATIONS[request['operation']](data)
        result.update(worker_revision=REVISION,worker_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        encoded=json.dumps({'ok':True,'result':result},allow_nan=False,separators=(',',':')).encode()
        if len(encoded)>MAX_WIRE:raise ValueError('Materials worker output exceeds 128 MiB')
        sys.stdout.buffer.write(encoded+b'\n')
    except Exception as exc:
        print(json.dumps({'ok':False,'error':str(exc),'error_type':type(exc).__name__},allow_nan=False));raise SystemExit(1)


if __name__=='__main__':main()
