"""Synthetic mechanism replays: bound fresh retries versus explicit manual dispatch."""
import json
import unittest
from unittest.mock import patch
import execution_workbench_decisions as owner
import execution_workbench_sources as sources
from execution_workbench_retention import merge_context
from execution_workbench_round import start
from execution_workbench_cli import dispatch
from test_execution_workbench_sources import Reader
from test_execution_workbench_pending_recovery import fixture,Clock,SCOPES,C,D

OPTIONS=dict(max_urls_per_association=4,max_unique_urls=4)

def inputs(args,**changes):
    plan=owner.prepare_pending_decision_recovery(*args,cell_ids=None,max_batches=36)
    return dict(cell_ids=None,max_batches=36,
        expected_recovery_fingerprint=plan["pending_recovery_fingerprint"],
        fresh_work_fingerprints=[g["fresh_work_fingerprint"] for g in plan["fresh_worklist"]],
        options=OPTIONS,**changes),plan

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            for mode in ("failed_parent","failed_child"):
                args,other=fixture(scope,mode);req,waves=args[:2]
                kw,plan=inputs(args)
                groups={}
                for w in plan["fresh_worklist"]:
                    groups.setdefault((w["task_id"],w["alternative"]),[]).append(w["url"])
                directives=[dict(task_id=t,alternative=a,urls=urls) for (t,a),urls in groups.items()]
                work=merge_context(req,waves)["workbench"]
                deferred=[dict(task_id=t["task_id"],alternative=a) for t in work["next_tasks"]+work["review_queue"]
                    for a in t["alternatives"] or [None] if (t["task_id"],a) not in groups]
                before=Reader({C:"Original recovery fixture body"})
                expected=start(req,waves,directives,max_queries=0,anchors=[],source_reader=before,
                               defer_associations=deferred,**OPTIONS)
                after=Reader({C:"Original recovery fixture body"})
                got=owner.start_pending_decision_fresh_round(*args,**kw,source_reader=after)
                assert got["round"]==expected and got["recovery"]==plan
                assert after.reads==before.reads==[C] and not got["execution_authorized"]
                assert any(x["task_id"]==other for x in deferred)
                rows.append(dict(fixture=scope[0],mode=mode,exact_round=True,exact_recovery=True,
                    manual_directives=len(directives),caller_directives_after=0,manual_deferrals=len(deferred),
                    caller_deferrals_after=0,reads_before=len(before.reads),reads_after=len(after.reads),searches=0))
    return dict(protocol="goal5_pending_fresh_dispatch_replay_v1",cases=rows,
                exact_cases=len(rows),read_calls_before=sum(x["reads_before"] for x in rows),
                read_calls_after=sum(x["reads_after"] for x in rows),
                manual_directives_before=sum(x["manual_directives"] for x in rows),
                manual_deferrals_before=sum(x["manual_deferrals"] for x in rows),
                caller_directives_after=0,caller_deferrals_after=0,actual_market_superiority_proven=False,execution_authorized=False)

class FreshDispatchTests(unittest.TestCase):
    def test_exact_round_and_preserved_unknowns(self):
        self.assertEqual(replay()["exact_cases"],6)

    def test_fail_closed_before_transport(self):
        args,_=fixture(SCOPES[0],"failed_parent");kw,plan=inputs(args)
        reader=Reader({C:"fixture"})
        for bad in (dict(expected_recovery_fingerprint="stale"),dict(fresh_work_fingerprints=["foreign"]),
                    dict(fresh_work_fingerprints=[]),dict(fresh_work_fingerprints=kw["fresh_work_fingerprints"]*2),
                    dict(options=dict(OPTIONS,max_queries=1)),dict(options=dict(OPTIONS,max_unique_urls=0))):
            with self.assertRaises(ValueError):owner.start_pending_decision_fresh_round(*args,**{**kw,**bad},source_reader=reader)
        self.assertEqual(reader.reads,[])
        args,_=fixture(SCOPES[0],"unreviewed_parent");kw,_=inputs(args)
        self.assertFalse(kw["fresh_work_fingerprints"])
        with self.assertRaises(ValueError):owner.start_pending_decision_fresh_round(*args,**kw,source_reader=reader)
        self.assertEqual(reader.reads,[])

    def test_multiple_associations_share_one_read_and_subset_stays_exact(self):
        from test_execution_workbench_pending_decisions import capture
        with patch.object(sources,"datetime",Clock):
            args,_=fixture(SCOPES[0],"failed_parent");req,waves,tid=args[:3]
            old,_=inputs(args)
            current=merge_context(req,waves)["next_request"]
            waves.append(capture(current,[dict(task_id=tid,alternative="Authorized brokerage",urls=[C,D])],
                                 {C:None,D:None}))
            kw,plan=inputs(args)
            reader=Reader({C:"fixture",D:"separate fixture"})
            with self.assertRaises(ValueError):
                owner.start_pending_decision_fresh_round(*args,**old,source_reader=reader)
            with self.assertRaises(ValueError):
                owner.start_pending_decision_fresh_round(*args,**{**kw,"options":dict(OPTIONS,max_unique_urls=1)},source_reader=reader)
            self.assertFalse(reader.reads)
            same_url=[w["fresh_work_fingerprint"] for w in plan["fresh_worklist"] if w["url"]==C]
            self.assertEqual(len(same_url),2)
            got=owner.start_pending_decision_fresh_round(*args,**{**kw,"fresh_work_fingerprints":same_url},source_reader=reader)
            self.assertEqual(reader.reads,[C])
            self.assertEqual({(r["alternative"],r["url"]) for r in got["round"]["collection"]["review_items"]},
                             {("Owned",C),("Authorized brokerage",C)})
            self.assertEqual(got["recovery"],plan)
            self.assertTrue(any(w["url"]==D and w["fresh_work_fingerprint"] not in same_url for w in plan["fresh_worklist"]))

    def test_exact_offline_snapshot_and_no_search(self):
        with patch.object(sources,"datetime",Clock):
            args,_=fixture(SCOPES[0],"failed_parent");kw,_=inputs(args)
            env=dict(operation="pending_decision_fresh_round_snapshot",
                     **dict(zip(("request","waves","task_id","criteria","mappings"),args)),**kw,
                     search_snapshots={},source_snapshots={C:"fixture"})
            got=dispatch(env)
            expected=owner.start_pending_decision_fresh_round(*args,**kw,source_reader=Reader({C:"fixture"}),
                source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        self.assertEqual(got,expected)
        for changes in (dict(search_snapshots={"unscoped":[]}),dict(source_snapshots={C:"fixture",D:"unrelated"}),
                        dict(directives=[])):
            with self.assertRaises(ValueError):dispatch({**env,**changes})

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
