import unittest
import investigation as inv
from goal4_read_funnel_replay import match_cohort

class SourceRouting(unittest.TestCase):
    def test_small_pool_requires_no_anchor_or_focused_question(self):
        for count in range(5):
            pool=[{'url':str(i)} for i in range(count)]
            self.assertEqual(inv.deterministic_small_pool(pool,[],False),count in (1,2))
            self.assertFalse(inv.deterministic_small_pool(pool,[{'url':'anchor'}],False))
            self.assertFalse(inv.deterministic_small_pool(pool,[],True))

    def test_different_query_source_kinds_and_empty_results_not_collapsed(self):
        class Sources:
            def search(self,q):
                if q['kind']=='contracts':return []
                return [{'kind':'guide','url':'https://example.com/price','title':'one','snippet':''}]
            def read(self,page,parse):return 'no applicable evidence'
        calls=[]
        def ask(step,ins,data,n):
            calls.append(step)
            if step=='frame':return {'business':'test','searches':[{'kind':'web','phrase':'inspection rate','to_learn':'price'},{'kind':'contracts','phrase':'inspection award','to_learn':'actual award'}]}
            if step=='read':return {'findings':[]}
            return {}
        d=inv.investigate({'name':'example'},[],ask,Sources(),str,max_rounds=1)
        self.assertNotIn('pick',calls)
        q={r['kind']:r for r in d['rounds'][0]['source_queries']}
        self.assertEqual(q['web']['returned_kinds'],{'guide':1})
        self.assertEqual(q['contracts']['returned_hits'],0)
        self.assertEqual(q['contracts']['added_to_pool'],0)
        self.assertEqual(d['rounds'][0]['source_pipeline']['status'],'NO_RELEVANT_EVIDENCE')

    def test_cohort_matching_rejects_wrong_candidate_result(self):
        book={'dossiers':{'x':[{'verdict':'OPEN','reason':'r','result':None,'stressed':None,'findings':[],'rounds':[]}]}}
        row={'name':'x','verdict':'ABANDONED','reason':'r','result':None,'stressed':None,'findings':0,'rounds':0}
        with self.assertRaisesRegex(ValueError,'does not exactly match'):
            match_cohort(book,[row])

if __name__=='__main__':
    unittest.main()
