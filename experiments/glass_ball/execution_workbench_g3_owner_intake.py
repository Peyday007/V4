"""Join exact minimized owner-local projection receipts into existing G3 review.

This is a consumer of explicitly supplied bytes, not an owner/source reader.
File digests and self-fingerprints bind assertions, never authenticate a
receipt, allocation, outcome, or source owner.
"""
from execution_intelligence import _exact_json,_fingerprint,_ids,NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_g3 import _sha256,review_g3_cohort_evidence
from execution_workbench_g3_owner_exports import _journey_projection_receipt

MAX_RECEIPT_BYTES=64*1024*1024
MAX_CAPTURE_ROWS=20000
MAX_APPEND_STAGES=32
REVIEW_OPTIONS=("project_total_export","include_paired_diagnostics","include_practical_margin_diagnostic","include_guardrail_sensitivity","include_unresolved_outcome_recovery",
                "exposure_records","allocation_context","partial_outcome_records","prior_outcome_context","outcome_history_context")
_COMMON=("protocol","capture_receipts","native_rows_supplied","actual_receipts_authenticated",
         "execution_authorized","authority","limitation","batch_projection_fingerprint")


def _count(value,limit=MAX_CAPTURE_ROWS):
    if type(value) is not int or not 0<=value<=limit:raise ValueError("exact bounded owner receipt count required")
    return value


def _export_shape(export,*,commitments=False):
    keys=("request_id","source_revision","source_blob","captured_at","cutoff","claimed_complete_history","rows","export_fingerprint")
    _fields(export,keys+(("owner_projection_id",) if commitments else ()))
    _sha256(export["request_id"]);_sha256(export["export_fingerprint"])
    if not isinstance(export["rows"],list) or len(export["rows"])>MAX_CAPTURE_ROWS:
        raise ValueError("bounded exact minimized owner export rows required")
    if type(export["claimed_complete_history"]) is not bool:
        raise ValueError("explicit owner history assertion required")
    # The existing full reviewer verifies each export fingerprint; the batch
    # fingerprint already binds the exact supplied bytes at this boundary.
    return len(export["rows"])


