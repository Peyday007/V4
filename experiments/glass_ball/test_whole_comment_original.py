"""Exact whole comment recovery: controlled authenticated transport, no real positive."""
import base64, copy, hashlib, json, os, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys
from plan_integration import fingerprint
import whole_plan_originals as orig
from test_whole_plan_originals import fixture, row

def current_comment():
    f,run,m,o,q,response,claim,rec=fixture()
    # Exact original UTF-8 bytes (non-canonical whitespace, unicode).
    raw=(' \r\n'+json.dumps(response,ensure_ascii=False,indent=1)+'\n').encode()
    claim['review_identity']['comment_body_sha256']=hashlib.sha256(raw).hexdigest()
    rec['claim_fingerprint']=fingerprint(claim)
    return f,run,m,o,q,response,claim,rec,raw

def address(claim):
    return 'github:Peyday007/V4:issue:2:comment:'+str(claim['review_identity']['comment_id'])

def append(claim,rec,raw):
    recovery=copy.deepcopy(rec)
    recovery['receipts'].append(row(address(claim),raw))
    return recovery

class WholeCommentOriginal(unittest.TestCase):
    def test_known_comment_digest_requires_exact_original_body(self):
        f,run,m,o,q,response,claim,rec,raw=current_comment()
        missing=orig.bind(f[2],[f[1]],o,claim,m,rec)
        self.assertFalse(missing['all_original_bytes_match'])
        self.assertEqual(missing['status'],'HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES')
        self.assertNotIn('protected_lineage_request',missing)
        recovered=orig.bind(f[2],[f[1]],o,claim,m,append(claim,rec,raw))
        self.assertTrue(recovered['all_original_bytes_match'])
        self.assertEqual(recovered['matched_count'],48)
        self.assertEqual(recovered['whole_comment_original_binding_status'],'EXACT_WHOLE_COMMENT_BODY_MATCH_ONLY')
        self.assertFalse(recovered['whole_plan_review_verified'])
        self.assertFalse(recovered['execution_authorized'])
        self.assertEqual(recovered['protected_lineage_request']['whole_review_comment_original'],
                         dict(id=address(claim),sha256=claim['review_identity']['comment_body_sha256']))
        self.assertNotIn('data_base64',json.dumps(recovered))
    def test_rehashed_wrong_semantics_and_duplicate_json_hold(self):
        f,run,m,o,q,response,claim,rec,raw=current_comment()
        good=json.dumps(response).encode()
        for attack in (json.dumps(dict(response,no_action_analysis='changed')).encode(),
                       b'{"decision":"REJECT",'+good[1:],
                       b'{"nested":NaN,'+good[1:]):
            with self.subTest(attack=attack[:40]):
                suspect=copy.deepcopy(claim);suspect['review_identity']['comment_body_sha256']=hashlib.sha256(attack).hexdigest()
                r=dict(rec,claim_fingerprint=fingerprint(suspect))
                result=orig.bind(f[2],[f[1]],o,suspect,m,append(suspect,r,attack))
                self.assertFalse(result['all_original_bytes_match'])
                self.assertEqual(result['invalid_count'],1)
                self.assertTrue(any(x['id']==address(suspect) and
                    x['status']=='ORIGINAL_DOCUMENT_CONTENT_MISMATCH' for x in result['receipts']))
                self.assertNotIn('protected_lineage_request',result)
    def test_digest_mismatch_legacy_and_recheck(self):
        f,run,m,o,q,response,claim,rec,raw=current_comment()
        changed=append(claim,rec,raw)
        changed['receipts'][-1]['data_base64']=base64.b64encode(raw+b' ').decode()
        bad=orig.bind(f[2],[f[1]],o,claim,m,changed)
        self.assertFalse(bad['all_original_bytes_match'])
        self.assertEqual(bad['invalid_count'],1)
        legacy=copy.deepcopy(claim);legacy['review_identity'].pop('comment_body_sha256')
        old=orig.bind(f[2],[f[1]],o,legacy,m,dict(rec,claim_fingerprint=fingerprint(legacy)))
        self.assertTrue(old['all_original_bytes_match'])
        self.assertEqual(old['whole_comment_original_binding_status'],'WHOLE_COMMENT_BODY_DIGEST_UNAVAILABLE')
        self.assertIsNone(old['protected_lineage_request']['whole_review_comment_original'])
        self.assertFalse(old['independent_lineage_verified'])
        recovered=append(claim,rec,raw)
        b=orig.bind(f[2],[f[1]],o,claim,m,recovered)
        h=b['protected_lineage_request'];calls=[]
        def auth(cid,*,issue_number):
            calls.append((cid,issue_number));return response,claim['review_identity']
        with patch.dict(sys.modules,review_authority=SimpleNamespace(authenticated_response=auth)):
            p=orig.recheck_protected_lineage_input(h['fingerprint'],f[2],[f[1]],o,q['fingerprint']+':44',m,recovered)
            self.assertTrue(p['current_lineage_input_matches'])
            self.assertEqual(calls,[(44,2)])
            p=orig.recheck_protected_lineage_input(h['fingerprint'],f[2],[f[1]],o,q['fingerprint']+':44',m,rec)
            self.assertFalse(p['current_lineage_input_matches'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact actual GB2 ledger required')
    def test_actual_unqualified_ledger_never_reaches_original_review(self):
        f,run,m,o,q,response,claim,rec,raw=current_comment()
        out=run(m,Path(os.environ['GOAL2_REAL_LEDGER']),whole_ref=q['fingerprint']+':44',
                whole_response=response,whole_originals=append(claim,rec,raw))
        self.assertIsNone(out['whole_review_request'])
        self.assertNotIn('protected_lineage_request',out['whole_review_original_binding'])
        self.assertFalse(out['execution_authorized'])

if __name__=='__main__':unittest.main()
