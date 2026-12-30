"""Staged project scope additions without re-supplying prior money rows."""
import copy
import tempfile
from pathlib import Path
import unittest
from execution_workbench_g3_owner_exports import project_owner_money_exports
from execution_workbench_g3_owner_intake import review_owner_projection_receipts
from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
from test_execution_workbench_g3_owner_total import context
from test_execution_workbench_g3_owner_money_append import wrapped
from test_execution_workbench_g3_owner_money_exports import REVISIONS
from test_execution_workbench_g3_owner_intake import raw,rehash
from test_execution_workbench_g3_owner_cli import raw_write

class OwnerProjectAppendTests(unittest.TestCase):
    def test_mixed_legacy_and_project_context_only_stages(self):
        from execution_workbench_g3_owner_append import append_owner_money_captures
        for rev in REVISIONS:
            p,e,d,s,caps,pc,q,records,c=context(rev)
            first=project_owner_money_exports(p,e,d,s,[caps[0]])
            old=append_owner_money_captures(p,e,d,s,raw(wrapped(first)),[caps[1]])
            self.assertNotIn("prior_project_row_present",old["append_history"][0])
            row=append_owner_money_captures(p,e,d,s,raw(wrapped(old,True)),[],project_cost_capture=pc)
            final=append_owner_money_captures(p,e,d,s,raw(wrapped(row,True)),[],project_total_capture=c)
            full=project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc,project_total_capture=c)
            self.assertEqual({k:v for k,v in final.items() if k not in ("append_history","batch_projection_fingerprint")},
                {k:v for k,v in full.items() if k!="batch_projection_fingerprint"})
            self.assertEqual(final["append_history"][0],old["append_history"][0])
            self.assertEqual([x["prior_money_count"] for x in final["append_history"]],[1,2,2])
            self.assertFalse(final["append_history"][1]["prior_project_row_present"])
            self.assertTrue(final["append_history"][2]["prior_project_row_present"])
            self.assertFalse(final["append_history"][2]["prior_project_total_present"])
            self.assertEqual(final["money_exports"],old["money_exports"])
            actual=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(wrapped(final,True)))
            direct=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(wrapped(full)))
            self.assertEqual(actual["review"],direct["review"])
            self.assertFalse(actual["actual_receipts_authenticated"])
            self.assertEqual(prepare_owner_capture_requests(p,e,d,s,money_receipt=raw(wrapped(final,True)))["project_context"]["aggregate"]["route"],"RECONCILE_SUPPLIED_PROJECT_AGGREGATE")

    def test_total_then_sample_then_scope_and_repeat_refusal(self):
        from execution_workbench_g3_owner_append import append_owner_money_captures
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0])
        initial=project_owner_money_exports(p,e,d,s,[],project_total_capture=c)
        row=append_owner_money_captures(p,e,d,s,raw(wrapped(initial)),[],project_cost_capture=pc)
        result=append_owner_money_captures(p,e,d,s,raw(wrapped(row,True)),caps)
        full=project_owner_money_exports(p,e,d,s,caps,project_total_capture=c,project_cost_capture=pc)
        self.assertEqual({k:v for k,v in result.items() if k not in ("append_history","batch_projection_fingerprint")},
            {k:v for k,v in full.items() if k!="batch_projection_fingerprint"})
        ref=raw(wrapped(result,True))
        for opt in ({},{"project_total_capture":c},{"project_cost_capture":pc}):
            with self.assertRaises(ValueError):append_owner_money_captures(p,e,d,s,ref,[],**opt)
        for k,v in (("prior_project_row_present",True),("prior_project_total_present",False),("prior_money_count",2)):
            b=copy.deepcopy(wrapped(result,True));b["result"]["append_history"][0][k]=v
            with self.assertRaises(ValueError):prepare_owner_capture_requests(p,e,d,s,money_receipt=raw(rehash(b)))
        # Flagged history may not silently revert to the old count-only form.
        b=copy.deepcopy(wrapped(result,True));del b["result"]["append_history"][1]["prior_project_row_present"]
        del b["result"]["append_history"][1]["prior_project_total_present"]
        with self.assertRaises(ValueError):prepare_owner_capture_requests(p,e,d,s,money_receipt=raw(rehash(b)))

    def test_private_file_project_context_only_and_original_bytes_unchanged(self):
        from execution_workbench_g3_owner_cli import project_file
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0]);old=wrapped(project_owner_money_exports(p,e,d,s,caps))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);prior=root/"prior.json";new=root/"new.json";out=root/"out.json"
            prior_pin=raw_write(prior,old);before=prior.read_bytes()
            pin=raw_write(new,dict(operation="append_owner_money_captures",packet=p,experiment=e,design=d,g3_scope=s,
                captures=[],project_total_capture=c,project_cost_capture=pc))
            r=project_file(new,pin,out,money_projection=prior,money_sha256=prior_pin)["result"]
            self.assertEqual(r["money_exports"],old["result"]["money_exports"])
            self.assertIn("project_total_export",r);self.assertIn("project_row_export",r)
            self.assertEqual(prior.read_bytes(),before)
            self.assertEqual(out.stat().st_mode&0o777,0o600)
            self.assertNotIn("private actor",out.read_text())
