"""Explicit-scope CPU source collection for the reusable Goal 5 workbench.

Reuse the G1 public reader and parser; no source discovery, new candidate,
search expansion, business action or commercial admission. The caller supplies
the exact leads and reader (market_sources.Sources for authorized public reads,
or a controlled reader for fixtures). Only exact URL reads are deduplicated;
separate decision/alternative questions and all missing context remain visible.
"""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from http.client import HTTPException
import re

from execution_dry_run import _public_urls
from execution_intelligence import NOT_AUTHORIZED, _fingerprint, _text, _time
from execution_workbench import _fields, build
from research_preflight import parse_page
from market_sources import Sources,transport_error_text

_NATIVE_SOURCE_READ = Sources.read

CLASSIFICATIONS = {"SUPPORTS_CONTEXT", "PARTIAL", "CONTRADICTS", "OUT_OF_SCOPE", "UNKNOWN"}
_SINGLE_PENDING_SUMMARY = ("Single-wave unresolved exact reads/reviews; earlier support cannot "
                           "resolve later pending context. Original wave fingerprint: ")


class SnapshotReader:
    """No network: exact caller-imported text or explicit unavailable marker."""
    def __init__(self, snapshots):
        self.snapshots = snapshots

    def read(self, item, parse):
        value = self.snapshots[item["url"]]
        if value is None:
            raise ValueError("caller-declared snapshot unavailable")
        return value

class ExactRoundSnapshotReader(SnapshotReader):
    """Invocation-local CLI adapter; native preflight checks fresh keys once."""
    def __init__(self,snapshots,used_read):
        super().__init__(dict(snapshots))
        self.used_read=used_read

    def read(self,item,parse):
        self.used_read.add(item["url"])
        return super().read(item,parse)


def prepare(request, directives):
    return _prepare_from_work(request, directives, build(request))


def _prepare_from_work(request, directives, workbench):
    """Private helper: reuse only work freshly built within this invocation."""
    pending = {r["task_id"]: r for r in workbench["next_tasks"]}
    # A provisional ready context is not immune to a newly supplied source.
    # Explicit direct leads may target review-queue tasks, never prerequisite-
    # blocked tasks. Automatic query planning still uses next_tasks only.
    eligible = {**pending, **{r["task_id"]:r for r in workbench["review_queue"]}}
    if not isinstance(directives, list) or not 1 <= len(directives) <= 36:
        raise ValueError("bounded explicitly supplied research directives required")
    jobs, seen, requested = [], set(), 0
    for d in directives:
        _fields(d, ("task_id", "alternative", "urls"))
        task = eligible.get(_text(d["task_id"]))
        if task is None:
            raise ValueError("not a current pending or context-review task")
        alt = d["alternative"]
        if (task["alternatives"] and alt not in task["alternatives"]) or (
                not task["alternatives"] and alt is not None):
            raise ValueError("alternative must match exact scoped task")
        key = (task["task_id"], alt)
        if key in seen:
            raise ValueError("combine leads for the same task and alternative")
        seen.add(key)
        if not isinstance(d["urls"], list) or any(not isinstance(u, str) for u in d["urls"]):
            raise ValueError("expected exact public URL list")
        urls = _public_urls(d["urls"])
        if len(set(urls)) != len(urls):
            raise ValueError("duplicate lead within one task")
        requested += len(urls)
        if requested > 144:
            raise ValueError("too many requested source reads")
        job = dict(task_id=task["task_id"], lever=task["lever"], alternative=alt,
                   question=task["question"], decision=task["decision"],
                   evidence_needed=task["evidence_needed"], urls=urls)
        job["work_id"] = _fingerprint(job)
        jobs.append(job)
    if len({u for j in jobs for u in j["urls"]}) > 36:
        raise ValueError("at most 36 unique public reads per collection wave")
    unassigned = [
        {"task_id": t["task_id"], "alternative": alt}
        for t in pending.values() for alt in (t["alternatives"] or [None])
        if (t["task_id"], alt) not in seen
    ]
    packet = {"protocol": "goal5_exact_source_work_v1", "origin": request["origin"],
              "scope_fingerprint": workbench["scope_fingerprint"], "as_of": request["as_of"],
              "work_items": jobs, "unassigned_pending_tasks": unassigned,
              "request_fingerprint": _fingerprint(request), "execution_authorized": False,
              "authority": NOT_AUTHORIZED}
    packet["work_fingerprint"] = _fingerprint(packet)
    return packet


