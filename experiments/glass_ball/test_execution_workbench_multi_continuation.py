"""Multiple exact original rounds share one bounded already-returned lead queue."""
import copy
import unittest
from execution_workbench_continuation import plan_continuation
from execution_workbench_round import start,complete
from execution_workbench_cli import dispatch
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_round import OPTIONS,notes

C="https://fixture.example/c"
D="https://fixture.example/d"
ZERO=dict(OPTIONS,max_queries=0,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0)

class MultiContinuation(unittest.TestCase):
    def setUp(self):
        req,self.ds=inputs()
        self.first=start(req,[],self.ds[:2],**dict(OPTIONS,max_unique_urls=1),source_reader=Reader({A:"Fixture A"}))
        done=complete(self.first,notes(self.first),recheck_by="2027-01-01T00:00:00Z")
        self.req,self.waves=done["next_request"],done["waves"]
        self.second=start(self.req,self.waves,[dict(self.ds[2],urls=[C]),self.ds[1]],**ZERO)
    def plan(self,origins=None,**opts):
        from execution_workbench_continuation import plan_multi_continuation
        return plan_multi_continuation(self.req,self.waves,origins or [self.first,self.second],
            **dict(dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2),**opts))
    def test_union_duplicate_origin_attributions_one_shared_read_budget(self):
        one=plan_continuation(self.req,self.waves,self.first,max_urls_per_association=1,max_unique_urls=1)
        two=plan_continuation(self.req,self.waves,self.second,max_urls_per_association=1,max_unique_urls=2)
        self.assertEqual({u for d in one["directives"] for u in d["urls"]},{B})
        self.assertIn(C,{u for d in two["directives"] for u in d["urls"]})
        p=self.plan()
        self.assertEqual({u for d in p["directives"] for u in d["urls"]},{B,C})
        row=next(r for r in p["leads"] if r["url"]==B)
        self.assertEqual({s["origin_round_fingerprint"] for s in row["sources"]},
                         {self.first["round_fingerprint"],self.second["round_fingerprint"]})
        self.assertEqual(sum(r["url"]==B for r in p["leads"]),1)
        bounded=self.plan(max_unique_urls=1,max_fresh_reads=1)
        self.assertEqual(len({u for d in bounded["directives"] for u in d["urls"]}),1)
        self.assertEqual(sum(r["status"]=="CONTINUATION_BUDGET_DEFERRED" for r in bounded["leads"]),1)
        self.assertEqual(bounded["search_calls"],0)
        self.assertFalse(bounded["execution_authorized"])
        env=dict(operation="plan_multi_round_continuation",request=self.req,waves=self.waves,
                 prior_rounds=[self.first,self.second],options=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2))
        self.assertEqual(dispatch(env),p)
    def test_origin_specific_deferral_needs_each_explicit_resume(self):
        d=self.ds[1];assoc={k:d[k] for k in ("task_id","alternative")}
        r1=start(self.req,self.waves,[d],**dict(ZERO,defer_associations=[assoc]))
        r2=start(self.req,self.waves,[dict(d,urls=[D])],**dict(ZERO,defer_associations=[assoc]))
        def resume(r):return dict(assoc,origin_round_fingerprint=r["round_fingerprint"])
        self.assertFalse(self.plan([r1,r2])["directives"])
        partial=self.plan([r1,r2],resume_origins=[resume(r1)])
        self.assertFalse(partial["directives"])
        self.assertEqual([x["resumed"] for x in partial["origin_deferrals"]],[True,False])
        full=self.plan([r1,r2],resume_origins=[resume(r1),resume(r2)],max_urls_per_association=2)
        self.assertEqual(full["directives"],[dict(d,urls=[B,D])])
        with self.assertRaises(ValueError):self.plan([r1,r2],resume_origins=[resume(r1),resume(r1)])
        with self.assertRaises(ValueError):self.plan([r1,r2],resume_origins=[resume(self.first)])
    def test_bound_multi_start_closes_both_leads_and_preserves_receipts(self):
        from execution_workbench_continuation import prepare_multi_continuation_round,start_multi_continuation_round
        origins=[self.first,self.second];opts=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
        p=prepare_multi_continuation_round(self.req,self.waves,origins,**opts)
        self.assertEqual(set(p["round_preview"]["fresh_source_urls"]),{B,C})
        reader=Reader({B:"Fixture B",C:"Fixture C"})
        r=start_multi_continuation_round(self.req,self.waves,origins,**opts,
                                        expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
        self.assertCountEqual(reader.reads,[B,C])
        self.assertEqual(r["continuation_origin_round_fingerprints"],[o["round_fingerprint"] for o in origins])
        done=complete(r,notes(r),recheck_by="2027-01-01T00:00:00Z")
        again=prepare_multi_continuation_round(done["next_request"],done["waves"],origins,**opts)
        self.assertFalse(again["continuation"]["directives"])
        reader=Reader({})
        with self.assertRaises(ValueError):
            start_multi_continuation_round(done["next_request"],done["waves"],origins,**opts,
                                           expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(reader.reads,[])
        env=dict(operation="prepare_multi_continuation_round",request=self.req,waves=self.waves,
                 prior_rounds=origins,options=opts)
        self.assertEqual(dispatch(env),p)
        env.update(operation="multi_continuation_round_snapshot",expected_fingerprint=p["manifest_fingerprint"],
                   source_snapshots={B:"Fixture B",C:"Fixture C"})
        got=dispatch(env)
        self.assertEqual(got["continuation_origin_round_fingerprints"],r["continuation_origin_round_fingerprints"])
        self.assertEqual(got["collection"]["pages"],r["collection"]["pages"])
        self.assertFalse(got["execution_authorized"])
    def test_duplicate_changed_scope_and_unclosed_origin_refused(self):
        with self.assertRaises(ValueError):self.plan([self.first,self.first])
        bad=copy.deepcopy(self.second);bad["active_request"]["scope"]["business"]="wrong"
        with self.assertRaises(ValueError):self.plan([self.first,bad])
        unopened=start(self.req,self.waves,[dict(self.ds[2],urls=[C])],**OPTIONS,source_reader=Reader({C:"Fixture"}))
        with self.assertRaises(ValueError):self.plan([self.first,unopened])
if __name__=="__main__":unittest.main()
