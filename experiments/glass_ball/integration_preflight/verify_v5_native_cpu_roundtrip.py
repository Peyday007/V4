"""Controlled actual V5 producer -> exact V4 runner -> V5 public export.
No network, real receipts, commercial claims, models, or rental.
Usage: python verify_native_roundtrip.py <V4 glass_ball dir> <V5 proposal root>.
"""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

V4=Path(sys.argv[1]).resolve()
V5=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(V4))
from test_exclusive_native_runner import write_inputs,raw_hashes,manifest_hash,PRIVATE_SENTINEL
import exclusive_native_runner as runner

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

gate=load('v5_gate',V5/'scripts/gb2-review-gate.py')
exporter=load('v5_exporter',V5/'scripts/gb2-native-prepare-public.py')
CTX={'GITHUB_RUN_ID':'1','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':'a'*40}
success=0;refusals=0
for accepts in (True,False):
    with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b,tempfile.TemporaryDirectory() as c:
        src,out,dest=map(Path,(a,b,c));f=write_inputs(src);bundle=f['bundle']
        req=gate.review_request(bundle,CTX,'2026-12-25T00:00:00Z')
        target=f['source_request']['batches'][0][0]['id']
        responses=[]
        for batch in gate.build_batches(bundle):
            decisions=[]
            for item in gate.with_controls(batch):
                control=next((x[-1] for x in gate.CONTROLS if x[0]==item['id']),None)
                decision=control or ('ANSWERS_QUESTION' if accepts and item['id']==target else 'INSUFFICIENT')
                decisions.append({'id':item['id'],'decision':decision,
                    'quote':item['excerpts'][0] if decision!='INSUFFICIENT' else '',
                    'reason':'Controlled exact transport test only, not commercial evidence.'})
            responses.append({'decisions':decisions})
        body={'protocol':gate.REVIEW_PROTOCOL,'context':CTX,'bundle_fingerprint':gate.fingerprint(bundle),
              'request_fingerprint':gate.fingerprint(req),'responses':responses}
        record={'id':42,'user':{'id':gate.APPROVED_CODEX_ID},'body':json.dumps(body),
                'issue_url':f'https://api.github.com/repos/{gate.REVIEW_REPO}/issues/{gate.REVIEW_ISSUE}',
                'created_at':'2026-12-25T00:00:01Z','updated_at':'2026-12-25T00:00:01Z'}
        reviewed,identity=gate.comment_response(record,req)
        receipt=gate.external_receipt(bundle,req,reviewed,identity,CTX)
        mocked_fetch=lambda path,token: [record] if 'comments?' in path else record
        admitted,count=gate.assert_native_prepare_authenticated(bundle,req,receipt,CTX,'fixture-only',fetch=mocked_fetch)
        assert count==int(accepts)
        try:gate.assert_authenticated(bundle,req,receipt,CTX,'fixture-only',fetch=mocked_fetch)
        except ValueError:pass
        else:raise AssertionError('ordinary paid threshold accepted small fixture')
        refusals+=1
        try:gate.assert_native_prepare_authenticated(bundle,req,receipt,CTX,'fixture-only',
                fetch=lambda path,token:[record,dict(record,id=43)] if 'comments?' in path else record)
        except ValueError:pass
        else:raise AssertionError('competing review accepted')
        refusals+=1
        summary=gate.native_prepare_summary(bundle,receipt,admitted,count)
        for role,data in {'source_request':req,'source_summary':summary,'private_receipt':receipt}.items():
            (src/(role+'.json')).write_text(json.dumps(data))
        public=runner.run(src,out,mode='prepare',expected_manifest_sha256=manifest_hash(raw_hashes(src)))
        stdout=out/'runner-stdout.json';stdout.write_text(json.dumps(public))
        exporter.export(src,out,dest/'ok.json')
        assert json.loads((dest/'ok.json').read_text())==public
        assert public['quote_commitments_checked']==int(accepts)
        assert public['counts']['paid_ready']==0 and public['paid_ready']==0
        assert public['counts']['free_drafts']==1 and all(public[k] is False for k in runner.FALSE_FLAGS)
        assert PRIVATE_SENTINEL not in (dest/'ok.json').read_text()
        success+=1
        for i,mutated in enumerate((dict(public,private=PRIVATE_SENTINEL),dict(public,paid_ready=True),dict(public,private_result_sha256='a'*64),dict(public,counts=dict(public['counts'],free_drafts=2)),dict(public,mode='research'))):
            stdout.write_text(json.dumps(mutated))
            try:exporter.export(src,out,dest/f'bad-{i}.json')
            except ValueError:pass
            else:raise AssertionError('unsafe output accepted')
            assert not (dest/f'bad-{i}.json').exists()
            refusals+=1
print(json.dumps({'authority':'CONTROLLED_FIXTURE_ONLY_NOT_COMMERCIAL_QUALIFICATION','actual_v5_producer_to_v4_to_v5_export_successes':success,'refusals':refusals,'actual_sources_read':0,'paid_ready':0,'rental_authorized':False},sort_keys=True))
