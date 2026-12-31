"""Goal 5: exact retained-source routing to alternative-specific research questions.

Scope/claim judgments are explicit, untrusted review input. This inexpensive
CPU stage preserves unknowns and counterevidence; it cannot independently
admit evidence, establish current terms, qualify opportunities or authorize any
real action. Authenticated review remains owned by G1/G2/G3 boundaries.
"""
import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

from execution_intelligence import (RESEARCH, NOT_AUTHORIZED, _fingerprint, _ids,
                                    _text, _time, _exact_json, _ledger_research_intake_from_state, _publish_private_receipt)

ALT_FIELDS = ("provider", "buyer", "offer", "geography", "channel", "fulfillment", "payment")
EVIDENCE_KINDS = {"ADVERTISED_TERMS", "PRIMARY_RULE_CONTEXT", "OBSERVATION_UNAUTHENTICATED",
                  "CONTROLLED_OUTCOME_UNAUTHENTICATED", "SECONDARY_CONTEXT", "UNKNOWN"}
RELATIONS = {"SUPPORTS", "CONTRADICTS", "PARTIAL"}
SCOPE_STATUSES = {"ALTERNATIVE_CONTEXT", "OUT_OF_SCOPE", "UNKNOWN_SCOPE"}
ASSOCIATION_REVIEW_V2 = "goal5_alternative_source_review_decisions_v2"
ASSOCIATION_JOURNAL_V1 = "goal5_alternative_source_review_journal_v1"
ASSOCIATION_RECONCILED_JOURNAL_V1 = "goal5_alternative_source_review_reconciled_journal_v1"


def _exact_fields(row, fields):
    if not isinstance(row, dict) or set(row) != set(fields):
        raise ValueError("missing or unexpected review fields")


def _definitions(alternatives, questions):
    if not isinstance(alternatives, list) or not alternatives or not isinstance(questions, list) or not questions:
        raise ValueError("explicit alternatives and material questions required")
    alts, qs = {}, {}
    for alt in alternatives:
        _exact_fields(alt, ("id", *ALT_FIELDS, "source_urls"))
        aid = _ids([alt["id"]])[0]
        urls = alt["source_urls"]
        # An explicitly empty list means no linked source; never infer one.
        # Missing fields, malformed or duplicate URLs still fail closed.
        if (aid in alts or not isinstance(urls, list)
                or any(not isinstance(u, str) or not re.fullmatch(r"https?://[^/\s]+(?:/[^\s]*)?", u)
                       for u in urls) or len(set(urls)) != len(urls)):
            raise ValueError("unique alternative identities and explicit exact source URL list required (may be empty)")
        alts[aid] = {"id": aid, **{k: _text(alt[k]) for k in ALT_FIELDS}, "source_urls": list(urls)}
    levers = {r[0] for r in RESEARCH}
    for q in questions:
        _exact_fields(q, ("id", "alternative_id", "lever", "claim", "question", "decision", "depends_on"))
        qid, aid = _ids([q["id"], q["alternative_id"]])
        deps = list(_ids(q["depends_on"]))
        if qid in qs or aid not in alts or not isinstance(q["lever"], str) or q["lever"] not in levers or len(deps) != len(set(deps)):
            raise ValueError("unknown alternative/lever or duplicate question/dependency")
        qs[qid] = {"id": qid, "alternative_id": aid, "lever": q["lever"],
                   **{k: _text(q[k]) for k in ("claim", "question", "decision")}, "depends_on": deps}
    if {q["alternative_id"] for q in qs.values()} != set(alts):
        raise ValueError("each alternative needs a decision-changing question")
    for q in qs.values():
        if any(d not in qs or qs[d]["alternative_id"] != q["alternative_id"] for d in q["depends_on"]):
            raise ValueError("question dependencies must be in the identical alternative")
    remaining = set(qs)
    while remaining:
        ready = {qid for qid in remaining if not (set(qs[qid]["depends_on"]) & remaining)}
        if not ready:
            raise ValueError("cyclic question dependencies")
        remaining -= ready
    return alts, qs


def prepare_review(ledger_bytes, candidate, *, expected_ledger_sha256, alternatives, questions):
    """Recompute a read-only question/source packet on the exact retained ledger."""
    _,request=_prepare_review_exact(ledger_bytes,candidate,expected_ledger_sha256,alternatives,questions)
    return request


def _prepare_review_exact(ledger_bytes,candidate,expected_ledger_sha256,alternatives,questions):
    state=_exact_json(ledger_bytes,expected_ledger_sha256)
    return _prepare_review_from_state(state,candidate,expected_ledger_sha256,alternatives,questions)


def _prepare_review_from_state(state,candidate,expected_ledger_sha256,alternatives,questions):
    """Private invocation-local projection of the same verified parsed bytes."""
    intake=_ledger_research_intake_from_state(state,candidate,
                                             expected_ledger_sha256=expected_ledger_sha256)
    alts, qs = _definitions(alternatives, questions)
    # Intake checked exact dossier identity and finding fields. Recover the
    # exact quote from the same private parsed state, not a second ledger
    # parse or a new page. Verify all quote/finding digests below.
    dossiers = state["investigations"]["dossiers"][candidate]
    findings = [f for d in dossiers for f in d["findings"]]
    refs = intake["source_references"]
    if len(findings) != len(refs):
        raise ValueError("incomplete retained findings")
    sources = []
    for i, (finding, ref) in enumerate(zip(findings, refs)):
        if (_fingerprint(finding) != ref["finding_sha256"] or
                hashlib.sha256(finding["quote"].encode("utf-8")).hexdigest() != ref["quote_sha256"]):
            raise ValueError("retained quote/finding mismatch")
        # Exact duplicate findings also remain separate occurrences.
        sources.append({"reference_key": _fingerprint({"ordinal": i, "reference": ref}),
                        "reference": ref, "quote": finding["quote"]})
    request = {"protocol": "goal5_alternative_source_review_v1",
               "candidate": candidate, "ledger_sha256": expected_ledger_sha256,
               "intake_fingerprint": _fingerprint(intake),
               "alternatives": list(alts.values()), "questions": list(qs.values()),
               "all_levers": intake["packet"]["research"], "sources": sources,
               "authority": NOT_AUTHORIZED}
    request["request_fingerprint"] = _fingerprint(request)
    return intake,request


def _association_memberships(alts, refs):
    """Exact URL declaration membership only; does not determine relevance."""
    by_url = {}
    for aid, alt in alts.items():
        for url in alt["source_urls"]:
            by_url.setdefault(url, []).append(aid)
    return {key: by_url.get(ref["url"], [None]) for key, ref in refs.items()}


def _review_worksheet_from_rebuild(request, association_review=False):
    """Private layout of an already rebuilt exact request, not a new gate.

    A sole recorded page hash permits shared page context presentation only.
    Every quote, original timestamp, scope, occurrence ID and potential
    alternative remains independent. Unknown/ambiguous hashes never coalesce.
    """
    groups={}
    memberships = {}
    questions_by_alt = {}
    covered_alts = set()
    association_count = 0
    if association_review:
        memberships = _association_memberships(
            {a["id"]: a for a in request["alternatives"]},
            {s["reference_key"]: s["reference"] for s in request["sources"]})
        for q in request["questions"]:
            questions_by_alt.setdefault(q["alternative_id"], []).append(q["id"])
    for ordinal,source in enumerate(request["sources"]):
        ref=source["reference"];url=ref["url"];versions=ref["page_sha256"]
        if len(versions)==1:
            key=("EXACT_RECORDED_PAGE_CONTEXT",url,versions[0])
        else:
            key=("AMBIGUOUS_PAGE_VERSION" if versions else "UNVERSIONED_PAGE_CONTEXT",
                 url,source["reference_key"])
        if key not in groups:
            groups[key]=dict(group_id=_fingerprint({"request":request["request_fingerprint"],"key":key}),
                context_status=key[0],url=url,recorded_page_sha256=list(versions),
                candidate_alternative_ids=[a["id"] for a in request["alternatives"]
                                           if url in a["source_urls"]],
                occurrences=[])
        occurrence=dict(ordinal=ordinal,source=deepcopy(source))
        if association_review:
            candidates=memberships[source["reference_key"]]
            occurrence["association_slots"]=[
                dict(reference_key=source["reference_key"],alternative_id=aid,
                     scope_status="UNREVIEWED",candidate_question_ids=list(questions_by_alt.get(aid, [])))
                for aid in candidates]
            covered_alts.update(aid for aid in candidates if aid is not None)
            association_count+=len(candidates)
        groups[key]["occurrences"].append(occurrence)
    out=dict(protocol="goal5_retained_quote_page_context_worksheet_v1",
             candidate=request["candidate"],ledger_sha256=request["ledger_sha256"],
             request_fingerprint=request["request_fingerprint"],
             alternatives=deepcopy(request["alternatives"]),questions=deepcopy(request["questions"]),
             all_levers=deepcopy(request["all_levers"]),groups=list(groups.values()),
             page_context_group_count=len(groups),quote_judgment_count=len(request["sources"]),
             source_admission_authenticated=False,page_bodies_loaded=False,
             quote_judgment_reuse_authorized=False,execution_authorized=False,
             source_reads=0,authority=NOT_AUTHORIZED,
             limitation="Recorded URL/hash grouping is presentation only. Each quote occurrence and each criterion must receive its own review; no source content, current terms, independence, human savings or qualification inferred.")
    if association_review:
        out.pop("quote_judgment_count")
        out.update(protocol="goal5_retained_quote_page_context_worksheet_v2",
                   review_protocol=ASSOCIATION_REVIEW_V2,
                   quote_occurrence_count=len(request["sources"]),
                   association_judgment_count=association_count,
                   questions_without_candidate_occurrences=[
                       q["id"] for q in request["questions"] if q["alternative_id"] not in covered_alts],
                   limitation="Each exact occurrence/declared alternative slot requires its own scope judgment. Candidate question IDs are obligations to consider, not evidence links. Unmatched and source-free questions remain unresolved. No source content, current terms, independence, human savings or qualification inferred.")
    return dict(out,worksheet_fingerprint=_fingerprint(out))