def _page_digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _route(packet, pages):
    by_url = {}
    for page in pages:
        _fields(page, ("url", "text", "text_sha256"))
        url = page["url"]
        if (url in by_url or url not in {u for j in packet["work_items"] for u in j["urls"]}
                or not isinstance(page["text"], str) or not page["text"].strip()
                or _page_digest(page["text"]) != page["text_sha256"]):
            raise ValueError("invalid source body identity")
        by_url[url] = page
    items, missing = [], []
    for job in packet["work_items"]:
        for url in job["urls"]:
            base = {k: job[k] for k in ("work_id", "task_id", "lever", "alternative")}
            base["url"] = url
            if url not in by_url:
                missing.append(base)
                continue
            item = {**base, "text_sha256": by_url[url]["text_sha256"]}
            item["review_id"] = _fingerprint({"work_fingerprint": packet["work_fingerprint"], **item})
            items.append(item)
    return items, missing


def collect(request, directives, *, reader, capture_origin="CALLER_SUPPLIED_READER"):
    """Bounded public retrieval; never implicitly instantiate a network client.

    Reader must use the existing read(item, parse) contract. In a fixture the
    caller MUST provide controlled transport, not real market research.
    """
    return _collect_packet(request, prepare(request, directives), reader=reader, capture_origin=capture_origin)


def _collect_packet(request, packet, *, reader, capture_origin):
    """Private collection from a freshly validated invocation-local packet."""
    if capture_origin not in ("CALLER_SUPPLIED_READER", "IMPORTED_EXPLICIT_SNAPSHOT"):
        raise ValueError("unrecognized caller-declared source acquisition")
    if request["origin"] == "FIXTURE" and isinstance(reader, Sources):
        raise ValueError("fixtures require controlled reader transport")
    urls = list(dict.fromkeys(u for j in packet["work_items"] for u in j["urls"]))
    def read(url):
        try:
            item = {"kind": "web", "url": url}
            # Native fresh reads can flag transport-level incompleteness.
            # Historical prepared bodies and caller-supplied adapters retain
            # their existing untrusted capture contract and signatures.
            read_body = reader.read
            native = (isinstance(reader, Sources) and
                      getattr(read_body, "__func__", None) is _NATIVE_SOURCE_READ)
            body = (read_body(item, parse_page, require_complete=True)
                    if native else read_body(item, parse_page))
            # Caller adapters (including fresh cache misses) receive a
            # mutable request. Do not bind a body to the original URL if
            # the returned callback has changed its exact scope.
            if item != {"kind": "web", "url": url}:
                raise ValueError("source adapter changed exact source request")
            if not isinstance(body, str) or not body.strip():
                raise ValueError("empty source body")
            return {"url": url, "text": body, "text_sha256": _page_digest(body)}, None
        except (OSError, ValueError, TypeError, KeyError, HTTPException) as exc:
            return None, {"url": url, "error": transport_error_text(exc,180)}
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(read, urls))
    pages = [page for page, _ in results if page is not None]
    errors = [error for _, error in results if error is not None]
    return _assemble_collection(packet,pages,errors,
        captured_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),capture_origin=capture_origin)


def _assemble_collection(packet,pages,errors,*,captured_at,capture_origin):
    """Canonical native receipt for a locally built exact packet and page dispositions."""
    urls = list(dict.fromkeys(u for j in packet["work_items"] for u in j["urls"]))
    items, missing = _route(packet, pages)
    requested = sum(len(j["urls"]) for j in packet["work_items"])
    result = {**packet, "protocol": "goal5_untrusted_source_collection_v1",
              "captured_at": captured_at,
              "source_freshness_authenticated": False, "capture_origin": capture_origin,
              "pages": pages, "review_items": items, "missing_reads": missing,
              "retrieval_errors": errors,
              "metrics": {"requested_reads": requested, "unique_reads": len(urls),
                          "retrieved_pages": len(pages), "avoided_duplicate_reads": requested - len(urls)},
              "source_context_authenticated": False, "best_proven": False}
    result["collection_fingerprint"] = _fingerprint(result)
    return result


