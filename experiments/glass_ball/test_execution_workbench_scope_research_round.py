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
        target=next(x for x in worksheet["next_actions"] if x["criterion"]["key"]=="unit" and x["alternative"]=="Alternative B")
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

    def test_wrong_scope_child_reopens_only_exact_association(self):
        for both in (False,True):
            with self.subTest(both=both):
                args,a,cid=selected(CASES[0]);q,w,tid,criteria,mappings=args
                p=prepare_scope_research_round(*args,a,**OPTIONS);link=p["criterion_links"][0]
                old="https://fixture.example/wrong-child"; good="https://fixture.example/other-child"
                leads=[dict(task_id=link["task_id"],alternative="Alternative B",urls=[old])]
                if both:leads.append(dict(task_id=link["task_id"],alternative="Alternative A",urls=[good]))
                fresh=capture(p["request"],leads,{old:"Wrong unit basis",good:"Matched unit basis"})
                now=(p["request"],w+[fresh],tid,criteria,mappings)
                scope=prepare_scope_adjudication(*now,a)
                prior={x["assessment_id"] for x in a}
                a+= [dict(x,scope_match="MISMATCH" if any(e["assessment_id"]==x["assessment_id"] and e["note"]["url"]==old for c in scope["cells"] for e in c["scope_records"]) else "MATCHED_CONTEXT")
                     for x in assess(scope) if x["assessment_id"] not in prior]
                r=prepare_scope_research_round(*now,a,**OPTIONS)
                cell=next(x for x in r["scope_worksheet"]["cells"] if x["criterion"]["key"]=="unit" and x["alternative"]=="Alternative B")
                self.assertEqual(cell["route"],"MISSING_MATCHED_CONTEXT")
                self.assertEqual(r["criterion_links"],[dict(link,cell_id=cell["cell_id"])])
                qp=r["round_preview"]["query_plan"]
                self.assertEqual([(x["task_id"],x["alternative"]) for query in qp["queries"] for x in query["associations"]],
                                 [(link["task_id"],"Alternative B")])
                sr=Search([dict(url=old,kind="web",title="Previously reviewed",snippet="Controlled"),
                           dict(url=URL,kind="web",title="Replacement scope",snippet="Controlled")])
                rd=Reader({URL:"Replacement quote"})
                run=start_scope_research_round(*now,a,expected_fingerprint=r["scope_research_fingerprint"],search_reader=sr,source_reader=rd,**OPTIONS)
                self.assertEqual(len(sr.calls),1);self.assertEqual(rd.reads,[URL])
                self.assertFalse(run["execution_authorized"])
                self.assertEqual(run["round"]["lead_routing"]["lead_routing"][0]["already_reviewed_urls"],[old])
                current=merge_context(*now[:2])["workbench"]
                self.assertEqual(run["round"]["workbench"],current)
                from execution_workbench_archive import pack,complete_and_archive,recover_rounds
                from execution_workbench_continuation import plan_continuation,_prior_leads
                from execution_intelligence import _fingerprint
                from copy import deepcopy
                round_=run["round"];archive=pack(now[1])
                notes=[dict(review_id=x["review_id"],quote="Replacement quote",
                            classification="SUPPORTS_CONTEXT",claim="Controlled quote",decision_effect="Check independently")
                       for x in round_["collection"]["review_items"]]
                closed=complete_and_archive(archive,round_,notes,expected_fingerprint=archive["archive_fingerprint"],recheck_by="2027-01-01T00:00:00Z")
                persisted=closed["archive"]
                recovered=recover_rounds(persisted,[round_["round_fingerprint"]],expected_fingerprint=persisted["archive_fingerprint"])
                self.assertEqual(recovered[0],round_)
                waves=closed["completion"]["waves"]
                cont=plan_continuation(now[0],waves,round_,max_urls_per_association=1,max_unique_urls=1)
                self.assertEqual(cont["directives"],[])
                tampered=deepcopy(round_)
                tampered["lead_routing"]["lead_routing"][0]["already_reviewed_urls"]=[URL]
                tampered["round_fingerprint"]=_fingerprint({k:v for k,v in tampered.items() if k!="round_fingerprint"})
                with self.assertRaises(ValueError):_prior_leads(tampered)
                # Explicit repeated direct lead must still not read old wrong-scope body.
                direct=dict(OPTIONS,max_queries=0,directives=[dict(task_id=link["task_id"],alternative="Alternative B",urls=[old])])
                dp=prepare_scope_research_round(*now,a,**direct)
                rd2=Reader({})
                start_scope_research_round(*now,a,expected_fingerprint=dp["scope_research_fingerprint"],source_reader=rd2,**direct)
                self.assertEqual(rd2.reads,[])

    def test_replacement_child_mapping_handoff_preserves_legacy_conflicts(self):
        from execution_workbench_decisions import map_criterion_context
        for case in CASES[1:]:
            with self.subTest(case=case[0]):
                args,a,cid=selected(case);q,w,tid,criteria,mappings=args
                p=prepare_scope_research_round(*args,a,**OPTIONS);link=p["criterion_links"][0]
                wrong="https://fixture.example/mismatched-child";right="https://fixture.example/replacement-child"
                wave=capture(p["request"],[dict(task_id=link["task_id"],alternative="Alternative B",urls=[wrong,right])],
                             {wrong:"Wrong unit quote",right:"Matched unit quote"})
                now=(p["request"],w+[wave],tid,criteria,mappings)
                fresh=prepare_scope_adjudication(*now,a)
                work=fresh["legacy_child_mapping_worklist"]
                self.assertEqual(len(work),2)
                self.assertTrue(all(x["mapper_assessment"] is None for x in work))
                b=next(x for x in fresh["cells"] if x["criterion"]["key"]=="unit" and x["alternative"]=="Alternative B")
                child={x["assessment_id"]:x["note"]["url"] for x in b["scope_records"] if x["note"]["task_id"]==link["task_id"]}
                amended=a+[dict(assessment_id=k,scope_match="MISMATCH" if u==wrong else "MATCHED_CONTEXT",reason="Controlled exact disposition") for k,u in child.items()]
                ready=prepare_scope_adjudication(*now,amended)
                cell=next(x for x in ready["cells"] if x["criterion"]["key"]=="unit" and x["alternative"]=="Alternative B")
                self.assertEqual(cell["legacy_status"],"UNMAPPED_ACTIVE_CHILD_CONTEXT")
                self.assertEqual(cell["route"],"INDEPENDENT_SCOPE_EXCLUSION_REVIEW")
                work=ready["legacy_child_mapping_worklist"]
                self.assertEqual({x["mapper_assessment"]["scope_match"] for x in work},{"MATCHED_CONTEXT","MISMATCH"})
                self.assertTrue(all(x["prior_legacy_scope_disagreement_ids"] for x in work))
                action=next(x for x in ready["next_actions"] if x["cell_id"]==cell["cell_id"])
                self.assertEqual(set(action["legacy_child_mapping_review_ids"]),{x["review_id"] for x in work})
                # Explicit reviewer applies existing mapper; mixed exact dispositions
                # remain a legacy whole-cell hold, not invented matched evidence.
                mapped=map_criterion_context(*now,[x["mapper_assessment"] for x in work])
                self.assertTrue(mapped["assessment_conflicts"])
                updated=prepare_scope_adjudication(*now[:4],mapped["mappings"],amended)
                self.assertFalse(updated.get("legacy_child_mapping_worklist"))
                c=next(x for x in updated["cells"] if x["criterion"]["key"]=="unit" and x["alternative"]=="Alternative B")
                self.assertEqual(c["route"],"INDEPENDENT_SCOPE_EXCLUSION_REVIEW")
                self.assertEqual(c["legacy_status"],"SCOPE_RECHECK_REQUIRED")
                self.assertFalse(updated["execution_authorized"])

    def test_changed_child_review_version_never_silently_maps(self):
        from copy import deepcopy
        args,a,_=selected(CASES[2]);q,w,tid,criteria,mappings=args
        p=prepare_scope_research_round(*args,a,**OPTIONS);link=p["criterion_links"][0]
        fresh=capture(p["request"],[dict(task_id=link["task_id"],alternative="Alternative B",urls=[URL])],
                      {URL:"Controlled original child quote"})
        initial=prepare_scope_adjudication(p["request"],w+[fresh],tid,criteria,mappings,a)
        item=initial["legacy_child_mapping_worklist"][0];first=item["scope_versions"][0]["assessment_id"]
        a=a+[dict(assessment_id=first,scope_match="MATCHED_CONTEXT",reason="Controlled first interpretation")]
        changed=deepcopy(fresh);changed["notes"][0]["classification"]="PARTIAL"
        now=(p["request"],w+[fresh,changed],tid,criteria,mappings)
        revised=prepare_scope_adjudication(*now,a)["legacy_child_mapping_worklist"][0]
        self.assertEqual(revised["review_id"],item["review_id"])
        self.assertEqual(len(revised["scope_versions"]),2)
        self.assertIsNone(revised["mapper_assessment"])
        self.assertEqual(revised["action"],"EXACT_SCOPE_ASSESSMENT_REQUIRED")
        new=next(v["assessment_id"] for v in revised["scope_versions"] if v["assessment_id"]!=first)
        a=a+[dict(assessment_id=new,scope_match="MISMATCH",reason="Controlled changed interpretation")]
        conflicted=prepare_scope_adjudication(*now,a)["legacy_child_mapping_worklist"][0]
        self.assertEqual(conflicted["action"],"REVIEW_VERSION_SCOPE_CONFLICT")
        self.assertIsNone(conflicted["mapper_assessment"])

    def test_cli_and_repeat(self):
        from execution_workbench_cli import dispatch
        args,a,_=selected(CASES[0]);keys=("request","waves","task_id","criteria","mappings")
        p=prepare_scope_research_round(*args,a,**OPTIONS)
        self.assertEqual(p,dispatch(dict(operation="prepare_scope_research_round",**dict(zip(keys,args)),assessments=a,options=OPTIONS)))
        self.assertEqual(p,prepare_scope_research_round(*args,a,**OPTIONS))

if __name__=="__main__":
    print(json.dumps(replay(),indent=2))
