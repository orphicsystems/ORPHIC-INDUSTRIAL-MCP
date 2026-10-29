"""Independent regressions for known evidence history and contradictory labels."""
from copy import deepcopy
import unittest

import test_external_services as fixtures
from polyforge.development_gate import DevelopmentGate
from polyforge.discovery_demo import seed_discovery


class DevelopmentGateReviewTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.ExternalServiceTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.s=self.fixture.s
        self.external=self.fixture.external
        self.gate=DevelopmentGate(self.s)
        self.ids=seed_discovery(self.s)
        spec=self.s.ledger.get(self.ids['spec_id'])['payload']
        table=self.s.operate('transform_materials',{'schema_id':self.ids['feature_schema_id'],
            'definition_ids':self.ids['training_definition_ids']})['record']
        data={key:deepcopy(spec[key]) for key in ('targets','rows','holdout_group_ids','grouping_unit','fidelity')}
        data['feature_table_id']=table['id']
        dataset=self.s.operate('build_material_dataset',data)['record']
        self.model=self.s.operate('fit_material_model',{'dataset_id':dataset['id'],'hyperparameters':spec['hyperparameters']})['record']
        self.target=self.model['payload']['models']['tensile_strength']['target']

    def assessment(self, contradictory=False):
        f=self.fixture
        method={'id':'strength','property':'tensile_strength','method_revision':self.target['method_revision'],
            'unit':self.target['unit'],'quantity_kind':'generic','conditions':deepcopy(self.target['conditions']),
            'scope':deepcopy(f.scope),'min':25.}
        f.request=f.request_record(methods=[method],sample_ids=['A','B'],quantity_kg=2,accreditation_required=False)
        rows=[f.row(method_revision=method['method_revision'],conditions=method['conditions'],value=60.)]
        rows.append(f.row(id='result-B',sample_id='B',method_revision=method['method_revision'],
                          conditions=method['conditions'],value=0. if contradictory else 60.))
        report=f.intake(f.report_source(rows=rows))['record']
        review=f.review(report)
        assessed=self.external.operate('assess_external_service_report',{'report_id':report['id'],
            'manual_review_id':review['id'],'as_of':'2026-10-29'})['record']
        machine=self.s.record('machine',{'name':'Review fixture press','manufacturer':'Fixture','model':'Fixture',
            'controller_revision':'fixture/1','processes':['injection_moulding'],'nature':'synthetic','interfaces':[]})
        profile=self.gate.record('machine_capability_profile',{'name':'Review fixture envelope','machine_id':machine['id'],
            'controller_revision':'fixture/1','process':'injection_moulding','source_ids':[f.source['id']],
            'limits':{'clamp_force':{'min':0,'max':500,'unit':'kN'},'shot_volume':{'min':0,'max':100,'unit':'cm3'},
                      'melt_temperature':{'min':300,'max':600,'unit':'K'}}})
        policy=self.gate.record('procurement_gate_policy',{'name':'Review fixture policy','definition_id':f.definition['id'],
            'process':'injection_moulding','machine_profile_id':profile['id'],'model_id':self.model['id'],
            'verification_batch_id':f.batch['id'],'quantity_kg':10.,'currency':'CAD','max_cost_amount':300.,
            'max_lead_days':30,'min_target_probability':.5,'min_validation_groups':1,'min_coverage_lower_bound':.1,
            'max_validation_rmse':{key:{'value':100,'unit':item['target']['unit']} for key,item in self.model['payload']['models'].items()},
            'required_lab_properties':['tensile_strength'],'source_ids':[f.source['id']]})
        candidate=self.s.operate('transform_materials',{'schema_id':self.ids['feature_schema_id'],
            'definition_ids':[f.definition['id']]})['record']
        result=self.gate.operate('assess_procurement_gate',{'policy_id':policy['id'],'feature_table_id':candidate['id'],
            'external_assessment_id':assessed['id'],'as_of':'2026-10-29T12:00:00+00:00'})['result']
        return assessed,result

    def test_matching_reviewed_external_point_satisfies_only_the_minimal_lab_check(self):
        # Other gate evidence deliberately remains incomplete/synthetic. This
        # control isolates the laboratory sub-check, not overall procurement.
        assessed,result=self.assessment()
        self.assertTrue(any(row['eligible_research_label'] for row in assessed['payload']['measurements']))
        check=next(item for item in result['checks'] if item['code']=='minimal_external_verification')
        self.assertTrue(check['passed'])
        self.assertFalse(result['ready_for_toll_review'])

    def test_known_failed_same_batch_replicate_cannot_be_silently_ignored(self):
        assessed,result=self.assessment(contradictory=True)
        statuses={row['numeric_status'] for row in assessed['payload']['measurements']}
        self.assertTrue({'pass','fail'}<=statuses)
        check=next(item for item in result['checks'] if item['code']=='minimal_external_verification')
        self.assertFalse(check['passed'],'A known same-method failed replicate must block the required property')

    def test_previously_evaluated_confirmation_group_cannot_be_refrozen_as_untouched(self):
        definition=self.ids['candidate_definition_ids'][0]
        table=self.s.operate('transform_materials',{'schema_id':self.ids['feature_schema_id'],
            'definition_ids':[definition]})['record']
        group=self.s.record('lot',{'name':'Fresh declared confirmation cohort','grade_id':self.ids['grade_id'],'nature':'synthetic'})
        request={'name':'First prospective cohort','model_id':self.model['id'],'feature_table_id':table['id'],
            'cases':[{'definition_id':definition,'group_id':group['id']}],'source_ids':[self.ids['source_id']]}
        plan=self.gate.record('model_confirmation_plan',request)
        labels={}
        for key,item in self.model['payload']['models'].items():
            target=item['target']
            labels[key]=self.s.operate('normalize_observation',{'property':key,'value':30. if key=='tensile_strength' else 3.,
                'unit':target['unit'],'uncertainty':1.,'method_revision':target['method_revision'],
                'conditions':target['conditions'],'nature':'synthetic','channel':'synthetic_generator',
                'source_id':self.ids['source_id'],'scope':{'material_definition_id':definition,'group_id':group['id']}})['record']['id']
        validation=self.gate.operate('validate_development_model',{'plan_id':plan['id'],
            'rows':[{'definition_id':definition,'group_id':group['id'],'observations':labels}]})['result']
        self.assertEqual(validation['status'],'evaluated')
        self.assertTrue(all(item['known_group_count']==1 for item in validation['properties'].values()))
        with self.assertRaisesRegex(ValueError,'inspect|evaluat|confirmation'):
            self.gate.record('model_confirmation_plan',dict(request,name='Reused already inspected cohort'))


if __name__=='__main__':unittest.main()
