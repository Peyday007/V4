"""Read-only G2 whole-objective research preparation, never a review authority.

Caller supplies exact original structured inputs and coordinator result bytes.
The G2 owner still owns recomputation, receipt authentication, independent
challenge, qualification, economics and selection. No source/receipt IO.
"""
import hashlib

from execution_intelligence import _exact_json, _fingerprint, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_gb1 import _gb1_digest
from execution_workbench_gb1_resolution import _canonical, _require, _same, _sha, prepare_resolution

PROTOCOL="gb1_whole_objective_challenge_manifest_v1"
READY="INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY"
HOLDS=("HOLD_NO_AUTHENTICATED_QUALIFIED_CANDIDATE",
       "HOLD_INVALID_CURRENT_REVIEW_OR_RECOVERY_SET","HOLD_NO_CHALLENGE_READY_ALTERNATIVE")
NO_ACTION="RETAIN_NO_NEW_COMMITMENT_AS_COMPARATOR"
MAX_BYTES=64*1024*1024
MAX_ALTERNATIVES=128


def _snapshot(inputs_raw,inputs_sha256,result_raw,result_sha256,manifest_fingerprint,origin):
    _require(origin in ("GB1_SUPPLIED","FIXTURE") and _sha(manifest_fingerprint)
             and isinstance(inputs_raw,bytes) and isinstance(result_raw,bytes)
             and 0<len(inputs_raw)<=MAX_BYTES and 0<len(result_raw)<=MAX_BYTES,
             "bounded explicitly supplied GB1 whole-objective inputs and expected manifest fingerprint required")
    inputs=_exact_json(inputs_raw,inputs_sha256);result=_exact_json(result_raw,result_sha256)
    _fields(inputs,("objective","proposals"))
    goal,proposals=inputs["objective"],inputs["proposals"]
    _require(isinstance(goal,dict) and isinstance(proposals,list)
             and len(proposals)<=MAX_ALTERNATIVES,"bounded original objective and ordered proposals required")
    try:
        integration=result["gb2_integration"];manifest=integration["whole_plan_challenge_manifest"]
        sibling=dict(result,gb2_integration={k:v for k,v in integration.items() if k!="whole_plan_challenge_manifest"})
        _require(manifest["protocol"]==PROTOCOL and manifest["fingerprint"]==manifest_fingerprint
                 and _gb1_digest({k:v for k,v in manifest.items() if k!="fingerprint"})==manifest_fingerprint
                 and manifest["status"] in (*HOLDS,READY)
                 and manifest["authority"]=="EXACT_CURRENT_WHOLE_OBJECTIVE_INPUT_MANIFEST_ONLY; NO INDEPENDENT DECISION OR APPROVAL"
                 and manifest["selected_alternative"] is None and integration["selected_plan"] is None
                 and result["execution_authorized"] is False
                 and all(manifest[k] is False for k in ("whole_plan_review_verified","independent_lineage_verified",
                                                       "evidence_verified","execution_authorized"))
                 and manifest["no_action_alternative"]==NO_ACTION,
                 "exact unapproved whole-objective manifest required")
        # Digest linkage only. Never regenerate the owner's readiness decision
        # or accept self-supplied hashes as protected provenance.
        bindings=dict(current_result_sha256=sibling,objective_sha256=goal,all_proposals_sha256=proposals,
            objective_contract_sha256=result.get("objective_contract"),
            candidate_packet_set_sha256=integration["review_packets"],
            candidate_review_set_sha256=integration["candidate_review_receipts"],
            plan_review_set_sha256=integration["plan_review_receipts"],
            recovery_set_sha256=integration.get("receipt_recovery_set",{}),
            conditional_comparison_sha256=result.get("conditional_approach_comparison"))
        _require(all(manifest[k]==_gb1_digest(v) for k,v in bindings.items())
                 and _sha(manifest["ledger_sha256"]) and manifest["ledger_sha256"]==integration["ledger_sha256"]
                 and type(manifest["authenticated_qualified_count"]) is int
                 and manifest["authenticated_qualified_count"]>=0
                 and _same(manifest["authenticated_qualified_count"],integration["authenticated_qualified_count"]),
                 "stale objective, proposal, ledger, or result binding")
        requirement=manifest["independent_task_requirement"]
        _fields(requirement,("input","challenge","response"))
        _require(all(isinstance(v,str) and v.strip() for v in requirement.values()),"missing exact challenge instruction")
        rows=manifest["alternatives"]
        _require(isinstance(rows,list) and len(rows)==len(proposals)
                 and type(manifest["submitted_alternative_count"]) is int
                 and manifest["submitted_alternative_count"]==len(proposals)
                 and type(manifest["distinct_proposal_count"]) is int
                 and manifest["distinct_proposal_count"]==len({_gb1_digest(v) for v in proposals}),
                 "ordered alternatives must be completely retained")
        audited={}
        for a in result["proposals"]:
            i=a["index"]
            _require(type(i) is int and 0<=i<len(proposals) and i not in audited,"invalid audit index")
            audited[i]=a
        ready=manifest["challenge_ready_alternative_indices"]
        _require(isinstance(ready,list) and all(type(i) is int and 0<=i<len(rows) for i in ready)
                 and len(ready)==len(set(ready)) and (not ready if manifest["status"]!=READY
                    else bool(ready) and manifest["authenticated_qualified_count"]>0),
                 "inconsistent supplied readiness index")
        tasks=[];pool={};routes={}
        for index,(proposal,row) in enumerate(zip(proposals,rows)):
            audit=audited.get(index,{})
            link=audit.get("gb2_binding",{});w=link.get("protected_plan_review_request",{})
            res=link.get("plan_review_resolution",{});stage=link.get("whole_plan_review_preparation",{})
            addresses=[{k:r[k] for k in ("id","sha256","check_roles")} for r in res.get("external_receipt_requirements",[])]
            # Bind every supplied row to its actual sibling audit and addresses;
            # disposition is only the owner's reported diagnostic.
            expected=dict(index=index,proposal_sha256=_gb1_digest(proposal),
                audit_sha256=_gb1_digest(audit) if audit else None,audit_verdict=audit.get("verdict","NOT_AUDITED"),
                conditional_operating_status=audit.get("conditional_operating_plan",{}).get("status"),
                binding_status=link.get("status"),candidate_packet_fingerprint=link.get("packet_fingerprint"),
                protected_request_fingerprint=w.get("fingerprint"),review_receipt_fingerprint=res.get("review_receipt_fingerprint"),
                response_fingerprint=res.get("response_fingerprint"),review_resolution_sha256=_gb1_digest(res) if res else None,
                receipt_binding_sha256=_gb1_digest(res["receipt_byte_binding"]) if res.get("receipt_byte_binding") is not None else None,
                preparation_fingerprint=stage.get("fingerprint"),preparation_status=stage.get("status"),
                external_receipt_addresses=addresses)
            _fields(row,(*expected,"disposition"))
            _require(all(_same(row[k],v) for k,v in expected.items()),"alternative binding mismatch")
            disposition=("HOLD_REVIEW_CONTRADICTION" if res.get("status")=="HOLD_CONTRADICTION_REVISE_OR_STOP"
                         else stage.get("status") or "HOLD_NO_CURRENT_WHOLE_PLAN_REVIEW")
            _require(row["disposition"]==disposition and (index not in ready or
                disposition=="INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY"),"alternative disposition mismatch")
            for address in addresses:
                ident=(address["id"],address["sha256"])
                _require(isinstance(ident[0],str) and 0<len(ident[0])<=256 and _sha(ident[1])
                         and isinstance(address["check_roles"],list) and address["check_roles"],
                         "exact receipt address and roles required")
                work=pool.setdefault(ident,dict(id=ident[0],sha256=ident[1],associations=[]))
                for role in address["check_roles"]:
                    _fields(role,("check_id","role"))
                    _require(role["role"] in ("support_evidence","counterevidence")
                             and isinstance(role["check_id"],str) and role["check_id"] in res["checks"],
                             "unknown original check or receipt role")
                    association=dict(alternative_index=index,protected_request_fingerprint=w.get("fingerprint"),**role)
                    _require(association not in work["associations"],"duplicate exact receipt association")
                    work["associations"].append(association)
            route_available=bool(w and res)
            if route_available:routes[index]=(w,res)
            tasks.append(dict(alternative=row,has_resolution_input=route_available,
                owner_next_action=stage.get("next_action") or res.get("next_action"),
                owner_deterministic_holds=stage.get("deterministic_holds",[]),
                objective_comparison_required=True,independent_review_required=True))
        plan=dict(protocol="goal5_gb1_whole_challenge_worklist_v1",origin=origin,
            inputs_sha256=inputs_sha256,result_sha256=result_sha256,manifest_fingerprint=manifest_fingerprint,
            original_manifest=manifest,alternatives=tasks,receipt_work=list(pool.values()),no_action=NO_ACTION,
            status="PREPARE_INDEPENDENT_CHALLENGE_ONLY" if manifest["status"]==READY else "HOLD_OWNER_PREREQUISITES",
            original_receipt_association_count=sum(len(v["associations"]) for v in pool.values()),
            selected_alternative=None,protected_currentness_verified=False,receipt_authenticated=False,
            independent_review_authenticated=False,evidence_verified=False,execution_authorized=False,authority=NOT_AUTHORIZED,
            limitation="Caller-byte integrity and work routing only. G2 must recompute currentness and independently verify original evidence, all alternatives and no-action. No retrieval or approval.")
        return dict(plan,worklist_fingerprint=_fingerprint(plan)),routes
    except (KeyError,TypeError,AttributeError,OverflowError,RecursionError) as exc:
        raise ValueError("malformed supplied whole-objective snapshot") from exc


