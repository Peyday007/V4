"""Controlled exact parity for eliminating redundant history projections."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_tools as tool
import execution_workbench_sources as sources
from execution_workbench_retention import merge_context
from test_execution_workbench_tools import inputs
from test_execution_workbench_pending_recovery import SCOPES,Clock,C
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench import request

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            _,p,impls=inputs();req=request(*scope)
            prep=tool.prepare_tool_choice(req,[],p,impls,[]);req=prep["request"]
            tid=prep["criterion_links"]["capability"]
            link=[dict(task_id=tid,alternative="Provider X",urls=[C])]
            contradictory=capture(req,link,{C:"Adverse fixture"})
            contradictory["notes"][0]["classification"]="CONTRADICTS"
            held=merge_context(req,[contradictory])["next_request"]
            assert held!=req
            samples=[("clean",req,[]),("failed",req,[capture(req,link,{C:None},reviewed=False)]),
                ("captured",req,[capture(req,link,{C:"Captured fixture"},reviewed=False)]),
                ("new_contrary",req,[contradictory]),("retained_contrary",held,[contradictory]),
                ("expired",dict(held,as_of="2027-01-01T00:00:00Z"),[contradictory])]
            for mode,active,waves in samples:
                with patch.object(tool,"_project_history",wraps=tool._project_history) as project:
                    result=tool.prepare_tool_choice(active,waves,p,impls,[])
                row=dict(fixture=scope[0],mode=mode,projections=project.call_count,
                         choice_fingerprint=result["tool_choice_fingerprint"],
                         decision_fingerprint=tool._fingerprint(result["decision_challenge"]),
                         pending_recovery=bool(result.get("pending_recovery")),
                         changed_request=result["request"]!=active,
                         execution_authorized=result["execution_authorized"])
                rows.append(row)
    return rows

class ProjectionTests(unittest.TestCase):
    def test_old_exact_results_and_only_necessary_projection(self):
        baseline=json.loads(Path(__file__).with_name("goal5_tool_projection_baseline.json").read_text())
        rows=replay();self.assertEqual(len(rows),18)
        self.assertEqual([{k:v for k,v in r.items() if k!="projections"} for r in rows],
                         [{k:v for k,v in r.items() if k!="projections"} for r in baseline])
        for row in rows:
            self.assertEqual(row["projections"],0 if row["mode"]=="clean" else 2 if row["changed_request"] else 1)
        self.assertTrue(any(r["changed_request"] for r in rows))
        self.assertTrue(any(r["pending_recovery"] for r in rows))

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--baseline"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
