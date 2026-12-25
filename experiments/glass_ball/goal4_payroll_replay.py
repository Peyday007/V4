"""Paired payroll-stage replay of the exact paid V5 investigation patch receipts.

This script never queries a model or a web source. Compare a prior exact branch
and its replacement using the same held findings, including unchanged passes.
"""
import argparse
import collections
import importlib.util
import json
from pathlib import Path

import investigation as inv


def validate(data, patch, evidence, standing, implementation, payroll=False):
    findings=[]
    for key in ('new_findings','retained_cited_findings','other_retained_evidence'):
        for row in data[key]:
            if row['id'] not in evidence:
                return ('unreplayable','missing evidence: '+row['id'],None,[])
            findings.append(evidence[row['id']])
    model=None
    changes=[]
    try:
        fixed, _=implementation.normalize_home_service_patch(data['previous_model'],patch,standing)
        model=implementation.apply_model_patch(data['previous_model'],fixed)
        if standing:
            direct, _=implementation.normalize_automatic_charges(model['revenue'],model['direct_costs'])
            model['direct_costs']=direct
            if payroll:
                model, changes=implementation.normalize_payroll_charge(model,findings)
        else:
            model['contribution']=f"({model['revenue']}) - ({model['direct_costs']})"
            if omitted:=implementation.uncovered_general(model,findings):
                raise ValueError(omitted)
        got=implementation.compute(model,findings,standing=standing)
        if standing and (omitted:=implementation.uncovered(model,got)):
            raise ValueError(omitted)
        if standing and (error:=implementation.unpriced(model,got,findings)):
            raise ValueError(error)
        return ('accepted',got,model,changes)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        return ('refused',str(exc),model,changes)


def replay(path, baseline):
    calls=[json.loads(line) for line in (path/'calls.jsonl').open()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    held={f['id']:f for ds in ledger['dossiers'].values() for d in ds for f in d.get('findings',[])}
    transitions=collections.Counter()
    resolved=[]
    changed_refusals=[]
    changed_accepted=[]
    retry_seconds=0.0
    for position, call in enumerate(calls):
        if 'Update ONLY the necessary parts' not in call['instruction']:
            continue
        try:
            patch=json.loads(call['content'])
        except (TypeError,ValueError):
            transitions['unparseable']+=1
            continue
        data=call['input']
        standing=ledger['standing'] if data['economic_profile']=='home_service' else None
        before=validate(data,patch,held,standing,baseline)
        after=validate(data,patch,held,standing,inv,payroll=True)
        transitions[before[0]+'->'+after[0]]+=1
        item={'line':position+1,'business':data['business']['business'],'payroll_loaded':after[3]}
        if before[0]=='accepted' and before[:2]!=after[:2]:
            changed_accepted.append(dict(item,before=before[1],after=after[:2]))
        if before[0]=='refused' and after[0]=='accepted':
            retry=next((n for n in calls[position+1:] if 'Update ONLY the necessary parts' in n['instruction']
                        and n['input'].get('business')==data['business']),None)
            elapsed=None
            if (retry and retry['input'].get('previous_model')==before[2]
                    and retry['input'].get('validation_error')==before[1][:400]):
                elapsed=retry['seconds']
                retry_seconds+=elapsed
            resolved.append(dict(item,prior_refusal=before[1],remaining_unknown=after[1]['unknown'],
                                 middle=after[1].get('middle'),matched_retry_seconds=elapsed))
        if before[0]=='refused' and after[0]=='refused' and before[1]!=after[1]:
            changed_refusals.append(dict(item,before=before[1],after=after[1]))
    return {'transitions':transitions,'resolved_refusals':resolved,
            'changed_refusal_reasons':changed_refusals,
            'changed_previously_accepted':changed_accepted,
            'matched_avoidable_retry_call_seconds':round(retry_seconds,2)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipts',type=Path)
    parser.add_argument('--baseline-investigation',type=Path,required=True)
    args=parser.parse_args()
    spec=importlib.util.spec_from_file_location('baseline_investigation',args.baseline_investigation)
    baseline=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    got=replay(args.receipts,baseline)
    print(json.dumps(got,indent=2))
    # Never claim safety if an earlier accepted calculation changed without review.
    if got['changed_previously_accepted']:
        raise SystemExit('Previously accepted outputs changed; investigate before integration.')
