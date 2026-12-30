"""Exact arithmetic over explicit, source-bound competing numeric terms.

Restrictive textual basis: no normalization, unit/FX conversion, estimated
charges, imputed values or semantic authentication. Full reviewed quotes and
their qualifications remain visible. Arithmetic does not establish actual cost,
cleared cash, comparability, commercial superiority or execution authority.
"""
from decimal import Decimal, localcontext
import re
import unicodedata

from execution_intelligence import _text, _ids, _fingerprint, NOT_AUTHORIZED
from execution_workbench import _fields
from execution_workbench_retention import _validate_history
from execution_workbench_decisions import (_challenge,_parent_candidate_id,_parent_candidate_reviews,
                                           _parent_candidate_state, MAX_PARENT_CANDIDATE_REVIEWS)

_AMOUNT = re.compile(r"-?(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,8})?")


def _basis(b):
    _fields(b, ("unit", "currency", "denominator", "period"))
    for key in ("unit", "denominator", "period"):
        value = b[key]
        if _text(value) != value or len(value) > 120 or any(ord(c) < 32 for c in value):
            raise ValueError("bounded exact text basis required")
    if b["unit"] == "currency":
        if not isinstance(b["currency"], str) or not re.fullmatch("[A-Z]{3}", b["currency"]):
            raise ValueError("explicit currency code required")
    elif b["currency"] is not None:
        raise ValueError("noncurrency unit requires null currency")
    return b


def _amount(value):
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value):
        raise ValueError("bounded exact decimal string required")
    return Decimal(value)


# Exact scalar matching must not turn the tail of a range, grouping,
# unsupported sign, or compound unit into a standalone quoted amount.
# This is lexical ambiguity detection only; no range/FX/unit conversion.
_HORIZONTAL = r"[^\S\r\n]"
_NUMERIC_CONNECTORS = "/\\⁄∕×÷*+−-–—‒‐‑‧·"
_GROUP_MARKS = ".,'’ʼ٬٫，．"

# The scalar basis schema has no declared bound/estimate relation. Direct
# lexical qualifiers must therefore remain unresolved rather than turn an
# advertised ceiling, floor or estimate into an exact arithmetic input.
_QUALIFIER_PREFIXES=(
    "up to","at most","at least","starting at","starting from","starts at","starts from",
    "as low as","as high as","as much as","as little as","no more than","no less than",
    "not more than","not less than","not to exceed","not exceeding","less than","more than",
    "greater than","fewer than","less than or equal to","greater than or equal to",
    "under","over","between","from",
    "maximum","maximum of","minimum","minimum of","max","max.","min","min.",
    "approximately","approx.","approx","about","around","roughly","circa","nearly",
    "est.","est","estimated","estimate","estimated at","estimated cost","estimated price","estimate of","projected","projected at",
    "expected","expected at","indicative","indicative at","indicative price","indicative cost","typical","average","on average",
)
_QUALIFIER_SUFFIXES=(
    "maximum","minimum","max","max.","min","min.","estimate","estimated","approximate","approximately",
    "approx.","approx","typical","on average","or more","or less","and up","and above",
    "and below","or higher","or lower","at most","at least",
)


def _qualifiers(phrases):
    return "(?:"+"|".join((_HORIZONTAL+"+").join(re.escape(w) for w in phrase.split(" "))
                          for phrase in phrases)+")"


# Match a reversed prefix at its actual boundary, rather than searching
# every character of a potentially long original body. The initial optional
# LF preserves the previous suffix-anchor behavior before terminal newline.
_QUALIFIED_PREFIX_REVERSED=re.compile(r"^\n?(?:[:=]"+_HORIZONTAL+r"*)?(?:[\])])?"+
                    _qualifiers([phrase[::-1] for phrase in _QUALIFIER_PREFIXES+("not","no","never","not necessarily","not guaranteed","no guarantee")])+r"(?!\w)",re.IGNORECASE)
