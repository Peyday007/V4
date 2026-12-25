"""Actual suffix dossier replay of challenged arithmetic-base selection.

This is selection of a stored model, not replayed future commercial verdicts.
No historical receipt is edited and no source/model is queried.
"""
import argparse
import collections
import importlib.util
import json
from pathlib import Path
import investigation as inv
from goal4_read_funnel_replay import match_cohort

def replay(path,baseline):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    rows=json.loads((path/'investigations.json').read_text())
    matched,_=match_cohort(book,rows)
    counts=collections.Counter();changes=[]
    for name,ds in matched.items():
        all_d=book['dossiers'][name]
        for d in ds:
            i=all_d.index(d);prior=all_d[:i]
            held={f['id']:f for old in prior for f in old.get('findings',[])}
            is_general=d.get('economic_profile')=='transaction_specific'
            standing=None if is_general else book['standing']
            compatible=[x for x in prior if x.get('economic_profile')=='transaction_specific'] if is_general else inv.compatible_dossiers(book['candidates'][name],prior)
            a=baseline.best_earlier(compatible,held,standing)
            b=inv.best_earlier(compatible,held,standing)
            counts['actual_investigation_input_histories']+=1
            if a==b:
                counts['identical_base']+=1;continue
            if a and b and {k:v for k,v in b.items() if k!='preserved_challenge_uncertainty'}==a:
                counts['identical_base_with_lineage_receipt']+=1;continue
            if not(a and b and b.get('preserved_challenge_uncertainty') and a['result'].get('middle') is not None and b['result'].get('middle') is None):
                raise ValueError('unexpected selection change: '+name+' '+str(i))
            latest=next(x for x in compatible if x.get('finished_at')==b['finished_at'])
            exact_continues=(d.get('continues') or {}).get('finished_at')==a['finished_at']
            counts['corrected_unknown_preserved']+=1
            counts['historically_confirmed_old_base']+=int(exact_continues)
            changes.append({'candidate':name,'dossier':i,'old_selected_finished_at':a['finished_at'],
                            'old_selected_middle':a['result']['middle'],'new_selected_finished_at':b['finished_at'],
                            'new_unknowns':b['result']['unknown'],'new_objection_count':len(b['objections']),
                            'selected_correction_count':len(latest.get('corrections',[])),
                            'actual_continues_matches_old_selection':exact_continues,
                            'historical_later_verdict_not_recomputed':d['verdict']})
    return {'counts':counts,'changed':changes,'limits':'Current arithmetic validation of actual stored histories; no prospective model response, verdict, time or qualification result inferred.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path);p.add_argument('--baseline',type=Path,required=True)
    a=p.parse_args()
    spec=importlib.util.spec_from_file_location('baseline_inv',a.baseline)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    print(json.dumps(replay(a.receipts,module),indent=2))
