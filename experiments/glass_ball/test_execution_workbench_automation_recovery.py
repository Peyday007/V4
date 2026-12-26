"""Explicit simulated reconciliation, never actual receipt or provider recovery."""
import tempfile
import unittest
from pathlib import Path
from execution_intelligence import _fingerprint
from execution_workbench_automation import rehearse,rehearse_persisted,PROTOCOL
from execution_workbench_automation_benchmark import _fixture,CASES

class Recovery(unittest.TestCase):
    def setUp(self):
        self.args,self.b,bs,_,_=_fixture(CASES[1])
        self.ambiguous=next(e for batch in bs for e in batch if e["fixture_effect"]=="AMBIGUOUS")
    def scenario(self,*events):
        return dict(protocol=PROTOCOL,blueprint_fingerprint=self.b["blueprint_fingerprint"],events=list(events))
    def recovery(self,outcome):
        e=self.ambiguous
        return dict(event_id="fixture_resolution",request_id=e["request_id"],operator_id=e["operator_id"],
            unit_id=e["unit_id"],alternative_id=e["alternative_id"],
            fixture_resolution=dict(ambiguous_event_id=e["event_id"],ambiguous_event_fingerprint=_fingerprint(e),
                                  outcome=outcome))
    def attempt(self,eid,**changes):
        return dict(self.ambiguous,event_id=eid,fixture_effect="ACKNOWLEDGED",**changes)
    def test_simulated_confirmed_effect_no_repeat(self):
        r=rehearse(*self.args,self.scenario(self.ambiguous,self.recovery("ACKNOWLEDGED"),self.attempt("fixture_after")))
        self.assertEqual([x["status"] for x in r["trace"]],
            ["FIXTURE_AMBIGUOUS","FIXTURE_RECONCILED_ACKNOWLEDGED","ALREADY_ACKNOWLEDGED"])
        self.assertEqual(r["fixture_attempts"],1)
        self.assertEqual(r["pending_ambiguous_request_ids"],[])
        self.assertFalse(r["execution_authorized"])
    def test_simulated_no_effect_requires_fresh_gates_and_bounded_retry_after_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.sqlite"
            initial=rehearse_persisted(p,*self.args,self.scenario(self.ambiguous),initialize=True)
            self.assertEqual(initial["pending_ambiguous_request_ids"],[self.ambiguous["request_id"]])
            resolution=self.recovery("NO_EFFECT")
            hold=dict(self.attempt("fixture_hold"),gates=dict(self.ambiguous["gates"],owner_action="UNKNOWN"))
            r=rehearse_persisted(p,*self.args,self.scenario(resolution,hold))
            self.assertEqual([x["status"] for x in r["trace"]],["FIXTURE_RECONCILED_NO_EFFECT","GATE_HOLD"])
            self.assertEqual(r["new_fixture_attempts"],0)
            self.assertEqual(r["pending_ambiguous_request_ids"],[])
            r=rehearse_persisted(p,*self.args,self.scenario(resolution,self.attempt("fixture_retry"),self.attempt("fixture_repeat")))
            self.assertEqual([x["status"] for x in r["trace"]],["EXACT_EVENT_REPLAY","FIXTURE_ACKNOWLEDGED","ALREADY_ACKNOWLEDGED"])
            self.assertEqual(r["new_fixture_attempts"],1)
            self.assertFalse(r["execution_authorized"])
    def test_bad_resolution_cannot_close_or_change_an_attempt(self):
        valid=self.recovery("NO_EFFECT")
        for bad in (dict(valid,unit_id="fixture_other"),
                    dict(valid,fixture_resolution=dict(valid["fixture_resolution"],ambiguous_event_fingerprint="0"*64)),
                    dict(valid,fixture_resolution=dict(valid["fixture_resolution"],outcome="APPROVED"))):
            with self.assertRaises(ValueError):rehearse(*self.args,self.scenario(self.ambiguous,bad))
        with self.assertRaises(ValueError):rehearse(*self.args,self.scenario(valid))
        with self.assertRaises(ValueError):
            rehearse(*self.args,self.scenario(self.ambiguous,valid,dict(self.recovery("ACKNOWLEDGED"),event_id="fixture_conflict")))
        denied=dict(self.ambiguous,gates=dict(self.ambiguous["gates"],owner_action="UNKNOWN"))
        with self.assertRaises(ValueError):rehearse(*self.args,self.scenario(denied,valid))
    def test_cli_exact_replay_and_legacy_protocol_stays_closed(self):
        from execution_workbench_cli import dispatch
        from execution_dry_run import _reduce_fixture
        sc=self.scenario(self.ambiguous,self.recovery("NO_EFFECT"))
        envelope=dict(zip(("request","waves","task_id","criteria","mappings","action"),self.args),
                      operation="rehearse_automation",scenario=sc)
        self.assertEqual(dispatch(envelope),rehearse(*self.args,sc))
        with self.assertRaises(ValueError):
            _reduce_fixture(self.b,sc,gates_required=self.b["required_gates"],scenario_protocol=PROTOCOL,
                            trace_protocol="legacy_control",cross_hold="LEGACY_HOLD")
    def test_pending_recovery_worklist_binds_original_event_across_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.sqlite"
            first=rehearse_persisted(p,*self.args,self.scenario(self.ambiguous),initialize=True)
            work=first["pending_ambiguous_reviews"]
            self.assertEqual(len(work),1)
            row=work[0];e=self.ambiguous
            self.assertEqual(row["request_id"],e["request_id"])
            self.assertEqual(row["ambiguous_event_id"],e["event_id"])
            self.assertEqual(row["ambiguous_event_fingerprint"],_fingerprint(e))
            self.assertEqual(row["attempts"],1)
            self.assertEqual(row["allowed_simulated_outcomes"],["ACKNOWLEDGED","NO_EFFECT"])
            self.assertIsNone(row["selected_outcome"])
            self.assertFalse(row["execution_authorized"])
            # No reconstruction from arbitrary incoming trace. A restart
            # with zero new events retains exact outstanding review work.
            resumed=rehearse_persisted(p,*self.args,self.scenario())
            self.assertEqual(resumed["trace"],[])
            self.assertEqual(resumed["pending_ambiguous_reviews"],work)
            resolution=self.recovery("NO_EFFECT")
            done=rehearse_persisted(p,*self.args,self.scenario(resolution))
            self.assertEqual(done["pending_ambiguous_reviews"],[])
            self.assertEqual(done["pending_ambiguous_request_ids"],[])
            self.assertFalse(done["execution_authorized"])
    def test_worklist_preserves_which_ambiguous_attempt_is_current(self):
        retry=dict(self.ambiguous,event_id="fixture_second_ambiguous")
        r=rehearse(*self.args,self.scenario(self.ambiguous,self.recovery("NO_EFFECT"),retry))
        row=r["pending_ambiguous_reviews"][0]
        self.assertEqual(row["attempts"],2)
        self.assertEqual(row["ambiguous_event_id"],retry["event_id"])
        self.assertEqual(row["ambiguous_event_fingerprint"],_fingerprint(retry))
        self.assertFalse(row["retry_possible_if_no_effect"])
        self.assertFalse(r["execution_authorized"])
    def test_resolving_one_unit_retains_other_exact_open_review(self):
        other=dict(self.ambiguous,event_id="fixture_another_effect",request_id="fixture_other_request",unit_id="fixture_other_unit")
        r=rehearse(*self.args,self.scenario(self.ambiguous,other,self.recovery("ACKNOWLEDGED")))
        self.assertEqual(r["pending_ambiguous_request_ids"],[other["request_id"]])
        self.assertEqual([row["ambiguous_event_fingerprint"] for row in r["pending_ambiguous_reviews"]],[_fingerprint(other)])
        self.assertEqual(r["fixture_attempts"],2)
        self.assertFalse(r["execution_authorized"])
    def test_invalid_resolution_batch_rolls_back_before_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.sqlite"
            first=rehearse_persisted(p,*self.args,self.scenario(self.ambiguous),initialize=True)
            valid=self.recovery("NO_EFFECT")
            wrong=dict(self.recovery("ACKNOWLEDGED"),event_id="fixture_conflicting")
            with self.assertRaises(ValueError):
                rehearse_persisted(p,*self.args,self.scenario(valid,wrong))
            after=rehearse_persisted(p,*self.args,self.scenario())
            self.assertEqual(after["history_fingerprint"],first["history_fingerprint"])
            self.assertEqual(after["pending_ambiguous_request_ids"],[self.ambiguous["request_id"]])
            held=rehearse_persisted(p,*self.args,self.scenario(self.attempt("fixture_denied_retry")))
            self.assertEqual(held["trace"][0]["status"],"RECONCILIATION_HOLD")
            self.assertEqual(held["new_fixture_attempts"],0)
    def test_second_ambiguous_no_effect_cannot_create_third_attempt(self):
        retry=dict(self.ambiguous,event_id="fixture_retry_ambiguous")
        resolve=dict(self.recovery("NO_EFFECT"),event_id="fixture_second_resolution",
            fixture_resolution=dict(ambiguous_event_id=retry["event_id"],ambiguous_event_fingerprint=_fingerprint(retry),outcome="NO_EFFECT"))
        r=rehearse(*self.args,self.scenario(self.ambiguous,self.recovery("NO_EFFECT"),retry,resolve,self.attempt("fixture_third")))
        self.assertEqual(r["trace"][-1]["status"],"RETRY_LIMIT_HOLD")
        self.assertEqual(r["fixture_attempts"],2)
        self.assertEqual(r["pending_ambiguous_request_ids"],[])

if __name__=="__main__":unittest.main()
