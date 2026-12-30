"""Exact no-transport deadline partition of a completed ordinary research round.

The original round is retained unchanged as a provenance anchor. Subset
collections preserve exact original bodies/errors/timestamp and root lineage;
canonical review IDs are re-bound only to the identical scoped association.
"""
from copy import deepcopy
from execution_intelligence import _fingerprint,_time,_text
from execution_workbench_sources import prepare,review,_route
from execution_workbench_cache import _deadline_directive_groups


def _association(row):
    return row["task_id"],row["alternative"],row["url"],row["text_sha256"]


def _subset_collection(request,directives,original):
    packet=prepare(request,directives)
    urls={u for d in directives for u in d["urls"]}
    pages=[p for p in original["pages"] if p["url"] in urls]
    errors=[e for e in original["retrieval_errors"] if e["url"] in urls]
    roots=[h for h in original.get("reused_pages",[]) if h["url"] in urls]
    items,missing=_route(packet,pages)
    requested=sum(len(d["urls"]) for d in directives)
    metrics=dict(requested_reads=requested,unique_reads=len(urls),retrieved_pages=len(pages),
                 avoided_duplicate_reads=requested-len(urls))
    if "reader_calls" in original["metrics"]:
        metrics.update(retained_page_reuses=len(roots),reader_calls=len(urls)-len(roots))
    fresh_origin=original.get("fresh_capture_origin",original["capture_origin"])
    result=dict(packet,protocol="goal5_untrusted_source_collection_v1",captured_at=original["captured_at"],
        source_freshness_authenticated=False,capture_origin="REUSED_RETAINED_SOURCE" if roots else fresh_origin,
        pages=pages,review_items=items,missing_reads=missing,retrieval_errors=errors,metrics=metrics,
        source_context_authenticated=False,best_proven=False)
    if roots:result.update(fresh_capture_origin=fresh_origin,reused_pages=roots)
    return dict(result,collection_fingerprint=_fingerprint(result))


def _partition_round_waves(round_,notes,requested_recheck_by):
    """Build deterministic standard waves from a validated exact original."""
    request=round_["active_request"];original=round_["collection"]
    if _time(requested_recheck_by)<=_time(request["as_of"]):
        raise ValueError("future explicit context recheck deadline required")
    review(request,round_["directives"],original,notes,expected_fingerprint=original["collection_fingerprint"])
    # Ordinary retention requires exact opaque IDs for semantic findings.
    # Remapping must not turn an otherwise rejected padded ID into one.
    if any(_text(n["classification"]) in ("SUPPORTS_CONTEXT","CONTRADICTS")
           and _text(n["review_id"])!=n["review_id"] for n in notes):
        raise ValueError("invalid opaque reference")
    group=_deadline_directive_groups(original["work_items"],
        {r["url"]:r for r in original.get("reused_pages",[])},requested_recheck_by)
    if not group:raise ValueError("nonempty exact original source work required")
    original_ids={_association(x):x["review_id"] for x in original["review_items"]}
    by_note={_text(x["review_id"]) for x in notes}
    waves=[];mappings=[]
    for cutoff,ds in sorted(group.items(),key=lambda pair:(_time(pair[0]),pair[0])):
        # Single deadline uses the complete original receipt unchanged.
        sub=original if len(group)==1 and ds==round_["directives"] else _subset_collection(request,ds,original)
        mapping={original_ids[_association(x)]:x["review_id"] for x in sub["review_items"]}
        # Preserve the caller's relative note ordering within each partition.
        selected=[(n if sub is original else dict(n,review_id=mapping[_text(n["review_id"])]))
                  for n in notes if _text(n["review_id"]) in mapping]
        waves.append(dict(request=request,directives=ds,collection=sub,notes=selected,
            expected_fingerprint=sub["collection_fingerprint"],recheck_by=cutoff))
        mappings.extend(dict(original_review_id=key,group_review_id=value,
            group_collection_fingerprint=sub["collection_fingerprint"]) for key,value in mapping.items())
    if len(mappings)!=len(original_ids) or set(by_note)-{x["original_review_id"] for x in mappings}:
        raise ValueError("exact original review associations must be preserved")
    return deepcopy(waves),mappings


