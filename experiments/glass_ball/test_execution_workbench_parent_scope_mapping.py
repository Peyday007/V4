"""Controlled exact parent-counterevidence scope assessments; no market proof."""
import json
import unittest
from unittest.mock import patch
import execution_workbench_decisions as owner
import execution_workbench_sources as sources
from execution_workbench_round import complete,start_retained_review_round
from execution_workbench_cli import dispatch
from test_execution_workbench_pending_recovery import fixture,Clock,SCOPES,C
from test_execution_workbench_pending_fresh_dispatch import inputs
from test_execution_workbench_recovery_completion import Later
from test_execution_workbench_sources import Reader

def case(scope,mode,classification):
    with patch.object(sources,"datetime",Clock):
        args,other=fixture(scope,mode)
    req,waves,tid,criteria,mappings=args
    req=dict(req,as_of="2026-12-25T14:00:00Z")
    args=(req,waves,tid,criteria,mappings)
    kw,plan=inputs(args)
    fresh=mode=="failed_parent"
    with patch.object(sources,"datetime",Later):
        if fresh:r=owner.start_pending_decision_fresh_round(*args,**kw,source_reader=Reader({C:"Fixture adverse"}))["round"]
        else:r=start_retained_review_round(req,waves,plan["worksheet"],plan["worksheet"]["batches"][0]["batch_fingerprint"])
        note=dict(review_id=r["collection"]["review_items"][0]["review_id"],
                  quote="Fixture adverse" if fresh else "Controlled new unreviewed context",
                  classification=classification,claim="Fixture",decision_effect="Review")
        done=complete(r,[note],recheck_by="2027-01-01T00:00:00Z" if fresh else None)
    args=(req,done["waves"],tid,criteria,mappings)
    packet=owner.challenge(*args)
    cells=[c for c in packet["cells"] if c.get("unmapped_parent_counterevidence_ids")]
    assert len(cells)==2
    return args,cells,note["review_id"],other

def replay():
    result=[]
    for scope in SCOPES:
        for mode in ("failed_parent","unreviewed_parent"):
            for classification in ("PARTIAL","CONTRADICTS","UNKNOWN"):
                args,cells,rid,_=case(scope,mode,classification)
                charge=next(c for c in cells if c["criterion"]["key"]=="charge")
                time=next(c for c in cells if c["criterion"]["key"]=="time")
                for state in ("MATCHED_CONTEXT","MISMATCH","UNKNOWN"):
                    # Competent baseline: explicit manual criterion association,
                    # preserving prior scope and marking mixed scope UNKNOWN.
                    prior=args[4];manual=[{**m,"review_ids":list(m["review_ids"])} for m in prior]
                    old=next(m for m in manual if m["criterion"]=="charge" and m["alternative"]=="Owned")
                    old["review_ids"].append(rid)
                    old["scope_match"]="MATCHED_CONTEXT" if state=="MATCHED_CONTEXT" else "UNKNOWN"
                    expected=owner.challenge(*args[:4],manual)
                    a=dict(cell_id=charge["cell_id"],review_id=rid,scope_match=state)
                    with patch.object(owner,"_validate_history",wraps=owner._validate_history) as validate,patch.object(owner,"_project_history",wraps=owner._project_history) as project:
                        got=owner.map_parent_counterevidence_context(*args,[a])
                    assert validate.call_count==1 and project.call_count==1
                    assert got["mappings"]==manual and got["decision_challenge"]==expected
                    assert len(got["assessment_conflicts"])==int(state!="MATCHED_CONTEXT")
                    assert got["prior_mappings"]==prior and got["assessments"]==[a]
                    assert time in expected["remaining_research"] and not got["execution_authorized"]
                    assert all(x["review_id"]!=rid for x in charge["evidence"])
                    result.append(dict(fixture=scope[0],mode=mode,classification=classification,state=state,
                                       exact_mapping=True,exact_decision=True,other_affected_cell_retained=True,
                                       history_validations=validate.call_count,history_projections=project.call_count))
    return dict(protocol="goal5_parent_counterevidence_mapping_replay_v1",cases=result,count=len(result),
                manual_mapping_updates_before=len(result),manual_mapping_updates_after=0,
                actual_market_superiority_proven=False,execution_authorized=False)

class ParentMappingTests(unittest.TestCase):
    def test_exact_matched_scope_and_preserve_other_cells(self):
        self.assertEqual(replay()["count"],54)

    def test_same_parent_id_requires_explicit_per_cell_assessment(self):
        args,cells,rid,_=case(SCOPES[0],"failed_parent","PARTIAL")
        assessments=[dict(cell_id=c["cell_id"],review_id=rid,scope_match="MATCHED_CONTEXT") for c in cells]
        got=owner.map_parent_counterevidence_context(*args,assessments)
        self.assertEqual(sum(rid in m["review_ids"] for m in got["mappings"]),2)
        self.assertFalse(any(c.get("unmapped_parent_counterevidence_ids") for c in got["decision_challenge"]["cells"]))
        self.assertFalse(got["decision_challenge"]["independent_review_queue"]==got["decision_challenge"]["cells"])
        env=dict(operation="map_parent_counterevidence_context",**dict(zip(("request","waves","task_id","criteria","mappings"),args)),assessments=assessments)
        self.assertEqual(dispatch(env),got)
        for bad in ([],[assessments[0],assessments[0]],[{**assessments[0],"cell_id":"stale"}],
                    [{**assessments[0],"review_id":"foreign"}],[{**assessments[0],"scope_match":"INFERRED"}],
                    [{k:v for k,v in assessments[0].items() if k!="cell_id"}]):
            with self.assertRaises(ValueError):owner.map_parent_counterevidence_context(*args,bad)
        with self.assertRaises(ValueError):owner.map_parent_counterevidence_context(*args[:4],got["mappings"],assessments)
        with self.assertRaises(ValueError):owner.map_parent_counterevidence_context(dict(args[0],as_of="2027-01-01T00:00:00Z"),*args[1:],[assessments[0]])

    def test_no_parent_mapping_through_child_or_other_alternative(self):
        args,cells,rid,_=case(SCOPES[0],"unreviewed_parent","UNKNOWN")
        other=next(c for c in owner.challenge(*args)["cells"] if c["alternative"]=="Authorized brokerage")
        with self.assertRaises(ValueError):
            owner.map_parent_counterevidence_context(*args,[dict(cell_id=other["cell_id"],review_id=rid,scope_match="MATCHED_CONTEXT")])
        with self.assertRaises(ValueError):
            owner.map_criterion_context(*args,[dict(review_id=rid,scope_match="MATCHED_CONTEXT")])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
