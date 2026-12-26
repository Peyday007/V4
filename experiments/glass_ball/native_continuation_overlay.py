"""Bounded cumulative scheduling overlay. No commercial facts or raw source bodies.

Protected callers must authenticate baseline, catalog, canonical predecessor,
producer and artifact digest before restoration. This is structural validation,
not a substitute for that trust boundary. Export only after original replay.
"""
import copy
import hashlib
import json
import re

import native_frame_replay as frame
import native_positive_consumer as positive
import native_review_outcomes as review
import native_transport_replay as transport
from native_selection_clock import parse
from reviewed_source_priority import fingerprint,is_hash

PROTOCOL='gb2_native_scheduling_overlay_v1'
AUTHORITY='SCHEDULING_ONLY_REQUIRES_PROTECTED_CANONICAL_PREDECESSOR'
HISTORIES={'native_source_receipt_history',transport.HISTORY,transport.PENDING,positive.HISTORY}
MAPS=HISTORIES|{'search_receipts','public_discovery_leads'}
DISCOVERY_FIELDS={'task_id','candidate','query','request_fingerprint','lead_count','leads','provider_errors','authority'}
TRANSITION_FIELDS={'protocol','search_key','prior_sha256','next_sha256','original_ledger_fingerprint'}
PENDING_FIELDS={'protocol','authority','question_id','source_sha256','quote_sha256','original_work_fingerprint',
                'original_request_fingerprint','original_response_fingerprint','scope_sha256','task_id',
                'item_fingerprint','disposition','origin'}
POSITIVE_FIELDS={'protocol','authority','question_id','source_sha256','quote_sha256','scope_sha256',
                 'frame_fingerprint','original_work_fingerprint','item_fingerprint','literal_reference_sha256',
                 'literal_type','disposition','unresolved','linked_existing_native_tasks','original_source_origin',
                 'commercial_qualification','rental_authorized','paid_ready'}
SEARCH_FIELDS={'model','facet','variant','question','attempts','decision_index','query','lead_ids','provider_errors','authority'}
MANIFEST_FIELDS={'protocol','authority','base_sha256','catalog_sha256','state_sha256','generation',
                 'previous_checkpoint_sha256','previous_state_sha256','origin','selection_at','maps',
                 'commercial_qualification','rental_authorized','paid_ready'}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def _hash_or_none(value):
    return value is None or is_hash(value)

def _id(value):
    return isinstance(value,str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,96}',value) is not None

def _noauthority(r):
    return r.get('commercial_qualification') is False and r.get('rental_authorized') is False and type(r.get('paid_ready')) is int and r['paid_ready']==0

def _safe_errors(rows):
    return isinstance(rows,list) and len(rows)<=8 and all(isinstance(e,dict) and set(e)=={'provider','error'}
        and e['provider'] in ('bing_rss','sec_full_text') and e['error']=='Provider transport error; source contents unknown.' for e in rows)

def _discovery_row(r):
    from public_discovery import public_url
    return (isinstance(r,dict) and set(r)==DISCOVERY_FIELDS and r['authority']=='UNVERIFIED_NATIVE_DISCOVERY_METADATA_ONLY'
            and _id(r['task_id']) and is_hash(r['request_fingerprint'])
            and isinstance(r['candidate'],str) and isinstance(r['query'],str)
            and type(r['lead_count']) is int and isinstance(r['leads'],list) and 0<=len(r['leads'])==r['lead_count']<=4
            and _safe_errors(r['provider_errors']) and all(isinstance(x,dict) and set(x)=={'url','title','provider'}
            and public_url(x['url']) and isinstance(x['title'],str) and len(x['title'])<=240
            and x['provider'] in ('bing_rss','sec_full_text') for x in r['leads']))

def _transport_record(r):
    if set(r)!={'receipt','origin'} or not transport._origin(r['origin']):return False
    p=r['receipt'];fields={'protocol','authority','ledger_fingerprint','catalog_fingerprint','bundle_fingerprint',
                          'records','commercial_qualification','rental_authorized','paid_ready'}
    if not isinstance(p,dict) or p.get('protocol') not in (transport.PROTOCOL,transport.PROTOCOL_V2):return False
    extended=p['protocol']==transport.PROTOCOL_V2
    if (set(p)!=(fields|{'discovery_receipts'} if extended else fields)
        or p['authority']!=transport.AUTHORITY or not _noauthority(p)
        or not all(is_hash(p[k]) for k in ('ledger_fingerprint','catalog_fingerprint','bundle_fingerprint'))
        or not isinstance(p['records'],list)):return False
    if extended and (not isinstance(p['discovery_receipts'],list) or not all(_discovery_row(x) for x in p['discovery_receipts'])):return False
    return all(isinstance(x,dict) and set(x)==transport.ROW_FIELDS and _id(x['task_id']) and x['status'] in transport.STATUSES
        and all(is_hash(x[k]) for k in ('task_sha256','scope_sha256','lead_id','request_fingerprint','url_sha256'))
        and (is_hash(x['body_sha256']) if x['status'] not in transport.FAILURES else x['body_sha256'] is None)
        and x['source_kind'] in ('web','filing') for x in p['records'])

