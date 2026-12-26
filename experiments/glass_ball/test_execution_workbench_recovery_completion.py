"""Labeled fixtures only: actual recovery completion, no inferred criterion review."""
import json
import unittest
from datetime import timezone
from unittest.mock import patch
import execution_workbench_decisions as owner
import execution_workbench_sources as sources
from execution_workbench_round import complete,start_retained_review_round
from test_execution_workbench_pending_recovery import fixture,Clock,SCOPES,C
from test_execution_workbench_pending_fresh_dispatch import inputs
from test_execution_workbench_sources import Reader

class Later(Clock):
    @classmethod
    def now(cls,tz=None):return cls(2026,12,25,14,tzinfo=tz or timezone.utc)

def replay():
    rows=[]
    for scope in SCOPES:
        for mode in ("failed_parent","failed_child","unreviewed_parent","unreviewed_child"):
            for outcome in ("SUPPORTS_CONTEXT","PARTIAL","CONTRADICTS","UNKNOWN","UNREVIEWED","FAILED"):
                fresh=mode.startswith("failed");child=mode.endswith("child")
                if not fresh and outcome=="FAILED":continue
                with patch.object(sources,"datetime",Clock):
                    args,other=fixture(scope,mode)
                req,waves,tid,criteria,mapping=args
                req=dict(req,as_of="2026-12-25T14:00:00Z");args=(req,waves,tid,criteria,mapping)
                kw,plan=inputs(args)
                reader=Reader({C:None if outcome=="FAILED" else "Fixture recovery"})
                with patch.object(sources,"datetime",Later):
                    if fresh:r=owner.start_pending_decision_fresh_round(*args,**kw,source_reader=reader)["round"]
                    else:r=start_retained_review_round(req,waves,plan["worksheet"],plan["worksheet"]["batches"][0]["batch_fingerprint"])
                    quote="Fixture recovery" if fresh else "Controlled new child context" if child else "Controlled new unreviewed context"
                    notes=[dict(review_id=x["review_id"],quote=quote,classification=outcome,claim="Fixture",decision_effect="Review")
                           for x in r["collection"]["review_items"]] if outcome not in ("UNREVIEWED","FAILED") else []
                    done=complete(r,notes,recheck_by="2027-01-01T00:00:00Z" if fresh else None)
                post=owner.prepare_pending_decision_recovery(req,done["waves"],tid,criteria,mapping,cell_ids=None,max_batches=36)
                assert any(x["task_id"]==other and x["pending"] for x in done["unresolved"])
                assert done["waves"][:-1]==waves and not post["execution_authorized"]
                assert len(reader.reads)==int(fresh)
                cells=[c for c in post["decision_challenge"]["cells"] if c["alternative"]=="Owned"]
                charge=next(c for c in cells if c["criterion"]["key"]=="charge")
                if outcome in ("UNREVIEWED","FAILED"):
                    assert charge["pending_source_context"] and charge["status"]=="PENDING_RETAINED_SOURCE_CONTEXT"
                else:
                    assert not charge.get("pending_source_context")
                    if child:assert charge["status"]=="UNMAPPED_ACTIVE_CHILD_CONTEXT"
                    elif outcome=="SUPPORTS_CONTEXT":assert charge["status"]=="CONTEXT_FOR_INDEPENDENT_REVIEW"
                    else:
                        assert charge["status"]=="UNMAPPED_ACTIVE_PARENT_COUNTEREVIDENCE", (scope,mode,outcome,charge["status"])
                        assert set(charge["unmapped_parent_counterevidence_ids"])=={n["review_id"] for n in notes}
                    if outcome!="SUPPORTS_CONTEXT":
                        assert {n["review_id"] for n in notes} <= {n["review_id"] for n in post["decision_challenge"]["active_counterevidence"]}
                        assert charge not in post["decision_challenge"]["independent_review_queue"]
                rows.append(dict(fixture=scope[0],mode=mode,outcome=outcome,source_reads=len(reader.reads),
                                 recovered_cell_status=charge["status"],unrelated_pending_preserved=True,
                                 original_history_preserved=True))
    return dict(protocol="goal5_recovery_completion_replay_v1",cases=rows,count=len(rows),
                actual_market_superiority_proven=False,execution_authorized=False)

class RecoveryCompletionTests(unittest.TestCase):
    def test_fresh_and_retained_completion_keep_adverse_and_unreviewed_context(self):
        self.assertEqual(replay()["count"],66)

    def test_adverse_parent_stays_unresolved_until_explicit_scope_assessment(self):
        from test_execution_workbench_pending_decisions import mutation
        from execution_workbench_priority_value import prioritize
        with patch.object(sources,"datetime",Clock):
            args,policy=mutation(SCOPES[0],"failed_parent")
        req,waves,tid,criteria,mapping,measures,observations=args
        req=dict(req,as_of="2026-12-25T14:00:00Z")
        recovery_args=(req,waves,tid,criteria,mapping)
        kw,_=inputs(recovery_args)
        with patch.object(sources,"datetime",Later):
            r=owner.start_pending_decision_fresh_round(*recovery_args,**kw,source_reader=Reader({C:"Partial context"}))["round"]
            note=dict(review_id=r["collection"]["review_items"][0]["review_id"],quote="Partial context",
                      classification="PARTIAL",claim="Fixture",decision_effect="Review")
            done=complete(r,[note],recheck_by="2027-01-01T00:00:00Z")
        queue=prioritize(req,done["waves"],tid,criteria,mapping,measures,observations,policy)
        own=[q for q in queue["queue"] if q["alternative"]=="Owned"]
        self.assertTrue(all(q["unmapped_parent_counterevidence_ids"]==[note["review_id"]] for q in own))
        self.assertTrue(all(not q["conditionally_nondecisive"] for q in own))
        self.assertTrue(all(q["route"]!="VERIFY_CONDITIONAL_BLOCKER" for q in own))
        updated=[{**m,"review_ids":[*m["review_ids"],note["review_id"]]} if m["alternative"]=="Owned" else m for m in mapping]
        challenge=owner.challenge(req,done["waves"],tid,criteria,updated)
        charge=next(c for c in challenge["cells"] if c["alternative"]=="Owned" and c["criterion"]["key"]=="charge")
        self.assertEqual(charge["status"],"INCOMPLETE_CONTEXT")
        self.assertNotIn("unmapped_parent_counterevidence_ids",charge)
        self.assertFalse(challenge["execution_authorized"])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
