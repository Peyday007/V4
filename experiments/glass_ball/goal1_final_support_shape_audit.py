"""Read-only replay of captured support shapes: python script.py <calls.jsonl> <exact investigation.py>. No market/model calls."""
import collections, hashlib, importlib.util, json, sys
from pathlib import Path
D=Path(__file__).parent
P=Path(sys.argv[1])
S=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(S.parent))
spec=importlib.util.spec_from_file_location('investigation_shape_audit',S);inv=importlib.util.module_from_spec(spec);spec.loader.exec_module(inv)
rows=[json.loads(l) for l in P.open()]
shape=collections.Counter();replays=collections.Counter();malformed=[]
def malformed_object(v):
    return set(v)!={'established','finding_ids','reads'} or not isinstance(v.get('established'),bool) or not isinstance(v.get('finding_ids'),list) or not all(isinstance(i,str) for i in v.get('finding_ids',[])) or not isinstance(v.get('reads'),str)
for n,x in enumerate(rows,1):
    try:d=json.loads(x['content'])
    except (ValueError,TypeError):shape['decode_failed']+=1;continue
    if not isinstance(d,dict):shape['nonobject_output']+=1;continue
    q=x['input']
    mode='patch' if 'previous_model' in q else ('full' if 'inputs' in d and ('contribution' in d or 'revenue' in d or 'direct_costs' in d) else None)
    if mode is None:continue
    k='support_updates' if mode=='patch' else 'support';shape[mode+'_outputs']+=1
    if k not in d:shape[mode+'_missing_support_map']+=1;continue
    s=d[k];shape[mode+'_present_support_map']+=1
    if not isinstance(s,dict):shape[mode+'_nonobject_support_map']+=1;continue
    for t,v in s.items():
        shape[mode+'_rows_total']+=1
        if t not in inv.TOPICS:shape[mode+'_unknown_rows']+=1;continue
        shape[mode+'_known_rows']+=1
        if not isinstance(v,dict):shape[mode+'_known_nonobject']+=1
        elif malformed_object(v):shape[mode+'_known_malformed_object']+=1
        else:shape[mode+'_known_valid_object']+=1
    f={v['id']:v for k in ('findings','new_findings','retained_cited_findings','other_retained_evidence') for v in q.get(k,[]) if isinstance(v,dict) and 'id' in v}
    if mode=='patch':
        try:model=inv.apply_model_patch(q['previous_model'],d)
        except (ValueError,KeyError,TypeError,AttributeError):replays['rejected_patch']+=1;continue
    else:model=d
    try:out=inv.support_of(model,list(f.values()));replays['successful_support_replays']+=1
    except Exception as e:replays['crashes']+=1;continue
    for t,v in s.items():
        if t not in inv.TOPICS:continue
        if not isinstance(v,dict) or malformed_object(v):
            result=out[t];replays['malformed_gate_false' if not result['established'] else 'malformed_gate_true']+=1
            malformed.append({'call':n,'gate':t,'result':result})
print(json.dumps({'authority':'CAPTURED_SUPPORT_SHAPE_AUDIT_NOT_EVIDENCE_ADMISSION_OR_QUALIFICATION',
    'calls_sha256':hashlib.sha256(P.read_bytes()).hexdigest(),'exact_audit_source_sha256':hashlib.sha256(S.read_bytes()).hexdigest(),
    'captured_calls':len(rows),'shape_counts':shape,'replay_counts':replays,'malformed_accepted_known_rows':malformed,
    'limitations':'No authenticated support inferred. False/absent support and legacy raw notes remain in original records; no remapping or new engineering required from this audit.'},sort_keys=True,indent=2))
