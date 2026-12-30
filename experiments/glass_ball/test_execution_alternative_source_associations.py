"""Held-out synthetic association routing checks; not commercial evidence."""
import copy
import unittest
from unittest.mock import patch

import execution_evidence as evidence
from test_execution_evidence import question
from test_execution_intake import sha
from test_execution_workbench_ledger_handoff import fixture,AS_OF
from test_execution_workbench_scope_adjudication import CASES
from test_execution_workbench_sources import Reader
from execution_workbench_sources import collect

V2="goal5_alternative_source_review_decisions_v2"

def shared_fixture(case):
    b,old,review,scope=fixture(case)
    alts=copy.deepcopy(old["alternatives"])
    alts[1]["source_urls"].append(alts[0]["source_urls"][0])
    # A third explicit alternative has no retained source.
    alts.append(dict(alts[0],id="third",source_urls=[]))
    qs=copy.deepcopy(old["questions"])
    qs.append(question("third_root","third",case[3]))
    req=evidence.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=qs)
    rows=copy.deepcopy(review["decisions"])
    # Same exact occurrence, distinct scoped judgment: no inferred support.
    other=copy.deepcopy(rows[0])
    other.update(alternative_id="new", recheck_at="2026-12-26T12:00:00Z",
                 links=[dict(other["links"][0],question_id="new_root",relation="CONTRADICTS")])
    rows.insert(1,other)
    review=dict(review,protocol=V2,request_fingerprint=req["request_fingerprint"],decisions=rows)
    return b,req,review,scope

def route(b,req,review):
    return evidence.route_review(b,req,review,expected_ledger_sha256=sha(b),as_of=AS_OF)

