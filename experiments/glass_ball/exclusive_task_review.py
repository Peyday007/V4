"""Exact task-level review packet contract, NOT authentication or rental authority.

The existing protected V5 source gate must be independently verified by its
owner before using captured source artifacts. This module checks their exact
identity, accepted quote digests, and scope. It prepares only bounded proposed
difficult tasks, retaining every deferred task. Even a structurally complete
task-review response does not establish approved identity: V5 must independently
authenticate that separate response using its protected reviewer path. There
is deliberately no positive paid admission path in this module.
"""
from collections import Counter
from reviewed_source_priority import KEYS, DECISIONS, digest, fingerprint, is_hash, flat

REQUEST_PROTOCOL = 'gb2_exclusive_task_review_request_v1'
RESPONSE_PROTOCOL = 'gb2_exclusive_task_review_response_v1'
SOURCE_AUTHORITY = 'PROTECTED_AUTHENTICATED_CODEX_PREFLIGHT_ONLY_NOT_QUALIFICATION'
SHAPE_AUTHORITY = 'TASK_REVIEW_STRUCTURE_ONLY_NOT_AUTHENTICATED_OR_QUALIFIED'
PREREQUISITES = ('scope', 'literal_fact_extraction', 'deterministic_calculation', 'decision_prerequisites')
STATUSES = {'SATISFIED', 'NOT_APPLICABLE', 'MISSING'}
UNKNOWNS = {'JUDGMENT_ONLY', 'FREE_FACT', 'EXTERNAL_EVIDENCE', 'UNRESOLVED_CONFLICT'}
DECISION_VALUES = {'ADMIT_EXCLUSIVE_TASK', 'FREE_WORK', 'HOLD_MISSING_PREREQUISITE', 'REFRESH_SCOPE'}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value, limit=2000):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= limit


def _rows(value, limit, message):
    _require(isinstance(value, list) and len(value) <= limit and all(isinstance(x, dict) for x in value), message)
    return value


