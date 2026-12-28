"""Controlled protected review transport against exact G1 and G2 boundaries.

No authenticated account, genuine qualifying candidate, network or effects.
The G1-owned adapter extension is rehearsed separately from the G2 release.
"""
import copy
import unittest

from test_whole_plan_originals import fixture as whole_fixture
import whole_plan_originals as originals

class ProtectedCommentOriginalLineage(unittest.TestCase):
    def test_prior_review_original_requirements_explicit_even_legacy_adapter(self):
        f,run,m,o,q,r,claim,rec=whole_fixture()
        h=originals.bind(f[2],[f[1]],o,claim,m,rec)['protected_lineage_request']
        self.assertEqual(len(h['prior_reviews']),2)
        for v in h['prior_reviews']:
            self.assertIsNone(v['comment_body_sha256'])
            self.assertEqual(v['comment_body_binding_status'],'ORIGINAL_COMMENT_BODY_DIGEST_UNAVAILABLE')
        self.assertIn('exact_authenticated_comment_body_utf8_sha256_and_response_semantics',
                      h['required_protected_checks']['prior_review_origin'])
        self.assertFalse(h['independent_lineage_verified'])
        self.assertFalse(h['execution_authorized'])

    def test_lineage_carries_digest_not_a_new_authority_or_body(self):
        f,run,m,o,q,r,claim,rec=whole_fixture()
        current=copy.deepcopy(o)
        for record in current['gb2_integration']['candidate_review_receipts']:
            record['g1_review_receipt']['review_identity']['comment_body_sha256']='a'*64
        for record in current['gb2_integration']['plan_review_receipts']:
            record['review_identity']['comment_body_sha256']='b'*64
        # Inspect the exact handoff builder only. A modified current result
        # cannot pass the real outer current-input binding on the old request.
        bound=originals.bind(f[2],[f[1]],o,claim,m,rec)
        h=originals._protected_lineage_request(current,q,claim,
            {k:v for k,v in bound.items() if k!='protected_lineage_request'})
        self.assertEqual([x['comment_body_sha256'] for x in h['prior_reviews']],['a'*64,'b'*64])
        self.assertTrue(all(x['comment_body_binding_status']=='AUTHENTICATED_COMMENT_BODY_DIGEST_RECORDED_ONLY'
                            for x in h['prior_reviews']))
        self.assertFalse(h['original_receipts_verified'])
        self.assertFalse(h['execution_authorized'])
        self.assertFalse(originals.bind(f[2],[f[1]],current,claim,m,rec)['all_original_bytes_match'])
        current['gb2_integration']['plan_review_receipts'][0]['review_identity']['comment_body_sha256']='not-a-digest'
        h=originals._protected_lineage_request(current,q,claim,
            {k:v for k,v in bound.items() if k!='protected_lineage_request'})
        self.assertIsNone(h['prior_reviews'][1]['comment_body_sha256'])
        self.assertEqual(h['prior_reviews'][1]['comment_body_binding_status'],'ORIGINAL_COMMENT_BODY_DIGEST_UNAVAILABLE')



if __name__=='__main__':unittest.main()
