"""Replay the actual rejected coverage deltas and unchanged acceptance result.
A provisional partial application is diagnostic only, never admitted.
"""
import argparse
import collections
import importlib.util
import json
from pathlib import Path

import investigation as inv
from goal4_payroll_replay import validate
from goal4_coverage_replay import evidence_packet, patch_call

def full_model(c):
    return 'Model the money in ONE job' in c['instruction']

def replay(path,before):
    calls=[json.loads(line) for line in (path/'calls.jsonl').open()]
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    held={f['id']:f for ds in book['dossiers'].values() for d in ds for f in d.get('findings',[])}
    counts=collections.Counter()
    paired=[]
    details=[]
    old_change=[]
    rejected_seconds=0.0
    for pos,c in enumerate(calls):
        if not patch_call(c):continue
        data=c['input'];raw=json.loads(c['content'])
        standing=book['standing'] if data['economic_profile']=='home_service' else None
        a=validate(data,raw,held,standing,before,payroll=True)
        b=validate(data,raw,held,standing,inv,payroll=True)
        counts[a[0]+'->'+b[0]]+=1
        if a!=b:old_change.append(pos+1)
        fixed,_=inv.normalize_home_service_patch(data['previous_model'],raw,standing)
        try:
            inv.apply_model_patch(data['previous_model'],fixed)
        except ValueError as e:
            if str(e)!='cover_updates contains an unknown category':continue
        else:
            continue
        ids=evidence_packet(data)
        f=[held[i] for i in ids]
        feedback=inv.rejected_coverage_diagnostic(data['previous_model'],fixed,f,standing)
        counts['real_malformed_coverage_responses']+=1
        rejected_seconds+=c['seconds']
        for field in ('provisional_validation_error','provisional_price_error','provisional_coverage_errors'):
            if feedback.get(field):counts[field]+=1
        if not feedback.get('provisional_validation_error'):
            counts['provisional_compute_no_error']+=1
        details.append({'line':pos+1,'candidate':data['business']['business'],
                        'invalid_keys':feedback.get('invalid_coverage_keys'),
                        'coverage_not_object':feedback['coverage_object_required'],
                        'provisional_errors':{k:v for k,v in feedback.items() if k.startswith('provisional_')}})
        # Only a next exact same-frame model/patch with unchanged search
        # history and identical retained evidence can be paired.
        for j,other in enumerate(calls[pos+1:],pos+1):
            if not(patch_call(other) or full_model(other)) or other['input'].get('business')!=data['business']:continue
            d=other['input']
            if d.get('searches_already_run')!=data.get('searches_already_run') or d.get('validation_error')!='cover_updates contains an unknown category':break
            if patch_call(other):
                if d.get('previous_model')!=data['previous_model'] or evidence_packet(d)!=ids:break
                kind='patch'
            else:
                common=('id','what','quote','low','high','unit','scope','url')
                mapped={x['id']:{k:x.get(k) for k in common} for x in d.get('findings',[])}
                if mapped!=ids:break
                kind='full_model'
            paired.append({'earlier_line':pos+1,'later_line':j+1,'later_kind':kind,'later_seconds':other['seconds']})
            counts['paired_next_'+kind]+=1
            break
    if old_change:raise ValueError('acceptance or calculation changed: '+str(old_change))
    return {'counts':counts,'rejected_call_aggregate_seconds':round(rejected_seconds,2),'paired_later_calls':paired,'paired_later_call_aggregate_seconds':round(sum(r['later_seconds'] for r in paired),2),
        'diagnostics':details,'limits':'Actual rejected outputs and validation diagnostics, not a new model reply, avoided call, qualification or paid wall-time saving.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    p.add_argument('--baseline-investigation',type=Path,required=True)
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location('baseline_investigation',a.baseline_investigation)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print(json.dumps(replay(a.receipts,module),indent=2))
