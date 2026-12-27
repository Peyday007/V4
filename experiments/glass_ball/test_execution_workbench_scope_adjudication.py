"""Exact per-quote scope disposition on controlled fixtures, never actual claims."""
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_decisions import challenge,map_parent_counterevidence_context
from execution_workbench_retention import merge_context
from test_execution_workbench import request
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_sources import A,B

C="https://fixture.example/other-basis"
D="https://fixture.example/matched-counterevidence"
CASES=(
    ("Fixture shared equipment access","Dispatch team","Timed access","permissions"),
    ("Fixture recurring invoice conversion","Accounts team","Record conversion","payment"),
    ("Fixture specialist inspection intake","Inspection team","Appointment intake","fulfillment"),
    ("Fixture course seat allocation","Class operator","Seat allocation","price"),
)

def fixture(case):
    business,buyer,offer,lever=case
    q=request(business,buyer,offer)
    q["supplemental"]=[dict(key="comparison",lever=lever,priority="BLOCKING",depends_on=[],
        question="Compare exact operating scope and limit",alternatives=["Alternative A","Alternative B"],
        decision="Check the supplied constraint",evidence_needed="Same unit and service window")]
    task=next(t for t in build(q)["tasks"] if t.get("key")=="comparison")
    tid=task["task_id"]
    w=capture(q,[dict(task_id=tid,alternative=a,urls=[u]) for a,u in zip(task["alternatives"],[A,B])],
              {A:"Fixture matched positive charge and operating limit",B:"Fixture matched positive charge and operating limit"})
    cur=merge_context(q,[w])["next_request"]
    contrary=capture(cur,[dict(task_id=tid,alternative="Alternative A",urls=[C,D])],
        {C:"Fixture contrary on another unit",D:"Fixture contrary on matched operating window"})
    for n in contrary["notes"]:n["classification"]="CONTRADICTS"
    criteria=[dict(key="unit",question="Check unit charge",matched_basis="Same eligible unit",
                 decision_consequence="Compare charge ceiling"),
              dict(key="window",question="Check service window",matched_basis="Same service window",
                 decision_consequence="Compare operating deadline")]
    mappings=[dict(criterion=c["key"],alternative=x["alternative"],review_ids=[x["review_id"]],scope_match="MATCHED_CONTEXT")
        for c in criteria for x in w["collection"]["review_items"]]
    return q,[w,contrary],tid,criteria,mappings

def assess(worksheet):
    out=[]
    for c in worksheet["cells"]:
        for e in c["scope_records"]:
            note=e["note"]
            state="MATCHED_CONTEXT"
            if note["url"]==C or (note["url"]==D and c["criterion"]["key"]=="unit"):
                state="MISMATCH"
            out.append(dict(assessment_id=e["assessment_id"],scope_match=state,
                            reason="Explicit controlled scope disposition"))
    return out

def legacy(args):
    p=challenge(*args)
    evidence={n["review_id"]:n for n in p["active_counterevidence"]}
    values=[]
    for c in p["cells"]:
        for rid in c.get("unmapped_parent_counterevidence_ids",[]):
            n=evidence[rid]
            state="MISMATCH" if n["url"]==C or (n["url"]==D and c["criterion"]["key"]=="unit") else "MATCHED_CONTEXT"
            values.append(dict(cell_id=c["cell_id"],review_id=rid,scope_match=state))
    return map_parent_counterevidence_context(*args,values)

