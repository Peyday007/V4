"""Exact tool-choice recovery routes; synthetic mechanism fixtures only."""
import json
import unittest
from unittest.mock import patch
import execution_workbench_sources as sources
from execution_workbench_tools import prepare_tool_choice,start_tool_choice
from execution_workbench_decisions import prepare_pending_decision_recovery
from test_execution_workbench_tools import inputs
from test_execution_workbench_pending_recovery import SCOPES,Clock,C
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench import request

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            for mode in ("failed_parent","captured_parent","failed_child","captured_child"):
                req,p,impls=inputs();req=request(*scope)
                pre=prepare_tool_choice(req,[],p,impls,[]);req=pre["request"]
                task=pre["parent_task_id"] if mode.endswith("parent") else pre["criterion_links"]["capability"]
                waves=[capture(req,[dict(task_id=task,alternative="Provider X",urls=[C])],
                    {C:None if mode.startswith("failed") else "Captured fixture"},reviewed=False)]
                got=prepare_tool_choice(req,waves,p,impls,[])
                expected=prepare_pending_decision_recovery(got["request"],waves,got["parent_task_id"],got["criteria"],[],cell_ids=None,max_batches=36)
                a=got["pending_recovery"]
                assert {**a["receipt"],"decision_challenge":got["decision_challenge"]}==expected
                assert a["decision_challenge_location"]=="decision_challenge"
                held=set(expected["selected_cell_ids"])
                public=[r for r in got["routes"] if r["cell_id"] in held and r["task_id"]]
                assert all(r["route"]=="RECOVER_PENDING_SOURCE_CONTEXT" for r in public)
                assert not any(r["criterion"] in {q["criterion"] for q in public} for r in got["public_associations"])
                actual=[r for r in got["routes"] if r["criterion"]=="actual_permission"]
                assert all(r["route"]=="ACTUAL_PERMISSION_RECEIPT_REQUIRED" for r in actual)
                assert not got["execution_authorized"]
                result=start_tool_choice(req,waves,p,impls,[],directives=[],
                    options=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[]))
                assert result["choice"]==got and result["round"]["collection"] is None
                rows.append(dict(fixture=scope[0],mode=mode,exact_recovery=True,
                    pending_cells=len(held),public_recovery_cells=len(public),source_reads=0,actual_gates_preserved=True))
    return dict(protocol="goal5_tool_pending_recovery_replay_v1",count=len(rows),cases=rows,
                actual_market_superiority_proven=False,execution_authorized=False)

class ToolRecoveryTests(unittest.TestCase):
    def test_existing_recovery_exact_and_no_transport(self):
        self.assertEqual(replay()["count"],12)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
