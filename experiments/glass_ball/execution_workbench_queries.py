"""Scoped, bounded search-lead routing for explicitly supplied opportunities.

Uses G1's existing search(request) contract, no implicit network/client,
discovery of opportunities, semantic evidence admission or action. Search
order is a transport heuristic, not a commercial ranking or recommendation.
"""
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations
from math import comb
from http.client import HTTPException
from market_sources import Sources,transport_error_text

from execution_dry_run import _public_urls
from execution_intelligence import _fingerprint, _text, _time, NOT_AUTHORIZED
from execution_workbench import build, _fields
from execution_workbench_sources import _prepare_from_work

# Generic research intents, never a preferred business or execution tactic.
INTENTS = {
    "buyer":"buyer requirements procurement", "competitors":"alternatives prices terms",
    "permissions":"operator eligibility rules terms", "offer":"product requirements offer terms",
    "price":"price fees refund terms", "fulfillment":"supplier capacity service terms",
    "positioning":"buyer requirements alternatives", "trust":"guarantee references terms",
    "channel":"channel eligibility fees terms", "lead_quality":"eligible buyer data rules",
    "message":"buyer objections messaging terms", "followup":"contact policy opt out",
    "sales":"purchase process objections terms", "payment":"payment settlement fees holds",
    "onboarding":"onboarding requirements process", "retention":"renewal cancellation terms",
    "tooling":"official integration capabilities limits", "human_handoff":"support escalation policies",
    "failure_recovery":"failure refund recovery terms",
}


def _clean(value):
    return " ".join(_text(value).split())


def _anchor(value, candidates):
    text=_clean(value)
    if len(text)<2 or not any(text.casefold() in _clean(c).casefold() for c in candidates):
        raise ValueError("query anchor must be a literal portion of supplied scope or question")
    return text


_COMPLETE_QUERY_POLICY="BOUNDED_PRIORITY_COMPLETE_TASK_COVERAGE"
_REFINED_QUERY_POLICY="BOUNDED_PRIORITY_REFINED_COMPLETE_TASK_COVERAGE"
_EXCHANGE_QUERY_POLICY="BOUNDED_PRIORITY_EXCHANGE_COMPLETE_TASK_COVERAGE"
_RESIDUAL_QUERY_POLICY="BOUNDED_PRIORITY_RESIDUAL_COMPLETE_TASK_COVERAGE"
_RESIDUAL_EXCHANGE_QUERY_POLICY="BOUNDED_PRIORITY_RESIDUAL_EXCHANGE_COMPLETE_TASK_COVERAGE"
_RESIDUAL_QUERY_POLICIES=(_RESIDUAL_QUERY_POLICY,_RESIDUAL_EXCHANGE_QUERY_POLICY)
_RESIDUAL_QUERY_BASIS="EXACT_ACTIVE_CONTEXT_PLUS_ALL_REMAINING_NAMED_ALTERNATIVE_TRANSPORT_ASSOCIATIONS_NOT_EVIDENCE"
_QUERY_POLICIES=("ORDERED","PRIORITY_TASK_COVERAGE","BOUNDED_PRIORITY_TASK_COVERAGE",_COMPLETE_QUERY_POLICY,_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY,*_RESIDUAL_QUERY_POLICIES)
_QUERY_SUBSET_CAP=4096
_QUERY_REFINEMENT_CAP=4096
_QUERY_EXCHANGE_CAP=4096


def _exact_query_selection(groups,priorities,greedy,max_queries):
    """Bounded exact lexicographic coverage; preserve greedy on equal scores.

    Query groups are literal transport identities, not evidence equivalence.
    Distinct tasks dominate alternative depth within each priority tier.
    """
    keys=list(groups);size=min(len(keys),max_queries)
    count=comb(len(keys),size)
    if count>_QUERY_SUBSET_CAP:
        return greedy,dict(mode="GREEDY_FALLBACK",subsets_evaluated=0,
            subset_cap=_QUERY_SUBSET_CAP,exact_priority_coverage=False)
    task_bits={tid:1<<i for i,tid in enumerate(priorities)}
    masks={}
    for k,q in groups.items():
        bits=[0,0,0];depth=[0,0,0]
        for a in q["associations"]:
            tid=a["task_id"];tier=priorities[tid]
            bits[tier]|=task_bits[tid];depth[tier]+=1
        masks[k]=(bits,depth)
    def score(group):
        union=[0,0,0];counts=[0,0,0]
        for k in group:
            bits,depth=masks[k]
            for i in range(3):union[i]|=bits[i];counts[i]+=depth[i]
        return tuple(v for i in range(3) for v in (union[i].bit_count(),counts[i]))
    best=tuple(greedy);best_score=score(best)
    for group in combinations(keys,size):
        value=score(group)
        if value>best_score:best,best_score=group,value
    return {k:groups[k] for k in best},dict(mode="EXACT_BOUNDED",subsets_evaluated=count,
        subset_cap=_QUERY_SUBSET_CAP,exact_priority_coverage=True,priority_score=list(best_score))


def _complete_query_selection(groups,current,priorities,greedy,max_queries,*,residual_credits=frozenset(),refine=False,exchange=False):
    """Bounded complete named-association transport coverage, then breadth/depth.

    The denominator is every named alternative of each active task, even if
    an alternative is explicitly deferred, needs a shorter anchor, or is not
    part of a narrowly requested recheck. This counts transport requests
    only; it cannot establish source relevance or decision completeness.
    """
    tasks={tid:t for (tid,_),t in current.items()}
    required={tid:{(tid,a) for a in t["alternatives"] or [None]}-residual_credits for tid,t in tasks.items()}
    required={tid:pairs for tid,pairs in required.items() if pairs}
    pair_bits={pair:1<<i for i,pair in enumerate(pair for tid in tasks
               for pair in ((tid,a) for a in tasks[tid]["alternatives"] or [None]))}
    masks={tid:sum(pair_bits[pair] for pair in pairs) for tid,pairs in required.items()}
    tier_masks=[[] for _ in range(3)];tier_pairs=[0,0,0]
    for tid,mask in masks.items():
        tier=priorities[tid];tier_masks[tier].append(mask);tier_pairs[tier]|=mask
    group_masks={};pair_group={}
    for k,q in groups.items():
        bit=0
        for a in q["associations"]:
            pair=(a["task_id"],a["alternative"]);bit|=pair_bits[pair];pair_group[pair]=k
        group_masks[k]=bit
    bundles={tid:frozenset(pair_group[p] for p in pairs)
             for tid,pairs in required.items() if pairs<=pair_group.keys()}
    def score(bits):
        return tuple(v for i,ms in enumerate(tier_masks) for v in
            (sum((bits&m)==m for m in ms),sum(bool(bits&m) for m in ms),(bits&tier_pairs[i]).bit_count()))
    def union(keys):
        bits=0
        for k in keys:bits|=group_masks[k]
        return bits
    keys=list(groups);size=min(len(keys),max_queries);count=comb(len(keys),size)
    best=tuple(greedy);best_bits=union(best);best_score=score(best_bits)
    if count<=_QUERY_SUBSET_CAP:
        for group in combinations(keys,size):
            bits=union(group);value=score(bits)
            if value>best_score:best,best_bits,best_score=group,bits,value
        mode="EXACT_BOUNDED";evaluated=count
    else:
        # Large incidence sets: bounded greedy closure over individual phrases
        # and whole feasible named-task bundles. Score the result against the
        # existing breadth-greedy choice, retain the stronger one. This is
        # explicitly heuristic (not an exact optimum).
        selected=[];selected_set=set();bits=0
        while len(selected)<size:
            remaining=size-len(selected)
            options=[(k,) for k in keys if k not in selected_set]
            options.extend(tuple(k for k in keys if k in bundle and k not in selected_set)
                           for bundle in bundles.values() if 0<len(bundle-selected_set)<=remaining)
            winner=None;winner_value=None;winner_bits=None
            for option in options:
                new_bits=bits|union(option);rank=(*score(new_bits),-len(option))
                if winner_value is None or rank>winner_value:
                    winner,winner_value,winner_bits=option,rank,new_bits
            if not winner:break
            selected.extend(winner);selected_set.update(winner);bits=winner_bits
        value=score(bits)
        if value>best_score:best,best_bits,best_score=tuple(selected),bits,value
        mode="GREEDY_FALLBACK";evaluated=0
    refinement=None
    if refine and mode=="GREEDY_FALLBACK":
        # Each association belongs to exactly one literal phrase group, so
        # removing its bitmask cannot erase an association in another group.
        # Begin at the stronger existing greedy result; strictly improving
        # deterministic swaps preserve both query budget and baseline score.
        baseline_score=list(best_score);evaluations=0;swaps=0;local_optimum=False
        while evaluations<_QUERY_REFINEMENT_CAP:
            selected_set=set(best)
            outside=[k for k in keys if k not in selected_set]
            winner=None;winner_score=best_score;winner_bits=best_bits
            exhausted=False
            for index,outgoing in enumerate(best):
                retained=best_bits&~group_masks[outgoing]
                for incoming in outside:
                    if evaluations==_QUERY_REFINEMENT_CAP:
                        exhausted=True;break
                    trial=retained|group_masks[incoming];value=score(trial);evaluations+=1
                    if value>winner_score:
                        winner=(index,incoming);winner_score=value;winner_bits=trial
                if exhausted:break
            if winner is None:
                local_optimum=not exhausted;break
            index,incoming=winner
            best=best[:index]+(incoming,)+best[index+1:]
            best_bits,best_score=winner_bits,winner_score;swaps+=1
        refinement=dict(evaluations=evaluations,evaluation_cap=_QUERY_REFINEMENT_CAP,
            improving_swaps=swaps,baseline_priority_complete_score=baseline_score,
            evaluation_cap_reached=evaluations==_QUERY_REFINEMENT_CAP,
            single_swap_local_optimum_proven=local_optimum)
    exchange_refinement=None
    if exchange and mode=="GREEDY_FALLBACK":
        # A single-exchange local optimum can miss a higher-priority complete
        # task needing two coordinated phrase changes. Start from the existing
        # refined seed, with a separate fixed evaluation bound. Equal-sized
        # moves preserve the budget and all explicit deferred associations.
        initial_score=list(best_score);evaluations=0;single_moves=double_moves=0;local_optimum=False
        while evaluations<_QUERY_EXCHANGE_CAP:
            selected_set=set(best);outside=[k for k in keys if k not in selected_set]
            winner=None;winner_score=best_score;winner_bits=best_bits;exhausted=False
            for cardinality in (1,2):
                for outgoing in combinations(range(len(best)),cardinality):
                    retained=best_bits
                    for index in outgoing:retained&=~group_masks[best[index]]
                    for incoming in combinations(outside,cardinality):
                        if evaluations==_QUERY_EXCHANGE_CAP:
                            exhausted=True;break
                        trial=retained|union(incoming);value=score(trial);evaluations+=1
                        if value>winner_score:
                            winner=(outgoing,incoming);winner_bits=trial;winner_score=value
                    if exhausted:break
                if exhausted:break
            if winner is None:
                local_optimum=not exhausted;break
            outgoing,incoming=winner;replaced=list(best)
            for index,k in zip(outgoing,incoming,strict=True):replaced[index]=k
            best=tuple(replaced);best_bits,best_score=winner_bits,winner_score
            if len(outgoing)==1:single_moves+=1
            else:double_moves+=1
        exchange_refinement=dict(initial_priority_complete_score=initial_score,
            evaluations=evaluations,evaluation_cap=_QUERY_EXCHANGE_CAP,
            improving_single_exchanges=single_moves,improving_double_exchanges=double_moves,
            evaluation_cap_reached=evaluations==_QUERY_EXCHANGE_CAP,
            single_or_double_exchange_local_optimum_proven=local_optimum)
    complete=[tid for tid in tasks if tid in masks and (best_bits&masks[tid])==masks[tid]]
    tiers=("BLOCKING","MATERIAL","LATER")
    return {k:groups[k] for k in best},dict(mode=mode,subsets_evaluated=evaluated,subset_cap=_QUERY_SUBSET_CAP,
        exact_priority_complete_coverage=mode=="EXACT_BOUNDED",priority_complete_score=list(best_score),
        complete_tasks_covered=len(complete),complete_task_ids=complete,
        distinct_tasks_eligible_for_complete_coverage=len(bundles),
        priority_complete_tasks={t:best_score[3*i] for i,t in enumerate(tiers)},
        complete_coverage_basis="ALL_NAMED_TASK_ALTERNATIVE_TRANSPORT_ASSOCIATIONS_NOT_EVIDENCE",
        **({("initial_single_swap_refinement" if exchange else "refinement"):refinement}
           if refinement is not None else {}),
        **({"exchange_refinement":exchange_refinement} if exchange_refinement is not None else {}))


