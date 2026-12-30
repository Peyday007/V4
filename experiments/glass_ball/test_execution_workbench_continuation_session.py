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
        self.assertEqual(s.status()["state"],"PREPARED")
        with patch.object(api,"_collect_ready",side_effect=RuntimeError("controlled collector exception")) as run:
            with self.assertRaises(RuntimeError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))
            with self.assertRaises(ValueError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))
            self.assertEqual(run.call_count,1)
            self.assertEqual(s.status()["state"],"FAILED_NO_ROUND")
            self.assertIsNone(s.status()["round_fingerprint"])
            with self.assertRaises(ValueError):s.recover_collected(expected_round_fingerprint="0"*64)
        with self.assertRaises(ValueError):
            api.ContinuationRoundSession(f.req,{"archive_path":"unused","archive_sha256":"0"*64},f.first,**f.opts)
        with self.assertRaises(ValueError):
            api.ContinuationRoundSession(f.req,f.waves,f.first,multi=1,**f.opts)

    def test_deterministic_preflight_does_not_consume_single_or_multi_attempt(self):
        from market_sources import Sources
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        pages={B:"Fixture B",D:"Fixture D"}
        for multi in (False,True):
            with self.subTest(multi=multi):
                prior=[f.first] if multi else f.first
                session=api.ContinuationRoundSession(f.req,f.waves,prior,multi=multi,**f.opts)
                p=session.preview();fp=p["manifest_fingerprint"];reader=Reader(pages)
                # Uninitialized native type checks fixture prohibition without
                # ever constructing a live client or invoking its transport.
                for bad in (dict(source_reader=None),dict(source_reader=object()),
                            dict(source_reader=type("BadReader",(),{"read":1})()),
                            dict(source_reader=object.__new__(Sources)),
                            dict(source_reader=reader,source_capture_origin="BAD")):
                    with self.assertRaises(ValueError):session.collect(expected_fingerprint=fp,**bad)
                    self.assertEqual(session.status()["state"],"PREPARED")
                    self.assertFalse(session.status()["attempt_consumed"])
                    self.assertEqual(reader.reads,[])
                baseline=(api.start_multi_continuation_round if multi else api.start_continuation_round)(
                    f.req,f.waves,prior,expected_fingerprint=fp,source_reader=Reader(pages),**f.opts)
                self.assertEqual(session.collect(expected_fingerprint=fp,source_reader=reader),baseline)
                self.assertEqual(set(reader.reads),set(pages))
                self.assertEqual(session.status()["state"],"COLLECTED")

    def test_cache_only_continuation_does_not_require_unused_reader(self):
        from test_execution_workbench_sources import inputs,A
        from test_execution_workbench_round import OPTIONS,notes
        from execution_workbench_round import start,complete
        q,ds=inputs();hold={k:ds[2][k] for k in ("task_id","alternative")}
        first=start(q,[],[ds[0],ds[2]],**dict(OPTIONS,max_queries=0,defer_associations=[hold]),source_reader=Reader({A:"Fixture A"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        opts=dict(max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=0,resume_associations=[hold])
        for reader in (None,object()):
            s=api.ContinuationRoundSession(done["next_request"],done["waves"],first,**opts)
            p=s.preview();fp=p["manifest_fingerprint"]
            self.assertEqual(p["round_preview"]["fresh_source_urls"],[])
            self.assertEqual(p["next_action"],"REVIEW_REUSED_SOURCE_ASSOCIATIONS")
            with self.assertRaises(ValueError):s.collect(expected_fingerprint=fp,source_reader=reader,source_capture_origin="BAD")
            self.assertEqual(s.status()["state"],"PREPARED")
            got=s.collect(expected_fingerprint=fp,source_reader=reader)
            self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
            self.assertEqual(got["collection"]["metrics"]["retained_page_reuses"],1)
            self.assertEqual(s.status()["state"],"COLLECTED")

    def test_reader_descriptor_and_dynamic_lookup_are_not_evaluated_before_claim(self):
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        for mode in ("descriptor","dynamic","static_override"):
            s=api.ContinuationRoundSession(f.req,f.waves,f.first,**f.opts)
            p=s.preview();reader=Reader({B:"Fixture B",D:"Fixture D"});lookups=[]
            def get_read():
                lookups.append(s.status()["state"])
                return reader.read
            class Descriptor:
                @property
                def read(self):return get_read()
            class Dynamic:
                def __getattr__(self,name):
                    if name=="read":return get_read()
                    raise AttributeError(name)
            def lookup(name):
                if name=="read":return get_read()
                if name=="__class__":return StaticLookup
                raise AttributeError(name)
            class StaticLookup:
                __getattribute__=staticmethod(lookup)
            adapter={"descriptor":Descriptor,"dynamic":Dynamic,"static_override":StaticLookup}[mode]()
            s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=adapter)
            self.assertEqual(lookups,["IN_FLIGHT","IN_FLIGHT"])
            self.assertEqual(set(reader.reads),{B,D})

    def test_preclaim_does_not_evaluate_class_or_origin_hooks(self):
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        s=api.ContinuationRoundSession(f.req,f.waves,f.first,**f.opts)
        p=s.preview();fp=p["manifest_fingerprint"];states=[]
        reader=Reader({B:"Fixture B",D:"Fixture D"})
        class Adapter:
            @property
            def __class__(self):
                states.append(s.status()["state"])
                return Adapter
            def read(self,item,parse):
                states.append(s.status()["state"])
                return reader.read(item,parse)
        class Origin:
            def __eq__(self,other):
                raise AssertionError("must not evaluate caller origin before claim")
        adapter=Adapter()
        with self.assertRaises(ValueError):s.collect(expected_fingerprint=fp,source_reader=adapter,source_capture_origin=Origin())
        self.assertEqual(states,[]);self.assertEqual(s.status()["state"],"PREPARED")
        s.collect(expected_fingerprint=fp,source_reader=adapter)
        self.assertTrue(states)
        self.assertEqual(set(states),{"IN_FLIGHT"})
        self.assertEqual(set(reader.reads),{B,D})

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
        r=next(r for r in results if r is not None)
        self.assertEqual(s.status()["state"],"COLLECTED")
        self.assertEqual(s.recover_collected(expected_round_fingerprint=r["round_fingerprint"]),r)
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

    def test_exact_archived_completion_preserves_unselected_originals_and_reuses_decode(self):
        import execution_workbench_archive as archives
        import execution_workbench_retention as retention
        from test_execution_workbench_round import notes
        q,waves,origins,_,_=setup(json.loads(ORACLE.read_text())["cases"][3],MODES[3])
        archive=pack(waves,rounds=[*origins,origins[0]])
        original=copy.deepcopy(archive)
        root=archive["archive_fingerprint"]
        selector=dict(archive_fingerprint=root,round_fingerprints=[origins[0]["round_fingerprint"]])
        with patch.object(archives,"_decode",wraps=archives._decode) as decodes:
            s=api.ContinuationRoundSession(q,archive,selector,multi=True,**BUDGET)
            p=s.preview()
            b=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
            r=s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=b)
            fid=r["round_fingerprint"]
            review=[dict(n,classification="PARTIAL") for n in notes(r)]
            archive["round_order"].clear()
            with self.assertRaises(ValueError):s.complete_and_archive(review,expected_round_fingerprint=fid,expected_archive_fingerprint="0"*64)
            with self.assertRaises(ValueError):s.complete_and_archive(review,expected_round_fingerprint="0"*64,expected_archive_fingerprint=root)
            with self.assertRaises(ValueError):s.complete_and_archive([{"invalid":"note"}],expected_round_fingerprint=fid,expected_archive_fingerprint=root)
            with patch.object(retention,"review",wraps=retention.review) as checked:
                got=s.complete_and_archive(review,expected_round_fingerprint=fid,expected_archive_fingerprint=root)
                self.assertEqual(checked.call_count,1)
            self.assertEqual(decodes.call_count,1)
        want=archives.complete_and_archive(original,r,review,expected_fingerprint=root)
        self.assertEqual(got,want)
        self.assertEqual(s.status()["state"],"COMPLETED")
        self.assertEqual(s.recover_collected(expected_round_fingerprint=fid),r)
        self.assertEqual(got["archive"]["round_order"],[*original["round_order"],fid])
        self.assertEqual(got["archive"]["round_records"][origins[1]["round_fingerprint"]],original["round_records"][origins[1]["round_fingerprint"]])
        with self.assertRaises(ValueError):s.complete(review,expected_round_fingerprint=fid)
        with self.assertRaises(ValueError):s.complete_and_archive(review,expected_round_fingerprint=fid,expected_archive_fingerprint=root)

    def test_archive_completion_still_rejects_rehashed_invalid_unselected_origin(self):
        import execution_workbench_archive as archives
        from execution_intelligence import _fingerprint
        from test_execution_workbench_round import notes
        q,waves,origins,_,_=setup(json.loads(ORACLE.read_text())["cases"][3],MODES[3])
        archive=pack(waves,rounds=origins)
        bad=copy.deepcopy(origins[1]);old=bad["round_fingerprint"]
        bad["workbench"]={}
        bad["round_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="round_fingerprint"})
        new=bad["round_fingerprint"]
        archive["round_order"][1]=new
        archive["round_records"].pop(old)
        archive["round_records"][new]={"prior_wave_count":len(bad["prior_waves"]),
            "body":{k:v for k,v in bad.items() if k!="prior_waves"}}
        archive["archive_fingerprint"]=_fingerprint({k:v for k,v in archive.items() if k!="archive_fingerprint"})
        root=archive["archive_fingerprint"]
        selector=dict(archive_fingerprint=root,round_fingerprints=[origins[0]["round_fingerprint"]])
        s=api.ContinuationRoundSession(q,archive,selector,multi=True,**BUDGET)
        p=s.preview();b=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        r=s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=b)
        review=[dict(n,classification="PARTIAL") for n in notes(r)];fid=r["round_fingerprint"]
        with self.assertRaises(ValueError):archives.complete_and_archive(archive,r,review,expected_fingerprint=root)
        with self.assertRaises(ValueError):s.complete_and_archive(review,expected_round_fingerprint=fid,expected_archive_fingerprint=root)

    def test_direct_bound_archive_completion_v1_v2_and_raw_list_refusal(self):
        import execution_workbench_archive as archives
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        cutoff="2027-01-01T00:00:00Z"
        for a in (pack(f.waves),pack(f.waves,rounds=[f.first])):
            with self.subTest(protocol=a["protocol"]):
                root=a["archive_fingerprint"]
                s=api.ContinuationRoundSession(f.req,a,f.first,**f.opts)
                p=s.preview()
                r=s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({B:"Fixture B",D:"Fixture D"}))
                want=archives.complete_and_archive(a,r,[],expected_fingerprint=root,recheck_by=cutoff)
                got=s.complete_and_archive([],expected_round_fingerprint=r["round_fingerprint"],
                                           expected_archive_fingerprint=root,recheck_by=cutoff)
                self.assertEqual(got,want)
        s=api.ContinuationRoundSession(f.req,f.waves,f.first,**f.opts)
        p=s.preview()
        r=s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({B:"Fixture B",D:"Fixture D"}))
        with self.assertRaises(ValueError):
            s.complete_and_archive([],expected_round_fingerprint=r["round_fingerprint"],
                                   expected_archive_fingerprint=pack(f.waves)["archive_fingerprint"],recheck_by=cutoff)
        self.assertEqual(s.complete([],expected_round_fingerprint=r["round_fingerprint"],recheck_by=cutoff)["waves"][:len(f.waves)],f.waves)

    def test_rejected_second_attempt_does_not_mark_active_continuation_failed(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        f=fixture.BoundContinuation("test_direct_exact_round_no_search_and_repeat_continuation");f.setUp()
        s=api.ContinuationRoundSession(f.req,f.waves,f.first,**f.opts)
        p=s.preview();entered=Event();release=Event()
        original=api._collect_ready
        def held(*a,**kw):
            entered.set()
            if not release.wait(5):raise RuntimeError("controlled fixture timeout")
            return original(*a,**kw)
        with patch.object(api,"_collect_ready",side_effect=held) as collect,ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(s.collect,expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({B:"Fixture B",D:"Fixture D"}))
            try:
                self.assertTrue(entered.wait(3));self.assertEqual(s.status()["state"],"IN_FLIGHT")
                second=pool.submit(s.collect,expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({}))
                with self.assertRaises(ValueError):second.result(timeout=2)
                self.assertEqual(s.status()["state"],"IN_FLIGHT")
            finally:
                release.set()
            r=first.result(timeout=3);self.assertEqual(collect.call_count,1)
            self.assertEqual(s.status()["state"],"COLLECTED")
            self.assertEqual(s.recover_collected(expected_round_fingerprint=r["round_fingerprint"]),r)
