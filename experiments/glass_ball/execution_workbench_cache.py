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


def _collect_selected_versions(request,directives,validated,merged,selections,*,current_work=None,projection_at=None):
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
    if projection_at is not None and projection_at!=request["as_of"]:
        raise ValueError("retained projection time must equal exact current assessment cutoff")
    collected=_collect_from_plan(request,directives,dict(work=work,hits=hits,fresh_urls=[]),
                              reader=NoReader(),capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
    if projection_at is not None:
        # This is the declared local review projection, not a physical capture.
        # Each original source timestamp and body digest remain unchanged.
        collected["captured_at"]=projection_at
        collected["collection_fingerprint"]=_fingerprint({k:v for k,v in collected.items() if k!="collection_fingerprint"})
    return collected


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
    return _collection_with_reuse(result,plan,capture_origin)


def _collection_with_reuse(result,plan,capture_origin):
    """Attach native cache accounting only to locally validated plan hits."""
    if plan["hits"]:
        result["capture_origin"]="REUSED_RETAINED_SOURCE"
        result["fresh_capture_origin"]=capture_origin
        result["reused_pages"]=[h["lineage"] for h in plan["hits"]]
    result["metrics"]["retained_page_reuses"]=len(plan["hits"])
    result["metrics"]["reader_calls"]=len(plan["fresh_urls"])
    result["collection_fingerprint"]=_fingerprint({k:v for k,v in result.items() if k!="collection_fingerprint"})
    return result


def plan_reuse_deadline_groups(request,directives,waves,*,recheck_by):
    """Partition a bounded explicit source workload by exact existing deadlines.

    Fresh bodies keep their caller-declared deadline. Reused bodies cannot
    outlive their earlier original deadline. Every directed association is
    retained; URLs are collected by only one group. No source is read here.
    """
    return _prepare_deadline_groups(request,directives,waves,recheck_by)[0]


def _deadline_directive_groups(work_items,lineage_by_url,recheck_by):
    """Shared exact cutoff partition for prepared and already collected work."""
    grouped=defaultdict(list);representative={}
    for item in work_items:
        by_cutoff=defaultdict(list)
        for url in item["urls"]:
            root=lineage_by_url.get(url)
            cutoff=min(recheck_by,root["original_recheck_by"],key=_time) if root else recheck_by
            instant=_time(cutoff)
            representative[instant]=min(representative.get(instant,cutoff),cutoff)
            by_cutoff[instant].append(url)
        for instant,urls in by_cutoff.items():
            grouped[instant].append(dict(task_id=item["task_id"],alternative=item["alternative"],urls=urls))
    # Equivalent UTC spellings have one deadline; keep an exact supplied
    # spelling and deterministic grouping for later closure replay.
    return {representative[instant]:ds for instant,ds in grouped.items()}


def _prepare_deadline_groups(request,directives,waves,recheck_by):
    """Invocation-local validated history; never accept a caller validation receipt."""
    from execution_workbench_archive import MAX_RETAINED_WAVES
    if _time(recheck_by)<=_time(request["as_of"]):raise ValueError("future explicit context recheck deadline required")
    validated=_validate_history(waves);merged=_project_history(request,validated)
    current=build(request);original=_plan_reuse(request,directives,validated,merged,current_work=current)
    hits={h["page"]["url"]:h for h in original["hits"]}
    grouped=_deadline_directive_groups(original["work"]["work_items"],
        {url:hit["lineage"] for url,hit in hits.items()},recheck_by)
    if len(validated[0])+len(grouped)>MAX_RETAINED_WAVES:
        raise ValueError("bounded archive capacity required for all exact deadline groups")
    groups=[]
    for cutoff,ds in sorted(grouped.items(),key=lambda pair:(_time(pair[0]),pair[0])):
        work=_prepare_from_work(request,ds,current)
        urls=list(dict.fromkeys(u for item in work["work_items"] for u in item["urls"]))
        group=dict(recheck_by=cutoff,directives=ds,work=work,hits=[hits[u] for u in urls if u in hits],
                   fresh_urls=[u for u in urls if u not in hits])
        groups.append(dict(group,group_fingerprint=_fingerprint(group)))
    out=dict(protocol="goal5_exact_source_deadline_group_plan_v1",request_fingerprint=_fingerprint(request),
        history_fingerprint=_fingerprint(validated[0]),requested_recheck_by=recheck_by,groups=groups,
        fresh_urls=original["fresh_urls"],source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Independent review required; declared deadlines are not authenticated freshness. Retained originals cannot be extended.")
    return dict(out,plan_fingerprint=_fingerprint(out)),validated


def _collect_deadline_groups_from_plan(request,plan,*,reader,capture_origin):
    """Consume an invocation-local exact deterministic group plan."""
    groups=[]
    for g in plan["groups"]:
        collection=_collect_from_plan(request,g["directives"],g,reader=reader,capture_origin=capture_origin)
        groups.append(dict(group_fingerprint=g["group_fingerprint"],directives=g["directives"],
                           recheck_by=g["recheck_by"],collection=collection))
    out=dict(protocol="goal5_exact_source_deadline_group_collection_v1",plan_fingerprint=plan["plan_fingerprint"],
        groups=groups,reader_calls=sum(g["collection"]["metrics"]["reader_calls"] for g in groups),
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,batch_fingerprint=_fingerprint(out))


def collect_reuse_deadline_groups(request,directives,waves,*,recheck_by,reader,capture_origin="CALLER_SUPPLIED_READER"):
    """Explicit caller transport; one physical read per fresh URL across all groups."""
    plan=plan_reuse_deadline_groups(request,directives,waves,recheck_by=recheck_by)
    return _collect_deadline_groups_from_plan(request,plan,reader=reader,capture_origin=capture_origin)


def complete_reuse_deadline_groups(request,directives,waves,batch,group_notes,*,recheck_by):
    """Admit every exact group as an ordinary immutable wave, no new reads.

    Every group must be represented even with no independent review notes;
    its missing or unreviewed contexts remain pending in canonical retention.
    """
    from execution_workbench_retention import _extend_validated_wave
    plan,validated=_prepare_deadline_groups(request,directives,waves,recheck_by)
    _fields(batch,("protocol","plan_fingerprint","groups","reader_calls","source_context_authenticated",
                   "execution_authorized","authority","batch_fingerprint"))
    if (batch["protocol"]!="goal5_exact_source_deadline_group_collection_v1" or batch["plan_fingerprint"]!=plan["plan_fingerprint"]
        or batch["source_context_authenticated"] is not False or batch["execution_authorized"] is not False or batch["authority"]!=NOT_AUTHORIZED
        or batch["batch_fingerprint"]!=_fingerprint({k:v for k,v in batch.items() if k!="batch_fingerprint"})
        or not isinstance(batch["groups"],list) or len(batch["groups"])!=len(plan["groups"])):
        raise ValueError("expected exact complete deadline group collection")
    if not isinstance(group_notes,list) or len(group_notes)!=len(plan["groups"]):
        raise ValueError("explicit notes required for every exact deadline group")
    notes={}
    for row in group_notes:
        _fields(row,("group_fingerprint","notes"))
        key=_text(row["group_fingerprint"])
        if key in notes or not isinstance(row["notes"],list):raise ValueError("unique exact deadline group notes required")
        notes[key]=row["notes"]
    if set(notes)!={g["group_fingerprint"] for g in plan["groups"]}:raise ValueError("exact deadline group notes mismatch")
    appended=[]
    for expected,g in zip(plan["groups"],batch["groups"],strict=True):
        _fields(g,("group_fingerprint","directives","recheck_by","collection"))
        if any(g[k]!=expected[k] for k in ("group_fingerprint","directives","recheck_by")):
            raise ValueError("exact group directives and original cutoffs required")
        c=g["collection"]
        if (not isinstance(c,dict) or c.get("reused_pages",[])!=[h["lineage"] for h in expected["hits"]]
            or c.get("metrics",{}).get("reader_calls")!=len(expected["fresh_urls"])):
            raise ValueError("exact group source reuse and read counts required")
        appended.append(dict(request=request,directives=g["directives"],collection=c,notes=notes[g["group_fingerprint"]],
                             expected_fingerprint=c["collection_fingerprint"],recheck_by=g["recheck_by"]))
    if type(batch["reader_calls"]) is not int or batch["reader_calls"]!=len(plan["fresh_urls"]):
        raise ValueError("exact total fresh URL count required")
    for wave in appended:validated=_extend_validated_wave(validated,wave)
    merged=_project_history(request,validated)
    return dict(merged,waves=validated[0],deadline_group_plan_fingerprint=plan["plan_fingerprint"],
                deadline_group_batch_fingerprint=batch["batch_fingerprint"],execution_authorized=False)
