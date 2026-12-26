"""Invocation-local exact continuation preview and single dispatch."""
import copy
import json
import unittest
from unittest.mock import patch
import execution_workbench_continuation as api
from execution_workbench_archive import pack
from execution_workbench_bound_continuation_benchmark import FixtureClock
from execution_workbench_archive_restart_benchmark import setup
from execution_workbench_heldout_context_benchmark import ORACLE
from execution_workbench_mixed_continuation_benchmark import MODES,BUDGET
import test_execution_workbench_bound_continuation as fixture
from test_execution_workbench_sources import Reader,B
from test_execution_workbench_continuation import D


class ContinuationSessionTests(unittest.TestCase):
    def setUp(self):
        clock=patch("execution_workbench_sources.datetime",FixtureClock)
        clock.start();self.addCleanup(clock.stop)

    def test_same_invocation_direct_replays_history_once_and_isolates_inputs(self):
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        sources={B:"Fixture B",D:"Fixture D"}
        with patch.object(api,"_validate_history",wraps=api._validate_history) as check:
            p=f.preview()
            baseline=f.run_round(p,Reader(sources))
            self.assertEqual(check.call_count,2)
        req,waves,prior,opts=copy.deepcopy((f.req,f.waves,f.first,f.opts))
        with patch.object(api,"_validate_history",wraps=api._validate_history) as check:
            s=api.ContinuationRoundSession(req,waves,prior,**opts)
            preview=s.preview();self.assertEqual(preview,p)
            req["scope"]["business"]="different synthetic scope"
            waves.clear();prior.clear();preview["continuation"].clear()
            self.assertEqual(s.preview(),p)
            reader=Reader(sources)
            with self.assertRaises(ValueError):s.collect(expected_fingerprint="0"*64,source_reader=reader)
            self.assertEqual(reader.reads,[])
            done=s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
            self.assertEqual(done,baseline)
            self.assertEqual(check.call_count,1)
            with self.assertRaises(ValueError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
            done["prior_waves"].clear()
            self.assertEqual(s.preview(),p)

    def test_multi_origin_retained_archive_exact_batch_and_wrong_route_fail_closed(self):
        q,waves,origins,_,_=setup(json.loads(ORACLE.read_text())["cases"][3],MODES[3])
        a=pack(waves,rounds=origins)
        selector=dict(archive_fingerprint=a["archive_fingerprint"],round_fingerprints=[r["round_fingerprint"] for r in origins])
        p=api.prepare_multi_continuation_round(q,a,selector,**BUDGET)
        self.assertEqual(p["next_action"],"START_EXACT_RETAINED_REVIEW_ROUND")
        batch=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        want=api.start_multi_continuation_retained_review_round(q,a,selector,
            expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch,**BUDGET)
        with patch.object(api,"_validate_history",wraps=api._validate_history) as check:
            s=api.ContinuationRoundSession(q,a,selector,multi=True,**BUDGET)
            self.assertEqual(s.preview(),p)
            reader=Reader({})
            with self.assertRaises(ValueError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
            self.assertEqual(reader.reads,[])
            with self.assertRaises(ValueError):s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint="0"*64)
            got=s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch)
            self.assertEqual(got,want)
            self.assertEqual(check.call_count,1)
            self.assertFalse(got["execution_authorized"])
            with self.assertRaises(ValueError):s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch)

    def test_attempt_is_single_use_even_if_collection_raises_and_file_pointer_is_not_frozen_implicitly(self):
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        s=api.ContinuationRoundSession(f.req,f.waves,f.first,**f.opts)
        p=s.preview()
        with patch.object(api,"_collect_prepared",side_effect=RuntimeError("controlled collector exception")) as run:
            with self.assertRaises(RuntimeError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))
            with self.assertRaises(ValueError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))
            self.assertEqual(run.call_count,1)
        with self.assertRaises(ValueError):
            api.ContinuationRoundSession(f.req,{"archive_path":"unused","archive_sha256":"0"*64},f.first,**f.opts)
        with self.assertRaises(ValueError):
            api.ContinuationRoundSession(f.req,f.waves,f.first,multi=1,**f.opts)

    def test_concurrent_calls_claim_one_collection_only(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        s=api.ContinuationRoundSession(f.req,f.waves,f.first,**f.opts)
        p=s.preview();barrier=Barrier(2)
        readers=[Reader({B:"Fixture B",D:"Fixture D"}),Reader({B:"Fixture B",D:"Fixture D"})]
        def attempt(reader):
            barrier.wait(timeout=5)
            try:
                return s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(attempt,readers))
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(sorted(len(reader.reads) for reader in readers),[0,2])

    def test_completion_reuses_frozen_old_reviews_but_validates_new_wave(self):
        import execution_workbench_retention as retention
        from execution_workbench_round import complete
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        # Duplicated prior wave is a real archived-history state, not a second review.
        waves=f.waves+[f.waves[0]]
        s=api.ContinuationRoundSession(f.req,waves,f.first,**f.opts)
        with self.assertRaises(ValueError):s.complete([],expected_round_fingerprint="0"*64,recheck_by="2027-01-01T00:00:00Z")
        p=s.preview();r=s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({B:"Fixture B",D:"Fixture D"}))
        original=copy.deepcopy(r);fid=r["round_fingerprint"]
        with patch.object(retention,"review",wraps=retention.review) as checked:
            expected=complete(original,[],recheck_by="2027-01-01T00:00:00Z")
            self.assertEqual(checked.call_count,2)
        r["prior_waves"].clear();r["collection"]["pages"].clear()
        with self.assertRaises(ValueError):s.complete([],expected_round_fingerprint="0"*64,recheck_by="2027-01-01T00:00:00Z")
        with self.assertRaises(ValueError):s.complete([{"bad":"note"}],expected_round_fingerprint=fid,recheck_by="2027-01-01T00:00:00Z")
        with patch.object(retention,"review",wraps=retention.review) as checked:
            got=s.complete([],expected_round_fingerprint=fid,recheck_by="2027-01-01T00:00:00Z")
            self.assertEqual(checked.call_count,1)
        self.assertEqual(got,expected)
        self.assertEqual(got["duplicate_waves"],1)
        with self.assertRaises(ValueError):s.complete([],expected_round_fingerprint=fid,recheck_by="2027-01-01T00:00:00Z")

    def test_retained_completion_preserves_original_cutoff_and_review_parity(self):
        import execution_workbench_retention as retention
        from execution_workbench_round import complete
        from test_execution_workbench_round import notes
        q,waves,origins,_,_=setup(json.loads(ORACLE.read_text())["cases"][3],MODES[3])
        a=pack(waves,rounds=origins)
        selector=dict(archive_fingerprint=a["archive_fingerprint"],round_fingerprints=[r["round_fingerprint"] for r in origins])
        s=api.ContinuationRoundSession(q,a,selector,multi=True,**BUDGET)
        p=s.preview();batch=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        r=s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch)
        review=[dict(n,classification="PARTIAL") for n in notes(r)];fid=r["round_fingerprint"]
        expected=complete(r,review)
        with self.assertRaises(ValueError):
            s.complete(review,expected_round_fingerprint=fid,recheck_by="2027-01-03T00:00:00Z")
        with patch.object(retention,"review",wraps=retention.review) as checked:
            got=s.complete(review,expected_round_fingerprint=fid)
            self.assertEqual(checked.call_count,1)
        self.assertEqual(got,expected)
