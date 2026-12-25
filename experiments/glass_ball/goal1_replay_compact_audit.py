#!/usr/bin/env python3
"""Replay the frozen 51836815409 candidate audit from digest-pinned inputs.

Local deterministic work only. Source IDs and hashes are emitted, not source
bodies, copied evidence or market claims. Accepted narrow review decisions are
not criterion-level proof, qualification or authorization to execute.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re

INPUT_DIGESTS = {
    "ledger": "d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295",
    "review_request": "8a796991aea36f05f871d3b52f342d67d987ddf3ccee943edf6deca0a8b32f82",
    "review_response": "d052f29291762c9b81ee58970f196ea370fba0d9f25961977f00f0d7593dec4d",
    "commercial_screen": "57ba3fa43fd02bc303617b9cdd1a3c8bcf73865f31b8a0cfdab277a72c981e35",
}
STATUSES = {
    "missing": "MISSING_NO_RETAINED_LEAD",
    "historical": "HISTORIC_SOURCE_POINTERS_REQUIRE_SCOPE_REVIEW",
    "accepted_narrow": "NARROW_PRE_RENTAL_SOURCE_REVIEW_ACCEPTED_NOT_CRITERION_PROVEN",
    "wrong_payer": "CONTRADICTORY_WRONG_PAYER_PRICE",
}
WRONG_PAYER = re.compile(r"the price is what (?:a homeowner|another buyer) pays", re.I)


def sha(value):
    return hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replay(paths):
    data = {}
    for name, expected in INPUT_DIGESTS.items():
        raw = Path(paths[name]).read_bytes()
        require(sha(raw) == expected, f"{name} SHA256 mismatch; refusing replay")
        data[name] = raw
    # Execute only the digest-pinned screening module, using the verified bytes
    # rather than reopening the input path after checking it.
    scope = {"__name__": "commercial_screen", "__file__": str(paths["commercial_screen"])}
    exec(compile(data["commercial_screen"], str(paths["commercial_screen"]), "exec"), scope)
    ledger, request, response = (json.loads(data[k]) for k in ("ledger", "review_request", "review_response"))
    book = ledger["investigations"]
    screen = scope["inventory"](book)
    dimensions = [row[0] for row in scope["DIMENSIONS"]]
    require(len(dimensions) == len(set(dimensions)) == 20, "unexpected dimension manifest")
    require(len(book["candidates"]) == 140 and len(book["dossiers"]) == 110, "unexpected population")
    require(request["context"] == response["context"] and request["context"]["GITHUB_RUN_ID"] == "51836815409"
            and request["bundle_fingerprint"] == response["bundle_fingerprint"], "review context mismatch")
    request_index = {q["id"]: q for batch in request["batches"] for q in batch}
    receipts = collections.defaultdict(dict)
    for batch in response["responses"]:
        for decision in batch["decisions"]:
            q = request_index[decision["id"]]
            if decision["decision"] == "ANSWERS_QUESTION" and q["candidate"] in book["candidates"]:
                receipts[q["candidate"]][q["id"]] = {
                    "dimension": q["decision_target"].removeprefix("dimension_"),
                    "source_sha256": q["text_sha256"],
                    "excerpt_sha256": q["excerpt_sha256"],
                    "quote_sha256": sha(decision["quote"]),
                    "source_url_sha256": sha(q["url"]),
                }
    require(sum(map(len, receipts.values())) == 44 and len(receipts) == 29, "unexpected review receipt population")
    rows = {}
    counts = collections.Counter()
    by_dimension = {k: collections.Counter() for k in dimensions}
    for name, candidate in sorted(book["candidates"].items()):
        dossiers = book["dossiers"].get(name, [])
        latest = dossiers[-1] if dossiers else {}
        result = latest.get("result") or {}
        stress = latest.get("stressed") or {}
        reason = latest.get("reason") or ""
        verdict = latest.get("verdict", "UNINVESTIGATED")
        wrong_payer = bool(WRONG_PAYER.search(reason))
        historical_source = {f["id"]: f for d in dossiers for f in d.get("findings") or []
                             if isinstance(f, dict) and f.get("id") and f.get("url") and f.get("quote")}
        flags = []
        if wrong_payer:
            flags.append("WRONG_BUYER_PRICE_REOPEN_SCOPE")
        if verdict == "ABANDONED" and (stress.get("middle") or 0) > 0:
            flags.append("REJECTION_POSITIVE_STRESSED_MIDDLE_CONFLICT")
        if verdict == "ABANDONED" and (result.get("assumed") or result.get("unknown")):
            flags.append("REJECTED_WITH_UNSOURCED_OR_UNKNOWN_INPUTS_CHALLENGE_IF_DECISIVE")
        if not dossiers:
            flags.append("NO_INVESTIGATION_NOT_DISPROVEN")
        if dossiers and not result:
            flags.append("NO_ARITHMETIC_NOT_DISPROVEN")
        if result.get("assumed"):
            flags.append("UNSOURCED_ASSUMPTION")
        if result.get("unknown"):
            flags.append("UNKNOWN_NUMERIC_INPUT")
        if verdict == "PARKED":
            flags.append("PARKED_NOT_DISPROVEN")
        if wrong_payer:
            route = "CORRECT_EXACT_PAYER_UNIT_BEFORE_ECONOMICS"
        elif "REJECTION_POSITIVE_STRESSED_MIDDLE_CONFLICT" in flags:
            route = "CHALLENGE_INCONSISTENT_HISTORICAL_REJECTION"
        elif not dossiers:
            route = "CHEAP_FIRST_SCOPE_AND_CRITERIA_CHECK"
        elif not result:
            route = "IDENTIFY_OPERATOR_SCOPE_AND_MINIMUM_MATCHED_TRANSACTION_ARITHMETIC"
        elif result.get("unknown") or result.get("assumed"):
            route = "RECOVER_DECISION_CHANGING_MISSING_OR_ASSUMED_INPUTS_NO_REJECTION_INFERENCE"
        else:
            route = "VERIFY_MATCHED_SCOPE_ARITHMETIC_AND_NONNUMERIC_PREREQUISITES"
        history = {}
        cells = {}
        review = receipts.get(name, {})
        for key in dimensions:
            info = screen[name]["dimensions"][key]
            review_ids = sorted(rid for rid, receipt in review.items() if receipt["dimension"] == key)
            status = "historical" if info["finding_count"] else "missing"
            if review_ids:
                status = "accepted_narrow"
            if key == "unit_margin" and wrong_payer:
                status = "wrong_payer"
            cells[key] = {"status": status, "retained_finding_count": info["finding_count"]}
            if info["finding_ids"]:
                cells[key]["finding_ids"] = info["finding_ids"]
            if review_ids:
                cells[key]["review_receipt_ids"] = review_ids
            for fid in info["finding_ids"]:
                f = historical_source[fid]
                history[fid] = [sha(f["quote"]), sha(f["url"])]
            counts[status] += 1
            by_dimension[key][status] += 1
        rows[name] = {
            "dossier_count": len(dossiers), "latest_ledger_verdict": verdict,
            "flags": flags, "route": route, "criteria": cells,
            "historical_sources": history, "narrow_review_receipts": review,
        }
    require(len(rows) == 140 and sum(counts.values()) == 2800, "incomplete audit")
    return {
        "schema": "candidate-criterion-recovery-audit-v1",
        "authority": "DETERMINISTIC_TRIAGE_ONLY_ALL_QUALIFICATION_UNCHANGED",
        "run_id": "51836815409", "artifact_id": "17868948686",
        "exact_input_sha256": INPUT_DIGESTS,
        "review_context": response["context"], "review_bundle_fingerprint": response["bundle_fingerprint"],
        "review_request_fingerprint": response["request_fingerprint"],
        "review_handoff": "https://github.com/Peyday007/V4/issues/2#issuecomment-8075650585",
        "provenance_note": "Frozen local candidate response is input to this replay; the handoff documents review authentication. Acceptance is exact-question-only. Historical lexical pointers are capped at eight IDs per dimension by the existing inventory; count may be larger. Input ledger retains full source history. No independent criterion or qualification is inferred.",
        "historical_source_array_fields": ["exact_quote_sha256", "source_url_sha256"],
        "dimension_keys": dimensions, "status_definitions": STATUSES,
        "statistics": {
            "candidate_count": len(rows), "investigated": len(book["dossiers"]),
            "dossiers": sum(row["dossier_count"] for row in rows.values()),
            "criterion_cell_count": sum(counts.values()), "status_counts": counts,
            "status_counts_by_dimension": by_dimension,
            "verdicts": collections.Counter(row["latest_ledger_verdict"] for row in rows.values()),
            "flags": collections.Counter(flag for row in rows.values() for flag in row["flags"]),
            "routes": collections.Counter(row["route"] for row in rows.values()),
            "narrow_review_receipt_count": sum(map(len, receipts.values())),
            "criterion_independently_proven_count": 0, "independently_qualified_count": 0,
        },
        "candidates": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in INPUT_DIGESTS:
        parser.add_argument("--" + name.replace("_", "-"), required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = replay(vars(args))
    args.output.write_text(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