def _history(key,r,kind):
    require(isinstance(r,dict),'invalid scheduling history')
    if kind==transport.HISTORY:
        require(key==fingerprint(r) and _transport_record(r),'invalid transport history')
    elif kind==transport.PENDING:
        require(set(r)==PENDING_FIELDS and r['protocol']=='gb2_native_pending_positive_work_v1'
                and r['authority']=='UNSOLVED_FREE_WORK_NOT_COMMERCIAL_ADMISSION' and transport._origin(r['origin'])
                and key==fingerprint([r['origin']['run_id'],r['origin']['run_attempt'],r['question_id']])
                and all(is_hash(r[k]) for k in PENDING_FIELDS if k.endswith('fingerprint') or k in ('question_id','source_sha256','quote_sha256'))
                and _hash_or_none(r['scope_sha256']) and (r['task_id'] is None or _id(r['task_id']))
                and r['disposition'] in ('PENDING_EXACT_FREE_WORK','HOLD_EXACT_SCOPE'),'invalid pending-work history')
    elif kind==positive.HISTORY:
        require(key==fingerprint(r) and set(r)==POSITIVE_FIELDS and r['protocol']==positive.PROTOCOL and r['authority']==positive.AUTHORITY
                and _noauthority(r) and review.origin_valid(r['original_source_origin']) and r['unresolved']==positive.UNKNOWN
                and all(is_hash(r[k]) for k in ('question_id','source_sha256','quote_sha256','original_work_fingerprint','item_fingerprint'))
                and all(_hash_or_none(r[k]) for k in ('scope_sha256','frame_fingerprint','literal_reference_sha256'))
                and (r['literal_type'] is None or r['literal_type'] in ('conditional_permit_requirement','marketplace_fee_percent','prepayment_hold_condition','assistant_permission_condition','assistant_registration_requirement','owner_listing_insurance_not_required','rental_coverage_required'))
                and ((is_hash(r['literal_reference_sha256']) and r['literal_type'] is not None and r['disposition']=='SOURCE_PROPOSITION_EXTRACTED_APPLICABILITY_OPEN') or (r['literal_reference_sha256'] is None and r['literal_type'] is None and r['disposition']=='HOLD_EXACT_SCOPE_OR_EXTRACTION'))
                and isinstance(r['linked_existing_native_tasks'],list)
                and all(isinstance(x,dict) and set(x)=={'task_id','request_fingerprint'} and _id(x['task_id']) and is_hash(x['request_fingerprint']) for x in r['linked_existing_native_tasks']),
                'invalid positive extraction history')
    elif kind=='native_source_receipt_history':
        require(key==fingerprint(r),'changed source scheduling history')
        protocol=r.get('protocol')
        if protocol==review.PROTOCOL:
            require(set(r)==review.FIELDS and r['authority']==review.AUTHORITY and review.origin_valid(r['origin'])
                    and all(is_hash(r[k]) for k in review.HASH_FIELDS)
                    and r['disposition'] in ('REVIEWED_INSUFFICIENT','REVIEWED_CONSTRAINT_CONTEXT'),'invalid source review history')
            parse(r['reviewed_at'])
        elif protocol in (frame.PROTOCOL,frame.INSUFFICIENT_PROTOCOL):
            insufficient=protocol==frame.INSUFFICIENT_PROTOCOL
            require(set(r)==frame.FIELDS and r['authority']==(frame.INSUFFICIENT_AUTHORITY if insufficient else frame.AUTHORITY)
                    and frame.valid_origin(r['origin']) and _noauthority(r)
                    and (r['frame'] is None if insufficient else frame.valid_frame(r['frame']))
                    and isinstance(r['source'],dict) and set(r['source'])=={'url','kind','body_sha256'}
                    and is_hash(r['source']['body_sha256']) and isinstance(r['row'],dict)
                    and set(r['row'])=={'business_model','url','mechanism','question'}
                    and r['source']['url']==r['row']['url']
                    and isinstance(r['quote_commitments'],list) and len(r['quote_commitments'])==(0 if insufficient else 3)
                    and all(is_hash(q) for q in r['quote_commitments'])
                    and all(is_hash(r[k]) for k in ('candidate_sha256','lead_id','lead_sha256','source_request_sha256','public_request_sha256',
                                                   'private_request_sha256','response_sha256')),'invalid frame history')
            parse(r['reviewed_at'])
        elif protocol=='gb2_native_pending_review_hold_v1':
            import native_pending_review as pending
            pending.validate_shape(r)
        elif protocol=='gb2_native_discovery_retry_transition_v1':
            require(set(r)==TRANSITION_FIELDS and all(is_hash(r[k]) for k in ('prior_sha256','next_sha256','original_ledger_fingerprint'))
                    and isinstance(r['search_key'],str),'invalid discovery retry transition')
        else:
            require(set(r)=={'starting_ledger_fingerprint','catalog_fingerprint','receipt'}
                    and all(is_hash(r[k]) for k in ('starting_ledger_fingerprint','catalog_fingerprint')) and _discovery_row(r['receipt']),
                    'unrecognized discovery history')

