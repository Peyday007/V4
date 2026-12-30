"""Keep untrusted partial outcome assertions without fabricating complete rows.

Exact assigned population, timestamps, source reference ownership and known
values are retained. Different as-of snapshots are not conflated; no cash
aggregation, proof, promotion, source retrieval or business authority.
"""
from collections import defaultdict
from copy import deepcopy
from execution_intelligence import _amount,_fingerprint,_ids,_time,NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_cohort import validate_design,_validate_record,ROW_KEYS,MONEY_FIELDS,OUTCOME_ENUMS

_MAX_ASSERTIONS=100000
_MAX_REFERENCES=500000


def outcome_fields(cohort):
    return tuple(k for k in ROW_KEYS if k not in ("unit_id","arm","complete","receipt_ids"))+(
        ("customer_payments",) if cohort.get("conversion_basis")=="GROSS_CUSTOMER_PAYMENT" else ())


def _value_key(field,value):
    """Exact semantic comparison key, preserving original input separately."""
    # A source can explicitly state that a numeric amount or time is
    # unknown; keep that exact assertion distinct from absence and zero.
    # Complete rows are still validated by _validate_record before use.
    if value is None and field in (*MONEY_FIELDS,"customer_payments","human_minutes"):
        return None
    if field in (*MONEY_FIELDS,"customer_payments"):
        if type(value) not in (int,str):raise ValueError("explicit JSON integer or decimal string required")
        n=_amount(value)
        return ("MONEY", n)  # Decimal equality/hash is exact and independent of caller precision.
    if field in OUTCOME_ENUMS:
        if value not in OUTCOME_ENUMS[field]:raise ValueError("explicit known outcome vocabulary required")
        return None if value=="UNKNOWN" else ("LABEL",value)
    if field=="complaints" and value is None:return None
    if field in ("complaints","human_minutes") and type(value) is int and value>=0:
        return ("COUNT",value)
    raise ValueError("invalid partial outcome assertion value")


def _snapshot_issues(values,gross):
    # Only compare single unambiguous asserted cutoff values. Missing or
    # conflicting fields are never silently supplied to a consistency check.
    from decimal import Decimal
    def get(k):return values.get(k,(None,None))[1]
    def money(k):
        v=get(k)
        return Decimal(v) if v is not None else None
    def issue(code,*fields):return dict(reason=code,fields=list(fields))
    issues=[];paid=money("customer_payments" if gross else "settled_receipts");cleared=money("settled_receipts")
    sale=get("sale_status");fulfillment=get("fulfillment_status");customer=get("customer_outcome")
    if gross and paid is not None and cleared is not None and cleared>paid:
        issues.append(issue("CLEARED_EXCEEDS_ASSERTED_GROSS_PAYMENT","settled_receipts","customer_payments"))
    if sale is not None and paid is not None and (sale=="PAID")!=(paid>0):
        issues.append(issue("SALE_PAYMENT_ASSERTIONS_DISAGREE","sale_status","customer_payments" if gross else "settled_receipts"))
    for field,value in (("fulfillment_status",fulfillment),("customer_outcome",customer)):
        if sale is not None and value is not None and (sale=="NO_SALE")!=(value=="NOT_APPLICABLE"):
            issues.append(issue("SALE_APPLICABILITY_ASSERTIONS_DISAGREE","sale_status",field))
    if sale=="NO_SALE":
        for field in ("paid_refunds","outstanding_refund_obligations"):
            n=money(field)
            if n is not None and n>0:issues.append(issue("NO_SALE_REFUND_ASSERTIONS_DISAGREE","sale_status",field))
    if fulfillment=="NOT_DELIVERED" and customer=="MET":
        issues.append(issue("DELIVERY_CUSTOMER_ASSERTIONS_DISAGREE","fulfillment_status","customer_outcome"))
    return issues


