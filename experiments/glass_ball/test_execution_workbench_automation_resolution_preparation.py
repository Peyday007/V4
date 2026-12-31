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

    def test_opt_in_disjoint_history_native_parity_and_recovery(self):
        import execution_workbench_automation as a
        for case in CASES:
            for effect in ("ACKNOWLEDGED","NO_EFFECT","AMBIGUOUS"):
                with self.subTest(case=case[0],effect=effect),TemporaryDirectory() as tmp:
                    args,s,held,choice,manual=self.setup_case(case)
                    other=dict(held,event_id="fixture_other_held",request_id="fixture_other_request",unit_id="fixture_other_unit")
                    history=s(held,other);work=rehearse(*args,history)["current_fixture_recovery_worklist"][1]
                    other_choice=dict(choice,request_id=other["request_id"],work_fingerprint=work["work_fingerprint"],
                                      event_id="fixture_other_first",fixture_effect=effect)
                    path=Path(tmp)/"prepared.sqlite";ref=Path(tmp)/"native.sqlite"
                    rehearse_persisted(path,*args,history,initialize=True)
                    rehearse_persisted(ref,*args,history,initialize=True)
                    pa=a.prepare_persisted_fixture_attempts(path,*args,[other_choice])
                    pb=a.prepare_persisted_fixture_attempts(path,*args,[choice])
                    a.append_prepared_fixture_attempts(path,*args,pa,expected_preparation_fingerprint=pa["preparation_fingerprint"])
                    rehearse_persisted(ref,*args,pa["attempt_scenario"])
                    prior=path.read_bytes()
                    with self.assertRaises(ValueError):a.append_prepared_fixture_attempts(path,*args,pb,expected_preparation_fingerprint=pb["preparation_fingerprint"])
                    self.assertEqual(path.read_bytes(),prior)
                    hold=a.verify_prepared_fixture_attempts(path,*args,pb,expected_preparation_fingerprint=pb["preparation_fingerprint"],allow_disjoint_history=True)
                    self.assertEqual(hold["status"],"HOLD_ORIGINAL_TRANSITION_NOT_MATCHED")
                    self.assertEqual(path.read_bytes(),prior)
                    actual=a.append_prepared_fixture_attempts(path,*args,pb,expected_preparation_fingerprint=pb["preparation_fingerprint"],allow_disjoint_history=True)
                    expected=rehearse_persisted(ref,*args,pb["attempt_scenario"])
                    self.assertEqual(actual,expected)
                    later=dict(manual,event_id="fixture_after",request_id="fixture_after_req",unit_id="fixture_after_unit")
                    rehearse_persisted(path,*args,s(later))
                    final=path.read_bytes()
                    recover=a.verify_prepared_fixture_attempts(path,*args,pb,expected_preparation_fingerprint=pb["preparation_fingerprint"],allow_disjoint_history=True)
                    self.assertEqual(recover["status"],"MATCHED_RETAINED_FIXTURE_TRANSITION")
                    self.assertEqual(recover["native_verification"]["reconstructed_receipt"],expected)
                    self.assertEqual(recover["native_verification"]["before_event_count"],3)
                    self.assertEqual(recover["native_verification"]["later_recorded_events"],1)
                    self.assertEqual(recover["disjoint_intervening_event_count"],1)
                    self.assertFalse(recover["command_occurrence_authenticated"])
                    self.assertEqual(path.read_bytes(),final)
    def test_opt_in_disjoint_refuses_overlaps_and_racing_suffix(self):
        import execution_workbench_automation as a
        from unittest.mock import patch
        args,s,held,choice,manual=self.setup_case(CASES[0])
        other=dict(manual,event_id="fixture_intervening",request_id="fixture_independent_request",unit_id="fixture_independent_unit")
        collisions=(dict(other,request_id=held["request_id"]),dict(other,unit_id=held["unit_id"]),
                    dict(other,event_id=choice["event_id"]),dict(manual,event_id="fixture_changed_work",fixture_effect="NO_EFFECT"))
        for row in collisions:
            with self.subTest(row=row),TemporaryDirectory() as tmp:
                path=Path(tmp)/"fixture.sqlite";rehearse_persisted(path,*args,s(held),initialize=True)
                p=a.prepare_persisted_fixture_attempts(path,*args,[choice])
                rehearse_persisted(path,*args,s(row));prior=path.read_bytes()
                with self.assertRaises(ValueError):a.append_prepared_fixture_attempts(path,*args,p,expected_preparation_fingerprint=p["preparation_fingerprint"],allow_disjoint_history=True)
                proof=a.verify_prepared_fixture_attempts(path,*args,p,expected_preparation_fingerprint=p["preparation_fingerprint"],allow_disjoint_history=True)
                self.assertEqual(proof["status"],"HOLD_ORIGINAL_TRANSITION_NOT_MATCHED")
                self.assertEqual(path.read_bytes(),prior)
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture.sqlite";rehearse_persisted(path,*args,s(held),initialize=True)
            p=a.prepare_persisted_fixture_attempts(path,*args,[choice])
            rehearse_persisted(path,*args,s(other))
            original=a._persist_generic;committed=[]
            def interleave(path,b,scenario,**kw):
                committed.append(original(path,b,s(dict(other,event_id="fixture_second_intervening",request_id="fixture_second_req",unit_id="fixture_second_unit"))))
                return original(path,b,scenario,**kw)
            with patch.object(a,"_persist_generic",side_effect=interleave):
                with self.assertRaises(ValueError):a.append_prepared_fixture_attempts(path,*args,p,expected_preparation_fingerprint=p["preparation_fingerprint"],allow_disjoint_history=True)
            self.assertEqual(a.inspect_persisted(path,*args)["history_fingerprint"],committed[0]["history_fingerprint"])
    def test_disjoint_lost_receipt_cli_exact_recovery(self):
        import execution_workbench_automation as a
        from test_execution_workbench_persisted_automation_cli import envelope,invoke
        args,s,held,choice,manual=self.setup_case(CASES[2])
        with TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"fixture.sqlite"
            rehearse_persisted(path,*args,s(held),initialize=True)
            p=a.prepare_persisted_fixture_attempts(path,*args,[choice])
            other=dict(manual,event_id="fixture_independent",request_id="fixture_independent_req",unit_id="fixture_independent_unit")
            rehearse_persisted(path,*args,s(other))
            append=envelope("append_prepared_automation_attempts",path,args,preparation=p,expected_preparation_fingerprint=p["preparation_fingerprint"],allow_disjoint_history=True)
            prev=path.read_bytes()
            proc,_,_=invoke(root,"invalid-flag",dict(append,allow_disjoint_history=None))
            self.assertNotEqual(proc.returncode,0,proc.stderr);self.assertEqual(path.read_bytes(),prev)
            proc,_,lost=invoke(root,"lost-disjoint",append,crash=True)
            self.assertEqual(proc.returncode,37,proc.stderr);self.assertFalse(lost.exists())
            prior=path.read_bytes()
            proc,_,_=invoke(root,"stale-disjoint",append)
            self.assertNotEqual(proc.returncode,0,proc.stderr);self.assertEqual(path.read_bytes(),prior)
            proof=envelope("verify_prepared_automation_attempts",path,args,preparation=p,expected_preparation_fingerprint=p["preparation_fingerprint"],allow_disjoint_history=True)
            proc,out,receipt=invoke(root,"recover-disjoint",proof)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(out["status"],"MATCHED_RETAINED_FIXTURE_TRANSITION")
            self.assertEqual(out["disjoint_intervening_event_count"],1)
            self.assertEqual(out["native_verification"]["reconstructed_receipt"]["trace"][0]["fixture_attempt_number"],1)
            self.assertEqual(receipt.stat().st_mode&0o777,0o600)
            self.assertEqual(path.read_bytes(),prior)

