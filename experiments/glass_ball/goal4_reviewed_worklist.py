"""Stage exact source-review answers as free work / pending task proposals.

Source-review authority is not commercial qualification or task readiness.
Inputs are immutable artifacts from the existing protected source reviewer.
The caller must verify those artifacts via the existing protected gate;
this module checks byte/identity relationships, not reviewer identity.
An old routing proposal is not a task admission. No output authorizes rent.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from reviewed_source_priority import KEYS, DECISIONS, digest, fingerprint, is_hash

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



def plan_pending_review(request, *, reviewers, expected_request_fingerprint):
    """Group reads of the same exact source snapshot, never merge judgments.

    This sidecar schedules already assigned public-safe questions BEFORE
    review. It neither reads sources nor modifies the protected request,
    calibration, evidence review, response order or dispatch gate. An
    authenticated coordinator must retain the sole submission owner.
    """
    if (type(reviewers) is not int or not 1<=reviewers<=8
        or not isinstance(request,dict) or request.get('protocol')!='gb2_codex_review_request_v1'
        or not is_hash(expected_request_fingerprint) or fingerprint(request)!=expected_request_fingerprint
        or not is_hash(request.get('bundle_fingerprint')) or not is_hash(request.get('ledger_fingerprint'))
        or not isinstance(request.get('context'),dict) or not request['context']
        or not isinstance(request.get('quote_window_indexes'),dict)):
        fail('invalid or stale exact pending review request')
    items,_=review_items(request)
    controls={'control-wrong-buyer','control-award','control-projection','control-positive'}
    groups=defaultdict(list);ordinary=set();calibration=[]
    reference_controls=None;original_counts=[];kind_by_source={}
    for i,batch in enumerate(request['batches']):
        batch_controls={};snapshots=set();question_count=0
        for j,q in enumerate(batch):
            if not isinstance(q,dict) or not isinstance(q.get('id'),str):
                fail('malformed exact review item')
            slot={'batch':i,'item':j,'id':q['id'],'item_fingerprint':fingerprint(q)}
            if q['id'] in controls:
                if q.get('candidate')!=q['id'] or q['id'] in batch_controls:
                    fail('invalid calibration slot')
                batch_controls[q['id']]=q;calibration.append(slot)
                continue
            if q['id'] not in items or q['id'] in ordinary or items[q['id']]!=q:
                fail('non-calibration question missing exact identity')
            if any(not isinstance(q.get(k),str) or not q[k].strip() for k in ('source_kind','buyer','transaction','question')) or not is_hash(q.get('text_sha256')):
                fail('source question missing buyer, transaction, snapshot or decision scope')
            h=q['text_sha256'];url=q['url'];source=(url,h)
            if not isinstance(request['quote_window_indexes'].get(h),str):
                fail('missing exact protected quote index')
            if source in kind_by_source and kind_by_source[source]!=q['source_kind']:
                fail('ambiguous snapshot source kind')
            kind_by_source[source]=q['source_kind']
            key=(q['source_kind'],url,h)
            groups[key].append(slot);ordinary.add(q['id']);snapshots.add(key);question_count+=1
        if set(batch_controls)!=controls or reference_controls is not None and batch_controls!=reference_controls:
            fail('calibration copies missing or changed')
        if reference_controls is None:reference_controls=batch_controls
        original_counts.append({'batch':i,'questions':question_count,'snapshots':len(snapshots),'calibration_slots':len(batch_controls)})
    if not groups or ordinary!=set(items) or set(request['quote_window_indexes'])!={k[2] for k in groups}:
        fail('incomplete exact source review partition')
    # Capacity is an upper bound, not a mandate to dispatch empty packets.
    # Each active worker must receive an indivisible exact snapshot AND
    # an original complete calibration batch. No synthetic/reused controls.
    # In particular the native one-task path can have one ordinary question
    # and one protected calibration set, regardless of available reviewers.
    reviewers=min(reviewers,len(groups),len(original_counts))
    workers=[{'worker_slot':i,'source_groups':[],'calibration_slots':[],
              'actual_question_count':0,'snapshot_count':0} for i in range(reviewers)]
    # Largest indivisible shared-page groups first, balance exact question
    # counts, then unique source reads. Question count is a load proxy only;
    # no latency estimate or claim of optimal review difficulty is made.
    for key,slots in sorted(groups.items(),key=lambda row:(-len(row[1]),row[1][0]['batch'],row[1][0]['item'])):
        w=min(workers,key=lambda row:(row['actual_question_count'],row['snapshot_count'],row['worker_slot']))
        w['source_groups'].append({'snapshot':list(key),'slots':slots})
        w['actual_question_count']+=len(slots);w['snapshot_count']+=1
    # Calibration copies retain original batch identity, never one answer
    # reused across repeated control IDs. Separate coordinator still verifies
    # every original slot under the existing protected gate.
    for slot in calibration:workers[slot['batch']%reviewers]['calibration_slots'].append(slot)
    return {'protocol':'gb2_pending_source_review_assignment_v1',
            'authority':'READ_REUSE_ASSIGNMENT_ONLY_NOT_REVIEW_OR_SOURCE_ADMISSION',
            'request_fingerprint':expected_request_fingerprint,'run_context':request['context'],
            'bundle_fingerprint':request['bundle_fingerprint'],'ledger_fingerprint':request['ledger_fingerprint'],
            'counts':{'actual_questions':len(ordinary),'calibration_slots':len(calibration),
                      'unique_source_snapshots':len(groups),'original_batch_snapshot_reads':sum(x['snapshots'] for x in original_counts),
                      'assigned_snapshot_reads':sum(w['snapshot_count'] for w in workers),
                      'unique_candidates':len({q['candidate'] for q in items.values()})},
            'original_batches':original_counts,'workers':workers,
            'review_authenticated':False,'commercial_qualification':False,'paid_ready_count':0,'rental_authorized':False,
            'limitations':'Same exact public source snapshot may be read once per assigned group; independently evaluate each original buyer/transaction/question and calibration slot. Revalidate changed live source against protected quote index. This is a load proxy, not observed savings; do not submit competing receipts.'}



def stage_negative_review_recovery(request, comment, summary):
    """Recover exact authenticated-gate failure context, not new evidence.

    Caller supplies the actual protected artifact and original comment from
    their authorized read path. No local identity authentication, quote
    admission, candidate rejection or rental approval. All 0-ready failed
    questions remain visible, including decisive unknowns and retrieval gaps.
    """
    try:
        response=json.loads(comment['body']);identity=summary['reviewer_identity']
        request_digest=fingerprint(request)
        if (summary['protocol']!='gb2_protected_codex_preflight_v2'
            or summary['authority']!='PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION'
            or summary['gate_status']!='INSUFFICIENT_DECISION_EVIDENCE'
            or summary['accepted']!=[] or summary['ready_candidate_count']!=0
            or summary['reviewed_batches']!=len(request['batches'])
            or comment['id']!=identity['id'] or comment['user']['id']!=identity['reviewer_id']
            or comment['created_at']!=identity['created_at'] or comment['updated_at']!=comment['created_at']
            or comment['issue_url']!='https://api.github.com/repos/Peyday007/V5/issues/'+str(identity['issue'])
            or request['review_issue']!='https://github.com/Peyday007/V5/issues/'+str(identity['issue'])
            or fingerprint(response)!=identity['body_fingerprint']
            or set(response)!={'protocol','context','bundle_fingerprint','request_fingerprint','responses'}
            or response['protocol']!='gb2_codex_external_review_v1' or response['request_fingerprint']!=request_digest
            or request['context']!=response['context'] or request['context']!=summary['run_context']
            or request['bundle_fingerprint']!=response['bundle_fingerprint'] or request['bundle_fingerprint']!=summary['bundle_fingerprint']
            or request['ledger_fingerprint']!=summary['ledger_fingerprint']):
            fail('negative review artifact or original comment not exactly bound')
        plan=plan_pending_review(request,reviewers=1,expected_request_fingerprint=request_digest)
        items,decisions=review_items(request,response)
        rows=[]
        for ident,q in items.items():
            d=decisions[ident]
            if (set(d)!={'id','decision','quote','reason'} or d['decision']!='INSUFFICIENT' or d['quote']!=''
                or not isinstance(d['reason'],str) or not 4<=len(d['reason'].split()) or len(d['reason'])>600):
                fail('zero-ready negative receipt has unexpected decision')
            rows.append({'question_id':ident,'item_fingerprint':fingerprint(q),
                         'scope':{k:q[k] for k in (*SCOPE,'source_kind','url','text_sha256')},
                         'decision':d['decision'],'reason':d['reason'],
                         'route_proposal':'OBTAIN_DECISIVE_MATCHED_SOURCE_OR_RETAIN_UNKNOWN',
                         'candidate_rejected':False,'source_admitted':False,'paid_ready':False})
        # Verify every calibration copy was represented; original protected
        # verifier, not this shape check, adjudicated the actual calibration.
        for batch,resp in zip(request['batches'],response['responses']):
            answers={d['id']:d for d in resp['decisions']}
            for q in batch:
                if q['id'].startswith('control-'):
                    d=answers[q['id']]
                    if d['decision']!=('ANSWERS_QUESTION' if q['id']=='control-positive' else 'INSUFFICIENT'):
                        fail('inconsistent protected calibration decision')
        out={'protocol':'gb2_zero_ready_review_recovery_context_v1',
            'authority':'EXACT_HISTORICAL_REVIEW_CONTEXT_ONLY_NOT_ADMISSION_OR_MARKET_REJECTION',
            'run_context':request['context'],'ledger_fingerprint':request['ledger_fingerprint'],
            'request_fingerprint':request_digest,'protected_summary_fingerprint':fingerprint(summary),
            'response_fingerprint':fingerprint(response),'review_comment_id':comment['id'],
            'counts':{'reviewed_insufficient':len(rows),'unique_candidates':plan['counts']['unique_candidates'],
                      'unique_source_snapshots':plan['counts']['unique_source_snapshots'],'ready_candidates':0,'commercial_rejections':0},
            'negative_sources':rows,'commercial_qualification':False,'paid_ready_count':0,'rental_authorized':False}
        out['context_fingerprint']=fingerprint(out)
        return out
    except (TypeError,KeyError,AttributeError,IndexError) as exc:
        raise ValueError('malformed negative review artifacts') from exc


def negative_revisit_context(current_request, previous):
    """Attach prior reasons only to identical current question+source bytes.

    Retain every current question: even exact historical failure does not
    establish a market conclusion, current negative evidence or no-retry
    authority; changed buyer/transaction/question/body must not inherit it.
    A new ledger can carry context, never previous approval.
    """
    if (previous.get('protocol')!='gb2_zero_ready_review_recovery_context_v1'
        or previous.get('context_fingerprint')!=fingerprint({k:v for k,v in previous.items() if k!='context_fingerprint'})):
        fail('negative context changed or malformed')
    plan=plan_pending_review(current_request,reviewers=1,expected_request_fingerprint=fingerprint(current_request))
    items,_=review_items(current_request)
    by_item={row['item_fingerprint']:row for row in previous['negative_sources']}
    if len(by_item)!=len(previous['negative_sources']):fail('duplicate previous negative question')
    rows=[]
    for ident,q in items.items():
        prior=by_item.get(fingerprint(q))
        rows.append({'question_id':ident,'item_fingerprint':fingerprint(q),
            'status':'UNCHANGED_SOURCE_QUESTION_PREVIOUSLY_INSUFFICIENT' if prior else 'NEW_OR_CHANGED_SCOPE_OR_SOURCE_REQUIRES_CURRENT_REVIEW',
            'prior_reason':prior['reason'] if prior else None,
            'retained_for_current_review':True,'source_admitted':False})
    repeated=sum(row['prior_reason'] is not None for row in rows)
    return {'protocol':'gb2_negative_source_revisit_context_v1',
            'authority':'ATTENTION_ROUTING_ONLY_NOT_CURRENT_EVIDENCE_OR_AUTOMATIC_SKIP',
            'current_request_fingerprint':plan['request_fingerprint'],
            'previous_context_fingerprint':previous['context_fingerprint'],
            'counts':{'unchanged_reviewed_source_questions':repeated,'new_or_changed_source_questions':len(rows)-repeated,
                      'questions_retained_for_current_review':len(rows)},
            'items':rows,'automatic_skip_authorized':False,'paid_ready_count':0,'rental_authorized':False}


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
        p.add_argument('--'+field,type=Path)
    p.add_argument('--minutes',type=int)
    p.add_argument('--pending-request',type=Path)
    p.add_argument('--expected-request-fingerprint')
    p.add_argument('--reviewers',type=int,default=3)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    fields=('focus','request','response','summary','proposal','prior_request')
    if a.pending_request:
        if any(getattr(a,f) is not None for f in fields) or a.minutes is not None or not a.expected_request_fingerprint:
            p.error('pending assignment requires only exact request and expected fingerprint (no reviewed-stage inputs)')
        data=plan_pending_review(json.loads(a.pending_request.read_text()),reviewers=a.reviewers,expected_request_fingerprint=a.expected_request_fingerprint)
    else:
        if any(getattr(a,f) is None for f in fields) or a.minutes is None or a.expected_request_fingerprint:
            p.error('reviewed stage requires all exact artifacts and minutes')
        data=stage_reviewed_work(*(json.loads(getattr(a,f).read_text()) for f in fields),minutes=a.minutes)
    rendered=json.dumps(data,indent=2,ensure_ascii=False,sort_keys=True)+'\n'
    if a.output:a.output.write_text(rendered)
    else:print(rendered,end='')
