"""Distinct missing-mapping topology; retained parent evidence is not admitted."""
import unittest
import json
from execution_workbench import build
from execution_workbench_scope_adjudication import prepare_scope_adjudication,prepare_scope_research_round,start_scope_research_round
from execution_workbench_cli import dispatch
from test_execution_workbench import request
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_scope_research_round import OPTIONS
from test_execution_workbench_queries import Search
from test_execution_workbench_sources import Reader
from execution_workbench_decisions import criterion_task
from execution_workbench_retention import merge_context
from execution_workbench_round import start

CASES=(
    ("Fixture warranty processing","Service desk","Warranty routing","fulfillment"),
    ("Fixture licensed archive delivery","Records team","Access provision","permissions"),
    ("Fixture refill subscription","Procurement team","Routine restock","payment"),
)
A="https://fixture.example/parent-a"
B="https://fixture.example/parent-b"
NEW="https://fixture.example/new-exact-unit"

def setup(case):
    business,buyer,offer,lever=case
    q=request(business,buyer,offer)
    q["supplemental"]=[dict(key="parent",lever=lever,priority="BLOCKING",depends_on=[],
        question="Compare unit and timing",alternatives=["Alternative A","Alternative B"],
        decision="Check unit limit",evidence_needed="Exact unit and timing")]
    tid=next(t["task_id"] for t in build(q)["tasks"] if t.get("key")=="parent")
    w=capture(q,[dict(task_id=tid,alternative=a,urls=[u]) for a,u in (("Alternative A",A),("Alternative B",B))],
        {A:"Fixture unit charge and timing stated",B:"Fixture timing only, no unit charge"})
    criteria=[dict(key="unit",question="Check unit charge",matched_basis="Same eligible unit",decision_consequence="Compare unit charge"),
              dict(key="window",question="Check service window",matched_basis="Same service window",decision_consequence="Compare service window")]
    mappings=[dict(criterion="window",alternative=n["alternative"],review_ids=[n["review_id"]],scope_match="MATCHED_CONTEXT")
              for n in w["collection"]["review_items"]]
    args=q,[w],tid,criteria,mappings
    p=prepare_scope_adjudication(*args,[])
    a=[dict(assessment_id=e["assessment_id"],scope_match="MATCHED_CONTEXT",reason="Controlled timing scope")
       for c in p["cells"] for e in c["scope_records"]]
    return args,a

