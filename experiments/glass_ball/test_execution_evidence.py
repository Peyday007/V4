"""Controlled routing tests. No generated fixture is market evidence."""
import copy
import unittest
from test_execution_intake import ledger, raw, sha

try:
    import execution_evidence as e
except ImportError:
    e = None


def alternative(id_, host):
    return {"id": id_, "provider": host, "buyer": "Venue", "offer": "Event referral",
            "geography": "Unknown", "channel": "Unknown", "fulfillment": "Unknown",
            "payment": "Unknown", "source_urls": ["https://" + host + "/terms"]}


def question(id_, alt, lever, deps=()):
    return {"id": id_, "alternative_id": alt, "lever": lever, "depends_on": list(deps),
            "claim": "Provider pays at booking", "question": "Check exact provider terms",
            "decision": "Change clearance basis if contradicted"}


class EvidenceRouting(unittest.TestCase):
    def setUp(self):
        self.b = raw(ledger())
        self.alts = [alternative("old", "prior.example"), alternative("new", "new.example")]
        self.qs = [question("old_access", "old", "permissions"),
                   question("old_pay", "old", "payment", ["old_access"]),
                   question("new_access", "new", "permissions"),
                   question("new_pay", "new", "payment", ["new_access"])]
        self.at = "2026-12-26T00:00:00Z"

    def prepare(self, b=None):
        self.assertIsNotNone(e, "source-evidence routing missing")
        b = self.b if b is None else b
        return e.prepare_review(b, "venue", expected_ledger_sha256=sha(b),
                                alternatives=self.alts, questions=self.qs)

    def row(self, source, alt, q, relation="SUPPORTS", expires=None):
        return {"reference_key": source["reference_key"], "scope_status": "ALTERNATIVE_CONTEXT",
                "alternative_id": alt, "reason": "Exact provider program only",
                "recheck_at": expires, "links": [{"question_id": q, "relation": relation,
                 "evidence_kind": "ADVERTISED_TERMS", "reason": "Retained advertised term"}]}

    def apply(self, request, rows, at=None, b=None):
        b = self.b if b is None else b
        review = {"request_fingerprint": request["request_fingerprint"],
                  "reviewed_at": "2026-12-25T23:00:00Z", "decisions": rows}
        return e.route_review(b, request, review, expected_ledger_sha256=sha(b),
                              as_of=at or self.at)

    def test_routes_each_program_separately_without_admitting_terms_or_skipping_gates(self):
        req = self.prepare()
        a, b = req["sources"]
        self.assertEqual(a["quote"], "A program term")
        self.assertNotEqual(a["reference_key"], b["reference_key"])
        out = self.apply(req, [self.row(a, "old", "old_pay"),
                               self.row(b, "new", "new_pay", "CONTRADICTS")])
        qs = {q["id"]: q for q in out["questions"]}
        self.assertEqual(qs["old_pay"]["status"], "SUPPORT_CONTEXT_ONLY")
        self.assertEqual(qs["new_pay"]["status"], "COUNTEREVIDENCE_CONTEXT_ONLY")
        self.assertEqual(qs["old_pay"]["references"][0]["reference_key"], a["reference_key"])
        self.assertEqual(qs["new_pay"]["references"][0]["reference_key"], b["reference_key"])
        self.assertEqual([q["id"] for q in out["next_questions"]], ["old_access", "new_access"])
        self.assertEqual(qs["new_pay"]["dependencies_unverified"], ["new_access"])
        self.assertEqual(len(out["all_levers"]), 19)
        self.assertFalse(out["execution_authorized"])
        self.assertFalse(out["best_proven"])
        self.assertFalse(out["source_admission_authenticated"])
        self.assertTrue(all(q["proven"] is False for q in out["questions"]))

    def test_out_of_scope_and_unreviewed_preserved_not_used_or_rejected(self):
        req = self.prepare()
        a, b = req["sources"]
        row = {"reference_key": a["reference_key"], "scope_status": "OUT_OF_SCOPE",
               "alternative_id": None, "reason": "Not a venue referral", "recheck_at": None, "links": []}
        out = self.apply(req, [row])
        self.assertEqual([x["scope_status"] for x in out["source_routing"]],
                         ["OUT_OF_SCOPE", "UNREVIEWED"])
        self.assertEqual(len(out["source_routing"]), 2)
        self.assertTrue(all(q["status"] == "NO_MATCHED_CONTEXT" for q in out["questions"]))
        self.assertFalse(out["candidate_rejected"])

    def test_cross_program_or_question_substitution_refused(self):
        req = self.prepare()
        a, b = req["sources"]
        for row in (self.row(a, "new", "new_pay"), self.row(a, "old", "new_pay")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.apply(req, [row])

    def test_review_request_self_rehash_or_changed_ledger_does_not_transfer(self):
        req = self.prepare()
        a = req["sources"][0]
        altered = copy.deepcopy(req)
        altered["sources"][0]["quote"] = "Cash received"
        altered.pop("request_fingerprint")
        from execution_intelligence import _fingerprint
        altered["request_fingerprint"] = _fingerprint(altered)
        with self.assertRaises(ValueError):
            self.apply(altered, [self.row(a, "old", "old_pay")])
        changed = raw(dict(ledger(), additional="changed bytes"))
        with self.assertRaises(ValueError):
            self.apply(req, [], b=changed)
        wrong = {"request_fingerprint": "a" * 64, "reviewed_at": "2026-12-25T23:00:00Z",
                 "decisions": []}
        with self.assertRaises(ValueError):
            e.route_review(self.b, req, wrong, expected_ledger_sha256=sha(self.b), as_of=self.at)

    def test_conflicting_links_and_expiry_do_not_erase_counterevidence(self):
        x = ledger()
        d = x["investigations"]["dossiers"]["venue"][0]
        second = copy.deepcopy(d["findings"][0])
        second["quote"] = "Opposite term"
        d["findings"].append(second)  # same bare ID, different finding bytes
        b = raw(x)
        req = self.prepare(b)
        a, a2, _ = req["sources"]
        self.assertNotEqual(a["reference_key"], a2["reference_key"])
        out = self.apply(req, [self.row(a, "old", "old_pay", expires="2026-12-26T00:00:00Z"),
                               self.row(a2, "old", "old_pay", "CONTRADICTS")], b=b)
        q = next(q for q in out["questions"] if q["id"] == "old_pay")
        self.assertEqual(q["status"], "CONFLICTING_CONTEXT")
        self.assertEqual([r["review_window"] for r in q["references"]], ["RECHECK_DUE", "EXPIRY_UNKNOWN"])
        self.assertFalse(q["proven"])
        self.assertEqual(q["next_action"], "RECONCILE_COUNTEREVIDENCE")
        self.assertFalse(out["best_proven"])

    def test_bad_review_shape_duplicate_future_or_fake_authentication_refused(self):
        req = self.prepare()
        a = req["sources"][0]
        row = self.row(a, "old", "old_pay")
        bad = copy.deepcopy(row); bad["links"][0]["evidence_kind"] = "VERIFIED_CLEARED_CASH"
        side = copy.deepcopy(row); side["scope_status"] = "OUT_OF_SCOPE"
        with self.assertRaises(ValueError): self.apply(req, [row, row])
        with self.assertRaises(ValueError): self.apply(req, [bad])
        with self.assertRaises(ValueError): self.apply(req, [side])
        with self.assertRaises(ValueError): self.apply(req, [row], at="2026-12-25T22:00:00Z")
        with self.assertRaises(ValueError): self.apply(req, [self.row(a, "old", "old_pay",
                                                                    expires="2026-12-25T22:00:00Z")])

    def test_question_depends_on_other_alternative_or_cycle_refused(self):
        self.qs[1]["depends_on"] = ["new_access"]
        with self.assertRaises(ValueError): self.prepare()
        self.qs[1]["depends_on"] = ["old_access"]
        self.qs[0]["depends_on"] = ["old_pay"]
        with self.assertRaises(ValueError): self.prepare()

    def test_expired_support_routes_exact_recheck_not_current_terms(self):
        req = self.prepare()
        a = req["sources"][0]
        out = self.apply(req, [self.row(a, "old", "old_access", expires=self.at)])
        q = out["next_questions"][0]
        self.assertEqual(q["status"], "SUPPORT_CONTEXT_ONLY")
        self.assertEqual(q["next_action"], "RECHECK_EXPIRED_CONTEXT")
        self.assertFalse(q["proven"])
        self.assertFalse(q["references"][0]["source_admission_authenticated"])

    def test_review_with_malformed_unhashable_label_refuses_cleanly(self):
        req = self.prepare()
        a = req["sources"][0]
        for field in ("relation", "evidence_kind"):
            row = self.row(a, "old", "old_access")
            row["links"][0][field] = []
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.apply(req, [row])

    def test_cli_case_with_duplicate_json_key_refuses_and_does_not_overwrite(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess
        import sys
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            source, case, output = p/"ledger.json", p/"case.json", p/"out.json"
            source.write_bytes(self.b)
            import json
            case.write_text('{"alternatives":[],"alternatives":' + json.dumps(self.alts) +
                            ',"questions":' + json.dumps(self.qs) + '}')
            args = [sys.executable, e.__file__, "--ledger", str(source), "--ledger-sha256", sha(self.b),
                    "--candidate", "venue", "--case", str(case), "--output", str(output)]
            run = subprocess.run(args, capture_output=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse(output.exists())
            case.write_text(json.dumps({"alternatives": self.alts, "questions": self.qs}))
            run = subprocess.run(args[:-1] + [str(source)], capture_output=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(source.read_bytes(), self.b)
            run = subprocess.run(args, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(len(json.loads(output.read_text())["sources"]), 2)
