"""Source-bound alternative decision challenges for arbitrary supplied scopes.

A matched-basis declaration and criterion mapping are caller assertions;
independent semantic review is still required. No authority receipt, ranking,
winner, market claim, plan selection or live action is produced.
"""
from execution_intelligence import NOT_AUTHORIZED, _fingerprint, _ids, _text, _time
from execution_workbench import _fields, build
from execution_workbench_retention import _validate_history, _project_history, _exact_scope_disputes, _scope_proposition_key

SCOPE_MATCH = {"MATCHED_CONTEXT", "MISMATCH", "UNKNOWN"}


# Shared identity/validation for explicit parent candidates. These are
# untrusted relevance dispositions, never source or independent approval.
MAX_PARENT_CANDIDATE_REVIEWS = 16384


def _parent_candidate_id(packet,cell,note):
    return _fingerprint(dict(scope=packet["scope_fingerprint"],task_id=packet["task_id"],
        criterion=cell["criterion"],alternative=cell["alternative"],review_id=note["review_id"],
        note_fingerprint=_fingerprint(note),role="UNMAPPED_PARENT_POSITIVE_CANDIDATE"))


def _parent_candidate_reviews(reviews):
    reviews=[] if reviews is None else reviews
    if not isinstance(reviews,list) or len(reviews)>MAX_PARENT_CANDIDATE_REVIEWS:
        raise ValueError("bounded explicit parent candidate reviews required")
    by_candidate={};seen=set()
    for a in reviews:
        _fields(a,("candidate_id","disposition","reason"))
        aid=_text(a["candidate_id"])
        if len(aid)!=64 or any(c not in "0123456789abcdef" for c in aid):
            raise ValueError("exact parent candidate digest required")
        if a["disposition"] not in ("NOT_RELEVANT","MAP_FOR_REVIEW","UNRESOLVED"):
            raise ValueError("explicit parent candidate review disposition required")
        _text(a["reason"])
        # Deduplicate exact raw records, not normalized scope or reason.
        # Preserve the first-seen order in each group and all caller history.
        identity=(a["candidate_id"],a["disposition"],a["reason"])
        if identity not in seen:
            seen.add(identity);by_candidate.setdefault(aid,[]).append(a)
    return reviews,by_candidate


def _parent_candidate_state(reviews):
    states={a["disposition"] for a in reviews}
    return "UNREVIEWED" if not states else next(iter(states)) if len(states)==1 else "CONFLICT"


def criterion_task(parent, criterion, priority="BLOCKING"):
    """Stable exact refinement identity; urgency alone never changes evidence scope."""
    return {"key":"g5criterion_"+_fingerprint({"parent":parent["task_id"],"criterion":criterion})[:32],
            "lever":parent["lever"],"priority":priority,"depends_on":parent["depends_on"],
            "question":criterion["question"],"alternatives":parent["alternatives"],
            "decision":criterion["decision_consequence"],"evidence_needed":criterion["matched_basis"]}


