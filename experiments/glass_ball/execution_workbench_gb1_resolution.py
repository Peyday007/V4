"""Read-only exact GB1 review-claim routing, not protected review admission.

G2 owns receipt authentication, response validation and commercial decisions.
The two supplied artifacts and their digests only bind caller-provided bytes.
Never recover or trust a protected receipt, send a response or execute here.
"""
from copy import deepcopy
import hashlib
import json
import re

from execution_intelligence import _exact_json, _ids, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_gb1 import FIT, TRANSLATION, RESPONSE, _V21_RESPONSE, _V20_RESPONSE, _V19_RESPONSE, _V17_RESPONSE, _V15_RESPONSE, _MODERN_RESPONSES, SHA, _gb1_digest, prepare, _prepare_checks, _start_prepared_gb1_checks

_WRAPPER = "gb1_protected_plan_review_request_v2"
_ENVELOPE = "gb1_protected_plan_review_response_v1"
_IDENTITIES = ("candidate_packet_fingerprint","objective_proposal_fingerprint","ledger_sha256")
_BINDINGS = ("review_purpose","missing_declared_inputs","declared_inputs_complete_for_final_fit_check")
_STATUS = ("SUPPORTED","NOT_APPLICABLE","UNRESOLVED","CONTRADICTED")
_CLAIM_FIELDS = ("reason","decisive_next_check","support_evidence","counterevidence",
                 "counterevidence_resolution","mapped_local_terms","cash_allocations")
_ROLES = ("support_evidence","counterevidence")


def _canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()


def _same(a,b):
    return _canonical(a)==_canonical(b)


def _require(ok,reason):
    if not ok:
        raise ValueError(reason)


def _sha(value):
    return isinstance(value,str) and SHA.fullmatch(value) is not None


def _comment(value,origin):
    return type(value) is int and (0<value<10**20 or value==0 and origin=="FIXTURE")


def _ref(ref):
    _fields(ref,("kind","id","sha256"))
    _require(isinstance(ref["kind"],str) and bool(ref["kind"]) and isinstance(ref["id"],str)
             and bool(ref["id"].strip()) and len(ref["id"])<=256 and _sha(ref["sha256"]),
             "invalid supplied evidence address")
    return ref["id"],ref["sha256"]


def _declared_span(claim):
    locator=claim.get("line_locator")
    match=re.fullmatch(r"lines:([1-9][0-9]{0,7})-([1-9][0-9]{0,7})",locator) if isinstance(locator,str) else None
    _require(match is not None,"expected canonical declared physical span")
    first,last=map(int,match.groups())
    _require(first<=last<=10_000_000 and last-first<1000,"invalid declared span")
    return {"first":first,"last":last}


def _group_claims(rows,response_protocol):
    """Check the redundant routing index preserves every original claim/role.

    Only metadata: no original receipt bytes or economic reconciliation.
    """
    grouped={}
    for cid,row in rows.items():
        for role in _ROLES:
            refs=row[role]
            _require(isinstance(refs,list) and len(refs)<=64,"invalid supplied receipt references")
            for ref in refs:
                ident,sha=_ref(ref)
                if ref["kind"]!="external_receipt":continue
                g=grouped.setdefault((ident,sha),{"id":ident,"sha256":sha,"verified":False,"check_roles":[]})
                g["check_roles"].append({"check_id":cid,"role":role})
        allocations=row["cash_allocations"]
        _require(isinstance(allocations,list),"invalid supplied allocation list")
        for claim in allocations:
            _require(isinstance(claim,dict),"invalid supplied allocation claim")
            ref=claim.get("receipt")
            ident,sha=_ref(ref)
            _require(ref["kind"]=="external_receipt" and ref in row["support_evidence"],
                     "allocation lost exact supporting receipt")
            g=grouped[(ident,sha)]
            entry={"check_id":cid,"claim":claim,"declared_physical_line_span":_declared_span(claim),
                   "receipt_byte_resolution_status":"PENDING_AUTHORIZED_ORIGINAL_BYTES_AND_LINEAGE"}
            if response_protocol in _MODERN_RESPONSES and row["descriptor"]["item_kind"]=="source_startup":
                entry["allocation_role"]="STARTUP_SOURCE_SUBALLOCATION_NOT_ADDITIONAL_COST"
            g.setdefault("unverified_cash_allocations",[]).append(entry)
    return grouped


def _normalized_index(rows):
    # G2's check iteration order is not semantic. Do not lose duplicates or
    # normalize actual receipt claims; compare sorted canonical entries.
    _require(isinstance(rows,list),"invalid supplied receipt index")
    out=[]
    for row in rows:
        _require(isinstance(row,dict),"invalid supplied receipt group")
        _fields(row,("id","sha256","verified","check_roles")+
                (("unverified_cash_allocations",) if "unverified_cash_allocations" in row else ()))
        g=dict(row)
        for key in ("check_roles","unverified_cash_allocations"):
            if key in g:
                _require(isinstance(g[key],list),"invalid supplied receipt-role/claim index")
                g[key]=sorted(g[key],key=_canonical)
        out.append(g)
    return sorted(out,key=_canonical)


