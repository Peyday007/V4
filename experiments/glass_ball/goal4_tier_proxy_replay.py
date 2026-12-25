"""Paired exact G1 retry-boundary replay against recorded model attempts.
No provider, source fetch, commercial qualification, or wall-time prediction.
Use original G1 dependencies and the narrow handoff projection.
"""
import argparse
import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
from collections import Counter


def load(path, name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def retry_region(path, mod):
    tree=ast.parse(path.read_text())
    matches=[n for n in ast.walk(tree) if isinstance(n,ast.If) and
             ast.unparse(n.test)=='price_gap and (not attempted_price_fix) and (attempt == 0)']
    assert len(matches)==1
    region=ast.unparse(matches[0])
    import textwrap
    code=('def replay_boundary(answer,got,findings,dossier,work,price_gap):\n'
          '    attempted_price_fix=False\n    for attempt in range(1):\n'
          +textwrap.indent(region,'        ')+'\n        return False\n    return True\n')
    namespace=dict(vars(mod))
    exec(compile(code,str(path),'exec'),namespace)
    return namespace['replay_boundary']


def index_findings(ledger):
    all_held={}
    for ds in ledger['dossiers'].values():
        for d in ds:
            for f in d.get('findings',[]):
                all_held.setdefault(f['id'],[]).append(f)
    return all_held


def captured_findings(data,all_held,is_patch):
    rows=(data['new_findings']+data['retained_cited_findings']+data['other_retained_evidence']) if is_patch else data['findings']
    held={}
    for r in rows:
        matches=[f for f in all_held[r['id']] if all(f.get(k)==r.get(k) for k in ('quote','url','low','high'))]
        if not matches:
            raise KeyError('captured quote or amount lacks ledger corroboration for '+r['id'])
        needed=('id','quote','url','low','high','unit','scope','basis','supports','source_kind','what')
        if all(k in r for k in needed):
            # A later dossier can re-label the same quote; actual
            # historical input is authoritative for that call.
            f=r
        else:
            exact=[f for f in matches if all(f.get(k)==v for k,v in r.items())]
            options={tuple(f.get(k) for k in needed):f for f in exact}
            if len(options)!=1:
                raise KeyError('ambiguous incomplete captured finding '+r['id'])
            f=next(iter(options.values()))
        held[r['id']]=f
    return held


def replay(path,base,patched,old_region,new_region):
    calls=[json.loads(l) for l in (path/'calls.jsonl').read_text().splitlines()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    all_held=index_findings(ledger)
    counts=Counter(); changes=[]
    for i,call in enumerate(calls):
        data=call['input']; is_patch='previous_model' in data
        if not (is_patch and data.get('economic_profile')=='home_service' or not is_patch and 'findings' in data and 'lead_costs_by_trade' in data):
            continue
        counts['home_service_attempts']+=1
        try:
            answer=json.loads(call['content'])
            held=captured_findings(data,all_held,is_patch)
            findings=list(held.values())
            if is_patch:
                delta,_=base.normalize_home_service_patch(data['previous_model'],answer,ledger['standing'])
                answer=base.apply_model_patch(data['previous_model'],delta)
            direct,_=base.normalize_automatic_charges(answer.get('revenue'),answer.get('direct_costs'))
            answer['direct_costs']=direct
            answer,_=base.normalize_payroll_charge(answer,findings)
            result=base.compute(answer,findings,standing=ledger['standing'])
            if issue:=base.uncovered(answer,result):
                raise ValueError(issue)
        except KeyError:
            counts['unreplayable_evidence_or_shape']+=1; continue
        except (ValueError,TypeError,AttributeError,SyntaxError):
            counts['existing_validation_refusals']+=1; continue
        counts['validation_pass']+=1
        gap=base.unpriced(answer,result,findings)
        assert gap==patched.unpriced(answer,result,findings)
        if gap:
            counts['existing_price_gaps']+=1
        snapshots=copy.deepcopy((answer,result,held,data['business']))
        oldwork={}; newwork={}
        old=old_region(answer,result,held,{'frame':data['business']},oldwork,gap)
        new=new_region(answer,result,held,{'frame':data['business']},newwork,gap)
        assert snapshots==(answer,result,held,data['business'])
        counts[f'retry_{old}_to_{new}']+=1
        if old!=new:
            assert old and not new
            assert base.anothers_price(answer,findings,data['business']['customer'])
            assert result['best'] is None and result['worst'] is None
            support=base.support_of(answer,findings,ledger['standing'])
            assert base.verdict(result,support,None,None,findings,wrong_buyer=True)[0]=='OPEN'
            targets=base.decision_targets(data['business'],answer,result,findings,data['business']['customer'],True)
            assert newwork['reference_only_tier_price_retries_deferred'][0]['revenue_input'] in targets
            assert targets==patched.decision_targets(data['business'],answer,result,findings,data['business']['customer'],True)
            matching=[(j+1,n) for j,n in enumerate(calls[i+1:],i+1) if n['input'].get('previous_model')==answer and n['input'].get('validation_error')==gap and n['input'].get('business')==data['business']]
            retry_line,retry=matching[0] if matching else (None,None)
            repeat_same=None
            if retry:
                update=json.loads(retry['content'])
                delta,_=base.normalize_home_service_patch(answer,update,ledger['standing'])
                after=base.apply_model_patch(answer,delta)
                # Compare the actual retry, including non-numeric changes.
                repeat_same=(base.compute(after,findings,standing=ledger['standing'])==result)
            changes.append({'line':i+1,'capture_validation_error':data.get('validation_error'),
                            'reference_receipts':newwork,'same_result_after_recorded_retry':repeat_same,
                            'matching_retry_line':retry_line,'matching_retry_seconds':retry['seconds'] if retry else None,
                            'result_unknown':result['unknown'],'decision_targets':targets,'verdict':'OPEN'})
    return {'calls_sha256':hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
            'attempt_counts':counts,'changed_retry_decisions':changes}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--projected',type=Path,required=True)
    p.add_argument('captures',type=Path,nargs='+')
    a=p.parse_args()
    import sys
    sys.path.insert(0,str(a.baseline.parent.resolve()))
    base=load(a.baseline,'baseline_g1')
    patched=load(a.projected,'projected_g1')
    old=retry_region(a.baseline,base); new=retry_region(a.projected,patched)
    print(json.dumps([replay(c,base,patched,old,new) for c in a.captures],indent=2))
