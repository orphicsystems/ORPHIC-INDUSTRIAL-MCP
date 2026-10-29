"""The fictional cross-industry context executes the actual research workflow."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from polyforge.server import make_server
from polyforge.supply_demo import seed_supply


class SupplyDemoTests(unittest.TestCase):
    def test_retained_context_changes_actual_acquisition_and_preserves_original_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            server=make_server(Path(temp)/'demo.sqlite3',port=0)
            try:
                service=server.service;ids=seed_supply(service)
                count=len(service.ledger.list())
                again=seed_supply(service)
                self.assertFalse(again['created']);self.assertEqual(again['spec_id'],ids['spec_id'])
                self.assertEqual(len(service.ledger.list()),count)
                original=service.ledger.get(ids['original_spec_id'])
                self.assertNotIn('supply_policy',original['payload'])
                filler=service.ledger.get(ids['evaluation_ids'][1])['payload']
                self.assertEqual(filler['baseline']['max_flow'],40)
                self.assertEqual(filler['scenario']['max_flow'],10)
                self.assertEqual(filler['scenario']['min_cut']['node_ids'],['hub'])
                self.assertFalse(service.ledger.get(ids['trade_evidence_id'])['payload']['exact_grade_identity_established'])
                choices=[]
                for policy in ('observe','require_declared_capacity'):
                    spec=deepcopy(service.ledger.get(ids['spec_id'])['payload']);spec['supply_policy']=policy
                    record=service.record('discovery_spec',spec)
                    compiled=service.operate('compile_material_research',{'spec_id':record['id']})
                    self.assertEqual(compiled['result']['status'],'ready',compiled['result']['diagnostics'])
                    run=server.workflows.submit(compiled['result']['workflow_plan_id']);deadline=time.monotonic()+20
                    while run['status'] not in {'succeeded','failed','interrupted','cancelled'}:
                        self.assertLess(time.monotonic(),deadline);time.sleep(.02);run=server.workflows.get(run['id'])
                    self.assertEqual(run['status'],'succeeded',run)
                    decision=service.ledger.get(run['nodes']['acquisition']['result_record_id'])
                    self.assertEqual(decision['payload']['nature'],'synthetic')
                    self.assertFalse(decision['payload']['physical_execution_authorized'])
                    choices.append([c['features'][0] for c in decision['payload']['selected']])
                    genealogy=service.ledger.package(decision['id'])
                    self.assertIn(ids['geo_artifact_id'],{r['id'] for r in genealogy['records']})
                self.assertIn(.25,choices[0]);self.assertTrue(choices[1]);self.assertEqual(set(choices[1]),{.05})
                self.assertTrue(service.ledger.verify_chain()['valid']);self.assertEqual(service.state()['physical_observations'],0)
            finally:server.server_close()

    def test_cli_creates_a_ready_program_and_reuses_its_source_fixture(self):
        with tempfile.TemporaryDirectory() as temp:
            command=[sys.executable,'-m','polyforge','--db',str(Path(temp)/'demo.sqlite3'),'supply-demo']
            outputs=[json.loads(subprocess.run(command,capture_output=True,text=True,check=True,timeout=30).stdout) for _ in range(2)]
            self.assertTrue(outputs[0]['created']);self.assertFalse(outputs[1]['created'])
            self.assertEqual(outputs[0]['spec_id'],outputs[1]['spec_id'])
            self.assertEqual(outputs[1]['compilation_status'],'ready')
            self.assertTrue(outputs[1]['workflow_plan_id'])
