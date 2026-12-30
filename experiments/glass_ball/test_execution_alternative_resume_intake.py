"""Explicit synthetic review resume ingestion; no source reads or proof."""
import copy
import unittest
from unittest.mock import patch
import execution_evidence as e
from execution_intelligence import _fingerprint
from test_execution_intake import sha
from test_execution_alternative_source_associations import (
    CASES,AS_OF,V2,JOURNAL,RECONCILED,journal_fixture,revision_fixture,shared_fixture)

REVIEWED="2026-12-26T14:00:00Z"
NOW="2026-12-26T14:30:00Z"

def prepare(b,req,review,at=AS_OF):
    return e.prepare_association_review_resume(b,req,review,expected_ledger_sha256=sha(b),as_of=at)

def apply(b,req,review,resume,results,reviewed_at=REVIEWED,as_of=NOW,pin=None):
    return e.apply_association_review_resume(b,req,review,resume,results,
        expected_resume_fingerprint=resume["resume_fingerprint"] if pin is None else pin,
        expected_ledger_sha256=sha(b),reviewed_at=reviewed_at,as_of=as_of)

def results_fixture(case):
    b,req,journal,_=journal_fixture(case)
    # Keep new-root context in declared window, outside pending scope work.
    journal["rounds"][0]["decisions"][1]["recheck_at"]="2026-12-26T16:00:00Z"
    resume=prepare(b,req,journal)
    prior=journal["rounds"][0]["decisions"][0]
    revised=dict(prior,recheck_at="2026-12-26T16:00:00Z",reason="Explicit fixture recheck")
    missing=dict(reference_key=req["sources"][1]["reference_key"],alternative_id="new",
        scope_status="UNKNOWN_SCOPE",reason="Fixture reviewer cannot decide scope",recheck_at=None,links=[])
    results=[dict(decision=revised,reconciliation_reason="Explicit fixture review of expired context"),
             dict(decision=missing,reconciliation_reason=None)]
    return b,req,journal,resume,results

