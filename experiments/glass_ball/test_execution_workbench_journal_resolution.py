"""Exact local synthetic journal preparation, read-only and fail-closed."""
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from execution_intelligence import _fingerprint
from execution_workbench_automation import rehearse_persisted, PROTOCOL, prepare_fixture_resolution
from execution_workbench_automation_benchmark import CASES, _fixture
from execution_workbench_cli import dispatch

class JournalResolution(unittest.TestCase):
    def setUp(self):
        self.args,self.b,bs,_,_=_fixture(CASES[0])
        self.e=dict(bs[0][0],event_id="fixture_ambiguous",fixture_effect="AMBIGUOUS",
            gates=dict.fromkeys(self.b["required_gates"],"FIXTURE_PASS"))
        self.choice=dict(request_id=self.e["request_id"],ambiguous_event_fingerprint=_fingerprint(self.e),
                         outcome="NO_EFFECT",event_id="fixture_resolution")
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"fixture.sqlite"
        rehearse_persisted(self.path,*self.args,self.scenario(self.e),initialize=True)
    def scenario(self,*events):
        return dict(protocol=PROTOCOL,blueprint_fingerprint=self.b["blueprint_fingerprint"],events=list(events))
    def prepare(self,path=None,args=None,choices=None):
        from execution_workbench_automation import prepare_persisted_fixture_resolution
        return prepare_persisted_fixture_resolution(path or self.path,*(args or self.args),
                                                   [self.choice] if choices is None else choices)
    def test_identical_exact_append_no_journal_mutation_and_cli(self):
        raw=self.path.read_bytes()
        p=self.prepare()
        self.assertEqual(p,prepare_fixture_resolution(*self.args,self.scenario(self.e),[self.choice]))
        self.assertEqual(self.path.read_bytes(),raw)
        envelope=dict(zip(("request","waves","task_id","criteria","mappings","action"),self.args),
                      operation="prepare_persisted_automation_resolution",journal_path=str(self.path),selections=[self.choice])
        self.assertEqual(dispatch(envelope),p)
        self.assertEqual(self.path.read_bytes(),raw)
        out=rehearse_persisted(self.path,*self.args,p["resolution_scenario"])
        self.assertEqual(out["new_fixture_attempts"],0)
        self.assertEqual(out["pending_ambiguous_reviews"],[])
        self.assertFalse(out["execution_authorized"])
    def test_stale_then_retry_second_ambiguity_and_changed_blueprint(self):
        a=self.prepare()
        out=rehearse_persisted(self.path,*self.args,a["resolution_scenario"])
        conflicting=dict(self.choice,event_id="fixture_conflict",outcome="ACKNOWLEDGED")
        with self.assertRaises(ValueError):self.prepare(choices=[conflicting])
        second=dict(self.e,event_id="fixture_second")
        rehearse_persisted(self.path,*self.args,self.scenario(second))
        raw=self.path.read_bytes()
        with self.assertRaises(ValueError):self.prepare()
        p=self.prepare(choices=[dict(self.choice,event_id="fixture_second_resolve",
                                     ambiguous_event_fingerprint=_fingerprint(second))])
        self.assertEqual(p["resolution_scenario"]["events"][0]["fixture_resolution"]["ambiguous_event_id"],"fixture_second")
        args2=list(self.args);args2[-1]=dict(args2[-1],name="different synthetic effect")
        with self.assertRaises(ValueError):self.prepare(args=args2)
        self.assertEqual(self.path.read_bytes(),raw)
    def test_missing_symlink_and_corruption_refused_without_mutation(self):
        missing=self.path.with_name("missing.sqlite")
        with self.assertRaises(FileNotFoundError):self.prepare(path=missing)
        self.assertFalse(missing.exists())
        link=self.path.with_name("link.sqlite");link.symlink_to(self.path)
        with self.assertRaises(ValueError):self.prepare(path=link)
        with sqlite3.connect(self.path) as c:c.execute("UPDATE fixture_meta SET history_digest=?",("0"*64,))
        corrupt=self.path.read_bytes()
        with self.assertRaises(ValueError):self.prepare()
        self.assertEqual(self.path.read_bytes(),corrupt)
    def test_actual_durable_bound_and_scope(self):
        events=[dict(self.e,event_id="fixture_fill_"+str(i),
            request_id="fixture_request_"+str(i),unit_id="fixture_unit_"+str(i),
            gates=dict(self.e["gates"],owner_action="UNKNOWN")) for i in range(511)]
        rehearse_persisted(self.path,*self.args,self.scenario(*events))
        raw=self.path.read_bytes()
        with self.assertRaises(ValueError):self.prepare()
        self.assertEqual(self.path.read_bytes(),raw)
        out=rehearse_persisted(self.path,*self.args,self.scenario())
        self.assertEqual(out["recorded_event_count"],512)
        self.assertEqual(out["pending_ambiguous_request_ids"],[self.e["request_id"]])
if __name__=="__main__":unittest.main()