def _validate_supplied_byte_binding(core,binding):
    """Accept G2's exact diagnostic shape, not a second recovery authority."""
    flags=("evidence_verified","receipt_authenticated","semantic_scope_verified","independent_lineage_verified",
           "objective_fit_verified","translation_verified","execution_authorized")
    ids=("protected_request_fingerprint","review_receipt_fingerprint","response_fingerprint","review_comment_id")
    _fields(binding,("status","authority",*flags,*ids,"resolution_fingerprint","required_count",
                     "matched_count","missing_count","invalid_count","receipts","acquisition_cohort_arithmetic"))
    _require(all(binding[k] is False for k in flags) and
        binding["authority"]=="EXACT_BYTE_INTEGRITY_ONLY; ORIGINAL_TRANSPORT_AND_INDEPENDENT_SEMANTIC_REVIEW_UNPROVEN" and
        all(_same(binding[k],core[k]) for k in ids) and
        binding["resolution_fingerprint"]==_gb1_digest(core),
        "supplied receipt diagnostic identity or authority mismatch")
    required={(x["id"],x["sha256"]):x for x in core["external_receipt_requirements"]}
    rows=binding["receipts"];seen=set();matched=missing=invalid=0
    _require(isinstance(rows,list) and len(rows)==len(required),"supplied receipt diagnostic address count mismatch")
    for row in rows:
        _require(isinstance(row,dict),"invalid supplied receipt diagnostic row")
        _fields(row,("id","sha256","check_roles","exact_bytes_match","allocation_spans","status",
                     "receipt_authenticated","semantic_scope_verified")+(("byte_count",) if "byte_count" in row else ()))
        key=(row["id"],row["sha256"]);status=row["status"]
        _require(key in required and key not in seen and
                 _same(sorted(row["check_roles"],key=_canonical),sorted(required[key]["check_roles"],key=_canonical)) and
                 row["receipt_authenticated"] is False and row["semantic_scope_verified"] is False and
                 isinstance(row["allocation_spans"],list),"supplied receipt diagnostic scope or authority mismatch")
        seen.add(key)
        if status=="MISSING_ORIGINAL_BYTES":missing+=1
        elif status in ("RECEIPT_DIGEST_MISMATCH","ALLOCATION_SPAN_UNRESOLVED"):invalid+=1
        elif status=="EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY":matched+=1
        else:raise ValueError("unknown supplied byte diagnostic status")
        byte_match=status in ("ALLOCATION_SPAN_UNRESOLVED","EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY")
        _require(row["exact_bytes_match"] is byte_match and
                 ((type(row.get("byte_count")) is int and 0<row["byte_count"]<=32*1024*1024) if byte_match
                  else "byte_count" not in row and not row["allocation_spans"]),
                 "supplied receipt byte flag or count mismatch")
    counts=(len(required),matched,missing,invalid)
    expected=("HOLD_NO_EXTERNAL_RECEIPTS_REQUESTED" if not required else
              "HOLD_MISSING_OR_INVALID_RECEIPT_BYTES" if missing or invalid else "ALL_REQUESTED_BYTES_MATCH_ONLY")
    _require(all(type(binding[k]) is int and binding[k]==n for k,n in zip(
        ("required_count","matched_count","missing_count","invalid_count"),counts)) and binding["status"]==expected and
        isinstance(binding["acquisition_cohort_arithmetic"],dict),
        "inconsistent supplied receipt diagnostic summary")
    # The diagnostic's allocation spans and arithmetic remain unverified
    # supplied data. Do not consume them as receipt proof or economic truth.


