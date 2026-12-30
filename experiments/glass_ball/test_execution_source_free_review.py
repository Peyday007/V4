"""Explicit source-free scope is unknown context, not evidence or rejection."""
import copy
import json
import unittest

import execution_evidence as e
from execution_intelligence import ledger_research_intake
from test_execution_intake import ledger,raw,sha
from test_execution_evidence import alternative,question

AS_OF="2026-12-26T00:00:00Z"


def empty_fixture():
    state=ledger()
    for d in state["investigations"]["dossiers"]["venue"]:
        d["findings"]=[]
        d["rounds"]=[]
    return raw(state)


def definitions():
    return [dict(alternative("empty","prior.example"),source_urls=[])],[
        question("root","empty","permissions"),
        question("dependent","empty","payment",["root"])]


def review(req,decisions=()):
    return dict(request_fingerprint=req["request_fingerprint"],
                reviewed_at=AS_OF,decisions=list(decisions))


class SourceFreeReview(unittest.TestCase):
    def test_no_sources_can_route_all_explicit_unknowns_and_workbench_tasks(self):
        b=empty_fixture();alts,qs=definitions()
        request=e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),
                                 alternatives=alts,questions=qs)
        self.assertEqual(request["sources"],[])
        self.assertEqual(request["alternatives"][0]["source_urls"],[])
        self.assertEqual(len(request["all_levers"]),19)
        routed=e.route_review(b,request,review(request),expected_ledger_sha256=sha(b),as_of=AS_OF)
        self.assertEqual([q["status"] for q in routed["questions"]],["NO_MATCHED_CONTEXT"]*2)
        self.assertEqual([q["next_action"] for q in routed["questions"]],["RESEARCH_MISSING_EVIDENCE"]*2)
        self.assertEqual([q["id"] for q in routed["next_questions"]],["root"])
        self.assertTrue(all(not q["proven"] and not q["references"] for q in routed["questions"]))
        self.assertFalse(routed["candidate_rejected"])
        self.assertFalse(routed["qualification_authenticated"])
        scope=ledger_research_intake(b,"venue",expected_ledger_sha256=sha(b))["packet"]["scope"]
        out=e.prepare_workbench_handoff(b,request,review(request),expected_ledger_sha256=sha(b),
                                        scope=scope,origin="FIXTURE",as_of=AS_OF)
        self.assertEqual(len(out["workbench"]["tasks"]),21)
        self.assertEqual(out["workbench_request"]["findings"],[])
        self.assertFalse(out["candidate_directives"])
        self.assertEqual([x["lead_status"] for x in out["question_links"]],
                         ["NO_REVIEWED_LINKED_LEADS","PREREQUISITES_DEFERRED"])
        self.assertFalse(out["source_admission_authenticated"])
        self.assertFalse(out["execution_authorized"])
        self.assertFalse(out["best_proven"])

    def test_retained_sources_without_explicit_alt_urls_never_match(self):
        b=raw(ledger());alts,qs=definitions()
        request=e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),
                                 alternatives=alts,questions=qs)
        self.assertEqual(len(request["sources"]),2)
        routed=e.route_review(b,request,review(request),expected_ledger_sha256=sha(b),as_of=AS_OF)
        self.assertEqual([r["scope_status"] for r in routed["source_routing"]],["UNREVIEWED"]*2)
        self.assertTrue(all(q["status"]=="NO_MATCHED_CONTEXT" for q in routed["questions"]))
        row=dict(reference_key=request["sources"][0]["reference_key"],scope_status="ALTERNATIVE_CONTEXT",
                 alternative_id="empty",reason="unsupported fixture claim",recheck_at=None,
                 links=[dict(question_id="root",relation="SUPPORTS",evidence_kind="ADVERTISED_TERMS",reason="unsupported")])
        with self.assertRaises(ValueError):
            e.route_review(b,request,review(request,[row]),expected_ledger_sha256=sha(b),as_of=AS_OF)

    def test_empty_and_nonempty_alternatives_are_strictly_separate(self):
        b=raw(ledger());alts,qs=definitions()
        alts.append(alternative("existing","prior.example"))
        qs.append(question("existing_permission","existing","permissions"))
        request=e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),
                                 alternatives=alts,questions=qs)
        row=dict(reference_key=request["sources"][0]["reference_key"],scope_status="ALTERNATIVE_CONTEXT",
                 alternative_id="existing",reason="synthetic exact alternate",recheck_at=None,
                 links=[dict(question_id="existing_permission",relation="SUPPORTS",
                             evidence_kind="ADVERTISED_TERMS",reason="fixture context only")])
        out=e.route_review(b,request,review(request,[row]),expected_ledger_sha256=sha(b),as_of=AS_OF)
        statuses={q["id"]:q["status"] for q in out["questions"]}
        self.assertEqual(statuses,{"root":"NO_MATCHED_CONTEXT","dependent":"NO_MATCHED_CONTEXT",
                                   "existing_permission":"SUPPORT_CONTEXT_ONLY"})
        self.assertTrue(all(not q["proven"] for q in out["questions"]))

    def test_missing_invalid_duplicate_links_and_forged_source_are_refused(self):
        b=empty_fixture();alts,qs=definitions()
        for bad in (None,"",["not-a-url"],["https://prior.example/terms"]*2):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),
                                 alternatives=[dict(alts[0],source_urls=bad)],questions=qs)
        missing=copy.deepcopy(alts);del missing[0]["source_urls"]
        with self.assertRaises(ValueError):
            e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=missing,questions=qs)
        request=e.prepare_review(b,"venue",expected_ledger_sha256=sha(b),alternatives=alts,questions=qs)
        bogus=dict(reference_key="invented",scope_status="ALTERNATIVE_CONTEXT",alternative_id="empty",
                   reason="invented",recheck_at=None,links=[])
        with self.assertRaises(ValueError):
            e.route_review(b,request,review(request,[bogus]),expected_ledger_sha256=sha(b),as_of=AS_OF)


if __name__=="__main__":
    unittest.main()
