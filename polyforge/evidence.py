"""Source-anchored claims, rebuildable evidence search and canonical definitions."""
from copy import deepcopy
import json
import math
import sqlite3

from .science import validate_formulation

KINDS=frozenset({'formulation_revision','procedure_revision','requirement_revision'})
OPERATIONS=frozenset({'search_evidence','resolve_definition','register_claim','compile_lab_protocol'})


class Evidence:
    def __init__(self,ledger):
        self.ledger=ledger;self.fts=False
        try:
            with ledger.connect() as db:
                db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS evidence_search USING fts5(record_id UNINDEXED,title,body)')
                db.execute("""CREATE TRIGGER IF NOT EXISTS evidence_search_insert AFTER INSERT ON records
                    WHEN new.kind IN ('source','claim','research_question','hypothesis') BEGIN
                    INSERT INTO evidence_search(record_id,title,body) VALUES(new.id,
                    COALESCE(json_extract(new.payload,'$.title'),json_extract(new.payload,'$.name'),''),
                    COALESCE(json_extract(new.payload,'$.content'),json_extract(new.payload,'$.text'),json_extract(new.payload,'$.question'),json_extract(new.payload,'$.statement'),'')); END""")
                db.execute("""INSERT INTO evidence_search(record_id,title,body)
                    SELECT id,COALESCE(json_extract(payload,'$.title'),json_extract(payload,'$.name'),''),
                    COALESCE(json_extract(payload,'$.content'),json_extract(payload,'$.text'),json_extract(payload,'$.question'),json_extract(payload,'$.statement'),'')
                    FROM records WHERE kind IN ('source','claim','research_question','hypothesis')
                    AND id NOT IN (SELECT record_id FROM evidence_search)""")
            self.fts=True
        except sqlite3.OperationalError as exc:
            if 'fts5' not in str(exc).lower():raise

    def _ref(self,key,kind=None):
        record=self.ledger.get(key)
        if kind and record['kind']!=kind:raise ValueError(f'Reference must be {kind}')
        return record

    def record(self,kind,data,parents=None):
        if kind not in KINDS or not isinstance(data,dict):raise ValueError('Unsupported evidence contract')
        data=deepcopy(data)
        if not isinstance(data.get('name'),str) or not data['name'].strip():raise ValueError('name required')
        lineage=list(parents or [])
        for key in data.get('source_ids',[]):self._ref(key,'source');lineage.append(key)
        if kind=='formulation_revision':
            data['accounting']=validate_formulation(data.get('formulation'))
            data['qualification']='NOT_QUALIFIED'
        elif kind=='procedure_revision':
            steps=data.get('operations')
            if not isinstance(steps,list) or not steps or len(steps)>1000:raise ValueError('Procedure needs bounded operations')
            for step in steps:
                if not isinstance(step,dict) or not isinstance(step.get('operation'),str) or not isinstance(step.get('parameters',{}),dict):raise ValueError('Procedure steps require operation and parameter objects')
            capabilities=data.get('required_capabilities')
            if not isinstance(capabilities,list) or any(not isinstance(x,str) or not x for x in capabilities):raise ValueError('Declare required_capabilities')
            data['qualification']='NOT_QUALIFIED'
        else:
            criteria=data.get('criteria')
            if not isinstance(criteria,list) or not criteria:raise ValueError('Requirement revision needs criteria')
            for criterion in criteria:
                if not isinstance(criterion,dict) or any(not isinstance(criterion.get(k),str) or not criterion[k] for k in ('property','unit','method_revision')):raise ValueError('Requirements need property/unit/method')
                if not any(k in criterion for k in ('min','max')):raise ValueError('Numerical requirement bounds required')
                for bound in ('min','max'):
                    if bound in criterion and (isinstance(criterion[bound],bool) or not isinstance(criterion[bound],(int,float)) or not math.isfinite(criterion[bound])):raise ValueError('Requirement bounds must be finite numbers')
                if criterion.get('min',-math.inf)>criterion.get('max',math.inf):raise ValueError('Requirement min exceeds max')
            data['qualification']='NOT_QUALIFIED'
        return self.ledger.append(kind,data,list(dict.fromkeys(lineage)))

    def search(self,data):
        query=data.get('query');limit=data.get('limit',50)
        if not isinstance(query,str) or not query.strip() or len(query)>500:raise ValueError('Search query must contain 1–500 characters')
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=200:raise ValueError('Search limit must be 1–200')
        kinds=data.get('kinds',['source','claim','research_question','hypothesis'])
        if not isinstance(kinds,list) or any(k not in {'source','claim','research_question','hypothesis'} for k in kinds):raise ValueError('Unsupported evidence search kind')
        hits=[]
        if self.fts:
            phrase='"'+query.replace('"','""')+'"'
            with self.ledger.connect() as db:
                rows=db.execute('SELECT record_id,bm25(evidence_search) AS rank FROM evidence_search WHERE evidence_search MATCH ? ORDER BY rank LIMIT ?', (phrase,limit*4)).fetchall()
            candidates=[self._ref(row['record_id']) for row in rows]
        else:candidates=self.ledger.list()
        for record in candidates:
            if record['kind'] not in kinds:continue
            body=record['payload'];text='\n'.join(str(body.get(k,'')) for k in ('title','name','content','text','question','statement'))
            if not self.fts and query.casefold() not in text.casefold():continue
            hits.append({'record_id':record['id'],'kind':record['kind'],'title':body.get('title',body.get('name',record['kind'])),'excerpt':text[:500],
                         'origin':body.get('nature',body.get('origin','unreviewed')),'permitted_uses':body.get('permitted_uses')})
            if len(hits)>=limit:break
        return {'query':query,'search_mode':'literal_phrase_fts5' if self.fts else 'literal_substring','hits':hits,'retrieval_is_not_claim_verification':True}

    def operate(self,operation,data):
        if not isinstance(data,dict):raise ValueError('Evidence input must be an object')
        if operation=='search_evidence':return {'result':self.search(data)}
        if operation=='resolve_definition':
            key=data.get('material_id',data.get('grade_id',data.get('lot_id')));record=self._ref(key)
            if record['kind']=='lot':record=self._ref(record['payload']['grade_id'],'grade')
            grade=record if record['kind']=='grade' else None
            if grade:record=self._ref(grade['payload']['material_id'],'material')
            if record['kind']!='material':raise ValueError('Resolve a material, grade or lot')
            return {'result':{'material':record,'grade':grade,'representations':record['payload'].get('representations',[]),
                              'assumptions':record['payload'].get('assumptions',[]),'lineage':self.ledger.package(key)}}
        if operation=='register_claim':
            source=self._ref(data.get('source_id'),'source');span=data.get('span');claim=deepcopy(data)
            if not isinstance(claim.get('text'),str) or not claim['text'] or not isinstance(claim.get('scope'),dict):raise ValueError('Claim needs interpreted text and explicit scope')
            if not isinstance(span,dict) or any(isinstance(span.get(k),bool) or not isinstance(span.get(k),int) for k in ('start','end')):raise ValueError('Claim needs source character offsets')
            content=source['payload']['content']
            if not 0<=span['start']<span['end']<=len(content) or span.get('quote')!=content[span['start']:span['end']]:raise ValueError('Source span does not match retained content')
            claim.update(nature='reported',assessment='unreviewed',offset_kind='unicode_codepoint',source_sha256=source['payload']['content_sha256'],permitted_uses=source['payload']['permitted_uses'])
            record=self.ledger.append('claim',claim,[source['id']])
        elif operation=='compile_lab_protocol':
            procedure=self._ref(data.get('procedure_id'),'procedure_revision')
            available=data.get('available_capabilities',['manual_operator'])
            if not isinstance(available,list) or any(x!='manual_operator' for x in available):raise ValueError('Only the manual-operator backend is registered here')
            missing=sorted(set(procedure['payload']['required_capabilities'])-set(available))
            result={'status':'blocked' if missing else 'ready','procedure_id':procedure['id'],'operations':procedure['payload']['operations'],
                    'missing_capabilities':missing,'backend':'manual_protocol','qualification':'NOT_QUALIFIED','actuation_enabled':False}
            record=self.ledger.append('compiled_lab_protocol',result,[procedure['id']])
        else:raise ValueError('Unsupported evidence operation')
        return {'result':record['payload'],'record':record}
