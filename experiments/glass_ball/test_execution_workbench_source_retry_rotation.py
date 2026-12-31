"""Controlled exact retained source retry coverage; no actual source research."""
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_round import start,complete
from execution_workbench_continuation import (
    prepare_continuation_round,start_continuation_round,
    prepare_multi_continuation_round,start_multi_continuation_round,
    _LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY)
from test_execution_workbench import request
from test_execution_workbench_sources import Reader,A,B
from test_execution_workbench_round import OPTIONS,notes

CASES=(("Synthetic rental","permissions"),("Synthetic service","buyer"),("Synthetic license","competitors"))
CUTOFF="2027-01-01T00:00:00Z"

def fixture(family,lever,layout):
    req=request(family,"Fixture buyer","Fixture offer")
    req["focus"][lever]=dict(question="Fixture exact conditions?",alternatives=["A1","B1"],
        decision="Resolve fixture question")
    task=next(t for t in build(req)["next_tasks"] if t["lever"]==lever)
    k=dict(task_id=task["task_id"],alternative="A1")
    directives=[dict(k,urls=[A]),dict(k,alternative="B1",urls=[B])] if layout=="alternatives" else [dict(k,urls=[A,B])]
    r=start(req,[],directives,**dict(OPTIONS,max_queries=0,max_unique_urls=1,max_urls_per_association=1),
        source_reader=Reader({A:None,B:None}))
    d=complete(r,[],recheck_by=CUTOFF)
    return d["next_request"],d["waves"],r

