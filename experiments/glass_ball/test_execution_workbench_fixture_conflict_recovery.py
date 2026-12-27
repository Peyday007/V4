"""Synthetic rejected-intent work, never a retry or an actual action grant."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from execution_intelligence import _fingerprint
from execution_workbench_automation import (PROTOCOL,rehearse,rehearse_persisted,
    prepare_fixture_resolution,prepare_persisted_fixture_resolution)
from execution_workbench_automation_benchmark import CASES,_fixture
from execution_workbench_cli import dispatch

KEY="unadjudicated_fixture_conflict_worklist"
STATES=("ACKNOWLEDGED","NO_EFFECT","AMBIGUOUS","GATE_HOLD")
CONFLICTS=("REQUEST_ID_CONFLICT","CROSS_ALTERNATIVE_UNIT_REVIEW","DUPLICATE_UNIT_HOLD")

def fixture(case, owner_state="ACKNOWLEDGED"):
    args,b,batches,_,_=_fixture(case)
    owner=dict(batches[0][0],gates=dict.fromkeys(b["required_gates"],"FIXTURE_PASS"),
               fixture_effect="ACKNOWLEDGED" if owner_state=="GATE_HOLD" else owner_state)
    if owner_state=="GATE_HOLD":owner["gates"]["owner_action"]="UNKNOWN"
    other=b["alternatives"][1]["id"]
    conflict=dict(owner,event_id="fixture_conflict_request",operator_id="fixture_changed_operator",
                  gates=dict.fromkeys(b["required_gates"],"FIXTURE_PASS"))
    cross=dict(owner,event_id="fixture_conflict_cross",request_id="fixture_cross_request",alternative_id=other)
    duplicate=dict(owner,event_id="fixture_conflict_duplicate",request_id="fixture_duplicate_request")
    def scenario(events):return dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=events)
    return args,b,scenario,[owner,conflict,cross,duplicate]

def project(work):
    return [(w["rejected_event_id"],w["rejection_status"],w["rejected_event_fingerprint"],
             tuple(o["request_id"] for o in w["owners_at_rejection"])) for w in work]

def expected(rows):
    return [(event["event_id"],status,_fingerprint(event),(rows[0]["request_id"],))
            for event,status in zip(rows[1:],CONFLICTS,strict=True)]

class ConflictRecoveryTests(unittest.TestCase):
    def test_four_mechanisms_across_restart_exact_review_work(self):
        for case,state in zip(CASES,STATES,strict=True):
            with self.subTest(case=case[0],state=state):
                args,b,scenario,rows=fixture(case,state)
                pure=rehearse(*args,scenario(rows))
                self.assertEqual(project(pure[KEY]),expected(rows))
                self.assertEqual([r["status"] for r in pure["trace"][1:]],list(CONFLICTS))
                self.assertEqual(pure["fixture_attempts"],0 if state=="GATE_HOLD" else 1)
                for w,event in zip(pure[KEY],rows[1:],strict=True):
                    self.assertEqual(w["rejected_intent"]["request_id"],event["request_id"])
                    self.assertEqual(w["rejected_intent"]["operator_id"],event["operator_id"])
                    self.assertFalse(w["fixture_attempted"])
                    self.assertFalse(w["fixture_retry_permitted"])
                    self.assertFalse(w["execution_authorized"])
                    self.assertEqual(w["owners_at_rejection"][0]["accepted_event"]["event_fingerprint"],_fingerprint(rows[0]))
                    self.assertEqual(w["current_owner_context"],w["owners_at_rejection"])
                    self.assertEqual(w["work_fingerprint"],_fingerprint({k:v for k,v in w.items() if k!="work_fingerprint"}))
                with TemporaryDirectory() as d:
                    path=Path(d)/"conflicts.sqlite"
                    first=rehearse_persisted(path,*args,scenario(rows),initialize=True)
                    reopened=rehearse_persisted(path,*args,scenario([]))
                    self.assertEqual(first[KEY],reopened[KEY])
                    self.assertEqual(reopened[KEY],pure[KEY])
                    self.assertEqual(reopened["trace"],[])
                    self.assertEqual(reopened["new_fixture_attempts"],0)
                    self.assertEqual(reopened["history_fingerprint"],first["history_fingerprint"])
                    replay=rehearse_persisted(path,*args,scenario([rows[1],rows[2],rows[3]]))
                    self.assertEqual(replay[KEY],first[KEY])
                    self.assertEqual(replay["new_recorded_events"],0)
                    self.assertEqual(replay["fixture_attempts"],first["fixture_attempts"])
                    self.assertEqual(reopened["external_effects"],0)

    def test_multiple_owner_roles_and_current_vs_original_context(self):
        args,b,scenario,rows=fixture(CASES[1],"NO_EFFECT")
        second=dict(rows[0],event_id="fixture_second_owner",request_id="fixture_second_request",
                    unit_id="fixture_second_unit",alternative_id=b["alternatives"][1]["id"],fixture_effect="AMBIGUOUS")
        dual=dict(rows[0],event_id="fixture_dual_conflict",unit_id=second["unit_id"],alternative_id=second["alternative_id"])
        newer=dict(rows[0],event_id="fixture_retry_done",fixture_effect="ACKNOWLEDGED")
        result=rehearse(*args,scenario([rows[0],second,dual,newer]));w=result[KEY][0]
        self.assertEqual(w["rejection_status"],"REQUEST_ID_CONFLICT")
        self.assertEqual([o["request_id"] for o in w["owners_at_rejection"]],[rows[0]["request_id"],second["request_id"]])
        self.assertEqual([o["roles"] for o in w["owners_at_rejection"]],[["REQUEST_ID_OWNER"],["UNIT_OWNER"]])
        self.assertEqual(w["owners_at_rejection"][0]["effect"],"NO_EFFECT")
        self.assertEqual(w["current_owner_context"][0]["effect"],"ACKNOWLEDGED")
        self.assertEqual(w["owners_at_rejection"][0]["latest_effect_receipt"]["event_id"],rows[0]["event_id"])
        self.assertEqual(w["current_owner_context"][0]["latest_effect_receipt"]["event_id"],newer["event_id"])
        self.assertEqual(result["fixture_attempts"],3)
        self.assertFalse(w["fixture_retry_permitted"])

    def test_preparation_forecasts_conflicts_without_write_or_effect(self):
        args,b,scenario,rows=fixture(CASES[2],"AMBIGUOUS")
        selection=[dict(request_id=rows[0]["request_id"],ambiguous_event_fingerprint=_fingerprint(rows[0]),
            outcome="NO_EFFECT",event_id="fixture_owner_resolution")]
        expected_preparation=prepare_fixture_resolution(*args,scenario(rows),selection)
        with TemporaryDirectory() as d:
            path=Path(d)/"resolve.sqlite"
            first=rehearse_persisted(path,*args,scenario(rows),initialize=True)
            prep=prepare_persisted_fixture_resolution(path,*args,selection)
            self.assertEqual(prep,expected_preparation)
            self.assertEqual(rehearse_persisted(path,*args,scenario([]))[KEY],first[KEY])
            resolved=rehearse_persisted(path,*args,prep["resolution_scenario"])
            self.assertEqual(prep["remaining_unadjudicated_fixture_conflict_worklist"],resolved[KEY])
            self.assertEqual(project(first[KEY]),project(resolved[KEY]))
            self.assertEqual(resolved[KEY][0]["owners_at_rejection"][0]["effect"],"AMBIGUOUS")
            self.assertEqual(resolved[KEY][0]["current_owner_context"][0]["effect"],"NO_EFFECT")
            self.assertEqual(resolved["new_fixture_attempts"],0)
            self.assertFalse(resolved[KEY][0]["fixture_retry_permitted"])
            self.assertTrue(resolved["current_fixture_recovery_worklist"][0]["fixture_attempt_possible_after_fresh_gates"])

    def test_changed_event_rollback_and_distinct_conflicts(self):
        args,b,scenario,rows=fixture(CASES[3])
        distinct=dict(rows[3],event_id="fixture_distinct_conflict")
        with TemporaryDirectory() as d:
            path=Path(d)/"rollback.sqlite"
            first=rehearse_persisted(path,*args,scenario(rows),initialize=True)
            with self.assertRaises(ValueError):
                rehearse_persisted(path,*args,scenario([distinct,dict(rows[1],fixture_effect="NO_EFFECT")]))
            after=rehearse_persisted(path,*args,scenario([]))
            self.assertEqual(after[KEY],first[KEY]);self.assertEqual(after["history_fingerprint"],first["history_fingerprint"])
            after=rehearse_persisted(path,*args,scenario([distinct]))
            self.assertEqual(len(after[KEY]),4)
            self.assertEqual(after["new_fixture_attempts"],0)
        env=dict(zip(("request","waves","task_id","criteria","mappings","action"),args))
        pure=dispatch(dict(env,operation="rehearse_automation",scenario=scenario(rows+[distinct])))
        self.assertEqual(after[KEY],pure[KEY])
