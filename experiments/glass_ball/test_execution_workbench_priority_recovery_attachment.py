"""Controlled integrated priority/recovery preparation, no source transport."""
import json
import unittest
from unittest.mock import patch
import execution_workbench_priority_round as owner
import execution_workbench_decisions as decisions
import execution_workbench_sources as sources
from execution_workbench_priority_value import _prioritize
from execution_workbench_numeric import _compare,_source_bodies
from execution_workbench_retention import _validate_history
from test_execution_workbench_pending_recovery import fixture,Clock,SCOPES
from test_execution_workbench_pending_decisions import baseline

def reconstruct(prep):
    attachment=prep["pending_recovery"]
    assert attachment["decision_challenge_location"]=="priority.numeric_comparison.decision_challenge"
    return {**attachment["receipt"],"decision_challenge":prep["priority"]["numeric_comparison"]["decision_challenge"]}

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            for mode in ("failed_parent","unreviewed_parent","failed_child","unreviewed_child"):
                args,other=fixture(scope,mode);orig,policy=baseline(scope);full=(*args,*orig[5:],policy)
                # Competent former separate path: one priority preparation
                # on original history, then one independent recovery call.
                req,waves,tid,criteria,mappings=args;v=_validate_history(waves)
                prior=decisions._challenge(req,v,tid,criteria,mappings)
                expected=owner._materialize_priority(req,v,tid,_prioritize(_compare(prior,*orig[5:],source_bodies=_source_bodies(v)),policy))
                recovery=decisions.prepare_pending_decision_recovery(*args,cell_ids=None,max_batches=36)
                with patch.object(owner,"_validate_history",wraps=owner._validate_history) as val,patch.object(owner,"_challenge",wraps=owner._challenge) as decision,patch.object(owner,"_project_history",wraps=owner._project_history) as proj:
                    got=owner.prepare_priority(*full)
                assert val.call_count==1 and proj.call_count==2 and decision.call_count==1
                assert {k:v for k,v in got.items() if k!="pending_recovery"}==expected
                assert reconstruct(got)==recovery
                assert "decision_challenge" not in got["pending_recovery"]["receipt"]
                assert all(r["route"]=="RECOVER_PENDING_SOURCE_CONTEXT" for r in got["priority"]["queue"] if r["cell_id"] in recovery["selected_cell_ids"])
                assert any(x["task_id"]==other for x in recovery["worksheet"]["deferred_observations"])
                literal=owner.prepare_literal_priority(*args,orig[5],policy)
                assert reconstruct(literal["preparation"])==recovery
                assert not got["execution_authorized"] and not literal["execution_authorized"]
                rows.append(dict(fixture=scope[0],mode=mode,full_recovery_exact=True,priority_exact=True,
                    history_validations_before=2,history_validations_after=val.call_count,full_challenge_copies_after=1,
                    fresh_groups=len(recovery["fresh_worklist"]),retained_batches=len(recovery["retained_batch_links"])))
    return dict(protocol="goal5_priority_recovery_attachment_replay_v1",cases=rows,count=len(rows),
        history_validations_before=sum(x["history_validations_before"] for x in rows),
        history_validations_after=sum(x["history_validations_after"] for x in rows),
        full_challenge_copies_after=sum(x["full_challenge_copies_after"] for x in rows),
        actual_market_superiority_proven=False,execution_authorized=False)

class PriorityRecoveryAttachmentTests(unittest.TestCase):
    def test_exact_original_recovery_and_priority_without_redundant_history(self):
        self.assertEqual(replay()["count"],12)

    def test_clean_inputs_no_attachment_or_recovery_transport(self):
        orig,policy=baseline(SCOPES[0])
        self.assertNotIn("pending_recovery",owner.prepare_priority(*orig,policy))
        self.assertNotIn("pending_recovery",owner.prepare_literal_priority(*orig[:6],policy)["preparation"])
        args,_=fixture(SCOPES[0],"unreviewed_child")
        full=(*args,*orig[5:],policy)
        # This is preparation/read-only; explicit no-search budget.
        opts=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA")
        got=owner.start_priority(*full,directives=[],options=opts)
        self.assertEqual(reconstruct(got),decisions.prepare_pending_decision_recovery(*args,cell_ids=None,max_batches=36))
        self.assertIsNone(got["round"]["collection"])
        self.assertFalse(got["execution_authorized"])

    def test_attached_original_fingerprint_binds_existing_fresh_and_retained_paths(self):
        from execution_workbench_round import start_retained_review_round
        from test_execution_workbench_sources import Reader
        orig,policy=baseline(SCOPES[0])
        for mode in ("failed_parent","unreviewed_parent","failed_child","unreviewed_child"):
            with patch.object(sources,"datetime",Clock):
                args,_=fixture(SCOPES[0],mode)
                recovery=reconstruct(owner.prepare_priority(*args,*orig[5:],policy))
                if mode.startswith("failed"):
                    ids=[w["fresh_work_fingerprint"] for w in recovery["fresh_worklist"]]
                    reader=Reader({w["url"]:"Recovered fixture" for w in recovery["fresh_worklist"]})
                    got=decisions.start_pending_decision_fresh_round(*args,cell_ids=None,max_batches=36,
                        expected_recovery_fingerprint=recovery["pending_recovery_fingerprint"],
                        fresh_work_fingerprints=ids,options=dict(max_urls_per_association=1,max_unique_urls=1),
                        source_reader=reader)
                    self.assertEqual(len(reader.reads),1)
                    self.assertEqual(got["recovery"],recovery)
                    self.assertFalse(got["execution_authorized"])
                else:
                    batch=recovery["retained_batch_links"][0]["batch_fingerprint"]
                    got=start_retained_review_round(*args[:2],recovery["worksheet"],batch)
                    self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
                    self.assertFalse(got["execution_authorized"])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