def _validate(w,res,origin):
    _fields(w,("protocol",*_BINDINGS,"candidate_review_comment_id","candidate_review_receipt_sha256",
              "candidate_review_identity","current_request","response_fields","response_protocol",
              "authority","evidence_verified","execution_authorized","fingerprint"))
    _require(w["protocol"]==_WRAPPER and w["response_protocol"]==_ENVELOPE and
             w["response_fields"]==["protocol","protected_request_fingerprint","plan_review_response"] and
             w["fingerprint"]==_gb1_digest({k:v for k,v in w.items() if k!="fingerprint"}) and
             w["evidence_verified"] is False and w["execution_authorized"] is False,
             "unsupported or changed protected request")
    _require(w["authority"]=="EXACT_GENERATED_REQUEST_AND_G1_RECEIPT_BINDING_ONLY; EXTERNAL_RECEIPTS_AND_INDEPENDENT_LINEAGE_REQUIRED"
             and _comment(w["candidate_review_comment_id"],origin) and _sha(w["candidate_review_receipt_sha256"])
             and isinstance(w["candidate_review_identity"],dict),"invalid unverified candidate review binding")
    r=w["current_request"]
    _require(isinstance(r,dict),"current G2 resolution interface required")
    protocol=r.get("protocol");response_protocol=r["review_response_schema"]["response_protocol"]
    current=protocol in (FIT,TRANSLATION) and response_protocol==RESPONSE
    historical=(origin=="FIXTURE" and ((
        protocol in ("gb1_objective_fit_review_v14","gb1_source_to_local_translation_review_v9")
        and response_protocol=="gb1_plan_review_response_v6") or (
        protocol in ("gb1_objective_fit_review_v15","gb1_source_to_local_translation_review_v12")
        and response_protocol==_V15_RESPONSE) or (
        protocol in ("gb1_objective_fit_review_v17","gb1_source_to_local_translation_review_v14")
        and response_protocol==_V17_RESPONSE) or (
        protocol in ("gb1_objective_fit_review_v19","gb1_source_to_local_translation_review_v16")
        and response_protocol==_V19_RESPONSE) or (
        protocol in ("gb1_objective_fit_review_v20","gb1_source_to_local_translation_review_v17")
        and response_protocol==_V20_RESPONSE) or (
        protocol in ("gb1_objective_fit_review_v21","gb1_source_to_local_translation_review_v18")
        and response_protocol==_V21_RESPONSE)))
    _require(current or historical,"current G2 resolution interface required")
    requires_review_receipt=current or response_protocol in (_V21_RESPONSE,_V20_RESPONSE,_V19_RESPONSE,_V17_RESPONSE)
    if protocol in (FIT,"gb1_objective_fit_review_v14","gb1_objective_fit_review_v15","gb1_objective_fit_review_v17","gb1_objective_fit_review_v19","gb1_objective_fit_review_v20","gb1_objective_fit_review_v21"):
        p=r["fit_admission_prerequisites"]
        missing=p["missing_declared_inputs"]
        complete=p["declared_inputs_complete"] is True
        _require(isinstance(missing,list) and all(isinstance(x,str) and x for x in missing)
                 and complete==(not missing),"invalid supplied declaration state")
        # Current G2 distinguishes complete declarations from eligibility for
        # final fit. A pilot whose target depends on post-proof reconstruction
        # is diagnostic only even if every declared input is present.
        operating=r["review_dossier"]["objective_plan_audit"].get("conditional_operating_plan",{}) if current else {}
        staged=(complete and operating.get("status")=="HYPOTHETICAL_PROOF_RELEASE_REQUIRED"
                and operating.get("modeled_outcome",{}).get("no_proof_release_meets_target") is False)
        purpose=("DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED" if staged else
                 "WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY" if complete else "DIAGNOSTIC_INCOMPLETE_FIT_DECLARATIONS")
        complete=complete and not staged
    else:
        missing,complete,purpose=None,False,"SOURCE_TO_LOCAL_TRANSLATION_REVIEW_ONLY"
    _require(_same([w[k] for k in _BINDINGS],[purpose,missing,complete]),"protected declaration binding mismatch")
    binding=res.get("receipt_byte_binding") if isinstance(res,dict) else None
    if isinstance(res,dict) and "receipt_byte_binding" in res:
        _require(current and isinstance(binding,dict),"current supplied byte diagnostic required")
        res={k:v for k,v in res.items() if k!="receipt_byte_binding"}
    _fields(res,("status","protected_request_fingerprint",*_BINDINGS,*_IDENTITIES,"review_comment_id",
                 "response_fingerprint","claimed_decision","claim_counts","checks","decisive_checks",
                 "external_receipt_requirements","cheapest_real_world_test_claim","next_action","authority",
                 "evidence_verified","independent_lineage_verified","execution_authorized")+
                 (("review_receipt_fingerprint",) if requires_review_receipt else ()))
    if requires_review_receipt:_require(_sha(res["review_receipt_fingerprint"]),"exact unverified review-receipt fingerprint required")
    _require(res["protected_request_fingerprint"]==w["fingerprint"] and
             all(_same(res[k],w[k]) for k in _BINDINGS) and all(_same(res[k],r[k]) for k in _IDENTITIES) and
             all(res[k] is False for k in ("evidence_verified","independent_lineage_verified","execution_authorized")) and
             res["authority"]=="CURRENT_IDENTITY_BOUND_UNVERIFIED_CLAIM_ROUTING_ONLY" and
             _comment(res["review_comment_id"],origin) and
             (origin=="FIXTURE" or res["review_comment_id"]!=w["candidate_review_comment_id"]) and
             _sha(res["response_fingerprint"]),"stale or invalid unverified resolution identity")
    catalog=r["review_response_schema"]["checks"]
    rows=res["checks"]
    _require(isinstance(rows,dict) and set(rows)==set(catalog),"resolution must retain every original check")
    counts=dict.fromkeys(_STATUS,0)
    nested={}
    for cid,row in rows.items():
        _fields(row,("check_id","descriptor","claimed_status",*_CLAIM_FIELDS,"verified"))
        status=row["claimed_status"]
        _require(row["check_id"]==cid and _same(row["descriptor"],catalog[cid]) and
                 row["verified"] is False and status in _STATUS,"changed or verified check claim")
        if response_protocol in _MODERN_RESPONSES and status=="SUPPORTED" and row["descriptor"]["item_kind"]=="local_term":
            _require(row["descriptor"].get("allow_supported") is True,"absent declared local term cannot be claimed supported")
        counts[status]+=1
        nested[cid]={"status":status,**{k:row[k] for k in _CLAIM_FIELDS}}
    _require(_same(counts,res["claim_counts"]),"declared check counts inconsistent")
    decisive=sorted((c for c in rows.values() if c["claimed_status"] in ("CONTRADICTED","UNRESOLVED")),
                    key=lambda c:(c["claimed_status"]!="CONTRADICTED",c["check_id"]))
    _require(_same(decisive,res["decisive_checks"]),"decisive check index inconsistent")
    status=("HOLD_CONTRADICTION_REVISE_OR_STOP" if counts["CONTRADICTED"] else
            "HOLD_MISSING_DECLARED_PLAN_INPUTS" if missing else
            "HOLD_DECISIVE_EVIDENCE_REQUIRED" if counts["UNRESOLVED"] else
            "HOLD_STAGED_PROOF_AND_RECONSTRUCTION" if purpose=="DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED" else
            "HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF")
    decision=res["claimed_decision"]
    _require(res["status"]==status and decision in ("PASS","NEEDS_EVIDENCE","REJECT") and
             (decision=="PASS")== (not decisive) and (decision!="REJECT" or counts["CONTRADICTED"]>0),
             "claimed decision or hold inconsistent")
    # Reconstruct only the canonical response fingerprint. Never dispatch
    # the reconstructed claim or reimplement G2 economic validity checks.
    reconstructed={"protocol":response_protocol,"request_fingerprint":r["fingerprint"],
                   **{k:r[k] for k in _IDENTITIES},"decision":decision,"checks":nested,
                   "cheapest_real_world_test":res["cheapest_real_world_test_claim"]}
    _require(_gb1_digest({"protocol":_ENVELOPE,"protected_request_fingerprint":w["fingerprint"],
                         "plan_review_response":reconstructed})==res["response_fingerprint"],
             "review response fingerprint does not reproduce")
    grouped=_group_claims(rows,response_protocol)
    _require(_same(_normalized_index(list(grouped.values())),_normalized_index(res["external_receipt_requirements"])),
             "receipt roles, allocation claims or declared physical spans not preserved")
    if binding is not None:_validate_supplied_byte_binding(res,binding)
    return r


def prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,*,origin,as_of,focus,check_ids,waves):
    """Return all holds and only eligible explicitly selected research tasks.

    Matching digests and metadata do not establish the supplied artifacts came
    from protected GB1. Original evidence, identity, lineage and economic scope
    remain independent review work. No transport is exposed by this callable.
    """
    return _prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,
        origin=origin,as_of=as_of,focus=focus,check_ids=check_ids,waves=waves)[0]


def _prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,*,origin,as_of,focus,check_ids,waves):
    """Private exact resolution evaluation plus invocation-local selected-check history."""
    _require(origin in ("GB1_SUPPLIED","FIXTURE"),"explicit supplied GB1 resolution or labeled fixture required")
    w,res=_exact_json(protected_raw,protected_sha256),_exact_json(resolution_raw,resolution_sha256)
    try:
        r=_validate(w,res,origin)
        raw=_canonical(r);digest=hashlib.sha256(raw).hexdigest()
        base=prepare(raw,digest,origin=origin,as_of=as_of,focus=focus)
        selected=_ids(check_ids)
        _require(len(selected)==len(set(selected)) and set(selected)<=set(res["checks"]),
                 "explicit unique current resolution check IDs required")
        # Only unresolved checks without existing external receipt claims or
        # contrary evidence may feed the existing scoped public-context tool.
        # It retains private receipt/independent/startup/dimension gates.
        rows=res["checks"];eligible=[];routes={}
        for cid in selected:
            row=rows[cid]
            if row["claimed_status"]=="CONTRADICTED" or row["counterevidence"]:
                routes[cid]="CONTRADICTION_INDEPENDENT_REVIEW_REQUIRED"
            elif row["claimed_status"] in ("SUPPORTED","NOT_APPLICABLE"):
                routes[cid]="CLAIMED_STATUS_PENDING_EXTERNAL_PROOF"
            elif any(ref["kind"]=="external_receipt" for role in _ROLES for ref in row[role]):
                routes[cid]="ACTUAL_RECEIPT_OR_SCOPE_REVIEW_REQUIRED"
            else:
                eligible.append(cid)
        prepared,handoff=_prepare_checks(raw,digest,base["workbench_request"],waves,eligible)
        checks={}
        selected_public=[]
        for cid,row in rows.items():
            selected_row=prepared["checks"][cid]
            route=routes.get(cid,selected_row["route"])
            if cid in eligible and selected_row["task_id"] is not None:
                selected_public.append(cid)
            checks[cid]={"original_claim":row,"route":route,"task_id":selected_row["task_id"],"resolved":False}
        result={"protocol":"goal5_gb1_protected_resolution_context_v1","status":res["status"],
                "protected_request_sha256":protected_sha256,"resolution_sha256":resolution_sha256,
                "original_protected_request":w,"original_resolution":res,"checks":checks,
                "selected_check_ids":selected,"selected_public_context_check_ids":selected_public,"prepared_selected_checks":prepared,
                "plan_approved":False,"source_context_authenticated":False,
                "independent_review_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
                **({"receipt_byte_binding_status":"SUPPLIED_DIAGNOSTIC_ONLY_NOT_AUTHENTICATED"} if "receipt_byte_binding" in res else {})}
        return result,handoff
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("malformed protected review resolution input") from exc



