"""Compare literal currency-range separator repair on actual read receipts.

Uses captured model-readable excerpts, not newly retrieved source bodies.
No independent semantic or commercial admission inferred.
"""
import argparse
import importlib.util
import json
from pathlib import Path
from collections import Counter
import investigation as inv

def replay(path, baseline):
    spec=importlib.util.spec_from_file_location('prior_inv',baseline)
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    counts=Counter();changes=[];rows={}
    for i,raw in enumerate(path.open(),1):
        c=json.loads(raw)
        if 'Read one page for the needs' not in c['instruction']:continue
        counts['actual_read_attempts']+=1
        data=c['input'];p=data.get('page') or {}
        try:
            f=json.loads(c['content'])['findings']
            if not isinstance(f,list):raise ValueError('not findings list')
        except (ValueError,TypeError,KeyError):counts['unparseable']+=1;continue
        a,ar=old.admit(f,p,p['text']);b,br=inv.admit(f,p,p['text'])
        assert all(x in b for x in a), f'old accepted finding changed: {i}'
        counts['previously_accepted_findings_unchanged']+=len(a)
        if (a,ar)==(b,br):counts['unchanged_attempts']+=1
        else:
            added=[x for x in b if x not in a]
            counts['changed_attempts']+=1
            counts['newly_located_exact_passages']+=len(added)
            assert added and all(x['quote'] in inv.flat(p['text']) for x in added)
            changes.append({'line':i,'refused_before':ar,'new':added})
        rows[i]=(c,a,b)
    # Exact first/retry identity with explicit refusal feedback, same page and
    # needs; retry itself had no admitted evidence in the baseline.
    first,old_first,new_first=rows[511];retry,old_retry,new_retry=rows[513]
    assert retry['input'].get('refused_quotes') and all(retry['input'][k]==v for k,v in first['input'].items())
    assert not old_first and new_first and not old_retry
    return {'counts':counts,'changed':changes,'actual_refused_quote_retry_line':513,
            'actual_retry_seconds':retry['seconds'],
            'limits':'Captured excerpt admission, not whole live-source replay. Retry would be unnecessary for that same exact response/excerpt; no prospective net timing, scope, quality or qualification proven.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('calls',type=Path);p.add_argument('--baseline',type=Path,required=True);a=p.parse_args()
    print(json.dumps(replay(a.calls,a.baseline),indent=2))
