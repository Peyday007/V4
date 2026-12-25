"""Compare exact supplied local fixture outputs, not execute adapters.

This workbench accepts only labeled synthetic scope, explicit competing local
or manual-rehearsal paths, preassigned fixture units and expected outputs.
Timing records are caller-supplied and unauthenticated. No provider, live
customer data, process launching, transport, human-time or cash claim.
"""
import json
from statistics import median_low
from execution_intelligence import NOT_AUTHORIZED,_fingerprint,_ids,_text
from execution_workbench import _fields
from execution_workbench_tools import prepare_tool_choice

STATUSES={"COMPLETED","ERROR","HANDOFF","TIMEOUT"}


def _json_value(value,depth=0):
    if depth>16:raise ValueError("bounded JSON fixture depth required")
    if type(value) in (str,int,float,bool,type(None)):return
    if isinstance(value,list):
        for v in value:_json_value(v,depth+1)
    elif isinstance(value,dict) and all(type(k) is str for k in value):
        for v in value.values():_json_value(v,depth+1)
    else:raise ValueError("exact JSON fixture value required")


def _bounded(value):
    _json_value(value)
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)
    if len(raw.encode("utf-8"))>32768:raise ValueError("bounded fixture unit required")
    return _fingerprint(value)


def prepare_local_fixture(request,profile,implementations,fixture):
    if not isinstance(request,dict) or request.get("origin")!="FIXTURE":
        raise ValueError("only explicitly labeled synthetic fixtures allowed")
    choice=prepare_tool_choice(request,[],profile,implementations,[])
    _fields(fixture,("label","baseline","paths","units","trials"))
    label=_text(fixture["label"])
    paths=fixture["paths"]; baseline=fixture["baseline"];trials=fixture["trials"]
    eligible_paths={i["name"] for i in choice["implementations"] if i["kind"] in ("LOCAL","MANUAL")}
    if (not isinstance(paths,list) or not 2<=len(paths)<=16 or any(p not in eligible_paths for p in paths)
        or len(set(paths))!=len(paths) or baseline not in paths):
        raise ValueError("explicit distinct local/manual fixture paths and baseline required")
    units=fixture["units"]
    if (type(trials) is not int or not 1<=trials<=10 or not isinstance(units,list) or
        not 1<=len(units)<=1000 or len(paths)*len(units)*trials>10000):
        raise ValueError("bounded complete matched fixture population and repeats required")
    checked=[];seen=set()
    for u in units:
        _fields(u,("unit_id","input","expected_output"))
        uid=_ids([u["unit_id"]])[0]
        if uid in seen:raise ValueError("unique preassigned fixture units required")
        seen.add(uid)
        checked.append({**u,"input_fingerprint":_bounded(u["input"]),"expected_fingerprint":_bounded(u["expected_output"])})
    if len(json.dumps(checked,ensure_ascii=False).encode("utf-8"))>2000000:
        raise ValueError("bounded fixture manifest required")
    out=dict(protocol="goal5_local_fixture_measurement_design_v1",fixture_only=True,label=label,
        scope_fingerprint=choice["workbench"]["scope_fingerprint"],profile_fingerprint=choice["profile_fingerprint"],
        implementation_manifest=choice["implementations"],paths=paths,baseline=baseline,trials=trials,units=checked,
        eligible_unit_trials_per_path=len(units)*trials,execution_authorized=False,authority=NOT_AUTHORIZED)
    return dict(out,design_fingerprint=_fingerprint(out))


