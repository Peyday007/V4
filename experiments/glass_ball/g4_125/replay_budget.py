import before,after,json,hashlib,copy
from pathlib import Path
from collections import Counter
s=json.loads(Path('public-research-state.json').read_text())
fp=before.fingerprint(s)
a,b=before.prepare_plan(s),after.prepare_plan(s)
assert fp==after.fingerprint(s)==a['ledger_fingerprint']==b['ledger_fingerprint']
key=lambda q:(q['kind'],q['phrase'].lower())
aall={key(q):(i,q) for i,q in enumerate(a['queries'],1)}
ball={key(q):(i,q) for i,q in enumerate(b['queries'],1)}
a36={k:v for k,v in aall.items() if v[0]<=36}
b36={k:v for k,v in ball.items() if v[0]<=36}
# New questions and displaced existing questions, with all-plan positions.
row=lambda k,v,other:dict(position=v[0],new_position=other.get(k,[None])[0],candidates=v[1]['candidates'],kind=k[0],phrase=v[1]['phrase'],target=v[1].get('decision_target'),to_learn=v[1].get('to_learn'))
new=[row(k,v,aall) for k,v in b36.items() if k not in a36]
displaced=[row(k,v,ball) for k,v in a36.items() if k not in b36]
am={c['name']:c for c in a['candidates']}
bm={c['name']:c for c in b['candidates']}
newnames=list(bm.keys()-am.keys())
# Exact preexisting candidate objects including retained findings and economics are unchanged.
changed=[n for n,c in am.items() if c!=bm.get(n)]
assert not changed,changed
assert set(aall)<=set(ball)
assert [c['name'] for c in a['candidates']]==[c['name'] for c in b['candidates'] if c['name'] in am]
assert all(n in bm and bm[n]['free_anchor_only'] and len(bm[n]['queries'])==1 and not bm[n]['price_page'] and not bm[n]['retained_findings'] for n in newnames)
# Controlled transport-only diagnostic, no network.
class Empty:
 def search(self,q):return []
ca=before.collect(a,Empty(),str,max_queries=36,max_anchors=0)
cb=after.collect(b,Empty(),str,max_queries=36,max_anchors=0)
assert fp==after.fingerprint(s)
def gate(plan):
 return {k:plan[k] for k in ('decision_evidence_readiness','decision_evidence_ready_candidate_count','prepared_candidate_count','transport_ready_candidate_count','authority')}
out={'ledger_fingerprint':fp,'candidate_count_before_after':[len(am),len(bm)],'query_count_before_after':[len(aall),len(ball)],'first36_unique_before_after':[len(a36),len(b36)],'first36_candidate_count_before_after':[len({n for _,q in a36.values() for n in q['candidates']}),len({n for _,q in b36.values() for n in q['candidates']})],'new':new,'displaced':displaced,'full_query_loss':len(set(aall)-set(ball)),'existing_candidate_objects_changed':changed,'new_free_only':sorted(newnames),'deferrals':b.get('anchor_deferrals'),'preparation_gate_before_after':[gate(a),gate(b)],'controlled_empty_collection_gate_before_after':[gate(ca),gate(cb)],'attempted_queries_before_after':[ca['attempted_queries'],cb['attempted_queries']]}
print(json.dumps(out,indent=2,sort_keys=True))
