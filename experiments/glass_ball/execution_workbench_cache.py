"""Explicit exact-body cache reuse between scoped research waves.

Only original active pages, not earlier semantic reviews, are reusable. A
changed body on the same URL forces fresh retrieval/review; cache history and
the original cutoff remain visible. No implicit live reader or freshness claim.
"""
from collections import defaultdict
from market_sources import Sources

from execution_intelligence import _fingerprint, _time, _text, NOT_AUTHORIZED
from execution_workbench_retention import _validate_history, _project_history, _expired_original_changes
from execution_workbench import _fields
from execution_workbench_sources import prepare, _collect_packet


def plan_reuse(request, directives, waves):
    validated=_validate_history(waves)
    return _plan_reuse(request,directives,validated,_project_history(request,validated))


def _retained_body_index(validated,merged,*,urls=None):
    """Exact active-body identities only; expired, mismatched and conflicting bodies excluded."""
    active = {h["wave_fingerprint"] for h in merged["history"] if h["status"] == "ACTIVE"}
    candidates = defaultdict(list)
    latest_original={};latest_failed={}
    original_times={wid:(at,captured) for _,wid,_,_,at,captured in validated[1]}
    for wave,identity,receipt,_,at,captured in validated[1]:
        if identity not in active:
            continue
        observed=(at,captured)
        for row in receipt["missing_reads"]:
            url=row["url"]
            latest_failed[url]=max(latest_failed.get(url,observed),observed)
        c = wave["collection"]
        reused = {p["url"]:p for p in c.get("reused_pages",[])}
        for p in c["pages"]:
            url = p["url"]
            if urls is not None and url not in urls:continue
            if url not in reused:
                latest_original[url]=max(latest_original.get(url,observed),observed)
            root = reused.get(url) or {
                "url": url, "text_sha256": p["text_sha256"],
                "original_wave_fingerprint": identity,
                "original_collection_fingerprint": c["collection_fingerprint"],
                "original_captured_at": c["captured_at"],
                "original_capture_origin": c.get("fresh_capture_origin",c["capture_origin"]),
                "original_recheck_by": wave["recheck_by"]}
            candidates[url].append((p,root))
    hits={}; changed=set(_expired_original_changes(validated[1],merged["history"]))
    # A failed read at or after the newest original requires a fresh retry;
    # a newly reviewed copy of that older body cannot clear the failed read.
    changed.update(url for url,t in latest_failed.items()
                   if url in latest_original and t>=latest_original[url])
    for url,available in candidates.items():
        if url in changed or len({p["text_sha256"] for p,_ in available})!=1:
            changed.add(url)
            continue
        if url in latest_failed:
            available=[entry for entry in available
                       if original_times[entry[1]["original_wave_fingerprint"]]>latest_failed[url]]
            if not available:
                changed.add(url)
                continue
        p,root=min(available,key=lambda entry:(_time(entry[1]["original_recheck_by"]),
                                                entry[1]["original_wave_fingerprint"]))
        hits[url]={"page":p,"lineage":root}
    return hits,changed if urls is None else changed.intersection(urls)


def _plan_reuse(request,directives,validated,merged,*,index=None):
    work=prepare(request,directives)
    urls=list(dict.fromkeys(u for item in work["work_items"] for u in item["urls"]))
    retained,conflicts=_retained_body_index(validated,merged,urls=set(urls)) if index is None else index
    hits=[retained[url] for url in urls if url in retained]
    fresh=[url for url in urls if url not in retained]
    changed=[url for url in urls if url in conflicts]
    return {"protocol":"goal5_retained_body_reuse_plan_v1","work":work,"hits":hits,
            "fresh_urls":fresh,"changed_body_urls":changed,
            "source_context_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
            "limitation":"All new task/alternative associations require fresh semantic review. Reuse cannot extend original recheck cutoff."}


def collect_reusing(request, directives, waves, *, reader, capture_origin="CALLER_SUPPLIED_READER"):
    if request["origin"] == "FIXTURE" and isinstance(reader,Sources):
        raise ValueError("fixture may not use live research transport")
    return _collect_from_plan(request,directives,plan_reuse(request,directives,waves),reader=reader,capture_origin=capture_origin)


