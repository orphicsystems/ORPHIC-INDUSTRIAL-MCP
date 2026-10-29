"""External material data retain uncertainty, identity and split provenance."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from polyforge.benchmark_data import BenchmarkData,quantity,source_key
from polyforge.ledger import digest
from polyforge.service import Service

WORKER=Path(__file__).resolve().parents[1]/'.workers/materials/bin/python'


@unittest.skipUnless(WORKER.is_file(),'Optional materials worker is not configured')
class BenchmarkDataTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'db.sqlite3')
        self.d=BenchmarkData(self.s.ledger,self.s.artifacts)
        self.source=self.s.record('source',{'title':'Synthetic dataset control','content':'Invented numerical rows; no physical grade or measurement claims.',
            'origin':'local','nature':'synthetic','permitted_uses':['research']})

    def tearDown(self):self.temp.cleanup()

    def dataset(self,rows=None,**changes):
        rows=rows or [{'Name':f'Control{i}','PSMILES':'*'+'C'*(i+2)+'*','Tg':str(250+i*3),'Source':'paper'+str(i//3),'Temperature':'296.15','Composition':str(i/20)} for i in range(12)]
        output=io.StringIO(newline='');writer=csv.DictWriter(output,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
        artifact=self.s.artifacts.put(output.getvalue().encode(),'controls.csv','text/csv',[self.source['id']],{'nature':'synthetic','permitted_uses':['research']})
        data={'name':'External control dataset','artifact_id':artifact['id'],'source_ids':[self.source['id']],'smiles_column':'PSMILES','name_column':'Name',
            'properties':[{'name':'Tg','column':'Tg','unit':'K','origin':'synthetic'}]}
        data.update(changes)
        return self.d.operate('import_benchmark_dataset',data)['record']

    def test_unknown_context_and_missing_labels_survive_import_and_original_bytes(self):
        rows=[{'Name':'A','PSMILES':'*CC*','Tg':'0'},{'Name':'B','PSMILES':'[*]CC[*]','Tg':''},{'Name':'C','PSMILES':'*CO*','Tg':'NaN'}]
        record=self.dataset(rows);_,parsed=self.d.load(record['id'])
        self.assertEqual(parsed[0]['labels']['Tg']['value'],0)
        self.assertIsNone(parsed[1]['labels']['Tg']['value']);self.assertEqual(parsed[1]['labels']['Tg']['status'],'missing')
        self.assertIsNone(parsed[2]['labels']['Tg']['value'])
        self.assertEqual(parsed[0]['conditions'],{});self.assertIsNone(parsed[0]['source_group']);self.assertIsNone(parsed[0]['labels']['Tg']['method'])
        self.assertEqual(parsed[0]['identity_key'],parsed[1]['identity_key'])
        self.assertIn(b'NaN',self.s.artifacts.read(record['payload']['raw_artifact_id']))
        self.assertEqual(record['payload']['nature'],'synthetic');self.assertFalse(record['payload']['production_authorized'])

    def test_conditions_and_property_units_are_explicit_and_converted_once(self):
        rows=[{'Name':'A','PSMILES':'*CC*','Tg':'25','Temperature':'25','Composition':'0.1'}]
        record=self.dataset(rows,properties=[{'name':'Tg','column':'Tg','unit':'K','source_unit':'C','origin':'reported'}],
            condition_columns={'temperature':{'column':'Temperature','source_unit':'C','unit':'K'},'composition':'Composition'})
        _,parsed=self.d.load(record['id']);row=parsed[0]
        self.assertAlmostEqual(row['labels']['Tg']['value'],298.15)
        self.assertEqual(row['conditions']['temperature'],{'value':298.15,'unit':'K','quantity_kind':'absolute_temperature'})
        self.assertEqual(row['labels']['Tg']['conditions'],row['conditions']);self.assertEqual(row['conditions']['composition'],'0.1')
        self.assertEqual(quantity(1,'S/cm','mS/cm'),1000)
        with self.assertRaises(ValueError):quantity(1,'MPa','K')

    def test_identical_targets_are_quarantined_with_missingness_preserved(self):
        rows=[{'Name':str(i),'PSMILES':'*'+'C'*(i+2)+'*','Tg':str(i) if i!=1 else '', 'O2':str(i) if i!=1 else ''} for i in range(5)]
        record=self.dataset(rows,properties=[{'name':'CO2','column':'Tg','unit':'Barrer','origin':'reported'},{'name':'O2','column':'O2','unit':'Barrer','origin':'reported'}])
        _,parsed=self.d.load(record['id'])
        self.assertEqual(record['payload']['summary']['property_counts']['CO2']['quarantined'],4)
        self.assertTrue(all(r['labels']['O2']['status']=='quarantined' for i,r in enumerate(parsed) if i!=1))
        self.assertIsNone(parsed[1]['labels']['CO2']['value'])

    def test_perfectly_agreeing_simulation_experiment_pair_is_not_two_duplicate_targets(self):
        rows=[{'Name':str(i),'PSMILES':'*'+'C'*(i+2)+'*','Tg':str(i),'low':str(i)} for i in range(5)]
        record=self.dataset(rows,properties=[{'name':'high','column':'Tg','unit':'K','origin':'reported'},{'name':'low','column':'low','unit':'K','origin':'simulation'}])
        self.assertEqual(record['payload']['summary']['property_counts']['high']['quarantined'],0)

    def test_invalid_and_name_disagreeing_structures_have_retained_row_failures(self):
        rows=[{'Name':'polyethylene','PSMILES':'*CC(c1ccccc1)*','Tg':'350'},{'Name':'Invalid','PSMILES':'not_smiles','Tg':'300'}]
        record=self.dataset(rows,identity_references=[{'name':'polyethylene','smiles':'*CC*','source_id':self.source['id']}])
        _,parsed=self.d.load(record['id'])
        self.assertEqual(parsed[0]['identity_status'],'quarantined');self.assertEqual(parsed[1]['identity_status'],'invalid')
        self.assertIn('not_smiles',parsed[1]['raw_smiles'])

    def test_reconciliation_is_an_evidence_linked_revision_not_an_overwrite(self):
        record=self.dataset([{'Name':'polyethylene','PSMILES':'*CC(c1ccccc1)*','Tg':'350'}],
            identity_references=[{'name':'polyethylene','smiles':'*CC*','source_id':self.source['id']}])
        _,old=self.d.load(record['id']);row_id=old[0]['row_id']
        revised=self.d.operate('reconcile_benchmark_dataset',{'dataset_id':record['id'],'actor':'Control reviewer','reason':'Review the source identity',
            'decisions':[{'row_id':row_id,'action':'set_identity','smiles':'*CC*','reason':'Explicit reviewed repeat structure','evidence_ids':[self.source['id']]}]})['record']
        _,new=self.d.load(revised['id']);_,unchanged=self.d.load(record['id'])
        self.assertEqual(unchanged,old);self.assertEqual(new[0]['row_id'],row_id)
        self.assertNotEqual(new[0]['identity_key'],old[0]['identity_key']);self.assertEqual(new[0]['raw_smiles'],old[0]['raw_smiles'])
        self.assertNotEqual(new[0]['grouping_alias_key'],old[0]['grouping_alias_key'])
        self.assertEqual(new[0]['grouping_alias_revision'],'rdkit.conservative_periodic_alias/0.1')
        self.assertEqual(new[0]['identity_worker']['worker_revision'],'polyforge.materials_worker/0.2')
        self.assertEqual(revised['payload']['supersedes'],record['id']);self.assertEqual(new[0]['identity_status'],'reconciled')
        self.assertIn(self.source['id'],revised['parents'])

    def test_missing_labels_cannot_be_accepted_as_fabricated_measurements(self):
        record=self.dataset([{'Name':'A','PSMILES':'*CC*','Tg':''}]);_,rows=self.d.load(record['id'])
        with self.assertRaises(ValueError):
            self.d.operate('reconcile_benchmark_dataset',{'dataset_id':record['id'],'actor':'Review','reason':'Test missing label',
                'decisions':[{'row_id':rows[0]['row_id'],'action':'accept_label','property':'Tg','reason':'Cannot create a value','evidence_ids':[self.source['id']]}]})

    def test_grouped_split_is_deterministic_and_keeps_aliases_and_shared_sources_together(self):
        record=self.dataset(source_column='Source');request={'dataset_id':record['id'],'group_by':['identity','source'],'roles':{'train':.5,'validation':.25,'calibration':0,'test':.25},'seed':7}
        first=self.d.operate('create_benchmark_split',request)['record'];second=self.d.operate('create_benchmark_split',request)['record']
        self.assertEqual(first['payload']['roles'],second['payload']['roles'])
        self.assertEqual(first['payload']['split_digest'],second['payload']['split_digest'])
        _,rows=self.d.load(record['id']);role_for={row:role for role,ids in first['payload']['roles'].items() for row in ids}
        for source in {r['source_group'] for r in rows}:
            self.assertEqual(len({role_for[r['row_id']] for r in rows if r['source_group']==source}),1)
        self.assertEqual(self.d.load_split(first['id'],record['id'])['id'],first['id'])

    def test_unknown_source_is_not_minted_as_an_independent_group(self):
        record=self.dataset()
        with self.assertRaisesRegex(ValueError,'actual declared source'):
            self.d.operate('create_benchmark_split',{'dataset_id':record['id'],'group_by':['identity','source']})

    def test_repeat_boundary_and_atom_map_aliases_never_cross_split_roles(self):
        structures=['*CC*','C(C[*:2])[*:1]',
                    '*C(=O)OCCOC(=O)c1ccc(*)cc1','*OCCOC(=O)c1ccc(C(*)=O)cc1',
                    '*O[Si](*)(C)C','C[Si](C)(O[*:2])[*:1]',
                    '*CO*','*CN*','*CC(F)*','*CC(Cl)*']
        original=[{'Name':str(i),'PSMILES':s,'Tg':str(300+i)} for i,s in enumerate(structures)]
        record=self.dataset(original);_,rows=self.d.load(record['id'])
        split=self.d.operate('create_benchmark_split',{'dataset_id':record['id']})['record']
        roles={key:role for role,keys in split['payload']['roles'].items() for key in keys}
        for first,second in ((0,1),(2,3),(4,5)):
            self.assertNotEqual(rows[first]['identity_key'],rows[second]['identity_key'])
            self.assertEqual(rows[first]['grouping_alias_key'],rows[second]['grouping_alias_key'])
            self.assertEqual(roles[rows[first]['row_id']],roles[rows[second]['row_id']])
        self.assertEqual(rows[1]['raw_smiles'],structures[1]);self.assertIn(':1',rows[1]['canonical_smiles'])
        self.assertNotEqual(rows[0]['labels']['Tg']['value'],rows[1]['labels']['Tg']['value'])
        self.assertEqual(sum(split['payload']['group_counts'].values()),7)
        self.assertEqual(record['payload']['summary']['issue_counts']['shared_grouping_alias'],6)
        self.assertEqual(self.d.load_split(split['id'],record['id'])['id'],split['id'])
        bad=deepcopy(split['payload']);key=rows[1]['row_id'];old_role=roles[key]
        target=next(role for role in bad['roles'] if role!=old_role)
        bad['roles'][old_role].remove(key);bad['roles'][target].append(key);bad['groups'][key]='separate-declared-group'
        bad['split_digest']=digest({'dataset_hash':bad['dataset_hash'],'roles':bad['roles'],'groups':bad['groups']})
        altered=self.s.ledger.append('benchmark_split',bad,[record['id']])
        with self.assertRaisesRegex(ValueError,'map/boundary alias crosses'):self.d.load_split(altered['id'],record['id'])

    def test_legacy_alias_metadata_is_explicit_and_old_frozen_splits_are_not_silently_reinterpreted(self):
        record=self.dataset();_,rows=self.d.load(record['id'])
        legacy=deepcopy(rows)
        for row in legacy:
            for field in ('grouping_alias_key','grouping_alias_revision','grouping_alias_method','grouping_warnings'):row.pop(field,None)
        payload=deepcopy(record['payload']);payload.pop('grouping_revision',None)
        previous=self.d.save_dataset(payload,legacy,[record['id']])['record']
        split=self.d.operate('create_benchmark_split',{'dataset_id':previous['id']})['record']
        self.assertEqual(len(split['payload']['legacy_grouping_row_ids']),len(rows))
        self.assertTrue(any('Legacy rows' in warning for warning in split['payload']['warnings']))
        old=deepcopy(split['payload']);old.pop('grouping_revision')
        retained=self.s.ledger.append('benchmark_split',old,[previous['id']])
        with self.assertRaisesRegex(ValueError,'Legacy frozen split'):self.d.load_split(retained['id'],previous['id'])
        self.assertNotIn('grouping_revision',self.s.ledger.get(retained['id'])['payload'])

    def test_doi_aliases_share_source_identity_and_raw_spelling_is_retained(self):
        self.assertEqual(source_key('https://doi.org/10.1234/Example'),source_key('DOI:10.1234/example'))
        rows=[{'Name':str(i),'PSMILES':'*'+'C'*(i+2)+'*','Tg':str(300+i),'Source':'https://doi.org/10.1234/Example' if i%2 else 'doi:10.1234/example'} for i in range(8)]
        record=self.dataset(rows,source_column='Source');_,parsed=self.d.load(record['id'])
        self.assertEqual(len({r['source_group'] for r in parsed}),1)
        self.assertEqual(len({r['raw_source_group'] for r in parsed}),2)
        with self.assertRaisesRegex(ValueError,'Insufficient independent groups'):
            self.d.operate('create_benchmark_split',{'dataset_id':record['id'],'group_by':['identity','source']})

    def test_unknown_source_can_only_be_enriched_through_an_explicit_evidenced_revision(self):
        record=self.dataset();_,rows=self.d.load(record['id'])
        revised=self.d.operate('reconcile_benchmark_dataset',{'dataset_id':record['id'],'actor':'Source reviewer','reason':'Reconcile documentary source alias',
            'decisions':[{'row_id':rows[0]['row_id'],'action':'set_source','source_group':'doi:10.1234/control','evidence_ids':[self.source['id']],'reason':'Explicit source control'}]})['record']
        _,new=self.d.load(revised['id'])
        self.assertIsNone(rows[0]['source_group']);self.assertEqual(new[0]['source_group'],'doi:10.1234/control')

    def test_split_does_not_silently_transfer_to_a_reconciled_dataset(self):
        record=self.dataset();split=self.d.operate('create_benchmark_split',{'dataset_id':record['id']})['record'];_,rows=self.d.load(record['id'])
        revised=self.d.operate('reconcile_benchmark_dataset',{'dataset_id':record['id'],'actor':'Control','reason':'Exclude one record',
            'decisions':[{'row_id':rows[0]['row_id'],'action':'exclude_row','reason':'Explicit exclusion'}]})['record']
        with self.assertRaisesRegex(ValueError,'different dataset revision'):self.d.load_split(split['id'],revised['id'])

    def test_source_restrictions_are_checked_before_import_or_reconciliation(self):
        restricted=self.s.record('source',{'title':'Restricted','content':'Declared use boundary','origin':'local','nature':'reported','permitted_uses':['display']})
        with self.assertRaisesRegex(ValueError,'does not permit'):self.dataset(source_ids=[restricted['id']])

    def test_external_physical_fidelity_and_bad_column_mappings_are_rejected(self):
        with self.assertRaisesRegex(ValueError,'never local physical'):self.dataset(properties=[{'name':'Tg','column':'Tg','unit':'K','origin':'physical'}])
        with self.assertRaisesRegex(ValueError,'Unknown mapped'):self.dataset(smiles_column='missing')
        with self.assertRaises(ValueError):self.dataset(properties=[{'name':'Tg','column':'Tg','unit':'MPa','source_unit':'K','origin':'reported'}])
