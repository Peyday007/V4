"""Controlled decision-routing regressions only; no actual commercial outcomes."""
import copy
import unittest
from execution_workbench import build
from execution_workbench_decisions import challenge, criterion_task
from execution_workbench_numeric import compare
from execution_workbench_priority_value import prioritize
from execution_workbench_retention import merge_context
from execution_workbench_sources import collect
from test_execution_workbench import request
from test_execution_workbench_numeric import BASIS
from test_execution_workbench_priority_value import TIME, rows
from test_execution_workbench_sources import Reader, A, B

C = "https://three.example/terms"
D = "https://four.example/terms"
CUTOFF = "2027-01-01T00:00:00Z"
SCOPES = (("Fixture assigned equipment", "Technicians", "Assigned unit"),
          ("Fixture recurring document handling", "Operations", "Monthly handling"),
          ("Fixture licensed digital delivery", "Studio teams", "Delivery rights"))


def capture(req, tasks, bodies, *, reviewed=True):
    result = collect(req, tasks, reader=Reader(bodies))
    notes = [dict(review_id=x["review_id"], quote=bodies[x["url"]],
                  classification="SUPPORTS_CONTEXT", claim="Controlled quote",
                  decision_effect="Check independently") for x in result["review_items"]] if reviewed else []
    return dict(request=req, directives=tasks, collection=result, notes=notes,
                expected_fingerprint=result["collection_fingerprint"], recheck_by=CUTOFF)


def baseline(scope):
    req = request(*scope)
    req["focus"]["permissions"] = dict(question="Compare explicit access alternatives",
        alternatives=["Owned","Authorized brokerage"], decision="Check access before commitment")
    parent = next(x for x in build(req)["tasks"] if x["lever"]=="permissions")
    tid = parent["task_id"]
    directives = [dict(task_id=tid, alternative=a, urls=[u]) for a,u in zip(parent["alternatives"],[A,B])]
    wave = capture(req,directives,{A:"12.50 USD per eligible unit per month",B:"9.25 USD per eligible unit per month"})
    criteria = [dict(key="charge", question="Check stated charge", matched_basis="Same eligible unit and month",
                     decision_consequence="Check declared charge ceiling"),
                dict(key="time", question="Check operating time", matched_basis="Same eligible unit and month",
                     decision_consequence="Check declared time ceiling")]
    mappings = [dict(criterion="charge",alternative=x["alternative"],review_ids=[x["review_id"]],
                     scope_match="MATCHED_CONTEXT") for x in wave["collection"]["review_items"]]
    observations = [dict(criterion="charge",alternative=x["alternative"],review_id=x["review_id"],
                         basis=BASIS,value="12.50" if x["url"]==A else "9.25")
                    for x in wave["collection"]["review_items"]]
    measures = [dict(criterion=k,basis=b,baseline="Owned") for k,b in [("charge",BASIS),("time",TIME)]]
    policy = dict(objective=req["scope"]["objective"],constraints=[
        dict(criterion="charge",basis=BASIS,operator="AT_MOST",threshold="10.00"),
        dict(criterion="time",basis=TIME,operator="AT_MOST",threshold="5")])
    return [req,[wave],tid,criteria,mappings,measures,observations],policy


def mutation(scope,mode):
    args,policy = baseline(scope)
    req,waves,tid,criteria,*_ = args
    current=merge_context(req,waves)["next_request"]
    if mode=="failed_parent":
        task=tid;url=C;body=None;reviewed=True
    elif mode=="unreviewed_parent":
        task=tid;url=C;body="Controlled new unreviewed context";reviewed=False
    elif mode in ("failed_child","unreviewed_child","unmapped_child"):
        parent=next(t for t in build(current)["tasks"] if t["task_id"]==tid)
        spec=criterion_task(parent,criteria[0])
        req=dict(req,supplemental=[spec]);current=dict(current,supplemental=[spec]);args[0]=req
        task=next(t["task_id"] for t in build(current)["tasks"] if t.get("key")==spec["key"])
        url=C;body=None if mode=="failed_child" else "Controlled new child context";reviewed=mode!="unreviewed_child"
    else:raise ValueError(mode)
    waves.append(capture(current,[dict(task_id=task,alternative="Owned",urls=[url])],{url:body},reviewed=reviewed))
    return args,policy


class PendingDecisionTests(unittest.TestCase):
    def test_pending_exact_receipts_prevent_false_breach_and_deferral(self):
        for scope in SCOPES:
            for mode in ("failed_parent","unreviewed_parent","failed_child","unreviewed_child"):
                with self.subTest(scope=scope[0],mode=mode):
                    args,policy=mutation(scope,mode)
                    packet=prioritize(*args,policy);r=rows(packet)
                    charge=r["charge","Owned"]
                    self.assertEqual(charge["constraint_tests"][0]["status"],"UNKNOWN")
                    self.assertNotEqual(charge["route"],"VERIFY_CONDITIONAL_BLOCKER")
                    self.assertNotEqual(r["time","Owned"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
                    dc=packet["numeric_comparison"]["decision_challenge"]
                    cell=next(c for c in dc["cells"] if c["alternative"]=="Owned" and c["criterion"]["key"]=="charge")
                    self.assertEqual(cell["status"],"PENDING_RETAINED_SOURCE_CONTEXT")
                    self.assertEqual([x["url"] for x in cell["pending_source_context"]],[C])
                    self.assertIn(cell,dc["remaining_research"])
                    self.assertNotIn(cell,dc["independent_review_queue"])
                    self.assertEqual(r["charge","Authorized brokerage"]["route"],"REVIEW_CONDITIONAL_SATISFACTION")
                    self.assertFalse(packet["execution_authorized"])
                    self.assertEqual(packet["numeric_comparison"]["comparisons"][0]["differences"],[])

    def test_unmapped_exact_child_is_not_independent_review_ready(self):
        for scope in SCOPES:
            args,policy=mutation(scope,"unmapped_child")
            dc=challenge(*args[:5])
            cell=next(c for c in dc["cells"] if c["alternative"]=="Owned" and c["criterion"]["key"]=="charge")
            self.assertEqual(cell["status"],"UNMAPPED_ACTIVE_CHILD_CONTEXT")
            self.assertEqual(len(cell["available_child_review_ids"]),1)
            self.assertIn(cell,dc["remaining_research"])
            self.assertNotIn(cell,dc["independent_review_queue"])
            self.assertEqual(rows(prioritize(*args,policy))["charge","Owned"]["route"],"MAP_RETAINED_CRITERION_CONTEXT")

    def test_clean_baseline_and_unrelated_pending_source_remain_usable(self):
        for scope in SCOPES:
            args,policy=baseline(scope)
            clean=prioritize(*args,policy);r=rows(clean)
            self.assertEqual(r["charge","Owned"]["route"],"VERIFY_CONDITIONAL_BLOCKER")
            self.assertEqual(r["time","Owned"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
            req,waves,*_=args
            current=merge_context(req,waves)["next_request"]
            other=next(t["task_id"] for t in build(current)["next_tasks"] if t["lever"]=="buyer")
            waves.append(capture(current,[dict(task_id=other,alternative=None,urls=[D])],{D:None}))
            changed=prioritize(*args,policy)
            self.assertEqual([(k,v["route"]) for k,v in rows(changed).items()],[(k,v["route"]) for k,v in r.items()])
            self.assertEqual(changed["numeric_comparison"]["comparisons"],clean["numeric_comparison"]["comparisons"])
            self.assertFalse(changed["execution_authorized"])


if __name__=="__main__":unittest.main()
