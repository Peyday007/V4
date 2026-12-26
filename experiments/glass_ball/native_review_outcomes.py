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

from native_selection_clock import now as selection_now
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
    if frame is None and not book.get('dossiers',{}).get(name):
        from native_frame_replay import resolve
        working=resolve(state,row)
        if working:frame=working['frame']
    if not isinstance(frame,dict) or not all(isinstance(frame.get(k),str) and frame[k].strip()
                                           for k in ('business','customer','job')):
        return None
    return fingerprint([PROTOCOL,name,row['mechanism'],row['question'],lead_id,
                        fingerprint(lead),fingerprint(frame),'dimension_unit_margin'])


def insufficient_scopes(state, *, as_of=None):
    """Only intact exact unproductive margin attempts or reviewed constraint context affect cheap source scheduling."""
    now=as_of or selection_now()
    if now.tzinfo is None:raise ValueError('review scheduling clock must be timezone aware')
    result=set()
    for rid,record in state.get('native_source_receipt_history',{}).items():
        if not isinstance(record,dict) or record.get('protocol')!=PROTOCOL:
            continue
        if (set(record)==FIELDS and record.get('authority')==AUTHORITY
            and record.get('disposition') in ('REVIEWED_INSUFFICIENT','REVIEWED_CONSTRAINT_CONTEXT')
            and all(is_hash(record[k]) for k in HASH_FIELDS)
            and origin_valid(record['origin']) and rid==fingerprint(record)):
            try:checked=review_time(record['reviewed_at'])
            except (TypeError,ValueError):continue
            if checked<=now<checked+RECHECK_AFTER:
                result.add(record['scope_sha256'])
    return result