def _query_associations(work,recheck_associations=None):
    """Explicit read-only rechecks of current associations, never blocked tasks."""
    current={(t["task_id"],a):t for t in work["next_tasks"] for a in (t["alternatives"] or [None])}
    eligible={**current,**{(t["task_id"],a):t for t in work["review_queue"]
                           for a in (t["alternatives"] or [None])}}
    if recheck_associations is None:return current
    if not isinstance(recheck_associations,list) or len(recheck_associations)>36:
        raise ValueError("bounded exact query rechecks required")
    seen=set()
    for row in recheck_associations:
        _fields(row,("task_id","alternative"))
        key=(row["task_id"],row["alternative"])
        if key in seen or key not in eligible:
            raise ValueError("recheck must match unique pending or review association")
        seen.add(key);current[key]=eligible[key]
    return current


def _residual_query_context(work,validated,merged,skip_associations,excluded_associations,recheck_associations,*,body_index=None):
    """Derive scheduling credit from exact active reviewed history.

    Exclusions are conservative caller/round holds; they can only remove
    otherwise supported credit. No credit is accepted from a receipt itself.
    Previously covered associations must be skipped in this wave, pending
    without conflict, and not explicitly reopened. No zero-residual task
    counts as a newly completed comparison.
    """
    from execution_workbench_round import _covered_associations
    from execution_workbench_cache import _retained_body_index
    skipped={(a["task_id"],a["alternative"]) for a in skip_associations}
    excluded=set()
    if not isinstance(excluded_associations,list):raise ValueError("exact residual credit exclusions required")
    for row in excluded_associations:
        _fields(row,("task_id","alternative"))
        key=(row["task_id"],row["alternative"])
        if key in excluded or key not in skipped:raise ValueError("residual credit exclusion must match unique skipped association")
        excluded.add(key)
    rechecks={(a["task_id"],a["alternative"]) for a in (recheck_associations or [])}
    if merged is not None and body_index is None:body_index=_retained_body_index(validated,merged)
    covered={(a["task_id"],a["alternative"]) for a in _covered_associations(merged,work,
        changed_urls=body_index[1] if body_index is not None else ())}
    credits=[]
    for t in work["next_tasks"]:
        if t["route"]=="RESOLVE_CONFLICT":continue
        for a in t["alternatives"] or [None]:
            key=(t["task_id"],a)
            if key in covered and key in skipped and key not in excluded and key not in rechecks:
                credits.append(dict(task_id=key[0],alternative=key[1]))
    return dict(history_fingerprint=_fingerprint(validated[0]),
        excluded_associations=[dict(task_id=t,alternative=a) for t,a in sorted(excluded,key=lambda k:(k[0],str(k[1])))],
        credited_associations=credits,
        basis="EXACT_ACTIVE_SCOPED_REVIEWED_CONTEXT_FOR_TRANSPORT_ONLY")


def _rebuild_residual_query_context(request,work,skip,excluded,rechecks,prior_waves):
    """Full public receipt validation against supplied original wave history."""
    if prior_waves is None:raise ValueError("residual query plan requires exact original prior waves")
    from execution_workbench_retention import _validate_history,_project_history
    validated=_validate_history(prior_waves)
    merged=_project_history(request,validated) if validated[0] else None
    if merged is not None and (merged["next_request"]!=request or merged["workbench"]!=work):
        raise ValueError("residual query requires exact current request from original history")
    return _residual_query_context(work,validated,merged,skip,excluded,rechecks)


def plan(request, *, max_queries, anchors=None, skip_associations=None,query_policy="ORDERED",recheck_associations=None):
    if query_policy in _RESIDUAL_QUERY_POLICIES:
        raise ValueError("residual query planning requires history-bound round preview or query progress")
    return _plan_from_work(request,build(request),max_queries=max_queries,anchors=anchors,
        skip_associations=skip_associations,query_policy=query_policy,recheck_associations=recheck_associations)


def _query_phrase(scope,task,alternative,anchor):
    """The exact literal sent to the existing provider for one association."""
    scope_term=_clean(anchor["scope_anchor"] if anchor else scope["business"])
    alternative_term=_clean(anchor["alternative_anchor"] if anchor else alternative) if alternative is not None else ""
    intent=_clean(anchor["intent"] if anchor else task["question"]
                  if task.get("key","").startswith(("g5criterion_","g5gb1_")) else INTENTS[task["lever"]])
    return " ".join(x for x in (scope_term,alternative_term,intent) if x)


def _provider_phrase_key(phrase):
    # Same literal normalization as the existing Sources provider/cache key.
    return " ".join(phrase.split())[:80].lower()


