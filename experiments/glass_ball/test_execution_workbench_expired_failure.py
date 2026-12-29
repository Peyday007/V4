"""Synthetic transport-history regression, no commercial/source claims."""
import unittest
from execution_workbench_cache import plan_reuse, plan_retained_reviews, collect_retained_version
from execution_workbench_retention import merge_context
from test_execution_workbench_ingest import collection_and_notes
from test_execution_workbench_sources import A, B, inputs
from test_execution_workbench_retention import wave


def failure(req, ds):
    r, n = collection_and_notes(req, ds, {A: None})
    return dict(request=req, directives=ds, collection=r, notes=n,
                expected_fingerprint=r["collection_fingerprint"],
                recheck_by="2027-01-03T00:00:00Z")


class ExpiredFailureTests(unittest.TestCase):
    def setUp(self):
        self.req, self.ds = inputs()
        self.initial = wave(self.req, self.ds[:2], "2027-01-05T00:00:00Z")
        self.failed = failure(dict(self.req, as_of="2027-01-02T00:00:00Z"), self.ds[:1])
        self.now = dict(self.req, as_of="2027-01-04T00:00:00Z")

    def test_expiry_does_not_restore_older_read_or_context(self):
        for at in ("2027-01-02T00:00:00Z", "2027-01-04T00:00:00Z"):
            with self.subTest(at=at):
                q = dict(self.req, as_of=at)
                waves = [self.initial, self.failed]
                m = merge_context(q, waves)
                self.assertFalse(any(f["status"] == "CONTEXT_READY" for f in m["findings"]))
                p = plan_reuse(q, self.ds[:2], waves)
                self.assertEqual(p["fresh_urls"], [A])
                self.assertEqual([x["page"]["url"] for x in p["hits"]], [B])
                w = plan_retained_reviews(q, waves)
                self.assertEqual([r["url"] for r in w["fresh_rechecks"]], [A])

    def test_expired_failure_blocks_explicit_old_version_selection(self):
        p = plan_reuse(self.now, self.ds[:1], [self.initial])
        root = p["hits"][0]["lineage"]
        selector = {k: root[k] for k in ("url", "text_sha256", "original_wave_fingerprint")}
        with self.assertRaises(ValueError):
            collect_retained_version(self.now, self.ds[:1], [self.initial,self.failed], [selector])

    def test_strictly_later_original_and_exact_review_recover(self):
        fresh = wave(self.now, self.ds[:1], "2027-01-06T00:00:00Z")
        waves = [fresh, self.failed, self.initial]
        m = merge_context(self.now, waves)
        self.assertEqual([f["status"] for f in m["findings"]], ["CONTEXT_READY"])
        self.assertEqual(plan_reuse(self.now, self.ds[:2], waves)["fresh_urls"], [])
        self.assertEqual(plan_retained_reviews(self.now, waves)["fresh_rechecks"], [])

    def test_prior_ready_hold_recovers_only_after_exact_later_review(self):
        ready = merge_context(self.req,[self.initial])["next_request"]
        current = dict(ready,as_of=self.now["as_of"])
        hold = merge_context(current,[self.initial,self.failed])
        self.assertEqual([f["status"] for f in hold["findings"]],["UNRESOLVED"])
        self.assertEqual(hold["findings"][0]["valid_until"],self.initial["recheck_by"])
        other = wave(self.now,self.ds[2:],"2027-01-06T00:00:00Z")
        waves = [self.initial,self.failed,other]
        worksheet = plan_retained_reviews(current,waves)
        self.assertEqual(len(worksheet["batches"]),1)
        self.assertEqual(worksheet["fresh_rechecks"],[])
        batch=worksheet["batches"][0]
        self.assertEqual(batch["directives"],self.ds[:1])
        self.assertEqual(batch["reader_calls"],0)
        # The later body is reusable, but a different association's review
        # cannot resolve the permission hold.
        pending=merge_context(current,waves)
        self.assertEqual([f["status"] for f in pending["findings"] if
                          f["task_id"]==self.ds[0]["task_id"]],["UNRESOLVED"])
        retained = collect_retained_version(worksheet["active_request"],batch["directives"],
                                            waves,batch["selections"])
        self.assertEqual(retained["metrics"]["reader_calls"],0)
        notes=[dict(review_id=x["review_id"],quote="Fixture A terms.",
                    classification="SUPPORTS_CONTEXT",claim="Synthetic context only",
                    decision_effect="Review before acting") for x in retained["review_items"]]
        reviewed=dict(request=worksheet["active_request"],directives=batch["directives"],
                      collection=retained,notes=notes,expected_fingerprint=retained["collection_fingerprint"],
                      recheck_by=batch["recheck_by"])
        recovered=merge_context(worksheet["active_request"],waves+[reviewed])
        self.assertEqual(len(recovered["resolved_pending_holds"]),1)
        fresh=wave(hold["next_request"],self.ds[:1],"2027-01-06T00:00:00Z")
        recovered=merge_context(hold["next_request"],[self.initial,self.failed,fresh])
        self.assertEqual(len(recovered["resolved_pending_holds"]),1)
        self.assertTrue(any(t["task_id"]==self.ds[0]["task_id"] for
                            t in recovered["workbench"]["review_queue"]))

    def test_other_scope_and_future_failures_do_not_invalidate(self):
        changed, changed_ds = inputs()
        changed["scope"]["offer"] = "Distinct synthetic offer"
        from test_execution_workbench import run
        task = next(t for t in run(changed)["next_tasks"] if t["lever"]=="permissions")
        changed_ds[0]["task_id"] = task["task_id"]
        changed["as_of"]="2027-01-02T00:00:00Z"
        other = failure(changed, changed_ds[:1])
        p = plan_reuse(self.now,self.ds[:2],[self.initial,other])
        self.assertEqual(p["fresh_urls"], [])
        p = plan_reuse(self.req,self.ds[:2],[self.initial,self.failed])
        self.assertEqual(p["fresh_urls"], [])


if __name__ == "__main__":
    unittest.main()
