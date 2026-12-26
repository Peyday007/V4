"""Exact native direct-source review recovery; scheduling metadata only.

The protected coordinator MUST authenticate the original reviewer comment and
originating workflow artifact before calling retain(). This module replays
the public-safe request, response and protected summary structure; it does
not authenticate GitHub, admit a source claim or reject a candidate.
"""
import copy
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from reviewed_source_priority import fingerprint, flat, is_hash, FREE_PREP_AUTHORITY
import investigation as inv

PROTOCOL='gb2_native_direct_review_outcome_v1'
AUTHORITY='PROTECTED_REVIEW_SCHEDULING_METADATA_NOT_QUALIFICATION'
FIELDS={'protocol','authority','scope_sha256','question_id','source_sha256',
        'task_sha256','request_sha256','response_sha256','summary_sha256',
        'ledger_sha256','catalog_sha256','disposition','reviewed_at',
        'origin'}
HASH_FIELDS=FIELDS-{'protocol','authority','disposition','reviewed_at','origin'}
# The actual authority remains the protected V5 coordinator, not this
# structural replay. Preserve its pinned origin so the next coordinator can
# authenticate the original run/artifacts/comment rather than trust JSON.
def origin_valid(value):
    return (isinstance(value,dict) and set(value)=={'run_id','run_attempt','producer_sha','review_comment_id','reviewer_id','review_issue'}
            and all(isinstance(value[k],str) and re.fullmatch(r'[1-9][0-9]*',value[k]) for k in ('run_id','run_attempt'))
            and isinstance(value['producer_sha'],str) and re.fullmatch(r'[a-f0-9]{40}',value['producer_sha'])
            and all(type(value[k]) is int and value[k]>0 for k in ('review_comment_id','reviewer_id','review_issue'))
            and value['reviewer_id']==364682195 and value['review_issue']==1781)

# The protected public request is retained for seven days. Do not suppress
# a URL/version indefinitely without a fresh body read. Changed known metadata
# or a new scope is eligible immediately.
RECHECK_AFTER=timedelta(days=7)

