"""Generic tool choice fixture; no actual tool/provider selection or search."""
import copy
import unittest
from test_execution_workbench import request


def inputs():
    req=request("Fixture document processing","Operations teams","Validated document")
    profile=dict(name="Process assigned document",eligible_unit="One eligible assignment",
        effect_identity="One validated result for the assignment",additional_gates=["content_quality"],
        required_output="Exact required fields and provenance",workload="Supplied matched 20-item fixture workload",
        jurisdiction="Declared fixture jurisdiction only",data_scope="Synthetic nonprivate document fields",
        quality_basis="Correct required fields per assigned eligible unit",
        latency_basis="End-to-end seconds per eligible assignment",
        cost_basis="All cash incurred and committed per assigned eligible unit over same observation window",
        recovery_requirement="No duplicate effect; unresolved result requires reconciliation")
    impls=[dict(name="Manual checklist",kind="MANUAL",identity="Competent indexed checklist"),
           dict(name="Local parser",kind="LOCAL",identity="Supplied deterministic parser revision"),
           dict(name="Provider X",kind="PROVIDER",identity="Explicit supplied fictional documented provider version")]
    return req,profile,impls


class ToolChoiceTests(unittest.TestCase):
    def test_exact_material_check_matrix_preserves_all_and_no_automatic_provider_bias(self):
        from execution_workbench_tools import prepare_tool_choice
        req,p,impls=inputs();r=prepare_tool_choice(req,[],p,impls,[])
        self.assertEqual(len(r["workbench"]["tasks"]),25)
        self.assertEqual(len(r["criteria"]),11)
        self.assertEqual(len(r["routes"]),33)
        self.assertEqual(len(r["public_associations"]),5)
        self.assertEqual({x["alternative"] for x in r["public_associations"]},{"Provider X"})
        self.assertEqual({x["criterion"] for x in r["public_associations"]},
            {"capability","provider_terms","quoted_pricing","published_limits","integration_recovery"})
        self.assertTrue(all(x["actual_proof"]=="NOT_ESTABLISHED" and not x["resolved"] for x in r["routes"]))
        self.assertFalse(r["execution_authorized"])
        self.assertEqual(r["automation_action"]["name"],p["name"])
        self.assertEqual(r["rehearsal_requirements"]["eligible_unit"],p["eligible_unit"])
        same=prepare_tool_choice(r["request"],[],p,impls,[])
        self.assertEqual(same["parent_task_id"],r["parent_task_id"])
        self.assertEqual(same["criterion_links"],r["criterion_links"])
        self.assertEqual(same["request"],r["request"])
        changed=prepare_tool_choice(r["request"],[],dict(p,workload="Different assigned population"),impls,[])
        self.assertNotEqual(changed["parent_task_id"],r["parent_task_id"])
        self.assertFalse(changed["execution_authorized"])

    def test_local_only_no_public_tool_search_and_rejects_invented_baselines(self):
        from execution_workbench_tools import prepare_tool_choice
        req,p,impls=inputs()
        r=prepare_tool_choice(req,[],p,impls[:2],[])
        self.assertEqual(r["public_associations"],[])
        self.assertEqual(len(r["routes"]),22)
        self.assertEqual(len(r["workbench"]["tasks"]),20)
        for bad in ([impls[0]], [impls[0],impls[0]], [impls[0],dict(impls[1],kind="UNKNOWN")], [impls[0],dict(impls[0],name="Renamed same path")]):
            with self.assertRaises(ValueError):prepare_tool_choice(req,[],p,bad,[])
        changed=copy.deepcopy(r["request"]);changed["supplemental"][0]["question"]="Different"
        with self.assertRaises(ValueError):prepare_tool_choice(changed,[],p,impls[:2],[])

    def test_cli_and_distinct_scopes_without_business_defaults(self):
        from execution_workbench_tools import prepare_tool_choice
        from execution_workbench_cli import dispatch
        req,p,impls=inputs()
        r=prepare_tool_choice(req,[],p,impls,[])
        self.assertEqual(dispatch(dict(operation="prepare_tool_choice",request=req,waves=[],profile=p,implementations=impls,mappings=[])),r)
        for business,buyer,offer in (("Fixture inventory access","Technicians","Assigned access"),
                ("Fixture digital license","Studio teams","Usage rights")):
            rr=prepare_tool_choice(request(business,buyer,offer),[],p,impls,[])
            self.assertNotEqual(rr["parent_task_id"],r["parent_task_id"])
            self.assertEqual(len(rr["routes"]),33)
            self.assertFalse(rr["execution_authorized"])