def prepare_whole_challenge(inputs_raw,inputs_sha256,result_raw,result_sha256,manifest_fingerprint,*,origin):
    return _snapshot(inputs_raw,inputs_sha256,result_raw,result_sha256,manifest_fingerprint,origin)[0]


def prepare_whole_alternative_checks(inputs_raw,inputs_sha256,result_raw,result_sha256,manifest_fingerprint,*,
                                     origin,alternative_index,as_of,focus,check_ids,waves):
    """Explicitly select one exact alternative; delegate all check routing to existing G5/G2 adapter."""
    plan,routes=_snapshot(inputs_raw,inputs_sha256,result_raw,result_sha256,manifest_fingerprint,origin)
    _require(type(alternative_index) is int and alternative_index in routes,"explicit alternative with current supplied resolution required")
    w,res=routes[alternative_index];wr,rr=_canonical(w),_canonical(res)
    context=prepare_resolution(wr,hashlib.sha256(wr).hexdigest(),rr,hashlib.sha256(rr).hexdigest(),
        origin=origin,as_of=as_of,focus=focus,check_ids=check_ids,waves=waves)
    return dict(protocol="goal5_gb1_whole_alternative_check_context_v1",manifest_fingerprint=manifest_fingerprint,
        worklist_fingerprint=plan["worklist_fingerprint"],alternative_index=alternative_index,resolution_context=context,
        protected_currentness_verified=False,execution_authorized=False,authority=NOT_AUTHORIZED)
