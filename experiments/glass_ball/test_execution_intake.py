"""Contract tests: controlled inputs are not market evidence."""
import hashlib
import json
import unittest

import execution_intelligence as e


def raw(v):
    return json.dumps(v, ensure_ascii=False).encode()


def ledger():
    frame = {"business": "Venue referral", "customer": "Venue", "job": "Eligible event referral",
             "reached_by": "Unknown"}
    def dossier(when, source, id_, status):
        url = "https://" + source + "/terms"
        return {"candidate": {"name": "venue"}, "finished_at": when, "frame": frame,
                "verdict": status, "findings": [{"id": id_, "url": url, "quote": "A program term",
                    "scope": source + " only", "what": "Advertised terms", "source_kind": "web",
                    "basis": "observed"}],
                "rounds": [{"pages": [{"url": url, "sha256": "1" * 64}]}]}
    return {"investigations": {"candidates": {"venue": {}}, "dossiers": {"venue": [
        dossier("2026-12-24T12:00:00+00:00", "prior.example", "old-id", "PARKED"),
        dossier("2026-12-25T12:00:00+00:00", "new.example", "new-id", "OPEN")]}}}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def audit(b):
    # Shape consumed from G2 plan_integration.attach; not an actual receipt.
    return {"role": "GB1_STRUCTURAL_PLANNING_INTELLIGENCE",
            "objective_contract": {"target": "100", "deadline_days": 10},
            "execution_authorized": False, "commercially_supported": False,
            "gb2_integration": {"protocol": "gb2_gb1_plan_binding_v1", "ledger_sha256": sha(b),
             "selected_plan": None, "authenticated_qualified_count": 0, "review_pending_count": 0,
             "review_packets": [], "construction_worksheets": [],
             "status": "NO_AUTHENTICATED_QUALIFIED_CANDIDATE"}}


class ExecutionIntake(unittest.TestCase):
    def invoke(self, b, **kw):
        self.assertTrue(callable(getattr(e, "ledger_research_intake", None)), "read-only intake not implemented")
        return e.ledger_research_intake(b, "venue", expected_ledger_sha256=sha(b), **kw)

    def test_latest_frame_and_all_prior_evidence_are_context_not_proof(self):
        b = raw(ledger())
        result = self.invoke(b)
        self.assertEqual(result["latest_verdict"], "OPEN")
        self.assertEqual(result["history_count"], 2)
        self.assertEqual(result["packet"]["scope"]["buyer"], "Venue")
        self.assertEqual(result["packet"]["scope"]["offer"], "Eligible event referral")
        self.assertCountEqual(result["packet"]["retained_evidence_ids"], ["old-id", "new-id"])
        refs = {r["finding_id"]: r for r in result["source_references"]}
        self.assertEqual(refs["old-id"]["scope"], "prior.example only")
        self.assertFalse(refs["old-id"]["latest_dossier"])
        self.assertEqual(refs["new-id"]["page_sha256"], ["1" * 64])
        self.assertNotEqual(refs["old-id"]["dossier_sha256"], refs["new-id"]["dossier_sha256"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["qualification_authenticated"])
        self.assertTrue(all(not r["proven"] for r in result["packet"]["research"]))
        self.assertIsNone(result["gb1_context"])

    def test_exact_ledger_required_and_no_caller_candidate_substitution(self):
        b = raw(ledger())
        with self.assertRaises(ValueError):
            e.ledger_research_intake(b + b" ", "venue", expected_ledger_sha256=sha(b))
        with self.assertRaises(ValueError):
            e.ledger_research_intake(b, "missing", expected_ledger_sha256=sha(b))
        x = ledger()
        x["investigations"]["dossiers"]["venue"][-1]["candidate"]["name"] = "another"
        with self.assertRaises(ValueError):
            self.invoke(raw(x))

    def test_gb1_context_binds_exact_negative_gate_and_objective(self):
        b = raw(ledger())
        a = raw(audit(b))
        result = self.invoke(b, gb1_result_bytes=a, expected_gb1_sha256=sha(a))
        self.assertEqual(result["gb1_context"]["result_sha256"], sha(a))
        self.assertEqual(result["gb1_context"]["objective_contract"]["target"], "100")
        self.assertIsNone(result["gb1_context"]["selected_plan"])
        self.assertFalse(result["execution_authorized"])
        self.assertNotEqual(result["packet"]["scope_fingerprint"], self.invoke(b)["packet"]["scope_fingerprint"])

    def test_stale_tampered_and_positive_claimed_gates_refused(self):
        b = raw(ledger())
        a = raw(audit(b))
        with self.assertRaises(ValueError):
            self.invoke(b, gb1_result_bytes=a + b" ", expected_gb1_sha256=sha(a))
        for key, value in (("ledger_sha256", "a" * 64), ("selected_plan", {"id": "invented"}),
                           ("authenticated_qualified_count", 1)):
            x = audit(b)
            x["gb2_integration"][key] = value
            altered = raw(x)
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.invoke(b, gb1_result_bytes=altered, expected_gb1_sha256=sha(altered))

    def test_malformed_source_reference_not_silently_dropped(self):
        x = ledger()
        del x["investigations"]["dossiers"]["venue"][-1]["findings"][0]["scope"]
        with self.assertRaises(ValueError):
            self.invoke(raw(x))

    def test_cli_reads_exact_case_without_manual_scope(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess
        import sys
        b = raw(ledger())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, output = root / "ledger.json", root / "out.json"
            source.write_bytes(b)
            run = subprocess.run([sys.executable, e.__file__, "--ledger", str(source),
                "--ledger-sha256", sha(b), "--candidate", "venue", "--output", str(output)],
                capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            result = json.loads(output.read_text())
            self.assertEqual(result["candidate"], "venue")
            self.assertEqual(result["history_count"], 2)
            self.assertFalse(result["execution_authorized"])

    def test_cli_cannot_overwrite_retained_ledger(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess
        import sys
        b = raw(ledger())
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "ledger.json"
            source.write_bytes(b)
            alias = Path(tmp) / "alias.json"
            alias.hardlink_to(source)
            run = subprocess.run([sys.executable, e.__file__, "--ledger", str(source),
                "--ledger-sha256", sha(b), "--candidate", "venue", "--output", str(alias)],
                capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0, "must reject output alias of retained ledger")
            self.assertEqual(source.read_bytes(), b)
