"""Synthetic-only generic automation journal initialization failure/recovery."""
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
import os
from pathlib import Path
import sqlite3
import stat
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from execution_workbench import build
from execution_workbench_automation import prepare,rehearse_persisted
from test_execution_workbench import request


CASES=(
    ("Synthetic parts inspection","Inspection desk","One assigned inspection","Record inspection"),
    ("Synthetic recurring statement","Accounts team","One assigned statement","Record statement"),
    ("Synthetic equipment schedule","Operations desk","One assigned reservation","Record reservation"),
)


def inputs(case):
    business,buyer,offer,action=case
    req=request(business,buyer,offer)
    req["focus"]["tooling"]=dict(question="Compare explicit operation paths",alternatives=["Manual","Automated"],
                                  decision="Compare fixture effect reliability")
    tid=next(t["task_id"] for t in build(req)["tasks"] if t["lever"]=="tooling")
    criteria=[dict(key="effect",question="Compare effect recovery",matched_basis="One exact assigned unit",
                   decision_consequence="Hold ambiguity")]
    args=(req,[],tid,criteria,[],dict(name=action,eligible_unit="One assigned unit",
          effect_identity="One logical effect per unit",additional_gates=[]))
    b=prepare(*args)
    e=dict(event_id="fixture_e1",request_id="fixture_r1",operator_id="fixture_op",unit_id="fixture_u1",
           alternative_id=b["alternatives"][0]["id"],gates={g:"FIXTURE_PASS" for g in b["required_gates"]},
           fixture_effect="ACKNOWLEDGED")
    return args,dict(protocol="goal5_generic_automation_fixture_v1",blueprint_fingerprint=b["blueprint_fingerprint"],events=[e])


def crash_before_commit(path,args,scenario):
    # A real isolated process abort after creating schema inside transaction,
    # before final journal commit. Never any real external effect.
    with patch("execution_dry_state._load_fixture_history",side_effect=lambda *a:os._exit(23)):
        rehearse_persisted(path,*args,scenario,initialize=True)