def start_resolution_checks(protected_raw,protected_sha256,resolution_raw,resolution_sha256,*,origin,as_of,focus,
                            check_ids,waves,directives,options,search_reader=None,source_reader=None,
                            search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                            source_capture_origin="CALLER_SUPPLIED_READER",search_result=None,capture_search_only=False):
    """One exact selected-check round, scoped by the supplied current resolution.

    No second preparation, no caller task ID translation, no implicit public
    anchor. Only explicitly supplied public leads/anchors for still-pending
    public context may reach the existing bounded research transport. All
    protected receipt, conflict and claimed-verdict holds remain unchanged.
    """
    _require(isinstance(options,dict) and options.get("association_key","GB1_CHECK_ID")=="GB1_CHECK_ID",
             "resolution-scoped research requires explicit check-keyed associations")
    # The shared transport already requires an explicit search reader and
    # an explicit fresh-source reader. A cached body needs neither.
    context,handoff=_prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,
                               origin=origin,as_of=as_of,focus=focus,check_ids=check_ids,waves=waves)
    current=context["prepared_selected_checks"]
    result=_start_prepared_gb1_checks(current,waves,directives=directives,
        options={**options,"association_key":"GB1_CHECK_ID"},search_reader=search_reader,source_reader=source_reader,
        search_capture_origin=search_capture_origin,source_capture_origin=source_capture_origin,_handoff=handoff,
        search_result=search_result,capture_search_only=capture_search_only)
    if capture_search_only:return result
    body={**context,"protocol":"goal5_gb1_resolution_scoped_round_v1","round":result["round"],
          "unanchored_public_checks":result["unanchored_public_checks"]}
    return dict(body,resolution_round_fingerprint=_gb1_digest(body))



def complete_resolution_checks(protected_raw,protected_sha256,resolution_raw,resolution_sha256,resolution_round,notes,*,
                               expected_resolution_round_fingerprint,recheck_by,separate_deadlines=False):
    """Replay exact selection and append reviewed context waves with lineage.

    The generic archive record is unchanged. The returned sidecar binds the
    new wave fingerprint to this supplied protected request/resolution and
    exact scoped round. It is not an authenticated independent review.
    """
    from execution_intelligence import _fingerprint
    from execution_workbench_round import complete
    try:
        _require(isinstance(resolution_round,dict),"expected exact resolution-scoped round")
        outer=resolution_round
        _require(outer.get("protocol")=="goal5_gb1_resolution_scoped_round_v1" and
                 outer.get("resolution_round_fingerprint")==expected_resolution_round_fingerprint and
                 outer["resolution_round_fingerprint"]==_gb1_digest({k:v for k,v in outer.items() if k!="resolution_round_fingerprint"}),
                 "changed or unpinned resolution-scoped round")
        rnd=outer["round"]
        req=outer["prepared_selected_checks"]["request"]
        context=prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,
                                   origin=req["origin"],as_of=req["as_of"],focus=req["focus"],
                                   check_ids=outer["selected_check_ids"],waves=rnd["prior_waves"])
        recorded={k:v for k,v in outer.items() if k not in ("resolution_round_fingerprint","round","unanchored_public_checks")}
        recorded["protocol"]=context["protocol"]
        _require(_same(recorded,context),"resolution and selected check context does not reproduce")
        _require(_same(rnd["active_request"],context["prepared_selected_checks"]["request"]),
                 "research round belongs to different prepared scope")
        pending={t["task_id"] for t in context["prepared_selected_checks"]["workbench"]["next_tasks"]}
        allowed={c["task_id"]:cid for cid,c in context["checks"].items()
                 if c["route"] in ("RETRIEVE_EXACT_PUBLIC_CONTEXT","UNRESOLVED_CONTEXT_REVIEW_OR_RETRIEVAL")
                 and c["task_id"] in pending}
        _require(all(d["task_id"] in allowed and d["alternative"] is None for d in rnd["directives"]),
                 "round contains outside-resolution collection scope")
        _require(all(a["task_id"] in allowed and a["alternative"] is None
                     for q in (rnd["query_plan"] or {}).get("queries",[]) for a in q["associations"]),
                 "round contains outside-resolution query scope")
        completed=complete(rnd,notes,recheck_by=recheck_by,separate_deadlines=separate_deadlines)
        added=completed["waves"][len(rnd["prior_waves"]):]
        wave_ids=[_fingerprint(w) for w in added]
        by_id={e["wave_fingerprint"]:e for e in completed["history"]}
        _require(wave_ids and len(set(wave_ids))==len(wave_ids) and all(k in by_id for k in wave_ids),
                 "completed context waves missing from validated history")
        queue={}
        for cid in context["selected_check_ids"]:
            check=context["checks"][cid]
            queue[cid]={"original_claimed_status":check["original_claim"]["claimed_status"],
                        "original_decisive_next_check":check["original_claim"]["decisive_next_check"],
                        "route":check["route"],"new_reviewed_context":[],"new_unreviewed_context":[],
                        "new_missing_reads":[],"independent_review_authenticated":False,"resolved":False}
        for key in wave_ids:
            for field,name in (("reviewed","new_reviewed_context"),("unreviewed","new_unreviewed_context"),
                               ("missing_reads","new_missing_reads")):
                for item in by_id[key]["review"][field]:
                    _require(item["task_id"] in allowed,"review notes lost selected resolution association")
                    queue[allowed[item["task_id"]]][name].append(item)
        body={"protocol":"goal5_gb1_resolution_completion_v2" if separate_deadlines else "goal5_gb1_resolution_completion_v1",
              "protected_request_sha256":protected_sha256,"resolution_sha256":resolution_sha256,
              "protected_request_fingerprint":context["original_protected_request"]["fingerprint"],
              "response_fingerprint":context["original_resolution"]["response_fingerprint"],
              "original_hold_status":context["status"],"original_resolution":context["original_resolution"],
              "selected_check_ids":context["selected_check_ids"],"checks":context["checks"],
              "resolution_round_fingerprint":expected_resolution_round_fingerprint,
              "round_fingerprint":rnd["round_fingerprint"],
              "collection_fingerprint":rnd["collection"]["collection_fingerprint"],
              "context_note_check_ids":sorted(cid for cid,q in queue.items() if q["new_reviewed_context"]),
              "check_review_queue":queue,
              "completed_context":completed,"source_context_authenticated":False,"independent_review_authenticated":False,
              "plan_approved":False,"execution_authorized":False,"authority":NOT_AUTHORIZED}
        if separate_deadlines:body["wave_fingerprints"]=wave_ids
        else:body["wave_fingerprint"]=wave_ids[0]
        return dict(body,completion_fingerprint=_gb1_digest(body))
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("malformed exact resolution completion") from exc