def validate_reused_pages(request, collection):
    """Check local lineage shape only; merge_context verifies original waves."""
    rows = collection.get("reused_pages")
    if rows is None and collection.get("capture_origin") != "REUSED_RETAINED_SOURCE":
        return []
    if (collection.get("capture_origin") != "REUSED_RETAINED_SOURCE" or not isinstance(rows,list)
            or not rows or collection.get("fresh_capture_origin") not in
            ("CALLER_SUPPLIED_READER", "IMPORTED_EXPLICIT_SNAPSHOT")):
        raise ValueError("invalid retained body lineage")
    by_url = {p["url"]: p for p in collection["pages"]}
    seen = set()
    for row in rows:
        _fields(row, ("url", "text_sha256", "original_wave_fingerprint",
                      "original_collection_fingerprint", "original_captured_at",
                      "original_capture_origin", "original_recheck_by"))
        url = row["url"]
        if (url in seen or url not in by_url or row["text_sha256"] != by_url[url]["text_sha256"]
                or any(not isinstance(row[k],str) or not re.fullmatch("[0-9a-f]{64}",row[k])
                       for k in ("text_sha256","original_wave_fingerprint","original_collection_fingerprint"))
                or row["original_capture_origin"] not in ("CALLER_SUPPLIED_READER", "IMPORTED_EXPLICIT_SNAPSHOT")
                or _time(row["original_recheck_by"]) <= _time(request["as_of"])
                or (request["origin"] != "FIXTURE" and _time(row["original_captured_at"]) > _time(request["as_of"]))):
            raise ValueError("wrong, stale or future retained body lineage")
        _time(row["original_captured_at"])
        seen.add(url)
    return rows


def _validate_collection_accounting(packet, collection, reused):
    """Replay deterministic work accounting, not the actual transport/authenticity."""
    urls={u for j in packet["work_items"] for u in j["urls"]}
    read_urls={p["url"] for p in collection["pages"]}
    requested=sum(len(j["urls"]) for j in packet["work_items"])
    expected=dict(requested_reads=requested,unique_reads=len(urls),
                  retrieved_pages=len(read_urls),avoided_duplicate_reads=requested-len(urls))
    metrics=collection.get("metrics")
    if not isinstance(metrics,dict):
        raise ValueError("exact collection work accounting required")
    # Cache planning reports extended metrics even when no retained body was
    # eligible. Direct collections retain the original four-field shape.
    extended=set(metrics)==set(expected)|{"retained_page_reuses","reader_calls"}
    if extended:
        expected.update(retained_page_reuses=len(reused),reader_calls=len(urls)-len(reused))
    if (reused and not extended or set(metrics)!=set(expected)
            or any(type(metrics[k]) is not int or metrics[k]!=v for k,v in expected.items())):
        raise ValueError("inconsistent exact collection work accounting")
    errors=collection.get("retrieval_errors")
    if not isinstance(errors,list):
        raise ValueError("exact missing URL error accounting required")
    seen=set()
    for row in errors:
        _fields(row,("url","error"))
        url=row["url"]
        if (not isinstance(url,str) or url in seen or url not in urls-read_urls
                or not isinstance(row["error"],str)):
            raise ValueError("inconsistent exact missing URL error")
        seen.add(url)
    if seen!=urls-read_urls:
        raise ValueError("each missing URL requires its exact retrieval error")
    if (collection.get("capture_origin") not in ("CALLER_SUPPLIED_READER","IMPORTED_EXPLICIT_SNAPSHOT",
                                                 "REUSED_RETAINED_SOURCE")
            or len(reused)==0 and "fresh_capture_origin" in collection
            or any(collection.get(k) is not False for k in
                   ("source_freshness_authenticated","source_context_authenticated","best_proven"))):
        raise ValueError("invalid untrusted capture origin or authority flags")


