"""Computational programs share real engine contracts and one durable runtime."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import tempfile
import time
import unittest
import zipfile

from polyforge.discovery_demo import seed_discovery
from polyforge.programs import ProgramResultRejected
from polyforge.server import make_server
from polyforge.service import Service


FORMULATION={'basis':'mass_as_supplied','ingredients':[{'id':'resin','amount':100}]}


class ProgramTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'platform.sqlite3'
        self.server=make_server(self.path,port=0);self.s=self.server.service
        self.ids=seed_discovery(self.s)

    def tearDown(self):
        self.server.server_close();self.temp.cleanup()

    def program(self,stages=None,**overrides):
        data={'name':'Computational control program','objective':'Exercise actual engines through shared records and result bindings.',
              'material_ids':[self.ids['material_id']],'source_ids':[self.ids['source_id']],
              'stages':stages or [self.validator()]}
        data.update(overrides)
        return self.s.record('computational_program',data)

    def validator(self,identity='formulation',**overrides):
        stage={'id':identity,'kind':'operation','operation':'validate_formulation',
               'input':deepcopy(FORMULATION),'criteria':[{'path':['status'],'equals':'valid'}]}
        stage.update(overrides);return stage

    def compile(self,program):
        return self.s.operate('compile_computational_program',{'program_id':program['id']})

    def execute(self,compiled):
        self.assertEqual(compiled['result']['status'],'ready',compiled['result']['diagnostics'])
        run=self.server.workflows.submit(compiled['result']['workflow_plan_id']);deadline=time.monotonic()+20
        while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
            self.assertLess(time.monotonic(),deadline,'Program did not settle')
            time.sleep(.02);run=self.server.workflows.get(run['id'])
        return run

    def metadata(self,compiled,stage):
        return next(row for row in compiled['result']['stages'] if row['id']==stage)

    def output(self,compiled,run,stage):
        node=self.metadata(compiled,stage)['output_node_id']
        return self.s.ledger.get(run['nodes'][node]['result_record_id'])

    def check_result(self,compiled,run,stage):
        node=self.metadata(compiled,stage)['completion_node_id']
        return self.s.ledger.get(run['nodes'][node]['result_record_id'])

    def test_research_expansion_binds_its_actual_decision_into_a_portable_package(self):
        program=self.program([
            {'id':'research','kind':'material_research','spec_id':self.ids['spec_id']},
            {'id':'package','kind':'operation','operation':'export_material_package','depends_on':['research'],
             'input':{'requested_use':'research'},'bindings':{'record_id':{'stage':'research','path':['record','id']}}},
        ])
        compiled=self.compile(program);run=self.execute(compiled)
        self.assertEqual(run['status'],'succeeded',run)
        decision=self.output(compiled,run,'research');export=self.output(compiled,run,'package')
        self.assertEqual(decision['kind'],'discovery_decision');self.assertEqual(len(decision['payload']['selected']),2)
        self.assertEqual(export['payload']['root'],decision['id'])
        content=self.s.artifacts.read(export['payload']['package_artifact_id'])
        with zipfile.ZipFile(BytesIO(content)) as archive:
            manifest=json.loads(archive.read('manifest.json'))
        self.assertEqual(manifest['root'],decision['id'])
        self.assertIn(self.ids['spec_id'],{row['id'] for row in manifest['records']})
        genealogy=self.s.ledger.package(run['latest_event_id'])
        self.assertTrue({program['id'],decision['id'],export['id']}<={row['id'] for row in genealogy['records']})
        for stage in ('research','package'):
            check=self.check_result(compiled,run,stage)['payload']
            self.assertEqual(check['status'],'passed');self.assertFalse(check['production_authorized'])

    def test_research_protocol_branch_is_preserved_and_joined_before_completion(self):
        procedure=self.s.record('procedure_revision',{'name':'Synthetic manual review','source_ids':[self.ids['source_id']],
            'operations':[{'operation':'operator_review','parameters':{}}],'required_capabilities':['manual_operator']})
        spec=deepcopy(self.s.ledger.get(self.ids['spec_id'])['payload']);spec['procedure_id']=procedure['id']
        retained=self.s.record('discovery_spec',spec)
        program=self.program([{'id':'research','kind':'material_research','spec_id':retained['id']}])
        compiled=self.compile(program);self.assertEqual(compiled['result']['node_count'],5)
        plan=self.s.ledger.get(compiled['result']['workflow_plan_id'])['payload']
        protocol=next(node for node in plan['nodes'] if node['operation']=='compile_lab_protocol')
        check=next(node for node in plan['nodes'] if node['operation']=='require_program_result')
        self.assertIn(protocol['id'],check['depends_on'])
        run=self.execute(compiled);self.assertEqual(run['status'],'succeeded',run)
        self.assertEqual(self.s.ledger.get(run['nodes'][protocol['id']]['result_record_id'])['payload']['status'],'ready')

    def test_nested_resolved_record_cannot_hide_an_outside_material_identity(self):
        other=self.s.record('material',{'name':'Different material identity','family':'thermoplastic'},[self.ids['source_id']])
        program=self.program()
        response=self.s.operate('resolve_definition',{'material_id':other['id']})
        record=self.s.ledger.append('operation_result',{'operation':'resolve_definition','result':response['result']},[other['id']])
        with self.assertRaises(ProgramResultRejected) as failure:
            self.s.operate('require_program_result',{'program_id':program['id'],'record_id':record['id'],'criteria':[]})
        check=self.s.ledger.get(failure.exception.result_record_id)['payload']
        self.assertEqual(check['status'],'rejected');self.assertIn(other['id'],check['material_context']['mismatched_material_ids'])

    def test_pure_validator_result_is_unwrapped_for_checks_and_downstream_bindings(self):
        program=self.program([
            self.validator(),
            {'id':'observation','kind':'operation','operation':'normalize_observation','depends_on':['formulation'],
             'input':{'property':'mass','unit':'g','method_revision':'software-control/1','nature':'synthetic',
                      'channel':'synthetic_generator','source_id':self.ids['source_id']},
             'bindings':{'value':{'stage':'formulation','path':['result','total_amount']}},
             'criteria':[{'path':['value'],'equals':100.0},{'path':['unit'],'equals':'g'}]},
        ])
        compiled=self.compile(program);run=self.execute(compiled)
        self.assertEqual(run['status'],'succeeded',run)
        validator=self.output(compiled,run,'formulation')
        self.assertEqual(validator['kind'],'operation_result')
        self.assertEqual(validator['payload']['result']['status'],'valid')
        self.assertEqual(self.check_result(compiled,run,'formulation')['payload']['criteria'][0]['actual'],'valid')
        self.assertEqual(self.output(compiled,run,'observation')['payload']['value'],100.0)

    def test_rejected_semantic_check_is_retained_and_prevents_downstream_jobs(self):
        program=self.program([
            self.validator(criteria=[{'path':['status'],'equals':'ready'}]),
            {'id':'downstream','kind':'operation','operation':'simulate_cure','depends_on':['formulation'],'input':{}},
        ])
        compiled=self.compile(program);run=self.execute(compiled)
        self.assertEqual(run['status'],'failed')
        failed=self.check_result(compiled,run,'formulation')
        self.assertEqual(failed['kind'],'program_result_check');self.assertEqual(failed['payload']['status'],'rejected')
        self.assertEqual(failed['payload']['criteria'][0]['actual'],'valid')
        downstream=self.metadata(compiled,'downstream')['output_node_id']
        self.assertEqual(run['nodes'][downstream]['status'],'blocked');self.assertNotIn('job_id',run['nodes'][downstream])
        self.assertEqual(len(self.server.jobs.list()),2)
        self.assertFalse(self.s.ledger.list('simulation'))

    def test_explicit_null_differs_from_a_missing_result_path(self):
        source=self.s.record('source',{'title':'Nullable result control','content':'Software-only declaration.',
            'origin':'local','permitted_uses':['research'],'nullable':None})
        accepted=self.s.operate('require_program_result',{'record_id':source['id'],'criteria':[{'path':['nullable'],'equals':None}]})
        self.assertTrue(accepted['result']['criteria'][0]['found'])
        with self.assertRaises(ProgramResultRejected) as error:
            self.s.operate('require_program_result',{'record_id':source['id'],'criteria':[{'path':['missing'],'equals':None}]})
        rejected=self.s.ledger.get(error.exception.result_record_id)
        self.assertFalse(rejected['payload']['criteria'][0]['found'])
        self.assertEqual(rejected['parents'],[source['id']])

    def test_boolean_result_criteria_do_not_match_numeric_one(self):
        source=self.s.record('source',{'title':'Numeric result control','content':'Software-only declaration.',
            'origin':'local','permitted_uses':['research'],'one':1,'truth':True})
        for path,expected in ((['one'],True),(['truth'],1)):
            with self.subTest(path=path),self.assertRaises(ProgramResultRejected) as error:
                self.s.operate('require_program_result',{'record_id':source['id'],'criteria':[{'path':path,'equals':expected}]})
            self.assertFalse(self.s.ledger.get(error.exception.result_record_id)['payload']['criteria'][0]['passed'])

    def test_empty_research_criteria_cannot_disable_its_mandatory_acquisition_check(self):
        data=deepcopy(self.s.ledger.get(self.ids['spec_id'])['payload']);data['budget']=0
        spec=self.s.record('discovery_spec',data)
        program=self.program([
            {'id':'research','kind':'material_research','spec_id':spec['id'],'criteria':[]},
            {'id':'package','kind':'operation','operation':'export_material_package','depends_on':['research'],
             'input':{},'bindings':{'record_id':{'stage':'research','path':['record','id']}}},
        ])
        compiled=self.compile(program);run=self.execute(compiled)
        self.assertEqual(run['status'],'failed')
        decision=self.output(compiled,run,'research')
        self.assertEqual(decision['payload']['status'],'no_eligible_candidates')
        rejected=self.check_result(compiled,run,'research')['payload']
        self.assertEqual(rejected['criteria'][0]['equals'],'proposed')
        self.assertEqual(rejected['criteria'][0]['actual'],'no_eligible_candidates')
        self.assertFalse(self.s.ledger.list('package_export'))

    def test_user_stage_names_cannot_collide_with_lowered_node_identifiers(self):
        names=['a','a_task','a_check','p000_task']
        stages=[self.validator(name,depends_on=names[index-1:index] if index else []) for index,name in enumerate(names)]
        compiled=self.compile(self.program(stages));plan=self.s.ledger.get(compiled['result']['workflow_plan_id'])
        nodes=plan['payload']['nodes']
        self.assertEqual(len(nodes),8);self.assertEqual(len({node['id'] for node in nodes}),8)
        run=self.execute(compiled);self.assertEqual(run['status'],'succeeded',run)
        self.assertEqual({row['id'] for row in compiled['result']['stages']},set(names))

    def test_cycles_unknown_dependencies_and_undeclared_binding_producers_block_compilation(self):
        cases=[
            [self.validator('a',depends_on=['b']),self.validator('b',depends_on=['a'])],
            [self.validator('a',depends_on=['absent'])],
            [self.validator('a'),{'id':'b','kind':'operation','operation':'simulate_cure','input':{},
                                  'bindings':{'duration_s':{'stage':'a','path':['result','total_amount']}}}],
        ]
        for stages in cases:
            with self.subTest(stages=[stage['id'] for stage in stages]):
                compiled=self.compile(self.program(stages))
                self.assertEqual(compiled['result']['status'],'blocked')
                self.assertIsNone(compiled['result']['workflow_plan_id']);self.assertTrue(compiled['result']['diagnostics'])
        self.assertFalse(self.server.jobs.list())

    def test_missing_runtime_binding_fails_the_consumer_and_blocks_descendants(self):
        program=self.program([
            self.validator('a'),
            {'id':'b','kind':'operation','operation':'simulate_cure','depends_on':['a'],'input':{},
             'bindings':{'duration_s':{'stage':'a','path':['result','absent']}}},
            {'id':'c','kind':'operation','operation':'simulate_cure','depends_on':['b'],'input':{}},
        ])
        compiled=self.compile(program);run=self.execute(compiled)
        self.assertEqual(run['status'],'failed')
        self.assertEqual(run['nodes'][self.metadata(compiled,'b')['output_node_id']]['status'],'failed')
        self.assertEqual(run['nodes'][self.metadata(compiled,'c')['output_node_id']]['status'],'blocked')
        self.assertEqual(len(self.server.jobs.list()),2)

    def test_expansion_enforces_the_existing_32_node_workflow_budget(self):
        stages=[{'id':'research','kind':'material_research','spec_id':self.ids['spec_id']}]
        stages.extend(self.validator('control_'+str(index)) for index in range(15))
        compiled=self.compile(self.program(stages))
        self.assertEqual(compiled['result']['status'],'blocked');self.assertIsNone(compiled['result']['workflow_plan_id'])
        self.assertTrue(any('32-node' in row['message'] for row in compiled['result']['diagnostics']))
        self.assertFalse(self.server.jobs.list())

    def test_restricted_source_ancestor_cannot_be_reauthorized_by_program_metadata(self):
        restricted=self.s.record('source',{'title':'Restricted origin','content':'Fixture restriction.',
            'origin':'local','permitted_uses':['internal_only']})
        child=self.s.record('source',{'title':'Attempted broader declaration','content':'Fixture restriction propagation.',
            'origin':'local','permitted_uses':['research']},[restricted['id']])
        program=self.program(source_ids=[child['id']],permitted_uses=['research'])
        with self.assertRaisesRegex(ValueError,'does not permit'):
            self.compile(program)
        self.assertFalse(self.s.ledger.list('program_compilation'))

    def test_synthetic_ancestry_cannot_be_promoted_to_physical_by_program_inputs(self):
        program=self.program(nature='physical',production_authorized=True,machine_write_enabled=True)
        self.assertEqual(program['payload']['nature'],'synthetic')
        self.assertFalse(program['payload']['production_authorized']);self.assertFalse(program['payload']['machine_write_enabled'])
        compiled=self.compile(program);self.assertEqual(compiled['result']['nature'],'synthetic')
        run=self.execute(compiled);check=self.check_result(compiled,run,'formulation')['payload']
        self.assertEqual(check['nature'],'synthetic');self.assertEqual(check['qualification'],'NOT_QUALIFIED')
        self.assertFalse(check['production_authorized'])

    def foreign_definition(self):
        material=self.s.record('material',{'name':'Other explicit material','family':'thermoplastic'},[self.ids['source_id']])
        grade=self.s.record('grade',{'name':'Other supplied grade','material_id':material['id'],'supplier':'Software fixture','specification_revision':'1'})
        definition=self.s.record('material_definition',{'name':'Other explicit definition','material_id':material['id'],
            'grade_id':grade['id'],'source_ids':[self.ids['source_id']]})
        return material,definition

    def test_explicit_material_mismatch_is_diagnosed_before_executing_a_stage(self):
        material,definition=self.foreign_definition()
        program=self.program([{'id':'foreign','kind':'operation','operation':'transform_materials',
            'input':{'schema_id':self.ids['feature_schema_id'],'definition_ids':[definition['id']]}}])
        compiled=self.compile(program)
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertTrue(any(material['id'] in row['message'] for row in compiled['result']['diagnostics']))
        self.assertFalse(self.server.jobs.list())

    def test_runtime_result_identity_is_checked_against_the_frozen_program_scope(self):
        material,definition=self.foreign_definition()
        program=self.program()
        compiled=self.compile(program)
        self.assertEqual(compiled['result']['status'],'ready')
        result=self.s.operate('normalize_observation',{'property':'mass','value':1,'unit':'g','method_revision':'software-control/1',
            'nature':'synthetic','channel':'synthetic_generator','source_id':self.ids['source_id'],
            'scope':{'material_definition_id':definition['id']}})['record']
        with self.assertRaises(ProgramResultRejected) as error:
            self.s.operate('require_program_result',{'program_id':program['id'],'record_id':result['id'],'criteria':[]})
        check=self.s.ledger.get(error.exception.result_record_id)['payload']
        self.assertEqual(check['status'],'rejected')
        self.assertEqual(check['material_context']['mismatched_material_ids'],[material['id']])
        self.assertFalse(check['production_authorized'])

    def test_projection_preserves_revisions_run_history_and_explicit_snapshot_boundaries(self):
        program=self.program();snapshot=deepcopy(self.s.ledger.list());before=deepcopy(snapshot)
        self.assertEqual(self.s.programs.state(records=snapshot)['programs'][0]['status'],'draft')
        compiled=self.compile(program);run=self.execute(compiled);self.assertEqual(run['status'],'succeeded')
        projection=self.s.programs.state();entry=next(row for row in projection['programs'] if row['id']==program['id'])
        self.assertEqual(entry['status'],'succeeded');self.assertEqual(entry['latest_run']['id'],run['id'])
        self.assertEqual(len(entry['output_record_ids']),1);self.assertEqual(entry['stages'][0]['status'],'succeeded')
        self.assertEqual(self.s.programs.state(records=snapshot)['programs'][0]['status'],'draft');self.assertEqual(snapshot,before)
        # Recompilation has a fresh plan; its older attempt remains in history.
        again=self.compile(program);entry=self.s.programs.state()['programs'][0]
        self.assertEqual(entry['status'],'ready');self.assertIsNone(entry['latest_run'])
        self.assertEqual(entry['workflow_plan_id'],again['result']['workflow_plan_id']);self.assertEqual(len(entry['runs']),1)
        revised=self.program(supersedes=program['id'],revision_actor='Fixture researcher',revision_reason='Explicit new scope review')
        projection=self.s.programs.state();by_id={row['id']:row for row in projection['programs']}
        self.assertEqual(projection['counts']['active_programs'],1)
        self.assertEqual(by_id[program['id']]['superseded_by'],revised['id'])
        self.assertEqual(by_id[revised['id']]['supersedes'],program['id'])
        self.assertEqual(self.s.ledger.get(program['id']),program)

    def test_offline_compilation_preserves_the_existing_runtime_lease_and_all_old_records(self):
        program=self.program();before=deepcopy(self.s.ledger.list());runtime=self.server.jobs
        offline=Service(self.path)
        compiled=offline.operate('compile_computational_program',{'program_id':program['id']})
        self.assertEqual(compiled['result']['status'],'ready')
        self.assertIs(self.server.jobs,runtime);self.assertFalse(runtime.closed)
        self.assertEqual(self.s.ledger.list()[:len(before)],before)
        self.assertEqual(self.execute(compiled)['status'],'succeeded')
        with self.assertRaisesRegex(ValueError,'owns this ledger'):
            make_server(self.path,port=0)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_invalid_criterion_paths_and_recursive_program_stages_are_rejected(self):
        count=len(self.s.ledger.list())
        for path in ([],[-1],[True],['']):
            with self.subTest(path=path),self.assertRaises(ValueError):
                self.s.operate('require_program_result',{'record_id':self.ids['source_id'],'criteria':[{'path':path,'equals':None}]})
        self.assertEqual(len(self.s.ledger.list()),count)
        for operation in ('compile_computational_program','require_program_result'):
            with self.subTest(operation=operation):
                program=self.program([{'id':'recursive','kind':'operation','operation':operation,'input':{}}])
                compiled=self.compile(program)
                self.assertEqual(compiled['result']['status'],'blocked');self.assertIsNone(compiled['result']['workflow_plan_id'])
