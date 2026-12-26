"""Exact retained decisive discovery leads -> free source transport only.

Call with each task from the current native frontier's selected list. This
adapter is not a second chooser, claim admission, source review or authority.
"""
import hashlib
import json
import re

import investigation
import public_discovery
import runtime


CONSTRAINT_SCOPE = "RETAINED_CONSTRAINT_CONTEXT_HYPOTHESIS"

def constraint_context_hint(lead):
    """Honor an explicit checkpoint description, not a provider title or inferred legality."""
    return (lead.get("provider")=="public_connector"
            and lead.get("title_authority")=="CHECKPOINT_DESCRIPTION_NOT_PROVIDER_TITLE"
            and bool(re.search(r"\b(?:scope|context)\s+only\b",lead.get("title",""),re.I))
            and bool(re.search(r"\b(?:permit|permission|legal|licen[cs]e)\b",lead.get("title",""),re.I))
            and bool(re.search(r"\bconstraints?\b",lead.get("title",""),re.I)))


def retained_direct_task(state, task, catalog, *, constraint_context=False):
    """Return no-search transport metadata or None for an unbound task."""
    if task.get('kind') not in {'direct_probe','direct_deep'}:
        return None
    name, facet, question, url = (task.get(k) for k in ('model','facet','question','root'))
    if not (isinstance(name,str) and isinstance(facet,str) and isinstance(question,str)
            and isinstance(task.get('decision_id'),str) and task['decision_id']
            and public_discovery.public_url(url) and not runtime.excluded_affiliate(url,question)):
        return None
    book=state.get('investigations',{})
    candidate=book.get('candidates',{}).get(name)
    if not isinstance(candidate,dict):
        return None
    try:
        request=runtime.decisive_source_request(state,name,catalog)
    except (ValueError,KeyError,TypeError):
        return None
    if request.get('question')!=question or request.get('facet')!=facet:
        return None
    receipt=state.get('search_receipts',{}).get(runtime.decisive_search_key(name,question),{})
    if (receipt.get('authority')!='UNVERIFIED_DISCOVERY_METADATA_ONLY' or receipt.get('variant')!='decisive'
            or receipt.get('model')!=name or receipt.get('facet')!=facet or receipt.get('question')!=question
            or receipt.get('query')!=request.get('query') or not isinstance(receipt.get('lead_ids'),list)):
        return None
    key=hashlib.sha256(json.dumps(runtime.source_identity(url)).encode()).hexdigest()
    if key not in receipt['lead_ids']:
        return None
    lead=state.get('public_discovery_leads',{}).get(key,{})
    row=lead.get('row',{})
    provider=lead.get('provider')
    kind={'bing_rss':'web','duckduckgo_html':'web','sec_full_text':'filing','public_connector':'web'}.get(provider)
    if not (kind and lead.get('authority')=='UNVERIFIED_DISCOVERY_METADATA_ONLY'
            and lead.get('query')==receipt['query'] and isinstance(lead.get('title'),str)
            and row=={'url':url,'business_model':name,'mechanism':facet,'question':question}
            and not runtime.excluded_affiliate(url,lead['title'],question)):
        return None
    if provider=='public_connector' and lead.get('connector_receipt_id') not in receipt.get('connector_receipt_ids',[]):
        return None
    # Reuse native scope eligibility, never a generic existing catalog row.
    if not any(r.get('url')==url and r.get('business_model')==name and r.get('mechanism')==facet
               and r.get('question')==question and r.get('public_discovery') is True and r.get('metadata_eligible') is True
               for r in runtime.catalog_with_discovered(state,catalog)):
        return None
    prior=book.get('dossiers',{}).get(name,[])
    compatible=investigation.compatible_dossiers(candidate,prior)
    frame=(compatible[-1].get('frame') or None) if compatible else None
    working=None
    if constraint_context and frame is None and not prior:
        from native_frame_replay import resolve
        working=resolve(state,lead['row'])
        if working:frame=working['frame']
    scoped=bool(isinstance(frame,dict) and all(isinstance(frame.get(k),str) and frame[k].strip()
                                             for k in ('customer','job','business')))
    phrase=' '.join(request['query'].split())
    if not 3<=len(phrase)<=80:
        return None
    q={'kind':kind,'phrase':phrase,'to_learn':question+(
        ' Treat every price and cost in the historical frame as an unverified hypothesis; verify the same buyer, transaction, operator role and unit or explicitly contradict the assumption.' if scoped else
        ' No exact buyer or transaction frame is established. Collect untrusted source context only; do not admit a commercial finding.'),
        'decision_target':'dimension_unit_margin' if scoped else None}
    status='EXACT_RETAINED_FRAME_HYPOTHESIS' if scoped else 'UNSCOPED_SOURCE_TRANSPORT_ONLY'
    if constraint_context and scoped and constraint_context_hint(lead):
        # The original decisive margin question remains outstanding. A
        # separately scoped public-rule question can be independently checked
        # without treating event/operator-level obligations as per-sale price.
        status=CONSTRAINT_SCOPE
        q={'kind':kind,'phrase':phrase,
           'to_learn':'For the retained operator, buyer and transaction, what conditional permit, permission, fee or approval-timing requirement does this source explicitly establish? Do not infer actual authorization, paid demand, per-unit price, allocated cost or profitability.',
           'decision_target':'dimension_legality'}
    return {'task_id':task['decision_id'],'candidate':name,'request':request,
            'scope_status':status,
            'query':q,'direct_source':{'kind':kind,'url':url,'title':lead['title']},
            'lead_id':key,'frame':dict(frame) if scoped else None,
            **({'working_frame_receipt_id':working['receipt_id']} if working else {}),
            'authority':'UNVERIFIED_NATIVE_DIRECT_TRANSPORT_ONLY','search_required':False}