def _validate_append_history(batch,kind):
    """An append preserves exact earlier batch prefixes; file digests remain assertions."""
    history=batch["append_history"]
    if not isinstance(history,list) or not 1<=len(history)<=MAX_APPEND_STAGES:
        raise ValueError("bounded exact owner capture append history required")
    journey=kind=="journey"
    base_n=len(batch["base_exports"]) if journey else 0
    export_key="event_exports" if journey else "money_exports"
    count_key="prior_event_count" if journey else "prior_money_count"
    exports=batch[export_key]
    flag_keys=(("prior_base_count","prior_project_commitment_present") if journey else
               ("prior_project_row_present","prior_project_total_present"))
    claim_keys=("prior_file_sha256","prior_input_sha256","prior_batch_projection_fingerprint",count_key)
    final_context=((base_n,"project_commitment_export" in batch) if journey else
                   ("project_row_export" in batch,"project_total_export" in batch))
    project_root_index=(next((i for i,x in enumerate(batch["base_exports"]) if x["request_id"]==batch["project_commitment_export"]["request_id"]),None)
                        if journey and final_context[1] else None)
    if journey and final_context[1] and project_root_index is None:raise ValueError("project commitment context must have exact retained base capture")
    # Legacy prefixes retained fixed base/project context. The first flagged
    # stage binds that original context, then each later stage is explicit.
    legacy_context=final_context
    for record in history:
        if isinstance(record,dict) and any(k in record for k in flag_keys):
            legacy_context=tuple(record.get(k) for k in flag_keys)
            break
    final_state=(len(exports),*final_context)
    previous=None;pins=set();flagged=False;states=[]
    for i,record in enumerate(history):
        options=flag_keys if isinstance(record,dict) and any(k in record for k in flag_keys) else ()
        _fields(record,claim_keys+options)
        for k in claim_keys[:3]:_sha256(record[k])
        if flagged and not options:raise ValueError("owner project append history flags cannot disappear")
        context=tuple(record[k] for k in flag_keys) if options else legacy_context
        if journey:
            if type(context[0]) is not int or not 0<=context[0]<=base_n or type(context[1]) is not bool:
                raise ValueError("exact prior journey base count and project context presence required")
            if context[1]!=(project_root_index is not None and project_root_index<context[0]):
                raise ValueError("prior project commitment presence must match exact retained base source")
        elif any(type(v) is not bool for v in context):raise ValueError("explicit owner project context presence required")
        count=_count(record[count_key]);state=(count,*context)
        def strictly_before(a,b):
            return a!=b and all(x<=y for x,y in zip(a,b))
        if (not strictly_before(state,final_state) or (previous is not None and not strictly_before(previous,state))
            or record["prior_file_sha256"] in pins):
            raise ValueError("strictly advancing exact owner capture prefix required")
        if not (count or any(context)):raise ValueError("empty unbound retained owner prefix")
        if options and not flagged:flagged=True;first_flag=i
        previous=state;states.append(state);pins.add(record["prior_file_sha256"])
        prefix={k:v for k,v in batch.items() if k not in ("batch_projection_fingerprint","append_history")}
        if not journey:
            if not context[0]:
                for k in ("project_row_export","project_native_rows_supplied","project_unselected_rows"):prefix.pop(k,None)
            if not context[1]:prefix.pop("project_total_export",None)
        prefix[export_key]=exports[:count]
        if journey:
            prefix["base_exports"]=batch["base_exports"][:context[0]]
            if not context[1]:prefix.pop("project_commitment_export",None)
            summary=batch["capture_receipts"][:context[0]]+batch["capture_receipts"][base_n:base_n+count]
        else:summary=batch["capture_receipts"][:count]
        prefix["capture_receipts"]=summary
        prefix["native_rows_supplied"]=prefix.get("project_native_rows_supplied",0)+sum(r["native_rows_supplied"] for r in summary)
        if journey:prefix["distinct_rows_projected"]=sum(r["distinct_rows_projected"] for r in summary)
        if i:prefix["append_history"]=history[:i]
        if _fingerprint(prefix)!=record["prior_batch_projection_fingerprint"]:
            raise ValueError("exact retained owner batch prefix mismatch")
    if flagged:
        next_state=(states+[final_state])[first_flag+1]
        if states[first_flag][1:]==next_state[1:]:raise ValueError("first staged context append flag must introduce new context")


def _validate_journey_parent_history(batch,requests):
    """Every earlier event prefix must contain its exact canonical parent.

    Reuse already reviewed dependent request identities, including bound empty
    captures; projected row IDs alone cannot bind empty event histories.
    """
    history=batch.get("append_history",[])
    first=next((r for r in history if "prior_base_count" in r),None)
    if first is None:return # legacy event-only history retains all base sources
    parents={q["request_id"]:q["parent_projection"] for q in requests if q["function"]=="fulfillmentEvents"}
    base={(x["request_id"],x["export_fingerprint"]):i+1 for i,x in enumerate(batch["base_exports"])}
    required=[0]
    for event in batch["event_exports"]:
        parent=parents.get(event["request_id"])
        index=None if parent is None else base.get((parent["request_id"],parent["export_fingerprint"]))
        if index is None:raise ValueError("exact canonical dependent parent not found in retained base")
        required.append(max(required[-1],index))
    for stage in history:
        if required[stage["prior_event_count"]]>stage.get("prior_base_count",first["prior_base_count"]):
            raise ValueError("earlier owner event prefix lacks exact parent capture")


