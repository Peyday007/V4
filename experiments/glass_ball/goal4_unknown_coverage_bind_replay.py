"""Paired exact captured previous and merged patch coverage replay. No model calls."""
import copy, hashlib, json, sys
from pathlib import Path
import investigation as inv
from goal4_implicit_batch_remove_replay import load

def run(calls_path, ledger_path, prior_path):
    old = load(prior_path)
    state = json.loads(Path(ledger_path).read_text())['investigations']
    calls = [json.loads(l) for l in Path(calls_path).read_text().splitlines()]
    rows = []
    def checked(model, held):
        model, _ = old.normalize_general_coverage_shape(copy.deepcopy(model), held)
        fixed, notes = inv.normalize_explicit_unknown_coverage(model)
        before, after = old.uncovered_general(model, held), inv.uncovered_general(fixed, held)
        # The helper may remove ONLY the missing coverage error for an explicit
        # unknown in that same category. All arithmetic and source data unchanged.
        if notes:
            assert {k:v for k,v in model.items() if k != 'covers'} == {k:v for k,v in fixed.items() if k != 'covers'}
            expected = '; '.join(x for x in (before or '').split('; ')
                                 if x.split(': ')[0] not in {n['category'] for n in notes}) or None
            assert after == expected, (before, after, expected)
            arithmetic_before = old.patch_arithmetic_context(model, held, None)
            arithmetic_after = inv.patch_arithmetic_context(fixed, held, None)
            assert arithmetic_before == arithmetic_after
            return {'before':before,'after':after,'notes':notes,
                    'unknown':(arithmetic_after['result'] or {}).get('unknown'),
                    'middle':(arithmetic_after['result'] or {}).get('middle'),
                    'arithmetic_refusal':arithmetic_after['arithmetic_error']}
        assert before == after and fixed == model
        return None
    for i,r in enumerate(calls,1):
        q=r['input'];m=q.get('previous_model')
        if not isinstance(m,dict) or not isinstance(m.get('inputs'),list):continue
        row={'call':i,'profile':q['economic_profile']}
        if q['economic_profile']!='transaction_specific':
            rows.append(row);continue
        candidates=[k for k,ds in state['dossiers'].items() if any(d.get('frame')==q['business'] for d in ds)]
        assert len(candidates)==1,(i,candidates)
        held=[]
        for f in q['new_findings']+q['retained_cited_findings']+q['other_retained_evidence']:
            if 'source_kind' in f:held.append(f);continue
            matches={json.dumps(z,sort_keys=True):z for d in state['dossiers'][candidates[0]] for z in d.get('findings',[])
                     if z.get('id')==f['id'] and all(z.get(k)==v for k,v in f.items())}
            assert len(matches)==1,(i,f['id'],len(matches))
            held.append(next(iter(matches.values())))
        original=copy.deepcopy(m)
        prior=checked(m,held)
        assert m==original
        if prior:
            row.update(candidate=candidates[0],previous_model=prior,
                       recorded_validation_error=q.get('validation_error'),
                       held_findings=len(held),observed_call_seconds=r['seconds'])
        try:
            delta=json.loads(r['content'])
            merged=old.apply_model_patch(m,delta)
        except (TypeError,ValueError,KeyError,AttributeError):
            row['merge_refused']=True
        else:
            returned=checked(merged,held)
            if returned:row.update(candidate=candidates[0],returned_model=returned)
        rows.append(row)
    assert len(rows)==87
    changes=[r for r in rows if 'previous_model' in r or 'returned_model' in r]
    assert changes, 'no actual changes'
    return {'authority':'CAPTURED_PATCH_REPLAY_NOT_COMMERCIAL_PROOF',
            'captured_patches':len(rows),'transaction_patches':sum(r['profile']=='transaction_specific' for r in rows),
            'changed_calls':len(changes),'changed_previous':sum('previous_model' in r for r in changes),
            'changed_returned':sum('returned_model' in r for r in changes),
            'fully_resolved_previous_gate':sum('previous_model' in r and r['previous_model']['after'] is None for r in changes),
            'measured_live_savings':None,'qualification_proven':False,
            'calls_sha256':hashlib.sha256(Path(calls_path).read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256(Path(ledger_path).read_bytes()).hexdigest(),'rows':rows}
if __name__=='__main__':print(json.dumps(run(*sys.argv[1:]),indent=2,sort_keys=True))