def review(packet,experiment,cohort,complete_records,partial_records,*,observed_through):
    validate_design(packet,experiment,cohort)
    end=_time(experiment["closes_at"])
    if _time(observed_through)!=end:raise ValueError("exact common observation cutoff required")
    gross=cohort.get("conversion_basis")=="GROSS_CUSTOMER_PAYMENT"
    fields=outcome_fields(cohort);expected={a["unit_id"]:a for a in cohort["assignments"]}
    if not isinstance(complete_records,list) or not isinstance(partial_records,list) or len(complete_records)+len(partial_records)>len(expected):
        raise ValueError("bounded disjoint complete and partial eligible-unit assertions required")
    index=defaultdict(list);initial={cohort["assignment_receipt_id"]};complete={};partials={}
    index[cohort["assignment_receipt_id"]].append(dict(kind="ASSIGNMENT",unit_id=None,
                                                          design_fingerprint=cohort["design_fingerprint"]))
    for a in cohort["assignments"]:
        for ref in a["eligibility_receipt_ids"]:
            initial.add(ref)
            index[ref].append(dict(kind="ELIGIBILITY",unit_id=a["unit_id"],assignment_fingerprint=_fingerprint(a)))
    used=set(initial)
    for row in complete_records:
        _,_,refs=_validate_record(row,gross,initial)
        uid=_ids([row["unit_id"]])[0]
        if uid in complete or uid not in expected or row["arm"]!=expected[uid]["arm"] or used.intersection(refs):
            raise ValueError("distinct complete record, assigned arm and outcome receipt references required")
        fp=_fingerprint(row);complete[uid]=fp;used.update(refs)
        for ref in refs:index[ref].append(dict(kind="COMPLETE_OUTCOME",unit_id=uid,record_fingerprint=fp))

    total_assertions=0;total_refs=0
    for row in partial_records:
        _fields(row,("unit_id","arm","assertions"))
        uid=_ids([row["unit_id"]])[0]
        if uid not in expected or uid in complete or uid in partials or row["arm"]!=expected[uid]["arm"]:
            raise ValueError("unique partial unit disjoint from complete records, exact assigned arm required")
        if not isinstance(row["assertions"],list) or not row["assertions"]:
            raise ValueError("explicit nonempty bounded partial assertion list required")
        total_assertions+=len(row["assertions"])
        if total_assertions>_MAX_ASSERTIONS:raise ValueError("too many partial assertions")
        fp=_fingerprint(row);by=defaultdict(list);seen=set()
        for a in row["assertions"]:
            _fields(a,("field","value","receipt_ids","as_of"))
            field=a["field"]
            if not isinstance(field,str) or field not in fields:raise ValueError("unknown outcome field for exact design")
            val=_value_key(field,a["value"]);at=_time(a["as_of"])
            refs=_ids(a["receipt_ids"])
            total_refs+=len(refs)
            if not refs or len(refs)!=len(set(refs)) or total_refs>_MAX_REFERENCES:
                raise ValueError("bounded explicit unique assertion receipt references required")
            aid=_fingerprint({"unit_id":uid,"assertion":a})
            if aid in seen:raise ValueError("duplicate exact partial assertion")
            seen.add(aid)
            entry=dict(assertion=deepcopy(a),assertion_id=aid,window_status="BEFORE_CUTOFF" if at<end else "AFTER_CUTOFF" if at>end else "AT_CUTOFF",
                       value_explicit_unknown=val is None)
            by[field].append((entry,val))
            for ref in refs:
                index[ref].append(dict(kind="PARTIAL_OUTCOME",unit_id=uid,record_fingerprint=fp,
                                      field=field,assertion_id=aid))
        partials[uid]=(fp,by)

    tasks=[];units=[];conflict=False
    def task(action,unit_ids,scope):
        spec=dict(action=action,consumer_unit_ids=unit_ids,scope=deepcopy(scope))
        tasks.append(dict(spec,task_id=_fingerprint({"design":cohort["design_fingerprint"],"task":spec})))
    for a in cohort["assignments"]:
        uid=a["unit_id"];arm=a["arm"]
        if uid in complete:
            units.append(dict(unit_id=uid,arm=arm,status="COMPLETE_RECORD_SUPPLIED",complete_record_fingerprint=complete[uid],
                              partial_record_fingerprint=None,fields={},missing_cutoff_fields=[],unresolved_cutoff_fields=[]))
            continue
        fp,by=partials.get(uid,(None,{}));field_reviews={};missing=[];unresolved=[];contrary=[];noncutoff=[];known=[];single_values={}
        for field in fields:
            entries=by.get(field,[])
            cutoff=[(r,v) for r,v in entries if r["window_status"]=="AT_CUTOFF"]
            distinct={v for _,v in cutoff if v is not None}
            unknown=any(v is None for _,v in cutoff)
            if not cutoff:status="NO_CUTOFF_ASSERTION";missing.append(field)
            elif len(distinct)>1:status="CONFLICTING_CUTOFF_VALUES";contrary.append(field);unresolved.append(field)
            elif not distinct:status="UNKNOWN_CUTOFF_CONTEXT";unresolved.append(field)
            elif unknown:status="ASSERTED_AND_UNKNOWN_CUTOFF_CONTEXT";unresolved.append(field)
            else:status="ASSERTED_CUTOFF_VALUE_UNVERIFIED";single_values[field]=next(iter(distinct))
            if distinct:known.append(field)
            if any(r["window_status"]!="AT_CUTOFF" for r,_ in entries):noncutoff.append(field)
            field_reviews[field]=dict(status=status,assertions=[r for r,_ in entries],
                distinct_concrete_cutoff_value_count=len(distinct),explicit_unknown_cutoff_assertion=unknown,
                independently_verified=False)
        consistency=_snapshot_issues(single_values,gross)
        conflict=conflict or bool(contrary or consistency)
        units.append(dict(unit_id=uid,arm=arm,status="PARTIAL_ASSERTIONS_SUPPLIED" if fp else "NO_OUTCOME_CONTEXT",
            complete_record_fingerprint=None,partial_record_fingerprint=fp,fields=field_reviews,
            missing_cutoff_fields=missing,unresolved_cutoff_fields=unresolved,cutoff_consistency_issues=consistency))
        def grouped(action,selected,extra=None):
            if selected:
                task(action,[uid],dict(unit_id=uid,partial_record_fingerprint=fp,fields=selected,
                    assertion_ids=[r["assertion_id"] for k in selected for r,_ in by.get(k,[])],**(extra or {})))
        grouped("REVIEW_SUPPLIED_CUTOFF_ASSERTIONS",known)
        grouped("RECONCILE_CONFLICTING_CUTOFF_ASSERTIONS",contrary)
        grouped("REVIEW_NONCUTOFF_ASSERTIONS",noncutoff)
        grouped("COMPLETE_MISSING_OR_UNRESOLVED_FIELDS",missing+unresolved)
        if consistency:
            grouped("RECONCILE_CUTOFF_CONSISTENCY",list(dict.fromkeys(k for issue in consistency for k in issue["fields"])),
                    {"consistency_issues":consistency})
        task("VERIFY_WHOLE_RECORD_COMPLETENESS",[uid],dict(unit_id=uid,partial_record_fingerprint=fp,
            required_fields=list(fields),assignment_authenticated=False,outcome_complete_proven=False))

    refs=[]
    for ref,contexts in sorted(index.items()):
        partial_context=[c for c in contexts if c["kind"]=="PARTIAL_OUTCOME"]
        if not partial_context:continue
        ids=list(dict.fromkeys(c["unit_id"] for c in contexts if c["unit_id"] is not None))
        status=("PREASSIGNMENT_REFERENCE_NOT_OUTCOME_PROOF" if ref in initial else
                "CROSS_UNIT_OUTCOME_REFERENCE_REVIEW" if len(ids)>1 else
                "SAME_UNIT_SHARED_ASSERTION_CONTEXT" if len(contexts)>1 else "DISTINCT_ASSERTED_REFERENCE_UNVERIFIED")
        item=dict(receipt_id=ref,status=status,contexts=deepcopy(contexts),
                  receipt_authenticated=False,independent_corroboration_proven=False)
        refs.append(item)
        if status in ("PREASSIGNMENT_REFERENCE_NOT_OUTCOME_PROOF","CROSS_UNIT_OUTCOME_REFERENCE_REVIEW"):
            conflict=True
            task("RECONCILE_OUTCOME_RECEIPT_SCOPE",ids,dict(receipt_id=ref,status=status,
                                                          reference_review_fingerprint=_fingerprint(item)))
    missing_count=len(expected)-len(complete)
    out=dict(protocol="goal5_untrusted_partial_outcome_review_v1",design_fingerprint=cohort["design_fingerprint"],
        complete_records_fingerprint=_fingerprint(complete_records),partial_records_fingerprint=_fingerprint(partial_records),
        observed_through=experiment["closes_at"],eligible_count=len(expected),complete_record_count=len(complete),
        partial_record_count=len(partials),missing_complete_record_count=missing_count,units=units,
        receipt_reference_reviews=refs,review_tasks=tasks,
        review_route="RECONCILE_PARTIAL_OUTCOME_CONTEXT" if conflict else
                     "COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS" if missing_count else "INDEPENDENT_COMPLETE_RECORD_REVIEW_REQUIRED",
        conditional_comparison=None,actual_receipts_authenticated=False,assignment_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Partial outcome field values, timestamps, receipt links and complete record declarations are supplied context only. "
                    "Different snapshots do not establish cutoff completeness. No partial assertions are converted to complete records, "
                    "unknowns are not zero, shared references are not independent corroboration, and no partial totals or actual superiority are inferred.")
    return dict(out,partial_outcome_review_fingerprint=_fingerprint(out))