def _partition_receipt(round_,notes,requested_recheck_by,waves,mappings):
    partition=dict(original_collection_fingerprint=round_["collection"]["collection_fingerprint"],
        requested_recheck_by=requested_recheck_by,original_notes=deepcopy(notes),review_mappings=mappings,
        group_collection_fingerprints=[x["collection"]["collection_fingerprint"] for x in waves],
        no_additional_reader_calls=True,execution_authorized=False)
    return dict(partition,partition_fingerprint=_fingerprint(partition))


def _assert_partition_closes_round(records,round_):
    """Verify a contiguous exact subset closure for archive/continuation replay.

    The declared maximum subgroup cutoff is enough to reconstruct the unique
    min(original, declared) partition; no claim of original authority follows.
    Return only after every original URL (including failed reads) is present
    in its one exact derived collection and all groups are in canonical order.
    """
    old=round_["prior_waves"];original=round_["collection"]
    wanted={u for d in round_["directives"] for u in d["urls"]}
    seen=set();block=[]
    for w in records[len(old):len(old)+len(wanted)]:
        urls={u for d in w["directives"] for u in d["urls"]}
        if not urls or not urls<=wanted or urls&seen:break
        seen.update(urls);block.append(w)
        if seen==wanted:break
    if seen!=wanted or not block:raise ValueError("complete original collection into exact retained history before continuation")
    declared=max((w["recheck_by"] for w in block),key=_time)
    expected,_=_partition_round_waves(round_,[],declared)
    keys=("request","directives","collection","expected_fingerprint","recheck_by")
    if len(block)!=len(expected) or any(any(a[k]!=b[k] for k in keys) for a,b in zip(block,expected)):
        raise ValueError("exact original collection deadline partition required before continuation")


def preview_round_deadlines(round_,*,expected_round_fingerprint,recheck_by):
    """Preflight exact collected work before spending judgment on review notes.

    Inspect only the retained original, not callbacks or claimed review
    results. A compatible deadline is not a semantic or execution approval.
    """
    from execution_workbench_round import _validate_collected_round,_continuation_references
    from execution_workbench_continuation import _prior_leads
    from execution_workbench_retention import _validate_history,_extend_validated_wave
    from execution_workbench_archive import MAX_RETAINED_WAVES

    _validate_collected_round(round_)
    if round_["round_fingerprint"]!=expected_round_fingerprint:
        raise ValueError("exact original round fingerprint required")
    _continuation_references(round_)
    _prior_leads(round_)
    waves,mappings=_partition_round_waves(round_,[],recheck_by)
    prior_count=len(round_["prior_waves"])
    if prior_count+len(waves)>MAX_RETAINED_WAVES:
        raise ValueError("bounded retained waves; all exact deadline groups required")
    validated=_validate_history(round_["prior_waves"])
    groups=[]
    for w in waves:
        validated=_extend_validated_wave(validated,w)
        c=w["collection"]
        groups.append(dict(recheck_by=w["recheck_by"],directives=w["directives"],
            collection_fingerprint=c["collection_fingerprint"],
            reused_pages=c.get("reused_pages",[]),missing_reads=c["missing_reads"],
            metrics=c["metrics"]))
    original=round_["collection"]
    roots=original.get("reused_pages",[])
    earliest=min((r["original_recheck_by"] for r in roots),key=lambda s:(_time(s),s),default=None)
    compatible=earliest is None or _time(recheck_by)<=_time(earliest)
    preview=dict(protocol="goal5_untrusted_round_deadline_preview_v1",
        round_fingerprint=expected_round_fingerprint,
        original_collection_fingerprint=original["collection_fingerprint"],
        requested_recheck_by=recheck_by,earliest_original_recheck_by=earliest,
        legacy_deadline_compatible=compatible,
        completion_arguments=dict(recheck_by=recheck_by,separate_deadlines=True),
        prior_wave_count=prior_count,additional_wave_count=len(waves),
        retained_wave_limit=MAX_RETAINED_WAVES,groups=groups,review_mappings=mappings,
        additional_reader_calls=0,additional_search_calls=0,
        review_notes_validated=False,source_context_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False)
    return dict(deepcopy(preview),preview_fingerprint=_fingerprint(preview))