def _receipt(source,kind):
    if source is None:return {},None
    if not isinstance(source,(tuple,list)) or len(source)!=2:
        raise ValueError("explicit owner receipt bytes and digest required")
    data,pin=source
    if not isinstance(data,bytes) or len(data)>MAX_RECEIPT_BYTES:
        raise ValueError("bounded exact owner projection receipt required")
    receipt=_exact_json(data,pin)
    _fields(receipt,("protocol","operation","input_sha256","result"))
    append=receipt["operation"]==("append_owner_journey_events" if kind=="journey" else "append_owner_money_captures")
    if receipt["protocol"]!="goal5_owner_local_projection_file_v1" or (not append and receipt["operation"]!=f"project_owner_{kind}_exports"):
        raise ValueError("exact expected owner projection file protocol required")
    _sha256(receipt["input_sha256"])
    batch=receipt["result"]
    if not isinstance(batch,dict):raise ValueError("exact owner batch result required")
    extras=("money_exports",) if kind=="money" else ("base_exports","event_exports","distinct_rows_projected")
    project_keys=("project_row_export","project_native_rows_supplied","project_unselected_rows") if kind=="money" else ("project_commitment_export",)
    present=tuple(k for k in project_keys if k in batch)
    if present and present!=project_keys:raise ValueError("complete optional owner project context required")
    total_keys=("project_total_export",) if kind=="money" and "project_total_export" in batch else ()
    history_keys=("append_history",) if append else ()
    _fields(batch,_COMMON+extras+present+total_keys+history_keys)
    if (batch["protocol"]!=f"goal5_owner_{kind}_projection_batch_v1"
        or batch["actual_receipts_authenticated"] is not False or batch["execution_authorized"] is not False
        or batch["authority"]!=NOT_AUTHORIZED or not isinstance(batch["limitation"],str)):
        raise ValueError("unauthenticated owner projection context required")
    _sha256(batch["batch_projection_fingerprint"])
    if _fingerprint({k:v for k,v in batch.items() if k!="batch_projection_fingerprint"})!=batch["batch_projection_fingerprint"]:
        raise ValueError("owner batch fingerprint mismatch")
    lists=[batch["money_exports"]] if kind=="money" else [batch["base_exports"],batch["event_exports"]]
    if any(not isinstance(x,list) or len(x)>MAX_CAPTURE_ROWS for x in lists):
        raise ValueError("bounded owner export lists required")
    exports=[x for group in lists for x in group]
    summaries=batch["capture_receipts"]
    if not isinstance(summaries,list) or len(summaries)!=len(exports) or len(exports)>MAX_CAPTURE_ROWS:
        raise ValueError("exact per-capture receipt association required")
    seen={};raw=0;distinct=0
    for export,summary in zip(exports,summaries):
        rows=_export_shape(export)
        keys=("request_id","export_fingerprint","native_rows_supplied")
        extra=("projected_rows",) if kind=="money" else ("distinct_rows_projected","scope_excluded_rows","other_currency_rows","projection_fingerprint")
        _fields(summary,keys+extra)
        rid=export["request_id"]
        if summary["request_id"]!=rid or summary["export_fingerprint"]!=export["export_fingerprint"] or rid in seen:
            raise ValueError("unique ordered exact owner capture-to-export association required")
        seen[rid]=(export,summary);count=_count(summary["native_rows_supplied"]);raw+=count
        if kind=="money":
            if _count(summary["projected_rows"])!=rows or count!=rows:
                raise ValueError("exact scoped owner money row count required")
        else:
            n=_count(summary["distinct_rows_projected"]);excluded=_count(summary["scope_excluded_rows"]);foreign=_count(summary["other_currency_rows"])
            _sha256(summary["projection_fingerprint"]);distinct+=n
            if not foreign<=excluded<=count or rows!=count-excluded or not rows<=n<=count:
                raise ValueError("inconsistent owner journey capture counts")
    if kind=="money" and present:
        project=batch["project_row_export"];count=_count(batch["project_native_rows_supplied"],2000)
        rows=_export_shape(project);raw+=count
        if project["claimed_complete_history"] is not False or rows+_count(batch["project_unselected_rows"],2000)!=count:
            raise ValueError("bounded incomplete owner project sample required")
        if project["request_id"] in seen:raise ValueError("distinct scoped and project source requests required")
    if total_keys:
        total=batch["project_total_export"]
        _fields(total,("request_id","source_revision","source_blob","project_id","currency","cutoff","captured_at",
                      "claimed_complete_as_of","totals_by_kind","export_fingerprint"))
        _sha256(total["request_id"]);_sha256(total["export_fingerprint"])
        if total["request_id"] in seen or (present and total["request_id"]==batch["project_row_export"]["request_id"]):
            raise ValueError("distinct exact aggregate source request required")
        # Canonical G3 review verifies the aggregate scope, kind/cents,
        # fingerprint, timing, completeness assertion and row reconciliation.
    if kind=="journey":
        if _count(batch["distinct_rows_projected"])!=distinct:raise ValueError("inconsistent owner journey batch count")
        project=batch.get("project_commitment_export")
        if "project_commitment_export" in batch:
            rows=_export_shape(project,commitments=True)
            root=seen.get(project["request_id"])
            if (root is None or project["claimed_complete_history"] is not False
                or any(project[k]!=root[0][k] for k in ("captured_at","cutoff","source_revision","source_blob"))
                or rows>root[1]["distinct_rows_projected"]):
                raise ValueError("exact same-capture bounded owner commitment projection required")
        for rid,(export,summary) in seen.items():
            base_ids=_ids([row.get("id") if isinstance(row,dict) else None for row in export["rows"]])
            scoped=dict(zip(base_ids,export["rows"]))
            shared=project is not None and rid==project["request_id"]
            chosen={} if not shared else dict(zip(_ids([row.get("id") if isinstance(row,dict) else None
                for row in project["rows"]]),project["rows"]))
            if (len(set(scoped)|set(chosen))!=summary["distinct_rows_projected"] or
                len(set(chosen)-set(scoped))>summary["scope_excluded_rows"]-summary["other_currency_rows"] or
                any(scoped[row_id]!=chosen[row_id] for row_id in set(scoped)&set(chosen))):
                raise ValueError("inconsistent exact same-capture projected row identities")
            args=(export,summary["native_rows_supplied"],summary["distinct_rows_projected"],
                  summary["scope_excluded_rows"],summary["other_currency_rows"])
            exact=_journey_projection_receipt(*args,project_export=project) if shared else _journey_projection_receipt(*args)
            if summary["projection_fingerprint"]!=exact["projection_fingerprint"]:
                raise ValueError("exact single-capture projection fingerprint mismatch")
    if _count(batch["native_rows_supplied"])!=raw:
        raise ValueError("inconsistent owner native row total")
    if append:_validate_append_history(batch,kind)
    if not exports and not (kind=="money" and (present or total_keys)):
        raise ValueError("empty unbound owner receipt: omit unavailable source context")
    return batch,dict(file_sha256=pin,asserted_original_input_sha256=receipt["input_sha256"],
        batch_projection_fingerprint=batch["batch_projection_fingerprint"],
        source_request_ids=[e["request_id"] for e in exports]+
            ([batch["project_row_export"]["request_id"]] if kind=="money" and present else [])+
            ([batch["project_total_export"]["request_id"]] if total_keys else []),
        source_owner_authenticated=False,**({"append_history":batch["append_history"]} if append else {}))