_QUALIFIED_SUFFIX=re.compile(r"^(?:,"+_HORIZONTAL+r"*)?(?:[\[(]"+_HORIZONTAL+r"*)?"+
                            _qualifiers(_QUALIFIER_SUFFIXES+("if","unless","except","subject to","only if","not guaranteed"))+r"(?!\w)",re.IGNORECASE)


# A directly wrapped qualification is not a standalone quoted term.
_WRAPPED_PREFIX_REVERSED=re.compile(r"^(?:[:=][ \t]*)?"+_qualifiers([p[::-1] for p in _QUALIFIER_PREFIXES+(
    "not","no","never","not necessarily","not guaranteed","no guarantee",
    "or","and","to","through","if","unless","except","subject to","only if"
)])+r"(?!\w)",re.IGNORECASE)
_WRAPPED_CONDITIONAL_HEADER=re.compile(r"^[ \t]*"+_qualifiers((
    "if","unless","except","subject to","only if","provided that","when"
))+r"(?!\w)[^\r\n]*[:,]$",re.IGNORECASE)
_WRAPPED_SUFFIX=re.compile(r"^[,;:([ \t]*"+_qualifiers(_QUALIFIER_SUFFIXES+(
    "or","and","to","through","per","if","unless","except","subject to",
    "only if","not guaranteed"
))+r"(?!\w)",re.IGNORECASE)


def _is_conditional_header(line):
    # Preserve a directly leading condition (including comma continuations)
    # or the final labeled condition segment, without an unanchored scan.
    trimmed=line.rstrip(" \t")
    if not trimmed.endswith((":",",")):return False
    if _WRAPPED_CONDITIONAL_HEADER.match(trimmed):return True
    label_start=max(trimmed.rfind(c,0,len(trimmed)-1) for c in ":;")+1
    comma_start=trimmed.rfind(",",0,len(trimmed)-1)+1
    return any(start and _WRAPPED_CONDITIONAL_HEADER.match(trimmed[start:])
               for start in (label_start,comma_start))


def _wrapped_left_connector(previous):
    # Explicit dangling sign or a number ending in a range/arithmetic
    # connector, not a solitary number, ordinary separator or heading.
    if previous.rsplit(":",1)[-1].strip(" \t") in ("+","-","−"):return True
    c=previous[-1:]
    if not c or not (c in _NUMERIC_CONNECTORS or unicodedata.category(c) in ("Pd","Sm")):return False
    preceding=previous[:-1].rstrip(" \t")
    return bool(preceding and preceding[-1].isdigit())


def _wrapped_right_connector(following):
    c=following[:1]
    if not c:return False
    rest=following[1:].lstrip(" \t")
    if c in "/\\⁄∕":return bool(rest and rest[0].isalnum())
    return bool((c in _NUMERIC_CONNECTORS or unicodedata.category(c) in ("Pd","Sm"))
                and rest and rest[0].isdigit())


def _wrapped_qualifier(body,start_line,end_line,*,check_previous=True,check_following=True):
    if check_previous:
        left=start_line
        while left and body[left-1] in " \t\r\n":left-=1
        previous=body[max(body.rfind("\n",0,left),body.rfind("\r",0,left))+1:left]
        if (_WRAPPED_PREFIX_REVERSED.match(previous[::-1]) or _is_conditional_header(previous)
                or _wrapped_left_connector(previous)):
            return True
    if check_following:
        right=end_line
        while right<len(body) and body[right] in " \t\r\n":right+=1
        breaks=[i for i in (body.find("\n",right),body.find("\r",right)) if i>=0]
        following=body[right:min(breaks) if breaks else len(body)]
        if _WRAPPED_SUFFIX.match(following) or _wrapped_right_connector(following):return True
    return False