def prepare_review_worksheet(ledger_bytes,request,*,expected_ledger_sha256,association_review=False):
    """Build exact page-context worksheet; opt in to per-alternative obligations."""
    if type(association_review) is not bool:
        raise ValueError("explicit boolean association-review option required")
    if not isinstance(request,dict):
        raise ValueError("missing request")
    try:
        rebuilt=prepare_review(ledger_bytes,request["candidate"],expected_ledger_sha256=expected_ledger_sha256,
                               alternatives=request["alternatives"],questions=request["questions"])
    except KeyError as exc:
        raise ValueError("incomplete request") from exc
    if request!=rebuilt:
        raise ValueError("stale or changed exact review request")
    return _review_worksheet_from_rebuild(rebuilt, association_review)


def prepare_review_batch(ledger_bytes,cases,*,expected_ledger_sha256,include_worksheets=False,association_review=False):
    """Prepare exact source-review packets for explicitly supplied cases once.

    Caller provides each candidate and its alternatives/questions; no
    enumeration, ranking, semantic classification or admission. Missing
    evidence and malformed individual cases remain explicit errors.
    """
    if type(include_worksheets) is not bool or type(association_review) is not bool:
        raise ValueError("explicit boolean worksheet options required")
    if association_review and not include_worksheets:
        raise ValueError("association review requires explicit worksheet inclusion")
    if not isinstance(cases,list) or not 1<=len(cases)<=128:
        raise ValueError("explicit bounded batch of 1 to 128 review cases required")
    for case in cases:
        _exact_fields(case,("candidate","alternatives","questions"))
    ids=_ids([case["candidate"] for case in cases])
    if len(ids)!=len(set(ids)):
        raise ValueError("unique explicit review case candidates required")
    state=_exact_json(ledger_bytes,expected_ledger_sha256)
    book=state.get("investigations")
    if (not isinstance(book,dict) or not isinstance(book.get("candidates"),dict)
            or not isinstance(book.get("dossiers"),dict)):
        raise ValueError("malformed shared ledger investigation index")
    rows=[]
    for case in cases:
        candidate=case["candidate"]
        try:
            _,request=_prepare_review_from_state(state,candidate,expected_ledger_sha256,
                                                  case["alternatives"],case["questions"])
        except ValueError as exc:
            rows.append(dict(candidate=candidate,status="INTAKE_ERROR",request=None,error=str(exc)))
        else:
            row=dict(candidate=candidate,status="CONTEXT_ONLY",request=request,error=None)
            if include_worksheets:row["worksheet"]=_review_worksheet_from_rebuild(request, association_review)
            rows.append(row)
    contexts=sum(r["status"]=="CONTEXT_ONLY" for r in rows)
    out=dict(protocol="goal5_explicit_quote_review_batch_v1",ledger_sha256=expected_ledger_sha256,
             status=("CONTEXT_ONLY" if contexts==len(ids) else "PARTIAL_INTAKE" if contexts else "NO_CASE_CONTEXT"),
             case_count=len(ids),context_count=contexts,intake_error_count=len(ids)-contexts,
             cases=rows,selection=None,source_admission_authenticated=False,
             execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,batch_fingerprint=_fingerprint(out))


def route_review(ledger_bytes, request, review, *, expected_ledger_sha256, as_of):
    """Reconcile scope judgments against a freshly rebuilt exact source packet.

    There is no trusted admission here: even a complete, fresh-looking review
    is only a source-linked diagnostic. Unreviewed/expired/conflicting inputs
    are retained, and no question or dependency is marked proven.
    """
    if not isinstance(request, dict):
        raise ValueError("missing request")
    try:
        rebuilt = prepare_review(ledger_bytes, request["candidate"], expected_ledger_sha256=expected_ledger_sha256,
                                 alternatives=request["alternatives"], questions=request["questions"])
    except KeyError as exc:
        raise ValueError("incomplete request") from exc
    return _route_review_from_rebuild(request,review,rebuilt,expected_ledger_sha256,as_of)


def _detached_review_rounds(rounds):
    """Copy each validated judgment independently, even if caller reused objects."""
    return [{**deepcopy({k:v for k,v in rd.items() if k != "decisions"}),
             "decisions": [deepcopy(row) for row in rd["decisions"]]} for rd in rounds]


def _detached_journal(journal):
    return {**deepcopy({k:v for k,v in journal.items() if k != "rounds"}),
            "rounds": _detached_review_rounds(journal["rounds"])}