def _restore_criterion_request(request,validated,task_id,criteria,*,work=None):
    """Restore only an exact observed active child of an explicitly supplied criterion.

    A parent-only request must not erase current historical child evidence.
    Original receipts are already validated. Match the same origin/scope,
    canonical criterion identity and a real observed child association; never
    invent a child, import a foreign or expired definition or change urgency
    of an existing supplied child.
    """
    if not validated[0] or not isinstance(criteria,list) or not 1<=len(criteria)<=32:
        return request
    specs=list(request.get("supplemental",[]));supplied={s["key"] for s in specs}
    # Cheap exit for ordinary parent-only histories or already supplied specs.
    if not any(any(s["key"].startswith("g5criterion_") and s["key"] not in supplied
                   for s in w["request"].get("supplemental",[])) for w in validated[0]):
        return request
    work=work if work is not None else build(request)
    parent=next((t for t in work["tasks"] if t["task_id"]==task_id),None)
    if parent is None:return request
    wanted={}
    for c in criteria:
        _fields(c,("key","question","matched_basis","decision_consequence"))
        canonical={k:_text(v) for k,v in c.items()}
        spec=criterion_task(parent,canonical)
        if spec["key"] not in supplied:wanted[spec["key"]]=spec
    if not wanted:return request
    now=_time(request["as_of"]);restored={}
    strip=lambda s:{k:v for k,v in s.items() if k!="priority"}
    for w,_,_,cutoff,at,captured in validated[1]:
        prior=w["request"]
        if (prior["origin"]!=request["origin"] or w["collection"]["scope_fingerprint"]!=work["scope_fingerprint"]
                or at>now or cutoff<=now or (request["origin"]!="FIXTURE" and captured>now)):
            continue
        matched=[s for s in prior.get("supplemental",[]) if s["key"] in wanted and s["key"] not in restored
                 and strip(s)==strip(wanted[s["key"]])]
        if not matched:continue
        observed={x["task_id"] for x in w["collection"]["work_items"]}
        historical={t.get("key"):t for t in build(prior)["tasks"] if t.get("key")}
        for spec in matched:
            if historical[spec["key"]]["task_id"] in observed:
                restored[spec["key"]]=spec
    if not restored:return request
    if len(specs)+len(restored)>32:
        raise ValueError("active exact criterion definitions exceed supplemental capacity; preserve and restore: "+", ".join(restored))
    # Existing exact parent-derived key pins dependency IDs, but verify the
    # resulting current child ID actually matches the observed historical ID.
    expanded={**request,"supplemental":[*specs,*restored.values()]}
    updated={t.get("key"):t for t in build(expanded)["tasks"] if t.get("key")}
    for key in restored:
        target=updated[key]["task_id"]
        if not any(w["request"]["origin"]==request["origin"] and w["collection"]["scope_fingerprint"]==work["scope_fingerprint"]
            and at<=now<cutoff and (request["origin"]=="FIXTURE" or captured<=now)
            and any(x["task_id"]==target for x in w["collection"]["work_items"])
            for w,_,_,cutoff,at,captured in validated[1]):
            raise ValueError("active exact criterion identity changed")
    return expanded


def challenge(request, waves, task_id, criteria, mappings):
    return _challenge(request,_validate_history(waves),task_id,criteria,mappings)


