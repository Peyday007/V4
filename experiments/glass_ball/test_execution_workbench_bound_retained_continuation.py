"""Direct exact manifest to retained body review; synthetic fixtures only."""
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from execution_workbench_continuation import prepare_continuation_round, prepare_multi_continuation_round
from execution_workbench_round import start, complete, start_retained_review_round
from execution_workbench_cli import dispatch
from test_execution_workbench_sources import inputs, Reader, A, B
from test_execution_workbench_round import OPTIONS, notes

C="https://fixture.example/new"
CUTOFF="2027-01-01T00:00:00Z"
OPTS=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
DIRECT=dict(OPTIONS,max_queries=0)

class FixtureClock(datetime):
    @classmethod
    def now(cls,tz=None):return cls(2026,12,26,18,15,tzinfo=timezone.utc)

class BoundRetainedContinuation(unittest.TestCase):
    def setUp(self):
        clock=patch("execution_workbench_sources.datetime",FixtureClock)
        clock.start();self.addCleanup(clock.stop)
        req,ds=inputs();self.ds=ds
        self.first=start(req,[],[dict(ds[2],urls=[A,C])],**DIRECT,source_reader=Reader({A:"Fixture retained"}))
        done=complete(self.first,[],recheck_by=CUTOFF);self.req,self.waves=done["next_request"],done["waves"]
        self.p=prepare_continuation_round(self.req,self.waves,self.first,**OPTS)
        self.sheet=self.p["continuation"]["retained_review_plan"]
        self.batch=self.sheet["batches"][0]["batch_fingerprint"]
    def test_exact_same_result_and_single_history_validation(self):
        from execution_workbench_continuation import start_continuation_retained_review_round
        from execution_workbench_continuation import _validate_history as validate
        baseline=start_retained_review_round(self.req,self.waves,self.sheet,self.batch)
        with patch("execution_workbench_continuation._validate_history",wraps=validate) as check, \
                patch("execution_workbench_round._validate_history",wraps=validate) as other:
            r=start_continuation_retained_review_round(self.req,self.waves,self.first,**OPTS,
                expected_fingerprint=self.p["manifest_fingerprint"],batch_fingerprint=self.batch)
            self.assertEqual(check.call_count,1)
            other.assert_not_called()
        for k in baseline:
            if k!="round_fingerprint":self.assertEqual(r[k],baseline[k],k)
        self.assertEqual(r["continuation_manifest_fingerprint"],self.p["manifest_fingerprint"])
        self.assertEqual(r["continuation_origin_round_fingerprint"],self.first["round_fingerprint"])
        self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)
        self.assertFalse(r["execution_authorized"])
        out=complete(r,notes(r));old=complete(baseline,notes(baseline))
        self.assertEqual(out["waves"],old["waves"])
        self.assertEqual(out["waves"][-1]["recheck_by"],CUTOFF)
        self.assertEqual(out["next_request"],old["next_request"])
        env=dict(operation="start_continuation_retained_review_round",request=self.req,waves=self.waves,
                 prior_round=self.first,options=OPTS,expected_fingerprint=self.p["manifest_fingerprint"],batch_fingerprint=self.batch)
        self.assertEqual(dispatch(env),r)

    def test_stale_fingerprint_batch_and_direct_route_fail_before_collection(self):
        from execution_workbench_continuation import start_continuation_retained_review_round
        from execution_workbench_continuation import start_multi_continuation_retained_review_round
        valid=dict(expected_fingerprint=self.p["manifest_fingerprint"],batch_fingerprint=self.batch)
        r=start_retained_review_round(self.req,self.waves,self.sheet,self.batch)
        done=complete(r,notes(r))
        second=start(self.req,self.waves,[self.ds[1]],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0))
        multi=prepare_multi_continuation_round(self.req,self.waves,[self.first,second],**OPTS)
        self.assertNotEqual(multi["next_action"],"START_EXACT_RETAINED_REVIEW_ROUND")
        with patch("execution_workbench_continuation._collect_retained_review_batch",side_effect=AssertionError("must refuse before collection")):
            for kwargs in (dict(valid,expected_fingerprint="0"*64),dict(valid,batch_fingerprint="0"*64)):
                with self.assertRaises(ValueError):
                    start_continuation_retained_review_round(self.req,self.waves,self.first,**OPTS,**kwargs)
            with self.assertRaises(ValueError):
                start_continuation_retained_review_round(done["next_request"],done["waves"],self.first,**OPTS,**valid)
            with self.assertRaises(ValueError):
                start_multi_continuation_retained_review_round(self.req,self.waves,[self.first,second],**OPTS,
                    expected_fingerprint=multi["manifest_fingerprint"],batch_fingerprint=self.batch)

    def test_multiple_retained_batches_require_explicit_exact_selection(self):
        from execution_workbench_continuation import start_continuation_retained_review_round
        req,ds=inputs()
        first=start(req,[],[dict(ds[2],urls=[A,C])],**dict(DIRECT,max_urls_per_association=2),
                    source_reader=Reader({A:"Fixture A",C:"Fixture C"}))
        done=complete(first,[],recheck_by=CUTOFF);cur,waves=done["next_request"],done["waves"]
        p=prepare_continuation_round(cur,waves,first,**OPTS)
        batches=p["continuation"]["retained_review_plan"]["batches"]
        self.assertEqual(len(batches),2)
        selected=batches[1];r=start_continuation_retained_review_round(cur,waves,first,**OPTS,
            expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=selected["batch_fingerprint"])
        self.assertEqual(r["directives"],selected["directives"])
        self.assertEqual(r["retained_review_selection"]["recheck_by"],CUTOFF)
        self.assertTrue(any(x.get("batch_fingerprint")==batches[0]["batch_fingerprint"] for x in r["unresolved"]))
        with self.assertRaises(TypeError):
            start_continuation_retained_review_round(cur,waves,first,**OPTS,expected_fingerprint=p["manifest_fingerprint"])

    def test_multi_origin_deferral_is_bound_and_remains_unreleased(self):
        from execution_workbench_continuation import start_multi_continuation_retained_review_round
        assoc={k:self.ds[1][k] for k in ("task_id","alternative")}
        second=start(self.req,self.waves,[self.ds[1]],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",
                     max_fresh_reads=0,defer_associations=[assoc]))
        origins=[self.first,second]
        p=prepare_multi_continuation_round(self.req,self.waves,origins,**OPTS)
        batch=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        env=dict(operation="start_multi_continuation_retained_review_round",request=self.req,waves=self.waves,
                 prior_rounds=origins,options=OPTS,expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch)
        got=dispatch(env)
        exact=start_multi_continuation_retained_review_round(self.req,self.waves,origins,**OPTS,
            expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch)
        self.assertEqual(got,exact)
        self.assertEqual(got["continuation_origin_round_fingerprints"],[r["round_fingerprint"] for r in origins])
        self.assertTrue(any(r["reason"]=="EXPLICIT_RESEARCH_DEFERRAL_RETAINED" for r in got["unresolved"]))
        done=complete(got,notes(got))
        after=prepare_multi_continuation_round(done["next_request"],done["waves"],origins,**OPTS)
        self.assertFalse(after["continuation"]["directives"])
        self.assertEqual(next(x for x in after["continuation"]["leads"] if x["url"]==B)["status"],"EXPLICIT_DEFERRAL_RETAINED")
        with self.assertRaises(ValueError):dispatch(dict(env,source_snapshots={A:"Do not read"}))
if __name__=="__main__":unittest.main()