def _route_review_from_rebuild(request,review,rebuilt,expected_ledger_sha256,as_of):
    """Private exact rebuild comparison; no public validation token."""
    if request != rebuilt:
        raise ValueError("stale or changed exact review request")
    # V1 remains byte-compatible. The opt-in V2 carrier requires one scoped
    # judgment per (exact retained occurrence, explicitly URL-linked alternative).
    # A source with no declared alternative membership has a sole null association.
    protocol = review.get("protocol") if isinstance(review, dict) else None
    revision_mode = protocol == ASSOCIATION_RECONCILED_JOURNAL_V1
    journal_mode = revision_mode or protocol == ASSOCIATION_JOURNAL_V1
    association_mode = journal_mode or protocol == ASSOCIATION_REVIEW_V2
    fields = ("request_fingerprint", "reviewed_at", "decisions")
    journal_fields = ("protocol", "request_fingerprint", "rounds")
    _exact_fields(review, (*journal_fields, "reconciliations") if revision_mode
                  else journal_fields if journal_mode else (*fields, "protocol") if association_mode else fields)
    if review["request_fingerprint"] != request["request_fingerprint"]:
        raise ValueError("review is for a different request")
    now = _time(as_of)
    if journal_mode:
        # Append-only nonoverlapping explicit judgments. The chronological
        # carrier preserves original review dates, including expired earlier
        # context; never re-date prior decisions as if freshly researched.
        rounds = review["rounds"]
        if not isinstance(rounds, list) or not 1 <= len(rounds) <= 128:
            raise ValueError("bounded journal of 1 to 128 explicit V2 rounds required")
        inputs = []
        prior_at = None
        for rd in rounds:
            _exact_fields(rd, (*fields, "protocol"))
            if rd["protocol"] != ASSOCIATION_REVIEW_V2 or rd["request_fingerprint"] != request["request_fingerprint"]:
                raise ValueError("journal round must bind the exact same V2 review request")
            reviewed_at = _time(rd["reviewed_at"])
            if (reviewed_at > now or (prior_at is not None and reviewed_at <= prior_at)
                    or not isinstance(rd["decisions"], list) or not rd["decisions"]):
                raise ValueError("journal rounds must have strictly increasing nonfuture times and explicit decisions")
            prior_at = reviewed_at
            provenance = {"reviewed_at": rd["reviewed_at"], "review_round_fingerprint": _fingerprint(rd)}
            inputs.extend((row, reviewed_at, provenance) for row in rd["decisions"])
    else:
        reviewed_at = _time(review["reviewed_at"])
        if reviewed_at > now or not isinstance(review["decisions"], list):
            raise ValueError("review time in future or malformed decisions")
        inputs = [(row, reviewed_at, {}) for row in review["decisions"]]
    alts = {a["id"]: a for a in request["alternatives"]}
    qs = {q["id"]: q for q in request["questions"]}
    refs = {s["reference_key"]: s["reference"] for s in request["sources"]}
    decisions, by_q = {}, {qid: [] for qid in qs}
    memberships = _association_memberships(alts, refs) if association_mode else {}
    revisions, revision_history = {}, {}
    if revision_mode:
        if not isinstance(review["reconciliations"], list):
            raise ValueError("explicit reconciliation list required")
        for rec in review["reconciliations"]:
            _exact_fields(rec, ("reference_key", "alternative_id", "previous_round_fingerprint",
                                "revised_round_fingerprint", "disposition", "reason"))
            key, aid = rec["reference_key"], rec["alternative_id"]
            if (not isinstance(key, str) or key not in memberships
                    or (aid is not None and not isinstance(aid, str)) or aid not in memberships[key]
                    or rec["disposition"] != "CURRENT_CONTEXT_REVISED"):
                raise ValueError("reconciliation must name the exact association and explicit disposition")
            for name in ("previous_round_fingerprint", "revised_round_fingerprint"):
                if not isinstance(rec[name], str) or not re.fullmatch(r"[0-9a-f]{64}", rec[name]):
                    raise ValueError("exact review round fingerprints required")
            _text(rec["reason"])
            token = (key, aid, rec["previous_round_fingerprint"], rec["revised_round_fingerprint"])
            if token in revisions or token[2] == token[3]:
                raise ValueError("duplicate or same-round reconciliation")
            revisions[token] = rec
    for row, reviewed_at, provenance in inputs:
        _exact_fields(row, ("reference_key", "scope_status", "alternative_id", "reason", "recheck_at", "links"))
        key, status, aid = row["reference_key"], row["scope_status"], row["alternative_id"]
        if (not isinstance(key, str) or key not in refs or not isinstance(status, str)
                or status not in SCOPE_STATUSES):
            raise ValueError("unknown, duplicate or invalid routed source")
        if association_mode and ((aid is not None and not isinstance(aid, str))
                                 or aid not in memberships[key]):
            raise ValueError("review association must match the exact declared alternative URL boundary")
        decision_key = (key, aid) if association_mode else key
        if decision_key in decisions:
            if not revision_mode:
                raise ValueError("overlapping journal judgment requires explicit reconciliation" if journal_mode
                                 else "duplicate routed source association")
            previous = decisions[decision_key]
            token = (key, aid, previous["review_round_fingerprint"], provenance["review_round_fingerprint"])
            rec = revisions.pop(token, None)
            if rec is None or token[2] == token[3]:
                raise ValueError("overlapping review requires exact explicit previous-to-revised reconciliation")
            revision_history.setdefault(decision_key, []).append(
                dict(previous_review=deepcopy({**previous, "source_admission_authenticated": False}),
                     reconciliation=deepcopy(rec)))
        _text(row["reason"])
        recorded_at = refs[key]["as_recorded_at"]
        # Dossier timestamps were produced with either UTC Z or explicit offset.
        try:
            recorded = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
            if recorded.tzinfo is None or recorded > reviewed_at:
                raise ValueError("review precedes retained record")
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid source review chronology") from exc
        cutoff = row["recheck_at"]
        if cutoff is None:
            window = "EXPIRY_UNKNOWN"
        else:
            recheck = _time(cutoff)
            if recheck <= reviewed_at:
                raise ValueError("recheck must follow review")
            window = "RECHECK_DUE" if now >= recheck else "DECLARED_REVIEW_WINDOW_ONLY"
        links = row["links"]
        if not isinstance(links, list) or (status == "ALTERNATIVE_CONTEXT" and (
                not isinstance(aid, str) or aid not in alts or not links or
                refs[key]["url"] not in alts[aid]["source_urls"])):
            raise ValueError("matched context requires exact alternative source boundary and question links")
        if status != "ALTERNATIVE_CONTEXT" and (links or (not association_mode and aid is not None)):
            raise ValueError("unmatched context cannot support any alternative")
        linked = set()
        for link in links:
            _exact_fields(link, ("question_id", "relation", "evidence_kind", "reason"))
            qid = link["question_id"]
            if (not isinstance(qid, str) or qid not in qs or qid in linked or
                    qs[qid]["alternative_id"] != aid or not isinstance(link["relation"], str) or
                    link["relation"] not in RELATIONS or not isinstance(link["evidence_kind"], str) or
                    link["evidence_kind"] not in EVIDENCE_KINDS):
                raise ValueError("wrong question scope, duplicate or unsupported evidence label")
            _text(link["reason"])
            linked.add(qid)
            by_q[qid].append({"reference_key": key, "relation": link["relation"],
                              "evidence_kind": link["evidence_kind"], "reason": link["reason"],
                              "review_window": window, "source_admission_authenticated": False, **provenance})
        decisions[decision_key] = {**deepcopy(row), "review_window": window, **provenance}
    if revisions:
        raise ValueError("unused reconciliation cannot revise an unrelated or absent decision")
    def unreviewed(key, aid):
        pending = {"reference_key": key, "scope_status": "UNREVIEWED",
                   "alternative_id": aid, "reason": "No review judgment supplied",
                   "recheck_at": None, "links": [], "review_window": "EXPIRY_UNKNOWN"}
        if journal_mode: pending.update(reviewed_at=None, review_round_fingerprint=None)
        return pending
    routing = []
    for key, ref in refs.items():
        if association_mode:
            scoped = [{**decisions.get((key, aid), unreviewed(key, aid)),
                       "source_admission_authenticated": False} for aid in memberships[key]]
            if revision_mode:
                for row in scoped:
                    row["revision_history"] = revision_history.get((key, row["alternative_id"]), [])
            routing.append({"reference_key": key, "reference": ref, "association_reviews": scoped,
                            "source_admission_authenticated": False})
        else:
            row = decisions.get(key, unreviewed(key, None))
            routing.append({**row, "reference": ref, "source_admission_authenticated": False})
    evaluated = []
    for qid, q in qs.items():
        linked = by_q[qid]
        historical = []
        if revision_mode:
            current = []
            for ref in linked:
                latest = decisions[(ref["reference_key"], q["alternative_id"])]
                if latest["review_round_fingerprint"] == ref["review_round_fingerprint"]:
                    current.append(ref)
                else:
                    historical.append(ref)
            linked = current
        relations = {r["relation"] for r in linked}
        if {"SUPPORTS", "CONTRADICTS"} <= relations:
            status, action = "CONFLICTING_CONTEXT", "RECONCILE_COUNTEREVIDENCE"
        elif "CONTRADICTS" in relations:
            status, action = "COUNTEREVIDENCE_CONTEXT_ONLY", "RECONCILE_COUNTEREVIDENCE"
        elif "SUPPORTS" in relations:
            status = "SUPPORT_CONTEXT_ONLY"
            action = ("RECHECK_EXPIRED_CONTEXT" if all(r["review_window"] == "RECHECK_DUE"
                                                       for r in linked if r["relation"] == "SUPPORTS")
                      else "VERIFY_EXACT_CLAIM")
        elif linked:
            status, action = "PARTIAL_CONTEXT_ONLY", "RESEARCH_MISSING_EVIDENCE"
        else:
            status, action = "NO_MATCHED_CONTEXT", "RESEARCH_MISSING_EVIDENCE"
        evaluated_row = {**q, "status": status, "next_action": action, "references": linked,
                         "proven": False, "dependencies_unverified": list(q["depends_on"])}
        if revision_mode:
            # A newer declared disposition changes current context only. A
            # historical adverse link still requires source-bound verification;
            # even an explicit reconciliation reason is not independent proof.
            historical_adverse = any(r["relation"] == "CONTRADICTS" for r in historical)
            evaluated_row.update(historical_references=historical,
                                 historical_counterevidence_unverified=historical_adverse,
                                 current_context_status=status)
            if historical_adverse:
                evaluated_row["status"] = ("CONFLICTING_CONTEXT" if "SUPPORTS" in relations
                                           else "COUNTEREVIDENCE_CONTEXT_ONLY")
                evaluated_row["next_action"] = "VERIFY_HISTORICAL_COUNTEREVIDENCE"
        evaluated.append(evaluated_row)
    # One explicitly ordered dependency root per alternative; no unsupported
    # declaration unlocks a dependent tactic. Preserve the rest in the queue.
    selected = {}
    for q in evaluated:
        if not q["depends_on"]:
            selected.setdefault(q["alternative_id"], q)
    out = {"protocol": ("goal5_alternative_source_routing_v2" if association_mode else
                        "goal5_alternative_source_routing_v1"), "request_fingerprint": request["request_fingerprint"],
            "review_fingerprint": _fingerprint(review), "candidate": request["candidate"],
            "ledger_sha256": expected_ledger_sha256, "as_of": as_of, "alternatives": request["alternatives"],
            "source_routing": routing, "questions": evaluated, "next_questions": list(selected.values()),
            "all_levers": request["all_levers"], "source_admission_authenticated": False,
            "candidate_rejected": False, "qualification_authenticated": False,
            "best_proven": False, "execution_authorized": False, "authority": NOT_AUTHORIZED}
    if journal_mode:
        out.update(protocol="goal5_alternative_source_routing_journal_v1",
                   review_rounds=_detached_review_rounds(review["rounds"]),journal_history_authenticated=False)
    if revision_mode:
        out.update(protocol="goal5_alternative_source_routing_reconciled_journal_v1",
                   reconciliations=deepcopy(review["reconciliations"]))
    return deepcopy(out) if association_mode else out


def append_association_review_round(ledger_bytes, request, journal, next_round, *,
                                    expected_journal_fingerprint, expected_ledger_sha256, as_of):
    """Append against caller-pinned supplied history, never authenticate it.

    No earlier round or overlapping association may be replaced. A caller
    must explicitly reconcile overlapping judgments outside this append-only
    carrier; existing source and independent-review gates remain unchanged.
    """
    _exact_fields(journal, ("protocol", "request_fingerprint", "rounds"))
    if (journal["protocol"] != ASSOCIATION_JOURNAL_V1 or not isinstance(journal["rounds"], list)
            or not 1 <= len(journal["rounds"]) < 128
            or _fingerprint(journal) != expected_journal_fingerprint):
        raise ValueError("exact bounded prior journal fingerprint required")
    updated = {**journal, "rounds": [*journal["rounds"], next_round]}
    routing = route_review(ledger_bytes, request, updated,
                           expected_ledger_sha256=expected_ledger_sha256, as_of=as_of)
    return dict(protocol="goal5_alternative_source_review_journal_append_v1",
                prior_journal_fingerprint=expected_journal_fingerprint,
                journal=_detached_journal(updated), routing=routing,
                journal_history_authenticated=False, source_admission_authenticated=False,
                execution_authorized=False, authority=NOT_AUTHORIZED)


def reconcile_association_review_round(ledger_bytes, request, journal, next_round, reconciliations, *,
                                       expected_journal_fingerprint, expected_ledger_sha256, as_of):
    """Explicitly revise current scope context against exact caller-pinned history.

    Each overlap must identify the exact previous and new round and a reason.
    Earlier scope and question context remain attached; historical adverse
    links still require verification. The caller's reconciliation is neither
    independent review nor evidence admission.
    """
    revision_mode = isinstance(journal, dict) and journal.get("protocol") == ASSOCIATION_RECONCILED_JOURNAL_V1
    fields = ("protocol", "request_fingerprint", "rounds")
    _exact_fields(journal, (*fields, "reconciliations") if revision_mode else fields)
    if (journal["protocol"] not in (ASSOCIATION_JOURNAL_V1, ASSOCIATION_RECONCILED_JOURNAL_V1)
            or not isinstance(journal["rounds"], list) or not 1 <= len(journal["rounds"]) < 128
            or _fingerprint(journal) != expected_journal_fingerprint
            or not isinstance(reconciliations, list)
            or (revision_mode and not isinstance(journal["reconciliations"], list))):
        raise ValueError("exact bounded prior journal fingerprint and explicit reconciliation list required")
    # New reconciliation records may not repair an invalid earlier history
    # and earlier records cannot be precommitted to a not-yet-appended round.
    pending_round_fingerprint = _fingerprint(next_round)
    prior_round_fingerprints = {_fingerprint(rd) for rd in journal["rounds"]}
    if any(not isinstance(rec, dict) or not isinstance(rec.get("revised_round_fingerprint"), str)
           or rec["revised_round_fingerprint"] not in prior_round_fingerprints
           for rec in journal.get("reconciliations", [])):
        raise ValueError("prior reconciliation must belong to the pinned prior rounds")
    if any(not isinstance(rec, dict) or rec.get("revised_round_fingerprint") != pending_round_fingerprint
           for rec in reconciliations):
        raise ValueError("new reconciliation must belong to the exact appended round")
    updated = dict(protocol=ASSOCIATION_RECONCILED_JOURNAL_V1,
                   request_fingerprint=journal["request_fingerprint"],
                   rounds=[*journal["rounds"], next_round],
                   reconciliations=[*journal.get("reconciliations", []), *reconciliations])
    routing = route_review(ledger_bytes, request, updated,
                           expected_ledger_sha256=expected_ledger_sha256, as_of=as_of)
    return dict(protocol="goal5_alternative_source_review_reconciliation_v1",
                prior_journal_fingerprint=expected_journal_fingerprint,
                journal=_detached_journal(updated), routing=routing,
                journal_history_authenticated=False, source_admission_authenticated=False,
                execution_authorized=False, authority=NOT_AUTHORIZED)