def _challenge(request,validated,task_id,criteria,mappings,*,retained=None):
    restored=_restore_criterion_request(request,validated,task_id,criteria,work=retained["workbench"] if retained else None)
    if restored is not request:request,retained=restored,None
    if retained is None:
        retained = ({"workbench": build(request), "history": []} if not validated[0]
                    else _project_history(request,validated))
    tasks = {t["task_id"]: t for t in retained["workbench"]["tasks"]}
    task = tasks.get(_text(task_id))
    if task is None or len(task["alternatives"]) < 2:
        raise ValueError("exact task with at least two explicit alternatives required")
    if not isinstance(criteria, list) or not 1 <= len(criteria) <= 32:
        raise ValueError("bounded material matched criteria required")
    defined = {}
    for criterion in criteria:
        _fields(criterion, ("key", "question", "matched_basis", "decision_consequence"))
        key = _ids([criterion["key"]])[0]
        if key in defined:
            raise ValueError("duplicate criterion")
        defined[key] = {k: _text(v) for k, v in criterion.items()}
    children={}
    supplied={s["key"]:s for s in request.get("supplemental",[])}
    by_key={t.get("key"):t for t in tasks.values() if t.get("key")}
    for key,criterion in defined.items():
        spec=criterion_task(task,criterion)
        child=supplied.get(spec["key"])
        if child is not None:
            if {k:v for k,v in child.items() if k!="priority"} != {k:v for k,v in spec.items() if k!="priority"}:
                raise ValueError("changed exact criterion refinement identity")
            children[key]=by_key[spec["key"]]
    eligible_tasks={task_id,*(t["task_id"] for t in children.values())}
    known, active = {}, {}
    active_notes=[]
    active_by_task={}
    active_review_ids_by_association={}
    for entry in retained["history"]:
        for note in entry["review"]["reviewed"]:
            if note["task_id"] not in eligible_tasks:
                continue
            rid = note["review_id"]
            known.setdefault(rid, []).append(note)
            if entry["status"] == "ACTIVE":
                active.setdefault(rid, {})[_fingerprint(note)] = note
                active_notes.append(note)
                active_by_task.setdefault(note["task_id"],[]).append(note)
                active_review_ids_by_association.setdefault((note["task_id"],note["alternative"]),set()).add(rid)
    # A disputed exact proposition is evidence requiring scope adjudication,
    # not an adverse substantive fact. Preserve both original verdict versions
    # even if a different supporting review was mapped to this criterion.
    scope_disputes=[dict(task_id=tid,**d) for tid,notes in active_by_task.items()
                    for d in _exact_scope_disputes(notes)]
    disputed_keys={(d["task_id"],*_scope_proposition_key(d)) for d in scope_disputes}
    counterevidence=[n for n in active_notes
        if n["classification"] in ("CONTRADICTS","PARTIAL","UNKNOWN")
        or (n["classification"] in ("SUPPORTS_CONTEXT","OUT_OF_SCOPE")
            and (n["task_id"],*_scope_proposition_key(n)) in disputed_keys)]
    if not isinstance(mappings, list) or len(mappings) > len(defined) * len(task["alternatives"]):
        raise ValueError("bounded explicit criterion-to-alternative mappings")
    assigned = {}
    for m in mappings:
        _fields(m, ("criterion", "alternative", "review_ids", "scope_match"))
        key = (_text(m["criterion"]), _text(m["alternative"]))
        if key[0] not in defined or key[1] not in task["alternatives"] or key in assigned:
            raise ValueError("unknown or duplicate criterion/alternative")
        ids = _ids(m["review_ids"])
        if len(set(ids)) != len(ids) or m["scope_match"] not in SCOPE_MATCH:
            raise ValueError("invalid scope classification or duplicate review ID")
        for rid in ids:
            permitted={task_id}
            if key[0] in children:permitted.add(children[key[0]]["task_id"])
            if rid not in known or any(x["alternative"] != key[1] or x["task_id"] not in permitted for x in known[rid]):
                raise ValueError("review ID is not bound to this task and alternative")
        assigned[key] = m

    # The retained replay already resolves source chronology, missing reads
    # and newer unreviewed exact body versions. Preserve the scoped pending
    # receipts here instead of promoting an older mapped quote by itself.
    # Parent associations have no criterion identity, so pending parent
    # context for an alternative is relevant to each of its declared cells
    # until separately reviewed; refined child context is cell-specific.
    pending_by_association = {}
    for unresolved in retained.get("unresolved", []):
        for item in unresolved["pending"]:
            pending_by_association.setdefault((item["task_id"], item["alternative"]), []).append(item)
    # Parent notes lack criterion identity. A newly recovered adverse or
    # incomplete note must not disappear from a cell's review gate merely
    # because an older mapped quote is supportive. Retain exact IDs for
    # explicit scope adjudication; do not infer contradiction for a criterion.
    adverse_parent={}
    for note in counterevidence:
        if note["task_id"]==task_id:
            adverse_parent.setdefault(note["alternative"],set()).add(note["review_id"])
    cells, research, review_queue = [], [], []
    for key, criterion in defined.items():
        for alternative in task["alternatives"]:
            m = assigned.get((key, alternative))
            ids = m["review_ids"] if m else []
            evidence = [row for rid in ids for row in active.get(rid, {}).values()]
            states = {row["classification"] for row in evidence}
            expired_or_inactive = [rid for rid in ids if rid not in active]
            unmapped_parent=sorted(adverse_parent.get(alternative,set())-set(ids))
            child=children.get(key)
            # Exact active association IDs were indexed during the retained
            # review pass. Preserve sorted unique IDs and all active versions
            # in evidence; do not scan every unrelated review per cell.
            available_child_ids=sorted(active_review_ids_by_association.get(
                (child["task_id"],alternative),())) if child else []
            pending=list(pending_by_association.get((task_id, alternative), []))
            if child:
                pending.extend(pending_by_association.get((child["task_id"], alternative), []))
            if "CONTRADICTS" in states:
                status = "CONTRARY_CONTEXT"
            elif pending:
                status = "PENDING_RETAINED_SOURCE_CONTEXT"
            elif set(available_child_ids)-set(ids):
                status = "UNMAPPED_ACTIVE_CHILD_CONTEXT"
            elif unmapped_parent:
                status = "UNMAPPED_ACTIVE_PARENT_COUNTEREVIDENCE"
            elif not m or not evidence or expired_or_inactive:
                status = "MISSING_ACTIVE_CONTEXT"
            elif m["scope_match"] != "MATCHED_CONTEXT":
                status = "SCOPE_RECHECK_REQUIRED"
            elif states != {"SUPPORTS_CONTEXT"}:
                status = "INCOMPLETE_CONTEXT"
            elif task["blocked_by"]:
                status = "PREREQUISITES_UNRESOLVED"
            else:
                status = "CONTEXT_FOR_INDEPENDENT_REVIEW"
            cell = {"task_id": task_id, "criterion": criterion, "alternative": alternative,
                    "criterion_task_id":child["task_id"] if child else None,
                    "available_child_review_ids":available_child_ids,
                    "evidence_task_routes":sorted({tasks[n["task_id"]]["route"] for n in evidence}),
                    "scope_match": m["scope_match"] if m else "UNKNOWN",
                    "review_ids": ids, "inactive_review_ids": expired_or_inactive,
                    "evidence": evidence, "status": status,
                    "required_check": ("Independently check exact source, matched basis, applicability, "
                                       "counterevidence and decision consequence; no assumption of actual performance.")}
            if pending:
                cell["pending_source_context"] = pending
            if unmapped_parent:
                cell["unmapped_parent_counterevidence_ids"] = unmapped_parent
            # Retain v1 IDs for the original parent-only challenge. A newly
            # supplied exact refinement changes the cell's evidence scope.
            original_cell = {k:v for k,v in cell.items() if k not in
                             ("criterion_task_id","available_child_review_ids","evidence_task_routes")}
            cell["cell_id"] = _fingerprint(cell if child else original_cell)
            cells.append(cell)
            (review_queue if status == "CONTEXT_FOR_INDEPENDENT_REVIEW" else research).append(cell)
    out={"protocol": "goal5_untrusted_decision_challenge_v1", "origin": request["origin"],
            "scope": retained["workbench"]["scope"], "scope_fingerprint": retained["workbench"]["scope_fingerprint"],
            "task_id": task_id, "lever": task["lever"], "question": task["question"], "decision": task["decision"],
            "task_route": task["route"], "blocked_by": task["blocked_by"], "alternatives": task["alternatives"],
            "cells": cells, "remaining_research": research, "independent_review_queue": review_queue,
            "active_counterevidence": counterevidence, "retained_wave_history": retained["history"],
            "all_execution_tasks": retained["workbench"]["tasks"],
            "handoff": "Untrusted execution-research context only; G1/G2 qualification/plan and G3 actual outcome authorities unchanged.",
            "matched_scope_authenticated": False, "source_context_authenticated": False,
            "independent_review_authenticated": False, "selected_alternative": None,
            "best_proven": False, "execution_authorized": False, "authority": NOT_AUTHORIZED}
 
    if scope_disputes:
        out["active_scope_disputes"]=scope_disputes
    # One retained source review may need many distinct scope assessments.
    # Reference exact original counterevidence positions rather than copying
    # its quote/body into every criterion's work item.
    groups={}
    for cell in cells:
        for rid in cell.get("unmapped_parent_counterevidence_ids",[]):
            key=(cell["alternative"],rid)
            group=groups.setdefault(key,dict(review_id=rid,alternative=cell["alternative"],cells=[]))
            group["cells"].append(dict(cell_id=cell["cell_id"],criterion=cell["criterion"]))
    if groups:
        indices={}
        for i,note in enumerate(counterevidence):
            if note["task_id"]==task_id:
                indices.setdefault((note["alternative"],note["review_id"]),[]).append(i)
        work=[]
        for key,g in groups.items():
            g.update(counterevidence_indices=indices[key],
                     required_check="Assess exact retained quote separately against each stated matched basis and decision consequence; declare scope explicitly.")
            work.append(dict(g,work_fingerprint=_fingerprint(g)))
        out["parent_counterevidence_scope_worklist"]=work
    return out


