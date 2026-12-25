"""Paired replay of actual captured general-model patch refusals; no I/O to sources or models."""
import argparse
import collections
import json
from pathlib import Path

import investigation as inv
from goal4_payroll_replay import validate
from goal4_coverage_replay import patch_call, evidence_packet


def replay(path):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    index=collections.defaultdict(list)
    for ds in book['dossiers'].values():
        for d in ds:
            for f in d.get('findings',[]): index[f['id']].append(f)
    calls=[json.loads(l) for l in (path/'calls.jsonl').open()]
    transitions=collections.Counter(); repaired=[]
    for line,call in enumerate(calls,1):
        if not patch_call(call):continue
        d=call['input']; raw=json.loads(call['content'])
        standing=book['standing'] if d['economic_profile']=='home_service' else None
        held={}
        for group in ('new_findings','retained_cited_findings','other_retained_evidence'):
            for f in d[group]:
                matches=[h for h in index[f['id']] if all(h.get(k)==v for k,v in f.items())]
                if not matches or len({(h.get('basis'),h.get('source_kind'),h.get('supports'),h.get('unit')) for h in matches})!=1:
                    raise AssertionError(('unbound finding',line,f['id']))
                held[f['id']]=matches[0]
        old=validate(d,raw,held,standing,inv,payroll=True)
        clean,notes=inv.retain_unallocated_period_fee_annotation(d['previous_model'],raw,list(held.values())) if standing is None else (raw,[])
        new=validate(d,clean,held,standing,inv,payroll=True)
        transitions[old[0]+'->'+new[0]]+=1
        if not notes:
            assert old==new, ('unrelated change',line)
            continue
        assert old[:2]==('refused','support_updates contains an unknown category'),old
        assert new[0]=='accepted',new
        assert new[2]['support']==d['previous_model']['support']
        unknown=notes[0]['unknown_cost']
        assert unknown in new[1]['unknown']
        assert all(not x['established'] for x in inv.support_of(new[2],list(held.values())).values())
        item={'line':line,'source_id':notes[0]['source_id'],'old_error':old[1],
              'unknown_cost':unknown,'new_known':new[1]['known'],'new_unknown':new[1]['unknown'],
              'new_support_established':0}
        for j,retry in enumerate(calls[line:],line+1):
            if not patch_call(retry) or retry['input']['business']!=d['business']:continue
            r=retry['input']
            if (r.get('previous_model')!=d['previous_model'] or r.get('validation_error')!=old[1]
                or evidence_packet(r)!=evidence_packet(d) or r.get('searches_already_run')!=d.get('searches_already_run')
                or r.get('correct_these')!=d.get('correct_these')):break
            rr=validate(r,json.loads(retry['content']),held,standing,inv,payroll=True)
            item['matched_retry']={'line':j,'seconds':retry['seconds'],'result':rr[0],
                'known_fee':rr[1].get('known',{}).get(unknown) if rr[0]=='accepted' else None,
                'same_numeric_result':rr[:2]==new[:2]}
            break
        repaired.append(item)
    return {'transitions':transitions,'repairs':repaired,
            'limits':'Historical aggregate retry duration only; no measured live savings, independent qualification or retrospective ledger changes.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    a=p.parse_args()
    print(json.dumps(replay(a.receipts),indent=2))
