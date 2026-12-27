"""Held-out synthetic conflict routing. No external sources or decisions."""
import unittest
from execution_workbench_bounded_query_benchmark import fixture
from execution_workbench import build
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from test_execution_workbench_query_progress import Transport,notes

POLICY="FOCUS_EXACT_RETAINED_CONFLICT"
ALTS=["Supported-One","Supported-Two","Disputed","Unexamined-One","Unexamined-Two"]
BUDGET=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
CUT="2027-01-04T12:00:00Z"
# New controlled cases: distinct decision levers/mechanisms, same deliberate
# adverse-evidence topology to isolate the scheduling policy.
CASES=(
    ("Fixture parts return consolidation","Warehouse team","Return handling",["fulfillment"]),
    ("Fixture paid workshop scheduling","Course operator","Seat booking",["payment"]),
    ("Fixture data export service","Data team","Export setup",["permissions"]),
    ("Fixture contract translation","Small publisher","Language review",["price"]),
)

def setup(case,policy=False):
    q,_,_=fixture(case)
    q["as_of"]="2027-01-04T09:00:00Z"
    q["supplemental"]=q["supplemental"][:1]
    q["supplemental"][0]["alternatives"]=ALTS[:]
    if policy:q["conflict_policy"]=POLICY
    t=next(t for t in build(q)["tasks"] if t.get("key")=="check_0")
    anchors=[dict(task_id=t["task_id"],alternative=a,scope_anchor=q["scope"]["business"],alternative_anchor=a,intent="Terms") for a in ALTS]
    skip=[dict(task_id=x["task_id"],alternative=a) for x in build(q)["tasks"] if x["task_id"]!=t["task_id"] for a in x["alternatives"] or [None]]
    options=dict(BUDGET,max_queries=3,anchors=anchors,defer_associations=skip,query_policy="ORDERED",lead_policy="BOUNDED_PRIORITY_COVERAGE")
    transport=Transport();r=start(q,[],[],**options,search_reader=transport,source_reader=transport)
    n=notes(r)
    byid={x["review_id"]:x["alternative"] for x in r["collection"]["review_items"]}
    assert set(byid.values())==set(ALTS[:3]),byid
    for x in n:
        if byid[x["review_id"]]==ALTS[2]:x["classification"]="CONTRADICTS"
    out=complete(r,n,recheck_by=CUT)
    return dict(out["next_request"],as_of="2027-01-04T10:00:00Z"),out["waves"],r,options,t["task_id"]

def run(case,policy):
    q,h,r,o,tid=setup(case,policy)
    p=prepare_query_progress(q,h,[r],**BUDGET)
    assert p["next_action"]=="IMPORT_EXACT_SEARCH_RESULT",p["next_action"]
    t=Transport(); rr=start_query_progress(q,h,[r],**BUDGET,expected_fingerprint=p["progress_fingerprint"],search_reader=t,source_reader=t)
    actual={x["alternative"] for x in rr["collection"]["review_items"]}
    out=complete(rr,notes(rr),recheck_by=CUT)
    route=next(x["route"] for x in out["workbench"]["next_tasks"] if x["task_id"]==tid)
    assert route=="RESOLVE_CONFLICT" and not out["execution_authorized"]
    return q,h,r,o,tid,p,rr,t,actual,out

class ConflictFocusTests(unittest.TestCase):
    def test_held_out_cases(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                q,h,r,o,tid,p,rr,t,actual,out=run(case,True)
                self.assertEqual(actual,set(ALTS[2:4]))
                self.assertEqual({a["alternative"] for a in p["temporarily_reused_anchors"]},set(ALTS[:2]))
                self.assertEqual(len(out["waves"]),2)
                self.assertEqual(run(case,False)[8],set(ALTS[:2]))
                # Competent operator manually chooses exact unresolved choices.
                # It uses same literal anchors and validated existing captures.
                manual=Transport()
                opts=dict(o,**BUDGET); opts["query_policy"]="BOUNDED_PRIORITY_TASK_COVERAGE"
                opts["anchors"]=[a for a in o["anchors"] if a["alternative"] not in ALTS[:2]]
                opts["defer_associations"]=o["defer_associations"]+[dict(task_id=tid,alternative=a) for a in ALTS[:2]]
                ref=start(q,h,[],**opts,search_reader=manual,source_reader=manual)
                self.assertEqual({x["alternative"] for x in ref["collection"]["review_items"]},actual)
                self.assertEqual(t.searches,manual.searches)
                self.assertEqual(t.reads,manual.reads)
    def test_unattributed_conflict_never_reused(self):
        q,h,r,o,tid=setup(CASES[0],True)
        q["findings"].append(dict(task_id=tid,status="CONFLICT",source_ids=["unattributed"],summary="Independent unresolved issue",valid_until=CUT))
        p=prepare_query_progress(q,h,[r],**BUDGET)
        self.assertEqual(p["temporarily_reused_anchors"],[])
    def test_explicit_new_anchor_remains_eligible(self):
        q,h,r,o,tid=setup(CASES[0],True)
        opts=dict(o,**BUDGET)
        t=Transport(); rr=start(q,h,[],**opts,search_reader=t,source_reader=t)
        self.assertEqual({x["alternative"] for x in rr["collection"]["review_items"]},set(ALTS[:2]))
    def test_changed_and_nonpositive_sources_never_hidden(self):
        q,h,r,o,tid=setup(CASES[0],True)
        for label,body,expected in [
                ("PARTIAL","Controlled fixture text for independent review.",{ALTS[1]}),
                ("UNKNOWN","Controlled fixture text for independent review.",{ALTS[1]}),
                ("CONTRADICTS","Controlled fixture text for independent review.",{ALTS[1]}),
                ("SUPPORTS_CONTEXT","Changed body at original URL",set())]:
            with self.subTest(label=label,body=body):
                from test_execution_workbench_query_progress import PAGE
                direct=[dict(task_id=tid,alternative=ALTS[0],urls=[PAGE])]
                f=start(q,[],direct,max_queries=0,anchors=[],max_urls_per_association=1,max_unique_urls=1,source_reader=Transport(body))
                new=complete(f,notes(f,label=label),recheck_by=CUT)
                p=prepare_query_progress(q,h+new["waves"],[r],**BUDGET)
                self.assertEqual({a["alternative"] for a in p["temporarily_reused_anchors"]},expected)
                self.assertFalse(p["execution_authorized"])
    def test_expiry_and_pending_are_not_overridden(self):
        q,h,r,o,tid=setup(CASES[0],True)
        expired=dict(q,as_of="2027-01-04T13:00:00Z")
        p=prepare_query_progress(expired,h,[r],**BUDGET)
        self.assertEqual(p["temporarily_reused_anchors"],[])
        from test_execution_workbench_query_progress import PAGE
        f=start(q,[],[dict(task_id=tid,alternative=ALTS[0],urls=[PAGE])],max_queries=0,
            anchors=[],max_urls_per_association=1,max_unique_urls=1,source_reader=Transport("New pending body"))
        new=complete(f,[],recheck_by=CUT)
        p=prepare_query_progress(q,h+new["waves"],[r],**BUDGET)
        self.assertEqual(p["temporarily_reused_anchors"],[])
        self.assertIn(p["next_action"],{"START_EXACT_RETAINED_REVIEW_ROUND","REVIEW_PRIOR_LEAD_BLOCKERS"})
    def test_default_remains_exact(self):
        self.assertEqual(run(CASES[0],False)[8],set(ALTS[:2]))

if __name__=="__main__":unittest.main()
