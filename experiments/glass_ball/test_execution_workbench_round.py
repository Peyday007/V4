"""Integrated bounded round with synthetic transport only."""
import copy
import unittest
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_queries import Search
from execution_workbench import build

OPTIONS=dict(max_queries=3,max_urls_per_association=1,max_unique_urls=2,anchors=[])

def notes(round_):
    c=round_["collection"]
    return [dict(review_id=x["review_id"],quote=next(p["text"] for p in c["pages"] if p["url"]==x["url"]),
                 classification="SUPPORTS_CONTEXT",claim="Fixture exact context",decision_effect="Check independently")
            for x in c["review_items"]]


class RoundTests(unittest.TestCase):
    def test_explicit_leads_first_then_search_missing_alternative_and_reuse_body(self):
        from execution_workbench_round import start,complete
        req,ds=inputs()
        search=Search([{"kind":"web","url":A}])
        read=Reader({A:"Fixture source A"})
        first=start(req,[],ds[:1],**OPTIONS,search_reader=search,source_reader=read)
        self.assertEqual(search.calls,[])
        self.assertEqual(read.reads,[A])
        self.assertEqual(first["phase"],"DIRECT_LEADS")
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        self.assertFalse(done["execution_authorized"])
        second=start(done["next_request"],done["waves"],[],**OPTIONS,
                     search_reader=search,source_reader=Reader({}))
        self.assertEqual(second["phase"],"SEARCH_LEADS")
        self.assertEqual(len(search.calls),3)
        self.assertEqual(second["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(second["collection"]["metrics"]["retained_page_reuses"],1)
        self.assertNotIn("Owned",[x["alternative"] for x in second["collection"]["review_items"]])
        done2=complete(second,notes(second),recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(len(done2["waves"]),2)
        self.assertEqual(len(done2["workbench"]["tasks"]),19)

    def test_prepared_collection_reuses_exact_current_work_without_rebuild(self):
        from unittest.mock import patch
        import execution_workbench_sources as sources
        from execution_workbench_round import start,complete
        req,ds=inputs()
        options={**OPTIONS,"max_queries":0}
        with patch.object(sources,"build",wraps=sources.build) as builds:
            first=start(req,[],ds[:1],**options,source_reader=Reader({A:"Fixture A"}))
            self.assertEqual(builds.call_count,0)
        self.assertEqual(first["collection"]["request_fingerprint"],sources._fingerprint(req))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        current=done["next_request"]
        with patch.object(sources,"build",wraps=sources.build) as builds:
            second=start(current,done["waves"],ds[2:],**options,source_reader=Reader({}))
            # Original historical wave must still be independently rebuilt.
            self.assertEqual(builds.call_count,1)
        self.assertEqual(second["collection"]["metrics"]["retained_page_reuses"],1)
        self.assertEqual(second["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(second["collection"]["request_fingerprint"],sources._fingerprint(second["active_request"]))
        self.assertFalse(second["execution_authorized"])
        self.assertEqual(len(complete(second,notes(second),recheck_by="2027-01-01T00:00:00Z")["waves"]),2)

    def test_prepared_collection_rejects_changed_exact_request_before_reads(self):
        from execution_workbench_round import _prepare,_collect_prepared
        from execution_workbench_retention import _validate_history
        req,ds=inputs()
        validated=_validate_history([])
        p=_prepare(req,validated,ds[:1],**{**OPTIONS,"max_queries":0})
        req["as_of"]="2026-12-29T00:00:00Z"
        reader=Reader({A:"Fixture A"})
        with self.assertRaisesRegex(ValueError,"request changed after exact round preparation"):
            _collect_prepared(p,validated,source_reader=reader,source_capture_origin="CALLER_SUPPLIED_READER")
        self.assertEqual(reader.reads,[])

    def test_budget_and_empty_sources_preserve_work_without_read_or_review(self):
        from execution_workbench_round import start,complete
        req,_=inputs()
        search=Search(); read=Reader({})
        r=start(req,[],[],max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[],
                search_reader=search,source_reader=read)
        self.assertIsNone(r["collection"])
        self.assertEqual(read.reads,[])
        self.assertEqual(len(search.calls),1)
        self.assertEqual(len(r["workbench"]["tasks"]),19)
        self.assertTrue(r["unresolved"])
        with self.assertRaises(ValueError):complete(r,[],recheck_by="2027-01-01T00:00:00Z")

    def test_tamper_and_offline_snapshot_boundary(self):
        from execution_workbench_cli import dispatch
        from execution_workbench_round import complete
        req,ds=inputs()
        env=dict(operation="research_round_snapshot",request=req,waves=[],directives=ds[:1],options=OPTIONS,
                 search_snapshots={},source_snapshots={A:"Fixture A"})
        r=dispatch(env)
        self.assertEqual(r["collection"]["capture_origin"],"IMPORTED_EXPLICIT_SNAPSHOT")
        bad=copy.deepcopy(r);bad["collection"]["pages"][0]["text"]="fabricated"
        with self.assertRaises(ValueError):complete(bad,notes(r),recheck_by="2027-01-01T00:00:00Z")
        result=dispatch(dict(operation="complete_round",round=r,notes=notes(r),recheck_by="2027-01-01T00:00:00Z"))
        self.assertFalse(result["execution_authorized"])
        with self.assertRaises(ValueError):dispatch(dict(env,source_snapshots={A:"Fixture A",B:"Unrequested"}))

    def test_preview_exact_next_reads_and_resume_without_duplicate_search(self):
        from execution_workbench_round import preview,start,complete
        from execution_workbench_queries import search as query_search
        from execution_workbench_cli import dispatch
        req,ds=inputs()
        pre=preview(req,[],ds[:1],**OPTIONS)
        self.assertEqual(pre["phase"],"DIRECT_LEADS")
        self.assertEqual(pre["fresh_source_urls"],[A])
        self.assertEqual(pre["search_phrases"],[])
        self.assertEqual(len(pre["task_worksheet"]),19)
        self.assertTrue(any(t["route"]=="DEFER_PREREQUISITES" for t in pre["task_worksheet"]))
        self.assertFalse(pre["execution_authorized"])
        env=dict(operation="preview_research_round",request=req,waves=[],directives=ds[:1],options=OPTIONS,search_result=None)
        self.assertEqual(dispatch(env),pre)
        first=start(req,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Fixture A"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        current=done["next_request"];waves=done["waves"]
        upcoming=preview(current,waves,[],**OPTIONS)
        self.assertEqual(upcoming["phase"],"SEARCH_LEADS")
        self.assertEqual(upcoming["search_phrases"],[q["phrase"] for q in upcoming["query_plan"]["queries"]])
        self.assertIsNone(upcoming["fresh_source_urls"])
        sr=Search([{"kind":"web","url":A}])
        receipt=query_search(upcoming["active_request"],upcoming["query_plan"],reader=sr)
        after=preview(current,waves,[],**OPTIONS,search_result=receipt)
        self.assertEqual(after["fresh_source_urls"],[])
        self.assertEqual(after["reused_source_urls"],[A])
        self.assertEqual(after["search_phrases"],[])
        before_calls=len(sr.calls)
        run=start(current,waves,[],**OPTIONS,search_result=receipt,search_reader=sr,source_reader=Reader({}))
        self.assertEqual(len(sr.calls),before_calls)
        self.assertEqual(run["directives"],after["directives"])
        self.assertEqual(run["collection"]["metrics"]["reader_calls"],0)
        snapshot=dispatch(dict(operation="research_round_snapshot",request=current,waves=waves,directives=[],options=OPTIONS,
            search_snapshots={},source_snapshots={},search_result=receipt))
        self.assertEqual(snapshot["directives"],run["directives"])
        bad=copy.deepcopy(receipt);bad["queries"][0]["hits"][0]["url"]=B
        with self.assertRaises(ValueError):preview(current,waves,[],**OPTIONS,search_result=bad)

    def test_in_memory_session_validates_once_isolates_mutation_and_does_not_repeat_reads(self):
        from unittest.mock import patch
        from execution_workbench_round import ResearchRoundSession,_validate_history
        from execution_workbench_queries import search as query_search
        req,_=inputs();original=copy.deepcopy(req)
        reader=Search([{"kind":"web","url":A}])
        with patch("execution_workbench_round._validate_history",wraps=_validate_history) as validation:
            session=ResearchRoundSession(req,[],[],**OPTIONS)
            first=session.preview()
            req["scope"]["business"]="Other unrelated supplied scope"
            first["active_request"]["scope"]["business"]="Tampered"
            clean=session.preview()
            self.assertEqual(clean["active_request"],original)
            receipt=query_search(clean["active_request"],clean["query_plan"],reader=reader)
            with self.assertRaises(ValueError):session.collect(source_reader=Reader({A:"Fixture A"}))
            session.attach_search_result(receipt)
            after=session.preview()
            receipt["queries"][0]["hits"][0]["url"]=B
            self.assertEqual(after["fresh_source_urls"],[A])
            read=Reader({A:"Fixture A"})
            done=session.collect(source_reader=read)
            self.assertEqual(read.reads,[A])
            self.assertEqual(done["directives"],after["directives"])
            self.assertEqual(validation.call_count,1)
            with self.assertRaises(ValueError):session.collect(source_reader=read)

    def test_round_reuses_only_freshly_built_invocation_work_preserving_external_replay(self):
        from unittest.mock import patch
        import execution_workbench_round as round_api
        import execution_workbench_queries as queries
        import execution_workbench_sources as sources
        from execution_intelligence import _fingerprint
        req,_=inputs()
        for mode in ("ORDERED","GREEDY_PRIORITY_COVERAGE","BOUNDED_PRIORITY_COVERAGE"):
            opts=dict(OPTIONS,lead_policy=mode,query_policy="PRIORITY_TASK_COVERAGE")
            with patch.object(round_api,"build",wraps=round_api.build) as rb, \
                 patch.object(queries,"build",wraps=queries.build) as qb, \
                 patch.object(sources,"build",wraps=sources.build) as sb:
                session=round_api.ResearchRoundSession(req,[],[],**opts)
                before=session.preview()
                search_reader=Search([{"kind":"web","url":A}])
                receipt=queries.search(req,before["query_plan"],reader=search_reader)
                session.attach_search_result(receipt)
                after=session.preview()
                collected=session.collect(source_reader=Reader({A:"Fixture A"}))
                self.assertEqual((rb.call_count,qb.call_count,sb.call_count),(1,2,0))
                self.assertEqual(collected["directives"],after["directives"])
                self.assertEqual(len(search_reader.calls),len(before["search_phrases"]))
            self.assertEqual(after,round_api.preview(req,[],[],**opts,search_result=receipt))
            # Rehashed caller-modified query plans and external receipts cannot
            # use the invocation-local shortcut. Replay must reject them.
            altered=copy.deepcopy(before["query_plan"])
            altered["workbench"]["tasks"][0]["question"]="foreign scope"
            altered["query_plan_fingerprint"]=_fingerprint({k:v for k,v in altered.items() if k!="query_plan_fingerprint"})
            reader=Search([{"kind":"web","url":A}])
            with self.assertRaises(ValueError):
                queries.search(req,altered,reader=reader)
            self.assertEqual(reader.calls,[])
            bad=copy.deepcopy(receipt)
            bad["queries"][0]["phrase"]="changed phrase"
            bad["search_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="search_fingerprint"})
            pending=round_api.ResearchRoundSession(req,[],[],**opts)
            with self.assertRaises(ValueError):
                pending.attach_search_result(bad)
            self.assertEqual(pending.preview(),before)

    def test_session_exact_fast_isolation_preserves_aliases_types_and_retained_history(self):
        from execution_workbench_round import _isolate, ResearchRoundSession, start, complete
        from execution_intelligence import _fingerprint
        class CustomList(list):
            pass
        shared=[{"x": 1, "unicode": "é", "float": -0.0, "truth": True}]
        raw={"a": shared, "b": shared, "tuple": (shared,), "custom": CustomList([shared])}
        cloned=_isolate(raw)
        self.assertEqual(cloned,copy.deepcopy(raw))
        self.assertEqual(_fingerprint(cloned),_fingerprint(raw))
        self.assertIs(cloned["a"],cloned["b"])
        self.assertIs(cloned["a"],cloned["tuple"][0])
        self.assertIs(cloned["a"],cloned["custom"][0])
        self.assertIs(type(cloned["custom"]),CustomList)
        cloned["a"][0]["x"]=2
        self.assertEqual(raw["a"][0]["x"],1)

        req,ds=inputs()
        first=start(req,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Fixture A"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        expected=copy.deepcopy(done)
        direct=[dict(ds[1],urls=[A])]
        session=ResearchRoundSession(done["next_request"],done["waves"],direct,**OPTIONS)
        pre=session.preview()
        original=copy.deepcopy(pre)
        done["waves"][0]["collection"]["pages"][0]["text"]="changed caller history"
        direct[0]["urls"][0]=B
        pre["task_worksheet"][0]["blocked_by"].append("tampered")
        pre["active_request"]["scope"]["business"]="tampered"
        self.assertEqual(session.preview(),original)
        result=session.collect(source_reader=Reader({}))
        self.assertEqual(result["prior_waves"],expected["waves"])
        self.assertEqual(result["collection"]["metrics"]["reader_calls"],0)
        result["prior_waves"][0]["request"]["scope"]["business"]="mutated after collection"
        result["directives"][0]["urls"][0]=B
        self.assertEqual(session.preview(),original)

    def test_explicit_lead_policies_reuse_allocator_through_direct_search_session_and_cli(self):
        from execution_workbench_round import start,preview,ResearchRoundSession
        from execution_workbench_queries import search as query_search,route_bounded_coverage
        from execution_workbench_cli import dispatch
        req,ds=inputs()
        # Two alternatives can use B; first association also has an unrelated A.
        direct=[dict(ds[0],urls=[A,B]),ds[1],dict(ds[2],urls=[B])]
        opts=dict(OPTIONS,max_unique_urls=1)
        old=preview(req,[],direct,**opts)
        self.assertEqual(len(old["directives"]),1)
        self.assertEqual(old,preview(req,[],direct,**opts,lead_policy="ORDERED"))
        for mode in ("GREEDY_PRIORITY_COVERAGE","BOUNDED_PRIORITY_COVERAGE"):
            options=dict(opts,lead_policy=mode)
            pre=preview(req,[],direct,**options)
            self.assertEqual(pre["lead_policy"],mode)
            self.assertEqual(len(pre["directives"]),3)
            self.assertEqual(pre["fresh_source_urls"],[B])
            self.assertTrue(any(A in x.get("urls",[]) for x in pre["unresolved"]))
            read=Reader({B:"Synthetic shared source"})
            session=ResearchRoundSession(req,[],direct,**options)
            self.assertEqual(session.preview(),pre)
            got=session.collect(source_reader=read)
            self.assertEqual(read.reads,[B])
            self.assertEqual(got["directives"],pre["directives"])
            self.assertEqual(got["lead_policy"],mode)
            self.assertEqual(got["direct_allocation"],pre["direct_allocation"])
            via=dispatch(dict(operation="preview_research_round",request=req,waves=[],directives=direct,options=options,search_result=None))
            self.assertEqual(via,pre)
        options=dict(opts,lead_policy="BOUNDED_PRIORITY_COVERAGE")
        ses=ResearchRoundSession(req,[],[],**options);pre=ses.preview()
        reader=Search([{"kind":"web","url":A},{"kind":"web","url":B}])
        receipt=query_search(req,pre["query_plan"],reader=reader)
        expected=route_bounded_coverage(req,pre["query_plan"],receipt,max_unique_urls=1,max_urls_per_association=1)
        ses.attach_search_result(receipt)
        after=ses.preview()
        self.assertEqual(after["lead_routing"],expected)
        self.assertEqual(after,preview(req,[],[],**options,search_result=receipt))
        read=Reader({A:"Fixture A",B:"Fixture B"})
        calls=len(reader.calls)
        got=start(req,[],[],**options,search_result=receipt,search_reader=reader,source_reader=read)
        self.assertEqual(got["lead_routing"],expected)
        self.assertEqual(len(reader.calls),calls)
        self.assertEqual(read.reads,after["fresh_source_urls"])
        with self.assertRaises(ValueError):preview(req,[],[],**opts,lead_policy="UNREVIEWED")

    def test_fresh_read_budget_uses_only_exact_active_retained_sources_and_keeps_unknowns(self):
        from execution_workbench_round import start,preview,ResearchRoundSession
        from execution_workbench_queries import search as query_search
        from execution_workbench_cli import dispatch
        from test_execution_workbench_cache import fixture,later_wave
        from execution_workbench_sources import collect
        req,first,desired=fixture()
        direct=[dict(desired[0],urls=[B,A]),desired[1]]
        for policy in ("GREEDY_PRIORITY_COVERAGE","BOUNDED_PRIORITY_COVERAGE"):
            options=dict(OPTIONS,lead_policy=policy,max_fresh_reads=0)
            pre=preview(req,[first],direct,**options)
            self.assertEqual(pre["fresh_source_urls"],[])
            self.assertEqual(pre["reused_source_urls"],[A])
            self.assertEqual(pre["max_fresh_reads"],0)
            self.assertEqual(len(pre["directives"]),1)
            self.assertEqual(pre["directives"][0]["urls"],[A])
            self.assertTrue(any(B in row.get("urls",[]) for row in pre["unresolved"]))
            session=ResearchRoundSession(req,[first],direct,**options)
            self.assertEqual(session.preview(),pre)
            read=Reader({})
            got=session.collect(source_reader=read)
            self.assertEqual(read.reads,[])
            self.assertEqual(got["collection"]["metrics"]["reader_calls"],0)
            self.assertEqual(got["collection"]["metrics"]["retained_page_reuses"],1)
            self.assertEqual(got["collection"]["reused_pages"][0]["original_collection_fingerprint"],
                             first["collection"]["collection_fingerprint"])
            snapshot=dispatch(dict(operation="research_round_snapshot",request=req,waves=[first],directives=direct,
                options=options,source_snapshots={},search_snapshots={}))
            self.assertEqual(snapshot["directives"],got["directives"])
            two=preview(req,[first],direct,**dict(options,max_fresh_reads=1))
            self.assertEqual(two["fresh_source_urls"],[B])
            self.assertEqual(len(two["directives"]),2)
            expired=preview(dict(req,as_of="2027-02-01T00:00:00Z"),[first],direct,**dict(options,max_queries=0))
            self.assertEqual(expired["directives"],[])
            self.assertEqual(expired["reused_source_urls"],[])
            new=collect(req,first["directives"],reader=Reader({A:"Different fixture content"}))
            revised=later_wave(req,first["directives"],new)
            changed=preview(req,[first,revised],direct,**dict(options,max_queries=0))
            self.assertEqual(changed["directives"],[])
            self.assertEqual(changed["reused_source_urls"],[])
            initial=preview(req,[first],[],**options)
            receipt=query_search(initial["active_request"],initial["query_plan"],reader=Search([{"kind":"web","url":B},{"kind":"web","url":A}]))
            after=preview(req,[first],[],**options,search_result=receipt)
            self.assertEqual(after["fresh_source_urls"],[])
            self.assertEqual(after["reused_source_urls"],[A])
            self.assertTrue(after["directives"])
            self.assertTrue(all(d["urls"]==[A] for d in after["directives"]))
            run=start(req,[first],[],**options,search_result=receipt,source_reader=Reader({}))
            self.assertEqual(run["directives"],after["directives"])
            self.assertEqual(run["collection"]["metrics"]["reader_calls"],0)
        with self.assertRaises(ValueError):preview(req,[first],direct,**OPTIONS,max_fresh_reads=0)
        with self.assertRaises(ValueError):preview(req,[first],direct,**dict(OPTIONS,lead_policy="BOUNDED_PRIORITY_COVERAGE"),max_fresh_reads=3)

    def test_bounded_fresh_allocator_matches_independent_small_subset_oracle(self):
        from itertools import combinations
        from random import Random
        from execution_workbench_queries import _allocate_priority_coverage
        rng=Random(20261225)
        for _ in range(80):
            names=list("abcdefg");n=rng.randint(2,8)
            rows=[rng.sample(names,rng.randint(1,len(names))) for _ in range(n)]
            tiers=[rng.randrange(3) for _ in rows]
            total=rng.randint(1,4);fresh=rng.randrange(total+1)
            cached=set(rng.sample(names,rng.randrange(len(names)+1)))
            expected=max(tuple(sum(t==tier and bool(set(row)&set(group)) for row,t in zip(rows,tiers))
                               for tier in range(3))
                         for size in range(total+1) for group in combinations(names,size)
                         if len(set(group)-cached)<=fresh)
            picked,metrics,optim=_allocate_priority_coverage(rows,tiers,1,total,bounded=True,
                                                            cached_urls=cached,max_fresh_reads=fresh)
            self.assertTrue(optim["exact_first_cover_for_supplied_priority"])
            actual=tuple(sum(t==tier and bool(row) for row,t in zip(picked,tiers)) for tier in range(3))
            self.assertEqual(actual,expected)
            used={u for row in picked for u in row}
            self.assertLessEqual(len(used),total)
            self.assertLessEqual(len(used-cached),fresh)
            self.assertEqual(metrics["read_budget"]["fresh_urls"],len(used-cached))
            self.assertTrue(all(set(a)<=set(b) for a,b in zip(picked,rows)))

    def test_explicit_deferral_does_not_read_direct_lead_or_drop_its_urls(self):
        from execution_workbench_round import start,preview
        req,ds=inputs()
        deferred={k:ds[0][k] for k in ("task_id","alternative")}
        for policy in ("ORDERED","GREEDY_PRIORITY_COVERAGE","BOUNDED_PRIORITY_COVERAGE"):
            options=dict(OPTIONS,lead_policy=policy,defer_associations=[deferred],max_queries=0)
            pre=preview(req,[],ds[:2],**options)
            self.assertEqual(pre["directives"],ds[1:2])
            self.assertTrue(any(x.get("directive")==ds[0] and x["reason"]=="EXPLICIT_DIRECT_LEAD_DEFERRAL_RETAINED" for x in pre["unresolved"]))
            read=Reader({B:"Fixture B"})
            got=start(req,[],ds[:2],**options,source_reader=read)
            self.assertEqual(read.reads,[B])
            self.assertEqual(got["directives"],pre["directives"])
            none=preview(req,[],ds[:1],**options)
            self.assertEqual(none["directives"],[])
            self.assertEqual(none["fresh_source_urls"],[])


    def test_initial_session_does_not_repeat_transport_after_post_read_exception(self):
        import execution_workbench_round as api
        from unittest.mock import patch
        req,ds=inputs();s=api.ResearchRoundSession(req,[],ds[:1],**OPTIONS)
        reader=Reader({A:"Fixture A"})
        self.assertEqual(s.status()["state"],"PREPARED")
        original=api._collect_packet
        def post_read_failure(*a,**kw):
            original(*a,**kw)
            raise RuntimeError("controlled failure after actual synthetic read")
        with patch.object(api,"_collect_packet",side_effect=post_read_failure) as collector:
            # Missing reader is a correctable prerequisite, not an attempt.
            with self.assertRaises(ValueError):s.collect()
            self.assertEqual(collector.call_count,0)
            self.assertEqual(s.status()["state"],"PREPARED")
            with self.assertRaises(RuntimeError):s.collect(source_reader=reader)
            self.assertEqual(reader.reads,[A])
            with self.assertRaises(ValueError):s.collect(source_reader=reader)
            self.assertEqual(collector.call_count,1)
            self.assertEqual(reader.reads,[A])
            status=s.status();self.assertEqual(status["state"],"FAILED_NO_ROUND")
            self.assertTrue(status["attempt_consumed"]);self.assertIsNone(status["round_fingerprint"])
            with self.assertRaises(ValueError):s.recover_collected(expected_round_fingerprint="0"*64)

    def test_initial_session_rejects_configuration_before_attempt(self):
        import execution_workbench_round as api
        from market_sources import Sources
        req,ds=inputs();s=api.ResearchRoundSession(req,[],ds[:1],**OPTIONS)
        reader=Reader({A:"Fixture A"})
        for bad in (dict(source_reader=None),dict(source_reader=object()),
                    dict(source_reader=type("BadReader",(),{"read":False})()),
                    dict(source_reader=object.__new__(Sources)),
                    dict(source_reader=reader,source_capture_origin="BAD")):
            with self.assertRaises(ValueError):s.collect(**bad)
            self.assertEqual(s.status()["state"],"PREPARED")
            self.assertFalse(s.status()["attempt_consumed"])
            self.assertEqual(reader.reads,[])
        got=s.collect(source_reader=reader)
        self.assertEqual(reader.reads,[A])
        self.assertEqual(got["collection"]["metrics"]["unique_reads"],1)
        self.assertEqual(s.status()["state"],"COLLECTED")

    def test_initial_session_concurrent_collection_claim_is_single_attempt(self):
        import execution_workbench_round as api
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from unittest.mock import patch
        req,ds=inputs();s=api.ResearchRoundSession(req,[],ds[:1],**OPTIONS)
        reader=Reader({A:"Fixture A"});entered=Event();release=Event()
        original=api._collect_packet
        def held(*a,**kw):
            entered.set()
            if not release.wait(5):raise RuntimeError("fixture timed out")
            return original(*a,**kw)
        with patch.object(api,"_collect_packet",side_effect=held) as collector, ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(s.collect,source_reader=reader)
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(s.status()["state"],"IN_FLIGHT")
                second=pool.submit(s.collect,source_reader=reader)
                with self.assertRaises(ValueError):second.result(timeout=2)
            finally:
                release.set()
            r=first.result(timeout=3);self.assertIsNotNone(r["collection"])
            self.assertEqual(s.status()["state"],"COLLECTED")
            recovered=s.recover_collected(expected_round_fingerprint=r["round_fingerprint"]);self.assertEqual(recovered,r)
            recovered["directives"].clear();self.assertEqual(s.recover_collected(expected_round_fingerprint=r["round_fingerprint"]),r)
            self.assertEqual(collector.call_count,1)
            self.assertEqual(reader.reads,[A])

    def test_initial_session_preview_pin_and_explicit_completion_reuse(self):
        import execution_workbench_round as api
        import execution_workbench_retention as retention
        from unittest.mock import patch
        req,ds=inputs();cutoff="2027-01-01T00:00:00Z"
        first=api.start(req,[],ds[:1],**OPTIONS,source_reader=Reader({A:"Fixture A"}))
        done=api.complete(first,notes(first),recheck_by=cutoff)
        s=api.ResearchRoundSession(done["next_request"],done["waves"],[dict(ds[1],urls=[A])],**OPTIONS)
        p=s.preview();reader=Reader({})
        with self.assertRaises(ValueError):s.collect(source_reader=reader,expected_preview_fingerprint="0"*64)
        got=s.collect(source_reader=reader,expected_preview_fingerprint=p["preview_fingerprint"])
        self.assertEqual(reader.reads,[])
        review=notes(got);fid=got["round_fingerprint"]
        with patch.object(retention,"review",wraps=retention.review) as check:
            expected=copy.deepcopy(api.complete(got,review,recheck_by=cutoff))
            self.assertEqual(check.call_count,2)
        got["collection"]["pages"].clear();got["prior_waves"].clear()
        with self.assertRaises(ValueError):s.complete(review,expected_round_fingerprint="0"*64,recheck_by=cutoff)
        with self.assertRaises(ValueError):s.complete([{"wrong":"note"}],expected_round_fingerprint=fid,recheck_by=cutoff)
        with patch.object(retention,"review",wraps=retention.review) as check:
            completed=s.complete(review,expected_round_fingerprint=fid,recheck_by=cutoff)
            self.assertEqual(check.call_count,1)
        self.assertEqual(completed,expected)
        self.assertEqual(s.status()["state"],"COMPLETED")
        self.assertFalse(s.status()["execution_authorized"])
        with self.assertRaises(ValueError):s.complete(review,expected_round_fingerprint=fid,recheck_by=cutoff)


    def test_search_session_rejects_actual_stale_preview_after_receipt_attachment(self):
        from execution_workbench_round import ResearchRoundSession,complete
        from execution_workbench_queries import search as query_search
        req,_=inputs();s=ResearchRoundSession(req,[],[],**OPTIONS)
        prior=s.preview()
        receipt=query_search(prior["active_request"],prior["query_plan"],reader=Search([{"kind":"web","url":A}]))
        s.attach_search_result(receipt)
        current=s.preview();self.assertNotEqual(prior["preview_fingerprint"],current["preview_fingerprint"])
        reader=Reader({A:"Fixture A"})
        with self.assertRaises(ValueError):s.collect(source_reader=reader,expected_preview_fingerprint=prior["preview_fingerprint"])
        self.assertEqual(reader.reads,[])
        with self.assertRaises(ValueError):s.complete([],expected_round_fingerprint="0"*64,recheck_by="2027-01-01T00:00:00Z")
        r=s.collect(source_reader=reader,expected_preview_fingerprint=current["preview_fingerprint"])
        self.assertEqual(reader.reads,[A])
        review=notes(r);cutoff="2027-01-01T00:00:00Z"
        self.assertEqual(s.complete(review,expected_round_fingerprint=r["round_fingerprint"],recheck_by=cutoff),
                         complete(r,review,recheck_by=cutoff))

    def test_session_recovery_of_empty_round_never_claims_collection(self):
        from execution_workbench_round import ResearchRoundSession
        from execution_workbench_queries import search as query_search
        req,_=inputs();s=ResearchRoundSession(req,[],[],**dict(OPTIONS,max_queries=1))
        p=s.preview()
        s.attach_search_result(query_search(p["active_request"],p["query_plan"],reader=Search()))
        r=s.collect(source_reader=Reader({}))
        status=s.status();self.assertEqual(status["state"],"RETURNED_NO_COLLECTION")
        self.assertFalse(status["collection_receipt_available"])
        with self.assertRaises(ValueError):s.recover_collected(expected_round_fingerprint="0"*64)
        self.assertEqual(s.recover_collected(expected_round_fingerprint=r["round_fingerprint"]),r)
        with self.assertRaises(ValueError):s.complete([],expected_round_fingerprint=r["round_fingerprint"],recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(s.status(),status)


class ExactSnapshotImportTests(unittest.TestCase):
    def test_native_parity_mixed_reuse_and_fresh_failure_no_reader(self):
        from unittest.mock import patch
        from datetime import datetime,timezone
        from execution_workbench_round import preview,start,complete,import_round_snapshots
        from execution_workbench_sources import _page_digest
        from execution_workbench_cli import dispatch
        from execution_workbench import build
        req,ds=inputs();options=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=3,anchors=[])
        at=req["as_of"];deadline="2027-01-01T00:00:00Z"
        def snapshot(url,body):return dict(url=url,text=body,text_sha256=_page_digest(body) if body else None,error=None if body else "fixture retrieval failed")
        def collected(request,waves,directives,sn,captured,**kw):
            pv=preview(request,waves,directives,**options)
            with patch("execution_workbench_sources._collect_packet",side_effect=AssertionError("transport forbidden")),patch("execution_workbench_round._collect_packet",side_effect=AssertionError("transport forbidden")),patch("execution_workbench_cache._collect_packet",side_effect=AssertionError("transport forbidden")):
                return import_round_snapshots(request,waves,directives,sn,**options,
                    expected_preview_fingerprint=kw.get("pin",pv["preview_fingerprint"]),captured_at=captured)
        first=collected(req,[],ds[:1],[snapshot(A,"Fixture A")],at)
        with patch("execution_workbench_sources.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(at.replace("Z","+00:00"))
            native=start(req,[],ds[:1],**options,source_reader=Reader({A:"Fixture A"}),source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        self.assertEqual(first,native)
        done=complete(first,notes(first),recheck_by=deadline)
        current=dict(done["next_request"],as_of="2026-12-26T13:00:00Z")
        pv=preview(current,done["waves"],ds[1:],**options)
        self.assertEqual(pv["fresh_source_urls"],[B]);self.assertEqual(pv["reused_source_urls"],[A])
        mixed=collected(current,done["waves"],ds[1:],[snapshot(B,None)],current["as_of"])
        self.assertEqual(mixed["collection"]["retrieval_errors"],[dict(url=B,error="fixture retrieval failed")])
        self.assertEqual(mixed["collection"]["reused_pages"][0]["original_captured_at"],at)
        self.assertEqual(mixed["collection"]["reused_pages"][0]["original_recheck_by"],deadline)
        self.assertEqual(mixed["collection"]["metrics"]["reader_calls"],1)
        self.assertEqual(mixed["collection"]["metrics"]["retained_page_reuses"],1)
        self.assertFalse(mixed["execution_authorized"])
        result=complete(mixed,notes(mixed),recheck_by=deadline)
        self.assertEqual(result["waves"][:-1],done["waves"])
        self.assertTrue(result["waves"][-1]["collection"]["missing_reads"])
        self.assertFalse(result["source_context_authenticated"])
        for wrong in ([],[snapshot(A,"Fixture A")],[snapshot(B,"Fixture B"),snapshot(B,"Fixture B")],
            [dict(snapshot(B,"Fixture B"),text_sha256="0"*64)]):
            with self.assertRaises(ValueError):collected(current,done["waves"],ds[1:],wrong,current["as_of"])
        with self.assertRaises(ValueError):collected(current,done["waves"],ds[1:],[snapshot(B,None)],"2026-12-27T00:00:00Z")
        with self.assertRaises(ValueError):collected(current,done["waves"],ds[1:],[snapshot(B,None)],current["as_of"],pin="0"*64)
        env=dict(operation="import_exact_round_snapshots",request=current,waves=done["waves"],directives=ds[1:],options=options,
                 search_result=None,expected_preview_fingerprint=pv["preview_fingerprint"],captured_at=current["as_of"],snapshots=[snapshot(B,None)])
        self.assertEqual(dispatch(env),mixed)
        again=dict(result["next_request"],as_of="2026-12-27T13:00:00Z")
        with self.assertRaises(ValueError):collected(again,result["waves"],ds[1:2],[snapshot(B,"Fixture B")],current["as_of"])
        recovered=collected(again,result["waves"],ds[1:2],[snapshot(B,"Fixture B")],again["as_of"])
        self.assertEqual(recovered["collection"]["pages"][0]["text"],"Fixture B")

    def test_standalone_snapshot_rejects_future_search_receipt_even_with_exact_regenerated_preview(self):
        from unittest.mock import patch
        from datetime import datetime
        from execution_workbench_round import preview,import_round_snapshots
        from execution_workbench_queries import search
        from execution_workbench_sources import _page_digest
        from execution_intelligence import _fingerprint
        from execution_workbench_cli import dispatch
        req,_=inputs();options=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[])
        planned=preview(req,[],[],**options)
        self.assertEqual(planned["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
        with patch("execution_workbench_queries.datetime") as clock:
            clock.now.return_value=datetime.fromisoformat(req["as_of"].replace("Z","+00:00"))
            receipt=search(planned["active_request"],planned["query_plan"],reader=Search([dict(kind="web",url=A)]),
                capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT")
        snapshots=[dict(url=A,text="Fixture A",text_sha256=_page_digest("Fixture A"),error=None)]
        def manifest(sr):
            pv=preview(req,[],[],**options,search_result=sr)
            self.assertEqual(pv["fresh_source_urls"],[A])
            return dict(operation="import_exact_round_snapshots",request=req,waves=[],directives=[],options=options,
                search_result=sr,expected_preview_fingerprint=pv["preview_fingerprint"],captured_at=req["as_of"],snapshots=snapshots)
        with patch("execution_workbench_queries._search_checked_plan",side_effect=AssertionError("no search")),patch("execution_workbench_round._collect_packet",side_effect=AssertionError("no read")):
            result=dispatch(manifest(receipt))
            self.assertEqual(result["search_result"],receipt)
            self.assertFalse(result["execution_authorized"])
            future=copy.deepcopy(receipt);future["captured_at"]="2026-12-31T00:00:00Z"
            future["search_fingerprint"]=_fingerprint({k:v for k,v in future.items() if k!="search_fingerprint"})
            with self.assertRaisesRegex(ValueError,"cannot postdate"):dispatch(manifest(future))
