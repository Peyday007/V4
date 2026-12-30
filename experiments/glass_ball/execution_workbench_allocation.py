"""Replayable offline matched allocation proposal, not authenticated assignment.

The caller must independently lock the exact eligible roster, experiment intent,
seed commitment, timing and minimum effect before revealing a genuinely random,
unpredictable seed. Hashes here bind supplied values only; no chronology,
entropy, identity, receipt, independence, action or superiority is proven.
"""
from copy import deepcopy
from collections import defaultdict
import hashlib
import hmac
import re

from execution_intelligence import _fingerprint, _ids, experiment_packet, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_cohort import DESIGN_KEYS, design

_EXPERIMENT_OPTIONS=("lever","control","variant","starts_at","closes_at")
_DESIGN_OPTIONS=tuple(k for k in DESIGN_KEYS if k!="assignments")
_ROSTER_FIELDS=("unit_id","match_id","eligible","eligibility_checked_at","eligibility_receipt_ids","matched_basis")
_DOMAIN=b"goal5-paired-allocation-v1\0"


def _hex256(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{64}",value):
        raise ValueError("explicit canonical 256-bit hexadecimal value required")
    return value


def _pairs(roster):
    if not isinstance(roster,list) or not 2<=len(roster)<=10000:
        raise ValueError("bounded explicit eligible matched roster required")
    grouped=defaultdict(list);used=set()
    for row in roster:
        _fields(row,_ROSTER_FIELDS)
        uid=_ids([row["unit_id"]])[0];mid=_ids([row["match_id"]])[0]
        if uid in used:raise ValueError("unique eligible unit IDs required")
        used.add(uid);grouped[mid].append(deepcopy(row))
    if any(len(v)!=2 for v in grouped.values()):
        raise ValueError("exactly two eligible units per declared match required")
    return [(mid,sorted(rows,key=lambda row:row["unit_id"])) for mid,rows in sorted(grouped.items())]


def _design(packet,experiment_options,cohort_options,pairs,control_index):
    assigned={"control":[],"variant":[]};rows=[]
    for mid,units in pairs:
        index=control_index(mid)
        for i,row in enumerate(units):
            arm="control" if i==index else "variant"
            assigned[arm].append(row["unit_id"])
            rows.append({**deepcopy(row),"arm":arm})
    exp=experiment_packet(packet,**experiment_options,assigned=assigned)
    d=design(packet,exp,**deepcopy(cohort_options),assignments=rows)
    return exp,d


def prepare(packet,experiment_options,cohort_options,eligible_roster,seed_commitment_sha256):
    """Prepare one exact pre-outcome intent using an externally supplied seed hash.

    No seed is generated or exposed; no actual assignments/actions are made.
    Canonical roster order is independent of caller list order.
    """
    _fields(experiment_options,_EXPERIMENT_OPTIONS)
    if not isinstance(cohort_options,dict):raise ValueError("explicit cohort options required")
    _fields(cohort_options,_DESIGN_OPTIONS+tuple(k for k in ("guardrails","conversion_basis") if k in cohort_options))
    seed_commitment_sha256=_hex256(seed_commitment_sha256)
    pairs=_pairs(eligible_roster)
    # Provisional opposite arms only validate the existing owner contract;
    # these labels are never emitted as the proposed allocation.
    exp,_=_design(packet,experiment_options,cohort_options,pairs,lambda mid:0)
    obj=dict(protocol="goal5_untrusted_matched_allocation_commitment_v1",
        packet_fingerprint=exp["packet_fingerprint"],scope_fingerprint=exp["scope_fingerprint"],
        experiment_options=deepcopy(experiment_options),cohort_options=deepcopy(cohort_options),
        eligible_roster=[row for _,units in pairs for row in units],
        pair_count=len(pairs),seed_commitment_sha256=seed_commitment_sha256,
        allocation_algorithm="HMAC_SHA256_FIRST_BYTE_LOW_BIT_CONTEXT_AND_MATCH_V1",
        assignment_authenticated=False,randomization_authenticated=False,
        actual_receipts_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Commitment binds supplied intent; independently retain its fingerprint before observation and seed reveal. "
                    "Seed entropy, unbiased selection, chronology, roster eligibility, matching adequacy, exposure, "
                    "receipt authenticity and permission are unverified. No actual assignment or action occurs.")
    return dict(obj,commitment_fingerprint=_fingerprint(obj))


def reveal(packet,commitment,seed_hex,expected_commitment_fingerprint):
    """Reproduce a balanced allocation proposal from the exact commitment and seed."""
    if not isinstance(commitment,dict):raise ValueError("exact allocation commitment required")
    required=("experiment_options","cohort_options","eligible_roster","seed_commitment_sha256")
    if any(k not in commitment for k in required):
        raise ValueError("exact allocation commitment required")
    rebuilt=prepare(packet,*(commitment[k] for k in required))
    if (rebuilt!=commitment or not hmac.compare_digest(rebuilt["commitment_fingerprint"],
            _hex256(expected_commitment_fingerprint))):
        raise ValueError("changed, foreign or mismatched retained allocation commitment")
    seed=bytes.fromhex(_hex256(seed_hex))
    if not hmac.compare_digest(hashlib.sha256(seed).hexdigest(),rebuilt["seed_commitment_sha256"]):
        raise ValueError("seed does not match supplied pre-outcome commitment")
    fp=rebuilt["commitment_fingerprint"]
    def control_index(mid):
        message=_DOMAIN+fp.encode("ascii")+b"\0"+mid.encode("ascii")
        return hmac.digest(seed,message,"sha256")[0]&1
    pairs=_pairs(rebuilt["eligible_roster"])
    experiment,cohort=_design(packet,rebuilt["experiment_options"],rebuilt["cohort_options"],pairs,control_index)
    obj=dict(protocol="goal5_untrusted_matched_allocation_reveal_v1",commitment_fingerprint=fp,
        seed_commitment_sha256=rebuilt["seed_commitment_sha256"],pair_count=len(pairs),
        experiment=experiment,design=cohort,assignment_authenticated=False,randomization_authenticated=False,
        actual_receipts_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Exact deterministic balanced allocation proposal only. Independent evidence must establish "
                    "the original committed roster/intent and separately retained expected fingerprint before reveal, unbiased seed generation and actual "
                    "assignment and exposure. Do not substitute a proposed arm for authenticated assignment. "
                    "No external effects, commercial inference or permission.")
    return dict(obj,allocation_fingerprint=_fingerprint(obj))


def review_recorded_assignment(packet,commitment,seed_hex,expected_commitment_fingerprint,experiment,cohort):
    """Compare independently supplied recorded design assertions to the exact proposal.

    Validate both existing owner contracts. Differences, including any
    post-commitment roster/options/arm/receipt changes, are review context;
    never replace the recorded design with a newly proposed assignment.
    """
    from execution_workbench_cohort import validate_design
    validate_design(packet,experiment,cohort)
    proposal=reveal(packet,commitment,seed_hex,expected_commitment_fingerprint)
    pe,pd=proposal["experiment"],proposal["design"]
    committed={r["unit_id"]:r for r in pd["assignments"]}
    recorded={r["unit_id"]:r for r in cohort["assignments"]}
    option_diffs=[];order_diffs=[];unit_reviews=[];tasks=[]
    binding=dict(commitment_fingerprint=proposal["commitment_fingerprint"],
        proposed_design_fingerprint=pd["design_fingerprint"],recorded_design_fingerprint=cohort["design_fingerprint"])
    def task(reason,scope):
        spec=dict(reason=reason,scope=deepcopy(scope))
        tasks.append(dict(spec,task_id=_fingerprint({"binding":binding,"task":spec})))
    def delta(field,a,b,scope,*,unit_id=None):
        out=dict(field=field,scope=scope,committed_present=field in a,recorded_present=field in b,
                 committed_value=deepcopy(a.get(field)),recorded_value=deepcopy(b.get(field)))
        if unit_id is not None:out["unit_id"]=unit_id
        return out
    def order_change(field,a,b,scope):
        if a!=b and sorted(a)==sorted(b):
            order_diffs.append(dict(field=field,scope=scope,committed_value=deepcopy(a),recorded_value=deepcopy(b)))
    for key in _EXPERIMENT_OPTIONS:
        if pe[key]!=experiment[key]:
            option_diffs.append(delta(key,pe,experiment,"EXPERIMENT"))
    for key in (*_DESIGN_OPTIONS,"guardrails","conversion_basis"):
        if (key in pd)==(key in cohort) and pd.get(key)==cohort.get(key):continue
        change=delta(key,pd,cohort,"COHORT")
        if (key=="guardrails" and key in pd and key in cohort and
                sorted(pd[key],key=lambda x:x["metric"])==sorted(cohort[key],key=lambda x:x["metric"])):
            order_diffs.append(change)
        else:option_diffs.append(change)
    for arm in ("control","variant"):
        order_change("assigned_"+arm,pe["assigned"][arm],experiment["assigned"][arm],"EXPERIMENT")
    order_change("assignments",[a["unit_id"] for a in pd["assignments"]],[a["unit_id"] for a in cohort["assignments"]],"COHORT")

    changed_count=0
    for uid in sorted(committed.keys()|recorded.keys()):
        a,b=committed.get(uid),recorded.get(uid);differences=[];unit_order=[]
        if a is None:status="UNCOMMITTED_UNIT_RECORDED"
        elif b is None:status="COMMITTED_UNIT_MISSING"
        else:
            for key in (*_ROSTER_FIELDS,"arm"):
                if a[key]==b[key]:continue
                change=delta(key,a,b,"UNIT",unit_id=uid)
                if key=="eligibility_receipt_ids" and sorted(a[key])==sorted(b[key]):
                    order_diffs.append(change);unit_order.append(change)
                else:differences.append(change)
            status=("RECORDED_ASSIGNMENT_DIFFERENCE" if differences else
                    "ASSIGNMENT_ORDER_DIFFERENCE" if unit_order else "MATCHES_COMMITTED_ASSIGNMENT_CONTEXT")
        changed=status in ("UNCOMMITTED_UNIT_RECORDED","COMMITTED_UNIT_MISSING","RECORDED_ASSIGNMENT_DIFFERENCE")
        changed_count+=int(changed)
        row=dict(unit_id=uid,status=status,committed_assignment=deepcopy(a),recorded_assignment=deepcopy(b),
                 committed_assignment_fingerprint=None if a is None else _fingerprint(a),
                 recorded_assignment_fingerprint=None if b is None else _fingerprint(b),
                 field_differences=differences)
        unit_reviews.append(row)
        if changed:task(status,dict(unit_id=uid,unit_review_fingerprint=_fingerprint(row)))
    for change in option_diffs:task("RECONCILE_COMMITTED_OPTION_DIFFERENCE",change)
    for change in order_diffs:task("REVIEW_COMMITMENT_ORDER_DIFFERENCE",change)
    exact=(pe==experiment and pd==cohort)
    content_matches=not (option_diffs or changed_count)
    # Do not silently admit an unexplained new owner-contract hash delta.
    unexplained=not exact and content_matches and not order_diffs
    if unexplained:task("RECONCILE_UNEXPLAINED_RECORD_FINGERPRINT_DIFFERENCE",binding)
    content_matches=content_matches and not unexplained
    task("INDEPENDENT_ASSIGNMENT_REVIEW_REQUIRED",dict(binding,committed_unit_count=len(committed),recorded_unit_count=len(recorded)))
    result=dict(protocol="goal5_untrusted_recorded_matched_allocation_review_v1",**binding,
        allocation_fingerprint=proposal["allocation_fingerprint"],
        proposed_experiment_fingerprint=pe["experiment_fingerprint"],recorded_experiment_fingerprint=experiment["experiment_fingerprint"],
        recorded_design_exact=exact,assignment_content_matches=content_matches,
        committed_unit_count=len(committed),recorded_unit_count=len(recorded),
        material_unit_difference_count=changed_count,option_differences=option_diffs,order_only_differences=order_diffs,
        unit_reviews=unit_reviews,review_tasks=tasks,
        review_route=("RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES" if not content_matches else
                      "REVIEW_ASSIGNMENT_ORDER_DIFFERENCE" if not exact else "INDEPENDENT_ASSIGNMENT_REVIEW_REQUIRED"),
        assignment_authenticated=False,randomization_authenticated=False,actual_receipts_authenticated=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitations="Exact caller-supplied proposal and recorded design assertions only. Order-only differences are explicit "
                    "and never exact parity. Missing, added or changed units/options require independent reconciliation; "
                    "never relabel the recorded cohort, exclude eligible units or substitute a regenerated proposal. "
                    "Independent evidence of pre-outcome commitment chronology, eligibility, unbiased seed, real assignment, "
                    "exposure and complete outcomes is still required.")
    return dict(result,recorded_assignment_review_fingerprint=_fingerprint(result))
