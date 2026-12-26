"""Prepare explicit synthetic recovery events, with no effects or journal writes."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from execution_intelligence import _fingerprint
from execution_workbench_automation import rehearse, rehearse_persisted, PROTOCOL
from execution_workbench_automation_benchmark import CASES, _fixture
from execution_workbench_cli import dispatch

class ResolutionPreparation(unittest.TestCase):
    def setUp(self):
        self.args,self.b,bs,_,_=_fixture(CASES[0])
        self.e=dict(bs[0][0],event_id="fixture_ambiguous",fixture_effect="AMBIGUOUS",
            gates=dict.fromkeys(self.b["required_gates"],"FIXTURE_PASS"))
        self.other=dict(self.e,event_id="fixture_other",request_id="fixture_other_request",unit_id="fixture_other_unit")
    def scenario(self,*events):
        return dict(protocol=PROTOCOL,blueprint_fingerprint=self.b["blueprint_fingerprint"],events=list(events))
    def selection(self,e,outcome,new_id):
        return dict(request_id=e["request_id"],ambiguous_event_fingerprint=_fingerprint(e),
                    outcome=outcome,event_id=new_id)
    def prepare(self,history,selections):
        from execution_workbench_automation import prepare_fixture_resolution
        return prepare_fixture_resolution(*self.args,history,selections)
    def test_explicit_selections_bind_source_and_generate_exact_existing_events(self):
        history=self.scenario(self.e,self.other)
        selections=[self.selection(self.e,"NO_EFFECT","fixture_resolve_a"),
                    self.selection(self.other,"ACKNOWLEDGED","fixture_resolve_b")]
        saved=deepcopy((history,selections))
        p=self.prepare(history,selections)
        self.assertEqual((history,selections),saved)
        self.assertEqual(p["history_scenario_fingerprint"],_fingerprint(history))
        self.assertEqual(p["fixture_attempts"],0)
        self.assertFalse(p["execution_authorized"])
        self.assertEqual(p["external_effects"],0)
        events=p["resolution_scenario"]["events"]
        self.assertEqual(len(events),2)
        self.assertEqual(events[0]["fixture_resolution"]["ambiguous_event_id"],self.e["event_id"])
        self.assertEqual(events[1]["unit_id"],self.other["unit_id"])
        r=rehearse(*self.args,self.scenario(*history["events"],*events))
        self.assertEqual(r["pending_ambiguous_reviews"],[])
        self.assertEqual(r["fixture_attempts"],2)
        self.assertEqual([x["status"] for x in r["trace"][-2:]],
                         ["FIXTURE_RECONCILED_NO_EFFECT","FIXTURE_RECONCILED_ACKNOWLEDGED"])
        envelope=dict(zip(("request","waves","task_id","criteria","mappings","action"),self.args),
            operation="prepare_automation_resolution",history=history,selections=selections)
        self.assertEqual(dispatch(envelope),p)
    def test_stale_original_unknown_choice_and_reused_event_refused(self):
        history=self.scenario(self.e,self.other)
        good=self.selection(self.e,"NO_EFFECT","fixture_resolve_a")
        for bad in ([],[dict(good,outcome="APPROVED")],
                    [dict(good,ambiguous_event_fingerprint="0"*64)],
                    [dict(good,request_id="fixture_missing")],
                    [dict(good,event_id=self.e["event_id"])],
                    [good,dict(good,event_id="fixture_dup")],
                    [good,self.selection(self.other,"ACKNOWLEDGED",good["event_id"])]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.prepare(history,bad)
        p=self.prepare(history,[good])
        retry=dict(self.e,event_id="fixture_second_ambiguity")
        changed=self.scenario(self.e,self.other,*p["resolution_scenario"]["events"],retry)
        with self.assertRaises(ValueError):self.prepare(changed,[good])
        exact=self.selection(retry,"NO_EFFECT","fixture_resolve_second")
        q=self.prepare(changed,[exact])
        self.assertEqual(q["resolution_scenario"]["events"][0]["fixture_resolution"]["ambiguous_event_id"],retry["event_id"])
        self.assertEqual(q["remaining_pending_request_ids"],[self.other["request_id"]])
        self.assertFalse(q["execution_authorized"])
    def test_prepared_append_durable_and_stale_after_different_resolution(self):
        history=self.scenario(self.e)
        a=self.prepare(history,[self.selection(self.e,"ACKNOWLEDGED","fixture_prepared")])
        b=self.prepare(history,[self.selection(self.e,"NO_EFFECT","fixture_conflicting")])
        with TemporaryDirectory() as d:
            p=Path(d)/"fixture.sqlite"
            first=rehearse_persisted(p,*self.args,history,initialize=True)
            unchanged=rehearse_persisted(p,*self.args,self.scenario())
            self.assertEqual(first["history_fingerprint"],unchanged["history_fingerprint"])
            result=rehearse_persisted(p,*self.args,a["resolution_scenario"])
            self.assertEqual(result["new_fixture_attempts"],0)
            self.assertEqual(result["pending_ambiguous_reviews"],[])
            with self.assertRaises(ValueError):
                rehearse_persisted(p,*self.args,b["resolution_scenario"])
            replay=rehearse_persisted(p,*self.args,self.scenario())
            self.assertEqual(replay["history_fingerprint"],result["history_fingerprint"])
            self.assertFalse(replay["execution_authorized"])
    def test_full_pure_history_cannot_be_extended(self):
        with self.assertRaises(ValueError):
            self.prepare(self.scenario(*([self.e]*512)),[self.selection(self.e,"NO_EFFECT","fixture_new")])
    def test_preparation_does_not_release_other_pending_or_allow_retry(self):
        history=self.scenario(self.e,self.other)
        p=self.prepare(history,[self.selection(self.e,"NO_EFFECT","fixture_resolve")])
        self.assertEqual(p["remaining_pending_request_ids"],[self.other["request_id"]])
        self.assertNotIn("gates",p["resolution_scenario"]["events"][0])
        r=rehearse(*self.args,self.scenario(*history["events"],*p["resolution_scenario"]["events"],
            dict(self.e,event_id="fixture_retry_held",gates=dict(self.e["gates"],owner_action="UNKNOWN"))))
        self.assertEqual(r["trace"][-1]["status"],"GATE_HOLD")
        self.assertEqual(r["fixture_attempts"],2)

if __name__=="__main__":unittest.main()
