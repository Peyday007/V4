"""Real local SQLite fixture journal; no commercial operations or receipts."""
import copy
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import tempfile
from pathlib import Path
import threading
import unittest

import test_execution_dry_run as fixture_tests
from test_execution_intake import sha
try:
    import execution_dry_state as state
except ImportError:
    state = None


class DurableReferralFixture(unittest.TestCase):
    def setUp(self):
        self.fx = fixture_tests.ReferralDryRun()
        self.fx.setUp()
        self.p = self.fx.plan()
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name) / "fixture.sqlite"

    def run_events(self, events, *, initialize=False, at=None, path=None, blueprint=None):
        self.assertIsNotNone(state, "durable local rehearsal state missing")
        return state.rehearse_persisted(path or self.path, self.fx.b, "venue", self.fx.case,
            expected_ledger_sha256=sha(self.fx.b), as_of=at or self.fx.at,
            scenario={"protocol":"goal5_referral_fixture_v1",
                      "blueprint_fingerprint":blueprint or self.p["blueprint_fingerprint"],
                      "events":events}, initialize=initialize)

    def test_restart_acknowledgement_and_exact_replay_are_inert(self):
        a = self.fx.event(1)
        first = self.run_events([a], initialize=True)
        self.assertEqual(first["new_fixture_attempts"],1)
        restored = self.run_events([a, self.fx.event(2,request="different"), self.fx.event(3)])
        self.assertEqual([r["status"] for r in restored["trace"]],
                         ["EXACT_EVENT_REPLAY","DUPLICATE_UNIT_HOLD","ALREADY_ACKNOWLEDGED"])
        self.assertEqual(restored["new_fixture_attempts"],0)
        self.assertEqual(restored["fixture_attempts"],1)
        self.assertEqual(restored["recorded_event_count"],3)
        self.assertFalse(restored["execution_authorized"])
        self.assertEqual(restored["external_effects"],0)
        self.assertIsNone(restored["actual_cleared_cash"])

    def test_persisted_ambiguity_survives_empty_read_and_cross_program_retry(self):
        a = self.fx.event(1,effect="AMBIGUOUS")
        self.run_events([a], initialize=True)
        result = self.run_events([])
        self.assertEqual(result["pending_ambiguous_request_ids"],["fixture_request"])
        out = self.run_events([a,self.fx.event(2),self.fx.event(3,alt="new",request="different")])
        self.assertEqual([r["status"] for r in out["trace"]],
                         ["EXACT_EVENT_REPLAY","RECONCILIATION_HOLD","CROSS_PROGRAM_UNIT_REVIEW"])
        self.assertTrue(out["trace"][0]["human_review_required"])
        self.assertEqual(out["pending_ambiguous_request_ids"],["fixture_request"])
        self.assertEqual(out["historical_review_event_ids"],["fixture_event_1","fixture_event_2","fixture_event_3"])
        self.assertEqual(out["new_fixture_attempts"],0)

    def test_retry_cap_and_proof_rechecked_after_restart(self):
        self.run_events([self.fx.event(1,effect="NO_EFFECT")],initialize=True)
        held = self.run_events([self.fx.event(2,current_terms="UNKNOWN")])
        self.assertEqual(held["trace"][0]["status"],"GATE_HOLD")
        retry = self.run_events([self.fx.event(3,effect="NO_EFFECT")])
        self.assertEqual(retry["new_fixture_attempts"],1)
        final = self.run_events([self.fx.event(4)])
        self.assertEqual(final["trace"][0]["status"],"RETRY_LIMIT_HOLD")
        self.assertEqual(final["fixture_attempts"],2)
        self.assertEqual(final["new_fixture_attempts"],0)

    def test_concurrent_distinct_claims_have_one_fixture_attempt(self):
        self.run_events([],initialize=True)
        gate = threading.Barrier(2)
        def claim(i):
            gate.wait(timeout=10)
            return self.run_events([self.fx.event(i,request="request_"+str(i))])
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(claim,(1,2)))
        self.assertEqual(sorted(x["trace"][0]["status"] for x in outcomes),
                         ["DUPLICATE_UNIT_HOLD","FIXTURE_ACKNOWLEDGED"])
        self.assertEqual(sum(x["new_fixture_attempts"] for x in outcomes),1)
        persisted = self.run_events([])
        self.assertEqual(persisted["fixture_attempts"],1)
        self.assertEqual(persisted["recorded_event_count"],2)

    def test_invalid_batch_rolls_back_without_consuming_valid_new_unit(self):
        a = self.fx.event(1)
        self.run_events([a],initialize=True)
        modified = copy.deepcopy(a); modified["fixture_effect"] = "NO_EFFECT"
        new = self.fx.event(2,unit="b",request="b")
        with self.assertRaises(ValueError):
            self.run_events([new,modified])
        self.assertEqual(self.run_events([])["recorded_event_count"],1)
        self.assertEqual(self.run_events([new])["new_fixture_attempts"],1)

    def test_missing_state_and_reinitialization_hold_instead_of_reset(self):
        with self.assertRaises((FileNotFoundError,ValueError)):
            self.run_events([])
        self.assertFalse(self.path.exists())
        self.run_events([self.fx.event(1)],initialize=True)
        with self.assertRaises((FileExistsError,ValueError)):
            self.run_events([],initialize=True)
        self.assertEqual(self.run_events([])["fixture_attempts"],1)

    def test_changed_blueprint_cannot_reuse_same_journal(self):
        from execution_dry_run import prepare_dry_run
        self.run_events([self.fx.event(1)],initialize=True)
        at="2026-12-26T01:00:00Z"
        p=prepare_dry_run(self.fx.b,"venue",self.fx.case,
                          expected_ledger_sha256=sha(self.fx.b),as_of=at)
        with self.assertRaises(ValueError):
            self.run_events([self.fx.event(2)],at=at,blueprint=p["blueprint_fingerprint"])
        self.assertEqual(self.run_events([])["fixture_attempts"],1)

    def test_truncated_journal_refuses_instead_of_reopening_unit(self):
        self.run_events([self.fx.event(1)],initialize=True)
        with sqlite3.connect(self.path) as conn:
            conn.execute("DELETE FROM fixture_events")
        with self.assertRaises(ValueError):
            self.run_events([self.fx.event(2)])

    def test_foreign_database_refused_without_schema_or_data_change(self):
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE unrelated (x INTEGER)")
            c.execute("INSERT INTO unrelated VALUES (42)")
        with self.assertRaises(ValueError):
            self.run_events([])
        with sqlite3.connect(self.path) as c:
            self.assertEqual(c.execute("SELECT x FROM unrelated").fetchall(),[(42,)])
            self.assertEqual(c.execute("SELECT name FROM sqlite_master").fetchall(),[("unrelated",)])
