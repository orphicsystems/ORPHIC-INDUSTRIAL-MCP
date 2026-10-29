"""Retained public NVIDIA contracts, including failures and original bytes."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from polyforge.mcp import API,Bridge
from polyforge.nvidia_demo import seed_nvidia,thermal_cases
from polyforge.nvidia_research import NvidiaResearch
from polyforge.nvidia_worker import NvidiaWorker
from polyforge.server import make_server
from polyforge.service import Service

ROOT=Path(__file__).resolve().parents[1]
WORKER=ROOT/'.workers/nvidia/bin/python'


class NvidiaResearchContracts(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.s=Service(Path(self.temp.name)/'ledger.sqlite3')
        self.source=self.s.record('source',{'title':'Declared numerical inputs','content':'Unmeasured control coefficients.',
            'origin':'local','nature':'reported','permitted_uses':['research']})

    def tearDown(self):self.temp.cleanup()

    def test_rights_and_cross_role_physics_are_rejected_before_worker_execution(self):
        with patch.object(self.s.nvidia_research.worker,'call',side_effect=AssertionError('worker must not run')):
            with self.assertRaisesRegex(ValueError,'permit'):
                self.s.operate('run_nvidia_thermal',{'source_ids':[self.source['id']],'purpose':'commercial','parameters':{}})
            cases=thermal_cases();cases[-1]['parameters']['diffusivity_m2_s']=cases[0]['parameters']['diffusivity_m2_s']
            with self.assertRaisesRegex(ValueError,'crosses'):
                self.s.operate('build_nvidia_thermal_dataset',{'name':'Leaking controls','source_ids':[self.source['id']],'cases':cases})
        self.assertEqual(self.s.ledger.list('nvidia_thermal_simulation'),[])

    def test_missing_worker_failure_has_retained_diagnostics_and_input_ancestry(self):
        engine=NvidiaResearch(self.s,NvidiaWorker(Path(self.temp.name)/'missing-python'))
        with self.assertRaisesRegex(ValueError,'unavailable') as failure:
            engine.operate('run_nvidia_thermal',{'source_ids':[self.source['id']],'parameters':{'device':'cuda'}})
        record=self.s.ledger.get(failure.exception.result_record_id)
        self.assertEqual(record['kind'],'nvidia_execution_failure');self.assertEqual(record['payload']['status'],'failed')
        raw=json.loads(self.s.artifacts.read(record['payload']['diagnostic_artifact_id']))
        self.assertEqual(raw['input'],{'device':'cuda'});self.assertIn(self.source['id'],record['parents'])
        self.assertFalse(record['payload']['physical_qualification_established'])

    def test_import_preserves_original_nulls_roles_and_source_bytes(self):
        case={'case_id':'unreported-interior','group_id':'case-1','role':'train','length_m':.002,'diffusivity_m2_s':1e-7,
            'base_temperature_K':300.,'amplitude_K':100.,'mode':1,'spatial_coordinates_m':[0.,.001,.002],
            'timestamps_s':[0.,1.],'temperature_K':[[300.,400.,300.],[300.,None,300.]]}
        original=json.dumps({'schema':'polyforge.thermal_field_dataset/0.1','cases':[case]},indent=2).encode()
        blob=self.s.artifacts.put(original,'original-field.json','application/json',[self.source['id']],
            {'nature':'reported','permitted_uses':['research']})
        with patch.object(self.s.nvidia_research.worker,'call',side_effect=AssertionError('import does not compute labels')):
            result=self.s.operate('build_nvidia_thermal_dataset',{'name':'Retained unmeasured field','source_ids':[self.source['id']],
                'artifact_id':blob['id']})['record']
        copied=json.loads(self.s.artifacts.read(result['payload']['dataset_artifact_id']))
        self.assertEqual(copied['cases'],[case]);self.assertEqual(self.s.artifacts.read(blob['id']),original)
        self.assertEqual(result['payload']['fidelity'],'simulation');self.assertEqual(result['payload']['role_counts']['train'],1)
        self.assertIn(blob['id'],{r['id'] for r in self.s.ledger.package(result['id'])['records']})
        self.assertEqual(self.s.state()['physical_observations'],0)

    def test_demo_is_idempotent_compiles_without_computing_and_keeps_material_scope(self):
        with patch.object(self.s.nvidia_research.worker,'call',side_effect=AssertionError('seeding is declarative')):
            ids=seed_nvidia(self.s);count=len(self.s.ledger.list());again=seed_nvidia(self.s)
            self.assertFalse(again['created']);self.assertEqual(len(self.s.ledger.list()),count)
            compiled=self.s.operate('compile_computational_program',{'program_id':ids['program_id']})['result']
        self.assertEqual(compiled['status'],'ready',compiled);self.assertEqual(compiled['node_count'],14)
        self.assertEqual(len(compiled['stages']),7)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_incomplete_fields_underflow_and_nonresearch_rigid_fail_before_worker(self):
        malformed={'case_id':'bad','group_id':'bad','role':'train','length_m':.002,'diffusivity_m2_s':1e-7}
        with self.assertRaises(ValueError):self.s.nvidia_research.validate_cases([malformed])
        cases=thermal_cases();cases[0]['parameters']['length_m']=1e-300
        with patch.object(self.s.nvidia_research.worker,'call',side_effect=AssertionError('worker must not run')):
            with self.assertRaisesRegex(ValueError,'supported domain'):
                self.s.operate('build_nvidia_thermal_dataset',{'name':'Underflow','source_ids':[self.source['id']],'cases':cases})
            source=self.s.record('source',{'title':'Analysis only','content':'A declared alternate use.','origin':'local','nature':'reported','permitted_uses':['analysis']})
            with self.assertRaisesRegex(ValueError,'only the research purpose'):
                self.s.operate('run_nvidia_rigid',{'source_ids':[source['id']],'parameters':{},'purpose':'analysis'})
        self.assertFalse(self.s.ledger.list('nvidia_rigid_simulation'))

    @unittest.skipUnless(WORKER.is_file(),'Optional NVIDIA worker required')
    def test_partial_generated_batch_keeps_completed_simulation_and_failure(self):
        cases=thermal_cases()[:2];worker=self.s.nvidia_research.worker;actual=worker.call;calls=[]
        def run(operation,data,**kwargs):
            calls.append(operation)
            if len(calls)==2:raise ValueError('Deliberate later-case failure')
            return actual(operation,data,**kwargs)
        with patch.object(worker,'call',side_effect=run),self.assertRaisesRegex(ValueError,'later-case') as failure:
            self.s.operate('build_nvidia_thermal_dataset',{'name':'Partial reference','source_ids':[self.source['id']],'cases':cases})
        retained=self.s.ledger.get(failure.exception.result_record_id)
        self.assertEqual(retained['payload']['failed_case_id'],cases[1]['case_id'])
        completed=retained['payload']['completed_case_bindings'];self.assertEqual(len(completed),1)
        ancestors={r['id'] for r in self.s.ledger.package(retained['id'])['records']}
        self.assertIn(completed[0]['simulation_id'],ancestors);self.assertEqual(len(self.s.ledger.list('nvidia_execution_failure')),2)
        self.assertFalse(self.s.ledger.list('nvidia_thermal_dataset'));self.assertTrue(self.s.ledger.verify_chain()['valid'])


@unittest.skipUnless(WORKER.is_file(),'Optional NVIDIA worker required; scripts/setup-nvidia.sh')
class NvidiaPublicIntegration(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.server=make_server(Path(self.temp.name)/'integration.sqlite3',port=0)
        self.s=self.server.service;self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.api=API(f'http://127.0.0.1:{self.server.server_port}');self.bridge=Bridge(self.api.endpoint)

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3);self.temp.cleanup()

    def test_actual_fourteen_node_program_via_http_mcp_and_portable_export(self):
        self.assertIn('run_nvidia_thermal',self.api.call('/api/capabilities')['operations'])
        self.assertIn('materials.export_twin_snapshot',{t['name'] for t in self.bridge.tools()})
        self.assertEqual(self.api.call('/api/nvidia')['collections']['nvidia_runtime_probe'],[])
        ids=self.api.call('/api/nvidia/demo',{});again=self.api.call('/api/nvidia/demo',{})
        self.assertFalse(again['created']);self.assertEqual(again['program_id'],ids['program_id'])
        compiled=self.bridge.invoke('materials.compile_computational_program',{'program_id':ids['program_id']})
        self.assertEqual(compiled['result']['status'],'ready',compiled);self.assertEqual(compiled['result']['node_count'],14)
        run=self.bridge.invoke('materials.run_workflow',{'plan_id':compiled['result']['workflow_plan_id']})
        deadline=time.monotonic()+300
        while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
            self.assertLess(time.monotonic(),deadline);time.sleep(.1);run=self.api.call('/api/workflows/'+run['id'])
        self.assertEqual(run['status'],'succeeded',run)
        output=lambda index:self.s.ledger.get(run['nodes'][f'p{index:03d}_task']['result_record_id'])
        probe,fields,model,inference,rigid,usd,replay=[output(i)['payload'] for i in range(7)]
        self.assertEqual(probe['versions']['nvidia-physicsnemo'],'2.2.2')
        self.assertEqual(fields['role_counts'],{'train':3,'validation':1,'test':2});self.assertEqual(len(fields['case_bindings']),6)
        self.assertEqual(model['status'],'validated_reference_surrogate')
        self.assertLess(model['metrics']['test']['positive_time_interior']['rmse_K'],5.)
        self.assertFalse(model['training']['test_used_for_model_selection']);self.assertEqual(model['calibration_status'],'not_established')
        predictions=json.loads(self.s.artifacts.read(inference['predictions_artifact_id']))
        self.assertEqual(predictions['predictions'][0]['case_id'],'interpolated-diffusivity')
        scene=self.s.ledger.get(rigid['scene_id'])['payload'];self.assertGreater(len(scene['frames']),1);self.assertEqual(scene['unit'],'m')
        self.assertIn('#usda',self.s.artifacts.read(usd['usd_artifact_id']).decode())
        self.assertFalse(usd['simready_certified']);self.assertFalse(usd['physical_accuracy_established'])
        self.assertEqual(replay['mode'],'recorded_replay');self.assertEqual(replay['threshold_breach_count'],1)
        self.assertEqual(replay['unresolved_sample_count'],1);self.assertEqual(replay['synchronization_status'],'not_live')
        self.assertEqual(replay['prediction_status'],'no_quality_or_maintenance_model_bound')
        exported=self.bridge.invoke('materials.export_material_package',{'record_id':run['latest_event_id'],'requested_use':'research'})
        with zipfile.ZipFile(BytesIO(self.s.artifacts.read(exported['result']['package_artifact_id']))) as archive:
            manifest=json.loads(archive.read('manifest.json'))
        ancestors={r['id'] for r in manifest['records']}
        self.assertTrue({node['result_record_id'] for node in run['nodes'].values()}<=ancestors)
        self.assertTrue(set(ids['snapshot_artifact_ids'])<=ancestors)
        self.assertEqual(self.s.state()['physical_observations'],0);self.assertTrue(self.s.ledger.verify_chain()['valid'])


if __name__=='__main__':unittest.main()