def _direct_qualified_context(text,start,end):
    start_line=max(text.rfind("\n",0,start),text.rfind("\r",0,start))+1
    breaks=[i for i in (text.find("\n",end),text.find("\r",end)) if i>=0]
    end_line=min(breaks) if breaks else len(text)
    preceding=text[start_line:start]
    following=text[end:end_line]
    if _is_conditional_header(preceding):
        return True
    # A normal same-line label or separate sentence is not arbitrarily
    # joined to an adjacent unrelated paragraph. Only direct lexical wraps
    # at the expression boundary are reconsidered.
    before=start_line>0 and not preceding.strip(" \t")
    after=end_line<len(text) and not following.strip(" \t")
    return (before or after) and _wrapped_qualifier(text,start_line,end_line,
        check_previous=before,check_following=after)


# Exact adjacent accounting annotations; no debit/credit sign conversion.
# Reverse the prefix to avoid searching the entire source body for a suffix.
_ACCOUNTING_PREFIX_REVERSED=re.compile(
    r"^(?::\s*)?(?:\)\s*(?:RC|RD)\s*\(|\]\s*(?:RC|RD)\s*\[|(?:RC|RD)(?!\w))",re.IGNORECASE)
_ACCOUNTING_SUFFIX=re.compile(
    r"^(?:,\s*)?(?:\(\s*(?:CR|DR)\s*\)|\[\s*(?:CR|DR)\s*\]|(?:CR|DR)(?!\w))",re.IGNORECASE)

def _connector(c):
    return c in _NUMERIC_CONNECTORS or unicodedata.category(c) in ("Pd","Sc","Sm")


def _boundary_reason(text,start,end,*,currency=False):
    prefix,tail=text[:start],text[end:]
    # Only trim an actual boundary run. Searching the entire prefix with
    # a suffix-anchored whitespace regex restarted at every internal space
    # and became quadratic on long retained bodies.
    # Python's original $ also matched immediately before a terminal LF.
    # Preserve that exact behavior without scanning internal runs.
    end_trim=len(prefix)-int(prefix.endswith("\n"))
    l=end_trim
    while l and prefix[l-1].isspace() and prefix[l-1] not in "\r\n":l-=1
    r=0
    while r<len(tail) and tail[r].isspace() and tail[r] not in "\r\n":r+=1
    left,right=prefix[:l]+prefix[end_trim:],tail[r:]
    immediate=prefix[-1:]
    before=left[-1:]
    trailing=tail[:1]
    after=right[:1]
    label_equals=before=="=" and re.search(r"[A-Za-z]"+_HORIZONTAL+r"*=$",left)
    leading_bad=bool(
        (immediate and (re.fullmatch(r"\w",immediate) or immediate in _GROUP_MARKS or (_connector(immediate) and not label_equals)))
        or (before and (before.isdigit() or (_connector(before) and not label_equals) or
            (before in _GROUP_MARKS and len(left)>1 and left[-2].isdigit())))
        or re.search(r"\d"+_HORIZONTAL+r"+(?:(?:up"+_HORIZONTAL+r"+)?(?:to|through|or|and)(?:"+_HORIZONTAL+r"+(?:about|around|approximately|roughly))?)$",left,re.IGNORECASE)
        or (immediate==":" and len(prefix)>1 and prefix[-2].isdigit()))
    trailing_bad=bool(
        (trailing and (re.fullmatch(r"\w",trailing) or _connector(trailing)))
        or re.match(r"[.,][0-9]",tail)
        or (after and after in "/\\⁄∕")
        or (after and unicodedata.category(after)=="Pd")
        or re.match(r"(?:per|or|and|to|through)"+_HORIZONTAL+r"+[^\W\d_]",right,re.IGNORECASE)
        or (after and _connector(after) and
            re.match(_HORIZONTAL+r"*\d",right[1:])))
    if leading_bad:return "AMBIGUOUS_LEADING_NUMERIC_CONTEXT"
    if trailing_bad:return "AMBIGUOUS_TRAILING_BASIS_CONTEXT"
    # Accounting notation is not an unsigned exact price. Surrounding
    # delimiters or adjacent CR/DR may indicate a reversal, debit or credit,
    # whose direction depends on the account/source. Require independent
    # interpretation instead of silently binding a positive scalar.
    if currency:
        # An exact accounting enclosure can span rendered line breaks.
        # Keep the existing horizontal boundaries for other token classes.
        sign_left,sign_right=prefix.rstrip(),tail.lstrip()
        if ((sign_left[-1:],sign_right[:1]) in (("(",")"),("[","]"),("（","）"))
                or _ACCOUNTING_PREFIX_REVERSED.match(sign_left[::-1])
                or _ACCOUNTING_SUFFIX.match(sign_right)):
            return "AMBIGUOUS_ACCOUNTING_SIGN_CONTEXT"
    if (_QUALIFIED_PREFIX_REVERSED.match(left[::-1]) or _QUALIFIED_SUFFIX.match(right)
            or _direct_qualified_context(text,start,end)):
        return "AMBIGUOUS_QUALIFIED_NUMERIC_CONTEXT"
    return None