class ExhaustionReviewPreparation(unittest.TestCase):
    def fixture(self,case):
        args,b,bs,_,_=_fixture(case);gate=dict.fromkeys(b["required_gates"],"FIXTURE_PASS")
        one=dict(bs[0][0],event_id="fixture_first_no_effect",gates=gate,fixture_effect="NO_EFFECT")
        two=dict(one,event_id="fixture_second_no_effect")
        other=dict(one,event_id="fixture_other_ambiguous",request_id="fixture_other_request",unit_id="fixture_other_unit",fixture_effect="AMBIGUOUS")
        conflict=dict(one,event_id="fixture_conflicted",request_id="fixture_rejected_request")
        s=lambda *events:dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=list(events))
        history=s(one,two,other,conflict)
        work=next(w for w in rehearse(*args,history)["current_fixture_recovery_worklist"] if w["status"]=="FIXTURE_RETRY_EXHAUSTED_REVIEW")
        choose=dict(request_id=one["request_id"],work_fingerprint=work["work_fingerprint"],event_id="fixture_review_exhaustion",
            reviewer_id="fixture_reviewer",disposition="KEEP_EXHAUSTED",reason="Synthetic reviewer retained terminal failure; no further attempt")
        return args,s,one,two,other,conflict,history,choose
    def test_four_mechanisms_review_deduplicates_only_terminal_work(self):
        import execution_workbench_automation as a
        for case in CASES:
            with self.subTest(case=case[0]),TemporaryDirectory() as tmp:
                args,s,one,two,other,conflict,history,choice=self.fixture(case);path=Path(tmp)/"fixture.sqlite"
                initial=rehearse_persisted(path,*args,history,initialize=True)
                orig=path.read_bytes()
                prepared=a.prepare_persisted_fixture_exhaustion_review(path,*args,[choice])
                self.assertEqual(prepared,a.prepare_fixture_exhaustion_review(*args,history,[choice]))
                self.assertEqual(prepared["before_history_fingerprint"],initial["history_fingerprint"])
                self.assertEqual(path.read_bytes(),orig)
                scenario=prepared["review_scenario"]
                self.assertEqual(scenario["events"][0]["fixture_exhaustion_review"]["work_fingerprint"],choice["work_fingerprint"])
                receipt=rehearse_persisted(path,*args,scenario)
                self.assertEqual(receipt["new_fixture_attempts"],0)
                self.assertEqual(receipt["fixture_attempts"],initial["fixture_attempts"])
                self.assertEqual(receipt["trace"][0]["status"],"FIXTURE_EXHAUSTION_REVIEWED_KEEP_EXHAUSTED")
                self.assertEqual(receipt["pending_ambiguous_reviews"],initial["pending_ambiguous_reviews"])
                self.assertEqual(receipt["unadjudicated_fixture_conflict_worklist"],initial["unadjudicated_fixture_conflict_worklist"])
                self.assertTrue(receipt["fixture_exhaustion_review_history"][0]["matches_current_exhaustion"])
                for _ in range(4):
                    reread=a.inspect_persisted(path,*args)
                    self.assertFalse(any(w["request_id"]==choice["request_id"] for w in reread["current_fixture_recovery_worklist"]))
                    self.assertEqual(reread["fixture_exhaustion_review_history"],receipt["fixture_exhaustion_review_history"])
                third=dict(two,event_id="fixture_blocked_third",fixture_effect="ACKNOWLEDGED")
                blocked=rehearse_persisted(path,*args,s(third))
                self.assertEqual(blocked["trace"][0]["status"],"RETRY_LIMIT_HOLD")
                self.assertEqual(blocked["new_fixture_attempts"],0)
                self.assertTrue(blocked["fixture_exhaustion_review_history"][0]["matches_current_exhaustion"])
                again=rehearse_persisted(path,*args,scenario)
                self.assertEqual(again["trace"][0]["status"],"EXACT_EVENT_REPLAY")
                self.assertEqual(again["new_recorded_events"],0)
                self.assertEqual(len(again["fixture_exhaustion_review_history"]),1)
                forbidden=dict(scenario["events"][0],event_id="fixture_duplicate_review")
                with self.assertRaises(ValueError):rehearse_persisted(path,*args,s(forbidden))
                changed=dict(third,event_id="fixture_new_gate_observation",gates=dict(third["gates"],owner_action="UNKNOWN"))
                reopened=rehearse_persisted(path,*args,s(changed))
                self.assertEqual(reopened["new_fixture_attempts"],0)
                work=next(w for w in reopened["current_fixture_recovery_worklist"] if w["request_id"]==choice["request_id"])
                self.assertNotEqual(work["work_fingerprint"],choice["work_fingerprint"])
                self.assertFalse(reopened["fixture_exhaustion_review_history"][0]["matches_current_exhaustion"])
                with self.assertRaises(ValueError):rehearse_persisted(path,*args,s(forbidden))
                fresh=dict(choice,event_id="fixture_second_review",work_fingerprint=work["work_fingerprint"])
                newer=a.prepare_persisted_fixture_exhaustion_review(path,*args,[fresh])
                final=rehearse_persisted(path,*args,newer["review_scenario"])
                self.assertEqual([x["matches_current_exhaustion"] for x in final["fixture_exhaustion_review_history"]],[False,True])
                self.assertEqual(final["fixture_attempts"],initial["fixture_attempts"])
                self.assertFalse(final["execution_authorized"])
    def test_wrong_work_stale_and_ineligible_states_refused(self):
        import execution_workbench_automation as a
        args,s,one,two,other,conflict,history,choice=self.fixture(CASES[0])
        for bad in ([],[dict(choice,work_fingerprint="0"*64)],[dict(choice,request_id=other["request_id"])],
                    [dict(choice,event_id=two["event_id"])],[dict(choice,disposition="RETRY")],[dict(choice,reviewer_id="real_person")],
                    [choice,choice]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):a.prepare_fixture_exhaustion_review(*args,history,bad)
        for h in (s(one),s(one,dict(two,fixture_effect="AMBIGUOUS")),s(one,dict(two,fixture_effect="ACKNOWLEDGED")),s(dict(one,gates=dict(one["gates"],owner_action="UNKNOWN")))):
            with self.assertRaises(ValueError):a.prepare_fixture_exhaustion_review(*args,h,[choice])
        prepared=a.prepare_fixture_exhaustion_review(*args,history,[choice])
        event=prepared["review_scenario"]["events"][0]
        for bad in (dict(event,operator_id="fixture_wrong"),dict(event,unit_id="fixture_wrong"),dict(event,alternative_id="fixture_wrong"),
                    dict(event,fixture_exhaustion_review=dict(event["fixture_exhaustion_review"],disposition="ALLOW_RETRY"))):
            with self.assertRaises(ValueError):rehearse(*args,s(*history["events"],bad))
        changed=dict(two,event_id="fixture_changed",gates=dict(two["gates"],owner_action="UNKNOWN"))
        with self.assertRaises(ValueError):rehearse(*args,s(*history["events"],changed,event))
    def test_cli_lost_receipt_verified_and_history_retained(self):
        import execution_workbench_automation as a
        from test_execution_workbench_persisted_automation_cli import envelope,invoke
        args,s,one,two,other,conflict,history,choice=self.fixture(CASES[2])
        with TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"fixture.sqlite"
            rehearse_persisted(path,*args,history,initialize=True)
            original=path.read_bytes()
            cmd=envelope("prepare_persisted_automation_exhaustion_review",path,args,selections=[choice])
            proc,p,output=invoke(root,"prepare-exhaustion",cmd)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(output.stat().st_mode&0o777,0o600)
            append=envelope("append_automation_journal",path,args,scenario=p["review_scenario"])
            proc,_,lost=invoke(root,"lost-review",append,crash=True)
            self.assertEqual(proc.returncode,37,proc.stderr);self.assertFalse(lost.exists())
            after=path.read_bytes()
            verify=envelope("verify_automation_journal_transition",path,args,scenario=p["review_scenario"],before_event_count=p["before_event_count"],before_history_fingerprint=p["before_history_fingerprint"])
            proc,proof,_=invoke(root,"verify-review",verify)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(proof["status"],"MATCHED_RETAINED_FIXTURE_TRANSITION")
            self.assertEqual(proof["reconstructed_receipt"]["new_fixture_attempts"],0)
            self.assertEqual(path.read_bytes(),after)
