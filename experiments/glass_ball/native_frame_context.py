"""Private framing context from exact native unscoped CPU transport.

No new scope, source read, claim, review, selection, or rental authorization.
The caller passes the original starting ledger and the already-validated
native resume copy, not a later ledger with a different frontier.
"""
import hashlib

import investigation as inv
import native_direct_preflight as direct
import research_preflight as pre
import runtime

AUTHORITY='UNTRUSTED_NATIVE_CONTEXT_FOR_FRAME_HYPOTHESIS_ONLY'
UNSCOPED='UNSCOPED_SOURCE_TRANSPORT_ONLY'
MAX_PAGES=2
EXCERPT_LIMIT=3300


def _one(rows,condition):
    matches=[r for r in rows if isinstance(r,dict) and condition(r)]
    return matches[0] if len(matches)==1 else None


def contexts(start,bundle,catalog,resumed):
    if (not bundle or bundle.get('focus') or bundle.get('protocol')!='gb2_cpu_preflight_v1'
            or bundle.get('ledger_fingerprint')!=pre.fingerprint(start)
            or bundle.get('native_catalog_fingerprint')!=pre.fingerprint(catalog)):
        return {}
    book=start['investigations']
    candidates=[c for c in bundle.get('candidates',[]) if isinstance(c,dict)
                and c.get('frame') is None and c.get('native_decisive_task',{}).get('scope_status')==UNSCOPED
                and c.get('name') in book.get('candidates',{}) and not book.get('dossiers',{}).get(c['name'])
                and bundle.get('candidate_pages',{}).get(c['name'])]
    if not candidates:
        return {}
    _,frontier=runtime.mechanism_frontier(start,catalog,autonomous=True)
    result={}
    for c in candidates:
        name=c['name'];native=c['native_decisive_task'];ident=native.get('task_id')
        if _one(candidates,lambda x:x.get('name')==name) is None:
            continue
        task=_one(frontier['selected'],lambda x:x.get('decision_id')==ident and x.get('model')==name)
        declaration=_one(bundle.get('native_decisive_source_tasks',[]),lambda x:x.get('candidate')==name)
        if task is None or declaration is None or declaration.get('task_id')!=ident:
            continue
        request=runtime.decisive_source_request(start,name,catalog)
        if (native.get('request')!=request or request.get('question')!=task.get('question')
                or request.get('facet')!=task.get('facet')):
            continue
        kind='web';phrase=' '.join(request['query'].split());leads=[]
        if task.get('kind')=='source_search' and task.get('variant')=='decisive' and declaration.get('status')==UNSCOPED:
            receipt=_one(bundle.get('native_source_search_receipts',[]),lambda x:x.get('candidate')==name)
            if not receipt or receipt.get('task_id')!=ident or native.get('direct_source') or receipt.get('request_fingerprint')!=pre.fingerprint(request):
                continue
            # The existing resume path already validates the exact selected
            # native request and every eligible search lead before storing
            # this immutable receipt. Do not repeat a source search or treat
            # the untrusted bundle's bare candidate association as authority.
            record={'starting_ledger_fingerprint':bundle['ledger_fingerprint'],
                    'catalog_fingerprint':bundle['native_catalog_fingerprint'],'receipt':receipt}
            if resumed.get('native_source_receipt_history',{}).get(pre.fingerprint(record))!=record:
                continue
            leads=[{'kind':{'bing_rss':'web','duckduckgo_html':'web','sec_full_text':'filing'}.get(l.get('provider')),
                    'url':l.get('url'),'title':l.get('title')} for l in receipt.get('leads',[])]
        elif declaration.get('status')=='RETAINED_DIRECT_TRANSPORT':
            d=direct.retained_direct_task(start,task,catalog)
            receipt=_one(bundle.get('native_direct_source_receipts',[]),lambda x:x.get('candidate')==name)
            if (not d or d['scope_status']!=UNSCOPED or not receipt or receipt.get('task_id')!=ident or native.get('direct_source')!=d['direct_source']
                    or native.get('lead_id')!=d['lead_id'] or receipt.get('lead_id')!=d['lead_id']
                    or receipt.get('authority')!='UNVERIFIED_NATIVE_DIRECT_TRANSPORT_ONLY'
                    or receipt.get('request_fingerprint')!=pre.fingerprint(request)
                    or receipt.get('url')!=d['direct_source']['url']):
                continue
            kind=d['query']['kind'];leads=[d['direct_source']]
        else:
            continue
        q={'kind':kind,'phrase':phrase,'to_learn':request['question']+
           ' No exact buyer or transaction frame is established. Collect untrusted source context only; do not admit a commercial finding.',
           'decision_target':None}
        if not c.get('queries') or c['queries'][0]!=q or not receipt or receipt.get('query')!=phrase:
            continue
        pages=[]
        for lead in leads:
            if len(pages)>=MAX_PAGES:break
            url,source_kind=lead['url'],lead['kind']
            if source_kind not in ('web','filing') or url not in bundle['candidate_pages'][name]:
                continue
            page=_one(bundle.get('pages',[]),lambda x:(x.get('url'),x.get('kind'))==(url,source_kind))
            if not page or not isinstance(page.get('text'),str) or not page['text'].strip():
                continue
            body=page['text'];sha=hashlib.sha256(body.encode()).hexdigest()
            if page.get('text_sha256')!=sha:
                continue
            bound=_one(bundle.get('question_screen_receipts',[]),lambda x:x.get('candidate')==name
                     and x.get('own_question') is True and x.get('url')==url and x.get('text_sha256')==sha
                     and all(k in x and x[k]==v for k,v in q.items()))
            if not bound:
                continue
            # Excerpt is a private, untrusted framing input (not a quotation
            # receipt). Full body hash is retained; no source is fetched again.
            excerpt=inv.relevant_text(body,[request['question'],phrase],limit=EXCERPT_LIMIT)
            pages.append({'url':url,'kind':source_kind,'title':lead.get('title',''),
                          'body_sha256':sha,'untrusted_excerpt':excerpt[:EXCERPT_LIMIT]})
        if pages:
            result[name]={'candidate':name,'task_id':ident,'request_fingerprint':pre.fingerprint(request),
                          'question':request['question'],'sources':pages,'authority':AUTHORITY}
    return result