def _known_sources(focus, source_request, source_response, summary):
    _require(focus.get('protocol') == 'gb2_codex_focus_v1' and
             source_request.get('protocol') == 'gb2_codex_review_request_v1' and
             source_response.get('protocol') == 'gb2_codex_external_review_v1' and
             summary.get('protocol') == 'gb2_protected_codex_preflight_v2' and
             summary.get('authority') == SOURCE_AUTHORITY and summary.get('gate_status') == 'PASS',
             'protected source protocol or status mismatch')
    context = source_request.get('context')
    ledger = focus.get('ledger_fingerprint')
    bundle = source_request.get('bundle_fingerprint')
    _require(isinstance(context, dict) and bool(context) and context == source_response.get('context') ==
             summary.get('run_context') and is_hash(ledger) and
             ledger == source_request.get('ledger_fingerprint') == summary.get('ledger_fingerprint') and
             is_hash(bundle) and bundle == source_response.get('bundle_fingerprint') ==
             summary.get('bundle_fingerprint') and
             source_response.get('request_fingerprint') == fingerprint(source_request) and
             (summary.get('reviewer_identity') or {}).get('body_fingerprint') == fingerprint(source_response),
             'source receipt context, digest or request mismatch')
    scoped = focus.get('focus')
    outside = focus.get('other_candidates')
    _require(isinstance(scoped, dict) and 1 <= len(scoped) <= 36 and isinstance(outside, list),
             'bounded active focus required')
    outside_names = [x.get('candidate') if isinstance(x, dict) else x for x in outside]
    _require(all(_text(x) for x in outside_names) and len(outside_names) == len(set(outside_names))
             and not set(outside_names) & set(scoped) and focus.get('indexed_count') == len(scoped)+len(outside),
             'inconsistent complete focus accounting')
    batches, replies = source_request.get('batches'), source_response.get('responses')
    _require(isinstance(batches, list) and len(batches) <= 36 and isinstance(replies, list)
             and len(batches) == len(replies) == summary.get('reviewed_batches') and len(batches)>0,
             'source review does not cover exact batches')
    active = {}
    answers = {}
    for batch, reply in zip(batches, replies):
        _require(isinstance(batch, list) and isinstance(reply, dict), 'malformed source batch')
        decisions = _rows(reply.get('decisions'), 300, 'malformed source decisions')
        ids = [q.get('id') for q in batch]
        ds = {d.get('id'): d for d in decisions}
        _require(len(ids) == len(set(ids)) == len(ds) == len(decisions) and set(ids) == set(ds),
                 'missing or duplicate source question')
        for q in batch:
            ident = q['id']
            if q.get('candidate') == '__CONTROL__' or str(ident).startswith('control'):
                continue
            key = [q.get(k) for k in KEYS]
            if not all(_text(v) for v in key):
                continue  # nonroutable calibration item, cannot be used below
            _require(ident == fingerprint(key) and ident not in active and q['candidate'] in scoped,
                     'unbound source question')
            target = scoped[q['candidate']].get('question', {})
            _require(all(q.get(k) == target.get(k) for k in ('kind','phrase','decision_target')) and
                     q.get('question') == target.get('to_learn') and _text(q.get('buyer')) and
                     _text(q.get('transaction')), 'source question scope differs from active focus')
            # A later explicit frame cannot reuse an earlier buyer/job simply
            # because its literal research question is unchanged. Historical
            # focus rows without a declared frame still use the exact source scope.
            entry = scoped[q['candidate']]
            if 'research_frame' in entry:
                frame = entry['research_frame']
                _require(isinstance(frame, dict) and
                         all(_text(frame.get(k)) for k in ('customer', 'job')) and
                         flat(frame['customer']) == flat(q['buyer']) and
                         flat(frame['job']) == flat(q['transaction']),
                         'source scope differs from declared focus frame')
            active[ident] = q
            answers[ident] = ds[ident]
    accepted = {}
    for row in _rows(summary.get('accepted'), 300, 'missing protected source admissions'):
        ident = row.get('question_sha256')
        q, answer = active.get(ident), answers.get(ident)
        # V5 authenticates the raw response body and separately binds its
        # normalized exact source span. Preserve both identities.
        raw_quote=answer.get("quote") if answer is not None else None
        quote=flat(raw_quote) if isinstance(raw_quote,str) else None
        _require(q is not None and answer is not None and ident not in accepted and
                 row.get('candidate') == q['candidate'] and row.get('source_sha256') == q['text_sha256'] and
                 row.get('decision') in DECISIONS and row.get('decision') == answer.get('decision') and
                 _text(quote, 500) and digest(quote) == row.get('quote_sha256'),
                 'source admission does not bind exact scope and quote')
        accepted[ident] = {
            'question_id':ident, 'buyer':q['buyer'], 'transaction':q['transaction'],
            'question':q['question'], 'source_sha256':q['text_sha256'], 'source_url':q['url'],
            'quote_sha256':row['quote_sha256'], 'quote':quote,
            'source_review_decision':row['decision']
        }
    _require(len({active[i]['candidate'] for i in accepted}) == summary.get('ready_candidate_count'),
             'source-ready denominator mismatch')
    return active, accepted