class _NumericBodyIndex:
    def __init__(self,pages):
        self.pages=pages
        self.scans={}


def _source_bodies(validated):
    # Only invocation-local, fully replayed original collection receipts;
    # no caller-supplied trust token, reread or mutable review projection.
    return _NumericBodyIndex({(p["url"],p["text_sha256"]):p["text"]
            for w,*_ in validated[1] for p in w["collection"]["pages"]})


def _scan_literal_amounts(note,basis,source_bodies):
    key=(note["url"],note["text_sha256"],note["quote"],
         basis["unit"],basis["currency"],basis["denominator"],basis["period"])
    cached=source_bodies.scans.get(key)
    if cached is not None:return cached
    result=_scan_uncached(note,basis,source_bodies)
    # Bounded invocation-local cache only; never reuse a result across
    # caller requests, body versions, quote strings or exact measurement bases.
    if len(source_bodies.scans)<4096:source_bodies.scans[key]=result
    return result


def _scan_uncached(note,basis,source_bodies):
    unit = basis["currency"] if basis["unit"] == "currency" else basis["unit"]
    suffix = re.escape(" ".join((unit, basis["denominator"], basis["period"])))
    pattern = r"(" + _AMOUNT.pattern + r") " + suffix
    quote=note["quote"];values=[];ambiguous=[]
    body=source_bodies.pages.get((note["url"],note["text_sha256"]))
    if body is None:raise ValueError("missing exact original source body for numeric binding")
    matches=list(re.finditer(pattern,quote))
    if not matches:return values,ambiguous
    # A reviewed quote may be an exact substring of a range or grouped amount.
    # A unique clean occurrence cannot disambiguate another ambiguous occurrence
    # without an explicit offset. Retain the quote and hold all such candidates.
    def occurrences(literal):
        starts=[];offset=0
        while len(starts)<129:
            pos=body.find(literal,offset)
            if pos<0:break
            starts.append(pos);offset=pos+1
        return starts
    starts=occurrences(quote);trim_offset=0
    if not starts:
        # Ordinary retained source review has always validated the exact
        # nonempty _text(quote) core while preserving the raw note. Replay
        # that already validated core only when the raw string is absent.
        # Keep raw matching, raw diagnostic offsets, retained identity and
        # every original core occurrence; never normalize internal content.
        core=_text(quote)
        if core!=quote:
            starts=occurrences(core)
            trim_offset=len(quote)-len(quote.lstrip())
    if not starts:raise ValueError("review quote absent from exact original body")
    for m in matches:
        reason=_boundary_reason(quote,m.start(),m.end(),currency=basis["unit"]=="currency")
        if reason is None and len(starts)>128:
            reason="ORIGINAL_QUOTE_OCCURRENCE_CAPACITY"
        if reason is None and any(_boundary_reason(body,pos+m.start()-trim_offset,pos+m.end()-trim_offset,currency=basis["unit"]=="currency") for pos in starts):
            reason="AMBIGUOUS_ORIGINAL_BODY_BOUNDARY"
        if reason:
            ambiguous.append(dict(fragment=m.group(1),start=m.start(),end=m.end(),reason=reason))
        else:
            values.append(m.group(1))
    return values,ambiguous


