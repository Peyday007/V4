"""Controlled source-quote fixtures, not commercial recommendations."""
import copy
import unittest
from test_execution_workbench_numeric import case,BASIS

TIME={"unit":"minutes","currency":None,"denominator":"per eligible unit","period":"per month"}

def fixture():
    args=list(case())
    args[3].append(dict(key="time",question="Check operating time",matched_basis="Same eligible unit and month",
                        decision_consequence="Check the declared time ceiling"))
    args[5].append(dict(criterion="time",basis=TIME,baseline="Owned"))
    policy={"objective":args[0]["scope"]["objective"],"constraints":[
        dict(criterion="charge",basis=BASIS,operator="AT_MOST",threshold="10.00"),
        dict(criterion="time",basis=TIME,operator="AT_MOST",threshold="5")]}
    return args,policy

def rows(result):
    return {(r["criterion"]["key"],r["alternative"]):r for r in result["queue"]}

class DecisionValueTests(unittest.TestCase):
    def test_other_unknown_cannot_reverse_conditional_breach_but_remains_open(self):
        from execution_workbench_priority_value import prioritize
        args,policy=fixture()
        result=prioritize(*args,policy)
        r=rows(result)
        self.assertEqual(r["charge","Owned"]["route"],"VERIFY_CONDITIONAL_BLOCKER")
        self.assertEqual(r["time","Owned"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
        self.assertEqual(r["time","Authorized brokerage"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertEqual(len(r),4)
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["independent_review_authenticated"])
        self.assertIsNone(result["selected_alternative"])
        self.assertEqual(result["all_execution_tasks"],result["numeric_comparison"]["decision_challenge"]["all_execution_tasks"])

    def test_stale_or_contrary_blocker_never_suppresses_unknown(self):
        from execution_workbench_priority_value import prioritize
        for mode in ("stale","counterevidence","changed_threshold"):
            args,policy=fixture()
            if mode=="stale":args[0]=dict(args[0],as_of="2027-02-01T00:00:00Z")
            if mode=="counterevidence":
                w=copy.deepcopy(args[1][0]);w["notes"][0]["classification"]="CONTRADICTS";args[1].append(w)
            if mode=="changed_threshold":policy["constraints"][0]["threshold"]="12.50"
            with self.subTest(mode=mode):
                r=rows(prioritize(*args,policy))
                self.assertNotEqual(r["time","Owned"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
                self.assertNotEqual(r["charge","Owned"]["route"],"VERIFY_CONDITIONAL_BLOCKER")

    def test_other_alternative_missing_still_routes_local_quote_conditionally(self):
        from execution_workbench_priority_value import prioritize
        args,policy=fixture()
        # Retain only exact first captured source, not a fabricated result.
        from test_execution_workbench_retention import wave
        req=args[0];ds=args[1][0]["directives"]
        from test_execution_workbench_sources import Reader,A
        from execution_workbench_sources import collect
        c=collect(req,ds[:1],reader=Reader({A:"12.50 USD per eligible unit per month"}))
        x=c["review_items"][0]
        w=dict(request=req,directives=ds[:1],collection=c,notes=[dict(review_id=x["review_id"],
          quote="12.50 USD per eligible unit per month",classification="SUPPORTS_CONTEXT",claim="Fixture",decision_effect="Verify")],
          expected_fingerprint=c["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z")
        args[1]=[w]
        args[4]=[dict(args[4][0],alternative=x["alternative"],review_ids=[x["review_id"]])]
        args[6]=[dict(args[6][0],alternative=x["alternative"],review_id=x["review_id"],value="12.50")]
        result=prioritize(*args,policy)
        r=rows(result)
        self.assertEqual(r["charge","Owned"]["route"],"VERIFY_CONDITIONAL_BLOCKER")
        self.assertEqual(r["charge","Authorized brokerage"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertEqual(result["numeric_comparison"]["comparisons"][0]["differences"],[])

    def test_no_history_queue_and_invalid_policy(self):
        from execution_workbench_priority_value import prioritize
        args,policy=fixture();args[1]=[];args[4]=[];args[6]=[]
        r=prioritize(*args,policy)
        self.assertEqual({x["route"] for x in r["queue"]},{"RETRIEVE_DECISIVE_CONTEXT"})
        self.assertEqual(len(r["queue"]),4)
        for bad in (dict(policy,objective="Different objective"),
                    dict(policy,constraints=[dict(policy["constraints"][0],basis=dict(BASIS,currency="EUR"))]),
                    dict(policy,constraints=[dict(policy["constraints"][0],threshold=10.0)]),
                    dict(policy,constraints=[policy["constraints"][0],dict(policy["constraints"][0],operator="AT_LEAST",threshold="11")])):
            with self.assertRaises(ValueError):prioritize(*args,bad)

    def test_unconstrained_criterion_is_not_declared_irrelevant_and_cli(self):
        from execution_workbench_cli import dispatch
        args,policy=fixture();policy["constraints"]=policy["constraints"][:1]
        fields=("request","waves","task_id","criteria","mappings","measures","observations")
        r=rows(dispatch(dict(operation="prioritize_decision",**dict(zip(fields,args)),policy=policy)))
        self.assertEqual(r["time","Owned"]["route"],"RETRIEVE_UNSPECIFIED_CONTEXT")
        self.assertFalse(r["time","Owned"]["conditionally_nondecisive"])

    def test_unreported_second_exact_quote_does_not_defer(self):
        from execution_workbench_priority_value import prioritize
        args,policy=fixture()
        args[0:7]=list(case(a="12.50 USD per eligible unit per month or 8.50 USD per eligible unit per month"))
        args[3].append(dict(key="time",question="Check time",matched_basis="Same unit and month",decision_consequence="Time limit"))
        args[5].append(dict(criterion="time",basis=TIME,baseline="Owned"))
        r=rows(prioritize(*args,policy))
        self.assertEqual(r["charge","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")
        self.assertEqual(r["time","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")

    def test_explicit_protected_numeric_requirement_is_never_deferred(self):
        from execution_workbench_priority_value import prioritize
        from execution_workbench_priority_round import prepare_priority
        args,policy=fixture()
        # The caller explicitly identifies a locally required numerical
        # operating limit; no model infers law from a question string.
        args[3][1]["question"]="Verify mandated operating limit"
        policy["nondeferrable_criteria"]=["time"]
        result=prioritize(*args,policy)
        self.assertEqual(rows(result)["time","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertTrue(rows(result)["time","Owned"]["nondeferrable"])
        self.assertEqual(prepare_priority(*args,policy)["query_deferrals"],[])
        self.assertFalse(result["execution_authorized"])
        for bad in (["not_defined"],["time","time"],"time"):
            with self.assertRaises(ValueError):
                prioritize(*args,dict(policy,nondeferrable_criteria=bad))

    def test_other_breach_does_not_defer_known_conflicting_values(self):
        from execution_workbench_priority_value import prioritize
        from execution_workbench_sources import collect
        from test_execution_workbench_sources import Reader,A,B
        args,policy=fixture()
        r,w,tid,criteria,mappings,measures,obs=args
        # Exact competing quotes on another criterion must stay visible for
        # resolution, even when the known cash term conditionally breaches.
        body={A:"12.50 USD per eligible unit per month; 3 minutes per eligible unit per month or 7 minutes per eligible unit per month",
              B:"9.25 USD per eligible unit per month"}
        d=w[0]["directives"];c=collect(r,d,reader=Reader(body))
        notes=[dict(review_id=i["review_id"],quote=body[i["url"]],classification="SUPPORTS_CONTEXT",claim="Fixture",decision_effect="Verify")
               for i in c["review_items"]]
        args[1]=[dict(request=r,directives=d,collection=c,notes=notes,expected_fingerprint=c["collection_fingerprint"],recheck_by=w[0]["recheck_by"])]
        for i,item in enumerate(c["review_items"]):
            args[4][i]["review_ids"]=[item["review_id"]];args[6][i]["review_id"]=item["review_id"]
        first=c["review_items"][0]
        args[4].append(dict(criterion="time",alternative="Owned",review_ids=[first["review_id"]],scope_match="MATCHED_CONTEXT"))
        args[6].append(dict(criterion="time",alternative="Owned",review_id=first["review_id"],basis=TIME,value="3"))
        result=rows(prioritize(*args,policy))
        self.assertEqual(result["charge","Owned"]["route"],"VERIFY_CONDITIONAL_BLOCKER")
        self.assertEqual(result["time","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")
