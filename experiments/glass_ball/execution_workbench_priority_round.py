"""Turn replayed priority research cells into exact supplemental questions.

New criterion work is scope-bound and can be mapped back only to the exact
parent/criterion/alternative. No copied semantic labels or plan approval.
"""
from collections import defaultdict

from execution_intelligence import NOT_AUTHORIZED
from execution_workbench import build
from execution_workbench_decisions import criterion_task, _challenge
from execution_workbench_priority_value import _prioritize
from execution_workbench_numeric import _compare
from execution_workbench_retention import _validate_history, _project_history
from execution_workbench_round import _start

RETRIEVAL={"RETRIEVE_DECISIVE_CONTEXT","RETRIEVE_UNSPECIFIED_CONTEXT"}


def prepare_priority(request,waves,task_id,criteria,mappings,measures,observations,policy):
    return _prepare_priority(request,_validate_history(waves),task_id,criteria,mappings,measures,observations,policy)


def _prepare_priority(request,validated,task_id,criteria,mappings,measures,observations,policy):
    priority=_prioritize(_compare(_challenge(request,validated,task_id,criteria,mappings),measures,observations),policy)
    parent=next(t for t in priority["all_execution_tasks"] if t["task_id"]==task_id)
    groups=defaultdict(list)
    for row in priority["queue"]:groups[row["criterion"]["key"]].append(row)
    specs=list(request.get("supplemental",[]))
    known={s["key"]:i for i,s in enumerate(specs)}
    links={};capacity=[]
    for key,rows in groups.items():
        retrieve=[r for r in rows if r["route"] in RETRIEVAL]
        spec=criterion_task(parent,rows[0]["criterion"],"BLOCKING" if any(r["route"]=="RETRIEVE_DECISIVE_CONTEXT" for r in retrieve) else "MATERIAL")
        if spec["key"] in known:
            specs[known[spec["key"]]]=spec
        elif retrieve:
            if len(specs)>=32:
                capacity.extend(retrieve)
                continue
            known[spec["key"]]=len(specs);specs.append(spec)
        else:continue
        links[key]={"key":spec["key"],"criterion":key,"parent_task_id":task_id,
                    "source_cell_ids":[r["cell_id"] for r in rows]}
    expanded={**request,"supplemental":specs}
    # Replay before preparing, so active existing evidence is not searched again.
    current=_project_history(expanded,validated)["next_request"] if validated[0] else expanded
    work=build(current)
    by_key={t.get("key"):t for t in work["tasks"] if t.get("key")}
    pending={t["task_id"] for t in work["next_tasks"]}
    skips=[]
    for key,link in links.items():
        task=by_key[link["key"]];link["task_id"]=task["task_id"]
        if task["task_id"] in pending:
            skips.extend({"task_id":task["task_id"],"alternative":r["alternative"]}
                         for r in groups[key] if r["route"] not in RETRIEVAL)
    return {"protocol":"goal5_decision_value_round_preparation_v1","request":current,"priority":priority,
            "workbench":work,"criterion_links":links,"query_deferrals":skips,"capacity_deferred":capacity,
            "execution_authorized":False,"authority":NOT_AUTHORIZED}


def start_priority(request,waves,task_id,criteria,mappings,measures,observations,policy,*,
                   directives,options,search_reader=None,source_reader=None,
                   search_capture_origin="CALLER_SUPPLIED_SEARCH_READER",
                   source_capture_origin="CALLER_SUPPLIED_READER"):
    validated=_validate_history(waves)
    prepared=_prepare_priority(request,validated,task_id,criteria,mappings,measures,observations,policy)
    r=_start(prepared["request"],validated,directives,**options,search_reader=search_reader,source_reader=source_reader,
            search_capture_origin=search_capture_origin,source_capture_origin=source_capture_origin,
            defer_associations=prepared["query_deferrals"])
    return {**prepared,"round":r,"execution_authorized":False}