def _snapshot_receipts(complete_records,partial_records):
    index=defaultdict(list)
    for row in complete_records:
        fp=_fingerprint(row)
        for ref in row["receipt_ids"]:
            index[ref].append(dict(unit_id=row["unit_id"],kind="COMPLETE_OUTCOME",record_fingerprint=fp))
    for row in partial_records:
        fp=_fingerprint(row)
        for a in row["assertions"]:
            aid=_fingerprint({"unit_id":row["unit_id"],"assertion":a})
            for ref in a["receipt_ids"]:
                index[ref].append(dict(unit_id=row["unit_id"],kind="PARTIAL_OUTCOME",record_fingerprint=fp,
                                       field=a["field"],assertion_id=aid))
    return index


def review_completion_transition(packet,experiment,cohort,prior_complete_records,prior_partial_records,
                                 expected_prior_review_fingerprint,current_complete_records,current_partial_records,
                                 *,observed_through):
    """Reconcile independently retained previous snapshot with current assertions.

    Same design and cutoff only. Reconstruct both exact review packets and
    require explicit expected prior digest. This checks local supplied
    identity, not authentic chronology, receipt admissibility or completion.
    """
    prior=review(packet,experiment,cohort,prior_complete_records,prior_partial_records,observed_through=observed_through)
    prior_fp=prior["partial_outcome_review_fingerprint"]
    if not isinstance(expected_prior_review_fingerprint,str) or expected_prior_review_fingerprint!=prior_fp:
        raise ValueError("exact independently retained prior review fingerprint required")
    current=review(packet,experiment,cohort,current_complete_records,current_partial_records,observed_through=observed_through)
    return _completion_transition_from_reviews(experiment,cohort,prior_complete_records,prior_partial_records,
        current_complete_records,current_partial_records,prior,current)


