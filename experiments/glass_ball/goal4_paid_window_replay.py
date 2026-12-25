"""Historical paid queue receipts vs exact integrated workload gate.
The failed review has zero *admitted* ready candidates, not zero potential.
Counterfactual durations/queue capacities are not actual ready work or savings.
"""
import argparse
import json
from pathlib import Path
from goal4_review_scope_replay import load_module, sha

def replay(first,second,failed,before_path,after_path):
    before=load_module(before_path,'workload_before')
    after=load_module(after_path,'workload_after')
    actual=[]
    for root,run in ((first,'51733240930'),(second,'51752576246')):
        prep=root/'preflight-summary.json'; review=root/'independent-preflight-summary.json'
        p=json.loads(prep.read_text()); r=json.loads(review.read_text())
        assert r['gate_status']=='PASS' and r['run_context']['GITHUB_RUN_ID']==run and r['ledger_fingerprint']==p['ledger_fingerprint']
        ready=len({x['candidate'] for x in r['accepted']})
        assert ready==r['ready_candidate_count']==8
        total=p['prepared_candidate_count']
        # Both configured 90 min, recorded in the pre-rental integration checkpoint.
        old,new=before.workload_decision(ready,total,90),after.workload_decision(ready,total,90)
        assert old['decision']==new['decision']=='HOLD_INSUFFICIENT_REVIEWED_WORK'
        actual.append({'run':run,'classification':'ACTUAL_PREVIOUS_PROTECTED_SOURCE_READY_COUNTS',
           'preflight_sha256':sha(prep),'review_sha256':sha(review),'ready':ready,'prepared':total,
           'old':old,'new':new})
    p=json.loads((failed/'preflight-summary.json').read_text()); req=json.loads((failed/'request.json').read_text())
    assert p['ledger_fingerprint']==req['ledger_fingerprint'] and req['context']['GITHUB_RUN_ID']=='51802283696'
    assert not (failed/'independent-preflight-summary.json').exists()
    # Exact original failed protected review from job 160148050841:
    # no valid readiness receipt. Do not use lexical or affirmative counts.
    compare=[]
    for duration in (10,19,25,33,90):
        old=before.workload_decision(0,36,duration); new=after.workload_decision(0,36,duration)
        assert old['decision']==new['decision']=='HOLD_INSUFFICIENT_REVIEWED_WORK'
        compare.append({'minutes':duration,'old':old['decision'],'new':new['decision']})
    controls=[]
    for q in ((36,36,10),(27,36,15),(36,36,18),(36,36,19),(36,36,25),(36,36,33),(36,36,34),(123,140,90)):
        old=before.workload_decision(*q)
        try:new=after.workload_decision(*q)
        except ValueError:new={'decision':'INVALID_UNIMPLEMENTED_QUEUE_BOUND'}
        controls.append({'hypothetical_ready_total_minutes':q,'old':old,'new':new})
    return {'authority':'HISTORICAL_QUEUE_POLICY_REPLAY_NOT_LIVE_DURATION_OR_RENTAL_AUTHORITY',
      'before_source_sha256':sha(before_path),'after_source_sha256':sha(after_path),'historical':actual,
      'failed_run':{'run':'51802283696','preflight_sha256':sha(failed/'preflight-summary.json'),
          'requested_manifest_candidates':36,'transport_prepared':p['prepared_candidate_count'],
          'lexical':p['question_screened_candidate_count'],'fresh_pages':p['freshly_retrieved_page_count'],
          'retrieval_errors':p['retrieval_error_count'],'protected_admitted_ready':0,
          'actual_configured_minutes_not_recovered':True,'tested_hypothetical_durations':compare},
      'controlled_counterfactuals':controls,'verified_live_savings':None,'qualified_candidates':0}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('first','second','failed','before','after'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args(); print(json.dumps(replay(a.first,a.second,a.failed,a.before,a.after),indent=2))
