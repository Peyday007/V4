"""Offline paired replay of actual GB2 patch receipts; no network/model calls.

Use the gb2-receipts artifact directory, containing calls.jsonl and
public-research-state.json. Compare the identical captured response with and
without deterministic representation repair, using the original validation
and cited evidence. This does not prove qualification or live wall-time savings.
"""
import argparse
import collections
import json
import importlib.util
from pathlib import Path

import investigation as inv


def validate_patch(data, patch, held, standing, implementation, normalized=False):
    findings = []
    for key in ('new_findings','retained_cited_findings','other_retained_evidence'):
        for row in data[key]:
            # The complete source receipt is needed; old compact prompts omit
            # source_kind and supports from some evidence. Never infer them.
            if row['id'] not in held:
                return ('unreplayable','missing source receipt: ' + row['id'])
            findings.append(held[row['id']])
    try:
        model = implementation.apply_model_patch(data['previous_model'],patch)
        if normalized and standing:
            model['direct_costs'], _ = inv.normalize_automatic_charges(model.get('revenue'),model.get('direct_costs'))
        if not standing:
            model['contribution'] = f"({model['revenue']}) - ({model['direct_costs']})"
            if omitted := implementation.uncovered_general(model, findings):
                raise ValueError(omitted)
        result = implementation.compute(model, findings, standing=standing)
        if standing:
            if omitted := implementation.uncovered(model,result):
                raise ValueError(omitted)
            # Conservative: do not count a still-unpriced model as a repair
            # even where the original retry loop would have exhausted attempts.
            if error := implementation.unpriced(model,result,findings):
                raise ValueError(error)
        return ('accepted',result)
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        return ('refused',str(exc))


def replay(path, baseline):
    calls = [json.loads(line) for line in (path/'calls.jsonl').open()]
    ledger = json.loads((path/'public-research-state.json').read_text())['investigations']
    held = {f['id']:f for ds in ledger['dossiers'].values() for d in ds for f in d.get('findings',[])}
    totals = collections.Counter()
    repairs = []
    retry_seconds = 0
    existing_results_changed = []
    changed_existing=[]
    transitions=collections.Counter()
    for position, call in enumerate(calls):
        if 'Update ONLY the necessary parts' not in call['instruction']:
            continue
        totals['patch_calls'] += 1
        try:
            patch = json.loads(call['content'])
        except (TypeError,ValueError):
            totals['unparseable'] += 1
            continue
        data = call['input']
        standing = ledger['standing'] if data['economic_profile']=='home_service' else None
        original = validate_patch(data,patch,held,standing,baseline)
        changed, labels = inv.normalize_home_service_patch(data['previous_model'],patch,standing)
        after = validate_patch(data,changed,held,standing,inv,normalized=True)
        totals['before_'+original[0]] += 1
        totals['after_'+after[0]] += 1
        transitions[original[0]+'->'+after[0]] += 1
        if labels:
            totals['representation_changed'] += 1
        if original[0]=='accepted' and original!=after:
            changed_existing.append({'receipt_line':position+1,'business':data['business']['business'],
                                     'before_middle':original[1]['middle'],'after_status':after[0],
                                     'after_middle_or_refusal':after[1]['middle'] if after[0]=='accepted' else after[1]})
            original_model = baseline.apply_model_patch(data['previous_model'],patch)
            try:
                _, duplicates = inv.normalize_automatic_charges(original_model.get('revenue'),original_model.get('direct_costs')) if standing else (None,[])
                if not duplicates:
                    existing_results_changed.append({'receipt_line':position+1,'reason':'unexplained arithmetic change'})
                else:
                    totals['previously_accepted_duplicate_corrected'] += 1
            except ValueError as exc:
                if after[0] != 'refused':
                    existing_results_changed.append({'receipt_line':position+1,'reason':'ambiguous automatic charge not refused'})
                else:
                    totals['previously_accepted_ambiguous_now_refused'] += 1
        if original[0]=='refused' and after[0]=='accepted':
            # Match the actual immediate subsequent patch on this same
            # transaction, previous-model state and exact validation refusal.
            retry = next((n for n in calls[position+1:] if
                          'Update ONLY the necessary parts' in n['instruction']
                          and n['input'].get('business')==data['business']),None)
            seconds = None
            if retry and retry['input'].get('previous_model') == data['previous_model'] and retry['input'].get('validation_error') == original[1]:
                seconds = retry['seconds']
                retry_seconds += seconds
            repairs.append({'receipt_line':position+1,'business':data['business']['business'],
                            'repair':labels,'original_refusal':original[1],
                            'remaining_unknown_inputs':after[1]['unknown'],
                            'observed_followup_retry_seconds':seconds})
    corrected_dossiers=[]
    for name, dossiers in ledger['dossiers'].items():
        evidence={}
        for dossier in dossiers:
            evidence.update({f['id']:f for f in dossier.get('findings',[])})
            model=dossier.get('model') or {}
            if not model or dossier.get('economic_profile')=='transaction_specific':
                continue
            try:
                direct, removed=inv.normalize_automatic_charges(model.get('revenue'),model.get('direct_costs'))
            except ValueError as exc:
                corrected_dossiers.append({'name':name,'recorded_verdict':dossier['verdict'],'issue':str(exc),
                                           'started_at':dossier.get('started_at'),'action':'RESEARCH_AGAIN_NO_QUALIFICATION'})
                continue
            if not removed:
                continue
            old=dossier.get('result') or {}
            fixed=dict(model,direct_costs=direct)
            try:
                result=inv.compute(fixed,list(evidence.values()),standing=ledger['standing'])
                omitted=inv.uncovered(fixed,result)
                corrected_dossiers.append({'name':name,'recorded_verdict':dossier['verdict'],
                    'started_at':dossier.get('started_at'),'removed':removed,'recorded_middle':old.get('middle'),
                    'recomputed_middle':result.get('middle'),'unresolved_coverage':omitted,
                    'action':'RECHALLENGE_OLD_VERDICT_NOT_AUTHORITY'})
            except (ValueError,TypeError,KeyError,AttributeError) as exc:
                corrected_dossiers.append({'name':name,'recorded_verdict':dossier['verdict'],'started_at':dossier.get('started_at'),
                                            'issue':str(exc),'action':'RESEARCH_AGAIN_NO_QUALIFICATION'})
    return dict(totals=totals,transitions=transitions,changed_previously_accepted=changed_existing,
                unexplained_accepted_result_changes=existing_results_changed,
                accepted_repairs=repairs,observed_matched_retry_seconds=round(retry_seconds,2),
                affected_historical_dossiers=corrected_dossiers)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipts',type=Path)
    parser.add_argument('--baseline-investigation',type=Path,required=True,
                        help='unchanged investigation.py from the starting Goal 4 branch / operating run')
    args=parser.parse_args()
    spec=importlib.util.spec_from_file_location('baseline_investigation',args.baseline_investigation)
    baseline=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    result=replay(args.receipts,baseline)
    print(json.dumps(result,indent=2))
    if result['unexplained_accepted_result_changes']:
        raise SystemExit('Previously accepted arithmetic changed; repair is not safe.')
