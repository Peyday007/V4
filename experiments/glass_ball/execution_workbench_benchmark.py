"""Controlled varied-overlap benchmark for Goal 5's generic research routing.

All scenarios and source bodies are synthetic held-out test inputs. Semantic
labels are predeclared, not inferred by either route. The baseline is a
competent manually scoped, cache-aware deterministic reader and reviewer,
not a deliberately repetitive or ignorant workflow. No network or actions.
"""
import argparse
from collections import defaultdict
import json
from statistics import median
from time import perf_counter

from execution_workbench import build
from execution_workbench_sources import collect, ingest_context

READY, HOLD, CONFLICT = "CONTEXT_READY", "UNRESOLVED", "CONFLICT"
SUPPORT, PARTIAL, CONTRARY = "SUPPORTS_CONTEXT", "PARTIAL", "CONTRADICTS"
ALT_A, ALT_B = "Explicit fixture route A", "Explicit fixture route B"


def fixtures():
    return [
        ("repair membership fixture", "maintenance buyers", "periodic repair access",
         [("buyer", None, "a", SUPPORT), ("competitors", None, "b", SUPPORT),
          ("permissions", ALT_A, "c", SUPPORT), ("permissions", ALT_B, "d", SUPPORT)],
         set(), {"buyer": READY, "competitors": READY, "permissions": READY}),
        ("surplus distribution fixture", "material buyers", "matched surplus shipment",
         [("buyer", None, "a", SUPPORT), ("competitors", None, "a", SUPPORT),
          ("permissions", ALT_A, "a", SUPPORT), ("permissions", ALT_B, "b", PARTIAL)],
         set(), {"buyer": READY, "competitors": READY, "permissions": HOLD}),
        ("compliance export fixture", "administrative buyers", "recurring export service",
         [("buyer", None, "b", SUPPORT), ("competitors", None, "a", SUPPORT),
          ("permissions", ALT_A, "a", SUPPORT), ("permissions", ALT_B, "c", CONTRARY)],
         {"a"}, {"buyer": READY, "competitors": HOLD, "permissions": CONFLICT}),
    ]


class FixtureReader:
    def __init__(self, bodies):
        self.bodies, self.calls = bodies, []
    def read(self, item, parse):
        url = item["url"]
        self.calls.append(url)
        if self.bodies[url] is None:
            raise ValueError("controlled unavailable source")
        return self.bodies[url]


def _packet(case):
    business, buyer, offer, rows, unavailable, expected = case
    req = {"origin": "FIXTURE", "scope": {"plan_id": business, "business": business,
           "buyer": buyer, "offer": offer, "geography": "Unknown fixture",
           "channel": "Unknown", "fulfillment": "Unknown", "payment": "Unknown",
           "objective": "Evaluate explicitly supplied fixture scope, no cash claim"},
           "as_of": "2026-12-25T13:00:00Z",
           "focus": {"permissions": {"question": "Which scoped route allows operator access?",
                                      "alternatives": [ALT_A, ALT_B],
                                      "decision": "Review exact eligibility before operation"}},
           "findings": []}
    tasks = {t["lever"]: t["task_id"] for t in build(req)["next_tasks"]}
    def url(source):
        return "https://fixture.example/" + source
    bodies = {url(s): None if s in unavailable else "Controlled fixture excerpt " + business + " " + s + "."
              for _, _, s, _ in rows}
    labels = {(tasks[l], a, url(s)): label for l, a, s, label in rows}
    directives = [{"task_id": tasks[l], "alternative": a, "urls": [url(s)]} for l, a, s, _ in rows]
    expected_associations = {key for key in labels if bodies[key[2]] is not None}
    return req, tasks, directives, bodies, labels, expected_associations, expected


