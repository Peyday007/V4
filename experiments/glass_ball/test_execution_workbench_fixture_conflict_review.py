"""Explicit fixture-only review acknowledgment does not change effect ownership."""
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from execution_intelligence import _fingerprint
from execution_workbench_automation import rehearse,rehearse_persisted,inspect_persisted
from test_execution_workbench_fixture_conflict_recovery import fixture,CASES,STATES,KEY

def selection(row,event="fixture_conflict_review_1"):
    return dict(conflict_id=row["conflict_id"],work_fingerprint=row["work_fingerprint"],
        event_id=event,reviewer_id="fixture_reviewer",disposition="KEEP_REJECTED",
        reason="Reviewed exact synthetic rejection; keep existing ownership.")

class ConflictReviewTests(unittest.TestCase):
    def prep(self,args,history,selections):
        from execution_workbench_automation import prepare_fixture_conflict_review
        return prepare_fixture_conflict_review(*args,history,selections)

    def test_four_mechanisms_acknowledge_only_selected_current_conflict(self):
        for case,state in zip(CASES,STATES,strict=True):
            args,b,scenario,rows=fixture(case,state)
            before=rehearse(*args,scenario(rows))
            choose=selection(before[KEY][0])
            p=self.prep(args,scenario(rows),[choose])
            self.assertEqual(p["fixture_attempts"],0)
            self.assertFalse(p["execution_authorized"])
            e=p["review_scenario"]["events"][0]
            result=rehearse(*args,scenario(rows+[e]))
            self.assertEqual(result[KEY],before[KEY][1:])
            self.assertEqual(result["fixture_attempts"],before["fixture_attempts"])
            self.assertEqual(result["current_fixture_recovery_worklist"],before["current_fixture_recovery_worklist"])
            history=result["fixture_conflict_review_history"]
            self.assertEqual(history[0]["reviewed_work"],before[KEY][0])
            self.assertTrue(history[0]["matches_current_conflict"])
            self.assertEqual(result["trace"][-1]["status"],"FIXTURE_CONFLICT_REVIEWED_KEEP_REJECTED")
            self.assertFalse(result["trace"][-1]["fixture_attempted"])
            self.assertFalse(history[0]["execution_authorized"])
            self.assertEqual(result["external_effects"],0)

    def test_changed_owner_reopens_and_stale_review_cannot_be_appended(self):
        args,b,scenario,rows=fixture(CASES[1],"NO_EFFECT")
        before=rehearse(*args,scenario(rows));p=self.prep(args,scenario(rows),[selection(before[KEY][0])])
        e=p["review_scenario"]["events"][0]
        retry=dict(rows[0],event_id="fixture_owner_retry",fixture_effect="ACKNOWLEDGED")
        resumed=rehearse(*args,scenario(rows+[e,retry,e]))
        self.assertEqual(len(resumed[KEY]),3)
        self.assertEqual(resumed[KEY][0]["conflict_id"],before[KEY][0]["conflict_id"])
        self.assertNotEqual(resumed[KEY][0]["work_fingerprint"],before[KEY][0]["work_fingerprint"])
        self.assertFalse(resumed["fixture_conflict_review_history"][0]["matches_current_conflict"])
        self.assertEqual(resumed["trace"][-1]["status"],"EXACT_EVENT_REPLAY")
        changed=rehearse(*args,scenario(rows+[retry]))
        with self.assertRaises(ValueError):self.prep(args,scenario(rows+[retry]),[selection(before[KEY][0])])
        with self.assertRaises(ValueError):rehearse(*args,scenario(rows+[retry,e]))
        newer=self.prep(args,scenario(rows+[e,retry]),[selection(changed[KEY][0],"fixture_review_again")])
        final=rehearse(*args,scenario(rows+[e,retry]+newer["review_scenario"]["events"]))
        self.assertEqual(len(final[KEY]),2)
        self.assertEqual([r["matches_current_conflict"] for r in final["fixture_conflict_review_history"]],[False,True])

    def test_persisted_preview_restart_and_rollback(self):
        from execution_workbench_automation import prepare_persisted_fixture_conflict_review,verify_persisted_transition
        from execution_workbench_cli import dispatch
        args,b,scenario,rows=fixture(CASES[2],"ACKNOWLEDGED")
        env=dict(zip(("request","waves","task_id","criteria","mappings","action"),args))
        with TemporaryDirectory() as d:
            path=Path(d)/"fixture.sqlite"
            first=rehearse_persisted(path,*args,scenario(rows),initialize=True)
            picks=[selection(w,"fixture_review_"+str(i)) for i,w in enumerate(first[KEY])]
            p=prepare_persisted_fixture_conflict_review(path,*args,picks)
            self.assertEqual(p,self.prep(args,scenario(rows),picks))
            self.assertEqual(dispatch(dict(env,operation="prepare_persisted_automation_conflict_review",journal_path=str(path),selections=picks)),p)
            self.assertEqual(dispatch(dict(env,operation="prepare_automation_conflict_review",history=scenario(rows),selections=picks)),p)
            self.assertEqual(inspect_persisted(path,*args)[KEY],first[KEY])
            events=p["review_scenario"]["events"]
            bad=copy.deepcopy(events[1]);bad["fixture_conflict_review"]["work_fingerprint"]="wrong"
            with self.assertRaises(ValueError):rehearse_persisted(path,*args,scenario([events[0],bad]))
            self.assertEqual(inspect_persisted(path,*args)["history_fingerprint"],first["history_fingerprint"])
            final=rehearse_persisted(path,*args,p["review_scenario"])
            self.assertEqual(final[KEY],[])
            self.assertEqual(final["new_fixture_attempts"],0)
            self.assertEqual(final["new_recorded_events"],3)
            after=inspect_persisted(path,*args)
            self.assertEqual(after[KEY],[])
            self.assertEqual(after["fixture_conflict_review_history"],final["fixture_conflict_review_history"])
            replay=rehearse_persisted(path,*args,p["review_scenario"])
            self.assertEqual(replay["new_recorded_events"],0)
            self.assertEqual(replay["new_fixture_attempts"],0)
            recovered=verify_persisted_transition(path,*args,p["review_scenario"],before_event_count=first["recorded_event_count"],before_history_fingerprint=first["history_fingerprint"])
            self.assertEqual(recovered["reconstructed_receipt"],final)
            self.assertFalse(recovered["actual_receipts_authenticated"])

    def test_foreign_mismatched_and_duplicate_review_choices(self):
        args,b,scenario,rows=fixture(CASES[0],"GATE_HOLD")
        before=rehearse(*args,scenario(rows));choice=selection(before[KEY][0])
        for updates in (dict(work_fingerprint="wrong"),dict(conflict_id="wrong"),dict(disposition="REASSIGN"),
                        dict(reviewer_id="real_person"),dict(reason=""),dict(event_id=rows[0]["event_id"])):
            with self.assertRaises(ValueError):self.prep(args,scenario(rows),[dict(choice,**updates)])
        with self.assertRaises(ValueError):self.prep(args,scenario(rows),[choice,dict(choice,event_id="fixture_new")])
        p=self.prep(args,scenario(rows),[choice]);e=p["review_scenario"]["events"][0]
        for k in ("request_id","unit_id","operator_id"):
            with self.assertRaises(ValueError):rehearse(*args,scenario(rows+[dict(e,**{k:"fixture_foreign"})]))
        with self.assertRaises(ValueError):rehearse(*args,scenario(rows+[e,dict(e,event_id="fixture_duplicate_disposition")]))
        with self.assertRaises(ValueError):self.prep(args,scenario(rows+[e]),[dict(choice,event_id="fixture_new")])

    def test_rejected_effect_stays_rejected_after_review(self):
        args,b,scenario,rows=fixture(CASES[0],"ACKNOWLEDGED")
        before=rehearse(*args,scenario(rows));p=self.prep(args,scenario(rows),[selection(before[KEY][1])])
        e=p["review_scenario"]["events"][0]
        new=dict(rows[2],event_id="fixture_new_rejected_effect")
        result=rehearse(*args,scenario(rows+[e,new]))
        self.assertEqual(result["trace"][-1]["status"],"CROSS_ALTERNATIVE_UNIT_REVIEW")
        self.assertEqual(result["fixture_attempts"],1)
        self.assertEqual(len(result[KEY]),3)
        self.assertFalse(result[KEY][-1]["fixture_retry_permitted"])

    def test_cli_journal_sidecars_and_read_only_publication(self):
        from test_execution_workbench_persisted_automation_cli import invoke,envelope
        args,b,scenario,rows=fixture(CASES[0],"ACKNOWLEDGED")
        with TemporaryDirectory() as d:
            root=Path(d);path=root/"fixture.sqlite"
            before=rehearse_persisted(path,*args,scenario(rows),initialize=True)
            original=path.read_bytes()
            command=envelope("prepare_persisted_automation_conflict_review",path,args,selections=[selection(before[KEY][0])])
            for suffix in ("-journal","-wal","-shm"):
                sidecar=Path(str(path)+suffix)
                proc,_,_=invoke(root,"bad"+suffix,command,out=sidecar)
                self.assertNotEqual(proc.returncode,0,proc.stderr)
                self.assertFalse(sidecar.exists())
                self.assertEqual(path.read_bytes(),original)
            proc,prepared,out=invoke(root,"prepare-good",command)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(prepared["fixture_attempts"],0)
            self.assertFalse(prepared["execution_authorized"])

    def test_dual_owner_current_context_and_original_rejection_stay_distinct(self):
        args,b,scenario,rows=fixture(CASES[1],"NO_EFFECT")
        first=rows[0]
        second=dict(first,event_id="fixture_second_owner",request_id="fixture_second_request",
                    unit_id="fixture_second_unit",alternative_id=b["alternatives"][1]["id"],fixture_effect="AMBIGUOUS")
        dual=dict(first,event_id="fixture_dual",unit_id=second["unit_id"],alternative_id=second["alternative_id"])
        prior=[first,second,dual]
        before=rehearse(*args,scenario(prior));work=before[KEY][0]
        self.assertEqual(len(work["owners_at_rejection"]),2)
        review=self.prep(args,scenario(prior),[selection(work)])["review_scenario"]["events"][0]
        resolution={k:v for k,v in second.items() if k not in ("gates","fixture_effect")}
        resolution.update(event_id="fixture_second_resolution",fixture_resolution=dict(
            ambiguous_event_id=second["event_id"],ambiguous_event_fingerprint=_fingerprint(second),outcome="ACKNOWLEDGED"))
        after=rehearse(*args,scenario(prior+[review,resolution,review]))
        reopened=after[KEY][0]
        self.assertEqual(reopened["conflict_id"],work["conflict_id"])
        self.assertEqual(reopened["owners_at_rejection"],work["owners_at_rejection"])
        self.assertEqual(reopened["current_owner_context"][0],work["current_owner_context"][0])
        self.assertNotEqual(reopened["current_owner_context"][1],work["current_owner_context"][1])
        self.assertFalse(after["fixture_conflict_review_history"][0]["matches_current_conflict"])
        self.assertEqual(after["fixture_attempts"],2)
        self.assertEqual(after["trace"][-1]["status"],"EXACT_EVENT_REPLAY")