def _merge_child_assessments(packet,mappings,assessments):
    """Shared exact active child routing; no inferred scope or verification."""
    cells={}
    for cell in packet["cells"]:
        if not cell["criterion_task_id"]:continue
        key=(cell["criterion"]["key"],cell["alternative"])
        for rid in cell["available_child_review_ids"]:
            if rid in cells and cells[rid]!=key:
                raise ValueError("ambiguous retained child identity")
            cells[rid]=key
    if not isinstance(assessments,list) or not 1<=len(assessments)<=2048:
        raise ValueError("bounded explicit active child scope assessments required")
    grouped={}; seen=set()
    for a in assessments:
        _fields(a,("review_id","scope_match"))
        rid=_text(a["review_id"])
        if rid in seen or rid not in cells or a["scope_match"] not in SCOPE_MATCH:
            raise ValueError("unique active exact child review ID and explicit scope assessment required")
        seen.add(rid);grouped.setdefault(cells[rid],[]).append(a)
    return _merge_explicit_assessment_groups(mappings,grouped)


def _merge_explicit_assessment_groups(mappings,grouped):
    """Reuse exact whole-cell merge discipline after association validation."""
    result=[{**m,"review_ids":list(m["review_ids"])} for m in mappings]
    existing={(m["criterion"],m["alternative"]):m for m in result}
    conflicts=[]
    for (criterion,alternative),rows in grouped.items():
        old=existing.get((criterion,alternative))
        prior=set(old["review_ids"]) if old else set()
        if old and any(a["review_id"] in prior and a["scope_match"]!=old["scope_match"] for a in rows):
            raise ValueError("prior mapped scope assessment cannot be silently changed; explicitly re-review entire cell")
        ids=list(old["review_ids"]) if old else []
        ids.extend(a["review_id"] for a in rows if a["review_id"] not in prior)
        states={a["scope_match"] for a in rows}
        if old:states.add(old["scope_match"])
        state=next(iter(states)) if len(states)==1 else "UNKNOWN"
        if len(states)>1:
            conflicts.append(dict(criterion=criterion,alternative=alternative,prior_mapping=next(
                (m for m in mappings if (m["criterion"],m["alternative"])==(criterion,alternative)),None),
                new_assessments=rows,scope_match=state,required_action="Explicit independent review of entire cell"))
        if old:old.update(review_ids=ids,scope_match=state)
        else:result.append(dict(criterion=criterion,alternative=alternative,review_ids=ids,scope_match=state))
    return result,conflicts


