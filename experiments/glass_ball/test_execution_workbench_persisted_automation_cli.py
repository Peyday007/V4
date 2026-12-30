"""Local subprocess proofs for exact synthetic automation journal recovery."""
import hashlib
import json
from pathlib import Path
import os
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from test_execution_workbench_atomic_fixture_init import CASES, inputs

CLI = Path(__file__).with_name("execution_workbench_cli.py").resolve()
KEYS = ("request", "waves", "task_id", "criteria", "mappings", "action")


def envelope(op, path, args, **extra):
    return dict(operation=op, journal_path=str(path), **dict(zip(KEYS, args)), **extra)


def invoke(root, name, command, *, crash=False, out=None):
    source = root / (name + ".json")
    output = out if out is not None else root / (name + ".out")
    raw = json.dumps(command, allow_nan=False).encode()
    source.write_bytes(raw)
    cmd = [sys.executable, str(CLI)]
    if crash:
        # Real process abort after the existing transaction returns a result,
        # before the command can publish its receipt. No provider or live effect.
        cmd = [sys.executable, "-c",
               "import os, execution_workbench_cli as cli; original=cli.dispatch\n"
               "def stop_after_commit(envelope):\n"
               "    original(envelope); os._exit(37)\n"
               "cli.dispatch=stop_after_commit\n"
               "cli.main()"]
    proc = subprocess.run(cmd + ["--input", str(source), "--sha256", hashlib.sha256(raw).hexdigest(),
                                 "--output", str(output)], cwd=CLI.parent,
                          capture_output=True, text=True, timeout=30)
    receipt = json.loads(output.read_text())["result"] if proc.returncode == 0 else None
    return proc, receipt, output


class PersistedAutomationCLI(unittest.TestCase):
    def test_lost_receipt_recovery_across_distinct_mechanisms(self):
        for case in CASES:
            with self.subTest(case=case[0]), TemporaryDirectory() as tmp:
                root = Path(tmp)
                journal = root / "state.sqlite"
                args, scenario = inputs(case)
                init = envelope("initialize_automation_journal", journal, args, scenario=scenario)
                proc, _, lost = invoke(root, "init", init, crash=True)
                self.assertEqual(proc.returncode, 37, proc.stderr)
                self.assertTrue(journal.is_file())
                self.assertFalse(lost.exists())
                inspect = envelope("inspect_automation_journal", journal, args)
                proc, state, output = invoke(root, "inspect", inspect)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(state["recorded_event_count"], 1)
                self.assertEqual(state["new_fixture_attempts"], 0)
                self.assertFalse(state["execution_authorized"])
                if os.name == "posix":
                    self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
                append = envelope("append_automation_journal", journal, args, scenario=scenario)
                proc, replay, _ = invoke(root, "retry", append)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(replay["trace"][0]["status"], "EXACT_EVENT_REPLAY")
                self.assertEqual(replay["new_fixture_attempts"], 0)
                self.assertEqual(replay["history_fingerprint"], state["history_fingerprint"])
                self.assertEqual(replay["external_effects"], 0)

                new = dict(scenario["events"][0], event_id="fixture_e2", request_id="fixture_r2",
                           unit_id="fixture_u2", fixture_effect="AMBIGUOUS")
                next_batch = envelope("append_automation_journal", journal, args,
                                      scenario=dict(scenario, events=[new]))
                proc, _, lost = invoke(root, "append", next_batch, crash=True)
                self.assertEqual(proc.returncode, 37, proc.stderr)
                self.assertFalse(lost.exists())
                proc, recovered, _ = invoke(root, "recover", inspect)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(recovered["recorded_event_count"], 2)
                self.assertEqual(recovered["pending_ambiguous_request_ids"], ["fixture_r2"])
                self.assertEqual(recovered["new_fixture_attempts"], 0)
                proc, replay, _ = invoke(root, "retry-append", next_batch)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(replay["new_fixture_attempts"], 0)
                self.assertEqual(replay["history_fingerprint"], recovered["history_fingerprint"])
                self.assertFalse(replay["execution_authorized"])

    def test_missing_state_output_conflict_and_wrong_scope_do_not_mutate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp); journal = root / "state.sqlite"
            args, sc = inputs(CASES[0]); other, _ = inputs(CASES[1])
            inspect = envelope("inspect_automation_journal", journal, args)
            proc, _, _ = invoke(root, "missing", inspect)
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(journal.exists())
            init = envelope("initialize_automation_journal", journal, args, scenario=sc)
            occupied = root / "occupied"
            occupied.write_text("preserve")
            proc, _, _ = invoke(root, "occupied-input", init, out=occupied)
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(journal.exists())
            self.assertEqual(occupied.read_text(), "preserve")
            proc, _, _ = invoke(root, "alias", init, out=journal)
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(journal.exists())
            for suffix in ("-journal", "-wal", "-shm"):
                sidecar = Path(str(journal) + suffix)
                proc, _, _ = invoke(root, "sidecar" + suffix, init, out=sidecar)
                self.assertNotEqual(proc.returncode, 0, proc.stderr)
                self.assertFalse(sidecar.exists())
                self.assertFalse(journal.exists())
            proc, _, _ = invoke(root, "init", init)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            before = journal.read_bytes()
            # A command envelope itself must not be mistaken for SQLite
            # rollback/WAL/SHM state, even if its digest is exact.
            append = envelope("append_automation_journal", journal, args, scenario=sc)
            for suffix in ("-journal", "-wal", "-shm"):
                source = Path(str(journal) + suffix)
                raw = json.dumps(append).encode()
                source.write_bytes(raw)
                proc = subprocess.run([sys.executable, str(CLI), "--input", str(source),
                    "--sha256", hashlib.sha256(raw).hexdigest(), "--output", str(root / ("input" + suffix))],
                    capture_output=True, text=True, timeout=30)
                self.assertNotEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(source.read_bytes(), raw)
                self.assertEqual(journal.read_bytes(), before)
                source.unlink()
            proc, _, _ = invoke(root, "wrong", envelope("inspect_automation_journal", journal, other))
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(journal.read_bytes(), before)
            proc, _, _ = invoke(root, "reinit", init)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(journal.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
