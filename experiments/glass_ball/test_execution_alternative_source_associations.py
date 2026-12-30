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

class AlternativeAssociationWorksheet(unittest.TestCase):
    def test_worksheet_exact_obligations_match_empty_v2_route(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                b,req,review,_=shared_fixture(case)
                with patch.object(evidence.json,"loads",wraps=evidence.json.loads) as calls:
                    w=evidence.prepare_review_worksheet(b,req,expected_ledger_sha256=sha(b),association_review=True)
                self.assertEqual(sum(c.args[0] is b for c in calls.call_args_list),1)
                self.assertEqual(w["protocol"],"goal5_retained_quote_page_context_worksheet_v2")
                self.assertEqual(w["review_protocol"],V2)
                self.assertEqual(w["quote_occurrence_count"],3)
                self.assertEqual(w["association_judgment_count"],5)
                self.assertNotIn("quote_judgment_count",w)
                occurrences=sorted((o for g in w["groups"] for o in g["occurrences"]),key=lambda o:o["ordinal"])
                self.assertEqual([o["source"] for o in occurrences],req["sources"])
                slots=[s for o in occurrences for s in o["association_slots"]]
                empty=route(b,req,dict(review,decisions=[]))
                expected=[s for r in empty["source_routing"] for s in r["association_reviews"]]
                self.assertEqual([(s["reference_key"],s["alternative_id"],s["scope_status"]) for s in slots],
                                 [(s["reference_key"],s["alternative_id"],s["scope_status"]) for s in expected])
                for s in slots:
                    self.assertEqual(s["candidate_question_ids"],[q["id"] for q in req["questions"] if q["alternative_id"]==s["alternative_id"]])
                self.assertEqual(w["questions_without_candidate_occurrences"],["third_root"])
                self.assertEqual(w["questions"],req["questions"])
                self.assertFalse(w["source_admission_authenticated"])
                self.assertFalse(w["quote_judgment_reuse_authorized"])
                self.assertFalse(w["execution_authorized"])
                self.assertEqual(w["source_reads"],0)
                # No fabricated review decision: slot is a task, not evidence.
                with self.assertRaises(ValueError):route(b,req,dict(review,decisions=[slots[0]]))

    def test_batch_opt_in_and_legacy_output_unchanged(self):
        b,req,_,_=shared_fixture(CASES[0]);cases=[dict(candidate="venue",alternatives=req["alternatives"],questions=req["questions"])]
        plain=evidence.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b),include_worksheets=True)
        explicit=evidence.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b),include_worksheets=True,association_review=False)
        self.assertEqual(plain,explicit)
        with patch.object(evidence.json,"loads",wraps=evidence.json.loads) as calls:
            v2=evidence.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b),include_worksheets=True,association_review=True)
        self.assertEqual(sum(c.args[0] is b for c in calls.call_args_list),1)
        self.assertEqual(v2["cases"][0]["request"],req)
        worksheet=v2["cases"][0]["worksheet"]
        self.assertEqual(worksheet,evidence.prepare_review_worksheet(b,req,expected_ledger_sha256=sha(b),association_review=True))
        worksheet["groups"][0]["occurrences"][0]["association_slots"][0]["candidate_question_ids"].clear()
        self.assertEqual(v2["cases"][0]["request"],req)
        for wrong in (1,None,"true"):
            with self.assertRaises(ValueError):evidence.prepare_review_worksheet(b,req,expected_ledger_sha256=sha(b),association_review=wrong)
            with self.assertRaises(ValueError):evidence.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b),include_worksheets=True,association_review=wrong)
        with self.assertRaises(ValueError):evidence.prepare_review_batch(b,cases,expected_ledger_sha256=sha(b),association_review=True)

    def test_source_free_and_unmatched_worksheet_obligations(self):
        from test_execution_source_free_review import empty_fixture,definitions
        b=empty_fixture();alts,qs=definitions()
        req=evidence.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=qs)
        w=evidence.prepare_review_worksheet(b,req,expected_ledger_sha256=sha(b),association_review=True)
        self.assertEqual(w["groups"],[])
        self.assertEqual(w["association_judgment_count"],0)
        self.assertEqual(w["questions_without_candidate_occurrences"],[q["id"] for q in qs])
        b,req,_,_=shared_fixture(CASES[0])
        alts=copy.deepcopy(req["alternatives"]);alts[1]["source_urls"].remove("https://new.example/terms")
        req=evidence.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=req["questions"])
        w=evidence.prepare_review_worksheet(b,req,expected_ledger_sha256=sha(b),association_review=True)
        slots=[s for g in w["groups"] for o in g["occurrences"] for s in o["association_slots"]]
        unmatched=[s for s in slots if s["alternative_id"] is None]
        self.assertEqual(len(unmatched),1)
        self.assertEqual(unmatched[0]["candidate_question_ids"],[])
        self.assertEqual(unmatched[0]["scope_status"],"UNREVIEWED")

