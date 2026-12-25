"""Synthetic transport only; no business source reads."""
import copy
import unittest
from execution_intelligence import _fingerprint
from test_execution_workbench_sources import inputs, Reader,A,B
from test_execution_workbench_retention import wave
from execution_workbench_sources import collect, ingest_context
from execution_workbench_retention import merge_context


def fixture():
    req,ds=inputs()
    first=wave(req,ds[:1])
    desired=[ds[2],ds[1]] # same URL for new task, different URL for second
    return req,first,desired


def later_wave(req,ds,c,cutoff="2027-01-01T00:00:00Z"):
    notes=[dict(review_id=x["review_id"],quote=next(p["text"] for p in c["pages"] if p["url"]==x["url"]),
                classification="SUPPORTS_CONTEXT",claim="Fixture context",decision_effect="Review")
           for x in c["review_items"]]
    return dict(request=req,directives=ds,collection=c,notes=notes,expected_fingerprint=c["collection_fingerprint"],recheck_by=cutoff)


class CacheTests(unittest.TestCase):
    def test_reuses_body_for_distinct_task_without_reusing_review(self):
        from execution_workbench_cache import plan_reuse, collect_reusing
        req,first,desired=fixture()
        plan=plan_reuse(req,desired,[first])
        self.assertEqual(plan["fresh_urls"],[B])
        reader=Reader({B:"Fixture fresh B"})
        c=collect_reusing(req,desired,[first],reader=reader)
        self.assertEqual(reader.reads,[B])
        self.assertEqual(c["metrics"]["retained_page_reuses"],1)
        old=first["collection"]["review_items"][0]["review_id"]
        self.assertNotIn(old,[x["review_id"] for x in c["review_items"]])
        self.assertEqual(c["reused_pages"][0]["original_captured_at"],first["collection"]["captured_at"])
        new=later_wave(req,desired,c)
        merged=merge_context(req,[first,new])
        self.assertEqual(len(merged["history"]),2)
        self.assertFalse(merged["execution_authorized"])

    def test_expired_scope_and_changed_versions_force_new_read(self):
        from execution_workbench_cache import plan_reuse
        req,first,desired=fixture()
        expired=dict(req,as_of="2027-02-01T00:00:00Z")
        self.assertCountEqual(plan_reuse(expired,desired,[first])["fresh_urls"],[A,B])
        changed=copy.deepcopy(req);changed["scope"]["offer"]="different"
        from execution_workbench import build
        tasks={t["lever"]:t["task_id"] for t in build(changed)["next_tasks"]}
        newds=[dict(desired[0],task_id=tasks["buyer"]),dict(desired[1],task_id=tasks["permissions"])]
        self.assertCountEqual(plan_reuse(changed,newds,[first])["fresh_urls"],[A,B])
        c=collect(req,first["directives"],reader=Reader({A:"New fixture version"}))
        revised=later_wave(req,first["directives"],c)
        self.assertCountEqual(plan_reuse(req,desired,[first,revised])["fresh_urls"],[A,B])

    def test_no_cutoff_extension_or_missing_original_lineage(self):
        from execution_workbench_cache import collect_reusing
        req,first,desired=fixture()
        c=collect_reusing(req,desired,[first],reader=Reader({B:"Fixture fresh B"}))
        new=later_wave(req,desired,c)
        with self.assertRaises(ValueError): merge_context(req,[new])
        extended=later_wave(req,desired,c,cutoff="2027-01-02T00:00:00Z")
        with self.assertRaises(ValueError): merge_context(req,[first,extended])
        with self.assertRaises(ValueError):
            ingest_context(req,desired,c,new["notes"],expected_fingerprint=c["collection_fingerprint"],recheck_by=new["recheck_by"])
        tampered=copy.deepcopy(c);tampered["reused_pages"][0]["original_captured_at"]="2026-12-24T00:00:00Z"
        tampered["collection_fingerprint"]=_fingerprint({k:v for k,v in tampered.items() if k!="collection_fingerprint"})
        with self.assertRaises(ValueError): merge_context(req,[first,later_wave(req,desired,tampered)])

    def test_cli_only_explicit_cache_misses_accepted(self):
        from execution_workbench_cli import dispatch
        req,first,ds=fixture()
        result=dispatch(dict(operation="collect_reuse_snapshot",request=req,directives=ds,waves=[first],snapshots={B:"Fixture B"}))
        self.assertEqual(result["metrics"]["reader_calls"],1)
        with self.assertRaises(ValueError):
            dispatch(dict(operation="collect_reuse_snapshot",request=req,directives=ds,waves=[first],snapshots={A:"Wrong",B:"Fixture B"}))

class CacheBenchmarkTests(unittest.TestCase):
    def test_competent_persistent_cache_comparison(self):
        from execution_workbench_cache_benchmark import evaluate
        result=evaluate(repeats=1)
        a=result["aggregate"]
        self.assertEqual(a["baseline"],a["workbench"])
        self.assertLess(a["workbench"]["reader_calls"],a["independent_wave_reader_calls"])
        self.assertEqual(a["workbench"]["association_errors"],0)
        self.assertEqual(a["workbench"]["correct_decision_routes"],a["expected_decision_routes"])
        self.assertFalse(result["real_world_improvement_proven"])
