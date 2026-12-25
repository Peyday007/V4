"""Replay actual recorded model next-search lists, without fetching sources."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from collections import Counter
from goal4_tier_proxy_replay import load

def replay(path,before,after):
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']['dossiers']
    changes=[]; counts=Counter()
    for name,history in ledger.items():
        if not history:continue
        d=history[-1];rows=(d.get('model') or {}).get('next_searches')
        if not isinstance(rows,list):continue
        done={(q['kind'],q['phrase'].lower()) for item in history for r in item.get('rounds',[])
              for q in r.get('searches',[]) if 'kind' in q and 'phrase' in q}
        b=before.tidy_searches(rows,set(done),5)
        a=after.tidy_searches(rows,set(done),5)
        counts['latest_dossier_lists']+=1
        if b==a:continue
        added=[q for q in a if q not in b]
        removed=[q for q in b if q not in a]
        # No blanket recall claim: record capacity displacement separately.
        counts['changed_lists']+=1;counts['added']+=len(added);counts['displaced']+=len(removed)
        changes.append({'candidate':name,'verdict':d.get('verdict'),'recorded_pending':d.get('work_receipt',{}).get('pending_searches'),
                        'before':b,'after':a,'added':added,'displaced':removed})
    return {'ledger_sha256':hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
            'counts':dict(counts),'changes':changes}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--projected',type=Path,required=True);p.add_argument('captures',type=Path,nargs='+')
    a=p.parse_args();sys.path.insert(0,str(a.baseline.parent.resolve()))
    b=load(a.baseline,'old');n=load(a.projected,'new')
    print(json.dumps([replay(c,b,n) for c in a.captures],indent=2))
