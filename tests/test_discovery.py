"""End-to-end requirements for the material research compiler and evidence loop."""
import tempfile
import unittest
from pathlib import Path
from polyforge.service import Service


class DiscoveryEntryTests(unittest.TestCase):
    def test_structured_material_research_is_a_registered_public_operation(self):
        with tempfile.TemporaryDirectory() as temp:
            service=Service(Path(temp)/'discovery.sqlite3')
            self.assertIn('compile_material_research',service.operation_names())
            self.assertIn('transform_materials',service.operation_names())
            self.assertIn('material_definition',service.record_kinds())
            self.assertIn('discovery_spec',service.record_kinds())


class MaterialDiscoveryTests(unittest.TestCase):
    def setUp(self):
        from polyforge.discovery_demo import seed_discovery
        from polyforge.server import make_server
        self.temp=tempfile.TemporaryDirectory()
        self.server=make_server(Path(self.temp.name)/'discovery.sqlite3',port=0)
        self.service=self.server.service
        self.ids=seed_discovery(self.service)
        self.spec=self.service.ledger.get(self.ids['spec_id'])

    def tearDown(self):
        self.server.server_close();self.temp.cleanup()

    def compile(self, **changes):
        from copy import deepcopy
        spec=self.spec
        if changes:
            payload=deepcopy(spec['payload']);payload.update(changes)
            spec=self.service.record('discovery_spec',payload,[spec['id']])
        return self.service.operate('compile_material_research',{'spec_id':spec['id']})

    def run_program(self, **changes):
        import time
        compilation=self.compile(**changes)
        self.assertEqual(compilation['result']['status'],'ready',compilation['result']['diagnostics'])
        run=self.server.workflows.submit(compilation['result']['workflow_plan_id'])
        end=time.monotonic()+15
        while run['status'] not in {'succeeded','failed','cancelled','interrupted'}:
            self.assertLess(time.monotonic(),end,'Material workflow did not finish')
            time.sleep(.01);run=self.server.workflows.get(run['id'])
        self.assertEqual(run['status'],'succeeded',run)
        model=self.service.ledger.get(run['nodes']['model']['result_record_id'])
        decision=self.service.ledger.get(run['nodes']['acquisition']['result_record_id'])
        return compilation,run,model,decision

    def table(self,kind='training'):
        return self.service.operate('transform_materials',{'schema_id':self.ids['feature_schema_id'],'definition_ids':self.ids[kind+'_definition_ids']})['record']

    def dataset_input(self, **changes):
        from copy import deepcopy
        p=self.spec['payload']
        data={k:deepcopy(p[k]) for k in ('targets','rows','holdout_group_ids','grouping_unit','fidelity')}
        data['feature_table_id']=self.table()['id'];data.update(changes)
        return data

    def rank_input(self,model,**changes):
        from copy import deepcopy
        p=self.spec['payload']
        data={k:deepcopy(p[k]) for k in ('costs','budget','cost_unit','max_count','policy')}
        data.update(model_id=model['id'],feature_table_id=self.table('candidate')['id']);data.update(changes)
        return data

    def replace_label(self,row_index=0,property_name='tensile_strength',**changes):
        from copy import deepcopy
        rows=deepcopy(self.spec['payload']['rows']);old=self.service.ledger.get(rows[row_index]['observations'][property_name])
        record=self.service.ledger.append('observation',dict(old['payload'],**changes),old['parents'])
        rows[row_index]['observations'][property_name]=record['id']
        return rows

    def test_compiles_sealed_scientific_passes_and_real_dependency_execution(self):
        from polyforge.ledger import digest
        compiled,run,model,decision=self.run_program()
        ir=self.service.ledger.get(compiled['result']['ir_id']);payload=dict(ir['payload']);seal=payload.pop('seal_digest')
        self.assertEqual(seal,digest(payload))
        self.assertTrue(all(p['status']=='passed' for p in payload['passes']))
        self.assertFalse(payload['physical_execution_authorized'])
        self.assertEqual(len(model['payload']['features']),2)
        self.assertEqual(len(model['payload']['models']),2)
        dataset=self.service.ledger.get(model['payload']['dataset_id'])['payload']
        self.assertEqual(dataset['counts'],{'train':9,'holdout':3,'train_groups':3,'holdout_groups':1})
        self.assertEqual(set(model['payload']['training_group_ids'])&set(model['payload']['inspected_holdout_group_ids']),set())
        self.assertEqual(model['payload']['nature'],'synthetic')
        self.assertEqual(decision['payload']['nature'],'synthetic')
        self.assertFalse(decision['payload']['machine_write_enabled'])
        self.assertEqual(decision['payload']['planned_cost'],150)
        self.assertEqual(len(decision['payload']['selected']),2)
        package=self.service.ledger.package(run['latest_event_id'])
        self.assertIn(self.spec['id'],{r['id'] for r in package['records']})
        self.assertTrue(self.service.ledger.verify_chain()['valid'])

    def test_heldout_labels_change_diagnostics_without_changing_fit(self):
        _,_,first,_=self.run_program()
        rows=self.replace_label(row_index=6,value=10000)
        _,_,second,decision=self.run_program(rows=rows)
        for prop in first['payload']['models']:
            self.assertEqual(first['payload']['models'][prop]['gp'],second['payload']['models'][prop]['gp'])
        self.assertGreater(second['payload']['holdout']['tensile_strength']['rmse'],5000)
        self.assertEqual(decision['payload']['status'],'no_eligible_candidates')
        self.assertTrue(all(any('error gate' in reason for reason in c['reasons']) for c in decision['payload']['candidates']))

    def test_draft_missing_method_stays_blocked_and_cannot_run(self):
        from copy import deepcopy
        targets=deepcopy(self.spec['payload']['targets']);targets[0].pop('method_revision')
        compiled=self.compile(targets=targets)
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertIsNone(compiled['result']['workflow_plan_id'])
        self.assertTrue(any('method_revision' in d['message'] for d in compiled['result']['diagnostics']))
        self.assertFalse(self.service.ledger.list('job'))

    def test_unresolved_draft_does_not_execute_or_silently_ignore_questions(self):
        compiled=self.compile(unresolved=['Which test method defines outdoor embrittlement?'])
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertTrue(any('embrittlement' in d['message'] for d in compiled['result']['diagnostics']))
        self.assertIsNone(compiled['result']['workflow_plan_id'])

    def test_compiler_rejects_unsupported_chemistry_and_backend_requirements(self):
        compiled=self.compile(chemistry_constraints={'invented_chemistry_model':True})
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertTrue(any('Unsupported chemistry' in d['message'] for d in compiled['result']['diagnostics']))
        procedure=self.service.record('procedure_revision',{'name':'Unbound instrument','required_capabilities':['unregistered_robot'],'operations':[{'operation':'mix','parameters':{}}]})
        compiled=self.compile(procedure_id=procedure['id'])
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertTrue(any('unbound physical capability' in d['message'] for d in compiled['result']['diagnostics']))

    def test_censoring_wrong_conditions_methods_and_scope_block_dataset(self):
        for changes in ({'qualifier':'<'},{'conditions':{}},{'method_revision':'different/1'},{'scope':{'material_definition_id':self.ids['candidate_definition_ids'][0]}}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                self.service.operate('build_material_dataset',self.dataset_input(rows=self.replace_label(**changes)))

    def test_label_unit_and_uncertainty_conversions_are_retained(self):
        from copy import deepcopy
        rows=self.replace_label(value=20.8*1000,unit='kPa',uncertainty=500,uncertainty_unit='kPa')
        output=self.service.operate('build_material_dataset',self.dataset_input(rows=rows))['result']
        y=output['rows'][0]['y']['tensile_strength']
        self.assertAlmostEqual(y['value'],20.8);self.assertEqual(y['uncertainty'],.5);self.assertEqual(y['unit'],'MPa')

    def test_evidence_reuse_and_false_physical_fidelity_are_rejected(self):
        from copy import deepcopy
        rows=deepcopy(self.spec['payload']['rows']);rows[1]['observations']=rows[0]['observations']
        with self.assertRaisesRegex(ValueError,'cannot label'):
            self.service.operate('build_material_dataset',self.dataset_input(rows=rows))
        with self.assertRaisesRegex(ValueError,'Synthetic material definitions'):
            self.service.operate('build_material_dataset',self.dataset_input(fidelity='physical'))

    def test_unknown_holdout_and_duplicate_material_group_are_rejected(self):
        from copy import deepcopy
        rows=deepcopy(self.spec['payload']['rows']);rows.append(deepcopy(rows[0]))
        with self.assertRaisesRegex(ValueError,'one property vector'):
            self.service.operate('build_material_dataset',self.dataset_input(rows=rows))
        lot=self.service.record('lot',{'name':'Unused group','grade_id':self.ids['grade_id']})
        with self.assertRaisesRegex(ValueError,'Every held-out group'):
            self.service.operate('build_material_dataset',self.dataset_input(holdout_group_ids=[lot['id']]))

    def test_information_objective_has_independent_analytical_score(self):
        import math
        _,_,model,_=self.run_program()
        result=self.service.operate('rank_material_candidates',self.rank_input(model,policy='information_gain'))['result']
        candidate=result['candidates'][0]
        expected=0
        for prop,prediction in candidate['predictions'].items():
            noise=model['payload']['models'][prop]['hyperparameters']['future_noise_std']
            expected+=.5*math.log(1+prediction['epistemic_std']**2/noise**2)
        self.assertAlmostEqual(candidate['information_gain_nats'],expected)
        self.assertAlmostEqual(candidate['acquisition_score'],expected/candidate['cost'])
        probability=math.prod(p['target_probability'] for p in candidate['predictions'].values())
        self.assertAlmostEqual(candidate['joint_target_probability'],probability)

    def test_budget_pending_and_diversity_are_not_relaxed(self):
        _,_,model,_=self.run_program()
        selected=self.service.operate('rank_material_candidates',self.rank_input(model,budget=74))['result']
        self.assertEqual(selected['selected'],[])
        pending=self.ids['candidate_definition_ids'][:]
        selected=self.service.operate('rank_material_candidates',self.rank_input(model,pending_definition_ids=pending))['result']
        self.assertFalse(selected['selected']);self.assertTrue(all(not c['eligible'] for c in selected['candidates']))
        selected=self.service.operate('rank_material_candidates',self.rank_input(model,minimum_distance=100))['result']
        self.assertEqual(len(selected['selected']),1)

    def test_feature_revision_and_retrospective_features_are_rejected(self):
        from copy import deepcopy
        schema=self.service.ledger.get(self.ids['feature_schema_id'])
        revised=self.service.record('feature_schema',{'name':'A different revision','features':[{k:v for k,v in f.items() if k!='encoded_unit'} for f in schema['payload']['features']]})
        _,_,model,_=self.run_program()
        table=self.service.operate('transform_materials',{'schema_id':revised['id'],'definition_ids':self.ids['candidate_definition_ids']})['record']
        with self.assertRaisesRegex(ValueError,'exact fitted feature-schema'):
            self.service.operate('rank_material_candidates',self.rank_input(model,feature_table_id=table['id']))
        table=self.table();payload=deepcopy(table['payload']);payload['columns'][0]['availability']='after_experiment'
        altered=self.service.ledger.append('material_feature_table',payload,table['parents'])
        with self.assertRaisesRegex(ValueError,'after_experiment'):
            self.service.operate('build_material_dataset',self.dataset_input(feature_table_id=altered['id']))

    def test_declared_use_restrictions_are_checked_before_compilation(self):
        source=self.service.record('source',{'title':'Restricted','content':'not authorized for research','origin':'local','permitted_uses':['service_only']})
        payload=dict(self.spec['payload'],source_ids=[source['id']])
        restricted=self.service.record('discovery_spec',payload)
        with self.assertRaises(ValueError):
            self.service.operate('compile_material_research',{'spec_id':restricted['id']})

    def test_next_round_requires_fresh_selected_evidence_and_preserves_frozen_versions(self):
        from copy import deepcopy
        compiled,_,model,decision=self.run_program();selected=decision['payload']['selected'][0]['definition_id']
        group=self.service.record('lot',{'name':'New prospective synthetic batch','grade_id':self.ids['grade_id'],'nature':'synthetic'})
        definition=self.service.ledger.get(selected)['payload']
        t=definition['input_quantities']['nominal_temperature']['value']
        f=self.service.ledger.get(definition['formulation_id'])['payload']['accounting']['ingredients'][1]['mass_fraction']
        bindings={}
        for target,value in zip(self.spec['payload']['targets'],(22+40*f-.003*(t-450)**2,4.5-5*f-.002*(t-450))):
            bindings[target['property']]=self.service.operate('normalize_observation',{'property':target['property'],'value':value,'unit':target['unit'],
                'uncertainty':.5 if target['property']=='tensile_strength' else .05,'method_revision':target['method_revision'],'conditions':target['conditions'],
                'nature':'synthetic','channel':'synthetic_generator','scope':{'material_definition_id':selected,'group_id':group['id']}})['record']['id']
        row={'definition_id':selected,'group_id':group['id'],'observations':bindings}
        request={'spec_id':self.spec['id'],'decision_id':decision['id'],'new_rows':[row],'actor':'Test operator','reason':'New synthetic evidence','next_budget':100}
        frozen={r['id']:r['hash'] for r in [self.spec,model,decision]}
        new=self.service.operate('advance_material_research',request)['record']
        self.assertEqual(new['payload']['supersedes'],self.spec['id'])
        self.assertNotIn(selected,new['payload']['candidate_definition_ids'])
        self.assertEqual(new['payload']['holdout_group_ids'],self.spec['payload']['holdout_group_ids'])
        self.assertEqual(new['payload']['budget'],100)
        self.assertEqual(len(new['payload']['rows']),13)
        for key,record_hash in frozen.items():self.assertEqual(self.service.ledger.get(key)['hash'],record_hash)
        next_compiled=self.service.operate('compile_material_research',{'spec_id':new['id']})['result']
        self.assertEqual(next_compiled['status'],'ready',next_compiled['diagnostics'])
        bad=deepcopy(row);bad['group_id']=self.ids['group_ids'][0]
        with self.assertRaisesRegex(ValueError,'fresh group'):
            self.service.operate('advance_material_research',dict(request,new_rows=[bad]))
        bad=deepcopy(row);bad['definition_id']=self.ids['candidate_definition_ids'][0] if selected!=self.ids['candidate_definition_ids'][0] else self.ids['training_definition_ids'][0]
        with self.assertRaises(ValueError):self.service.operate('advance_material_research',dict(request,new_rows=[bad]))

    def test_fixture_is_idempotent_and_preserves_existing_records(self):
        from polyforge.discovery_demo import seed_discovery
        before={r['id']:r['hash'] for r in self.service.ledger.list()}
        again=seed_discovery(self.service)
        self.assertFalse(again['created']);self.assertEqual(again['spec_id'],self.spec['id'])
        self.assertEqual(before,{r['id']:r['hash'] for r in self.service.ledger.list()})

    def test_typo_constraints_and_unknown_acquisition_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError,'Unsupported research specification'):
            self.service.record('discovery_spec',dict(self.spec['payload'],unimplemented_constraints={'safety':True}))
        from copy import deepcopy
        targets=deepcopy(self.spec['payload']['targets']);targets[0]['max_holdout_rms']=1
        compiled=self.compile(targets=targets)
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertTrue(any('Unsupported target fields' in d['message'] for d in compiled['result']['diagnostics']))
        with self.assertRaisesRegex(ValueError,'input fields'):
            self.service.operate('rank_material_candidates',{'ignore_error_gates':True})

    def test_pending_references_are_checked_before_ready_compilation(self):
        compiled=self.compile(pending_definition_ids=['material_definition:unknown'])
        self.assertEqual(compiled['result']['status'],'blocked')
        self.assertIsNone(compiled['result']['workflow_plan_id'])

    def test_zero_and_decimal_budgets_are_enforced_exactly(self):
        _,_,model,_=self.run_program()
        tiny={key:1e-15 for key in self.ids['candidate_definition_ids']}
        result=self.service.operate('rank_material_candidates',self.rank_input(model,costs=tiny,budget=0))['result']
        self.assertFalse(result['selected']);self.assertEqual(result['planned_cost'],0)
        decimal={key:.1 for key in self.ids['candidate_definition_ids']}
        result=self.service.operate('rank_material_candidates',self.rank_input(model,costs=decimal,budget=.3,max_count=16))['result']
        self.assertEqual(len(result['selected']),3);self.assertEqual(result['planned_cost'],.3)

    def test_pending_aliases_and_batch_duplicate_vectors_are_not_selected_twice(self):
        _,_,model,_=self.run_program()
        original=self.service.ledger.get(self.ids['candidate_definition_ids'][0])
        fields={'name','material_id','grade_id','formulation_id','source_ids','descriptor_ids','computed_ids','computed_bindings','input_quantities','notes'}
        alias=self.service.record('material_definition',dict({k:v for k,v in original['payload'].items() if k in fields},name='Alias revision of the same features'))
        table=self.service.operate('transform_materials',{'schema_id':self.ids['feature_schema_id'],'definition_ids':[original['id'],alias['id']]})['record']
        request=self.rank_input(model,feature_table_id=table['id'],costs={original['id']:75,alias['id']:75},minimum_distance=0)
        result=self.service.operate('rank_material_candidates',request)['result']
        self.assertEqual(len(result['selected']),1)
        table=self.service.operate('transform_materials',{'schema_id':self.ids['feature_schema_id'],'definition_ids':[alias['id']]})['record']
        request=self.rank_input(model,feature_table_id=table['id'],costs={alias['id']:75},pending_definition_ids=[original['id']])
        result=self.service.operate('rank_material_candidates',request)['result']
        self.assertFalse(result['selected'])
        self.assertTrue(any('equivalent feature vector' in r.lower() for r in result['candidates'][0]['reasons']))

    def test_information_gain_remains_finite_with_tiny_declared_future_noise(self):
        import math
        params={k:dict(v,future_noise_std={'value':1e-154,'unit':v['future_noise_std']['unit']}) for k,v in self.spec['payload']['hyperparameters'].items()}
        _,_,model,decision=self.run_program(hyperparameters=params,policy='information_gain')
        self.assertTrue(decision['payload']['selected'])
        self.assertTrue(all(math.isfinite(c['information_gain_nats']) for c in decision['payload']['candidates']))

    def physical_metadata_dataset(self, wrong_grade=False, wrong_definition=False):
        """Artificial metadata for testing validation, not a physical experiment."""
        s=self.service
        material=s.record('material',{'name':'Physical-contract fixture identity A','family':'thermoplastic'})
        grade=s.record('grade',{'name':'Grade A','material_id':material['id'],'supplier':'Contract fixture','specification_revision':'test/1'})
        schema=s.record('feature_schema',{'name':'Nominal input','features':[{'name':'nominal_pressure','key':'nominal_pressure','transform':'input_quantity','unit':'MPa','quantity_kind':'generic','semantic_basis':'nominal_processing_pressure','availability':'before_experiment'}]})
        definitions=[s.record('material_definition',{'name':f'Metadata fixture {v}','material_id':material['id'],'grade_id':grade['id'],
            'input_quantities':{'nominal_pressure':{'value':v,'unit':'MPa','quantity_kind':'generic','semantic_basis':'nominal_processing_pressure','availability':'before_experiment'}}}) for v in (10,20,30,25)]
        train=s.record('lot',{'name':'Training metadata','grade_id':grade['id']})
        held_grade=grade
        if wrong_grade:
            other=s.record('material',{'name':'Different material B','family':'thermoplastic'})
            held_grade=s.record('grade',{'name':'Grade B','material_id':other['id'],'supplier':'Contract fixture','specification_revision':'test/1'})
        held=s.record('lot',{'name':'Held-out metadata','grade_id':held_grade['id']})
        campaign=s.record('campaign',{'name':'Manual protocol metadata contract','family':'thermoplastic','formulation':{'basis':'mass_as_supplied','ingredients':[{'id':'resin','amount':100}]},'requirements':[{'property':'strength','min':1,'unit':'MPa','method_revision':'fixture-test/1'}],'adapter':'manual_protocol'})
        plan=s.operate('compile_campaign',{'campaign_id':campaign['id']})['record']
        self.assertEqual(plan['payload']['status'],'ready')
        execution=s.record('execution',{'plan_id':plan['id'],'status':'completed','nature':'physical'})
        conditions={'temperature_K':296.15};rows=[]
        for index,definition in enumerate(definitions):
            group=train if index<3 else held
            specimen=s.record('specimen',{'name':'Metadata specimen','execution_id':execution['id'],'lot_id':group['id'],
                'method_revision':'fixture-test/1','conditions':conditions,
                'material_definition_id':definitions[0]['id'] if wrong_definition and index==3 else definition['id']})
            observation=s.operate('normalize_observation',{'specimen_id':specimen['id'],'property':'strength','value':index+1,'unit':'MPa','uncertainty':.1,
                'method_revision':'fixture-test/1','conditions':conditions,'nature':'physical','channel':'manual',
                'scope':{'lot_id':group['id'],'material_definition_id':definition['id']}})['record']
            rows.append({'definition_id':definition['id'],'group_id':group['id'],'observations':{'strength':observation['id']}})
        table=s.operate('transform_materials',{'schema_id':schema['id'],'definition_ids':[r['id'] for r in definitions]})['record']
        return {'feature_table_id':table['id'],'rows':rows,'targets':[{'property':'strength','unit':'MPa','method_revision':'fixture-test/1','conditions':conditions,'direction':'maximize','min':1}],
                'holdout_group_ids':[held['id']],'grouping_unit':'lot','fidelity':'physical'}

    def test_physical_metadata_must_bind_actual_grade_and_definition(self):
        valid=self.service.operate('build_material_dataset',self.physical_metadata_dataset())['result']
        self.assertEqual(valid['fidelity'],'physical');self.assertEqual(valid['nature'],'prediction')
        self.assertEqual(valid['qualification'],'NOT_QUALIFIED')
        with self.assertRaisesRegex(ValueError,'grade differs'):
            self.service.operate('build_material_dataset',self.physical_metadata_dataset(wrong_grade=True))
        with self.assertRaisesRegex(ValueError,'specimen must bind'):
            self.service.operate('build_material_dataset',self.physical_metadata_dataset(wrong_definition=True))