def _delta(base,state):
    require({k:v for k,v in base.items() if k not in MAPS}=={k:v for k,v in state.items() if k not in MAPS},
            'overlay cannot change commercial state')
    delta={}
    for kind in sorted(MAPS):
        original=base.get(kind,{});current=state.get(kind,{})
        require(isinstance(original,dict) and isinstance(current,dict) and original.keys()<=current.keys(),'removed scheduling records')
        # Preserve absence vs explicit empty namespace for exact reconstruction.
        if kind in base:require(kind in state,'removed scheduling namespace')
        if kind not in state:continue
        changed={k:v for k,v in current.items() if k not in original or v!=original[k]}
        if kind!='search_receipts':
            require(not(set(changed)&set(original)),'rewritten immutable scheduling record')
        if changed or kind not in base:delta[kind]=copy.deepcopy(changed)
    return delta

def _validate_metadata(base,out,delta):
    import runtime
    import public_discovery
    history=delta.get('native_source_receipt_history',{})
    rows=[r['receipt'] for r in history.values() if 'receipt' in r and 'starting_ledger_fingerprint' in r]
    transitions=[r for r in history.values() if r.get('protocol')=='gb2_native_discovery_retry_transition_v1']
    for key,lead in delta.get('public_discovery_leads',{}).items():
        require(isinstance(lead,dict) and set(lead)=={'row','query','title','provider','authority'}
                and lead['authority']=='UNVERIFIED_DISCOVERY_METADATA_ONLY' and isinstance(lead['row'],dict)
                and set(lead['row'])=={'url','business_model','mechanism','question'},'invalid discovery lead metadata')
        url=lead['row']['url'];require(public_discovery.public_url(url),'nonpublic discovery lead')
        require(key==hashlib.sha256(json.dumps(runtime.source_identity(url)).encode()).hexdigest()
                and any(r['candidate']==lead['row']['business_model'] and r['query']==lead['query']
                        and {'url':url,'title':lead['title'],'provider':lead['provider']} in r['leads'] for r in rows),
                'new lead missing exact original discovery receipt')
    for key,r in delta.get('search_receipts',{}).items():
        require(isinstance(r,dict) and set(r)==SEARCH_FIELDS and r['variant']=='decisive' and r['authority']=='UNVERIFIED_DISCOVERY_METADATA_ONLY'
                and key==runtime.decisive_search_key(r['model'],r['question']) and type(r['attempts']) is int
                and r['decision_index']==len(base.get('research_decisions',[])) and _safe_errors(r['provider_errors'])
                and isinstance(r['lead_ids'],list) and len(r['lead_ids'])==len(set(r['lead_ids']))>0,
                'invalid changed search scheduling receipt')
        old=base.get('search_receipts',{}).get(key)
        require(r['attempts']==(old.get('attempts',0) if old else 0)+1,'search attempt denominator changed')
        if old is not None:
            require(not old.get('lead_ids') and any(t['search_key']==key and t['prior_sha256']==fingerprint(old)
                    and t['next_sha256']==fingerprint(r) for t in transitions),'search replacement lacks exact retry transition')
        leads=[out.get('public_discovery_leads',{}).get(k) for k in r['lead_ids']]
        require(all(l and l['row']['business_model']==r['model'] and l['row']['mechanism']==r['facet'] and l['row']['question']==r['question']
                    and l['query']==r['query'] for l in leads),'unmatched discovery search leads')
        require(any(x['candidate']==r['model'] and x['query']==r['query'] and x['provider_errors']==r['provider_errors']
                    and all({'url':l['row']['url'],'title':l['title'],'provider':l['provider']} in x['leads'] for l in leads)
                    for x in rows),'search update missing exact original discovery receipt')
    # Every introduced lead must have a scoped search receipt, not an orphan.
    for key in delta.get('public_discovery_leads',{}):
        require(sum(key in r['lead_ids'] for r in delta.get('search_receipts',{}).values())==1,
                'orphan or multiply assigned introduced discovery lead')

