"""Synthetic mechanisms only; exact source-window work, not semantic efficacy."""
import copy
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_sources import collect
from execution_workbench_cli import dispatch
from test_execution_workbench import request, run
from test_execution_workbench_sources import A, B, Reader, inputs


def windows(req, ds, collection, **kw):
    from execution_workbench_sources import plan_review_windows
    return plan_review_windows(req, ds, collection,
                               expected_fingerprint=collection["collection_fingerprint"],
                               **kw)


class ReviewWindowTests(unittest.TestCase):
    def test_distinct_mechanisms_bounded_text_exact_coverage_and_sharing(self):
        for mechanism, buyer, offer in [
            ("Fixture equipment rental", "Contractors", "Temporary equipment"),
            ("Fixture monthly reconciliation", "Firms", "Reconciliation"),
            ("Fixture digital licensing", "Studios", "Nonexclusive license"),
        ]:
            with self.subTest(mechanism=mechanism):
                req = request(mechanism, buyer, offer)
                ds = [dict(task_id=t["task_id"], alternative=None, urls=[A])
                      for t in run(req)["next_tasks"]]
                body = ("Synthetic multilingual context café 水. " * 80) + "Final exception."
                reader = Reader({A: body})
                collection = collect(req, ds, reader=reader)
                before = copy.deepcopy(collection)
                rows = []
                start = 0
                while start is not None:
                    plan = windows(req, ds, collection, max_chars=256, overlap_chars=32,
                                   start_window=start, max_windows=3)
                    self.assertLessEqual(len(plan["windows"]), 3)
                    self.assertFalse(plan["independent_review_authenticated"])
                    self.assertFalse(plan["execution_authorized"])
                    self.assertEqual(len(plan["unreviewed"]), 3)
                    self.assertEqual(plan["findings"], [])
                    rows.extend(plan["windows"])
                    start = plan["next_window"]
                self.assertEqual(collection, before)
                self.assertEqual(reader.reads, [A])
                self.assertEqual(len({w["window_id"] for w in rows}), len(rows))
                covered = set()
                for w in rows:
                    self.assertLessEqual(len(w["text"]), 256)
                    self.assertEqual(w["text"], body[w["start"]:w["end"]])
                    self.assertEqual(set(w["review_ids"]),
                                     {r["review_id"] for r in collection["review_items"]})
                    covered.update(range(w["start"], w["end"]))
                self.assertEqual(covered, set(range(len(body))))
                self.assertEqual(rows[-1]["end"], len(body))
                self.assertEqual([w["index"] for w in rows], list(range(len(rows))))
                # Competent indexed manual split has identical text work;
                # separate per-association copies would consume three times
                # the text. Neither establishes semantic-time improvement.
                manual = [body[i:i+256] for i in range(0, len(body)-32, 224)]
                self.assertEqual([w["text"] for w in rows], manual)
                self.assertEqual(sum(len(w["text"]) for w in rows), sum(map(len, manual)))

    def test_missing_and_unassigned_remain_visible_and_final_short_window(self):
        req, ds = inputs()
        c = collect(req, ds, reader=Reader({A: "x"*257, B: None}))
        p = windows(req, ds, c, max_chars=256, overlap_chars=8, start_window=0, max_windows=1)
        self.assertEqual(p["total_windows"], 2)
        self.assertEqual(p["next_window"], 1)
        self.assertEqual(p["missing_reads"], c["missing_reads"])
        self.assertEqual(p["unassigned_pending_tasks"], c["unassigned_pending_tasks"])
        q = windows(req, ds, c, max_chars=256, overlap_chars=8, start_window=1, max_windows=1)
        self.assertEqual((q["windows"][0]["start"], q["windows"][0]["end"]), (248,257))
        self.assertIsNone(q["next_window"])
        self.assertEqual(len(q["unreviewed"]), 2)
        self.assertEqual(q["total_windows"], 2)

    def test_stable_page_order_multiple_sources_and_cli(self):
        req, ds = inputs()
        c = collect(req, ds, reader=Reader({A: "a"*256, B: "b"*257}))
        options = dict(max_chars=256, overlap_chars=0, start_window=1, max_windows=2)
        p = windows(req, ds, c, **options)
        self.assertEqual(p, dispatch(dict(operation="plan_review_windows", request=req,
                                          directives=ds, collection=c,
                                          expected_fingerprint=c["collection_fingerprint"], **options)))
        self.assertEqual([(w["url"], w["start"], w["end"]) for w in p["windows"]],
                         [(B,0,256),(B,256,257)])
        self.assertEqual(len(p["work_items"]), len(c["work_items"]))
        self.assertIsNone(p["next_window"])

    def test_tampering_and_invalid_pagination_fail_closed(self):
        req, ds = inputs()
        c = collect(req, ds, reader=Reader({A: "a"*300, B: None}))
        for opts in [dict(max_chars=True),dict(max_chars=31),dict(max_chars=65537),
                     dict(overlap_chars=129),dict(overlap_chars=-1),dict(start_window=-1),
                     dict(start_window=3),dict(max_windows=0),dict(max_windows=129)]:
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                windows(req, ds, c, **dict(dict(max_chars=256, overlap_chars=0,
                                               start_window=0,max_windows=1), **opts))
        stale = copy.deepcopy(c); stale["pages"][0]["text"] = "altered"
        with self.assertRaises(ValueError):
            windows(req, ds, stale,max_chars=256,overlap_chars=0,start_window=0,max_windows=1)
        altered = copy.deepcopy(c); altered["review_items"].pop()
        altered["collection_fingerprint"] = _fingerprint({k:v for k,v in altered.items()
                                                         if k!="collection_fingerprint"})
        with self.assertRaises(ValueError):
            windows(req, ds, altered,max_chars=256,overlap_chars=0,start_window=0,max_windows=1)

    def test_callable_worksheet_mutation_cannot_change_original_or_siblings(self):
        req, ds = inputs()
        c = collect(req, ds, reader=Reader({A:"a"*600, B:None}))
        before = copy.deepcopy(c)
        p = windows(req, ds, c,max_chars=256,overlap_chars=0,start_window=0,max_windows=2)
        sibling = copy.deepcopy(p["windows"][1])
        p["work_items"][0]["question"] = "changed"
        p["work_items"][0]["urls"].clear()
        p["windows"][0]["review_ids"].clear()
        self.assertEqual(c, before)
        self.assertEqual(p["windows"][1], sibling)
        self.assertEqual(windows(req, ds, c,max_chars=256,overlap_chars=0,
                                 start_window=1,max_windows=1)["windows"][0], sibling)

    def test_empty_captured_collection_has_no_windows_but_all_missing(self):
        req, ds = inputs(); c = collect(req, ds, reader=Reader({A: None,B: None}))
        p = windows(req, ds, c,max_chars=256,overlap_chars=0,start_window=0,max_windows=1)
        self.assertEqual(p["windows"], [])
        self.assertEqual(p["total_windows"], 0)
        self.assertEqual(len(p["missing_reads"]), 3)
        self.assertIsNone(p["next_window"])
