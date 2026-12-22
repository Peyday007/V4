"""Prepare a retained public GB2 source excerpt for Brain's existing source importer.

This is not a claims submission, authorization grant, or verification result.
The importer receives a PROJECT_SOURCE; Brain's own gates determine any
subsequent acceptance. Never claim delivery without an authenticated receipt.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit


def prepare(state, claim_id):
    c = state["claims"][claim_id]
    review = c.get("semantic_review", {})
    if not (c.get("id") == claim_id and
            c.get("intelligence_status") == "money_knowledge" and
            c.get("statement_authority") == "exact_source_quote_only" and
            review.get("supported") is True and review.get("relevant") is True):
        raise ValueError("not an admissible retained public source")
    url = urlsplit(c["url"])
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("source provenance missing")
    if not c.get("retrieved_at") or not c.get("quote") or c["statement"] != c["quote"]:
        raise ValueError("source quote or retrieval timestamp missing")
    span = c.get("evidence_span", {})
    if not isinstance(span.get("start"), int) or span.get("end", 0)-span["start"] != len(c["quote"]):
        raise ValueError("retained evidence span inconsistent")
    cycle = next((x for x in state["cycles"] if x.get("id") == c.get("cycle")
                  and claim_id in x.get("money_knowledge_ids", [])
                  and x.get("source_url") == c["url"]), None)
    if cycle is None:
        raise ValueError("source has no matching admission cycle")
    # Source document, not a master transcript/accepted fact. No instructions
    # or private goal context imported into the production project.
    body = (
        "# Public commercial research source excerpt\n\n"
        f"Source: {c['url']}\n"
        f"Retrieved: {c['retrieved_at']}\n"
        f"GB2 reference: {claim_id}\n"
        f"GB2 cycle: {cycle['id']}\n"
        f"Research question: {cycle['research_question']}\n"
        f"Evidence character span: {span['start']}–{span['end']}\n"
        "Status: retained source excerpt; independent provider verification not "
        "established. Not approved as a numeric planning input.\n\n"
        f"Source excerpt:\n\n{c['quote']}\n"
    )
    return body, {
        "scope": "PROJECT_SOURCE",
        "source_id": claim_id,
        "source_url": c["url"],
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "verification": "source_only_not_independently_verified",
        "numeric_input_ready": False,
        "brain_delivery_verified": False,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--state", required=True)
    p.add_argument("--claim-id", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    body, manifest = prepare(json.loads(Path(a.state).read_text()), a.claim_id)
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.claim_id}.md").write_text(body, encoding="utf-8")
    (out / f"{a.claim_id}.receipt.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
