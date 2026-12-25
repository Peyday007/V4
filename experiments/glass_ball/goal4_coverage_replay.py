"""Offline causal pairing of missing coverage feedback and captured retries.

No speculative model answers. A later refusal counts as previously knowable
only when it was a deterministic defect in the actual prior model, the next
same-frame patch is working on the exact result of the earlier recorded patch,
searches and retained finding contents are unchanged, and the later error
contains the same defect. This is not proof the earlier model would obey the
new feedback or that the later call would be entirely avoidable.
"""
import argparse
import collections
import json
from pathlib import Path

import investigation as inv


def patch_call(call):
    return 'Update ONLY the necessary parts' in call.get('instruction','')


def evidence_packet(data):
    common=('id','what','quote','low','high','unit','scope','url')
    return {f['id']:{k:f.get(k) for k in common}
            for kind in ('new_findings','retained_cited_findings','other_retained_evidence')
            for f in data.get(kind,[])}


def replay(path):
    calls=[json.loads(line) for line in (path/'calls.jsonl').open()]
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    held={f['id']:f for ds in book['dossiers'].values() for d in ds for f in d.get('findings',[])}
    counts=collections.Counter()
    pairs=[]
    additional_feedback=[]
    pending={}
    # All calls sharing a frame are examined in receipt order; a model call
    # with intervening fresh evidence does not match a direct correction.
    for line,call in enumerate(calls,1):
        if not patch_call(call):
            continue
        counts['patch_calls']+=1
        data=call['input']
        frame=json.dumps(data['business'],sort_keys=True,ensure_ascii=False)
        previous=pending.pop(frame,None)
        current_packet=evidence_packet(data)
        current_ids=set(current_packet)
        if previous:
            earlier_line, earlier_data, applied, feedback=previous
            next_error=data.get('validation_error') or ''
            prior_error=earlier_data.get('validation_error') or ''
            additional=[part for part in feedback.split('; ') if part not in prior_error]
            matched=[part for part in additional if part in next_error]
            if (matched and applied is not None and applied==data['previous_model']
                    and evidence_packet(earlier_data)==current_packet
                    and earlier_data.get('searches_already_run')==data.get('searches_already_run')):
                pairs.append({'earlier_line':earlier_line,'later_line':line,
                              'business':data['business']['business'],
                              'preexisting_coverage_errors':matched,
                              'later_call_seconds':call['seconds']})
        findings=[held[i] for i in current_ids if i in held]
        if len(findings)!=len(current_ids):
            counts['missing_held_findings']+=1
            continue
        feedback=inv.patch_coverage_feedback(data['previous_model'],findings,
            data['economic_profile']=='home_service',data.get('validation_error'))
        if not feedback:
            continue
        counts['prompts_with_additional_coverage_feedback']+=1
        if data.get('validation_error'):
            counts['prior_prompt_already_had_other_or_partial_error']+=1
        additional_feedback.append({'line':line,'business':data['business']['business'],
                                    'errors':feedback})
        try:
            applied=inv.apply_model_patch(data['previous_model'],json.loads(call['content']))
        except (ValueError,TypeError,KeyError,AttributeError):
            counts['feedback_prompt_response_cannot_be_applied']+=1
            applied=None
        pending[frame]=(line,data,applied,feedback)
    counts['exact_paired_later_refusals']=len(pairs)
    return {'counts':counts,'paired_later_refusals':pairs,
        'prior_feedback_prompt_details':additional_feedback,
        'paired_later_call_aggregate_seconds':round(sum(p['later_call_seconds'] for p in pairs),2),
        'qualification_or_latency_improvement_proven':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    print(json.dumps(replay(p.parse_args().receipts),indent=2))
