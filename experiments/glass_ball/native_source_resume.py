"""Retain native CPU discovery metadata on a separate ledger copy, never admit claims.

The native frontier, exact starting ledger and catalog are rederived before
accepting any transport receipt. The returned copy is NOT rental authorization.
"""
import copy
from urllib.parse import urlsplit
import public_discovery as discovery
import research_preflight as pre
import runtime

PROTOCOL='UNVERIFIED_NATIVE_DISCOVERY_METADATA_ONLY'

def resume(state,bundle,catalog):
    if (bundle.get('protocol')!='gb2_cpu_preflight_v1' or 'focus' in bundle
        or bundle.get('ledger_fingerprint')!=pre.fingerprint(state)
        or bundle.get('native_catalog_fingerprint')!=pre.fingerprint(catalog)):
        raise ValueError('native CPU bundle is not bound to exact starting ledger and catalog')
    _,frontier=runtime.mechanism_frontier(state,catalog,autonomous=True)
    tasks={t['decision_id']:t for t in frontier['selected'] if t.get('kind')=='source_search' and t.get('variant')=='decisive'}
    out=copy.deepcopy(state); seen=set()
    for row in bundle.get('native_source_search_receipts',[]):
        ident=row.get('task_id'); t=tasks.get(ident)
        if not t or ident in seen or row.get('candidate')!=t['model'] or row.get('authority')!=PROTOCOL:
            raise ValueError('unbound or duplicate native CPU search receipt')
        seen.add(ident)
        request=runtime.decisive_source_request(state,t['model'],catalog)
        if (request['question']!=t['question'] or request['facet']!=t['facet']
            or row.get('request_fingerprint')!=pre.fingerprint(request)
            or row.get('query')!=' '.join(request['query'].split())):
            raise ValueError('native CPU request changed')
        leads=row.get('leads');errors=row.get('provider_errors')
        if (not isinstance(leads,list) or len(leads)>4 or type(row.get('lead_count')) is not int or row['lead_count']!=len(leads)
            or not isinstance(errors,list) or len(errors)>8 or any(not isinstance(e,dict) or e.get('provider') not in ('bing_rss','sec_full_text') or not isinstance(e.get('error'),str) for e in errors)):
            raise ValueError('invalid native CPU transport metadata')
        known={tuple(k) for k in request['known']}
        for lead in leads:
            if not isinstance(lead,dict) or set(lead)!={'url','title','provider'}:
                raise ValueError('invalid native discovery lead')
            url,title,provider=lead['url'],lead['title'],lead['provider']
            if (not discovery.public_url(url) or not isinstance(title,str) or len(title)>240
                or provider not in ('bing_rss','sec_full_text') or discovery.reference_trivia(url)
                or runtime.excluded_affiliate(url,title,request['question'])
                or not discovery.lead_eligible(provider,url,title,request['topic_groups'])):
                raise ValueError('native discovery lead not eligible')
            u=urlsplit(url);key=(u.hostname.lower(),u.path.rstrip('/'),u.query)
            if u.fragment or key in known or (provider=='bing_rss' and len(discovery.words(request['query']) & discovery.words(title+' '+u.path))<2):
                raise ValueError('duplicate or weak native discovery lead')
            known.add(key)
        record={'starting_ledger_fingerprint':bundle['ledger_fingerprint'],
                'catalog_fingerprint':bundle['native_catalog_fingerprint'],'receipt':row}
        rid=pre.fingerprint(record)
        out.setdefault('native_source_receipt_history',{})[rid]=copy.deepcopy(record)
        # An unavailable provider does not prove a source is absent. Keep the
        # diagnostic without exhausting native retries simply for being offline.
        if leads:
            runtime.retain_decisive_source_result(out,request,{'query':request['query'],'leads':leads,'provider_errors':errors})
    return out
