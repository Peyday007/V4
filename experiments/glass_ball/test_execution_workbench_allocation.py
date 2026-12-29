"""Synthetic pre-outcome allocation proposal controls; no actual assignments."""
import copy
import hashlib
import hmac
import unittest

from execution_intelligence import _fingerprint
from test_execution_workbench_cohort import fixture, END, START
from execution_workbench_cohort import validate_design, compare

SEED="13"*32
DIGEST=hashlib.sha256(bytes.fromhex(SEED)).hexdigest()


def inputs(n=2):
    packet,experiment,options,rows=fixture()
    exp_options={k:experiment[k] for k in ("lever","control","variant","starts_at","closes_at")}
    roster=[{k:v for k,v in r.items() if k!="arm"} for r in options.pop("assignments")]
    # Caller-supplied synthetic IDs, not discovered or real buyer identities.
    roster=[dict(roster[0],unit_id=f"fixture-{i}-{side}",match_id=f"pair-{i}",
                 eligibility_receipt_ids=[f"eligible-{i}-{side}"]) for i in range(n) for side in ("a","b")]
    return packet,exp_options,options,roster


class AllocationTests(unittest.TestCase):
    def test_reproducible_balanced_exact_commit_reveal_and_compatible_comparison(self):
        from execution_workbench_allocation import prepare, reveal
        from execution_workbench_cli import dispatch
        for n in (1,3,9):
            with self.subTest(n=n):
                p,e,o,r=inputs(n)
                c=prepare(p,e,o,r,DIGEST)
                self.assertEqual(c,prepare(p,e,o,r[::-1],DIGEST))
                self.assertNotIn(SEED,str(c))
                a=reveal(p,c,SEED,c["commitment_fingerprint"])
                self.assertEqual(a,reveal(p,copy.deepcopy(c),SEED,c["commitment_fingerprint"]))
                self.assertEqual(a["commitment_fingerprint"],c["commitment_fingerprint"])
                self.assertEqual(a["experiment"],validate_design_return_experiment(p,a))
                pairs={x["match_id"]:[] for x in r}
                for row in a["design"]["assignments"]:pairs[row["match_id"]].append(row)
                for mid,units in pairs.items():
                    units=sorted(units,key=lambda x:x["unit_id"])
                    # Independent HMAC over documented domain and exact commitment + match.
                    key=(b"goal5-paired-allocation-v1\0"+c["commitment_fingerprint"].encode()+b"\0"+mid.encode())
                    bit=hmac.digest(bytes.fromhex(SEED),key,"sha256")[0]&1
                    self.assertEqual(units[bit]["arm"],"control")
                    self.assertEqual({x["arm"] for x in units},{"variant","control"})
                self.assertEqual(len(a["experiment"]["assigned"]["control"]),n)
                self.assertEqual(len(a["experiment"]["assigned"]["variant"]),n)
                self.assertFalse(a["assignment_authenticated"])
                self.assertFalse(a["randomization_authenticated"])
                self.assertFalse(a["execution_authorized"])
                self.assertEqual(dispatch(dict(operation="prepare_matched_allocation",packet=p,
                    experiment_options=e,cohort_options=o,eligible_roster=r,seed_commitment_sha256=DIGEST)),c)
                self.assertEqual(dispatch(dict(operation="reveal_matched_allocation",packet=p,
                    commitment=c,seed_hex=SEED,expected_commitment_fingerprint=c["commitment_fingerprint"])),a)
                rows=[dict(fixture()[3][0],unit_id=x["unit_id"],arm=x["arm"],
                           receipt_ids=["out-"+x["unit_id"]]) for x in a["design"]["assignments"]]
                out=compare(p,a["experiment"],a["design"],rows,observed_through=END,include_paired_diagnostics=True)
                self.assertEqual(out["paired_diagnostics"]["pair_count"],n)
                self.assertFalse(out["best_proven"])

    def test_fail_closed_on_invalid_roster_commitment_scope_and_seed(self):
        from execution_workbench_allocation import prepare,reveal
        p,e,o,r=inputs(3);c=prepare(p,e,o,r,DIGEST)
        for bad in (r[:-1],[*r,r[0]], [dict(r[0],arm="variant"),*r[1:]],
                    [dict(r[0],eligible=False),*r[1:]], [dict(r[0],eligibility_checked_at=START),*r[1:]],
                    [dict(r[0],eligibility_receipt_ids=r[1]["eligibility_receipt_ids"]),*r[1:]],
                    [dict(r[0],matched_basis="Different"),*r[1:]],
                    [dict(r[0],outcome="PAID"),*r[1:]]):
            with self.assertRaises(ValueError):prepare(p,e,o,bad,DIGEST)
        for invalid in ("0"*63,"GG"*32,DIGEST.upper(),None):
            with self.assertRaises(ValueError):prepare(p,e,o,r,invalid)
        for bad in ("01"*32,SEED[:-1],SEED.upper()+"A",None):
            with self.assertRaises(ValueError):reveal(p,c,bad,c["commitment_fingerprint"])
        # A different valid packet may not accept the exact old commitment.
        from execution_intelligence import research_packet
        from test_execution_workbench import scope
        foreign=research_packet(scope("Other fixture","Fixture buyer","Other offer"))
        with self.assertRaises(ValueError):reveal(foreign,c,SEED,c["commitment_fingerprint"])
        for field,value in (("execution_authorized",True),("seed_commitment_sha256","00"*32),
                            ("eligible_roster",r[:-1]),("commitment_fingerprint","0"*64)):
            changed=dict(c,**{field:value})
            with self.assertRaises(ValueError):reveal(p,changed,SEED,c["commitment_fingerprint"])
        # Even a fully regenerated self-consistent alternate intent may not replace the retained expected digest.
        changed=prepare(p,dict(e,variant="Alternate"),o,r,DIGEST)
        with self.assertRaises(ValueError):reveal(p,changed,SEED,c["commitment_fingerprint"])
        for bad in ("0"*64,"0"*63,None):
            with self.assertRaises(ValueError):reveal(p,c,SEED,bad)
        with self.assertRaises(ValueError):prepare(p,dict(e,assigned={"control":["x"],"variant":["y"]}),o,r,DIGEST)
        with self.assertRaises(ValueError):prepare(p,e,dict(o,assignments=[]),r,DIGEST)

    def test_explicit_options_bound_and_changes_do_not_mutate_proposal(self):
        from execution_workbench_allocation import prepare,reveal
        p,e,o,r=inputs(3)
        o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
        o["guardrails"]=[dict(metric="human_minutes",maximum_regression_per_eligible="2")]
        c=prepare(p,e,o,r,DIGEST);original=copy.deepcopy(c)
        a=reveal(p,c,SEED,c["commitment_fingerprint"])
        self.assertEqual(a["design"]["conversion_basis"],"GROSS_CUSTOMER_PAYMENT")
        self.assertEqual(a["design"]["guardrails"],o["guardrails"])
        self.assertEqual(c,original)
        a["design"]["assignments"][0]["eligibility_receipt_ids"].append("mutated")
        self.assertEqual(c,original)
        r[0]["eligibility_receipt_ids"].append("extra")
        self.assertEqual(c,original)
        for options in (dict(e,variant="C"),dict(e,closes_at="2027-01-03T13:00:00Z")):
            updated=prepare(p,options,o,r,DIGEST)
            self.assertNotEqual(updated["commitment_fingerprint"],c["commitment_fingerprint"])


def validate_design_return_experiment(packet,a):
    validate_design(packet,a["experiment"],a["design"])
    return a["experiment"]