def map_criterion_context(request,waves,task_id,criteria,mappings,assessments):
    """Map explicit assessments by exact retained child IDs in any scope.

    Reconstruct both decisions from original waves; callers cannot supply a
    trusted packet or map a parent-only review to an inferred criterion.
    Existing mixed or conflicting assessments hold for explicit whole-cell
    review. Shares the exact mapper of the specialized tool-choice workbench.
    """
    validated=_validate_history(waves)
    retained=_project_history(request,validated) if validated[0] else None
    prior=_challenge(request,validated,task_id,criteria,mappings,retained=retained)
    result,conflicts=_merge_child_assessments(prior,mappings,assessments)
    updated=_challenge(request,validated,task_id,criteria,result,retained=retained)
    out=dict(protocol="goal5_exact_criterion_scope_mapping_v1",prior_mappings=mappings,
        assessments=assessments,mappings=result,assessment_conflicts=conflicts,
        decision_challenge=updated,matched_scope_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,context_mapping_fingerprint=_fingerprint(out))


def map_parent_counterevidence_context(request,waves,task_id,criteria,mappings,assessments):
    """Explicitly assess retained adverse parent evidence against exact cells.

    Parent review IDs are not criterion IDs. Assessments must identify the
    exact current cell and an unmapped active adverse parent review in that
    cell. One source can be assessed separately for multiple criteria; no
    blanket assignment or extension of prior scope is inferred.
    """
    if not isinstance(assessments,list) or not 1<=len(assessments)<=2048:
        raise ValueError("bounded explicit parent counterevidence scope assessments required")
    validated=_validate_history(waves)
    merged=_project_history(request,validated) if validated[0] else None
    if merged is None:
        raise ValueError("retained parent evidence required")
    prior=_challenge(request,validated,task_id,criteria,mappings,retained=merged)
    result,conflicts=_merge_parent_assessments(prior,mappings,assessments)
    updated=_challenge(request,validated,task_id,criteria,result,retained=merged)
    out=dict(protocol="goal5_exact_parent_counterevidence_scope_mapping_v1",prior_mappings=mappings,
             assessments=assessments,mappings=result,assessment_conflicts=conflicts,
             decision_challenge=updated,matched_scope_authenticated=False,
             execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,context_mapping_fingerprint=_fingerprint(out))


