"""Synthetic transport fixtures, not evidence about any real business."""
import copy
import unittest

from test_execution_workbench import request, run

A = "https://one.example/terms"
B = "https://two.example/terms"


class Reader:
    def __init__(self, pages):
        self.pages = pages
        self.reads = []
    def read(self, item, parse):
        self.reads.append(item["url"])
        body = self.pages[item["url"]]
        if body is None:
            raise ValueError("fixture retrieval failed")
        return body


def inputs():
    req = request()
    req["focus"]["permissions"] = {
        "question": "What operator access conditions apply?",
        "alternatives": ["Owned", "Authorized brokerage"],
        "decision": "Select a permitted fulfillment route or hold",
    }
    tasks = {r["lever"]: r for r in run(req)["next_tasks"]}
    directives = [
        {"task_id": tasks["permissions"]["task_id"], "alternative": "Owned", "urls": [A]},
        {"task_id": tasks["permissions"]["task_id"], "alternative": "Authorized brokerage", "urls": [B]},
        {"task_id": tasks["buyer"]["task_id"], "alternative": None, "urls": [A]},
    ]
    return req, directives


class SourceTests(unittest.TestCase):
    def test_exact_shared_fetch_preserves_separate_question_and_alternative_jobs(self):
        from execution_workbench_sources import collect
        req, ds = inputs()
        reader = Reader({A: "Fixture A. Operator access requires ownership.",
                         B: "Fixture B. Agreement required."})
        result = collect(req, ds, reader=reader)
        self.assertCountEqual(reader.reads, [A, B])
        self.assertEqual(result["metrics"], {"requested_reads": 3, "unique_reads": 2,
                                             "retrieved_pages": 2, "avoided_duplicate_reads": 1})
        self.assertEqual(len(result["work_items"]), 3)
        self.assertEqual(len({w["work_id"] for w in result["work_items"]}), 3)
        self.assertEqual(len(result["review_items"]), 3)
        self.assertEqual(len(result["unassigned_pending_tasks"]), 1)
        self.assertFalse(result["source_context_authenticated"])
        self.assertFalse(result["execution_authorized"])

    def test_failure_keeps_each_affected_work_item_pending(self):
        from execution_workbench_sources import collect
        req, ds = inputs()
        r = collect(req, ds, reader=Reader({A: None, B: "Fixture terms."}))
        self.assertEqual(len(r["review_items"]), 1)
        self.assertEqual(len(r["missing_reads"]), 2)
        self.assertEqual(len(r["retrieval_errors"]), 1)
        self.assertEqual(r["metrics"]["retrieved_pages"], 1)

    def test_invalid_or_stale_directives_refused_before_retrieval(self):
        from execution_workbench_sources import collect
        req, ds = inputs()
        reader = Reader({})
        bad = [
            [dict(ds[0], alternative="Unlisted")],
            [dict(ds[0], task_id=run(req)["tasks"][-1]["task_id"])],
            [dict(ds[0], urls=["https://private.internal/terms"])],
            [dict(ds[0], urls=[A, A])],
            [ds[0], ds[0]],
        ]
        for directives in bad:
            with self.subTest(directives=directives), self.assertRaises(ValueError):
                collect(req, directives, reader=reader)
        changed = copy.deepcopy(req)
        changed["scope"]["offer"] = "Different offer"
        with self.assertRaises(ValueError):
            collect(changed, ds, reader=reader)
        self.assertEqual(reader.reads, [])

    def test_review_quote_bound_to_exact_work_and_page(self):
        from execution_workbench_sources import collect, review
        req, ds = inputs()
        r = collect(req, ds, reader=Reader({A: "Fixture A. Own equipment.", B: "Fixture B. Agreement required."}))
        item = next(x for x in r["review_items"] if x["url"] == A)
        note = {"review_id": item["review_id"], "quote": "Own equipment.",
                "classification": "PARTIAL", "claim": "Fixture access condition",
                "decision_effect": "Check whether ownership is necessary"}
        res = review(req, ds, r, [note], expected_fingerprint=r["collection_fingerprint"])
        self.assertEqual(len(res["reviewed"]), 1)
        self.assertEqual(len(res["unreviewed"]), 2)
        self.assertFalse(res["independent_review_authenticated"])
        self.assertEqual(res["findings"], [])
        with self.assertRaises(ValueError):
            review(req, ds, r, [dict(note, quote="Agreement required.")],
                   expected_fingerprint=r["collection_fingerprint"])
        changed = copy.deepcopy(r); changed["pages"][0]["text"] = "Altered"
        with self.assertRaises(ValueError):
            review(req, ds, changed, [note], expected_fingerprint=r["collection_fingerprint"])

    def test_multiple_mechanisms_same_coverage_vs_per_question_read(self):
        from execution_workbench_sources import collect
        for name, buyer, offer in [("Equipment rental", "Contractors", "Short-term rental"),
                                    ("Subscription reconciliation", "Small firms", "Monthly reconciliation"),
                                    ("Digital licensing", "Studios", "Nonexclusive license")]:
            with self.subTest(mechanism=name):
                req = request(name, buyer, offer)
                tasks = run(req)["next_tasks"]
                ds = [{"task_id": t["task_id"], "alternative": None, "urls": [A]} for t in tasks]
                pages = {A: "Synthetic scope context for " + name}
                baseline = Reader(pages)
                for d in ds:
                    for url in d["urls"]:
                        baseline.read({"url": url}, None)
                reader = Reader(pages)
                r = collect(req, ds, reader=reader)
                self.assertEqual(len(baseline.reads), 3)
                self.assertEqual(len(reader.reads), 1)
                self.assertEqual(len(r["review_items"]), 3)
                self.assertEqual(len(r["unassigned_pending_tasks"]), 0)
                self.assertEqual({i["task_id"] for i in r["review_items"]}, {t["task_id"] for t in tasks})
                self.assertEqual(len(run(req)["tasks"]), 19)


if __name__ == "__main__":
    unittest.main()
