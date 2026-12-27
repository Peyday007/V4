"""Controlled mixed ready/held comparison. Historical archive is illustrative, not a settlement."""
import base64, copy, hashlib, json, os, unittest
from pathlib import Path
from test_whole_plan_response import ready,shape
from test_work_event_receipts import scoped_case,get,rows_for
from test_work_event_byte_recovery import manifest
from test_whole_plan_originals import ref,row
from acquisition_cohort import canonical
import whole_plan_review as review
import whole_plan_originals as originals
from plan_integration import fingerprint

ARCHIVE_SHA='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'

def comparison(raw, *, missing_fee=False, omit_bytes=False):
    f,run,m,_,_=ready()
    s,p,g,*_=f
    _,_,work,_=scoped_case()
    work['gb2_binding']['packet_fingerprint']=p['gb2_binding']['packet_fingerprint']
    work['gb2_binding']['transaction_unit']=p['gb2_binding']['transaction_unit']
    work['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt'][0]['scope']['transaction_unit']=p['gb2_binding']['transaction_unit']
    contract=get(s,work,g)
    c=rows_for(contract,digest=hashlib.sha256(raw).hexdigest())
    lines=[i for i,l in enumerate(raw.split(b'\n'),1) if l.strip()]
    assert len(lines)>=len(c['rows'])
    for r,i in zip(c['rows'],lines):r['line_locator']=f'lines:{i}-{i}'
    if missing_fee:c['rows']=[r for r in c['rows'] if r['requirement_id']!='event:7:PROCESSOR_FEE']
    work['gb2_binding']['work_event_receipt_claims']=c
    doc=row('controlled-document',raw); wr=manifest(c,[] if omit_bytes else [doc])
    o=run(m,alternatives=[work],work_recovery=wr)
    q=review.request(g,[p,work],o)
    assert q is not None
    return f,run,m,work,wr,o,q,doc,contract

def make_claim(f,run,m,work,wr,o,q):
    goal=f[2];p=f[1]
    response=shape(q)
    support=b'CONTROLLED semantic support; not an authentic original'
    for a in response['alternatives']:
        for c in a['semantic_challenges']:
            if a['index']==1:c.update(finding='UNRESOLVED',support=[],counterevidence=[])
            else:c['support']=[r for r in c['support'] if r['id']!='controlled-support']+[ref('new-support',support)]
    task=canonical(originals.task_document(goal,[p,work],o))
    response['task_artifact']=ref('whole-task',task)
    answer=canonical(originals.response_document(response))
    response['response_artifact']=ref('whole-response',answer)
    claim=run(m,alternatives=[work],work_recovery=wr,whole_ref=q['fingerprint']+':44',whole_response=response)['whole_review_claim']
    rec=dict(protocol=originals.RECOVERY_PROTOCOL,request_fingerprint=q['fingerprint'],claim_fingerprint=fingerprint(claim),
             receipts=[row('whole-task',task),row('whole-response',answer),row('new-support',support)])
    return response,claim,rec

class WholeHeldComparison(unittest.TestCase):
    def check(self,raw):
        f,run,m,work,wr,o,q,doc,contract=comparison(raw)
        self.assertEqual(o['gb2_integration']['whole_plan_challenge_manifest']['challenge_ready_alternative_indices'],[0])
        alt=q['alternatives'][1]
        self.assertFalse(alt['ready'])
        self.assertEqual(len(alt['original_receipt_addresses']),1)
        self.assertEqual({x['check_id'] for x in alt['original_receipt_addresses'][0]['check_roles']},
                         {'held_work.'+r['id'] for r in contract['requirements']})
        self.assertEqual(len(alt['mandatory_semantic_challenges']),len(contract['requirements'])+1)
        response,claim,rec=make_claim(f,run,m,work,wr,o,q)
        self.assertTrue(review.validate(q,response)['valid_response'])
        omitted=copy.deepcopy(response);omitted['alternatives'][1]['considered_original_receipts']=[]
        self.assertFalse(review.validate(q,omitted)['valid_response'])
        omitted=copy.deepcopy(response);omitted['alternatives'][1]['semantic_challenges'].pop()
        self.assertFalse(review.validate(q,omitted)['valid_response'])
        v=run(m,alternatives=[work],work_recovery=wr,whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)['whole_review_original_binding']
        self.assertEqual(v['status'],'EXACT_WHOLE_ORIGINALS_MATCH_ONLY_PENDING_PROTECTED_LINEAGE')
        self.assertEqual(v['reused_work_count'],1)
        self.assertFalse(v['execution_authorized']);self.assertIsNone(v['selected_plan'])
        self.assertFalse(v['original_receipts_verified'])
        self.assertNotIn(doc['data_base64'],json.dumps(v))
        recrow=next(x for x in v['receipts'] if x['id']==doc['id'])
        self.assertEqual(recrow['recovery_source'],'CURRENT_HELD_WORK_BYTES')
        self.assertFalse(recrow['receipt_authenticated'])
        self.assertEqual(recrow['roles'][0]['kind'],'HELD_WORK_CLAIM_ORIGINAL')
        stale=copy.deepcopy(wr);stale['routes'][0]['submitted_claims_sha256']='0'*64
        invalid=originals.bind(f[2],[f[1],work],o,claim,m,rec,work_recovery=stale)
        self.assertEqual(invalid['status'],'HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET')
        stale=copy.deepcopy(wr);stale['routes'][0]['receipts'][0]['data_base64']=base64.b64encode(b'corrupt').decode()
        invalid=originals.bind(f[2],[f[1],work],o,claim,m,rec,work_recovery=stale)
        self.assertEqual(invalid['status'],'HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET')
    def test_exact_held_receipts_bind_to_whole_comparison(self):
        self.check(b'controlled nonreceipt\n'*40)
    @unittest.skipUnless(os.environ.get('GOAL2_WORK_ARCHIVE'),'actual archived negative required')
    def test_original_historical_illustrative_bytes_not_authentic(self):
        raw=Path(os.environ['GOAL2_WORK_ARCHIVE']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),ARCHIVE_SHA)
        self.check(raw)
    def test_partial_claim_and_missing_bytes_stay_explicit(self):
        f,run,m,work,wr,o,q,doc,contract=comparison(b'controlled nonreceipt\n'*40,missing_fee=True,omit_bytes=True)
        alt=q['alternatives'][1]
        paths={r['path']:r for r in alt['mandatory_semantic_challenges']}
        self.assertEqual(paths['held_work.event:7:PROCESSOR_FEE']['status'],'HOLD_EVENT_CLAIM_UNRESOLVED')
        self.assertEqual(paths['held_work.event:7:CAPTURE_GROSS']['status'],'HOLD_EVENT_ORIGINAL_SPAN_UNRESOLVED')
        response,claim,rec=make_claim(f,run,m,work,wr,o,q)
        v=run(m,alternatives=[work],work_recovery=wr,whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)['whole_review_original_binding']
        self.assertEqual(v['status'],'HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES')
        self.assertEqual(v['missing_count'],1);self.assertFalse(v['execution_authorized'])
if __name__=='__main__':unittest.main()
