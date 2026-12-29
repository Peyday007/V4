"""No provider transport; scoped reusable automation rehearsal fixtures."""
import copy
import unittest
from test_execution_workbench_priority_value import fixture

class AutomationTests(unittest.TestCase):
    def test_mandatory_gates_scope_and_ambiguous_retry_hold(self):
        from execution_workbench_automation import prepare,rehearse
        args,_=fixture();args=args[:5]
        action=dict(name="Verify handling request",eligible_unit="One exact eligible assigned unit",
                    effect_identity="One logical effect per eligible unit",additional_gates=["quality_check"])
        b=prepare(*args,action)
        a,c=[x["id"] for x in b["alternatives"]]
        gates={g:"FIXTURE_PASS" for g in b["required_gates"]}
        def event(n,r,u,alt,effect,**overrides):
            return dict(event_id="fixture_e"+str(n),request_id="fixture_r"+str(r),operator_id="fixture_operator",
                        unit_id="fixture_u"+str(u),alternative_id=alt,gates={**gates,**overrides},fixture_effect=effect)
        events=[event(1,1,1,a,"ACKNOWLEDGED",quality_check="UNKNOWN"),event(2,1,1,a,"NO_EFFECT"),
                event(3,1,1,a,"AMBIGUOUS"), event(4,1,1,a,"ACKNOWLEDGED"),event(5,2,1,c,"ACKNOWLEDGED"),
                event(6,3,2,c,"ACKNOWLEDGED"),event(6,3,2,c,"ACKNOWLEDGED")]
        sc=dict(protocol="goal5_generic_automation_fixture_v1",blueprint_fingerprint=b["blueprint_fingerprint"],events=events)
        out=rehearse(*args,action,sc)
        self.assertEqual([x["status"] for x in out["trace"]],["GATE_HOLD","FIXTURE_NO_EFFECT","FIXTURE_AMBIGUOUS",
            "RECONCILIATION_HOLD","CROSS_ALTERNATIVE_UNIT_REVIEW","FIXTURE_ACKNOWLEDGED","EXACT_EVENT_REPLAY"])
        self.assertEqual(out["fixture_attempts"],3)
        self.assertEqual(out["external_effects"],0)
        self.assertFalse(out["execution_authorized"])
        self.assertFalse(b["execution_authorized"])
        with self.assertRaises(ValueError):rehearse(*args,dict(action,name="Changed action"),sc)
        bad=copy.deepcopy(sc);bad["events"][0]["gates"].pop("owner_action")
        with self.assertRaises(ValueError):rehearse(*args,action,bad)
        from execution_workbench_cli import dispatch
        fields=("request","waves","task_id","criteria","mappings")
        self.assertEqual(dispatch(dict(operation="prepare_automation_rehearsal",**dict(zip(fields,args)),action=action)),b)

    def test_independent_scopes_and_no_real_identity(self):
        from execution_workbench_automation import prepare,rehearse
        args,_=fixture();args=args[:5]
        action=dict(name="Check service fulfillment",eligible_unit="One assigned job",effect_identity="One logical fulfillment",
                    additional_gates=[])
        b=prepare(*args,action)
        for bad in (["plan"],["bad","bad"],["not valid"]):
            with self.assertRaises(ValueError):prepare(*args,dict(action,additional_gates=bad))
        e=dict(event_id="real-client",request_id="fixture_r",operator_id="fixture_o",unit_id="fixture_u",
               alternative_id=b["alternatives"][0]["id"],gates={x:"FIXTURE_PASS" for x in b["required_gates"]},
               fixture_effect="ACKNOWLEDGED")
        with self.assertRaises(ValueError):rehearse(*args,action,dict(protocol="goal5_generic_automation_fixture_v1",
            blueprint_fingerprint=b["blueprint_fingerprint"],events=[e]))

    def test_distinct_mechanisms_and_all_levers_retained(self):
        from execution_workbench_automation import prepare
        from execution_workbench import build
        from test_execution_workbench import request
        ids=set()
        for business,buyer,offer,action in (
            ("Fixture equipment rental","Contractors","Daily rental","Reserve eligible unit"),
            ("Fixture data service","Office teams","Recurring ingestion","Process one assignment"),
            ("Fixture digital license","Media teams","Usage license","Record permitted entitlement")):
            req=request(business,buyer,offer)
            req["focus"]["tooling"]=dict(question="Compare two supplied operation paths",alternatives=["Manual","Automated"],decision="Measure and compare")
            task=next(t for t in build(req)["tasks"] if t["lever"]=="tooling")
            q=[dict(key="reliability",question="Compare exact effect reliability",matched_basis="One eligible unit",decision_consequence="Hold if unknown")]
            b=prepare(req,[],task["task_id"],q,[],dict(name=action,eligible_unit="One assigned eligible unit",
                effect_identity="One logical effect",additional_gates=[]))
            self.assertEqual(len(b["decision_challenge"]["all_execution_tasks"]),19)
            self.assertEqual(len(b["alternatives"]),2)
            self.assertTrue(b["decision_challenge"]["blocked_by"])
            self.assertTrue(all(v=="NOT_ESTABLISHED" for v in b["actual_gate_proof"].values()))
            self.assertFalse(b["execution_authorized"])
            ids.add(b["blueprint_fingerprint"])
        self.assertEqual(len(ids),3)

    def test_generic_persisted_scope_and_ambiguous_restart(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from execution_workbench_automation import prepare,rehearse_persisted
        args,_=fixture();args=args[:5]
        action=dict(name="Record eligible effect",eligible_unit="One assigned job",effect_identity="One logical effect",additional_gates=[])
        b=prepare(*args,action);gates={g:"FIXTURE_PASS" for g in b["required_gates"]}
        e=dict(event_id="fixture_e1",request_id="fixture_r1",operator_id="fixture_op",unit_id="fixture_u",
               alternative_id=b["alternatives"][0]["id"],gates=gates,fixture_effect="AMBIGUOUS")
        sc=dict(protocol="goal5_generic_automation_fixture_v1",blueprint_fingerprint=b["blueprint_fingerprint"],events=[e])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"generic.sqlite"
            first=rehearse_persisted(path,*args,action,sc,initialize=True)
            self.assertEqual(first["new_fixture_attempts"],1)
            next_event=dict(e,event_id="fixture_e2",fixture_effect="ACKNOWLEDGED")
            second=rehearse_persisted(path,*args,action,dict(sc,events=[next_event]))
            self.assertEqual(second["trace"][0]["status"],"RECONCILIATION_HOLD")
            self.assertEqual(second["new_fixture_attempts"],0)
            self.assertEqual(second["pending_ambiguous_request_ids"],["fixture_r1"])
            self.assertFalse(second["execution_authorized"])
            with self.assertRaises(ValueError):rehearse_persisted(path,*args,dict(action,name="Changed"),sc)
            bad=dict(e,fixture_effect="NO_EFFECT")
            with self.assertRaises(ValueError):rehearse_persisted(path,*args,action,dict(sc,events=[bad]))
            after=rehearse_persisted(path,*args,action,dict(sc,events=[]))
            self.assertEqual(after["recorded_event_count"],2)
            self.assertEqual(after["history_fingerprint"],second["history_fingerprint"])

    def test_invalid_initial_batch_preserves_same_path_retry(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from execution_workbench import build
        from execution_workbench_automation import prepare, rehearse, rehearse_persisted
        from test_execution_workbench import request
        cases = (
            ("Fixture equipment rental", "Contractors", "Daily rental", "Reserve eligible unit", "gate"),
            ("Fixture data service", "Office teams", "Recurring ingestion", "Process one assignment", "duplicate"),
            ("Fixture digital license", "Media teams", "Usage license", "Record entitlement", "effect"),
            ("Fixture fulfillment service", "Store teams", "Delivery", "Record fulfillment", "resolution"),
        )
        with TemporaryDirectory() as tmp:
            for i, (business, buyer, offer, name, failure) in enumerate(cases):
                with self.subTest(failure=failure):
                    req = request(business, buyer, offer)
                    req["focus"]["tooling"] = dict(question="Compare supplied operation paths", alternatives=["Manual", "Automated"], decision="Measure and compare")
                    task = next(t for t in build(req)["tasks"] if t["lever"] == "tooling")
                    criteria = [dict(key="reliability", question="Compare effect reliability", matched_basis="One eligible unit", decision_consequence="Hold if unknown")]
                    args = (req, [], task["task_id"], criteria, [], dict(name=name, eligible_unit="One eligible assigned unit", effect_identity="One logical effect", additional_gates=[]))
                    b = prepare(*args)
                    e = dict(event_id="fixture_e1", request_id="fixture_r1", operator_id="fixture_op", unit_id="fixture_u1",
                             alternative_id=b["alternatives"][0]["id"], gates={g:"FIXTURE_PASS" for g in b["required_gates"]}, fixture_effect="ACKNOWLEDGED")
                    scenario = dict(protocol="goal5_generic_automation_fixture_v1", blueprint_fingerprint=b["blueprint_fingerprint"], events=[e, copy.deepcopy(e)])
                    bad = copy.deepcopy(scenario)
                    if failure == "gate":
                        bad["events"][1]["gates"].pop("owner_action")
                    elif failure == "duplicate":
                        bad["events"][1]["fixture_effect"] = "NO_EFFECT"
                    elif failure == "effect":
                        bad["events"][1]["fixture_effect"] = "UNKNOWN_EFFECT"
                    else:
                        bad["events"][1] = {k:v for k,v in e.items() if k not in ("gates", "fixture_effect")}
                        bad["events"][1].update(event_id="fixture_e2", fixture_resolution=dict(ambiguous_event_id="fixture_e1", ambiguous_event_fingerprint="unmatched", outcome="NO_EFFECT"))
                    path = Path(tmp) / f"state-{i}.sqlite"
                    with self.assertRaises(ValueError):
                        rehearse_persisted(path, *args, bad, initialize=True)
                    self.assertFalse(path.exists(), "rejected first batch must not reserve the journal path")
                    expected = rehearse(*args, scenario)
                    result = rehearse_persisted(path, *args, scenario, initialize=True)
                    self.assertEqual(result["trace"], expected["trace"])
                    self.assertEqual(result["new_fixture_attempts"], 1)
                    self.assertEqual(result["recorded_event_count"], 1)
                    self.assertFalse(result["execution_authorized"])
                    self.assertEqual(result["external_effects"], 0)
                    with self.assertRaises((FileExistsError, ValueError)):
                        rehearse_persisted(path, *args, bad, initialize=True)
                    read = rehearse_persisted(path, *args, dict(scenario, events=[]))
                    self.assertEqual(read["history_fingerprint"], result["history_fingerprint"])
                    self.assertEqual(read["new_fixture_attempts"], 0)
