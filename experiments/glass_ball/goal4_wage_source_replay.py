"""Actual wrong-source wage correction chain, with unchanged acceptance gate."""
import argparse
import collections
import importlib.util
import json
from pathlib import Path

import investigation as inv
from goal4_coverage_replay import patch_call,evidence_packet
from goal4_payroll_replay import validate

def replay(path,baseline):
    calls=list(map(json.loads,(path/'calls.jsonl').open()))
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    held={f['id']:f for ds in book['dossiers'].values() for d in ds for f in d.get('findings',[])}
    counts=collections.Counter();wrong=[];paired=[];secs=0.
    for pos,c in enumerate(calls):
        if not patch_call(c):continue
        data=c['input']; answer=json.loads(c['content'])
        standing=book['standing'] if data['economic_profile']=='home_service' else None
        a=validate(data,answer,held,standing,baseline,payroll=True)
        b=validate(data,answer,held,standing,inv,payroll=True)
        if a!=b:raise ValueError('changed actual admission '+str(pos+1))
        counts[a[0]+'->'+b[0]]+=1
        if a[0]!='refused' or 'must cite a BLS wage finding' not in a[1]:continue
        findings=[held[i] for i in evidence_packet(data)]
        report=inv.wage_prompt_evidence(a[2],findings)
        name=a[1].split(' must cite',1)[0]
        if name not in {r['name'] for r in report['charged_wages_without_bls_citation']}:
            raise ValueError('diagnostic misses actual invalid wage source: '+str(pos+1))
        counts['wage_source_refusals']+=1;secs+=c['seconds']
        wrong.append({'line':pos+1,'input':name,'candidate':data['business']['business'],
                      'typed_wage_source_options':len(report['retained_wage_options']),
                      'cited_sources':next(r['cited_sources'] for r in report['charged_wages_without_bls_citation'] if r['name']==name)})
        # Exact same-frame next patch against same refused model and held
        # evidence, with the actual prior validation reason.
        for j,other in enumerate(calls[pos+1:],pos+1):
            if not patch_call(other) or other['input']['business']!=data['business']:continue
            d=other['input']
            if d['previous_model']==a[2] and d['validation_error']==a[1][:400] and evidence_packet(d)==evidence_packet(data) and d['searches_already_run']==data['searches_already_run']:
                paired.append({'earlier_line':pos+1,'retry_line':j+1,'seconds':other['seconds']})
            break
    return {'counts':counts,'actual_refused_call_aggregate_seconds':round(secs,2),'wrong_source_diagnostics':wrong,'exact_retry_pairs':paired,
            'exact_retry_aggregate_seconds':round(sum(x['seconds'] for x in paired),2),
            'limits':'Typed source mapping only; occupation applicability and new model response unproven. No actual time or call saving or qualification asserted.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path);p.add_argument('--baseline',type=Path,required=True)
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location('baseline_inv',a.baseline)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    print(json.dumps(replay(a.receipts,module),indent=2))