def _merge_parent_assessments(prior,mappings,assessments):
    """Shared exact parent assessment association validation."""
    if not isinstance(assessments,list) or not 1<=len(assessments)<=2048:
        raise ValueError("bounded explicit parent counterevidence scope assessments required")
    cells={c["cell_id"]:c for c in prior["cells"] if c.get("unmapped_parent_counterevidence_ids")}
    grouped={};seen=set()
    for a in assessments:
        _fields(a,("cell_id","review_id","scope_match"))
        cid=_text(a["cell_id"]);rid=_text(a["review_id"])
        cell=cells.get(cid)
        if ((cid,rid) in seen or cell is None or rid not in cell["unmapped_parent_counterevidence_ids"]
            or not isinstance(a["scope_match"],str) or a["scope_match"] not in SCOPE_MATCH):
            raise ValueError("unique exact current cell and unmapped active parent counterevidence ID required")
        seen.add((cid,rid))
        grouped.setdefault((cell["criterion"]["key"],cell["alternative"]),[]).append(a)
    return _merge_explicit_assessment_groups(mappings,grouped)


def prepare_pending_decision_recovery(request,waves,task_id,criteria,mappings,*,cell_ids,max_batches):
    """Bind exact pending decision cells to the existing source-recovery worksheet.

    None selects all pending cells within the supplied task's criteria; a
    list selects exact current cell IDs. Parent observations may affect
    multiple criteria but represent one source association. The original
    worksheet decides fresh vs retained versions, limits and cutoffs; this
    adapter never reads, reviews, admits evidence or dispatches work.
    """
    validated=_validate_history(waves)
    request=_restore_criterion_request(request,validated,task_id,criteria)
    merged=_project_history(request,validated) if validated[0] else None
    return _prepare_pending_decision_recovery(request,validated,merged,task_id,criteria,mappings,
                                              cell_ids=cell_ids,max_batches=max_batches)


def _prepare_pending_decision_recovery(request,validated,merged,task_id,criteria,mappings,*,cell_ids,max_batches):
    if type(max_batches) is not int or not 0<=max_batches<=36:
        raise ValueError("bounded exact retained review batch count required")
    packet=_challenge(request,validated,task_id,criteria,mappings,retained=merged)
    return _pending_recovery_from_challenge(request,validated,merged,packet,cell_ids=cell_ids,max_batches=max_batches)