def _spec_reasons(spec, scope, reviewed, unaccepted):
    """Structural readiness only; semantic assertions still need review."""
    required = {'buyer','transaction','focus_question','decision_options','required_output',
                'why_not_free','literal_facts','prerequisites','unresolved','unaccepted_source_dispositions'}
    _require(isinstance(spec,dict) and set(spec)==required, 'malformed explicit task proposal')
    _require(spec.get('focus_question')==scope['question'] and
             _text(spec.get('buyer')) and _text(spec.get('transaction')), 'task proposal changed scope')
    options=spec['decision_options']
    _require(isinstance(options,list) and 2<=len(options)<=8 and all(_text(x,500) for x in options)
             and len(options)==len(set(options)) and _text(spec['required_output']) and _text(spec['why_not_free']),
             'task must distinguish alternatives, identify deliverable and explain exclusive judgment')
    ids={r['question_id']:r for r in reviewed}
    reasons=[]
    if not ids:
        reasons.append('NO_REVIEWED_SOURCE_SCOPE')
    elif any((r['buyer'],r['transaction'])!=(spec['buyer'],spec['transaction']) for r in reviewed):
        reasons.append('SOURCE_SCOPE_MISMATCH')
    seen=set()
    for fact in _rows(spec['literal_facts'],300,'malformed literal fact extractions'):
        _require(set(fact)=={'question_id','quote_sha256','finding','role'} and
                 fact['question_id'] in ids and fact['question_id'] not in seen and
                 fact['quote_sha256']==ids[fact['question_id']]['quote_sha256'] and _text(fact['finding']) and
                 fact['role'] in ('USED','DEFERRED_WITH_REASON'), 'literal fact lacks exact protected quote binding')
        seen.add(fact['question_id'])
    if seen!=set(ids) or not any(f.get('role')=='USED' for f in spec['literal_facts']):
        reasons.append('FREE_SOURCE_EXTRACTION_INCOMPLETE')
    rows=_rows(spec['prerequisites'],len(PREREQUISITES),'malformed task prerequisites')
    names=set()
    for row in rows:
        _require(set(row)=={'name','status','source_question_ids','result'} and row['name'] in PREREQUISITES and
                 row['name'] not in names and row['status'] in STATUSES and
                 isinstance(row['source_question_ids'],list) and
                 len(row['source_question_ids'])==len(set(row['source_question_ids'])) and
                 all(q in ids for q in row['source_question_ids']) and _text(row['result']),
                 'task prerequisite must have exact scope evidence and explicit result')
        names.add(row['name'])
        if row['status']=='MISSING' or (row['status']=='SATISFIED' and not row['source_question_ids']):
            reasons.append('PREREQUISITE_OPEN:'+row['name'])
        if row['status']=='NOT_APPLICABLE' and row['name'] in ('scope','literal_fact_extraction'):
            reasons.append('MANDATORY_PREREQUISITE_OPEN:'+row['name'])
    for name in PREREQUISITES:
        if name not in names:
            reasons.append('PREREQUISITE_UNSPECIFIED:'+name)
    dispositions = set()
    for disposition in _rows(spec['unaccepted_source_dispositions'],300,'malformed unaccepted source dispositions'):
        _require(set(disposition)=={'question_id','status','reason'} and
                 disposition['question_id'] in unaccepted and disposition['question_id'] not in dispositions and
                 disposition['status'] in ('NON_MATERIAL_DUPLICATE','NON_MATERIAL_OUT_OF_SCOPE','UNRESOLVED') and
                 _text(disposition['reason']), 'unaccepted source disposition must bind an exact question and reason')
        dispositions.add(disposition['question_id'])
        if disposition['status']=='UNRESOLVED':
            reasons.append('UNACCEPTED_SOURCE_QUESTION_UNRESOLVED')
    if dispositions != set(unaccepted):
        reasons.append('UNACCEPTED_SOURCE_QUESTIONS_UNACCOUNTED')
    unknowns=_rows(spec['unresolved'],36,'malformed explicit unknowns')
    for unknown in unknowns:
        _require(set(unknown)=={'kind','question','decision_effect'} and unknown['kind'] in UNKNOWNS and
                 _text(unknown['question']) and _text(unknown['decision_effect']), 'invalid decisive unknown')
        if unknown['kind']!='JUDGMENT_ONLY':
            reasons.append('UNRESOLVED_'+unknown['kind'])
    if not any(u['kind']=='JUDGMENT_ONLY' for u in unknowns):
        reasons.append('NO_DECISIVE_HARD_JUDGMENT')
    return sorted(set(reasons))


