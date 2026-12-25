"""Paired current verdict logic on all historical investigation output receipts."""
import argparse
import collections
import importlib.util
import json
from pathlib import Path
import investigation as inv
from goal4_read_funnel_replay import match_cohort

def replay(path,baseline):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    rows=json.loads((path/'investigations.json').read_text())
    matched,_=match_cohort(book,rows)
    counts=collections.Counter();changed=[]
    for name,ds in matched.items():
        all_d=book['dossiers'][name]
        for d in ds:
            i=all_d.index(d)
            held={f['id']:f for row in all_d[:i+1] for f in row.get('findings',[])}
            model=d.get('model') or {}
            wrong=bool(model) and d.get('economic_profile')!='transaction_specific' and inv.anothers_price(model,list(held.values()),d.get('frame',{}).get('customer'))
            blocker=model.get('blocker') if isinstance(model.get('blocker'),dict) else None
            arg=(d.get('result'), d.get('support'),d.get('challenge'),blocker,list(held.values()),
                 d.get('stressed'),len(inv.current(all_d[:i]))+1,wrong)
            a=baseline.verdict(*arg); b=inv.verdict(*arg)
            counts[a[0]+'->'+b[0]]+=1
            if a==b:continue
            if a[0]!='ABANDONED' or b[0]!='OPEN' or not wrong:raise ValueError('unexpected verdict change: '+name)
            changed.append({'candidate':name,'dossier':i,'historical_verdict':d['verdict'],'before':a,'after':b})
    return {'counts':counts,'changed':changed,'limits':'Current verdict-level replay of actual historical arithmetic/support/challenge, not recomputed whole dossiers or any commercial qualification.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path);p.add_argument('--baseline',type=Path,required=True)
    a=p.parse_args();spec=importlib.util.spec_from_file_location('baseline_inv',a.baseline)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    print(json.dumps(replay(a.receipts,module),indent=2))