JOURNAL="goal5_alternative_source_review_journal_v1"

def journal_fixture(case):
    b,req,review,scope=shared_fixture(case)
    rounds=[copy.deepcopy(review),copy.deepcopy(review)]
    rounds[0]["decisions"]=rounds[0]["decisions"][:2]
    rounds[1]["decisions"]=rounds[1]["decisions"][2:]
    rounds[0]["decisions"][0]["recheck_at"]="2026-12-26T01:00:00Z"
    rounds[1]["reviewed_at"]="2026-12-26T02:00:00Z"
    journal=dict(protocol=JOURNAL,request_fingerprint=req["request_fingerprint"],rounds=rounds)
    return b,req,journal,scope

class AlternativeReviewJournal(unittest.TestCase):
    def test_original_chronology_and_nonoverlapping_rounds_in_one_rebuild(self):
        from execution_intelligence import _fingerprint
        for case in CASES:
            with self.subTest(case=case[0]):
                b,req,journal,_=journal_fixture(case)
                with patch.object(evidence.json,"loads",wraps=evidence.json.loads) as calls:
                    out=route(b,req,journal)
                self.assertEqual(sum(c.args[0] is b for c in calls.call_args_list),1)
                self.assertEqual(out["protocol"],"goal5_alternative_source_routing_journal_v1")
                self.assertEqual(out["review_rounds"],journal["rounds"])
                self.assertEqual(out["review_fingerprint"],_fingerprint(journal))
                old=out["source_routing"][0]["association_reviews"][0]
                self.assertEqual(old["reviewed_at"],journal["rounds"][0]["reviewed_at"])
                self.assertEqual(old["review_window"],"RECHECK_DUE")
                self.assertEqual(old["review_round_fingerprint"],_fingerprint(journal["rounds"][0]))
                missing=out["source_routing"][1]["association_reviews"][1]
                self.assertEqual(missing["scope_status"],"UNREVIEWED")
                self.assertIsNone(missing["reviewed_at"])
                self.assertIsNone(missing["review_round_fingerprint"])
                # Competent separate V2 routes independently validate chronology,
                # then combine exact question reference contexts by original qid.
                expected={}
                for r in journal["rounds"]:
                    part=route(b,req,r)
                    for q in part["questions"]:
                        expected.setdefault(q["id"],[]).extend({**x,"reviewed_at":r["reviewed_at"],
                            "review_round_fingerprint":_fingerprint(r)} for x in q["references"])
                self.assertEqual({q["id"]:q["references"] for q in out["questions"]},expected)
                statuses={q["id"]:q["status"] for q in out["questions"]}
                self.assertEqual(statuses["old_root"],"CONFLICTING_CONTEXT")
                self.assertEqual(statuses["new_root"],"COUNTEREVIDENCE_CONTEXT_ONLY")
                downstream=next(q for q in out["questions"] if q["id"]=="old_downstream")
                self.assertEqual(downstream["next_action"],"RECHECK_EXPIRED_CONTEXT")
                self.assertEqual(downstream["dependencies_unverified"],["old_root"])
                self.assertTrue(all(not q["proven"] for q in out["questions"]))
                self.assertFalse(out["execution_authorized"])
                self.assertFalse(out["source_admission_authenticated"])
                # Flattening under latest timestamp falsely dates earlier judgment.
                flattened=dict(journal["rounds"][1],decisions=journal["rounds"][0]["decisions"]+journal["rounds"][1]["decisions"])
                with self.assertRaises(ValueError):route(b,req,flattened)

    def test_history_overlap_wrong_request_and_chronology_refused(self):
        b,req,journal,_=journal_fixture(CASES[0])
        first,second=journal["rounds"]
        wrong=copy.deepcopy(second);wrong["request_fingerprint"]="0"*64
        overlapping=copy.deepcopy(second);overlapping["decisions"].append(first["decisions"][0])
        late=copy.deepcopy(second);late["reviewed_at"]="2026-12-27T00:00:00Z"
        same=copy.deepcopy(second);same["reviewed_at"]=first["reviewed_at"]
        malformed=copy.deepcopy(second);malformed["protocol"]="unknown"
        empty=copy.deepcopy(second);empty["decisions"]=[]
        invalid=[[],[second,first],[first,wrong],[first,overlapping],[first,late],
                 [first,same],[first,malformed],[first,empty],[first,first]]
        for rounds in invalid:
            with self.subTest(rounds=len(rounds)),self.assertRaises(ValueError):
                route(b,req,dict(journal,rounds=rounds))
        with self.assertRaises(ValueError):route(b,req,dict(journal,source_admission_authenticated=True))
        with self.assertRaises(ValueError):route(b,req,dict(journal,request_fingerprint="0"*64))
        prior=copy.deepcopy(journal)
        out=route(b,req,journal)
        saved_routing=copy.deepcopy(out["source_routing"])
        out["review_rounds"][0]["decisions"][0]["links"][0]["relation"]="PARTIAL"
        self.assertEqual(out["source_routing"],saved_routing)
        out["review_rounds"][0]["decisions"].clear()
        self.assertEqual(journal,prior)
        self.assertEqual(len(out["source_routing"][0]["association_reviews"]),2)

    def test_partial_round_and_handoff_preserve_unknowns_and_scope(self):
        for case in CASES:
            b,req,journal,scope=journal_fixture(case)
            early=route(b,req,dict(journal,rounds=journal["rounds"][:1]))
            full=route(b,req,journal)
            def slots(r):return [a for s in r["source_routing"] for a in s["association_reviews"]]
            self.assertEqual(sum(a["scope_status"]=="UNREVIEWED" for a in slots(early)),3)
            self.assertEqual(sum(a["scope_status"]=="UNREVIEWED" for a in slots(full)),1)
            result=evidence.prepare_workbench_handoff(b,req,journal,expected_ledger_sha256=sha(b),
                scope=scope,origin="FIXTURE",as_of=AS_OF)
            self.assertEqual(result["routing"],full)
            self.assertEqual(result["workbench_request"]["findings"],[])
            self.assertFalse(result["execution_authorized"])
            self.assertFalse(result["qualification_authenticated"])
            self.assertEqual(len(result["question_links"]),5)

    def test_append_checked_against_pinned_prior_history(self):
        from execution_intelligence import _fingerprint
        b,req,journal,_=journal_fixture(CASES[0])
        prior=dict(journal,rounds=journal["rounds"][:1])
        pin=_fingerprint(prior)
        result=evidence.append_association_review_round(b,req,prior,journal["rounds"][1],
            expected_journal_fingerprint=pin,expected_ledger_sha256=sha(b),as_of=AS_OF)
        self.assertEqual(result["journal"],journal)
        self.assertEqual(result["routing"],route(b,req,journal))
        self.assertEqual(result["prior_journal_fingerprint"],pin)
        self.assertFalse(result["journal_history_authenticated"])
        self.assertFalse(result["execution_authorized"])
        changed=copy.deepcopy(prior);changed["rounds"][0]["decisions"][0]["reason"]="changed history"
        with self.assertRaises(ValueError):
            evidence.append_association_review_round(b,req,changed,journal["rounds"][1],
                expected_journal_fingerprint=pin,expected_ledger_sha256=sha(b),as_of=AS_OF)
        with self.assertRaises(ValueError):
            evidence.append_association_review_round(b,req,prior,journal["rounds"][0],
                expected_journal_fingerprint=pin,expected_ledger_sha256=sha(b),as_of=AS_OF)
        result["journal"]["rounds"][0]["decisions"].clear()
        self.assertEqual(_fingerprint(prior),pin)
        self.assertEqual(result["routing"]["review_rounds"],journal["rounds"])

