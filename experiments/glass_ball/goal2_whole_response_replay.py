"""Paired runtime compatibility and controlled protected whole-review intake."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
from goal2_complex_terminal_replay import blob,PINS
PARENT={'runtime.py':'4dd6303c6eef34b529377c3ed90e13138272debc','plan_integration.py':'308feedaf9960ee4338b3d2b3dde8b0b344dca5c'}
RUN23='937f130dac077882b9ecd252d240b39741f57dfdfa9dddb2adbc46239d7783d3'
def worker(source,ledgers):
    sys.path.insert(0,str(source.resolve()))
    from test_whole_plan_ready import complete_inputs
    from test_whole_plan_recovery import case
    from test_acquisition_event_lineage import encode
    from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
    import plan_integration as p
    f,d,r,b=complete_inputs();run,m=case(f,encode(d),(r,b),all_receipts=True)
    out=run(m);result={'controlled_current_snapshot':p.fingerprint(out),'actual':[]}
    for ledger in ledgers:
        digest=hashlib.sha256(ledger.read_bytes()).hexdigest()
        assert digest==(RUN23 if ledger.name=='state-after-intake.json' else PINS[ledger.name])
        neg=run(m,ledger);i=neg['gb2_integration']
        assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not neg['execution_authorized']
        result['actual'].append(dict(ledger_sha256=digest,current_result_sha256=p.fingerprint(neg),
            qualified=0,selected=None,challenge=i['whole_plan_challenge_manifest']['status']))
    if (source/'whole_plan_review.py').exists():
        import whole_plan_review as w
        from test_whole_plan_response import shape
        env=run(m,whole_request=True);assert env['current_result']==out
        q=env['whole_review_request'];response=shape(q)
        claimed=run(m,whole_ref=q['fingerprint']+':44',whole_response=response);assert claimed['current_result']==out
        claim=claimed['whole_review_claim'];assert claim['status']=='AUTHENTICATED_WHOLE_REVIEW_CLAIM_PENDING_ORIGINALS'
        assert claim['review_identity_authenticated'] and claim['distinct_from_prior_reviewers']
        assert not claim['whole_plan_review_verified'] and not claim['original_receipts_verified'] and not claim['execution_authorized']
        assert claim['selected_plan'] is None
        for ledger in ledgers:
            neg=run(m,ledger,whole_request=True);assert neg['whole_review_request'] is None
        neg,man=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        assert neg(man,whole_request=True)['whole_review_request'] is None
        bad=shape(q);bad['alternatives'][0]['semantic_challenges'].pop()
        assert not w.validate(q,bad)['valid_response']
        result['controlled_claim']=dict(request=q['fingerprint'],manifest=q['manifest_fingerprint'],
            claim_sha256=p.fingerprint(claim),status=claim['status'],originals_verified=False,execution_authorized=False,
            stale_or_bad_semantic_ref_refused=True,actual_aggregate_no_request=True,real_ledgers_no_request=len(ledgers))
    return result
def main(parent,ledgers):
    for name,h in PARENT.items():assert blob(parent/name)==h
    here=Path(__file__).resolve().parent
    def run(src):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    a,b=run(parent),run(here)
    assert 'controlled_claim' not in a and {k:b[k] for k in a}==a
    return dict(protocol='goal2_whole_response_replay_v1',classification='All whole-review response/task refs/identities controlled, receipt bytes unverified. Prior real ledgers and actual aggregate negative; Run23 prospective scheduling-only reconstruction. No actual commercial review or permission.',parent=PARENT,before=a,after=b)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('source',type=Path);p.add_argument('ledgers',type=Path,nargs='+');a=p.parse_args()
    print(json.dumps(worker(a.source,a.ledgers) if a.worker else main(a.source,a.ledgers),indent=2,sort_keys=True))
