"""Explicit exact-body cache reuse between scoped research waves.

Only original active pages, not earlier semantic reviews, are reusable. A
changed body on the same URL forces fresh retrieval/review; cache history and
the original cutoff remain visible. No implicit live reader or freshness claim.
"""
from collections import defaultdict
from market_sources import Sources

from execution_intelligence import _fingerprint, _time, NOT_AUTHORIZED
from execution_workbench_retention import merge_context
from execution_workbench_archive import normalize
from execution_workbench_sources import prepare, collect


def plan_reuse(request, directives, waves):
    waves=normalize(waves)
    work = prepare(request, directives)
    merged = merge_context(request, waves)
    active = {h["wave_fingerprint"] for h in merged["history"] if h["status"] == "ACTIVE"}
    urls = list(dict.fromkeys(u for item in work["work_items"] for u in item["urls"]))
    candidates = defaultdict(list)
    for wave in waves:
        identity = _fingerprint(wave)
        if identity not in active:
            continue
        c = wave["collection"]
        reused = {p["url"]:p for p in c.get("reused_pages",[])}
        for p in c["pages"]:
            url = p["url"]
            if url not in urls:
                continue
            root = reused.get(url) or {
                "url": url, "text_sha256": p["text_sha256"],
                "original_wave_fingerprint": identity,
                "original_collection_fingerprint": c["collection_fingerprint"],
                "original_captured_at": c["captured_at"],
                "original_capture_origin": c.get("fresh_capture_origin",c["capture_origin"]),
                "original_recheck_by": wave["recheck_by"]}
            candidates[url].append((p,root))
    hits=[]; fresh=[]; changed=[]
    for url in urls:
        available=candidates[url]
        if not available or len({p["text_sha256"] for p,_ in available})!=1:
            fresh.append(url)
            if available:changed.append(url)
            continue
        p,root=min(available,key=lambda entry:(_time(entry[1]["original_recheck_by"]),
                                                entry[1]["original_wave_fingerprint"]))
        hits.append({"page":p,"lineage":root})
    return {"protocol":"goal5_retained_body_reuse_plan_v1","work":work,"hits":hits,
            "fresh_urls":fresh,"changed_body_urls":changed,
            "source_context_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
            "limitation":"All new task/alternative associations require fresh semantic review. Reuse cannot extend original recheck cutoff."}


def collect_reusing(request, directives, waves, *, reader, capture_origin="CALLER_SUPPLIED_READER"):
    if request["origin"] == "FIXTURE" and isinstance(reader,Sources):
        raise ValueError("fixture may not use live research transport")
    plan=plan_reuse(request,directives,waves)
    cache={h["page"]["url"]:h["page"]["text"] for h in plan["hits"]}
    class CacheReader:
        def read(self,item,parse):
            if item["url"] in cache:return cache[item["url"]]
            return reader.read(item,parse)
    result=collect(request,directives,reader=CacheReader(),capture_origin=capture_origin)
    if cache:
        result["capture_origin"]="REUSED_RETAINED_SOURCE"
        result["fresh_capture_origin"]=capture_origin
        result["reused_pages"]=[h["lineage"] for h in plan["hits"]]
    result["metrics"]["retained_page_reuses"]=len(cache)
    result["metrics"]["reader_calls"]=len(plan["fresh_urls"])
    result["collection_fingerprint"]=_fingerprint({k:v for k,v in result.items() if k!="collection_fingerprint"})
    return result
