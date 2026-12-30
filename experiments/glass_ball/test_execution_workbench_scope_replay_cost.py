"""Controlled multi-mechanism scope round validation-cost regressions."""
import copy
import unittest
from unittest.mock import patch

import execution_workbench_retention as history
import execution_workbench_round as round_impl
from datetime import datetime,timezone
from execution_workbench_cli import dispatch
from execution_workbench_archive import pack
from test_execution_workbench_queries import Search
from execution_workbench_decisions import prepare_pending_decision_recovery
from execution_workbench_round import preview, start
from execution_workbench_scope_adjudication import (
    prepare_scope_adjudication, prepare_scope_research_round, start_scope_research_round,
)
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_scope_adjudication import CASES, fixture, assess
from test_execution_workbench_sources import Reader

OPTIONS=dict(directives=[],anchors=[],max_queries=0,max_urls_per_association=1,max_unique_urls=1)
URL="https://fixture.example/refinement"
PENDING="https://fixture.example/pending"
BODY="Synthetic exact scoped quote"


class FixedCaptureTime(datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,30,0,0,0,tzinfo=timezone.utc).astimezone(tz)


def inputs(case, mode):
    args=list(fixture(case))
    a=assess(prepare_scope_adjudication(*args,[]))
    if mode=="retrieve":
        a=[dict(e,scope_match="MISMATCH") for e in a]
    elif mode=="recover":
        q,w,tid,criteria,mappings=args
        cur=history.merge_context(q,w)["next_request"]
        args[1]=w+[capture(cur,[dict(task_id=tid,alternative="Alternative A",urls=[PENDING])],
                           {PENDING:"Synthetic pending body"},reviewed=False)]
    return args,a


def retrieval(args,a):
    p=prepare_scope_research_round(*args,a,**OPTIONS)
    link=p["criterion_links"][0]
    return dict(OPTIONS,cell_ids=[link["cell_id"]],
                directives=[dict(task_id=link["task_id"],alternative=link["alternative"],urls=[URL])])


