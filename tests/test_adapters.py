"""Adapter contracts and actual selected scientific-backend execution."""
import json
from pathlib import Path
import tempfile
import unittest

from polyforge.adapters import Adapters,AdapterExecutionError,ROOT
from polyforge.artifacts import ArtifactStore
from polyforge.ledger import Ledger

READY=(ROOT/'.workers/scientific/bin/python').is_file()


class AdapterFixture(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.ledger=Ledger(Path(self.temp.name)/'ledger.sqlite3')
        self.artifacts=ArtifactStore(self.ledger)
        self.adapters=Adapters(self.ledger,self.artifacts)

    def tearDown(self):self.temp.cleanup()

    def artifact(self,content,name='input.json',rights=None,nature='synthetic'):
        if isinstance(content,str):content=content.encode()
        return self.artifacts.put(content,name,'application/json',metadata={
            'nature':nature,'capture_channel':'synthetic_generator' if nature=='synthetic' else 'document',
            'permitted_uses':rights or ['research']})


class AdapterContracts(AdapterFixture):
    def test_missing_worker_is_reported_without_false_registration(self):
        adapter=Adapters(self.ledger,self.artifacts,Path(self.temp.name)/'missing-python')
        self.assertTrue(all(not x['adapter_registered'] for x in adapter.capabilities()))
        with self.assertRaises(ValueError):adapter.operate('describe_polymer',{'psmiles':'*CC*'})
        self.assertEqual(self.ledger.list(),[])

    def test_unknown_operations_fields_and_commands_are_rejected(self):
        for op,data in [('execute_shell',{'command':'true'}),('describe_polymer',{'psmiles':'*CC*','command':'true'}),('run_md',{'tpr_path':'/etc/passwd'})]:
            with self.subTest(op=op),self.assertRaises(ValueError):self.adapters.operate(op,data)
        self.assertEqual(self.ledger.list(),[])

    def test_research_rights_checked_before_worker_or_read(self):
        source=self.artifact('{"positions":[]}',rights=['internal_display'])
        before=len(self.ledger.list())
        with self.assertRaises(ValueError):
            self.adapters.operate('analyze_trajectory',{'artifact_id':source['id'],'format':'json','length_unit':'nm','time_unit':'ps','time_step':1,'unwrapped':True})
        self.assertEqual(len(self.ledger.list()),before)

    def test_run_requires_prepared_record_not_arbitrary_binary(self):
        raw=self.artifact(b'not a TPR',name='untrusted.tpr')
        with self.assertRaises(ValueError):self.adapters.operate('run_md',{'prepared_id':raw['id']})


@unittest.skipUnless(READY,'Optional scientific worker not installed; scripts/setup-scientific.sh enables actual tool checks')
class ActualScientificAdapters(AdapterFixture):
    def test_real_polymetrix_repeat_fragment_descriptors(self):
        result=self.adapters.operate('describe_polymer',{'psmiles':'*CC*'})
        values={v['name']:v for v in result['result']['descriptors']}
        self.assertAlmostEqual(values['repeat_fragment_exact_mass']['value'],28.0313,places=3)
        self.assertEqual(values['repeat_fragment_exact_mass']['unit'],'Da')
        self.assertEqual(result['result']['backend'],'PolyMetriX')
        self.assertEqual(result['result']['backend_revision'],'0.2.0')
        self.assertNotEqual(result['result']['nature'],'physical')

    def test_real_cosmolkit_retains_reproducible_conformer_scene(self):
        result=self.adapters.operate('analyze_structure',{'smiles':'CCO','seed':42})
        payload=result['result']
        self.assertEqual(payload['atom_count'],3)
        self.assertAlmostEqual(payload['molecular_weight']['value'],46.069,places=3)
        self.assertEqual(payload['conformer_atom_count'],9)
        coordinates=self.artifacts.read(payload['coordinate_artifact_id']).decode()
        self.assertEqual(int(coordinates.splitlines()[0]),9)
        scene=json.loads(self.artifacts.read(payload['scene_artifact_id']))
        self.assertEqual(scene['elements'][:3],['C','C','O'])
        self.assertEqual(len(scene['bonds']),8)
        self.assertEqual(scene['unit'],'angstrom')
        again=self.adapters.operate('analyze_structure',{'smiles':'CCO','seed':42})
        scene2=json.loads(self.artifacts.read(again['result']['scene_artifact_id']))
        self.assertEqual(scene['positions'],scene2['positions'])

    def test_real_molrs_known_displacement_curve_and_origin(self):
        source=self.artifact(json.dumps({'positions':[[[0,0,0]],[[1,0,0]],[[2,0,0]]]}))
        response=self.adapters.operate('analyze_trajectory',{'artifact_id':source['id'],'format':'json',
            'length_unit':'nm','time_unit':'ps','time_step':.5,'unwrapped':True,'max_lag':2})
        result=response['result']
        self.assertEqual(result['curve']['mean_squared_displacement'],[0,1,4])
        self.assertEqual(result['curve']['lag_times'],[0,.5,1])
        self.assertEqual(result['curve']['value_unit'],'nm^2')
        self.assertEqual(result['nature'],'synthetic')
        self.assertEqual(result['qualification'],'NOT_QUALIFIED_SYNTHETIC_ONLY')
        package=self.ledger.package(response['record']['id'])
        self.assertIn(source['id'],{r['id'] for r in package['records']})

    def test_wrapped_trajectory_failure_is_retained(self):
        source=self.artifact(json.dumps({'positions':[[[0,0,0]],[[1,0,0]]]}))
        with self.assertRaises(AdapterExecutionError) as error:
            self.adapters.operate('analyze_trajectory',{'artifact_id':source['id'],'length_unit':'nm',
                'time_unit':'ps','time_step':1,'unwrapped':False})
        record=self.ledger.get(error.exception.result_record_id)
        self.assertEqual(record['payload']['status'],'failed')
        self.assertIn('unwrapped',record['payload']['error'])
        self.assertIn(source['id'],record['parents'])

    def test_real_polyconf_builds_linked_coordinate_hypothesis(self):
        pdb='''HETATM    1  N1  MON A   1       0.000   0.000   0.000  1.00  0.00           N
HETATM    2  C1  MON A   1       1.000   0.000   0.000  1.00  0.00           C
HETATM    3  CX  MON A   1       2.000   0.000   0.000  1.00  0.00           C
HETATM    4  NX  MON A   1       1.000   1.000   0.000  1.00  0.00           N
CONECT    1    2    3
CONECT    2    1    4
CONECT    3    1
CONECT    4    2
END
'''
        monomer=self.artifact(pdb,'monomer.pdb')
        result=self.adapters.operate('build_polymer',{'start_artifact_id':monomer['id'],'monomer_artifact_id':monomer['id'],
            'repeat_count':2,'connection_map':{'P':'C1','Q':'CX','R':'NX','S':'N1'},
            'joins':[['N1','C1']],'dummy_names':{'previous':'CX','incoming':'NX'}})['result']
        self.assertEqual(result['backend'],'PolyConstruct/PolyConf')
        self.assertEqual(result['residue_count'],2)
        self.assertEqual(result['atom_count'],6)
        self.assertFalse(result['parameterized'])
        self.assertEqual(result['nature'],'synthetic')
        self.assertEqual(int(self.artifacts.read(result['coordinate_artifact_id']).splitlines()[0]),6)

    def test_real_gromacs_preparation_and_short_integration(self):
        capability=next(c for c in self.adapters.capabilities() if c['name']=='GROMACS')
        if not capability['adapter_registered']:self.skipTest(capability.get('reason'))
        prepared=self.adapters.operate('prepare_md',{'preset':'spc_water_smoke','steps':2,'seed':42})
        self.assertEqual(prepared['result']['status'],'prepared')
        self.assertTrue(self.artifacts.read(prepared['result']['tpr_artifact_id']))
        response=self.adapters.operate('run_md',{'prepared_id':prepared['record']['id']})
        self.assertEqual(response['result']['status'],'completed')
        self.assertEqual(response['result']['steps'],2)
        self.assertEqual(response['result']['nature'],'simulation')
        self.assertGreater(len(self.artifacts.read(response['result']['trajectory_artifact_id'])),1000)
        self.assertTrue(response['result']['trajectory_unwrapped'])
        self.assertEqual(response['result']['preview_status'],'retained',response['result'].get('preview_reason'))
        preview_id=response['result']['trajectory_preview_artifact_id']
        preview=json.loads(self.artifacts.read(preview_id))
        self.assertEqual(preview['unit'],'nm')
        self.assertEqual(preview['nature'],'simulation')
        self.assertEqual(len(preview['frames']),3)
        self.assertAlmostEqual(preview['frames'][-1]['time_s'],.004e-12,places=21)
        self.assertEqual(preview['frames'][-1]['source_step'],2)
        self.assertEqual(preview['source_atom_count'],648)
        self.assertIn(response['result']['trajectory_artifact_id'],self.ledger.get(preview_id)['parents'])
        analyzed=self.adapters.operate('analyze_trajectory',{'artifact_id':response['result']['trajectory_artifact_id'],
            'format':'trr','length_unit':'nm','time_unit':'ps','time_step':.002,'unwrapped':True,'max_lag':1})['result']
        self.assertEqual(analyzed['frame_count'],3)
        self.assertEqual(analyzed['atom_count'],648)
        package=self.ledger.package(response['record']['id'])
        self.assertIn(prepared['record']['id'],{r['id'] for r in package['records']})
        self.assertIn('not a polymer model',response['result']['scope'])

    def test_md_budget_cannot_be_increased_by_caller(self):
        with self.assertRaises(AdapterExecutionError):self.adapters.operate('prepare_md',{'steps':1000000})
        failure=self.ledger.list('scientific_execution')[-1]
        self.assertEqual(failure['payload']['status'],'failed')

    def test_solver_failure_retains_complete_process_log_artifact(self):
        capability=next(c for c in self.adapters.capabilities() if c['name']=='GROMACS')
        if not capability['adapter_registered']:self.skipTest(capability.get('reason'))
        prepared=self.adapters.operate('prepare_md',{'steps':1})['result']
        coordinates=next(a['id'] for a in prepared['artifacts'] if a['filename']=='coordinates.gro')
        bad=self.artifact('[ system ]\nUndefined model\n[ molecules ]\nNO_SUCH_MOLECULE 1\n','bad.top',nature='reported')
        with self.assertRaises(AdapterExecutionError) as raised:
            self.adapters.operate('prepare_md',{'preset':'provided_topology','coordinates_artifact_id':coordinates,
                'topology_artifact_id':bad['id'],'force_field_revision':'invalid demonstration/1','steps':1})
        failed=self.ledger.get(raised.exception.result_record_id)
        self.assertEqual(failed['payload']['status'],'failed')
        self.assertEqual(len(failed['payload']['artifact_ids']),1)
        logs=json.loads(self.artifacts.read(failed['payload']['artifact_ids'][0]))
        self.assertNotEqual(logs['exit_code'],0)
        self.assertIn('grompp',logs['arguments'])
        self.assertTrue(logs['stderr'])

    def test_real_polytop_joins_supplied_parameter_topologies(self):
        itp="""[ moleculetype ]
MON 3
[ atoms ]
1 CH2 1 MON C1 1 0.0 14.027
2 CH2 1 MON C2 2 0.0 14.027
3 H 1 MON H1 3 0.0 1.008
4 H 1 MON H2 4 0.0 1.008
[ bonds ]
1 2 1 0.15 1000
1 3 1 0.10 1000
2 4 1 0.10 1000
[ angles ]
3 1 2 1 109.0 100
1 2 4 1 109.0 100
"""
        source=self.artifact(itp,'monomer.itp')
        result=self.adapters.operate('build_polymer_topology',{'monomer_artifact_id':source['id'],'repeat_count':2,
            'junctions':{'from':{'bonding_atom':'C1','leaving_atom':'H1'},'to':{'bonding_atom':'C2','leaving_atom':'H2'}},
            'force_field_revision':'Fictional parser/construction fixture'})['result']
        self.assertEqual(result['atom_count'],6)
        self.assertEqual(result['bond_count'],5)
        self.assertEqual(result['output_charge_e'],0)
        self.assertEqual(result['nature'],'synthetic')
        emitted=self.artifacts.read(result['topology_artifact_id']).decode()
        self.assertIn('[ atoms ]',emitted)
        self.assertIn('[ bonds ]',emitted)