def _matched_direct_reviews(state,catalog,request,response,summary):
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
        d=direct.retained_direct_task(state,task,catalog,constraint_context=True)
        if not d or d['scope_status'] not in ('EXACT_RETAINED_FRAME_HYPOTHESIS',direct.CONSTRAINT_SCOPE):
            continue
        q=d['query'];source=d['direct_source'];frame=d['frame']
        matches=[(item,decision,quote) for item,decision,quote in rows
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
        item,decision,quote=matches[0]
        constraint=d['scope_status']==direct.CONSTRAINT_SCOPE
        if not is_hash(item['text_sha256']):raise ValueError('missing original readable body identity')
        row=next((r for r in runtime.catalog_with_discovered(state,catalog)
                  if r.get('url')==source['url'] and r.get('business_model')==d['candidate']
                  and r.get('question')==d['request']['question'] and r.get('mechanism')==d['request']['facet']),None)
        scope=scope_key(state,row) if row else None
        if not scope:raise ValueError('reviewed direct lead scope no longer matches')
        record={'protocol':PROTOCOL,'authority':AUTHORITY,
                        'scope_sha256':scope,'question_id':item['id'],'source_sha256':item['text_sha256'],
                        'task_sha256':fingerprint(task),'request_sha256':fingerprint(request),
                        'response_sha256':fingerprint(response),'summary_sha256':fingerprint(summary),
                        'ledger_sha256':pre.fingerprint(state),'catalog_sha256':pre.fingerprint(catalog),
                        'disposition':'REVIEWED_CONSTRAINT_CONTEXT' if constraint else 'REVIEWED_INSUFFICIENT','reviewed_at':reviewed_at,'origin':origin}
        records.append((record,item,decision,quote,d))
    return records,rows


def recover(state,catalog,request,response,summary):
    # Preserve the original protected compact disposition digest exactly.
    matched,_=_matched_direct_reviews(state,catalog,request,response,summary)
    return [record for record,_,decision,_,_ in matched
            if record['disposition']=='REVIEWED_CONSTRAINT_CONTEXT' or decision['decision']=='INSUFFICIENT']


def positive_work(state,catalog,request,response,summary):
    """Rehydrate exact original accepted source spans for private FREE work.

    This is not a new source review, a focused proposal, or proof of demand,
    price, cost, legality, or qualification. The protected external caller
    must authenticate the original run/receipt/comments first. Every accepted
    question is accounted for; non-direct inputs stay explicitly unrouted.
    """
    from exclusive_task_prepare import _literal_policy
    from reviewed_source_priority import DECISIONS,digest
    matched,rows=_matched_direct_reviews(state,catalog,request,response,summary)
    by_id={item['id']:(record,direct) for record,item,_,_,direct in matched}
    work=[];unrouted=[]
    for q,d,quote in rows:
        if d['decision'] not in DECISIONS:continue
        source={'question_id':q['id'],'buyer':q['buyer'],'transaction':q['transaction'],
                'question':q['question'],'source_sha256':q['text_sha256'],
                'source_url':q['url'],'quote_sha256':digest(quote),'quote':quote,
                'source_review_decision':d['decision']}
        entry={'candidate':q['candidate'],'decision_target':q['decision_target'],
               'source':source,'reviewer_reason':d['reason']}
        if q['id'] not in by_id:
            # Never silently drop a positive result from a not-yet-supported
            # native acquisition path, or bind it to a different task.
            unrouted.append(dict(entry,next_action='RESOLVE_EXACT_ORIGINAL_NATIVE_TASK_SCOPE',
                        hold='Accepted review has no exact supported retained direct task; preserve source context without admitting evidence.'))
            continue
        record,direct=by_id[q['id']]
        literal=_literal_policy(source)
        if d['decision']=='CONTRADICTS_ASSUMPTION':
            action='RESOLVE_EXACT_CONTRADICTED_ASSUMPTION'
        elif literal is not None:
            action='VERIFY_SOURCE_LITERAL_APPLICABILITY_AND_REMAINING_PREREQUISITES'
        else:
            action='EXTRACT_EXACT_SOURCE_PROPOSITION_AND_MATCH_SCOPE'
        work.append(dict(entry,scope_sha256=record['scope_sha256'],native_task_id=direct['task_id'],
                         native_request_fingerprint=fingerprint(direct['request']),
                         frame_fingerprint=fingerprint(direct['frame']),origin=record['origin'],
                         literal_reference=literal,next_action=action,
                         required_output=('Separate exactly stated propositions from unsupported inferences; retain unknown buyer/operator applicability, '
                                          'transaction unit, currency/period, all unmatched prices, costs, obligations and payment status. '
                                          'Do not infer a commercial claim or qualification from this source review.')))
    if len(work)+len(unrouted)!=len(summary['accepted']):
        raise ValueError('accepted source question accounting mismatch')
    packet={'protocol':'gb2_native_original_positive_free_work_v1',
            'authority':'PRIVATE_EXACT_REVIEWED_SOURCE_CONTEXT_ONLY_NOT_ADMISSION_OR_QUALIFICATION',
            'ledger_fingerprint':request['ledger_fingerprint'],'catalog_fingerprint':fingerprint(catalog),
            'source_request_fingerprint':fingerprint(request),'source_response_fingerprint':fingerprint(response),
            'source_summary_fingerprint':fingerprint(summary),'tasks':work,'unrouted':unrouted,
            'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
    return dict(packet,work_fingerprint=fingerprint(packet))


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


def export_same_run(state,catalog,bundle,request,summary,receipt):
    """Compute compact hash-only outcomes while protected originals exist.

    Caller runs only after the actual V5 independent reassertion. Recheck the
    original structural receipt, full body/quote binding and explicit native
    transport status, not just the public summary.
    """
    import exclusive_task_preflight as adapter
    import research_preflight as pre
    if (bundle.get('native_only') is not True
            or bundle.get('ledger_fingerprint')!=pre.fingerprint(state)
            or bundle.get('native_catalog_fingerprint')!=pre.fingerprint(catalog)):
        raise ValueError('same-run native bundle identity mismatch')
    response=adapter._response_from_receipt(request,receipt,summary)
    rows=adapter._commercial_rows(request,response,summary)
    adapter._verify_commitments(request,rows)
    adapter._verify_bundle(bundle,None,request,summary,rows)
    records=recover(state,catalog,request,response,summary)
    # Each applied record must have a literal readable/scoped association
    # before the protected review. Do not promote an unscoped or failed read.
    question_rows={q['id']:q for q,_,_ in rows}
    for r in records:
        q=question_rows[r['question_id']]
        matches=[x for x in bundle.get('native_direct_transport_outcomes',[])
                 if x.get('candidate')==q['candidate'] and x.get('url')==q['url']
                 and x.get('source_kind')==q['source_kind']
                 and x.get('body_sha256')==q['text_sha256']
                 and x.get('status')==('READABLE_CONSTRAINT_CONTEXT_PENDING_REVIEW' if r['disposition']=='REVIEWED_CONSTRAINT_CONTEXT' else 'READABLE_SCOPED_PENDING_REVIEW')]
        if len(matches)!=1:raise ValueError('review outcome has no exact readable direct transport')
    return _compact(state,catalog,request,response,summary,records)


def _compact(state,catalog,request,response,summary,records):
    import research_preflight as pre
    return {'protocol':'gb2_native_direct_review_outcomes_v1',
            'authority':'HASH_ONLY_SCHEDULING_METADATA_REQUIRES_PROTECTED_REAUTHENTICATION',
            'starting_ledger_sha256':pre.fingerprint(state),'catalog_sha256':pre.fingerprint(catalog),
            'request_sha256':fingerprint(request),'response_sha256':fingerprint(response),
            'summary_sha256':fingerprint(summary),'records':records,
            'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}


def retain_public_run(state,catalog,*,source=None,frame=None,transport_lane=None,transport_state=None):
    """Replay exactly ONE original protected native prepare run.

    Caller MUST first authenticate all present original artifacts and unique
    reviewer comments from the canonical protected run. This structural
    worker receives only public-safe originals; no token, no raw private
    receipt, no source admission. Both lanes bind the SAME starting state:
    applying one first would incorrectly invalidate the other fingerprint.
    Missing lanes must be explicit (None); no cross-run mix or partial replay.
    """
    if source is None and frame is None:raise ValueError('no replay lanes')
    if source is not None and set(source)!={'request','response','summary','disposition'}:
        raise ValueError('invalid public source review input')
    if frame is not None and set(frame)!={'request','response','origin','reviewed_at'}:
        raise ValueError('invalid public framing input')
    if source is not None and frame is not None and source['request']['context']!=frame['request']['context']:
        raise ValueError('mixed original native run contexts')
    merged=copy.deepcopy(state);counts={'source':0,'frame':0}
    results=[]
    if source is not None:
        request,response,summary,disposition=(source[k] for k in ('request','response','summary','disposition'))
        out,records=retain(state,catalog,request,response,summary)
        compact=_compact(state,catalog,request,response,summary,records)
        # Match exact bytes serialization of the same-run protected exporter.
        # The compact private file itself was deliberately never uploaded.
        expected={'protocol':'gb2_native_reviewed_disposition_summary_v1','authority':'HASH_ONLY_REPLAY_LINK_NOT_QUALIFICATION',
                  'direct_insufficient_count':sum(r['disposition']=='REVIEWED_INSUFFICIENT' for r in records),
                  'constraint_context_reviewed_count':sum(r['disposition']=='REVIEWED_CONSTRAINT_CONTEXT' for r in records),
                  'compact_private_sha256':hashlib.sha256(json.dumps(compact,sort_keys=True).encode()).hexdigest(),
                  'starting_ledger_sha256':compact['starting_ledger_sha256'],'catalog_sha256':compact['catalog_sha256'],
                  'source_request_fingerprint':compact['request_sha256'],'source_response_fingerprint':compact['response_sha256'],
                  'source_summary_fingerprint':compact['summary_sha256'],'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        if not isinstance(disposition,dict) or type(disposition.get('paid_ready')) is not int or any(type(disposition.get(k)) is not int for k in ('direct_insufficient_count','constraint_context_reviewed_count')) or disposition!=expected:
            raise ValueError('exact same-run protected compact disposition did not reproduce')
        results.append(out);counts['source']=len(records)
    if frame is not None:
        import native_frame_replay
        out,records=native_frame_replay.retain(state,catalog,frame['request'],frame['response'],frame['origin'],frame['reviewed_at'],transport_lane=transport_lane,transport_state=transport_state)
        results.append(out);counts['frame']=len(records)
    original=state.get('native_source_receipt_history',{})
    for out in results:
        if ({k:v for k,v in state.items() if k!='native_source_receipt_history'}!=
                {k:v for k,v in out.items() if k!='native_source_receipt_history'}):
            raise ValueError('public replay attempted non-history state change')
        history=out.get('native_source_receipt_history',{})
        if any(history.get(k)!=v for k,v in original.items()):
            raise ValueError('public replay tried replacing original history')
        for rid,value in history.items():
            if rid in original:continue
            if rid!=fingerprint(value) or merged.setdefault('native_source_receipt_history',{}).setdefault(rid,value)!=value:
                raise ValueError('public replay immutable history collision')
    return merged,counts


def main():
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser()
    for role in ('ledger','catalog','bundle','request','summary','receipt','out'):
        p.add_argument('--'+role,type=Path,required=True)
    args=p.parse_args()
    load=lambda path:json.loads(path.read_bytes())
    result=export_same_run(load(args.ledger),load(args.catalog)['sources'],load(args.bundle),
                           load(args.request),load(args.summary),load(args.receipt))
    with args.out.open('x') as f:json.dump(result,f,sort_keys=True)
    print(json.dumps({'reviewed_insufficient':sum(r['disposition']=='REVIEWED_INSUFFICIENT' for r in result['records']), 'reviewed_constraint_context':sum(r['disposition']=='REVIEWED_CONSTRAINT_CONTEXT' for r in result['records']),'authority':result['authority']}))


if __name__=='__main__':main()
