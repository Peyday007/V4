"""Paired actual outputs through exact run source and representation-only projection.

No inference, retrieval, or commercial certification. Replay the existing
general-model coverage and compute boundaries, not alternate model answers.
"""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def outcome(inv,m,findings,changed):
    repairs=[]
    if changed:
        m,repairs=inv.normalize_general_coverage_shape(m,findings)
    try:
        e=inv.uncovered_general(m,findings)
        if e:return 'REFUSED',e,repairs
        m=dict(m,contribution=f"({m['revenue']}) - ({m['direct_costs']})")
        return 'COMPUTED',inv.compute(m,findings,standing=None),repairs
    except (TypeError,ValueError,KeyError,AttributeError) as e:
        return 'REFUSED',str(e),repairs

def replay(root,old,new):
    path=root/'calls.jsonl'
    calls=[json.loads(x) for x in path.read_text().splitlines()]
    ledger=root/'public-research-state.json'
    book=json.loads(ledger.read_text())['investigations']
    held={f['id']:f for ds in book['dossiers'].values() for d in ds for f in d.get('findings',[])}
    counts=Counter(); all_sec=Counter(); changed=[]; old_diagnostics=[]; retries=[]
    for i,c in enumerate(calls,1):
        d=c['input']; patch='previous_model' in d
        if patch: category='patch'
        elif 'page' in d or 'retained_claims' in d:category='read'
        elif 'computed' in d:category='challenge'
        elif 'findings' in d:category='construction'
        else:category='other'
        all_sec[category]+=c['seconds'];counts['call_'+category]+=1
        is_general=(patch and d.get('economic_profile')=='transaction_specific') or (
            category=='construction' and 'Calculate ONE concrete unit' in c['instruction'])
        if not is_general:continue
        counts['general_outputs']+=1
        packet=[f for k in ('new_findings','retained_cited_findings','other_retained_evidence','findings') for f in d.get(k,[])]
        ids={f['id'] for f in packet}
        if not ids<=held.keys():raise AssertionError((i,ids-held.keys()))
        fs=[held[k] for k in sorted(ids)]
        # Every recorded visible source field available in the source packet
        # remains unchanged; do not convert retained-cited scope into new facts.
        for f in packet:
            for k in ('quote','low','high','url'):
                if k in f and f[k]!=held[f['id']].get(k):raise AssertionError((i,f['id'],k))
        try:
            raw=json.loads(c['content'])
            model=old.apply_model_patch(d['previous_model'],raw) if patch else raw
        except (ValueError,TypeError,KeyError,AttributeError):
            counts['invalid_merge_unchanged']+=1;continue
        a=outcome(old,model,fs,False);b=outcome(new,model,fs,True)
        counts[a[0]+'->'+b[0]]+=1
        if a[:2]!=b[:2] or b[2]:
            if a[0]=='COMPUTED':assert a[:2]==b[:2],(i,a,b)
            changed.append({'call':i,'candidate':d['business']['business'],'before':a[:2],
                'after':b[:2],'shape_repairs':b[2],'aggregate_seconds':c['seconds']})
        if a[0]=='REFUSED' and a[1]=="unhashable type: 'dict'":
            assert b[1]!="unhashable type: 'dict'"
            old_diagnostics.append(i)
        if patch and d.get('validation_error')=="unhashable type: 'dict'":
            retries.append({'call':i,'candidate':d['business']['business'],'seconds':c['seconds']})
    return {'authority':'EXACT_ACTUAL_CAPTURED_GENERAL_COVERAGE_AND_COMPUTE_REPLAY_NOT_COMMERCIAL_PROOF',
        'calls_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'ledger_sha256':hashlib.sha256(ledger.read_bytes()).hexdigest(),
        'counts':dict(counts),'aggregate_call_seconds':{k:round(v,2) for k,v in all_sec.items()},
        'changed':changed,'unhashable_refused_output_calls':old_diagnostics,'recorded_unhashable_retry_calls':retries,
        'recorded_unhashable_retry_seconds':round(sum(r['seconds'] for r in retries),2),
        'limits':'No prospective avoided call, wall-time, source truth, model judgment or qualification asserted. Direct reason-object shape means only the original model assertion and exact cited IDs, not a proved legal or cost waiver.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('receipts',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--projected',type=Path,required=True)
    a=p.parse_args();sys.path.insert(0,str(a.baseline.parent))
    print(json.dumps(replay(a.receipts,load(a.baseline,'old'),load(a.projected,'new')),indent=2))
