"""Paired source-I/O replay of the actual captured read inputs.

Replay only exact model-readable excerpts, not the original full HTML or
preflight bodies. Retrieval is a local fixture; never infer real network
latency, paid-wall time or independent commercial qualification. A transport
retry (attempt > 1) does not fetch the source again. No semantic result cache.
"""
import argparse
import collections
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import investigation as inv
import market_sources as current

def replay(path, baseline):
    calls=[]; bodies={}
    for line, raw in enumerate((path/'calls.jsonl').open(),1):
        c=json.loads(raw)
        if 'Read one page for the needs' not in c['instruction']:continue
        p=c['input']['page']; key=(p['kind'],p['url'])
        if key in bodies and bodies[key]!=p['text']:
            raise ValueError('different captured excerpts cannot use one fixture: '+str(line))
        bodies[key]=p['text']
        calls.append((line,c))
    counts=collections.Counter()
    snapshots=[]
    for module in (baseline,current):
        seen=collections.Counter()
        def fetch(url,**kwargs):
            if url.endswith('/robots.txt'):return b'User-agent: *\nAllow: /'
            seen[url]+=1
            matches={body for (kind, u),body in bodies.items() if u==url}
            if len(matches)!=1:raise ValueError('ambiguous source text')
            return next(iter(matches)).encode('utf8')
        source=module.Sources(index=SimpleNamespace(search=lambda _:[]),fetch=fetch)
        receipts=[]; last={}
        for line,c in calls:
            p=c['input']['page']
            key=(p['kind'],p['url'])
            # Joined exact same prompt retry, not a second source retrieval.
            if c.get('attempt',1)==1:
                body=source.read({k:v for k,v in p.items() if k!='text'},str)
                last[key]=body
            else:
                body=last[key]
            if body!=p['text']:raise ValueError('changed source excerpt: '+str(line))
            try:
                answer=json.loads(c['content'])
                if not isinstance(answer,dict) or not isinstance(answer.get('findings'),list):
                    raise ValueError('malformed')
            except (ValueError,TypeError):
                kept,refused=None,None
            else:
                kept,refused=inv.admit(answer['findings'],p,body)
            receipts.append((line,hashlib.sha256(body.encode()).hexdigest(),kept,refused))
        snapshots.append((sum(seen.values()),receipts,
                          source.read_snapshot_metrics() if hasattr(source,'read_snapshot_metrics') else None))
    if snapshots[0][1]!=snapshots[1][1]:
        raise ValueError('changed original quote admission or source bytes')
    counts['captured_read_attempts']=len(calls)
    counts['captured_logical_read_inputs']=sum(c.get('attempt',1)==1 for _,c in calls)
    counts['distinct_source_kind_url_pairs']=len(bodies)
    counts['unparseable_outputs']=sum(x[2] is None for x in snapshots[0][1])
    counts['exact_source_and_quote_admission_invariant']=len(calls)
    counts['baseline_fixture_fetches']=snapshots[0][0]
    counts['snapshot_fixture_fetches']=snapshots[1][0]
    counts['identical_fixture_fetches_avoided']=snapshots[0][0]-snapshots[1][0]
    return {'counts':counts,'session_snapshot_metrics':snapshots[1][2],
            'limits':'Local replay using real captured model-readable excerpts only, not full HTML nor original CPU prepared bodies. No actual fetch/latency saving, no suppressed extraction or new qualification inferred.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    p.add_argument('--baseline',type=Path,required=True)
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location('baseline_market_sources',a.baseline)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print(json.dumps(replay(a.receipts,module),indent=2))
