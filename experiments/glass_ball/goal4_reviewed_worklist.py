"""Stage exact source-review answers as free work / pending task proposals.

Source-review authority is not commercial qualification or task readiness.
Inputs are immutable artifacts from the existing protected source reviewer.
The caller must verify those artifacts via the existing protected gate;
this module checks byte/identity relationships, not reviewer identity.
An old routing proposal is not a task admission. No output authorizes rent.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from reviewed_source_priority import KEYS, DECISIONS, digest, fingerprint

FREE = 'FREE_FACT_EXTRACTION_OR_SCOPE_CHECK'
HARD = 'HARD_JUDGMENT_PROPOSAL_AFTER_PREREQUISITES'
SCOPE = ('candidate','kind','phrase','decision_target','question','buyer','transaction')

def fail(message):
    raise ValueError(message)


def review_items(request, response=None):
    """Retain exact batches, including repeated calibration controls."""
    batches = request.get('batches')
    if not isinstance(batches,list) or not batches:
        fail('missing review batches')
    replies = response.get('responses') if response is not None else None
    if response is not None and (not isinstance(replies,list) or len(replies)!=len(batches)):
        fail('response does not cover review batches')
    items={}; decisions={}
    for i,batch in enumerate(batches):
        ids=[q['id'] for q in batch]
        if len(ids)!=len(set(ids)):
            fail('duplicate question within review batch')
        if replies is not None:
            rows=replies[i]['decisions']
            answered={d['id']:d for d in rows}
            if len(answered)!=len(rows) or set(answered)!=set(ids):
                fail('response batch question identities changed')
        for q in batch:
            ident=q['id']
            if ident.startswith('control') or q.get('candidate')=='__CONTROL__':
                continue
            key=[q.get(k) for k in KEYS]
            if not all(isinstance(v,str) and v for v in key):
                continue # calibration only
            if ident!=fingerprint(key) or ident in items:
                fail('invalid or duplicate exact source question')
            items[ident]=q
            if replies is not None:decisions[ident]=answered[ident]
    return items,decisions


def matches_focus(q, question):
    return all(q.get(k)==question.get(k) for k in ('kind','phrase','decision_target')) and q.get('question')==question.get('to_learn')


def stage_reviewed_work(focus,request,response,summary,proposal,prior_request,*,minutes):
    if (focus.get('protocol')!='gb2_codex_focus_v1'
        or request.get('protocol')!='gb2_codex_review_request_v1'
        or response.get('protocol')!='gb2_codex_external_review_v1'
        or summary.get('protocol')!='gb2_protected_codex_preflight_v2'
        or summary.get('authority')!='PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION'
        or summary.get('gate_status')!='PASS'
        or not request.get('context') or request['context']!=response.get('context')
        or request['context']!=summary.get('run_context')
        or response.get('request_fingerprint')!=fingerprint(request)
        or not request.get('bundle_fingerprint')
        or request['bundle_fingerprint']!=response.get('bundle_fingerprint')
        or request['bundle_fingerprint']!=summary.get('bundle_fingerprint')
        or not focus.get('ledger_fingerprint') or focus['ledger_fingerprint']!=request.get('ledger_fingerprint')
        or focus['ledger_fingerprint']!=summary.get('ledger_fingerprint')
        or summary.get('reviewed_batches')!=len(request['batches'])):
        fail('current protected source-review context mismatch')
    if type(minutes) is not int or not 10<=minutes<=180:
        fail('invalid requested window')
    known=focus['focus']; outside=focus['other_candidates']
    if not isinstance(known,dict) or not known or not isinstance(outside,list):
        fail('missing bounded focus and retained outside cohort')
    outside_names=[x.get('candidate') if isinstance(x,dict) else x for x in outside]
    if (len(known)>36 or len(outside_names)!=len(set(outside_names))
        or set(known)&set(outside_names) or focus.get('indexed_count')!=len(known)+len(outside_names)):
        fail('inconsistent focus partition')
    questions,decisions=review_items(request,response)
    for q in questions.values():
        if q['candidate'] not in known or not matches_focus(q,known[q['candidate']]['question']):
            fail('source question no longer matches focus')
    accepted={}
    for row in summary['accepted']:
        ident=row['question_sha256'];q=questions.get(ident);d=decisions.get(ident)
        if (ident in accepted or q is None or d is None or row.get('candidate')!=q['candidate']
            or row.get('source_sha256')!=q['text_sha256'] or row.get('decision') not in DECISIONS
            or d.get('decision')!=row['decision'] or not isinstance(d.get('quote'),str) or not d['quote'].strip()
            or digest(d['quote'])!=row.get('quote_sha256')):
            fail('accepted source answer is not exact current receipt')
        accepted[ident]=row
    if len({q['candidate'] for q in accepted.values()})!=summary.get('ready_candidate_count'):
        fail('source-ready denominator mismatch')
    # Historical working records merely suggest the next route. Bind to the
    # exact previous request and ledger; no stale scope inherits a designation.
    if (proposal.get('protocol')!='gb2_pre_rental_source_review_working_record_v1'
        or proposal.get('authority')!='LOCAL_CODEX_REVIEW_NOT_AUTHENTICATED_OR_RENTAL_AUTHORIZATION'
        or proposal['summary'].get('review_request_fingerprint')!=fingerprint(prior_request)
        or proposal['summary'].get('ledger_fingerprint')!=focus['ledger_fingerprint']
        or prior_request.get('ledger_fingerprint')!=focus['ledger_fingerprint']):
        fail('prior working route context mismatch')
    old_items,_=review_items(prior_request)
    old_rows={row['candidate']:row for row in proposal['rows']}
    if len(old_rows)!=len(proposal['rows']) or set(old_rows)!=set(known):
        fail('prior working record does not cover exact focus')
    items=[]
    for name, scoped in known.items():
        current={i:q for i,q in questions.items() if q['candidate']==name}
        reviewed={i:q for i,q in current.items() if i in accepted}
        old=old_rows[name]
        old_ids={r['id'] for r in old['reviewed_sources'] if r['decision'] in DECISIONS}
        same=bool(reviewed) and old.get('question')==scoped['question'] and old_ids==set(reviewed) and all(
            i in old_items and all(old_items[i].get(k)==q.get(k) for k in SCOPE) for i,q in reviewed.items())
        if not reviewed:route='SOURCE_RECOVERY'
        elif not same or old.get('route') not in (FREE,HARD):route='REFRESH_TASK_SCOPE'
        else:route=old['route']
        answers=[{'question_id':i,'buyer':q['buyer'],'transaction':q['transaction'],'question':q['question'],
                  'decision_target':q['decision_target'],'source_url':q['url'],'source_sha256':q['text_sha256'],
                  'quote':decisions[i]['quote'],'quote_sha256':accepted[i]['quote_sha256'],
                  'source_review_decision':accepted[i]['decision'],'reviewer_reason_unverified_here':decisions[i].get('reason')}
                 for i,q in reviewed.items()]
        unresolved=[{'question_id':i,'source_url':q['url'],'source_sha256':q['text_sha256'],
                     'decision':decisions[i].get('decision'),'reason_unverified_here':decisions[i].get('reason')}
                    for i,q in current.items() if i not in accepted]
        items.append({'candidate':name,'question':scoped['question'],'route':route,
                      'route_is_proposal_only':True,'source_ready':bool(reviewed),'reviewed_answers':answers,
                      'unresolved_sources':unresolved,'prior_proposed_judgment':old.get('proposed_judgment'),
                      'paid_ready':False})
    n=Counter(i['route'] for i in items)
    # Source authority cannot certify judgment exclusivity, difficulty or
    # prerequisite completion. Keep the paid-ready count zero here by design;
    # a separately authenticated task admission may feed the existing workload
    # policy, but is not implemented by this source-review preparation helper.
    return {'protocol':'gb2_reviewed_worklist_v1','authority':'SOURCE_PREPARATION_ONLY_NOT_TASK_ADMISSION_OR_QUALIFICATION',
            'context':request['context'],'ledger_fingerprint':focus['ledger_fingerprint'],
            'request_fingerprint':fingerprint(request),'source_summary_fingerprint':fingerprint(summary),
            'response_fingerprint':fingerprint(response),'working_route_fingerprint':fingerprint(proposal),
            'counts':{'source_ready':sum(i['source_ready'] for i in items),'free_fact_scope':n[FREE],
                      'hard_proposal':n[HARD],'refresh_task_scope':n['REFRESH_TASK_SCOPE'],
                      'source_recovery':n['SOURCE_RECOVERY'],'paid_ready':0},
            'requested_model_minutes':minutes,'workload_status':'HOLD_NO_AUTHENTICATED_EXCLUSIVE_TASK_REVIEW',
            'rental_authorized':False,'commercial_qualification':False,'outside_focus':outside,'items':items}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for field in ('focus','request','response','summary','proposal','prior-request'):
        p.add_argument('--'+field,type=Path,required=True)
    p.add_argument('--minutes',type=int,required=True)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    data=stage_reviewed_work(*(json.loads(getattr(a,f).read_text()) for f in ('focus','request','response','summary','proposal','prior_request')),minutes=a.minutes)
    rendered=json.dumps(data,indent=2,ensure_ascii=False,sort_keys=True)+'\n'
    if a.output:a.output.write_text(rendered)
    else:print(rendered,end='')
