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
