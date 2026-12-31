"""Fixed synthetic whole-line bound threshold coverage vs existing scalar priority."""
from random import Random
from statistics import median
from time import perf_counter,process_time
import json

from execution_workbench_bound_constraints import diagnose
from execution_workbench_priority_value import prioritize
from test_execution_workbench_bound_constraints import case,terms,BASIS,BASIS_TIME,BASIS_DAYS,by_alt
from test_execution_workbench_sources import A,B


def run():
    rng=Random(61217);rows=[]
    fixture_mechanisms=(("Synthetic recurring charge",BASIS),("Synthetic human time",BASIS_TIME),("Synthetic fulfillment lead time",BASIS_DAYS))
    for i in range(24):
        label,basis=fixture_mechanisms[i%3];suffix=terms(basis)
        op=rng.choice(("AT_MOST","AT_LEAST"));threshold=rng.randrange(3,20)
        phrases=[];bodies=[];expected=[]
        for j in range(2):
            relation=rng.choice(("UPPER","LOWER"));amount=threshold+rng.randrange(-3,4)
            phrase=("at most" if relation=="UPPER" else "at least")+f" {amount} "+suffix
            # Freeze adversarial controls as distinct source-body fixtures.
            mode=(i*2+j)%8
            if mode==0:body="not "+phrase
            elif mode==1:body=phrase+" or more"
            elif mode==2:body=phrase+"\nnot "+phrase
            elif mode==3:
                phrase="approximately "+str(amount)+" "+suffix;body=phrase
            else:body="Fixture term line\n"+phrase+"\nEnd of fixture"
            phrases.append(phrase);bodies.append(body)
            if mode<4:status="UNKNOWN"
            elif op=="AT_MOST":
                status=("CONDITIONAL_BOUND_SATISFACTION" if relation=="UPPER" and amount<=threshold else
                        "CONDITIONAL_BOUND_BREACH" if relation=="LOWER" and amount>threshold else "UNKNOWN")
            else:
                status=("CONDITIONAL_BOUND_SATISFACTION" if relation=="LOWER" and amount>=threshold else
                        "CONDITIONAL_BOUND_BREACH" if relation=="UPPER" and amount<threshold else "UNKNOWN")
            expected.append(status)
        args=case(*phrases,basis,op,str(threshold),raw_bodies={A:bodies[0],B:bodies[1]})
        outputs={};wall={False:[],True:[]};cpu={False:[],True:[]}
        for j in range(5):
            for bound in ((False,True) if j%2==0 else (True,False)):
                t,c=perf_counter(),process_time();out=(diagnose if bound else prioritize)(*args)
                wall[bound].append((perf_counter()-t)*1000);cpu[bound].append((process_time()-c)*1000)
                assert bound not in outputs or outputs[bound]==out
                outputs[bound]=out
        before=outputs[False];after=outputs[True];cells=by_alt(after)
        actual=[cells[a]["constraint_tests"][0]["status"] for a in ("Owned","Authorized brokerage")]
        assert actual==expected and before==after["scalar_priority"]
        assert all(t["status"]=="UNKNOWN" for r in before["queue"] for t in r["constraint_tests"])
        assert before["numeric_comparison"]["comparisons"][0]["differences"]==[]
        assert not after["execution_authorized"] and not after["best_proven"]
        rows.append(dict(case=i,synthetic_scope=label,basis=basis,operator=op,threshold=threshold,
            expected=expected,actual=actual,old_decisive_count=0,new_decisive_count=sum(s!="UNKNOWN" for s in actual),
            baseline_median_wall_ms=round(median(wall[False]),3),bound_median_wall_ms=round(median(wall[True]),3),
            baseline_median_cpu_ms=round(median(cpu[False]),3),bound_median_cpu_ms=round(median(cpu[True]),3)))
    return dict(protocol="goal5_bound_constraint_offline_benchmark_v1",seed=61217,repeats=5,fixture_cases=len(rows),
        exact_expected_cell_matches=sum(len(r["expected"]) for r in rows),
        old_decisive_count=sum(r["old_decisive_count"] for r in rows),new_decisive_count=sum(r["new_decisive_count"] for r in rows),
        expected_unknowns=sum(s=="UNKNOWN" for r in rows for s in r["expected"]),
        baseline_median_case_wall_ms=round(median(r["baseline_median_wall_ms"] for r in rows),3),
        bound_median_case_wall_ms=round(median(r["bound_median_wall_ms"] for r in rows),3),
        baseline_median_case_cpu_ms=round(median(r["baseline_median_cpu_ms"] for r in rows),3),
        bound_median_case_cpu_ms=round(median(r["bound_median_cpu_ms"] for r in rows),3),
        actual_provider_calls=0,cases=rows,
        limitation="Synthetic captured/reviewed bodies and conditional lexical bounds only. Exact scalar path intentionally does not reinterpret bounds; its full worklist is preserved. No source relevance, semantic applicability, actual costs, avoided external research, cash or commercial improvement established.")


