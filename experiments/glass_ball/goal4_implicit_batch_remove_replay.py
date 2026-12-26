"""Paired recorded patch replay of exact implicit charge removal boundary."""
import copy,hashlib,importlib.util,json,sys
from pathlib import Path
import investigation as inv
def load(p):
    s=importlib.util.spec_from_file_location('prior_inv',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def run(calls_path,ledger_path,prior_path):
    old=load(prior_path)
    state=json.loads(Path(ledger_path).read_text())['investigations']
    calls=[json.loads(l) for l in Path(calls_path).read_text().splitlines()]
    rows=[]
    for i,r in enumerate(calls,1):
        q=r['input'];m=q.get('previous_model')
        if not isinstance(m,dict) or not isinstance(m.get('inputs'),list):continue
        row={'call':i,'changed':False}
        try:delta=json.loads(r['content'])
        except (TypeError,ValueError):
            rows.append(row);continue
        standing=state['standing'] if q['economic_profile']=='home_service' else None
        candidates=[k for k,ds in state['dossiers'].items() if any(d.get('frame')==q['business'] for d in ds)]
        assert len(candidates)==1,(i,candidates)
        held=[]
        for f in q['new_findings']+q['retained_cited_findings']+q['other_retained_evidence']:
            if 'source_kind' in f:held.append(f);continue
            matches={json.dumps(z,sort_keys=True):z for d in state['dossiers'][candidates[0]] for z in d.get('findings',[])
                     if z.get('id')==f['id'] and all(z.get(k)==v for k,v in f.items())}
            assert len(matches)==1,(i,f['id'],len(matches))
            held.append(next(iter(matches.values())))
        context=inv.patch_arithmetic_context(m,held,standing)
        before=copy.deepcopy((m,delta,context,q.get('correct_these')))
        args=(m,delta,context['result'],q.get('correct_these'),standing)
        a,b=old.preserve_derived_charge_removal(*args),inv.preserve_derived_charge_removal(*args)
        assert before==(m,delta,context,q.get('correct_these'))
        if a!=b:
            assert i==182 and a==(delta,[])
            patched,notes=b
            assert patched==dict(delta,input_remove=[]) and len(notes)==2
            try:inv.apply_model_patch(m,delta)
            except ValueError as e:assert str(e)=='input_remove must name existing inputs';row['original_refusal']=str(e)
            else:raise AssertionError('original patch did not refuse')
            merged=inv.apply_model_patch(m,patched)
            after=inv.patch_arithmetic_context(merged,held,standing)
            if after['result'] is not None:
                for note in notes:
                    name=note['unapplied_removal']
                    assert after['result']['known'][name]==note['retained_automatic_bounds']
                    assert after['result']['overheads'][name]==context['result']['overheads'][name]
            retry=calls[186]
            assert retry['input']['business']==q['business'] and retry['input']['validation_error']==row['original_refusal']
            row.update(changed=True,candidate=candidates[0],notes=notes,held_findings=len(held),
                       next_call=187,next_seconds=retry['seconds'],
                       revised_arithmetic_refusal=after['arithmetic_error'],
                       revised_unknown=after['result']['unknown'] if after['result'] else None,
                       revised_assumed=after['result']['assumed'] if after['result'] else None,
                       revised_conditional_ranges={k:after['result'].get(k) for k in ('best','middle','worst')} if after['result'] else None)
        rows.append(row)
    assert len(rows)==87 and {r['call'] for r in rows if r['changed']}=={182}
    return {'authority':'CAPTURED_PATCH_REPLAY_NOT_COMMERCIAL_PROOF','cases':len(rows),'changed':1,
            'affected_followup_seconds':29.27,'measured_live_savings':None,'qualification_proven':False,
            'calls_sha256':hashlib.sha256(Path(calls_path).read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256(Path(ledger_path).read_bytes()).hexdigest(),'rows':rows}
if __name__=='__main__':print(json.dumps(run(*sys.argv[1:]),indent=2,sort_keys=True))