def compare_local_fixture(request,profile,implementations,fixture,design,records):
    if design!=prepare_local_fixture(request,profile,implementations,fixture):
        raise ValueError("changed fixture design")
    n=design["eligible_unit_trials_per_path"];paths=design["paths"];trials=design["trials"]
    units={u["unit_id"]:u for u in design["units"]}
    if not isinstance(records,list) or len(records)!=n*len(paths):
        raise ValueError("complete preassigned unit-trial population required")
    results={p:dict(implementation=p,eligible_unit_trials=n,correct_count=0,wrong_output_count=0,
        error_count=0,handoff_count=0,timeout_count=0,wall_ns=0,cpu_ns=0,trial_wall_ns=[0]*trials,trial_cpu_ns=[0]*trials)
             for p in paths}
    seen=set();audit=[]
    for row in records:
        _fields(row,("design_fingerprint","implementation","trial","unit_id","input_fingerprint","status","output","wall_ns","cpu_ns"))
        path,trial,uid=row["implementation"],row["trial"],row["unit_id"]
        if (row["design_fingerprint"]!=design["design_fingerprint"] or path not in results or uid not in units
            or type(trial) is not int or not 0<=trial<trials or (path,trial,uid) in seen
            or row["input_fingerprint"]!=units[uid]["input_fingerprint"]):
            raise ValueError("exact unique matched unit, implementation, trial and input identity required")
        seen.add((path,trial,uid))
        if row["status"] not in STATUSES or (row["status"]!="COMPLETED" and row["output"] is not None):
            raise ValueError("explicit completion or exception with no fabricated output required")
        if any(type(row[k]) is not int or not 0<=row[k]<=10**12 for k in ("wall_ns","cpu_ns")):
            raise ValueError("bounded nonnegative integer nanosecond measurement required")
        output=_bounded(row["output"])
        correct=row["status"]=="COMPLETED" and output==units[uid]["expected_fingerprint"]
        status=("correct_count" if correct else "wrong_output_count" if row["status"]=="COMPLETED"
                else row["status"].lower()+"_count")
        target=results[path];target[status]+=1
        for k in ("wall_ns","cpu_ns"):
            target[k]+=row[k];target["trial_"+k][trial]+=row[k]
        audit.append(dict(implementation=path,trial=trial,unit_id=uid,status=row["status"],correct=correct,
                          input_fingerprint=row["input_fingerprint"],output_fingerprint=output))
    baseline=results[design["baseline"]]
    for path in paths:
        r=results[path]
        r["correct_fraction"]=dict(numerator=r["correct_count"],denominator=n)
        # For an even repeat count, use the lower observed middle, explicitly
        # stated; avoid floating conversion of exact timing counters.
        r["median_low_trial_wall_ns"]=median_low(r["trial_wall_ns"])
        r["median_low_trial_cpu_ns"]=median_low(r["trial_cpu_ns"])
        r["comparison_to_baseline"]={k+"_delta":r[k]-baseline[k] for k in (
            "correct_count","wrong_output_count","error_count","handoff_count","timeout_count","wall_ns","cpu_ns")}
    out=dict(protocol="goal5_local_fixture_measurement_comparison_v1",design_fingerprint=design["design_fingerprint"],
        records_fingerprint=_fingerprint(records),baseline=design["baseline"],implementations=list(results.values()),
        audit=audit,fixture_only=True,actual_performance_authenticated=False,human_minutes_measured=False,
        actual_cost_proven=False,actual_cash_proven=False,best_proven=False,selected_alternative=None,
        execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Exact synthetic expected-output comparison and caller-supplied local timing only. Keep all attempted eligible unit-trials; no real performance, human effort, cost, independent review or superiority established.")
    return dict(out,measurement_fingerprint=_fingerprint(out))


def review_local_fixture(request,waves,profile,implementations,mappings,fixture_request,fixture,design,records):
    """Attach a replayed fixture diagnostic to the exact current choice.

    A synthetic mirror of an explicitly supplied opportunity may be useful
    for engineering review, but never satisfies any actual outcome check.
    """
    choice=prepare_tool_choice(request,waves,profile,implementations,mappings)
    measurement=compare_local_fixture(fixture_request,profile,implementations,fixture,design,records)
    if (design["scope_fingerprint"]!=choice["workbench"]["scope_fingerprint"] or
        design["profile_fingerprint"]!=choice["profile_fingerprint"] or
        design["implementation_manifest"]!=choice["implementations"]):
        raise ValueError("fixture measurement must match current exact scope/profile/implementation identities")
    by_path={r["implementation"]:r for r in measurement["implementations"]}
    diagnostics=[]
    for cell in choice["routes"]:
        path=cell["alternative"];key=cell["criterion"]
        if path not in by_path or key not in ("measured_quality","measured_latency","exceptions"):continue
        r=by_path[path]
        failure=r["correct_count"]!=r["eligible_unit_trials"]
        if key=="measured_quality":
            detail={k:r[k] for k in ("eligible_unit_trials","correct_count","wrong_output_count","correct_fraction")}
            status="FIXTURE_FAILURE_REVIEW_REQUIRED" if failure else "FIXTURE_OUTPUT_REVIEW_REQUIRED"
        elif key=="measured_latency":
            detail={k:r[k] for k in ("eligible_unit_trials","wall_ns","cpu_ns","trial_wall_ns","trial_cpu_ns",
                                      "median_low_trial_wall_ns","median_low_trial_cpu_ns","comparison_to_baseline")}
            status="FIXTURE_TIMING_REVIEW_REQUIRED"
        else:
            detail={k:r[k] for k in ("eligible_unit_trials","error_count","handoff_count","timeout_count","wrong_output_count")}
            status="FIXTURE_FAILURE_REVIEW_REQUIRED" if failure else "FIXTURE_EXCEPTION_COVERAGE_REVIEW_REQUIRED"
        diagnostics.append(dict(criterion=key,alternative=path,cell_id=cell["cell_id"],fixture_status=status,
            measurement=detail,actual_route=cell["route"],actual_proof=cell["actual_proof"],resolved=False))
    out=dict(protocol="goal5_exact_local_fixture_review_v1",choice=choice,fixture_measurement=measurement,
        diagnostics=diagnostics,actual_performance_authenticated=False,actual_cost_proven=False,
        best_proven=False,selected_alternative=None,execution_authorized=False,authority=NOT_AUTHORIZED,
        limitation="Explicit same-scope fixture rehearsal only; no actual performance, exception handling, permission, costs, human effort or independent evidence of superiority.")
    return dict(out,fixture_review_fingerprint=_fingerprint(out))
