"""Frozen synthetic recovery fixtures against the exact previous branch implementation.

Run with the two parent modules extracted from V4 commit
43efc552f0e6ec99deebae9e48da9259c1e5fc72. No commercial research, provider
calls, actual retries, or independently authenticated source/repair receipts.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from time import perf_counter

from execution_workbench_sources import collect
from test_execution_workbench import request, run
from test_execution_workbench_sources import A, Reader
from test_execution_workbench_review_windows import windows
from test_execution_workbench_review_recovery import failure, result
from test_execution_workbench_review_failure_repair import delta, ready, repair
from test_execution_workbench_review_recovery_checkpoint import batch, config, start, append

PARENT = "43efc552f0e6ec99deebae9e48da9259c1e5fc72"
PARENT_BLOBS = ("5658e23befc6c165319f7b24c9cfd0fc7e2101d6",
                "3d8fd8740e8cbf3c44a028a566e97b3160108628")


def _load(path, name, expected):
    body = Path(path).read_bytes()
    actual = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
    if actual != expected:
        raise ValueError("parent baseline blob mismatch")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def benchmark(parent_recovery_path, parent_checkpoint_path):
    old = _load(parent_recovery_path, "frozen_review_recovery", PARENT_BLOBS[0])
    prior = _load(parent_checkpoint_path, "frozen_review_checkpoint", PARENT_BLOBS[1])
    prior._recover_from_progress = old._recover_from_progress
    rows = []
    for family, length in (("synthetic equipment rental", 117),
                           ("synthetic recurring service", 243),
                           ("synthetic licensed access", 419)):
        r = request(family, "Fixture buyers", "Fixture offer")
        d = [dict(task_id=t["task_id"], alternative=None, urls=[A])
             for t in run(r)["next_tasks"]]
        reader = Reader({A: ("Synthetic evidence sentence. " * 30)[:length]})
        c = collect(r, d, reader=reader)
        ws = windows(r, d, c, max_chars=96, overlap_chars=8,
                     start_window=0, max_windows=20)["windows"]
        # Distinct geometry/scope; all recovery actions bounded to one captured window.
        w = ws[0]; rid, sibling, *_ = w["review_ids"]
        for mode in ("empty", "truncated", "malformed", "partial", "both",
                     "policy", "transport_ceiling", "already_reviewed"):
            cls = {"empty":"EMPTY_RESPONSE", "truncated":"TRUNCATED_RESPONSE",
                   "malformed":"MALFORMED_RESPONSE"}.get(mode, "EMPTY_RESPONSE")
            a = failure(w, [rid, sibling], family+mode+" first", cls)
            attempts = [a]
            repairs = [repair(w, rid, a, family+mode+" first")]
            results = []
            if mode in ("partial", "both"):
                b = failure(w, [rid], family+mode+" second", "MALFORMED_RESPONSE")
                attempts.append(b)
                if mode == "both":
                    repairs.append(repair(w, rid, b, family+mode+" second"))
            if mode == "policy":
                attempts.append(failure(w, [rid], family+mode, "ACCESS_OR_POLICY"))
            if mode == "transport_ceiling":
                attempts.extend(failure(w, [rid], family+mode+str(i), "TRANSIENT_TRANSPORT") for i in range(2))
            if mode == "already_reviewed":
                results.append(result(w, rid))
            original = batch(attempts=attempts, results=results)
            t = perf_counter()
            baseline = prior.start_window_recovery_checkpoint(r, d, c, options=config(c), batch=original)
            base_ms = (perf_counter()-t)*1000
            current = start(r, d, c, original)
            assert baseline == current, "old v1 receipt changed"
            t = perf_counter()
            revised = append(r, d, c, current, delta(*repairs))
            repair_ms = (perf_counter()-t)*1000
            br, rr = baseline["recovery"], revised["recovery"]
            before = ready(br,w,rid); after = ready(rr,w,rid)
            expected = mode in ("empty", "truncated", "malformed", "both")
            assert after == expected
            assert not ready(rr,w,sibling)
            assert rr["canonical_progress"] == br["canonical_progress"]
            assert rr["failure_attempts"] == br["failure_attempts"]
            assert rr["metrics"]["ready_unseen_associations"] + rr["metrics"]["held_unseen_associations"] == rr["canonical_progress"]["metrics"]["unseen_associations"]
            assert not rr["execution_authorized"] and not rr["findings"]
            assert reader.reads == [A]
            try:
                prior.append_window_recovery_checkpoint(r, d, c, checkpoint=baseline,
                    batch=delta(*repairs), expected_checkpoint_fingerprint=baseline["checkpoint_fingerprint"])
            except ValueError:
                rejected = True
            else:
                rejected = False
            assert rejected
            rows.append(dict(fixture_family=family, source_characters=length,
                windows=len(ws), mode=mode, expected_ready=expected, baseline_ready=before,
                revised_ready=after, baseline_rejects_repair_delta=rejected,
                legacy_receipt_exact=True, sibling_held=True, canonical_progress_exact=True,
                original_failure_journal_exact=True, authorization_false=True,
                source_reads=1, baseline_replan_ms=round(base_ms,3),
                revised_repair_append_ms=round(repair_ms,3)))
    return dict(protocol="goal5_offline_explicit_failure_repair_benchmark_v1",
        baseline_commit=PARENT, baseline_blob_ids=list(PARENT_BLOBS),
        note="Synthetic fixture scopes, offline planner decisions only; no successful retry, research time saving, actual corrected input, real demand, or independent commercial superiority measured. Legacy baseline replan and new two-replay append are different operations; timing is diagnostic only.",
        cases=len(rows), legacy_exact=sum(x["legacy_receipt_exact"] for x in rows),
        expected_ready=sum(x["expected_ready"] for x in rows),
        baseline_ready=sum(x["baseline_ready"] for x in rows),
        revised_ready=sum(x["revised_ready"] for x in rows),
        baseline_correct=sum(x["baseline_ready"]==x["expected_ready"] for x in rows),
        revised_correct=sum(x["revised_ready"]==x["expected_ready"] for x in rows),
        sibling_holds_preserved=sum(x["sibling_held"] for x in rows),
        failure_journals_preserved=sum(x["original_failure_journal_exact"] for x in rows),
        rows=rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("parent_recovery")
    p.add_argument("parent_checkpoint")
    args = p.parse_args()
    print(json.dumps(benchmark(args.parent_recovery, args.parent_checkpoint), indent=2))