def review(request, directives, collection, notes, *, expected_fingerprint):
    """Bind caller-supplied semantic reviews to exact task, alternative and quote.

    Digest checks detect accidental change, not reviewer/source authenticity.
    No automatic claim admission or completion from reading a page.
    """
    packet = prepare(request, directives)
    if not isinstance(collection, dict):
        raise ValueError("expected prior collection")
    raw = {k: v for k, v in collection.items() if k != "collection_fingerprint"}
    if (collection.get("collection_fingerprint") != expected_fingerprint
            or _fingerprint(raw) != expected_fingerprint
            or collection.get("protocol") != "goal5_untrusted_source_collection_v1"
            or any(collection.get(k) != v for k, v in packet.items() if k != "protocol")):
        raise ValueError("changed or out-of-scope collection")
    _time(collection["captured_at"])
    reused=validate_reused_pages(request, collection)
    items, missing = _route(packet, collection["pages"])
    if items != collection.get("review_items") or missing != collection.get("missing_reads"):
        raise ValueError("invalid review routing")
    _validate_collection_accounting(packet, collection, reused)
    by_id = {i["review_id"]: i for i in items}
    pages = {p["url"]: p for p in collection["pages"]}
    if not isinstance(notes, list) or len(notes) > len(items):
        raise ValueError("bounded per-receipt review notes required")
    reviewed = {}
    for note in notes:
        _fields(note, ("review_id", "quote", "classification", "claim", "decision_effect"))
        item = by_id.get(_text(note["review_id"]))
        if item is None or item["review_id"] in reviewed:
            raise ValueError("unknown or duplicate exact review receipt")
        quote = _text(note["quote"])
        if quote not in pages[item["url"]]["text"] or note["classification"] not in CLASSIFICATIONS:
            raise ValueError("review requires an exact quote and supported classification")
        _text(note["claim"]); _text(note["decision_effect"])
        reviewed[item["review_id"]] = {**item, **note}
    return {"protocol": "goal5_untrusted_source_review_v1",
            "collection_fingerprint": expected_fingerprint,
            "reviewed": list(reviewed.values()), "unreviewed": [i for i in items if i["review_id"] not in reviewed],
            "missing_reads": missing, "unassigned_pending_tasks": packet["unassigned_pending_tasks"],
            "findings": [], "independent_review_authenticated": False,
            "source_context_authenticated": False, "best_proven": False,
            "execution_authorized": False, "authority": NOT_AUTHORIZED,
            "next_step": "Resolve missing/contrary context; independently check semantic scope, source, freshness and decision consequence."}


def _review_window_layout(collection, routed, max_chars, overlap_chars):
    by_url = {}
    for item in routed["unreviewed"]:
        by_url.setdefault(item["url"], []).append(item["review_id"])
    stride = max_chars - overlap_chars
    layout, total = [], 0
    for page in collection["pages"]:
        count = 1 + (max(0, len(page["text"]) - max_chars) + stride - 1) // stride
        layout.append((total, count, page, by_url[page["url"]]))
        total += count
    return stride, layout, total


def _review_window_row(first, page, review_ids, index, fingerprint, max_chars, stride):
    start = (index-first)*stride
    end = min(start+max_chars, len(page["text"]))
    identity = dict(collection_fingerprint=fingerprint, url=page["url"],
                    text_sha256=page["text_sha256"], start=start, end=end,
                    review_ids=list(review_ids))
    return dict(**identity, index=index, window_id=_fingerprint(identity),
                text=page["text"][start:end])


def _require_reconcilable_window_layout(layout):
    total_associations=sum(count*len(ids) for _,count,_,ids in layout)
    if total_associations>8192:
        raise ValueError("window progress exceeds 8192 associations; choose larger windows or smaller scope before recording work")
    return total_associations


