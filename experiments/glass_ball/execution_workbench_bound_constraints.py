"""Conservative conditional constraint triage for exact quoted bound lines.

No scalar imputation, normalized bases, actual terms, semantic authentication,
automatic query deferral, selection or execution authority. Original scalar
priority worklist remains unchanged and retained separately.
"""
import re

from execution_intelligence import _fingerprint,_text,NOT_AUTHORIZED
from execution_workbench_decisions import (_challenge,_parent_candidate_id,
    _parent_candidate_reviews,_parent_candidate_state,MAX_PARENT_CANDIDATE_REVIEWS)
from execution_workbench_numeric import (_compare,_source_bodies,_measure_definitions,
    _scan_literal_amounts,_AMOUNT,_amount,_QUALIFIER_PREFIXES,_QUALIFIER_SUFFIXES,
    _qualifiers)
from execution_workbench_priority_value import _prioritize
from execution_workbench_retention import _validate_history

_RELATION={"at most":"UPPER_INCLUSIVE","no more than":"UPPER_INCLUSIVE",
           "at least":"LOWER_INCLUSIVE","no less than":"LOWER_INCLUSIVE"}
_ALLOWED_SCALAR_HOLDS={"MISSING_ACTIVE_NUMERIC_CONTEXT","AMBIGUOUS_NUMERIC_LITERAL"}
_OCCURRENCE_CAP=128
# A directly wrapped qualification is not a standalone quoted term.
_WRAPPED_PREFIX=re.compile(r"(?<!\w)"+_qualifiers(_QUALIFIER_PREFIXES+(
    "not","no","never","not necessarily","not guaranteed","no guarantee",
    "or","and","to","through","if","unless","except","subject to","only if"
))+r"[ \t]*[:=]?[ \t]*$",re.IGNORECASE)
_WRAPPED_CONDITIONAL_HEADER=re.compile(r"^[ \t]*"+_qualifiers((
    "if","unless","except","subject to","only if","provided that","when"
))+r"(?!\w)[^\r\n]*[:,][ \t]*$",re.IGNORECASE)
_WRAPPED_SUFFIX=re.compile(r"^[,;:([ \t]*"+_qualifiers(_QUALIFIER_SUFFIXES+(
    "or","and","to","through","per","if","unless","except","subject to",
    "only if","not guaranteed"
))+r"(?!\w)",re.IGNORECASE)


def _wrapped_qualifier(body,start_line,end_line):
    left=start_line
    while left and body[left-1] in " \t\r\n":left-=1
    previous=body[max(body.rfind("\n",0,left),body.rfind("\r",0,left))+1:left]
    right=end_line
    while right<len(body) and body[right] in " \t\r\n":right+=1
    breaks=[i for i in (body.find("\n",right),body.find("\r",right)) if i>=0]
    following=body[right:min(breaks) if breaks else len(body)]
    return bool(_WRAPPED_PREFIX.search(previous) or _WRAPPED_CONDITIONAL_HEADER.match(previous)
                or _WRAPPED_SUFFIX.match(following))


