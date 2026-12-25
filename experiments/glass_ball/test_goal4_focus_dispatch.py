import unittest
from reviewed_source_priority import ReviewedSources
from goal4_focus_dispatch import FocusDispatch

class FocusDispatchTests(unittest.TestCase):
    def setUp(self):
        self.frame={'customer':'hotel operator','job':'one room'}
        self.question={'kind':'web','phrase':'hotel room services','decision_target':'dimension_unit_margin','to_learn':'What does a hotel operator pay?'}
        self.names=['unready','ready','wrong_scope','wrong_question','wrong_target']
        self.rows={n:{'name':n,'focus_question':dict(self.question),'frame':dict(self.frame)} for n in self.names}
        self.rows['wrong_scope']['focus_research_frame']={'customer':'guest','job':'one room'}
        self.rows['wrong_question']['focus_question']['to_learn']='What does a guest pay?'
        self.rows['wrong_target']['focus_question']['decision_target']='dimension_demand'
        self.reviewed=ReviewedSources.__new__(ReviewedSources); self.reviewed.rows=[]
        for n in self.names[1:]:
            q={'candidate':n,'buyer':'hotel operator','transaction':'one room','kind':'web','phrase':'hotel room services','decision_target':'dimension_unit_margin','question':self.question['to_learn']}
            self.reviewed.rows.append((q,{'url':'https://example.invalid'}, {'question_sha256':n}))
    def test_only_exact_ready_first_and_no_candidate_lost(self):
        d=FocusDispatch(self.names,self.rows,self.reviewed)
        self.assertEqual(d.order,['ready','unready','wrong_scope','wrong_question','wrong_target'])
        self.assertEqual(d.receipt([],[])['ready_count'],1)
        self.assertEqual(d.receipt([],[])['items'][0]['reviewed_question_ids'],['ready'])
    def test_no_review_keeps_order(self):
        d=FocusDispatch(self.names,self.rows,None)
        self.assertEqual(d.order,self.names)
        self.assertEqual(d.receipt([],[])['ready_count'],0)
    def test_cutoff_preserves_every_candidate(self):
        d=FocusDispatch(self.names,self.rows,self.reviewed)
        r=d.receipt(d.order[:2],[{'name':'ready','verdict':'OPEN','seconds':9},{'name':'unready','error':'timeout','seconds':8}],stop='TIME_RESERVE')
        self.assertEqual((r['dispatched_count'],r['completed_count'],r['error_count'],r['not_dispatched_count']),(2,1,1,3))
        self.assertEqual([x['status'] for x in r['items']],['COMPLETED','ERROR','NOT_DISPATCHED','NOT_DISPATCHED','NOT_DISPATCHED'])
        self.assertEqual(r['items'][2]['stop_reason'],'TIME_RESERVE')
    def test_running_is_not_completed(self):
        d=FocusDispatch(self.names,self.rows,self.reviewed)
        r=d.receipt(d.order[:1],[])
        self.assertEqual((r['running_count'],r['completed_count']),(1,0))
        self.assertEqual(r['items'][0]['status'],'RUNNING')
    def test_ambiguous_inputs_fail(self):
        with self.assertRaises(ValueError): FocusDispatch(self.names+['ready'],self.rows,self.reviewed)
        d=FocusDispatch(self.names,self.rows,self.reviewed)
        with self.assertRaises(ValueError): d.receipt(['unready'],[{'name':'ready','verdict':'OPEN'}])
        with self.assertRaises(ValueError): d.receipt(['ready','ready'],[])
        with self.assertRaises(ValueError): d.receipt(['ready'],[{'name':'ready','verdict':'OPEN'},{'name':'ready','verdict':'OPEN'}])