def run_native_priority(repeats=5):
    """Offline actual dispatch callbacks, plus capable manual bound workflow."""
    from unittest.mock import patch
    from test_execution_workbench_bound_constraints import priority_fixture
    from test_execution_workbench_sources import Reader
    from test_execution_workbench_queries import Search
    import execution_workbench_priority_round as pr
    import execution_workbench_bound_constraints as bc
    from execution_workbench_round import start as start_round
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded repeats")
    shapes=(("fixture recurring charge",BASIS),("fixture human time",BASIS_TIME),("fixture fulfillment lead",BASIS_DAYS))
    results=[];url="https://fixture.example/second"
    opts=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA")
    for label,basis in shapes:
        for mode in ("decisive","equality_control","protected_control"):
            a=priority_fixture(basis,left="at least "+("10" if mode=="equality_control" else "11")+" "+terms(basis))
            if mode=="protected_control":a[7]["nondeferrable_criteria"]=["second"]
            body="3 "+terms(a[5][1]["basis"])
            def invoke(method):
                search=Search([dict(kind="web",url=url)]);reader=Reader({url:body})
                if method=="manual":
                    # Competent previous public workflow: independent bound
                    # diagnostic + existing scalar preparation; caller joins
                    # exact cell and decides whether to defer the known
                    # necessary criterion before using existing focused API.
                    prepared=pr.prepare_priority(*a)
                    diagnostic=bc.diagnose(*a)
                    queue={r["cell_id"]:r for r in prepared["priority"]["queue"]}
                    breach=next(r for r in diagnostic["bound_cells"] if r["criterion"]["key"]=="term" and r["alternative"]=="Owned")
                    target=next(r for r in queue.values() if r["criterion"]["key"]=="second" and r["alternative"]=="Owned")
                    links=prepared["criterion_links"]
                    allowed={(links[r["criterion"]["key"]]["task_id"],r["alternative"]) for r in queue.values()
                             if r["criterion"]["key"] in links and r["route"] in pr.RETRIEVAL}
                    if breach["route"]=="VERIFY_CONDITIONAL_BOUND_BREACH" and not target["nondeferrable"]:
                        assert target["route"]=="RETRIEVE_DECISIVE_CONTEXT"
                        allowed.remove((links["second"]["task_id"],"Owned"))
                    # A competent manual comparator also acts on the
                    # independently diagnosed missing endpoint. Preserve the
                    # historical equality fixture and budget; use the exact
                    # existing criterion refinement (not the new route).
                    dispatch_request=prepared["request"]
                    dispatch_work=prepared["workbench"]
                    if (breach["route"]=="ACQUIRE_REMAINING_DECISIVE_BOUND" and any(
                            t["status"]=="UNKNOWN" and
                            (t["constraint"]["operator"]=="AT_MOST" and t["upper_inclusive"] is None
                             or t["constraint"]["operator"]=="AT_LEAST" and t["lower_inclusive"] is None)
                            for t in breach["constraint_tests"])):
                        from execution_workbench import build
                        from execution_workbench_decisions import criterion_task
                        from execution_workbench_retention import merge_context
                        parent=next(t for t in build(a[0])["tasks"] if t["task_id"]==a[2])
                        spec=criterion_task(parent,a[3][0])
                        expanded={**a[0],"supplemental":[spec]+prepared["request"]["supplemental"]}
                        merged=merge_context(expanded,a[1])
                        dispatch_request=merged["next_request"];dispatch_work=merged["workbench"]
                        child=next(t for t in dispatch_work["tasks"] if t.get("key")==spec["key"])
                        allowed.add((child["task_id"],"Owned"))
                    deferrals=list(prepared["query_deferrals"])
                    for task in dispatch_work["next_tasks"]+dispatch_work["review_queue"]:
                        for alt in task["alternatives"] or [None]:
                            association=dict(task_id=task["task_id"],alternative=alt)
                            if (task["task_id"],alt) not in allowed and association not in deferrals:
                                deferrals.append(association)
                    # Public original round supports explicit deferrals; no fabricated
                    # or edited priority fingerprint is consumed.
                    round_=start_round(dispatch_request,a[1],[],defer_associations=deferrals,
                         search_reader=search,source_reader=reader,**{k:v for k,v in opts.items() if k!="dispatch_scope"})
                    out={**prepared,"round":round_}
                else:
                    out=pr.start_priority(*a,directives=[],options=opts,search_reader=search,source_reader=reader,include_bound_priority=method=="integrated")
                return out,len(search.calls),len(reader.reads)
            times={m:[] for m in ("native","manual","integrated")};data={}
            for i in range(repeats):
                sequence=("native","manual","integrated")
                for method in sequence if i%2==0 else sequence[::-1]:
                    start=perf_counter();data[method]=invoke(method);times[method].append((perf_counter()-start)*1000)
            native,manual,new=(data[k] for k in ("native","manual","integrated"))
            expected=1 if mode=="decisive" else 2
            assert native[1:]==(2,1) and manual[1:]==new[1:]==(expected,1)
            assert manual[0]["round"]["directives"]==new[0]["round"]["directives"]
            ids=lambda out:{r["cell_id"] for r in out["priority"]["queue"]}
            assert len(ids(new[0]))==4 and ids(native[0])==ids(new[0])
            assert all(not r["resolved"] and r["independent_review_required"] for r in new[0]["priority"]["queue"])
            assert native[0]["priority"]["numeric_comparison"]==new[0]["priority"]["numeric_comparison"]
            assert not new[0]["execution_authorized"]
            counts={}
            for method in ("native","manual","integrated"):
                with patch.object(pr,"_compare",wraps=pr._compare) as p,patch.object(bc,"_compare",wraps=bc._compare) as b:
                    actual=invoke(method)
                counts[method]=p.call_count+b.call_count
                assert actual[1:]==data[method][1:]
            assert counts==dict(native=1,manual=2,integrated=1)
            results.append(dict(shape=label,mode=mode,retained_priority_cells=4,
                native_search_callbacks=native[1],manual_search_callbacks=manual[1],integrated_search_callbacks=new[1],
                native_source_callbacks=native[2],manual_source_callbacks=manual[2],integrated_source_callbacks=new[2],
                native_source_associations=len(native[0]["round"]["directives"]),integrated_source_associations=len(new[0]["round"]["directives"]),
                exact_manual_dispatch_match=True,numeric_context_parity=True,comparison_calls=counts,
                local_median_wall_ms={k:round(median(v),3) for k,v in times.items()}))
    return dict(protocol="goal5_bound_native_priority_dispatch_offline_benchmark_v1",origin="FIXTURE",repeats=repeats,
        cases=results,exact_manual_dispatch_matches=len(results),
        totals={k:sum(r[k] for r in results) for k in ("native_search_callbacks","manual_search_callbacks","integrated_search_callbacks",
            "native_source_callbacks","manual_source_callbacks","integrated_source_callbacks","native_source_associations","integrated_source_associations","retained_priority_cells")},
        comparison_calls={k:sum(r["comparison_calls"][k] for r in results) for k in ("native","manual","integrated")},
        actual_provider_calls=0,actual_commercial_improvement_proven=False,execution_authorized=False,
        limitation="Synthetic callback counters only; no live cost, demand, human time or commercial improvement. Shared reads unchanged; "
                   "capable manual previous path achieved the same deferral but required separate comparison and caller linking. Opt-in focused "
                   "dispatch preserves all four decision cells and exact numerical hold scope.")


