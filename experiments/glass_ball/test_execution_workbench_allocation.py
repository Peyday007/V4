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


def recorded(packet,proposal,*,assignments=None,experiment_changes=None,design_changes=None,reverse=False):
    from execution_intelligence import experiment_packet
    from execution_workbench_cohort import DESIGN_KEYS,design
    exp=proposal["experiment"];co=proposal["design"]
    assignments=copy.deepcopy(co["assignments"] if assignments is None else assignments)
    if reverse:assignments.reverse()
    assigned={arm:[a["unit_id"] for a in assignments if a["arm"]==arm] for arm in ("control","variant")}
    eo={k:exp[k] for k in ("lever","control","variant","starts_at","closes_at")}
    eo.update(experiment_changes or {})
    actual_exp=experiment_packet(packet,**eo,assigned=assigned)
    co_opts={k:co[k] for k in (*DESIGN_KEYS,"guardrails","conversion_basis") if k in co and k!="assignments"}
    co_opts.update(design_changes or {})
    return actual_exp,design(packet,actual_exp,assignments=assignments,**co_opts)


class RecordedAllocationReviewTests(unittest.TestCase):
    def case(self,n=3):
        from execution_workbench_allocation import prepare,reveal
        p,e,o,r=inputs(n);o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
        o["guardrails"]=[dict(metric="human_minutes",maximum_regression_per_eligible="2"),
                         dict(metric="paid_conversion",maximum_regression_per_eligible="0.1")]
        c=prepare(p,e,o,r,DIGEST);a=reveal(p,c,SEED,c["commitment_fingerprint"])
        return p,c,a

    def test_exact_and_order_only_recorded_assignment_are_distinct_and_untrusted(self):
        from execution_workbench_allocation import review_recorded_assignment
        from execution_workbench_cli import dispatch
        p,c,a=self.case()
        args=(p,c,SEED,c["commitment_fingerprint"])
        exact=review_recorded_assignment(*args,a["experiment"],a["design"])
        self.assertTrue(exact["recorded_design_exact"])
        self.assertTrue(exact["assignment_content_matches"])
        self.assertEqual(exact["review_route"],"INDEPENDENT_ASSIGNMENT_REVIEW_REQUIRED")
        self.assertFalse(exact["assignment_authenticated"])
        self.assertFalse(exact["randomization_authenticated"])
        self.assertFalse(exact["execution_authorized"])
        rev=recorded(p,a,reverse=True,design_changes={"guardrails":a["design"]["guardrails"][::-1]})
        order=review_recorded_assignment(*args,*rev)
        self.assertFalse(order["recorded_design_exact"])
        self.assertTrue(order["assignment_content_matches"])
        self.assertEqual(order["review_route"],"REVIEW_ASSIGNMENT_ORDER_DIFFERENCE")
        self.assertEqual(order["material_unit_difference_count"],0)
        self.assertTrue(order["order_only_differences"])
        self.assertEqual(order["committed_unit_count"],6)
        self.assertEqual(order["recorded_unit_count"],6)
        self.assertEqual(dispatch(dict(operation="review_matched_allocation",packet=p,commitment=c,seed_hex=SEED,
            expected_commitment_fingerprint=c["commitment_fingerprint"],experiment=rev[0],design=rev[1])),order)

    def test_arm_switch_removed_added_pair_and_option_differences_are_never_reassigned(self):
        from execution_workbench_allocation import review_recorded_assignment
        p,c,a=self.case()
        args=(p,c,SEED,c["commitment_fingerprint"])
        changed=copy.deepcopy(a["design"]["assignments"])
        for row in changed[:2]:row["arm"]="variant" if row["arm"]=="control" else "control"
        omitted=changed.pop(2)
        changed.append(dict(omitted,unit_id="replacement",eligibility_receipt_ids=["new-ref"]))
        changed[2]["eligibility_receipt_ids"]=["recorded-ref"]
        act=recorded(p,a,assignments=changed,experiment_changes={"variant":"Changed"},
                     design_changes={"minimum_effect":"3.00","assignment_receipt_id":"recorded-assignment"})
        before=copy.deepcopy(act)
        r=review_recorded_assignment(*args,*act)
        self.assertEqual(r["review_route"],"RECONCILE_RECORDED_ASSIGNMENT_DIFFERENCES")
        self.assertFalse(r["assignment_content_matches"])
        self.assertEqual(r["committed_unit_count"],6)
        self.assertEqual(r["recorded_unit_count"],6)
        by={x["unit_id"]:x for x in r["unit_reviews"]}
        self.assertEqual(by[omitted["unit_id"]]["status"],"COMMITTED_UNIT_MISSING")
        self.assertEqual(by["replacement"]["status"],"UNCOMMITTED_UNIT_RECORDED")
        for u in changed[:2]:
            item=by[u["unit_id"]]
            self.assertEqual(item["status"],"RECORDED_ASSIGNMENT_DIFFERENCE")
            self.assertIn("arm",{x["field"] for x in item["field_differences"]})
            self.assertNotEqual(item["committed_assignment"]["arm"],item["recorded_assignment"]["arm"])
        self.assertEqual({x["field"] for x in r["option_differences"]},{"variant","minimum_effect","assignment_receipt_id"})
        self.assertEqual(r["material_unit_difference_count"],5)
        self.assertEqual(act,before)
        self.assertFalse(r["best_proven"])
        self.assertFalse(r["actual_receipts_authenticated"])

    def test_pair_basis_window_and_eligibility_reference_order_remain_visible(self):
        from execution_workbench_allocation import prepare,reveal,review_recorded_assignment
        p,e,o,roster=inputs(2)
        roster[0]["eligibility_receipt_ids"].append("second-reference")
        c=prepare(p,e,o,roster,DIGEST);a=reveal(p,c,SEED,c["commitment_fingerprint"])
        args=(p,c,SEED,c["commitment_fingerprint"])
        changed=copy.deepcopy(a["design"]["assignments"])
        row=next(x for x in changed if len(x["eligibility_receipt_ids"])==2)
        row["eligibility_receipt_ids"].reverse()
        site=recorded(p,a,assignments=changed)
        order=review_recorded_assignment(*args,*site)
        self.assertTrue(order["assignment_content_matches"])
        self.assertEqual(order["review_route"],"REVIEW_ASSIGNMENT_ORDER_DIFFERENCE")
        changed[0]["matched_basis"]="Different match"
        changed[1]["matched_basis"]="Different match"
        act=recorded(p,a,assignments=changed,
                     experiment_changes={"closes_at":"2027-01-03T13:00:00Z"},
                     design_changes={"locked_at":"2026-12-25T12:01:00Z"})
        result=review_recorded_assignment(*args,*act)
        self.assertEqual(result["material_unit_difference_count"],2)
        self.assertEqual({x["field"] for x in result["option_differences"]},{"closes_at","locked_at"})
        self.assertTrue(any(x["field"]=="eligibility_receipt_ids" for x in result["order_only_differences"]))

    def test_population_size_and_changed_pairings_are_reported_not_normalized(self):
        from execution_workbench_allocation import review_recorded_assignment
        p,c,a=self.case()
        args=(p,c,SEED,c["commitment_fingerprint"])
        orig=a["design"]["assignments"]
        shortened=recorded(p,a,assignments=orig[:-2],design_changes={"guardrails":None})
        r=review_recorded_assignment(*args,*shortened)
        self.assertEqual((r["committed_unit_count"],r["recorded_unit_count"]),(6,4))
        self.assertEqual(r["material_unit_difference_count"],2)
        self.assertEqual(sum(u["status"]=="COMMITTED_UNIT_MISSING" for u in r["unit_reviews"]),2)
        guard=next(x for x in r["option_differences"] if x["field"]=="guardrails")
        self.assertTrue(guard["committed_present"])
        self.assertFalse(guard["recorded_present"])
        changed=copy.deepcopy(orig)
        variants=[x for x in changed if x["arm"]=="variant"]
        variants[0]["match_id"],variants[1]["match_id"]=variants[1]["match_id"],variants[0]["match_id"]
        remapped=review_recorded_assignment(*args,*recorded(p,a,assignments=changed))
        self.assertEqual(remapped["material_unit_difference_count"],2)
        self.assertTrue(all(any(d["field"]=="match_id" for d in u["field_differences"]) for u in remapped["unit_reviews"] if u["status"]=="RECORDED_ASSIGNMENT_DIFFERENCE"))
        self.assertFalse(remapped["assignment_content_matches"])

    def test_review_rejects_forged_recorded_design_or_unretained_commitment(self):
        from execution_workbench_allocation import review_recorded_assignment
        p,c,a=self.case()
        forged=copy.deepcopy(a["design"]);forged["assignments"][0]["arm"]="foreign"
        with self.assertRaises(ValueError):review_recorded_assignment(p,c,SEED,c["commitment_fingerprint"],a["experiment"],forged)
        with self.assertRaises(ValueError):review_recorded_assignment(p,c,SEED,"0"*64,a["experiment"],a["design"])
        with self.assertRaises(ValueError):review_recorded_assignment(p,c,"00"*32,c["commitment_fingerprint"],a["experiment"],a["design"])
