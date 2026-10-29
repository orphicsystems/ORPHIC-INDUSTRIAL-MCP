"""Analytical and scientific-boundary checks for the research operations."""
import tempfile
import unittest
from pathlib import Path

from polyforge.ledger import Ledger
from polyforge.research import Research, gaussian_posterior


class PosteriorTests(unittest.TestCase):
    def test_known_identity_design_matches_conjugate_gaussian_update(self):
        mean, covariance = gaussian_posterior([[1,0],[0,1]], [2,4], [1,1], 1)
        self.assertAlmostEqual(float(mean[0]),1)
        self.assertAlmostEqual(float(mean[1]),2)
        for row,expected in zip(covariance.tolist(),[[.5,0],[0,.5]]):
            for value,target in zip(row,expected):self.assertAlmostEqual(value,target)

    def test_correlated_noise_changes_posterior(self):
        independent = gaussian_posterior([[1,0],[0,1]], [2,4], [1,1], 1)[0]
        correlated = gaussian_posterior([[1,0],[0,1]], [2,4], [[1,.8],[.8,1]], 1)[0]
        self.assertGreater(abs(float(independent[0]-correlated[0])), .1)

    def test_non_spd_or_asymmetric_covariance_rejected(self):
        for covariance in ([[1,2],[2,1]], [[1,1],[1,1]], [[1,.2],[.3,1]]):
            with self.subTest(covariance=covariance), self.assertRaises(ValueError):
                gaussian_posterior([[1,0],[0,1]], [2,4], covariance, 1)


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.temp.name)/'ledger.sqlite3')
        self.research = Research(self.ledger)
        self.lots=[self.ledger.append('lot',{'name':name}) for name in ('train','held','new')]
        self.campaign=self.ledger.append('campaign',{'name':'Research campaign'})
        self.rows=[]
        for x,y,split,lot in [(-1,1,'train',0),(0,3,'train',0),(1,5,'train',0),(-.5,2,'holdout',1),(.5,4,'holdout',1)]:
            observation=self.ledger.append('inspection',{'property':'mass','value':y,'unit':'g','method_revision':'method/1','nature':'synthetic','qualifier':'='})
            self.rows.append({'x':x,'y':y,'uncertainty':1,'split':split,'lot_id':self.lots[lot]['id'],'inspection_id':observation['id']})
        self.dataset=self.ledger.append('dataset_snapshot',{'name':'Analytical dataset','feature':'pressure','feature_unit':'MPa','property':'mass','unit':'g','method_revision':'method/1','nature':'synthetic','rows':self.rows,'domain':{'part_id':'part:fixture'},'inspection_ids':[r['inspection_id'] for r in self.rows]}, [r['inspection_id'] for r in self.rows])

    def tearDown(self):
        self.temp.cleanup()

    def fit(self, **overrides):
        data={'dataset_id':self.dataset['id'],'degree':1,'prior_precision':1}
        data.update(overrides)
        return self.research.operate('fit_bayesian_process_model',data)['record']

    def propose(self, model=None, **overrides):
        model=model or self.fit()
        data={'model_id':model['id'],'candidates':[{'value':-.5,'unit':'MPa','cost':1},{'value':.5,'unit':'MPa','cost':2}], 'target':{'min':2,'max':4},'budget':3,'max_count':2}
        data.update(overrides)
        return self.research.operate('propose_model_experiments',data)['record']

    def test_analytical_posterior_and_prior_are_retained(self):
        model=self.fit()['payload']
        self.assertAlmostEqual(model['coefficients'][0],2.25)
        self.assertAlmostEqual(model['coefficients'][1],1.224744871391589)
        self.assertAlmostEqual(model['posterior_covariance'][0][0],.25)
        self.assertAlmostEqual(model['posterior_covariance'][1][1],.25)
        self.assertEqual(model['basis']['degree'],1)
        self.assertEqual(model['training']['count'],3)
        self.assertEqual(model['holdout']['count'],2)
        self.assertEqual(model['training_nature'],'synthetic')
        self.assertEqual(model['qualification'],'NOT_QUALIFIED_SYNTHETIC_ONLY')

    def test_holdout_changes_cannot_change_fitted_coefficients(self):
        expected=self.fit()['payload']['coefficients']
        changed_rows=[]
        for row in self.rows:
            if row['split']=='holdout':
                original=self.ledger.get(row['inspection_id'])
                observation=self.ledger.append('inspection',dict(original['payload'],value=10000))
                changed_rows.append(dict(row,y=10000,inspection_id=observation['id']))
            else:changed_rows.append(row)
        changed=dict(self.dataset['payload'],rows=changed_rows)
        dataset=self.ledger.append('dataset_snapshot',changed,self.dataset['parents'])
        model=self.fit(dataset_id=dataset['id'])['payload']
        self.assertEqual(model['coefficients'],expected)
        self.assertGreater(model['holdout']['rmse'],9000)

    def test_full_covariance_is_recorded_and_effective(self):
        first=self.fit()['payload']
        matrix=[[1,.4,.4],[.4,1,.4],[.4,.4,1]]
        second=self.fit(noise_covariance=matrix)['payload']
        self.assertEqual(second['observation_noise']['covariance'],matrix)
        self.assertNotEqual(first['posterior_covariance'],second['posterior_covariance'])

    def test_noise_inputs_are_mutually_exclusive(self):
        with self.assertRaises(ValueError):self.fit(noise_std=1,noise_covariance=[[1,0,0],[0,1,0],[0,0,1]])

    def test_zero_uncertainty_requires_explicit_noise_assumption(self):
        data=dict(self.dataset['payload'],rows=[dict(r,uncertainty=0) for r in self.rows])
        dataset=self.ledger.append('dataset_snapshot',data,self.dataset['parents'])
        with self.assertRaisesRegex(ValueError,'positive'):
            self.fit(dataset_id=dataset['id'])
        self.assertEqual(self.fit(dataset_id=dataset['id'],noise_std=.1)['payload']['training']['count'],3)

    def test_invalid_numbers_and_degree_do_not_append_result(self):
        for fields in ({'degree':True},{'degree':6},{'prior_precision':0},{'noise_std':float('nan')},{'noise_std':True}):
            before=len(self.ledger.list())
            with self.subTest(fields=fields),self.assertRaises(ValueError):self.fit(**fields)
            self.assertEqual(len(self.ledger.list()),before)

    def test_whole_lot_leakage_rejected_even_if_malformed_snapshot_retained(self):
        rows=[dict(r,lot_id=self.lots[0]['id']) for r in self.rows]
        dataset=self.ledger.append('dataset_snapshot',dict(self.dataset['payload'],rows=rows),self.dataset['parents'])
        with self.assertRaisesRegex(ValueError,'lot'):
            self.fit(dataset_id=dataset['id'])

    def test_discrepancy_requires_complete_baseline_and_model_revision(self):
        with self.assertRaises(ValueError):self.fit(baseline_values=[1,2,3,4,5])
        baseline=self.ledger.append('simulation',{'name':'Declared model','nature':'simulation'})
        values=[{'inspection_id':row['inspection_id'],'value':1,'unit':'g'} for row in self.rows]
        model=self.fit(baseline_model_id=baseline['id'],baseline_revision='model/1',baseline_values=values)['payload']
        self.assertEqual(model['model_type'],'bayesian_polynomial_discrepancy')
        self.assertEqual(model['baseline']['model_id'],baseline['id'])
        self.assertEqual(model['holdout']['count'],2)
        with self.assertRaises(ValueError):self.fit(baseline_model_id=baseline['id'],baseline_revision='model/1',baseline_values=values[:-1])

    def test_model_proposals_respect_budget_and_domain(self):
        proposal=self.propose(candidates=[{'value':-.5,'unit':'MPa','cost':1},{'value':.5,'unit':'MPa','cost':2},{'value':2,'unit':'MPa','cost':1}],budget=1)['payload']
        self.assertEqual(len(proposal['selected']),1)
        self.assertLessEqual(proposal['total_cost'],1)
        self.assertFalse(proposal['candidates'][-1]['eligible'])
        self.assertIn('epistemic_std',proposal['selected'][0])
        self.assertIn('predictive_std',proposal['selected'][0])
        self.assertEqual(proposal['selected'][0]['unit'],'MPa')

    def test_research_exploration_is_explicit(self):
        p=self.propose(candidates=[{'value':2,'unit':'MPa','cost':1}],allow_exploration=True)['payload']
        self.assertEqual(p['status'],'proposed')
        self.assertFalse(p['selected'][0]['in_domain'])
        self.assertTrue(p['selected'][0]['research_extrapolation'])

    def test_zero_budget_and_no_eligible_candidates_distinct(self):
        self.assertEqual(self.propose(budget=0)['payload']['status'],'budget_exhausted')
        self.assertEqual(self.propose(candidates=[{'value':2,'unit':'MPa','cost':1}])['payload']['status'],'no_feasible_candidate')

    def test_duplicate_or_nonpositive_cost_candidates_rejected(self):
        for candidates in ([{'value':0,'unit':'MPa','cost':0}], [{'value':0,'unit':'MPa','cost':1},{'value':0,'unit':'MPa','cost':2}]):
            with self.assertRaises(ValueError):self.propose(candidates=candidates)

    def test_iteration_model_mismatch_has_precedence_over_toy_success_and_budget(self):
        model=self.fit()
        proposal=self.propose(model)
        observation=self.ledger.append('observation',{'nature':'synthetic','value':1})
        data={'campaign_id':self.campaign['id'],'model_id':model['id'],'proposal_id':proposal['id'],'observation_ids':[observation['id']],'budget_spent':10,'budget_limit':10,'stop_policy':{'rmse_max':0,'bias_max':0,'coverage_min':1}}
        iteration=self.research.record('research_iteration',data)
        self.assertEqual(iteration['payload']['status'],'model_mismatch')
        self.assertFalse(iteration['payload']['release_authorized'])

    def test_iteration_awaiting_and_ready_are_research_states(self):
        model=self.fit();proposal=self.propose(model)
        data={'campaign_id':self.campaign['id'],'model_id':model['id'],'proposal_id':proposal['id'],'observation_ids':[],'budget_spent':1,'budget_limit':10,'stop_policy':{'rmse_max':10,'bias_max':10,'coverage_min':0}}
        self.assertEqual(self.research.record('research_iteration',data)['payload']['status'],'awaiting_measurements')
        observation=self.ledger.append('observation',{'nature':'synthetic','property':'mass','method_revision':'method/1','unit':'g','value':3,'qualifier':'=','scope':{'part_id':'part:fixture'}})
        data['observation_ids']=[observation['id']]
        result=self.research.record('research_iteration',data)['payload']
        self.assertEqual(result['status'],'ready_for_confirmation')
        self.assertFalse(result['release_authorized'])

    def test_used_dataset_observations_are_not_counted_as_new(self):
        model=self.fit();proposal=self.propose(model)
        data={'campaign_id':self.campaign['id'],'model_id':model['id'],'proposal_id':proposal['id'],'observation_ids':[self.rows[0]['inspection_id']],'budget_spent':1,'budget_limit':10,'stop_policy':{'rmse_max':10,'bias_max':10,'coverage_min':0}}
        with self.assertRaisesRegex(ValueError,'new'):
            self.research.record('research_iteration',data)

    def test_hypothesis_records_presence_without_claiming_truth(self):
        source=self.ledger.append('source',{'title':'Reported source','nature':'reported','scope':{'application':'outdoor'}})
        contrary=self.ledger.append('claim',{'text':'Contrary claim','nature':'reported','scope':{'application':'outdoor'}})
        hypothesis=self.research.record('hypothesis',{'name':'Mechanism','statement':'A proposed explanation','scope':{'application':'outdoor'},'supporting_ids':[source['id']],'conflicting_ids':[contrary['id']]})
        result=self.research.operate('evaluate_hypothesis',{'hypothesis_id':hypothesis['id']})['result']
        self.assertEqual(result['status'],'mixed_evidence')
        self.assertFalse(result['truth_established'])
        self.assertEqual(result['assessment'],'unreviewed')

    def test_hypothesis_scope_gaps_remain_unresolved(self):
        source=self.ledger.append('source',{'title':'No application context','nature':'reported'})
        hypothesis=self.research.record('hypothesis',{'name':'Mechanism','statement':'A proposed explanation','scope':{'application':'outdoor'},'supporting_ids':[source['id']],'conflicting_ids':[]})
        result=self.research.operate('evaluate_hypothesis',{'hypothesis_id':hypothesis['id']})['result']
        self.assertEqual(result['applicability'],'unresolved')
        self.assertEqual(result['status'],'insufficient_information')

    def test_comparison_normalizes_units_but_separates_evidence_origins(self):
        a=self.ledger.append('observation',{'property':'strength','value':5,'unit':'MPa','method_revision':'tensile/1','conditions':{'temperature_c':23},'nature':'physical','qualifier':'=','uncertainty':.1})
        b=self.ledger.append('observation',{'property':'strength','value':6000,'unit':'kPa','method_revision':'tensile/1','conditions':{'temperature_c':23},'nature':'simulation','qualifier':'=','uncertainty':100})
        result=self.research.operate('compare_candidates',{'candidate_ids':[a['id'],b['id']],'property':'strength','unit':'MPa','direction':'maximize'})['result']
        self.assertEqual(result['status'],'mixed_origins')
        self.assertEqual(result['candidates'][1]['value'],6)
        self.assertEqual(len(result['groups']),2)

    def test_comparison_rejects_method_mismatch_and_censor_ranking(self):
        a=self.ledger.append('observation',{'property':'strength','value':5,'unit':'MPa','method_revision':'tensile/1','conditions':{},'nature':'physical','qualifier':'<','uncertainty':.1})
        b=self.ledger.append('observation',{'property':'strength','value':6,'unit':'MPa','method_revision':'tensile/2','conditions':{},'nature':'physical','qualifier':'=','uncertainty':.1})
        result=self.research.operate('compare_candidates',{'candidate_ids':[a['id'],b['id']],'property':'strength','unit':'MPa','direction':'maximize'})['result']
        self.assertEqual(result['status'],'context_mismatch')
        self.assertEqual(result['groups'],[])
