"""Exact retained review queue; controlled fixtures, no public search or effects."""
import json
import unittest
from execution_workbench_decisions import challenge
from execution_workbench_priority_round import prepare_priority,start_priority
from execution_workbench_priority_value import prioritize
from execution_workbench_tools import prepare_tool_choice,start_tool_choice
from execution_workbench_cli import dispatch
from test_execution_workbench_parent_scope_mapping import case
from test_execution_workbench_pending_recovery import SCOPES
from test_execution_workbench_pending_decisions import baseline,capture,C
from test_execution_workbench_sources import Reader
from test_execution_workbench_queries import Search
from test_execution_workbench_tools import inputs
from test_execution_workbench import request

OPTIONS=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[])

def manual_links(packet):
    out={}
    for c in packet["cells"]:
        for rid in c.get("unmapped_parent_counterevidence_ids",[]):
            out.setdefault((c["alternative"],rid),[]).append(c["cell_id"])
    return out

def compare_worklist(packet):
    wanted=manual_links(packet)
    got=packet["parent_counterevidence_scope_worklist"]
    assert {(x["alternative"],x["review_id"]):[c["cell_id"] for c in x["cells"]] for x in got}==wanted
    for x in got:
        assert x["counterevidence_indices"]==[i for i,n in enumerate(packet["active_counterevidence"])
            if n["task_id"]==packet["task_id"] and n["alternative"]==x["alternative"] and n["review_id"]==x["review_id"]]
        for c in x["cells"]:
            exact=next(k for k in packet["cells"] if k["cell_id"]==c["cell_id"])
            assert c["criterion"]==exact["criterion"]
    return sum(len(ids) for ids in wanted.values()),len(got)

def replay():
    rows=[]
    for scope in SCOPES:
        for mode in ("failed_parent","unreviewed_parent"):
            for classification in ("PARTIAL","CONTRADICTS","UNKNOWN"):
                args,cells,rid,_=case(scope,mode,classification)
                orig,policy=baseline(scope)
                full=(*args,*orig[5:],policy)
                prep=prepare_priority(*full)
                decision=prep["priority"]["numeric_comparison"]["decision_challenge"]
                count,unique=compare_worklist(decision)
                own=[r for r in prep["priority"]["queue"] if r["alternative"]=="Owned"]
                assert len(own)==2 and all(r["route"]=="MAP_RETAINED_PARENT_COUNTEREVIDENCE" for r in own)
                reader=Reader({});search=Search([])
                got=start_priority(*full,directives=[],options=dict(OPTIONS,dispatch_scope="EXACT_PRIORITY_CRITERIA"),
                                   search_reader=search,source_reader=reader)
                assert got["priority"]==prep["priority"] and not reader.reads and not search.calls
                assert all(a["alternative"]!="Owned" for a in got["focused_dispatch"]["allowed_associations"])
                rows.append(dict(fixture=scope[0],mode=mode,classification=classification,
                    exact_cell_links=count,unique_review_groups=unique,reads=0,searches=0))
    return dict(protocol="goal5_parent_counterevidence_review_routing_v1",cases=rows,count=len(rows),
        cell_associations=sum(x["exact_cell_links"] for x in rows),unique_review_groups=sum(x["unique_review_groups"] for x in rows),
        actual_market_superiority_proven=False,execution_authorized=False)

class ParentReviewRoutingTests(unittest.TestCase):
    def test_exact_review_grouping_and_no_retrieval_on_mapping_cells(self):
        self.assertEqual(replay()["count"],18)

    def test_tool_choice_exact_parent_mapping_route_and_generic_compatibility(self):
        from execution_workbench_tools import map_tool_choice_parent_counterevidence_context
        from execution_workbench_decisions import map_parent_counterevidence_context
        for scope in SCOPES:
            req,p,impls=inputs();req=request(*scope)
            initial=prepare_tool_choice(req,[],p,impls,[])
            req=initial["request"];tid=initial["parent_task_id"]
            wave=capture(req,[dict(task_id=tid,alternative="Provider X",urls=[C])],{C:"Fixture partial"})
            wave["notes"][0]["classification"]="PARTIAL";waves=[wave]
            prep=prepare_tool_choice(req,waves,p,impls,[])
            decision=prep["decision_challenge"];count,unique=compare_worklist(decision)
            self.assertEqual((count,unique),(11,1))
            public=[r for r in prep["routes"] if r["alternative"]=="Provider X" and r["task_id"]]
            self.assertEqual(len(public),5)
            self.assertTrue(all(r["route"]=="MAP_RETAINED_PARENT_COUNTEREVIDENCE" for r in public))
            self.assertFalse(prep["public_associations"])
            self.assertTrue(all(r.get("unmapped_parent_counterevidence_ids") for r in prep["routes"] if r["alternative"]=="Provider X"))
            reader=Reader({});search=Search([])
            with self.assertRaises(ValueError):
                start_tool_choice(req,waves,p,impls,[],directives=[dict(task_id=public[0]["task_id"],alternative="Provider X",urls=[C])],
                                  options=OPTIONS,search_reader=search,source_reader=reader)
            self.assertFalse(reader.reads);self.assertFalse(search.calls)
            c=next(c for c in decision["cells"] if c["criterion"]["key"]=="capability" and c["alternative"]=="Provider X")
            a=[dict(cell_id=c["cell_id"],review_id=c["unmapped_parent_counterevidence_ids"][0],scope_match="MATCHED_CONTEXT")]
            manual=map_parent_counterevidence_context(prep["request"],waves,tid,prep["criteria"],[],a)
            got=map_tool_choice_parent_counterevidence_context(req,waves,p,impls,[],a)
            self.assertEqual(got["mappings"],manual["mappings"])
            self.assertEqual(got["choice"],prepare_tool_choice(prep["request"],waves,p,impls,manual["mappings"]))
            self.assertEqual(compare_worklist(got["choice"]["decision_challenge"]),(10,1))
            env=dict(operation="map_tool_choice_parent_counterevidence_context",request=req,waves=waves,profile=p,implementations=impls,mappings=[],assessments=a)
            self.assertEqual(dispatch(env),got)
            self.assertFalse(got["execution_authorized"])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
