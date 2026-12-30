"""Controlled owner request manifest controls; no source calls or authorization."""
import copy
from pathlib import Path
import json
import tempfile
import unittest
from execution_workbench_g3 import prepare_g3_cohort_review,_project_cost_owner_coverage
from execution_workbench_g3_owner_exports import project_owner_money_exports,project_owner_journey_exports
from test_execution_workbench_g3_owner_total import context,wrapper
from test_execution_workbench_g3_owner_intake import raw,rehash
from test_execution_workbench_g3_owner_cli import envelope,raw_write,run_cli
from test_execution_workbench_g3_owner_money_exports import REVISIONS

def jwrap(batch):
    return dict(protocol="goal5_owner_local_projection_file_v1",operation="project_owner_journey_exports",
                input_sha256="2"*64,result=batch)

class OwnerManifestTests(unittest.TestCase):
    def test_exact_initial_scope_and_no_execution(self):
        from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
        for rev in REVISIONS:
            p,e,d,s,caps,pc,q,records,c=context(rev)
            plan=prepare_g3_cohort_review(p,e,d,s);coverage=_project_cost_owner_coverage(plan)
            m=prepare_owner_capture_requests(p,e,d,s)
            self.assertEqual([x["request"] for x in m["scoped_requests"]],plan["source_requests"])
            self.assertEqual(m["new_scoped_capture_request_ids"],[x["request_id"] for x in plan["source_requests"]])
            self.assertEqual(m["project_context"]["aggregate"]["request"],coverage["project_total_request"])
            self.assertEqual(m["project_context"]["bounded_rows"]["request"],coverage["bounded_row_context"])
            self.assertEqual(m["project_context"]["commitments"]["projection"],coverage["commitment_owner_projection"])
            self.assertEqual(m["project_context"]["commitments"]["new_reader_invocations_requested"],0)
            self.assertFalse(m["execution_authorized"])
            self.assertFalse(m["actual_receipts_authenticated"])
            self.assertFalse(m["native_read_executed"])
            empty=prepare_owner_capture_requests(p,e,d,dict(s,bindings=[]))
            self.assertEqual(empty["scoped_requests"],[])
            self.assertIsNone(empty["project_context"]["aggregate"])
            self.assertEqual(len(empty["unmapped_unit_ids"]),len(d["assignments"]))

    def test_supplied_history_and_dependent_requests_are_not_reread(self):
        from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
        for rev in REVISIONS:
            p,e,d,s,caps,pc,q,records,c=context(rev)
            j=envelope(rev)
            caps=[dict(caps[0],claimed_complete_history=False),caps[1]]
            m=wrapper(project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc,project_total_capture=c))
            j0=jwrap(project_owner_journey_exports(p,e,d,s,j["captures"]))
            first=prepare_owner_capture_requests(p,e,d,s,money_receipt=raw(m),journey_receipt=raw(j0))
            sources={x["request"]["request_id"]:x for x in first["scoped_requests"]}
            self.assertEqual(sources[caps[0]["request_id"]]["route"],"RECONCILE_SUPPLIED_HISTORY")
            self.assertEqual(sources[caps[1]["request_id"]]["route"],"VERIFY_SUPPLIED_HISTORY_INDEPENDENTLY")
            self.assertNotIn(caps[0]["request_id"],first["new_scoped_capture_request_ids"])
            dep=[x for x in first["scoped_requests"] if x["request"]["function"]=="fulfillmentEvents"]
            self.assertEqual(len(dep),1);self.assertEqual(dep[0]["request"]["args"],["fulfillment-a"])
            self.assertIn(dep[0]["request"]["request_id"],first["new_scoped_capture_request_ids"])
            self.assertEqual(first["project_context"]["aggregate"]["route"],"RECONCILE_SUPPLIED_PROJECT_AGGREGATE")
            self.assertEqual(first["project_context"]["bounded_rows"]["route"],"RECONCILE_SUPPLIED_BOUNDED_ROWS")
            self.assertEqual(first["project_context"]["commitments"]["route"],"RECONCILE_SUPPLIED_PROJECT_COMMITMENTS")
            j1=jwrap(project_owner_journey_exports(p,e,d,s,j["captures"],dependent_captures=j["dependent_captures"]))
            second=prepare_owner_capture_requests(p,e,d,s,money_receipt=raw(m),journey_receipt=raw(j1))
            self.assertNotIn(dep[0]["request"]["request_id"],second["new_scoped_capture_request_ids"])
            self.assertEqual(len(first["new_scoped_capture_request_ids"])-len(second["new_scoped_capture_request_ids"]),1)
            self.assertNotIn("private actor",repr(second))
            with self.assertRaises(ValueError):
                prepare_owner_capture_requests(p,e,d,dict(s,source_revision=REVISIONS[1] if rev==REVISIONS[0] else REVISIONS[0]),money_receipt=raw(m))
            bad=copy.deepcopy(j1);bad["result"]["event_exports"][0]["request_id"]="0"*64
            with self.assertRaises(ValueError):prepare_owner_capture_requests(p,e,d,s,journey_receipt=raw(rehash(bad)))

    def test_private_manifest_file_and_project_capture_reuse(self):
        from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
        from execution_workbench_g3_owner_cli import project_file
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0])
        j=envelope(REVISIONS[0]);jc=[{k:v for k,v in cap.items() if k!="project_commitment_ids"} for cap in j["captures"]]
        j0=jwrap(project_owner_journey_exports(p,e,d,s,jc))
        direct=prepare_owner_capture_requests(p,e,d,s,journey_receipt=raw(j0))
        self.assertEqual(direct["project_context"]["commitments"]["route"],"REUSE_RETAINED_OWNER_CAPTURE_IF_AUTHORIZED")
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);inp=root/"in.json";prior=root/"prior.json";out=root/"out.json";initial=root/"initial.json"
            pin=raw_write(inp,dict(operation="prepare_owner_capture_requests",packet=p,experiment=e,design=d,g3_scope=s))
            jpin=raw_write(prior,j0)
            proc=run_cli(inp,pin,initial)
            self.assertEqual(proc.returncode,0,proc.stderr)
            receipt=project_file(inp,pin,out,journey_projection=prior,journey_sha256=jpin)
            self.assertEqual(receipt["result"],direct)
            self.assertEqual(out.stat().st_mode&0o777,0o600)
            with self.assertRaises(FileExistsError):project_file(inp,pin,out,journey_projection=prior,journey_sha256=jpin)
            with self.assertRaises(ValueError):project_file(inp,pin,root/"refused.json",journey_projection=prior,journey_sha256="0"*64)
            self.assertFalse((root/"refused.json").exists())