def _completion_transition_from_reviews(experiment,cohort,prior_complete_records,prior_partial_records,
                                        current_complete_records,current_partial_records,prior,current,
                                        *,prior_receipts=None,current_receipts=None):
    # Private, invocation-local exact views constructed by the public
    # validators. Callers cannot supply prevalidated review packets.
    prior_fp=prior["partial_outcome_review_fingerprint"]
    end=_time(experiment["closes_at"]);fields=outcome_fields(cohort)
    pc={r["unit_id"]:r for r in prior_complete_records};pp={r["unit_id"]:r for r in prior_partial_records}
    cc={r["unit_id"]:r for r in current_complete_records};cp={r["unit_id"]:r for r in current_partial_records}
    units=[];tasks=[];hold=False
    def task(action,consumers,scope):
        spec=dict(action=action,consumer_unit_ids=consumers,scope=deepcopy(scope))
        tasks.append(dict(spec,task_id=_fingerprint({"design":cohort["design_fingerprint"],"prior_review":prior_fp,"task":spec})))
    def record_receipts(complete,partial):
        return set(complete["receipt_ids"]) if complete is not None else {
            ref for a in partial["assertions"] for ref in a["receipt_ids"]} if partial is not None else set()
    def fp(x):return _fingerprint(x) if x is not None else None

    for assignment in cohort["assignments"]:
        uid=assignment["unit_id"];old_full,old_partial=pc.get(uid),pp.get(uid)
        new_full,new_partial=cc.get(uid),cp.get(uid)
        old=old_full if old_full is not None else old_partial
        new=new_full if new_full is not None else new_partial
        old_receipts=record_receipts(old_full,old_partial);new_receipts=record_receipts(new_full,new_partial)
        absent_refs=sorted(old_receipts-new_receipts)
        added_refs=sorted(new_receipts-old_receipts)
        assertions=[];field_diffs=[];current_contexts={};material=False
        if old_full is not None:
            if new_full is None:
                transition="PREVIOUS_COMPLETE_RECORD_REMOVED";material=True
            elif old_full==new_full:transition="EXACT_COMPLETE_ASSERTION_RETAINED"
            else:
                transition="COMPLETE_ASSERTION_CHANGED"
                for field in fields:
                    before,after=old_full[field],new_full[field]
                    if type(before) is type(after) and before==after:continue
                    b,n=_value_key(field,before),_value_key(field,after)
                    status=("EQUIVALENT_REPRESENTATION" if b==n else "PREVIOUS_UNKNOWN_NOW_ASSERTED" if b is None else
                            "PREVIOUS_ASSERTION_NOW_UNKNOWN" if n is None else "CUTOFF_DECLARATION_DIFFERS")
                    material=material or status in ("PREVIOUS_ASSERTION_NOW_UNKNOWN","CUTOFF_DECLARATION_DIFFERS")
                    field_diffs.append(dict(field=field,prior_value=deepcopy(before),current_value=deepcopy(after),status=status))
        elif old_partial is not None:
            transition=("PARTIAL_TO_COMPLETE_ASSERTION" if new_full is not None else "PARTIAL_CONTEXT_CONTINUED" if new_partial is not None
                        else "PREVIOUS_PARTIAL_CONTEXT_REMOVED")
            material=new is None
            current_cutoff=defaultdict(list)
            if new_partial is not None:
                for a in new_partial["assertions"]:
                    if _time(a["as_of"])==end:
                        current_cutoff[a["field"]].append(dict(assertion_id=_fingerprint({"unit_id":uid,"assertion":a}),
                            value=deepcopy(a["value"]),receipt_ids=list(a["receipt_ids"])))
            # Index each current cutoff field once. Prior assertions reference
            # one exact field context rather than copying/scanning its entire
            # candidate list for every previous observation.
            field_keys={}
            full_fp=fp(new_full)
            for field in dict.fromkeys(a["field"] for a in old_partial["assertions"] if _time(a["as_of"])==end):
                candidates=([dict(complete_record_fingerprint=full_fp,value=deepcopy(new_full[field]),
                                  record_receipt_ids=list(new_full["receipt_ids"]))] if new_full is not None else
                            current_cutoff.get(field,[]))
                keys=[_value_key(field,c["value"]) for c in candidates]
                known={v for v in keys if v is not None}
                context=dict(field=field,assertions=candidates,distinct_concrete_value_count=len(known),
                             explicit_unknown_assertion_count=sum(v is None for v in keys))
                current_contexts[field]=dict(context,context_fingerprint=_fingerprint(context))
                field_keys[field]=known
            for a in old_partial["assertions"]:
                field=a["field"];before=_value_key(field,a["value"])
                aid=_fingerprint({"unit_id":uid,"assertion":a})
                if _time(a["as_of"])!=end:
                    assertions.append(dict(field=field,prior_assertion_id=aid,status="OTHER_SNAPSHOT_CONTEXT_ONLY",
                                           current_cutoff_context_fingerprint=None));continue
                context=current_contexts[field];known=field_keys[field]
                if before is None:status="PREVIOUS_UNKNOWN_NOW_ASSERTED" if known else "PREVIOUS_UNKNOWN_UNRESOLVED"
                elif not context["assertions"]:status="PREVIOUS_CUTOFF_ASSERTION_NOT_CARRIED"
                elif not known:status="PREVIOUS_ASSERTION_NOW_UNKNOWN"
                elif len(known)>1 or before not in known:status="CUTOFF_DECLARATION_DIFFERS"
                else:status="MATCHES_CURRENT_CUTOFF_ASSERTION_CONTEXT"
                material=material or status in ("PREVIOUS_CUTOFF_ASSERTION_NOT_CARRIED","PREVIOUS_ASSERTION_NOW_UNKNOWN","CUTOFF_DECLARATION_DIFFERS")
                assertions.append(dict(field=field,prior_assertion_id=aid,status=status,
                                       current_cutoff_context_fingerprint=context["context_fingerprint"]))
        else:
            transition="NEW_COMPLETE_ASSERTION" if new_full is not None else "NEW_PARTIAL_ASSERTION" if new_partial is not None else "NO_OUTCOME_CONTEXT"
        row=dict(unit_id=uid,arm=assignment["arm"],transition=transition,prior_record_fingerprint=fp(old),current_record_fingerprint=fp(new),
                 prior_assertion_reviews=assertions,current_cutoff_contexts=current_contexts,complete_field_differences=field_diffs,
                 prior_receipts_absent_from_current=absent_refs,current_receipts_not_in_prior=added_refs,material_difference=material)
        if old_full is not None and old_full!=new_full:row["prior_complete_record"]=deepcopy(old_full)
        if new_full is not None and old_full!=new_full:row["current_complete_record"]=deepcopy(new_full)
        units.append(row);hold=hold or material
        if material:
            task("RECONCILE_RETAINED_UNIT_OUTCOME_DIFFERENCE",[uid],dict(unit_id=uid,unit_transition_fingerprint=_fingerprint(row)))
        elif old is not None and old!=new:
            task("INDEPENDENT_UNIT_OUTCOME_TRANSITION_REVIEW",[uid],dict(unit_id=uid,unit_transition_fingerprint=_fingerprint(row)))
        if absent_refs:
            task("REVIEW_RETAINED_RECEIPT_LINKS",[uid],dict(unit_id=uid,prior_receipts_absent_from_current=absent_refs,
                                                          unit_transition_fingerprint=_fingerprint(row)))
    # Actual source chronology and receipt uniqueness are not established by
    # equality across caller-supplied snapshots. Cross-unit reuse of an exact
    # previous outcome reference still needs explicit review after completion.
    pi=_snapshot_receipts(prior_complete_records,prior_partial_records) if prior_receipts is None else prior_receipts
    ci=_snapshot_receipts(current_complete_records,current_partial_records) if current_receipts is None else current_receipts
    receipt_reviews=[]
    for ref in sorted(pi.keys()&ci.keys()):
        prior_units={r["unit_id"] for r in pi[ref]};current_units={r["unit_id"] for r in ci[ref]}
        if len(prior_units|current_units)<=1:continue
        row=dict(receipt_id=ref,status="CROSS_SNAPSHOT_OUTCOME_RECEIPT_SCOPE_REVIEW",
            prior_contexts=deepcopy(pi[ref]),current_contexts=deepcopy(ci[ref]),
            receipt_authenticated=False,independent_corroboration_proven=False)
        receipt_reviews.append(row);hold=True
        task("RECONCILE_CROSS_SNAPSHOT_OUTCOME_RECEIPT_SCOPE",sorted(prior_units|current_units),
             dict(receipt_id=ref,receipt_transition_fingerprint=_fingerprint(row)))
    prior_conflicts=[t for t in prior["review_tasks"] if t["action"].startswith("RECONCILE_")]
    if prior_conflicts:
        hold=True
        task("REVIEW_RETAINED_PRIOR_CONFLICTS",sorted({uid for t in prior_conflicts for uid in t["consumer_unit_ids"]}),
             dict(prior_conflict_task_ids=[t["task_id"] for t in prior_conflicts]))
    if current["review_route"]=="RECONCILE_PARTIAL_OUTCOME_CONTEXT":hold=True
    if hold:route="RECONCILE_RETAINED_OUTCOME_DIFFERENCES"
    elif current["missing_complete_record_count"]:route="COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS"
    else:route="INDEPENDENT_OUTCOME_TRANSITION_REVIEW_REQUIRED"
    result=dict(protocol="goal5_untrusted_partial_outcome_transition_v1",design_fingerprint=cohort["design_fingerprint"],
        prior_review_fingerprint=prior_fp,current_review_fingerprint=current["partial_outcome_review_fingerprint"],
        prior_review=prior,current_review=current,unit_transitions=units,receipt_transition_reviews=receipt_reviews,
        retained_reconciliation_required=hold,review_tasks=tasks,review_route=route,conditional_comparison=None,
        actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Caller-supplied previous and current snapshots at one declared cutoff; retained digest is exact identity, "
                    "not independent authenticity or chronology. No previous conflicting assertion or missing original reference "
                    "is invalidated by a newer complete record, no unknown is treated as zero, and no comparison or actual superiority is inferred.")
    return dict(result,partial_outcome_transition_fingerprint=_fingerprint(result))


