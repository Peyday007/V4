"""General opportunity criterion mapping shares exact retained input, synthetic only."""
import json
import unittest
from unittest.mock import patch
import execution_workbench_sources as sources
import execution_workbench_decisions as owner
from test_execution_workbench_pending_recovery import Clock
from test_execution_workbench_criterion_mapping import case,SCOPES,C,D,capture

def replay():
    records=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            for mode in ("matched","conflicting_scope","pending_parent","pending_child"):
                args,_,ids=case(scope)
                req,waves,tid,criteria,mappings=args[:5]
                if mode.startswith("pending"):
                    child=next(x["task_id"] for x in waves[-1]["collection"]["review_items"] if x["review_id"]==ids[C])
                    target=tid if mode=="pending_parent" else child
                    url="https://five.example/terms"
                    waves.append(capture(req,[dict(task_id=target,alternative="Owned",urls=[url])],{url:None},reviewed=False))
                assessed=[dict(review_id=ids[u],scope_match="MISMATCH" if u==C and mode=="conflicting_scope" else "MATCHED_CONTEXT") for u in (C,D)]
                # Competent baseline: independently recompute both challenges from exact original waves.
                checked=owner._validate_history(waves)
                with patch.object(owner,"_project_history",wraps=owner._project_history) as proj:
                    prior=owner._challenge(req,checked,tid,criteria,mappings)
                    result,conflicts=owner._merge_child_assessments(prior,mappings,assessed)
                    updated=owner._challenge(req,checked,tid,criteria,result)
                    baseline_count=proj.call_count
                expected=dict(protocol="goal5_exact_criterion_scope_mapping_v1",prior_mappings=mappings,
                    assessments=assessed,mappings=result,assessment_conflicts=conflicts,decision_challenge=updated,
                    matched_scope_authenticated=False,execution_authorized=False,authority=owner.NOT_AUTHORIZED)
                expected=dict(expected,context_mapping_fingerprint=owner._fingerprint(expected))
                with patch.object(owner,"_project_history",wraps=owner._project_history) as proj:
                    actual=owner.map_criterion_context(req,waves,tid,criteria,mappings,assessed)
                assert actual==expected and baseline_count==2 and proj.call_count==1
                pending=sum(bool(c.get("pending_source_context")) for c in updated["cells"])
                if mode.startswith("pending"):assert pending
                if mode=="conflicting_scope":assert conflicts
                records.append(dict(fixture=scope[0],mode=mode,baseline_projections=baseline_count,actual_projections=proj.call_count,
                    full_receipt_equal=True,pending_cells=pending,scope_conflicts=len(conflicts)))
    return dict(protocol="goal5_generic_criterion_projection_replay_v1",cases=records,count=len(records),execution_authorized=False)

class ProjectionTests(unittest.TestCase):
    def test_exact_generic_mapping_and_pending_controls(self):
        self.assertEqual(replay()["count"],12)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
