"""Offline held-out exact recovery comparison, not a commercial experiment.

New synthetic mechanism vector, never used to select an opportunity. Reference
keeps a current case index, uses the native preview and completion APIs, and
deduplicates physical capture keys across peers. No real readers or judgments.
"""
from copy import deepcopy
from datetime import datetime
import json
from statistics import median
from time import perf_counter_ns
from unittest.mock import patch

import execution_pipeline_recovery as recovery
from execution_intelligence import _fingerprint
from execution_workbench_round import preview,import_round_snapshots,complete,start_retained_review_round
from execution_workbench_queries import search
from execution_workbench_sources import _page_digest
from test_execution_pipeline_recovery import checkpoint_fixture,next_options,NEW_DEADLINE
from test_execution_workbench_queries import Search

CASES=(
    ("Synthetic reverse-flow sorting","Return depot","Parcel triage","failure_recovery"),
    ("Synthetic batch calibration access","Workshop coordinator","Instrument verification","fulfillment"),
    ("Synthetic capacity pooling","Dispatch planner","Shared capacity window","price"),
    ("Synthetic license seat reconciliation","System administrator","Seat reconciliation","tooling"),
)
CACHE,FRESH,SEARCH="fixture-1","fixture-2","fixture-3"
SHARED="https://heldout.example/shared"
SEARCH_URL="https://heldout.example/search"
LATER="2026-12-29T00:00:00Z"
UNTIL="2026-12-31T00:00:00Z"
BODY="Held-out synthetic source body. No commercial claim."

def _size(value):
    return len(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())

def _tasks(native):
    rows=deepcopy(native["task_worksheet"])
    for row in rows:
        if row.pop("question_uses_scope_suffix",False):row["question"]+=native["question_scope_suffix"]
    return rows