def _literal_bound(note,basis,bodies):
    """One exact standalone reviewed line in every original body occurrence.

    Do not recover a bound from a clipped 'not at most', a range, estimate,
    unsupported inequality, compound amount, different basis, or a mixed
    quote. Cross-line/applicability semantics still require independent review.
    """
    quote=_text(note["quote"])
    unit=basis["currency"] if basis["unit"]=="currency" else basis["unit"]
    suffix=" ".join((unit,basis["denominator"],basis["period"]))
    pattern=r"(?i:(at most|no more than|at least|no less than)) ("+_AMOUNT.pattern+r") "+re.escape(suffix)+r"\.?"
    m=re.fullmatch(pattern,quote)
    if not m:return None,"NO_EXACT_SUPPORTED_WHOLE_LINE_BOUND"
    body=bodies.pages.get((note["url"],note["text_sha256"]))
    if body is None:raise ValueError("missing exact original source body")
    count=0;offset=0
    while True:
        pos=body.find(quote,offset)
        if pos<0:break
        count+=1
        if count>_OCCURRENCE_CAP:return None,"ORIGINAL_BOUND_OCCURRENCE_CAPACITY"
        end=pos+len(quote)
        # Explicit individual line only; no clipped negation/condition or
        # compound suffix anywhere the same reviewed text occurs.
        start_line=max(body.rfind("\n",0,pos),body.rfind("\r",0,pos))+1
        next_break=[v for v in (body.find("\n",end),body.find("\r",end)) if v>=0]
        end_line=min(next_break) if next_break else len(body)
        if (body[start_line:pos].strip(" \t") or body[end:end_line].strip(" \t")
                or _wrapped_qualifier(body,start_line,end_line)):
            return None,"AMBIGUOUS_ORIGINAL_BOUND_LINE"
        offset=pos+1
    if not count:raise ValueError("reviewed bound quote absent from exact body")
    return dict(review_id=note["review_id"],url=note["url"],text_sha256=note["text_sha256"],
        note_fingerprint=_fingerprint(note),quote=note["quote"],basis=basis,
        relation=_RELATION[m.group(1).lower()],value=m.group(2),exact_line_occurrences=count),None


def _bounds_tests(lower,upper,tests):
    l=None if lower is None else _amount(lower);u=None if upper is None else _amount(upper)
    result=[]
    for original in tests:
        constraint=original["constraint"];t=_amount(constraint["threshold"])
        if constraint["operator"]=="AT_MOST":
            status=("CONDITIONAL_BOUND_BREACH" if l is not None and l>t else
                    "CONDITIONAL_BOUND_SATISFACTION" if u is not None and u<=t else "UNKNOWN")
        else:
            status=("CONDITIONAL_BOUND_BREACH" if u is not None and u<t else
                    "CONDITIONAL_BOUND_SATISFACTION" if l is not None and l>=t else "UNKNOWN")
        result.append(dict(constraint=constraint,status=status,lower_inclusive=lower,upper_inclusive=upper))
    return result


