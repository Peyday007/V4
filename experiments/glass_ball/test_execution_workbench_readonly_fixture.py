"""Synthetic-only exact persisted empty replay: avoid claiming a writer."""
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from execution_workbench_automation import rehearse_persisted
from test_execution_workbench_atomic_fixture_init import CASES,inputs


class ReadOnlyFixtureReplay(unittest.TestCase):
    def test_empty_replay_uses_readonly_sqlite_and_no_writes(self):
        for case in CASES:
            with self.subTest(case=case[0]),TemporaryDirectory() as tmp:
                path=Path(tmp)/"fixture.sqlite"
                args,scenario=inputs(case)
                initialized=rehearse_persisted(path,*args,scenario,initialize=True)
                before=path.read_bytes()
                original=sqlite3.connect
                calls=[];statements=[]
                def connect(filename,*a,**kw):
                    calls.append(filename)
                    conn=original(filename,*a,**kw)
                    conn.set_trace_callback(statements.append)
                    return conn
                with patch("execution_dry_state.sqlite3.connect",side_effect=connect):
                    receipt=rehearse_persisted(path,*args,dict(scenario,events=[]))
                self.assertEqual(receipt["history_fingerprint"],initialized["history_fingerprint"])
                self.assertEqual(receipt["recorded_event_count"],1)
                self.assertEqual(receipt["new_fixture_attempts"],0)
                self.assertEqual(receipt["new_recorded_events"],0)
                self.assertEqual(receipt["trace"],[])
                self.assertFalse(receipt["execution_authorized"])
                self.assertEqual(path.read_bytes(),before)
                self.assertEqual(len(calls),1)
                self.assertTrue(calls[0].endswith("?mode=ro"))
                self.assertNotIn("BEGIN IMMEDIATE",statements)
                self.assertFalse(any(q.lstrip().upper().startswith(("UPDATE","INSERT","DELETE","CREATE","ALTER","DROP")) for q in statements))

    def test_empty_replay_can_read_committed_history_during_another_writer(self):
        for case in CASES:
            with self.subTest(case=case[0]),TemporaryDirectory() as tmp:
                path=Path(tmp)/"fixture.sqlite"
                args,scenario=inputs(case)
                initialized=rehearse_persisted(path,*args,scenario,initialize=True)
                original=sqlite3.connect
                with original(path,isolation_level=None) as writer:
                    writer.execute("BEGIN IMMEDIATE")
                    writer.execute("UPDATE fixture_meta SET event_count=999")
                    def connect(*a,**kw):
                        kw["timeout"]=0
                        return original(*a,**kw)
                    try:
                        with patch("execution_dry_state.sqlite3.connect",side_effect=connect):
                            receipt=rehearse_persisted(path,*args,dict(scenario,events=[]))
                        self.assertEqual(receipt["history_fingerprint"],initialized["history_fingerprint"])
                        self.assertEqual(receipt["recorded_event_count"],1)
                        self.assertEqual(receipt["new_fixture_attempts"],0)
                    finally:
                        writer.rollback()

    def test_empty_replay_still_rejects_mismatched_or_corrupt_history(self):
        args,scenario=inputs(CASES[0])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture.sqlite"
            rehearse_persisted(path,*args,scenario,initialize=True)
            other_args,other=inputs(CASES[1])
            with self.assertRaisesRegex(ValueError,"blueprint mismatch"):
                rehearse_persisted(path,*other_args,dict(other,events=[]))
            with sqlite3.connect(path) as conn:
                conn.execute("UPDATE fixture_meta SET history_digest='corrupt'")
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                rehearse_persisted(path,*args,dict(scenario,events=[]))

    def test_empty_initialize_and_nonempty_append_retain_writer(self):
        args,scenario=inputs(CASES[2])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture.sqlite"
            original=sqlite3.connect
            calls=[];statements=[]
            def connect(filename,*a,**kw):
                calls.append(filename)
                conn=original(filename,*a,**kw)
                conn.set_trace_callback(statements.append)
                return conn
            with patch("execution_dry_state.sqlite3.connect",side_effect=connect):
                empty=rehearse_persisted(path,*args,dict(scenario,events=[]),initialize=True)
                added=rehearse_persisted(path,*args,scenario)
            self.assertEqual(empty["recorded_event_count"],0)
            self.assertEqual(added["recorded_event_count"],1)
            self.assertTrue(all(uri.endswith("?mode=rw") for uri in calls))
            self.assertEqual(statements.count("BEGIN IMMEDIATE"),2)
            self.assertTrue(any(q.startswith("INSERT INTO fixture_events") for q in statements))


if __name__=="__main__":unittest.main()
