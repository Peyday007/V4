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
        with patch.object(co,"_collect_ready",side_effect=RuntimeError("fixture failure")) as calls:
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

    def pending_case(self,basis=BASIS,*,missing=False):
        args,first,urls,_=continuation_fixture(basis);origins=[first["round"]]
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
        r=s.collect(expected_fingerprint=s.preview()["manifest_fingerprint"],source_reader=Reader(
            {urls["Authorized brokerage"]:None if missing else "Exact pending fixture body"}))
        args[1]=s.complete([],expected_round_fingerprint=r["round_fingerprint"],recheck_by=self.cutoff)["waves"]
        return args,origins,urls

    def test_dedicated_pending_retained_session_and_stateless_match_native(self):
        from execution_workbench_round import start_retained_review_round
        from execution_workbench_cli import dispatch
        from test_execution_workbench_round import notes
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            with self.subTest(basis=basis):
                args,origins,urls=self.pending_case(basis)
                archive=pack(args[1],rounds=origins)
                root=archive["archive_fingerprint"]
                selector=dict(archive_fingerprint=root,round_fingerprints=archive["round_order"])
                archived=[args[0],archive,*args[2:]]
                with patch.object(co,"_validate_history",wraps=co._validate_history) as check:
                    session=co.ContinuationRoundSession.for_bound_priority(*archived,prior_rounds=selector,continuation_options=self.opts)
                    p=session.preview();fp=p["manifest_fingerprint"]
                    self.assertEqual(p["next_action"],"REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT")
                    exact=p["pending_retained_review_plan"]
                    self.assertEqual(exact,p["priority_preparation"]["pending_recovery"]["receipt"]["worksheet"])
                    self.assertEqual(p["pending_original_deferrals"],[])
                    batch=exact["batches"][0]["batch_fingerprint"]
                    # Old pre-materialization request is the worksheet owner.
                    self.assertNotEqual(exact["active_request"],p["priority_preparation"]["request"])
                    with self.assertRaises(ValueError):session.collect_retained(expected_fingerprint="0"*64,batch_fingerprint=batch)
                    with self.assertRaises(ValueError):session.collect_retained(expected_fingerprint=fp,batch_fingerprint="0"*64)
                    reader=Reader({})
                    with self.assertRaises(ValueError):session.collect(expected_fingerprint=fp,source_reader=reader)
                    self.assertEqual((session.status()["state"],reader.reads),("PREPARED",[]))
                    got=session.collect_retained(expected_fingerprint=fp,batch_fingerprint=batch)
                    self.assertEqual(check.call_count,1)
                    self.assertEqual(got["active_request"],exact["active_request"])
                    self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
                    self.assertEqual(got["priority_continuation_derived_round"],fp)
                    self.assertNotIn("continuation_manifest_fingerprint",got)
                    self.assertFalse(got["execution_authorized"])
                    with self.assertRaises(ValueError):session.collect_retained(expected_fingerprint=fp,batch_fingerprint=batch)
                    fid=got["round_fingerprint"];review=notes(got)
                    final=session.complete_and_archive(review,expected_round_fingerprint=fid,expected_archive_fingerprint=root)
                native=start_retained_review_round(exact["active_request"],args[1],exact,batch)
                self.assertEqual({k:v for k,v in got.items() if k not in ("round_fingerprint","priority_continuation_derived_round")},
                                 {k:v for k,v in native.items() if k!="round_fingerprint"})
                stateless=pr.start_bound_priority_continuation_retained_review(*archived,prior_rounds=selector,
                    continuation_options=self.opts,expected_fingerprint=fp,batch_fingerprint=batch)
                self.assertEqual(stateless["round"],got)
                self.assertEqual(stateless["original_lead_round_fingerprints"],archive["round_order"])
                env=dict(zip(("request","waves","task_id","criteria","mappings","measures","observations","policy"),archived))
                self.assertEqual(dispatch(dict(env,operation="start_bound_priority_continuation_retained_review",
                    prior_rounds=selector,continuation_options=self.opts,expected_fingerprint=fp,batch_fingerprint=batch)),stateless)
                self.assertEqual(final,complete_and_archive(archive,got,review,expected_fingerprint=root))
                self.assertEqual(final["archive"]["round_order"],[*archive["round_order"],fid])
                self.assertEqual(got["retained_review_selection"]["recheck_by"],self.cutoff)

    def test_original_hold_blocks_dedicated_batch_until_exact_resume(self):
        from execution_workbench_round import start
        args,origins,urls=self.pending_case()
        p=pr.prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=self.opts)
        original_batch=p["pending_retained_review_plan"]["batches"][0]
        d=original_batch["directives"][0];assoc={k:d[k] for k in ("task_id","alternative")}
        old=origins[0];zero={k:v for k,v in fixture.BoundPriorityContinuationTests.zero.items() if k!="dispatch_scope"}
        hold=start(old["active_request"],old["prior_waves"],[d],**zero,defer_associations=[assoc])
        held_origins=[*origins,hold]
        session=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=held_origins,continuation_options=self.opts)
        held=session.preview();plan=held["pending_retained_review_plan"]
        self.assertEqual(plan["batches"],[])
        self.assertEqual(held["pending_original_deferrals"],[dict(assoc,origin_round_fingerprint=hold["round_fingerprint"],resumed=False)])
        self.assertTrue(any((r["task_id"],r["alternative"],r["route"])==(assoc["task_id"],assoc["alternative"],
                             "EXPLICIT_RESEARCH_DEFERRAL_RETAINED") for r in plan["deferred_observations"]))
        with self.assertRaises(ValueError):session.collect_retained(expected_fingerprint=held["manifest_fingerprint"],
            batch_fingerprint=original_batch["batch_fingerprint"])
        self.assertEqual(session.status()["state"],"PREPARED")
        opts=dict(self.opts,resume_origins=[dict(assoc,origin_round_fingerprint=hold["round_fingerprint"])])
        resumed=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=held_origins,continuation_options=opts)
        new=resumed.preview()
        self.assertEqual(new["pending_original_deferrals"],[])
        self.assertEqual(new["pending_retained_review_plan"]["batches"],[original_batch])
        with self.assertRaises(ValueError):resumed.collect_retained(expected_fingerprint=held["manifest_fingerprint"],
            batch_fingerprint=original_batch["batch_fingerprint"])
        r=resumed.collect_retained(expected_fingerprint=new["manifest_fingerprint"],batch_fingerprint=original_batch["batch_fingerprint"])
        self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)

    def test_shared_body_batch_replanned_association_by_association(self):
        from execution_workbench_round import start,start_retained_review_round
        from execution_workbench_sources import collect
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        tid=first["criterion_links"]["second"]["task_id"];url=urls["Authorized brokerage"]
        ds=[dict(task_id=tid,alternative=a,urls=[url]) for a in ("Owned","Authorized brokerage")]
        col=collect(first["request"],ds,reader=Reader({url:"Shared pending fixture body"}))
        old_waves=list(args[1]);args[1].append(dict(request=first["request"],directives=ds,collection=col,
            notes=[],expected_fingerprint=col["collection_fingerprint"],recheck_by=self.cutoff))
        zero={k:v for k,v in fixture.BoundPriorityContinuationTests.zero.items() if k!="dispatch_scope"}
        assoc=dict(task_id=tid,alternative="Owned")
        hold=start(first["request"],old_waves,[ds[0]],**zero,defer_associations=[assoc])
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=[*origins,hold],continuation_options=self.opts)
        p=s.preview();original=p["priority_preparation"]["pending_recovery"]["receipt"]["worksheet"]
        plan=p["pending_retained_review_plan"]
        self.assertEqual(len(original["batches"]),1);self.assertEqual(len(original["batches"][0]["directives"]),2)
        self.assertEqual(len(plan["batches"]),1);self.assertEqual(plan["batches"][0]["directives"],[ds[1]])
        old=original["batches"][0]["batch_fingerprint"];new=plan["batches"][0]["batch_fingerprint"]
        self.assertNotEqual(old,new)
        with self.assertRaises(ValueError):s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=old)
        r=s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=new)
        self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(r["directives"],[ds[1]])
        self.assertTrue(any(x.get("alternative")=="Owned" and x["reason"]=="EXPLICIT_RESEARCH_DEFERRAL_RETAINED"
                            for x in r["unresolved"]))
        native=start_retained_review_round(plan["active_request"],args[1],plan,new)
        self.assertEqual({k:v for k,v in r.items() if k not in ("round_fingerprint","priority_continuation_derived_round")},
                         {k:v for k,v in native.items() if k!="round_fingerprint"})

    def test_fresh_only_recovery_cannot_be_implicitly_collected(self):
        args,origins,urls=self.pending_case(missing=True)
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
        p=s.preview()
        self.assertEqual(p["next_action"],"REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT")
        self.assertFalse(p["pending_retained_review_plan"]["batches"])
        self.assertTrue(p["pending_retained_review_plan"]["fresh_rechecks"])
        reader=Reader({u:"Unexpected transport" for u in urls.values()})
        with self.assertRaises(ValueError):s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint="0"*64)
        with self.assertRaises(ValueError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
        self.assertEqual((s.status()["state"],reader.reads),("PREPARED",[]))

    def test_dedicated_pending_fresh_exact_native_session_stateless_and_cli(self):
        import execution_workbench_decisions as dec
        from execution_workbench_cli import dispatch
        from test_execution_workbench_round import notes
        opts=dict(max_urls_per_association=1,max_unique_urls=1)
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            with self.subTest(basis=basis):
                args,origins,urls=self.pending_case(basis,missing=True)
                archive=pack(args[1],rounds=origins);root=archive["archive_fingerprint"]
                selector=dict(archive_fingerprint=root,round_fingerprints=archive["round_order"])
                archived=[args[0],archive,*args[2:]]
                pages={urls["Authorized brokerage"]:"Exact fresh fixture recovery"}
                with patch.object(co,"_validate_history",wraps=co._validate_history) as check:
                    s=co.ContinuationRoundSession.for_bound_priority(*archived,prior_rounds=selector,continuation_options=self.opts)
                    p=s.preview();fp=p["manifest_fingerprint"]
                    original=p["priority_preparation"]["pending_recovery"]["receipt"]
                    self.assertEqual(p["pending_fresh_worklist"],original["fresh_worklist"])
                    ids=[r["fresh_work_fingerprint"] for r in p["pending_fresh_worklist"]]
                    reader=Reader(pages)
                    got=s.collect_pending_fresh(expected_fingerprint=fp,fresh_work_fingerprints=ids,options=opts,source_reader=reader)
                    self.assertEqual(check.call_count,1)
                    self.assertEqual(reader.reads,[urls["Authorized brokerage"]])
                    self.assertEqual(got["priority_pending_fresh_work_fingerprints"],ids)
                    self.assertEqual(got["priority_continuation_derived_round"],fp)
                    self.assertNotIn("continuation_manifest_fingerprint",got)
                    fid=got["round_fingerprint"];review=notes(got)
                    final=s.complete_and_archive(review,expected_round_fingerprint=fid,expected_archive_fingerprint=root,recheck_by=self.cutoff)
                native_reader=Reader(pages)
                native=dec.start_pending_decision_fresh_round(*args[:5],cell_ids=None,max_batches=36,
                    expected_recovery_fingerprint=original["pending_recovery_fingerprint"],fresh_work_fingerprints=ids,
                    options=opts,source_reader=native_reader)["round"]
                self.assertEqual(native_reader.reads,reader.reads)
                self.assertEqual({k:v for k,v in got.items() if k not in (
                    "round_fingerprint","priority_continuation_derived_round","priority_pending_fresh_work_fingerprints")},
                    {k:v for k,v in native.items() if k!="round_fingerprint"})
                stateless=pr.start_bound_priority_continuation_pending_fresh(*archived,prior_rounds=selector,continuation_options=self.opts,
                    expected_fingerprint=fp,fresh_work_fingerprints=ids,options=opts,source_reader=Reader(pages))
                self.assertEqual(stateless["round"],got)
                self.assertEqual(final,complete_and_archive(archive,got,review,expected_fingerprint=root,recheck_by=self.cutoff))
                env=dict(zip(("request","waves","task_id","criteria","mappings","measures","observations","policy"),archived))
                env.update(operation="bound_priority_continuation_pending_fresh_snapshot",prior_rounds=selector,
                    continuation_options=self.opts,expected_fingerprint=fp,fresh_work_fingerprints=ids,options=opts,source_snapshots=pages)
                imported=pr.start_bound_priority_continuation_pending_fresh(*archived,prior_rounds=selector,continuation_options=self.opts,
                    expected_fingerprint=fp,fresh_work_fingerprints=ids,options=opts,source_reader=Reader(pages),
                    source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
                self.assertEqual(dispatch(env),imported)
                with self.assertRaises(ValueError):dispatch(dict(env,source_snapshots=dict(pages,foreign="unscoped")))

    def test_priority_direct_and_pending_fresh_preflight_allows_exact_retry(self):
        from market_sources import Sources
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            for mode in ("direct","pending"):
                with self.subTest(basis=basis,mode=mode):
                    if mode=="direct":
                        args,first,urls,_=continuation_fixture(basis);origins=[first["round"]]
                    else:args,origins,urls=self.pending_case(basis,missing=True)
                    s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
                    p=s.preview();kwargs=dict(expected_fingerprint=p["manifest_fingerprint"])
                    page={u:"Recovered exact fixture context" for u in urls.values()};reader=Reader(page)
                    if mode=="pending":
                        kwargs.update(fresh_work_fingerprints=p["pending_fresh_priority_gate"]["eligible_fingerprints"],
                                      options=dict(max_urls_per_association=1,max_unique_urls=1))
                        dispatch=s.collect_pending_fresh;native=pr.start_bound_priority_continuation_pending_fresh
                    else:dispatch=s.collect;native=pr.start_bound_priority_continuation
                    for bad in (dict(source_reader=None),dict(source_reader=object()),
                                dict(source_reader=type("BadAdapter",(),{"read":0})()),
                                dict(source_reader=object.__new__(Sources)),
                                dict(source_reader=reader,source_capture_origin="BAD")):
                        with self.assertRaises(ValueError):dispatch(**kwargs,**bad)
                        self.assertEqual(s.status()["state"],"PREPARED")
                        self.assertFalse(s.status()["attempt_consumed"])
                        self.assertEqual(reader.reads,[])
                    want=native(*args,prior_rounds=origins,continuation_options=self.opts,**kwargs,source_reader=Reader(page))["round"]
                    got=dispatch(**kwargs,source_reader=reader)
                    self.assertEqual(got,want)
                    self.assertEqual(len(reader.reads),1)
                    self.assertEqual(s.status()["state"],"COLLECTED")
                    self.assertFalse(got["execution_authorized"])

    def test_pending_fresh_real_callback_exception_consumes_attempt(self):
        args,origins,urls=self.pending_case(missing=True)
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
        p=s.preview()
        kw=dict(expected_fingerprint=p["manifest_fingerprint"],fresh_work_fingerprints=p["pending_fresh_priority_gate"]["eligible_fingerprints"],
            options=dict(max_urls_per_association=1,max_unique_urls=1))
        calls=[]
        class Broken:
            def read(self,item,parse):
                calls.append(item["url"])
                raise RuntimeError("controlled callback failure")
        with self.assertRaises(RuntimeError):s.collect_pending_fresh(**kw,source_reader=Broken())
        self.assertEqual(s.status()["state"],"FAILED_NO_ROUND")
        reader=Reader({u:"Fixture" for u in urls.values()})
        with self.assertRaises(ValueError):s.collect_pending_fresh(**kw,source_reader=reader)
        self.assertEqual(calls,[urls["Authorized brokerage"]])
        self.assertEqual(reader.reads,[])

    def test_pending_fresh_selection_fails_before_claim_or_transport(self):
        args,origins,urls=self.pending_case(missing=True)
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
        p=s.preview();fp=p["manifest_fingerprint"]
        ids=[r["fresh_work_fingerprint"] for r in p["pending_fresh_worklist"]]
        opts=dict(max_urls_per_association=1,max_unique_urls=1)
        reader=Reader({urls["Authorized brokerage"]:"Exact fresh fixture recovery"})
        kw=dict(expected_fingerprint=fp,fresh_work_fingerprints=ids,options=opts,source_reader=reader)
        for changes in (dict(expected_fingerprint=p["continuation_manifest"]["manifest_fingerprint"]),
            dict(fresh_work_fingerprints=[]),dict(fresh_work_fingerprints=ids*2),dict(fresh_work_fingerprints=["foreign"]),
            dict(options=dict(opts,max_unique_urls=0)),dict(options=dict(opts,max_unique_urls=3)),
            dict(options=dict(opts,max_urls_per_association=True)),dict(source_reader=None)):
            with self.subTest(changes=changes),self.assertRaises(ValueError):s.collect_pending_fresh(**dict(kw,**changes))
        self.assertEqual((reader.reads,s.status()["state"]),([],"PREPARED"))
        zero=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,
            continuation_options=dict(self.opts,max_fresh_reads=0))
        with self.assertRaises(ValueError):zero.collect_pending_fresh(**dict(kw,expected_fingerprint=zero.preview()["manifest_fingerprint"]))
        self.assertEqual((reader.reads,zero.status()["state"]),([],"PREPARED"))
        s.collect_pending_fresh(**kw)
        with self.assertRaises(ValueError):s.collect_pending_fresh(**kw)
        self.assertEqual(len(reader.reads),1)
        fresh,first,_,_=continuation_fixture()
        direct=co.ContinuationRoundSession.for_bound_priority(*fresh,prior_rounds=[first["round"]],continuation_options=self.opts)
        with self.assertRaises(ValueError):direct.collect_pending_fresh(**dict(kw,expected_fingerprint=direct.preview()["manifest_fingerprint"]))
        self.assertEqual(direct.status()["state"],"PREPARED")

    def test_shared_missing_body_scoped_groups_rebuild_and_hold_until_exact_resume(self):
        from execution_workbench_sources import collect
        from execution_workbench_round import start
        args,first,urls,_=continuation_fixture();origins=[first["round"]]
        tid=first["criterion_links"]["second"]["task_id"];url=urls["Authorized brokerage"]
        ds=[dict(task_id=tid,alternative=a,urls=[url]) for a in ("Owned","Authorized brokerage")]
        col=collect(first["request"],ds,reader=Reader({url:None}))
        old=list(args[1]);args[1].append(dict(request=first["request"],directives=ds,collection=col,
            notes=[],expected_fingerprint=col["collection_fingerprint"],recheck_by=self.cutoff))
        zero={k:v for k,v in fixture.BoundPriorityContinuationTests.zero.items() if k!="dispatch_scope"}
        assoc=dict(task_id=tid,alternative="Owned")
        hold=start(first["request"],old,[ds[0]],**zero,defer_associations=[assoc])
        held_origins=[*origins,hold]
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=held_origins,continuation_options=self.opts)
        p=s.preview();original=p["priority_preparation"]["pending_recovery"]["receipt"]["fresh_worklist"]
        self.assertEqual(len(original),2)
        self.assertEqual([r["alternative"] for r in p["pending_fresh_worklist"]],["Authorized brokerage"])
        self.assertEqual(p["pending_fresh_worklist"][0]["worksheet_recheck_indices"],[0])
        self.assertEqual(len(p["pending_retained_review_plan"]["fresh_rechecks"]),1)
        heldid=next(r["fresh_work_fingerprint"] for r in original if r["alternative"]=="Owned")
        reader=Reader({url:"Shared recovered fixture body"});opts=dict(max_urls_per_association=1,max_unique_urls=1)
        with self.assertRaises(ValueError):s.collect_pending_fresh(expected_fingerprint=p["manifest_fingerprint"],
            fresh_work_fingerprints=[heldid],options=opts,source_reader=reader)
        self.assertEqual((reader.reads,s.status()["state"]),([],"PREPARED"))
        got=s.collect_pending_fresh(expected_fingerprint=p["manifest_fingerprint"],
            fresh_work_fingerprints=[r["fresh_work_fingerprint"] for r in p["pending_fresh_worklist"]],options=opts,source_reader=reader)
        self.assertEqual(got["directives"],[ds[1]]);self.assertEqual(reader.reads,[url])
        self.assertTrue(any(x.get("alternative")=="Owned" and x["reason"]=="EXPLICIT_RESEARCH_DEFERRAL_RETAINED" for x in got["unresolved"]))
        opts2=dict(self.opts,resume_origins=[dict(assoc,origin_round_fingerprint=hold["round_fingerprint"])])
        resumed=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=held_origins,continuation_options=opts2)
        new=resumed.preview();self.assertEqual(new["pending_fresh_worklist"],original)
        reader=Reader({url:"Shared recovered fixture body"})
        got=resumed.collect_pending_fresh(expected_fingerprint=new["manifest_fingerprint"],
            fresh_work_fingerprints=[r["fresh_work_fingerprint"] for r in new["pending_fresh_worklist"]],options=opts,source_reader=reader)
        self.assertEqual(set((d["alternative"],d["urls"][0]) for d in got["directives"]),set((d["alternative"],d["urls"][0]) for d in ds))
        self.assertEqual(reader.reads,[url])

    def test_pending_fresh_concurrent_one_attempt_and_caller_callback_mutation(self):
        args,origins,urls=self.pending_case(missing=True)
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
        p=s.preview();ids=[r["fresh_work_fingerprint"] for r in p["pending_fresh_worklist"]]
        original=ids[:];opts=dict(max_urls_per_association=1,max_unique_urls=1)
        class MutatingReader(Reader):
            def read(self,item,parse):
                ids.clear();opts.clear()
                return super().read(item,parse)
        reader=MutatingReader({urls["Authorized brokerage"]:"Recovered fixture"})
        got=s.collect_pending_fresh(expected_fingerprint=p["manifest_fingerprint"],fresh_work_fingerprints=ids,options=opts,source_reader=reader)
        self.assertEqual(got["priority_pending_fresh_work_fingerprints"],original)
        s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=self.opts)
        fp=s.preview()["manifest_fingerprint"];barrier=Barrier(2)
        readers=[Reader({urls["Authorized brokerage"]:"Recovered fixture"}) for _ in range(2)]
        def run(reader):
            barrier.wait(timeout=5)
            try:return s.collect_pending_fresh(expected_fingerprint=fp,fresh_work_fingerprints=original,
                options=dict(max_urls_per_association=1,max_unique_urls=1),source_reader=reader)
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,readers))
        self.assertEqual(sum(x is not None for x in results),1)
        self.assertEqual(sorted(len(r.reads) for r in readers),[0,1])
        self.assertEqual(s.status()["state"],"COLLECTED")

    def ordering_fixture(self,basis=BASIS,mode="lower"):
        from test_execution_workbench import scope
        from test_execution_workbench_bound_constraints import priority_fixture
        from execution_workbench_sources import collect
        from execution_workbench_round import start
        args=priority_fixture(basis,fixture_scope=scope("Fixture mechanism "+basis["unit"],"Fixture eligible buyers","Fixture precise obligation"))
        args[3].append(dict(key="third",question="Check third fixture scope",matched_basis="Exact third time basis",decision_consequence="Compare other scope"))
        args[5].append(dict(criterion="third",basis=BASIS_TIME,baseline="Owned"))
        if mode=="mixed":
            args[3].append(dict(key="fourth",question="Check fourth fixture scope",matched_basis="Exact fourth day basis",decision_consequence="Check necessary limit"))
            args[5].append(dict(criterion="fourth",basis=BASIS_DAYS,baseline="Owned"))
            args[7]["constraints"].append(dict(criterion="fourth",basis=BASIS_DAYS,operator="AT_MOST",threshold="5"))
        if mode=="equal":args[7]["constraints"].append(dict(criterion="third",basis=BASIS_TIME,operator="AT_MOST",threshold="5"))
        class Search:
            def search(self,item):
                key=next(k for k in ("second","third","fourth") if "Check "+k in item["phrase"])
                alt="A" if " Owned " in item["phrase"] else "B"
                return [dict(kind="web",url="https://fixture.example/"+key+alt)]
        first=pr.start_priority(*args,directives=[],options=dict(dispatch_scope="EXACT_PRIORITY_CRITERIA",max_queries=6,
            max_fresh_reads=0,max_urls_per_association=1,max_unique_urls=6,anchors=[],lead_policy="BOUNDED_PRIORITY_COVERAGE"),search_reader=Search())
        d=dict(task_id=first["criterion_links"]["second"]["task_id"],alternative="Authorized brokerage",
            urls=["https://fixture.example/secondB"])
        origins=[first["round"]];old=list(args[1])
        col=collect(first["request"],[d],reader=Reader({d["urls"][0]:None if mode=="missing" else "Exact pending fixture body"}))
        args[1].append(dict(request=first["request"],directives=[d],collection=col,notes=[],
            expected_fingerprint=col["collection_fingerprint"],recheck_by=self.cutoff))
        if mode=="held":
            zero={k:v for k,v in fixture.BoundPriorityContinuationTests.zero.items() if k!="dispatch_scope"}
            origins.append(start(first["request"],old,[d],**zero,defer_associations=[{k:d[k] for k in ("task_id","alternative")}]))
        return args,origins

    def test_higher_retained_body_precedes_lower_leads_without_discarding_them(self):
        opts=dict(max_urls_per_association=1,max_unique_urls=6,max_fresh_reads=6)
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            args,origins=self.ordering_fixture(basis)
            s=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=opts)
            p=s.preview();inner=p["continuation_manifest"]
            # Previous bridge used this generic path without dedicated barrier.
            old=co.prepare_multi_continuation_round(p["priority_preparation"]["request"],args[1],
                [*origins,p["priority_hold_round"]],**opts)
            pages={x["url"]:"Lower fixture body" for x in old["continuation"]["leads"]}
            before=Reader(pages)
            co.start_multi_continuation_round(p["priority_preparation"]["request"],args[1],[*origins,p["priority_hold_round"]],
                expected_fingerprint=old["manifest_fingerprint"],source_reader=before,**opts)
            self.assertEqual(set(before.reads),{"https://fixture.example/thirdA","https://fixture.example/thirdB"})
            self.assertEqual(p["next_action"],"REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT")
            self.assertEqual(inner["round_preview"]["fresh_source_urls"],[])
            self.assertEqual(len(inner["continuation"]["leads"]),4)
            self.assertEqual({x["url"] for x in inner["continuation"]["leads"] if x["status"]=="DEFERRED_PENDING_EXACT_RETAINED_REVIEW"},
                set(before.reads))
            self.assertEqual(inner["continuation"]["additional_retained_review_barrier"]["best_priority"],"BLOCKING")
            reader=Reader(pages)
            with self.assertRaises(ValueError):s.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
            self.assertEqual(reader.reads,[])
            plan=p["pending_retained_review_plan"];r=s.collect_retained(expected_fingerprint=p["manifest_fingerprint"],
                batch_fingerprint=plan["batches"][0]["batch_fingerprint"])
            self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)
            self.assertEqual(r["directives"][0]["urls"],["https://fixture.example/secondB"])
            from test_execution_workbench_round import notes
            done=s.complete(notes(r),expected_round_fingerprint=r["round_fingerprint"])
            later=[args[0],done["waves"],*args[2:]]
            reopened=pr.prepare_bound_priority_continuation(*later,prior_rounds=origins,continuation_options=opts)
            self.assertNotIn("additional_retained_review_barrier",reopened["continuation_manifest"]["continuation"])
            self.assertTrue(set(before.reads)<=set(reopened["continuation_manifest"]["round_preview"]["fresh_source_urls"]))

    def test_equal_priority_survives_mixed_reallocation_and_no_body_controls(self):
        opts=dict(max_urls_per_association=1,max_unique_urls=6,max_fresh_reads=6)
        for mode in ("equal","mixed","held","missing"):
            with self.subTest(mode=mode):
                args,origins=self.ordering_fixture(mode=mode)
                p=pr.prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=opts)
                inner=p["continuation_manifest"];plan=inner["continuation"]
                reader=Reader({x["url"]:"Fixture exact source" for x in plan["leads"]})
                r=pr.start_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=opts,
                    expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)["round"]
                if mode=="mixed":
                    self.assertEqual(reader.reads,["https://fixture.example/fourthB"])
                    self.assertEqual({x["url"] for x in plan["leads"] if x["status"]=="DEFERRED_PENDING_EXACT_RETAINED_REVIEW"},
                        {"https://fixture.example/thirdA","https://fixture.example/thirdB"})
                elif mode=="equal":self.assertIn("https://fixture.example/thirdB",reader.reads)
                else:
                    self.assertNotIn("additional_retained_review_barrier",plan)
                    self.assertEqual(set(reader.reads),{"https://fixture.example/thirdA","https://fixture.example/thirdB"})
                self.assertFalse(r["execution_authorized"])

    def pending_fresh_coexistence_fixture(self,basis=BASIS,mode="no_retained"):
        from execution_workbench_sources import collect
        args,origins=self.ordering_fixture(basis,mode="missing")
        opts=dict(max_urls_per_association=1,max_unique_urls=6,max_fresh_reads=6)
        if mode=="lower":
            args[0]=deepcopy(args[1][-1]["request"])
            for spec in args[0]["supplemental"]:
                if "Check second" in spec["question"]:spec["priority"]="MATERIAL"
                if "Check third" in spec["question"]:spec["priority"]="BLOCKING"
        if mode in ("equal","lower"):
            args[7]["constraints"].append(dict(criterion="third",basis=BASIS_TIME,operator="AT_MOST",threshold="5"))
        if mode!="no_retained":
            p=pr.prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=opts)
            req=p["priority_preparation"]["request"];tid=p["priority_preparation"]["criterion_links"]["third"]["task_id"]
            d=dict(task_id=tid,alternative="Authorized brokerage",urls=["https://fixture.example/thirdB"])
            col=collect(req,[d],reader=Reader({d["urls"][0]:"Exact retained fixture"}))
            args[1].append(dict(request=req,directives=[d],collection=col,notes=[],expected_fingerprint=col["collection_fingerprint"],
                recheck_by=self.cutoff))
        return args,origins,opts

    def test_explicit_pending_fresh_coexists_with_generic_and_retained_routes(self):
        import execution_workbench_decisions as dec
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            for mode in ("no_retained","higher","equal","lower"):
                with self.subTest(basis=basis,mode=mode):
                    args,origins,opts=self.pending_fresh_coexistence_fixture(basis,mode)
                    session=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=opts)
                    p=session.preview();inner=p["continuation_manifest"];worklist=p["pending_fresh_worklist"]
                    self.assertEqual([x["url"] for x in worklist],["https://fixture.example/secondB"])
                    ids=[x["fresh_work_fingerprint"] for x in worklist]
                    gate=p["pending_fresh_priority_gate"]
                    expected_tier={"no_retained":None,"higher":"MATERIAL","equal":"BLOCKING","lower":"BLOCKING"}[mode]
                    self.assertEqual(gate["best_admitted_retained_priority"],expected_tier)
                    self.assertEqual(gate["eligible_fingerprints"],[] if mode=="lower" else ids)
                    self.assertEqual(gate["deferred_fingerprints"],ids if mode=="lower" else [])
                    if mode in ("no_retained","higher"):
                        self.assertEqual(p["next_action"],"IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS")
                    else:self.assertIn(p["next_action"],("IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS","REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT"))
                    pages={"https://fixture.example/secondB":"Exact fresh fixture context"}
                    reader=Reader(pages);kw=dict(expected_fingerprint=p["manifest_fingerprint"],fresh_work_fingerprints=ids,
                        options=dict(max_urls_per_association=1,max_unique_urls=1),source_reader=reader)
                    if mode=="lower":
                        with self.assertRaisesRegex(ValueError,"higher priority admitted retained"):
                            session.collect_pending_fresh(**kw)
                        self.assertEqual((session.status()["state"],reader.reads),("PREPARED",[]))
                        continue
                    original=p["priority_preparation"]["pending_recovery"]["receipt"]
                    wanted=dec.start_pending_decision_fresh_round(*args[:5],cell_ids=None,max_batches=36,
                        expected_recovery_fingerprint=original["pending_recovery_fingerprint"],
                        fresh_work_fingerprints=ids,options=kw["options"],source_reader=Reader(pages))["round"]
                    got=session.collect_pending_fresh(**kw)
                    self.assertEqual(reader.reads,list(pages))
                    self.assertEqual({k:v for k,v in got.items() if k not in ("round_fingerprint","priority_continuation_derived_round",
                        "priority_pending_fresh_work_fingerprints")},{k:v for k,v in wanted.items() if k!="round_fingerprint"})
                    self.assertEqual(pr.start_bound_priority_continuation_pending_fresh(*args,prior_rounds=origins,
                        continuation_options=opts,**dict(kw,source_reader=Reader(pages)))["round"],got)
                    self.assertFalse(got["execution_authorized"])
                    if p["next_action"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS":
                        # Exact optional fresh did not consume or silently retry generic leads.
                        other=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=opts)
                        generic_urls=inner["round_preview"]["fresh_source_urls"]
                        generic=Reader({u:"Exact generic fixture" for u in generic_urls})
                        other.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=generic)
                        self.assertEqual(generic.reads,generic_urls)
                        self.assertNotIn("https://fixture.example/secondB",generic.reads)
                        with self.assertRaises(ValueError):session.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=generic)

    def test_optional_fresh_snapshot_coexistence_requires_exact_urls(self):
        from execution_workbench_cli import dispatch
        args,origins,opts=self.pending_fresh_coexistence_fixture()
        p=pr.prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=opts)
        env=dict(zip(("request","waves","task_id","criteria","mappings","measures","observations","policy"),args))
        env.update(operation="bound_priority_continuation_pending_fresh_snapshot",prior_rounds=origins,continuation_options=opts,
            expected_fingerprint=p["manifest_fingerprint"],fresh_work_fingerprints=p["pending_fresh_priority_gate"]["eligible_fingerprints"],
            options=dict(max_urls_per_association=1,max_unique_urls=1),source_snapshots={"https://fixture.example/secondB":"Exact fixture"})
        got=dispatch(env)["round"]
        self.assertEqual([d["urls"] for d in got["directives"]],[["https://fixture.example/secondB"]])
        with self.assertRaises(ValueError):
            dispatch(dict(env,source_snapshots={"https://fixture.example/thirdB":"Wrong scope"}))

    def test_generic_retained_tier_gate_uses_native_admitted_worksheet(self):
        for mode in ("higher","equal","lower"):
            args,origins,opts=self.pending_fresh_coexistence_fixture(mode=mode)
            outer,p,validated,_,_=pr._prepare_bound_priority_continuation(*args,prior_rounds=origins,continuation_options=opts)
            # Native generic projection before the ephemeral priority hold is
            # a genuine admitted worksheet, not a forged external manifest.
            inner,generic,_,_,_=co._prepare_continuation_checked(outer["pending_retained_review_plan"]["active_request"],
                validated,origins,opts,multi=True)
            self.assertTrue(inner["continuation"]["retained_review_plan"]["batches"])
            generic["priority_pending_projection"]=p["priority_pending_projection"]
            gate=pr._pending_fresh_priority_gate(inner,generic,outer["pending_fresh_worklist"])
            self.assertEqual(gate["best_admitted_retained_priority"],"MATERIAL" if mode=="higher" else "BLOCKING")
            ids=[x["fresh_work_fingerprint"] for x in outer["pending_fresh_worklist"]]
            self.assertEqual(gate["eligible_fingerprints"],[] if mode=="lower" else ids)
            self.assertEqual(gate["deferred_fingerprints"],ids if mode=="lower" else [])

    def test_optional_pending_retained_coexists_with_generic_without_reads(self):
        from execution_workbench_round import start_retained_review_round
        from execution_workbench_cli import dispatch
        opts=dict(max_urls_per_association=1,max_unique_urls=6,max_fresh_reads=6)
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            for mode in ("lower","equal","mixed","held","missing"):
                with self.subTest(basis=basis,mode=mode):
                    args,origins=self.ordering_fixture(basis,mode)
                    session=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=opts)
                    p=session.preview();fp=p["manifest_fingerprint"];plan=p["pending_retained_review_plan"]
                    self.assertEqual(bool(plan["batches"]),mode in ("lower","equal","mixed"))
                    with self.assertRaises(ValueError):
                        session.collect_retained(expected_fingerprint=fp,batch_fingerprint="foreign")
                    self.assertEqual(session.status()["state"],"PREPARED")
                    if not plan["batches"]:continue
                    bid=plan["batches"][0]["batch_fingerprint"]
                    with self.assertRaises(ValueError):
                        session.collect_retained(expected_fingerprint=p["continuation_manifest"]["manifest_fingerprint"],batch_fingerprint=bid)
                    self.assertEqual(session.status()["state"],"PREPARED")
                    raw=start_retained_review_round(plan["active_request"],args[1],plan,bid)
                    got=session.collect_retained(expected_fingerprint=fp,batch_fingerprint=bid)
                    self.assertEqual({k:v for k,v in got.items() if k not in ("round_fingerprint","priority_continuation_derived_round")},
                        {k:v for k,v in raw.items() if k!="round_fingerprint"})
                    self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
                    self.assertFalse(got["execution_authorized"])
                    self.assertEqual(pr.start_bound_priority_continuation_retained_review(*args,prior_rounds=origins,
                        continuation_options=opts,expected_fingerprint=fp,batch_fingerprint=bid)["round"],got)
                    env=dict(zip(("request","waves","task_id","criteria","mappings","measures","observations","policy"),args))
                    env.update(operation="start_bound_priority_continuation_retained_review",prior_rounds=origins,continuation_options=opts,
                        expected_fingerprint=fp,batch_fingerprint=bid)
                    self.assertEqual(dispatch(env)["round"],got)
                    with self.assertRaises(ValueError):session.collect_retained(expected_fingerprint=fp,batch_fingerprint=bid)
                    if p["next_action"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS":
                        inner=p["continuation_manifest"];urls=inner["round_preview"]["fresh_source_urls"]
                        reader=Reader({u:"Exact generic fixture" for u in urls})
                        with self.assertRaises(ValueError):session.collect(expected_fingerprint=fp,source_reader=reader)
                        self.assertEqual(reader.reads,[])
                        other=co.ContinuationRoundSession.for_bound_priority(*args,prior_rounds=origins,continuation_options=opts)
                        other.collect(expected_fingerprint=fp,source_reader=reader)
                        self.assertEqual(reader.reads,urls)
                        self.assertNotIn("https://fixture.example/secondB",reader.reads)

    def test_admitted_retained_route_rejects_ambiguous_membership(self):
        args,origins=self.ordering_fixture(mode="lower")
        p=pr.prepare_bound_priority_continuation(*args,prior_rounds=origins,
            continuation_options=dict(max_urls_per_association=1,max_unique_urls=6,max_fresh_reads=6))
        plan=p["pending_retained_review_plan"];bid=plan["batches"][0]["batch_fingerprint"]
        self.assertEqual(pr._exact_priority_retained_route(plan,None,bid),"PENDING")
        self.assertEqual(pr._exact_priority_retained_route(None,plan,bid),"GENERIC")
        with self.assertRaises(ValueError):pr._exact_priority_retained_route(plan,plan,bid)
        with self.assertRaises(ValueError):pr._exact_priority_retained_route(dict(plan,batches=[],deferred_batches=plan["batches"]),None,bid)
        with self.assertRaises(ValueError):pr._exact_priority_retained_route(None,None,bid)

    def test_pending_retained_benchmark_exact_native_parity(self):
        from execution_workbench_bound_constraint_benchmark import run_priority_pending_retained
        r=run_priority_pending_retained(repeats=1)
        self.assertEqual((r["exact_plan_result_matches"],r["retained_collections"],r["admitted_associations"]), (12,6,6))
        self.assertEqual((r["held_associations"],r["fresh_rechecks"]), (6,3))
        self.assertEqual(r["history_validations"],dict(standalone_native=18,checked_session=12))
        self.assertEqual((r["continuation_search_callbacks"],r["continuation_source_callbacks"],r["actual_provider_calls"]),(0,0,0))

    def test_benchmark_counts_against_capable_manual_session(self):
        from execution_workbench_bound_constraint_benchmark import run_priority_session
        r=run_priority_session(repeats=1)
        self.assertEqual((r["exact_stateless_matches"],r["manual_selection_matches"],r["retained_leads"]), (9,9,18))
        self.assertEqual(r["source_callbacks"],dict(manual_session=15,stateless=15,checked_session=15))
        self.assertEqual(r["work"],dict(manual_session=dict(history_validations=18,numeric_comparisons=9),
            stateless=dict(history_validations=18,numeric_comparisons=18),
            checked_session=dict(history_validations=9,numeric_comparisons=9)))
        self.assertEqual((r["continuation_search_callbacks"],r["actual_provider_calls"]), (0,0))


    def test_pending_fresh_benchmark_exact_scoped_native_parity(self):
        from execution_workbench_bound_constraint_benchmark import run_priority_pending_fresh
        r=run_priority_pending_fresh(repeats=1)
        self.assertEqual((r["exact_plan_result_matches"],r["original_groups"],r["allowed_groups"],r["held_associations"]), (12,18,12,6))
        self.assertEqual(r["history_validations"],dict(scoped_native=21,checked_session=12))
        self.assertEqual(r["source_callbacks"],dict(scoped_native=9,checked_session=9))
        self.assertEqual((r["continuation_search_callbacks"],r["actual_provider_calls"]), (0,0))
        self.assertFalse(r["actual_commercial_improvement_proven"])


if __name__=="__main__":unittest.main()
