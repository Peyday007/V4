"""Pair actual paid patch captures against the exact prior and projected shape.
No source/model I/O; only receipt-bound evidence, no qualification assertion.
"""
import argparse
import collections
import json
from pathlib import Path
import investigation as inv
from goal4_payroll_replay import validate
from goal4_coverage_replay import patch_call, evidence_packet

def replay(path,impl=inv):
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    index=collections.defaultdict(list)
    for ds in ledger['dossiers'].values():
        for d in ds:
            for f in d.get('findings',[]):index[f['id']].append(f)
    calls=[json.loads(l) for l in (path/'calls.jsonl').open()]
    changes=[];transitions=collections.Counter();unparseable=0
    for line,call in enumerate(calls,1):
        if not patch_call(call):continue
        d=call['input']
        try:raw=json.loads(call['content'])
        except (TypeError,ValueError):
            unparseable+=1;continue
        standing=ledger['standing'] if d['economic_profile']=='home_service' else None
        held={}
        for group in ('new_findings','retained_cited_findings','other_retained_evidence'):
            for f in d[group]:
                matched=[x for x in index[f['id']] if all(x.get(k)==v for k,v in f.items())]
                if not matched or len({(h.get('basis'),h.get('source_kind'),h.get('supports'),h.get('unit')) for h in matched})!=1:
                    raise AssertionError(('unbound finding',line,f['id']))
                held[f['id']]=matched[0]
        projected,receipts=inv.preserve_derived_charge_removal(d['previous_model'],raw,d.get('previous_result'),d.get('correct_these'),standing)
        old=validate(d,raw,held,standing,impl,payroll=True)
        new=validate(d,projected,held,standing,impl,payroll=True)
        transitions[old[0]+'->'+new[0]]+=1
        if not receipts:
            assert old==new,('unrelated change',line);continue
        assert old[:2]==('refused','input_remove must name existing inputs'),old
        assert new[0]=='accepted',new
        note=receipts[0]
        assert new[1]['known'][note['unapplied_removal']]==note['retained_automatic_bounds']
        assert new[2]['support']==d['previous_model']['support']
        assert new[2]['direct_costs']==d['previous_model']['direct_costs']
        item={'line':line,'charge':note['unapplied_removal'],'bounds':note['retained_automatic_bounds'],
              'old_error':old[1],'result_unknown':new[1]['unknown'],'result_partial_middle':new[1]['middle'],
              'charge_retained':True,'unapplied_objection_retained':True,'no_support_change':True}
        # Match actual next correction only when input lineage, error and
        # retained evidence are exactly the same. A full reconstruction is
        # separately identified; we do not claim same-result savings.
        for j,retry in enumerate(calls[line:],line+1):
            r=retry.get('input',{})
            if r.get('business')!=d['business'] or not (patch_call(retry) or 'findings' in r and 'validation_error' in r):continue
            if r.get('validation_error')==old[1] and r.get('searches_already_run')==d.get('searches_already_run'):
                if patch_call(retry) and (r.get('previous_model')!=d['previous_model'] or r.get('correct_these')!=d.get('correct_these') or evidence_packet(r)!=evidence_packet(d)):break
                if not patch_call(retry):
                    keys=('id','what','quote','low','high','unit','scope','url')
                    if {f['id']:{k:f.get(k) for k in keys} for f in r.get('findings',[])}!=evidence_packet(d):break
                item['next_recorded_shape_retry']={'line':j,'seconds':retry['seconds'],'kind':'patch' if patch_call(retry) else 'full_reconstruction'}
            break
        changes.append(item)
    return {'transitions':transitions,'unparseable':unparseable,'changes':changes,
            'authority':'REPLAY_ONLY; unchanged arithmetic and evidence gates; no measured wall-time or qualified candidate.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    a=p.parse_args()
    print(json.dumps(replay(a.receipts),indent=2))
