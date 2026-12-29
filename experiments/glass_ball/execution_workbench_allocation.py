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
