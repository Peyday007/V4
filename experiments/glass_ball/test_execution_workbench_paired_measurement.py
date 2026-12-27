"""Synthetic matched performance diagnostics; no actual implementation executions."""
import copy
import unittest
from execution_workbench_measurement import prepare_local_fixture,compare_local_fixture,review_local_fixture
from test_execution_workbench_measurement import fixture,records

def scenario(name,baseline_status,candidate_status):
    req,p,impls,f=fixture()
    req["scope"]=dict(req["scope"],plan_id=name,business=name)
    f["label"]=name
    args=(req,p,impls,f);d=prepare_local_fixture(*args)
    rows=records(d)
    # Canonical pair order: trial 0/u1 both correct, trial 0/u2 regression;
    # trial 1/u1 gain, trial 1/u2 neither correct. Same aggregate accuracy.
    def fail(row,status):
        row.update(status="COMPLETED",output={"wrong":True}) if status=="WRONG" else row.update(status=status,output=None)
    fail(rows[2],baseline_status);fail(rows[3],"ERROR")
    fail(rows[5],candidate_status);fail(rows[7],"TIMEOUT")
    rows[4].update(wall_ns=150,cpu_ns=120) # slower on the common successful pair
    return args,d,rows

class PairedMeasurementTests(unittest.TestCase):
    def test_equal_aggregate_accuracy_cannot_hide_unit_regressions(self):
        for name,base,cand in (("fixture document extraction","WRONG","HANDOFF"),
                 ("fixture scheduling","HANDOFF","ERROR"),("fixture record reconciliation","ERROR","WRONG"),
                 ("fixture delivery verification","TIMEOUT","TIMEOUT")):
            with self.subTest(mechanism=name):
                args,d,rows=scenario(name,base,cand)
                r=compare_local_fixture(*args,d,rows)
                baseline,candidate=r["implementations"]
                self.assertEqual(candidate["comparison_to_baseline"]["correct_count_delta"],0)
                pair=candidate["paired_comparison_to_baseline"]
                self.assertEqual(pair["eligible_unit_trials"],4)
                self.assertEqual(pair["correctness_counts"],dict(both_correct=1,baseline_only_correct=1,candidate_only_correct=1,neither_correct=1))
                self.assertEqual([(z["trial"],z["unit_id"]) for z in pair["regressed_unit_trials"]],[(0,"u2")])
                self.assertEqual([(z["trial"],z["unit_id"]) for z in pair["improved_unit_trials"]],[(1,"u1")])
                self.assertEqual(sum(x["count"] for x in pair["status_transitions"]),4)
                self.assertIn(dict(baseline_status="CORRECT",candidate_status="WRONG_OUTPUT" if cand=="WRONG" else cand,count=1),pair["status_transitions"])
                self.assertEqual(pair["both_correct_timing"],dict(paired_unit_trials=1,baseline_wall_ns=100,candidate_wall_ns=150,wall_ns_delta=50,
                    baseline_cpu_ns=80,candidate_cpu_ns=120,cpu_ns_delta=40))
                self.assertEqual(candidate["wall_ns"],330)
                self.assertEqual(candidate["comparison_to_baseline"]["wall_ns_delta"],-70)
                self.assertEqual(sum(z["wall_ns"] for z in r["audit"]),730)
                self.assertEqual(sum(z["cpu_ns"] for z in r["audit"]),560)
                reordered=compare_local_fixture(*args,d,list(reversed(rows)))
                self.assertEqual(reordered["implementations"],r["implementations"])
                baseline_pair=baseline["paired_comparison_to_baseline"]
                self.assertEqual(baseline_pair["correctness_counts"],dict(both_correct=2,baseline_only_correct=0,candidate_only_correct=0,neither_correct=2))
                self.assertFalse(r["actual_performance_authenticated"])
                self.assertFalse(r["execution_authorized"])
                self.assertFalse(r["best_proven"])
                # Exact same scope diagnostics expose the new pairs but cannot close real gates.
                req,p,impls,f=args
                review=review_local_fixture(dict(req,origin="OWNER_SUPPLIED"),[],p,impls,[],req,f,d,rows)
                q={x["criterion"]:x for x in review["diagnostics"] if x["alternative"]==candidate["implementation"]}
                self.assertEqual(q["measured_quality"]["measurement"]["paired_correctness"],pair["correctness_counts"])
                self.assertEqual(q["measured_quality"]["measurement"]["regressed_unit_trials"],pair["regressed_unit_trials"])
                self.assertEqual(q["measured_latency"]["measurement"]["both_correct_timing"],pair["both_correct_timing"])
                self.assertEqual(q["exceptions"]["measurement"]["paired_status_transitions"],pair["status_transitions"])
                self.assertTrue(all(not x["resolved"] and x["actual_proof"]=="NOT_ESTABLISHED" for x in q.values()))

    def test_no_common_correct_pair_and_third_path(self):
        req,p,impls,f=fixture()
        third=dict(name="Alternate local",kind="LOCAL",identity="Independent fixture path")
        impls.append(third);f["paths"].append(third["name"])
        args=(req,p,impls,f);d=prepare_local_fixture(*args);rows=records(d)
        for row in rows:
            if (row["implementation"]==d["baseline"] and row["unit_id"]=="u1") or (row["implementation"]==f["paths"][1] and row["unit_id"]=="u2"):
                row.update(status="ERROR",output=None)
        result=compare_local_fixture(*args,d,rows)
        a,b,c=result["implementations"]
        self.assertEqual(b["paired_comparison_to_baseline"]["both_correct_timing"],
            dict(paired_unit_trials=0,baseline_wall_ns=None,candidate_wall_ns=None,wall_ns_delta=None,
                 baseline_cpu_ns=None,candidate_cpu_ns=None,cpu_ns_delta=None))
        self.assertEqual(c["paired_comparison_to_baseline"]["correctness_counts"],dict(both_correct=2,baseline_only_correct=0,candidate_only_correct=2,neither_correct=0))
        self.assertEqual(len(result["audit"]),12)
        for row in result["implementations"]:
            self.assertEqual(sum(row["paired_comparison_to_baseline"]["correctness_counts"].values()),4)
        with self.assertRaises(ValueError):compare_local_fixture(*args,d,rows[:-1]+[copy.deepcopy(rows[0])])
if __name__=="__main__":unittest.main()
