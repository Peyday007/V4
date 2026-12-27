"""Controlled stale-mapping refresh of exact declared scope; no live sources."""
import unittest
from copy import deepcopy
from execution_workbench_scope_adjudication import (prepare_scope_adjudication as worksheet,
    prepare_scope_research_round as prepare,start_scope_research_round as start_scope)
from execution_workbench_retention import merge_context
from execution_workbench_round import start
from test_execution_workbench_scope_adjudication import CASES,assess
from test_execution_workbench_scope_research_round import selected,OPTIONS
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_queries import Search
from test_execution_workbench_sources import Reader

U1="https://fixture.example/fresh1"
U2="https://fixture.example/fresh2"
NEW="https://fixture.example/new-exact"

def fixture(case, incomplete=False):
    args,a,_=selected(case)
    q,w,tid,criteria,mappings=args
    p=prepare(*args,a,**OPTIONS)
    task=p["criterion_links"][0]["task_id"];q=p["request"];w=deepcopy(w)
    if incomplete:
        for wave in w:
            ids={x["review_id"] for x in wave["collection"]["review_items"] if x["alternative"]=="Alternative B" and x["task_id"]==tid}
            for note in wave["notes"]:
                if note["review_id"] in ids:note["classification"]="PARTIAL"
    else:
        for wave in w:wave["recheck_by"]="2026-12-25T14:00:00Z"
        q=dict(q,as_of="2026-12-26T13:00:00Z")
    body={U1:"Matched exact A",U2:"Matched exact B"}
    active=capture(q,[dict(task_id=task,alternative=a,urls=[u])
        for a,u in (("Alternative A",U1),("Alternative B",U2))],body)
    w.append(active)
    for m in mappings:
        if m["criterion"]=="unit":
            m["review_ids"] += [x["review_id"] for x in active["collection"]["review_items"] if x["alternative"]==m["alternative"]]
    args=(q,w,tid,criteria,mappings); a=assess(worksheet(*args,[]))
    cell=next(c for c in worksheet(*args,a)["cells"] if c["criterion"]["key"]=="unit" and c["alternative"]=="Alternative B")
    return args,a,cell,task

class ExpiredMappingRefresh(unittest.TestCase):
    def test_exact_refresh_in_four_mechanisms_and_manual_trace(self):
        for case,incomplete in [(c, i) for c in CASES for i in (False,True)]:
            with self.subTest(case=case[0],incomplete=incomplete):
                args,a,cell,task=fixture(case,incomplete)
                self.assertEqual(cell["route"],"MATCHED_CONTEXT_INCOMPLETE" if incomplete else "REFRESH_INACTIVE_MAPPED_CONTEXT")
                self.assertTrue(cell["matched_incomplete"] if incomplete else cell["inactive_mapped_review_ids"])
                self.assertTrue(cell["matched_support"])
                opts=dict(OPTIONS,cell_ids=[cell["cell_id"]])
                p=prepare(*args,a,**opts)
                self.assertEqual(p["held_retrieval_cells"],[])
                self.assertEqual(p["criterion_links"],[dict(cell_id=cell["cell_id"],task_id=task,alternative="Alternative B")])
                recheck=[dict(task_id=task,alternative="Alternative B")]
                self.assertEqual(p["round_options"]["recheck_associations"],recheck)
                current=merge_context(args[0],args[1])
                self.assertIn(task,[t["task_id"] for t in current["workbench"]["review_queue"]])
                allowed={(task,"Alternative B")}
                defer=[dict(task_id=t["task_id"],alternative=alt)
                    for t in current["workbench"]["next_tasks"]+current["workbench"]["review_queue"]
                    for alt in t["alternatives"] or [None] if (t["task_id"],alt) not in allowed]
                hits=[dict(url=U2,kind="web",title="Already reviewed",snippet="Fixture"),
                      dict(url=NEW,kind="web",title="New matched",snippet="Fixture")]
                sr=Search(hits);rd=Reader({NEW:"Replacement exact context"})
                result=start_scope(*args,a,expected_fingerprint=p["scope_research_fingerprint"],search_reader=sr,source_reader=rd,**opts)
                bs=Search(hits);br=Reader({NEW:"Replacement exact context"})
                manual=start(current["next_request"],args[1],[],max_queries=36,max_urls_per_association=1,
                    max_unique_urls=36,anchors=[],defer_associations=defer,recheck_associations=recheck,
                    lead_policy="BOUNDED_PRIORITY_COVERAGE",query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",
                    search_reader=bs,source_reader=br)
                self.assertEqual(sr.calls,bs.calls)
                self.assertEqual(rd.reads,br.reads)
                self.assertEqual(len(sr.calls),1);self.assertEqual(rd.reads,[NEW])
                self.assertEqual(p["other_associations_retained"],defer)
                self.assertEqual(result["round"]["workbench"],manual["workbench"])
                current_cell=next(c for c in result["preparation"]["scope_worksheet"]["cells"] if c["cell_id"]==cell["cell_id"])
                self.assertEqual(current_cell["inactive_mapped_review_ids"],cell["inactive_mapped_review_ids"])
                self.assertEqual(current_cell["matched_incomplete"],cell["matched_incomplete"])
                self.assertFalse(result["execution_authorized"])

    def test_unassessed_or_already_ready_cells_not_refresh_admitted(self):
        args,a,cell,task=fixture(CASES[0])
        for disp in ("UNKNOWN","MISMATCH"):
            altered=[dict(x,scope_match=disp) if x["assessment_id"] in cell["matched_support"] else x for x in a]
            revised=worksheet(*args,altered)
            target=next(c for c in revised["cells"] if c["criterion"]["key"]=="unit" and c["alternative"]=="Alternative B")
            if disp=="UNKNOWN":
                self.assertEqual(target["route"],"EXACT_SCOPE_ASSESSMENT_REQUIRED")
                p=prepare(*args,altered,**dict(OPTIONS,cell_ids=[target["cell_id"]]))
                self.assertIsNone(p["round_preview"])
        q,w,tid,criteria,mappings=args
        # Explicit review removes inactive mapping from this exact cell;
        # valid fresh evidence alone returns to review-only, never re-query.
        mappings=deepcopy(mappings)
        for m in mappings:
            if m["criterion"]=="unit" and m["alternative"]=="Alternative B":
                m["review_ids"]=[r for r in m["review_ids"] if r not in cell["inactive_mapped_review_ids"]]
        args=(q,w,tid,criteria,mappings)
        a=assess(worksheet(*args,[]));revised=worksheet(*args,a)
        target=next(c for c in revised["cells"] if c["criterion"]["key"]=="unit" and c["alternative"]=="Alternative B")
        self.assertEqual(target["route"],"CONTEXT_FOR_INDEPENDENT_REVIEW")
        p=prepare(*args,a,**dict(OPTIONS,cell_ids=[target["cell_id"]]))
        self.assertEqual(p["criterion_links"],[]);self.assertIsNone(p["round_preview"])
