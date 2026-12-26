"""Run exact G1 authority with CONTROLLED transport, never actual reviews."""
import argparse
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

from goal2_g1_review_replay import git_blob, load
import qualification
import plan_integration
from test_candidate_review_bridge import fixture
from test_protected_plan_review_bridge import invoke
from test_plan_review_response import synthetic_pass_shape


def run(qpath,apath,ledger):
    hashes={'qualification':git_blob(qpath),'review_authority':git_blob(apath)}
    assert hashes=={'qualification':'6a657681cb401424fbe70f67a2f75f4db7484254',
                    'review_authority':'3fc43d83aaa9ac8ef2c53934fafee8a7e850dec1'}
    g1=load(qpath,'g1_exact_qualification');auth=load(apath,'review_authority')
    s,packet,p,goal=fixture()
    ids={'economics':'price','demand':'demand','acquisition':'acquisition_gate',
        'cash_timing':'cash_timing','obligations':'obligation_gate','startup_and_capacity':'fulfillment'}
    candidate={'fingerprint':packet['fingerprint'],'decision':'PASS',
        'checks':{k:{'supported':True,'finding_ids':[v],'reason':'Controlled matched fixture only.'} for k,v in ids.items()},
        'cheapest_real_world_test':'Obtain the actual matched receipt.'}
    def comment(ident,body,created):
        return {'id':ident,'issue_url':'https://api.github.com/repos/Peyday007/V4/issues/2',
            'created_at':created,'updated_at':created,'user':{'id':7},'body':json.dumps(body)}
    original=comment(42,candidate,'2026-12-25T14:00:00Z')
    env={'GB2_APPROVED_REVIEWER_IDS':'7','GB2_REVIEW_PRODUCER_ID':'8',
         'GB2_REVIEW_READ_TOKEN':'CONTROLLED_FAKE_TOKEN_NEVER_SENT'}
    candidate_refs=[packet['fingerprint']+':42']
    results=[]
    for kind in ('fit','translation'):
        proposal=copy.deepcopy(p)
        if kind=='translation':
            proposal.update(acquisition_cost_per_contact=1,
                acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
        def mock_records(records):
            def mocked_get(request,timeout):
                ident=int(request.full_url.rsplit('/',1)[1])
                assert request.full_url==f'https://api.github.com/repos/Peyday007/V4/issues/comments/{ident}'
                assert timeout==20 and ident in records
                return io.BytesIO(json.dumps(records[ident]).encode())
            return mocked_get
        with patch.dict(sys.modules,{'review_authority':auth}),patch.dict(os.environ,env,clear=True):
            with patch.object(qualification,'verify_independent_review',g1.verify_independent_review,create=True),patch.object(auth,'urlopen',side_effect=mock_records({42:original})):
                first=invoke(s,proposal,goal,candidate_refs)
        target=first['proposals'][0]['gb2_binding']['protected_plan_review_request']
        response={'protocol':'gb1_protected_plan_review_response_v1','protected_request_fingerprint':target['fingerprint'],
                  'plan_review_response':synthetic_pass_shape(target['current_request'])}
        plan=comment(43,response,'2026-12-25T14:01:00Z')
        refs=[target['fingerprint']+':43']
        for case in ('pass_shape','wrong_author','edited','wrong_issue','stale_request','early_comment','candidate_overlap','actual_ledger'):
            record=copy.deepcopy(plan);plan_refs=refs;state=s
            if case=='wrong_author':record['user']['id']=8
            if case=='edited':record['updated_at']='2026-12-25T14:02:00Z'
            if case=='wrong_issue':record['issue_url']='https://api.github.com/repos/Peyday007/V4/issues/3'
            if case=='stale_request':record['body']=json.dumps(dict(response,protected_request_fingerprint='a'*64))
            if case=='early_comment':record['created_at']=record['updated_at']='2026-12-25T13:59:00Z'
            if case=='candidate_overlap':plan_refs=[target['fingerprint']+':42']
            if case=='actual_ledger':state=ledger
            with patch.dict(sys.modules,{'review_authority':auth}),patch.dict(os.environ,env,clear=True):
                with patch.object(qualification,'verify_independent_review',g1.verify_independent_review,create=True),patch.object(auth,'urlopen',side_effect=mock_records({42:original,43:record})) as getter:
                    out=invoke(state,proposal,goal,candidate_refs,plan_refs)
            row=out['gb2_integration']['plan_review_receipts'][0]
            assert row['review_identity_authenticated']==(case=='pass_shape'),(kind,case,row)
            assert getter.call_count==(0 if case=='actual_ledger' else 1 if case=='candidate_overlap' else 2)
            assert not any(row[k] for k in ('evidence_verified','objective_fit_verified','translation_verified','independent_lineage_verified','execution_authorized'))
            assert out['gb2_integration']['selected_plan'] is None and not out['execution_authorized']
            results.append({'kind':kind,'case':case,'status':row['status'],
                            'controlled_identity_claim':row['review_identity_authenticated'],
                            'mocked_reads':getter.call_count,'selected_plan':None,'execution_authorized':False})
    return {'authority':'CONTROLLED_MOCKED_TRANSPORT_NOT_AUTHENTIC_REVIEW',
            'g1_commit':'58e7bbe7a81121a13f4133a727e4b3241e285d61','g1_exact_blobs':hashes,
            'actual_negative_ledger_sha256':hashlib.sha256(ledger.read_bytes()).hexdigest(),'cases':results}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--g1-qualification',required=True,type=Path)
    cli.add_argument('--g1-authority',required=True,type=Path)
    cli.add_argument('--ledger',required=True,type=Path)
    a=cli.parse_args()
    print(json.dumps(run(a.g1_qualification,a.g1_authority,a.ledger),indent=2))
