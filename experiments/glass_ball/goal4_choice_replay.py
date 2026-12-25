"""Exact historical allocation replay, not a simulated new-model response.

Join each recorded chooser prompt to its unique persisted decision and the
actual investigated cohort. Project ONLY valid historical unreserved choices
onto the new packet-local IDs to check dispatch invariance. Invalid history
remains unresolved, not replaced by an invented ranking. No network or model.
"""
import argparse
import collections
import json
from pathlib import Path

import investigation as inv
from goal4_read_funnel_replay import match_cohort

def replay(path):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    cohort,_=match_cohort(book,json.loads((path/'investigations.json').read_text()))
    counts=collections.Counter()
    timings=collections.Counter()
    fallback=[]
    rows=[]
    for line,raw in enumerate((path/'calls.jsonl').open(),1):
        call=json.loads(raw)
        if 'You direct commercial research with limited time' not in call['instruction']:
            continue
        counts['chooser_calls']+=1
        timings['chooser_aggregate_seconds']+=call['seconds']
        data=call['input']
        names=[r['name'] for r in data['candidates']]
        settled={r['name'] for r in data['settled']}
        if len(names)!=len(set(names)) or set(names)&settled:
            raise ValueError('historical choice identity conflict')
        matches=[(i,d) for i,d in enumerate(book['decisions']) if d.get('eligible')==sorted(names)]
        if len(matches)!=1:
            raise ValueError(f'chooser receipt {line} has {len(matches)} exact matches')
        at,decision=matches[0]
        reserved=decision.get('reserved_prior_evidence',[])
        if len(reserved)!=len(set(reserved)) or not set(reserved)<=set(names):
            raise ValueError('historical reserved identity conflict')
        counts['exact_decisions']+=1
        counts['requested_slots']+=data['choose']
        counts['reserved_slots']+=len(reserved)
        options={f'c{i}':{'name':n} for i,n in enumerate((n for n in names if n not in reserved),1)}
        key={r['name']:k for k,r in options.items()}
        projected=[]
        old_valid=[]
        invalid=collections.Counter()
        for j,r in enumerate(json.loads(call['content'])['chosen']):
            counts['model_returned_rows']+=1
            n=r['name']
            if n in names:
                old_valid.append(n)
            if n in key:
                counts['selectable_unreserved_rows']+=1
            else:
                category='reserved' if n in reserved else 'settled_or_busy' if n in settled else 'unknown'
                invalid[category]+=1
                counts['invalid_'+category]+=1
            # Translate actual historical exact identity only. The model did
            # not see this new packet and no new selection is being asserted.
            projected.append(dict(r,choice_id=key.get(n,f'not-selectable-{j}')))
        old=list(dict.fromkeys(reserved+old_valid))[:data['choose']]
        actual=[r['name'] for r in decision['chosen']]
        if actual!=(old or sorted(names)[:data['choose']]):
            raise ValueError('historical allocation does not reproduce: '+str(line))
        accepted,bad=inv.decode_choices({'chosen':projected},options,min(data['choose']-len(reserved),len(options)))
        routed=reserved+[r['name'] for r in accepted]
        counts['routed_historical_accepted_slots']+=len(routed)
        counts['original_dispatched_slots']+=len(actual)
        if routed!=old:
            raise ValueError('changed valid historical choice')
        if invalid:
            counts['calls_with_invalid_rows']+=1
        rows.append({'line':line,'valid_unreserved':sum(r['name'] in key for r in json.loads(call['content'])['chosen']),
                     'invalid':dict(invalid),'original_dispatched':len(actual),'exact_valid_projection':len(routed)})
        if not old:
            counts['alphabetical_fallback_calls']+=1
            counts['alphabetical_fallback_slots']+=len(actual)
            # Check actual retained investigation starts between this scheduling
            # decision and the next ledger decision; do not assign later cases.
            next_at=book['decisions'][at+1]['at'] if at+1<len(book['decisions']) else '9999'
            for n in actual:
                ds=[d for d in cohort.get(n,[]) if decision['at']<=d.get('started_at','')<next_at]
                if len(ds)!=1:
                    counts['fallback_dossier_unmatched']+=1
                    continue
                d=ds[0]
                w=d.get('work_receipt') or {}
                counts['fallback_dossiers_matched']+=1
                for k in ('full_model_calls','patch_calls','challenge_calls','new_findings'):
                    counts['fallback_dossier_'+k]+=w.get(k,0)
                fallback.append({'line':line,'name':n,'verdict':d['verdict'],'started_at':d['started_at'],
                    'reason':d['reason'],'work_receipt':{k:w.get(k) for k in ('full_model_calls','patch_calls','challenge_calls','new_findings','decision_changed')}})
    return {'counts':counts,'chooser_aggregate_seconds':round(timings['chooser_aggregate_seconds'],2),
        'calls':rows,'alphabetical_fallback_dossiers':fallback,
        'limits':'Projection preserves exactly the historical valid choices, not prospective choices or elapsed savings. Fallback dossiers remain eligible for future evidence-backed choice. No independent qualification established.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    print(json.dumps(replay(p.parse_args().receipts),indent=2))