def _pending_recovery_from_challenge(request,validated,merged,packet,*,cell_ids,max_batches):
    """Only use an invocation-local challenge from this exact projection."""
    from execution_workbench_cache import _pending_review_plan
    if type(max_batches) is not int or not 0<=max_batches<=36:
        raise ValueError("bounded exact retained review batch count required")
    pending={c["cell_id"]:c for c in packet["cells"] if c.get("pending_source_context")}
    if cell_ids is None:
        selected=list(pending)
    else:
        if (not isinstance(cell_ids,list) or not cell_ids
                or len(cell_ids)>len(pending) or any(not isinstance(x,str) for x in cell_ids)
                or len(set(cell_ids))!=len(cell_ids) or not set(cell_ids)<=set(pending)):
            raise ValueError("explicit unique current pending decision cell IDs required")
        selected=list(cell_ids)
    def key(row):return row["task_id"],row["alternative"]
    affected={}
    for cid,c in pending.items():
        for k in dict.fromkeys(key(p) for p in c["pending_source_context"]):
            affected.setdefault(k,[]).append(cid)
    allowed={key(p) for cid in selected for p in pending[cid]["pending_source_context"]}
    selected_set=set(selected)
    links={k:dict(task_id=k[0],alternative=k[1],affected_cell_ids=ids,
                    selected_cell_ids=[cid for cid in ids if cid in selected_set])
           for k,ids in affected.items() if k in allowed}
    all_pending=[p for row in merged["unresolved"] for p in row["pending"]] if merged else []
    excluded={key(p) for p in all_pending}-allowed
    fresh=[];batch_links=[]
    if len(excluded)>1024:
        # The existing public worksheet collector rejects larger explicit
        # exclusion envelopes. Retain all original observations rather than
        # passing a truncated exclusion set that would expand scope.
        worksheet=None;status="EXCLUSION_CAPACITY_DEFERRED"
    else:
        worksheet=_pending_review_plan(merged["next_request"] if merged else request,validated,merged,
                                       max_batches=max_batches,excluded=excluded)
        status="UNTRUSTED_PENDING_RECOVERY_PREPARED"
        fresh=_pending_fresh_groups(worksheet,links)
        for admitted,batches in ((True,worksheet["batches"]),(False,worksheet["deferred_batches"])):
            for b in batches:
                affected_ids=list(dict.fromkeys(cid for d in b["directives"] for cid in links[key(d)]["affected_cell_ids"]))
                batch_links.append(dict(batch_fingerprint=b["batch_fingerprint"],admitted=admitted,
                    affected_cell_ids=affected_ids,selected_cell_ids=[cid for cid in affected_ids if cid in selected_set]))
    out=dict(protocol="goal5_exact_pending_decision_recovery_v1",status=status,selected_cell_ids=selected,
             association_links=list(links.values()),fresh_worklist=fresh,retained_batch_links=batch_links,
             worksheet=worksheet,decision_challenge=packet,execution_authorized=False,authority=NOT_AUTHORIZED,
             limitation="Original worksheet controls retained review, fresh rechecks and cutoffs. Worklist is untrusted; each fresh read or exact batch requires an explicit separate call.")
    if worksheet is None:out["all_pending_observations"]=all_pending
    return dict(out,pending_recovery_fingerprint=_fingerprint(out))


def _pending_fresh_groups(worksheet,links):
    """Rebuild exact physical association/URL groups from a checked worksheet."""
    grouped={}
    for i,row in enumerate(worksheet["fresh_rechecks"]):
        key=(row["task_id"],row["alternative"]);identity=(*key,row["url"])
        g=grouped.setdefault(identity,dict(**links[key],url=row["url"],worksheet_recheck_indices=[],route_codes=[]))
        g["worksheet_recheck_indices"].append(i)
        if row["route"] not in g["route_codes"]:g["route_codes"].append(row["route"])
    return [dict(g,fresh_work_fingerprint=_fingerprint(g)) for g in grouped.values()]