def prepare_association_review_resume(ledger_bytes, request, review, *,
                                      expected_ledger_sha256, as_of):
    """Project precise remaining review work from exact V2/journal context.

    Reusable here means declared-window context only, not current proof.
    Previously reviewed unknown or expired associations require explicit
    reconciliation, not a silent journal replacement. Every question and
    previous disposition survives, regardless of whether a scope task is due.
    """
    if (not isinstance(request, dict) or not isinstance(review, dict)
            or review.get("protocol") not in (ASSOCIATION_REVIEW_V2, ASSOCIATION_JOURNAL_V1, ASSOCIATION_RECONCILED_JOURNAL_V1)):
        raise ValueError("exact explicit V2 association or journal review required")
    try:
        rebuilt = prepare_review(ledger_bytes, request["candidate"],
                                 expected_ledger_sha256=expected_ledger_sha256,
                                 alternatives=request["alternatives"], questions=request["questions"])
    except KeyError as exc:
        raise ValueError("incomplete request") from exc
    return _association_resume_from_rebuild(request, review, rebuilt, expected_ledger_sha256, as_of)


def _association_resume_from_rebuild(request, review, rebuilt, expected_ledger_sha256, as_of):
    if (not isinstance(review, dict)
            or review.get("protocol") not in (ASSOCIATION_REVIEW_V2, ASSOCIATION_JOURNAL_V1, ASSOCIATION_RECONCILED_JOURNAL_V1)):
        raise ValueError("exact explicit V2 association or journal review required")
    routing = _route_review_from_rebuild(request, review, rebuilt, expected_ledger_sha256, as_of)
    worksheet = _review_worksheet_from_rebuild(rebuilt, association_review=True)
    by_pair = {(a["reference_key"], a["alternative_id"]): a
               for r in routing["source_routing"] for a in r["association_reviews"]}
    pending_groups = []
    retained = []
    pending_count = 0
    for group in worksheet["groups"]:
        pending_occurrences = []
        for occurrence in group["occurrences"]:
            tasks = []
            for slot in occurrence["association_slots"]:
                pair = (slot["reference_key"], slot["alternative_id"])
                previous = by_pair[pair]
                actions = []
                unreviewed = previous["scope_status"] == "UNREVIEWED"
                if unreviewed:
                    actions.append("SUPPLY_SCOPE_JUDGMENT")
                else:
                    if previous["scope_status"] == "UNKNOWN_SCOPE":
                        actions.append("RESOLVE_UNKNOWN_SCOPE")
                    if previous["review_window"] == "RECHECK_DUE":
                        actions.append("RECHECK_DECLARED_WINDOW")
                    elif previous["review_window"] == "EXPIRY_UNKNOWN":
                        actions.append("ESTABLISH_RECHECK_WINDOW")
                if actions:
                    tasks.append(dict(reference_key=pair[0], alternative_id=pair[1],
                                      candidate_question_ids=slot["candidate_question_ids"],
                                      previous_scope_status=previous["scope_status"],
                                      previous_review_window=previous["review_window"],
                                      reason=previous["reason"], required_actions=actions,
                                      requires_explicit_reconciliation=not unreviewed))
                    pending_count += 1
                else:
                    retained.append(dict(reference_key=pair[0], alternative_id=pair[1],
                                         scope_status=previous["scope_status"],
                                         review_window=previous["review_window"],
                                         reason=previous["reason"],
                                         reusable_context_only=True, source_admission_authenticated=False))
            if tasks:
                pending_occurrences.append(dict(ordinal=occurrence["ordinal"],
                                                source=occurrence["source"], association_tasks=tasks))
        if pending_occurrences:
            pending_groups.append({**group, "occurrences": pending_occurrences})
    question_tasks = [{**q, "question_id": q["id"],
                       "prerequisites_unverified": bool(q["depends_on"])}
                      for q in routing["questions"]]
    out = dict(protocol="goal5_alternative_source_review_resume_v1",
               ledger_sha256=expected_ledger_sha256,
               request_fingerprint=rebuilt["request_fingerprint"],
               review_fingerprint=routing["review_fingerprint"], as_of=as_of,
               routing=routing, pending_groups=pending_groups, retained_context=retained,
               total_association_count=worksheet["association_judgment_count"],
               pending_association_count=pending_count, retained_context_count=len(retained),
               questions_without_candidate_occurrences=worksheet["questions_without_candidate_occurrences"],
               question_tasks=question_tasks, source_reads=0, source_admission_authenticated=False,
               independent_review_authenticated=False, qualification_authenticated=False,
               execution_authorized=False, best_proven=False, authority=NOT_AUTHORIZED,
               limitation="Retained declared-window context is not evidence admission or current proof. All question tasks remain unproven; pending prior judgments require explicit reconciliation before replacement.")
    # Keep task/review views independent, including nested question references.
    out = {k: deepcopy(v) for k, v in out.items()}
    return dict(out, resume_fingerprint=_fingerprint(out))


def apply_association_review_resume(ledger_bytes, request, review, resume, results, *,
                                    expected_resume_fingerprint, expected_ledger_sha256,
                                    reviewed_at, as_of):
    """Ingest explicit judgments for exact previously pending association tasks.

    Build the mechanical V2 round and exact overlap records only from
    supplied decisions and reasons. Rebuild the pinned original once, check
    the actual prior resume, and derive the next resume. Never invent a
    scope/evidence judgment or independently admit evidence.
    """
    _validate_resume_intake_header(request, review, resume, expected_resume_fingerprint, reviewed_at, as_of)
    try:
        rebuilt = prepare_review(ledger_bytes, request["candidate"],
                                 expected_ledger_sha256=expected_ledger_sha256,
                                 alternatives=request["alternatives"], questions=request["questions"])
    except KeyError as exc:
        raise ValueError("incomplete request") from exc
    return _apply_association_resume_from_rebuild(request, review, resume, results, rebuilt,
        expected_resume_fingerprint=expected_resume_fingerprint, expected_ledger_sha256=expected_ledger_sha256,
        reviewed_at=reviewed_at, as_of=as_of)


def _validate_resume_intake_header(request, review, resume, expected_resume_fingerprint, reviewed_at, as_of):
    protocols = (ASSOCIATION_REVIEW_V2, ASSOCIATION_JOURNAL_V1, ASSOCIATION_RECONCILED_JOURNAL_V1)
    if (not isinstance(request, dict) or not isinstance(review, dict) or review.get("protocol") not in protocols
            or not isinstance(resume, dict) or resume.get("protocol") != "goal5_alternative_source_review_resume_v1"
            or resume.get("resume_fingerprint") != expected_resume_fingerprint):
        raise ValueError("exact pinned association resume and explicit review required")
    prepared_at = _time(resume.get("as_of"))
    judged_at, now = _time(reviewed_at), _time(as_of)
    if not prepared_at <= judged_at <= now:
        raise ValueError("submitted judgment must follow resume preparation and not be in future")


