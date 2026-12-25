"""Controlled tests; captured paired replay is separate."""
import copy
import unittest
import investigation as inv
from test_investigation import job, G, STAND

class RetryArithmeticContext(unittest.TestCase):
    def test_stale_result_not_replayed_as_current(self):
        base=job()
        old=inv.compute(base,G,standing=STAND)
        unknown=copy.deepcopy(base)
        r=next(r for r in unknown['inputs'] if r['role']=='revenue')
        r.update(low=None,high=None,finding_ids=[])
        before=copy.deepcopy((unknown,G,old))
        ctx=inv.patch_arithmetic_context(unknown,G,standing=STAND)
        self.assertEqual(ctx['authority'],'CURRENT_PATCH_BASE_ARITHMETIC_ONLY_NOT_VALIDATION')
        self.assertIsNone(ctx['result']['best'])
        self.assertIn(r['name'],ctx['result']['unknown'])
        self.assertNotEqual(ctx['result'],old)
        self.assertEqual((unknown,G,old),before)
    def test_invalid_formula_no_historical_green(self):
        base=job()
        base['direct_costs']='no_such_cost + hours'
        ctx=inv.patch_arithmetic_context(base,G,standing=STAND)
        self.assertIsNone(ctx['result'])
        self.assertIn('no_such_cost',ctx['arithmetic_error'])
    def test_valid_arithmetic_not_coverage_or_commercial_authority(self):
        base=job()
        base.pop('covers',None)
        ctx=inv.patch_arithmetic_context(base,G,standing=STAND)
        self.assertEqual(ctx['result'],inv.compute(base,G,standing=STAND))
        self.assertIsNone(ctx['arithmetic_error'])
        self.assertNotIn('qualified',ctx)
    def test_actual_build_retries_with_live_base_arithmetic_not_old_result(self):
        old=job()
        prior_result=inv.compute(old,G,standing=STAND)
        prior={'version':inv.VERSION,'findings':G,'model':old,
               'frame':{'business':'b','customer':'homeowners','job':'one lot'},
               'result':prior_result,'verdict':'OPEN','reason':'r',
               'finished_at':'t','rounds':[]}
        seen=[]
        covers=dict({p:'none is needed because the crew brings its own' for p in inv.PARTS},
                    labour=['hours','hired_wage'])
        def ask(step,instruction,data,n):
            if step=='patch':
                seen.append(copy.deepcopy(data))
                if len(seen)==1:
                    self.assertEqual(data['previous_result'],prior_result)
                    return {'input_updates':[{'name':'price','low':800,'high':1600,'finding_ids':['g1']}],
                            'cover_updates':covers}
                if len(seen)==2:
                    self.assertEqual(data['previous_model']['inputs'][0]['low'],800)
                    self.assertIsNone(data['previous_result']['best'])
                    self.assertIn('price',data['previous_result']['unknown'])
                    self.assertEqual(data['current_patch_arithmetic']['authority'],
                                     'CURRENT_PATCH_BASE_ARITHMETIC_ONLY_NOT_VALIDATION')
                    return {'input_updates':[{'name':'price','low':900,'high':1500,'finding_ids':['g1']}]}
                return {}
            return {'errors':[],'fatal':False} if step=='challenge' else {'searches':[],'pages':[],'findings':[]}
        class S:
            def search(self,q):return []
            def read(self,p,parse):return ''
        inv.investigate({'name':'x'},[prior],ask,S(),str,standing=STAND)
        self.assertGreaterEqual(len(seen),2)
        self.assertNotEqual(seen[1]['previous_result'],prior_result)

if __name__=='__main__':unittest.main()