def _baseline(tasks, directives, bodies, labels):
    """Cache exact pages (including failure); manually keep every scoped link."""
    reader = FixtureReader(bodies)
    cache, links, states = {}, set(), defaultdict(list)
    reverse = {v: k for k, v in tasks.items()}
    for d in directives:
        for url in d["urls"]:
            if url not in cache:
                try:
                    cache[url] = reader.read({"url": url}, None)
                except ValueError:
                    cache[url] = None
            key = (d["task_id"], d["alternative"], url)
            if cache[url] is None:
                states[reverse[d["task_id"]]].append("MISSING")
            else:
                links.add(key)
                states[reverse[d["task_id"]]].append(labels[key])
    statuses = {lever: CONFLICT if CONTRARY in vals else READY if all(v == SUPPORT for v in vals) else HOLD
                for lever, vals in states.items()}
    return len(reader.calls), links, statuses


def _workbench(req, tasks, directives, bodies, labels):
    reader = FixtureReader(bodies)
    collected = collect(req, directives, reader=reader)
    notes, links = [], set()
    for item in collected["review_items"]:
        key = (item["task_id"], item["alternative"], item["url"])
        links.add(key)
        notes.append({"review_id": item["review_id"], "quote": bodies[item["url"]],
                      "classification": labels[key], "claim": "Predeclared fixture classification only",
                      "decision_effect": "No actual commercial decision"})
    ingested = ingest_context(req, directives, collected, notes,
                              expected_fingerprint=collected["collection_fingerprint"],
                              recheck_by="2027-01-01T00:00:00Z")
    reverse = {v: k for k, v in tasks.items()}
    statuses = {lever: HOLD for lever in tasks}
    for finding in ingested["findings"]:
        statuses[reverse[finding["task_id"]]] = finding["status"]
    return len(reader.calls), links, statuses, ingested["workbench"]["metrics"]["total_levers"]


def evaluate(repeats=9):
    if type(repeats) is not int or not 1 <= repeats <= 100:
        raise ValueError("bounded positive repeat count")
    results = []
    for case in fixtures():
        req, tasks, directives, bodies, labels, expected_links, expected_status = _packet(case)
        base_times, work_times = [], []
        for _ in range(repeats):
            started = perf_counter()
            b = _baseline(tasks, directives, bodies, labels)
            base_times.append(perf_counter() - started)
            started = perf_counter()
            w = _workbench(req, tasks, directives, bodies, labels)
            work_times.append(perf_counter() - started)
        def stats(observed, times):
            return {"read_calls": observed[0], "successful_associations": len(observed[1]),
                    "association_errors": len(observed[1] ^ expected_links),
                    "status_correct": sum(observed[2].get(k) == v for k, v in expected_status.items()),
                    "statuses": observed[2], "median_cpu_fixture_ms": round(median(times) * 1000, 4)}
        results.append({"fixture": case[0], "requested_associations": len(labels),
                        "expected_successful_associations": len(expected_links),
                        "expected_statuses": expected_status, "baseline": stats(b, base_times),
                        "workbench": {**stats(w, work_times), "default_levers_retained": w[3]}})
    aggregate = {
        "requested_associations": sum(c["requested_associations"] for c in results),
        "competent_baseline_reads": sum(c["baseline"]["read_calls"] for c in results),
        "workbench_reads": sum(c["workbench"]["read_calls"] for c in results),
        "expected_successful_associations": sum(c["expected_successful_associations"] for c in results),
        "baseline_status_correct": sum(c["baseline"]["status_correct"] for c in results),
        "workbench_status_correct": sum(c["workbench"]["status_correct"] for c in results),
    }
    return {"protocol": "goal5_controlled_cache_aware_benchmark_v1", "origin": "FIXTURE",
            "repeats": repeats, "cases": results, "aggregate": aggregate,
            "limitations": "Synthetic exact-source inputs and predeclared semantic labels. "
                           "Timing measures local runtime only; no human effort, source discovery, "
                           "commercial judgment, model, live research or operations measured. "
                           "Baseline already caches; matching its read count is not an improvement.",
            "real_world_improvement_proven": False, "execution_authorized": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=9)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.repeats), indent=2, sort_keys=True))