class AlternativeAssociations(unittest.TestCase):
    def test_distinct_scoped_judgments_match_separate_v1_baseline(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                b,req,review,scope=shared_fixture(case)
                with patch.object(evidence.json,"loads",wraps=evidence.json.loads) as calls:
                    out=route(b,req,review)
                self.assertEqual(sum(c.args[0] is b for c in calls.call_args_list),1)
                self.assertEqual(out["protocol"],"goal5_alternative_source_routing_v2")
                self.assertEqual(len(out["source_routing"]),3)
                self.assertEqual([r["reference_key"] for r in out["source_routing"]],
                                 [s["reference_key"] for s in req["sources"]])
                self.assertEqual([a["alternative_id"] for a in out["source_routing"][0]["association_reviews"]],["old","new"])
                self.assertEqual([a["scope_status"] for a in out["source_routing"][1]["association_reviews"]],
                                 ["ALTERNATIVE_CONTEXT","UNREVIEWED"])
                self.assertFalse(out["source_admission_authenticated"])
                self.assertFalse(out["execution_authorized"])
                baseline={}
                prepared=[]
                for alt in req["alternatives"]:
                    aid=alt["id"]
                    one=evidence.prepare_review(b,"venue",expected_ledger_sha256=sha(b),
                        alternatives=[alt],questions=[q for q in req["questions"] if q["alternative_id"]==aid])
                    old=dict(request_fingerprint=one["request_fingerprint"],reviewed_at=review["reviewed_at"],
                             decisions=[r for r in review["decisions"] if r["alternative_id"]==aid])
                    prepared.append((one,old))
                with patch.object(evidence.json,"loads",wraps=evidence.json.loads) as calls:
                    for one,old in prepared:
                        baseline.update({q["id"]:q for q in route(b,one,old)["questions"]})
                self.assertEqual(sum(c.args[0] is b for c in calls.call_args_list),3)
                self.assertEqual({q["id"]:q for q in out["questions"]},baseline)
                self.assertTrue(all(not q["proven"] for q in out["questions"]))
                v1={k:v for k,v in review.items() if k!="protocol"}
                with self.assertRaises(ValueError):route(b,req,v1)

    def test_pair_boundary_wrong_question_duplicate_and_unmatched(self):
        b,req,review,_=shared_fixture(CASES[0])
        original=review["decisions"][0]
        for replacement in (
            dict(original,alternative_id="third"),
            dict(original,alternative_id=None),
            dict(original,alternative_id="new"),
            dict(original,alternative_id=[]),
            dict(original,scope_status="OUT_OF_SCOPE"),
        ):
            with self.subTest(row=replacement),self.assertRaises(ValueError):
                route(b,req,dict(review,decisions=[replacement]))
        with self.assertRaises(ValueError):route(b,req,dict(review,decisions=[original,original]))
        a=dict(original,scope_status="OUT_OF_SCOPE",links=[])
        n=dict(a,alternative_id="new",scope_status="UNKNOWN_SCOPE")
        with self.assertRaises(ValueError):route(b,req,dict(review,decisions=[dict(a,alternative_id=None)]))
        output=route(b,req,dict(review,decisions=[a,n]))
        self.assertEqual([v["scope_status"] for v in output["source_routing"][0]["association_reviews"]],
                         ["OUT_OF_SCOPE","UNKNOWN_SCOPE"])
        self.assertTrue(all(q["status"]=="NO_MATCHED_CONTEXT" for q in output["questions"]))
        # Neither alternative scope is a claim rejection.
        self.assertFalse(output["candidate_rejected"])

    def test_unmatched_source_preserved_and_only_null_disposition_allowed(self):
        b,req,review,_=shared_fixture(CASES[0])
        alts=copy.deepcopy(req["alternatives"])
        alts[1]["source_urls"].remove("https://new.example/terms")
        req=evidence.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=req["questions"])
        review=dict(review,request_fingerprint=req["request_fingerprint"],decisions=[])
        out=route(b,req,review)
        unmatched=out["source_routing"][-1]["association_reviews"]
        self.assertEqual([(r["alternative_id"],r["scope_status"]) for r in unmatched],[(None,"UNREVIEWED")])
        row=dict(reference_key=req["sources"][-1]["reference_key"],scope_status="OUT_OF_SCOPE",
                 alternative_id=None,reason="Synthetic unmatched",recheck_at=None,links=[])
        out=route(b,req,dict(review,decisions=[row]))
        self.assertEqual(out["source_routing"][-1]["association_reviews"][0]["scope_status"],"OUT_OF_SCOPE")
        with self.assertRaises(ValueError):route(b,req,dict(review,decisions=[dict(row,alternative_id="new")]))

    def test_handoff_uses_same_source_once_without_merging_questions(self):
        for case in CASES:
            b,req,review,scope=shared_fixture(case)
            out=evidence.prepare_workbench_handoff(b,req,review,expected_ledger_sha256=sha(b),
                scope=scope,origin="FIXTURE",as_of=AS_OF)
            self.assertEqual(out["routing"],route(b,req,review))
            roots=[q for q in out["question_links"] if q["question_id"] in ["old_root","new_root"]]
            self.assertEqual(len(roots),2)
            self.assertEqual([q["status"] for q in roots],["CONFLICTING_CONTEXT","COUNTEREVIDENCE_CONTEXT_ONLY"])
            self.assertNotEqual(roots[0]["task_id"],roots[1]["task_id"])
            self.assertEqual(roots[0]["retained_references"][0]["reference_key"],roots[1]["retained_references"][0]["reference_key"])
            ds=out["candidate_directives"]
            rd=Reader({u:"Synthetic public terms" for d in ds for u in d["urls"]})
            collected=collect(out["workbench_request"],ds,reader=rd)
            self.assertEqual(len(rd.reads),2)
            self.assertEqual(len(collected["review_items"]),3)
            self.assertEqual(out["workbench_request"]["findings"],[])
            self.assertFalse(out["execution_authorized"])

    def test_review_shape_chronology_exact_request_and_mutable_result(self):
        b,req,review,_=shared_fixture(CASES[0])
        for bad in (dict(review,protocol="unknown"),dict(review,reviewed_at="2026-12-27T00:00:00Z"),
                    dict(review,request_fingerprint="0"*64),dict(review,source_admission_authenticated=True)):
            with self.assertRaises(ValueError):route(b,req,bad)
        bad=copy.deepcopy(review);bad["decisions"][1]["links"][0]["evidence_kind"]="VERIFIED_CLEARED_CASH"
        with self.assertRaises(ValueError):route(b,req,bad)
        changed=copy.deepcopy(req);changed["sources"][0]["quote"]="Rewritten"
        with self.assertRaises(ValueError):route(b,changed,review)
        saved_req=copy.deepcopy(req);saved_review=copy.deepcopy(review)
        out=route(b,req,review)
        association=out["source_routing"][0]["association_reviews"][1]
        self.assertEqual(association["review_window"],"RECHECK_DUE")
        association["links"][0]["relation"]="SUPPORTS"
        out["alternatives"][0]["source_urls"].clear()
        self.assertEqual(req,saved_req)
        self.assertEqual(review,saved_review)
