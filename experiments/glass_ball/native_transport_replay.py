"""Native CPU transport checkpoint; never evidence, qualification or spend.

The protected coordinator must authenticate the exact producer/run/attempt,
artifact bytes and completed transport step before invoking retain(). The
public checkpoint contains only scheduling identifiers and hashes; terminal
fetch failures remain unknown, including when no review request was possible.
"""
import copy
import hashlib
import re
from datetime import datetime, timezone

from reviewed_source_priority import fingerprint, is_hash

PROTOCOL = 'gb2_native_transport_checkpoint_v1'
PROTOCOL_V2 = 'gb2_native_transport_checkpoint_v2'
AUTHORITY = 'TRANSPORT_ONLY_REQUIRES_PROTECTED_ORIGINAL_AUTHENTICATION'
ROW_AUTHORITY = 'TRANSPORT_ONLY_NOT_REVIEW_NOT_CANDIDATE_VERDICT'
READABLE = {
    'EXACT_RETAINED_FRAME_HYPOTHESIS': 'READABLE_SCOPED_PENDING_REVIEW',
    'RETAINED_CONSTRAINT_CONTEXT_HYPOTHESIS': 'READABLE_CONSTRAINT_CONTEXT_PENDING_REVIEW',
    'UNSCOPED_SOURCE_TRANSPORT_ONLY': 'READABLE_UNSCOPED_CONTEXT_ONLY',
}
FAILURES = {'RETRYABLE_TRANSPORT_ERROR', 'NO_READABLE_PACKET_HOLD'}
STATUSES = set(READABLE.values()) | FAILURES
ORIGIN_FIELDS = {'run_id','run_attempt','producer_sha','artifact_id','artifact_sha256','completed_at'}
ROW_FIELDS = {'task_id','task_sha256','scope_sha256','lead_id','request_fingerprint',
              'url_sha256','source_kind','body_sha256','status'}
HISTORY = 'native_transport_receipt_history'


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _origin(o):
    return (isinstance(o,dict) and set(o)==ORIGIN_FIELDS
            and all(isinstance(o[k],str) and re.fullmatch(r'[1-9][0-9]*',o[k]) for k in ('run_id','run_attempt'))
            and isinstance(o['producer_sha'],str) and re.fullmatch(r'[a-f0-9]{40}',o['producer_sha'])
            and type(o['artifact_id']) is int and o['artifact_id']>0
            and is_hash(o['artifact_sha256']) and isinstance(o['completed_at'],str))


def _time(s):
    return datetime.strptime(s,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)


def transport_scope(state, direct):
    """Stable exact question, selected source metadata and frame (including unframed)."""
    lead=state['public_discovery_leads'][direct['lead_id']]
    request=direct['request']
    return fingerprint([PROTOCOL,direct['candidate'],request['facet'],request['question'],
                        direct['lead_id'],fingerprint(lead),direct['scope_status'],
                        direct['query'],direct['frame']])


def _selected_plan_frontier(state,catalog):
    """Derive one local immutable-input selection per transport boundary.

    A native selector is expensive on a real ledger. Reuse only within the
    same synchronous export/retain invocation, never across state, clock,
    catalog, or untrusted caller data. The separate resume validator still
    independently rederives discovery task admission.
    """
    import runtime
    import research_preflight as pre
    import market_sources
    plan=pre.prepare_plan(state,market_sources.catalogue(),native_catalog=catalog,native_only=True)
    _,frontier=runtime.mechanism_frontier(state,catalog,autonomous=True)
    return plan,frontier


def _expected_direct(state,catalog,plan,frontier):
    import native_direct_preflight as ndp
    ids={r['task_id'] for r in plan['native_decisive_source_tasks'] if r['status']=='RETAINED_DIRECT_TRANSPORT'}
    result={}
    for task in frontier['selected']:
        if task['decision_id'] not in ids:continue
        d=ndp.retained_direct_task(state,task,catalog,constraint_context=True)
        _require(d is not None and task['decision_id'] not in result,'missing or duplicate native direct selection')
        result[task['decision_id']]=(task,d)
    _require(set(result)==ids,'direct selection mismatch')
    return result


def expected(state,catalog):
    return _expected_direct(state,catalog,*_selected_plan_frontier(state,catalog))


def _expected_discovery(plan,frontier):
    ids={r['task_id'] for r in plan['native_decisive_source_tasks']
         if r['status'] in ('SCOPED_QUESTION_TRANSPORT','UNSCOPED_SOURCE_TRANSPORT_ONLY')}
    selected={t['decision_id']:t for t in frontier['selected'] if t['decision_id'] in ids
              and t.get('kind')=='source_search' and t.get('variant')=='decisive'}
    _require(set(selected)==ids,'native discovery selection mismatch')
    return selected