def _plan_from_work(request,work,*,max_queries,anchors=None,skip_associations=None,query_policy="ORDERED",recheck_associations=None,_legacy_casefold=False,_residual_context=None):
    """Private invocation-local reuse; public plan always builds exact input."""
    if query_policy not in _QUERY_POLICIES:raise ValueError("explicit supported query allocation policy required")
    residual=query_policy in _RESIDUAL_QUERY_POLICIES
    if residual!=(_residual_context is not None) or residual and _legacy_casefold:
        raise ValueError("explicit history-bound residual query context required")
    if type(max_queries) is not int or not 1<=max_queries<=36:
        raise ValueError("bounded query budget required")
    anchors=[] if anchors is None else anchors
    current=_query_associations(work,recheck_associations)
    if not isinstance(anchors,list) or len(anchors)>len(current):
        raise ValueError("bounded current task anchors required")
    skip_associations=[] if skip_associations is None else skip_associations
    if not isinstance(skip_associations,list) or len(skip_associations)>len(current):
        raise ValueError("bounded explicit association deferral required")
    skipped=set()
    for row in skip_associations:
        _fields(row,("task_id","alternative"))
        key=(row["task_id"],row["alternative"])
        if key not in current or key in skipped:raise ValueError("unknown or duplicate deferred association")
        skipped.add(key)
    by_key={}
    scope=work["scope"]
    for row in anchors:
        _fields(row,("task_id","alternative","scope_anchor","alternative_anchor","intent"))
        key=(row["task_id"],row["alternative"])
        if key not in current or key in by_key:
            raise ValueError("unknown or duplicate task/alternative anchor")
        task=current[key]
        _anchor(row["scope_anchor"],[scope["business"],scope["offer"],scope["buyer"]])
        if key[1] is None:
            if row["alternative_anchor"] is not None:
                raise ValueError("no alternative to anchor")
        else:_anchor(row["alternative_anchor"],[key[1]])
        _anchor(row["intent"],[task["question"],task["evidence_needed"]])
        by_key[key]=row
    groups={}; deferred=[]
    for (tid,alternative),t in current.items():
        assoc={"task_id":tid,"alternative":alternative,"lever":t["lever"],"question":t["question"],
               "evidence_needed":t["evidence_needed"],"decision":t["decision"]}
        if (tid,alternative) in skipped:
            deferred.append({**assoc,"reason":"EXPLICIT_ASSOCIATION_DEFERRED"})
            continue
        a=by_key.get((tid,alternative))
        phrase=_query_phrase(scope,t,alternative,a)
        # Existing G1 search silently slices at 80 characters. Do not pass
        # overlong queries or guess a shorter identity; leave task unresolved.
        if len(phrase)>80:
            deferred.append({**assoc,"reason":"NEEDS_SHORT_SCOPE_ANCHOR","proposed_phrase":phrase})
            continue
        # casefold may merge different provider literals (e.g. ß and ss).
        # Reuse only the exact existing provider/cache normalization.
        key=phrase.casefold() if _legacy_casefold else _provider_phrase_key(phrase)
        if key not in groups:
            if query_policy=="ORDERED" and len(groups)>=max_queries:
                deferred.append({**assoc,"reason":"QUERY_BUDGET_DEFERRED","proposed_phrase":phrase})
                continue
            groups[key]={"query_id":_fingerprint({"kind":"web","phrase":key}),"kind":"web","phrase":phrase,"associations":[]}
        groups[key]["associations"].append(assoc)
    allocation=None
    if query_policy in ("PRIORITY_TASK_COVERAGE","BOUNDED_PRIORITY_TASK_COVERAGE",_COMPLETE_QUERY_POLICY,_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY,*_RESIDUAL_QUERY_POLICIES):
        # Select exact shared phrases before provider calls, prioritizing
        # distinct task coverage then alternative depth within each explicit
        # priority tier. Never collapse the underlying associations.
        tiers=("BLOCKING","MATERIAL","LATER")
        priorities={tid:tiers.index(t.get("priority","MATERIAL")) for (tid,_),t in current.items()}
        eligible_tasks={a["task_id"] for q in groups.values() for a in q["associations"]}
        selected={};covered=set()
        while len(selected)<max_queries and len(selected)<len(groups):
            best=None;best_score=None
            for k,q in groups.items():
                if k in selected:continue
                tids=[set() for _ in tiers];counts=[0,0,0]
                for a in q["associations"]:
                    tid=a["task_id"];tier=priorities[tid];counts[tier]+=1
                    if tid not in covered:tids[tier].add(tid)
                score=tuple(v for i in range(3) for v in (len(tids[i]),counts[i]))
                if best_score is None or score>best_score:best=k;best_score=score
            selected[best]=groups[best]
            covered.update(a["task_id"] for a in groups[best]["associations"])
        exact=None
        if query_policy=="BOUNDED_PRIORITY_TASK_COVERAGE":
            selected,exact=_exact_query_selection(groups,priorities,selected,max_queries)
            covered={a["task_id"] for q in selected.values() for a in q["associations"]}
        elif query_policy in (_COMPLETE_QUERY_POLICY,_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY,*_RESIDUAL_QUERY_POLICIES):
            credits=frozenset((a["task_id"],a["alternative"]) for a in _residual_context["credited_associations"]) if residual else frozenset()
            if not credits<=skipped:raise ValueError("residual credits must be exact skipped associations")
            selected,exact=_complete_query_selection(groups,current,priorities,selected,max_queries,residual_credits=credits,
                refine=query_policy in (_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY,_RESIDUAL_EXCHANGE_QUERY_POLICY),
                exchange=query_policy in (_EXCHANGE_QUERY_POLICY,_RESIDUAL_EXCHANGE_QUERY_POLICY))
            if residual:
                exact.update(complete_coverage_basis=_RESIDUAL_QUERY_BASIS,
                    retained_context_credited_association_count=len(credits),
                    retained_context_credited_associations=_residual_context["credited_associations"])
            covered={a["task_id"] for q in selected.values() for a in q["associations"]}
        for k,q in groups.items():
            if k not in selected:
                deferred.extend({**a,"reason":"QUERY_BUDGET_DEFERRED","proposed_phrase":q["phrase"]} for a in q["associations"])
        allocation=dict(distinct_tasks_covered=len(covered),distinct_tasks_with_eligible_phrases=len(eligible_tasks),
            selected_phrases=len(selected),selected_associations=sum(len(q["associations"]) for q in selected.values()),
            priority_distinct_tasks={t:sum(priorities[k]==i for k in covered) for i,t in enumerate(tiers)},
            limitation="Exact literal phrase allocation only; coverage is not evidence relevance or sufficient research.")
        if exact is not None:allocation.update(exact)
        groups=selected
    result={"protocol":"goal5_explicit_execution_query_plan_v1","request_fingerprint":_fingerprint(request),
            "scope_fingerprint":work["scope_fingerprint"],"workbench":work,"max_queries":max_queries,"anchors":anchors,
            "skip_associations":skip_associations,
            "queries":list(groups.values()),"deferred_associations":deferred,
            "source_context_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
            "limitation":"Scope-anchored search leads only; exact buyer, geography, unit, permission, freshness and outcome still require review. No search/action automatically started."}
    if allocation is not None:result.update(query_policy=query_policy,query_allocation=allocation)
    if recheck_associations:result["recheck_associations"]=recheck_associations
    if residual:result["residual_context"]=_residual_context
    return dict(result,query_plan_fingerprint=_fingerprint(result))


def _check(request, query_plan, *, allow_legacy=True,prior_waves=None):
    options=dict(max_queries=query_plan["max_queries"],anchors=query_plan["anchors"],skip_associations=query_plan["skip_associations"],
        query_policy=query_plan.get("query_policy","ORDERED"),recheck_associations=query_plan.get("recheck_associations"))
    work=build(request)
    if options["query_policy"] in _RESIDUAL_QUERY_POLICIES:
        context=query_plan.get("residual_context")
        if not isinstance(context,dict):raise ValueError("exact residual credit context required")
        rebuilt_context=_rebuild_residual_query_context(request,work,options["skip_associations"],
            context.get("excluded_associations"),options["recheck_associations"],prior_waves)
        if context!=rebuilt_context:raise ValueError("residual credit context changed or inconsistent with history")
        options["_residual_context"]=rebuilt_context
    rebuilt=_plan_from_work(request,work,**options)
    if query_plan==rebuilt:return rebuilt
    if allow_legacy and options["query_policy"] not in (_COMPLETE_QUERY_POLICY,_REFINED_QUERY_POLICY,_EXCHANGE_QUERY_POLICY,*_RESIDUAL_QUERY_POLICIES):
        # Preserve old exact immutable receipts. A legacy plan can be
        # validated/routed, but must not initiate transport with a different
        # normalization or merge provider-distinct queries again.
        historical=_plan_from_work(request,work,**options,_legacy_casefold=True)
        if query_plan==historical:return historical
    raise ValueError("changed or inconsistent scoped query plan; rebuild before new search")


def _acquisition_metadata(meta,item,*,bound=False):
    fields=("id","mode","provider_key")+(("result_fingerprint",) if bound else ())
    _fields(meta,fields)
    _fields(meta["provider_key"],("kind","phrase"))
    expected={"kind":item["kind"],"phrase":_provider_phrase_key(item["phrase"])}
    mode=meta["mode"];identity=meta["id"]
    if (meta["provider_key"]!=expected or mode not in ("ACQUIRED","CACHE_REPLAY","CACHE_UNOBSERVED","NO_ROUTE")
            or (mode in ("ACQUIRED","CACHE_REPLAY") and
                (not isinstance(identity,str) or len(identity)!=32 or any(c not in "0123456789abcdef" for c in identity)))
            or (mode in ("CACHE_UNOBSERVED","NO_ROUTE") and identity is not None)):
        raise ValueError("invalid untrusted search acquisition lineage")
    # The adapter may reuse a mutable provider-key dict across calls.
    # Keep only the exact validated scalar fields and our own provider key,
    # so later callbacks cannot retroactively change captured acquisition.
    result=dict(id=identity,mode=mode,provider_key=expected)
    if bound:result["result_fingerprint"]=meta["result_fingerprint"]
    return result


def _search_body_fingerprint(row):
    return _fingerprint({k:row[k] for k in ("hits","invalid_row_count","overflow_count","error")})


def _reader_refresh(reader):
    refresh=getattr(reader,"refresh_search_with_acquisition",None)
    # Do not bypass a caller's custom transport with an inherited live one.
    if isinstance(reader,Sources) and getattr(refresh,"__func__",None) is Sources.refresh_search_with_acquisition:
        for name in ("search","search_with_diagnostics","search_with_acquisition"):
            if getattr(getattr(reader,name,None),"__func__",None) is not getattr(Sources,name):
                return None
    return refresh if callable(refresh) else None


def _read_search_capture(reader,item,*,refresh=False):
    # Preserve the exact invocation before handing its mutable mapping to
    # caller-supplied transport. A rewritten request cannot be attributed
    # to the original query, even if its returned metadata agrees with it.
    declared=dict(item)
    def require_exact_request():
        if item!=declared:raise ValueError("search adapter changed exact search request")
    legacy=reader.search
    diagnostic=getattr(reader,"search_with_diagnostics",None)
    acquisition=getattr(reader,"search_with_acquisition",None)
    # Respect custom class AND instance transports. Only use an inherited
    # Sources diagnostic when its matching base search was not overridden,
    # or when the reader explicitly provides its own diagnostic method.
    if isinstance(reader,Sources):
        custom_legacy=getattr(legacy,"__func__",None) is not Sources.search
        custom_diagnostic=getattr(diagnostic,"__func__",None) is not Sources.search_with_diagnostics
        if custom_legacy and not custom_diagnostic:
            diagnostic=None
        if (custom_legacy or custom_diagnostic) and getattr(acquisition,"__func__",None) is Sources.search_with_acquisition:
            acquisition=None
    lineage=None
    if refresh:
        method=_reader_refresh(reader)
        if method is None:raise ValueError("explicit search refresh transport required")
        raw,error,lineage=method(item)
        require_exact_request()
        lineage=_acquisition_metadata(lineage,declared)
        if lineage["mode"]!="ACQUIRED":raise ValueError("refresh did not report a route invocation")
    elif callable(acquisition):
        raw,error,lineage=acquisition(item)
        require_exact_request()
        lineage=_acquisition_metadata(lineage,declared)
    elif callable(diagnostic):
        raw,error=diagnostic(item)
        require_exact_request()
    else:
        raw=legacy(item)
        require_exact_request()
        return raw,None,None
    if error is not None and (not isinstance(error,str) or not error.strip() or len(error)>180):
        raise ValueError("unusable search failure diagnostic")
    return raw,error,lineage


def _read_search_leads(reader,item):
    return _read_search_capture(reader,item)[:2]


class ExactRoundSearchSnapshotReader:
    """Known offline CLI adapter; missing keys are invalid input, not failures."""
    def __init__(self,snapshots,used_search):
        self.snapshots=dict(snapshots)
        self.used_search=used_search

    def search(self,item):
        self.used_search.add(item["phrase"])
        return self.snapshots[item["phrase"]]


def search(request, query_plan, *, reader, capture_origin="CALLER_SUPPLIED_SEARCH_READER",
           refresh_query_ids=(),prior_waves=None):
    _check(request,query_plan,allow_legacy=False,prior_waves=prior_waves)
    return _search_checked_plan(request,query_plan,reader=reader,capture_origin=capture_origin,refresh_query_ids=refresh_query_ids)


