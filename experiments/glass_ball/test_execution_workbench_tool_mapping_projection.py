"""Exact parent and child assessment, no transport, independently prepared baseline."""
import json
import unittest
from unittest.mock import patch
import execution_workbench_tools as tool
import execution_workbench_sources as sources
from execution_workbench_retention import merge_context
from test_execution_workbench_tools import inputs
from test_execution_workbench_pending_recovery import SCOPES,Clock,C
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_sources import B
from test_execution_workbench import request

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            _,p,impls=inputs();req=request(*scope)
            prep=tool.prepare_tool_choice(req,[],p,impls,[]);req=prep["request"]
            for kind in ("parent","child"):
                tid=prep["parent_task_id"] if kind=="parent" else prep["criterion_links"]["capability"]
                for mode in ("new_contrary","retained_partial","pending"):
                    wave=capture(req,[dict(task_id=tid,alternative="Provider X",urls=[C])],{C:"Adverse fixture"})
                    wave["notes"][0]["classification"]="CONTRADICTS" if mode=="new_contrary" else "PARTIAL"
                    waves=[wave]
                    if mode=="pending":
                        waves.append(capture(req,[dict(task_id=tid,alternative="Provider X",urls=[B])],{B:None},reviewed=False))
                    active=merge_context(req,waves)["next_request"] if mode=="retained_partial" else req
                    with patch.object(tool,"_project_history",wraps=tool._project_history) as counter:
                        prior=tool.prepare_tool_choice(active,waves,p,impls,[])
                        rid=wave["notes"][0]["review_id"]
                        if kind=="parent":
                            cell=next(c for c in prior["decision_challenge"]["cells"] if c["criterion"]["key"]=="capability" and c["alternative"]=="Provider X")
                            assessments=[dict(cell_id=cell["cell_id"],review_id=rid,scope_match="MATCHED_CONTEXT")]
                            mapping,conflicts=tool._merge_parent_assessments(prior["decision_challenge"],[],assessments)
                            method=tool.map_tool_choice_parent_counterevidence_context
                            protocol="goal5_exact_tool_parent_counterevidence_mapping_v1"
                        else:
                            assessments=[dict(review_id=rid,scope_match="MATCHED_CONTEXT")]
                            mapping,conflicts=tool._merge_child_assessments(prior["decision_challenge"],[],assessments)
                            method=tool.map_tool_choice_context
                            protocol="goal5_exact_child_scope_mapping_v1"
                        updated=tool.prepare_tool_choice(prior["request"],waves,p,impls,mapping)
                        full=dict(protocol=protocol,prior_mappings=[],assessments=assessments,mappings=mapping,
                                  assessment_conflicts=conflicts,choice=updated,matched_scope_authenticated=False,
                                  execution_authorized=False,authority=tool.NOT_AUTHORIZED)
                        expected=dict(full,context_mapping_fingerprint=tool._fingerprint(full))
                        baseline_count=counter.call_count
                    with patch.object(tool,"_project_history",wraps=tool._project_history) as counter:
                        result=method(active,waves,p,impls,[],assessments)
                    assert result==expected
                    assert counter.call_count<baseline_count
                    assert not result["execution_authorized"]
                    if mode=="pending":assert result["choice"]["pending_recovery"]
                    rows.append(dict(fixture=scope[0],kind=kind,mode=mode,baseline_projections=baseline_count,
                        actual_projections=counter.call_count,complete_receipt_equal=True,pending_recovery=bool(result["choice"].get("pending_recovery"))))
    return dict(protocol="goal5_tool_mapping_projection_replay_v1",cases=rows,count=len(rows),execution_authorized=False)

class MappingProjectionTests(unittest.TestCase):
    def test_exact_mapping_receipt_retained_projection_reuse(self):
        self.assertEqual(replay()["count"],18)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