class SourceRetryRotationTests(unittest.TestCase):
    def test_bounded_retry_reaches_other_source_and_preserves_original(self):
        for family,lever in CASES:
            for layout in ("alternatives","same_association"):
                for policy in (_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
                    with self.subTest(family=family,layout=layout,policy=policy):
                        req,waves,r=fixture(family,lever,layout)
                        frozen=deepcopy(r);opts=dict(max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1,
                            retry_failed=True,allocation_policy=policy)
                        selected=[]
                        for i in range(3):
                            p=prepare_continuation_round(req,waves,r,**opts)
                            self.assertEqual(len(p["round_preview"]["fresh_source_urls"]),1)
                            self.assertEqual(len(p["continuation"]["leads"]),2)
                            self.assertEqual(p["continuation"]["search_calls"],0)
                            self.assertFalse(p["execution_authorized"])
                            if i==0:
                                self.assertEqual(p["round_preview"]["fresh_source_urls"],[B])
                                mark=p["continuation"]["source_retry_rotation"]
                                self.assertEqual(mark["baseline_selected_failure_receipt_count"],1)
                                self.assertEqual(mark["selected_failure_receipt_count"],0)
                            rd=Reader({A:None,B:None})
                            rr=start_continuation_round(req,waves,r,**opts,expected_fingerprint=p["manifest_fingerprint"],source_reader=rd)
                            self.assertEqual(rd.reads,p["round_preview"]["fresh_source_urls"])
                            self.assertFalse(rr["execution_authorized"])
                            selected.extend(rd.reads)
                            d=complete(rr,[],recheck_by=CUTOFF)
                            req,waves=d["next_request"],d["waves"]
                        self.assertEqual(set(selected[:2]),{A,B})
                        self.assertEqual(r,frozen)
                        default=prepare_continuation_round(req,waves,r,**dict(opts,retry_failed=False))
                        self.assertNotIn("source_retry_rotation",default["continuation"])
                        self.assertFalse(default["round_preview"]["fresh_source_urls"])

    def test_exact_multi_origin_replay_and_clean_response_does_not_erase_failed_peer(self):
        req,waves,r=fixture(*CASES[0],"alternatives")
        opts=dict(max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1,retry_failed=True)
        for policy in (_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
            o=dict(opts,allocation_policy=policy)
            p=prepare_multi_continuation_round(req,waves,[r],**o)
            self.assertEqual(p["round_preview"]["fresh_source_urls"],[B])
            rd=Reader({B:"Synthetic B source"})
            got=start_multi_continuation_round(req,waves,[r],**o,expected_fingerprint=p["manifest_fingerprint"],source_reader=rd)
            self.assertEqual(rd.reads,[B])
            self.assertFalse(got["execution_authorized"])
            done=complete(got,[dict(n,classification="PARTIAL") for n in notes(got)],recheck_by=CUTOFF)
            after=prepare_multi_continuation_round(done["next_request"],done["waves"],[r],**o)
            self.assertEqual(after["round_preview"]["fresh_source_urls"],[A])
            self.assertTrue(any(x["url"]==A and x.get("pending_observations") for x in after["continuation"]["leads"]))

    def test_duplicate_failure_receipt_count_and_implicit_fresh_budget(self):
        req,waves,r=fixture(*CASES[1],"same_association")
        for policy in (_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
            opts=dict(max_urls_per_association=1,max_unique_urls=1,retry_failed=True,allocation_policy=policy)
            p=prepare_continuation_round(req,waves+[deepcopy(waves[0])],r,**opts)
            self.assertEqual(p["round_preview"]["fresh_source_urls"],[B])
            mark=p["continuation"]["source_retry_rotation"]
            self.assertEqual(mark["baseline_selected_failure_receipt_count"],1)
            self.assertEqual(len(mark["earlier_failed_sources"][0]["collection_fingerprints"]),1)

    def test_shared_physical_read_coverage_retained(self):
        req=request("Synthetic shared","Fixture buyer","Fixture offer")
        req["supplemental"]=[dict(key=k,lever="permissions",priority="MATERIAL",depends_on=[],question="Fixture "+k,
            alternatives=[],decision="Retain unresolved",evidence_needed="Fixture") for k in ("a","b","c")]
        tasks={t.get("key"):t for t in build(req)["next_tasks"]}
        ds=[dict(task_id=tasks[k]["task_id"],alternative=None,urls=[u]) for k,u in (("a",A),("b",A),("c",B))]
        r=start(req,[],ds,**dict(OPTIONS,max_queries=0,max_unique_urls=1),source_reader=Reader({A:None}))
        d=complete(r,[],recheck_by=CUTOFF)
        for policy in (_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
            p=prepare_continuation_round(d["next_request"],d["waves"],r,max_urls_per_association=1,max_unique_urls=1,
                 max_fresh_reads=1,retry_failed=True,allocation_policy=policy)
            self.assertEqual(p["round_preview"]["fresh_source_urls"],[A])
            self.assertEqual(len(p["continuation"]["directives"]),2)
            self.assertNotIn("source_retry_rotation",p["continuation"])

    def test_higher_priority_and_larger_budget_unchanged(self):
        req=request("Synthetic route","Fixture buyer","Fixture offer")
        req["supplemental"]=[dict(key=k,lever="permissions",priority=priority,depends_on=[],question="Fixture "+k,
            alternatives=[],decision="Retain unresolved",evidence_needed="Fixture") for k,priority in (("higher","BLOCKING"),("lower","MATERIAL"))]
        tasks={t.get("key"):t for t in build(req)["next_tasks"]}
        dirs=[dict(task_id=tasks[k]["task_id"],alternative=None,urls=[u]) for k,u in (("higher",A),("lower",B))]
        r=start(req,[],dirs,**dict(OPTIONS,max_queries=0,max_unique_urls=1),source_reader=Reader({A:None}))
        d=complete(r,[],recheck_by=CUTOFF)
        for policy in (_LEGACY_POLICY,_RESIDUAL_POLICY,_RESIDUAL_EXCHANGE_POLICY):
            p=prepare_continuation_round(d["next_request"],d["waves"],r,max_urls_per_association=1,max_unique_urls=1,
                max_fresh_reads=1,retry_failed=True,allocation_policy=policy)
            self.assertEqual(p["round_preview"]["fresh_source_urls"],[A])
            self.assertNotIn("source_retry_rotation",p["continuation"])
            bigger=prepare_continuation_round(d["next_request"],d["waves"],r,max_urls_per_association=1,max_unique_urls=2,
                max_fresh_reads=2,retry_failed=True,allocation_policy=policy)
            self.assertCountEqual(bigger["round_preview"]["fresh_source_urls"],[A,B])
            self.assertNotIn("source_retry_rotation",bigger["continuation"])

if __name__=="__main__":unittest.main()
