"""Protected-owner handoff tests: controlled review transport, no authentic positive."""
import copy
import os
import unittest
import sys
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

from plan_integration import fingerprint
from test_whole_plan_originals import fixture
from test_whole_plan_recovery import case, ACTUAL_AGGREGATE

class WholeLineageHandoff(unittest.TestCase):
    def test_complete_bytes_yield_exact_owner_request_not_authority(self):
        f,run,m,o,q,response,claim,rec=fixture()
        opts=dict(whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
        env=run(m,**opts)
        b=env['whole_review_original_binding']
        h=b['protected_lineage_request']
        self.assertEqual(h['status'],'PROTECTED_ORIGIN_CHALLENGE_INPUT_ONLY')
        self.assertEqual(h['request_fingerprint'],q['fingerprint'])
        self.assertEqual(h['claim_fingerprint'],fingerprint(claim))
        self.assertEqual(h['original_binding_fingerprint'],fingerprint({k:v for k,v in b.items() if k!='protected_lineage_request'}))
        self.assertEqual(h['ledger_sha256'],o['gb2_integration']['whole_plan_challenge_manifest']['ledger_sha256'])
        self.assertEqual(h['task_artifact'],response['task_artifact'])
        self.assertEqual(h['response_artifact'],response['response_artifact'])
        self.assertEqual(h['whole_reviewer'],claim['review_identity'])
        self.assertEqual(h['claimed_decision'],response['decision'])
        self.assertEqual(h['claimed_recommended_index'],response['recommended_index'])
        self.assertEqual([a['index'] for a in h['alternatives']],[a['index'] for a in q['alternatives']])
        self.assertEqual(h['no_action_analysis_sha256'],fingerprint(response['no_action_analysis']))
        self.assertEqual(h['no_action_comparison_sha256'],fingerprint(o['gb2_integration']['whole_plan_challenge_manifest']['no_action_alternative']))
        self.assertEqual(len(h['prior_reviews']),2)
        self.assertEqual({p['identity']['comment_id'] for p in h['prior_reviews']},{42,43})
        self.assertEqual(len(h['originals']),b['required_count'])
        self.assertEqual({(r['id'],r['sha256']) for r in h['originals']},{(r['id'],r['sha256']) for r in b['receipts']})
        self.assertTrue(all(r['roles'] and not r['receipt_authenticated'] for r in h['originals']))
        self.assertEqual(h['fingerprint'],fingerprint({k:v for k,v in h.items() if k!='fingerprint'}))
        for key in ('whole_plan_review_verified','independent_lineage_verified','evidence_verified','original_receipts_verified','execution_authorized'):
            self.assertFalse(h[key])
        self.assertIsNone(h['selected_plan'])
        self.assertEqual(h,run(m,**opts)['whole_review_original_binding']['protected_lineage_request'])

    def test_missing_changed_stale_and_same_reviewer_are_not_dispatchable(self):
        f,run,m,o,q,response,claim,rec=fixture()
        opts=dict(whole_ref=q['fingerprint']+':44',whole_response=response)
        for change in (lambda x:x['receipts'].pop(),
                       lambda x:x['receipts'][0].update(data_base64='YQ=='),
                       lambda x:x.update(claim_fingerprint='0'*64)):
            bad=copy.deepcopy(rec);change(bad)
            b=run(m,whole_originals=bad,**opts)['whole_review_original_binding']
            self.assertNotIn('protected_lineage_request',b)
            self.assertFalse(b['execution_authorized'])
        same=run(m,whole_reviewer_id=7,**opts)['whole_review_claim']
        held=run(m,whole_reviewer_id=7,whole_originals=dict(rec,claim_fingerprint=fingerprint(same)),**opts)
        self.assertNotIn('protected_lineage_request',held['whole_review_original_binding'])

    def test_current_handoff_recheck_reloads_protected_claim_and_rejects_stale(self):
        import whole_plan_originals as orig
        f,run,m,o,q,response,claim,rec=fixture()
        opts=dict(whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
        h=run(m,**opts)['whole_review_original_binding']['protected_lineage_request']
        seen=[]
        def auth(cid,*,issue_number):
            seen.append((cid,issue_number))
            return response,claim['review_identity']
        def recheck(digest,goal=f[2],current=o,recovery=rec):
            return orig.recheck_protected_lineage_input(digest,goal,[f[1]],current,q['fingerprint']+':44',m,recovery)
        with patch.dict(sys.modules,review_authority=SimpleNamespace(authenticated_response=auth)):
            matched=recheck(h['fingerprint'])
            self.assertTrue(matched['current_lineage_input_matches'])
            self.assertEqual(matched['protected_lineage_request'],h)
            self.assertFalse(matched['execution_authorized'])
            self.assertFalse(matched['independent_lineage_verified'])
            self.assertEqual(seen,[(44,2)])
            self.assertEqual(recheck('0'*64)['status'],'HOLD_PROTECTED_LINEAGE_INPUT_CHANGED')
            self.assertEqual(recheck(h['fingerprint'],goal=dict(f[2],target=999999))['status'],'HOLD_PROTECTED_LINEAGE_INPUT_NO_LONGER_READY')
            self.assertEqual(len(seen),2) # stale objective fails before protected read
            bad=copy.deepcopy(rec);bad['receipts'].pop()
            self.assertEqual(recheck(h['fingerprint'],recovery=bad)['status'],'HOLD_PROTECTED_LINEAGE_INPUT_NO_LONGER_READY')
        with patch.dict(sys.modules,review_authority=SimpleNamespace(authenticated_response=lambda *a,**k:(_ for _ in ()).throw(ValueError('edited or unavailable')))):
            self.assertFalse(recheck(h['fingerprint'])['current_lineage_input_matches'])

    def test_mixed_held_archive_keeps_every_unresolved_challenge(self):
        from test_whole_held_comparison import comparison, make_claim, ARCHIVE_SHA
        import hashlib
        archive=os.environ.get('GOAL2_WORK_ARCHIVE')
        raw=Path(archive).read_bytes() if archive else b'controlled nonreceipt\n'*40
        if archive:self.assertEqual(hashlib.sha256(raw).hexdigest(),ARCHIVE_SHA)
        f,run,m,work,wr,o,q,doc,contract=comparison(raw)
        response,claim,rec=make_claim(f,run,m,work,wr,o,q)
        env=run(m,alternatives=[work],work_recovery=wr,whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
        b=env['whole_review_original_binding'];h=b['protected_lineage_request']
        self.assertEqual(len(h['alternatives']),2)
        held=h['alternatives'][1]
        self.assertFalse(held['ready'])
        self.assertEqual(held['claimed_disposition'],'NEEDS_EVIDENCE')
        self.assertEqual(len(held['challenges']),len(q['alternatives'][1]['mandatory_semantic_challenges']))
        self.assertTrue(all(c['finding']=='UNRESOLVED' and not c['support'] for c in held['challenges']))
        self.assertFalse(h['execution_authorized'])
        self.assertFalse(h['whole_plan_review_verified'])

    def test_actual_aggregate_and_full_ledger_cannot_emit_origin_challenge(self):
        f,run,m,o,q,response,claim,rec=fixture()
        opts=dict(whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
        bad,manifest=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        out=bad(manifest,**opts)
        self.assertIsNone(out['whole_review_request'])
        self.assertNotIn('protected_lineage_request',out['whole_review_original_binding'])
        self.assertFalse(out['execution_authorized'])
        if os.environ.get('GOAL2_REAL_LEDGER'):
            out=run(m,Path(os.environ['GOAL2_REAL_LEDGER']),**opts)
            self.assertIsNone(out['whole_review_request'])
            self.assertNotIn('protected_lineage_request',out['whole_review_original_binding'])
            self.assertFalse(out['execution_authorized'])
    
if __name__=='__main__':unittest.main()