def _normalized_search_row(q,raw,error=None):
    """Deterministic bounded receipt row from the exact raw search response."""
    if not isinstance(raw,list):raise ValueError("unusable search response")
    hits=[];invalid=0
    for item in raw[:64]:
        if (not isinstance(item,dict) or not all(isinstance(item.get(k,""),str) for k in ("url","kind","title","snippet"))
                or any(len(item.get(k,""))>4000 for k in ("url","kind","title","snippet"))):
            invalid+=1;continue
        hits.append({k:item.get(k,"") for k in ("url","kind","title","snippet")})
    return {"query_id":q["query_id"],"phrase":q["phrase"],"hits":hits,"invalid_row_count":invalid,
            "overflow_count":max(0,len(raw)-64),"error":error}


def _search_checked_plan(request,query_plan,*,reader,capture_origin,refresh_query_ids=()):
    """Private transport after full external check or exact internal preparation."""
    if capture_origin not in ("CALLER_SUPPLIED_SEARCH_READER", "IMPORTED_EXPLICIT_SEARCH_SNAPSHOT"):
        raise ValueError("unknown search capture origin")
    if request["origin"]=="FIXTURE" and isinstance(reader,Sources):
        raise ValueError("fixtures require controlled search transport")
    if (not isinstance(refresh_query_ids,(tuple,list)) or
            any(not isinstance(q,str) for q in refresh_query_ids) or
            len(set(refresh_query_ids))!=len(refresh_query_ids) or
            not set(refresh_query_ids)<={q["query_id"] for q in query_plan["queries"]}):
        raise ValueError("exact selected refresh query IDs required")
    if refresh_query_ids and _reader_refresh(reader) is None:
        raise ValueError("explicit search refresh transport required")
    # The caller can mutate the original plan in a reader callback. Freeze
    # only the already validated transport keys and refresh set, so neither
    # later provider calls nor the returned receipt can drift from the plan.
    planned=tuple({k:q[k] for k in ("query_id","kind","phrase")} for q in query_plan["queries"])
    if type(reader) is ExactRoundSearchSnapshotReader and set(reader.snapshots)!={q["phrase"] for q in planned}:
        raise ValueError("provide exact fresh search snapshots for current checked plan")
    plan_fingerprint=query_plan["query_plan_fingerprint"]
    refresh_query_ids=frozenset(refresh_query_ids)
    results=[]
    for q in planned:
        try:
            item={"kind":q["kind"],"phrase":q["phrase"]}
            raw,error,lineage=_read_search_capture(reader,item,refresh=q["query_id"] in refresh_query_ids)
            # Existing G1 web search/index are bounded; normalize at most 64
            # leads, preserving malformed and overflow counts.
            row=_normalized_search_row(q,raw,error)
            if lineage is not None:
                row["acquisition"]={**lineage,"result_fingerprint":_search_body_fingerprint(row)}
            results.append(row)
        except (ValueError,OSError,TypeError,KeyError,HTTPException) as exc:
            diagnostic=transport_error_text(exc,180)
            results.append({"query_id":q["query_id"],"phrase":q["phrase"],"hits":[],"invalid_row_count":0,
                            "overflow_count":0,"error":diagnostic if diagnostic.strip() else type(exc).__name__})
    return _search_result_from_rows(plan_fingerprint,results,datetime.now(timezone.utc).isoformat().replace("+00:00","Z"),capture_origin)


