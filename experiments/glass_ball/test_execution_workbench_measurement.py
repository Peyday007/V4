"""Pure synthetic fixture output and local timing records; no business actions."""
import copy
import unittest
from test_execution_workbench_tools import inputs
from test_execution_workbench import request


def fixture():
    req,p,impls=inputs()
    impls=impls[:2]
    f=dict(label="Controlled synthetic exact field comparison",baseline=impls[0]["name"],
        paths=[a["name"] for a in impls],trials=2,units=[
            dict(unit_id="u1",input={"raw":"A"},expected_output={"value":"A"}),
            dict(unit_id="u2",input={"raw":"B"},expected_output={"value":"B"})])
    return req,p,impls,f


def records(design):
    return [dict(design_fingerprint=design["design_fingerprint"],implementation=path,trial=t,
                 unit_id=u["unit_id"],input_fingerprint=u["input_fingerprint"],
                 status="COMPLETED",output=u["expected_output"],wall_ns=100 if path==design["baseline"] else 60,
                 cpu_ns=80 if path==design["baseline"] else 40)
            for path in design["paths"] for t in range(design["trials"]) for u in design["units"]]


class MeasurementTests(unittest.TestCase):
    def test_all_preassigned_fixture_trials_errors_and_wrong_outputs_retained(self):
        from execution_workbench_measurement import prepare_local_fixture,compare_local_fixture
        from execution_workbench_cli import dispatch
        args=fixture(); d=prepare_local_fixture(*args)
        rows=records(d);rows[5].update(status="HANDOFF",output=None)
        rows[6]["output"]={"value":"wrong"}
        r=compare_local_fixture(*args,d,rows)
        a,b=r["implementations"]
        self.assertEqual(a["eligible_unit_trials"],4)
        self.assertEqual(a["correct_count"],4)
        self.assertEqual(b["eligible_unit_trials"],4)
        self.assertEqual(b["correct_count"],2)
        self.assertEqual(b["wrong_output_count"],1)
        self.assertEqual(b["handoff_count"],1)
        self.assertEqual(b["wall_ns"],240)
        self.assertEqual(b["comparison_to_baseline"]["wall_ns_delta"],-160)
        self.assertEqual(b["comparison_to_baseline"]["correct_count_delta"],-2)
        self.assertFalse(r["actual_performance_authenticated"])
        self.assertFalse(r["best_proven"]);self.assertFalse(r["execution_authorized"])
        env=dict(operation="compare_local_fixture",**dict(zip(("request","profile","implementations","fixture"),args)),design=d,records=rows)
        self.assertEqual(dispatch(env),r)

    def test_manifest_input_identity_and_coverage_fail_closed(self):
        from execution_workbench_measurement import prepare_local_fixture,compare_local_fixture
        args=fixture();d=prepare_local_fixture(*args);rows=records(d)
        for bad in (rows[:-1],rows+[rows[0]], [dict(rows[0],input_fingerprint="wrong")]+rows[1:],
                    [dict(rows[0],trial=2)]+rows[1:], [dict(rows[0],wall_ns=-1)]+rows[1:],
                    [dict(rows[0],status="ERROR")]+rows[1:]):
            with self.assertRaises(ValueError):compare_local_fixture(*args,d,bad)
        changed=copy.deepcopy(args[-1]);changed["units"][0]["input"]["raw"]="Other"
        with self.assertRaises(ValueError):compare_local_fixture(*args[:3],changed,d,rows)
        nonfixture=dict(args[0],origin="OWNER")
        with self.assertRaises(ValueError):prepare_local_fixture(nonfixture,*args[1:])
        req,p,impls,f=fixture()
        impls[1]["kind"]="PROVIDER"
        with self.assertRaises(ValueError):prepare_local_fixture(req,p,impls,f)

    def test_fixture_review_links_only_exact_profile_and_never_actual_performance(self):
        from execution_workbench_measurement import prepare_local_fixture,review_local_fixture
        from execution_workbench_cli import dispatch
        fixture_req,p,impls,f=fixture(); d=prepare_local_fixture(fixture_req,p,impls,f)
        rows=records(d);rows[-1].update(status="ERROR",output=None)
        explicit_req=dict(fixture_req,origin="OWNER_SUPPLIED")
        result=review_local_fixture(explicit_req,[],p,impls,[],fixture_req,f,d,rows)
        self.assertEqual(result["choice"]["profile_fingerprint"],d["profile_fingerprint"])
        diagnostics={(x["criterion"],x["alternative"]):x for x in result["diagnostics"]}
        self.assertEqual(len(diagnostics),6)
        self.assertEqual(diagnostics["measured_quality","Local parser"]["fixture_status"],"FIXTURE_FAILURE_REVIEW_REQUIRED")
        self.assertEqual(diagnostics["measured_quality","Manual checklist"]["fixture_status"],"FIXTURE_OUTPUT_REVIEW_REQUIRED")
        self.assertTrue(all(x["actual_proof"]=="NOT_ESTABLISHED" and x["actual_route"]=="CONTROLLED_MEASUREMENT_REQUIRED"
                            for x in diagnostics.values()))
        self.assertFalse(result["execution_authorized"]);self.assertFalse(result["actual_performance_authenticated"])
        with self.assertRaises(ValueError):review_local_fixture(dict(explicit_req,scope=dict(explicit_req["scope"],offer="Different actual scope")),
            [],p,impls,[],fixture_req,f,d,rows)
        with self.assertRaises(ValueError):review_local_fixture(explicit_req,[],dict(p,workload="Different workload"),impls,[],fixture_req,f,d,rows)
        env=dict(operation="review_local_fixture",request=explicit_req,waves=[],profile=p,implementations=impls,mappings=[],
                 fixture_request=fixture_req,fixture=f,design=d,records=rows)
        self.assertEqual(dispatch(env),result)
