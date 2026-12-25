"""Paired exact G1 patch-region replay on two captured receipt cohorts.
No source fetch, model call, or new commercial evidence. The changed branch
needs a fresh challenge; gross subsequent call seconds are not net savings.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from goal4_tier_proxy_replay import load,index_findings,captured_findings
from goal4_bundled_cost_replay import region,validate


def replay(path,before,after,old,new):
    calls=[json.loads(l) for l in (path/'calls.jsonl').read_text().splitlines()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    all_held=index_findings(ledger);counts=Counter();changes=[]
    for i,c in enumerate(calls):
        d=c['input']
        if 'previous_model' not in d or d.get('economic_profile')!='home_service':
            continue
        counts['captured_home_service_patches']+=1
        try: delta=json.loads(c['content'])
        except (TypeError,ValueError):
            counts['malformed_output']+=1;continue
        try: held=captured_findings(d,all_held,True)
        except KeyError:
            counts['unreplayable_evidence']+=1;continue
        b=validate(before,old,delta,d,held,ledger['standing'])
        a=validate(after,new,delta,d,held,ledger['standing'])
        counts[b[0]+'_to_'+a[0]]+=1
        if b==a:continue
        assert b[0]=='refused' and a[0]=='accepted'
        assert 'materials is said to be paid for by' in b[1] and 'permit is said to be paid for by' in b[1]
        receipt=a[4]['unpriced_permit_carry_restorations'][0]
        assert receipt['input'] in a[3]['unknown']
        # No old operator cost disappearance; original wrong-quote truck
        # rental must still be unknown, not silently priced or deleted.
        assert 'truck_rental_per_day' in a[3]['unknown']
        assert 'truck_rental_per_day' in a[3]['dropped']
        assert 'truck_rental_per_day' in receipt['preserved_direct_inputs']
        buyer=d['business']['customer'];findings=list(held.values())
        assert after.anothers_price(a[2],findings,buyer)
        support=after.support_of(a[2],findings,ledger['standing'])
        assert not support['obligations']['established']
        word=after.verdict(a[3],support,None,None,findings,wrong_buyer=True)[0]
        assert word=='OPEN'
        targets=after.decision_targets(d['business'],a[2],a[3],findings,buyer,True)
        assert receipt['input'] in targets and 'truck_rental_per_day' in targets
        assert 'price_per_load' in targets
        assert after.unpriced(a[2],a[3],findings) is None
        subsequent=[]
        for j,n in enumerate(calls[i+1:],i+1):
            nd=n['input']
            if nd.get('business')!=d['business']:continue
            if nd.get('validation_error')!=b[1][:400]:break
            follow=json.loads(n['content'])
            subsequent.append(dict(line=j+1,seconds=n['seconds'],
                input_remove=follow.get('input_remove'),
                permit_claim=follow.get('cover_updates',{}).get('permit'),
                authority='RECORDED_SAME_ERROR_RETRY_NOT_ECONOMIC_EVIDENCE'))
        changes.append(dict(line=i+1,prior_error=b[1],unknown=a[3]['unknown'],dropped=a[3]['dropped'],
            verdict=word,targets=targets,receipt=receipt,obligations_established=False,
            same_error_retries=subsequent,gross_followup_call_seconds=round(sum(q['seconds'] for q in subsequent),2)))
    return {'calls_sha256':hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),
        'ledger_sha256':hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
        'counts':counts,'transitions':changes}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--projected',type=Path,required=True)
    parser.add_argument('captures',type=Path,nargs='+')
    args=parser.parse_args()
    sys.path.insert(0,str(args.baseline.parent.resolve()))
    before=load(args.baseline,'before_g1');after=load(args.projected,'after_g1')
    old,new=region(args.baseline),region(args.projected)
    print(json.dumps([replay(c,before,after,old,new) for c in args.captures],indent=2))
