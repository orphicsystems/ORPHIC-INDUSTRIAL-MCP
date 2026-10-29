"""The Rust gateway uses the actual authoritative API and stored evidence bytes."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import quote
from urllib.request import urlopen

from polyforge.development_os_demo import seed_development_os
from polyforge.mix_simulation_demo import seed_mix_simulation
from polyforge.server import make_server

ROOT=Path(__file__).resolve().parents[1]
CORE=ROOT/'runner/target/debug/polyforge-core'
WORKER=ROOT/'.workers/nvidia/bin/python'


@unittest.skipUnless(CORE.is_file(),'Build the optional Rust core: cargo build --manifest-path runner/Cargo.toml --bin polyforge-core --locked')
class RustCoreGatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.server=make_server(Path(self.temp.name)/'core.sqlite3',port=0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.s=self.server.service;self.endpoint=f'http://127.0.0.1:{self.server.server_port}'
        self.ids=seed_development_os(self.s)

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3);self.temp.cleanup()

    def call(self,*args,input=None,exit_code=0):
        result=subprocess.run([str(CORE),'--endpoint',self.endpoint,*args],input=input,text=True,
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
        try:value=json.loads(result.stdout)
        except ValueError:self.fail('Rust core did not return a bounded JSON result: '+result.stdout[-1000:])
        self.assertEqual(result.returncode,exit_code,(value.get('error'),result.stderr[-1000:]))
        return value

    def gate_input(self):
        program=self.s.ledger.get(self.ids['program_id'])['payload']
        return deepcopy(next(s['input'] for s in program['stages'] if s['id']=='procurement_gate'))

    def test_rust_ingestion_preserves_original_bytes_time_quality_and_one_central_cycle(self):
        raw=self.s.artifacts.read(self.ids['packet_artifact_id']);packet=json.loads(raw)
        path=Path(self.temp.name)/'packet.json';path.write_bytes(raw)
        args=['ingest-edge','--packet',str(path),'--message-id','rust-offline-fixture','--session-id',self.ids['session_id'],
            '--expected-interface-hash',self.s.ledger.get(self.ids['interface_id'])['hash']]
        before=len(self.s.ledger.list('cycle'));first=self.call(*args)['result'];second=self.call(*args)['result']
        self.assertEqual(first['status'],'acknowledged')
        self.assertEqual(first['acknowledgement']['id'],second['acknowledgement']['id'])
        self.assertTrue(second['idempotent'])
        self.assertEqual(len(self.s.ledger.list('cycle')),before+1)
        self.assertEqual(first['acknowledgement']['payload']['source_captured_at'],packet['captured_at'])
        self.assertFalse(first['acknowledgement']['payload']['capture_is_current'])
        cycle=first['cycles'][0]
        self.assertEqual(cycle['payload']['actuals'],{'pack_pressure':{'value':45.,'unit':'MPa'}})
        retained=first['packet']['payload']['source_artifact_id']
        self.assertEqual(self.s.artifacts.read(retained),raw)
        self.assertEqual(first['packet']['payload']['packet_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertFalse(first['acknowledgement']['payload']['writes_enabled'])
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_duplicate_packet_keys_are_rejected_before_any_ledger_write(self):
        raw=self.s.artifacts.read(self.ids['packet_artifact_id'])
        path=Path(self.temp.name)/'duplicate.json';path.write_bytes(b'{"schema":"wrong",'+raw[1:])
        before=self.s.ledger.list()
        value=self.call('ingest-edge','--packet',str(path),'--message-id','duplicate','--session-id',self.ids['session_id'],
            '--expected-interface-hash',self.s.ledger.get(self.ids['interface_id'])['hash'],exit_code=1)
        self.assertFalse(value['ok']);self.assertEqual(self.s.ledger.list(),before)

    def test_canonical_endpoint_preserves_python_unicode_and_float_hash_protocol(self):
        r=self.s.record('source',{'title':'Unicode α and float protocol','origin':'local','nature':'synthetic',
            'content':'Verified byte identity, not source authenticity.','permitted_uses':['research'],'example':{'small':1e-8,'integral_float':1.0}})
        with urlopen(self.endpoint+'/api/records/'+quote(r['id'],safe='')+'/canonical') as response:
            content=response.read();expected=response.headers['X-Record-SHA256']
        self.assertEqual(hashlib.sha256(content).hexdigest(),expected)
        self.assertEqual(expected,r['hash'])
        body=json.loads(content);self.assertNotIn('sequence',body);self.assertNotIn('hash',body)
        self.assertEqual(body['id'],r['id']);self.assertEqual(body['payload'],r['payload'])
        self.assertIn(b'1e-08',content);self.assertIn(b'\\u03b1',content)

    def test_rust_held_gate_has_a_verified_receipt_and_distinct_exit_status(self):
        path=Path(self.temp.name)/'gate.json';path.write_text(json.dumps(self.gate_input()))
        result=self.call('assess-gate','--input',str(path),exit_code=2)['result']
        self.assertEqual(result['status'],'held');self.assertEqual(result['gate_status'],'hold_for_evidence')
        self.assertFalse(result['procurement_authorized'])
        self.assertEqual(result['assessment']['hash'],self.s.ledger.get(result['assessment']['id'])['hash'])
        self.assertEqual(self.s.state()['physical_observations'],0)

    def test_fixed_stdio_rejects_unknown_tools_then_processes_a_valid_gate(self):
        lines=[{'id':1,'tool':'execute_shell','arguments':{'cmd':'not executed'}},
            {'id':2,'tool':'assess_gate','arguments':self.gate_input()}]
        result=subprocess.run([str(CORE),'--endpoint',self.endpoint,'stdio'],
            input='\n'.join(json.dumps(v) for v in lines)+'\n',text=True,capture_output=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        values=[json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(values),2);self.assertFalse(values[0]['ok']);self.assertTrue(values[1]['ok'])
        self.assertEqual(values[1]['result']['status'],'held')

    def test_rust_program_orchestration_uses_the_existing_owner_and_result_checks(self):
        original=self.s.ledger.get(self.ids['program_id'])['payload']
        program=self.s.record('computational_program',{'name':'Rust transport integration control',
            'objective':'Validate a fixed formulation through the existing owner and ledger.',
            'material_ids':original['material_ids'],'source_ids':[self.ids['source_id']],
            'stages':[{'id':'composition','name':'Composition accounting','kind':'operation','operation':'validate_formulation',
                'input':{'basis':'mass_as_supplied','ingredients':[{'id':'resin','amount':100}]},
                'criteria':[{'path':['status'],'equals':'valid'}]}]})
        result=self.call('run-program','--program-id',program['id'],'--request-key','rust-transport-fixture','--timeout-s','30')['result']
        self.assertTrue(result['computational_success']);self.assertEqual(result['status'],'succeeded')
        self.assertEqual(len(result['stage_outcomes']),1)
        self.assertTrue(result['stage_outcomes'][0]['computational_check_passed'])
        self.assertEqual(len(self.server.workflows.list()),1)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    @unittest.skipUnless(WORKER.is_file(),'Optional NVIDIA/LAMMPS worker required')
    def test_rust_runs_actual_mixture_and_surfaces_the_required_engineering_hold(self):
        ids=seed_mix_simulation(self.s)
        result=self.call('run-program','--program-id',ids['program_id'],'--request-key','rust-mix-integration','--timeout-s','90')['result']
        self.assertTrue(result['computational_success']);self.assertEqual(len(result['stage_outcomes']),10)
        decisions={d['kind']:d for d in result['gate_decisions']}
        self.assertEqual(decisions['mix_screen_assessment']['status'],'hold_for_engineering_evidence')
        self.assertTrue(decisions['mix_screen_assessment']['reference_screen_passed'])
        self.assertEqual(decisions['procurement_gate_assessment']['status'],'hold_for_evidence')
        self.assertTrue(all(a['verified'] for a in result['verified_artifacts']))
        outcomes={s['stage_id']:s['output'] for s in result['stage_outcomes']}
        gate=deepcopy(outcomes['procurement_gate']['payload']['input_snapshot'])
        path=Path(self.temp.name)/'simulation-gate.json';path.write_text(json.dumps(gate))
        assessed=self.call('assess-gate','--input',str(path),exit_code=2)['result']
        self.assertEqual(assessed['status'],'held')
        self.assertIn('molecular_and_process_simulation',assessed['assessment']['payload']['blocked_reasons'])
        self.assertEqual(self.s.state()['physical_observations'],0)


if __name__=='__main__':unittest.main()