def _contains(note,value,basis,source_bodies):
    return value in _scan_literal_amounts(note,basis,source_bodies)[0]


def _quoted_amounts(note,basis,source_bodies):
    return {_amount(value) for value in _scan_literal_amounts(note,basis,source_bodies)[0]}


def compare(request, waves, task_id, criteria, mappings, measures, observations, *, parent_candidate_reviews=None):
    validated=_validate_history(waves)
    return _compare(_challenge(request,validated,task_id,criteria,mappings),measures,observations,
                    source_bodies=_source_bodies(validated),parent_candidate_reviews=parent_candidate_reviews)


def _measure_definitions(packet,measures):
    alternatives=packet["alternatives"]
    keys = {c["criterion"]["key"] for c in packet["cells"]}
    if not isinstance(measures, list) or not 1 <= len(measures) <= len(keys):
        raise ValueError("explicit numeric measure subset required")
    defined = {}
    for m in measures:
        _fields(m, ("criterion", "basis", "baseline"))
        key = _ids([m["criterion"]])[0]
        if key not in keys or key in defined or m["baseline"] not in alternatives:
            raise ValueError("unique numeric criterion and explicit existing baseline required")
        _basis(m["basis"])
        defined[key] = m

    return defined


def _competing_parent_candidates(packet,defined,by_candidate,source_bodies):
    """Find only new exact same-basis literals, without inferring relevance.

    A parent quote has no criterion identity. A different amount in an active
    positive note for this exact task and alternative requires explicit scope
    review, even when an older mapped amount already supports triage.
    """
    parent={}
    for h in packet["retained_wave_history"]:
        if h["status"]!="ACTIVE":continue
        for n in h["review"]["reviewed"]:
            if n["task_id"]==packet["task_id"] and n["classification"]=="SUPPORTS_CONTEXT":
                parent.setdefault(n["alternative"],{})[_fingerprint(n)]=n
    result={};count=0
    for cell in packet["cells"]:
        key=cell["criterion"]["key"]
        if key not in defined:continue
        basis=defined[key]["basis"]
        quoted={v for n in cell["evidence"] for v in _quoted_amounts(n,basis,source_bodies)}
        if not quoted:continue
        mapped=set(cell["review_ids"])
        for digest,note in sorted(parent.get(cell["alternative"],{}).items()):
            if note["review_id"] in mapped:continue
            values,ambiguous=_scan_literal_amounts(note,basis,source_bodies)
            literals=list(dict.fromkeys(values))
            if not ({_amount(v) for v in literals}-quoted or ambiguous):continue
            count+=1
            if count>MAX_PARENT_CANDIDATE_REVIEWS:
                raise ValueError("bounded competing parent numeric candidates required")
            aid=_parent_candidate_id(packet,cell,note)
            reviews=by_candidate.get(aid,[])
            result.setdefault(cell["cell_id"],[]).append(dict(candidate_id=aid,
                review_id=note["review_id"],note_fingerprint=digest,note=note,
                literal_values=literals,basis=basis,disposition_status=_parent_candidate_state(reviews),
                **({"ambiguous_literal_fragments":ambiguous} if ambiguous else {}),
                reviews=list(reviews),admitted_as_support=False,
                action="CHECK_RELEVANCE_AND_EXPLICIT_CRITERION_MAPPING_OR_RECORD_NON_RELEVANCE"))
    return result


