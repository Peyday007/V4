"""Whole-review original bytes and rejection controls; controlled positives only."""
import base64, copy, hashlib, json, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import sys
import whole_plan_review as w
from acquisition_cohort import canonical
from test_whole_plan_response import ready,shape

def ref(id,raw):return dict(id=id,sha256=hashlib.sha256(raw).hexdigest())
def row(id,raw):return dict(ref(id,raw),data_base64=base64.b64encode(raw).decode())

def fixture():
    import whole_plan_originals as orig
    f,run,m,o,q=ready()
    task=canonical(orig.task_document(f[2],[f[1]],o))
    response=shape(q)
    support=b'CONTROLLED semantic evidence bytes, not observed facts.'
    for alt in response['alternatives']:
        for c in alt['semantic_challenges']:c['support']=[r for r in c['support'] if r['id']!='controlled-support']+[ref('new-support',support)]
    response['task_artifact']=ref('whole-task',task)
    response_raw=canonical(orig.response_document(response))
    response['response_artifact']=ref('whole-response',response_raw)
    claim=run(m,whole_ref=q['fingerprint']+':44',whole_response=response)['whole_review_claim']
    rec=dict(protocol=orig.RECOVERY_PROTOCOL,request_fingerprint=q['fingerprint'],
             claim_fingerprint=w.fingerprint(claim),
             receipts=[row('whole-task',task),row('whole-response',response_raw),row('new-support',support)])
    return f,run,m,o,q,response,claim,rec