def _reconstruct(base,delta):
    require(isinstance(delta,dict) and delta.keys()<=MAPS,'unexpected overlay namespace')
    out=copy.deepcopy(base)
    for kind,records in delta.items():
        require(isinstance(records,dict),'invalid overlay map')
        target=out.setdefault(kind,{})
        for key,r in records.items():
            if kind!='search_receipts':require(key not in target,'overwritten original scheduling record')
            if kind in HISTORIES:_history(key,r,kind)
            target[key]=copy.deepcopy(r)
    _validate_metadata(base,out,delta)
    from native_pending_review import PROTOCOL as PENDING_REVIEW_PROTOCOL,bind
    for row in delta.get('native_source_receipt_history',{}).values():
        if row.get('protocol')!=PENDING_REVIEW_PROTOCOL:continue
        matches=[x for x in out.get(transport.HISTORY,{}).values() if x.get('origin')==row['origin']]
        require(len(matches)==1,'pending review overlay missing original protected transport')
        bind(row,matches[0]['receipt'],matches[0]['origin'])
    require(_delta(base,out)==delta,'noncanonical overlay')
    return out

def restore(base,catalog,manifest,*,expected_sha256):
    """Expected semantic fingerprint MUST come from authenticated protected artifact."""
    require(is_hash(expected_sha256) and fingerprint(manifest)==expected_sha256
            and isinstance(manifest,dict) and set(manifest)==MANIFEST_FIELDS
            and manifest['protocol']==PROTOCOL and manifest['authority']==AUTHORITY and _noauthority(manifest)
            and manifest['base_sha256']==fingerprint(base) and manifest['catalog_sha256']==fingerprint(catalog)
            and type(manifest['generation']) is int and manifest['generation']>=1 and transport._origin(manifest['origin'])
            and is_hash(manifest['previous_state_sha256']) and _hash_or_none(manifest['previous_checkpoint_sha256'])
            and (manifest['previous_checkpoint_sha256'] is None)==(manifest['generation']==1),'invalid pinned continuation manifest')
    require(parse(manifest['selection_at'])<=parse(manifest['origin']['completed_at']),'selection time after original completion')
    if manifest['generation']==1:require(manifest['previous_state_sha256']==fingerprint(base),'wrong bootstrap predecessor')
    restored=_reconstruct(base,manifest['maps'])
    require(fingerprint(restored)==manifest['state_sha256'],'changed restored state fingerprint')
    return restored

def export(base,catalog,state,*,origin,selection_at,previous=None,expected_previous_sha256=None):
    """Produce cumulative delta from fixed authenticated baseline and exact predecessor."""
    require(transport._origin(origin),'protected completed original identity required')
    require(parse(selection_at)<=parse(origin['completed_at']),'invalid original selection time')
    if previous is None:
        require(expected_previous_sha256 is None,'missing expected predecessor')
        prior=base;generation=1
    else:
        prior=restore(base,catalog,previous,expected_sha256=expected_previous_sha256)
        generation=previous['generation']+1
        old=previous['origin']
        require(origin['run_id']!=old['run_id'] and origin['run_id'] not in {r.get('origin',{}).get('run_id') for r in prior.get(transport.HISTORY,{}).values()} and parse(selection_at)>=parse(old['completed_at']),
                'non-successor original run or time')
    increment=_delta(prior,state)
    for key in increment.get('search_receipts',{}):
        require(not prior.get('search_receipts',{}).get(key,{}).get('lead_ids'),'cannot replace successful predecessor search')
    delta=_delta(base,state)
    require(_reconstruct(base,delta)==state,'overlay cannot reproduce exact state')
    manifest={'protocol':PROTOCOL,'authority':AUTHORITY,'base_sha256':fingerprint(base),
              'catalog_sha256':fingerprint(catalog),'state_sha256':fingerprint(state),'generation':generation,
              'previous_checkpoint_sha256':expected_previous_sha256,'previous_state_sha256':fingerprint(prior),
              'origin':copy.deepcopy(origin),'selection_at':selection_at,'maps':delta,
              'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
    restore(base,catalog,manifest,expected_sha256=fingerprint(manifest))
    return manifest
