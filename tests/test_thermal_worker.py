"""Actual bounded GROMACS NPT execution and scientific-worker failure contracts."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from polyforge.adapters import Adapters,ROOT
from polyforge.artifacts import ArtifactStore
from polyforge.ledger import Ledger
from polyforge.thermal_research import ThermalResearch,ThermalExecutionError


READY=(ROOT/'.workers/scientific/bin/python').is_file()


@unittest.skipUnless(READY,'Optional scientific worker required for actual NPT runtime verification')
class ActualThermalWorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.ledger=Ledger(Path(self.temp.name)/'ledger.sqlite3');self.store=ArtifactStore(self.ledger)
        self.adapter=Adapters(self.ledger,self.store);self.thermal=ThermalResearch(self.ledger,self.store,self.adapter)
        self.prepared=self.adapter.operate('prepare_md',{'preset':'spc_water_smoke','steps':5})['record']
        self.inputs={a['filename']:a['id'] for a in self.prepared['payload']['artifacts']}
        self.source=self.ledger.append('source',{'title':'Water verification scope','content':'SPC water numerical NPT check only; compressibility4.5e-5bar^-1 is a declared reference parameter.',
            'origin':'local','nature':'reported','permitted_uses':['research']})

    def tearDown(self):self.temp.cleanup()

    def compile(self,**changes):
        data={'name':'SPC water short NPT verification','coordinates_artifact_id':self.inputs['coordinates.gro'],'topology_artifact_id':self.inputs['topology.top'],
            'force_field_revision':self.prepared['payload']['backend_revision']+' / amber99sb-ildn.ff SPC reference',
            'source_ids':[self.source['id']],'schedule':[{'temperature':{'value':300,'unit':'K'},'steps':5},{'temperature':{'value':310,'unit':'K'},'steps':5}],
            'pressure':{'value':1,'unit':'bar'},'compressibility':{'value':4.5e-5,'unit':'1/bar'},'dt':{'value':.001,'unit':'ps'},'seed':42,'profile':'local_verification'}
        data.update(changes);return self.thermal.operate('compile_thermal_md_protocol',data)

    def test_actual_short_npt_phases_retain_density_decks_trajectories_and_logs(self):
        protocol=self.compile();self.assertEqual(protocol['result']['status'],'ready')
        result=self.thermal.operate('run_thermal_verification',{'protocol_id':protocol['record']['id']})
        payload=result['result'];self.assertEqual(payload['status'],'completed');self.assertEqual(payload['ensemble'],'NPT');self.assertEqual(payload['atom_count'],648)
        self.assertEqual(payload['total_steps'],10);self.assertEqual(len(payload['phase_results']),2)
        self.assertEqual(payload['nature'],'simulation');self.assertFalse(payload['equilibration_established']);self.assertFalse(payload['production_authorized'])
        artifacts={a['filename']:a for a in payload['artifacts']}
        self.assertEqual(hashlib.sha256(self.store.read(artifacts['phase-00.mdp']['id'])).hexdigest(),protocol['result']['mdp_decks'][0]['sha256'])
        csv=self.store.read(payload['density_artifact_id']).decode();self.assertIn('target_temperature_K',csv)
        self.assertGreaterEqual(len(csv.splitlines()),5)
        self.assertIn('phase-00-commands.json',artifacts);self.assertIn('phase-01.trr',artifacts)
        self.assertTrue(payload['trajectory_unwrapped']);self.assertEqual(payload['preview_status'],'retained')
        preview=self.ledger.get(payload['trajectory_preview_artifact_id'])
        self.assertIn(payload['trajectory_artifact_id'],preview['parents'])
        scene=json.loads(self.store.read(preview['id']));self.assertTrue(scene['unwrapped']);self.assertEqual(scene['source_atom_count'],648)
        self.assertTrue(self.ledger.verify_chain()['valid'])

    def test_nonzero_solver_exit_becomes_retained_failure_and_never_completed_result(self):
        invalid=self.store.put(b'#include "amber99sb-ildn.ff/forcefield.itp"\n[ system ]\nBroken reference\n[ molecules ]\nNOT_A_MOLECULE 216\n','invalid.top','text/plain',
            [self.source['id']],{'nature':'reported','permitted_uses':['research']})
        protocol=self.compile(topology_artifact_id=invalid['id'])
        with self.assertRaises(ThermalExecutionError) as failure:
            self.thermal.operate('run_thermal_verification',{'protocol_id':protocol['record']['id']})
        record=self.ledger.get(failure.exception.result_record_id)
        self.assertEqual(record['payload']['status'],'failed');self.assertFalse(record['payload']['equilibration_established'])
        self.assertTrue(record['payload']['artifact_ids'])
        logs=[self.store.read(key).decode() for key in record['payload']['artifact_ids']]
        receipts=[json.loads(value) for value in logs if value.startswith('{')]
        self.assertTrue(any(r.get('exit_code',0)!=0 and r.get('arguments',[None])[0]=='grompp' and r.get('stderr') for r in receipts))

    def test_worker_refuses_changed_deck_and_external_step_budget(self):
        protocol=self.compile()['result']
        inputs={'schedule':protocol['schedule'],'pressure_bar':protocol['pressure_bar'],'compressibility_per_bar':protocol['compressibility_per_bar'],
            'dt_ps':protocol['dt_ps'],'seed':protocol['seed'],'deck_sha256s':['0'*64]*2,
            'coordinates_content':base64.b64encode(self.store.read(self.inputs['coordinates.gro'])).decode(),
            'topology_content':base64.b64encode(self.store.read(self.inputs['topology.top'])).decode()}
        with self.assertRaisesRegex(ValueError,'digest'):self.adapter._worker('verify_thermal_npt',inputs)
        inputs['schedule'][0]['steps']=200000000
        with self.assertRaises(ValueError):self.adapter._worker('verify_thermal_npt',inputs)


if __name__=='__main__':unittest.main()