class ScopeReplayCost(unittest.TestCase):
    def test_review_only_and_recovery_validate_each_original_once(self):
        for case in CASES:
            for mode in ("review","recover"):
                with self.subTest(case=case[0],mode=mode):
                    args,a=inputs(case,mode)
                    with patch.object(history,"_check_wave",wraps=history._check_wave) as check:
                        p=prepare_scope_research_round(*args,a,**OPTIONS)
                    self.assertEqual(check.call_count,len(args[1]))
                    self.assertFalse(p["execution_authorized"])
                    self.assertIsNone(p["round_preview"])
                    if mode=="recover":
                        expected=prepare_pending_decision_recovery(*args,
                            cell_ids=p["retained_source_recovery"]["selected_cell_ids"],max_batches=4)
                        self.assertEqual(p["retained_source_recovery"],expected)
                    else:self.assertIsNone(p["retained_source_recovery"])

    def test_retrieval_preview_direct_and_cli_match_standalone_round(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                args,a=inputs(case,"retrieve")
                opts=retrieval(args,a)
                with patch.object(history,"_check_wave",wraps=history._check_wave) as check:
                    p=prepare_scope_research_round(*args,a,**opts)
                self.assertEqual(check.call_count,len(args[1]))
                self.assertEqual(p["round_preview"],preview(p["request"],args[1],p["directives"],**p["round_options"]))
                env=dict(operation="prepare_scope_research_round",**dict(zip(
                    ("request","waves","task_id","criteria","mappings"),args)),assessments=a,options=opts)
                with patch.object(history,"_check_wave",wraps=history._check_wave) as check:
                    self.assertEqual(dispatch(env),p)
                self.assertEqual(check.call_count,len(args[1]))

    def test_start_exact_preparation_and_read_once(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                args,a=inputs(case,"retrieve")
                opts=retrieval(args,a)
                p=prepare_scope_research_round(*args,a,**opts)
                reader=Reader({URL:BODY})
                with patch("execution_workbench_sources.datetime",FixedCaptureTime):
                    with patch.object(history,"_check_wave",wraps=history._check_wave) as check:
                        out=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                                       source_reader=reader,**opts)
                    self.assertEqual(check.call_count,len(args[1]))
                    self.assertEqual(reader.reads,[URL])
                    self.assertEqual(out["preparation"],p)
                    self.assertEqual(out["round"],start(p["request"],args[1],p["directives"],
                                                      source_reader=Reader({URL:BODY}),**p["round_options"]))
                self.assertFalse(out["execution_authorized"])

    def test_query_start_keeps_original_preparation_and_exact_reader_scope(self):
        args,a=inputs(CASES[0],"retrieve")
        base=prepare_scope_research_round(*args,a,**OPTIONS)
        link=base["criterion_links"][0]
        question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
        opts=dict(OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,
            anchors=[dict(task_id=link["task_id"],alternative=link["alternative"],
                scope_anchor=args[0]["scope"]["business"],alternative_anchor=link["alternative"],intent=question)])
        p=prepare_scope_research_round(*args,a,**opts)
        search=Search([dict(kind="web",url=URL)])
        reader=Reader({URL:BODY})
        with patch("execution_workbench_sources.datetime",FixedCaptureTime),patch("execution_workbench_queries.datetime",FixedCaptureTime):
            with patch.object(history,"_check_wave",wraps=history._check_wave) as check:
                out=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                               search_reader=search,source_reader=reader,**opts)
            self.assertEqual(check.call_count,len(args[1]))
            expected=start(p["request"],args[1],p["directives"],search_reader=Search([dict(kind="web",url=URL)]),
                           source_reader=Reader({URL:BODY}),**p["round_options"])
        self.assertEqual(out["preparation"],p)
        self.assertEqual(out["round"],expected)
        self.assertEqual(len(search.calls),1)
        self.assertEqual(reader.reads,[URL])
        self.assertEqual(out["round"]["directives"],[dict(task_id=link["task_id"],alternative=link["alternative"],urls=[URL])])

    def test_dispatch_reuses_exact_prepared_plan_across_mechanisms(self):
        for case in CASES:
            for mode in ("direct","query"):
                with self.subTest(case=case[0],mode=mode):
                    args,a=inputs(case,"retrieve")
                    opts=retrieval(args,a)
                    if mode=="query":
                        base=prepare_scope_research_round(*args,a,**opts)
                        link=base["criterion_links"][0]
                        question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
                        opts=dict(opts,directives=[],max_queries=1,anchors=[dict(
                            task_id=link["task_id"],alternative=link["alternative"],
                            scope_anchor=args[0]["scope"]["business"],alternative_anchor=link["alternative"],intent=question)])
                    p=prepare_scope_research_round(*args,a,**opts)
                    reader=Reader({URL:BODY})
                    search=Search([dict(kind="web",url=URL)])
                    with patch("execution_workbench_sources.datetime",FixedCaptureTime),patch("execution_workbench_queries.datetime",FixedCaptureTime):
                        with patch.object(round_impl,"_prepare",wraps=round_impl._prepare) as prep,patch.object(round_impl,"_project_history",wraps=round_impl._project_history) as projection,patch.object(round_impl,"_cache_plan",wraps=round_impl._cache_plan) as cache:
                            out=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                                          source_reader=reader,search_reader=search,**opts)
                        expected=start(p["request"],args[1],p["directives"],search_reader=Search([dict(kind="web",url=URL)]),
                                       source_reader=Reader({URL:BODY}),**p["round_options"])
                    self.assertEqual(out["preparation"],p)
                    self.assertEqual(out["round"],expected)
                    self.assertEqual(reader.reads,[URL])
                    self.assertEqual(len(search.calls),int(mode=="query"))
                    self.assertEqual(prep.call_count,1)
                    self.assertEqual(projection.call_count,1)
                    self.assertEqual(cache.call_count,1)
                    out["round"]["unresolved"].append({"reason":"caller modification"})
                    self.assertEqual(out["preparation"],p)

    def test_retained_body_plan_reused_without_reader_or_cutoff_extension(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                args,a=inputs(case,"retrieve")
                opts=retrieval(args,a)
                retained=args[1][0]["collection"]["pages"][0]["url"]
                opts["directives"][0]["urls"]=[retained]
                opts["max_fresh_reads"]=0
                p=prepare_scope_research_round(*args,a,**opts)
                self.assertEqual(p["round_preview"]["fresh_source_urls"],[])
                self.assertEqual(p["round_preview"]["reused_source_urls"],[retained])
                with patch("execution_workbench_sources.datetime",FixedCaptureTime):
                    with patch.object(round_impl,"_cache_plan",wraps=round_impl._cache_plan) as cache:
                        out=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],**opts)
                    expected=start(p["request"],args[1],p["directives"],**p["round_options"])
                self.assertEqual(cache.call_count,1)
                self.assertEqual(out["preparation"],p)
                self.assertEqual(out["round"],expected)
                self.assertEqual(out["round"]["collection"]["metrics"]["reader_calls"],0)
                self.assertEqual(out["round"]["prior_waves"],args[1])

    def test_query_retained_only_dispatch_reuses_post_attachment_plan(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                args,a=inputs(case,"retrieve")
                base=prepare_scope_research_round(*args,a,**OPTIONS)
                link=base["criterion_links"][0]
                question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
                opts=dict(OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,max_fresh_reads=0,
                    anchors=[dict(task_id=link["task_id"],alternative=link["alternative"],
                        scope_anchor=args[0]["scope"]["business"],alternative_anchor=link["alternative"],intent=question)])
                retained=args[1][0]["collection"]["pages"][0]["url"]
                p=prepare_scope_research_round(*args,a,**opts)
                search=Search([dict(kind="web",url=retained)])
                with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                    with patch.object(round_impl,"_cache_plan",wraps=round_impl._cache_plan) as cache:
                        out=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],search_reader=search,**opts)
                    expected=start(p["request"],args[1],p["directives"],search_reader=Search([dict(kind="web",url=retained)]),**p["round_options"])
                self.assertEqual(out["round"],expected)
                self.assertEqual(out["preparation"],p)
                self.assertEqual(out["round"]["collection"]["metrics"]["reader_calls"],0)
                self.assertEqual(out["round"]["prior_waves"],args[1])
                self.assertEqual(len(search.calls),1)
                self.assertEqual(cache.call_count,1)
                # A fresh URL without a source reader must still yield the
                # exact resumable search checkpoint rather than collection.
                fresh_opts=dict(opts,max_fresh_reads=1)
                fresh_p=prepare_scope_research_round(*args,a,**fresh_opts)
                fresh_search=Search([dict(kind="web",url=URL)])
                with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                    with self.assertRaises(round_impl.SearchReceiptPending) as pending:
                        start_scope_research_round(*args,a,expected_fingerprint=fresh_p["scope_research_fingerprint"],
                                                   search_reader=fresh_search,**fresh_opts)
                    self.assertEqual(pending.exception.capture["round_preview"]["fresh_source_urls"],[URL])
                    self.assertEqual(len(fresh_search.calls),1)

    def test_scope_search_config_errors_keep_exact_original_query_and_scope(self):
        from market_sources import Sources
        from execution_workbench_scope_adjudication import preview_scope_research_search_receipt
        for case in CASES:
            for mode in ("origin","absent","fixture_native"):
                with self.subTest(case=case[0],mode=mode):
                    args,a=inputs(case,"retrieve")
                    base=prepare_scope_research_round(*args,a,**OPTIONS);link=base["criterion_links"][0]
                    question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
                    opts=dict(OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,anchors=[dict(
                        task_id=link["task_id"],alternative=link["alternative"],scope_anchor=args[0]["scope"]["business"],
                        alternative_anchor=link["alternative"],intent=question)])
                    p=prepare_scope_research_round(*args,a,**opts);fp=p["scope_research_fingerprint"]
                    search=Search([dict(kind="web",url=URL)]);page=Reader({URL:BODY})
                    bad=dict(source_reader={"origin":page,"absent":object(),"fixture_native":object.__new__(Sources)}[mode])
                    if mode=="origin":bad["source_capture_origin"]="BAD"
                    with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                        with self.assertRaises(round_impl.SearchReceiptPending) as caught:
                            start_scope_research_round(*args,a,expected_fingerprint=fp,search_reader=search,**bad,**opts)
                        cp=caught.exception.capture
                        # Legacy scope exception still yields ordinary exact
                        # receipt; the public scoped preview independently pins it.
                        self.assertEqual(cp["protocol"],"goal5_round_search_checkpoint_v1")
                        scoped=preview_scope_research_search_receipt(*args,a,expected_fingerprint=fp,search_result=cp["search_result"],**opts)
                        self.assertEqual(scoped["preparation"],p)
                        self.assertEqual(scoped["round_preview"],cp["round_preview"])
                        self.assertEqual(scoped["search_result"],cp["search_result"])
                        self.assertEqual(len(search.calls),1);self.assertEqual(page.reads,[])
                        got=start_scope_research_round(*args,a,expected_fingerprint=fp,search_result=cp["search_result"],source_reader=page,**opts)
                        self.assertEqual(len(search.calls),1);self.assertEqual(page.reads,[URL])
                        self.assertEqual(got["preparation"],p)
                        self.assertEqual(got["round"],start(p["request"],args[1],p["directives"],search_result=cp["search_result"],
                            source_reader=Reader({URL:BODY}),**p["round_options"]))
                        self.assertFalse(got["execution_authorized"])

    def test_exact_scope_search_receipt_resume_without_repeating_search(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                args,a=inputs(case,"retrieve")
                base=prepare_scope_research_round(*args,a,**OPTIONS)
                link=base["criterion_links"][0]
                question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
                opts=dict(OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,anchors=[dict(
                    task_id=link["task_id"],alternative=link["alternative"],scope_anchor=args[0]["scope"]["business"],
                    alternative_anchor=link["alternative"],intent=question)])
                p=prepare_scope_research_round(*args,a,**opts)
                env=dict(**dict(zip(("request","waves","task_id","criteria","mappings"),args)),assessments=a,
                         options=opts,expected_fingerprint=p["scope_research_fingerprint"])
                search=Search([dict(kind="web",url=URL)])
                with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                    with self.assertRaises(round_impl.SearchReceiptPending) as pending:
                        start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                                   search_reader=search,**opts)
                    receipt=pending.exception.capture["search_result"]
                    checkpoint=dispatch(dict(env,operation="preview_scope_research_search_receipt",search_result=receipt))
                    self.assertEqual(checkpoint["preparation"],p)
                    self.assertEqual(checkpoint["round_preview"]["fresh_source_urls"],[URL])
                    self.assertEqual(checkpoint["search_result"],receipt)
                    reader=Reader({URL:BODY})
                    direct=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                            search_result=receipt,source_reader=reader,**opts)
                    self.assertEqual(reader.reads,[URL])
                    self.assertEqual(direct["preparation"],p)
                    self.assertEqual(direct["round"]["search_result"],receipt)
                    self.assertEqual(direct["round"],start(p["request"],args[1],p["directives"],search_result=receipt,
                                                         source_reader=Reader({URL:BODY}),**p["round_options"]))
                    offline=dispatch(dict(env,operation="scope_research_round_snapshot",search_result=receipt,
                                          source_snapshots={URL:BODY}))
                    self.assertEqual(offline["preparation"],p)
                    self.assertEqual(offline["round"]["search_result"],receipt)
                    self.assertEqual(offline["round"],start(p["request"],args[1],p["directives"],search_result=receipt,
                             source_reader=Reader({URL:BODY}),source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",**p["round_options"]))
                    phrase=p["round_preview"]["search_phrases"][0]
                    snapshots={phrase:[dict(kind="web",url=URL)]}
                    query_receipt=dispatch(dict(operation="search_snapshot",request=p["request"],
                        query_plan=p["round_preview"]["query_plan"],snapshots=snapshots))
                    one_shot=dispatch(dict(env,operation="scope_research_round_snapshot",search_snapshots=snapshots,source_snapshots={URL:BODY}))
                    imported=dispatch(dict(env,operation="scope_research_round_snapshot",search_result=query_receipt,source_snapshots={URL:BODY}))
                    self.assertEqual(one_shot,imported)
                    self.assertEqual(imported["round"]["search_result"]["capture_origin"],"IMPORTED_EXPLICIT_SEARCH_SNAPSHOT")
                    for changed in (dict(source_snapshots={}),dict(source_snapshots={URL:BODY,"https://fixture.example/extra":"Extra"}),
                                    dict(search_result=dict(receipt,search_fingerprint="0"*64)),dict(expected_fingerprint="0"*64)):
                        env0=dict(env,operation="scope_research_round_snapshot",search_result=receipt,source_snapshots={URL:BODY})
                        with self.assertRaises(ValueError):dispatch(dict(env0,**changed))
                    # Independent scope and search receipt integrity are both
                    # required before a source reader may be called.
                    reject_reader=Reader({URL:BODY})
                    for badfp,badreceipt in (("0"*64,receipt),(p["scope_research_fingerprint"],dict(receipt,search_fingerprint="0"*64))):
                        with self.assertRaises(ValueError):
                            start_scope_research_round(*args,a,expected_fingerprint=badfp,search_result=badreceipt,
                                source_reader=reject_reader,**opts)
                    with self.assertRaises(ValueError):
                        start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],search_result=receipt,
                            search_reader=Search(),source_reader=reject_reader,**opts)
                    self.assertEqual(reject_reader.reads,[])
                    self.assertEqual(dispatch(dict(env,operation="scope_research_round_snapshot",search_result=receipt,
                        source_snapshots={URL:None}))["round"]["collection"]["missing_reads"][0]["url"],URL)
                self.assertEqual(len(search.calls),1)
                self.assertFalse(offline["execution_authorized"])

    def test_offline_scope_snapshot_direct_and_held_exact_keys(self):
        args,a=inputs(CASES[0],"retrieve");opts=retrieval(args,a)
        p=prepare_scope_research_round(*args,a,**opts)
        env=dict(operation="scope_research_round_snapshot",**dict(zip(("request","waves","task_id","criteria","mappings"),args)),
                 assessments=a,options=opts,expected_fingerprint=p["scope_research_fingerprint"],search_snapshots={},source_snapshots={URL:BODY})
        with patch("execution_workbench_sources.datetime",FixedCaptureTime):
            actual=dispatch(env)
            self.assertEqual(actual["round"],start(p["request"],args[1],p["directives"],
                source_reader=Reader({URL:BODY}),source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",**p["round_options"]))
        self.assertEqual(actual["preparation"],p)
        for changed in (dict(source_snapshots={}),dict(source_snapshots={URL:BODY,"https://fixture.example/extra":"Extra"}),
                        dict(expected_fingerprint="0"*64),dict(search_snapshots={"unrequested":[]}),
                        dict(source_snapshots={URL:" "})):
            with patch("execution_workbench_sources.SnapshotReader.read",side_effect=AssertionError("unexpected page callback")) as attempted:
                with self.assertRaises(ValueError):dispatch(dict(env,**changed))
                attempted.assert_not_called()
        args,a=inputs(CASES[0],"review")
        p=prepare_scope_research_round(*args,a,**OPTIONS)
        hold=dict(operation="scope_research_round_snapshot",**dict(zip(("request","waves","task_id","criteria","mappings"),args)),
                 assessments=a,options=OPTIONS,expected_fingerprint=p["scope_research_fingerprint"],search_snapshots={},source_snapshots={})
        out=dispatch(hold)
        self.assertEqual(out["preparation"],p);self.assertIsNone(out["round"])
        with self.assertRaises(ValueError):dispatch(dict(hold,source_snapshots={URL:BODY}))

    def test_offline_scope_snapshot_cli_actual_file_is_private_and_nonoverwriting(self):
        import hashlib,json,stat,subprocess,sys,tempfile
        from pathlib import Path
        args,a=inputs(CASES[0],"retrieve");opts=retrieval(args,a)
        p=prepare_scope_research_round(*args,a,**opts)
        env=dict(operation="scope_research_round_snapshot",**dict(zip(("request","waves","task_id","criteria","mappings"),args)),
                 assessments=a,options=opts,expected_fingerprint=p["scope_research_fingerprint"],search_snapshots={},source_snapshots={URL:BODY})
        with tempfile.TemporaryDirectory() as temporary:
            dest=Path(temporary);ip=dest/"input.json";op=dest/"output.json"
            raw=json.dumps(env).encode();ip.write_bytes(raw)
            argv=[sys.executable,str(Path(__file__).with_name("execution_workbench_cli.py")),
                "--input",str(ip),"--sha256",hashlib.sha256(raw).hexdigest(),"--output",str(op)]
            first=subprocess.run(argv,capture_output=True,text=True)
            self.assertEqual(first.returncode,0,first.stderr)
            original=op.read_bytes()
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            self.assertEqual(json.loads(original)["result"]["preparation"],p)
            second=subprocess.run(argv,capture_output=True,text=True)
            self.assertNotEqual(second.returncode,0)
            self.assertEqual(op.read_bytes(),original)

    def test_capture_only_bound_scope_retains_fresh_retained_and_empty_results(self):
        for case in CASES:
            for mode in ("fresh","retained","empty"):
                with self.subTest(case=case[0],mode=mode):
                    args,a=inputs(case,"retrieve")
                    base=prepare_scope_research_round(*args,a,**OPTIONS);link=base["criterion_links"][0]
                    question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
                    opts=dict(OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,
                              max_fresh_reads=0 if mode=="retained" else 1,anchors=[dict(
                            task_id=link["task_id"],alternative=link["alternative"],scope_anchor=args[0]["scope"]["business"],
                            alternative_anchor=link["alternative"],intent=question)])
                    p=prepare_scope_research_round(*args,a,**opts)
                    hits=[] if mode=="empty" else [dict(kind="web",url=URL if mode=="fresh" else args[1][0]["collection"]["pages"][0]["url"])]
                    snapshots={p["round_preview"]["search_phrases"][0]:hits}
                    env=dict(**dict(zip(("request","waves","task_id","criteria","mappings"),args)),assessments=a,
                        options=opts,expected_fingerprint=p["scope_research_fingerprint"])
                    capture_env=dict(env,operation="capture_scope_research_search_snapshot",search_snapshots=snapshots)
                    with patch("execution_workbench_queries.datetime",FixedCaptureTime),patch("execution_workbench_sources.datetime",FixedCaptureTime):
                        with patch.object(round_impl,"_collect_prepared",side_effect=AssertionError("capture only: never collect")):
                            receipt=dispatch(capture_env)
                        self.assertEqual(receipt["preparation"],p)
                        self.assertEqual(receipt,dispatch(dict(env,operation="preview_scope_research_search_receipt",search_result=receipt["search_result"])))
                        self.assertEqual(receipt["round_preview"]["fresh_source_urls"],[URL] if mode=="fresh" else [])
                        snapshots2={URL:BODY} if mode=="fresh" else {}
                        with patch.object(round_impl,"_search_prepared",side_effect=AssertionError("captured search must not repeat")):
                            resumed=dispatch(dict(env,operation="scope_research_round_snapshot",search_result=receipt["search_result"],source_snapshots=snapshots2))
                        self.assertEqual(resumed["round"]["search_result"],receipt["search_result"])
                        self.assertEqual(resumed["round"]["collection"] is None,mode=="empty")
                        full_env=dict(env,operation="scope_research_round_snapshot",search_snapshots=snapshots,source_snapshots=snapshots2)
                        self.assertEqual(dispatch(full_env),resumed)
                        for route in (capture_env,full_env):
                            for invalid in ({},{**snapshots,"Unrequested":[]}):
                                with patch("execution_workbench_queries._read_search_capture",side_effect=AssertionError("unexpected query callback")) as search_attempt, \
                                     patch("execution_workbench_sources.SnapshotReader.read",side_effect=AssertionError("unexpected page callback")) as page_attempt:
                                    with self.assertRaises(ValueError) as bad:dispatch(dict(route,search_snapshots=invalid))
                                    self.assertNotIsInstance(bad.exception,round_impl.SearchReceiptPending)
                                    search_attempt.assert_not_called();page_attempt.assert_not_called()
                        imported_env=dict(env,operation="scope_research_round_snapshot",search_result=receipt["search_result"],source_snapshots=snapshots2)
                        for route in (full_env,imported_env):
                            wrong=[{**snapshots2,"https://fixture.example/unused":"Unrequested fixture body"}]
                            if snapshots2:wrong.append({})
                            for invalid in wrong:
                                with patch("execution_workbench_sources.SnapshotReader.read",side_effect=AssertionError("unexpected page callback")) as page_attempt:
                                    with self.assertRaises(round_impl.SearchReceiptPending) as pending:dispatch(dict(route,source_snapshots=invalid))
                                    page_attempt.assert_not_called()
                                    self.assertEqual(pending.exception.capture["search_result"],receipt["search_result"])
                                    self.assertEqual(pending.exception.capture["round_preview"],receipt["round_preview"])
                        for changed in (dict(expected_fingerprint="0"*64),dict(search_snapshots={}),
                                        dict(search_snapshots={**snapshots,"Unrequested":[]}),dict(search_snapshots={next(iter(snapshots)):None})):
                            with self.assertRaises(ValueError):dispatch(dict(capture_env,**changed))
                    self.assertFalse(receipt["execution_authorized"])

    def test_scope_capture_checkpoint_detaches_caller_scope_and_original_receipt(self):
        from execution_workbench_scope_adjudication import capture_scope_research_search,preview_scope_research_search_receipt
        from execution_intelligence import _fingerprint
        for case in CASES:
            with self.subTest(case=case[0]):
                args,a=inputs(case,"retrieve")
                base=prepare_scope_research_round(*args,a,**OPTIONS);link=base["criterion_links"][0]
                question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
                opts=dict(OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,anchors=[dict(
                    task_id=link["task_id"],alternative=link["alternative"],scope_anchor=args[0]["scope"]["business"],
                    alternative_anchor=link["alternative"],intent=question)])
                p=prepare_scope_research_round(*args,a,**opts);fp=p["scope_research_fingerprint"]
                with patch("execution_workbench_queries.datetime",FixedCaptureTime):
                    fresh=capture_scope_research_search(*args,a,expected_fingerprint=fp,
                        search_reader=Search([dict(kind="web",url=URL)]),**opts)
                sr=copy.deepcopy(fresh["search_result"])
                imported=preview_scope_research_search_receipt(*args,a,expected_fingerprint=fp,search_result=sr,**opts)
                baseline=copy.deepcopy(fresh)
                self.assertEqual(imported,baseline)
                def check():
                    for returned in (fresh,imported):
                        self.assertEqual(returned,baseline)
                        for obj,key in ((returned,"checkpoint_fingerprint"),(returned["preparation"],"scope_research_fingerprint"),
                                        (returned["round_preview"],"preview_fingerprint")):
                            self.assertEqual(obj[key],_fingerprint({k:v for k,v in obj.items() if k!=key}))
                sr["queries"][0]["phrase"]="Mutated caller search phrase"
                check()
                opts["anchors"][0]["intent"]="Mutated caller anchor intent"
                check()
                args[0]["scope"]["objective"]="Mutated caller objective"
                check()

    def test_capture_only_rejects_no_query_or_stale_scope_before_reader(self):
        import execution_workbench_scope_adjudication as scoped
        args,a=inputs(CASES[0],"retrieve");opts=retrieval(args,a)
        p=prepare_scope_research_round(*args,a,**opts)
        reader=Search([dict(kind="web",url=URL)])
        for fp in (p["scope_research_fingerprint"],"0"*64):
            with self.assertRaises(ValueError):
                scoped.capture_scope_research_search(*args,a,expected_fingerprint=fp,search_reader=reader,**opts)
        self.assertEqual(reader.calls,[])
        base=prepare_scope_research_round(*args,a,**OPTIONS);link=base["criterion_links"][0]
        question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
        opts=dict(OPTIONS,cell_ids=[link["cell_id"]],max_queries=1,anchors=[dict(
            task_id=link["task_id"],alternative=link["alternative"],scope_anchor=args[0]["scope"]["business"],
            alternative_anchor=link["alternative"],intent=question)])
        p=prepare_scope_research_round(*args,a,**opts)
        with self.assertRaises(ValueError):
            scoped.capture_scope_research_search(*args,a,expected_fingerprint="0"*64,search_reader=reader,**opts)
        self.assertEqual(reader.calls,[])
        class FailedSearch(Search):
            def search(self,item):
                self.calls.append(item)
                raise OSError("Controlled transport failure")
        failed=FailedSearch()
        with patch("execution_workbench_queries.datetime",FixedCaptureTime):
            with patch.object(round_impl,"_collect_prepared",side_effect=AssertionError("capture only")):
                out=scoped.capture_scope_research_search(*args,a,expected_fingerprint=p["scope_research_fingerprint"],search_reader=failed,**opts)
            self.assertEqual(out,scoped.preview_scope_research_search_receipt(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                search_result=out["search_result"],**opts))
        self.assertEqual(len(failed.calls),1)
        self.assertEqual(out["round_preview"]["fresh_source_urls"],[])
        self.assertIn("Controlled transport failure",out["search_result"]["queries"][0]["error"])

    def test_exact_scoped_completion_matches_generic_and_retains_cell_context(self):
        from execution_workbench_scope_adjudication import complete_scope_research_round
        for case in CASES:
            for mode in ("direct","query"):
                with self.subTest(case=case[0],mode=mode):
                    args,a=inputs(case,"retrieve");opts=retrieval(args,a)
                    if mode=="query":
                        base=prepare_scope_research_round(*args,a,**opts);link=base["criterion_links"][0]
                        question=next(c["criterion"]["question"] for c in base["scope_worksheet"]["cells"] if c["cell_id"]==link["cell_id"])
                        opts=dict(opts,directives=[],max_queries=1,anchors=[dict(task_id=link["task_id"],alternative=link["alternative"],
                            scope_anchor=args[0]["scope"]["business"],alternative_anchor=link["alternative"],intent=question)])
                    p=prepare_scope_research_round(*args,a,**opts)
                    with patch("execution_workbench_sources.datetime",FixedCaptureTime),patch("execution_workbench_queries.datetime",FixedCaptureTime):
                        r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                            source_reader=Reader({URL:BODY}),search_reader=Search([dict(kind="web",url=URL)]),**opts)["round"]
                    notes=[dict(review_id=x["review_id"],quote=BODY,classification="UNKNOWN",claim="Synthetic unresolved quote",
                                decision_effect="Do not infer scope match") for x in r["collection"]["review_items"]]
                    cutoff="2027-01-01T00:00:00Z"
                    env=dict(**dict(zip(("request","waves","task_id","criteria","mappings"),args)),assessments=a,
                        options=opts,expected_fingerprint=p["scope_research_fingerprint"],expected_round_fingerprint=r["round_fingerprint"],
                        round=r,notes=notes,recheck_by=cutoff)
                    baseline=round_impl.complete(r,notes,recheck_by=cutoff)
                    with patch.object(round_impl,"_search_prepared",side_effect=AssertionError("no search")),patch.object(round_impl,"_collect_prepared",side_effect=AssertionError("no capture")):
                        with patch.object(history,"_check_wave",wraps=history._check_wave) as check:
                            out=complete_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                expected_round_fingerprint=r["round_fingerprint"],round_=r,notes=notes,recheck_by=cutoff,**opts)
                        self.assertEqual(check.call_count,len(args[1])+1)
                        self.assertEqual(out,dispatch(dict(env,operation="complete_scope_research_round")))
                    self.assertEqual(out["completed"],baseline)
                    self.assertEqual(out["scope_research_fingerprint"],p["scope_research_fingerprint"])
                    self.assertEqual(out["round_fingerprint"],r["round_fingerprint"])
                    self.assertEqual(out["criterion_review_links"],[dict(**p["criterion_links"][0],review_ids=[notes[0]["review_id"]])])
                    self.assertFalse(out["execution_authorized"])
                    self.assertFalse(out["scope_context_authenticated"])

    def test_scoped_completion_rejects_swapped_and_rehashed_rounds(self):
        from execution_workbench_scope_adjudication import complete_scope_research_round
        from execution_intelligence import _fingerprint
        args,a=inputs(CASES[0],"retrieve");opts=retrieval(args,a)
        p=prepare_scope_research_round(*args,a,**opts)
        r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
            source_reader=Reader({URL:BODY}),**opts)["round"]
        changed_opts=copy.deepcopy(opts);changed_opts["directives"][0]["urls"]=[PENDING]
        p2=prepare_scope_research_round(*args,a,**changed_opts)
        swapped=start_scope_research_round(*args,a,expected_fingerprint=p2["scope_research_fingerprint"],
            source_reader=Reader({PENDING:BODY}),**changed_opts)["round"]
        # Ordinary completion legitimately accepts the other reviewed round, but
        # it must not be used as a completion of this exact preparation.
        self.assertEqual(round_impl.complete(swapped,[],recheck_by="2027-01-01T00:00:00Z")["round_fingerprint"],swapped["round_fingerprint"])
        for fake in (swapped,dict(r,unresolved=[]),dict(r,workbench=dict(r["workbench"],metrics={})),
                     dict(r,prior_waves=[]),dict(r,search_result={})):
            fake=dict(fake);fake["round_fingerprint"]=_fingerprint({k:v for k,v in fake.items() if k!="round_fingerprint"})
            with self.assertRaises(ValueError):
                complete_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                    expected_round_fingerprint=fake["round_fingerprint"],round_=fake,notes=[],recheck_by="2027-01-01T00:00:00Z",**opts)
        for scope_fp,round_fp in (("0"*64,r["round_fingerprint"]),(p["scope_research_fingerprint"],"0"*64)):
            with self.assertRaises(ValueError):
                complete_scope_research_round(*args,a,expected_fingerprint=scope_fp,
                    expected_round_fingerprint=round_fp,round_=r,notes=[],recheck_by="2027-01-01T00:00:00Z",**opts)

    def test_scope_completion_retained_failed_and_absent_collection(self):
        from execution_workbench_scope_adjudication import complete_scope_research_round
        for case in CASES:
            for mode in ("retained","failed"):
                with self.subTest(case=case[0],mode=mode):
                    args,a=inputs(case,"retrieve");opts=retrieval(args,a)
                    if mode=="retained":
                        opts["directives"][0]["urls"]=[args[1][0]["collection"]["pages"][0]["url"]]
                    p=prepare_scope_research_round(*args,a,**opts)
                    r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                        source_reader=Reader({URL:None}) if mode=="failed" else None,**opts)["round"]
                    cutoff="2027-01-01T00:00:00Z"
                    orig=round_impl.complete(r,[],recheck_by=cutoff)
                    out=complete_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                        expected_round_fingerprint=r["round_fingerprint"],round_=r,notes=[],recheck_by=cutoff,**opts)
                    self.assertEqual(out["completed"],orig)
                    self.assertEqual(out["criterion_review_links"][0]["review_ids"],
                                     [x["review_id"] for x in r["collection"]["review_items"]])
                    if mode=="retained":
                        with self.assertRaises(ValueError):
                            complete_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                expected_round_fingerprint=r["round_fingerprint"],round_=r,notes=[],recheck_by="2027-01-02T00:00:00Z",**opts)
                    else:self.assertEqual(out["criterion_review_links"][0]["review_ids"],[])
                    self.assertFalse(out["scope_context_authenticated"])
        args,a=inputs(CASES[0],"retrieve");p=prepare_scope_research_round(*args,a,**OPTIONS)
        r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],**OPTIONS)["round"]
        with self.assertRaises(ValueError):
            complete_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                expected_round_fingerprint=r["round_fingerprint"] if r else None,round_=r,notes=[],recheck_by="2027-01-01T00:00:00Z",**OPTIONS)

    def test_scope_completion_cli_private_exclusive_output(self):
        import hashlib,json,stat,subprocess,sys,tempfile
        from pathlib import Path
        args,a=inputs(CASES[0],"retrieve");opts=retrieval(args,a)
        p=prepare_scope_research_round(*args,a,**opts)
        r=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
            source_reader=Reader({URL:BODY}),**opts)["round"]
        env=dict(operation="complete_scope_research_round",**dict(zip(("request","waves","task_id","criteria","mappings"),args)),
            assessments=a,options=opts,expected_fingerprint=p["scope_research_fingerprint"],
            expected_round_fingerprint=r["round_fingerprint"],round=r,notes=[],recheck_by="2027-01-01T00:00:00Z")
        expected=dispatch(env)
        with tempfile.TemporaryDirectory() as tmp:
            ip=Path(tmp)/"input.json";op=Path(tmp)/"output.json";raw=json.dumps(env).encode();ip.write_bytes(raw)
            argv=[sys.executable,str(Path(__file__).with_name("execution_workbench_cli.py")),"--input",str(ip),
                  "--sha256",hashlib.sha256(raw).hexdigest(),"--output",str(op)]
            first=subprocess.run(argv,capture_output=True,text=True)
            self.assertEqual(first.returncode,0,first.stderr)
            original=op.read_bytes()
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            self.assertEqual(json.loads(original)["result"],expected)
            second=subprocess.run(argv,capture_output=True,text=True)
            self.assertNotEqual(second.returncode,0)
            self.assertEqual(op.read_bytes(),original)

    def test_empty_packed_history_equivalent_to_empty_list_but_invalid_archive_rejected(self):
        args,_=inputs(CASES[0],"review")
        args[1]=[];args[4]=[]
        expected=prepare_scope_research_round(*args,[],**OPTIONS)
        args[1]=pack([])
        self.assertEqual(prepare_scope_research_round(*args,[],**OPTIONS),expected)
        args[1]["archive_fingerprint"]="0"*64
        with self.assertRaises(ValueError):prepare_scope_research_round(*args,[],**OPTIONS)

    def test_original_receipts_and_changed_fingerprint_rechecked_before_reader(self):
        args,a=inputs(CASES[0],"retrieve")
        opts=retrieval(args,a)
        p=prepare_scope_research_round(*args,a,**opts)
        original=copy.deepcopy(args[1])
        class MutatingReader(Reader):
            def read(self,item,parse):
                args[1][0]["collection"]["pages"][0]["text"]="Changed caller-owned receipt"
                return super().read(item,parse)
        out=start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                       source_reader=MutatingReader({URL:BODY}),**opts)
        self.assertEqual(out["round"]["prior_waves"],original)
        reader=Reader({URL:BODY})
        with self.assertRaises(ValueError):
            start_scope_research_round(*args,a,expected_fingerprint=p["scope_research_fingerprint"],
                                       source_reader=reader,**opts)
        self.assertEqual(reader.reads,[])
        args[1]=original
        with self.assertRaises(ValueError):
            start_scope_research_round(*args,a,expected_fingerprint="0"*64,source_reader=reader,**opts)
        self.assertEqual(reader.reads,[])

    def test_no_public_validated_snapshot_option(self):
        args,a=inputs(CASES[0],"retrieve")
        with self.assertRaises(TypeError):
            prepare_scope_research_round(*args,a,**OPTIONS,validated=history._validate_history(args[1]))

if __name__=="__main__":unittest.main()
