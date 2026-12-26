"""Protected public-frame response intake, scheduling hypotheses only.

A protected caller MUST authenticate the originating run artifact and unique
reviewer comment, and bind original bytes, before retain(). This structural
adapter never verifies commercial facts, creates a dossier, or grants rental.
"""
import copy
import hashlib
import json
from datetime import datetime, timezone

from reviewed_source_priority import fingerprint, flat, is_hash
import native_frame_packet as packet
from native_review_outcomes import origin_valid, review_time, RECHECK_AFTER

PROTOCOL='gb2_native_working_frame_receipt_v1'
AUTHORITY='UNVERIFIED_PROTECTED_FRAME_HYPOTHESIS_ONLY'
FIELDS={'protocol','authority','candidate','candidate_sha256','task_id','lead_id','lead_sha256',
        'row','source','source_request_sha256','public_request_sha256','private_request_sha256',
        'response_sha256','quote_commitments','frame','reviewed_at','origin',
        'commercial_qualification','rental_authorized','paid_ready'}

def valid_origin(origin):
    if not isinstance(origin,dict) or set(origin)!={'run_id','run_attempt','producer_sha','review_comment_id','reviewer_id','review_issue','artifact_id'}:
        return False
    return (origin_valid({k:v for k,v in origin.items() if k!='artifact_id'})
            and type(origin['artifact_id']) is int and origin['artifact_id']>0)

def valid_frame(frame):
    return (isinstance(frame,dict) and set(frame)==set(packet.FIELDS)|{'reached_by'}
            and frame['reached_by'] is None
            and all(isinstance(frame[k],str) and 1<=len(flat(frame[k]))<=320 for k in packet.FIELDS))

def lead_key(url):
    import runtime
    ident=runtime.source_identity(url)
    return hashlib.sha256(json.dumps(ident).encode()).hexdigest() if ident else None

def resolve(state,row,*,as_of=None):
    """Pure scope resolver, safe from within mechanism_frontier sorting.

    No ranking/search call, no write. Any newer dossier, changed candidate,
    source metadata/scope, expired receipt or competing frame holds.
    """
    now=as_of or datetime.now(timezone.utc);name=row.get('business_model')
    book=state.get('investigations',{})
    candidate=book.get('candidates',{}).get(name)
    if not isinstance(candidate,dict) or book.get('dossiers',{}).get(name):return None
    key=lead_key(row.get('url'));lead=state.get('public_discovery_leads',{}).get(key)
    exact={k:row.get(k) for k in ('business_model','url','mechanism','question')}
    if not isinstance(lead,dict) or lead.get('row')!=exact:return None
    matches=[]
    for ident,r in state.get('native_source_receipt_history',{}).items():
        if not isinstance(r,dict) or r.get('protocol')!=PROTOCOL:continue
        if (set(r)!=FIELDS or r.get('authority')!=AUTHORITY or ident!=fingerprint(r)
                or r.get('candidate')!=name or r['candidate_sha256']!=fingerprint(candidate)
                or r['lead_id']!=key or r['lead_sha256']!=fingerprint(lead) or r['row']!=exact
                or not valid_origin(r['origin']) or not valid_frame(r['frame'])
                or r['commercial_qualification'] is not False or r['rental_authorized'] is not False
                or type(r['paid_ready']) is not int or r['paid_ready']!=0
                or not isinstance(r['source'],dict) or r['source'].get('url')!=exact['url']
                or not is_hash(r['source'].get('body_sha256'))
                or not all(is_hash(r[k]) for k in ('source_request_sha256','public_request_sha256','private_request_sha256','response_sha256'))
                or not isinstance(r['quote_commitments'],list) or len(r['quote_commitments'])!=3
                or not all(is_hash(q) for q in r['quote_commitments'])):continue
        try:checked=review_time(r['reviewed_at'])
        except (ValueError,TypeError):continue
        if now.tzinfo is None:raise ValueError('frame clock must be timezone aware')
        if checked<=now<checked+RECHECK_AFTER:matches.append((ident,r))
    if not matches or len({fingerprint(r['frame']) for _,r in matches})!=1:return None
    ident,r=max(matches,key=lambda t:(t[1]['reviewed_at'],t[0]))
    return {'receipt_id':ident,'frame':copy.deepcopy(r['frame'])}

def retain(state,catalog,request,response,origin,reviewed_at):
    """Exact first direct frame only; no arbitrary opportunities or ledger evidence."""
    import runtime
    import native_direct_preflight as direct
    import research_preflight as pre
    if (not valid_origin(origin) or request.get('context')!={'GITHUB_RUN_ID':origin['run_id'],'GITHUB_RUN_ATTEMPT':origin['run_attempt'],'GITHUB_SHA':origin['producer_sha']}
            or review_time(reviewed_at)<review_time(request['issued_at'])
            or request.get('ledger_fingerprint')!=pre.fingerprint(state)
            or request.get('catalog_fingerprint')!=pre.fingerprint(catalog)
            or not is_hash(request.get('bundle_fingerprint'))):
        raise ValueError('unbound framing artifact origin')
    hypotheses=packet.validate_public(request,response)
    _,frontier=runtime.mechanism_frontier(state,catalog,autonomous=True)
    selected={t['decision_id']:t for t in frontier['selected']}
    request_tasks={t['task_id']:t for t in request['tasks']}
    if len(request_tasks)!=len(request['tasks']):raise ValueError('duplicate native framing task')
    book=state['investigations'];out=copy.deepcopy(state);records=[]
    # Require exact currently selected direct task for every public row,
    # including explicit insufficient frames. Never substitute a source search.
    for task_id,t in request_tasks.items():
        task=selected.get(task_id)
        d=direct.retained_direct_task(state,task,catalog) if task else None
        if (not d or d['scope_status']!='UNSCOPED_SOURCE_TRANSPORT_ONLY'
                or t['candidate']!=d['candidate'] or t['request_fingerprint']!=pre.fingerprint(d['request'])
                or t['question']!=d['request']['question'] or book.get('dossiers',{}).get(d['candidate'])
                or len(t['sources'])!=1 or t['sources'][0]['url']!=d['direct_source']['url']
                or t['sources'][0]['kind']!=d['direct_source']['kind']):
            raise ValueError('frame not bound to exact selected direct source')
    for h in hypotheses:
        t=request_tasks[h['task_id']];task=selected[h['task_id']];d=direct.retained_direct_task(state,task,catalog)
        name=d['candidate'];lead=state['public_discovery_leads'][d['lead_id']]
        source={k:t['sources'][0][k] for k in ('url','kind','body_sha256')}
        r={'protocol':PROTOCOL,'authority':AUTHORITY,'candidate':name,'candidate_sha256':fingerprint(book['candidates'][name]),
           'task_id':h['task_id'],'lead_id':d['lead_id'],'lead_sha256':fingerprint(lead),'row':dict(lead['row']),
           'source':source,'source_request_sha256':h['source_request_fingerprint'],'public_request_sha256':fingerprint(request),
           'private_request_sha256':h['framing_request_fingerprint'],'response_sha256':h['framing_response_fingerprint'],
           'quote_commitments':h['quote_commitments'],'frame':h['frame'],'reviewed_at':reviewed_at,'origin':dict(origin),
           'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        rid=fingerprint(r);history=out.setdefault('native_source_receipt_history',{})
        if history.setdefault(rid,r)!=r:raise ValueError('immutable frame receipt collision')
        records.append(rid)
    return out,records
