"""Audited external material datasets and immutable grouped benchmark splits.

External literature tables stay reported evidence. A parsed repeat graph is not a
commercial grade, an authenticated source, or an application-qualified material.
Unknown context and missing labels are retained without fabricated replacements.
"""
from collections import defaultdict
from copy import deepcopy
import csv
import hashlib
import io
import json
import math
import random
import re

from .ledger import canonical,digest
from .materials import require_use,derived_nature

KINDS=frozenset()
OPERATIONS=frozenset({'import_benchmark_dataset','reconcile_benchmark_dataset','create_benchmark_split'})
REVISION='polyforge.benchmark_data/0.2'
MAX_ROWS=4096
MISSING={'','na','n/a','nan','null','none','-'}
UNITS=(
    {'K':1.,'C':1.,'degC':1.,'°C':1.},
    {'MPa':1.,'Pa':1e-6,'kPa':1e-3,'GPa':1000.},
    {'fraction':1.,'1':1.,'%':.01,'percent':.01},
    {'kg/m3':1.,'kg/m^3':1.,'g/cm3':1000.,'g/cm^3':1000.},
    {'S/m':1.,'S/cm':100.,'mS/cm':.1},
    {'m2/s':1.,'m^2/s':1.,'cm2/s':1e-4,'cm^2/s':1e-4},
    {'h':1.,'hour':1.,'s':1/3600.,'day':24.},
    {'g/mol':1.,'Da':1.},
)
IDENTITY_REVISION='rdkit.canonical_supplied_repeat_graph/0.2'
GROUPING_REVISION='rdkit.conservative_periodic_alias/0.1'
GROUPING_FIELDS=('grouping_alias_key','grouping_alias_revision','grouping_alias_method','grouping_warnings')


def obj(value,name):
    if not isinstance(value,dict):raise ValueError(name+' must be an object')
    return value


def text(value,name,limit=2000):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:raise ValueError(name+' requires bounded nonempty text')
    return value


def identifiers(value,name,required=False,limit=256):
    if not isinstance(value,list) or len(value)>limit or required and not value or any(not isinstance(v,str) or not v for v in value) or len(set(value))!=len(value):
        raise ValueError(name+' requires bounded distinct identifiers')
    return value


def quantity(value,source,target):
    number=float(value)
    if not math.isfinite(number):raise ValueError('Quantity must be finite')
    text(source,'source unit',80);text(target,'target unit',80)
    if source==target:return number
    for group in UNITS:
        if source in group and target in group:
            if 'K' in group:return number+(273.15 if source!='K' else 0)-(273.15 if target!='K' else 0)
            result=number*group[source]/group[target]
            if not math.isfinite(result):raise ValueError('Converted quantity is not finite')
            return result
    raise ValueError('Unsupported or incompatible benchmark quantity conversion')


def missing(value):return value is None or str(value).strip().lower() in MISSING


def source_key(value):
    if missing(value):return None
    value=text(str(value).strip(),'Source identity',2000)
    match=re.fullmatch(r'(?:(?:https?://(?:dx\.)?doi\.org/)|(?:doi:\s*))?(10\.\d{4,9}/\S+)',value,re.IGNORECASE)
    return 'doi:'+match.group(1).casefold() if match else value


