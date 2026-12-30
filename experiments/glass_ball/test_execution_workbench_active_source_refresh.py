"""Controlled earlier-than-cutoff primary-source refresh, no live transport."""
import unittest
from unittest.mock import patch
from execution_workbench_round import start,complete,preview
import execution_workbench_round as rounds
from execution_workbench_cli import dispatch
from execution_workbench_retention import merge_context
from test_execution_workbench_recheck_entrypoints import ready,C
from test_execution_workbench_sources import A,B,Reader,inputs
from test_execution_workbench_round import OPTIONS,notes

BUDGET=dict(max_urls_per_association=1,max_unique_urls=1)

class ActiveSourceRefresh(unittest.TestCase):
    def test_exact_early_refresh_keeps_prior_bytes_and_reviews_changed_source(self):
        req,waves,sel=ready();ds=[dict(sel[0],urls=[A])]
        ordinary=preview(req,waves,ds,**dict(OPTIONS,max_queries=0))
        self.assertEqual(ordinary["fresh_source_urls"],[])
        m=rounds.prepare_active_source_refresh(req,waves,ds,**BUDGET)
        self.assertEqual(m["round_preview"]["fresh_source_urls"],[A])
        self.assertEqual(m["round_preview"]["reused_source_urls"],[])
        self.assertEqual(m["round_preview"]["search_phrases"],[])
        reader=Reader({A:"New controlled original body"})
        with patch.object(rounds,"_cache_plan",wraps=rounds._cache_plan) as cache:
            r=rounds.start_active_source_refresh(req,waves,ds,expected_fingerprint=m["manifest_fingerprint"],
                source_reader=reader,**BUDGET)
        self.assertEqual(cache.call_count,1)
        self.assertEqual(reader.reads,[A])
        self.assertEqual(r["prior_waves"],waves)
        self.assertEqual(r["directives"],ds)
        self.assertEqual(r["collection"]["pages"][0]["text"],"New controlled original body")
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["collection"]["source_freshness_authenticated"])
        self.assertNotEqual(r["collection"]["pages"][0]["text_sha256"],waves[0]["collection"]["pages"][0]["text_sha256"])
        finished=complete(r,notes(r),recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(finished["waves"][:-1],waves)
        self.assertEqual(len(finished["waves"]),len(waves)+1)
        self.assertFalse(finished["execution_authorized"])
        self.assertEqual(merge_context(finished["next_request"],finished["waves"])["history"],finished["history"])

    def test_shared_explicit_active_url_has_one_read_and_two_separate_reviews(self):
        req,ds=inputs();selected=[ds[0],ds[2]]
        prior=start(req,[],selected,**OPTIONS,source_reader=Reader({A:"Original shared fixture"}))
        done=complete(prior,notes(prior),recheck_by="2027-01-01T00:00:00Z")
        m=rounds.prepare_active_source_refresh(done["next_request"],done["waves"],selected,**BUDGET)
        reader=Reader({A:"Fresh shared fixture"})
        r=rounds.start_active_source_refresh(done["next_request"],done["waves"],selected,
            expected_fingerprint=m["manifest_fingerprint"],source_reader=reader,**BUDGET)
        self.assertEqual(reader.reads,[A])
        self.assertEqual(len(r["collection"]["review_items"]),2)
        self.assertEqual(len({x["review_id"] for x in r["collection"]["review_items"]}),2)
        self.assertEqual(r["collection"]["metrics"]["avoided_duplicate_reads"],1)

    def test_unknown_link_stale_history_budget_and_expiry_fail_before_reader(self):
        req,waves,sel=ready();ds=[dict(sel[0],urls=[A])]
        m=rounds.prepare_active_source_refresh(req,waves,ds,**BUDGET)
        reader=Reader({})
        for bad_req,bad_history,bad,budget in (
            (req,waves,[dict(sel[0],urls=[C])],BUDGET),
            (req,waves,[dict(sel[0],urls=[A,B])],BUDGET),
            (req,waves,ds,dict(BUDGET,max_unique_urls=0)),
            (dict(req,as_of="2027-01-02T00:00:00Z"),waves,ds,BUDGET),
            (req,waves+waves,ds,BUDGET),
            (req,[],ds,BUDGET),
        ):
            with self.assertRaises(ValueError):
                rounds.start_active_source_refresh(bad_req,bad_history,bad,
                    expected_fingerprint=m["manifest_fingerprint"],source_reader=reader,**budget)
        self.assertEqual(reader.reads,[])

    def test_cli_exact_bound_snapshot_and_failed_refresh_remain_unresolved(self):
        req,waves,sel=ready();ds=[dict(sel[0],urls=[A])]
        env=dict(request=req,waves=waves,directives=ds,options=BUDGET)
        m=dispatch(dict(env,operation="prepare_active_source_refresh"))
        self.assertEqual(m,rounds.prepare_active_source_refresh(req,waves,ds,**BUDGET))
        start_env=dict(env,operation="active_source_refresh_snapshot",expected_fingerprint=m["manifest_fingerprint"])
        for snapshots in ({},{A:"body",B:"extra"}):
            with self.assertRaises(ValueError):dispatch(dict(start_env,source_snapshots=snapshots))
        failed=dispatch(dict(start_env,source_snapshots={A:None}))
        self.assertEqual(failed["collection"]["missing_reads"][0]["url"],A)
        out=complete(failed,[],recheck_by="2027-01-01T00:00:00Z")
        self.assertEqual(out["waves"][:-1],waves)
        self.assertTrue(any(x["url"]==A for row in out["unresolved"] for x in row["pending"]))
        self.assertFalse(out["execution_authorized"])

    def test_existing_native_complete_capture_gate_survives_refresh_with_history(self):
        from unittest.mock import patch
        from market_sources import Sources,web
        from execution_workbench import build
        req,ds=inputs();req=dict(req,origin="OWNER_SUPPLIED")
        # Controlled test of the native reader interface; no network.
        task=next(t for t in build(req)["tasks"] if t["lever"]=="permissions")
        selected=[dict(task_id=task["task_id"],alternative="Owned",urls=[A])]
        first=start(req,[],selected,**OPTIONS,source_reader=Reader({A:"Controlled original"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        from datetime import datetime,timezone,timedelta
        current,waves=dict(done["next_request"],as_of=(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat().replace("+00:00","Z")),done["waves"]
        m=rounds.prepare_active_source_refresh(current,waves,selected,**BUDGET)
        calls=[]
        def fetch(url,**kwargs):
            calls.append(kwargs)
            if kwargs.get("require_complete"):raise ValueError("Controlled incomplete response")
            return ("<p>"+"Controlled partial response. "*30+"</p>").encode()
        with patch.object(web,"fetch",fetch),patch("execution_workbench_sources.parse_page",lambda body:body):
            reader=Sources(index=object(),fetch=fetch)
            reader.allowed=lambda _:True
            actual=rounds.start_active_source_refresh(current,waves,selected,
                expected_fingerprint=m["manifest_fingerprint"],source_reader=reader,**BUDGET)
        self.assertEqual(len(calls),1)
        self.assertTrue(calls[0]["require_complete"])
        self.assertEqual(actual["collection"]["pages"],[])
        self.assertEqual(actual["collection"]["missing_reads"][0]["url"],A)

    def test_native_prepared_body_not_counted_as_caller_requested_early_refresh(self):
        from market_sources import Sources
        from execution_workbench import build
        req,_=inputs();req=dict(req,origin="OWNER_SUPPLIED")
        task=next(t for t in build(req)["tasks"] if t["lever"]=="permissions")
        selected=[dict(task_id=task["task_id"],alternative="Owned",urls=[A])]
        first=start(req,[],selected,**OPTIONS,source_reader=Reader({A:"Controlled original"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        from datetime import datetime,timezone,timedelta
        current,waves=dict(done["next_request"],as_of=(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat().replace("+00:00","Z")),done["waves"]
        m=rounds.prepare_active_source_refresh(current,waves,selected,**BUDGET)
        def unused(*args,**kwargs):raise AssertionError("no actual transport")
        reader=Sources(index=object(),fetch=unused)
        reader.prepared_pages["web",A]="Controlled old prepared body"
        with self.assertRaisesRegex(ValueError,"prepared"):
            rounds.start_active_source_refresh(current,waves,selected,
                expected_fingerprint=m["manifest_fingerprint"],source_reader=reader,**BUDGET)

    def test_mixed_retained_and_native_fresh_miss_keeps_complete_response_gate(self):
        from unittest.mock import patch
        from datetime import datetime,timezone,timedelta
        from market_sources import Sources,web
        from execution_workbench import build
        req,_=inputs();req=dict(req,origin="OWNER_SUPPLIED")
        tasks={t["lever"]:t for t in build(req)["tasks"]}
        selected=[dict(task_id=tasks["permissions"]["task_id"],alternative="Owned",urls=[A])]
        first=start(req,[],selected,**OPTIONS,source_reader=Reader({A:"Controlled retained bytes"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        current=dict(done["next_request"],as_of=(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat().replace("+00:00","Z"))
        calls=[]
        def fetch(url,**kwargs):
            calls.append((url,kwargs))
            if kwargs.get("require_complete"):raise ValueError("Controlled incomplete body")
            return ("<p>"+"Controlled partial body. "*30+"</p>").encode()
        direct=[dict(task_id=tasks["buyer"]["task_id"],alternative=None,urls=[A,C])]
        with patch.object(web,"fetch",fetch),patch("execution_workbench_sources.parse_page",lambda body:body):
            reader=Sources(index=object(),fetch=fetch);reader.allowed=lambda _:True
            actual=start(current,done["waves"],direct,**dict(OPTIONS,max_queries=0,max_urls_per_association=2,max_unique_urls=2),source_reader=reader)
        self.assertEqual([u for u,_ in calls],[C])
        self.assertTrue(calls[0][1]["require_complete"])
        self.assertEqual([p["url"] for p in actual["collection"]["pages"]],[A])
        self.assertEqual(actual["collection"]["missing_reads"][0]["url"],C)
        self.assertEqual(actual["collection"]["metrics"]["reader_calls"],1)
        self.assertEqual(actual["collection"]["metrics"]["retained_page_reuses"],1)
