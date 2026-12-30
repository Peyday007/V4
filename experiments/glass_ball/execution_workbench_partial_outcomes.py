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
