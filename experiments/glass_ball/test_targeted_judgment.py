import copy
import unittest

import investigation as inv
from test_investigation import F, model, job, finding

class TargetedJudgment(unittest.TestCase):
    def test_patch_changes_one_input_without_rebuilding_rest(self):
        old = model()
        before = copy.deepcopy(old)
        patch = {'input_updates': [{'name': 'price', 'high': 8, 'finding_ids': ['fresh']}],
                 'set': {'decisive_gap':'new gap'}}
        revised = inv.apply_model_patch(old, patch)
        self.assertEqual(old, before)
        self.assertEqual(revised['inputs'][0]['low'], 4)
        self.assertEqual(revised['inputs'][0]['high'], 8)
        self.assertEqual(revised['inputs'][1:], old['inputs'][1:])
        self.assertEqual(revised['contribution'], old['contribution'])
        # Changing a number without matching evidence is still refused by arithmetic.
        self.assertIn('price', inv.compute(revised,F)['unknown'])

    def test_patch_does_not_silently_replace_model_or_unit(self):
        with self.assertRaises(ValueError):
            inv.apply_model_patch(model(), {'inputs': []})
        with self.assertRaises(ValueError):
            inv.apply_model_patch(model(), {'set': {'unit': 'different transaction'}})

    def test_coverage_expression_is_not_a_reason_to_rerun_valid_arithmetic(self):
        none='nothing of the kind is used up'
        covers={'labour':['hours * hired_wage * payroll_burden'], 'materials':none,
                'equipment':none,'disposal':none,'permit':'no permit is needed for clearing'}
        self.assertIsNone(inv.uncovered(job(covers=covers),None))
        self.assertIn('does not use',inv.uncovered(job(covers=dict(covers,labour=['unknown_hours * hired_wage'])),None))
        self.assertIn('does not use',inv.uncovered(job(covers=dict(covers,labour=['0'])),None))

    def test_new_evidence_updates_only_decisive_piece(self):
        seen=[]
        prior_model=model(next_searches=[{'kind':'web','phrase':'striping price update','to_learn':'price'}])
        prior_result=inv.compute(prior_model,F)
        prior={'version':inv.VERSION,'frame':{'business':'stripe a lot','customer':'owner','job':'one stall','reached_by':'referral','biggest_doubt':'price'},
               'findings':F,'model':prior_model,'result':prior_result,'verdict':'OPEN','reason':'price','finished_at':'t'}
        new=finding('new','Striping a lot costs $4 to $8 per stall for standard paint',4,8)
        class S:
            def search(self,q):return [{'kind':'web','url':'https://a.com/new','title':'new price','snippet':''}]
            def read(self,p,parse):return new['quote']
        def ask(step,ins,data,n):
            seen.append(step)
            if step=='pick':return {'pages':[{'id':'p1'}]}
            if step=='read':return {'findings':[new]}
            if step=='patch':
                self.assertEqual(data['previous_model']['contribution'],prior_model['contribution'])
                f=data['new_findings'][0]
                self.assertEqual(f['high'],8)
                return {'input_updates':[{'name':'price','high':8,'finding_ids':[f['id']]}],'set':{'next_searches':[]}}
            if step=='challenge':return {'errors':[],'fatal':False}
            self.fail('unneeded full model or frame: '+step)
        d=inv.investigate({'name':'striping'},[prior],ask,S(),str,max_rounds=1)
        self.assertEqual(seen,['pick','read','patch','challenge'])
        self.assertEqual(d['model']['inputs'][0]['high'],8)
        self.assertEqual(d['model']['inputs'][1:],prior_model['inputs'][1:])
        self.assertEqual(d['work_receipt']['full_model_calls'],0)
        self.assertEqual(d['work_receipt']['patch_calls'],1)

    def test_no_new_information_never_rebuilds_existing_model(self):
        m=model(next_searches=[{'kind':'web','phrase':'striping price update','to_learn':'price'}])
        r=inv.compute(m,F)
        prior={'version':inv.VERSION,'frame':{'business':'stripe a lot','customer':'owner','job':'one stall'},
               'findings':F,'model':m,'result':r,'verdict':'OPEN','reason':'price','finished_at':'t'}
        class S:
            def search(self,q):return []
        def ask(step,ins,data,n):
            if step=='challenge':return {'errors':[],'fatal':False}
            self.fail('no new evidence: '+step)
        d=inv.investigate({'name':'striping'},[prior],ask,S(),str,max_rounds=1)
        self.assertEqual(d['result'],r)
        self.assertEqual(d['work_receipt']['full_model_calls'],0)
        self.assertEqual(d['work_receipt']['patch_calls'],0)
        self.assertEqual(d['work_receipt']['unchanged_evidence_skips'],1)

    def test_exactly_identical_review_is_reused_not_repeated(self):
        m=model(next_searches=[{'kind':'web','phrase':'striping price update','to_learn':'price'}])
        r=inv.compute(m,F)
        frame={'business':'stripe a lot','customer':'owner','job':'one stall','reached_by':None,'biggest_doubt':None}
        c={'errors':[],'fatal':False}
        prior={'version':inv.VERSION,'frame':frame,'findings':F,'model':m,'result':r,'verdict':'OPEN',
               'reason':'price','finished_at':'t','challenge':c,'stressed':inv.stress(m,F,c,None),
               'challenge_fingerprint':inv.decision_fingerprint(m,F,frame,None)}
        class S:
            def search(self,q):return []
        def ask(*a):self.fail('identical evidence and decision should not call the model')
        d=inv.investigate({'name':'striping'},[prior],ask,S(),str,max_rounds=1)
        self.assertTrue(d['work_receipt']['challenge_reused'])
        self.assertEqual(d['work_receipt']['challenge_calls'],0)

    def test_incomplete_case_does_not_pay_for_full_challenge(self):
        m=model()
        m['inputs'][0].update(low=None,high=None,finding_ids=[])
        r=inv.compute(m,F)
        self.assertIsNone(r.get('middle'))
        self.assertIsNone(r['best'])
        # Price is explicitly unknown; no economic verdict can yet be challenged.
        prior={'version':inv.VERSION,'frame':{'business':'stripe a lot','customer':'owner','job':'one stall'},
               'findings':F,'model':m,'result':r,'verdict':'OPEN','reason':'no price','finished_at':'t'}
        class S:
            def search(self,q):return []
        def ask(step,*a):
            if step=='gap':return {'searches':[]}
            self.fail('incomplete case should not spend a full challenge: '+step)
        d=inv.investigate({'name':'striping'},[prior],ask,S(),str,max_rounds=1)
        self.assertEqual(d['verdict'],'PARKED')
        self.assertTrue(d['work_receipt']['challenge_deferred_until_decisive'])
