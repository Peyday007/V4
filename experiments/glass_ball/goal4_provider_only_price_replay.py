"""Actual run 51836815409 call 194, with captured economics and retained standing.
No new model calls; don't reconstruct missing finding metadata for other cases.
"""
import hashlib,importlib.util,json,sys
from pathlib import Path

def load(name,path):
    s=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main(calls_path,ledger_path,before_path,after_path):
    calls_path,ledger_path,before_path,after_path=map(Path,(calls_path,ledger_path,before_path,after_path))
    sys.path.insert(0,str(after_path.resolve().parent))
    old,new=load('actual_before',before_path),load('projection_after',after_path)
    calls=[json.loads(l) for l in calls_path.read_text().splitlines()]
    state=json.loads(ledger_path.read_text());standing=state['investigations']['standing']
    x=calls[193];p=x['input'];f=p['new_findings'];m=p['previous_model']
    assert not p['retained_cited_findings'] and not p['other_retained_evidence']
    result=old.compute(m,f,standing=standing)
    assert new.compute(m,f,standing=standing)==result
    assert old.unpriced(m,result,f)==p['validation_error']==new.unpriced(m,result,f)
    receipt=new.defer_provider_only_price_retry(m,result,f,p['business'])
    assert receipt and result['unknown']==['revenue'] and result['best'] is None and result['worst'] is None
    # Actual returned retry attempted to relabel inspector price as coordinator income.
    proposed=json.loads(x['content'])
    retry_price=next(r for r in proposed['input_updates'] if r['name']=='revenue')
    assert (retry_price['low'],retry_price['high'],retry_price['finding_ids'])==(150,450,['f15f6079724'])
    assert 'proxy' in retry_price['meaning']
    # Replay narrow matcher on all actual price-error inputs. A synthetic all-unknown
    # result is used solely to stress the routing predicate, not recreate their arithmetic.
    errors=[];hits=[]
    for n,c in enumerate(calls,1):
        q=c['input']
        if 'the price must be the numbers one finding states' not in str(q.get('validation_error','')):continue
        errors.append(n)
        names=[r['name'] for r in q['previous_model']['inputs'] if r.get('role')=='revenue']
        rows=q['new_findings']+q['retained_cited_findings']+q['other_retained_evidence']
        control={'unknown':names,'best':None,'middle':None,'worst':None}
        if new.defer_provider_only_price_retry(q['previous_model'],control,rows,q['business']):hits.append(n)
    assert hits==[194],hits
    return dict(authority='ACTUAL_CAPTURED_PRICE_RETRY_REPLAY_NOT_QUALIFICATION',calls_sha256=sha(calls_path),
                ledger_sha256=sha(ledger_path),before_sha256=sha(before_path),after_sha256=sha(after_path),
                call=194,actual_error=p['validation_error'],actual_retry_seconds=x['seconds'],
                prior_unknown_result=result,unchanged_after_result=result,actual_proposed_proxy_output=retry_price,
                deferred_receipt=receipt,price_error_call_ids=errors,
                predicate_hits_on_controlled_unknown_result=hits,actual_live_cost_saved=None,
                actual_live_wall_seconds_saved=None,qualified_candidates=0)
if __name__=='__main__':
    print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