def plan_review_windows(request, directives, collection, *, expected_fingerprint,
                        max_chars, overlap_chars, start_window, max_windows, require_reconcilable=False):
    """Page bounded, exact source-text windows for caller-side semantic work.

    One window can serve multiple separate review associations for the same
    original body. Offsets are half-open Python Unicode character positions.
    This is a text bound, not a tokenizer, prompt/output budget or a semantic
    completion check: the caller may need more surrounding context. Paging
    never certifies even a previously returned window as reviewed. Normal
    review/ingest and original-wave lineage requirements are unchanged.
    """
    if (type(require_reconcilable) is not bool or type(max_chars) is not int or not 32 <= max_chars <= 65536
            or type(overlap_chars) is not int or not 0 <= overlap_chars <= max_chars // 2
            or type(start_window) is not int or start_window < 0
            or type(max_windows) is not int or not 1 <= max_windows <= 128):
        raise ValueError("explicit bounded source text window and page parameters required")
    routed = review(request, directives, collection, [],
                    expected_fingerprint=expected_fingerprint)
    stride, layout, total = _review_window_layout(collection, routed, max_chars, overlap_chars)
    if require_reconcilable:_require_reconcilable_window_layout(layout)
    rows = []
    for first, count, page, review_ids in layout:
        # Jump directly to the requested global window interval; omitted
        # source-text slices are never allocated.
        for index in range(max(first, start_window), min(first+count, start_window+max_windows)):
            rows.append(_review_window_row(first, page, review_ids, index,
                                           expected_fingerprint, max_chars, stride))
    if start_window > total:
        raise ValueError("source review window cursor beyond exact collection")
    end_window = start_window + len(rows)
    result = dict(protocol="goal5_untrusted_source_review_windows_v1",
                  collection_fingerprint=expected_fingerprint,
                  max_chars=max_chars, overlap_chars=overlap_chars,
                  start_window=start_window, max_windows=max_windows,
                  total_windows=total, windows=rows,
                  next_window=end_window if end_window < total else None,
                  omitted_before=start_window, omitted_after=total-end_window,
                  work_items=deepcopy(collection["work_items"]), unreviewed=routed["unreviewed"],
                  missing_reads=routed["missing_reads"],
                  unassigned_pending_tasks=routed["unassigned_pending_tasks"],
                  findings=[], independent_review_authenticated=False,
                  source_context_authenticated=False, best_proven=False,
                  execution_authorized=False, authority=NOT_AUTHORIZED,
                  limitation="Bounds only source text characters, not model tokens, prompt or response size. "
                             "Every association stays unreviewed; select exact quotes and check missing or "
                             "cross-window context before using the existing review and lineage gates.")
    return dict(result, worksheet_fingerprint=_fingerprint(result))


