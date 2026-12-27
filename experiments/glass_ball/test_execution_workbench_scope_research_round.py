"""Controlled exact scope recovery and dispatch; no live transport."""
import unittest
import json
from execution_workbench_scope_adjudication import prepare_scope_adjudication,prepare_scope_research_round,start_scope_research_round
from execution_workbench_round import start
from execution_workbench_retention import merge_context
from test_execution_workbench_scope_adjudication import CASES,fixture,assess,C
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_queries import Search
from test_execution_workbench_sources import Reader
from execution_workbench import build

OPTIONS=dict(directives=[],anchors=[],max_queries=36,max_urls_per_association=1,max_unique_urls=36)
URL="https://fixture.example/exact-matched"

def selected(case):
    args=fixture(case)
    w=prepare_scope_adjudication(*args,[])
    a=assess(w)
    cell=next(c for c in w["cells"] if c["alternative"]=="Alternative B" and c["criterion"]["key"]=="unit")
    ids={x["assessment_id"] for x in cell["scope_records"]}
    a=[dict(x,scope_match="MISMATCH") if x["assessment_id"] in ids else x for x in a]
    return args,a,cell["cell_id"]

def replay():
    rows=[]
    for case in CASES:
        args,a,cid=selected(case);q,w,_,_,_=args
        p=prepare_scope_research_round(*args,a,**OPTIONS)
        assert len(p["criterion_links"])==1 and p["criterion_links"][0]["cell_id"]==cid
        # Competent manual procedure: explicitly derive the one criterion
        # from the worksheet, materialize it, and defer every other association.
        worksheet=prepare_scope_adjudication(*args,a)
        target=next(x for x in worksheet["next_actions"] if x["cell_id"]==cid)
        assert target["work_type"]=="EXACT_MATCHED_CONTEXT_RESEARCH"
        spec=target["criterion_refinement"]
        current=merge_context(dict(q,supplemental=q["supplemental"]+[spec]),w)
        task=next(t for t in current["workbench"]["next_tasks"] if t.get("key")==spec["key"])
        defer=[dict(task_id=t["task_id"],alternative=alt)
           for t in current["workbench"]["next_tasks"]+current["workbench"]["review_queue"]
           for alt in t["alternatives"] or [None] if (t["task_id"],alt)!=(task["task_id"],target["alternative"])]
        hits=[dict(url=URL,kind="web",title="Fixture exact matched source",snippet="Controlled")]
        sr=Search(hits);rd=Reader({URL:"Controlled exact matched unit charge source"})
        result=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                         search_reader=sr,source_reader=rd,**OPTIONS)
        sr2=Search(hits);rd2=Reader({URL:"Controlled exact matched unit charge source"})
        manual=start(current["next_request"],w,[],max_queries=36,max_urls_per_association=1,
                     max_unique_urls=36,anchors=[],defer_associations=defer,
                     lead_policy="BOUNDED_PRIORITY_COVERAGE",query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",
                     search_reader=sr2,source_reader=rd2)
        assert sr.calls==sr2.calls and rd.reads==rd2.reads and len(sr.calls)==1
        assert len(rd.reads)==1 and p["other_associations_retained"]==defer and not result["execution_authorized"]
        assert len(p["scope_worksheet"]["next_actions"])==4
        rows.append(dict(mechanism=case[0],exact_queries=len(sr.calls),exact_reads=len(rd.reads),
                         retained_other_associations=len(defer),review_only_cells=3,
                         manual_query_read_trace_equal=True,execution_authorized=False))
    return rows

class ScopeRoundTests(unittest.TestCase):
    def test_exact_scope_vs_competent_manual(self):
        self.assertEqual(len(replay()),4)
    def test_stale_scope_and_unrelated_leads_rejected_before_transport(self):
        args,a,_=selected(CASES[0]);p=prepare_scope_research_round(*args,a,**OPTIONS)
        sr=Search();rd=Reader({})
        with self.assertRaises(ValueError):
            start_scope_research_round(*args,a,expected_fingerprint="0"*64,search_reader=sr,source_reader=rd,**OPTIONS)
        unrelated=p["other_associations_retained"][0]
        with self.assertRaises(ValueError):
            prepare_scope_research_round(*args,a,**dict(OPTIONS,directives=[dict(unrelated,urls=[URL])]))
        with self.assertRaises(ValueError):
            prepare_scope_research_round(*args,a,**dict(OPTIONS,cell_ids=["bad"]))
        self.assertEqual(sr.calls,[]);self.assertEqual(rd.reads,[])
    def test_review_only_and_original_source_recovery(self):
        args=fixture(CASES[0]);a=assess(prepare_scope_adjudication(*args,[]))
        p=prepare_scope_research_round(*args,a,**OPTIONS)
        self.assertIsNone(p["round_preview"])
        sr=Search();rd=Reader({})
        r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                        search_reader=sr,source_reader=rd,**OPTIONS)
        self.assertIsNone(r["round"])
        q,w,tid,criteria,mappings=args
        cur=merge_context(q,w)["next_request"]
        pending=capture(cur,[dict(task_id=tid,alternative="Alternative A",urls=[URL])],
                        {URL:"Retained exact source"},reviewed=False)
        r=prepare_scope_research_round(q,w+[pending],tid,criteria,mappings,a,**OPTIONS)
        self.assertIsNone(r["round_preview"])
        recovery=r["retained_source_recovery"]
        self.assertEqual(len(recovery["selected_cell_ids"]),2)
        self.assertEqual(len(recovery["association_links"]),1)
        self.assertTrue(recovery["retained_batch_links"])
        self.assertEqual(sr.calls,[]);self.assertEqual(rd.reads,[])
    def test_new_child_quote_routes_to_scope_review_not_duplicate_search(self):
        args,a,cid=selected(CASES[0]);q,w,tid,criteria,mappings=args
        p=prepare_scope_research_round(*args,a,**OPTIONS);link=p["criterion_links"][0]
        fresh=capture(p["request"],[dict(task_id=link["task_id"],alternative=link["alternative"],urls=[URL])],
                      {URL:"Exact new scope quote"})
        r=prepare_scope_research_round(p["request"],w+[fresh],tid,criteria,mappings,a,**OPTIONS)
        action=next(x for x in r["scope_worksheet"]["next_actions"] if x["criterion"]["key"]=="unit" and x["alternative"]=="Alternative B")
        self.assertEqual(action["work_type"],"EXISTING_QUOTE_SCOPE_ASSESSMENT")
        self.assertIsNone(r["round_preview"])
        self.assertEqual(len(r["scope_worksheet"]["scope_worklist"]),1)
        self.assertEqual(r["scope_worksheet"]["assessment_history"],a)

    def test_cli_and_repeat(self):
        from execution_workbench_cli import dispatch
        args,a,_=selected(CASES[0]);keys=("request","waves","task_id","criteria","mappings")
        p=prepare_scope_research_round(*args,a,**OPTIONS)
        self.assertEqual(p,dispatch(dict(operation="prepare_scope_research_round",**dict(zip(keys,args)),assessments=a,options=OPTIONS)))
        self.assertEqual(p,prepare_scope_research_round(*args,a,**OPTIONS))

if __name__=="__main__":
    print(json.dumps(replay(),indent=2))
