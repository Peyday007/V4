"""Decision-scoped pending original recovery; all cases labeled fixtures."""
import json
import unittest
from datetime import datetime,timezone
from unittest.mock import patch

import execution_workbench_decisions as owner
import execution_workbench_sources as sources
from execution_intelligence import _fingerprint
from execution_workbench import build
from execution_workbench_retention import merge_context,_validate_history,_project_history
from execution_workbench_cache import _pending_review_plan
from execution_workbench_round import start_retained_review_round
from test_execution_workbench_pending_decisions import mutation,baseline,capture,SCOPES,C,D

class Clock(datetime):
    @classmethod
    def now(cls,tz=None):return cls(2026,12,25,13,tzinfo=tz or timezone.utc)

def fixture(scope,mode):
    args,policy=mutation(scope,mode);req,waves=args[:2]
    current=merge_context(req,waves)["next_request"]
    other=next(t["task_id"] for t in build(current)["next_tasks"] if t["lever"]=="buyer")
    waves.append(capture(current,[dict(task_id=other,alternative=None,urls=[D])],{D:"Unrelated fixture body"},reviewed=False))
    return args[:5],other

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            for mode in ("failed_parent","unreviewed_parent","failed_child","unreviewed_child"):
                args,other=fixture(scope,mode);req,waves=args[:2]
                challenge=owner.challenge(*args)
                pending=[c for c in challenge["cells"] if c.get("pending_source_context")]
                # Competent caller manually joins pending cell associations to the separately generated worksheet.
                allowed={(p["task_id"],p["alternative"]) for c in pending for p in c["pending_source_context"]}
                validated=_validate_history(waves);merged=_project_history(req,validated)
                exclusions={(p["task_id"],p["alternative"]) for u in merged["unresolved"] for p in u["pending"]}-allowed
                manual=_pending_review_plan(merged["next_request"],validated,merged,excluded=exclusions)
                with patch.object(owner,"_validate_history",wraps=owner._validate_history) as val,patch.object(owner,"_project_history",wraps=owner._project_history) as proj:
                    got=owner.prepare_pending_decision_recovery(*args,cell_ids=None,max_batches=36)
                assert val.call_count==1 and proj.call_count==1
                assert got["worksheet"]==manual and got["decision_challenge"]==challenge
                assert len(got["association_links"])==len(allowed)==1
                assert set(got["association_links"][0]["affected_cell_ids"])=={c["cell_id"] for c in pending}
                assert any(x["task_id"]==other for x in manual["deferred_observations"])
                assert not got["execution_authorized"]
                if mode.startswith("failed"):
                    assert len(got["fresh_worklist"])==1 and got["fresh_worklist"][0]["url"]==C and not manual["batches"]
                else:
                    assert len(got["retained_batch_links"])==1 and not got["fresh_worklist"]
                    b=manual["batches"][0]
                    actual=start_retained_review_round(req,waves,got["worksheet"],b["batch_fingerprint"])
                    assert actual["collection"]["metrics"]["reader_calls"]==0 and not actual["execution_authorized"]
                    assert {x["url"] for x in actual["collection"]["review_items"]}=={C}
                rows.append(dict(fixture=scope[0],mode=mode,exact_worksheet=True,exact_decision=True,worksheet_digest=_fingerprint(manual),
                    source_cell_links_before=len(pending),unique_association_work_after=1,
                    cell_links_preserved=len(pending),fresh_recheck_groups=len(got["fresh_worklist"]),
                    retained_batch_groups=len(got["retained_batch_links"]),unrelated_deferred=True,actual_reader_calls=0))
    return dict(protocol="goal5_pending_decision_recovery_replay_v1",cases=rows,exact_cases=len(rows),
        repeated_cell_association_rows=sum(x["source_cell_links_before"] for x in rows),
        unique_work_associations=sum(x["unique_association_work_after"] for x in rows),
        fresh_recheck_groups=sum(x["fresh_recheck_groups"] for x in rows),
        retained_batch_groups=sum(x["retained_batch_groups"] for x in rows),
        actual_reader_calls=0,actual_market_superiority_proven=False,execution_authorized=False)

class PendingRecoveryTests(unittest.TestCase):
    def test_failed_and_retained_paths_preserve_exact_scope_and_originals(self):
        self.assertEqual(replay()["exact_cases"],12)

    def test_explicit_cell_selection_deduplicates_parent_but_does_not_hide_other_cells(self):
        from execution_workbench_cli import dispatch
        args,_=fixture(SCOPES[0],"unreviewed_parent")
        prior=owner.challenge(*args)
        ids=[c["cell_id"] for c in prior["cells"] if c.get("pending_source_context")]
        self.assertEqual(len(ids),2)
        got=owner.prepare_pending_decision_recovery(*args,cell_ids=[ids[0]],max_batches=0)
        self.assertEqual(got["association_links"][0]["selected_cell_ids"],[ids[0]])
        self.assertEqual(set(got["association_links"][0]["affected_cell_ids"]),set(ids))
        self.assertEqual(len(got["worksheet"]["deferred_batches"]),1)
        self.assertFalse(got["worksheet"]["batches"])
        self.assertFalse(got["retained_batch_links"][0]["admitted"])
        env=dict(operation="prepare_pending_decision_recovery",**dict(zip(("request","waves","task_id","criteria","mappings"),args)),
            cell_ids=[ids[0]],max_batches=0)
        self.assertEqual(dispatch(env),got)
        for bad in ([],[ids[0],ids[0]],["stale"],[next(c["cell_id"] for c in prior["cells"] if not c.get("pending_source_context"))]):
            with self.assertRaises(ValueError):owner.prepare_pending_decision_recovery(*args,cell_ids=bad,max_batches=0)

    def test_clean_or_empty_history_never_creates_recovery(self):
        args,_=baseline(SCOPES[0]);args=args[:5]
        got=owner.prepare_pending_decision_recovery(*args,cell_ids=None,max_batches=36)
        self.assertEqual(got["association_links"],[])
        self.assertEqual(got["fresh_worklist"],[])
        self.assertEqual(got["retained_batch_links"],[])
        self.assertFalse(got["execution_authorized"])
        empty=list(args);empty[1]=[];empty[4]=[]
        self.assertFalse(owner.prepare_pending_decision_recovery(*empty,cell_ids=None,max_batches=36)["association_links"])

    def test_failed_read_can_reuse_later_exact_original_without_a_retry(self):
        with patch.object(sources,"datetime",Clock):
            args,_=mutation(SCOPES[0],"failed_parent")
        req,waves,tid,criteria,mappings=args[:5]
        current=dict(req,as_of="2026-12-26T00:00:00Z")
        other=next(t["task_id"] for t in build(current)["next_tasks"] if t["lever"]=="buyer")
        class Later(datetime):
            @classmethod
            def now(cls,tz=None):return cls(2026,12,26,1,tzinfo=tz or timezone.utc)
        with patch.object(sources,"datetime",Later):
            waves.append(capture(current,[dict(task_id=other,alternative=None,urls=[C])],{C:"Later recovered fixture"}))
        current=dict(req,as_of="2026-12-26T02:00:00Z")
        got=owner.prepare_pending_decision_recovery(current,waves,tid,criteria,mappings,cell_ids=None,max_batches=36)
        self.assertFalse(got["fresh_worklist"])
        self.assertTrue(got["worksheet"]["batches"])
        b=got["worksheet"]["batches"][0]
        r=start_retained_review_round(current,waves,got["worksheet"],b["batch_fingerprint"])
        self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual({row["task_id"] for row in r["collection"]["review_items"]},{tid})

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