def reconcile_review_windows(request, directives, collection, *, expected_fingerprint,
                             max_chars, overlap_chars, results, max_next_windows, next_policy="ORDERED",
                             context_resolutions=None):
    """Reconcile caller-declared window work; never admit evidence or a finding.

    Exact progress is per window AND scoped review receipt. Explicit context
    holds are not silently requeued or treated as resolved. Overlapping exact
    quote observations share identity only when association, absolute original
    offsets, classification and decision content all match. All review receipts
    still require the existing whole-context review/lineage process.
    """
    if (type(max_chars) is not int or not 32 <= max_chars <= 65536
            or type(overlap_chars) is not int or not 0 <= overlap_chars <= max_chars//2
            or type(max_next_windows) is not int or not 1 <= max_next_windows <= 128
            or not isinstance(results,list) or len(results)>8192
            or next_policy not in ("ORDERED","PRIORITY_SHORTEST_SCOPE")
            or context_resolutions is not None and (not isinstance(context_resolutions,list)
                or len(context_resolutions)>8192)):
        raise ValueError("bounded exact window progress parameters required")
    routed = review(request,directives,collection,[],expected_fingerprint=expected_fingerprint)
    stride, layout, total = _review_window_layout(collection,routed,max_chars,overlap_chars)
    # Refuse a layout that cannot fit a complete normalized result journal.
    # Without this guard a caller could spend effort recording thousands of
    # dispositions and then be unable to reconcile the final window.
    total_associations=_require_reconcilable_window_layout(layout)
    associations = {rid:dict(review_id=rid,total_windows=count,recorded_windows=0,
                             context_hold_windows=0,contrary_observations=0)
                    for _,count,_,ids in layout for rid in ids}
    recorded, seen_results, duplicate_results = {}, {}, 0
    observations, holds = {}, []
    duplicates = 0
    for record in results:
        _fields(record,("window_index","window_id","review_id","disposition","reason","observations"))
        index=record["window_index"]; rid=_text(record["review_id"])
        if (type(index) is not int or not 0<=index<total
                or record["disposition"] not in ("NO_RELEVANT_CONTEXT","OBSERVED","NEEDS_CONTEXT")
                or not isinstance(record["observations"],list) or len(record["observations"])>16):
            raise ValueError("invalid window progress disposition")
        _text(record["reason"])
        first,count,page,ids=next(l for l in layout if l[0]<=index<l[0]+l[1])
        window=_review_window_row(first,page,ids,index,expected_fingerprint,max_chars,stride)
        if rid not in ids or record["window_id"]!=window["window_id"] or rid!=record["review_id"]:
            raise ValueError("out-of-scope window or review association")
        if ((record["disposition"]=="NO_RELEVANT_CONTEXT" and record["observations"])
                or (record["disposition"]=="OBSERVED" and not record["observations"])):
            raise ValueError("disposition requires consistent explicit observations")
        key=(index,rid)
        if key in seen_results:
            if seen_results[key]!=record:
                raise ValueError("competing exact window dispositions require explicit reconciliation")
            duplicate_results+=1
            continue
        accepted=deepcopy(record); seen_results[key]=accepted
        recorded.setdefault(index,set()).add(rid)
        associations[rid]["recorded_windows"]+=1
        needs_context=record["disposition"]=="NEEDS_CONTEXT"
        for observation in record["observations"]:
            _fields(observation,("start","end","quote","classification","claim","decision_effect"))
            start,end=observation["start"],observation["end"]
            if (type(start) is not int or type(end) is not int
                    or not window["start"]<=start<end<=window["end"]
                    or not isinstance(observation["classification"],str)
                    or observation["classification"] not in CLASSIFICATIONS):
                raise ValueError("observation outside exact window or unsupported classification")
            _text(observation["quote"]); _text(observation["claim"]); _text(observation["decision_effect"])
            if page["text"][start:end]!=observation["quote"]:
                raise ValueError("observation requires exact original source offsets and text")
            body=dict(collection_fingerprint=expected_fingerprint,review_id=rid,
                      url=page["url"],text_sha256=page["text_sha256"],**deepcopy(observation))
            oid=_fingerprint(body)
            if oid in observations:
                duplicates+=1
            else:
                observations[oid]=dict(**body,observation_id=oid,windows={})
                associations[rid]["contrary_observations"]+=int(observation["classification"]=="CONTRADICTS")
            observations[oid]["windows"][index]=window["window_id"]
            if observation["classification"] in ("PARTIAL","UNKNOWN"):
                needs_context=True
        if needs_context:
            associations[rid]["context_hold_windows"]+=1
            holds.append(dict(window_index=index,window_id=window["window_id"],review_id=rid,
                              reason=record["reason"],disposition=record["disposition"]))
    resolved={}
    if context_resolutions:
        # This is explicit caller-declared resolution, not automatic semantic
        # inference. All original results and adverse observations survive.
        # Only OTHER originally non-held windows can supply genuinely new
        # original-source context for the same exact review association.
        original_holds={(h["window_index"],h["review_id"]):h for h in holds}
        for resolution in context_resolutions:
            _fields(resolution,("window_index","window_id","review_id","expected_result_fingerprint",
                                "context_observation_ids","reason"))
            index=resolution["window_index"];rid=_text(resolution["review_id"])
            _text(resolution["reason"])
            key=index,rid;refs=resolution["context_observation_ids"]
            if (type(index) is not int or rid!=resolution["review_id"] or key not in original_holds
                    or key in resolved or resolution["window_id"]!=original_holds[key]["window_id"]
                    or resolution["expected_result_fingerprint"]!=_fingerprint(seen_results[key])
                    or not isinstance(refs,list) or not 1<=len(refs)<=16
                    or any(not isinstance(oid,str) for oid in refs) or len(set(refs))!=len(refs)):
                raise ValueError("exact original context hold and distinct observation references required")
            first,count,page,_=next(l for l in layout if l[0]<=index<l[0]+l[1])
            start=(index-first)*stride;end=min(start+max_chars,len(page["text"]))
            for oid in refs:
                o=observations.get(oid)
                if (o is None or o["review_id"]!=rid or o["classification"] in ("PARTIAL","UNKNOWN")
                        or not (o["start"]<start or o["end"]>end)
                        or not any(i!=index and (i,rid) not in original_holds for i in o["windows"])):
                    raise ValueError("resolution requires distinct non-held original context for the same review")
            resolved[key]=dict(original_hold=deepcopy(original_holds[key]),resolution=deepcopy(resolution))
            associations[rid]["context_hold_windows"]-=1
        holds=[h for h in holds if (h["window_index"],h["review_id"]) not in resolved]
    for row in associations.values():
        row["unseen_windows"]=row["total_windows"]-row["recorded_windows"]
        row["route"]=("REVIEW_UNSEEN_WINDOWS" if row["unseen_windows"] else
                      "RESOLVE_CONTEXT_HOLDS" if row["context_hold_windows"] else
                      "CONTRARY_CONTEXT_CHALLENGE" if row["contrary_observations"] else
                      "READY_FOR_SCOPE_SYNTHESIS")
    pending=[]
    if next_policy=="PRIORITY_SHORTEST_SCOPE":
        # Rank only declared/inherited task urgency and the distinct unseen
        # windows needed by a current task in this exact collection. No
        # estimate of relevance, judgment time, or decision completeness.
        priorities={"BLOCKING":0,"MATERIAL":1,"LATER":2}
        tier={t["task_id"]:priorities[t.get("priority","MATERIAL")] for t in build(request)["tasks"]}
        task_by_review={r["review_id"]:r["task_id"] for r in routed["unreviewed"]}
        scopes={};candidates=[]
        for first,count,page,ids in layout:
            for index in range(first,first+count):
                remaining=[rid for rid in ids if rid not in recorded.get(index,())]
                if not remaining:continue
                task_ids={task_by_review[rid] for rid in remaining}
                for tid in task_ids:scopes.setdefault(tid,set()).add(index)
                candidates.append((first,page,ids,index,remaining,task_ids))
        def priority(row):
            tasks=row[-1]
            best=min((tier[t],len(scopes[t])) for t in tasks)
            return (*best,-sum((tier[t],len(scopes[t]))==best for t in tasks),
                    -sum((tier[task_by_review[rid]],len(scopes[task_by_review[rid]]))==best
                         for rid in row[4]),row[3])
        for first,page,ids,index,remaining,_ in sorted(candidates,key=priority)[:max_next_windows]:
            window=_review_window_row(first,page,ids,index,expected_fingerprint,max_chars,stride)
            pending.append(dict(**window,pending_review_ids=remaining))
    else:
        # Legacy ordered mode visits only recorded windows plus bounded next page.
        for first,count,page,ids in layout:
            for index in range(first,first+count):
                remaining=[rid for rid in ids if rid not in recorded.get(index,())]
                if remaining:
                    window=_review_window_row(first,page,ids,index,expected_fingerprint,max_chars,stride)
                    pending.append(dict(**window,pending_review_ids=remaining))
                if len(pending)>=max_next_windows:break
            if len(pending)>=max_next_windows:break
    unique=[]
    for oid in sorted(observations):
        entry=observations[oid]
        windows=entry.pop("windows")
        unique.append(dict(**entry,window_ids=[windows[i] for i in sorted(windows)]))
    result=dict(protocol="goal5_untrusted_window_review_progress_v1",
                collection_fingerprint=expected_fingerprint,max_chars=max_chars,overlap_chars=overlap_chars,
                max_next_windows=max_next_windows,total_windows=total,
                results=[seen_results[key] for key in sorted(seen_results)],
                observations=unique,associations=list(associations.values()),
                context_holds=sorted(holds,key=lambda x:(x["window_index"],x["review_id"])),
                next_windows=pending,work_items=deepcopy(collection["work_items"]),
                unreviewed=routed["unreviewed"],missing_reads=routed["missing_reads"],
                unassigned_pending_tasks=routed["unassigned_pending_tasks"],
                metrics=dict(total_associations=total_associations,recorded_associations=len(seen_results),
                             unseen_associations=total_associations-len(seen_results),
                             context_hold_associations=len(holds),duplicate_results=duplicate_results,
                             unique_observations=len(unique),avoided_duplicate_observations=duplicates),
                findings=[],independent_review_authenticated=False,source_context_authenticated=False,
                best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
                limitation="Caller-declared progress only; no verified source/semantic completion. "
                           "Retain normalized exact results; resolve context holds and contrary observations "
                           "and use existing whole-source review/lineage gates before provisional context.")
    if resolved:
        result["context_resolutions"]=[resolved[key]["resolution"] for key in sorted(resolved)]
        result["resolved_context_holds"]=[resolved[key] for key in sorted(resolved)]
        result["metrics"]["resolved_context_hold_associations"]=len(resolved)
    if next_policy!="ORDERED":
        result["next_policy"]=next_policy
    return dict(result,progress_fingerprint=_fingerprint(result))