class ResumeIntake(unittest.TestCase):
    def test_exact_manual_assembly_parity_one_parse_and_partial_next_work(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                b,req,journal,resume,results=results_fixture(case)
                with patch.object(e.json,"loads",wraps=e.json.loads) as calls:
                    out=apply(b,req,journal,resume,results)
                self.assertEqual(sum(c.args[0] is b for c in calls.call_args_list),1)
                next_round=dict(protocol=V2,request_fingerprint=req["request_fingerprint"],
                    reviewed_at=REVIEWED,decisions=[r["decision"] for r in results])
                rec=dict(reference_key=results[0]["decision"]["reference_key"],alternative_id="old",
                    previous_round_fingerprint=_fingerprint(journal["rounds"][0]),
                    revised_round_fingerprint=_fingerprint(next_round),disposition="CURRENT_CONTEXT_REVISED",
                    reason=results[0]["reconciliation_reason"])
                manual=e.reconcile_association_review_round(b,req,journal,next_round,[rec],
                    expected_journal_fingerprint=_fingerprint(journal),expected_ledger_sha256=sha(b),as_of=NOW)
                self.assertEqual(out["journal"],manual["journal"])
                self.assertEqual(out["routing"],manual["routing"])
                self.assertEqual(out["next_resume"],prepare(b,req,manual["journal"],NOW))
                self.assertEqual(out["prior_resume_fingerprint"],resume["resume_fingerprint"])
                self.assertEqual(out["prior_review_fingerprint"],_fingerprint(journal))
                self.assertEqual(out["supplied_result_count"],2)
                self.assertEqual(out["reconciled_result_count"],1)
                self.assertEqual(out["new_association_count"],1)
                self.assertEqual(len(out["next_resume"]["question_tasks"]),5)
                self.assertEqual(out["next_resume"]["pending_association_count"],3)
                self.assertTrue(all(not q["proven"] for q in out["routing"]["questions"]))
                self.assertFalse(out["source_admission_authenticated"])
                self.assertFalse(out["journal_history_authenticated"])
                self.assertFalse(out["execution_authorized"])
                self.assertEqual(out["source_reads"],0)

    def test_exact_pending_pair_pin_chronology_and_reconciliation_reason(self):
        b,req,journal,resume,results=results_fixture(CASES[0])
        fresh=journal["rounds"][0]["decisions"][1]
        invalid=[
            [],[results[0],results[0]],
            [dict(results[0],reconciliation_reason=None)],
            [dict(results[0],reconciliation_reason="")],
            [dict(results[1],reconciliation_reason="invented overlap")],
            [dict(decision=fresh,reconciliation_reason="Already retained, not pending")],
            [dict(results[0],decision=dict(results[0]["decision"],alternative_id="third"))],
            [dict(results[0],decision=dict(results[0]["decision"],alternative_id=[]))],
        ]
        for invalid_results in invalid:
            with self.subTest(n=len(invalid_results)),self.assertRaises(ValueError):
                apply(b,req,journal,resume,invalid_results)
        forged=copy.deepcopy(resume);forged["pending_association_count"]+=1
        forged["resume_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="resume_fingerprint"})
        with self.assertRaises(ValueError):apply(b,req,journal,forged,results)
        with self.assertRaises(ValueError):apply(b,req,journal,resume,results,pin="0"*64)
        changed=copy.deepcopy(journal);changed["rounds"][0]["decisions"][0]["reason"]="changed input history"
        with self.assertRaises(ValueError):apply(b,req,changed,resume,results)
        with self.assertRaises(ValueError):apply(b,req,journal,resume,results,reviewed_at="2026-12-26T12:59:59Z")
        with self.assertRaises(ValueError):apply(b,req,journal,resume,results,reviewed_at="2026-12-26T15:00:00Z")

    def test_empty_v2_starts_journal_and_nonempty_v2_keeps_original(self):
        b,req,review,_=shared_fixture(CASES[0])
        empty=dict(review,decisions=[])
        resume=prepare(b,req,empty)
        row=dict(review["decisions"][0],recheck_at="2026-12-26T16:00:00Z")
        out=apply(b,req,empty,resume,[dict(decision=row,reconciliation_reason=None)])
        self.assertEqual(out["journal"]["protocol"],JOURNAL)
        self.assertEqual(len(out["journal"]["rounds"]),1)
        self.assertEqual(out["prior_review_fingerprint"],_fingerprint(empty))
        full=prepare(b,req,review)
        out=apply(b,req,review,full,[dict(decision=row,reconciliation_reason="Fixture unknown expiry recheck")])
        self.assertEqual(out["journal"]["protocol"],RECONCILED)
        self.assertEqual(out["journal"]["rounds"][0],review)
        self.assertEqual(out["journal"]["reconciliations"][0]["previous_round_fingerprint"],_fingerprint(review))

    def test_reconciled_history_and_views_remain_independent(self):
        b,req,journal,revised,rec,_=revision_fixture(CASES[0])
        prior=e.reconcile_association_review_round(b,req,journal,revised,[rec],
            expected_journal_fingerprint=_fingerprint(journal),expected_ledger_sha256=sha(b),as_of=AS_OF)["journal"]
        resume=prepare(b,req,prior)
        old=journal["rounds"][0]["decisions"][0]
        result=dict(decision=dict(old,recheck_at="2026-12-26T16:00:00Z"),reconciliation_reason="Explicit later fixture recheck")
        out=apply(b,req,prior,resume,[result])
        self.assertEqual(out["journal"]["rounds"][:-1],prior["rounds"])
        self.assertEqual(out["journal"]["reconciliations"][:-1],prior["reconciliations"])
        self.assertEqual(out["journal"]["protocol"],RECONCILED)
        saved=copy.deepcopy(out["next_resume"])
        out["journal"]["rounds"][0]["decisions"][0]["links"][0]["relation"]="PARTIAL"
        out["routing"]["questions"][0]["references"].clear()
        self.assertEqual(out["next_resume"],saved)
        self.assertEqual(prior["rounds"][0]["decisions"][0]["links"][0]["relation"],old["links"][0]["relation"])

    def test_raw_journal_rounds_and_derived_history_do_not_alias(self):
        b,req,journal,resume,results=results_fixture(CASES[0])
        # The supplied revised row intentionally reuses the same nested list
        # as the earlier row. Serialized dates distinguish the versions.
        self.assertIs(results[0]["decision"]["links"],journal["rounds"][0]["decisions"][0]["links"])
        out=apply(b,req,journal,resume,results)
        for raw_rounds in (out["journal"]["rounds"],out["routing"]["review_rounds"],
                           out["next_resume"]["routing"]["review_rounds"]):
            old=copy.deepcopy(raw_rounds[0])
            raw_rounds[-1]["decisions"][0]["links"][0]["relation"]="PARTIAL"
            self.assertEqual(raw_rounds[0],old)
        self.assertEqual(journal["rounds"][0]["decisions"][0]["links"][0]["relation"],"SUPPORTS")

    def test_distinct_rows_in_one_round_with_shared_input_links_are_detached(self):
        b,req,review,_=shared_fixture(CASES[0])
        # Two separate old-alt occurrences share identical scoped link data.
        first,second=review["decisions"][0],review["decisions"][2]
        second["links"]=first["links"]
        journal=dict(protocol=JOURNAL,request_fingerprint=req["request_fingerprint"],rounds=[review])
        out=e.route_review(b,req,journal,expected_ledger_sha256=sha(b),as_of=AS_OF)
        raw=out["review_rounds"][0]["decisions"]
        prior=copy.deepcopy(raw[2])
        raw[0]["links"][0]["relation"]="PARTIAL"
        self.assertEqual(raw[2],prior)
        rows=[a for r in out["source_routing"] for a in r["association_reviews"] if a["alternative_id"]=="old"]
        saved=copy.deepcopy(rows[1]);rows[0]["links"][0]["relation"]="PARTIAL"
        self.assertEqual(rows[1],saved)