def _compare(packet,measures,observations,*,source_bodies,parent_candidate_reviews=None):
    task_id=packet["task_id"]
    cells = {(c["criterion"]["key"], c["alternative"]): c for c in packet["cells"]}
    alternatives = packet["alternatives"]
    defined = _measure_definitions(packet,measures)
    reviews,by_candidate=_parent_candidate_reviews(parent_candidate_reviews)
    competing=_competing_parent_candidates(packet,defined,by_candidate,source_bodies)

    known = {}
    permitted = {task_id, *(c["criterion_task_id"] for c in packet["cells"] if c["criterion_task_id"])}
    for h in packet["retained_wave_history"]:
        for n in h["review"]["reviewed"]:
            if n["task_id"] in permitted:
                known.setdefault(n["review_id"], []).append(n)
    if not isinstance(observations, list) or len(observations) > 512:
        raise ValueError("bounded explicit observations required")
    grouped = {}
    for obs in observations:
        _fields(obs, ("criterion", "alternative", "review_id", "basis", "value"))
        key = (_ids([obs["criterion"]])[0], _text(obs["alternative"]))
        rid = _ids([obs["review_id"]])[0]
        if key[0] not in defined or key not in cells or rid not in cells[key]["review_ids"]:
            raise ValueError("observation must map to exact criterion, alternative and review")
        basis = _basis(obs["basis"])
        _amount(obs["value"])
        if not any(_contains(n, obs["value"], basis,source_bodies) for n in known.get(rid, [])):
            raise ValueError("amount and complete literal basis not found in reviewed quote")
        items = grouped.setdefault(key, [])
        if obs in items:
            raise ValueError("duplicate numeric observation")
        items.append(obs)

    # An incomplete review explicitly bound to a different alternative
    # does not by itself invalidate a local quote, provided there is no
    # shared source identity within this decision. Keep actual contrary
    # reviews, unknown associations, task conflicts and all global
    # arithmetic gates conservative. Include pending source identities
    # so a source shared by an unreviewed alternative is not treated as
    # independently attributable.
    adverse=packet["active_counterevidence"]
    separate={a:False for a in alternatives}
    if adverse and packet["task_route"] not in ("RESOLVE_CONFLICT","DEFER_PREREQUISITES") and all(
        n["classification"] in ("PARTIAL","UNKNOWN") and n["alternative"] in alternatives
        and n.get("url") and n.get("text_sha256") for n in adverse):
        source_identities={a:(set(),set()) for a in alternatives}
        for h in packet["retained_wave_history"]:
            if h["status"]!="ACTIVE":continue
            for field in ("reviewed","unreviewed","missing_reads"):
                for n in h["review"][field]:
                    if n["task_id"] in permitted and n["alternative"] in source_identities:
                        urls,hashes=source_identities[n["alternative"]]
                        if n.get("url"):urls.add(n["url"])
                        if n.get("text_sha256"):hashes.add(n["text_sha256"])
        for alternative,(urls,hashes) in source_identities.items():
            separate[alternative]=all(n["alternative"]!=alternative and n["url"] not in urls
                and n["text_sha256"] not in hashes for n in adverse)

    comparisons = []
    for key, measure in defined.items():
        rows = []
        for alternative in alternatives:
            cell = cells[key, alternative]
            obs = grouped.get((key, alternative), [])
            reasons = []
            if cell["status"] != "CONTEXT_FOR_INDEPENDENT_REVIEW":
                reasons.append(cell["status"])
            if set(cell["available_child_review_ids"])-set(cell["review_ids"]) and "UNMAPPED_ACTIVE_CHILD_CONTEXT" not in reasons:
                reasons.append("UNMAPPED_ACTIVE_CHILD_CONTEXT")
            if any(o["basis"] != measure["basis"] for o in obs):
                reasons.append("BASIS_MISMATCH")
            active = [o for o in obs if o["basis"] == measure["basis"] and
                      any(n["review_id"] == o["review_id"] and _contains(n, o["value"], o["basis"],source_bodies)
                          for n in cell["evidence"])]
            # Each mapped active quote must provide a matched exact observation;
            # stale or unmapped numbers cannot supply otherwise missing context.
            if not active or any(not any(n["review_id"] == o["review_id"] and
                                         _contains(n, o["value"], o["basis"],source_bodies) for o in active)
                                 for n in cell["evidence"]):
                reasons.append("MISSING_ACTIVE_NUMERIC_CONTEXT")
            values = {_amount(o["value"]) for o in active}
            scans=[(n["review_id"],*_scan_literal_amounts(n,measure["basis"],source_bodies)) for n in cell["evidence"]]
            quoted = {_amount(v) for _,literals,_ in scans for v in literals}
            ambiguous=[dict(review_id=rid,**part) for rid,_,parts in scans for part in parts]
            if ambiguous:
                reasons.append("AMBIGUOUS_NUMERIC_LITERAL")
            if len(values | quoted) > 1:
                reasons.append("CONFLICTING_VALUES")
            candidates=competing.get(cell["cell_id"],[])
            if any(c["disposition_status"]!="NOT_RELEVANT" for c in candidates):
                reasons.append("UNMAPPED_COMPETING_NUMERIC_CONTEXT")
            # A local exact quoted amount is useful for provisional research
            # triage even while another alternative is missing. Never relax
            # the original all-alternative arithmetic gate. Any task conflict
            # or adverse evidence that cannot be isolated to a different
            # alternative prevents even local triage.
            local_reasons = list(reasons)
            if (adverse and not separate[alternative]) or packet["task_route"] in ("RESOLVE_CONFLICT", "DEFER_PREREQUISITES") or set(cell["evidence_task_routes"]) & {"RESOLVE_CONFLICT","DEFER_PREREQUISITES"}:
                local_reasons.append("TASK_CONTEXT_CONFLICT_OR_PREREQUISITE")
            local_value = format(next(iter(values)), "f") if len(values) == 1 and not local_reasons else None
            if (packet["active_counterevidence"] or packet["task_route"] in ("RESOLVE_CONFLICT","DEFER_PREREQUISITES")
                    or cell["evidence_task_routes"] != ["INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW"]):
                reasons.append("TASK_CONTEXT_UNRESOLVED")
            rows.append({"alternative": alternative, "cell_id": cell["cell_id"], "observations": obs,
                         "local_quote_value_for_triage": local_value, "local_reasons": local_reasons,
                         "reasons": reasons, "value": format(next(iter(values)), "f") if len(values) == 1 and not reasons else None})
            if ambiguous:
                rows[-1]["ambiguous_literal_fragments"]=ambiguous
            if candidates:
                rows[-1]["competing_parent_candidates"]=candidates
            if local_value is not None and separate[alternative]:
                rows[-1]["other_alternative_counterevidence_ids"]=sorted({n["review_id"] for n in adverse})
        differences = []
        if all(r["value"] is not None for r in rows):
            with localcontext() as context:
                context.prec = 40
                baseline = Decimal(next(r["value"] for r in rows if r["alternative"] == measure["baseline"]))
                differences = [{"alternative": r["alternative"], "value": r["value"],
                                "difference_vs_baseline": format(Decimal(r["value"]) - baseline, "f")} for r in rows]
        comparisons.append({"criterion": key, "basis": measure["basis"], "baseline": measure["baseline"],
                            "cells": rows, "differences": differences,
                            "status": "CONDITIONAL_ARITHMETIC" if differences else "UNRESOLVED"})
    out = {"protocol": "goal5_untrusted_numeric_comparison_v1", "decision_challenge": packet,
            "comparisons": comparisons, "selected_alternative": None, "actual_outcome_proven": False,
            "best_proven": False, "independent_review_authenticated": False,
            "matched_scope_authenticated": False, "execution_authorized": False, "authority": NOT_AUTHORIZED,
            "limitation": "Exact conditional arithmetic only; independent review of meaning, scope, qualifiers and all costs is required."}
    if reviews:
        ids={c["candidate_id"] for group in competing.values() for c in group}
        out["parent_candidate_review_history"]=reviews
        out["inactive_or_unmatched_parent_candidate_reviews"]=[r for r in reviews if r["candidate_id"] not in ids]
    return out