def _discovery_selection(state,catalog):
    return _expected_discovery(*_selected_plan_frontier(state,catalog))


def _discovery_rows(state,catalog,rows,selected,*,normalize=False):
    """Reuse original source metadata validator; never expose provider error text."""
    import native_source_resume as resume
    _require(isinstance(rows,list) and len(rows)==len(selected),'incomplete native discovery transport denominator')
    safe=[];seen=set()
    fields={'task_id','candidate','query','request_fingerprint','lead_count','leads','provider_errors','authority'}
    for row in rows:
        _require(isinstance(row,dict) and set(row)==fields and row['task_id'] in selected and row['task_id'] not in seen,
                 'unbound or duplicate discovery transport response')
        seen.add(row['task_id'])
        raw=row['provider_errors']
        _require(isinstance(raw,list) and len(raw)<=8 and all(isinstance(e,dict) and
                 isinstance(e.get('provider'),str) and isinstance(e.get('error'),str) for e in raw),
                 'invalid native provider error metadata')
        cleaned=[{'provider':e['provider'],'error':'Provider transport error; source contents unknown.'} for e in raw]
        _require(normalize or raw==cleaned,'unexpected raw provider error in public checkpoint')
        safe.append(dict(row,provider_errors=cleaned))
    bundle={'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':fingerprint(state),
            'native_catalog_fingerprint':fingerprint(catalog),'native_source_search_receipts':safe}
    out=resume.resume(state,bundle,catalog)
    # Do not replace a successful earlier search record or lose prior
    # unproductive attempt identity. Keep all before/after search receipts
    # in a separate immutable history record if a retry legitimately updates.
    prior=state.get('search_receipts',{});new=out.get('search_receipts',{})
    for k,old in prior.items():
        if new.get(k)==old:continue
        _require(isinstance(old,dict) and not old.get('lead_ids') and k in new,
                 'discovery replay attempted to replace prior successful search')
        item={'protocol':'gb2_native_discovery_retry_transition_v1','search_key':k,
              'prior_sha256':fingerprint(old),'next_sha256':fingerprint(new[k]),
              'original_ledger_fingerprint':fingerprint(state)}
        out.setdefault('native_source_receipt_history',{}).setdefault(fingerprint(item),item)
    return safe,out


def _identity(state, task, direct):
    return {'task_id':task['decision_id'],'task_sha256':fingerprint(task),
            'scope_sha256':transport_scope(state,direct),'lead_id':direct['lead_id'],
            'request_fingerprint':fingerprint(direct['request']),
            'url_sha256':hashlib.sha256(direct['direct_source']['url'].encode()).hexdigest(),
            'source_kind':direct['direct_source']['kind']}


def _validate_rows(state,rows,selected):
    _require(isinstance(rows,list) and len(rows)==len(selected),'incomplete exact direct transport denominator')
    seen=set()
    for row in rows:
        _require(isinstance(row,dict) and set(row)==ROW_FIELDS and row['task_id'] in selected and row['task_id'] not in seen,
                 'foreign or repeated transport task')
        task,d=selected[row['task_id']]
        _require(all(row[k]==v for k,v in _identity(state,task,d).items()),'changed exact transport scope')
        status=row['status']
        _require(status in FAILURES or status==READABLE[d['scope_status']],'invalid transport disposition for exact scope')
        _require(is_hash(row['body_sha256']) if status not in FAILURES else row['body_sha256'] is None,
                 'body fingerprint conflicts with transport result')
        seen.add(row['task_id'])
    return selected