_MAX_HISTORY_SNAPSHOTS=64
_HISTORY_PROTOCOL="goal5_untrusted_outcome_history_review_v1"


def _history_identity(cohort,experiment,order):
    return _fingerprint(dict(protocol=_HISTORY_PROTOCOL,design_fingerprint=cohort["design_fingerprint"],
                             observed_through=experiment["closes_at"],snapshot_order=order))


def _stable_history_work_index(cohort,experiment,history_fp,tasks):
    """Index exact scope equivalence without clearing or replacing retained tasks."""
    groups={}
    for task in tasks:
        scope=task["scope"];kind=scope.get("source_kind","HISTORY_RECEIPT")
        identity=dict(design_fingerprint=cohort["design_fingerprint"],observed_through=experiment["closes_at"],
                      source_kind=kind,consumer_unit_ids=list(task["consumer_unit_ids"]))
        if kind in ("SNAPSHOT","TRANSITION"):
            identity.update(original_action=scope["original_action"],
                            original_scope_fingerprint=scope["original_scope_fingerprint"])
        else:
            identity.update(original_action=task["action"],receipt_id=scope["receipt_id"],
                            original_scope_fingerprint=scope["reference_review_fingerprint"])
        wid=_fingerprint(identity)
        item=groups.setdefault(wid,dict(stable_scope_work_id=wid,identity=identity,
                                         history_task_ids=[],review_completed=False))
        item["history_task_ids"].append(task["task_id"])
    result=dict(protocol="goal5_exact_outcome_history_scope_work_v1",
        design_fingerprint=cohort["design_fingerprint"],history_fingerprint=history_fp,
        exact_history_task_count=len(tasks),distinct_scope_work_count=len(groups),work_items=list(groups.values()),
        actual_receipts_authenticated=False,independent_review_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Exact retained scope equivalence only; no automatic closure or reuse of native or source review. "
                   "Exact tasks and occurrences remain, and changed receipt context stays separate.")
    return dict(result,index_fingerprint=_fingerprint(result))


