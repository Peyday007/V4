"""Owner-local staged event append controls, synthetic only."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from execution_workbench_g3 import REFERENCE_IDENTITY_PROJECTION
from execution_workbench_g3_owner_exports import project_owner_journey_exports
from execution_workbench_g3_owner_intake import review_owner_projection_receipts
from test_execution_workbench_g3_owner_cli import envelope,raw_write
from test_execution_workbench_g3_owner_intake import raw,rehash
from test_execution_workbench_g3_owner_money_exports import REVISIONS
from test_execution_workbench_cohort import fixture

def wrapper(batch,append=False):
    return dict(protocol="goal5_owner_local_projection_file_v1",
        operation="append_owner_journey_events" if append else "project_owner_journey_exports",
        input_sha256=("2" if append else "1")*64,result=batch)

def stage_fixture(rev):
    j=envelope(rev);j["g3_scope"]=dict(j["g3_scope"],reference_identity_projection=REFERENCE_IDENTITY_PROJECTION);args=[j[k] for k in ("packet","experiment","design","g3_scope")]
    parent=next(c for c in j["captures"] if any(r.get("id")=="fulfillment-a" for r in c["native_rows"]))
    parent["native_rows"].append(dict(parent["native_rows"][0],id="fulfillment-b"))
    first=j["dependent_captures"][0]
    second=dict(first,fulfillment_id="fulfillment-b",native_rows=[dict(first["native_rows"][0],id="event-b",fulfillmentId="fulfillment-b",requestKey="different-private-key")])
    return args,j["captures"],[first,second]

class OwnerAppendTests(unittest.TestCase):
    def test_two_staged_events_exact_one_shot_review(self):
        from execution_workbench_g3_owner_append import append_owner_journey_events
        from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
        for rev in REVISIONS:
            args,base,events=stage_fixture(rev)
            initial=project_owner_journey_exports(*args,base);p0=raw(wrapper(initial))
            first=append_owner_journey_events(*args,p0,[events[0]])
            p1=raw(wrapper(first,True));second=append_owner_journey_events(*args,p1,[events[1]])
            expected=project_owner_journey_exports(*args,base,dependent_captures=events)
            self.assertEqual({k:v for k,v in second.items() if k not in ("append_history","batch_projection_fingerprint")},
                {k:v for k,v in expected.items() if k!="batch_projection_fingerprint"})
            self.assertEqual(first["base_exports"],initial["base_exports"])
            self.assertEqual(first["project_commitment_export"],initial["project_commitment_export"])
            history=second["append_history"]
            self.assertEqual([x["prior_file_sha256"] for x in history],[p0[1],p1[1]])
            self.assertEqual([x["prior_event_count"] for x in history],[0,1])
            _,_,_,rs=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rs]
            actual=review_owner_projection_receipts(*args,[],records,journey_receipt=raw(wrapper(second,True)))
            direct=review_owner_projection_receipts(*args,[],records,journey_receipt=raw(wrapper(expected)))
            self.assertEqual(actual["review"],direct["review"])
            self.assertEqual(actual["owner_receipts"]["journey"]["append_history"],history)
            self.assertFalse(actual["actual_receipts_authenticated"])
            before=prepare_owner_capture_requests(*args,journey_receipt=p0)
            after=prepare_owner_capture_requests(*args,journey_receipt=raw(wrapper(second,True)))
            self.assertEqual(len(before["new_scoped_capture_request_ids"])-len(after["new_scoped_capture_request_ids"]),2)

    def test_duplicate_foreign_and_forged_prior_fail_closed(self):
        from execution_workbench_g3_owner_append import append_owner_journey_events
        from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
        args,base,events=stage_fixture(REVISIONS[0]);p0=raw(wrapper(project_owner_journey_exports(*args,base)))
        with self.assertRaises(ValueError):append_owner_journey_events(*args,p0,[])
        with self.assertRaises(ValueError):append_owner_journey_events(*args,p0,[events[0],events[0]])
        with self.assertRaises(ValueError):append_owner_journey_events(*args,p0,[dict(events[0],fulfillment_id="foreign")])
        first=append_owner_journey_events(*args,p0,[events[0]]);p1=raw(wrapper(first,True))
        with self.assertRaises(ValueError):append_owner_journey_events(*args,p1,[events[0]])
        with self.assertRaises(ValueError):append_owner_journey_events(*args,(p0[0],"0"*64),[events[0]])
        for k,v in (("prior_batch_projection_fingerprint","0"*64),("prior_event_count",1),("prior_file_sha256","invalid")):
            b=copy.deepcopy(wrapper(first,True));b["result"]["append_history"][0][k]=v
            with self.assertRaises(ValueError):prepare_owner_capture_requests(*args,journey_receipt=raw(rehash(b)))
        with self.assertRaises(ValueError):prepare_owner_capture_requests(*args,journey_receipt=raw(wrapper(first)))

    def test_private_file_only_new_events(self):
        from execution_workbench_g3_owner_cli import project_file
        args,base,events=stage_fixture(REVISIONS[0]);common=dict(zip(("packet","experiment","design","g3_scope"),args))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);prior=root/"base.json";inp=root/"new.json";out=root/"out.json"
            receipt=wrapper(project_owner_journey_exports(*args,base));prior_pin=raw_write(prior,receipt)
            pin=raw_write(inp,dict(common,operation="append_owner_journey_events",dependent_captures=events))
            prior_bytes=prior.read_bytes();r=project_file(inp,pin,out,journey_projection=prior,journey_sha256=prior_pin)
            self.assertEqual(r["operation"],"append_owner_journey_events")
            self.assertEqual(prior.read_bytes(),prior_bytes)
            self.assertEqual(len(r["result"]["event_exports"]),2)
            self.assertEqual(out.stat().st_mode&0o777,0o600)
            self.assertNotIn("private worker",out.read_text())
            with self.assertRaises(ValueError):project_file(inp,pin,root/"refused.json")
            self.assertFalse((root/"refused.json").exists())