class BenchmarkData:
    def __init__(self,ledger,artifacts,worker=None):
        self.ledger=ledger;self.artifacts=artifacts
        if worker is None:
            from .ml_worker import MaterialsWorker
            worker=MaterialsWorker()
        self.worker=worker

    def ref(self,key,kind=None):
        record=self.ledger.get(text(key,'Record ID'))
        if kind and record['kind']!=kind:raise ValueError('Benchmark reference must be '+kind)
        return record

    def sources(self,values):
        values=identifiers(values,'source_ids',True,64)
        for key in values:
            if self.ref(key)['kind'] not in {'source','evidence_artifact','claim'}:raise ValueError('Benchmark sources require retained evidence')
        return values

    def _canonical(self,rows):
        result=self.worker.call('canonicalize',{'rows':rows,'require_attachment_points':2})
        supplied=result.get('rows')
        if not isinstance(supplied,list) or {r.get('row_id') for r in supplied}!={r['row_id'] for r in rows} or len(supplied)!=len(rows):
            raise ValueError('Canonical worker returned mismatched row identities')
        return {r['row_id']:r for r in supplied},result

    def _column_value(self,row,spec):
        if isinstance(spec,str):spec={'column':spec}
        obj(spec,'Condition mapping')
        if set(spec)-{'column','source_unit','unit','quantity_kind'}:raise ValueError('Unsupported condition mapping')
        column=text(spec.get('column'),'Condition column',200)
        if column not in row:raise ValueError('Unknown condition column: '+column)
        value=row[column]
        if missing(value):return None
        if 'unit' in spec:
            unit=text(spec['unit'],'Condition unit',80)
            normalized=quantity(value,spec.get('source_unit',unit),unit)
            return {'value':normalized,'unit':unit,'quantity_kind':spec.get('quantity_kind','absolute_temperature' if unit in {'C','K','degC','°C'} else 'generic')}
        return str(value).strip()

    def import_dataset(self,data):
        allowed={'artifact_id','name','smiles_column','name_column','properties','source_column','family_column','condition_columns','context_columns','identity_references','source_ids','purpose'}
        if set(data)-allowed:raise ValueError('Unsupported benchmark import fields')
        artifact=self.ref(data.get('artifact_id'),'evidence_artifact');sources=self.sources(data.get('source_ids',[]));parents=[artifact['id'],*sources]
        purpose=data.get('purpose','research');require_use(self.ledger,parents,purpose)
        content=self.artifacts.read(artifact['id'])
        if len(content)>8*1024*1024:raise ValueError('Benchmark CSV exceeds the 8 MiB import budget')
        try:
            reader=csv.DictReader(io.StringIO(content.decode('utf-8-sig'),newline=''));columns=reader.fieldnames
            if not columns or len(columns)>128 or len(columns)!=len(set(columns)):raise ValueError('CSV requires distinct bounded column names')
            raw=list(reader)
        except (UnicodeError,csv.Error) as exc:raise ValueError('Valid UTF-8 CSV required') from exc
        if not 1<=len(raw)<=MAX_ROWS or any(None in r or any(v is None for v in r.values()) for r in raw):raise ValueError('CSV requires 1–4096 complete-width rows')
        smiles_column=text(data.get('smiles_column'),'smiles_column',200)
        for field in ('smiles_column','name_column','source_column','family_column'):
            if data.get(field) is not None and data[field] not in columns:raise ValueError('Unknown mapped column: '+str(data[field]))
        mappings={**obj(data.get('condition_columns',{}),'condition_columns'),**obj(data.get('context_columns',{}),'context_columns')}
        if set(data.get('condition_columns',{}))&set(data.get('context_columns',{})):raise ValueError('Condition and context names must be distinct')
        properties=data.get('properties')
        if not isinstance(properties,list) or not 1<=len(properties)<=32:raise ValueError('Import requires 1–32 explicit properties')
        properties=deepcopy(properties);seen=set()
        for prop in properties:
            obj(prop,'Property mapping')
            if set(prop)-{'name','column','unit','source_unit','origin','method','method_column','condition_columns'}:raise ValueError('Unsupported property mapping fields')
            name=text(prop.get('name'),'Property name',100)
            if name in seen:raise ValueError('Property names must be unique')
            seen.add(name)
            if prop.get('column') not in columns:raise ValueError('Unknown property column')
            text(prop.get('unit'),'Property unit',80);prop.setdefault('source_unit',prop['unit']);quantity(0,prop['source_unit'],prop['unit'])
            if prop.get('origin') not in {'reported','simulation','synthetic'}:raise ValueError('External labels require reported, simulation or synthetic origin, never local physical observations')
            if prop.get('method') is not None:text(prop['method'],'Declared method')
            if prop.get('method_column') is not None and prop['method_column'] not in columns:raise ValueError('Unknown method column')
            if 'method' in prop and 'method_column' in prop:raise ValueError('Choose a method declaration or method column')
            obj(prop.get('condition_columns',{}),'Property condition_columns')
        prefix=artifact['payload']['sha256'][:16]
        canonical_rows,worker_result=self._canonical([{'row_id':f'{prefix}:{i+2}','smiles':r[smiles_column]} for i,r in enumerate(raw)])
        references=data.get('identity_references',[]);expected={}
        if not isinstance(references,list) or len(references)>64:raise ValueError('Identity reference budget exceeded')
        if references:
            for ref in references:
                obj(ref,'Identity reference')
                if set(ref)!={'name','smiles','source_id'}:raise ValueError('Identity references need name, smiles and source_id')
                text(ref['name'],'Reference name');text(ref['smiles'],'Reference SMILES');parents.extend(self.sources([ref['source_id']]))
                key=ref['name'].casefold().strip()
                if key in expected:raise ValueError('Duplicate identity reference name')
                expected[key]=ref
            checked,_=self._canonical([{'row_id':key,'smiles':ref['smiles']} for key,ref in expected.items()])
            if any(not r.get('valid') for r in checked.values()):raise ValueError('An identity reference is chemically invalid')
            expected={key:checked[key]['canonical_smiles'] for key in expected}
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)
        rows=[]
        for index,row in enumerate(raw,2):
            row_id=f'{prefix}:{index}';chem=canonical_rows[row_id];structure=chem.get('canonical_smiles');valid=chem.get('valid') is True and isinstance(structure,str)
            conditions={key:self._column_value(row,spec) for key,spec in mappings.items()}
            name=None if data.get('name_column') is None else row[data['name_column']]
            issues=[];identity_status='valid' if valid else 'invalid'
            if not valid:issues.append({'code':'invalid_polymer_identity','property':None,'detail':chem.get('warnings',[])})
            if name and name.casefold().strip() in expected and structure!=expected[name.casefold().strip()]:
                identity_status='quarantined';issues.append({'code':'name_structure_mismatch','property':None,'detail':'Explicit source-backed name/structure reference disagrees'})
            labels={}
            for prop in properties:
                value=None;status='missing';raw_value=row[prop['column']]
                if not missing(raw_value):
                    try:value=quantity(raw_value,prop['source_unit'],prop['unit']);status='usable'
                    except (ValueError,TypeError,OverflowError):
                        status='quarantined';issues.append({'code':'invalid_property_value','property':prop['name'],'detail':raw_value})
                condition=deepcopy(conditions);condition.update({key:self._column_value(row,spec) for key,spec in prop.get('condition_columns',{}).items()})
                method=row[prop['method_column']] if prop.get('method_column') else prop.get('method')
                labels[prop['name']]={'value':value,'raw_value':raw_value,'unit':prop['unit'],'origin':prop['origin'],'status':status,
                    'method':None if missing(method) else method,'conditions':condition}
            rows.append({'row_id':row_id,'source_row':index,'name':name,'raw_smiles':row[smiles_column],
                'canonical_smiles':structure if valid else None,'identity_key':digest({'revision':IDENTITY_REVISION,'smiles':structure}) if valid else None,'identity_revision':IDENTITY_REVISION,
                **{field:deepcopy(chem.get(field)) for field in GROUPING_FIELDS},
                'identity_status':identity_status,'source_group':source_key(row[data['source_column']]) if data.get('source_column') else None,
                'raw_source_group':row[data['source_column']] if data.get('source_column') else None,
                'family':None if not data.get('family_column') or missing(row[data['family_column']]) else row[data['family_column']].strip(),
                'conditions':conditions,'labels':labels,'issues':issues})
        self.audit_rows(rows,properties)
        payload={'name':text(data.get('name'),'Dataset name'),'raw_artifact_id':artifact['id'],'raw_sha256':artifact['payload']['sha256'],
            'source_ids':sources,'properties':properties,'column_mapping':{k:deepcopy(data[k]) for k in allowed if k.endswith('_column') or k.endswith('_columns') if k in data},
            'identity_revision':IDENTITY_REVISION,'grouping_revision':worker_result.get('grouping_revision'),
            'identity_worker':{k:worker_result.get(k) for k in ('versions','identity_revision','grouping_revision','worker_revision','worker_code_sha256')},
            'identity_grouping_limitations':deepcopy(worker_result.get('limitations',[])),
            'declared_identity_references':references,'purpose':purpose,'revision_actor':None,'revision_reason':None,
            'interpretation':'External benchmark/claims; source strings, repeat graphs and unknown context are not authenticated grade or physical qualification evidence.'}
        return self.save_dataset(payload,rows,parents)

    def audit_rows(self,rows,properties):
        for i,first in enumerate(properties):
            for second in properties[i+1:]:
                if first['unit']!=second['unit'] or first['origin']!=second['origin']:continue
                a=[r['labels'][first['name']]['value'] for r in rows];b=[r['labels'][second['name']]['value'] for r in rows]
                if a==b and sum(v is not None for v in a)>=3:
                    for row in rows:
                        for prop in (first,second):
                            label=row['labels'][prop['name']]
                            if label['value'] is not None and label['status']=='usable':label['status']='quarantined'
                        row['issues'].append({'code':'identical_target_columns','property':first['name'],'other_property':second['name'],
                            'detail':'All values and missingness are identical; independent target meaning needs review'})
        groups=defaultdict(list)
        for row in rows:
            if row['identity_key']:groups[row['identity_key']].append(row)
        for group in groups.values():
            if len(group)<2:continue
            for row in group:row['issues'].append({'code':'shared_repeat_graph','property':None,'detail':'Keep variants together when splitting; do not blindly merge labels or grades'})
            for prop in properties:
                values={r['labels'][prop['name']]['value'] for r in group if r['labels'][prop['name']]['value'] is not None}
                if len(values)>1:
                    for row in group:row['issues'].append({'code':'multiple_reported_values_per_repeat_graph','property':prop['name'],
                        'detail':'May reflect grade/context variation or incorrect assignment; identity grouping is mandatory'})
        alias_groups=defaultdict(list)
        for row in rows:
            if row.get('grouping_alias_key'):alias_groups[row['grouping_alias_key']].append(row)
        for group in alias_groups.values():
            if len({row['identity_key'] for row in group if row['identity_key']})<2:continue
            for row in group:row['issues'].append({'code':'shared_grouping_alias','property':None,
                'detail':'Different supplied repeat graphs share a conservative map/boundary alias; co-group for splitting without merging identities, labels or grades.'})

    def save_dataset(self,payload,rows,parents):
        parents=list(dict.fromkeys(parents));nature=derived_nature(self.ledger,parents,default='reported')
        if any(p['origin']=='synthetic' for p in payload['properties']):nature='synthetic'
        code_counts=defaultdict(int)
        for row in rows:
            for issue in row['issues']:code_counts[issue['code']]+=1
        summary={'rows':len(rows),'canonical_repeat_graphs':len({r['identity_key'] for r in rows if r['identity_key']}),
            'grouping_aliases':len({r.get('grouping_alias_key') for r in rows if r.get('grouping_alias_key')}),
            'unresolved_boundary_grouping_rows':sum(r.get('identity_status') in {'valid','reconciled'} and r.get('grouping_alias_method')!='three_unit_cyclic_supercell' for r in rows),
            'invalid_identity_rows':sum(r['identity_status']=='invalid' for r in rows),'quarantined_identity_rows':sum(r['identity_status']=='quarantined' for r in rows),
            'unknown_source_rows':sum(r['source_group'] is None for r in rows),'unknown_condition_rows':sum(not r['conditions'] or any(v is None for v in r['conditions'].values()) for r in rows),
            'property_counts':{p['name']:{'present':sum(r['labels'][p['name']]['value'] is not None for r in rows),
                'usable':sum(r['labels'][p['name']]['status']=='usable' and r['identity_status'] in {'valid','reconciled'} for r in rows),
                'missing':sum(r['labels'][p['name']]['status']=='missing' for r in rows),'quarantined':sum(r['labels'][p['name']]['status']=='quarantined' for r in rows)} for p in payload['properties']},
            'issue_counts':dict(code_counts)}
        with self.ledger.transaction():
            artifact=self.artifacts.put((canonical(rows)+'\n').encode(),'audited-material-rows.json','application/json',parents,{'nature':nature,'permitted_uses':[payload.get('purpose','research')]})
            result=dict(payload,schema='polyforge.benchmark_dataset/0.1',revision=REVISION,rows_artifact_id=artifact['id'],rows_sha256=artifact['payload']['sha256'],
                summary=summary,status='needs_review' if code_counts or summary['unknown_condition_rows'] else 'audited',
                nature=nature,qualification='NOT_QUALIFIED',production_authorized=False)
            return self.retain('benchmark_dataset',result,parents+[artifact['id']])

    def load(self,dataset_id,purpose='research'):
        record=self.ref(dataset_id,'benchmark_dataset');require_use(self.ledger,[record['id']],purpose)
        content=self.artifacts.read(record['payload']['rows_artifact_id']);rows=json.loads(content)
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS or len({r['row_id'] for r in rows})!=len(rows):raise ValueError('Invalid retained benchmark row identities')
        if hashlib.sha256(content).hexdigest()!=record['payload']['rows_sha256']:raise ValueError('Dataset rows differ from the frozen revision')
        return record,rows

    def reconcile(self,data):
        if set(data)-{'dataset_id','actor','reason','decisions','purpose'}:raise ValueError('Unsupported reconciliation fields')
        purpose=data.get('purpose','research');record,rows=self.load(data.get('dataset_id'),purpose);by_id={r['row_id']:r for r in rows}
        actor=text(data.get('actor'),'Reconciliation actor');reason=text(data.get('reason'),'Reconciliation reason',10000)
        decisions=data.get('decisions')
        if not isinstance(decisions,list) or not 1<=len(decisions)<=MAX_ROWS:raise ValueError('Explicit bounded row decisions are required')
        parents=[record['id']];seen=set()
        for decision in decisions:
            obj(decision,'Row decision')
            if set(decision)-{'row_id','action','property','smiles','name','reason','evidence_ids','conditions','method','source_group','family'}:raise ValueError('Unsupported reconciliation decision')
            row_id=decision.get('row_id');row=by_id.get(row_id);action=decision.get('action');prop=decision.get('property')
            if row is None:raise ValueError('Reconciliation references an unknown dataset row')
            key=(row_id,action,prop)
            if key in seen:raise ValueError('Duplicate reconciliation decision')
            seen.add(key);text(decision.get('reason'),'Decision rationale')
            evidence=identifiers(decision.get('evidence_ids',[]),'Decision evidence')
            for identity in evidence:parents.append(self.ref(identity)['id'])
            if action=='exclude_row':row['identity_status']='excluded'
            elif action in {'set_source','set_family'}:
                if not evidence:raise ValueError('Source/family reconciliation requires retained evidence')
                field='source_group' if action=='set_source' else 'family'
                value=text(decision.get(field),'Reviewed '+field)
                row[field]=source_key(value) if action=='set_source' else value
            elif action=='set_identity':
                if not evidence:raise ValueError('Identity correction requires retained evidence')
                text(decision.get('smiles'),'Reviewed SMILES',12000)
                checked,worker_result=self._canonical([{'row_id':row_id,'smiles':decision['smiles']}]);chem=checked[row_id]
                if not chem.get('valid'):raise ValueError('Reviewed identity is chemically invalid')
                row.update(canonical_smiles=chem['canonical_smiles'],identity_key=digest({'revision':IDENTITY_REVISION,'smiles':chem['canonical_smiles']}),identity_revision=IDENTITY_REVISION,identity_status='reconciled',
                    identity_worker={k:worker_result.get(k) for k in ('versions','identity_revision','grouping_revision','worker_revision','worker_code_sha256')})
                row.update({field:deepcopy(chem.get(field)) for field in GROUPING_FIELDS})
                if 'name' in decision:row['name']=text(decision['name'],'Reviewed name')
            elif action in {'exclude_label','accept_label'}:
                if prop not in row['labels']:raise ValueError('Decision references an unknown property')
                label=row['labels'][prop]
                if action=='accept_label':
                    if not evidence or label['value'] is None:raise ValueError('Accepting a label requires a real value and retained review evidence')
                    if 'conditions' in decision:label['conditions']=deepcopy(obj(decision['conditions'],'Reviewed conditions'))
                    if 'method' in decision:label['method']=text(decision['method'],'Reviewed method')
                    label['status']='usable'
                else:label['status']='excluded'
            else:raise ValueError('Unknown reconciliation action')
            row.setdefault('reviews',[]).append(deepcopy(decision))
        require_use(self.ledger,list(dict.fromkeys(parents)),purpose)
        payload={k:deepcopy(v) for k,v in record['payload'].items() if k not in {'rows_artifact_id','rows_sha256','summary','status','schema','revision','nature','qualification','production_authorized','permitted_uses'}}
        payload.update(supersedes=record['id'],revision_actor=actor,revision_reason=reason,purpose=purpose,reconciliation=deepcopy(decisions))
        return self.save_dataset(payload,rows,parents)

    def split(self,data):
        if set(data)-{'dataset_id','group_by','roles','seed','purpose'}:raise ValueError('Unsupported benchmark split fields')
        purpose=data.get('purpose','research');record,rows=self.load(data.get('dataset_id'),purpose)
        group_by=data.get('group_by',['identity']);identifiers(group_by,'group_by',True,3)
        if 'identity' not in group_by or not set(group_by)<={'identity','source','family'}:raise ValueError('Every split must preserve repeat identity; optional source/family groups are explicit')
        seed=data.get('seed',42)
        if isinstance(seed,bool) or not isinstance(seed,int) or not 0<=seed<2**31:raise ValueError('Split seed must be a bounded integer')
        fractions=data.get('roles',{'train':.6,'validation':.15,'calibration':.1,'test':.15});obj(fractions,'Split fractions')
        if set(fractions)!={'train','validation','calibration','test'}:raise ValueError('Declare all four role fractions, using zero for an unused role')
        for value in fractions.values():
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<=value<=1:raise ValueError('Role fractions must be finite between zero and one')
        if not math.isclose(sum(fractions.values()),1,rel_tol=0,abs_tol=1e-10) or fractions['train']<=0 or fractions['test']<=0:raise ValueError('Fractions must sum to one and reserve training and test groups')
        eligible=[r for r in rows if r['identity_key'] and r['identity_status'] in {'valid','reconciled'}]
        if not eligible:raise ValueError('No reviewed valid identities are available for a split')
        if 'source' in group_by and any(r['source_group'] is None for r in eligible):raise ValueError('Source-group holdout requires actual declared source values; unknown sources are not independent rows')
        if 'family' in group_by and any(r['family'] is None for r in eligible):raise ValueError('Family-group holdout requires explicit family declarations')
        parent={r['row_id']:r['row_id'] for r in eligible}
        def find(key):
            while parent[key]!=key:parent[key]=parent[parent[key]];key=parent[key]
            return key
        aliases={}
        for row in eligible:
            tags=[(key,row['identity_key'] if key=='identity' else row['source_group'] if key=='source' else row['family']) for key in group_by]
            if row.get('grouping_alias_key') and row.get('grouping_alias_revision')==GROUPING_REVISION:
                tags.append(('conservative_grouping_alias',row['grouping_alias_key']))
            for tag in tags:
                if tag in aliases:parent[find(row['row_id'])]=find(aliases[tag])
                else:aliases[tag]=row['row_id']
        grouped=defaultdict(list)
        for row in eligible:grouped[find(row['row_id'])].append(row['row_id'])
        groups={digest(sorted(values)):sorted(values) for values in grouped.values()};keys=sorted(groups);random.Random(seed).shuffle(keys)
        enabled=[role for role in fractions if fractions[role]>0]
        if len(keys)<len(enabled):raise ValueError('Insufficient independent groups for the requested roles')
        counts={role:(1 if role in enabled else 0) for role in fractions}
        while sum(counts.values())<len(keys):
            role=max(enabled,key=lambda name:(fractions[name]*len(keys)-counts[name],-enabled.index(name)));counts[role]+=1
        roles={role:[] for role in fractions};assigned={};offset=0
        for role in fractions:
            for key in keys[offset:offset+counts[role]]:
                roles[role].extend(groups[key]);assigned.update({row_id:key for row_id in groups[key]})
            offset+=counts[role]
        legacy=[row['row_id'] for row in eligible if row.get('grouping_alias_revision')!=GROUPING_REVISION or not row.get('grouping_alias_key')]
        unresolved=[row['row_id'] for row in eligible if row.get('grouping_alias_method')!='three_unit_cyclic_supercell']
        warnings=[]
        if legacy:warnings.append('Legacy rows lack current conservative alias metadata; those rows use literal supplied-graph identity grouping only. Reimport/reconcile identities before claiming map/boundary-independent evaluation.')
        if unresolved:warnings.append('Some rows retain unresolved periodic boundary equivalence; the declared grouping is not complete polymer canonicalization.')
        payload={'schema':'polyforge.benchmark_split/0.1','revision':REVISION,'dataset_id':record['id'],'dataset_hash':record['hash'],
            'grouping_revision':GROUPING_REVISION,'legacy_grouping_row_ids':legacy,'unresolved_grouping_row_ids':unresolved,'warnings':warnings,
            'group_by':group_by,'seed':seed,'fractions':fractions,'roles':roles,'groups':assigned,'group_counts':counts,
            'excluded_row_ids':[r['row_id'] for r in rows if r['row_id'] not in assigned],
            'split_digest':digest({'dataset_hash':record['hash'],'roles':roles,'groups':assigned}),
            'nature':derived_nature(self.ledger,[record['id']],default='reported'),'qualification':'NOT_QUALIFIED','production_authorized':False,
            'limitations':['Groups reflect declared context, not authenticated independent sources or complete polymer identity.',
                'Identity grouping always unions supplied-graph keys with conservative map/boundary alias keys. Different periodic lengths and stereochemical boundary cuts remain unresolved; grouping never merges target values or establishes grade equivalence.',
                'Unknown source/family cannot be fabricated into source/family holdouts; an identity-only benchmark does not establish source generalization.']}
        return self.retain('benchmark_split',payload,[record['id']])

    def load_split(self,split_id,dataset_id,purpose='research'):
        split=self.ref(split_id,'benchmark_split');dataset,rows=self.load(dataset_id,purpose);require_use(self.ledger,[split['id']],purpose)
        data=split['payload']
        if data['dataset_id']!=dataset_id or data['dataset_hash']!=dataset['hash']:raise ValueError('Split is frozen to a different dataset revision')
        if data.get('grouping_revision')!=GROUPING_REVISION:raise ValueError('Legacy frozen split lacks current alias grouping; create a new split without altering the retained dataset/split bytes')
        expected=digest({'dataset_hash':data['dataset_hash'],'roles':data['roles'],'groups':data['groups']})
        if expected!=data['split_digest']:raise ValueError('Split manifest changed after freezing')
        by_id={r['row_id']:r for r in rows};used=set();identities={};group_roles={};alias_roles={}
        for role,members in data['roles'].items():
            for key in members:
                if key not in by_id or key in used:raise ValueError('Split contains unknown or reused rows')
                used.add(key);identity=by_id[key]['identity_key'];group=data['groups'].get(key)
                if identity in identities and identities[identity]!=role or group in group_roles and group_roles[group]!=role:raise ValueError('An identity/group crosses benchmark roles')
                identities[identity]=role;group_roles[group]=role
                alias=by_id[key].get('grouping_alias_key') if by_id[key].get('grouping_alias_revision')==GROUPING_REVISION else None
                if alias is not None:
                    if alias in alias_roles and alias_roles[alias]!=role:raise ValueError('A conservative map/boundary alias crosses benchmark roles')
                    alias_roles[alias]=role
        return split

    def state(self):
        records=self.ledger.list()
        return {'schema':'polyforge.benchmark_data_workspace/0.1','collections':{kind:[r for r in records if r['kind']==kind] for kind in ('benchmark_dataset','benchmark_split')},'production_authorized':False}

    def retain(self,kind,payload,parents):
        record=self.ledger.append(kind,payload,list(dict.fromkeys(parents)));return {'result':record['payload'],'record':record}

    def operate(self,operation,data):
        data=deepcopy(obj(data,'Benchmark operation'));canonical(data)
        if operation=='import_benchmark_dataset':return self.import_dataset(data)
        if operation=='reconcile_benchmark_dataset':return self.reconcile(data)
        if operation=='create_benchmark_split':return self.split(data)
        raise ValueError('Unsupported benchmark data operation')