def evaluate(repeats=3):
    if type(repeats) is not int or not 1<=repeats<=10:raise ValueError("bounded repeat count")
    # Only the synthetic test input factory is parameterized; no production
    # function or output is mocked.
    with patch("test_execution_alternative_resume_batch.CASES",CASES):
        b,c,v,pl,cap,review,prior,kw=checkpoint_fixture()
    journal=v["journal"];pin=prior["recovery_checkpoint_fingerprint"];root=True
    reqs={x["case_id"]:x["request"] for x in pl["source_cases"]}
    waves={x["case_id"]:x["waves"] for x in review["cases"] if x["waves"]}
    original={x["case_id"]:x["pending_question_ids"] for x in review["cases"]}
    records=[];fixture_captures={};group_captures={};base_times=[];sheet_times=[];native_batch_times=[];grouped_batch_times=[];presented_fields=0;selected_fields=0
    def choices():return next_options(review,all_cases=True)
    def native_choice(opts,cid,**changes):
        row=next(x for x in opts if x["case_id"]==cid);row.update(changes);return row
    def directive(cid,url):
        from execution_workbench_retention import merge_context
        t=next(x for x in merge_context(reqs[cid],waves[cid])["workbench"]["next_tasks"] if x["lever"]=="buyer")
        return [dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=[url])]
    def project(opts):
        nonlocal presented_fields
        def base():
            if root:return recovery.prepare_pipeline_recovery_next(b,c,journal,prior,opts,**kw,expected_recovery_checkpoint_fingerprint=pin)
            return recovery.prepare_pipeline_recovery_retained_next(b,c,journal,prior,opts,**kw,expected_chain_fingerprint=pin)
        def sheet():
            return recovery.prepare_pipeline_recovery_action_worksheet(b,c,journal,prior,opts,**kw,expected_prior_fingerprint=pin)
        for i in range(repeats):
            for fn,series in ((base,base_times),(sheet,sheet_times)) if i%2==0 else ((sheet,sheet_times),(base,base_times)):
                t=perf_counter_ns();out=fn();series.append(perf_counter_ns()-t)
                if fn is base:baseline=out
                else:work=out
        assert baseline["recovery_next_fingerprint"]==work["recovery_next_fingerprint"]
        assert not work["execution_authorized"] and work["source_reads"]==0
        native={};keys=set();task_count=0;original_count=0
        for old,new in zip(baseline["cases"],work["cases"],strict=True):
            cid=old["case_id"]
            assert old["pending_question_ids"]==new["pending_question_ids"]==original[cid]
            assert {k:z for k,z in old.items() if k!="preview"}=={k:z for k,z in new.items() if k!="native"}
            original_count+=len(original[cid])
            if old["preview"] is None:assert new["native"] is None;continue
            choice=next(x for x in opts if x["case_id"]==cid)
            request=dict(reqs[cid],as_of=choice.get("assessment_as_of",reqs[cid]["as_of"]))
            independent=preview(request,waves[cid],choice["directives"],**choice["round_options"])
            assert independent==old["preview"]
            n=new["native"];assert _tasks(n)==independent["task_worksheet"]
            assert n["unresolved"]==independent["unresolved"]
            task_count+=len(_tasks(n));native[cid]=(request,independent,choice)
            if independent["next_action"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS":
                for url in independent["fresh_source_urls"]:
                    keys.add((request["origin"],request["as_of"],url))
            # Exact batch address values a caller extracts from existing
            # preview: case ID, next pin, shared choices, plus batch pin if retained.
            for action in n["actions"]:
                if action["operation"] in ("recovery_fresh_batch","recovery_retained_batch"):
                    presented_fields+=len(action["selection"])
        assert keys=={(g["origin"],g["as_of"],g["url"]) for g in work["fresh_capture_groups"] if g["eligible_consumer_count"]}
        records.append(dict(tasks=task_count,original_questions=original_count,native_preview_bytes=_size(baseline),
            worksheet_bytes=_size(work),competent_group_requests=len(keys),
            generated_group_requests=work["eligible_fresh_capture_group_count"],
            grouped_requests_avoided_vs_separate=work["avoided_duplicate_capture_requests"]))
        return work,native
    def finish(work,native,cid,kind,label,snapshot_text=None):
        nonlocal prior,pin,root,selected_fields
        request,pv,choice=native[cid]
        row=next(x["native"] for x in work["cases"] if x["case_id"]==cid)
        a=next(x for x in row["actions"] if x["kind"]==kind)
        sel=dict(a["selection"],choices=work["choices"])
        manual=dict(case_id=cid,choices=work["choices"],expected_next_fingerprint=work["recovery_next_fingerprint"])
        if kind=="START_EXACT_RETAINED_REVIEW_ROUND":
            manual["batch_fingerprint"]=pv["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        assert sel==manual
        selected_fields+=len(manual)-1  # Choices attachment is shared, still required.

        if kind=="START_EXACT_RETAINED_REVIEW_ROUND":
            original_round=start_retained_review_round(request,waves[cid],pv["retained_review_plan"],a["batch"]["batch_fingerprint"],projection_at=request["as_of"])
            batch=recovery.prepare_pipeline_recovery_retained_batch(b,c,journal,prior,sel,**kw,expected_prior_fingerprint=pin)
        else:
            snapshots=[]
            for url in pv["fresh_source_urls"]:
                key=(request["origin"],request["as_of"],url)
                snapshot=dict(url=url,text=snapshot_text,text_sha256=_page_digest(snapshot_text) if snapshot_text else None,
                    error=None if snapshot_text else "Predeclared fixture unavailable")
                if key in fixture_captures:assert fixture_captures[key]==snapshot
                else:fixture_captures[key]=snapshot
                snapshots.append(fixture_captures[key])
            original_round=import_round_snapshots(request,waves[cid],choice["directives"],snapshots,
                **choice["round_options"],expected_preview_fingerprint=pv["preview_fingerprint"],captured_at=request["as_of"])
            def direct():
                return recovery.prepare_pipeline_recovery_fresh_batch(b,c,journal,prior,sel,snapshots,**kw,expected_prior_fingerprint=pin,captured_at=request["as_of"])
            if kind=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS":
                # Separate physical observation index for the workbench arm.
                # The snapshot bytes come from the same predeclared fixture
                # disposition, not from the reference's native snapshot list.
                shots=[];reused=0
                for g in work["fresh_capture_groups"]:
                    if not any(x["case_id"]==cid and x["eligible"] for x in g["consumers"]):continue
                    gid=g["group_id"]
                    shot=dict(group_id=gid,captured_at=request["as_of"],text=snapshot_text,
                        text_sha256=_page_digest(snapshot_text) if snapshot_text else None,
                        error=None if snapshot_text else "Predeclared fixture unavailable")
                    if gid in group_captures:
                        assert group_captures[gid]==shot
                        reused+=1
                    else:group_captures[gid]=shot
                    shots.append(group_captures[gid])
                def grouped():
                    return recovery.prepare_pipeline_recovery_grouped_fresh_batch(b,c,journal,prior,sel,shots,**kw,
                        expected_prior_fingerprint=pin,expected_action_worksheet_fingerprint=work["action_worksheet_fingerprint"])
                for i in range(repeats):
                    for fn,series in ((direct,native_batch_times),(grouped,grouped_batch_times)) if i%2==0 else ((grouped,grouped_batch_times),(direct,native_batch_times)):
                        t=perf_counter_ns();out=fn();series.append(perf_counter_ns()-t)
                        if fn is direct:reference=out
                        else:grouped_out=out
                batch=grouped_out["native_fresh_batch"]
                assert batch==reference and grouped_out["source_reads"]==0 and not grouped_out["execution_authorized"]
                payload=grouped_out["append_payload"]
                assert payload==dict(selection=sel,snapshots=snapshots,captured_at=request["as_of"],
                    expected_fresh_batch_fingerprint=reference["fresh_batch_fingerprint"])
                records[-1].update(grouped_batch_exact=True,grouped_capture_references=len(shots),
                    grouped_reused_observation_references=reused)
            else:
                batch=direct()
                payload=dict(selection=sel,snapshots=snapshots,captured_at=request["as_of"],
                    expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"])
        assert batch["round"]==original_round
        collection=original_round["collection"]
        notes=[dict(review_id=i["review_id"],quote=next(p["text"] for p in collection["pages"] if p["url"]==i["url"]),
            classification=label,claim="Predeclared fixture disposition",decision_effect="Keep independent review required") for i in collection["review_items"]]
        if kind=="START_EXACT_RETAINED_REVIEW_ROUND":
            done=complete(original_round,notes)
            returned=recovery.complete_pipeline_recovery_retained_batch(b,c,journal,prior,sel,notes,**kw,
                expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=batch["retained_batch_fingerprint"])
            assert done==returned["completed"]
            chain=recovery.append_pipeline_recovery_retained_completion(b,c,journal,prior,sel,notes,**kw,
                expected_prior_fingerprint=pin,expected_retained_batch_fingerprint=batch["retained_batch_fingerprint"],
                expected_retained_completion_fingerprint=returned["retained_completion_fingerprint"])
        else:
            deadline=NEW_DEADLINE if kind=="REVIEW_REUSED_SOURCE_ASSOCIATIONS" else UNTIL
            done=complete(original_round,notes,recheck_by=deadline)
            chain=recovery.append_pipeline_recovery_fresh_completion(b,c,journal,prior,notes=notes,**payload,**kw,
                expected_prior_fingerprint=pin,recheck_by=deadline)
        assert done["waves"][:-1]==waves[cid]
        reqs[cid]=done["next_request"];waves[cid]=done["waves"]
        prior=chain;pin=chain["retained_chain_fingerprint"];root=False
        replay=recovery.replay_pipeline_recovery_retained_chain(b,c,journal,chain,**kw,expected_chain_fingerprint=pin)
        assert next(x["completed"] for x in replay["completed_cases"] if x["case_id"]==cid)==done
        assert not done["execution_authorized"]
        records[-1].update(completion_case=cid,completion_kind=kind,review_associations=len(notes),
            unavailable_associations=len(collection["missing_reads"]),completion_exact=True)
    # Predeclared scenario: cached new association; retained pending original;
    # shared physical failure across two cases; later retry; exact search receipt.
    o=choices();cached=waves[CACHE][-1]["collection"]["pages"][0]["url"]
    native_choice(o,CACHE,directives=directive(CACHE,cached))
    for cid in (FRESH,SEARCH):native_choice(o,cid,directives=directive(cid,SHARED),assessment_as_of=NEW_DEADLINE)
    work,ref=project(o)
    assert work["eligible_fresh_capture_group_count"]==1 and work["avoided_duplicate_capture_requests"]==1
    finish(work,ref,CACHE,"REVIEW_REUSED_SOURCE_ASSOCIATIONS","CONTRADICTS")
    w,n=project(choices());finish(w,n,CACHE,"START_EXACT_RETAINED_REVIEW_ROUND","UNKNOWN")
    o=choices()
    for cid in (FRESH,SEARCH):native_choice(o,cid,directives=directive(cid,SHARED),assessment_as_of=NEW_DEADLINE)
    w,n=project(o);finish(w,n,FRESH,"IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS","UNKNOWN")
    o=choices();native_choice(o,SEARCH,directives=directive(SEARCH,SHARED),assessment_as_of=NEW_DEADLINE)
    w,n=project(o);finish(w,n,SEARCH,"IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS","UNKNOWN")
    o=choices();native_choice(o,FRESH,directives=directive(FRESH,SHARED),assessment_as_of=LATER)
    w,n=project(o);finish(w,n,FRESH,"IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS","PARTIAL",BODY)
    o=choices();s=native_choice(o,SEARCH,assessment_as_of=LATER);s["round_options"]["max_queries"]=2
    w,n=project(o);request,pv,_=n[SEARCH];assert pv["next_action"]=="IMPORT_EXACT_SEARCH_RESULT"
    reader=Search([dict(kind="web",url=SEARCH_URL)])
    with patch("execution_workbench_queries.datetime") as clock:
        clock.now.return_value=datetime.fromisoformat(LATER.replace("Z","+00:00"))
        result=search(pv["active_request"],pv["query_plan"],reader=reader,capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT")
    s["round_options"]["search_result"]=result
    w,n=project(o);finish(w,n,SEARCH,"IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS","UNKNOWN",BODY)
    total=lambda key:sum(row.get(key,0) for row in records)
    assert prior["event_count"]==6 and len(fixture_captures)==len(group_captures)==3
    return dict(protocol="goal5_heldout_recovery_workflow_comparison_v2",fixture_mechanisms=[CASES[i][0] for i in (1,2,3)],
        held_original_cases=1,stages=records,matched_completions=total("completion_exact"),
        exact_task_rows_across_stages=total("tasks"),original_question_rows_across_stages=total("original_questions"),
        native_preview_bytes=total("native_preview_bytes"),worksheet_bytes=total("worksheet_bytes"),
        competent_group_requests=total("competent_group_requests"),generated_group_requests=total("generated_group_requests"),
        grouped_requests_avoided_vs_separate=total("grouped_requests_avoided_vs_separate"),
        physical_fixture_observations=len(fixture_captures),grouped_batch_count=len(native_batch_times)//repeats,
        grouped_batch_exact=total("grouped_batch_exact"),grouped_distinct_observation_count=len(group_captures),
        grouped_capture_references=total("grouped_capture_references"),
        grouped_reused_observation_references=total("grouped_reused_observation_references"),
        native_median_fresh_batch_wall_ns=int(median(native_batch_times)),grouped_median_fresh_batch_wall_ns=int(median(grouped_batch_times)),
        semantic_review_associations=total("review_associations"),
        unavailable_associations=total("unavailable_associations"),selector_fields_prepopulated_across_presented_actions=presented_fields,
        selected_action_selector_fields_prepopulated=selected_fields,shared_choices_attachment_still_required=True,
        native_median_projection_wall_ns=int(median(base_times)),worksheet_median_projection_wall_ns=int(median(sheet_times)),
        native_completion_bytes=_size({cid:{"request":reqs[cid],"waves":waves[cid]} for cid in waves}),
        compact_chain_bytes=_size(prior),real_source_reads=0,actual_human_minutes=None,actual_cash=None,
        actual_superiority_proven=False,execution_authorized=False,
        limitation="Offline synthetic exact parity only. Competent baseline caches exact physical keys and retains current state; no real research speed, economic improvement, source accuracy or independently reviewed commercial outcomes proven. Group counts are per projection, not executed reads; the supplied fixture observations are deduplicated separately. Both arms have the same three physical fixture observations; grouped fanout produces and consumes exact append payloads without caller-native snapshot assembly. Batch timing includes local pinned preparation only, not caller assembly or measured human effort. Selector field counts describe deterministic address assembly, not observed human effort. Chain and native history sizes are artifact-only; replay still needs pinned original ledger, cases and journal. New synthetic scope vector and composed path inherit the existing fixture topology; not independent market validation.")

if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