def _search_result_from_rows(plan_fingerprint,results,captured_at,capture_origin):
    """Native untrusted snapshot receipt shape for internally exact checked plans."""
    result={"protocol":"goal5_untrusted_search_leads_v1","query_plan_fingerprint":plan_fingerprint,
            "queries":results,"captured_at":captured_at,
            "capture_origin":capture_origin,"search_freshness_authenticated":False,"source_context_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED}
    return dict(result,search_fingerprint=_fingerprint(result))


def _validated_route_candidates(request, query_plan, search_result, *, max_urls_per_association, max_unique_urls,prior_waves=None):
    candidates,rejected,_=_validated_route_candidates_with_work(request,query_plan,search_result,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,prior_waves=prior_waves)
    return candidates,rejected


def _validated_route_candidates_with_work(request, query_plan, search_result, *, max_urls_per_association, max_unique_urls,prior_waves=None):
    rebuilt=_check(request,query_plan,prior_waves=prior_waves)
    return _route_candidates_checked_plan(query_plan,search_result,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,workbench=rebuilt["workbench"])


def _route_candidates_checked_plan(query_plan,search_result,*,max_urls_per_association,max_unique_urls,workbench):
    """Validate every untrusted search field against an already checked plan."""
    if (not isinstance(search_result,dict) or
            search_result.get("search_fingerprint")!=_fingerprint({k:v for k,v in search_result.items() if k!="search_fingerprint"})
            or search_result.get("protocol")!="goal5_untrusted_search_leads_v1"
            or search_result.get("query_plan_fingerprint")!=query_plan["query_plan_fingerprint"]
            or any(search_result.get(k) is not False for k in
                   ("execution_authorized","search_freshness_authenticated","source_context_authenticated"))
            or search_result.get("authority") != NOT_AUTHORIZED):
        raise ValueError("exact untrusted search receipt required")
    _time(search_result["captured_at"])
    if search_result.get("capture_origin") not in ("CALLER_SUPPLIED_SEARCH_READER","IMPORTED_EXPLICIT_SEARCH_SNAPSHOT"):
        raise ValueError("unknown search capture origin")
    if (type(max_urls_per_association) is not int or not 1<=max_urls_per_association<=4
            or type(max_unique_urls) is not int or not 1<=max_unique_urls<=36):
        raise ValueError("bounded lead retrieval budget required")
    if not isinstance(search_result.get("queries"),list) or len(search_result["queries"])!=len(query_plan["queries"]):
        raise ValueError("incomplete query receipts")
    candidates=[];rejected=[]
    for q,row in zip(query_plan["queries"],search_result["queries"]):
        _fields(row,("query_id","phrase","hits","invalid_row_count","overflow_count","error")+
                (("acquisition",) if isinstance(row,dict) and "acquisition" in row else ()))
        if row["query_id"]!=q["query_id"] or row["phrase"]!=q["phrase"] or not isinstance(row["hits"],list):
            raise ValueError("search receipt query mismatch")
        invalid,overflow,error=row["invalid_row_count"],row["overflow_count"],row["error"]
        # The producer accounts for every one of the first 64 returned rows.
        # An overflow is possible only after the bounded prefix is full.
        if (type(invalid) is not int or type(overflow) is not int or invalid<0 or overflow<0
                or len(row["hits"])+invalid>64 or overflow and len(row["hits"])+invalid!=64
                or error is not None and (not isinstance(error,str) or len(error)>180)):
            raise ValueError("inconsistent bounded search receipt accounting")
        if "acquisition" in row:
            meta=_acquisition_metadata(row["acquisition"],q,bound=True)
            if meta["result_fingerprint"]!=_search_body_fingerprint(row):
                raise ValueError("search acquisition/result mismatch")
        safe=[]
        for hit in row["hits"]:
            _fields(hit,("url","kind","title","snippet"))
            if any(not isinstance(hit[k],str) or len(hit[k])>4000 for k in ("url","kind","title","snippet")):
                raise ValueError("invalid bounded search lead fields")
            try:
                if hit["kind"] not in ("web","guide"):raise ValueError("not public page lead")
                url=_public_urls([hit["url"]])[0]
            except (ValueError,TypeError,AttributeError):
                rejected.append({"query_id":q["query_id"],"lead":hit,"reason":"UNSUPPORTED_OR_UNSAFE_URL"})
                continue
            if url not in safe:safe.append(url)
        for assoc in q["associations"]:
            candidates.append(dict(query=q,association=assoc,row=row,safe=safe))
    return candidates,rejected,workbench


def _exclude_reviewed_recheck_links(candidates,excluded_links):
    # Keep provider receipts intact. Only a currently active, already reviewed
    # exact association/body link is omitted from replacement-lead allocation.
    for c in candidates:
        a=c["association"];key=(a["task_id"],a["alternative"])
        removed=[u for u in c["safe"] if (*key,u) in excluded_links]
        if removed:
            c["already_reviewed_urls"]=removed
            c["safe"]=[u for u in c["safe"] if u not in removed]


def _render_routing(request,query_plan,search_result,candidates,rejected,assigned,workbench):
    directives=[];ledgers=[];selected=set();unresolved=list(query_plan["deferred_associations"])
    for candidate,urls in zip(candidates,assigned):
        q=candidate["query"];assoc=candidate["association"];row=candidate["row"];safe=candidate["safe"]
        selected.update(urls);retained=[url for url in safe if url not in urls]
        ledgers.append({"query_id":q["query_id"],"task_id":assoc["task_id"],"alternative":assoc["alternative"],
                        "selected_urls":urls,"remaining_urls":retained})
        if candidate.get("already_reviewed_urls"):ledgers[-1]["already_reviewed_urls"]=candidate["already_reviewed_urls"]
        if urls:directives.append({"task_id":assoc["task_id"],"alternative":assoc["alternative"],"urls":urls})
        else:
            reason=("SEARCH_ERROR" if row["error"] else "NO_RETURNED_LEADS" if not row["hits"] else
                    "EXACT_RECHECK_ONLY_PREVIOUSLY_REVIEWED_LEADS" if not safe and candidate.get("already_reviewed_urls") else
                    "NO_SAFE_LEADS" if not safe else "READ_BUDGET_DEFERRED")
            unresolved.append({**assoc,"reason":reason})
    work=_prepare_from_work(request,directives,workbench) if directives else None
    return {"protocol":"goal5_untrusted_lead_routing_v1","query_plan":query_plan,"search_result":search_result,
            "directives":directives,"prepared_source_work":work,"unique_urls":len(selected),
            "rejected_leads":rejected,"lead_routing":ledgers,"unresolved_associations":unresolved,
            "source_context_authenticated":False,"execution_authorized":False,"authority":NOT_AUTHORIZED,
            "limitation":"Retrieval order only; no relevance or semantic approval. Unread, unsafe, deferred and empty leads remain visible, no opportunity rejection."}


def route(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls):
    return _ordered_route(request,query_plan,search_result,max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls)


def _ordered_route(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls,excluded_links=frozenset()):
    """Legacy ordered routing, preserving original exact output protocol."""
    candidates,rejected,workbench=_validated_route_candidates_with_work(request,query_plan,search_result,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls)
    _exclude_reviewed_recheck_links(candidates,excluded_links)
    assigned=[];selected=set();count=0
    for candidate in candidates:
        urls=[]
        for url in candidate["safe"]:
            if len(urls)<max_urls_per_association and count<36 and (url in selected or len(selected)<max_unique_urls):
                urls.append(url);selected.add(url)
        if urls:count+=1
        assigned.append(urls)
    return _render_routing(request,query_plan,search_result,candidates,rejected,assigned,workbench)


_FIRST_COVER_SUBSET_CAP=4096
_LEAD_REFINEMENT_CAP=4096
_LEAD_EXCHANGE_CAP=4096


def _bounded_first_cover(by_url,tier,max_unique_urls,*,cached_urls=frozenset(),max_fresh_reads=None):
    """Exact small subset on incidence bits, not semantic similarity.

    Equivalent first-cover masks need only one representative during the
    first-cover optimization; all original leads remain available for depth.
    """
    masks=[0,0,0]
    for i,t in enumerate(tier):masks[t]|=1<<i
    representatives={}
    for url,rows in by_url.items():
        if max_fresh_reads==0 and url not in cached_urls:continue
        mask=0
        for i,_ in rows:mask|=1<<i
        rank=(sum(r for _,r in rows),min(r for _,r in rows))
        if max_fresh_reads is not None:rank=(url not in cached_urls,*rank)
        if mask not in representatives or rank<representatives[mask][1]:representatives[mask]=(url,rank)
    items=[(url,mask) for mask,(url,_) in representatives.items()]
    n=len(items);maximum=min(n,max_unique_urls)
    count=0
    for size in range(maximum+1):
        count+=comb(n,size)
        if count>_FIRST_COVER_SUBSET_CAP:
            return None,None,dict(mode="GREEDY_FALLBACK",distinct_incidence_masks=n,subsets_evaluated=0,subset_cap=_FIRST_COVER_SUBSET_CAP,
                exact_first_cover_for_supplied_priority=False)
    best_score=(-1,-1,-1);best_group=();best_union=0;best_fresh=0;evaluated=0
    for size in range(maximum+1):
        for group in combinations(items,size):
            fresh=sum(url not in cached_urls for url,_ in group) if max_fresh_reads is not None else 0
            if max_fresh_reads is not None and fresh>max_fresh_reads:continue
            evaluated+=1;union=0
            for _,mask in group:union|=mask
            left=36;score=[]
            for mask in masks:
                v=min(left,(union&mask).bit_count());score.append(v);left-=v
            score=tuple(score)
            # Enumeration by size picks fewer reads on an equal exact score;
            # stable representative order is a deterministic transport tie.
            if score>best_score or (score==best_score and fresh<best_fresh):
                best_score=score;best_group=group;best_union=union;best_fresh=fresh
    target=[i for i in sorted(range(len(tier)),key=lambda i:(tier[i],i)) if best_union&(1<<i)][:36]
    return [url for url,_ in best_group],set(target),dict(mode="EXACT_BOUNDED",distinct_incidence_masks=n,subsets_evaluated=evaluated,
        subset_cap=_FIRST_COVER_SUBSET_CAP,exact_first_cover_for_supplied_priority=True,first_cover_priority_counts=list(best_score))


def _complete_lead_groups(pairs,tasks):
    """All named alternative scopes, including unavailable/deferred pairs."""
    indices={pair:i for i,pair in enumerate(pairs)}
    if len(indices)!=len(pairs):raise ValueError("unique exact lead associations required")
    tiers=("BLOCKING","MATERIAL","LATER")
    groups=[]
    for tid,t in tasks.items():
        named=[(tid,a) for a in t["alternatives"] or [None]]
        mask=sum(1<<indices[p] for p in named if p in indices)
        groups.append((tid,tiers.index(t.get("priority","MATERIAL")),mask,len(named)))
    return groups


def _complete_lead_target(union,groups):
    """Maximize complete groups, then touched groups, then depth per tier.

    Named groups are disjoint. At a fixed incidence union and 36 first-cover
    slots the smallest fully available groups maximize complete count and
    leave most slots for touching additional groups. Scope cannot be completed
    by an unavailable row, even if the represented rows all have leads.
    """
    left=36;target=0
    for tier in range(3):
        available=[(mask&union,required) for _,t,mask,required in groups if t==tier and mask&union]
        full=sorted((mask for mask,required in available if mask.bit_count()==required),key=int.bit_count)
        for mask in full:
            n=mask.bit_count()
            if n>left:break
            target|=mask;left-=n
        for mask,_ in available:
            if not left:break
            if not mask&target:
                target|=mask&-mask;left-=1
        for mask,_ in available:
            remaining=mask&~target
            while left and remaining:
                bit=remaining&-remaining;target|=bit;remaining^=bit;left-=1
    return target


def _complete_lead_score(bits,groups):
    score=[];complete=[]
    for tier in range(3):
        n=touched=depth=0
        for tid,t,mask,required in groups:
            if t!=tier:continue
            count=(bits&mask).bit_count()
            if count==required:n+=1;complete.append(tid)
            touched+=bool(count);depth+=count
        score.extend((n,touched,depth))
    return tuple(score),complete


def _bounded_complete_first_cover(by_url,tier,groups,max_unique_urls,*,cached_urls,max_fresh_reads,baseline,refine=False,exchange=False):
    """Exact incidence subset under both budgets, capped with honest fallback."""
    representatives={}
    source_masks={}
    for url,rows in by_url.items():
        if max_fresh_reads==0 and url not in cached_urls:continue
        mask=sum(1<<i for i,_ in rows)
        source_masks[url]=mask
        rank=(sum(r for _,r in rows),min(r for _,r in rows))
        if max_fresh_reads is not None:rank=(url not in cached_urls,*rank)
        if mask not in representatives or rank<representatives[mask][1]:representatives[mask]=(url,rank)
    items=[(url,mask) for mask,(url,_) in representatives.items()]
    n=len(items);maximum=min(n,max_unique_urls)
    def fresh(group):
        return sum(u not in cached_urls for u,_ in group) if max_fresh_reads is not None else 0
    def feasible(group):
        return len(group)<=max_unique_urls and (max_fresh_reads is None or fresh(group)<=max_fresh_reads)
    def union(group):
        bits=0
        for _,mask in group:bits|=mask
        return bits
    def evaluate(group):
        target=_complete_lead_target(union(group),groups)
        value,_=_complete_lead_score(target,groups)
        return (value,-fresh(group),-len(group)),target
    count=0
    for size in range(maximum+1):
        count+=comb(n,size)
        if count>_FIRST_COVER_SUBSET_CAP:break
    best=();best_rank,best_target=evaluate(best);evaluated=0
    exact=count<=_FIRST_COVER_SUBSET_CAP
    if exact:
        for size in range(1,maximum+1):
            for group in combinations(items,size):
                if not feasible(group):continue
                evaluated+=1;rank,target=evaluate(group)
                if rank>best_rank:best,best_rank,best_target=group,rank,target
        evaluated+=1 # feasible empty subset
    else:
        # Compare to the competent existing policy, then greedily attempt
        # bounded complete-group closure bundles instead of only one URL.
        old_urls=baseline()
        old=tuple((u,source_masks[u]) for u in old_urls if u in source_masks)
        if feasible(old):
            best=old;best_rank,best_target=evaluate(best)
        selected=();selected_set=set();bits=0
        by_index=defaultdict(list)
        for url,mask in items:
            todo=mask
            while todo:
                bit=todo&-todo;by_index[bit].append((url,mask));todo^=bit
        viable=[m for _,_,m,r in groups if m.bit_count()==r]
        while len(selected)<maximum:
            remaining=max_unique_urls-len(selected)
            budget=None if max_fresh_reads is None else max_fresh_reads-fresh(selected)
            options=[(item,) for item in items if item[0] not in selected_set and
                     (budget is None or budget>0 or item[0] in cached_urls)]
            # Only the actual missing associations for each named task are
            # considered. A greedy closure is not an exact set-cover proof.
            for mask in viable:
                missing=mask&~bits
                if not missing:continue
                bundle=[];picked=set(selected_set);available=budget
                while missing and len(bundle)<remaining:
                    candidates={item for bit in by_index if bit&missing for item in by_index[bit] if item[0] not in picked and
                                (available is None or available>0 or item[0] in cached_urls)}
                    if not candidates:break
                    # Stable tie independent of Python hash order.
                    item=min(candidates,key=lambda x:(-(x[1]&missing).bit_count(),x[0] not in cached_urls,x[0]))
                    bundle.append(item);picked.add(item[0]);missing&=~item[1]
                    if available is not None:available-=item[0] not in cached_urls
                if not missing and bundle:options.append(tuple(bundle))
            winner=None;winner_rank=None
            for option in options:
                trial=selected+option
                if not feasible(trial):continue
                rank,target=evaluate(trial)
                if winner_rank is None or rank>winner_rank:
                    winner,winner_rank=option,rank
                if rank>best_rank:best,best_rank,best_target=trial,rank,target
            if winner is None:break
            selected+=winner;selected_set.update(u for u,_ in winner);bits|=union(winner)
    refinement=None
    if refine and not exact:
        baseline_rank=best_rank
        considered=0;evaluations=0;improvements=0;local_optimum=False
        while considered<_LEAD_REFINEMENT_CAP:
            present={u for u,_ in best}
            outside=tuple(item for item in items if item[0] not in present)
            winner=None;winner_rank=best_rank;winner_target=best_target
            # URL incidence overlaps: always recompute the union. In
            # addition to swaps, allow a strict add or drop within both
            # budgets to recover unused capacity or eliminate needless reads.
            def neighbors():
                for i in range(len(best)):
                    rest=best[:i]+best[i+1:]
                    yield rest
                    for item in outside:
                        yield best[:i]+(item,)+best[i+1:]
                if len(best)<max_unique_urls:
                    for item in outside:yield best+(item,)
            exhausted=False
            for trial in neighbors():
                if considered==_LEAD_REFINEMENT_CAP:
                    exhausted=True;break
                considered+=1
                if not feasible(trial):continue
                evaluations+=1;rank,target=evaluate(trial)
                if rank>winner_rank:
                    winner,winner_rank,winner_target=trial,rank,target
            if winner is None:
                local_optimum=not exhausted;break
            best,best_rank,best_target=winner,winner_rank,winner_target
            improvements+=1
        refinement=dict(candidates_considered=considered,candidate_cap=_LEAD_REFINEMENT_CAP,
            feasible_evaluations=evaluations,improving_moves=improvements,
            baseline_priority_complete_score=list(baseline_rank[0]),
            baseline_first_cover_fresh_cost=-baseline_rank[1],
            baseline_first_cover_unique_cost=-baseline_rank[2],
            refined_first_cover_fresh_cost=-best_rank[1],
            refined_first_cover_unique_cost=-best_rank[2],
            candidate_cap_reached=considered==_LEAD_REFINEMENT_CAP,
            representative_add_drop_swap_local_optimum_proven=local_optimum)
    exchange_refinement=None
    if exchange and not exact:
        initial_rank=best_rank;considered=0;evaluations=0;improvements=0;local_optimum=False
        moves=((1,0),(1,1),(0,1),(2,2),(2,1),(1,2))
        while considered<_LEAD_EXCHANGE_CAP:
            present={u for u,_ in best}
            outside=tuple(item for item in items if item[0] not in present)
            winner=None;winner_rank=best_rank;winner_target=best_target;exhausted=False
            # Unlike literal query groups, URL masks overlap. Re-evaluate the
            # entire feasible union after each coordinated move; no subtraction
            # of shared associations or change to either read budget.
            for remove,insert in moves:
                for outgoing in combinations(range(len(best)),remove):
                    retained=tuple(item for j,item in enumerate(best) if j not in outgoing)
                    for incoming in combinations(outside,insert):
                        if considered==_LEAD_EXCHANGE_CAP:
                            exhausted=True;break
                        considered+=1;trial=retained+incoming
                        if not feasible(trial):continue
                        evaluations+=1;rank,target=evaluate(trial)
                        if rank>winner_rank:
                            winner,winner_rank,winner_target=trial,rank,target
                    if exhausted:break
                if exhausted:break
            if winner is None:
                local_optimum=not exhausted;break
            best,best_rank,best_target=winner,winner_rank,winner_target;improvements+=1
        exchange_refinement=dict(candidates_considered=considered,candidate_cap=_LEAD_EXCHANGE_CAP,
            feasible_evaluations=evaluations,improving_moves=improvements,
            initial_priority_complete_score=list(initial_rank[0]),
            initial_first_cover_fresh_cost=-initial_rank[1],initial_first_cover_unique_cost=-initial_rank[2],
            final_first_cover_fresh_cost=-best_rank[1],final_first_cover_unique_cost=-best_rank[2],
            candidate_cap_reached=considered==_LEAD_EXCHANGE_CAP,
            representative_coordinated_exchange_local_optimum_proven=local_optimum,
            neighborhood="REPRESENTATIVE_ADD_DROP_ONE_FOR_ONE_TWO_FOR_TWO_TWO_FOR_ONE_ONE_FOR_TWO")
    return [u for u,_ in best],{i for i in range(len(tier)) if best_target&(1<<i)},dict(
        mode="EXACT_BOUNDED" if exact else "GREEDY_FALLBACK",distinct_incidence_masks=n,
        subsets_evaluated=evaluated,subset_cap=_FIRST_COVER_SUBSET_CAP,
        exact_first_cover_for_supplied_priority=exact,priority_complete_score=list(best_rank[0]),
        complete_coverage_basis="ALL_NAMED_TASK_ALTERNATIVE_SELECTED_LEAD_ASSOCIATIONS_NOT_EVIDENCE",
        **({("initial_add_drop_swap_refinement" if exchange else "refinement"):refinement}
           if refinement is not None else {}),
        **({"exchange_refinement":exchange_refinement} if exchange_refinement is not None else {}))


def route_bounded_complete_coverage(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls):
    """Opt-in complete named-alternative transport scope under read budget."""
    return _priority_route(request,query_plan,search_result,max_urls_per_association=max_urls_per_association,
                           max_unique_urls=max_unique_urls,bounded=True,complete_tasks=True)


def route_refined_complete_coverage(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls):
    """Opt-in bounded refinement of complete named-alternative lead transport."""
    return _priority_route(request,query_plan,search_result,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,bounded=True,complete_tasks=True,refine_complete=True)


def route_exchange_complete_coverage(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls):
    """Opt-in coordinated source-page exchange under exact declared read budgets."""
    return _priority_route(request,query_plan,search_result,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,bounded=True,complete_tasks=True,refine_complete=True,exchange_complete=True)


def route_coverage(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls):
    """Legacy greedy priority coverage, preserving its existing receipt."""
    return _priority_route(request,query_plan,search_result,max_urls_per_association=max_urls_per_association,
                           max_unique_urls=max_unique_urls,bounded=False)


def route_bounded_coverage(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls):
    """Exact small first-cover allocation; explicit bounded greedy fallback."""
    return _priority_route(request,query_plan,search_result,max_urls_per_association=max_urls_per_association,
                           max_unique_urls=max_unique_urls,bounded=True)


def route_residual_coverage(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls,prior_waves):
    """History-bound returned-lead scheduling; new associations need review.

    Caller-declared exclusions are conservative; use a bound round/progress
    manifest to bind and verify recorded hold provenance.
    """
    excluded=set()
    rechecked={(x["task_id"],x["alternative"]) for x in query_plan.get("recheck_associations",[])}
    if rechecked:
        from execution_workbench_retention import _validate_history,_project_history
        from execution_workbench_cache import _retained_body_index
        from execution_workbench_round import _active_reviewed_links
        _check(request,query_plan,prior_waves=prior_waves)
        validated=_validate_history(prior_waves)
        if validated[0]:
            merged=_project_history(request,validated)
            changed=_retained_body_index(validated,merged)[1]
            excluded={x for x in _active_reviewed_links(merged,validated,changed_urls=changed) if x[:2] in rechecked}
    return _priority_route(request,query_plan,search_result,max_urls_per_association=max_urls_per_association,
        max_unique_urls=max_unique_urls,bounded=True,complete_tasks=True,residual=True,prior_waves=prior_waves,
        excluded_links=excluded)


def _priority_route(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls,bounded,
                    cached_urls=frozenset(),max_fresh_reads=None,excluded_links=frozenset(),complete_tasks=False,residual=False,prior_waves=None,refine_complete=False,exchange_complete=False):
    """Coverage of returned safe leads only; no evidence relevance claim."""
    if residual!=(query_plan.get("query_policy") in _RESIDUAL_QUERY_POLICIES):
        raise ValueError("residual query and lead allocation must use the same exact policy")
    candidates,rejected,workbench=_validated_route_candidates_with_work(request,query_plan,search_result,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,prior_waves=prior_waves)
    return _priority_route_candidates(request,query_plan,search_result,candidates,rejected,workbench,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,bounded=bounded,
        cached_urls=cached_urls,max_fresh_reads=max_fresh_reads,excluded_links=excluded_links,complete_tasks=complete_tasks,residual=residual,refine_complete=refine_complete,exchange_complete=exchange_complete)


def _priority_route_checked_residual(request,query_plan,search_result,*,max_urls_per_association,max_unique_urls,
                                     cached_urls,max_fresh_reads,excluded_links):
    """Private only: exact plan just constructed and pinned by the owning round."""
    if query_plan.get("query_policy") not in _RESIDUAL_QUERY_POLICIES:
        raise ValueError("exact prepared residual query plan required")
    candidates,rejected,workbench=_route_candidates_checked_plan(query_plan,search_result,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,workbench=query_plan["workbench"])
    return _priority_route_candidates(request,query_plan,search_result,candidates,rejected,workbench,
        max_urls_per_association=max_urls_per_association,max_unique_urls=max_unique_urls,bounded=True,
        cached_urls=cached_urls,max_fresh_reads=max_fresh_reads,excluded_links=excluded_links,complete_tasks=True,residual=True)


def _priority_route_candidates(request,query_plan,search_result,candidates,rejected,workbench,*,
        max_urls_per_association,max_unique_urls,bounded,cached_urls,max_fresh_reads,excluded_links,complete_tasks,residual,refine_complete=False,exchange_complete=False):
    if residual and query_plan.get("query_policy")==_RESIDUAL_EXCHANGE_QUERY_POLICY:
        # Preserve the same exact history-bound residual context; the only
        # different decision is bounded transport allocation over remaining
        # named associations, never the underlying credit admission.
        refine_complete=True;exchange_complete=True
    _exclude_reviewed_recheck_links(candidates,excluded_links)
    by_id={t["task_id"]:t for t in _query_associations(query_plan["workbench"],query_plan.get("recheck_associations")).values()}
    tiers=("BLOCKING","MATERIAL","LATER")
    tier=[tiers.index(by_id[c["association"]["task_id"]].get("priority","MATERIAL")) for c in candidates]
    if residual:
        credits=query_plan["residual_context"]["credited_associations"]
        credited={(a["task_id"],a["alternative"]) for a in credits}
        scopes={}
        for tid,t in by_id.items():
            remaining=[a for a in (t["alternatives"] or [None]) if (tid,a) not in credited]
            if remaining:scopes[tid]={**t,"alternatives":remaining}
    else:scopes=by_id
    groups=_complete_lead_groups([(c["association"]["task_id"],c["association"]["alternative"]) for c in candidates],scopes) if complete_tasks else None
    ordered,metrics,optimization=_allocate_priority_coverage([c["safe"] for c in candidates],tier,
        max_urls_per_association,max_unique_urls,bounded=bounded,cached_urls=cached_urls,max_fresh_reads=max_fresh_reads,
        complete_groups=groups,refine_complete=refine_complete,exchange_complete=exchange_complete)
    result=_render_routing(request,query_plan,search_result,candidates,rejected,ordered,workbench)
    result["protocol"]="goal5_priority_coverage_lead_routing_v1"
    result["allocation_policy"]="PRIORITY_FIRST_COVER_SHARED_THEN_DEPTH"
    result["allocation_metrics"]=metrics
    result["limitation"]="Coverage of unverified returned leads only; priority and shared retrieval do not establish relevance, equivalent decisions, evidence independence, feasibility or execution authority. All unselected/unsafe/empty leads remain visible."
    if bounded:
        result["protocol"]="goal5_bounded_priority_coverage_routing_v1"
        result["allocation_policy"]="BOUNDED_EXACT_FIRST_COVER_SHARED_THEN_DEPTH"
        result["first_cover_optimization"]=optimization
    if complete_tasks:
        result["protocol"]="goal5_bounded_complete_task_coverage_routing_v1"
        result["allocation_policy"]="BOUNDED_COMPLETE_NAMED_TASK_FIRST_COVER_THEN_DEPTH"
    if refine_complete:
        result["protocol"]="goal5_bounded_refined_complete_task_coverage_routing_v1"
        result["allocation_policy"]=_REFINED_QUERY_POLICY
    if exchange_complete:
        result["protocol"]="goal5_bounded_exchange_complete_task_coverage_routing_v1"
        result["allocation_policy"]=_EXCHANGE_QUERY_POLICY
    if residual:
        result["protocol"]=("goal5_bounded_residual_exchange_task_coverage_routing_v1" if exchange_complete
                            else "goal5_bounded_residual_task_coverage_routing_v1")
        result["allocation_policy"]=query_plan["query_policy"]
        basis="EXACT_ACTIVE_CONTEXT_PLUS_ALL_REMAINING_NAMED_ALTERNATIVE_SELECTED_LEADS_NOT_EVIDENCE"
        metrics.update(complete_coverage_basis=basis,retained_context_credited_association_count=len(credits),
            retained_context_credited_associations=credits)
        optimization["complete_coverage_basis"]=basis
    return result



def _allocate_priority_coverage(url_lists,tier,max_urls_per_association,max_unique_urls,*,bounded,
                                cached_urls=frozenset(),max_fresh_reads=None,complete_groups=None,refine_complete=False,exchange_complete=False):
    """Shared allocation over validated public-lead lists and explicit tiers."""
    tiers=("BLOCKING","MATERIAL","LATER")
    by_url=defaultdict(list)
    for i,urls in enumerate(url_lists):
        for rank,url in enumerate(urls):by_url[url].append((i,rank))
    assigned=[set() for _ in url_lists];selected=[];selected_set=set();active_count=0;fresh_count=0
    def eligible(url,first):
        rows=[(i,rank) for i,rank in by_url[url] if url not in assigned[i] and
              ((not assigned[i]) if first else (0<len(assigned[i])<max_urls_per_association))]
        rows.sort(key=lambda r:(tier[r[0]],r[0],r[1]))
        return rows[:max(0,36-active_count)] if first else rows
    def add(url,rows):
        nonlocal active_count,fresh_count
        for i,_ in rows:
            if not assigned[i]:active_count+=1
            assigned[i].add(url)
        if rows and url not in selected_set:
            selected.append(url);selected_set.add(url);fresh_count+=url not in cached_urls
    def best_new(first):
        best=None;best_score=None;best_rows=None
        for url in by_url:
            if url in selected_set:continue
            if max_fresh_reads is not None and fresh_count>=max_fresh_reads and url not in cached_urls:continue
            rows=eligible(url,first)
            if not rows:continue
            counts=[0,0,0]
            for i,_ in rows:counts[tier[i]]+=1
            score=(*counts,-min(rank for _,rank in rows),-sum(rank for _,rank in rows),-min(i for i,_ in rows))
            if max_fresh_reads is not None:score=(*counts,int(url in cached_urls),*score[3:])
            if best_score is None or score>best_score:
                best=url;best_score=score;best_rows=rows
        return best,best_rows
    optimization=None;first_urls=None;target=None
    if complete_groups is not None:
        def baseline():
            old,_,_=_allocate_priority_coverage(url_lists,tier,max_urls_per_association,max_unique_urls,
                bounded=True,cached_urls=cached_urls,max_fresh_reads=max_fresh_reads)
            return list(dict.fromkeys(u for urls in old for u in urls))
        first_urls,target,optimization=_bounded_complete_first_cover(by_url,tier,complete_groups,max_unique_urls,
            cached_urls=cached_urls,max_fresh_reads=max_fresh_reads,baseline=baseline,refine=refine_complete,exchange=exchange_complete)
    elif bounded:first_urls,target,optimization=_bounded_first_cover(by_url,tier,max_unique_urls,
        cached_urls=cached_urls,max_fresh_reads=max_fresh_reads)
    if first_urls is not None:
        for url in first_urls:
            add(url,[(i,rank) for i,rank in by_url[url] if i in target and not assigned[i]])
    else:
        while active_count<36 and len(selected)<max_unique_urls:
            url,rows=best_new(True)
            if url is None:break
            add(url,rows)
    # Every already selected URL can support separate source review for any
    # other covered association that returned it, without another unique read.
    for url in selected:add(url,eligible(url,False))
    while len(selected)<max_unique_urls:
        url,rows=best_new(False)
        if url is None:break
        add(url,rows)
    ordered=[[url for url in safe if url in urls] for safe,urls in zip(url_lists,assigned)]
    usage=defaultdict(int)
    priority={t:dict(associations=0,with_safe_leads=0,covered=0) for t in tiers}
    for i,urls in enumerate(ordered):
        p=priority[tiers[tier[i]]];p["associations"]+=1;p["with_safe_leads"]+=bool(url_lists[i]);p["covered"]+=bool(urls)
        for url in urls:usage[url]+=1
    metrics=dict(covered_associations=active_count,priority=priority,
        shared_source_urls=sum(n>1 for n in usage.values()),selected_association_links=sum(usage.values()))
    if max_fresh_reads is not None:
        metrics["read_budget"]=dict(max_fresh_reads=max_fresh_reads,fresh_urls=fresh_count,
            retained_urls=len(selected)-fresh_count,total_urls=len(selected),max_unique_urls=max_unique_urls)
    if complete_groups is not None:
        selected_bits=sum(1<<i for i,urls in enumerate(ordered) if urls)
        possible_bits=sum(1<<i for i,urls in enumerate(url_lists) if any(
            max_fresh_reads!=0 or u in cached_urls for u in urls))
        score,complete=_complete_lead_score(selected_bits,complete_groups)
        metrics.update(complete_tasks_covered=len(complete),complete_task_ids=complete,
            priority_complete_score=list(score),priority_complete_tasks={t:score[3*i] for i,t in enumerate(tiers)},
            distinct_tasks_with_all_named_leads=sum((mask&possible_bits).bit_count()==required
                for _,_,mask,required in complete_groups),
            complete_coverage_basis="ALL_NAMED_TASK_ALTERNATIVE_SELECTED_LEAD_ASSOCIATIONS_NOT_EVIDENCE")
    return ordered,metrics,optimization


def suggest_anchors(request,query_plan,*,prior_waves=None):
    """Propose exact literal anchors for deferred or generic supplemental queries.

    No semantic choice or implicit search; existing plan/receipt is unchanged.
    The caller must review specificity and supply a chosen exact anchor.
    """
    _check(request,query_plan,prior_waves=prior_waves)
    work=query_plan["workbench"];scope=work["scope"]
    tasks={t["task_id"]:t for t in _query_associations(work,query_plan.get("recheck_associations")).values()}
    anchored={(r["task_id"],r["alternative"]) for r in query_plan["anchors"]}
    needs={}
    for row in query_plan["deferred_associations"]:
        if row["reason"]=="NEEDS_SHORT_SCOPE_ANCHOR":
            needs[(row["task_id"],row["alternative"])]=row["reason"]
    for q in query_plan["queries"]:
        for a in q["associations"]:
            key=(a["task_id"],a["alternative"])
            t=tasks[key[0]]
            if "key" in t and key not in anchored and not t["key"].startswith(("g5criterion_","g5gb1_")):
                needs[key]="GENERIC_SUPPLEMENTAL_INTENT_REVIEW"
    options=[]
    for (tid,alternative),reason in needs.items():
        t=tasks[tid];alt="" if alternative is None else _clean(alternative)
        # Use whole supplied scope fields and whole literal question/evidence
        # phrases only. Alternatives never shortened automatically.
        question=t["question"].split(" Business:",1)[0] if "key" not in t else t["question"]
        intents=[]
        for candidate in (question,t["evidence_needed"],*t["evidence_needed"].split(",")):
            if not candidate.strip():continue
            literal=_clean(candidate.strip())
            if len(literal)>=2 and literal not in intents:
                intents.append(literal)
        proposals=[];seen=set()
        for intent in intents:
            for field in ("business","offer","buyer"):
                scope_term=_clean(scope[field])
                phrase=" ".join(x for x in (scope_term,alt,intent) if x)
                if len(phrase)>80 or len(scope_term)<2 or (alt and len(alt)<2) or phrase.casefold() in seen:continue
                anchor=dict(task_id=tid,alternative=alternative,scope_anchor=scope_term,alternative_anchor=alt if alternative is not None else None,intent=intent)
                _anchor(scope_term,[scope["business"],scope["offer"],scope["buyer"]])
                _anchor(intent,[t["question"],t["evidence_needed"]])
                if alternative is not None:_anchor(alt,[alternative])
                seen.add(phrase.casefold())
                proposals.append(dict(anchor=anchor,phrase=phrase,scope_field=field,full_question=intent==_clean(question)))
                if len(proposals)>=5:break
            if len(proposals)>=5:break
        options.append(dict(task_id=tid,alternative=alternative,reason=reason,question=t["question"],
            evidence_needed=t["evidence_needed"],options=proposals,
            review_route="REVIEW_LITERAL_SCOPE_AND_INTENT" if proposals else "SUPPLY_PRECISE_LITERAL_ANCHOR"))
    out=dict(protocol="goal5_query_anchor_options_v1",query_plan_fingerprint=query_plan["query_plan_fingerprint"],
        associations=options,requires_explicit_selection=True,execution_authorized=False,source_context_authenticated=False,
        authority=NOT_AUTHORIZED,limitation="Literal candidate anchors preserve exact supplied words and provider length; specificity, alternate scope fields and materiality require review. No automatic search or change to original query receipt.")
    return dict(out,anchor_options_fingerprint=_fingerprint(out))


# Structural, language-agnostic-enough for exact English fixture text. These
# separators only expose candidate literal spans, not semantic classifications.
_ANCHOR_SEPARATORS=frozenset("determine whether which what who when where how is are was were be being can could should would will has have had do does did and or if then even after before under with for by at in on of to from a an the as that this these those".split())


def _literal_intent_options(question,evidence):
    """Bounded full phrases and short literal content-run prefixes."""
    options=[]
    def add(text,source,full):
        text=_clean(text)
        if 2<=len(text)<=80 and not any(x["text"]==text for x in options) and len(options)<16:
            options.append(dict(text=text,source=source,full=full,requires_context_review=not full))
    for text,source in ((question,"question"),(evidence,"evidence_needed")):
        add(text,source,True)
    words=_clean(question).split()
    run=[]
    runs=[]
    for word in words:
        if word.casefold().strip(".,;:!?()[]") in _ANCHOR_SEPARATORS or word in ("-","—","/"):
            if run:runs.append(run);run=[]
        else:run.append(word)
        if word.endswith((".",";","?","!")) and run:runs.append(run);run=[]
    if run:runs.append(run)
    # Offer prefixes of exact content runs in source order; no token joining
    # across intervening text, no guessed synonyms or omitted negation approval.
    for run in runs:
        for n in range(2,min(len(run),5)+1):
            add(" ".join(run[:n]),"question",False)
    for chunk in evidence.split(","):
        if chunk.strip():add(chunk.strip(),"evidence_needed",chunk.strip()==evidence.strip())
    return options


def _literal_alternative_options(alternative,alternatives):
    if alternative is None:return [dict(text=None,full=True,requires_context_review=False)]
    full=_clean(alternative);peers=[_clean(a) for a in alternatives if a!=alternative]
    options=[]
    def add(words,whole):
        phrase=" ".join(words)
        if not 2<=len(phrase)<=80 or phrase.casefold() in {x["text"].casefold() for x in options}:return
        exclusive=not any(phrase.casefold() in p.casefold() for p in peers)
        if whole or exclusive:
            options.append(dict(text=phrase,full=whole,not_literal_substring_of_other_alternatives=exclusive,requires_context_review=not whole))
    words=full.split();add(words,True)
    if not peers or len(words)<2:return options
    peer_words=[p.split() for p in peers]
    prefix=0;suffix=0
    while prefix<len(words) and all(prefix<len(p) and p[prefix].casefold()==words[prefix].casefold() for p in peer_words):prefix+=1
    while suffix<len(words)-prefix and all(suffix<len(p) and p[-suffix-1].casefold()==words[-suffix-1].casefold() for p in peer_words):suffix+=1
    l=prefix;r=len(words)-suffix
    if l>=r:return options
    # Preserve the contrasting region and up to one adjacent shared token.
    # Compact edge windows remain suggestions and need exact term review.
    for start,end in ((l,r),(max(0,l-1),min(len(words),r+1)),(max(l,r-1),min(len(words),r+1)),
                      (max(0,l-1),min(r,l+1))):
        if end>start:add(words[start:end],start==0 and end==len(words))
    for start in range(l,min(r,l+4)):
        for n in range(2,5):
            end=min(len(words),start+n)
            if end>start:add(words[start:end],start==0 and end==len(words))
            if len(options)>=12:return options
    return options


def suggest_anchor_components(request,query_plan,*,prior_waves=None):
    """Composable literal fields for hard overlength/merged decision questions.

    Split scope, alternative and intent suggestions so useful combinations are
    not lost to a fixed list of compound options. The reviewer still must pick
    each field, check the combined 80-character budget and specificity.
    """
    previous=suggest_anchors(request,query_plan,prior_waves=prior_waves)  # preserves v1 receipt semantics
    work=query_plan["workbench"];scope=work["scope"]
    tasks={t["task_id"]:t for t in _query_associations(work,query_plan.get("recheck_associations")).values()}
    rows=[]
    for row in previous["associations"]:
        tid=row["task_id"];alt=row["alternative"];t=tasks[tid]
        question=t["question"].split(" Business:",1)[0] if "key" not in t else t["question"]
        scopes=[];seen=set()
        for key in ("business","offer","buyer"):
            literal=_clean(scope[key])
            if 2<=len(literal)<=80 and literal.casefold() not in seen:
                scopes.append(dict(text=literal,scope_field=key,requires_context_review=key!="business"))
                seen.add(literal.casefold())
        alternatives=_literal_alternative_options(alt,t["alternatives"])
        intents=_literal_intent_options(question,t["evidence_needed"])
        # Exact literal provenance validation, with no claim of semantic match.
        for x in scopes:_anchor(x["text"],[scope["business"],scope["offer"],scope["buyer"]])
        for x in alternatives:
            if x["text"] is not None:_anchor(x["text"],[alt])
        for x in intents:_anchor(x["text"],[t["question"],t["evidence_needed"]])
        fit=any(len(" ".join(x for x in (s["text"],a["text"],i["text"]) if x))<=80
                for s in scopes for a in alternatives for i in intents)
        rows.append(dict(task_id=tid,alternative=alt,reason=row["reason"],question=t["question"],evidence_needed=t["evidence_needed"],
            scope_options=scopes,alternative_options=alternatives,intent_options=intents,maximum_phrase_chars=80,
            requires_explicit_selection=True,any_literal_combination_fits=fit,
            review_route="REVIEW_EXACT_LITERAL_COMPONENTS" if fit else "SUPPLY_PRECISE_LITERAL_ANCHOR"))
    out=dict(protocol="goal5_query_anchor_component_options_v1",query_plan_fingerprint=query_plan["query_plan_fingerprint"],
        associations=rows,source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Literal candidate components only; some combinations exceed the query limit or omit material context. No semantic or authority inference, no automatic selection or search.")
    return dict(out,anchor_components_fingerprint=_fingerprint(out))


def apply_anchor_review(request,query_plan,selections):
    """Replan from explicit literal selections, not assumed reviewer approval.

    Preserve prior deferrals unless a specific association is explicitly
    resumed. Shared retrieval never collapses decision, alternative or review
    identities. Existing exact plan/receipt remains replayable.
    """
    if query_plan.get("query_policy") in _RESIDUAL_QUERY_POLICIES:
        raise ValueError("revise residual anchors through history-bound round preview or query progress with explicit supplied literal anchors")
    _check(request,query_plan)
    work=query_plan["workbench"]
    current=_query_associations(work,query_plan.get("recheck_associations"))
    if not isinstance(selections,list) or not 1<=len(selections)<=len(current):
        raise ValueError("bounded explicit current query decisions required")
    anchors={(a["task_id"],a["alternative"]):a for a in query_plan["anchors"]}
    deferred={(a["task_id"],a["alternative"]):a for a in query_plan["skip_associations"]}
    seen={}
    for selection in selections:
        _fields(selection,("task_id","alternative","action","anchor"))
        k=(selection["task_id"],selection["alternative"]);action=selection["action"];anchor=selection["anchor"]
        if k not in current or k in seen:raise ValueError("unique exact current research association required")
        if action in ("USE_LITERAL_ANCHOR","RESUME_WITH_LITERAL_ANCHOR"):
            if (action=="RESUME_WITH_LITERAL_ANCHOR")!=(k in deferred):
                raise ValueError("existing deferral requires explicit resume; do not invent deferral state")
            _fields(anchor,("task_id","alternative","scope_anchor","alternative_anchor","intent"))
            if (anchor["task_id"],anchor["alternative"])!=k:raise ValueError("literal anchor bound to another association")
            # Existing query plan validates actual literal membership. Check
            # length now, so a selected anchor cannot appear accepted but fail.
            phrase=" ".join(_clean(x) for x in (anchor["scope_anchor"],anchor["alternative_anchor"],anchor["intent"]) if x is not None)
            if len(phrase)>80:raise ValueError("reviewed anchor still exceeds provider query limit")
            anchors[k]=anchor
            if action=="RESUME_WITH_LITERAL_ANCHOR":deferred.pop(k)
        elif action=="DEFER":
            if anchor is not None:raise ValueError("defer does not assert new anchor")
            deferred[k]=dict(task_id=k[0],alternative=k[1])
        elif action=="KEEP_ORIGINAL":
            if anchor is not None:raise ValueError("keep does not change anchor")
        else:raise ValueError("explicit literal review action required")
        seen[k]=action
    revised=plan(request,max_queries=query_plan["max_queries"],anchors=list(anchors.values()),skip_associations=list(deferred.values()),query_policy=query_plan.get("query_policy","ORDERED"),recheck_associations=query_plan.get("recheck_associations"))
    def placements(qp):
        index={}
        for q in qp["queries"]:
            for a in q["associations"]:
                index[(a["task_id"],a["alternative"])]=dict(status="QUERY_ROUTED",query_id=q["query_id"],phrase=q["phrase"])
        for a in qp["deferred_associations"]:
            index[(a["task_id"],a["alternative"])]=dict(status=a["reason"],query_id=None,phrase=a.get("proposed_phrase"))
        if set(index)!=set(current):raise ValueError("query plan does not retain every exact association")
        return index
    old=placements(query_plan);new=placements(revised)
    reviews=[]
    for k,t in current.items():
        before,after=old[k],new[k]
        reviews.append(dict(task_id=k[0],alternative=k[1],lever=t["lever"],decision=t["decision"],
            review_action=seen.get(k,"UNCHANGED_UNREVIEWED"),before=before,after=after,
            changed=before!=after,independent_context_review_required=True))
    shared=[]
    for q in revised["queries"]:
        if len(q["associations"])<2:continue
        shared.append(dict(query_id=q["query_id"],phrase=q["phrase"],associations=q["associations"],
            distinct_decision_questions=len({(a["question"],a["decision"],a["evidence_needed"]) for a in q["associations"]})>1,
            distinct_alternatives=len({a["alternative"] for a in q["associations"]})>1,
            independent_context_review_required=True,scope_equivalence_proven=False,
            review_route="SHARED_TRANSPORT_SEPARATE_DECISION_EVIDENCE"))
    out=dict(protocol="goal5_exact_query_anchor_review_v1",original_query_plan_fingerprint=query_plan["query_plan_fingerprint"],
        selections=selections,query_plan=revised,association_reviews=reviews,shared_query_reviews=shared,
        newly_budget_deferred=[r for r in reviews if r["before"]["status"]=="QUERY_ROUTED" and r["after"]["status"]=="QUERY_BUDGET_DEFERRED"],
        source_context_authenticated=False,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Explicit supplied selections are unverified review context. Shared retrieval is not equivalent evidence; all decisions and alternatives require separate source-bound classification. No search or automatic execution.")
    return dict(out,anchor_review_fingerprint=_fingerprint(out))