def review_time(value):
    return datetime.strptime(value,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def scope_key(state,row):
    """Exact current lead, candidate, question and frame; no global URL ban.

    Whole request hashes are deliberately excluded from the deduplication
    key: the known-URL inventory changes as other mechanisms are investigated.
    A changed frame, source metadata/version, or question remains new work.
    """
    import runtime
    name=row.get('business_model');url=row.get('url')
    if not (row.get('public_discovery') is True and row.get('metadata_eligible') is True
            and runtime.source_identity(url)):
        return None
    lead_id=hashlib.sha256(json.dumps(runtime.source_identity(url)).encode()).hexdigest()
    lead=state.get('public_discovery_leads',{}).get(lead_id)
    if not isinstance(lead,dict) or lead.get('row')!={k:row.get(k) for k in ('url','business_model','mechanism','question')}:
        return None
    book=state.get('investigations',{});candidate=book.get('candidates',{}).get(name)
    if not isinstance(candidate,dict):return None
    prior=inv.compatible_dossiers(candidate,book.get('dossiers',{}).get(name,[]))
    frame=prior[-1].get('frame') if prior else None
    if not isinstance(frame,dict) or not all(isinstance(frame.get(k),str) and frame[k].strip()
                                           for k in ('business','customer','job')):
        return None
    return fingerprint([PROTOCOL,name,row['mechanism'],row['question'],lead_id,
                        fingerprint(lead),fingerprint(frame),'dimension_unit_margin'])


def insufficient_scopes(state, *, as_of=None):
    """Only intact exact receipts affect cheap source scheduling."""
    now=as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:raise ValueError('review scheduling clock must be timezone aware')
    result=set()
    for rid,record in state.get('native_source_receipt_history',{}).items():
        if not isinstance(record,dict) or record.get('protocol')!=PROTOCOL:
            continue
        if (set(record)==FIELDS and record.get('authority')==AUTHORITY
            and record.get('disposition')=='REVIEWED_INSUFFICIENT'
            and all(is_hash(record[k]) for k in HASH_FIELDS)
            and origin_valid(record['origin']) and rid==fingerprint(record)):
            try:checked=review_time(record['reviewed_at'])
            except (TypeError,ValueError):continue
            if checked<=now<checked+RECHECK_AFTER:
                result.add(record['scope_sha256'])
    return result


def recover(state,catalog,request,response,summary):
    """Recover ONLY exact direct questions actually present in the native
    protected request. A missing packet or transport error cannot consume a
    lead. The full prior response denominator and quote indexes are checked;
    even positive rows are not promoted to evidence by this adapter.
    """
    import runtime
    import research_preflight as pre
    import native_direct_preflight as direct
    import exclusive_task_preflight as adapter
    if (summary.get('authority')!=FREE_PREP_AUTHORITY
            or summary.get('gate_mode')!='NATIVE_CPU_PREPARE_ONLY'
            or summary.get('rental_authorized') is not False
            or type(summary.get('paid_ready')) is not int or summary['paid_ready']!=0
            or request.get('protocol')!='gb2_codex_review_request_v1'
            or request.get('ledger_fingerprint')!=pre.fingerprint(state)
            or summary.get('ledger_fingerprint')!=request['ledger_fingerprint']):
        raise ValueError('not an exact native protected review on the original ledger')
    try:
        who=summary['reviewer_identity'];ctx=request['context']
        reviewed_at=who['created_at']
        origin={'run_id':ctx['GITHUB_RUN_ID'],'run_attempt':ctx['GITHUB_RUN_ATTEMPT'],'producer_sha':ctx['GITHUB_SHA'],
                'review_comment_id':who['id'],'reviewer_id':who['reviewer_id'],'review_issue':who['issue']}
        if not origin_valid(origin):raise ValueError('unbound protected review origin')
        if review_time(reviewed_at)<review_time(request['issued_at']):
            raise ValueError('review predates the exact request')
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError('missing or invalid original review timestamp') from exc
    rows=adapter._commercial_rows(request,response,summary)
    adapter._verify_commitments(request,rows)
    _,frontier=runtime.mechanism_frontier(state,catalog,autonomous=True)
    records=[]
    for task in frontier['selected']:
        d=direct.retained_direct_task(state,task,catalog)
        if not d or d['scope_status']!='EXACT_RETAINED_FRAME_HYPOTHESIS':
            continue
        q=d['query'];source=d['direct_source'];frame=d['frame']
        matches=[(item,decision) for item,decision,_ in rows
                 if item['candidate']==d['candidate']
                 and item['kind']==q['kind'] and item['source_kind']==source['kind']
                 and flat(item['phrase'])==flat(q['phrase'])
                 and item['decision_target']==q['decision_target']
                 and item['url']==source['url']
                 and flat(item['buyer'])==flat(frame['customer'])
                 and flat(item['transaction'])==flat(frame['job'])
                 and flat(item['question'])==flat(q['to_learn'])]
        if not matches:continue
        if len(matches)!=1:raise ValueError('ambiguous exact direct-source review')
        item,decision=matches[0]
        if decision['decision']!='INSUFFICIENT':continue
        if not is_hash(item['text_sha256']):raise ValueError('missing original readable body identity')
        row=next((r for r in runtime.catalog_with_discovered(state,catalog)
                  if r.get('url')==source['url'] and r.get('business_model')==d['candidate']
                  and r.get('question')==d['request']['question'] and r.get('mechanism')==d['request']['facet']),None)
        scope=scope_key(state,row) if row else None
        if not scope:raise ValueError('reviewed direct lead scope no longer matches')
        records.append({'protocol':PROTOCOL,'authority':AUTHORITY,
                        'scope_sha256':scope,'question_id':item['id'],'source_sha256':item['text_sha256'],
                        'task_sha256':fingerprint(task),'request_sha256':fingerprint(request),
                        'response_sha256':fingerprint(response),'summary_sha256':fingerprint(summary),
                        'ledger_sha256':pre.fingerprint(state),'catalog_sha256':pre.fingerprint(catalog),
                        'disposition':'REVIEWED_INSUFFICIENT','reviewed_at':reviewed_at,'origin':origin})
    return records


def retain(state,catalog,request,response,summary):
    """Return a separate copy after protected caller authenticates originals.
    Preserve reviewed insufficiency as an exact failed proof attempt, not a
    candidate verdict. Original state, facts, cycles and dossiers unchanged.
    """
    records=recover(state,catalog,request,response,summary)
    out=copy.deepcopy(state)
    for r in records:
        rid=fingerprint(r)
        history=out.setdefault('native_source_receipt_history',{})
        if history.setdefault(rid,r)!=r:raise ValueError('immutable native review outcome collision')
    return out,records
