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


class AttemptPreparation(unittest.TestCase):
    def setup_case(self,case):
        args,b,bs,_,_=_fixture(case)
        gate=dict.fromkeys(b["required_gates"],"FIXTURE_PASS")
        held=dict(bs[0][0],event_id="fixture_held",gates=dict(gate,owner_action="UNKNOWN"),fixture_effect="ACKNOWLEDGED")
        scenario=lambda *events:dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=list(events))
        work=rehearse(*args,scenario(held))["current_fixture_recovery_worklist"][0]
        selection=dict(request_id=held["request_id"],work_fingerprint=work["work_fingerprint"],event_id="fixture_intended_first",gates=gate,fixture_effect="ACKNOWLEDGED")
        manual=dict(held,event_id=selection["event_id"],gates=gate,fixture_effect=selection["fixture_effect"])
        return args,scenario,held,selection,manual
    def test_exact_preparation_native_parity_and_stale_first_attempt_rejected(self):
        import execution_workbench_automation as a
        for case in CASES:
            with self.subTest(fixture=case[0]), TemporaryDirectory() as tmp:
                args,s,held,choice,manual=self.setup_case(case)
                path=Path(tmp)/"protected.sqlite";reference=Path(tmp)/"manual.sqlite"
                initial=rehearse_persisted(path,*args,s(held),initialize=True)
                rehearse_persisted(reference,*args,s(held),initialize=True)
                prior=path.read_bytes()
                out=a.prepare_persisted_fixture_attempts(path,*args,[choice])
                self.assertEqual(out,a.prepare_fixture_attempts(*args,s(held),[choice]))
                self.assertEqual(out["attempt_scenario"],s(manual))
                self.assertEqual(out["before_history_fingerprint"],initial["history_fingerprint"])
                self.assertEqual(out["before_event_count"],1)
                self.assertEqual(out["preview_trace"][0]["fixture_attempt_number"],1)
                self.assertFalse(out["execution_authorized"])
                self.assertEqual(out["fixture_attempts"],0)
                self.assertEqual(path.read_bytes(),prior)
                compare=rehearse_persisted(reference,*args,s(manual))
                committed=a.append_prepared_fixture_attempts(path,*args,out,expected_preparation_fingerprint=out["preparation_fingerprint"])
                self.assertEqual(committed,compare)
                with self.assertRaises(ValueError):a.append_prepared_fixture_attempts(path,*args,out,expected_preparation_fingerprint=out["preparation_fingerprint"])
                # Both journals start from the same exact first-attempt gate hold.
                stale=Path(tmp)/"stale.sqlite";unbound=Path(tmp)/"unbound.sqlite"
                rehearse_persisted(stale,*args,s(held),initialize=True)
                rehearse_persisted(unbound,*args,s(held),initialize=True)
                prior_choice=a.prepare_persisted_fixture_attempts(stale,*args,[choice])
                other=dict(manual,event_id="fixture_intervening",fixture_effect="NO_EFFECT")
                intervened=rehearse_persisted(stale,*args,s(other))
                rehearse_persisted(unbound,*args,s(other))
                unsafe=rehearse_persisted(unbound,*args,s(manual))
                self.assertEqual(unsafe["trace"][0]["fixture_attempt_number"],2)
                prior=stale.read_bytes()
                with self.assertRaises(ValueError):a.append_prepared_fixture_attempts(stale,*args,prior_choice,expected_preparation_fingerprint=prior_choice["preparation_fingerprint"])
                self.assertEqual(stale.read_bytes(),prior)
                retry=intervened["current_fixture_recovery_worklist"][0]
                exact=dict(choice,work_fingerprint=retry["work_fingerprint"],event_id="fixture_explicit_retry")
                fresh=a.prepare_persisted_fixture_attempts(stale,*args,[exact])
                self.assertEqual(fresh["preview_trace"][0]["fixture_attempt_number"],2)
                self.assertEqual(a.append_prepared_fixture_attempts(stale,*args,fresh,expected_preparation_fingerprint=fresh["preparation_fingerprint"])["new_fixture_attempts"],1)
    def test_transactional_compare_and_swap_catches_between_read_and_write(self):
        import execution_workbench_automation as a
        from unittest.mock import patch
        args,s,held,choice,manual=self.setup_case(CASES[0])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture.sqlite"
            rehearse_persisted(path,*args,s(held),initialize=True)
            out=a.prepare_persisted_fixture_attempts(path,*args,[choice])
            original=a._persist_generic
            committed=[]
            def interleave(p,b,scenario,**kw):
                committed.append(original(p,b,s(dict(manual,event_id="fixture_other_first",fixture_effect="NO_EFFECT"))))
                return original(p,b,scenario,**kw)
            with patch.object(a,"_persist_generic",side_effect=interleave):
                with self.assertRaises(ValueError):a.append_prepared_fixture_attempts(path,*args,out,expected_preparation_fingerprint=out["preparation_fingerprint"])
            state=a.inspect_persisted(path,*args)
            self.assertEqual(state["history_fingerprint"],committed[0]["history_fingerprint"])
            self.assertEqual(state["recorded_event_count"],2)
            self.assertEqual(state["fixture_attempts"],1)
    def test_gate_and_identity_refusals_and_cli_recovery(self):
        import execution_workbench_automation as a
        from test_execution_workbench_persisted_automation_cli import envelope,invoke
        args,s,held,choice,manual=self.setup_case(CASES[1])
        for bad in ([],[dict(choice,work_fingerprint="0"*64)],[dict(choice,event_id=held["event_id"])],
                    [dict(choice,request_id="fixture_other")],[choice,choice],
                    [dict(choice,gates={})],[dict(choice,gates=dict(choice["gates"],owner_action="AUTHENTICATED"))],
                    [dict(choice,fixture_effect="ACTUAL")]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):a.prepare_fixture_attempts(*args,s(held),bad)
        denied=dict(choice,gates=dict(choice["gates"],owner_action="FIXTURE_DENIED"))
        self.assertEqual(a.prepare_fixture_attempts(*args,s(held),[denied])["preview_trace"][0]["status"],"GATE_HOLD")
        ambiguous=dict(manual,fixture_effect="AMBIGUOUS")
        with self.assertRaises(ValueError):a.prepare_fixture_attempts(*args,s(held,ambiguous),[choice])
        with TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"fixture.sqlite"
            rehearse_persisted(path,*args,s(held),initialize=True)
            before=path.read_bytes()
            cmd=envelope("prepare_persisted_automation_attempts",path,args,selections=[choice])
            proc,out,receipt=invoke(root,"prepare",cmd)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(receipt.stat().st_mode&0o777,0o600)
            self.assertEqual(path.read_bytes(),before)
            mut=dict(out,preview_trace=[])
            append=envelope("append_prepared_automation_attempts",path,args,preparation=out,expected_preparation_fingerprint=out["preparation_fingerprint"])
            for name,bad in (("wrong-pin",dict(append,expected_preparation_fingerprint="0"*64)),("changed",dict(append,preparation=mut))):
                proc,_,_=invoke(root,name,bad)
                self.assertNotEqual(proc.returncode,0,proc.stderr);self.assertEqual(path.read_bytes(),before)
            proc,_,lost=invoke(root,"lost",append,crash=True)
            self.assertEqual(proc.returncode,37,proc.stderr);self.assertFalse(lost.exists())
            after=path.read_bytes()
            proc,_,_=invoke(root,"stale",append)
            self.assertNotEqual(proc.returncode,0,proc.stderr);self.assertEqual(path.read_bytes(),after)
            verify=envelope("verify_automation_journal_transition",path,args,scenario=out["attempt_scenario"],before_event_count=out["before_event_count"],before_history_fingerprint=out["before_history_fingerprint"])
            proc,recovered,_=invoke(root,"verify",verify)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(recovered["status"],"MATCHED_RETAINED_FIXTURE_TRANSITION")
            self.assertEqual(recovered["reconstructed_receipt"]["new_fixture_attempts"],1)
            self.assertEqual(path.read_bytes(),after)
if __name__=="__main__":unittest.main()
