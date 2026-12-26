"""Exact continuation-to-round wiring, no implicit search, repeated review or authority."""
import copy
import unittest
from execution_workbench_continuation import plan_continuation
from execution_workbench_round import start,complete,start_retained_review_round
from execution_workbench_cli import dispatch
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_round import OPTIONS,notes
from test_execution_workbench_continuation import SearchRows,C,D

class BoundContinuation(unittest.TestCase):
    opts=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
    def setUp(self):
        self.req,_=inputs()
        reader=SearchRows([[A],[B,C],[D]])
        self.first=start(self.req,[],[],**dict(OPTIONS,max_unique_urls=1),
                         search_reader=reader,source_reader=Reader({A:None}))
        self.done=complete(self.first,[],recheck_by="2027-01-01T00:00:00Z")
        self.req=self.done["next_request"];self.waves=self.done["waves"]
    def preview(self,req=None,waves=None,prior=None,opts=None):
        from execution_workbench_continuation import prepare_continuation_round
        return prepare_continuation_round(req or self.req,self.waves if waves is None else waves,
                                         prior or self.first,**(opts or self.opts))
    def run_round(self,manifest,reader,req=None,waves=None,prior=None,opts=None):
        from execution_workbench_continuation import start_continuation_round
        return start_continuation_round(req or self.req,self.waves if waves is None else waves,
            prior or self.first,expected_fingerprint=manifest["manifest_fingerprint"],
            source_reader=reader,**(opts or self.opts))
    def test_direct_exact_round_no_search_and_repeat_continuation(self):
        p=self.preview()
        old=plan_continuation(self.req,self.waves,self.first,**self.opts)
        self.assertEqual(p["continuation"],old)
        self.assertEqual(p["next_action"],"IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS")
        self.assertEqual(set(p["round_preview"]["fresh_source_urls"]),{B,D})
        source={B:"Fixture B",D:"Fixture D"}
        r=self.run_round(p,Reader(source))
        baseline=start(self.req,self.waves,old["directives"],**old["next_round_options"],source_reader=Reader(source))
        # Readers set UTC capture time; compare full round when same tick, otherwise exact semantic fields.
        for k in ("directives","prior_waves","workbench","unresolved","search_result","lead_routing"):
            self.assertEqual(r[k],baseline[k],k)
        self.assertEqual(r["collection"]["pages"],baseline["collection"]["pages"])
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r["continuation_manifest_fingerprint"],p["manifest_fingerprint"])
        self.assertEqual(r["continuation_origin_round_fingerprint"],self.first["round_fingerprint"])
        done=complete(r,[],recheck_by="2027-01-01T00:00:00Z")
        next_p=self.preview(done["next_request"],done["waves"])
        self.assertEqual(next_p["round_preview"]["fresh_source_urls"],[])
        self.assertEqual(next_p["next_action"],"START_EXACT_RETAINED_REVIEW_ROUND")
        sheet=next_p["continuation"]["retained_review_plan"]
        retained=start_retained_review_round(done["next_request"],done["waves"],sheet,sheet["batches"][0]["batch_fingerprint"])
        partial=complete(retained,[dict(n,classification="PARTIAL") for n in notes(retained)])
        after=self.preview(partial["next_request"],partial["waves"])
        self.assertEqual(after["round_preview"]["fresh_source_urls"],[C])
        self.assertNotEqual(p["manifest_fingerprint"],next_p["manifest_fingerprint"])
        class NoRead:
            def read(self,*args):raise AssertionError("stale manifest must fail before reader")
        with self.assertRaises(ValueError):self.run_round(p,NoRead(),done["next_request"],done["waves"])
        with self.assertRaises(ValueError):self.run_round(p,NoRead(),opts=dict(self.opts,retry_failed=True))
        changed=copy.deepcopy(self.req);changed["scope"]["business"]="Different synthetic scope"
        with self.assertRaises(ValueError):self.run_round(p,NoRead(),req=changed)
    def test_snapshot_cli_with_exact_fresh_keys(self):
        p=self.preview()
        env=dict(operation="prepare_continuation_round",request=self.req,waves=self.waves,
                 prior_round=self.first,options=self.opts)
        self.assertEqual(dispatch(env),p)
        env.update(operation="continuation_round_snapshot",expected_fingerprint=p["manifest_fingerprint"],
                   source_snapshots={B:"Fixture B",D:"Fixture D"})
        r=dispatch(env)
        self.assertEqual({p["url"] for p in r["collection"]["pages"]},{B,D})
        for bad in ({B:"Fixture B"},{B:"Fixture B",D:"Fixture D",C:"extra"}):
            with self.assertRaises(ValueError):dispatch(dict(env,source_snapshots=bad))
    def test_retained_only_routes_explicit_batch_without_fresh_reader(self):
        req,ds=inputs()
        r=start(req,[],[ds[0]],**OPTIONS,source_reader=Reader({A:"Fixture pending"}))
        done=complete(r,[],recheck_by="2027-01-01T00:00:00Z")
        p=self.preview(done["next_request"],done["waves"],r)
        self.assertEqual(p["continuation"]["directives"],[])
        self.assertEqual(p["round_preview"]["fresh_source_urls"],[])
        self.assertEqual(p["next_action"],"START_EXACT_RETAINED_REVIEW_ROUND")
        worksheet=p["continuation"]["retained_review_plan"]
        exact=start_retained_review_round(done["next_request"],done["waves"],worksheet,
                                         worksheet["batches"][0]["batch_fingerprint"])
        self.assertEqual(exact["collection"]["metrics"]["reader_calls"],0)
        self.assertFalse(exact["execution_authorized"])
        with self.assertRaises(ValueError):self.run_round(p,None,done["next_request"],done["waves"],r)
if __name__=="__main__":unittest.main()