def collect_retained_version(request,directives,waves,selections):
    """Opt-in review of exact still-active original versions, zero fresh reads.

    Unlike automatic cache reuse, competing active hashes may be selected
    explicitly one at a time. This prepares new quote-review items only; it
    cannot clear a later failed read, re-use expired bytes, extend a cutoff,
    or represent the selected body as the current source.
    """
    from execution_workbench_archive import MAX_RETAINED_WAVES
    validated=_validate_history(waves)
    if not validated[0] or len(validated[0])>=MAX_RETAINED_WAVES:
        raise ValueError("bounded original archive capacity required")
    merged=_project_history(request,validated)
    work=prepare(request,directives)
    urls=list(dict.fromkeys(u for item in work["work_items"] for u in item["urls"]))
    if not isinstance(selections,list) or not 1<=len(selections)<=36:
        raise ValueError("explicit bounded original version selectors required")
    by_url={}
    for row in selections:
        _fields(row,("url","original_wave_fingerprint","text_sha256"))
        url=_text(row["url"])
        if url in by_url or url not in urls:
            raise ValueError("one selected original version per exact directed URL")
        by_url[url]=row
    if set(by_url)!=set(urls):
        raise ValueError("select an exact retained original for every directed URL")
    active={h["wave_fingerprint"] for h in merged["history"] if h["status"]=="ACTIVE"}
    originals={wid:(wave,at,captured) for wave,wid,_,_,at,captured in validated[1] if wid in active}
    blocked=_expired_original_changes(validated[1],merged["history"])
    latest_failed={}
    for _,wid,receipt,_,at,captured in validated[1]:
        if wid not in active:continue
        for row in receipt["missing_reads"]:
            url=row["url"];observed=(at,captured)
            latest_failed[url]=max(latest_failed.get(url,observed),observed)
    hits=[]
    for url in urls:
        choice=by_url[url];wid=_text(choice["original_wave_fingerprint"])
        if url in blocked or wid not in originals:
            raise ValueError("fresh read required or selected original is not active in current scope")
        wave,at,captured=originals[wid];c=wave["collection"]
        if url in latest_failed and latest_failed[url]>=(at,captured):
            raise ValueError("selected original precedes unresolved read observation; fresh read required")
        page=next((p for p in c["pages"] if p["url"]==url),None)
        if (page is None or page["text_sha256"]!=choice["text_sha256"]
                or any(r["url"]==url for r in c.get("reused_pages",[]))):
            raise ValueError("exact original wave and body digest required")
        hits.append(dict(page=page,lineage=dict(url=url,text_sha256=page["text_sha256"],
            original_wave_fingerprint=wid,original_collection_fingerprint=c["collection_fingerprint"],
            original_captured_at=c["captured_at"],original_capture_origin=c.get("fresh_capture_origin",c["capture_origin"]),
            original_recheck_by=wave["recheck_by"])))
    # All directed URLs must be served by the validated local cache. No
    # external reader exists on this route, including on unexpected misses.
    class NoReader:
        def read(self,item,parse):raise RuntimeError("unexpected non-retained version request")
    return _collect_from_plan(request,directives,dict(work=work,hits=hits,fresh_urls=[]),
                              reader=NoReader(),capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")


def _collect_from_plan(request,directives,plan,*,reader,capture_origin):
    if request["origin"]=="FIXTURE" and isinstance(reader,Sources):
        raise ValueError("fixture may not use live research transport")
    # All callers construct this plan locally through _plan_reuse; do not
    # rebuild the validated source work just to collect it. Fail closed if
    # request/directives changed between planning and collection.
    work=plan["work"]
    current=[]
    for d in directives:
        _fields(d,("task_id","alternative","urls"))
        current.append(dict(task_id=_text(d["task_id"]),alternative=d["alternative"],urls=d["urls"]))
    if (work["request_fingerprint"]!=_fingerprint(request) or current!=[
            {k:item[k] for k in ("task_id","alternative","urls")} for item in work["work_items"]]):
        raise ValueError("request or directives changed after exact source plan")
    cache={h["page"]["url"]:h["page"]["text"] for h in plan["hits"]}
    class CacheReader:
        def read(self,item,parse):
            if item["url"] in cache:return cache[item["url"]]
            return reader.read(item,parse)
    result=_collect_packet(request,work,reader=CacheReader(),capture_origin=capture_origin)
    if cache:
        result["capture_origin"]="REUSED_RETAINED_SOURCE"
        result["fresh_capture_origin"]=capture_origin
        result["reused_pages"]=[h["lineage"] for h in plan["hits"]]
    result["metrics"]["retained_page_reuses"]=len(cache)
    result["metrics"]["reader_calls"]=len(plan["fresh_urls"])
    result["collection_fingerprint"]=_fingerprint({k:v for k,v in result.items() if k!="collection_fingerprint"})
    return result
