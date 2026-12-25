"""Offline replay of Goal 1's exact protected candidate-review code.

Provide exact checkout blobs from G1 58e7bbe7a81121a13f4133a727e4b3241e285d61.
Everything returned by the mocked GitHub transport and identity configuration
is synthetic. No authenticated real review, external effects, or network.
"""
import argparse
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import qualification
from test_candidate_review_bridge import fixture, invoke


def git_blob(path):
    data=path.read_bytes()
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(qpath,apath,ledger):
    hashes={'qualification':git_blob(qpath),'review_authority':git_blob(apath)}
    assert hashes=={'qualification':'6a657681cb401424fbe70f67a2f75f4db7484254',
                   'review_authority':'3fc43d83aaa9ac8ef2c53934fafee8a7e850dec1'},hashes
    g1=load(qpath,'g1_exact_qualification');auth=load(apath,'review_authority')
    state,packet,p,goal=fixture()
    # These identities/decisions are CONTROLLED test fixtures only.
    comment_id=42
    ids={'economics':'price','demand':'demand','acquisition':'acquisition_gate',
         'cash_timing':'cash_timing','obligations':'obligation_gate','startup_and_capacity':'fulfillment'}
    review={'fingerprint':packet['fingerprint'],'decision':'PASS',
        'checks':{k:{'supported':True,'finding_ids':[v],'reason':'Synthetic matched fixture only.'} for k,v in ids.items()},
        'cheapest_real_world_test':'Obtain the actual matched receipt.'}
    record={'id':comment_id,'issue_url':'https://api.github.com/repos/Peyday007/V4/issues/2',
        'created_at':'2026-12-25T00:00:00Z','updated_at':'2026-12-25T00:00:00Z',
        'user':{'id':7},'body':json.dumps(review)}
    env={'GB2_APPROVED_REVIEWER_IDS':'7','GB2_REVIEW_PRODUCER_ID':'8',
         'GB2_REVIEW_READ_TOKEN':'CONTROLLED_FAKE_TOKEN_NEVER_SENT'}
    results=[]
    refs=[packet['fingerprint']+':42']
    for case in ('pass','wrong_author','edited','wrong_issue','wrong_packet','reject','producer_allowlisted','actual_ledger'):
        data=copy.deepcopy(record);config=env.copy();s=state
        if case=='wrong_author':data['user']['id']=8
        elif case=='edited':data['updated_at']='2026-12-25T00:01:00Z'
        elif case=='wrong_issue':data['issue_url']='https://api.github.com/repos/Peyday007/V4/issues/3'
        elif case=='wrong_packet':data['body']=json.dumps(dict(review,fingerprint='a'*64))
        elif case=='reject':
            response=copy.deepcopy(review);response['decision']='REJECT'
            response['checks']['economics']['supported']=False
            data['body']=json.dumps(response)
        elif case=='producer_allowlisted':config['GB2_APPROVED_REVIEWER_IDS']='7,8'
        elif case=='actual_ledger':s=ledger
        def mocked_get(request,timeout):
            assert request.full_url=='https://api.github.com/repos/Peyday007/V4/issues/comments/42'
            assert timeout==20
            return io.BytesIO(json.dumps(data).encode())
        with patch.dict(sys.modules,{'review_authority':auth}),patch.dict(os.environ,config,clear=True):
            with patch.object(qualification,'verify_independent_review',g1.verify_independent_review,create=True),patch.object(auth,'urlopen',side_effect=mocked_get) as get:
                out=invoke(s,p,goal,refs)
                b=out['gb2_integration'];count=b['authenticated_qualified_count']
                assert count==int(case=='pass'),(case,b)
                assert b['selected_plan'] is None and not out['execution_authorized']
                assert get.call_count==(0 if case in ('producer_allowlisted','actual_ledger') else 1)
                results.append(dict(case=case,controlled_qualified_count=count,
                    status=b['candidate_review_receipts'][0]['status'],mocked_reads=get.call_count,
                    selected_plan=None,execution_authorized=False))
    return {'authority':'CONTROLLED_MOCKED_TRANSPORT_IDENTITY_NOT_ACTUAL_INDEPENDENT_REVIEW',
        'g1_commit':'58e7bbe7a81121a13f4133a727e4b3241e285d61','g1_exact_blobs':hashes,
        'actual_negative_ledger_sha256':hashlib.sha256(ledger.read_bytes()).hexdigest(),
        'cases':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--g1-qualification',type=Path,required=True)
    parser.add_argument('--g1-authority',type=Path,required=True)
    parser.add_argument('--ledger',type=Path,required=True)
    a=parser.parse_args()
    print(json.dumps(run(a.g1_qualification,a.g1_authority,a.ledger),indent=2))
