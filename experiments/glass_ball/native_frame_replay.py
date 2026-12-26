"""Protected public-frame response intake, scheduling hypotheses only.

A protected caller MUST authenticate the originating run artifact and unique
reviewer comment, and bind original bytes, before retain(). This structural
adapter never verifies commercial facts, creates a dossier, or grants rental.
"""
import copy
import hashlib
import json
from datetime import datetime, timezone

from native_selection_clock import now as selection_now
from reviewed_source_priority import fingerprint, flat, is_hash
import native_frame_packet as packet
from native_review_outcomes import origin_valid, review_time, RECHECK_AFTER

PROTOCOL='gb2_native_working_frame_receipt_v1'
AUTHORITY='UNVERIFIED_PROTECTED_FRAME_HYPOTHESIS_ONLY'
INSUFFICIENT_PROTOCOL='gb2_native_insufficient_frame_receipt_v1'
INSUFFICIENT_AUTHORITY='PROTECTED_FRAME_INSUFFICIENCY_SCHEDULING_ONLY'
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

def _matching_records(state,row,*,as_of=None):
    """Pure scope resolver, safe from within mechanism_frontier sorting.

    No ranking/search call, no write. Any newer dossier, changed candidate,
    source metadata/scope, expired receipt or competing frame holds.
    """
    now=as_of or selection_now();name=row.get('business_model')
    if now.tzinfo is None:raise ValueError('frame clock must be timezone aware')
    book=state.get('investigations',{})
    candidate=book.get('candidates',{}).get(name)
    if not isinstance(candidate,dict) or book.get('dossiers',{}).get(name):return []
    key=lead_key(row.get('url'));lead=state.get('public_discovery_leads',{}).get(key)
    exact={k:row.get(k) for k in ('business_model','url','mechanism','question')}
    if not isinstance(lead,dict) or lead.get('row')!=exact:return []
    matches=[]
    for ident,r in state.get('native_source_receipt_history',{}).items():
        if not isinstance(r,dict) or r.get('protocol') not in (PROTOCOL,INSUFFICIENT_PROTOCOL):continue
        insufficient=r['protocol']==INSUFFICIENT_PROTOCOL
        if (set(r)!=FIELDS or r.get('authority')!=(INSUFFICIENT_AUTHORITY if insufficient else AUTHORITY) or ident!=fingerprint(r)
                or r.get('candidate')!=name or r['candidate_sha256']!=fingerprint(candidate)
                or r['lead_id']!=key or r['lead_sha256']!=fingerprint(lead) or r['row']!=exact
                or not valid_origin(r['origin']) or (r['frame'] is not None if insufficient else not valid_frame(r['frame']))
                or r['commercial_qualification'] is not False or r['rental_authorized'] is not False
                or type(r['paid_ready']) is not int or r['paid_ready']!=0
                or not isinstance(r['source'],dict) or r['source'].get('url')!=exact['url']
                or not is_hash(r['source'].get('body_sha256'))
                or not all(is_hash(r[k]) for k in ('source_request_sha256','public_request_sha256','private_request_sha256','response_sha256'))
                or not isinstance(r['quote_commitments'],list) or len(r['quote_commitments'])!=(0 if insufficient else 3)
                or not all(is_hash(q) for q in r['quote_commitments'])):continue
        try:checked=review_time(r['reviewed_at'])
        except (ValueError,TypeError):continue
        if checked<=now<checked+RECHECK_AFTER:matches.append((ident,r))
    return matches

def resolve(state,row,*,as_of=None):
    matches=[(ident,r) for ident,r in _matching_records(state,row,as_of=as_of) if r['protocol']==PROTOCOL]
    if not matches or len({fingerprint(r['frame']) for _,r in matches})!=1:return None
    ident,r=max(matches,key=lambda t:(t[1]['reviewed_at'],t[0]))
    return {'receipt_id':ident,'frame':copy.deepcopy(r['frame'])}

def reviewed_insufficient(state,row,*,as_of=None):
    """Suppress only a bounded exact unframed attempt, never a candidate.
    Positive or competing hypotheses remain visible to subsequent review.
    """
    matches=_matching_records(state,row,as_of=as_of)
    return bool(matches) and all(r['protocol']==INSUFFICIENT_PROTOCOL for _,r in matches)

