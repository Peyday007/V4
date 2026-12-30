"""Controlled exact search capture before page-reader prerequisites."""
import unittest
from unittest.mock import patch

import execution_workbench_query_progress as progress
from execution_workbench_cli import dispatch
from execution_workbench_round import start
from test_execution_workbench import request
from test_execution_workbench_search_acquisition import REJECTED,OPTS,rounds
from test_execution_workbench_search_diagnostics import Script,source_for,HIT
from test_execution_workbench_search_refresh import RefreshReader
from test_execution_workbench_sources import Reader


class SearchCheckpoint(unittest.TestCase):
    def test_exact_selected_gb1_wrappers_import_completed_search_without_repeat(self):
        import execution_workbench_queries as queries
        import execution_workbench_sources as sources
        from execution_workbench_round import SearchReceiptPending
        from execution_workbench_gb1 import start_gb1_checks
        from execution_workbench_gb1_held_work import start_held_work
        from execution_workbench_gb1_resolution import start_resolution_checks
        from test_execution_workbench_gb1 import upstream,prepared,raw
        from test_execution_workbench_gb1_resolution import bundle,raw as resolution_raw
        from test_execution_workbench_gb1_held_work import HeldWork,raw as held_raw,AT
        from test_execution_workbench_pending_recovery import Clock
        from test_execution_workbench_sources import A
        from test_execution_workbench_queries import Search
        import copy
        HeldWork.setUpClass()
        original=upstream();b,d=raw(original);req=prepared(original)["workbench_request"]
        held,hd=held_raw(HeldWork.cases["scoped"]);packet,pd=held_raw(HeldWork.packet)
        res=bundle()["shared_counter_and_support"]
        w,r=resolution_raw(res["protected_request"]),resolution_raw(res["resolution"])
        common=dict(origin="FIXTURE",waves=[],directives=[])
        variants=(
            (start_gb1_checks,(b,d,req,[],["local:price"]),{},dict(operation="gb1_check_round_snapshot",
              gb1_request_json=b.decode(),gb1_request_sha256=d,request=req,waves=[],check_ids=["local:price"]),
              "local:price"),
            (start_held_work,(held,hd,packet,pd),dict(common,as_of=AT,check_ids=["capacity"]),
             dict(operation="gb1_held_work_round_snapshot",contract_json=held.decode(),contract_sha256=hd,
                  candidate_packet_json=packet.decode(),candidate_packet_sha256=pd,**common,as_of=AT,check_ids=["capacity"]),
             "capacity"),
            (start_resolution_checks,(w,res["protected_request_sha256"],r,res["resolution_sha256"]),
             dict(common,as_of="2026-12-25T23:00:00Z",focus={},check_ids=["local:fee_rate"]),
             dict(operation="gb1_resolution_round_snapshot",protected_request_json=w.decode(),protected_request_sha256=res["protected_request_sha256"],
                  resolution_json=r.decode(),resolution_sha256=res["resolution_sha256"],**common,
                  as_of="2026-12-25T23:00:00Z",focus={},check_ids=["local:fee_rate"]),
             "local:fee_rate"),
        )
        body={A:"Synthetic original public context"};hit=dict(kind="web",url=A)
        origins=dict(search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        with patch.object(queries,"datetime",Clock),patch.object(sources,"datetime",Clock):
            for fn,args,kwargs,env,cid in variants:
                with self.subTest(wrapper=fn.__name__):
                    empty=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],association_key="GB1_CHECK_ID")
                    blank=fn(*args,**{**kwargs,"directives":[],"options":empty})
                    tid=blank["checks"][cid]["task_id"]
                    current=blank["round"]["active_request"]
                    from execution_workbench import build
                    task=next(t for t in build(current)["tasks"] if t["task_id"]==tid)
                    anchor=dict(check_id=cid,scope_anchor=current["scope"]["business"],intent=task["question"].split()[0])
                    opts=dict(max_queries=3,max_urls_per_association=1,max_unique_urls=1,anchors=[anchor],association_key="GB1_CHECK_ID")
                    kw={**kwargs,"directives":[],"options":opts,**origins}
                    initial=Search([hit])
                    with self.assertRaises(SearchReceiptPending) as caught:
                        fn(*args,**kw,search_reader=initial)
                    receipt=caught.exception.capture["search_result"]
                    self.assertEqual(len(initial.calls),1)
                    self.assertEqual(caught.exception.capture["round_preview"]["fresh_source_urls"],[A])
                    reader=Reader(body)
                    replay=fn(*args,**kw,search_result=receipt,source_reader=reader)
                    self.assertEqual((len(initial.calls),reader.reads),(1,[A]))
                    fresh=Search([hit]);fresh_reader=Reader(body)
                    expected=fn(*args,**kw,search_reader=fresh,source_reader=fresh_reader)
                    self.assertEqual((len(fresh.calls),fresh_reader.reads),(1,[A]))
                    self.assertEqual(replay,expected)
                    self.assertEqual(replay["round"]["search_result"],receipt)
                    self.assertFalse(replay["execution_authorized"])
                    cli=dict(env,directives=[],options=opts,search_snapshots={},source_snapshots=body,search_result=receipt)
                    self.assertEqual(dispatch(cli),expected)
                    staged=Search([hit])
                    with patch("execution_workbench_round._collect_ready",side_effect=AssertionError("collection during capture")):
                        capture=fn(*args,**kw,search_reader=staged,capture_search_only=True)
                        self.assertEqual(capture,caught.exception.capture)
                        self.assertEqual(len(staged.calls),1)
                        self.assertEqual(fn(*args,**kw,search_result=receipt,capture_search_only=True),capture)
                        cli_capture=dict(cli,source_snapshots={},capture_search_only=True)
                        self.assertEqual(dispatch(cli_capture),capture)
                        fresh_capture={k:v for k,v in cli_capture.items() if k!="search_result"}
                        fresh_capture["search_snapshots"]={initial.calls[0]["phrase"]:[hit]}
                        self.assertEqual(dispatch(fresh_capture),capture)
                        with self.assertRaises(ValueError):dispatch(dict(fresh_capture,search_snapshots={**fresh_capture["search_snapshots"],"unused":[]}))
                        with self.assertRaises(ValueError):dispatch(dict(cli_capture,source_snapshots=body))
                    self.assertEqual(dispatch(dict(cli,search_result=capture["search_result"])),expected)
                    fresh_full=dict(fresh_capture,capture_search_only=False)
                    for candidate in (fresh_capture,fresh_full):
                        for wrong_map in ({},{**candidate["search_snapshots"],"unused":[]}):
                            with patch("execution_workbench_queries._read_search_capture",side_effect=AssertionError("unexpected search callback")) as searched:
                                with self.assertRaises(ValueError) as bad_snapshot:
                                    dispatch(dict(candidate,search_snapshots=wrong_map))
                                self.assertNotIsInstance(bad_snapshot.exception,SearchReceiptPending)
                                searched.assert_not_called()

                    for full_input in (cli,fresh_full):
                        for wrong in ({},{**body,"https://unused.example/page":"Unused fixture"}):
                            with patch("execution_workbench_cli.SnapshotReader.read",side_effect=AssertionError("unexpected snapshot read")) as attempted:
                                with self.assertRaises(SearchReceiptPending) as pending:
                                    dispatch(dict(full_input,source_snapshots=wrong))
                                attempted.assert_not_called()
                                self.assertEqual(pending.exception.capture,capture)

                    with self.assertRaises(ValueError):dispatch(dict(cli,search_snapshots={initial.calls[0]["phrase"]:[hit]}))
                    bad=copy.deepcopy(receipt);bad["queries"][0]["phrase"]="Tampered exact question"
                    read=Reader(body);dupe=Search([hit])
                    for changes in (dict(options=dict(opts,anchors=[])),
                                    dict(options=dict(opts,anchors=[dict(anchor,check_id="not-a-selected-check")])),
                                    dict(options=dict(opts,anchors=[dict(anchor,intent="Different exact question")])),
                                    dict(options=dict(opts,search_result=receipt)),
                                    dict(search_result=bad),dict(search_reader=dupe)):
                        with self.assertRaises(ValueError):
                            fn(*args,**{**kw,"search_result":receipt,"source_reader":read,**changes})
                    with self.assertRaises(ValueError):
                        fn(args[0],"0"*64,*args[2:],**kw,search_result=receipt,source_reader=read)
                    self.assertEqual((read.reads,dupe.calls),([],[]))

    def test_snapshot_search_key_preflight_before_any_query_or_page(self):
        from execution_workbench_round import SearchReceiptPending
        from test_execution_workbench_sources import inputs,A
        from test_execution_workbench_round import OPTIONS
        from test_execution_workbench_queries import Search
        req,ds=inputs();hits=[dict(kind="web",url=A)]
        search=Search(hits)
        capture=start(req,[],[],**OPTIONS,search_reader=search,capture_search_only=True)
        self.assertGreater(len(search.calls),1)
        snapshots={q["phrase"]:hits for q in search.calls}
        first=next(iter(snapshots))
        cli=dict(operation="research_round_snapshot",request=req,waves=[],directives=[],options=OPTIONS,
            search_snapshots=snapshots,source_snapshots={A:"Fixture body"})
        partial={k:v for k,v in snapshots.items() if k!=first}
        # Incorrect search map must never be converted to an unavailable query,
        # consume any supplied page, or produce a recoverable exact receipt.
        variants=[dict(cli,search_snapshots=partial,source_snapshots={}),
                  dict(cli,search_snapshots={**snapshots,"unused":[]}),
                  dict(cli,directives=ds[:1],search_snapshots={first:[]}),
                  dict(cli,search_result=capture["search_result"],search_snapshots={first:[]})]
        with patch("execution_workbench_queries._read_search_capture",side_effect=AssertionError("unexpected search callback")) as searched, \
             patch("execution_workbench_cli.SnapshotReader.read",side_effect=AssertionError("unexpected page callback")) as read:
            for bad in variants:
                with self.assertRaises(ValueError) as caught:dispatch(bad)
                self.assertNotIsInstance(caught.exception,SearchReceiptPending)
            searched.assert_not_called();read.assert_not_called()
        valid=dispatch(cli)
        self.assertEqual(len(valid["search_result"]["queries"]),len(snapshots))
        self.assertTrue(all(q["error"] is None for q in valid["search_result"]["queries"]))
        empty=dispatch(dict(cli,search_snapshots={k:[] for k in snapshots},source_snapshots={}))
        self.assertTrue(all(q["error"] is None and not q["hits"] for q in empty["search_result"]["queries"]))
        self.assertIsNone(empty["collection"])

    def test_snapshot_fresh_key_preflight_direct_empty_and_cache_only(self):
        from execution_workbench_round import complete,SearchReceiptPending
        from test_execution_workbench_sources import inputs,A,B
        from test_execution_workbench_round import OPTIONS,notes
        from test_execution_workbench_queries import Search
        req,ds=inputs()
        direct=dict(operation="research_round_snapshot",request=req,waves=[],directives=ds[:2],
            options=OPTIONS,search_snapshots={},source_snapshots={A:"Fixture A body",B:"Fixture B body"})
        for invalid in ({A:"Fixture A body"},{**direct["source_snapshots"],"https://unused.example/page":"Surplus"}):
            with patch("execution_workbench_cli.SnapshotReader.read",side_effect=AssertionError("unexpected snapshot read")) as attempted:
                with self.assertRaises(ValueError):dispatch(dict(direct,source_snapshots=invalid))
                attempted.assert_not_called()
        valid=dispatch(direct)
        self.assertEqual(valid["collection"]["metrics"]["unique_reads"],2)
        unavailable=dispatch(dict(direct,source_snapshots={A:"Fixture A body",B:None}))
        self.assertEqual(len(unavailable["collection"]["retrieval_errors"]),1)
        self.assertEqual(unavailable["collection"]["retrieval_errors"][0]["url"],B)
        previous=start(req,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Fixture exact retained body"}))
        done=complete(previous,notes(previous),recheck_by="2027-01-01T00:00:00Z")
        for cur,waves,search in ((req,[],Search([])),(done["next_request"],done["waves"],Search([dict(kind="web",url=A)]))):
            cap=start(cur,waves,[],**OPTIONS,search_reader=search,capture_search_only=True)
            self.assertEqual(cap["round_preview"]["fresh_source_urls"],[])
            cli=dict(operation="research_round_snapshot",request=cur,waves=waves,directives=[],
                options=OPTIONS,search_snapshots={},source_snapshots={},search_result=cap["search_result"])
            with patch("execution_workbench_cli.SnapshotReader.read",side_effect=AssertionError("unexpected snapshot read")) as attempted:
                dispatch(cli)
                with self.assertRaises(SearchReceiptPending) as pending:
                    dispatch(dict(cli,source_snapshots={A:"Unused fixture body"}))
                self.assertEqual(pending.exception.capture,cap)
                attempted.assert_not_called()

    def test_no_callback_round_receipts_preserve_replan_and_review_after_caller_mutation(self):
        from copy import deepcopy
        from execution_workbench_round import complete
        from execution_workbench import build
        from execution_intelligence import _fingerprint
        from test_execution_workbench_queries import Search
        from test_execution_workbench_sources import inputs,A
        from test_execution_workbench_round import OPTIONS,notes
        for mechanism in ("Synthetic device lease","Synthetic staffed support","Synthetic scheduled supply"):
            for mode in ("no_hit","cache_only","held","no_query"):
                with self.subTest(mechanism=mechanism,mode=mode):
                    req,_=inputs();req["scope"]["business"]=mechanism
                    tid=next(t["task_id"] for t in build(req)["next_tasks"] if t["lever"]=="permissions")
                    ds=[dict(task_id=tid,alternative="Owned",urls=[A])]
                    if mode=="cache_only":
                        first=start(req,[],ds,**OPTIONS,source_reader=Reader({A:"Retained synthetic original body"}))
                        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
                        active=done["next_request"];waves=done["waves"];hits=[dict(kind="web",url=A)]
                    else:active=req;waves=[];hits=[]
                    if mode in ("no_hit","cache_only"):
                        cap=start(active,waves,[],**OPTIONS,search_reader=Search(hits),capture_search_only=True)
                        self.assertEqual(cap["round_preview"]["fresh_source_urls"],[])
                        sr=deepcopy(cap["search_result"])
                        result=start(active,waves,[],**OPTIONS,search_result=sr)
                    else:
                        opt=dict(OPTIONS,max_queries=0)
                        if mode=="held":
                            opt.update(max_fresh_reads=0,lead_policy="BOUNDED_PRIORITY_COVERAGE")
                        result=start(active,waves,ds if mode=="held" else [],**opt)
                    pristine=deepcopy(result);original_active=deepcopy(active);original_waves=deepcopy(waves)
                    if mode=="cache_only":
                        self.assertEqual(result["collection"]["metrics"]["reader_calls"],0)
                        expected=complete(pristine,notes(pristine),recheck_by="2027-01-01T00:00:00Z")
                    else:
                        self.assertIsNone(result["collection"])
                        if mode=="no_hit":
                            expected=progress.prepare_query_progress(original_active,original_waves,[pristine],
                                max_queries=3,max_urls_per_association=1,max_unique_urls=2)
                    if mode in ("no_hit","cache_only"):sr["queries"][0]["phrase"]="Changed caller query"
                    if mode=="held":ds[0]["urls"].append("https://fixture.example/caller-added")
                    active["scope"]["objective"]="Changed caller objective"
                    if waves:waves[0]["request"]["scope"]["business"]="Changed caller archive"
                    self.assertEqual(result,pristine)
                    self.assertEqual(result["round_fingerprint"],_fingerprint({k:v for k,v in result.items() if k!="round_fingerprint"}))
                    if mode=="cache_only":
                        self.assertEqual(complete(result,notes(result),recheck_by="2027-01-01T00:00:00Z"),expected)
                    elif mode=="no_hit":
                        self.assertEqual(progress.prepare_query_progress(original_active,original_waves,[result],
                            max_queries=3,max_urls_per_association=1,max_unique_urls=2),expected)

    def test_capture_checkpoints_detach_original_receipt_and_input(self):
        from copy import deepcopy
        from execution_workbench_round import SearchReceiptPending
        from execution_intelligence import _fingerprint
        from test_execution_workbench_queries import Search
        from test_execution_workbench_sources import inputs,A
        from test_execution_workbench_round import OPTIONS
        req,ds=inputs()
        opt=deepcopy(OPTIONS)
        opt["anchors"]=[dict(task_id=ds[0]["task_id"],alternative=ds[0]["alternative"],
            scope_anchor=req["scope"]["business"],alternative_anchor=ds[0]["alternative"],intent=req["focus"]["permissions"]["question"])]
        initial=start(req,[],[],**opt,search_reader=Search([dict(kind="web",url=A)]),capture_search_only=True)
        receipt=deepcopy(initial["search_result"])
        got=start(req,[],[],**opt,search_result=receipt,capture_search_only=True)
        with self.assertRaises(SearchReceiptPending) as exc:
            start(req,[],[],**opt,search_result=receipt)
        pending=exc.exception.capture
        self.assertEqual(got,initial)
        self.assertEqual(pending,initial)
        receipt["queries"][0]["phrase"]="Changed caller-owned query"
        req["scope"]["objective"]="Changed caller-owned objective"
        opt["anchors"][0]["intent"]="Changed caller-owned intent"
        for result in (got,pending):
            self.assertEqual(result,initial)
            self.assertEqual(result["checkpoint_fingerprint"],_fingerprint({k:v for k,v in result.items()
                if k!="checkpoint_fingerprint"}))
            self.assertEqual(result["round_preview"]["preview_fingerprint"],_fingerprint({k:v for k,v in result["round_preview"].items()
                if k!="preview_fingerprint"}))

    def test_capture_only_no_hits_cache_only_and_reject_no_query(self):
        from execution_workbench_round import complete
        from test_execution_workbench_queries import Search
        from test_execution_workbench_sources import inputs,A
        from test_execution_workbench_round import OPTIONS,notes
        req,ds=inputs()
        first=start(req,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Retained exact fixture body"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        with patch("execution_workbench_round._collect_ready",side_effect=AssertionError("collection during capture")):
            empty=Search([])
            captured=start(req,[],[],**OPTIONS,search_reader=empty,capture_search_only=True)
            self.assertEqual(captured["protocol"],"goal5_round_search_checkpoint_v1")
            self.assertGreater(len(empty.calls),0)
            self.assertEqual(captured["round_preview"]["fresh_source_urls"],[])
            self.assertEqual(captured["round_preview"]["directives"],[])
            self.assertEqual(start(req,[],[],**OPTIONS,search_result=captured["search_result"],capture_search_only=True),captured)
            cache_search=Search([dict(kind="web",url=A)])
            cached=start(done["next_request"],done["waves"],[],**OPTIONS,search_reader=cache_search,capture_search_only=True)
            self.assertGreater(len(cache_search.calls),0)
            self.assertEqual(cached["round_preview"]["fresh_source_urls"],[])
            self.assertEqual(cached["round_preview"]["reused_source_urls"],[A])
            self.assertTrue(cached["round_preview"]["directives"])
            unused_search=Search([]);unused_reader=Reader({})
            for kwargs in (
                dict(search_reader=unused_search,source_reader=unused_reader,capture_search_only=True),
                dict(search_reader=unused_search,search_result=captured["search_result"],capture_search_only=True),
                dict(search_reader=unused_search,capture_search_only=1),
                dict(search_reader=unused_search,capture_search_only=None),
            ):
                with self.assertRaises(ValueError):start(req,[],[],**OPTIONS,**kwargs)
            for direct in ([],ds[:1]):
                with self.assertRaises(ValueError):start(req,[],direct,**dict(OPTIONS,max_queries=0),
                    search_reader=unused_search,capture_search_only=True)
            self.assertEqual((unused_search.calls,unused_reader.reads),([],[]))

    def test_ordinary_round_missing_page_reader_preserves_exact_capture(self):
        for mechanism in ("Fixture ordinary device","Fixture ordinary service","Fixture ordinary license"):
            with self.subTest(mechanism=mechanism):
                req=request(mechanism,"Fixture buyer","Fixture offer")
                index,web=Script([[HIT]]),Script([[]])
                reader=RefreshReader(source_for(index))
                with patch("market_sources.web_search",web):
                    with self.assertRaises(ValueError) as caught:
                        start(req,[],[],anchors=[],search_reader=reader,**OPTS)
                    checkpoint=caught.exception.capture
                    self.assertEqual(checkpoint["round_preview"]["fresh_source_urls"],[HIT["url"]])
                    result=start(req,[],[],anchors=[],search_result=checkpoint["search_result"],
                        source_reader=Reader({HIT["url"]:"Fixture controlled body."}),**OPTS)
                self.assertEqual((len(index.calls),len(web.calls)),(1,1))
                self.assertEqual(result["search_result"],checkpoint["search_result"])
                self.assertFalse(checkpoint["execution_authorized"])

    def test_ordinary_configuration_failure_preserves_exact_search_and_no_repeat(self):
        from execution_workbench_round import SearchReceiptPending
        from market_sources import Sources
        from execution_intelligence import _fingerprint
        from test_execution_workbench_queries import Search
        from test_execution_workbench_round import OPTIONS
        for mechanism in ("Fixture device","Fixture service","Fixture license"):
            for mode in ("missing","origin","absent","noncallable","fixture_native"):
                with self.subTest(mechanism=mechanism,mode=mode):
                    req=request(mechanism,"Fixture buyer","Fixture offer")
                    search=Search([HIT]);reader=Reader({HIT["url"]:"Fixture controlled body"})
                    sources={"missing":None,"origin":reader,"absent":object(),
                        "noncallable":type("BadRead",(),{"read":0})(),"fixture_native":object.__new__(Sources)}
                    bad=dict(source_reader=sources[mode])
                    if mode=="origin":bad["source_capture_origin"]="BAD"
                    with self.assertRaises(SearchReceiptPending) as caught:
                        start(req,[],[],**OPTIONS,search_reader=search,**bad)
                    checkpoint=caught.exception.capture;calls=len(search.calls)
                    self.assertGreater(calls,0);self.assertEqual(reader.reads,[])
                    self.assertEqual(checkpoint["checkpoint_fingerprint"],_fingerprint({k:v for k,v in checkpoint.items() if k!="checkpoint_fingerprint"}))
                    self.assertEqual(checkpoint["query_plan_fingerprint"],checkpoint["round_preview"]["query_plan"]["query_plan_fingerprint"])
                    self.assertEqual(checkpoint["round_preview"]["fresh_source_urls"],[HIT["url"]])
                    self.assertIn("preserve captured search receipt",str(caught.exception))
                    result=start(req,[],[],**OPTIONS,search_result=checkpoint["search_result"],source_reader=reader)
                    self.assertEqual(len(search.calls),calls);self.assertEqual(reader.reads,[HIT["url"]])
                    self.assertEqual(result["search_result"],checkpoint["search_result"])
                    self.assertEqual(result["directives"],checkpoint["round_preview"]["directives"])
                    self.assertFalse(result["execution_authorized"])

    def test_completed_search_never_mislabels_real_callback_failure_as_preflight(self):
        from test_execution_workbench_queries import Search
        from test_execution_workbench_round import OPTIONS
        req=request("Fixture callback failure","Fixture buyer","Fixture offer")
        search=Search([HIT]);calls=[]
        class Broken:
            def read(self,item,parse):
                calls.append(item["url"])
                raise RuntimeError("controlled actual callback failure")
        with self.assertRaisesRegex(RuntimeError,"actual callback failure") as caught:
            start(req,[],[],**OPTIONS,search_reader=search,source_reader=Broken())
        self.assertGreater(len(search.calls),0)
        self.assertEqual(calls,[HIT["url"]]);self.assertFalse(hasattr(caught.exception,"capture"))

    def test_post_search_cache_only_unused_reader_and_exact_recovery(self):
        from execution_workbench_round import SearchReceiptPending,complete
        from test_execution_workbench_sources import inputs,A
        from test_execution_workbench_round import OPTIONS,notes
        from test_execution_workbench_queries import Search
        q,ds=inputs()
        first=start(q,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Retained exact fixture body"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        for bad in (None,object()):
            search=Search([dict(kind="web",url=A)])
            with self.assertRaises(SearchReceiptPending) as caught:
                start(done["next_request"],done["waves"],[],**OPTIONS,search_reader=search,source_reader=bad,source_capture_origin="BAD")
            receipt=caught.exception.capture
            self.assertEqual(receipt["round_preview"]["fresh_source_urls"],[])
            n=len(search.calls)
            got=start(done["next_request"],done["waves"],[],**OPTIONS,search_result=receipt["search_result"],source_reader=bad)
            self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
            self.assertEqual(got["collection"]["metrics"]["retained_page_reuses"],1)
            self.assertEqual(len(search.calls),n)

    def test_bound_configuration_errors_preserve_exact_outer_checkpoint(self):
        from execution_workbench_round import SearchReceiptPending
        from market_sources import Sources
        for mechanism in ("Fixture bound equipment","Fixture bound data","Fixture bound license"):
            for mode in ("origin","absent","fixture_native"):
                with self.subTest(mechanism=mechanism,mode=mode):
                    req=request(mechanism,"Fixture buyer","Fixture offer")
                    index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
                    reader=RefreshReader(source_for(index));opts={**OPTS,"retry_failed_searches":True}
                    page=Reader({HIT["url"]:"Fixture controlled body."})
                    bad=dict(source_reader={"origin":page,"absent":object(),"fixture_native":object.__new__(Sources)}[mode])
                    if mode=="origin":bad["source_capture_origin"]="BAD"
                    with patch("market_sources.web_search",web):
                        prior=rounds(req,[reader]);p=progress.prepare_query_progress(req,[],prior,**opts);fp=p["progress_fingerprint"]
                        with self.assertRaises(SearchReceiptPending) as caught:
                            progress.start_query_progress(req,[],prior,expected_fingerprint=fp,search_reader=reader,**bad,**opts)
                    cp=caught.exception.capture
                    self.assertEqual(cp["protocol"],"goal5_bound_query_search_checkpoint_v1")
                    self.assertEqual(cp["progress_fingerprint"],fp)
                    self.assertEqual(cp,progress.capture_query_progress_search(req,[],prior,expected_fingerprint=fp,
                        search_result=cp["search_result"],**opts))
                    self.assertEqual(page.reads,[]);self.assertEqual((len(index.calls),len(web.calls)),(2,2))
                    got=progress.start_query_progress(req,[],prior,expected_fingerprint=fp,search_result=cp["search_result"],source_reader=page,**opts)
                    self.assertEqual(got["search_result"],cp["search_result"])
                    self.assertEqual(page.reads,[HIT["url"]]);self.assertEqual((len(index.calls),len(web.calls)),(2,2))
                    self.assertFalse(got["execution_authorized"])

    def test_direct_only_missing_reader_is_not_mislabeled_captured_search(self):
        from test_execution_workbench_sources import inputs
        req,directives=inputs()
        with self.assertRaises(ValueError) as caught:
            start(req,[],directives,anchors=[],**{**OPTS,"max_queries":0,"max_unique_urls":3})
        self.assertEqual(str(caught.exception),"explicit source reader required")
        self.assertFalse(hasattr(caught.exception,"capture"))

    def test_bound_capture_can_resume_with_no_second_search(self):
        for name in ("Fixture equipment checkpoint","Fixture data checkpoint","Fixture licensing checkpoint"):
            with self.subTest(name=name):
                req=request(name,"Fixture buyer","Fixture offer")
                index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
                reader=RefreshReader(source_for(index))
                opts={**OPTS,"retry_failed_searches":True}
                with patch("market_sources.web_search",web):
                    prior=rounds(req,[reader])
                    p=progress.prepare_query_progress(req,[],prior,**opts)
                    capture=progress.capture_query_progress_search(req,[],prior,expected_fingerprint=p["progress_fingerprint"],
                        search_reader=reader,**opts)
                self.assertEqual(capture["round_preview"]["fresh_source_urls"],[HIT["url"]])
                self.assertFalse(capture["execution_authorized"])
                self.assertEqual((len(index.calls),len(web.calls)),(2,2))
                result=progress.start_query_progress(req,[],prior,expected_fingerprint=p["progress_fingerprint"],
                    search_result=capture["search_result"],source_reader=Reader({HIT["url"]:"Fixture controlled body."}),**opts)
                self.assertEqual(result["search_result"],capture["search_result"])
                self.assertEqual((len(index.calls),len(web.calls)),(2,2))

    def test_start_missing_page_reader_returns_exact_capture_via_valueerror(self):
        req=request("Fixture missing reader","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
        reader=RefreshReader(source_for(index));opts={**OPTS,"retry_failed_searches":True}
        with patch("market_sources.web_search",web):
            prior=rounds(req,[reader])
            p=progress.prepare_query_progress(req,[],prior,**opts)
            with self.assertRaises(ValueError) as caught:
                progress.start_query_progress(req,[],prior,expected_fingerprint=p["progress_fingerprint"],search_reader=reader,**opts)
        capture=caught.exception.capture
        self.assertEqual(capture["round_preview"]["fresh_source_urls"],[HIT["url"]])
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))

    def test_cli_exact_search_receipt_preview_and_import(self):
        req=request("Fixture CLI receipt","Fixture buyer","Fixture offer")
        index,web=Script([[REJECTED],[HIT]]),Script([[],[]])
        reader=RefreshReader(source_for(index));opts={**OPTS,"retry_failed_searches":True}
        with patch("market_sources.web_search",web):
            prior=rounds(req,[reader])
            p=progress.prepare_query_progress(req,[],prior,**opts)
            capture=progress.capture_query_progress_search(req,[],prior,expected_fingerprint=p["progress_fingerprint"],
                search_reader=reader,**opts)
        envelope=dict(request=req,waves=[],prior_rounds=prior,options=opts,
            expected_fingerprint=p["progress_fingerprint"],search_result=capture["search_result"])
        self.assertEqual(dispatch(dict(operation="preview_query_progress_search_receipt",**envelope)),capture)
        with self.assertRaisesRegex(ValueError,"exact fresh"):
            dispatch(dict(operation="query_progress_round_snapshot",**envelope,source_snapshots={}))
        result=dispatch(dict(operation="query_progress_round_snapshot",**envelope,
            source_snapshots={HIT["url"]:"Fixture body."}))
        self.assertEqual(result["search_result"],capture["search_result"])
        self.assertEqual((len(index.calls),len(web.calls)),(2,2))