def ingest_context(request, directives, collection, notes, *, expected_fingerprint, recheck_by):
    """Apply only complete, unverified source context to provisional routing.

    The cutoff is the caller's explicit recheck deadline, NOT accepted source
    freshness or a provider expiry. Partial/unreviewed/missing work stays in
    the returned receipt. New exact pending observations reopen previously
    ready context until scoped recovery or recheck; they do not reject a case.
    A contrary receipt remains visible as CONFLICT (not candidate rejection).
    Keep collection/notes and this receipt alongside the returned request.
    """
    routed = review(request, directives, collection, notes,
                    expected_fingerprint=expected_fingerprint)
    if collection.get("reused_pages"):
        raise ValueError("retained body context requires merge_context with exact original waves")
    cutoff = _time(recheck_by)
    if cutoff <= _time(request["as_of"]) or (request["origin"] != "FIXTURE"
            and cutoff <= _time(collection["captured_at"])):
        raise ValueError("future explicit context recheck deadline required")
    work=build(request)
    touched={x["task_id"] for field in ("reviewed","unreviewed","missing_reads") for x in routed[field]}
    tasks=work["next_tasks"]+[t for t in work["review_queue"] if t["task_id"] in touched]
    findings, unresolved = [], []
    wave_identity = _fingerprint(dict(request=request, directives=directives,
        collection=collection, notes=notes, expected_fingerprint=expected_fingerprint,
        recheck_by=recheck_by))
    for task in tasks:
        identity = task["task_id"]
        rows = [x for x in routed["reviewed"] if x["task_id"] == identity]
        required = set(task["alternatives"] or [None])
        covered = {x["alternative"] for x in rows if x["classification"] == "SUPPORTS_CONTEXT"}
        pending = [x for field in ("unreviewed", "missing_reads", "unassigned_pending_tasks")
                   for x in routed[field] if x["task_id"] == identity]
        states = {x["classification"] for x in rows}
        explicit_pending = [x for x in pending if "url" in x]
        mechanical_hold = False
        detail = {"task_id": identity, "lever": task["lever"],
                  "uncovered_alternatives": sorted(required - covered, key=lambda x: str(x)),
                  "pending": pending, "classifications": sorted(states),
                  "review_ids": [x["review_id"] for x in rows]}
        if "CONTRADICTS" in states:
            status = "CONFLICT"
            if pending:
                unresolved.append(detail)
        elif covered == required and not pending and not states.intersection({"PARTIAL", "UNKNOWN"}):
            status = "CONTEXT_READY"
        else:
            unresolved.append(detail)
            if (task["route"]=="INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW"
                    and (explicit_pending or states.intersection({"PARTIAL","UNKNOWN"}))):
                status="UNRESOLVED"
                mechanical_hold = bool(explicit_pending) and states <= {"SUPPORTS_CONTEXT"}
            else:
                continue
        findings.append({"task_id": identity, "status": status,
                         "source_ids": [x["review_id"] for x in rows],
                         "summary": (_SINGLE_PENDING_SUMMARY + wave_identity if mechanical_hold else
                                     "Caller-supplied exact quotation review; " + status
                                     + ". Preserve receipt and source bodies; no independent admission, "
                                     "actual outcome, source freshness or permission established."),
                         "valid_until": recheck_by})
    updated = {**request, "findings": [*request["findings"], *findings]}
    return {"protocol": "goal5_provisional_context_ingest_v1", "source_review": routed,
            "recheck_by": recheck_by, "findings": findings, "unresolved": unresolved,
            "next_request": updated, "workbench": build(updated),
            "source_context_authenticated": False, "independent_review_authenticated": False,
            "source_freshness_authenticated": False, "best_proven": False,
            "execution_authorized": False, "authority": NOT_AUTHORIZED}