def stage(focus, source_request, source_response, summary, proposals):
    """Preserve every candidate; only exact completed proposals go to challenge.

    proposals are explicit inputs: neither this function nor accepted source
    quotes create business facts, prerequisite proof, or reviewer authority.
    """
    active, accepted = _known_sources(focus, source_request, source_response, summary)
    scoped=focus['focus']
    _require(isinstance(proposals,dict) and set(proposals)<=set(scoped),'task proposals exceed active focus')
    focus_id, request_id, summary_id = map(fingerprint,(focus,source_request,summary))
    items=[]
    for name, scope in scoped.items():
        all_ids=[i for i,q in active.items() if q['candidate']==name]
        reviewed=[accepted[i] for i in sorted(all_ids) if i in accepted]
        spec=proposals.get(name)
        reasons=['NO_EXPLICIT_TASK_PROPOSAL'] if spec is None else _spec_reasons(spec,scope,reviewed,set(all_ids)-set(accepted))
        if not reviewed and 'NO_REVIEWED_SOURCE_SCOPE' not in reasons:
            reasons.append('NO_REVIEWED_SOURCE_SCOPE')
        material={'candidate': name, 'focus_question':scope['question'], 'proposal':spec,
                  'reviewed_source_receipts':reviewed,'unanswered_source_question_ids':sorted(set(all_ids)-set(accepted)),
                  'deferred_reasons':reasons}
        item={**material,'task_id':fingerprint([source_request['context'],focus_id,request_id,summary_id,material]),
              'route':'DEFER_FREE_OR_EXTERNAL_WORK' if reasons else 'PROPOSE_INDEPENDENT_EXCLUSIVE_TASK_REVIEW'}
        items.append(item)
    return {'protocol':REQUEST_PROTOCOL,'authority':SHAPE_AUTHORITY,'context':source_request['context'],
            'ledger_fingerprint':focus['ledger_fingerprint'],'focus_fingerprint':focus_id,
            'source_request_fingerprint':request_id,'source_response_fingerprint':fingerprint(source_response),
            'source_summary_fingerprint':summary_id,'items':items,'outside_focus':focus['other_candidates'],
            'counts':{'focused':len(items),'outside_focus':len(focus['other_candidates']),
                      'proposed':sum(not x['deferred_reasons'] for x in items),'paid_ready':0},
            'commercial_qualification':False,'rental_authorized':False}


def validate_response(packet,response):
    """Validate one exact challenge response; this does not authenticate it.

    A protected V5 owner must reconstruct this request from the exact inputs,
    independently fetch the unedited approved-reviewer comment bound to this
    request and run, check semantic prerequisite/exclusivity judgments and
    account for each task. Never route paid work from this return value alone.
    """
    _require(packet.get('protocol')==REQUEST_PROTOCOL and packet.get('authority')==SHAPE_AUTHORITY and
             isinstance(response,dict) and set(response)=={'protocol','context','request_fingerprint','decisions'} and
             response.get('protocol')==RESPONSE_PROTOCOL and response.get('context')==packet['context'] and
             response.get('request_fingerprint')==fingerprint(packet), 'task review must bind exact request and context')
    ids={item['task_id']:item for item in packet['items']}
    _require(len(ids)==len(packet['items']), 'duplicate task IDs')
    reviewed=[item['task_id'] for item in packet['items'] if item['route']=='PROPOSE_INDEPENDENT_EXCLUSIVE_TASK_REVIEW']
    decisions=_rows(response['decisions'],36,'bounded task review decisions required')
    result={}
    for d in decisions:
        _require(set(d)=={'task_id','decision','reason'} and d['task_id'] in reviewed and
                 d['task_id'] not in result and d['decision'] in DECISION_VALUES and _text(d['reason']),
                 'task decision unbound, duplicated, malformed or deferred')
        result[d['task_id']]=d
    _require(set(result)==set(reviewed),'task review does not account for all proposed tasks')
    proposed=[ids[i]['candidate'] for i,d in result.items() if d['decision']=='ADMIT_EXCLUSIVE_TASK']
    return {'authority':SHAPE_AUTHORITY,'request_fingerprint':fingerprint(packet),
            'response_fingerprint':fingerprint(response),'structural_admit_count':len(proposed),
            'structural_admit_names':proposed,'reviewed_counts':dict(Counter(d['decision'] for d in decisions)),
            'paid_ready':0,'ready_names':[], 'deferred_names':[x['candidate'] for x in packet['items']],
            'decision':'HOLD_MISSING_AUTHENTICATED_EXCLUSIVE_TASK_REVIEW',
            'commercial_qualification':False,'rental_authorized':False}