def _apply_association_resume_from_rebuild(request, review, resume, results, rebuilt, *,
                                           expected_resume_fingerprint, expected_ledger_sha256, reviewed_at, as_of):
    """Private exact-invocation projection; never accept an external rebuild token."""
    _validate_resume_intake_header(request, review, resume, expected_resume_fingerprint, reviewed_at, as_of)
    prior = _association_resume_from_rebuild(request, review, rebuilt, expected_ledger_sha256, resume["as_of"])
    if prior != resume:
        raise ValueError("stale or altered exact resume projection")
    pending = {(t["reference_key"], t["alternative_id"]): t
               for g in prior["pending_groups"] for o in g["occurrences"] for t in o["association_tasks"]}
    if not isinstance(results, list) or not 1 <= len(results) <= len(pending):
        raise ValueError("explicit nonempty results for bounded pending associations required")
    by_pair = {(a["reference_key"], a["alternative_id"]): a
               for r in prior["routing"]["source_routing"] for a in r["association_reviews"]}
    supplied = []
    seen = set()
    reconciliation_inputs = []
    for result in results:
        _exact_fields(result, ("decision", "reconciliation_reason"))
        row = result["decision"]
        _exact_fields(row, ("reference_key", "scope_status", "alternative_id", "reason", "recheck_at", "links"))
        key, aid = row["reference_key"], row["alternative_id"]
        if not isinstance(key, str) or (aid is not None and not isinstance(aid, str)):
            raise ValueError("exact association required")
        pair = (key, aid)
        if pair not in pending or pair in seen:
            raise ValueError("result must bind a unique pending association")
        seen.add(pair)
        reason = result["reconciliation_reason"]
        if pending[pair]["requires_explicit_reconciliation"]:
            _text(reason)
            prior_round = (by_pair[pair]["review_round_fingerprint"] if review["protocol"] != ASSOCIATION_REVIEW_V2
                           else _fingerprint(review))
            reconciliation_inputs.append((key, aid, prior_round, reason))
        elif reason is not None:
            raise ValueError("new association must not declare an overlapping reconciliation")
        supplied.append(row)
    next_round = dict(protocol=ASSOCIATION_REVIEW_V2,
                      request_fingerprint=rebuilt["request_fingerprint"],
                      reviewed_at=reviewed_at, decisions=supplied)
    round_fingerprint = _fingerprint(next_round)
    new_reconciliations = [dict(reference_key=key, alternative_id=aid,
                               previous_round_fingerprint=prior_round,
                               revised_round_fingerprint=round_fingerprint,
                               disposition="CURRENT_CONTEXT_REVISED", reason=reason)
                           for key, aid, prior_round, reason in reconciliation_inputs]
    if review["protocol"] == ASSOCIATION_REVIEW_V2:
        previous_rounds = [review] if review["decisions"] else []
    else:
        previous_rounds = review["rounds"]
    if len(previous_rounds) >= 128:
        raise ValueError("bounded journal round limit reached")
    updated = dict(protocol=ASSOCIATION_JOURNAL_V1,
                   request_fingerprint=rebuilt["request_fingerprint"],
                   rounds=[*previous_rounds, next_round])
    if new_reconciliations or review["protocol"] == ASSOCIATION_RECONCILED_JOURNAL_V1:
        updated.update(protocol=ASSOCIATION_RECONCILED_JOURNAL_V1,
                       reconciliations=[*review.get("reconciliations", []), *new_reconciliations])
    next_resume = _association_resume_from_rebuild(rebuilt, updated, rebuilt, expected_ledger_sha256, as_of)
    out = dict(protocol="goal5_alternative_source_review_resume_intake_v1",
               prior_resume_fingerprint=expected_resume_fingerprint,
               prior_review_fingerprint=prior["review_fingerprint"],
               journal=_detached_journal(updated), routing=next_resume["routing"], next_resume=next_resume,
               supplied_result_count=len(supplied), reconciled_result_count=len(new_reconciliations),
               new_association_count=len(supplied)-len(new_reconciliations),
               source_reads=0, journal_history_authenticated=False, source_admission_authenticated=False,
               execution_authorized=False, authority=NOT_AUTHORIZED)
    out = {k: deepcopy(v) for k,v in out.items()}
    return dict(out, intake_fingerprint=_fingerprint(out))


def prepare_association_review_resume_batch(ledger_bytes, cases, *, expected_ledger_sha256, as_of):
    """Bounded caller-selected exact resume requests; share only parsed ledger bytes."""
    return _explicit_review_result_batch(ledger_bytes, cases, expected_ledger_sha256, as_of, operation="resume")


def apply_association_review_resume_batch(ledger_bytes, cases, *, expected_ledger_sha256, as_of):
    """Bounded caller-selected explicit results; preserve all per-case outcomes."""
    return _explicit_review_result_batch(ledger_bytes, cases, expected_ledger_sha256, as_of, operation="intake")


def prepare_workbench_handoff_batch(ledger_bytes, cases, *, expected_ledger_sha256, as_of):
    """One exact shared ledger parse for an explicitly scoped handoff population."""
    return _explicit_review_result_batch(ledger_bytes, cases, expected_ledger_sha256, as_of, operation="handoff")


def _explicit_review_result_batch(ledger_bytes, cases, expected_ledger_sha256, as_of, *, operation):
    handoff=operation=="handoff"
    apply_results=operation=="intake"
    label="workbench handoff" if handoff else "association"
    if not isinstance(cases, list) or not 1 <= len(cases) <= 128:
        raise ValueError(f"explicit bounded batch of 1 to 128 {label} cases required")
    # A stable explicit population is required even for malformed case bodies.
    if any(not isinstance(c, dict) or "case_id" not in c for c in cases):
        raise ValueError(f"every explicit {label} batch case requires an opaque case ID")
    ids = _ids([c["case_id"] for c in cases])
    if len(set(ids)) != len(ids):
        raise ValueError(f"duplicate explicit {label} batch case ID")
    fingerprints = [c["request"].get("request_fingerprint") for c in cases
                    if isinstance(c.get("request"), dict)
                    and isinstance(c["request"].get("request_fingerprint"), str)
                    and re.fullmatch(r"[0-9a-f]{64}", c["request"]["request_fingerprint"])]
    if not handoff and len(set(fingerprints)) != len(fingerprints):
        raise ValueError(f"duplicate exact {label} request in batch")
    _time(as_of)
    state = _exact_json(ledger_bytes, expected_ledger_sha256)
    book = state.get("investigations")
    if (not isinstance(book, dict) or not isinstance(book.get("candidates"), dict)
            or not isinstance(book.get("dossiers"), dict)):
        raise ValueError("malformed shared ledger investigation index")
    fields = ("case_id", "request", "review")
    if apply_results:
        fields += ("resume", "results", "expected_resume_fingerprint", "reviewed_at")
    elif handoff:
        fields += ("scope", "origin")
    rows = []
    handoff_fingerprints=set()
    for case in cases:
        try:
            _exact_fields(case, fields)
            request, review = case["request"], case["review"]
            if not isinstance(request, dict):
                raise ValueError("missing request")
            intake, rebuilt = _prepare_review_from_state(state, request["candidate"], expected_ledger_sha256,
                                                         request["alternatives"], request["questions"])
            if handoff:
                result = _workbench_handoff_from_rebuild(request,review,rebuilt,intake,expected_ledger_sha256,
                                                        case["scope"],case["origin"],as_of)
            elif apply_results:
                result = _apply_association_resume_from_rebuild(request, review, case["resume"], case["results"], rebuilt,
                    expected_resume_fingerprint=case["expected_resume_fingerprint"],
                    expected_ledger_sha256=expected_ledger_sha256, reviewed_at=case["reviewed_at"], as_of=as_of)
            else:
                result = _association_resume_from_rebuild(request, review, rebuilt, expected_ledger_sha256, as_of)
        except (KeyError, TypeError):
            rows.append(dict(case_id=case["case_id"],status="INTAKE_ERROR",result=None,
                             error=f"incomplete or malformed explicit {label} case"))
        except ValueError as exc:
            rows.append(dict(case_id=case["case_id"],status="INTAKE_ERROR",result=None,error=str(exc)))
        else:
            if handoff:
                # A review can legitimately support distinct explicit objectives,
                # scopes, origins or revisions. Deduplicate only the canonical
                # handoff, which includes the exact validated review and scope.
                key=result["handoff_fingerprint"]
                if key in handoff_fingerprints:
                    raise ValueError("duplicate equivalent workbench handoff in batch")
                handoff_fingerprints.add(key)
            rows.append(dict(case_id=case["case_id"],status="CONTEXT_ONLY",result=result,error=None))
    count = sum(r["status"] == "CONTEXT_ONLY" for r in rows)
    out = dict(protocol=("goal5_explicit_retained_review_workbench_handoff_batch_v1" if handoff else
                        "goal5_explicit_association_resume_intake_batch_v1" if apply_results else
                        "goal5_explicit_association_resume_batch_v1"),
               ledger_sha256=expected_ledger_sha256, as_of=as_of,
               status=("CONTEXT_ONLY" if count == len(cases) else "PARTIAL_INTAKE" if count else "NO_CASE_CONTEXT"),
               case_count=len(cases), context_count=count, intake_error_count=len(cases)-count,
               cases=rows, selection=None, source_reads=0, source_admission_authenticated=False,
               execution_authorized=False, authority=NOT_AUTHORIZED)
    if handoff:
        out.update(qualification_authenticated=False,independent_review_authenticated=False,best_proven=False)
    return dict(out, batch_fingerprint=_fingerprint(out))


def prepare_workbench_handoff(ledger_bytes,request,review,*,expected_ledger_sha256,scope,origin,as_of):
    """Translate an exact caller-selected retained-source review into new workbench tasks.

    Keep the older quote dispositions as unverified routing context, never
    as workbench findings. Reuse exact reviewed source URLs only as proposed
    leads; prerequisites and existing public-source boundaries stay intact.
    The scope, including objective, and origin are explicit caller assertions.
    This is not an authenticated G1/G2 handoff or automatic candidate selection.
    """
    if not isinstance(request,dict):raise ValueError("missing request")
    try:
        candidate=request["candidate"]
        intake,rebuilt=_prepare_review_exact(ledger_bytes,candidate,expected_ledger_sha256,
                                              request["alternatives"],request["questions"])
    except KeyError as exc:
        raise ValueError("incomplete request") from exc
    return _workbench_handoff_from_rebuild(request,review,rebuilt,intake,expected_ledger_sha256,scope,origin,as_of)


