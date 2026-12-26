"""One exact scope removal is not evidence that the unresolved gate is now answerable."""
import copy
import unittest
import runtime
import unit_economics

class PrunedUnknown(unittest.TestCase):
    def setUp(self):
        self.n='example_service'
        self.a='service_unit_economics'
        self.s={'claims':{
            'cost':{'url':'https://example.com/cost','quote':'Operator cost $8 per service.'},
            'excluded':{'url':'https://example.com/other','quote':'Unrelated annual membership $200.'},
            'demand':{'url':'https://example.com/demand','quote':'Ten paid transactions.'}},
            'unit_economics':{},'candidate_reviews':{}}
        self.old_map={'status':'FACETS_PRESENT_NOT_COMMERCIALLY_VALIDATED','missing_facets':[],'facets':{
            self.a:{'claim_ids':['cost','excluded']},'market_demand':{'claim_ids':['demand']}},
            'excluded_evidence_ids':[]}
        p=runtime.candidate_packet(self.s,self.n,self.old_map)
        e=runtime.economics_evidence(self.s,self.n,self.old_map)
        model={'operator':'Independent operator paid by buyer','unit':'One service',
            'inputs':[{'name':'buyer_price','role':'revenue','value':None,'evidence_id':None,'meaning':'buyer fee'},
                      {'name':'direct_cost','role':'cost','value':8,'evidence_id':'cost','meaning':'cost per unit'}],
            'contribution':'buyer_price - direct_cost','decisive_unknown':'buyer_price',
            'question':'What is the buyer price per service?',
            'search_terms':['buyer price','service cost'],'why_decisive':'missing revenue','strongest_objection':'no buyer price'}
        self.s['unit_economics'][self.n]={'fingerprint':unit_economics.fingerprint(e),'model':model,'result':unit_economics.assess(model,e),'error':None}
        self.s['candidate_reviews'][self.n]={'fingerprint':p['fingerprint'],'review_protocol':runtime.CANDIDATE_REVIEW_PROTOCOL,
            'ready_to_compare':False,'review':{'decision':'NEEDS_EVIDENCE','critical_unknowns':['Missing actual buyer price'],
            'facets':{self.a:{'supported':False,'evidence_ids':[],'reason':'Missing actual buyer price'},
                      'market_demand':{'supported':True,'evidence_ids':['demand'],'reason':'Ten paid transactions'}}}}
        self.m=copy.deepcopy(self.old_map)
        self.m['facets'][self.a]['claim_ids']=['cost']
        self.m['excluded_evidence_ids']=['excluded']
    def test_only_removed_quote_reopens_evidence_not_review(self):
        before=copy.deepcopy(self.s)
        g=runtime.pruned_unresolved_anchor(self.s,self.n,self.m)
        self.assertEqual(g['excluded_claim_id'],'excluded')
        self.assertEqual(g['unknown_inputs'],['buyer_price'])
        self.assertNotIn('verdict',g)
        self.assertEqual(runtime.candidate_lifecycle(self.s,self.n,self.m)['stage'],'TARGETED_EVIDENCE_CORRECTION')
        self.assertEqual(runtime.decisive_question(self.s,self.n,self.m),g['question'])
        self.assertEqual(self.s,before)
    def test_new_evidence_and_changed_review_or_record_reopen_normal_path(self):
        self.s['claims']['new']={'url':'https://example.com/price','quote':'Buyer price $25 per service.'}
        n=copy.deepcopy(self.m);n['facets'][self.a]['claim_ids'].append('new')
        self.assertIsNone(runtime.pruned_unresolved_anchor(self.s,self.n,n))
        self.assertEqual(runtime.candidate_lifecycle(self.s,self.n,n)['stage'],'COMMERCIAL_REVIEW_DUE')
        # Two simultaneous removals cannot prove identical prior packet.
        n=copy.deepcopy(self.m);n['facets']['market_demand']['claim_ids']=[];n['excluded_evidence_ids'].append('demand')
        self.assertIsNone(runtime.pruned_unresolved_anchor(self.s,self.n,n))
        # The removed quote may not be used to prove a known input.
        self.s['unit_economics'][self.n]['model']['inputs'][1].update(value=200,evidence_id='excluded')
        self.assertIsNone(runtime.pruned_unresolved_anchor(self.s,self.n,self.m))
    def test_previous_review_must_bind_and_have_exact_missing_anchor(self):
        r=self.s['candidate_reviews'][self.n]
        old=r['fingerprint'];r['fingerprint']='0'*64
        self.assertIsNone(runtime.pruned_unresolved_anchor(self.s,self.n,self.m))
        r['fingerprint']=old;r['review']['facets'][self.a]['supported']=True
        self.assertIsNone(runtime.pruned_unresolved_anchor(self.s,self.n,self.m))

if __name__=='__main__':unittest.main()