def export(state,catalog,bundle):
    """Derive public-safe receipt while the original private bundle actually exists."""
    _require(bundle.get('native_only') is True and bundle.get('ledger_fingerprint')==fingerprint(state),
             'not exact native-only source transport bundle')
    plan,frontier=_selected_plan_frontier(state,catalog)
    selected=_expected_direct(state,catalog,plan,frontier)
    discovery_selected=_expected_discovery(plan,frontier)
    outcomes=bundle.get('native_direct_transport_outcomes')
    _require(isinstance(outcomes,list) and len(outcomes)==len(selected),'missing or duplicate direct transport outcomes')
    rows=[]
    for r in outcomes:
        _require(isinstance(r,dict) and r.get('task_id') in selected and r.get('authority')==ROW_AUTHORITY,
                 'unbound native transport outcome')
        task,d=selected[r['task_id']]
        source=d['direct_source'];ident=_identity(state,task,d)
        _require(r.get('candidate')==d['candidate'] and r.get('url')==source['url']
                 and r.get('source_kind')==source['kind'] and r.get('lead_id')==d['lead_id']
                 and r.get('request_fingerprint')==ident['request_fingerprint'],'direct transport outcome misbound')
        pages=[p for p in bundle['pages'] if p.get('url')==source['url'] and p.get('kind')==source['kind']]
        _require(len(pages)<=1,'ambiguous original source body')
        page=pages[0] if pages else None
        readable=bool(page and source['url'] in bundle['candidate_pages'].get(d['candidate'],[])
                      and any(q.get('candidate')==d['candidate'] and q.get('url')==source['url']
                              and q.get('text_sha256')==page.get('text_sha256') and q.get('own_question') is True
                              for q in bundle['question_screen_receipts']))
        if readable:
            body=page.get('text');digest=page.get('text_sha256')
            _require(isinstance(body,str) and hashlib.sha256(body.encode()).hexdigest()==digest,'changed readable source body')
            status=READABLE[d['scope_status']]
        else:
            digest=None
            failed=any(q.get('url')==source['url'] and d['candidate'] in q.get('candidates',[])
                       for q in bundle['retrieval_errors'])
            status='RETRYABLE_TRANSPORT_ERROR' if failed else 'NO_READABLE_PACKET_HOLD'
        _require(r.get('body_sha256')==digest and r.get('status')==status,'transport outcome not derived from actual bundle')
        rows.append(dict(ident,body_sha256=digest,status=status))
    _validate_rows(state,rows,selected)
    discovery,_=_discovery_rows(state,catalog,bundle.get('native_source_search_receipts',[]),discovery_selected,normalize=True)
    return {'protocol':PROTOCOL_V2,'authority':AUTHORITY,'ledger_fingerprint':fingerprint(state),
            'catalog_fingerprint':fingerprint(catalog),'bundle_fingerprint':fingerprint(bundle),
            'records':rows,'discovery_receipts':discovery,'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}


def retain(state,catalog,receipt,origin):
    """Revalidate exact selection; preserve authenticated transport result, not facts."""
    _require(_origin(origin),'protected transport origin required')
    _time(origin['completed_at'])
    fields={'protocol','authority','ledger_fingerprint','catalog_fingerprint','bundle_fingerprint','records',
            'commercial_qualification','rental_authorized','paid_ready'}
    extended=isinstance(receipt,dict) and receipt.get('protocol')==PROTOCOL_V2
    _require(isinstance(receipt,dict) and set(receipt)==(fields|{'discovery_receipts'} if extended else fields)
             and receipt['protocol'] in (PROTOCOL,PROTOCOL_V2) and receipt['authority']==AUTHORITY
             and receipt['ledger_fingerprint']==fingerprint(state) and receipt['catalog_fingerprint']==fingerprint(catalog)
             and is_hash(receipt['bundle_fingerprint']) and receipt['commercial_qualification'] is False
             and receipt['rental_authorized'] is False and type(receipt['paid_ready']) is int and receipt['paid_ready']==0,
             'invalid exact original transport checkpoint')
    plan,frontier=_selected_plan_frontier(state,catalog)
    _validate_rows(state,receipt['records'],_expected_direct(state,catalog,plan,frontier))
    if extended:_,out=_discovery_rows(state,catalog,receipt['discovery_receipts'],_expected_discovery(plan,frontier))
    else:out=copy.deepcopy(state)
    record={'receipt':copy.deepcopy(receipt),'origin':copy.deepcopy(origin)}
    key=fingerprint(record)
    history=out.setdefault(HISTORY,{})
    # Same canonical run/attempt cannot substitute a different artifact or result.
    for prior in history.values():
        p=prior.get('origin',{})
        if (p.get('run_id'),p.get('run_attempt'))==(origin['run_id'],origin['run_attempt']):
            _require(prior==record,'conflicting transport checkpoint for same protected attempt')
    _require(history.setdefault(key,record)==record,'immutable transport receipt collision')
    return out


def _latest_retry_rows(state):
    """Defer one round ONLY for exact failed scopes, not permanent exclusion.

    A future caller may place other eligible work first; if none is available,
    retain this explicit retry/hold frontier. No elapsed-time assumptions.
    """
    valid=[]
    for key,record in state.get(HISTORY,{}).items():
        if not isinstance(record,dict) or set(record)!={'receipt','origin'} or fingerprint(record)!=key or not _origin(record['origin']):continue
        try:
            t=_time(record['origin']['completed_at'])
            r=record['receipt']
            if r['protocol'] not in (PROTOCOL,PROTOCOL_V2) or r['authority']!=AUTHORITY:continue
            valid.append((t,int(record['origin']['run_id']),int(record['origin']['run_attempt']),r,record['origin']))
        except (KeyError,ValueError,TypeError):continue
    if not valid:return []
    latest=max(valid,key=lambda x:x[:3]);receipt,origin=latest[3:]
    from native_pending_review import scopes_for_latest
    unresolved=scopes_for_latest(state,receipt,origin)
    return [r for r in receipt.get('records',[]) if isinstance(r,dict) and set(r)==ROW_FIELDS
            and (r['status'] in FAILURES or r['scope_sha256'] in unresolved) and is_hash(r['scope_sha256'])]


def recent_retry_scopes(state):
    return {r['scope_sha256'] for r in _latest_retry_rows(state)}


def deferred_action_ids(state,actions,catalog):
    # Only the latest protected round's exact failed sources receive a single
    # round of lower scheduling priority. Reconfirm current question and
    # source/frame identity, not just an attempt ID or URL.
    recent={r['task_id']:r for r in _latest_retry_rows(state)}
    if not recent:return set()
    import native_direct_preflight as direct
    import research_policy as policy
    result=set()
    for action in actions:
        ident=policy.action_id(action)
        if ident not in recent:continue
        task=dict(action,decision_id=ident)
        d=direct.retained_direct_task(state,task,catalog,constraint_context=True)
        if d and transport_scope(state,d)==recent[ident]['scope_sha256']:
            result.add(ident)
    return result

PENDING='native_pending_positive_work'


def retain_pending_work(state,work,origin):
    """Persist every accepted question as a hash-only UNSOLVED work item.

    The private packet can be reconstructed from exact protected originals;
    no quote, raw body, reviewer rationale, or different candidate frame is
    written to the durable public ledger. A manifest is not task execution.
    """
    _require(_origin(origin),'original protected run required for pending free work')
    _require(isinstance(work,dict) and work.get('protocol')=='gb2_native_original_positive_free_work_v1'
             and work.get('commercial_qualification') is False and work.get('rental_authorized') is False
             and type(work.get('paid_ready')) is int and work['paid_ready']==0
             and work.get('work_fingerprint')==fingerprint({k:v for k,v in work.items() if k!='work_fingerprint'}),
             'not exact positive free-work packet')
    out=copy.deepcopy(state);pending=out.setdefault(PENDING,{})
    for kind in ('tasks','unrouted'):
        _require(isinstance(work.get(kind),list),'invalid positive question accounting')
        for item in work[kind]:
            source=item['source']
            hashes={k:source[k] for k in ('question_id','source_sha256','quote_sha256')}
            _require(all(is_hash(v) for v in hashes.values()) and isinstance(item.get('next_action'),str)
                     and isinstance(source.get('quote'),str) and hashlib.sha256(source['quote'].encode()).hexdigest()==source['quote_sha256'],
                     'unbound positive question')
            record={'protocol':'gb2_native_pending_positive_work_v1','authority':'UNSOLVED_FREE_WORK_NOT_COMMERCIAL_ADMISSION',
                    **hashes,'original_work_fingerprint':work['work_fingerprint'],
                    'original_request_fingerprint':work['source_request_fingerprint'],
                    'original_response_fingerprint':work['source_response_fingerprint'],
                    'scope_sha256':item.get('scope_sha256'),'task_id':item.get('native_task_id'),
                    'item_fingerprint':fingerprint(item),'disposition':'PENDING_EXACT_FREE_WORK' if kind=='tasks' else 'HOLD_EXACT_SCOPE',
                    'origin':copy.deepcopy(origin)}
            key=fingerprint([origin['run_id'],origin['run_attempt'],hashes['question_id']])
            _require(pending.setdefault(key,record)==record,'conflicting pending accepted question')
    return out


def main():
    """Credential-free same-run exporter; V5 still authenticates artifact origin."""
    import argparse,json,os
    from pathlib import Path
    p=argparse.ArgumentParser()
    for role in ('ledger','catalog','bundle','out'):
        p.add_argument('--'+role,type=Path,required=True)
    a=p.parse_args()
    from native_public_replay_runner import _private_dir, _write_new
    _private_dir(a.out.parent)
    receipt=export(json.loads(a.ledger.read_bytes()),json.loads(a.catalog.read_bytes())['sources'],
                   json.loads(a.bundle.read_bytes()))
    _write_new(a.out,json.dumps(receipt,sort_keys=True,ensure_ascii=False,allow_nan=False).encode())
    print(json.dumps({'transport_record_count':len(receipt['records']),'discovery_record_count':len(receipt['discovery_receipts']),'paid_ready':0,'rental_authorized':False}))


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        raise SystemExit('Native transport checkpoint refused; no state changes or rental.')