def _workbench_handoff_from_rebuild(request,review,rebuilt,intake,expected_ledger_sha256,scope,origin,as_of):
    """Private checked invocation; CLI already constructed its exact review request."""
    from copy import deepcopy
    from execution_intelligence import _scope
    from execution_workbench import build,ORIGINS
    from execution_dry_run import _public_urls
    if not isinstance(origin,str) or origin not in ORIGINS:
        raise ValueError("explicit supplied opportunity or labeled fixture required")
    explicit=_scope(scope)
    routing=_route_review_from_rebuild(request,review,rebuilt,expected_ledger_sha256,as_of)
    retained_scope=intake["packet"]["scope"]
    if any(explicit[k]!=retained_scope[k] for k in ("business","buyer","offer")):
        raise ValueError("explicit scope must match exact retained business, buyer and offer")
    qs=routing["questions"]
    if len(qs)>32:raise ValueError("bounded workbench handoff: explicitly scope at most 32 questions")
    alts={a["id"]:a for a in routing["alternatives"]}
    keys={q["id"]:"g5ledger_"+_fingerprint({"candidate":routing["candidate"],"question":q["id"],
                                          "alternative":alts[q["alternative_id"]]}) for q in qs}
    # The older review allows arbitrary acyclic declaration order. Reorder
    # only the exact supplied questions; never rank or invent alternatives.
    pending=list(qs);ordered=[];seen=set()
    while pending:
        ready=[q for q in pending if set(q["depends_on"])<=seen]
        if not ready:raise ValueError("invalid question dependency graph")
        ordered.extend(ready);seen.update(q["id"] for q in ready)
        pending=[q for q in pending if q["id"] not in seen]
    supplemental=[]
    for q in ordered:
        alt=alts[q["alternative_id"]]
        detail=json.dumps({k:alt[k] for k in ("id",*ALT_FIELDS)},ensure_ascii=False,sort_keys=True)
        supplemental.append(dict(key=keys[q["id"]],lever=q["lever"],priority="MATERIAL",
            depends_on=[keys[d] for d in q["depends_on"]],alternatives=[],
            question=_text(q["question"]+"\nExact alternative: "+detail+"\nClaim to verify: "+q["claim"]),
            decision=q["decision"],evidence_needed="Verify exact scope and current terms, including contrary and missing context; retained quote is not authenticated proof."))
    wb_request=dict(origin=origin,scope=explicit,as_of=as_of,focus={},findings=[],supplemental=supplemental)
    work=build(wb_request)
    tasks={t.get("key"):t for t in work["tasks"] if t.get("key")}
    pending_ids={t["task_id"] for t in work["next_tasks"]}
    by_ref={r["reference_key"]:r for r in routing["source_routing"]}
    links=[];directives=[]
    for q in ordered:
        task=tasks[keys[q["id"]]]
        refs=q["references"]
        historical=q.get("historical_references", [])
        urls=list(dict.fromkeys(by_ref[r["reference_key"]]["reference"]["url"] for r in [*refs,*historical]))
        safe=[];held=[]
        for u in urls:
            try:_public_urls([u]);safe.append(u)
            except ValueError:held.append(u)
        if task["task_id"] not in pending_ids:status="PREREQUISITES_DEFERRED"
        elif len(safe)>4:status="EXPLICIT_BOUNDED_SELECTION_REQUIRED"
        elif not safe:status="NO_REVIEWED_LINKED_LEADS" if not held else "LINKED_LEADS_REQUIRE_PUBLIC_SOURCE_REVIEW"
        else:
            status="EXPLICIT_PROPOSED_LEADS"
            directives.append(dict(task_id=task["task_id"],alternative=None,urls=safe))
        link=dict(question_id=q["id"],alternative_id=q["alternative_id"],task_id=task["task_id"],
            status=q["status"],next_action=q["next_action"],retained_references=refs,
            candidate_source_urls=safe,held_source_urls=held,lead_status=status)
        if "historical_references" in q:
            link.update(historical_references=historical,
                        historical_counterevidence_unverified=q["historical_counterevidence_unverified"])
        links.append(link)
    # A normal source round has a strict unique URL cap. Do not silently
    # select an arbitrary subset; leave every original proposed lead visible.
    directive_status="EXPLICIT_PROPOSED_LEADS_ONLY"
    if len({u for d in directives for u in d["urls"]})>36:
        directive_status="EXPLICIT_BOUNDED_SELECTION_REQUIRED";directives=[]
    out=dict(protocol="goal5_retained_review_workbench_handoff_v1",source_review_request=request,
        routing=routing,workbench_request=wb_request,workbench=work,question_links=links,
        candidate_directives=directives,directive_status=directive_status,
        source_admission_authenticated=False,qualification_authenticated=False,
        independent_review_authenticated=False,best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED)
    # Isolate each derived view separately; editing a proposed lead must
    # not mutate the original reviewed routing or workbench request.
    out={k:deepcopy(v) for k,v in out.items()}
    return dict(out,handoff_fingerprint=_fingerprint(out))


def prepare_handoff_source_population(ledger_bytes,cases,handoff,selections,*,
                                      expected_ledger_sha256,expected_handoff_batch_fingerprint,as_of):
    """Bind explicit selected linked leads to their canonical source workbench.

    No implicit selection, candidate enumeration, new leads or source calls.
    Unselected questions remain pending, even when a lead is assigned.
    """
    rebuilt=prepare_workbench_handoff_batch(ledger_bytes,cases,
                                          expected_ledger_sha256=expected_ledger_sha256,as_of=as_of)
    if handoff!=rebuilt or expected_handoff_batch_fingerprint!=rebuilt["batch_fingerprint"]:
        raise ValueError("changed or out-of-scope exact handoff population")
    return _handoff_source_population_from_rebuild(rebuilt,selections)


