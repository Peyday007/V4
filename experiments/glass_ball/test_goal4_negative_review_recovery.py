"""Real protected failed source review, exact replay and labeled tamper controls."""
import copy,json,os,unittest
from pathlib import Path
from reviewed_source_priority import fingerprint
from test_goal4_pending_review_assignment import captured,CAPTURE

def actual():
    r=captured();directory=os.environ.get('GOAL4_RUN21_RECEIPTS')
    if not directory:raise unittest.SkipTest('exact run 21 result and comment needed')
    d=Path(directory)
    return r,json.loads((d/'run21-comment.json').read_bytes()),json.loads((d/'run21-independent-summary.json').read_bytes())

class NegativeReviewRecovery(unittest.TestCase):
    def test_actual_zero_ready_preserves_all_failed_scopes_not_market_rejection(self):
        from goal4_reviewed_worklist import stage_negative_review_recovery,negative_revisit_context
        r,c,s=actual();x=stage_negative_review_recovery(r,c,s)
        self.assertEqual(x['counts']['reviewed_insufficient'],92)
        self.assertEqual(x['counts']['unique_candidates'],35)
        self.assertEqual(x['counts']['unique_source_snapshots'],79)
        self.assertEqual(x['counts']['ready_candidates'],0)
        self.assertEqual(x['counts']['commercial_rejections'],0)
        a=negative_revisit_context(r,x)
        self.assertEqual(a['counts']['unchanged_reviewed_source_questions'],92)
        self.assertEqual(a['counts']['new_or_changed_source_questions'],0)
        self.assertEqual(a['counts']['questions_retained_for_current_review'],92)
        self.assertFalse(a['automatic_skip_authorized'])
        self.assertFalse(x['rental_authorized'])
        self.assertTrue(all(row['reason'] and row['decision']=='INSUFFICIENT' for row in x['negative_sources']))
    def test_same_source_new_scope_or_changed_body_not_inherited(self):
        from goal4_reviewed_worklist import stage_negative_review_recovery,negative_revisit_context
        r,c,s=actual();x=stage_negative_review_recovery(r,c,s)
        for k,val in [('buyer','different buyer'),('transaction','different unit'),('question','different decisive question'),('text_sha256','a'*64)]:
            curr=copy.deepcopy(r);q=curr['batches'][0][0];old=q['text_sha256'];q[k]=val
            if k=='text_sha256':
                curr['quote_window_indexes'][val]=curr['quote_window_indexes'][old]
                if not any(z.get('text_sha256')==old for b in curr['batches'] for z in b):del curr['quote_window_indexes'][old]
                q['id']=fingerprint([q[k] for k in ('candidate','kind','phrase','decision_target','url','text_sha256')])
            a=negative_revisit_context(curr,x)
            self.assertEqual(a['counts']['unchanged_reviewed_source_questions'],91,k)
            self.assertEqual(a['counts']['new_or_changed_source_questions'],1,k)
            self.assertEqual(a['counts']['questions_retained_for_current_review'],92,k)
    def test_stale_or_tampered_negative_receipt_never_routes(self):
        from goal4_reviewed_worklist import stage_negative_review_recovery
        for kind in ('changed_request','wrong_comment','changed_body','wrong_context','fake_pass','accepted','edited_comment'):
            r,c,s=actual()
            if kind=='changed_request':r['batches'][0][0]['buyer']='other'
            if kind=='wrong_comment':c['id']+=1
            if kind=='changed_body':
                b=json.loads(c['body']);b['responses'][0]['decisions'][0]['reason']='different claimed reason';c['body']=json.dumps(b)
            if kind=='wrong_context':s['run_context']['GITHUB_RUN_ATTEMPT']='2'
            if kind=='fake_pass':s['gate_status']='PASS'
            if kind=='accepted':s['accepted']=[{}]
            if kind=='edited_comment':c['updated_at']='2026-12-26T05:12:00Z'
            with self.subTest(kind=kind),self.assertRaises(ValueError):stage_negative_review_recovery(r,c,s)
