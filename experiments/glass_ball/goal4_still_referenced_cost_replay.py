"""Replay exact captured patches; no model or network calls."""
import copy, hashlib, json, sys
from pathlib import Path
import investigation as inv

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def run(calls_path,ledger_path):
    calls=[json.loads(l) for l in Path(calls_path).read_text().splitlines()]
    state=json.loads(Path(ledger_path).read_text())['investigations']
    rows=[]
    for i,r in enumerate(calls,1):
        p=r['input']; m=p.get('previous_model')
        if not isinstance(m,dict) or not isinstance(m.get('inputs'),list):continue
        original=digest([m,r['content']])
        row={'call':i,'applied':False}
        try:
            delta=json.loads(r['content'])
            standing=state['standing'] if p['economic_profile']=='home_service' else None
            normalized,_=inv.normalize_home_service_patch(m,delta,standing)
            base=inv.apply_model_patch(m,normalized)
        except (ValueError,TypeError,KeyError,AttributeError,SyntaxError) as exc:
            row['merge_refusal']=str(exc)
            rows.append(row);continue
        fixed,notes=inv.preserve_still_referenced_cost(m,normalized,base,standing)
        assert original==digest([m,r['content']])
        assert (fixed==base) == (not notes)
        if notes:
            assert len(notes)==1
            name=notes[0]['input']
            assert fixed['inputs'][:-1]==base['inputs']
            assert (fixed['inputs'][-1]['low'],fixed['inputs'][-1]['high'],fixed['inputs'][-1]['finding_ids'])==(None,None,[])
            assert all(fixed[k]==v for k,v in base.items() if k not in ('inputs','covers'))
            assert all(fixed['covers'][k]==v for k,v in base['covers'].items() if k!=notes[0]['category'])
            candidates=[k for k,ds in state['dossiers'].items() if any(z.get('frame')==p['business'] for z in ds)]
            assert len(candidates)==1,(i,candidates)
            held=[]
            for f in p['new_findings']+p['retained_cited_findings']+p['other_retained_evidence']:
                if 'source_kind' in f:held.append(f);continue
                matches={json.dumps(z,sort_keys=True):z for d in state['dossiers'][candidates[0]] for z in d.get('findings',[])
                         if z.get('id')==f['id'] and all(z.get(k)==v for k,v in f.items())}
                assert len(matches)==1,(i,f['id'],len(matches))
                held.append(next(iter(matches.values())))
            old=inv.patch_arithmetic_context(base,held,standing)
            new=inv.patch_arithmetic_context(fixed,held,standing)
            assert name in old['arithmetic_error'],(i,old)
            # Further source or structural refusals are permitted; if arithmetic
            # runs, the missing cost must remain unknown and no range may pass.
            if new['result'] is not None:
                assert name in new['result']['unknown'] and new['result']['worst'] is None,(i,new)
            retry={164:173,171:176}[i]
            rr=calls[retry-1]
            assert name in rr['input']['validation_error']
            row.update(applied=True,candidate=candidates[0],profile=p['economic_profile'],notes=notes,
                       prior_arithmetic_refusal=old['arithmetic_error'],revised_arithmetic_refusal=new['arithmetic_error'],
                       revised_unknown=new['result']['unknown'] if new['result'] is not None else None,
                       revised_conditional_ranges={k:new['result'].get(k) for k in ('best','middle','worst')} if new['result'] is not None else None,
                       held_findings=len(held),followup_call=retry,followup_seconds=rr['seconds'],
                       recorded_followup_delta=json.loads(rr['content']))
        rows.append(row)
    assert len(rows)==87 and {r['call'] for r in rows if r['applied']}=={164,171},rows
    return {'authority':'ACTUAL_CAPTURED_MERGE_REPAIR_NOT_COMMERCIAL_PROOF',
            'calls_sha256':hashlib.sha256(Path(calls_path).read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256(Path(ledger_path).read_bytes()).hexdigest(),
            'cases':len(rows),'changed':sum(r['applied'] for r in rows),
            'affected_followup_seconds':round(sum(r.get('followup_seconds',0) for r in rows),2),
            'measured_live_savings':None,'qualification_proven':False,'rows':rows}
if __name__=='__main__':
    print(json.dumps(run(*sys.argv[1:]),indent=2,sort_keys=True))