def review_outcome_history(packet,experiment,cohort,snapshots,*,observed_through,expected_prior_history_fingerprint=None,
                           include_stable_work_index=False):
    """Rebuild a bounded append-only history from original supplied snapshots.

    A first snapshot creates the identity. Each subsequent append requires the
    separately retained exact prefix digest (including exact snapshot review
    identities). Order is supplied context, not authentic chronology. Retain
    prior conflicts and nonadjacent receipt scope; no automatic clearance,
    actual authority, aggregation or comparator promotion.
    """
    if type(include_stable_work_index) is not bool:
        raise ValueError("include_stable_work_index must be boolean")
    if not isinstance(snapshots,list) or not 1<=len(snapshots)<=_MAX_HISTORY_SNAPSHOTS:
        raise ValueError("bounded exact outcome history required; preserve originals at capacity")
    if (len(snapshots)==1 and expected_prior_history_fingerprint is not None or
        len(snapshots)>1 and not isinstance(expected_prior_history_fingerprint,str)):
        raise ValueError("append requires exact independently retained prior history fingerprint")
    order=[];records={};raw_keys={};receipts={};positions=defaultdict(list);assertions=0;refs=0
    for pos,snapshot in enumerate(snapshots):
        _fields(snapshot,("complete_records","partial_records"))
        raw=_fingerprint(snapshot)
        sid=raw_keys.get(raw)
        if sid is None:
            complete=snapshot["complete_records"];partial=snapshot["partial_records"]
            checked=review(packet,experiment,cohort,complete,partial,observed_through=observed_through)
            index=_snapshot_receipts(complete,partial)
            assertions+=sum(len(r["assertions"]) for r in partial)
            refs+=sum(len(contexts) for contexts in index.values())
            if assertions>_MAX_ASSERTIONS or refs>_MAX_REFERENCES:
                raise ValueError("bounded aggregate exact outcome history required; preserve originals at capacity")
            sid=_fingerprint(dict(snapshot_fingerprint=raw,review_fingerprint=checked["partial_outcome_review_fingerprint"]))
            raw_keys[raw]=sid;receipts[sid]=index
            records[sid]=dict(snapshot_fingerprint=raw,complete_records=deepcopy(complete),
                              partial_records=deepcopy(partial),review=checked)
        order.append(sid);positions[sid].append(pos)
    prior_fp=_history_identity(cohort,experiment,order[:-1]) if len(order)>1 else None
    if prior_fp!=expected_prior_history_fingerprint:
        raise ValueError("changed or incomplete exact outcome history prefix")
    history_fp=_history_identity(cohort,experiment,order)
    # Deduplicate identical adjacent pairs and exact source tasks while
    # retaining occurrence positions. Every original snapshot stays accessible.
    transitions={};transition_order=[];pair_ids={};task_groups={};pair_receipt_tasks=defaultdict(list)
    def group(kind,original,occurrence):
        key=(kind,original["task_id"])
        item=task_groups.setdefault(key,dict(action="REVIEW_RETAINED_OUTCOME_HISTORY_TASK",
            consumer_unit_ids=list(original["consumer_unit_ids"]),
            scope=dict(source_kind=kind,original_task_id=original["task_id"],original_action=original["action"],
                       original_scope_fingerprint=_fingerprint(original["scope"]),occurrences=[])))
        item["scope"]["occurrences"].append(occurrence)
    hold=False
    for pos,sid in enumerate(order):
        checked=records[sid]["review"]
        hold=hold or checked["review_route"]=="RECONCILE_PARTIAL_OUTCOME_CONTEXT"
        for task in checked["review_tasks"]:
            # Prior non-conflict tasks remain in their exact original review.
            # Current tasks and earlier contradictions still need routing.
            if pos==len(order)-1 or task["action"].startswith("RECONCILE_"):
                group("SNAPSHOT",task,dict(snapshot_id=sid,snapshot_position=pos))
    for i,(a,b) in enumerate(zip(order,order[1:])):
        pair=(a,b);tid=pair_ids.get(pair)
        if tid is None:
            before,after=records[a],records[b]
            transition=_completion_transition_from_reviews(experiment,cohort,before["complete_records"],before["partial_records"],
                after["complete_records"],after["partial_records"],before["review"],after["review"],
                prior_receipts=receipts[a],current_receipts=receipts[b])
            tid=transition["partial_outcome_transition_fingerprint"];pair_ids[pair]=tid
            # Full pair receipt can be reconstructed from exact snapshot review
            # IDs. Do not duplicate the entire nested reviews in every pair.
            transitions[tid]={k:v for k,v in transition.items() if k not in ("prior_review","current_review")}
        transition_order.append(tid);transition=transitions[tid]
        hold=hold or transition["retained_reconciliation_required"]
        for task in transition["review_tasks"]:
            occurrence=dict(transition_id=tid,prior_snapshot_position=i,current_snapshot_position=i+1)
            if task["action"]=="RECONCILE_CROSS_SNAPSHOT_OUTCOME_RECEIPT_SCOPE":
                # The global receipt-scope task will cover all these pair
                # contexts once, retaining each original exact task link.
                pair_receipt_tasks[task["scope"]["receipt_id"]].append(dict(occurrence,
                    original_task_id=task["task_id"],original_scope_fingerprint=_fingerprint(task["scope"])))
            else:group("TRANSITION",task,occurrence)
    # A reference may disappear for several snapshots then reappear owned by
    # another unit. Adjacent comparisons alone cannot detect that.
    reference_index=defaultdict(list)
    for sid,index in receipts.items():
        for ref,contexts in index.items():
            reference_index[ref].append((sid,contexts))
    cross=[]
    for ref,linked in sorted(reference_index.items()):
        units={c["unit_id"] for _,contexts in linked for c in contexts}
        if len(units)<2 or (len(linked)<2 and ref not in pair_receipt_tasks):continue
        contexts=[dict(c,snapshot_id=sid) for sid,items in linked for c in items]
        row=dict(receipt_id=ref,status="CROSS_OUTCOME_HISTORY_RECEIPT_SCOPE_REVIEW",contexts=contexts,
                 receipt_authenticated=False,independent_corroboration_proven=False)
        cross.append(row);hold=True
        # This extra global task has distinct full-history scope.
        key=("HISTORY_RECEIPT",ref)
        task_groups[key]=dict(action="RECONCILE_OUTCOME_HISTORY_RECEIPT_SCOPE",consumer_unit_ids=sorted(units),
                              scope=dict(receipt_id=ref,reference_review_fingerprint=_fingerprint(row),
                                         original_pair_tasks=pair_receipt_tasks.get(ref,[])))
    tasks=[dict(t,task_id=_fingerprint(dict(history=history_fp,task=t))) for t in task_groups.values()]
    current=records[order[-1]]["review"]
    route=("RECONCILE_RETAINED_OUTCOME_HISTORY" if hold else
           "COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS" if current["missing_complete_record_count"] else
           "INDEPENDENT_OUTCOME_HISTORY_REVIEW_REQUIRED")
    result=dict(protocol=_HISTORY_PROTOCOL,design_fingerprint=cohort["design_fingerprint"],
        observed_through=experiment["closes_at"],history_fingerprint=history_fp,prior_history_fingerprint=prior_fp,
        snapshot_order=order,snapshot_positions=dict(positions),snapshot_records=records,
        transition_order=transition_order,transition_records=transitions,
        cross_history_receipt_reviews=cross,review_tasks=tasks,retained_reconciliation_required=hold,review_route=route,
        conditional_comparison=None,actual_receipts_authenticated=False,assignment_authenticated=False,best_proven=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Exact supplied history and separately retained prefix identity only; not authentic chronology or independent evidence. "
                    "Earlier unresolved contradictions and original receipt scope require independent review; later assertions cannot silently erase them. "
                    "No cash aggregation, assignment authentication, superiority or execution authority.")
    if include_stable_work_index:
        result["stable_work_index"]=_stable_history_work_index(cohort,experiment,history_fp,tasks)
    return dict(result,history_review_fingerprint=_fingerprint(result))
