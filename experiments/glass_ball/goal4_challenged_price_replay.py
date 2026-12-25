"""Replay captured only; a buyer proxy is neither qualification nor rejection.
No network calls, ledger changes, or claim of measured live savings."""
import argparse
import collections
import importlib.util
import json
from pathlib import Path

import investigation as inv
from goal4_payroll_replay import validate
from goal4_coverage_replay import evidence_packet, patch_call


def replay(path, baseline):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    index=collections.defaultdict(list)
    for ds in book['dossiers'].values():
        for dossier in ds:
            for f in dossier.get('findings',[]):
                index[f['id']].append(f)
    calls=[json.loads(line) for line in (path/'calls.jsonl').open()]
    counts=collections.Counter()
    changes=[]
    for pos,c in enumerate(calls):
        if not patch_call(c):continue
        d=c['input']
        raw=json.loads(c['content'])
        standing=book['standing'] if d['economic_profile']=='home_service' else None
        held={}
        for key in ('new_findings','retained_cited_findings','other_retained_evidence'):
            for f in d[key]:
                matches={json.dumps(h,sort_keys=True):h for h in index[f['id']]
                         if all(h.get(k)==v for k,v in f.items())}
                if not matches:
                    raise AssertionError(('captured finding missing',pos+1,f['id']))
                # Other metadata may vary across historical investigations;
                # the fields used by these validators must be identical.
                signatures={(v.get('source_kind'),v.get('basis'),v.get('supports')) for v in matches.values()}
                if len(signatures)!=1:
                    raise AssertionError(('ambiguous validation metadata',pos+1,f['id']))
                held[f['id']]=next(iter(matches.values()))
        before=validate(d,raw,held,standing,baseline,payroll=True)
        findings=[held[f['id']] for key in ('new_findings','retained_cited_findings','other_retained_evidence') for f in d[key]]
        fixed, receipts=inv.preserve_challenged_price_proxy(d['previous_model'],raw,d.get('correct_these'),findings,d['business']['customer']) if standing else (raw,[])
        after=validate(d,fixed,held,standing,inv,payroll=True)
        counts[before[0]+'->'+after[0]]+=1
        if not receipts:
            if before!=after:raise AssertionError(('unrelated change',pos+1))
            continue
        if before[0]!='refused' or after[0]!='accepted' or not inv.anothers_price(after[2],findings,d['business']['customer']):
            raise AssertionError(('proxy correction did not preserve scope/validation',pos+1))
        # Compare exact visible retained evidence to immutable ledger. No
        # inferred or substitute evidence, and no original receipt mutation.
        packet=evidence_packet(d)
        if any(any(v!=held[k].get(field) for field,v in row.items()) for k,row in packet.items()):
            raise AssertionError(('source packet mismatch',pos+1))
        item={'line':pos+1,'business':d['business']['business'],'prior_error':before[1],
              'repair':receipts,'recomputed_price':after[1]['known'].get(receipts[0]['input']),
              'wrong_buyer':True}
        for j,n in enumerate(calls[pos+1:],pos+1):
            if not patch_call(n) or n['input'].get('business')!=d['business']:continue
            nd=n['input']
            if (nd.get('previous_model')!=before[2] or nd.get('validation_error')!=before[1][:400]
                or evidence_packet(nd)!=packet or nd.get('searches_already_run')!=d.get('searches_already_run')
                or nd.get('correct_these')!=d.get('correct_these')):break
            nr=validate(nd,json.loads(n['content']),held,standing,inv,payroll=True)
            item['exact_next_retry']={'line':j+1,'seconds':n['seconds'],'same_recomputed_result':after[:2]==nr[:2],
                                     'historical_retry_result':nr[0]}
            break
        changes.append(item)
    return {'counts':counts,'changed':changes,
            'exact_same_result_retry_seconds':round(sum(x['exact_next_retry']['seconds'] for x in changes if x.get('exact_next_retry',{}).get('same_recomputed_result')),2),
            'limits':'Captured delta validation only; proxy price is not the buyer price. No new commercial grade, live latency, or inference savings demonstrated.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    p.add_argument('--baseline',type=Path,required=True)
    args=p.parse_args()
    spec=importlib.util.spec_from_file_location('baseline_inv',args.baseline)
    baseline=importlib.util.module_from_spec(spec); spec.loader.exec_module(baseline)
    print(json.dumps(replay(args.receipts,baseline),indent=2))