class AtomicFixtureInit(unittest.TestCase):
    def test_connect_and_transaction_failure_do_not_poison_final_path(self):
        with TemporaryDirectory() as tmp:
            for i,case in enumerate(CASES):
                args,scenario=inputs(case)
                for mode,symbol in (("connect","execution_dry_state.sqlite3.connect"),
                                    ("transaction","execution_dry_state._load_fixture_history")):
                    with self.subTest(case=case[0],mode=mode):
                        path=Path(tmp)/f"{i}-{mode}.sqlite"
                        with patch(symbol,side_effect=sqlite3.OperationalError("injected fixture I/O failure")):
                            with self.assertRaises(sqlite3.OperationalError):
                                rehearse_persisted(path,*args,scenario,initialize=True)
                        self.assertFalse(path.exists())
                        result=rehearse_persisted(path,*args,scenario,initialize=True)
                        self.assertEqual(result["new_fixture_attempts"],1)
                        self.assertFalse(result["execution_authorized"])
                        self.assertEqual(rehearse_persisted(path,*args,scenario)["new_fixture_attempts"],0)

    def test_final_path_absent_until_complete_transaction_is_ready(self):
        import execution_dry_state as state
        args,scenario=inputs(CASES[0])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.sqlite"
            original=state._load_fixture_history
            def observe(*a,**kw):
                self.assertFalse(path.exists(),"reader must never see half-initialized final path")
                return original(*a,**kw)
            with patch.object(state,"_load_fixture_history",side_effect=observe):
                r=rehearse_persisted(path,*args,scenario,initialize=True)
            self.assertEqual(r["recorded_event_count"],1)
            self.assertEqual(list(Path(tmp).iterdir()),[path])
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)

    @unittest.skipUnless(os.name=="posix","requires isolated fork and local POSIX fixture filesystem")
    def test_process_crash_before_commit_can_retry_same_exact_path(self):
        args,scenario=inputs(CASES[1])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.sqlite"
            process=get_context("fork").Process(target=crash_before_commit,args=(path,args,scenario))
            process.start();process.join(15)
            if process.is_alive():
                process.terminate();process.join();self.fail("fixture crash test failed to terminate")
            self.assertEqual(process.exitcode,23)
            self.assertFalse(path.exists())
            result=rehearse_persisted(path,*args,scenario,initialize=True)
            self.assertEqual(result["recorded_event_count"],1)
            self.assertEqual(result["new_fixture_attempts"],1)
            self.assertEqual(result["external_effects"],0)

    def test_competing_initializers_do_not_clobber_winner(self):
        args,scenario=inputs(CASES[2])
        second={**scenario,"events":[dict(scenario["events"][0],fixture_effect="NO_EFFECT")]}
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.sqlite";barrier=Barrier(2);publish_barrier=Barrier(2)
            original_link=os.link
            def simultaneous_link(source,target):
                publish_barrier.wait(timeout=10)
                return original_link(source,target)
            def attempt(sc):
                barrier.wait(timeout=10)
                try:return sc,rehearse_persisted(path,*args,sc,initialize=True)
                except FileExistsError:return sc,None
            with patch("execution_dry_state.os.link",side_effect=simultaneous_link) as publish:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    out=list(pool.map(attempt,[scenario,second]))
            self.assertEqual(publish.call_count,2)
            winners=[(sc,r) for sc,r in out if r is not None]
            self.assertEqual(len(winners),1)
            sc,result=winners[0]
            state=rehearse_persisted(path,*args,dict(sc,events=[]))
            self.assertEqual(state["history_fingerprint"],result["history_fingerprint"])
            self.assertEqual(state["recorded_event_count"],1)
            self.assertEqual(state["new_fixture_attempts"],0)
            self.assertEqual(list(Path(tmp).iterdir()),[path])
            # Both competitors reached the atomic publication gate, not just
            # an earlier exists check. The loser never replaced the winner.

    def test_failed_no_clobber_publication_retains_no_final_path(self):
        args,scenario=inputs(CASES[0])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.sqlite"
            with patch("execution_dry_state.os.link",side_effect=PermissionError("injected link refusal")):
                with self.assertRaises(PermissionError):
                    rehearse_persisted(path,*args,scenario,initialize=True)
            self.assertFalse(path.exists())
            self.assertEqual(list(Path(tmp).iterdir()),[])
            self.assertEqual(rehearse_persisted(path,*args,scenario,initialize=True)["recorded_event_count"],1)

    def test_failed_directory_sync_after_publication_requires_readback_not_reset(self):
        args,scenario=inputs(CASES[1])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.sqlite"
            with patch("execution_dry_state.os.fsync",side_effect=OSError("injected directory sync failure")):
                with self.assertRaisesRegex(OSError,"inspect exact final journal, never reset"):
                    rehearse_persisted(path,*args,scenario,initialize=True)
            self.assertTrue(path.is_file())
            stored=rehearse_persisted(path,*args,dict(scenario,events=[]))
            self.assertEqual(stored["recorded_event_count"],1)
            self.assertEqual(stored["new_fixture_attempts"],0)
            with self.assertRaises(FileExistsError):
                rehearse_persisted(path,*args,scenario,initialize=True)
            self.assertEqual(rehearse_persisted(path,*args,scenario)["new_fixture_attempts"],0)

    def test_cleanup_failure_after_publication_reports_exact_readback(self):
        args,scenario=inputs(CASES[2])
        for sync_failure in (False,True):
            with self.subTest(sync_failure=sync_failure),TemporaryDirectory() as tmp:
                path=Path(tmp)/"journal.sqlite"
                original_fsync=os.fsync
                def sync(fd):
                    if sync_failure:raise OSError("injected directory sync failure")
                    return original_fsync(fd)
                with patch("execution_dry_state.os.fsync",side_effect=sync),patch(
                    "execution_dry_state.Path.unlink",side_effect=OSError("injected private cleanup failure")):
                    with self.assertRaisesRegex(OSError,"inspect exact final journal, never reset") as err:
                        rehearse_persisted(path,*args,scenario,initialize=True)
                if sync_failure:
                    self.assertEqual(str(err.exception.__cause__),"injected directory sync failure")
                self.assertEqual(rehearse_persisted(path,*args,scenario)["new_fixture_attempts"],0)
                with self.assertRaises(FileExistsError):
                    rehearse_persisted(path,*args,scenario,initialize=True)


    def test_outer_handled_exception_does_not_mask_cleanup_failure(self):
        args,scenario=inputs(CASES[0])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"journal.sqlite"
            try:
                raise RuntimeError("caller recovery context")
            except RuntimeError as outer:
                with patch("execution_dry_state.Path.unlink",side_effect=OSError("injected private cleanup failure")):
                    with self.assertRaisesRegex(OSError,"inspect exact final journal, never reset"):
                        rehearse_persisted(path,*args,scenario,initialize=True)
                self.assertFalse(getattr(outer,"__notes__",[]))
            self.assertEqual(rehearse_persisted(path,*args,scenario)["new_fixture_attempts"],0)


if __name__=="__main__":unittest.main()
