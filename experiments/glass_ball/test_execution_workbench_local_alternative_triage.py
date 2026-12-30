"""Controlled arithmetic scope replays; local triage only, never qualification."""
import json
import unittest
from unittest.mock import patch
import execution_workbench_sources as sources
from execution_workbench_numeric import compare,_compare,_source_bodies
from execution_workbench_priority_value import prioritize
from test_execution_workbench_pending_recovery import SCOPES,Clock
from test_execution_workbench_pending_decisions import baseline,capture,C
from test_execution_workbench_parent_scope_mapping import case
from test_execution_workbench_recovery_completion import Later
from test_execution_workbench_sources import B
from execution_workbench_retention import merge_context,_validate_history

def row(packet,alternative,key="charge"):
    return next(r for c in packet["comparisons"] if c["criterion"]==key for r in c["cells"] if r["alternative"]==alternative)

def replay():
    result=[]
    for scope in SCOPES:
        for mode in ("failed_parent","unreviewed_parent"):
            for classification in ("PARTIAL","UNKNOWN","CONTRADICTS"):
                args,cells,rid,_=case(scope,mode,classification);clean,policy=baseline(scope)
                no_adverse=compare(*clean)
                full=(*args,*clean[5:])
                got=prioritize(*full,policy)
                packet=got["numeric_comparison"]; bad=row(packet,"Owned"); other=row(packet,"Authorized brokerage")
                assert bad["local_quote_value_for_triage"] is None
                assert other["value"] is None and all(not c["differences"] for c in packet["comparisons"])
                assert not got["execution_authorized"] and not got["opportunity_rejected"]
                expected=row(no_adverse,"Authorized brokerage")["local_quote_value_for_triage"] if classification!="CONTRADICTS" else None
                assert other["local_quote_value_for_triage"]==expected,(scope,mode,classification,other)
                if expected is not None:
                    assert other["other_alternative_counterevidence_ids"]==[rid]
                    assert "TASK_CONTEXT_UNRESOLVED" in other["reasons"]
                    q=next(r for r in got["queue"] if r["alternative"]=="Authorized brokerage" and r["criterion"]["key"]=="charge")
                    assert q["route"]=="REVIEW_CONDITIONAL_SATISFACTION"
                    assert q["constraint_tests"][0]["status"]=="CONDITIONAL_SATISFACTION"
                else:assert "other_alternative_counterevidence_ids" not in other
                result.append(dict(fixture=scope[0],mode=mode,classification=classification,
                    exact_local_quote_preserved=expected is not None,affected_local_held=True,
                    full_arithmetic_held=True,original_counterevidence_retained=True))
    return dict(protocol="goal5_local_alternative_triage_replay_v1",cases=result,count=len(result),
        unaffected_quote_restorations=sum(r["exact_local_quote_preserved"] for r in result),
        full_arithmetic_held=len(result),actual_market_superiority_proven=False,execution_authorized=False)

class LocalAlternativeTriageTests(unittest.TestCase):
    def test_exact_local_only_triage_with_unrelated_incomplete_note(self):
        self.assertEqual(replay()["unaffected_quote_restorations"],12)

    def test_overlap_and_explicit_task_conflict_are_not_relaxed(self):
        for url in (B,C):
            with patch.object(sources,"datetime",Clock):
                args,policy=baseline(SCOPES[0])
            req,waves,tid=args[:3];req=dict(req,as_of="2026-12-25T14:00:00Z");args[0]=req
            current=merge_context(req,waves)["next_request"]
            # Same original source URL OR identical original bytes must keep
            # cross-alternative applicability uncertain.
            with patch.object(sources,"datetime",Later):
                w=capture(current,[dict(task_id=tid,alternative="Owned",urls=[url])],{url:"9.25 USD per eligible unit per month"})
            w["notes"][0]["classification"]="PARTIAL";waves.append(w)
            got=compare(*args)
            self.assertIsNone(row(got,"Authorized brokerage")["local_quote_value_for_triage"])
            self.assertFalse(got["comparisons"][0]["differences"])
        args,_,_,_=case(SCOPES[0],"failed_parent","UNKNOWN");clean,_=baseline(SCOPES[0])
        packet=compare(*args,*clean[5:])["decision_challenge"]
        for route in ("RESOLVE_CONFLICT","DEFER_PREREQUISITES"):
            got=_compare({**packet,"task_route":route},*clean[5:],source_bodies=_source_bodies(_validate_history(args[1])))
            self.assertIsNone(row(got,"Authorized brokerage")["local_quote_value_for_triage"])

    def test_unrelated_partial_does_not_hide_exact_other_conditional_breach(self):
        args,_,rid,_=case(SCOPES[0],"failed_parent","PARTIAL")
        clean,policy=baseline(SCOPES[0]);policy["constraints"][0]["threshold"]="8.00"
        out=prioritize(*args,*clean[5:],policy)
        q={(r["criterion"]["key"],r["alternative"]):r for r in out["queue"]}
        self.assertEqual(q["charge","Authorized brokerage"]["route"],"VERIFY_CONDITIONAL_BLOCKER")
        self.assertEqual(q["time","Authorized brokerage"]["route"],"DEFER_PENDING_BLOCKER_REVIEW")
        self.assertEqual(q["charge","Owned"]["route"],"MAP_RETAINED_PARENT_COUNTEREVIDENCE")
        self.assertEqual(q["time","Owned"]["route"],"MAP_RETAINED_PARENT_COUNTEREVIDENCE")
        self.assertFalse(out["opportunity_rejected"]);self.assertIsNone(out["selected_alternative"])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