def _pending_fresh_budget(options):
    _fields(options,("max_urls_per_association","max_unique_urls"))
    per=options["max_urls_per_association"];total=options["max_unique_urls"]
    if type(per) is not int or not 1<=per<=4 or type(total) is not int or not 1<=total<=36:
        raise ValueError("bounded fresh recovery read budgets required")
    return per,total


def _pending_fresh_directives(fresh_worklist,merged,fresh_work_fingerprints,options):
    """Shared exact native selection/budget, without admitting caller leads."""
    per,total=_pending_fresh_budget(options)
    known={g["fresh_work_fingerprint"]:g for g in fresh_worklist}
    if (not isinstance(fresh_work_fingerprints,list) or not 1<=len(fresh_work_fingerprints)<=144
        or any(not isinstance(x,str) for x in fresh_work_fingerprints)
        or len(set(fresh_work_fingerprints))!=len(fresh_work_fingerprints)
        or not set(fresh_work_fingerprints)<=set(known)):
        raise ValueError("explicit unique current fresh recovery groups required")
    groups={}
    for fid in fresh_work_fingerprints:
        w=known[fid]
        groups.setdefault((w["task_id"],w["alternative"]),[]).append(w["url"])
    if len(groups)>36 or any(len(urls)>per for urls in groups.values()) or len({u for urls in groups.values() for u in urls})>total:
        raise ValueError("selected recovery exceeds explicit read budget; select a smaller batch")
    directives=[dict(task_id=t,alternative=a,urls=urls) for (t,a),urls in groups.items()]
    work=merged["workbench"]
    deferred=[dict(task_id=t["task_id"],alternative=a) for t in work["next_tasks"]+work["review_queue"]
              for a in t["alternatives"] or [None] if (t["task_id"],a) not in groups]
    return directives,deferred

def _attached_pending_recovery(request,validated,merged,decision,*,location,dispatch_input):
    """Attach the shared exact receipt without copying its full challenge."""
    if not any(c.get("pending_source_context") for c in decision["cells"]):return None
    recovery=_pending_recovery_from_challenge(request,validated,merged,decision,cell_ids=None,max_batches=36)
    return dict(receipt={k:v for k,v in recovery.items() if k!="decision_challenge"},
                decision_challenge_location=location,dispatch_input=dispatch_input,max_batches=36)


def start_pending_decision_fresh_round(request,waves,task_id,criteria,mappings,*,cell_ids,max_batches,
                                       expected_recovery_fingerprint,fresh_work_fingerprints,options,
                                       source_reader=None,source_capture_origin="CALLER_SUPPLIED_READER"):
    """Dispatch explicitly selected current fresh recovery groups, never new searches.

    Recompute from original evidence; no caller-supplied leads or trusted
    worksheet. The existing round handles retained originals, conflicts,
    cache reuse, source transport and unresolved work. No review or action
    authority is granted.
    """
    from execution_workbench_round import _start
    _pending_fresh_budget(options)
    validated=_validate_history(waves)
    request=_restore_criterion_request(request,validated,task_id,criteria)
    merged=_project_history(request,validated) if validated[0] else None
    recovery=_prepare_pending_decision_recovery(request,validated,merged,task_id,criteria,mappings,
                                                 cell_ids=cell_ids,max_batches=max_batches)
    if expected_recovery_fingerprint!=recovery["pending_recovery_fingerprint"]:
        raise ValueError("exact current pending recovery fingerprint required")
    directives,deferred=_pending_fresh_directives(recovery["fresh_worklist"],merged,fresh_work_fingerprints,options)
    result=_start(request,validated,directives,max_queries=0,anchors=[],defer_associations=deferred,
                  source_reader=source_reader,source_capture_origin=source_capture_origin,**options)
    out=dict(protocol="goal5_pending_decision_fresh_round_v1",recovery=recovery,
             selected_fresh_work_fingerprints=list(fresh_work_fingerprints),round=result,
             execution_authorized=False,authority=NOT_AUTHORIZED,
             limitation="Exact recovery reads only; retained evidence controls, independent review and all action gates remain.")
    return dict(out,fresh_round_fingerprint=_fingerprint(out))
