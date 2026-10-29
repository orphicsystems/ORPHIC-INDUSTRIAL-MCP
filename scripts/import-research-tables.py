#!/usr/bin/env python3
"""Retain the supplied OpenPoly/PEMD tables through the audited dataset API.

Reads only named ZIP members and cached XLSX cell values. Never executes upstream
code or spreadsheet formulas. The audit manifest pins the original upload bytes.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

from polyforge.service import Service


def workbook_csv(content):
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with zipfile.ZipFile(io.BytesIO(content)) as book:
        def xml(name):
            info=book.getinfo(name)
            if info.file_size>1024*1024:raise ValueError('Table XML exceeds bounded conversion scope')
            return ET.fromstring(book.read(info))
        shared=[''.join(node.itertext()) for node in xml('xl/sharedStrings.xml').findall('s:si',ns)]
        rows=[];formulas=[]
        for row in xml('xl/worksheets/sheet1.xml').findall('.//s:row',ns):
            values=['']*19
            if len(rows)>4096:raise ValueError('Table row budget exceeded')
            for cell in row.findall('s:c',ns):
                match=re.fullmatch(r'([A-Z]+)\d+',cell.attrib['r'])
                if not match:raise ValueError('Unexpected spreadsheet cell address')
                index=0
                for ch in match[1]:index=index*26+ord(ch)-64
                if not 1<=index<=19:raise ValueError('Unexpected PEMD table width')
                node=cell.find('s:v',ns);value=node.text if node is not None else ''
                formula=cell.find('s:f',ns)
                if formula is not None:formulas.append({'cell':cell.attrib['r'],'formula':formula.text,'cached_value':value,'recalculated':False})
                if cell.attrib.get('t')=='s' and value:value=shared[int(value)]
                elif cell.attrib.get('t') not in (None,'n'):raise ValueError('Unsupported table cell type')
                values[index-1]=value
            if any(values):rows.append(values)
    if len(rows)<2 or rows[0][:3]!=['ID','Name','SMILES'] or rows[0][-1]!='doi':raise ValueError('Unexpected PEMD Table S3 schema')
    stream=io.StringIO(newline='');csv.writer(stream).writerows(rows)
    return stream.getvalue().encode(),formulas


def import_tables(service,audit_root):
    manifest=json.loads((audit_root/'source-manifest.json').read_text())
    result={}
    for project,filename,member in [
        ('openpoly','Openpoly_benchmark-main.zip','Openpoly_benchmark-main/data/final_polymer_properties_fromliterature.csv'),
        ('pemd','PEMD-main.zip','PEMD-main/data/Table S3_dataset.xlsx')]:
        item=next(row for row in manifest if row['file']==filename)
        content=Path(item['archive_path']).read_bytes()
        if hashlib.sha256(content).hexdigest()!=item['sha256']:raise ValueError('Archive differs from the retained audit manifest')
        markers=[r for r in service.ledger.list('research_table_import') if r['payload'].get('archive_sha256')==item['sha256'] and r['payload'].get('import_revision')=='0.2']
        if markers:result[project]=markers[-1]['payload']['ids'];continue
        source=service.record('source',{'title':filename+' / supplied research data',
            'content':'User-supplied archive, retained without executing upstream code. Table values are source-reported claims, not local physical measurements. Research use is the declared local purpose, not independent verification of licensing or source accuracy.',
            'origin':'local','nature':'reported','permitted_uses':['research']})
        metadata={'nature':'reported','permitted_uses':['research']}
        archive=service.artifacts.put(content,filename,'application/zip',[source['id']],metadata)
        with zipfile.ZipFile(io.BytesIO(content)) as zipped:
            info=zipped.getinfo(member)
            if info.file_size>8*1024*1024:raise ValueError('Research table exceeds bounded extraction scope')
            raw=zipped.read(info)
        original=service.artifacts.put(raw,Path(member).name,'text/csv' if project=='openpoly' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',[archive['id']],dict(metadata,archive_member=member))
        table=original;properties=[]
        data={'artifact_id':table['id'],'source_ids':[source['id']],'name':filename+' audited table'}
        if project=='openpoly':
            headers=next(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
            for column in headers:
                if column in {'Name','PSMILES','PSMILES_2','PSMILES_4'}:continue
                match=re.fullmatch(r'(.+) \(([^()]*)\)',column)
                properties.append({'name':column,'column':column,'unit':match[2] if match else '1','origin':'reported'})
            reference=service.record('source',{'title':'Explicit polyethylene repeat-graph reference',
                'content':'The linear polyethylene repeat graph is *CC*. This local chemical identity declaration is used to flag exact name/structure disagreements, without rewriting uploaded structures or assigning grades.',
                'origin':'local','nature':'reported','permitted_uses':['research']})
            data.update(smiles_column='PSMILES',name_column='Name',properties=properties,
                identity_references=[{'name':'polyethylene','smiles':'*CC*','source_id':reference['id']}])
        else:
            converted,formulas=workbook_csv(raw)
            receipt=service.artifacts.put(json.dumps({'revision':'polyforge.pemd_cached_values/0.1','sheet':'xl/worksheets/sheet1.xml',
                'formula_policy':'preserve cached source values without recalculation','formula_cells':formulas,'missing_values':'preserved'}).encode(),
                'PEMD-Table-S3-conversion.json','application/json',[original['id']],metadata)
            table=service.artifacts.put(converted,'PEMD-Table-S3-cached-values.csv','text/csv',[original['id'],receipt['id']],dict(metadata,
                conversion={'revision':'polyforge.pemd_cached_values/0.1','numeric_values':'cached source literals; formulas not recalculated'}))
            headers=next(csv.reader(io.StringIO(converted.decode())))
            data.update(artifact_id=table['id'],smiles_column='SMILES',name_column='Name',source_column='doi',
                properties=[{'name':'reported_conductivity','column':headers[13],'source_unit':'S/cm','unit':'S/m','origin':'reported',
                    'condition_columns':{'temperature':{'column':'T_exp (K)','unit':'K'}}},
                    {'name':'simulation_conductivity','column':headers[15],'source_unit':'S/cm','unit':'S/m','origin':'simulation',
                    'condition_columns':{'temperature':{'column':'T_MD (K)','unit':'K'}}},
                    {'name':'reported_Tg','column':'Tg (K)','unit':'K','origin':'reported'}],
                condition_columns={'composition':{'column':'Molality (mol kg-1)','unit':'mol/kg'},'molecular_weight':{'column':'Mw','unit':'g/mol'}},
                context_columns={'Li_to_EO_ratio':'Li:EO','polymerization_degree':'Degree of polymerization','reported_chain_count':'Num_chains'})
        dataset=service.operate('import_benchmark_dataset',data)['record']
        split=service.operate('create_benchmark_split',{'dataset_id':dataset['id'],'group_by':['identity']+(['source'] if project=='pemd' else []),
            'seed':42,'roles':{'train':.6,'validation':.15,'calibration':.1,'test':.15} if project=='openpoly' else {'train':.6,'validation':0,'calibration':0,'test':.4}})['record']
        ids={'source_id':source['id'],'archive_artifact_id':archive['id'],'table_artifact_id':table['id'],
             'dataset_id':dataset['id'],'split_id':split['id'],'summary':dataset['payload']['summary']}
        service.ledger.append('research_table_import',{'import_revision':'0.2','archive_sha256':item['sha256'],'ids':ids,
            'qualification':'NOT_QUALIFIED','production_authorized':False},[dataset['id'],split['id']])
        result[project]=ids
    return result


def benchmark_tables(service,imports):
    """Explicit context-unknown method checks; not industrial-performance claims."""
    output={}
    for name,ids in imports.items():
        previous=[r for r in service.ledger.list('research_table_benchmark') if r['payload'].get('dataset_id')==ids['dataset_id']]
        if previous:output[name]=previous[-1]['payload'];continue
        representation=service.operate('build_material_representation',{'dataset_id':ids['dataset_id'],
            'representation':{'kind':'morgan','radius':2,'n_bits':2048}})['record']
        common={'dataset_id':ids['dataset_id'],'representation_id':representation['id'],'split_id':ids['split_id'],
                'property':'Tg (K)' if name=='openpoly' else 'reported_conductivity','allow_unknown_context':True,'alpha':.2}
        models=[]
        for model in [{'kind':'mean','seed':42},{'kind':'ridge','alpha':1,'seed':42},
                      {'kind':'random_forest','n_estimators':32,'max_depth':8,'seed':42}]:
            fitted=service.operate('benchmark_material_model',dict(common,model=model))['record']
            models.append({'model':model['kind'],'record_id':fitted['id'],'status':fitted['payload']['status'],
                           'metrics':fitted['payload'].get('metrics'),'calibration':fitted['payload'].get('calibration')})
        residual=None
        if name=='pemd':
            paired={k:v for k,v in common.items() if k!='property'}
            paired.update(high_property='reported_conductivity',baseline_property='simulation_conductivity',
                model={'kind':'ridge','alpha':1,'seed':42},pairing_context={'required_keys':['temperature','composition','molecular_weight'],
                'evidence_ids':[ids['table_artifact_id']],'rationale':'The supplied table places reported/MD conductivity on the same polymer row with separately retained temperatures and shared concentration/molecular-weight context. Methods and full preparations remain unknown; this is an explicitly context-unknown source-held-out method check.'})
            fitted=service.operate('fit_material_residual_model',paired)['record']
            residual={'record_id':fitted['id'],'status':fitted['payload']['status'],'metrics':fitted['payload'].get('metrics'),
                      'baseline_metrics':fitted['payload'].get('baseline_metrics'),'calibration':fitted['payload'].get('calibration')}
        payload={'dataset_id':ids['dataset_id'],'representation_id':representation['id'],'split_id':ids['split_id'],
            'context_policy':'Explicit external screening with unknown methods/measurement context preserved.',
            'models':models,'residual':residual,'qualification':'NOT_QUALIFIED','production_authorized':False}
        service.ledger.append('research_table_benchmark',payload,[representation['id'],ids['split_id'],*[m['record_id'] for m in models],
            *([residual['record_id']] if residual else [])]);output[name]=payload
    return output


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-root',type=Path,required=True)
    parser.add_argument('--db',default='.polyforge/ledger.sqlite3')
    parser.add_argument('--benchmark',action='store_true',help='Explicitly permit context-unknown external numerical screening')
    args=parser.parse_args()
    service=Service(args.db);result={'datasets':import_tables(service,args.audit_root)}
    if args.benchmark:result['benchmarks']=benchmark_tables(service,result['datasets'])
    print(json.dumps(result,indent=2))