class WholeOriginals(unittest.TestCase):
    def test_detached_task_response_and_reuse_all_prior_bytes(self):
        import whole_plan_originals as orig
        f,run,m,o,q,response,claim,rec=fixture()
        binding=orig.bind(f[2],[f[1]],o,claim,m,rec)
        self.assertEqual(binding['status'],'EXACT_WHOLE_ORIGINALS_MATCH_ONLY_PENDING_PROTECTED_LINEAGE')
        self.assertEqual(binding['matched_count'],47)
        self.assertEqual(binding['reused_prior_count'],44)
        self.assertEqual(binding['new_receipt_count'],3)
        self.assertTrue(binding['all_original_bytes_match'])
        self.assertFalse(binding['original_receipts_verified'])
        self.assertFalse(binding['independent_lineage_verified'])
        self.assertFalse(binding['whole_plan_review_verified'])
        self.assertFalse(binding['execution_authorized'])
        self.assertIsNone(binding['selected_plan'])
        self.assertNotIn('data_base64',json.dumps(binding))
        self.assertNotIn('CONTROLLED semantic evidence bytes',json.dumps(binding))
        self.assertNotIn('response_artifact',orig.response_document(response)['review_response'])
        self.assertIn('task_artifact',orig.response_document(response)['review_response'])
        self.assertEqual(response['response_artifact']['sha256'],hashlib.sha256(canonical(orig.response_document(response))).hexdigest())

    def test_runtime_opt_in_and_all_original_failures(self):
        import whole_plan_originals as orig
        f,run,m,o,q,response,claim,rec=fixture()
        args=dict(whole_ref=q['fingerprint']+':44',whole_response=response)
        out=run(m,whole_task=True,whole_originals=rec,**args)
        self.assertEqual(out['current_result'],o)
        self.assertEqual(out['whole_review_task'],orig.task_document(f[2],[f[1]],o))
        self.assertTrue(out['whole_review_original_binding']['all_original_bytes_match'])
        self.assertFalse(out['execution_authorized'])
        self.assertNotIn('data_base64',json.dumps(out))
        for label,change,expected in [
            ('missing',lambda x:x['receipts'].pop(),'HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES'),
            ('duplicate',lambda x:x['receipts'].append(x['receipts'][0]),'HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET'),
            ('unknown',lambda x:x['receipts'].append(row('unknown',b'unknown')),'HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET'),
            ('changed',lambda x:x['receipts'][0].update(data_base64=base64.b64encode(b'other').decode()),'HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES'),
            ('bad_base64',lambda x:x['receipts'][0].update(data_base64='*'),'HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET'),
            ('stale_request',lambda x:x.update(request_fingerprint='0'*64),'HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET'),
            ('stale_claim',lambda x:x.update(claim_fingerprint='0'*64),'HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET')]:
            with self.subTest(label=label):
                bad=copy.deepcopy(rec);change(bad)
                val=orig.bind(f[2],[f[1]],o,claim,m,bad)
                self.assertEqual(val['status'],expected)
                self.assertFalse(val['all_original_bytes_match'])
                self.assertFalse(val['execution_authorized'])
        omitted=copy.deepcopy(m);omitted['routes'][0]['receipts'].pop()
        val=orig.bind(f[2],[f[1]],o,claim,omitted,rec)
        self.assertFalse(val['all_original_bytes_match'])
        self.assertGreater(val['missing_count'],0)
        same=run(m,whole_reviewer_id=7,**args)['whole_review_claim']
        self.assertFalse(same['distinct_from_prior_reviewers'])
        updated=dict(rec,claim_fingerprint=w.fingerprint(same))
        out=run(m,whole_reviewer_id=7,whole_originals=updated,**args)
        self.assertEqual(out['whole_review_original_binding']['status'],'HOLD_DISTINCT_INDEPENDENT_WHOLE_REVIEWER_REQUIRED')
        self.assertFalse(out['execution_authorized'])

    def test_rehashed_unrelated_documents_and_aliases(self):
        import whole_plan_originals as orig
        f,run,m,o,q,response,claim,rec=fixture()
        valid_task=base64.b64decode(rec['receipts'][0]['data_base64'])
        valid_answer=base64.b64decode(rec['receipts'][1]['data_base64'])
        def check(task_raw,answer_factory):
            r=copy.deepcopy(response)
            r['task_artifact']=ref('whole-task',task_raw)
            raw=answer_factory(r)
            r['response_artifact']=ref('whole-response',raw)
            c=run(m,whole_ref=q['fingerprint']+':44',whole_response=r)['whole_review_claim']
            recovery=dict(rec,claim_fingerprint=w.fingerprint(c),
                receipts=[row('whole-task',task_raw),row('whole-response',raw),rec['receipts'][2]])
            v=orig.bind(f[2],[f[1]],o,c,m,recovery)
            self.assertEqual(v['status'],'HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES')
            self.assertFalse(v['all_original_bytes_match'])
            self.assertEqual(v['invalid_count'],1)
            self.assertTrue(any(x['status']=='ORIGINAL_DOCUMENT_CONTENT_MISMATCH' and x['exact_bytes_match'] for x in v['receipts']))
        def exact(r):return canonical(orig.response_document(r))
        check(canonical(dict(orig.task_document(f[2],[f[1]],o),proposals=[])),exact)
        check(b'{"protocol":"source_review"}',exact)
        check(b'{"protocol":"duplicate",'+valid_task[1:],exact)
        check(valid_task,lambda r:canonical(dict(orig.response_document(r),review_response={})))
        check(valid_task,lambda r:valid_answer.replace(b'"recommended_index":0',b'"recommended_index":false'))
        check(valid_task,lambda r:b'{"protocol":"duplicate",'+valid_answer[1:])
        for address in [response['task_artifact'],dict(id='another',sha256=response['task_artifact']['sha256']),
                        dict(id=response['task_artifact']['id'],sha256='0'*64)]:
            bad=copy.deepcopy(response);bad['alternatives'][0]['semantic_challenges'][0]['support']=[address]
            self.assertFalse(w.validate(q,bad)['valid_response'])
        # The same captured bytes can legitimately be referenced under
        # separate stable receipt addresses. This is not independent evidence.
        # Do not reject the entire alternative merely for a shared digest.
        alias=copy.deepcopy(response)
        challenges=alias['alternatives'][0]['semantic_challenges']
        self.assertGreaterEqual(len(challenges),2)
        challenges[1]['support'][-1]=dict(id='another-source-address',sha256=challenges[0]['support'][-1]['sha256'])
        self.assertTrue(w.validate(q,alias)['valid_response'])
        challenges[1]['support'][-1]=dict(id=challenges[0]['support'][-1]['id'],sha256='0'*64)
        self.assertFalse(w.validate(q,alias)['valid_response'])

if __name__=='__main__':unittest.main()
