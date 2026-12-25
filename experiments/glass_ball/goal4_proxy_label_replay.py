"""Exact current G1 conflicted prior price-label replay; no new quotes or calls."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
import sys
from goal4_tier_proxy_replay import load,index_findings,captured_findings,retry_region
from goal4_bundled_cost_replay import region,validate


def replay(path,before,after,old,new,old_retry,new_retry):
    calls=[json.loads(l) for l in (path/'calls.jsonl').read_text().splitlines()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    index=index_findings(ledger);counts=Counter();changes=[]
    for i,c in enumerate(calls):
        d=c['input']
        if 'previous_model' not in d or d.get('economic_profile')!='home_service':continue
        counts['captured_patches']+=1
        try:delta=json.loads(c['content'])
        except (ValueError,TypeError):
            counts['malformed']+=1;continue
        try:held=captured_findings(d,index,True)
        except KeyError:
            counts['unbound']+=1;continue
        b=validate(before,old,delta,d,held,ledger['standing'])
        a=validate(after,new,delta,d,held,ledger['standing'])
        counts[b[0]+'_to_'+a[0]]+=1
        if b==a:continue
        assert b[0]==a[0]=='accepted'
        findings=list(held.values());buyer=d['business']['customer']
        gap=before.unpriced(b[2],b[3],findings)
        nxt=after.unpriced(a[2],a[3],findings)
        assert old_retry(b[2],b[3],held,{'frame':d['business']},{},gap)
        assert not new_retry(a[2],a[3],held,{'frame':d['business']},{},nxt)
        assert after.anothers_price(a[2],findings,buyer)
        support=after.support_of(a[2],findings,ledger['standing'])
        stressed=after.stress(a[2],findings,{'errors':d['correct_these']},ledger['standing'])
        verdict=after.verdict(a[3],support,{'errors':d['correct_these']},None,findings,stressed,wrong_buyer=True)[0]
        assert verdict=='OPEN'
        fixed,receipts=after.preserve_challenged_price_proxy(d['previous_model'],delta,d['correct_these'],findings,buyer)
        assert len(receipts)==1 and 'prior_proxy' in receipts[0]
        old_price=receipts[0]['prior_proxy'];retained=receipts[0]['retained_proxy']
        assert (old_price['low'],old_price['high'],old_price['finding_ids'])==(retained['low'],retained['high'],retained['finding_ids'])
        targets=after.decision_targets(d['business'],a[2],a[3],findings,buyer,True)
        assert retained['name'] in targets
        # Verify no additional update changed, including the code-owned costs.
        old_fixed,_=before.preserve_challenged_price_proxy(d['previous_model'],delta,d['correct_these'],findings,buyer)
        assert {k:v for k,v in fixed.items() if k!='input_updates'}=={k:v for k,v in old_fixed.items() if k!='input_updates'}
        assert [r for r in fixed['input_updates'] if r['name']!=retained['name']]==[r for r in old_fixed['input_updates'] if r['name']!=retained['name']]
        following=[]
        for j,n in enumerate(calls[i+1:],i+1):
            nd=n['input']
            if nd.get('business')!=d['business']:continue
            if (nd.get('validation_error')!=gap or nd.get('correct_these')!=d.get('correct_these') or
                nd.get('previous_model')!=b[2]):break
            following.append({'line':j+1,'seconds':n['seconds'],'authority':'RECORDED_MATCHING_PRICE_RETRY_NOT_NET_SAVING'})
        changes.append(dict(line=i+1,original_error=gap,prior_unknown=b[3]['unknown'],new_unknown=a[3]['unknown'],
                            verdict=verdict,receipt=receipts[0],targets=targets,matching_retries=following,
                            gross_retry_seconds=round(sum(q['seconds'] for q in following),2)))
    return dict(calls_sha256=hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),
                ledger_sha256=hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
                counts=counts,changes=changes)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--projected',type=Path,required=True);p.add_argument('captures',type=Path,nargs='+')
    args=p.parse_args();sys.path.insert(0,str(args.baseline.parent.resolve()))
    b=load(args.baseline,'before_g1');n=load(args.projected,'after_g1')
    print(json.dumps([replay(c,b,n,region(args.baseline),region(args.projected),
                             retry_region(args.baseline,b),retry_region(args.projected,n)) for c in args.captures],indent=2))
