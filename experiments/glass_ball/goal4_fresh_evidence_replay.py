"""Replay the exact actual spray-foam arithmetic update before challenge.

No inference, market action, changed historical verdict, or scope certification.
Requires the unmodified retained V5 artifact 17809315724.
"""
import argparse
import json
from pathlib import Path
import investigation as inv
from goal4_read_funnel_replay import match_cohort

def replay(p):
    book=json.loads((p/'public-research-state.json').read_text())['investigations']
    rows=json.loads((p/'investigations.json').read_text())
    matched,_=match_cohort(book,rows)
    fallback=[(n,book['dossiers'][n].index(d)) for n,ds in matched.items() for d in ds if d.get('kept_the_earlier_sum')]
    assert fallback==[('spray_foam_insulation',8)], fallback
    ds=book['dossiers']['spray_foam_insulation'];d=ds[8]
    held={f['id']:f for x in ds[:9] for f in x.get('findings',[])}
    fresh={f['id'] for f in d['findings']}
    captures=[]
    for line,raw in enumerate((p/'calls.jsonl').open(),1):
        c=json.loads(raw); data=c.get('input') or {}
        if (data.get('business')==d['frame'] and isinstance(data.get('previous_model'),dict) and
                {f['id'] for f in data.get('new_findings',[])}==fresh and not data.get('correct_these')):
            captures.append((line,c))
    assert len(captures)==1, [line for line,_ in captures]
    line,c=captures[0]
    old=c['input']['previous_model']
    base_result=inv.compute(old,list(held.values()),standing=book['standing'])
    assert base_result==c['input']['previous_result']
    delta,repairs=inv.normalize_home_service_patch(old,json.loads(c['content']),book['standing'])
    updated=inv.apply_model_patch(old,delta)
    result=inv.compute(updated,list(held.values()),standing=book['standing'])
    assert result==d['rounds'][0]['result'] and not inv.uncovered(updated,result)
    base={'model':old,'result':base_result,'finished_at':d['continues']['finished_at']}
    assert base_result['middle'] is not None and result.get('middle') is None
    _,chosen,receipt=inv.round_result(base,updated,result,list(held.values()),fresh)
    assert chosen==result and 'preserved_new_evidence' in receipt
    _,uncited_control,control_receipt=inv.round_result(base,updated,result,list(held.values()),set())
    assert uncited_control==base_result and control_receipt=={'kept_the_earlier_sum':True}
    revised={'model':updated,'result':result,'finished_at':'controlled-replay','findings':d['findings'],**receipt}
    revisit=inv.best_earlier([base,revised],held,book['standing'])
    assert revisit['finished_at']=='controlled-replay'
    return {'matched_actual_investigations':len(rows),'historical_same_run_fallbacks':fallback,
            'exact_capture_line':line,'historical_fallback_middle':base_result['middle'],
            'actual_round_unknowns':result['unknown'],'actual_round_ceiling_before_unknown_costs':result.get('ceiling_before_unknown_costs'),
            'selected_arithmetic_receipt':receipt,'revisit_preserves_new_evidence':revisit['preserved_new_evidence_uncertainty'],
            'historical_final_verdict_unchanged':d['verdict'],'control_without_fresh_ids_preserves_earlier_sum':True,
            'limitations':'Actual captured patch replay before challenge. Residential price is a proxy, not a proven commercial buyer price. No new verdict, future answer, qualification or speed claim.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('receipts',type=Path)
    print(json.dumps(replay(parser.parse_args().receipts),indent=2))
