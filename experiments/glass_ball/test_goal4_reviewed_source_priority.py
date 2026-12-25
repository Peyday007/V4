import copy
import unittest
from reviewed_source_priority import ReviewedSources, fingerprint, digest, prioritize, KEYS
from market_sources import Sources

class ReviewRoutingTest(unittest.TestCase):
    def setUp(self):
        self.frame={'customer':'Property managers', 'job':'One 600\u202fsq ft unit'}
        self.query={'kind':'web','phrase':'property turnover cleanout supplier terms','decision_target':'supplier_access'}
        self.pages=[dict(kind='web',url='https://example.test/'+str(i),text=f'Controlled synthetic body {i}') for i in range(4)]
        for p in self.pages: p['text_sha256']=digest(p['text'])
        self.items=[dict(candidate='candidate',**self.query,url=p['url'],text_sha256=p['text_sha256'],
                         source_kind=p['kind'],buyer='Property managers',transaction='One 600 sq ft unit') for p in self.pages[:2]]
        for q in self.items: q['id']=fingerprint([q[k] for k in KEYS])
        self.bundle=dict(protocol='gb2_cpu_preflight_v1',ledger_fingerprint='a'*64,pages=self.pages,
                         candidates=[dict(name='candidate',frame=self.frame,queries=[self.query])],
                         candidate_pages={'candidate':[p['url'] for p in self.pages]},
                         question_screen_receipts=[dict(q,own_question=True) for q in self.items])
        self.req=dict(protocol='gb2_codex_review_request_v1',context={'run':'test'},ledger_fingerprint='a'*64,batches=[self.items])
        self.summary=dict(protocol='gb2_protected_codex_preflight_v2',authority='PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION',
                          gate_status='PASS',run_context=self.req['context'],ledger_fingerprint='a'*64,
                          accepted=[dict(candidate=q['candidate'],question_sha256=q['id'],source_sha256=q['text_sha256'],
                                         quote_sha256='b'*64,decision='ANSWERS_QUESTION') for q in self.items])
        self.rebind()

    def rebind(self):
        self.req['bundle_fingerprint']=self.summary['bundle_fingerprint']=fingerprint(self.bundle)
    def route(self):
        return ReviewedSources(self.bundle,self.req,self.summary)
    def test_scoped_priority_and_exact_snapshot(self):
        rows=self.route().matching('candidate',[self.query],self.frame)
        self.assertEqual(len(rows),2)
        rank=[self.pages[2],self.pages[3],self.pages[0]]
        ordered=prioritize(rank,rows)
        self.assertEqual([p['url'] for p in ordered],[p['url'] for p in [*self.pages[:2],*self.pages[2:]]])
        src=Sources(index=object(),fetch=lambda *a,**k:self.fail('external read'))
        self.assertEqual(src.read(ordered[0],None),self.pages[0]['text'])
        self.assertEqual(ordered[0]['_review_routing']['source_sha256'],digest(ordered[0]['text']))
    def test_mismatch_does_not_route(self):
        rs=self.route()
        for candidate,query,frame in [('other',self.query,self.frame),
           ('candidate',dict(self.query,decision_target='demand'),self.frame),
           ('candidate',dict(self.query,phrase='other question'),self.frame),
           ('candidate',self.query,dict(self.frame,customer='Homeowners')),
           ('candidate',self.query,dict(self.frame,job='Other unit'))]:
            self.assertEqual(rs.matching(candidate,[query],frame),[])
    def test_invalid_bundle_and_body(self):
        self.bundle['pages'][0]['text']='tampered'
        with self.assertRaises(ValueError): self.route()
        self.rebind()
        with self.assertRaises(ValueError): self.route()
    def test_wrong_question_and_missing_candidate_membership(self):
        self.bundle['question_screen_receipts'][0]['own_question']=False; self.rebind()
        with self.assertRaises(ValueError): self.route()
        self.bundle['question_screen_receipts'][0]['own_question']=True
        self.bundle['candidate_pages']['candidate'].remove(self.pages[0]['url']); self.rebind()
        with self.assertRaises(ValueError): self.route()
    def test_untrusted_summary_not_routed(self):
        self.summary['accepted'][0]['decision']='INSUFFICIENT'
        with self.assertRaises(ValueError): self.route()
        self.summary['accepted'][0]['decision']='CONTRADICTS_ASSUMPTION'
        self.assertEqual(len(self.route().matching('candidate',[self.query],self.frame)),2)
        self.summary['gate_status']='FAIL'
        with self.assertRaises(ValueError): self.route()
    def test_keep_unreviewed_and_bound_initial(self):
        rows=self.pages[:3]; rank=self.pages[3:]
        order=prioritize(rank,rows)
        self.assertEqual(order,[*rows[:2],rank[0],rows[2]])
        self.assertEqual(prioritize(rank,[]),rank)
        self.assertEqual(prioritize([],rows),rows)

if __name__=='__main__': unittest.main()

