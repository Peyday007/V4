"""Paired exact G1 captured patch replay; no new model or source calls."""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from goal4_tier_proxy_replay import load, index_findings, captured_findings
from goal4_bundled_cost_replay import region, validate


def replay(path,before,after,old,new,red=False):
    calls=[json.loads(l) for l in (path/'calls.jsonl').read_text().splitlines()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    all_held=index_findings(ledger); counts=Counter(); changes=[]
    for i,c in enumerate(calls):
        d=c['input']
        if 'previous_model' not in d or d.get('economic_profile')!='home_service':
            continue
        counts['captured_home_service_patches']+=1
        try: delta=json.loads(c['content'])
        except (TypeError,ValueError):
            counts['malformed_output']+=1;continue
        held=captured_findings(d,all_held,True)
        b=validate(before,old,delta,d,held,ledger['standing'])
        a=validate(after,new,delta,d,held,ledger['standing'])
        counts[b[0]+'_to_'+a[0]]+=1
        if b==a:continue
        assert b[0]==a[0]=='accepted', (i+1,b[0],a[0],a[1])
        receipt=a[4]['unapplied_unknown_cost_removals'][0]
        assert receipt['input']=='truck_rental_per_day'
        assert 'truck_rental_per_day' not in b[3]['unknown']
        if red: assert 'truck_rental_per_day' in b[3]['unknown'], (i+1,b[3]['unknown'])
        assert 'truck_rental_per_day' in a[3]['unknown']
        permit=a[4]['unpriced_retry_permit_restorations'][0]
        assert permit['input'] in a[3]['unknown']
        assert permit['input'] not in b[3]['unknown']
        buyer=d['business']['customer']; findings=list(held.values())
        assert after.anothers_price(a[2],findings,buyer)
        support=after.support_of(a[2],findings,ledger['standing'])
        assert not support['obligations']['established']
        verdict=after.verdict(a[3],support,None,None,findings,wrong_buyer=True)[0]
        assert verdict=='OPEN'
        targets=after.decision_targets(d['business'],a[2],a[3],findings,buyer,True)
        assert receipt['input'] in targets and permit['input'] in targets and 'price_per_load' in targets
        changes.append(dict(line=i+1,old_unknown=b[3]['unknown'],new_unknown=a[3]['unknown'],
            old_formula=b[2]['direct_costs'],new_formula=a[2]['direct_costs'],
            old_permit=b[2]['covers']['permit'],new_permit=a[2]['covers']['permit'],
            verdict=verdict,targets=targets,unknown_receipt=receipt,permit_receipt=permit))
    return dict(calls_sha256=hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),
        ledger_sha256=hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
        counts=counts,transitions=changes)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--projected',type=Path,required=True)
    p.add_argument('--red',action='store_true')
    p.add_argument('captures',type=Path,nargs='+')
    args=p.parse_args()
    sys.path.insert(0,str(args.baseline.parent.resolve()))
    before=load(args.baseline,'before_g1');after=load(args.projected,'after_g1')
    old,new=region(args.baseline),region(args.projected)
    print(json.dumps([replay(c,before,after,old,new,args.red) for c in args.captures],indent=2))