def review_owner_projection_receipts(packet,experiment,design,g3_scope,allocations,records,*,
                                     money_receipt=None,journey_receipt=None,**options):
    """Validate minimized file assertions and invoke one existing full review.

    Each receipt is (exact bytes, expected SHA256), or None for absent context.
    At least one request-bound export must be supplied. A zero-row bound
    capture remains valid asserted context, never independently proven zero.
    """
    if set(options)-set(REVIEW_OPTIONS):raise ValueError("unknown exact G3 review option")
    if money_receipt is None and journey_receipt is None:raise ValueError("explicit owner projection receipt required")
    money,mp=_receipt(money_receipt,"money");journey,jp=_receipt(journey_receipt,"journey")
    if "project_total_export" in money:
        if options.get("project_total_export") is not None:raise ValueError("duplicate project aggregate source context")
        options["project_total_export"]=money["project_total_export"]
    report=review_g3_cohort_evidence(packet,experiment,design,g3_scope,money.get("money_exports",[]),allocations,
        journey.get("base_exports",[]),journey.get("event_exports",[]),records,
        project_row_export=money.get("project_row_export"),project_commitment_export=journey.get("project_commitment_export"),**options)
    _validate_journey_parent_history(journey,report["source_requests"])
    result=dict(protocol="goal5_owner_projection_intake_review_v1",owner_receipts=dict(money=mp,journey=jp),review=report,
        actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Exact file digests and self-fingerprints bind supplied assertions, not owner identity or actual receipt/outcome authentication.")
    return dict(result,intake_review_fingerprint=_fingerprint(result))