def extract_numeric_observations(request,waves,task_id,criteria,mappings,measures,*,parent_candidate_reviews=None):
    """Extract exact literal decimal candidates for explicitly mapped bases.

    Only caller-mapped, active review notes are inspected; no inference of
    semantic applicability, meaning, currency, unit, scope, or missing values.
    Preserve all exact lexemes and held cells. The existing comparison gate
    determines whether candidate observations permit conditional arithmetic.
    """
    validated=_validate_history(waves)
    return _extract_numeric_observations(_challenge(request,validated,task_id,criteria,mappings),measures,source_bodies=_source_bodies(validated),parent_candidate_reviews=parent_candidate_reviews)


def _extract_numeric_observations(packet,measures,*,source_bodies,parent_candidate_reviews=None):
    defined=_measure_definitions(packet,measures)
    cells=[];observations=[]
    for cell in packet["cells"]:
        key=cell["criterion"]["key"]
        if key not in defined:
            continue
        basis=defined[key]["basis"]
        candidates=[];seen=set();missing=[];ambiguous=[]
        for note in cell["evidence"]:
            values,parts=_scan_literal_amounts(note,basis,source_bodies)
            ambiguous.extend(dict(review_id=note["review_id"],**part) for part in parts)
            if not values:
                missing.append(note["review_id"])
            for value in values:
                identity=(note["review_id"],value)
                if identity not in seen:
                    seen.add(identity)
                    candidates.append(dict(criterion=key,alternative=cell["alternative"],
                        review_id=note["review_id"],basis=basis,value=value))
        ready=cell["status"]=="CONTEXT_FOR_INDEPENDENT_REVIEW"
        if ready:
            observations.extend(candidates)
        cells.append(dict(cell_id=cell["cell_id"],criterion=key,alternative=cell["alternative"],
            context_status=cell["status"],literal_candidates=candidates,
            missing_literal_review_ids=sorted(set(missing)),inactive_review_ids=cell["inactive_review_ids"],
            pending_source_context=cell.get("pending_source_context",[]),
            **({"ambiguous_literal_fragments":ambiguous} if ambiguous else {}),
            status=("HELD_CONTEXT" if not ready else "AMBIGUOUS_LITERAL_CONTEXT" if ambiguous
                    else "MISSING_LITERAL_CONTEXT" if not candidates or missing
                    else "LITERAL_CANDIDATES_FOR_CONDITIONAL_ARITHMETIC")))
    count=len(observations)
    # Never silently select a prefix of competing candidate values to meet
    # the existing comparison API bound. All exact candidates remain above.
    capacity=count>512
    reviews,_=_parent_candidate_reviews(parent_candidate_reviews)
    comparison=None if capacity else _compare(packet,measures,observations,source_bodies=source_bodies,parent_candidate_reviews=reviews)
    unresolved=[c["cell_id"] for c in cells if c["status"]!="LITERAL_CANDIDATES_FOR_CONDITIONAL_ARITHMETIC"]
    if comparison is not None:
        unresolved=list(dict.fromkeys([*unresolved,*(r["cell_id"] for m in comparison["comparisons"] for r in m["cells"]
            if r["local_quote_value_for_triage"] is None)]))
    else:
        unresolved=[c["cell_id"] for c in cells]
    out=dict(protocol="goal5_literal_numeric_observation_extraction_v1",
        status="OBSERVATION_CAPACITY_DEFERRED" if capacity else "UNTRUSTED_LITERAL_OBSERVATIONS_ONLY",
        cells=cells,candidate_observation_count=count,
        all_literal_candidate_count=sum(len(c["literal_candidates"]) for c in cells),
        observations=[] if capacity else observations,unresolved_cells=unresolved,comparison=comparison,
        semantic_scope_verified=False,independent_review_authenticated=False,actual_outcome_proven=False,
        best_proven=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Literal quote extraction only; explicit scope/meaning and all qualifiers, actual costs and outcomes still need independent review.")
    # The ordinary comparison already carries the original challenge;
    # include it directly only when the capacity hold prevented comparison.
    if capacity:
        out["decision_challenge"]=packet
        if reviews:out["parent_candidate_review_history"]=reviews
    return dict(out,extraction_fingerprint=_fingerprint(out))
