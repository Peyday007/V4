"""Compare actual patch requests, unchanged captured responses and validators."""
import argparse
import ast
import copy
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from goal4_tier_proxy_replay import load,index_findings,captured_findings
from goal4_bundled_cost_replay import region,validate

def routing_region(path):
    tree=ast.parse(path.read_text())
    blocks=[n for n in ast.walk(tree) if isinstance(n,ast.If) and any(
        isinstance(x,ast.ImportFrom) and x.module=='goal4_retained_cost_context' for x in n.body)]
    assert len(blocks)<=1
    return compile(ast.Module(body=blocks,type_ignores=[]),str(path),'exec')

def route(mod,code,data,held,standing):
    ns=dict(vars(mod),data=copy.deepcopy(data),findings=held,standing=standing)
    exec(code,ns)
    return ns['data']

def replay(path,before,after,old_route,new_route):
    calls=[json.loads(l) for l in (path/'calls.jsonl').read_text().splitlines()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    index=index_findings(ledger);counts=Counter(); changes=[]
    for line,c in enumerate(calls,1):
        d=c['input']
        if 'previous_model' not in d or d.get('economic_profile')!='home_service':continue
        counts['captured_home_service_patches']+=1
        held=captured_findings(d,index,True)
        baseline=route(before,old_route,d,held,ledger['standing'])
        amended=route(after,new_route,d,held,ledger['standing'])
        assert baseline==d
        groups=('new_findings','retained_cited_findings','other_retained_evidence')
        assert all([f['id'] for f in baseline[k]]==[f['id'] for f in amended[k]] for k in groups)
        assert all(all(all(n.get(k)==v for k,v in b.items()) for b,n in zip(baseline[k],amended[k])) for k in groups)
        assert all(amended[k]==baseline[k] for k in baseline if k not in groups)
        try:delta=json.loads(c['content'])
        except (ValueError,TypeError):
            counts['malformed_output']+=1
        else:
            # Captured reply intentionally unchanged: this is an input-routing
            # comparison, not an invented model result.
            b=validate(before,region(BASELINE),delta,baseline,held,ledger['standing'])
            a=validate(after,region(PROJECTED),delta,amended,held,ledger['standing'])
            assert b==a
            counts[b[0]+'_unchanged']+=1
        if baseline==amended:continue
        notes=amended['dropped_cost_review']['items']
        assert all(not n['scope_verified'] and not n['search_may_be_skipped'] for n in notes)
        changes.append({'line':line,'seconds':c['seconds'],'items':notes,
                        'extra_json_bytes':len(json.dumps(amended,ensure_ascii=False,separators=(',',':')).encode())-
                                           len(json.dumps(baseline,ensure_ascii=False,separators=(',',':')).encode())})
    return {'calls_sha256':hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
            'counts':dict(counts),'changes':changes}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--projected',type=Path,required=True);p.add_argument('captures',type=Path,nargs='+')
    args=p.parse_args();BASELINE,PROJECTED=args.baseline,args.projected
    sys.path.insert(0,str(BASELINE.parent.resolve()))
    b=load(BASELINE,'before_g1');a=load(PROJECTED,'after_g1')
    print(json.dumps([replay(c,b,a,routing_region(BASELINE),routing_region(PROJECTED)) for c in args.captures],indent=2))
