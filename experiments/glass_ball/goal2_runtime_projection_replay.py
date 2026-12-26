"""Run only in the isolated exact G1 + owned G2 runtime projection.

Mock only the existing authority's network transport and environment. All
candidate/plan review verification functions and CLI entrypoint are real code;
the reviews/identities are controlled diagnostics, never actual approval.
"""
import argparse
import copy
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import qualification
import review_authority
import runtime
from goal2_g1_review_replay import git_blob
from test_candidate_review_bridge import fixture
from test_plan_review_response import synthetic_pass_shape

PINNED={
    'runtime.py':'4ac2f15a1f09b4975dfb061c11e098458bedc2c0',
    'qualification.py':'6a657681cb401424fbe70f67a2f75f4db7484254',
    'review_authority.py':'3fc43d83aaa9ac8ef2c53934fafee8a7e850dec1',
    'investigation.py':'8ea5e5e3c4f32af9c97ed15494dce8cb85b2fbd3',
    'commercial_screen.py':'eba34152bc8b89de4d00a8dceca7784f5d00442e',
    'reviewed_source_priority.py':'5e6289da29ecdabafbfb28348ebad7b837b97c44',
    'unit_economics.py':'988c25b23d86aadccbd8e06de904ba47cc8d8565',
    'market_sources.py':'1567d5dc8a0f201f81a7f7c12d219123acfd38ce',
    'gpu_session.py':'914bc6feda7bd146949840a1479f4a00c8b86f0b',
    'research_preflight.py':'8fc3fd5959897396779b2fcd992abaf77ea4f0fd',
    'plan_integration.py':'b7728ebf089534c14e220af1d1ac105a7d907252',
    'planning.py':'ea1d3e9adbf8ffe2b0cc68931ae8699d060e602f',
    'brain_handoff.py':'35044762f8c786df950ba316f3a7aae7de9642a7'}


def cli(argv,records):
    env={'GB2_APPROVED_REVIEWER_IDS':'7','GB2_REVIEW_PRODUCER_ID':'8',
         'GB2_REVIEW_READ_TOKEN':'CONTROLLED_FAKE_TOKEN_NEVER_SENT'}
    def mocked_get(request,timeout):
        ident=int(request.full_url.rsplit('/',1)[1])
        assert request.full_url==f'https://api.github.com/repos/Peyday007/V4/issues/comments/{ident}'
        assert timeout==20 and ident in records
        return io.BytesIO(json.dumps(records[ident]).encode())
    output=io.StringIO()
    with patch.dict(os.environ,env,clear=True),patch.object(review_authority,'urlopen',side_effect=mocked_get) as get,patch.object(runtime,'ask',side_effect=AssertionError('no model call')),patch.object(sys,'argv',['runtime.py',*argv]),redirect_stdout(output):
        runtime.main()
    return json.loads(output.getvalue()),get.call_count


def run(ledger,catalog):
    root=Path(runtime.__file__).parent
    hashes={name:git_blob(root/name) for name in PINNED}
    assert hashes==PINNED,(hashes,PINNED)
    assert git_blob(ledger)=='bfa43243415c17f2b521db9590de0a64b8ee5e80'
    assert git_blob(catalog)=='baff60a6d2140ecd9a23588df6802cb00f24a432'
    s,packet,p,g=fixture()
    ids={'economics':'price','demand':'demand','acquisition':'acquisition_gate',
         'cash_timing':'cash_timing','obligations':'obligation_gate','startup_and_capacity':'fulfillment'}
    candidate={'fingerprint':packet['fingerprint'],'decision':'PASS',
        'checks':{k:{'supported':True,'finding_ids':[v],'reason':'Controlled fixture only.'} for k,v in ids.items()},
        'cheapest_real_world_test':'Obtain the actual matched receipt.'}
    def comment(ident,body,created):
        return {'id':ident,'issue_url':'https://api.github.com/repos/Peyday007/V4/issues/2',
            'created_at':created,'updated_at':created,'user':{'id':7},'body':json.dumps(body)}
    original=comment(42,candidate,'2026-12-25T14:00:00Z')
    results=[]
    with TemporaryDirectory() as temp:
        path=Path(temp);state=path/'state.json';proposal=path/'proposal.json';goal=path/'goal.json'
        state.write_text(json.dumps(s));proposal.write_text(json.dumps([p]));goal.write_text(json.dumps(g))
        args=['gb1','--state',str(state),'--proposals',str(proposal),'--goal',str(goal),
              '--gb1-candidate-review',packet['fingerprint']+':42']
        initial,reads=cli(args,{42:original})
        target=initial['proposals'][0]['gb2_binding']['protected_plan_review_request']
        assert reads==1 and initial['gb2_integration']['authenticated_qualified_count']==1
        body={'protocol':'gb1_protected_plan_review_response_v1',
            'protected_request_fingerprint':target['fingerprint'],
            'plan_review_response':synthetic_pass_shape(target['current_request'])}
        review=comment(43,body,'2026-12-25T14:01:00Z')
        opts=args+['--gb1-plan-review',target['fingerprint']+':43']
        for name in ('controlled_pass','wrong_author','stale_goal','actual_merged_ledger'):
            current=list(opts);records={42:original,43:copy.deepcopy(review)}
            if name=='wrong_author':records[43]['user']['id']=8
            if name=='stale_goal':goal.write_text(json.dumps(dict(g,deadline_days=g['deadline_days']+1)))
            else:goal.write_text(json.dumps(g))
            if name=='actual_merged_ledger':current[2]=str(ledger)
            out,reads=cli(current,records)
            b=out['gb2_integration'];row=b['plan_review_receipts'][0]
            assert row['review_identity_authenticated']==(name=='controlled_pass')
            assert reads==(0 if name=='actual_merged_ledger' else 1 if name=='stale_goal' else 2)
            assert b['selected_plan'] is None and not out['execution_authorized']
            link=out['proposals'][0]['gb2_binding']
            route=link.get('plan_review_resolution',{}).get('status')
            if name=='controlled_pass':assert route=='HOLD_MISSING_DECLARED_PLAN_INPUTS'
            results.append({'case':name,'controlled_candidate_count':b['authenticated_qualified_count'],
                'plan_status':row['status'],'route':route,'mocked_transport_reads':reads,
                'selected_plan':None,'execution_authorized':False})
    status,reads=cli(['gb2','--status','--state',str(ledger),'--sources-file',str(catalog),'--review-issue','2'],{})
    assert reads==0 and not status['green_light']
    return {'authority':'ISOLATED_EXACT_RUNTIME_PROJECTION_CONTROLLED_REVIEW_TRANSPORT_NOT_ACTUAL_APPROVAL',
            'g1_runtime_original_blob':'d1211743f298ba32414542bf34c8a9d19cded40e',
            'projected_exact_blobs':hashes,'ledger_blob':git_blob(ledger),'catalog_blob':git_blob(catalog),
            'actual_gb2_status_green':status['green_light'],'cases':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ledger',required=True,type=Path);parser.add_argument('--catalog',required=True,type=Path)
    a=parser.parse_args();print(json.dumps(run(a.ledger,a.catalog),indent=2))