def retain(state,catalog,request,response,origin,reviewed_at,*,transport_lane=None,transport_state=None):
    """Exact selected direct or authentically discovered source framing only."""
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
    # Every framing task must bind the original frontier. For a same-run
    # discovery, use only metadata already structurally rederived from the
    # authenticated transport checkpoint, never a new search or arbitrary lead.
    if (transport_lane is None)!=(transport_state is None):
        raise ValueError('partial protected discovery transport input')
    transport_receipt=transport_lane['receipt'] if transport_lane is not None else None
    if transport_receipt is not None:
        if transport_receipt['bundle_fingerprint']!=request['bundle_fingerprint']:
            raise ValueError('framing/transport bundle mismatch')
    anchors={}
    for task_id,t in request_tasks.items():
        task=selected.get(task_id);name=t['candidate']
        if not task or task['model']!=name or name not in book.get('candidates',{}) or book.get('dossiers',{}).get(name):
            raise ValueError('unselected or already framed native candidate')
        d=direct.retained_direct_task(state,task,catalog)
        if d:
            if (d['scope_status']!='UNSCOPED_SOURCE_TRANSPORT_ONLY'
                    or t['candidate']!=d['candidate'] or t['request_fingerprint']!=pre.fingerprint(d['request'])
                    or t['question']!=d['request']['question'] or len(t['sources'])!=1
                    or t['sources'][0]['url']!=d['direct_source']['url'] or t['sources'][0]['kind']!=d['direct_source']['kind']):
                raise ValueError('frame not bound to exact selected direct source')
            if transport_receipt is not None:
                matches=[r for r in transport_receipt['records'] if r['task_id']==task_id and r['lead_id']==d['lead_id']
                         and r['body_sha256']==t['sources'][0]['body_sha256'] and r['status']=='READABLE_UNSCOPED_CONTEXT_ONLY']
                if len(matches)!=1:raise ValueError('framing direct body not bound to actual transport')
            anchors[task_id]=[(d['lead_id'],state['public_discovery_leads'][d['lead_id']],t['sources'][0])]
        elif transport_receipt is not None and task.get('kind')=='source_search' and task.get('variant')=='decisive':
            req=runtime.decisive_source_request(state,name,catalog)
            matches=[r for r in transport_receipt.get('discovery_receipts',[]) if r['task_id']==task_id and r['candidate']==name
                     and r['request_fingerprint']==pre.fingerprint(req) and r['query']==' '.join(req['query'].split())]
            if len(matches)!=1 or t['question']!=req['question'] or t['request_fingerprint']!=pre.fingerprint(req):
                raise ValueError('framing not bound to exact original selected discovery')
            receipt=matches[0];record={'starting_ledger_fingerprint':pre.fingerprint(state),
                    'catalog_fingerprint':pre.fingerprint(catalog),'receipt':receipt}
            if transport_state.get('native_source_receipt_history',{}).get(pre.fingerprint(record))!=record:
                raise ValueError('missing exact rederived original discovery receipt')
            if not 1<=len(t['sources'])<=2 or len({s['url'] for s in t['sources']})!=len(t['sources']):
                raise ValueError('invalid exact discovered framing source denominator')
            links=[]
            for source in t['sources']:
                options=[l for l in receipt['leads'] if l['url']==source['url'] and
                         {'bing_rss':'web','sec_full_text':'filing'}.get(l['provider'])==source['kind']]
                key=lead_key(source['url']);lead=transport_state.get('public_discovery_leads',{}).get(key)
                row={'url':source['url'],'business_model':name,'mechanism':req['facet'],'question':req['question']}
                if len(options)!=1 or not lead or lead['row']!=row or lead['title']!=options[0]['title'] or lead['provider']!=options[0]['provider']:
                    raise ValueError('foreign or mismatched discovered framing source')
                links.append((key,lead,source))
            anchors[task_id]=links
        else:
            raise ValueError('frame not bound to selected direct or authenticated discovery')
    framed={h['task_id']:h for h in hypotheses}
    responses={r['id']:r for r in response['decisions']}
    # Positive hypotheses are attached only to actual quote-contributing
    # sources; not to other sources merely included in the request. Each
    # anchor retains the full frame request/response commitment. Insufficient
    # applies only to exact sources presented, never to the candidate.
    for task_id,t in request_tasks.items():
        h=framed.get(task_id);name=t['candidate']
        used={q['url'] for q in responses[t['id']]['quotes']} if h else {s['url'] for s in t['sources']}
        for key,lead,raw_source in anchors[task_id]:
            if raw_source['url'] not in used:continue
            source={k:raw_source[k] for k in ('url','kind','body_sha256')}
            r={'protocol':PROTOCOL if h else INSUFFICIENT_PROTOCOL,'authority':AUTHORITY if h else INSUFFICIENT_AUTHORITY,'candidate':name,'candidate_sha256':fingerprint(book['candidates'][name]),
               'task_id':task_id,'lead_id':key,'lead_sha256':fingerprint(lead),'row':dict(lead['row']),
               'source':source,'source_request_sha256':t['request_fingerprint'],'public_request_sha256':fingerprint(request),
               'private_request_sha256':request['private_request_fingerprint'],'response_sha256':fingerprint(response),
               'quote_commitments':h['quote_commitments'] if h else [],'frame':h['frame'] if h else None,'reviewed_at':reviewed_at,'origin':dict(origin),
               'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
            rid=fingerprint(r);history=out.setdefault('native_source_receipt_history',{})
            if history.setdefault(rid,r)!=r:raise ValueError('immutable frame receipt collision')
            records.append(rid)
    return out,records
