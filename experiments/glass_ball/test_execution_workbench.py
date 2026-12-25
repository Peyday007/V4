"""Cross-mechanism fixture tests; no live opportunities or commercial claims."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from execution_intelligence import RESEARCH

def scope(business, buyer, offer):
    return dict(plan_id=business, business=business, buyer=buyer, offer=offer,
                geography="Unknown", channel="Unknown", fulfillment="Unknown",
                payment="Unknown", objective="Collect $5,000 net cash within supplied constraints")

def request(business="Equipment rental", buyer="Contractors", offer="Short-term rental"):
    return dict(origin="FIXTURE", scope=scope(business,buyer,offer),
                as_of="2026-12-25T13:00:00Z", focus={}, findings=[])

def run(req):
    from execution_workbench import build
    return build(req)

def finding(row, status="CONTEXT_READY", expiry="2027-01-01T00:00:00Z"):
    return dict(task_id=row["task_id"], status=status,
                source_ids=["fixture-source-1"], summary="Fixture only: source context collected.",
                valid_until=expiry)

class WorkbenchTests(unittest.TestCase):
    def test_distinct_inputs_keep_all_levers_and_only_queue_independent_roots(self):
        for case in [request(), request("Subscription bookkeeping","Small firms","Monthly reconciliations"),
                     request("Digital asset licenses","Studios","Nonexclusive stock assets")]:
            with self.subTest(case=case["scope"]["business"]):
                result=run(case)
                self.assertEqual(len(result["tasks"]),19)
                self.assertEqual({x["lever"] for x in result["next_tasks"]},
                                 {"buyer","competitors","permissions"})
                self.assertIn(case["scope"]["business"],result["next_tasks"][0]["question"])
                self.assertEqual(result["metrics"]["deferred_tasks"],16)
                self.assertFalse(result["execution_authorized"])
                self.assertFalse(result["best_proven"])
                self.assertEqual(result["origin"],"FIXTURE")

    def test_retained_source_context_advances_without_repeating_retrieval(self):
        req=request()
        first=run(req)
        req["findings"]=[finding(row) for row in first["next_tasks"]]
        req["findings"].append(req["findings"][0].copy())
        result=run(req)
        self.assertEqual([x["lever"] for x in result["next_tasks"]],["offer"])
        self.assertEqual(len(result["review_queue"]),3)
        self.assertEqual(result["metrics"]["duplicate_findings"],1)
        self.assertEqual(result["metrics"]["reused_context_tasks"],3)
        self.assertTrue(all(not x["proven"] for x in result["tasks"]))
        self.assertEqual(len(result["tasks"]),19)

    def test_expired_or_conflicting_context_keeps_dependency_blocked(self):
        req=request()
        rows={r["lever"]:r for r in run(req)["next_tasks"]}
        req["findings"]=[finding(rows["buyer"]),finding(rows["buyer"],"CONFLICT"),
                         finding(rows["competitors"],expiry="2026-12-24T00:00:00Z"),
                         finding(rows["permissions"])]
        result=run(req)
        self.assertEqual({x["lever"]:x["route"] for x in result["next_tasks"]},
                         {"buyer":"RESOLVE_CONFLICT","competitors":"REFRESH_SOURCE_CONTEXT"})
        self.assertNotIn("offer",[x["lever"] for x in result["next_tasks"]])
        self.assertEqual(len(result["history"]),4)

    def test_scope_change_cannot_reuse_prior_findings(self):
        req=request()
        req["findings"]=[finding(run(req)["next_tasks"][0])]
        req["scope"]["offer"]="Long-term lease"
        result=run(req)
        self.assertEqual(len(result["orphaned_findings"]),1)
        self.assertEqual(result["metrics"]["reused_context_tasks"],0)

    def test_explicit_material_alternatives_and_decision_are_routed(self):
        req=request()
        req["origin"]="OWNER_SUPPLIED"
        req["focus"]={"permissions":{"question":"Can operator rent equipment under the proposed agreement?",
                      "alternatives":["Direct-owned rental","Authorized rental brokerage"],
                      "decision":"Select feasible operating path or hold"}}
        chosen=next(x for x in run(req)["next_tasks"] if x["lever"]=="permissions")
        self.assertEqual(chosen["alternatives"],["Direct-owned rental","Authorized rental brokerage"])
        self.assertIn("Select feasible",chosen["decision"])
        self.assertIn("primary",chosen["evidence_needed"].lower())
        self.assertIn("Equipment rental",chosen["question"])
        req["findings"]=[finding(chosen)]
        req["focus"]["permissions"]["alternatives"].append("Sublease")
        self.assertEqual(run(req)["metrics"]["reused_context_tasks"],0)

    def test_reject_unsupplied_scope_and_fake_admission(self):
        with self.assertRaises(ValueError): run(dict(request(),origin="AUTO_DISCOVERY"))
        req=request()
        item=finding(run(req)["next_tasks"][0],status="VERIFIED")
        req["findings"]=[item]
        with self.assertRaises(ValueError): run(req)
        req["findings"]=[dict(item,status="CONTEXT_READY",source_ids=[])]
        with self.assertRaises(ValueError): run(req)

    def test_cli_outputs_same_plan_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/"request.json"; dest=Path(tmp)/"result.json"
            req=request();src.write_text(json.dumps(req))
            cmd=[sys.executable,str(Path(__file__).with_name("execution_workbench.py")),
                 "--request",str(src),"--output",str(dest)]
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertEqual(json.loads(dest.read_text()),run(req))
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)

if __name__=="__main__":
    unittest.main()
