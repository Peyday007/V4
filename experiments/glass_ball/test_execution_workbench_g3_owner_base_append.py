"""Staged exact base and dependent journey captures, controlled only."""
import copy
import tempfile
from pathlib import Path
import unittest
from execution_workbench_g3_owner_append import append_owner_journey_events
from execution_workbench_g3_owner_exports import project_owner_journey_exports
from execution_workbench_g3_owner_intake import review_owner_projection_receipts
from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
from test_execution_workbench_g3_owner_append import wrapper,stage_fixture
from test_execution_workbench_g3_owner_money_exports import REVISIONS
from test_execution_workbench_g3_owner_intake import raw,rehash
from test_execution_workbench_g3_owner_cli import raw_write
from test_execution_workbench_cohort import fixture

class OwnerBaseAppendTests(unittest.TestCase):
    def test_mixed_legacy_and_new_base_after_events(self):
        for rev in REVISIONS:
            args,base,events=stage_fixture(rev)
            parent=next(c for c in base if any(r.get("id")=="fulfillment-a" for r in c["native_rows"]))
            other=[c for c in base if c is not parent]
            initial=project_owner_journey_exports(*args,[parent])
            first=append_owner_journey_events(*args,raw(wrapper(initial)),events[:1])
            middle=append_owner_journey_events(*args,raw(wrapper(first,True)),[],base_captures=other)
            final=append_owner_journey_events(*args,raw(wrapper(middle,True)),events[1:])
            direct=project_owner_journey_exports(*args,[parent]+other,dependent_captures=events)
            self.assertEqual({k:v for k,v in final.items() if k not in ("append_history","batch_projection_fingerprint")},
                             {k:v for k,v in direct.items() if k!="batch_projection_fingerprint"})
            self.assertEqual(first["append_history"][0],final["append_history"][0])
            self.assertNotIn("prior_base_count",first["append_history"][0])
            self.assertEqual([x.get("prior_base_count") for x in final["append_history"]],[None,1,len(base)])
            self.assertEqual(middle["event_exports"],first["event_exports"])
            self.assertEqual(middle["base_exports"][:1],initial["base_exports"])
            _,_,_,rs=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rs]
            result=review_owner_projection_receipts(*args,[],records,journey_receipt=raw(wrapper(final,True)))
            baseline=review_owner_projection_receipts(*args,[],records,journey_receipt=raw(wrapper(direct)))
            self.assertEqual(result["review"],baseline["review"])
            self.assertFalse(result["actual_receipts_authenticated"])
            self.assertEqual(prepare_owner_capture_requests(*args,journey_receipt=raw(wrapper(final,True)))["new_scoped_capture_request_ids"],
                             prepare_owner_capture_requests(*args,journey_receipt=raw(wrapper(direct)))["new_scoped_capture_request_ids"])

    def test_new_base_and_dependents_in_same_stage_and_faults(self):
        args,base,events=stage_fixture(REVISIONS[0])
        parent=next(c for c in base if any(r.get("id")=="fulfillment-a" for r in c["native_rows"]))
        other=[c for c in base if c is not parent]
        initial=project_owner_journey_exports(*args,other)
        final=append_owner_journey_events(*args,raw(wrapper(initial)),events,base_captures=[parent])
        ref=raw(wrapper(final,True));direct=project_owner_journey_exports(*args,other+[parent],dependent_captures=events)
        self.assertEqual({k:v for k,v in final.items() if k not in ("append_history","batch_projection_fingerprint")},
                         {k:v for k,v in direct.items() if k!="batch_projection_fingerprint"})
        for capture in (parent,dict(parent,request_id="0"*64)):
            with self.assertRaises(ValueError):append_owner_journey_events(*args,ref,[],base_captures=[capture])
        for k,v in (("prior_base_count",0),("prior_event_count",2),("prior_project_commitment_present",False),
                    ("prior_project_commitment_present",1)):
            b=copy.deepcopy(wrapper(final,True));b["result"]["append_history"][0][k]=v
            with self.assertRaises(ValueError):prepare_owner_capture_requests(*args,journey_receipt=raw(rehash(b)))
        with self.assertRaises(ValueError):append_owner_journey_events(*args,raw(wrapper(project_owner_journey_exports(*args,[]))),
                events,base_captures=[parent])

    def test_rehashed_prior_event_before_exact_parent_is_refused_on_all_paths(self):
        from execution_intelligence import _fingerprint
        for rev in REVISIONS:
            args,base,events=stage_fixture(rev)
            # Base order [action, commitment, fulfillment], valid final scope.
            initial=project_owner_journey_exports(*args,base[:1])
            final=append_owner_journey_events(*args,raw(wrapper(initial)),events,base_captures=[base[2]])
            for empty in (False,True):
                if empty:
                    es=[dict(events[0],native_rows=[]),events[1]]
                    final=append_owner_journey_events(*args,raw(wrapper(initial)),es,base_captures=[base[2]])
                forged=copy.deepcopy(final)
                prefix={k:v for k,v in forged.items() if k not in ("append_history","batch_projection_fingerprint","project_commitment_export")}
                prefix["base_exports"]=forged["base_exports"][:1];prefix["event_exports"]=forged["event_exports"][:1]
                prefix["capture_receipts"]=forged["capture_receipts"][:1]+forged["capture_receipts"][len(forged["base_exports"]):len(forged["base_exports"])+1]
                for k in ("native_rows_supplied","distinct_rows_projected"):prefix[k]=sum(r[k] for r in prefix["capture_receipts"])
                history=forged["append_history"][0];history["prior_event_count"]=1
                history["prior_batch_projection_fingerprint"]=_fingerprint(prefix)
                ref=raw(rehash(wrapper(forged,True)))
                _,_,_,rs=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rs]
                with self.assertRaises(ValueError):prepare_owner_capture_requests(*args,journey_receipt=ref)
                with self.assertRaises(ValueError):review_owner_projection_receipts(*args,[],records,journey_receipt=ref)
                with self.assertRaises(ValueError):append_owner_journey_events(*args,ref,[],base_captures=[base[1]])
    def test_private_cli_preserves_prior_file(self):
        from execution_workbench_g3_owner_cli import project_file
        args,base,events=stage_fixture(REVISIONS[0]);common=dict(zip(("packet","experiment","design","g3_scope"),args))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);prior=root/"prior.json";inp=root/"new.json";out=root/"out.json"
            pin=raw_write(prior,wrapper(project_owner_journey_exports(*args,base[:1])));old=prior.read_bytes()
            i=raw_write(inp,dict(common,operation="append_owner_journey_events",dependent_captures=events,base_captures=base[1:]))
            result=project_file(inp,i,out,journey_projection=prior,journey_sha256=pin)["result"]
            self.assertEqual(len(result["base_exports"]),len(base))
            self.assertEqual(len(result["event_exports"]),len(events))
            self.assertEqual(prior.read_bytes(),old)
            self.assertEqual(out.stat().st_mode&0o777,0o600)
