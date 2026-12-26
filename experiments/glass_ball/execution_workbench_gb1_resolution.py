"""Read-only exact GB1 review-claim routing, not protected review admission.

G2 owns receipt authentication, response validation and commercial decisions.
The two supplied artifacts and their digests only bind caller-provided bytes.
Never recover or trust a protected receipt, send a response or execute here.
"""
import hashlib
import json
import re

from execution_intelligence import _exact_json, _ids, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_gb1 import FIT, TRANSLATION, RESPONSE, SHA, _gb1_digest, prepare, prepare_checks, _start_prepared_gb1_checks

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
            if response_protocol==RESPONSE and row["descriptor"]["item_kind"]=="source_startup":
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
    historical=(origin=="FIXTURE" and protocol in ("gb1_objective_fit_review_v14","gb1_source_to_local_translation_review_v9")
                and response_protocol=="gb1_plan_review_response_v6")
    _require(current or historical,"current G2 resolution interface required")
    if protocol in (FIT,"gb1_objective_fit_review_v14"):
        p=r["fit_admission_prerequisites"]
        missing=p["missing_declared_inputs"]
        complete=p["declared_inputs_complete"] is True
        _require(isinstance(missing,list) and all(isinstance(x,str) and x for x in missing)
                 and complete==(not missing),"invalid supplied declaration state")
        purpose="WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY" if complete else "DIAGNOSTIC_INCOMPLETE_FIT_DECLARATIONS"
    else:
        missing,complete,purpose=None,False,"SOURCE_TO_LOCAL_TRANSLATION_REVIEW_ONLY"
    _require(_same([w[k] for k in _BINDINGS],[purpose,missing,complete]),"protected declaration binding mismatch")
    _fields(res,("status","protected_request_fingerprint",*_BINDINGS,*_IDENTITIES,"review_comment_id",
                 "response_fingerprint","claimed_decision","claim_counts","checks","decisive_checks",
                 "external_receipt_requirements","cheapest_real_world_test_claim","next_action","authority",
                 "evidence_verified","independent_lineage_verified","execution_authorized"))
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
        if current and status=="SUPPORTED" and row["descriptor"]["item_kind"]=="local_term":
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
    return r


def prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,*,origin,as_of,focus,check_ids,waves):
    """Return all holds and only eligible explicitly selected research tasks.

    Matching digests and metadata do not establish the supplied artifacts came
    from protected GB1. Original evidence, identity, lineage and economic scope
    remain independent review work. No transport is exposed by this callable.
    """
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
        prepared=prepare_checks(raw,digest,base["workbench_request"],waves,eligible)
        checks={}
        selected_public=[]
        for cid,row in rows.items():
            selected_row=prepared["checks"][cid]
            route=routes.get(cid,selected_row["route"])
            if cid in eligible and selected_row["task_id"] is not None:
                selected_public.append(cid)
            checks[cid]={"original_claim":row,"route":route,"task_id":selected_row["task_id"],"resolved":False}
        return {"protocol":"goal5_gb1_protected_resolution_context_v1","status":res["status"],
                "protected_request_sha256":protected_sha256,"resolution_sha256":resolution_sha256,
                "original_protected_request":w,"original_resolution":res,"checks":checks,
                "selected_check_ids":selected,"selected_public_context_check_ids":selected_public,"prepared_selected_checks":prepared,
                "plan_approved":False,"source_context_authenticated":False,
                "independent_review_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED}
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("malformed protected review resolution input") from exc



def start_resolution_checks(protected_raw,protected_sha256,resolution_raw,resolution_sha256,*,origin,as_of,focus,
                            check_ids,waves,directives,options,search_reader=None,source_reader=None,
                            search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                            source_capture_origin="CALLER_SUPPLIED_READER"):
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
    context=prepare_resolution(protected_raw,protected_sha256,resolution_raw,resolution_sha256,
                               origin=origin,as_of=as_of,focus=focus,check_ids=check_ids,waves=waves)
    current=context["prepared_selected_checks"]
    result=_start_prepared_gb1_checks(current,waves,directives=directives,
        options={**options,"association_key":"GB1_CHECK_ID"},search_reader=search_reader,source_reader=source_reader,
        search_capture_origin=search_capture_origin,source_capture_origin=source_capture_origin)
    body={**context,"protocol":"goal5_gb1_resolution_scoped_round_v1","round":result["round"],
          "unanchored_public_checks":result["unanchored_public_checks"]}
    return dict(body,resolution_round_fingerprint=_gb1_digest(body))



def complete_resolution_checks(protected_raw,protected_sha256,resolution_raw,resolution_sha256,resolution_round,notes,*,
                               expected_resolution_round_fingerprint,recheck_by):
    """Replay exact selection and append one reviewed context wave with lineage.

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
        completed=complete(rnd,notes,recheck_by=recheck_by)
        last=completed["waves"][-1]
        wave_identity=_fingerprint(last)
        exact_entries=[entry for entry in completed["history"] if entry["wave_fingerprint"]==wave_identity]
        _require(len(exact_entries)==1,"completed context wave missing from validated history")
        routed=exact_entries[0]["review"]
        queue={}
        for cid in context["selected_check_ids"]:
            check=context["checks"][cid]
            queue[cid]={"original_claimed_status":check["original_claim"]["claimed_status"],
                        "original_decisive_next_check":check["original_claim"]["decisive_next_check"],
                        "route":check["route"],"new_reviewed_context":[],"new_unreviewed_context":[],
                        "new_missing_reads":[],"independent_review_authenticated":False,"resolved":False}
        for field,name in (("reviewed","new_reviewed_context"),("unreviewed","new_unreviewed_context"),
                           ("missing_reads","new_missing_reads")):
            for item in routed[field]:
                _require(item["task_id"] in allowed,"review notes lost selected resolution association")
                queue[allowed[item["task_id"]]][name].append(item)
        body={"protocol":"goal5_gb1_resolution_completion_v1",
              "protected_request_sha256":protected_sha256,"resolution_sha256":resolution_sha256,
              "protected_request_fingerprint":context["original_protected_request"]["fingerprint"],
              "response_fingerprint":context["original_resolution"]["response_fingerprint"],
              "original_hold_status":context["status"],"original_resolution":context["original_resolution"],
              "selected_check_ids":context["selected_check_ids"],"checks":context["checks"],
              "resolution_round_fingerprint":expected_resolution_round_fingerprint,
              "round_fingerprint":rnd["round_fingerprint"],"wave_fingerprint":wave_identity,
              "collection_fingerprint":last["expected_fingerprint"],
              "context_note_check_ids":sorted(cid for cid,q in queue.items() if q["new_reviewed_context"]),
              "check_review_queue":queue,
              "completed_context":completed,"source_context_authenticated":False,"independent_review_authenticated":False,
              "plan_approved":False,"execution_authorized":False,"authority":NOT_AUTHORIZED}
        return dict(body,completion_fingerprint=_gb1_digest(body))
    except (KeyError,TypeError,AttributeError,OverflowError) as exc:
        raise ValueError("malformed exact resolution completion") from exc