def _handoff_source_population_from_rebuild(rebuilt,selections):
    """Only for an internally reconstructed exact handoff."""
    from execution_workbench_source_population import prepare_source_population,MAX_CASES
    from execution_dry_run import _public_urls
    by_case={r["case_id"]:r for r in rebuilt["cases"]}
    if not isinstance(selections,list) or len(selections)>MAX_CASES:
        raise ValueError("explicit bounded selection of at most 32 handoff cases required")
    chosen={}
    for row in selections:
        if not isinstance(row,dict) or "case_id" not in row:
            raise ValueError("each selection needs its original explicit case ID")
        cid=_ids([row["case_id"]])[0]
        if cid in chosen or cid not in by_case or by_case[cid]["status"]!="CONTEXT_ONLY":
            raise ValueError("unknown, duplicate or invalid selected handoff case")
        chosen[cid]=row
    source_cases=[];rows=[]
    for original in rebuilt["cases"]:
        cid=original["case_id"]
        row=dict(case_id=cid,status="AWAITING_EXPLICIT_SELECTION",error=None,
                 handoff_fingerprint=None,pending_question_ids=[],selected_question_ids=[])
        if original["status"]!="CONTEXT_ONLY":
            row.update(status="INTAKE_ERROR",error=original["error"])
        else:
            result=original["result"];links=result["question_links"]
            row.update(handoff_fingerprint=result["handoff_fingerprint"],
                       pending_question_ids=[q["question_id"] for q in links])
            if cid in chosen:
                try:
                    selection=chosen[cid]
                    _exact_fields(selection,("case_id","directives"))
                    ds=selection["directives"]
                    if not isinstance(ds,list) or not 1<=len(ds)<=36:
                        raise ValueError("explicit bounded handoff lead selection required")
                    eligible={q["task_id"]:q for q in links if q["lead_status"] in
                              ("EXPLICIT_PROPOSED_LEADS","EXPLICIT_BOUNDED_SELECTION_REQUIRED")}
                    picked=set()
                    for d in ds:
                        _exact_fields(d,("task_id","alternative","urls"))
                        task=d["task_id"]
                        if not isinstance(task,str) or task in picked or task not in eligible or d["alternative"] is not None:
                            raise ValueError("selection must bind one exact eligible handoff task")
                        urls=d["urls"]
                        if not isinstance(urls,list) or any(not isinstance(u,str) for u in urls):
                            raise ValueError("explicit exact selected URL list required")
                        urls=_public_urls(urls)
                        if len(set(urls))!=len(urls) or not set(urls)<=set(eligible[task]["candidate_source_urls"]):
                            raise ValueError("selected URL outside exact reviewed linked lead scope")
                        picked.add(task)
                    source_cases.append(dict(case_id=cid,request=deepcopy(result["workbench_request"]),
                                             directives=deepcopy(ds)))
                    row.update(status="CONTEXT_ONLY",selected_question_ids=[q["question_id"] for q in links
                                                                          if q["task_id"] in picked])
                except (KeyError,TypeError):
                    row.update(status="SELECTION_ERROR",error="malformed explicit handoff selection")
                except ValueError as exc:
                    row.update(status="SELECTION_ERROR",error=str(exc))
        rows.append(row)
    source_plan=prepare_source_population(source_cases) if source_cases else None
    if source_plan is not None:
        errors={x["case_id"]:x["error"] for x in source_plan["cases"] if x["status"]!="CONTEXT_ONLY"}
        for row in rows:
            if row["case_id"] in errors:
                row.update(status="SELECTION_ERROR",error=errors[row["case_id"]],selected_question_ids=[])
    count=sum(r["status"]=="CONTEXT_ONLY" for r in rows)
    out=dict(protocol="goal5_explicit_handoff_source_population_v1",handoff_batch_fingerprint=rebuilt["batch_fingerprint"],
             case_count=len(rows),context_count=count,
             intake_error_count=sum(r["status"] in ("INTAKE_ERROR","SELECTION_ERROR") for r in rows),
             awaiting_case_count=sum(r["status"]=="AWAITING_EXPLICIT_SELECTION" for r in rows),
             cases=rows,source_cases=source_cases,source_plan=source_plan,selection=None,source_reads=0,
             source_admission_authenticated=False,qualification_authenticated=False,execution_authorized=False,
             authority=NOT_AUTHORIZED)
    return dict(out,bridge_fingerprint=_fingerprint(out))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--ledger-sha256", required=True)
    p.add_argument("--candidate", help="Explicit single candidate, required outside batch modes")
    p.add_argument("--case", type=Path, required=True, help="Alternative and question definitions, optional review")
    p.add_argument("--as-of", help="Explicit UTC assessment cutoff, required when applying a review")
    modes=p.add_mutually_exclusive_group()
    modes.add_argument("--workbench-pipeline",action="store_true",
                       help="Start or replay an exact retained-to-source research journal; no reads")
    modes.add_argument("--workbench-handoff",action="store_true",
                       help="Explicit reviewed local ledger scope to generic workbench; no reads")
    modes.add_argument("--workbench-handoff-batch",action="store_true",
                       help="Explicit reviewed local case population to generic workbenches; no reads")
    modes.add_argument("--workbench-handoff-source-population",action="store_true",
                       help="Explicit pinned selection of linked handoff leads; no reads")
    modes.add_argument("--association-resume",action="store_true",
                       help="Prepare an exact V2/journal pending review receipt; no reads")
    modes.add_argument("--association-resume-intake",action="store_true",
                       help="Ingest explicitly supplied pending results into pinned resume; no reads")
    modes.add_argument("--association-resume-batch",action="store_true",
                       help="Prepare receipts for an explicit pinned case population; no reads")
    modes.add_argument("--association-resume-intake-batch",action="store_true",
                       help="Ingest explicit pinned results for a case population; no reads")
    p.add_argument("--case-sha256",help="Exact case file SHA-256, required for handoff and resume modes")
    p.add_argument("--pipeline-journal",type=Path,help="Exact previous pipeline journal")
    p.add_argument("--pipeline-journal-sha256",help="Previous journal file SHA-256")
    p.add_argument("--pipeline-journal-only",action="store_true",help="Publish compact restart journal instead of full derived view")
    p.add_argument("--grouped-search-manifest-file",type=Path,help="Existing exact private search manifest receipt.")
    p.add_argument("--grouped-search-manifest-sha256",help="Exact byte SHA-256 of separate grouped manifest receipt.")
    p.add_argument("--grouped-search-delta-file",type=Path,help="Private observations, timestamp and manifest fingerprint only.")
    p.add_argument("--grouped-search-delta-sha256",help="Exact byte SHA-256 of separate grouped observations delta.")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    grouped_files=(args.grouped_search_manifest_file,args.grouped_search_manifest_sha256,args.grouped_search_delta_file,args.grouped_search_delta_sha256)
    grouped_attach=any(v is not None for v in grouped_files)
    if grouped_attach:
        if not all(v is not None for v in grouped_files) or not args.workbench_pipeline or args.pipeline_journal_only or args.pipeline_journal is None or args.case_sha256 is None or args.as_of is None:
            p.error("grouped search delta requires both exact private file/SHA pairs, original case and prior journal; not journal-only")
        if args.output.exists() or args.output.is_symlink() or not args.output.parent.is_dir():
            p.error("unused private receipt output path in existing directory required")
    if not args.workbench_pipeline and (args.pipeline_journal is not None or args.pipeline_journal_sha256 is not None or args.pipeline_journal_only):
        p.error("pipeline options require --workbench-pipeline")
    if (args.pipeline_journal is None)!=(args.pipeline_journal_sha256 is None):
        p.error("prior pipeline journal requires both path and exact file SHA-256")
    batch=(args.workbench_pipeline or args.workbench_handoff_source_population or args.workbench_handoff_batch
           or args.association_resume_batch or args.association_resume_intake_batch)
    if batch and args.candidate is not None:
        p.error("batch population must come exclusively from the pinned case file")
    if not batch and args.candidate is None:
        p.error("--candidate is required outside batch modes")
    for path in (args.ledger, args.case, args.pipeline_journal,args.grouped_search_manifest_file,args.grouped_search_delta_file):
        if path is None:continue
        if path.resolve() == args.output.resolve() or (args.output.exists() and args.output.samefile(path)):
            p.error("output must not overwrite inputs")
    b = args.ledger.read_bytes()
    if (batch or args.workbench_handoff or args.association_resume or args.association_resume_intake) and (
            args.case_sha256 is None or args.as_of is None):
        p.error("explicit handoff/resume modes require exact case digest and assessment time")
    if grouped_attach:
        from execution_intelligence import _read_private_exact_json
        from execution_workbench_gb1_recovery import MAX_MANIFEST_BYTES
        try:
            limit=MAX_MANIFEST_BYTES+256
            _,original=_read_private_exact_json(args.case,args.case_sha256,label="original grouped search case",limit=limit)
            fields=("operation","cases","expected_journal_fingerprint","prior","expected_prior_fingerprint","choices")
            if isinstance(original,dict) and "common_captured_at" in original:fields+=("common_captured_at",)
            _exact_fields(original,fields)
            if original["operation"]!="recovery_grouped_search_manifest":raise ValueError("exact original grouped search manifest case required")
            _,manifest=_read_private_exact_json(args.grouped_search_manifest_file,args.grouped_search_manifest_sha256,label="grouped search manifest",limit=limit)
            _,delta=_read_private_exact_json(args.grouped_search_delta_file,args.grouped_search_delta_sha256,label="grouped search delta",limit=limit)
            _exact_fields(delta,("observations","captured_at","expected_manifest_fingerprint"))
            case=dict(original,operation="recovery_grouped_search_intake",manifest=manifest,**delta)
        except (OSError,ValueError) as exc:p.error(str(exc))
    else:
        case_bytes=args.case.read_bytes()
        case=_exact_json(case_bytes,args.case_sha256 if args.case_sha256 is not None else hashlib.sha256(case_bytes).hexdigest())
    if args.workbench_pipeline:
        pass  # Operation-specific exact fields validated before pipeline reconstruction.
    elif args.workbench_handoff_source_population:
        _exact_fields(case,("cases","handoff","selections","expected_handoff_batch_fingerprint"))
    elif batch:
        _exact_fields(case,("cases",))
    elif args.workbench_handoff:
        _exact_fields(case,("alternatives","questions","review","scope","origin"))
    elif args.association_resume:
        _exact_fields(case,("alternatives","questions","review"))
    elif args.association_resume_intake:
        _exact_fields(case,("alternatives","questions","review","resume","results","expected_resume_fingerprint","reviewed_at"))
    if args.workbench_pipeline:
        from execution_research_pipeline import dispatch_pipeline
        journal=(_exact_json(args.pipeline_journal.read_bytes(),args.pipeline_journal_sha256)
                 if args.pipeline_journal is not None else None)
        if args.pipeline_journal_only and isinstance(case,dict) and case.get("operation") in ("pending_review","recovery_grouped_search_manifest","recovery_grouped_search_intake","recovery_handoff","recovery_plan","recovery_import","recovery_review","recovery_checkpoint","recovery_replay","recovery_next","recovery_review_delta","recovery_review_delta_replay","recovery_pending_review","recovery_delta_next","recovery_retained_batch","recovery_retained_complete","recovery_retained_append","recovery_retained_replay","recovery_retained_next","recovery_fresh_batch","recovery_fresh_append","recovery_action_worksheet","recovery_grouped_fresh_batch","recovery_capture_windows","recovery_window_fresh_batch","recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review","recovery_catalog_expand_review","recovery_catalog_append","recovery_catalog_window_append","recovery_catalog_window_replay"):
            p.error("projection mode publishes its exact artifact, not a new journal")
        result=dispatch_pipeline(b,case,journal,expected_ledger_sha256=args.ledger_sha256,as_of=args.as_of)
    elif args.workbench_handoff_source_population:
        result=prepare_handoff_source_population(b,case["cases"],case["handoff"],case["selections"],
            expected_ledger_sha256=args.ledger_sha256,expected_handoff_batch_fingerprint=case["expected_handoff_batch_fingerprint"],as_of=args.as_of)
    elif batch:
        runner=(prepare_workbench_handoff_batch if args.workbench_handoff_batch else
                apply_association_review_resume_batch if args.association_resume_intake_batch
                else prepare_association_review_resume_batch)
        result=runner(b,case["cases"],expected_ledger_sha256=args.ledger_sha256,as_of=args.as_of)
    elif args.workbench_handoff:
        intake,request=_prepare_review_exact(b,args.candidate,args.ledger_sha256,case["alternatives"],case["questions"])
        result=_workbench_handoff_from_rebuild(request,case["review"],request,intake,args.ledger_sha256,
                                               case["scope"],case["origin"],args.as_of)
    else:
        request=prepare_review(b,args.candidate,expected_ledger_sha256=args.ledger_sha256,
                               alternatives=case["alternatives"],questions=case["questions"])
        # This request was just created from the pinned original bytes in
        # this invocation. Only reuse that exact internal rebuild; external
        # route_review still independently reconstructs caller requests.
        if args.association_resume:
            result=_association_resume_from_rebuild(request,case["review"],request,args.ledger_sha256,args.as_of)
        elif args.association_resume_intake:
            result=_apply_association_resume_from_rebuild(request,case["review"],case["resume"],case["results"],request,
                expected_resume_fingerprint=case["expected_resume_fingerprint"],
                expected_ledger_sha256=args.ledger_sha256,reviewed_at=case["reviewed_at"],as_of=args.as_of)
        else:
            result=(_route_review_from_rebuild(request,case["review"],request,args.ledger_sha256,
                                               args.as_of) if "review" in case else request)
    try:
        receipt=(result["pending_review"] if args.workbench_pipeline and case.get("operation")=="pending_review"
                 else result["recovery_artifact"] if args.workbench_pipeline and case.get("operation") in ("recovery_grouped_search_manifest","recovery_grouped_search_intake","recovery_handoff","recovery_plan","recovery_import","recovery_review","recovery_checkpoint","recovery_replay","recovery_next","recovery_review_delta","recovery_review_delta_replay","recovery_pending_review","recovery_delta_next","recovery_retained_batch","recovery_retained_complete","recovery_retained_append","recovery_retained_replay","recovery_retained_next","recovery_fresh_batch","recovery_fresh_append","recovery_action_worksheet","recovery_grouped_fresh_batch","recovery_capture_windows","recovery_window_fresh_batch","recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review","recovery_catalog_expand_review","recovery_catalog_append","recovery_catalog_window_append","recovery_catalog_window_replay")
                 else result["journal"] if args.pipeline_journal_only else result)
        _publish_private_receipt(args.output,(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    except OSError as exc:
        p.error(str(exc))
    if args.workbench_pipeline and case.get("operation") in ("recovery_grouped_search_manifest","recovery_grouped_search_intake"):
        artifact=result["recovery_artifact"]
        if case["operation"]=="recovery_grouped_search_manifest":
            rows=artifact["case_dispositions"]
            held=sum(x["status"]=="RECOVERY_NEXT_HELD" for x in rows);errors=sum(x["status"]=="RECOVERY_NEXT_ERROR" for x in rows)
            capacity_hold=not artifact["groups"] and any(x["next_action"]=="IMPORT_EXACT_SEARCH_RESULT" for x in rows)
            partial=bool(held or errors or capacity_hold)
            status="PARTIAL_OR_HELD" if partial else "SEARCH_SNAPSHOTS_REQUIRED" if artifact["groups"] else "NO_SEARCH_REQUIRED"
            summary=dict(protocol=artifact["protocol"],journal_fingerprint=artifact["journal_fingerprint"],case_count=len(rows),
                held_case_count=held,next_error_count=errors,capacity_hold=capacity_hold,status=status)
        else:
            worksheet=artifact["worksheet"]
            partial=any(worksheet.get(k) for k in ("intake_error_count","missing_group_count","held_case_count","next_error_count"))
            summary=dict(protocol=artifact["protocol"],journal_fingerprint=worksheet["journal_fingerprint"],
                case_count=worksheet["case_count"],native_receipt_count=len(artifact["native_receipts"]),
                status="PARTIAL_OR_HELD" if partial else "SCOPED_SEARCH_RECEIPTS_READY",
                **{k:worksheet[k] for k in ("intake_error_count","missing_group_count","held_case_count","next_error_count")})
            search_errors=sum(q["error"] is not None for receipt in artifact["native_receipts"].values() for q in receipt["queries"])
            if search_errors:
                summary["search_error_consumer_count"]=search_errors
                if not partial:summary["status"]="SEARCH_ERRORS_RETAINED"
                partial=True
        summary.update(physical_group_count=artifact["physical_group_count"],consumer_query_count=artifact["consumer_query_count"],source_reads=0,execution_authorized=False)
        if grouped_attach:summary.update(original_case_sha256=args.case_sha256,manifest_file_sha256=args.grouped_search_manifest_sha256,
            delta_file_sha256=args.grouped_search_delta_sha256)
        print(json.dumps(summary))
        if partial:raise SystemExit(1)
        return
    if args.workbench_pipeline and case.get("operation") in ("recovery_handoff","recovery_plan","recovery_import","recovery_review","recovery_checkpoint","recovery_replay","recovery_next","recovery_review_delta","recovery_review_delta_replay","recovery_pending_review","recovery_delta_next","recovery_retained_batch","recovery_retained_complete","recovery_retained_append","recovery_retained_replay","recovery_retained_next","recovery_fresh_batch","recovery_fresh_append","recovery_action_worksheet","recovery_grouped_fresh_batch","recovery_capture_windows","recovery_window_fresh_batch","recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review","recovery_catalog_expand_review","recovery_catalog_append","recovery_catalog_window_append","recovery_catalog_window_replay"):
        artifact=result["recovery_artifact"]
        summary=dict(protocol=artifact["protocol"],journal_fingerprint=artifact["journal_fingerprint"],
            case_count=artifact["case_count"],original_missing_group_count=result["missing_group_count"],execution_authorized=False)
        if case["operation"]!="recovery_handoff":summary.update(context_count=artifact["context_count"],intake_error_count=artifact["intake_error_count"])
        if case["operation"] in ("recovery_import","recovery_review","recovery_checkpoint","recovery_replay","recovery_next","recovery_review_delta","recovery_review_delta_replay","recovery_pending_review","recovery_delta_next","recovery_retained_batch","recovery_retained_complete","recovery_retained_append","recovery_retained_replay","recovery_retained_next","recovery_fresh_batch","recovery_fresh_append","recovery_action_worksheet","recovery_grouped_fresh_batch","recovery_capture_windows","recovery_window_fresh_batch","recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review","recovery_catalog_expand_review","recovery_catalog_append","recovery_catalog_window_append","recovery_catalog_window_replay"):summary["missing_group_count"]=artifact["missing_group_count"]
        if case["operation"] in ("recovery_review","recovery_checkpoint","recovery_replay","recovery_next","recovery_review_delta","recovery_review_delta_replay","recovery_pending_review","recovery_delta_next","recovery_retained_batch","recovery_retained_complete","recovery_retained_append","recovery_retained_replay","recovery_retained_next","recovery_fresh_batch","recovery_fresh_append","recovery_action_worksheet","recovery_grouped_fresh_batch","recovery_capture_windows","recovery_window_fresh_batch","recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review","recovery_catalog_expand_review","recovery_catalog_append","recovery_catalog_window_append","recovery_catalog_window_replay"):summary.update(provisional_case_count=artifact["provisional_case_count"],awaiting_review_count=artifact["awaiting_review_count"])
        if case["operation"] in ("recovery_next","recovery_delta_next","recovery_retained_next"):summary.update(held_case_count=artifact["held_case_count"],next_error_count=artifact["next_error_count"],retained_batch_count=artifact["retained_batch_count"])
        if case["operation"]=="recovery_retained_next":summary.update(retained_chain_remaining_capacity=artifact["retained_chain_remaining_capacity"],retained_append_allowed=artifact["retained_append_allowed"])
        if case["operation"]=="recovery_action_worksheet":
            summary.update(native_task_count=artifact["native_task_count"],eligible_fresh_capture_group_count=artifact["eligible_fresh_capture_group_count"],avoided_duplicate_capture_requests=artifact["avoided_duplicate_capture_requests"],held_case_count=artifact["held_case_count"],next_error_count=artifact["next_error_count"],source_reads=0)
        if case["operation"]=="recovery_grouped_fresh_batch":
            summary.update(snapshot_count=artifact["snapshot_count"],fresh_unavailable_count=artifact["fresh_unavailable_count"],supplied_group_count=artifact["supplied_group_count"],source_reads=0)
        if case["operation"]=="recovery_capture_windows":
            summary.update(exact_capture_group_count=artifact["exact_capture_group_count"],projected_capture_slot_count=artifact["projected_capture_slot_count"],
                projected_avoided_capture_slots=artifact["projected_avoided_capture_slots"],held_case_count=artifact["held_case_count"],next_error_count=artifact["next_error_count"],source_reads=0)
        if case["operation"]=="recovery_window_fresh_batch":
            summary.update(snapshot_count=artifact["snapshot_count"],fresh_unavailable_count=artifact["fresh_unavailable_count"],source_reads=0)
        if case["operation"] in ("recovery_catalog_batches","recovery_catalog_compact_review","recovery_catalog_reference_review","recovery_catalog_expand_review"):
            summary.update(distinct_observation_count=artifact["catalog_plan"]["distinct_observation_count"],
                scoped_observation_reference_count=artifact["catalog_plan"]["scoped_observation_reference_count"],
                held_case_count=artifact["held_case_count"],next_error_count=artifact["next_error_count"],
                fresh_unavailable_count=artifact["fresh_unavailable_count"],source_reads=0)
        if case["operation"]=="recovery_catalog_reference_review":summary.update(current_body_reference_count=artifact["current_body_reference_count"])
        if case["operation"] in ("recovery_catalog_append","recovery_catalog_window_append","recovery_catalog_window_replay"):
            summary.update(added_event_count=artifact["added_event_count"],prior_event_count=artifact["prior_event_count"],
                held_case_count=artifact["held_case_count"],next_error_count=artifact["next_error_count"],
                fresh_unavailable_count=artifact["fresh_unavailable_count"],source_reads=0)
        if case["operation"]=="recovery_fresh_batch":
            summary.update(snapshot_count=artifact["snapshot_count"],fresh_unavailable_count=artifact["fresh_unavailable_count"],source_reads=0)
            if artifact.get("source_batch_kind"):summary["source_batch_kind"]=artifact["source_batch_kind"]
        if case["operation"]=="recovery_fresh_append":
            summary.update(fresh_event_count=artifact.get("fresh_event_count",0),fresh_snapshot_observation_count=artifact.get("fresh_snapshot_observation_count",0),fresh_unavailable_observation_count=artifact.get("fresh_unavailable_observation_count",0),last_fresh_unavailable_count=artifact.get("last_fresh_unavailable_count",0),source_reads=0)
            if "reused_association_event_count" in artifact:summary["reused_association_event_count"]=artifact["reused_association_event_count"]
        if case["operation"]=="recovery_pending_review":summary.update(pending_review_obligation_count=artifact["pending_review_obligation_count"],omitted_reviewed_obligation_count=artifact["omitted_reviewed_obligation_count"],missing_obligation_count=artifact["missing_obligation_count"])
        print(json.dumps(summary))
        if artifact.get("intake_error_count") or artifact.get("missing_group_count") or artifact.get("held_case_count") or artifact.get("fresh_unavailable_count") or artifact.get("last_fresh_unavailable_count"):raise SystemExit(1)
        return
    if args.workbench_pipeline:
        fields=("stage","journal_fingerprint","case_count","context_count","intake_error_count",
                "missing_group_count","awaiting_selection_count","awaiting_review_count","execution_authorized")
        print(json.dumps({k:result[k] for k in fields}))
        if result["intake_error_count"] or result["missing_group_count"]:raise SystemExit(1)
        return
    if batch:
        fields=("case_count","context_count","intake_error_count","execution_authorized")
        if args.workbench_handoff_source_population:fields+=("awaiting_case_count",)
        print(json.dumps({k:result[k] for k in fields}))
        # Preserve the complete private receipt for recovery but do not signal
        # success to unattended callers when any explicit case failed intake.
        if result["intake_error_count"]:
            raise SystemExit(1)
        return
    print(json.dumps({"request_fingerprint": request["request_fingerprint"],
                      "sources": len(request["sources"]), "questions": len(request["questions"]),
                      "execution_authorized": False}))


if __name__ == "__main__":
    main()
