"""Explicit exact-body cache reuse between scoped research waves.

Only original active pages, not earlier semantic reviews, are reusable. A
changed body on the same URL forces fresh retrieval/review; cache history and
the original cutoff remain visible. No implicit live reader or freshness claim.
"""
from collections import defaultdict
from market_sources import Sources

from execution_intelligence import _fingerprint, _time, _text, NOT_AUTHORIZED
from execution_workbench_retention import _validate_history, _project_history, _expired_original_changes
from execution_workbench import _fields, build
from execution_workbench_sources import prepare, _prepare_from_work, _collect_packet, _NATIVE_SOURCE_READ


def plan_reuse(request, directives, waves):
    validated=_validate_history(waves)
    return _plan_reuse(request,directives,validated,_project_history(request,validated))


def _retained_body_index(validated,merged,*,urls=None):
    """Exact active-body identities only; expired, mismatched and conflicting bodies excluded."""
    active = {h["wave_fingerprint"] for h in merged["history"] if h["status"] == "ACTIVE"}
    observed_scope = {h["wave_fingerprint"] for h in merged["history"]
                      if h["status"] in ("ACTIVE", "EXPIRED")}
    candidates = defaultdict(list)
    latest_original={};latest_failed={}
    original_times={wid:(at,captured) for _,wid,_,_,at,captured in validated[1]}
    for wave,identity,receipt,_,at,captured in validated[1]:
        observed=(at,captured)
        if identity in observed_scope:
            for row in receipt["missing_reads"]:
                url=row["url"]
                latest_failed[url]=max(latest_failed.get(url,observed),observed)
        if identity not in active:
            continue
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


def _plan_reuse(request,directives,validated,merged,*,index=None,current_work=None):
    # Only the private prepared-round path supplies invocation-local exact work.
    work=prepare(request,directives) if current_work is None else _prepare_from_work(request,directives,current_work)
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


def _selectable_original_versions(validated,merged):
    """Index only exact active original bodies eligible for zero-read review."""
    active={h["wave_fingerprint"] for h in merged["history"] if h["status"]=="ACTIVE"}
    blocked=_expired_original_changes(validated[1],merged["history"])
    latest_failed={}
    observed_scope={h["wave_fingerprint"] for h in merged["history"]
                    if h["status"] in ("ACTIVE", "EXPIRED")}
    for _,wid,receipt,_,at,captured in validated[1]:
        if wid not in observed_scope:continue
        for row in receipt["missing_reads"]:
            url=row["url"];observed=(at,captured)
            latest_failed[url]=max(latest_failed.get(url,observed),observed)
    hits={}
    for wave,wid,_,_,at,captured in validated[1]:
        if wid not in active:continue
        c=wave["collection"];reused={r["url"] for r in c.get("reused_pages",[])}
        for page in c["pages"]:
            url=page["url"]
            if (url in reused or url in blocked or
                    (url in latest_failed and latest_failed[url]>=(at,captured))):continue
            hits[url,page["text_sha256"],wid]=dict(page=page,lineage=dict(
                url=url,text_sha256=page["text_sha256"],original_wave_fingerprint=wid,
                original_collection_fingerprint=c["collection_fingerprint"],
                original_captured_at=c["captured_at"],original_capture_origin=c.get("fresh_capture_origin",c["capture_origin"]),
                original_recheck_by=wave["recheck_by"]))
    return hits


def plan_retained_reviews(request,waves,*,max_batches=36):
    """Generate exact review jobs; no retrieval, semantics or execution."""
    validated=_validate_history(waves)
    merged=_project_history(request,validated) if validated[0] else None
    # Empty history is not an exemption from the supplied-opportunity contract.
    if merged is None:
        build(request)
    return _pending_review_plan(request if merged is None else merged["next_request"],validated,merged,
                                max_batches=max_batches)