def replay():
    rows=[]
    for case in CASES:
        args,a=setup(case)
        p=prepare_scope_research_round(*args,a,**OPTIONS)
        assert p["round_preview"] is None
        cells=p["scope_worksheet"]["parent_candidate_worklist"]
        assert len(cells)==2
        assert all(c["legacy_status"]=="MISSING_ACTIVE_CONTEXT" and not c["matched_support"]
                   for c in p["scope_worksheet"]["cells"] if c["criterion"]["key"]=="unit")
        # Competent manual comparison: A contains exact unit context, B does
        # not. Map A explicitly, leave B unresolved and search B only.
        reviews=[dict(candidate_id=c["candidate_id"],disposition="MAP_FOR_REVIEW" if c["alternative"]=="Alternative A" else "NOT_RELEVANT",
                      reason="Controlled exact quote review") for c in cells]
        r=prepare_scope_research_round(*args,a,parent_candidate_reviews=reviews,**OPTIONS)
        assert len(r["criterion_links"])==1 and r["criterion_links"][0]["alternative"]=="Alternative B"
        assert "Alternative B" in r["round_preview"]["search_phrases"][0]
        sr=Search([dict(url=NEW,kind="web",title="Fixture unit charge",snippet="Controlled")])
        rd=Reader({NEW:"Controlled B unit charge"})
        dispatched=start_scope_research_round(*args,a,parent_candidate_reviews=reviews,
                     expected_fingerprint=r["scope_research_fingerprint"],search_reader=sr,source_reader=rd,**OPTIONS)
        assert len(sr.calls)==1 and rd.reads==[NEW] and not dispatched["execution_authorized"]
        qa,wa,tid,criteria,mappings=args
        # Independent manual procedure using the original task + known fixture
        # scope; it does not call the candidate or scoped dispatch adapter.
        parent=next(t for t in build(qa)["tasks"] if t["task_id"]==tid)
        spec=criterion_task(parent,criteria[0])
        work=merge_context(dict(qa,supplemental=qa["supplemental"]+[spec]),wa)
        t=next(t for t in work["workbench"]["next_tasks"] if t.get("key")==spec["key"])
        defer=[dict(task_id=x["task_id"],alternative=alt)
          for x in work["workbench"]["next_tasks"]+work["workbench"]["review_queue"] for alt in x["alternatives"] or [None]
          if (x["task_id"],alt)!=(t["task_id"],"Alternative B")]
        ms=Search([dict(url=NEW,kind="web",title="Fixture unit charge",snippet="Controlled")]);mr=Reader({NEW:"Controlled B unit charge"})
        start(work["next_request"],wa,[],max_queries=36,max_urls_per_association=1,max_unique_urls=36,
              anchors=[],defer_associations=defer,lead_policy="BOUNDED_PRIORITY_COVERAGE",
              query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",search_reader=ms,source_reader=mr)
        assert sr.calls==ms.calls and rd.reads==mr.reads
        candidate=next(c for c in cells if c["alternative"]=="Alternative A")
        mapped=mappings+[dict(criterion="unit",alternative="Alternative A",review_ids=[candidate["review_id"]],scope_match="MATCHED_CONTEXT")]
        updated=prepare_scope_adjudication(qa,wa,tid,criteria,mapped,a,parent_candidate_reviews=reviews)
        ac=next(c for c in updated["cells"] if c["criterion"]["key"]=="unit" and c["alternative"]=="Alternative A")
        assert ac["route"]=="EXACT_SCOPE_ASSESSMENT_REQUIRED" and not ac["matched_support"]
        a2=a+[dict(assessment_id=e["assessment_id"],scope_match="MATCHED_CONTEXT",reason="Controlled exact criterion scope")
              for e in ac["scope_records"]]
        final=prepare_scope_adjudication(qa,wa,tid,criteria,mapped,a2,parent_candidate_reviews=reviews)
        ac=next(c for c in final["cells"] if c["criterion"]["key"]=="unit" and c["alternative"]=="Alternative A")
        assert ac["route"]=="CONTEXT_FOR_INDEPENDENT_REVIEW" and not final["independent_review_authenticated"]
        assert final["parent_candidate_review_history"]==reviews
        rows.append(dict(mechanism=case[0],legacy_missing_cells=2,existing_candidates_reviewed=2,
                         exact_new_searches=len(sr.calls),exact_new_reads=len(rd.reads),
                         possible_reused_context_cells=1,manual_route_match=True,legacy_gate_unchanged=True))
    return rows

class ParentCandidateTests(unittest.TestCase):
    def test_distinct_missing_mapping_topology(self):
        self.assertEqual(len(replay()),3)
    def test_candidate_review_not_reused_for_changed_criterion_or_expiry(self):
        from copy import deepcopy
        args,a=setup(CASES[1]);q,w,tid,criteria,mappings=args
        p=prepare_scope_adjudication(*args,a)
        reviews=[dict(candidate_id=c["candidate_id"],disposition="NOT_RELEVANT",reason="Controlled prior unit")
                 for c in p["parent_candidate_worklist"]]
        revised=deepcopy(criteria);revised[0]["matched_basis"]="Different eligible unit"
        result=prepare_scope_adjudication(q,w,tid,revised,mappings,a,parent_candidate_reviews=reviews)
        self.assertEqual(result["inactive_or_unmatched_parent_candidate_reviews"],reviews)
        self.assertEqual(len(result["parent_candidate_worklist"]),2)
        expired=prepare_scope_adjudication(dict(q,as_of="2027-01-02T00:00:00Z"),w,tid,criteria,mappings,a,parent_candidate_reviews=reviews)
        self.assertEqual(expired["inactive_or_unmatched_parent_candidate_reviews"],reviews)
        self.assertFalse(expired["parent_candidate_worklist"])

    def test_conflicting_review_never_dispatches_unmapped_candidate(self):
        args,a=setup(CASES[0]);p=prepare_scope_adjudication(*args,a)
        c=p["parent_candidate_worklist"][0]
        reviews=[dict(candidate_id=c["candidate_id"],disposition=s,reason="Controlled conflict") for s in ("MAP_FOR_REVIEW","NOT_RELEVANT")]
        r=prepare_scope_research_round(*args,a,parent_candidate_reviews=reviews,**OPTIONS)
        self.assertIsNone(r["round_preview"])
        self.assertEqual(r["scope_worksheet"]["parent_candidate_review_history"],reviews)
        self.assertTrue(any(e["disposition_status"]=="CONFLICT" for cell in r["scope_worksheet"]["cells"] for e in cell["unmapped_parent_support_candidates"]))
        keys=("request","waves","task_id","criteria","mappings")
        self.assertEqual(r["scope_worksheet"],dispatch(dict(operation="prepare_scope_adjudication",**dict(zip(keys,args)),assessments=a,parent_candidate_reviews=reviews)))

if __name__=="__main__":print(json.dumps(replay(),indent=2))
