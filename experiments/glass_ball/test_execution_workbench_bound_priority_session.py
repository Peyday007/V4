"""Exact current priority continuation in the existing immutable session."""
from copy import deepcopy
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
from unittest.mock import patch

import execution_workbench_continuation as co
import execution_workbench_priority_round as pr
from execution_workbench_archive import pack,complete_and_archive
from execution_workbench_round import complete
from test_execution_workbench_bound_constraints import (
    continuation_fixture,BASIS,BASIS_TIME,BASIS_DAYS)
import test_execution_workbench_bound_constraints as fixture
from test_execution_workbench_sources import Reader


class Clock(datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,25,14,0,tzinfo=timezone.utc)


class BoundPrioritySessionTests(unittest.TestCase):
    opts=fixture.BoundPriorityContinuationTests.opts
    cutoff="2027-01-01T00:00:00Z"

    def setUp(self):
        clock=patch("execution_workbench_sources.datetime",Clock)
        clock.start();self.addCleanup(clock.stop)

    def test_preview_collection_and_completion_equal_stateless_with_one_validation(self):
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            for control in ("decisive","equality","protected"):
                with self.subTest(basis=basis,control=control):
                    args,first,urls,_=continuation_fixture(basis)
                    if control=="equality":args[7]["constraints"][0]["threshold"]="11"
                    if control=="protected":args[7]["nondeferrable_criteria"]=["second"]
                    origins=[first["round"]];pages={u:"Exact fixture context" for u in urls.values()}
                    baseline_reader=Reader(pages)
                    with patch.object(co,"_validate_history",wraps=co._validate_history) as check:
                        p=pr.prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
                        want=pr.start_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts,
                            expected_fingerprint=p["manifest_fingerprint"],source_reader=baseline_reader)["round"]
                        self.assertEqual(check.call_count,2)
                    copied,selected,budget=deepcopy((args,origins,self.opts))
                    with patch.object(co,"_validate_history",wraps=co._validate_history) as check:
                        s=co.ContinuationRoundSession.for_bound_priority(*copied,prior_rounds=selected,continuation_options=budget)
                        preview=s.preview();self.assertEqual(preview,p)
                        copied[0]["scope"]["business"]="Changed fixture"
                        copied[1].clear();copied[3].clear();copied[7].clear()
                        selected.clear();budget.clear();preview["continuation_manifest"].clear()
                        self.assertEqual(s.preview(),p)
                        reader=Reader(pages)
                        with self.assertRaises(ValueError):
                            s.collect(expected_fingerprint=p["continuation_manifest"]["manifest_fingerprint"],source_reader=reader)
                        with self.assertRaises(ValueError):
                            s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint="0"*64)
                        self.assertEqual((reader.reads,s.status()["state"]),([],"PREPARED"))
                        got=s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
                        self.assertEqual(got,want)
                        self.assertEqual(reader.reads,baseline_reader.reads)
                        self.assertEqual(check.call_count,1)
                        self.assertEqual(got["priority_continuation_derived_round"],p["manifest_fingerprint"])
                        self.assertFalse(got["execution_authorized"])
                        fid=got["round_fingerprint"];got["prior_waves"].clear()
                        self.assertEqual(s.recover_collected(expected_round_fingerprint=fid),want)
                        want_complete=complete(want,[],recheck_by=self.cutoff)
                        self.assertEqual(s.complete([],expected_round_fingerprint=fid,recheck_by=self.cutoff),want_complete)
                        self.assertEqual(s.status()["state"],"COMPLETED")
                        with self.assertRaises(ValueError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
                        with self.assertRaises(ValueError):s.complete([],expected_round_fingerprint=fid,recheck_by=self.cutoff)

    def test_archive_selection_and_completion_preserve_all_exact_origins(self):
        args,first,urls,_=continuation_fixture()
        original=first["round"]
        archive=pack(args[1],rounds=[original,original])
        root=archive["archive_fingerprint"]
        sel=dict(archive_fingerprint=root,round_fingerprints=[original["round_fingerprint"]])
        archived=[args[0],archive,*args[2:]]
        import execution_workbench_archive as ar
        with patch.object(ar,"_decode",wraps=ar._decode) as decode:
            s=co.ContinuationRoundSession.for_bound_priority(*archived,prior_rounds=sel,continuation_options=self.opts)
            p=s.preview();r=s.collect(expected_fingerprint=p["manifest_fingerprint"],
                                      source_reader=Reader({u:"Exact fixture" for u in urls.values()}))
            saved=deepcopy(archive);archive["round_order"].clear();sel["round_fingerprints"].clear()
            fid=r["round_fingerprint"]
            with self.assertRaises(ValueError):
                s.complete_and_archive([],expected_round_fingerprint=fid,expected_archive_fingerprint="0"*64,recheck_by=self.cutoff)
            self.assertEqual(s.status()["state"],"COLLECTED")
            got=s.complete_and_archive([],expected_round_fingerprint=fid,expected_archive_fingerprint=root,recheck_by=self.cutoff)
            self.assertEqual(decode.call_count,1)
        self.assertEqual(got,complete_and_archive(saved,r,[],expected_fingerprint=root,recheck_by=self.cutoff))
        updated=got["archive"]
        self.assertEqual(updated["round_order"],[*saved["round_order"],fid])
        self.assertEqual(updated["round_records"][original["round_fingerprint"]],saved["round_records"][original["round_fingerprint"]])
        # Resume only original leads, not the appended derived collection.
        selector=dict(archive_fingerprint=updated["archive_fingerprint"],round_fingerprints=[original["round_fingerprint"]])
        nxt=co.ContinuationRoundSession.for_bound_priority(args[0],updated,*args[2:],prior_rounds=selector,continuation_options=self.opts)
        self.assertEqual(nxt.preview()["next_action"],"REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT")
        with self.assertRaises(ValueError):
            nxt.collect(expected_fingerprint=nxt.preview()["manifest_fingerprint"],source_reader=Reader({}))
        self.assertEqual(nxt.status()["state"],"PREPARED")
        with self.assertRaises(ValueError):
            co.ContinuationRoundSession.for_bound_priority(args[0],updated,*args[2:],prior_rounds=dict(
                archive_fingerprint=updated["archive_fingerprint"],round_fingerprints=[fid]),continuation_options=self.opts)

    def test_failure_and_concurrent_attempt_are_not_replayed(self):
        args,first,urls,_=continuation_fixture()
        def session():return co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=[first["round"]],continuation_options=self.opts)
        s=session();fp=s.preview()["manifest_fingerprint"]
        with patch.object(co,"_collect_prepared",side_effect=RuntimeError("fixture failure")) as calls:
            with self.assertRaises(RuntimeError):s.collect(expected_fingerprint=fp,source_reader=Reader({}))
            with self.assertRaises(ValueError):s.collect(expected_fingerprint=fp,source_reader=Reader({}))
            self.assertEqual(calls.call_count,1)
        self.assertEqual(s.status()["state"],"FAILED_NO_ROUND")
        s=session();fp=s.preview()["manifest_fingerprint"];barrier=Barrier(2)
        readers=[Reader({u:"Exact fixture" for u in urls.values()}) for _ in range(2)]
        def attempt(reader):
            barrier.wait(timeout=5)
            try:return s.collect(expected_fingerprint=fp,source_reader=reader)
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(attempt,readers))
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(sorted(len(r.reads) for r in readers),[0,1])
        self.assertEqual(s.status()["state"],"COLLECTED")

    def test_live_archive_descriptor_and_stale_new_session_rejected(self):
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        with self.assertRaises(ValueError):
            co.ContinuationRoundSession.for_bound_priority(args[0],{"archive_path":"ignored"},*args[2:],
                prior_rounds=origins,continuation_options=self.opts)
        old=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
        changed=deepcopy(args);changed[7]["constraints"][0]["threshold"]="11"
        new=co.ContinuationRoundSession.for_bound_priority(*changed,prior_rounds=origins,continuation_options=self.opts)
        reader=Reader({u:"Exact fixture" for u in urls.values()})
        with self.assertRaises(ValueError):
            new.collect(expected_fingerprint=old.preview()["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(reader.reads,[])
        new.collect(expected_fingerprint=new.preview()["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(len(reader.reads),2)

    def test_benchmark_counts_against_capable_manual_session(self):
        from execution_workbench_bound_constraint_benchmark import run_priority_session
        r=run_priority_session(repeats=1)
        self.assertEqual((r["exact_stateless_matches"],r["manual_selection_matches"],r["retained_leads"]), (9,9,18))
        self.assertEqual(r["source_callbacks"],dict(manual_session=15,stateless=15,checked_session=15))
        self.assertEqual(r["work"],dict(manual_session=dict(history_validations=18,numeric_comparisons=9),
            stateless=dict(history_validations=18,numeric_comparisons=18),
            checked_session=dict(history_validations=9,numeric_comparisons=9)))
        self.assertEqual((r["continuation_search_callbacks"],r["actual_provider_calls"]), (0,0))


if __name__=="__main__":unittest.main()