def _pending_review_plan(current,validated,merged,*,max_batches=36,excluded=()):
    from execution_workbench_archive import MAX_RETAINED_WAVES
    from execution_workbench_sources import _prepare_from_work
    if type(max_batches) is not int or not 0<=max_batches<=36:
        raise ValueError("bounded exact retained review batch count required")
    work=merged["workbench"] if merged else None
    # Resolve independently scoped associations only; no broad URL-level
    # inference. Prefer the earliest cutoff among equally eligible originals.
    versions=defaultdict(list)
    if merged:
        for (url,h,wid),hit in _selectable_original_versions(validated,merged).items():
            versions[url,h].append(hit["lineage"])
    hashes_by_url=defaultdict(set)
    for url,h in versions:hashes_by_url[url].add(h)
    grouped=defaultdict(dict);fresh=[];deferred_observations=[]
    excluded=set(excluded)
    tasks={t["task_id"]:t for t in work["next_tasks"]+work["review_queue"]} if work else {}
    for row in merged["unresolved"] if merged else []:
        tid=row["task_id"]
        for obs in row["pending"]:
            alt=obs["alternative"];url=obs["url"];h=obs.get("text_sha256")
            if tid not in tasks or (tid,alt) in excluded:
                deferred_observations.append(dict(task_id=tid,alternative=alt,url=url,
                    route="EXPLICIT_RESEARCH_DEFERRAL_RETAINED" if (tid,alt) in excluded else "CURRENT_TASK_DEFERRED_OR_CHANGED",
                    observation=obs))
                continue
            # Missing body is not itself an evidence version. If another
            # task already captured eligible originals after that failure,
            # reuse these original bytes for exact separate semantic review.
            # Expired competing bodies require a fresh original instead.
            if h is None and "expired_text_sha256" not in obs and hashes_by_url[url]:
                for recovered_hash in hashes_by_url[url]:
                    grouped[url,recovered_hash].setdefault((tid,alt),[]).append(obs)
                continue
            if h is None or not versions[url,h]:
                route="FRESH_READ_OR_POST_FAILURE_ORIGINAL_REQUIRED" if h is None else "EXACT_VERSION_NOT_ELIGIBLE_FOR_REUSE"
                fresh.append(dict(task_id=tid,alternative=alt,url=url,route=route,observation=obs))
                continue
            grouped[url,h].setdefault((tid,alt),[]).append(obs)
    tiers={"BLOCKING":0,"MATERIAL":1,"LATER":2}
    priority=lambda key:(tiers[tasks[key[0]].get("priority","MATERIAL")],key[0],str(key[1]))
    batches=[]
    original_times={wid:(at,captured) for _,wid,_,_,at,captured in validated[1]}
    def group_order(item):
        (url,h),assoc=item
        earliest=min(original_times[r["original_wave_fingerprint"]] for r in versions[url,h])
        return min(priority(k)[0] for k in assoc),url,earliest,h
    for (url,h),by_assoc in sorted(grouped.items(),key=group_order):
        root=min(versions[url,h],key=lambda r:(_time(r["original_recheck_by"]),r["original_wave_fingerprint"]))
        selector={k:root[k] for k in ("url","text_sha256","original_wave_fingerprint")}
        ordered=sorted(by_assoc,key=priority)
        for offset in range(0,len(ordered),36):
            assoc=ordered[offset:offset+36]
            directives=[dict(task_id=tid,alternative=alt,urls=[url]) for tid,alt in assoc]
            entry=dict(directives=directives,selections=[selector],recheck_by=root["original_recheck_by"],
                review_associations=len(assoc),reader_calls=0,
                pending_observations=[obs for k in assoc for obs in by_assoc[k]])
            # Pack adjacent independent jobs only. Never combine different
            # original cutoffs, competing versions of one URL, or duplicate
            # task/alternative directives. Preserve the sorted priority order.
            previous=batches[-1] if batches else None
            if (previous and previous["recheck_by"]==entry["recheck_by"]
                    and url not in {s["url"] for s in previous["selections"]}
                    and len(previous["directives"])+len(directives)<=36
                    and set(assoc).isdisjoint((d["task_id"],d["alternative"]) for d in previous["directives"])):
                previous["directives"].extend(directives)
                previous["selections"].append(selector)
                previous["review_associations"]+=len(assoc)
                previous["pending_observations"].extend(entry["pending_observations"])
            else:
                batches.append(entry)
    for entry in batches:
        _prepare_from_work(current,entry["directives"],work)
        entry["batch_fingerprint"]=_fingerprint(entry)
    cap=min(max_batches,MAX_RETAINED_WAVES-len(validated[0]))
    result=dict(protocol="goal5_exact_retained_review_worksheet_v1",active_request=current,batches=batches[:cap],
        history_fingerprint=_fingerprint(validated[0]),max_batches=max_batches,
        excluded_associations=[dict(task_id=t,alternative=a) for t,a in sorted(excluded,key=lambda k:(k[0],str(k[1])))],
        deferred_batches=batches[cap:],deferred_observations=deferred_observations,fresh_rechecks=fresh,source_context_authenticated=False,
        independent_review_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Caller must review exact quotes and replan after each wave. Selected bodies are not proof of source freshness.")
    return dict(result,worksheet_fingerprint=_fingerprint(result))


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
    return _collect_selected_versions(request,directives,validated,merged,selections)


def _collect_selected_versions(request,directives,validated,merged,selections,*,current_work=None):
    from execution_workbench_sources import _prepare_from_work
    work=prepare(request,directives) if current_work is None else _prepare_from_work(request,directives,current_work)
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
    originals=_selectable_original_versions(validated,merged)
    hits=[]
    for url in urls:
        choice=by_url[url]
        key=(url,_text(choice["text_sha256"]),_text(choice["original_wave_fingerprint"]))
        if key not in originals:
            raise ValueError("exact active original body required; later failure or expiry may require a fresh read")
        hits.append(originals[key])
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
    # A retained-body adapter must not accidentally hide the existing
    # native transport's complete-response contract on fresh misses.
    native=isinstance(reader,Sources) and getattr(getattr(reader,"read",None),"__func__",None) is _NATIVE_SOURCE_READ
    class CacheReader:
        def read(self,item,parse):
            if item["url"] in cache:return cache[item["url"]]
            return reader.read(item,parse,require_complete=True) if native else reader.read(item,parse)
    result=_collect_packet(request,work,reader=CacheReader() if cache else reader,capture_origin=capture_origin)
    if cache:
        result["capture_origin"]="REUSED_RETAINED_SOURCE"
        result["fresh_capture_origin"]=capture_origin
        result["reused_pages"]=[h["lineage"] for h in plan["hits"]]
    result["metrics"]["retained_page_reuses"]=len(cache)
    result["metrics"]["reader_calls"]=len(plan["fresh_urls"])
    result["collection_fingerprint"]=_fingerprint({k:v for k,v in result.items() if k!="collection_fingerprint"})
    return result
