import pre12,pre13,current,json
from pathlib import Path
s=json.loads(Path('public-research-state.json').read_text())
fp=pre12.fingerprint(s)
key=lambda q:(q['kind'],q['phrase'].lower())
fatal={'dimension_platform_permissions','dimension_supplier_access','dimension_legality','dimension_platform_reliability','dimension_dependency_concentration'}
def indexed(p): return {key(q):(i,q) for i,q in enumerate(p['queries'],1)}
def head36(p): return {k:v for k,v in indexed(p).items() if v[0]<=36}
def describe(k,v,other):
    q=v[1]
    return dict(position=v[0],other_position=other.get(k,[None])[0],candidates=q['candidates'],target=q.get('decision_target'),kind=k[0],phrase=k[1],hard=q.get('decision_target') in fatal)
class Empty:
    def search(self,q):return []
    def read(self,h,parse):raise AssertionError('unexpected read in disabled-anchor offline collection')
mods=(pre12,pre13,current)
plans=[m.prepare_plan(s) for m in mods]
assert all(p['ledger_fingerprint']==fp for p in plans)
a,b,c=plans
assert all(len(indexed(p))==len(p['queries']) for p in plans)
def report(p,m):
    z=m.collect(p,Empty(),str,max_queries=36,max_anchors=0)
    assert z['attempted_queries']==min(36,len(p['queries']))
    assert [key(x) for x in z['search_cache']]==[key(x) for x in p['queries'][:36]]
    return dict(candidates=len(p['candidates']),questions=len(p['queries']),
                first36_unique=len(head36(p)),first36_candidates=len({n for _,q in head36(p).values() for n in q['candidates']}),
                first36_hard=sum(v[1].get('decision_target') in fatal for v in head36(p).values()),
                first36_hard_queries=[describe(k,v,{}) for k,v in head36(p).items() if v[1].get('decision_target') in fatal],
                free_only=sorted(x['name'] for x in p['candidates'] if x.get('free_anchor_only')),
                holds=p.get('candidate_holds'),deferrals=p.get('anchor_deferrals'),
                attempted=z['attempted_queries'],prepared=z['prepared_candidate_count'],readiness=z['decision_evidence_readiness'],
                next_prefix_unchanged=[key(q) for q in m.prepare_plan(s)['queries'][:36]]==[key(q) for q in p['queries'][:36]])
def diff(x,y):
    xx,yy=indexed(x),indexed(y); h,j=head36(x),head36(y)
    xm={q['name']:q for q in x['candidates']}; ym={q['name']:q for q in y['candidates']}
    return dict(first36_displaced=[describe(k,v,yy) for k,v in h.items() if k not in j],
                first36_added=[describe(k,v,xx) for k,v in j.items() if k not in h],
                full_lost=[describe(k,v,yy) for k,v in xx.items() if k not in yy],
                full_added=[describe(k,v,xx) for k,v in yy.items() if k not in xx],
                existing_candidate_changed=[n for n in xm if n in ym and xm[n]!=ym[n]],
                previous_candidate_relative_order_preserved=[n for n in xm if n in ym]==[n for n in ym if n in xm])
result=dict(ledger_fingerprint=fp,source_order=['pre12','pre13','current'],plans=[report(p,m) for p,m in zip(plans,mods)],
            pre13_current=diff(b,c),pre12_current=diff(a,c))
assert current.fingerprint(s)==fp
print(json.dumps(result,indent=2,sort_keys=True))
