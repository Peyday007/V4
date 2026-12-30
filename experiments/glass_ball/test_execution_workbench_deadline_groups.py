"""Controlled mixed root cutoff regression; never live research."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_cache import plan_reuse
from test_execution_workbench_cache import fixture,later_wave
from test_execution_workbench_sources import Reader,A,B

class DeadlineGroupsTests(unittest.TestCase):
    def test_mixed_deadlines_preserve_fresh_body_and_each_association(self):
        from execution_workbench_cache import plan_reuse_deadline_groups,collect_reuse_deadline_groups,complete_reuse_deadline_groups
        req,old,ds=fixture();cutoff="2027-01-03T00:00:00Z"
        plan=plan_reuse_deadline_groups(req,ds,[old],recheck_by=cutoff)
        self.assertEqual([g["recheck_by"] for g in plan["groups"]],[old["recheck_by"],cutoff])
        self.assertEqual(plan["fresh_urls"],[B])
        reader=Reader({B:"Fixture fresh B"})
        batch=collect_reuse_deadline_groups(req,ds,[old],recheck_by=cutoff,reader=reader)
        self.assertEqual(reader.reads,[B])
        notes=[dict(group_fingerprint=g["group_fingerprint"],notes=later_wave(req,g["directives"],g["collection"])["notes"]) for g in batch["groups"]]
        out=complete_reuse_deadline_groups(req,ds,[old],batch,notes,recheck_by=cutoff)
        self.assertEqual(out["waves"][:1],[old])
        self.assertEqual(len(out["waves"]),3)
        self.assertFalse(out["execution_authorized"])
        future=dict(req,as_of="2027-01-01T12:00:00Z")
        self.assertEqual(plan_reuse(future,[ds[1]],out["waves"])["fresh_urls"],[])
        self.assertEqual(plan_reuse(future,[ds[0]],out["waves"])["fresh_urls"],[A])
        self.assertEqual(sum(len(g["collection"]["review_items"]) for g in batch["groups"]),2)

    def test_split_multiple_urls_same_association_and_missing_keep_bound(self):
        from execution_workbench_cache import collect_reuse_deadline_groups,complete_reuse_deadline_groups
        req,old,ds=fixture();cutoff="2027-01-03T00:00:00Z"
        ds=[dict(ds[0],urls=[A,B]),ds[1]]
        batch=collect_reuse_deadline_groups(req,ds,[old],recheck_by=cutoff,reader=Reader({B:None}))
        items=[x for g in batch["groups"] for x in g["collection"]["review_items"]+g["collection"]["missing_reads"]]
        self.assertEqual(len(items),3);self.assertEqual(len({(r["task_id"],r["alternative"],r["url"]) for r in items}),3)
        notes=[dict(group_fingerprint=g["group_fingerprint"],notes=later_wave(req,g["directives"],g["collection"])["notes"]) for g in batch["groups"]]
        out=complete_reuse_deadline_groups(req,ds,[old],batch,notes,recheck_by=cutoff)
        self.assertEqual(sum(len(h["review"]["missing_reads"]) for h in out["history"]),2)
        for bad in (notes[:1],notes+[notes[0]]):
            with self.assertRaises(ValueError):complete_reuse_deadline_groups(req,ds,[old],batch,bad,recheck_by=cutoff)
        b=copy.deepcopy(batch);b["groups"][0]["recheck_by"]=cutoff
        b["batch_fingerprint"]=_fingerprint({k:v for k,v in b.items() if k!="batch_fingerprint"})
        with self.assertRaises(ValueError):complete_reuse_deadline_groups(req,ds,[old],b,notes,recheck_by=cutoff)

    def test_capacity_and_empty_leads_and_shorter_requested_cutoff(self):
        from execution_workbench_cache import plan_reuse_deadline_groups,collect_reuse_deadline_groups
        from execution_workbench_archive import MAX_RETAINED_WAVES,pack
        req,old,ds=fixture();cutoff="2027-01-03T00:00:00Z";reader=Reader({B:"Fixture B"})
        with self.assertRaises(ValueError):collect_reuse_deadline_groups(req,ds,[old]*(MAX_RETAINED_WAVES-1),recheck_by=cutoff,reader=reader)
        self.assertEqual(reader.reads,[])
        # New requested cutoff before old root: one ordinary group, no extension.
        shorter="2026-12-31T00:00:00Z"
        plan=plan_reuse_deadline_groups(req,ds,pack([old]),recheck_by=shorter)
        self.assertEqual(len(plan["groups"]),1);self.assertEqual(plan["groups"][0]["recheck_by"],shorter)
        empty=[ds[0],dict(ds[1],urls=[])]
        with self.assertRaises(ValueError):plan_reuse_deadline_groups(req,empty,[old],recheck_by=cutoff)
        with self.assertRaises(ValueError):plan_reuse_deadline_groups(req,ds,[old],recheck_by=req["as_of"])

    def test_cli_requires_only_fresh_snapshots_and_exact_plan(self):
        from execution_workbench_cli import dispatch
        req,old,ds=fixture();common=dict(request=req,directives=ds,waves=[old],recheck_by="2027-01-03T00:00:00Z")
        plan=dispatch(dict(common,operation="plan_reuse_deadline_groups"))
        batch=dispatch(dict(common,operation="collect_reuse_deadline_groups_snapshot",snapshots={B:"Fixture B"}))
        self.assertEqual(batch["plan_fingerprint"],plan["plan_fingerprint"])
        with self.assertRaises(ValueError):dispatch(dict(common,operation="collect_reuse_deadline_groups_snapshot",snapshots={A:"Do not replace",B:"Fixture B"}))
        notes=[dict(group_fingerprint=g["group_fingerprint"],notes=later_wave(req,g["directives"],g["collection"])["notes"]) for g in batch["groups"]]
        out=dispatch(dict(common,operation="complete_reuse_deadline_groups",batch=batch,group_notes=notes))
        self.assertEqual(len(out["waves"]),3)