def index_resolution_completions(protected_raw,protected_sha256,resolution_raw,resolution_sha256,*,
                                 origin,as_of,focus,archive,expected_archive_fingerprint,sidecars):
    """Index caller-retained completion links against ONE validated archive replay.

    The existing archive owns full waves and positions. Completion links are
    untrusted metadata: pin their supplied bytes/identity, check original
    protected wrapper/resolution, exact wave and per-check note associations.
    Do not replay each prior prefix, fetch a receipt, promote a previous claim,
    or represent the declared round fingerprints as authenticated records.
    """
    from execution_intelligence import _fingerprint
    from execution_workbench import build
    from execution_workbench_gb1 import _scope,_context_route
    from execution_workbench_archive import _decode,MAX_RETAINED_WAVES
    from execution_workbench_retention import _validate_history,_project_history
    try:
        _require(isinstance(archive,dict) and archive.get("archive_fingerprint")==expected_archive_fingerprint,
                 "exact pinned wave archive required")
        waves,originals=_decode(archive)
        by_round={r["round_fingerprint"]:r for r in originals or []}
        _require(isinstance(sidecars,list) and len(sidecars)<=MAX_RETAINED_WAVES,
                 "bounded completion link catalog required")
        # The current claim and local/receipt requirements are validated once;
        # old claims can only be historical context, never update these rows.
        current=prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,
                                   origin=origin,as_of=as_of,focus=focus,check_ids=[],waves=[])
        validated=_validate_history(waves)
        checked={key:(w,routed) for w,key,routed,*_ in validated[1]}
        history=(_project_history(current["prepared_selected_checks"]["request"],validated)["history"]
                 if waves else [])
        history_by_id={h["wave_fingerprint"]:h for h in history}
        links={};has_grouped=False;checked_originals=set()
        for supplied in sidecars:
            _fields(supplied,("protected_request_json","resolution_json","completion","expected_completion_fingerprint"))
            c=supplied["completion"]
            grouped=isinstance(c,dict) and c.get("protocol")=="goal5_gb1_resolution_completion_v2"
            _fields(c,("protocol","protected_request_sha256","resolution_sha256","protected_request_fingerprint",
                       "response_fingerprint","original_hold_status","original_resolution","selected_check_ids","checks",
                       "resolution_round_fingerprint","round_fingerprint","collection_fingerprint",
                       "context_note_check_ids","check_review_queue","completed_context","source_context_authenticated",
                       "independent_review_authenticated","plan_approved","execution_authorized","authority","completion_fingerprint")+
                       (("wave_fingerprints",) if grouped else ("wave_fingerprint",)))
            _require(c["protocol"] in ("goal5_gb1_resolution_completion_v1","goal5_gb1_resolution_completion_v2") and c["authority"]==NOT_AUTHORIZED and
                     all(c[k] is False for k in ("source_context_authenticated","independent_review_authenticated","plan_approved","execution_authorized")) and
                     c["completion_fingerprint"]==supplied["expected_completion_fingerprint"] and
                     c["completion_fingerprint"]==_gb1_digest({k:v for k,v in c.items() if k!="completion_fingerprint"}) and
                     all(_sha(c[k]) for k in ("resolution_round_fingerprint","round_fingerprint","collection_fingerprint")),
                     "invalid or unpinned claimed completion link")
            keys=c["wave_fingerprints"] if grouped else [c["wave_fingerprint"]]
            _require(isinstance(keys,list) and 1<=len(keys)<=MAX_RETAINED_WAVES and
                     all(_sha(k) and k in checked and k not in links for k in keys) and len(set(keys))==len(keys),
                     "orphan or ambiguous wave completion link")
            wave=checked[keys[0]][0]
            # Exact contiguous suffix of pinned completion prefix, and never
            # reclassify a later group using the earlier groups of this round.
            prefix=c["completed_context"]["waves"]
            _require(isinstance(prefix,list) and len(keys)<=len(prefix)<=len(waves) and
                     _same(prefix,waves[:len(prefix)]) and [_fingerprint(w) for w in prefix[-len(keys):]]==keys and
                     c["round_fingerprint"]==c["completed_context"]["round_fingerprint"] and
                     c["completed_context"]["execution_authorized"] is False,
                     "completion wave or archive prefix lost its identity")
            prior_count=len(prefix)-len(keys)
            if grouped:
                from execution_workbench_round_deadlines import _partition_round_waves,_partition_receipt
                original=by_round.get(c["round_fingerprint"])
                _require(original is not None and _same(original["prior_waves"],prefix[:prior_count]) and
                         c["collection_fingerprint"]==original["collection"]["collection_fingerprint"],
                         "grouped resolution completion requires exact archived original collection and prefix")
                if c["round_fingerprint"] not in checked_originals:
                    # The archive decoder checks digests, not canonical lead
                    # preparation. Reuse the existing original-round validator.
                    from execution_workbench_continuation import _prior_leads
                    _prior_leads(original)
                    checked_originals.add(c["round_fingerprint"])
                part=c["completed_context"]["deadline_partition"]
                derived,mapping=_partition_round_waves(original,part["original_notes"],part["requested_recheck_by"])
                _require(_same(derived,prefix[prior_count:]) and
                         _same(part,_partition_receipt(original,part["original_notes"],part["requested_recheck_by"],derived,mapping)),
                         "grouped resolution completion lost exact original partition")
                has_grouped=True
            else:
                _require(c["collection_fingerprint"]==wave["expected_fingerprint"],
                         "completion collection lost exact wave identity")
            for key in keys:
                entries=[h for h in c["completed_context"]["history"] if h["wave_fingerprint"]==key]
                _require(len(entries)==1 and _same(entries[0]["review"],checked[key][1]),
                         "completion review differs from archived exact wave")
            previous_origin=wave["request"]["origin"]
            selected=_ids(c["selected_check_ids"])
            # Rebuild the exact selected task catalog once. The preparer already
            # checks supplied byte identities and validates both shapes;
            # consume its validated originals rather than parsing/validating twice.
            # No prior review replay, no caller-supplied validation cache.
            previous=prepare_resolution(supplied["protected_request_json"].encode("utf-8"),c["protected_request_sha256"],
                                        supplied["resolution_json"].encode("utf-8"),c["resolution_sha256"],
                                        origin=previous_origin,as_of=wave["request"]["as_of"],focus=wave["request"]["focus"],
                                        check_ids=selected,waves=[])
            w,res=previous["original_protected_request"],previous["original_resolution"]
            r=previous["prepared_selected_checks"]["original_gb1_request"]
            _require(_same(c["original_resolution"],res) and c["protected_request_fingerprint"]==w["fingerprint"] and
                     c["response_fingerprint"]==res["response_fingerprint"] and c["original_hold_status"]==res["status"] and
                     _same(wave["request"]["scope"],_scope(r)),"completion linked to different request or resolution")
            _require(len(set(selected))==len(selected) and set(selected)<=set(res["checks"]) and
                     set(c["checks"])==set(res["checks"]) and set(c["check_review_queue"])==set(selected),
                     "completion must retain exact selection and all original claims")
            _require(_same(wave["request"].get("supplemental",[]),previous["prepared_selected_checks"]["request"].get("supplemental",[])),
                     "archived task definitions do not match exact selected request")
            current_work=build(wave["request"])
            tasks={t.get("key"):t["task_id"] for t in current_work["tasks"]}
            # Reproduce the historical route from the exact preceding archive
            # positions, NOT all later waves or a caller-selected route label.
            # Reuse the already reviewed records; only project their scoped
            # context at the original request's time and task catalog.
            prior_order=archive["order"][:prior_count]
            prior_ids=set(prior_order)
            historical_tasks={};active_review_ids=set()
            expected_request=previous["prepared_selected_checks"]["request"]
            if prior_order:
                prior_checked=[entry for entry in validated[1] if entry[1] in prior_ids]
                _require(all(lineage["original_wave_fingerprint"] in prior_ids
                             for entry in prior_checked for lineage in entry[0]["collection"].get("reused_pages",[])),
                         "historical prefix missing original retained body")
                projected=_project_history(previous["prepared_selected_checks"]["request"],
                    (validated[0][:len(prior_order)],prior_checked,len(prior_order)-len(prior_checked)))
                expected_request=projected["next_request"]
                historical_tasks={t["task_id"]:t for t in projected["workbench"]["tasks"]}
                active_review_ids={n["task_id"] for h in projected["history"] if h["status"]=="ACTIVE"
                                   for n in h["review"]["reviewed"]}
            allowed={};queue={}
            for cid,claim in res["checks"].items():
                row=c["checks"][cid];_fields(row,("original_claim","route","task_id","resolved"))
                expected=previous["checks"][cid]
                tid=expected["task_id"]
                historical_route=_context_route(expected["route"],historical_tasks.get(tid),tid in active_review_ids)
                _require(row["resolved"] is False and _same(row["original_claim"],claim) and
                         row["task_id"]==tid and row["route"]==historical_route,
                         "changed completion claim, exact task or scope route")
                if row["task_id"] is not None:
                    spec="g5gb1_"+_fingerprint({"request":r["fingerprint"],"check":cid,"descriptor":claim["descriptor"]})[:32]
                    _require(cid in selected and tasks.get(spec)==row["task_id"] and row["task_id"] not in allowed and
                             claim["claimed_status"]=="UNRESOLVED" and not claim["counterevidence"] and
                             not any(ref["kind"]=="external_receipt" for role in _ROLES for ref in claim[role]),
                             "incorrect or outside-resolution task link")
                    allowed[row["task_id"]]=cid
                if cid in selected:
                    queue[cid]={"original_claimed_status":claim["claimed_status"],
                                "original_decisive_next_check":claim["decisive_next_check"],"route":row["route"],
                                "new_reviewed_context":[],"new_unreviewed_context":[],"new_missing_reads":[],
                                "independent_review_authenticated":False,"resolved":False}
            if grouped:
                _require(_same(original["active_request"],expected_request),
                         "grouped archived original active request differs from exact preceding scoped projection")
                pending={t["task_id"] for t in current_work["next_tasks"]}
                public={tid for tid,cid in allowed.items() if tid in pending and c["checks"][cid]["route"] in
                        ("RETRIEVE_EXACT_PUBLIC_CONTEXT","UNRESOLVED_CONTEXT_REVIEW_OR_RETRIEVAL")}
                _require(all(d["task_id"] in public and d["alternative"] is None for d in original["directives"]) and
                         all(a["task_id"] in public and a["alternative"] is None
                             for q in (original["query_plan"] or {}).get("queries",[]) for a in q["associations"]),
                         "grouped original contains outside-resolution pending public query/read scope")
            group_queues={};empty_queue=deepcopy(queue)
            for key in keys:
                part_queue=deepcopy(empty_queue)
                for field,target in (("reviewed","new_reviewed_context"),("unreviewed","new_unreviewed_context"),("missing_reads","new_missing_reads")):
                    for item in checked[key][1][field]:
                        _require(item["task_id"] in allowed,"archived notes have no exact selected check")
                        cid=allowed[item["task_id"]]
                        queue[cid][target].append(item)
                        part_queue[cid][target].append(item)
                group_queues[key]=part_queue
            note_ids=sorted(cid for cid,q in queue.items() if q["new_reviewed_context"])
            _require(_same(queue,c["check_review_queue"]) and _same(note_ids,c["context_note_check_ids"]),
                     "completion note associations diverge from original archived waves")
            current_request_match=c["protected_request_sha256"]==protected_sha256
            status=("CURRENT_RESOLUTION_CONTEXT_ONLY" if current_request_match and c["resolution_sha256"]==resolution_sha256 else
                    "PRIOR_RESOLUTION_CONTEXT_ONLY" if current_request_match else "OTHER_PROTECTED_REQUEST_CONTEXT_ONLY")
            for position,key in enumerate(keys):
                part_queue=group_queues[key]
                links[key]={"lineage_status":status,"completion_fingerprint":c["completion_fingerprint"],
                            "protected_request_sha256":c["protected_request_sha256"],"resolution_sha256":c["resolution_sha256"],
                            "protected_request_fingerprint":c["protected_request_fingerprint"],"response_fingerprint":c["response_fingerprint"],
                            "original_hold_status":c["original_hold_status"],
                            "context_note_check_ids":sorted(cid for cid,q in part_queue.items() if q["new_reviewed_context"]),
                            "selected_check_ids":selected,"check_review_queue":part_queue}
                if grouped:links[key].update(completion_group_position=position,completion_group_count=len(keys),
                                             completion_group_start_position=prior_count,original_round_fingerprint=c["round_fingerprint"])
        rows=[];missing=[];first_positions={}
        for i,key in enumerate(archive["order"]):
            link=links.get(key);first=first_positions.setdefault(key,i)
            if link is None and key not in missing:missing.append(key)
            # Preserve duplicate positions without counting or materializing
            # their same reviewed notes as a second completion or observation.
            display=(link if first==i else {k:link[k] for k in ("lineage_status","completion_fingerprint")}) if link else {"lineage_status":"NO_COMPLETION_SIDECAR_SUPPLIED"}
            rows.append({"position":i,"wave_fingerprint":key,"duplicate_of_position":None if first==i else first,
                         "retained_context_status":history_by_id[key]["status"],**display})
        return {"protocol":"goal5_gb1_resolution_completion_index_v2" if has_grouped else "goal5_gb1_resolution_completion_index_v1","archive_fingerprint":expected_archive_fingerprint,
                "protected_request_sha256":protected_sha256,"current_resolution_sha256":resolution_sha256,
                "current_hold_status":current["status"],"current_claims":current["original_resolution"]["checks"],
                "waves":rows,"unique_waves_validated":len(checked),"duplicate_wave_positions":validated[2],
                "missing_lineage_wave_fingerprints":missing,"source_context_authenticated":False,
                "independent_review_authenticated":False,"plan_approved":False,"execution_authorized":False,
                "authority":NOT_AUTHORIZED}
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("malformed claimed resolution completion index input") from exc