class UnitWithdrawal(unittest.TestCase):
    def fixture(self,case,initial="NO_EFFECT"):
        args,b,bs,_,_=_fixture(case);gate=dict.fromkeys(b["required_gates"],"FIXTURE_PASS")
        one=dict(bs[0][0],event_id="fixture_initial",gates=gate,fixture_effect=initial)
        if initial=="GATE_HOLD":
            one=dict(one,fixture_effect="ACKNOWLEDGED",gates=dict(gate,not_suppressed="UNKNOWN"))
        stop=dict(event_id="fixture_stop",unit_id=one["unit_id"],
            fixture_unit_withdrawal=dict(operator_id="fixture_reviewer",reason="Synthetic explicit permanent unit withdrawal"))
        later=dict(one,event_id="fixture_later_pass",gates=gate,fixture_effect="ACKNOWLEDGED")
        scenario=lambda *events:dict(protocol=PROTOCOL,blueprint_fingerprint=b["blueprint_fingerprint"],events=list(events))
        return args,scenario,one,stop,later

    def test_withdrawal_dominates_fresh_pass_before_and_after_intent(self):
        import execution_workbench_automation as a
        for case in CASES:
            for initial in ("NO_EFFECT","GATE_HOLD","NO_OWNER"):
                with self.subTest(case=case[0],initial=initial),TemporaryDirectory() as tmp:
                    args,s,one,stop,later=self.fixture(case,"NO_EFFECT" if initial=="NO_OWNER" else initial)
                    path=Path(tmp)/"state.sqlite";prior=[] if initial=="NO_OWNER" else [one]
                    baseline=rehearse_persisted(path,*args,s(*prior),initialize=True)
                    # Ordinary reversible gate behavior is unchanged without withdrawal.
                    self.assertEqual(rehearse(*args,s(*prior,later))["trace"][-1]["status"],"FIXTURE_ACKNOWLEDGED")
                    committed=rehearse_persisted(path,*args,s(stop))
                    self.assertEqual(committed["new_fixture_attempts"],0)
                    self.assertEqual(committed["trace"][0]["status"],"FIXTURE_UNIT_WITHDRAWN")
                    self.assertFalse(committed["current_fixture_recovery_worklist"])
                    self.assertEqual(committed["fixture_unit_withdrawal_history"][0]["unit_id"],one["unit_id"])
                    original=path.read_bytes()
                    self.assertEqual(rehearse_persisted(path,*args,s(stop))["new_recorded_events"],0)
                    self.assertEqual(path.read_bytes(),original)
                    with self.assertRaises(ValueError):rehearse_persisted(path,*args,s(dict(stop,event_id="fixture_duplicate")))
                    with self.assertRaises(ValueError):rehearse_persisted(path,*args,s(dict(stop,fixture_unit_withdrawal=dict(stop["fixture_unit_withdrawal"],reason="Changed"))))
                    with self.assertRaises(ValueError):a.prepare_persisted_fixture_attempts(path,*args,[dict(request_id=one["request_id"],work_fingerprint="0"*64,event_id="fixture_no",gates=later["gates"],fixture_effect="ACKNOWLEDGED")])
                    held=rehearse_persisted(path,*args,s(later,dict(later,event_id="fixture_other_request_attempt",request_id="fixture_different_request")))
                    self.assertEqual(held["new_fixture_attempts"],0)
                    self.assertTrue(all(not x["fixture_attempted"] for x in held["trace"]))
                    self.assertEqual(held["fixture_attempts"],baseline["fixture_attempts"])
                    self.assertEqual(held["fixture_unit_withdrawal_history"],committed["fixture_unit_withdrawal_history"])
                    self.assertFalse(held["execution_authorized"])
                    proof=a.verify_persisted_transition(path,*args,s(stop),before_event_count=baseline["recorded_event_count"],before_history_fingerprint=baseline["history_fingerprint"])
                    self.assertEqual(proof["reconstructed_receipt"],committed)

    def test_prior_ambiguity_and_exhaustion_retained_and_no_retry_after_reconciliation(self):
        import execution_workbench_automation as a
        for case in CASES:
            args,s,one,stop,later=self.fixture(case,"AMBIGUOUS")
            other=dict(one,event_id="fixture_other_ambiguous",request_id="fixture_other_request",unit_id="fixture_other_unit")
            conflict=dict(one,event_id="fixture_conflict",request_id="fixture_conflict_request")
            initial=rehearse(*args,s(one,other,conflict))
            after=rehearse(*args,s(one,other,conflict,stop))
            self.assertEqual(after["unadjudicated_fixture_conflict_worklist"],initial["unadjudicated_fixture_conflict_worklist"])
            self.assertEqual(after["pending_ambiguous_reviews"][1],initial["pending_ambiguous_reviews"][1])
            self.assertEqual(after["pending_ambiguous_reviews"][0],dict(initial["pending_ambiguous_reviews"][0],retry_possible_if_no_effect=False))
            selection=dict(request_id=one["request_id"],ambiguous_event_fingerprint=_fingerprint(one),outcome="NO_EFFECT",event_id="fixture_reconcile")
            prep=a.prepare_fixture_resolution(*args,s(one,other,conflict,stop),[selection])
            final=rehearse(*args,s(one,other,conflict,stop,*prep["resolution_scenario"]["events"],later))
            self.assertEqual(final["trace"][-1]["status"],"FIXTURE_UNIT_WITHDRAWN_HOLD")
            self.assertEqual(final["fixture_attempts"],2)
            self.assertEqual(final["pending_ambiguous_reviews"],[initial["pending_ambiguous_reviews"][1]])
            no=dict(one,fixture_effect="NO_EFFECT")
            exhausted=s(no,dict(no,event_id="fixture_second"))
            retained=rehearse(*args,exhausted)["current_fixture_recovery_worklist"]
            self.assertEqual(rehearse(*args,s(*exhausted["events"],stop))["current_fixture_recovery_worklist"],retained)

    def test_prepared_overlap_holds_disjoint_preserves_and_bad_inputs_reject(self):
        import execution_workbench_automation as a
        for case in CASES:
            args,s,one,stop,later=self.fixture(case,"GATE_HOLD")
            for same in (True,False):
                with TemporaryDirectory() as tmp:
                    path=Path(tmp)/"fixture.sqlite"
                    initial=rehearse_persisted(path,*args,s(one),initialize=True)
                    work=initial["current_fixture_recovery_worklist"][0]
                    selection=dict(request_id=one["request_id"],work_fingerprint=work["work_fingerprint"],event_id=later["event_id"],gates=later["gates"],fixture_effect=later["fixture_effect"])
                    prep=a.prepare_persisted_fixture_attempts(path,*args,[selection])
                    stop2=stop if same else dict(stop,unit_id="fixture_unrelated")
                    after=rehearse_persisted(path,*args,s(stop2))
                    if same:
                        for disjoint in (False,True):
                            with self.assertRaises(ValueError):a.append_prepared_fixture_attempts(path,*args,prep,expected_preparation_fingerprint=prep["preparation_fingerprint"],allow_disjoint_history=disjoint)
                        self.assertEqual(a.inspect_persisted(path,*args)["history_fingerprint"],after["history_fingerprint"])
                    else:
                        out=a.append_prepared_fixture_attempts(path,*args,prep,expected_preparation_fingerprint=prep["preparation_fingerprint"],allow_disjoint_history=True)
                        self.assertEqual(out["new_fixture_attempts"],1)
                        self.assertEqual(out["fixture_unit_withdrawal_history"],after["fixture_unit_withdrawal_history"])
                        proof=a.verify_prepared_fixture_attempts(path,*args,prep,expected_preparation_fingerprint=prep["preparation_fingerprint"],allow_disjoint_history=True)
                        self.assertEqual(proof["native_verification"]["reconstructed_receipt"],out)
            for bad in (dict(stop,unit_id="real"),dict(stop,gates=later["gates"]),dict(stop,fixture_unit_withdrawal=dict(stop["fixture_unit_withdrawal"],operator_id="real")),dict(stop,fixture_unit_withdrawal=dict(stop["fixture_unit_withdrawal"],reason="")),dict(stop,event_id=one["event_id"])):
                with self.assertRaises(ValueError):rehearse(*args,s(one,bad))

if __name__=="__main__":unittest.main()