class AlternativeReviewResume(unittest.TestCase):
    def test_resume_routes_only_unresolved_or_stale_pairs_but_keeps_all_questions(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                b,req,journal,_=journal_fixture(case)
                # One current-window context, one expired, two unknown-window
                # (including explicit unknown scope), one missing.
                journal["rounds"][0]["decisions"][1]["recheck_at"]="2026-12-26T15:00:00Z"
                journal["rounds"][1]["decisions"][0].update(scope_status="UNKNOWN_SCOPE",links=[])
                with patch.object(evidence.json,"loads",wraps=evidence.json.loads) as calls:
                    result=evidence.prepare_association_review_resume(b,req,journal,expected_ledger_sha256=sha(b),as_of=AS_OF)
                self.assertEqual(sum(c.args[0] is b for c in calls.call_args_list),1)
                self.assertEqual(result["routing"],route(b,req,journal))
                self.assertEqual(result["total_association_count"],5)
                self.assertEqual(result["pending_association_count"],4)
                self.assertEqual(result["retained_context_count"],1)
                refs=[s["reference_key"] for s in req["sources"]]
                pending=[a for g in result["pending_groups"] for o in g["occurrences"] for a in o["association_tasks"]]
                actions={(a["reference_key"],a["alternative_id"]):a["required_actions"] for a in pending}
                self.assertEqual(actions,{
                    (refs[0],"old"):["RECHECK_DECLARED_WINDOW"],
                    (refs[1],"old"):["RESOLVE_UNKNOWN_SCOPE","ESTABLISH_RECHECK_WINDOW"],
                    (refs[1],"new"):["SUPPLY_SCOPE_JUDGMENT"],
                    (refs[2],"new"):["ESTABLISH_RECHECK_WINDOW"]})
                self.assertEqual([(x["reference_key"],x["alternative_id"]) for x in result["retained_context"]],[(refs[0],"new")])
                self.assertEqual([x["requires_explicit_reconciliation"] for x in pending],[True,True,False,True])
                self.assertEqual(result["questions_without_candidate_occurrences"],["third_root"])
                self.assertEqual(len(result["question_tasks"]),5)
                self.assertEqual(sum(q["prerequisites_unverified"] for q in result["question_tasks"]),1)
                self.assertTrue(all(not q["proven"] for q in result["question_tasks"]))
                self.assertEqual(result["source_reads"],0)
                self.assertFalse(result["execution_authorized"])
                self.assertFalse(result["source_admission_authenticated"])

    def test_retained_context_window_expires_and_requeues_without_rewriting_review(self):
        b,req,review,_=shared_fixture(CASES[0])
        for row in review["decisions"]:row["recheck_at"]="2026-12-26T15:00:00Z"
        initial=evidence.prepare_association_review_resume(b,req,review,expected_ledger_sha256=sha(b),as_of=AS_OF)
        later=evidence.prepare_association_review_resume(b,req,review,expected_ledger_sha256=sha(b),
            as_of="2026-12-26T15:00:00Z")
        self.assertEqual((initial["pending_association_count"],later["pending_association_count"]),(1,5))
        self.assertEqual((initial["retained_context_count"],later["retained_context_count"]),(4,0))
        self.assertEqual(initial["review_fingerprint"],later["review_fingerprint"])
        self.assertEqual([q["question_id"] for q in initial["question_tasks"]],[q["question_id"] for q in later["question_tasks"]])
        old=copy.deepcopy(initial["routing"])
        initial["retained_context"][0]["reason"]="changed"
        self.assertEqual(initial["routing"],old)
        with self.assertRaises(ValueError):
            evidence.prepare_association_review_resume(b,req,{k:v for k,v in review.items() if k!="protocol"},
                expected_ledger_sha256=sha(b),as_of=AS_OF)

    def test_source_free_no_review_tasks_does_not_erase_research(self):
        from test_execution_source_free_review import empty_fixture,definitions
        b=empty_fixture();alts,qs=definitions()
        req=evidence.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=qs)
        review=dict(protocol=V2,request_fingerprint=req["request_fingerprint"],reviewed_at="2026-12-25T23:00:00Z",decisions=[])
        result=evidence.prepare_association_review_resume(b,req,review,expected_ledger_sha256=sha(b),as_of=AS_OF)
        self.assertEqual(result["pending_groups"],[])
        self.assertEqual(result["total_association_count"],0)
        self.assertEqual(result["questions_without_candidate_occurrences"],[q["id"] for q in qs])
        self.assertEqual([q["question_id"] for q in result["question_tasks"]],[q["id"] for q in qs])
        self.assertTrue(all(q["next_action"]=="RESEARCH_MISSING_EVIDENCE" for q in result["question_tasks"]))
        self.assertFalse(result["execution_authorized"])