def run_priority_continuation(repeats=5):
    """Three distinct synthetic scopes, current exact lead continuation only."""
    from unittest.mock import patch
    import execution_workbench_priority_round as pr
    import execution_workbench_continuation as co
    from test_execution_workbench_bound_constraints import continuation_fixture,BoundPriorityContinuationTests
    from test_execution_workbench_sources import Reader
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded repeats")
    rows=[];opts=BoundPriorityContinuationTests.opts;zero=BoundPriorityContinuationTests.zero
    for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
        for mode in ("decisive","equality_control","protected_control"):
            a,first,urls,original_searches=continuation_fixture(basis)
            origins=[first["round"]];pages={u:"Exact previously retained fixture lead" for u in urls.values()}
            if mode=="equality_control":a[7]["constraints"][0]["threshold"]="11"
            elif mode=="protected_control":a[7]["nondeferrable_criteria"]=["second"]
            def invoke(method):
                reader=Reader(pages)
                if method=="native":
                    p=co.prepare_multi_continuation_round(first["request"],a[1],origins,**opts)
                    r=co.start_multi_continuation_round(first["request"],a[1],origins,**opts,
                        expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
                elif method=="manual":
                    # Competent prior workflow: derive current hold and recheck
                    # it at dispatch, then use existing exact multi-continuation.
                    # No second search and no manually edited fingerprints.
                    h=pr.start_priority(*a,include_bound_priority=True,directives=[],options=zero)
                    p=co.prepare_multi_continuation_round(h["request"],a[1],[*origins,h["round"]],**opts)
                    h=pr.start_priority(*a,include_bound_priority=True,directives=[],options=zero)
                    r=co.start_multi_continuation_round(h["request"],a[1],[*origins,h["round"]],**opts,
                        expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
                else:
                    outer=pr.prepare_bound_priority_continuation(*a,prior_rounds=origins,continuation_options=opts)
                    p=outer["continuation_manifest"]
                    r=pr.start_bound_priority_continuation(*a,prior_rounds=origins,continuation_options=opts,
                        expected_fingerprint=outer["manifest_fingerprint"],source_reader=reader)["round"]
                assert r["search_result"] is None and p["continuation"]["search_calls"]==0
                assert len(p["continuation"]["leads"])==2 and not r["execution_authorized"]
                return p,r,reader.reads
            timings={m:[] for m in ("native","manual","integrated")};results={}
            for rep in range(repeats):
                seq=list(timings)
                for m in (seq if rep%2==0 else seq[::-1]):
                    t=perf_counter();results[m]=invoke(m);timings[m].append((perf_counter()-t)*1000)
            n,m,b=(results[k] for k in timings)
            target=1 if mode=="decisive" else 2
            assert len(n[2])==2 and len(m[2])==len(b[2])==target
            assert m[2]==b[2] and m[1]["directives"]==b[1]["directives"]
            assert m[0]["continuation"]["leads"]==b[0]["continuation"]["leads"]
            counts={}
            for method in timings:
                with patch.object(pr,"_validate_history",wraps=pr._validate_history) as pv,patch.object(co,"_validate_history",wraps=co._validate_history) as cv:
                    invoke(method)
                counts[method]=pv.call_count+cv.call_count
            assert counts==dict(native=2,manual=4,integrated=2)
            rows.append(dict(scope=a[0]["scope"]["business"],mode=mode,retained_leads=2,
                original_search_callbacks=original_searches,continuation_search_callbacks=0,
                native_source_callbacks=len(n[2]),manual_source_callbacks=len(m[2]),integrated_source_callbacks=len(b[2]),
                exact_manual_selection_and_lead_parity=True,top_level_history_validations=counts,
                local_median_wall_ms={k:round(median(v),3) for k,v in timings.items()}))
    return dict(protocol="goal5_bound_priority_continuation_offline_benchmark_v1",origin="FIXTURE",repeats=repeats,
        cases=rows,exact_manual_selection_matches=len(rows),
        totals={k:sum(r[k] for r in rows) for k in ("retained_leads","original_search_callbacks","continuation_search_callbacks",
            "native_source_callbacks","manual_source_callbacks","integrated_source_callbacks")},
        top_level_history_validations={k:sum(r["top_level_history_validations"][k] for r in rows) for k in timings},
        median_case_wall_ms={k:round(median(r["local_median_wall_ms"][k] for r in rows),3) for k in timings},
        actual_provider_calls=0,actual_commercial_improvement_proven=False,execution_authorized=False,
        limitation="Offline synthetic callback counters, fixed original leads, no provider reads or search, actual human time or cash. "
                   "Competent manual composition already avoids the same source work. Integrated path removes duplicated top-level history validation "
                   "while recomputing current priority before collection; conditional deferrals are not opportunity rejection.")


def run_priority_session(repeats=5):
    """Same nine fixed cases against a capable manual immutable-session path."""
    from unittest.mock import patch
    import execution_workbench_priority_round as pr
    import execution_workbench_continuation as co
    from test_execution_workbench_bound_constraints import continuation_fixture,BoundPriorityContinuationTests
    from test_execution_workbench_bound_priority_session import Clock
    from test_execution_workbench_sources import Reader
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded repeats")
    opts=BoundPriorityContinuationTests.opts;zero=BoundPriorityContinuationTests.zero
    methods=("manual_session","stateless","checked_session")
    rows=[]
    with patch("execution_workbench_sources.datetime",Clock):
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            for mode in ("decisive","equality_control","protected_control"):
                a,first,urls,searches=continuation_fixture(basis)
                origins=[first["round"]];pages={u:"Exact retained fixture lead" for u in urls.values()}
                if mode=="equality_control":a[7]["constraints"][0]["threshold"]="11"
                if mode=="protected_control":a[7]["nondeferrable_criteria"]=["second"]
                def invoke(method):
                    reader=Reader(pages)
                    if method=="manual_session":
                        h=pr.start_priority(*a,include_bound_priority=True,directives=[],options=zero)
                        session=co.ContinuationRoundSession(h["request"],a[1],[*origins,h["round"]],multi=True,**opts)
                        inner=session.preview()
                        r=session.collect(expected_fingerprint=inner["manifest_fingerprint"],source_reader=reader)
                    elif method=="stateless":
                        p=pr.prepare_bound_priority_continuation(*a,prior_rounds=origins,continuation_options=opts)
                        inner=p["continuation_manifest"]
                        r=pr.start_bound_priority_continuation(*a,prior_rounds=origins,continuation_options=opts,
                            expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)["round"]
                    else:
                        session=co.ContinuationRoundSession.for_bound_priority(*a,prior_rounds=origins,continuation_options=opts)
                        p=session.preview();inner=p["continuation_manifest"]
                        r=session.collect(expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
                    assert r["search_result"] is None and inner["continuation"]["search_calls"]==0
                    assert len(inner["continuation"]["leads"])==2 and not r["execution_authorized"]
                    return inner,r,reader.reads
                timings={m:[] for m in methods};results={}
                for rep in range(repeats):
                    for m in (methods if rep%2==0 else methods[::-1]):
                        start=perf_counter();results[m]=invoke(m);timings[m].append((perf_counter()-start)*1000)
                manual,stateless,checked=(results[m] for m in methods)
                assert checked==stateless
                for k in ("directives","leads","active_request","next_round_options","allocation_metrics"):
                    assert manual[0]["continuation"][k]==checked[0]["continuation"][k]
                assert manual[1]["directives"]==checked[1]["directives"] and manual[2]==checked[2]
                counts={}
                for method in methods:
                    with patch.object(pr,"_validate_history",wraps=pr._validate_history) as pv,patch.object(co,"_validate_history",wraps=co._validate_history) as cv,patch.object(pr,"_compare",wraps=pr._compare) as cmp:
                        invoke(method)
                    counts[method]=dict(history_validations=pv.call_count+cv.call_count,numeric_comparisons=cmp.call_count)
                assert counts==dict(manual_session=dict(history_validations=2,numeric_comparisons=1),
                    stateless=dict(history_validations=2,numeric_comparisons=2),
                    checked_session=dict(history_validations=1,numeric_comparisons=1))
                rows.append(dict(scope=a[0]["scope"]["business"],mode=mode,original_search_callbacks=searches,
                    retained_leads=2,continuation_search_callbacks=0,exact_stateless_parity=True,manual_selection_parity=True,
                    source_callbacks={m:len(results[m][2]) for m in methods},work=counts,
                    local_median_wall_ms={m:round(median(timings[m]),3) for m in methods}))
    return dict(protocol="goal5_bound_priority_session_offline_benchmark_v1",origin="FIXTURE",repeats=repeats,cases=rows,
        exact_stateless_matches=len(rows),manual_selection_matches=len(rows),
        retained_leads=sum(r["retained_leads"] for r in rows),original_search_callbacks=sum(r["original_search_callbacks"] for r in rows),
        continuation_search_callbacks=0,source_callbacks={m:sum(r["source_callbacks"][m] for r in rows) for m in methods},
        work={m:{k:sum(r["work"][m][k] for r in rows) for k in ("history_validations","numeric_comparisons")} for m in methods},
        median_case_wall_ms={m:round(median(r["local_median_wall_ms"][m] for r in rows),3) for m in methods},
        actual_provider_calls=0,actual_commercial_improvement_proven=False,execution_authorized=False,
        limitation="Offline fixed-clock fixtures. The capable manual session performs the same source work and one numeric comparison; "
                   "checked session avoids a separate history validation. Stateless path remains necessary for changed inputs or cross-process restart. "
                   "Measured local wall time includes immutable copies; no real research or human time measured.")


def run_priority_pending_retained(repeats=5):
    """Twelve fixed pending-context fixtures, including exact old-hold controls."""
    from unittest.mock import patch
    import execution_workbench_priority_round as pr
    import execution_workbench_continuation as co
    import execution_workbench_round as ro
    from execution_workbench_sources import collect
    from test_execution_workbench_bound_constraints import continuation_fixture,BoundPriorityContinuationTests
    from test_execution_workbench_bound_priority_session import Clock
    from test_execution_workbench_sources import Reader
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded repeats")
    methods=("standalone_native","checked_session")
    opts=BoundPriorityContinuationTests.opts
    zero={k:v for k,v in BoundPriorityContinuationTests.zero.items() if k!="dispatch_scope"}
    cutoff="2027-01-01T00:00:00Z";rows=[]
    with patch("execution_workbench_sources.datetime",Clock):
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            for mode in ("eligible","mixed_original_hold","all_held","fresh_only"):
                a,first,urls,_=continuation_fixture(basis);origins=[first["round"]]
                tid=first["criterion_links"]["second"]["task_id"];url=urls["Authorized brokerage"]
                ds=[dict(task_id=tid,alternative=x,urls=[url]) for x in
                    (("Owned","Authorized brokerage") if mode=="mixed_original_hold" else ("Authorized brokerage",))]
                original_waves=list(a[1])
                col=collect(first["request"],ds,reader=Reader({url:None if mode=="fresh_only" else "Exact pending fixture body"}))
                a[1].append(dict(request=first["request"],directives=ds,collection=col,notes=[],
                    expected_fingerprint=col["collection_fingerprint"],recheck_by=cutoff))
                if mode in ("mixed_original_hold","all_held"):
                    assoc={k:ds[0][k] for k in ("task_id","alternative")}
                    origins.append(ro.start(first["request"],original_waves,[ds[0]],**zero,defer_associations=[assoc]))
                def invoke(method):
                    if method=="standalone_native":
                        p=pr.prepare_bound_priority_continuation(*a,prior_rounds=origins,continuation_options=opts)
                    else:
                        session=co.ContinuationRoundSession.for_bound_priority(*a,prior_rounds=origins,continuation_options=opts)
                        p=session.preview()
                    assert p["next_action"]=="REVIEW_CURRENT_PRIORITY_PENDING_SOURCE_CONTEXT"
                    plan=p["pending_retained_review_plan"];r=None
                    if plan["batches"]:
                        batch=plan["batches"][0]["batch_fingerprint"]
                        r=(ro.start_retained_review_round(plan["active_request"],a[1],plan,batch) if method=="standalone_native" else
                            session.collect_retained(expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch))
                        assert r["collection"]["metrics"]["reader_calls"]==0 and r["search_result"] is None and not r["execution_authorized"]
                    assert bool(r)==(mode in ("eligible","mixed_original_hold"))
                    return p,r
                results={};timings={m:[] for m in methods}
                for i in range(repeats):
                    for m in (methods if i%2==0 else methods[::-1]):
                        start=perf_counter();results[m]=invoke(m);timings[m].append((perf_counter()-start)*1000)
                native,checked=(results[m] for m in methods)
                assert native[0]==checked[0]
                if native[1] is not None:
                    assert {k:v for k,v in native[1].items() if k!="round_fingerprint"}=={
                        k:v for k,v in checked[1].items() if k not in ("priority_continuation_derived_round","round_fingerprint")}
                plan=checked[0]["pending_retained_review_plan"]
                counts={}
                for m in methods:
                    with patch.object(co,"_validate_history",wraps=co._validate_history) as c,patch.object(ro,"_validate_history",wraps=ro._validate_history) as r:
                        invoke(m)
                    counts[m]=c.call_count+r.call_count
                assert counts==dict(standalone_native=2 if native[1] is not None else 1,checked_session=1)
                rows.append(dict(scope=a[0]["scope"]["business"],mode=mode,admitted_associations=sum(b["review_associations"] for b in plan["batches"]),
                    held_associations=len(checked[0]["pending_original_deferrals"]),fresh_rechecks=len(plan["fresh_rechecks"]),
                    exact_plan_and_result_parity=True,history_validations=counts,
                    local_median_wall_ms={m:round(median(timings[m]),3) for m in methods}))
    return dict(protocol="goal5_pending_retained_session_offline_benchmark_v1",origin="FIXTURE",repeats=repeats,cases=rows,
        exact_plan_result_matches=len(rows),admitted_associations=sum(r["admitted_associations"] for r in rows),
        retained_collections=sum(bool(r["admitted_associations"]) for r in rows),
        held_associations=sum(r["held_associations"] for r in rows),fresh_rechecks=sum(r["fresh_rechecks"] for r in rows),
        history_validations={m:sum(r["history_validations"][m] for r in rows) for m in methods},
        median_case_wall_ms={m:round(median(r["local_median_wall_ms"][m] for r in rows),3) for m in methods},
        continuation_search_callbacks=0,continuation_source_callbacks=0,actual_provider_calls=0,
        actual_commercial_improvement_proven=False,execution_authorized=False,
        limitation="Offline exact fixture comparison with standalone native worksheet revalidation using the same scoped preview. "
                   "Retained review consumes no source calls in either path; fresh-only cases remain explicit work, not collected. "
                   "Neither pathway performs independent quote review or real-world action.")


def run_priority_pending_fresh(repeats=5):
    """Twelve fixed missing-source cases against competent scoped native dispatch."""
    from unittest.mock import patch
    import execution_workbench_decisions as dec
    import execution_workbench_priority_round as pr
    import execution_workbench_continuation as co
    from execution_workbench_round import start
    from execution_workbench_sources import collect
    from test_execution_workbench_bound_constraints import continuation_fixture,BoundPriorityContinuationTests
    from test_execution_workbench_bound_priority_session import Clock
    from test_execution_workbench_sources import Reader
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("bounded repeats")
    methods=("scoped_native","checked_session")
    opts=BoundPriorityContinuationTests.opts;read_opts=dict(max_urls_per_association=1,max_unique_urls=1)
    zero={k:v for k,v in BoundPriorityContinuationTests.zero.items() if k!="dispatch_scope"}
    cutoff="2027-01-01T00:00:00Z";rows=[]
    with patch("execution_workbench_sources.datetime",Clock):
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            for mode in ("eligible","mixed_held","all_held","exact_resume"):
                a,first,urls,_=continuation_fixture(basis);origins=[first["round"]]
                tid=first["criterion_links"]["second"]["task_id"];url=urls["Authorized brokerage"]
                ds=[dict(task_id=tid,alternative=x,urls=[url]) for x in
                    (("Owned","Authorized brokerage") if mode in ("mixed_held","exact_resume") else ("Authorized brokerage",))]
                original_waves=list(a[1])
                col=collect(first["request"],ds,reader=Reader({url:None}))
                a[1].append(dict(request=first["request"],directives=ds,collection=col,notes=[],
                    expected_fingerprint=col["collection_fingerprint"],recheck_by=cutoff))
                budget=dict(opts)
                if mode!="eligible":
                    assoc={k:ds[0][k] for k in ("task_id","alternative")}
                    held=start(first["request"],original_waves,[ds[0]],**zero,defer_associations=[assoc])
                    origins.append(held)
                    if mode=="exact_resume":budget["resume_origins"]=[dict(assoc,origin_round_fingerprint=held["round_fingerprint"])]
                def invoke(method):
                    if method=="scoped_native":
                        p=pr.prepare_bound_priority_continuation(*a,prior_rounds=origins,continuation_options=budget)
                    else:
                        session=co.ContinuationRoundSession.for_bound_priority(*a,prior_rounds=origins,continuation_options=budget)
                        p=session.preview()
                    scoped=p["pending_fresh_worklist"];r=None;reader=Reader({url:"Recovered exact fixture"})
                    original=p["priority_preparation"]["pending_recovery"]["receipt"]
                    if scoped:
                        if method=="scoped_native":
                            # A competent caller maps filtered exact worksheet associations
                            # back to original decision receipt IDs, not its entire worklist.
                            keys={(x["task_id"],x["alternative"],x["url"]) for x in scoped}
                            ids=[x["fresh_work_fingerprint"] for x in original["fresh_worklist"]
                                 if (x["task_id"],x["alternative"],x["url"]) in keys]
                            r=dec.start_pending_decision_fresh_round(*a[:5],cell_ids=None,max_batches=36,
                                expected_recovery_fingerprint=original["pending_recovery_fingerprint"],fresh_work_fingerprints=ids,
                                options=read_opts,source_reader=reader)["round"]
                        else:
                            r=session.collect_pending_fresh(expected_fingerprint=p["manifest_fingerprint"],
                                fresh_work_fingerprints=[x["fresh_work_fingerprint"] for x in scoped],options=read_opts,source_reader=reader)
                        assert r["search_result"] is None and not r["execution_authorized"]
                    assert len(reader.reads)==(0 if mode=="all_held" else 1)
                    return p,r,reader.reads
                results={};timings={m:[] for m in methods}
                for i in range(repeats):
                    for m in (methods if i%2==0 else methods[::-1]):
                        before=perf_counter();results[m]=invoke(m);timings[m].append((perf_counter()-before)*1000)
                native,checked=(results[m] for m in methods);assert native[0]==checked[0] and native[2]==checked[2]
                if native[1] is not None:
                    assert {k:v for k,v in native[1].items() if k!="round_fingerprint"}=={
                        k:v for k,v in checked[1].items() if k not in ("priority_continuation_derived_round",
                            "priority_pending_fresh_work_fingerprints","round_fingerprint")}
                counts={}
                for m in methods:
                    with patch.object(co,"_validate_history",wraps=co._validate_history) as cv,patch.object(dec,"_validate_history",wraps=dec._validate_history) as dv:
                        invoke(m)
                    counts[m]=cv.call_count+dv.call_count
                assert counts==dict(scoped_native=1 if mode=="all_held" else 2,checked_session=1)
                rows.append(dict(scope=a[0]["scope"]["business"],mode=mode,original_groups=len(native[0]["priority_preparation"]["pending_recovery"]["receipt"]["fresh_worklist"]),
                    allowed_groups=len(checked[0]["pending_fresh_worklist"]),held_associations=len(checked[0]["pending_original_deferrals"]),
                    exact_result_parity=True,source_callbacks={m:len(results[m][2]) for m in methods},history_validations=counts,
                    local_median_wall_ms={m:round(median(timings[m]),3) for m in methods}))
    return dict(protocol="goal5_scoped_pending_fresh_offline_benchmark_v1",origin="FIXTURE",repeats=repeats,cases=rows,
        exact_plan_result_matches=len(rows),original_groups=sum(r["original_groups"] for r in rows),allowed_groups=sum(r["allowed_groups"] for r in rows),
        held_associations=sum(r["held_associations"] for r in rows),
        source_callbacks={m:sum(r["source_callbacks"][m] for r in rows) for m in methods},
        history_validations={m:sum(r["history_validations"][m] for r in rows) for m in methods},
        median_case_wall_ms={m:round(median(r["local_median_wall_ms"][m] for r in rows),3) for m in methods},
        continuation_search_callbacks=0,actual_provider_calls=0,actual_commercial_improvement_proven=False,execution_authorized=False,
        limitation="Offline same exact source/association work as competent explicitly scoped native caller. "
                   "Held scope stays uncollected; no implicit transport. No real research, human time or outcome proof.")


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--native-priority",action="store_true")
    mode.add_argument("--priority-continuation",action="store_true")
    mode.add_argument("--priority-session",action="store_true")
    mode.add_argument("--priority-pending-retained",action="store_true")
    mode.add_argument("--priority-pending-fresh",action="store_true")
    args=parser.parse_args()
    print(json.dumps(run_priority_pending_fresh() if args.priority_pending_fresh else run_priority_pending_retained() if args.priority_pending_retained else run_priority_session() if args.priority_session else run_priority_continuation() if args.priority_continuation else run_native_priority() if args.native_priority else run(),indent=2,sort_keys=True))