class ScopeAdjudicationTests(unittest.TestCase):
    def test_mixed_scope_precise_route(self):
        from execution_workbench_scope_adjudication import prepare_scope_adjudication
        for case in CASES:
            with self.subTest(case=case[0]):
                args=fixture(case);old=legacy(args)
                self.assertEqual(len(old["assessment_conflicts"]),2)
                before=prepare_scope_adjudication(*args,[])
                mapped=prepare_scope_adjudication(*args,assess(before))
                cells={(c["criterion"]["key"],c["alternative"]):c for c in mapped["cells"]}
                unit=cells["unit","Alternative A"];window=cells["window","Alternative A"]
                self.assertEqual(unit["route"],"INDEPENDENT_SCOPE_EXCLUSION_REVIEW")
                self.assertEqual(window["route"],"MATCHED_COUNTEREVIDENCE_REVIEW")
                self.assertEqual(len(unit["scope_exclusions"]),2)
                self.assertEqual(len(window["scope_exclusions"]),1)
                self.assertEqual(len(window["matched_counterevidence"]),1)
                self.assertEqual(unit["legacy_status"],"UNMAPPED_ACTIVE_PARENT_COUNTEREVIDENCE")
                self.assertEqual(len(mapped["decision_challenge"]["active_counterevidence"]),2)
                self.assertFalse(mapped["execution_authorized"])
                self.assertFalse(mapped["independent_review_authenticated"])
                self.assertFalse(mapped["best_proven"])
                self.assertEqual(mapped["decision_challenge"],challenge(*args))
                self.assertTrue(all(x["work_type"]=="INDEPENDENT_ADJUDICATION" for x in mapped["next_actions"]))
                self.assertEqual(mapped["scope_worklist"],[])
    def test_exact_identity_conflicting_and_changed_assessments(self):
        from execution_workbench_scope_adjudication import prepare_scope_adjudication
        args=fixture(CASES[0]);before=prepare_scope_adjudication(*args,[])
        a=assess(before);first=a[0]
        conflicting=a+[dict(first,scope_match="UNKNOWN",reason="Separate contrary scope assessment")]
        p=prepare_scope_adjudication(*args,conflicting)
        cell=next(c for c in p["cells"] if any(e["assessment_id"]==first["assessment_id"] for e in c["scope_records"]))
        self.assertEqual(cell["route"],"EXACT_SCOPE_ASSESSMENT_REQUIRED")
        self.assertTrue(any(e["assessment_status"]=="CONFLICT" for e in cell["scope_records"]))
        q,w,tid,criteria,mappings=args
        revised=deepcopy(criteria);revised[0]["matched_basis"]="Different unit"
        p=prepare_scope_adjudication(q,w,tid,revised,mappings,a)
        self.assertTrue(p["inactive_or_unmatched_assessments"])
        self.assertTrue(any(c["route"]=="EXACT_SCOPE_ASSESSMENT_REQUIRED" for c in p["cells"] if c["criterion"]["key"]=="unit"))
    def test_pending_expiry_and_cli(self):
        from execution_workbench_scope_adjudication import prepare_scope_adjudication
        from execution_workbench_cli import dispatch
        args=fixture(CASES[0]);a=assess(prepare_scope_adjudication(*args,[]))
        keys=("request","waves","task_id","criteria","mappings")
        self.assertEqual(dispatch(dict(operation="prepare_scope_adjudication",**dict(zip(keys,args)),assessments=a)),
                         prepare_scope_adjudication(*args,a))
        q,w,tid,criteria,mappings=args
        cur=merge_context(q,w)["next_request"]
        new=capture(cur,[dict(task_id=tid,alternative="Alternative A",urls=[C])],{C:"Different retained body"},reviewed=False)
        p=prepare_scope_adjudication(q,w+[new],tid,criteria,mappings,a)
        self.assertTrue(all(c["route"]=="PENDING_RETAINED_SOURCE_REVIEW" for c in p["cells"] if c["alternative"]=="Alternative A"))
        expired=dict(q,as_of="2027-01-02T00:00:00Z")
        p=prepare_scope_adjudication(expired,w,tid,criteria,mappings,a)
        self.assertTrue(p["inactive_or_unmatched_assessments"])
        self.assertTrue(all(c["route"]=="REFRESH_INACTIVE_MAPPED_CONTEXT" for c in p["cells"]))
    def test_changed_review_version_requires_new_assessment(self):
        from execution_workbench_scope_adjudication import prepare_scope_adjudication
        args=fixture(CASES[0]);before=prepare_scope_adjudication(*args,[]);a=assess(before)
        q,w,tid,criteria,mappings=args
        changed=deepcopy(w[0]);changed["notes"][0]["classification"]="PARTIAL"
        p=prepare_scope_adjudication(q,w+[changed],tid,criteria,mappings,a)
        self.assertTrue(p["scope_worklist"])
        self.assertTrue(any(c["route"]=="EXACT_SCOPE_ASSESSMENT_REQUIRED" for c in p["cells"] if c["alternative"]=="Alternative A"))
        self.assertTrue(any(e["note"]["classification"]=="PARTIAL" and e["assessment_status"]=="UNASSESSED"
            for c in p["cells"] for e in c["scope_records"]))
    def test_missing_matched_context_routes_exact_existing_refinement(self):
        from execution_workbench_scope_adjudication import prepare_scope_adjudication
        args=fixture(CASES[0]);p=prepare_scope_adjudication(*args,[])
        a=[dict(x,scope_match="MISMATCH") for x in assess(p)]
        p=prepare_scope_adjudication(*args,a)
        self.assertTrue(all(x["work_type"]=="EXACT_MATCHED_CONTEXT_RESEARCH" for x in p["next_actions"]))
        for x in p["next_actions"]:
            self.assertEqual(x["required_association"]["task_key"],x["criterion_refinement"]["key"])
            self.assertEqual(x["required_association"]["alternative"],x["alternative"])
        self.assertFalse(p["execution_authorized"])
    def test_old_aggregate_mapping_does_not_fake_granular_assessment(self):
        from execution_workbench_scope_adjudication import prepare_scope_adjudication
        args=fixture(CASES[0]);p=prepare_scope_adjudication(*args,[])
        self.assertTrue(all(c["route"]=="EXACT_SCOPE_ASSESSMENT_REQUIRED" for c in p["cells"]))
        self.assertIsNone(p["selected_alternative"])

if __name__=="__main__":unittest.main()
