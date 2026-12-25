"""Controlled decision-driven next-round routing, not real research."""
import copy
import unittest
from test_execution_workbench_priority_value import fixture,TIME
from test_execution_workbench_queries import Search
from test_execution_workbench_sources import Reader
from test_execution_workbench_round import notes
from execution_workbench_round import complete
from execution_workbench_priority_value import prioritize

URL="https://fixture.example/time"

class PriorityRoundTests(unittest.TestCase):
    def test_existing_parent_only_cell_identity_unchanged(self):
        from execution_intelligence import _fingerprint
        from execution_workbench_decisions import challenge
        args,_=fixture()
        for c in challenge(*args[:5])["cells"]:
            self.assertEqual(c["cell_id"],_fingerprint({k:v for k,v in c.items() if k not in
                ("cell_id","criterion_task_id","available_child_review_ids","evidence_task_routes")}))

    def test_missing_precise_question_runs_even_when_parent_context_ready(self):
        from execution_workbench_priority_round import prepare_priority,start_priority
        args,policy=fixture()
        prepared=prepare_priority(*args,policy)
        child=prepared["criterion_links"]["time"]
        self.assertEqual(len(prepared["workbench"]["tasks"]),20)
        self.assertEqual({d["alternative"] for d in prepared["query_deferrals"]},{"Owned"})
        search=Search([{"kind":"web","url":URL}]);reader=Reader({URL:"3 minutes per eligible unit per month"})
        out=start_priority(*args,policy,directives=[],options=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[]),
                           search_reader=search,source_reader=reader)
        r=out["round"]
        self.assertEqual(len(search.calls),1)
        self.assertIn("Check operating time",search.calls[0]["phrase"])
        self.assertEqual(r["directives"],[dict(task_id=child["task_id"],alternative="Authorized brokerage",urls=[URL])])
        done=complete(r,notes(r),recheck_by="2027-01-01T00:00:00Z")
        rid=r["collection"]["review_items"][0]["review_id"]
        args[0]=done["next_request"];args[1]=done["waves"]
        args[4].append(dict(criterion="time",alternative="Authorized brokerage",review_ids=[rid],scope_match="MATCHED_CONTEXT"))
        args[6].append(dict(criterion="time",alternative="Authorized brokerage",review_id=rid,value="3",basis=TIME))
        priority=prioritize(*args,policy)
        row=next(x for x in priority["queue"] if x["criterion"]["key"]=="time" and x["alternative"]=="Authorized brokerage")
        self.assertEqual(row["route"],"REVIEW_CONDITIONAL_SATISFACTION")
        self.assertFalse(priority["execution_authorized"])
        again=prepare_priority(*args,policy)
        self.assertEqual(again["criterion_links"]["time"]["task_id"],child["task_id"])
        self.assertEqual(len(again["workbench"]["tasks"]),20)
        forged=copy.deepcopy(args)
        forged[4][1]["review_ids"]=[rid]
        with self.assertRaises(ValueError):prioritize(*forged,policy)

    def test_unmapped_collected_child_and_stale_breach_reopen(self):
        from execution_workbench_priority_round import prepare_priority,start_priority
        args,policy=fixture()
        out=start_priority(*args,policy,directives=[],options=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[]),
                           search_reader=Search([{"kind":"web","url":URL}]),source_reader=Reader({URL:"3 minutes per eligible unit per month"}))
        done=complete(out["round"],notes(out["round"]),recheck_by="2027-01-01T00:00:00Z")
        args[0]=done["next_request"];args[1]=done["waves"]
        fresh=prepare_priority(*args,policy)
        self.assertTrue(any(x["route"]=="MAP_RETAINED_CRITERION_CONTEXT" for x in fresh["priority"]["queue"]))
        args[0]=dict(args[0],as_of="2027-02-01T00:00:00Z")
        stale=prepare_priority(*args,policy)
        self.assertEqual(stale["query_deferrals"],[])
        self.assertTrue(all(not x["conditionally_nondecisive"] for x in stale["priority"]["queue"]))

    def test_cli_and_scope_collision_fail_closed(self):
        from execution_workbench_cli import dispatch
        from execution_workbench_priority_round import prepare_priority
        args,policy=fixture()
        fields=("request","waves","task_id","criteria","mappings","measures","observations")
        envelope=dict(operation="prepare_priority_round",**dict(zip(fields,args)),policy=policy)
        p=dispatch(envelope)
        req=copy.deepcopy(p["request"]);req["supplemental"][0]["question"]="Changed question"
        args[0]=req
        with self.assertRaises(ValueError):prepare_priority(*args,policy)

    def test_original_history_snapshot_and_completion_boundary_revalidated(self):
        from execution_intelligence import _fingerprint
        from execution_workbench_priority_round import start_priority
        args,policy=fixture()
        original=copy.deepcopy(args[1])
        class MutatingSearch(Search):
            def search(self,item):
                args[1][0]["collection"]["pages"][0]["text"]="changed caller object"
                return super().search(item)
        out=start_priority(*args,policy,directives=[],options=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[]),
                           search_reader=MutatingSearch([{"kind":"web","url":URL}]),
                           source_reader=Reader({URL:"3 minutes per eligible unit per month"}))
        r=out["round"]
        self.assertEqual(r["prior_waves"],original)
        complete(r,notes(r),recheck_by="2027-01-01T00:00:00Z")
        # Even a self-rehashed outer receipt does not bypass inner validation
        # on the next public invocation.
        forged=copy.deepcopy(r)
        forged["prior_waves"][0]["collection"]["pages"][0]["text"]="changed receipt"
        forged["round_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="round_fingerprint"})
        with self.assertRaises(ValueError):complete(forged,notes(forged),recheck_by="2027-01-01T00:00:00Z")
        reader=Search()
        with self.assertRaises(ValueError):
            start_priority(*args,policy,directives=[],options=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[]),
                           search_reader=reader, source_reader=Reader({URL:"3 minutes per eligible unit per month"}))
        self.assertEqual(reader.calls,[])