def diagnose(request,waves,task_id,criteria,mappings,measures,observations,policy,*,parent_candidate_reviews=None):
    validated=_validate_history(waves);packet=_challenge(request,validated,task_id,criteria,mappings)
    bodies=_source_bodies(validated);definitions=_measure_definitions(packet,measures)
    numeric=_compare(packet,measures,observations,source_bodies=bodies,parent_candidate_reviews=parent_candidate_reviews)
    scalar=_prioritize(numeric,policy)
    _,by_candidate=_parent_candidate_reviews(parent_candidate_reviews)
    parent={}
    for h in packet["retained_wave_history"]:
        if h["status"]!="ACTIVE":continue
        for n in h["review"]["reviewed"]:
            if n["task_id"]==task_id and n["classification"]=="SUPPORTS_CONTEXT":
                parent.setdefault(n["alternative"],{})[_fingerprint(n)]=n
    cells={c["cell_id"]:c for c in packet["cells"]}
    result=[];candidate_count=0
    for row in scalar["queue"]:
        if not row["constraint_tests"]:continue
        cell=cells[row["cell_id"]];basis=definitions[cell["criterion"]["key"]]["basis"]
        holds=[];bounds=[];candidates=[]
        if any(t["quoted_value"] is not None for t in row["constraint_tests"]):
            route="USE_EXISTING_SCALAR_PRIORITY"
        else:
            route="RECONCILE_BOUND_CONTEXT"
            # Reuse exact active criterion, conflict, provenance, basis,
            # prerequisite and other adverse/unmapped context gates. Only
            # known scalar holds specific to bound literals can be reconsidered.
            if cell["status"]!="CONTEXT_FOR_INDEPENDENT_REVIEW":
                holds.append(cell["status"])
            holds.extend(r for r in row["numeric_reasons"] if r not in _ALLOWED_SCALAR_HOLDS and r not in holds)
            for n in cell["evidence"]:
                bound,reason=_literal_bound(n,basis,bodies)
                if bound is None:holds.append(dict(review_id=n["review_id"],reason=reason))
                else:bounds.append(bound)
            if not bounds:holds.append("NO_EXACT_ACTIVE_BOUND")
            # The scalar path discovers competing parent numeric text only
            # when a scalar candidate exists. Bound-only cells must also
            # retain each same-basis unmapped positive note for scope review.
            mapped=set(cell["review_ids"])
            for digest,n in sorted(parent.get(cell["alternative"],{}).items()):
                if n["review_id"] in mapped:continue
                values,ambiguous=_scan_literal_amounts(n,basis,bodies)
                if not values and not ambiguous:continue
                candidate_count+=1
                if candidate_count>MAX_PARENT_CANDIDATE_REVIEWS:
                    raise ValueError("bounded competing parent bound candidates required")
                cid=_parent_candidate_id(packet,cell,n)
                reviews=by_candidate.get(cid,[])
                state=_parent_candidate_state(reviews)
                candidates.append(dict(candidate_id=cid,review_id=n["review_id"],note_fingerprint=digest,
                    disposition_status=state,reviews=list(reviews),literal_values=values,
                    ambiguous_literal_fragments=ambiguous,admitted_as_support=False))
                if state!="NOT_RELEVANT":holds.append("UNMAPPED_COMPETING_PARENT_BOUND_CONTEXT")
        lower=upper=None;admitted=False
        if route!="USE_EXISTING_SCALAR_PRIORITY" and bounds and not holds:
            lo=[b["value"] for b in bounds if b["relation"]=="LOWER_INCLUSIVE"]
            hi=[b["value"] for b in bounds if b["relation"]=="UPPER_INCLUSIVE"]
            lower=max(lo,key=_amount) if lo else None
            upper=min(hi,key=_amount) if hi else None
            if lower is not None and upper is not None and _amount(lower)>_amount(upper):
                holds.append("CONFLICTING_QUOTED_BOUNDS");lower=upper=None
            else:admitted=True
        tests=_bounds_tests(lower,upper,row["constraint_tests"])
        if admitted:
            route=("VERIFY_CONDITIONAL_BOUND_BREACH" if any(t["status"]=="CONDITIONAL_BOUND_BREACH" for t in tests)
                   else "REVIEW_CONDITIONAL_BOUND_SATISFACTION" if all(t["status"]=="CONDITIONAL_BOUND_SATISFACTION" for t in tests)
                   else "ACQUIRE_REMAINING_DECISIVE_BOUND")
        result.append(dict(cell_id=cell["cell_id"],criterion=cell["criterion"],alternative=cell["alternative"],
            scalar_route=row["route"],route=route,quoted_bounds=bounds,holds=holds,
            quoted_bounds_admitted_for_conditional_triage=admitted,competing_parent_candidates=candidates,
            constraint_tests=tests,independent_review_required=True,resolved=False,execution_authorized=False))
    out=dict(protocol="goal5_untrusted_quoted_bound_constraint_diagnostic_v1",scalar_priority=scalar,bound_cells=result,
        selected_alternative=None,opportunity_rejected=False,best_proven=False,
        matched_scope_authenticated=False,source_context_authenticated=False,independent_review_authenticated=False,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Only explicit whole reviewed literal lines with at most/no more than or at least/no less than and exact supplied basis; "
        "scope, applicability, completeness, qualifiers, original surrounding context and joint meaning remain independently reviewable. "
        "Compatible bounds intersect conditionally; never convert a bound to a scalar estimate or infer full cost, real feasibility or cash. "
        "Existing scalar priority and every other unresolved task remain unchanged; no automatic search suppression, decision gate, recommendation or approval.")
    return dict(out,diagnostic_fingerprint=_fingerprint(out))
