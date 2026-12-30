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

WINDOW_CASES=(
    ("Synthetic inventory reconciliation","Archive operator","Stock reconciliation","tooling"),
    ("Synthetic sensor verification","Equipment custodian","Sensor calibration","fulfillment"),
    ("Synthetic return inspection","Returns coordinator","Inspection workflow","failure_recovery"),
    ("Synthetic reservation capacity","Capacity scheduler","Reservation allocation","price"),
)

def evaluate_compatible_windows(repeats=3):
    """Separate held-out scenario: compatible distinct cutoffs, no transport."""
    if type(repeats) is not int or not 1<=repeats<=10:raise ValueError("bounded repeat count")
    from execution_workbench_retention import merge_context
    with patch("test_execution_alternative_resume_batch.CASES",WINDOW_CASES):
        b,c,v,pl,cap,review,prior,kw=checkpoint_fixture()
    journal=v["journal"];pin=prior["recovery_checkpoint_fingerprint"]
    reqs={x["case_id"]:x["request"] for x in pl["source_cases"]}
    waves={x["case_id"]:x["waves"] for x in review["cases"] if x["waves"]}
    opts=next_options(review,all_cases=True)
    shared="https://window.example/shared";a="https://window.example/a";z="https://window.example/z"
    dispositions={shared:BODY,a:"Synthetic independent auxiliary source.",z:None}
    selected=[o for o in opts if o["case_id"] in waves]
    assert len(selected)==3
    cutoff_keys=set();aware_keys=set();directives_by_case={};expected_by_case={}
    for i,o in enumerate(selected):
        cid=o["case_id"];urls=[shared,z if i==1 else a]
        t=next(x for x in merge_context(reqs[cid],waves[cid])["workbench"]["next_tasks"] if x["lever"]=="buyer")
        o.update(assessment_as_of=NEW_DEADLINE if i==0 else LATER,directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=urls)])
        request=dict(reqs[cid],as_of=o["assessment_as_of"])
        pv=preview(request,waves[cid],o["directives"],**o["round_options"])
        assert pv["next_action"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS" and set(pv["fresh_source_urls"])==set(urls)
        for url in pv["fresh_source_urls"]:
            cutoff_keys.add((request["origin"],request["as_of"],url))
            # Competent overlap-aware baseline manually uses the predeclared
            # common instant, verified by each native importer below.
            aware_keys.add((request["origin"],NEW_DEADLINE,url))
        expected_by_case[cid]=(request,pv)
        directives_by_case[cid]=deepcopy(o)
    shots=[dict(origin=origin,url=url,captured_at=at,text=dispositions[url],
        text_sha256=_page_digest(dispositions[url]) if dispositions[url] else None,
        error=None if dispositions[url] else "Predeclared unavailable fixture") for origin,at,url in sorted(aware_keys)]
    original_plan=recovery.prepare_pipeline_recovery_capture_windows(b,c,journal,prior,opts,**kw,expected_prior_fingerprint=pin)
    assert original_plan["exact_capture_group_count"]==len(cutoff_keys)==5
    assert original_plan["projected_capture_slot_count"]==len(aware_keys)==len(shots)==3
    assert len(original_plan["windows"])==1 and original_plan["windows"][0]["capture_at_most"]==NEW_DEADLINE
    question_map={x["case_id"]:x["pending_question_ids"] for x in original_plan["unplanned_cases"]+original_plan["windows"][0]["case_assignments"]}
    assert question_map=={x["case_id"]:x["pending_question_ids"] for x in review["cases"]}
    direct_times=[];window_times=[];review_ids=set();records=[]
    for o in selected:
        cid=o["case_id"];request,pv=expected_by_case[cid];choice=directives_by_case[cid]
        plan=recovery.prepare_pipeline_recovery_capture_windows(b,c,journal,prior,opts,**kw,expected_prior_fingerprint=pin)
        window=next(w for w in plan["windows"] if cid in {a["case_id"] for a in w["case_assignments"]})
        sel=dict(case_id=cid,choices=opts,expected_next_fingerprint=plan["recovery_next_fingerprint"])
        window_sel=dict(sel,window_fingerprint=window["window_fingerprint"])
        # Native reference assembles its own URLs from the current exact
        # fixture dispositions, independent of window group IDs.
        snapshots=[dict(url=url,text=dispositions[url],text_sha256=_page_digest(dispositions[url]) if dispositions[url] else None,
            error=None if dispositions[url] else "Predeclared unavailable fixture") for url in pv["fresh_source_urls"]]
        supplied=[x for x in shots if x["origin"]==window["origin"] and x["url"] in {s["url"] for s in window["source_slots"]}]
        def direct():return recovery.prepare_pipeline_recovery_fresh_batch(b,c,journal,prior,sel,snapshots,**kw,
            expected_prior_fingerprint=pin,captured_at=NEW_DEADLINE)
        def work():return recovery.prepare_pipeline_recovery_window_fresh_batch(b,c,journal,prior,window_sel,supplied,**kw,
            expected_prior_fingerprint=pin,expected_capture_window_plan_fingerprint=plan["capture_window_plan_fingerprint"])
        for i in range(repeats):
            for fn,series in ((direct,direct_times),(work,window_times)) if i%2==0 else ((work,window_times),(direct,direct_times)):
                t=perf_counter_ns();out=fn();series.append(perf_counter_ns()-t)
                if fn is direct:ref=out
                else:result=out
        assert result["grouped_batch"]["native_fresh_batch"]==ref
        payload=result["append_payload"]
        assert payload==dict(selection=sel,snapshots=snapshots,captured_at=NEW_DEADLINE,expected_fresh_batch_fingerprint=ref["fresh_batch_fingerprint"])
        ordinary=import_round_snapshots(request,waves[cid],choice["directives"],snapshots,**choice["round_options"],
            expected_preview_fingerprint=pv["preview_fingerprint"],captured_at=NEW_DEADLINE)
        assert ordinary==ref["round"]
        collection=ordinary["collection"]
        notes=[dict(review_id=i["review_id"],quote=next(s["text"] for s in collection["pages"] if s["url"]==i["url"]),
            classification="UNKNOWN",claim="Predeclared fixture disposition",decision_effect="Independent scope remains unresolved") for i in collection["review_items"]]
        ids={n["review_id"] for n in notes}
        assert not review_ids&ids;review_ids.update(ids)
        done=complete(ordinary,notes,recheck_by=UNTIL)
        prior=recovery.append_pipeline_recovery_fresh_completion(b,c,journal,prior,notes=notes,**payload,**kw,
            expected_prior_fingerprint=pin,recheck_by=UNTIL)
        pin=prior["retained_chain_fingerprint"]
        replay=recovery.replay_pipeline_recovery_retained_chain(b,c,journal,prior,**kw,expected_chain_fingerprint=pin)
        assert next(x["completed"] for x in replay["completed_cases"] if x["case_id"]==cid)==done
        assert done["waves"][:-1]==waves[cid] and not result["execution_authorized"] and result["source_reads"]==0
        records.append(dict(case_id=cid,exact=True,native_snapshot_references=len(snapshots),window_supplied_references=len(supplied),
            scoped_review_association_count=len(ids),unavailable_associations=len(collection["missing_reads"])))
        o.update(directives=[]);o.pop("assessment_as_of")
    assert prior["event_count"]==3
    return dict(protocol="goal5_heldout_compatible_capture_windows_comparison_v1",fixture_mechanisms=[x[0] for x in WINDOW_CASES[1:]],
        exact_cutoff_projected_groups=len(cutoff_keys),manual_overlap_aware_projected_slots=len(aware_keys),
        workbench_projected_slots=original_plan["projected_capture_slot_count"],
        avoided_slots_vs_exact_cutoff=len(cutoff_keys)-len(shots),avoided_slots_vs_overlap_aware=0,
        distinct_fixture_observations=len(shots),matched_completions=len(records),distinct_scoped_review_associations=len(review_ids),
        original_question_rows=sum(map(len,question_map.values())),stages=records,
        native_median_batch_wall_ns=int(median(direct_times)),compatible_median_batch_wall_ns=int(median(window_times)),
        real_source_reads=0,actual_human_minutes=None,actual_cash=None,actual_superiority_proven=False,execution_authorized=False,
        limitation="Synthetic observations only, shared exact physical instant predeclared and native validated. Five cutoff-specific planned groups versus three compatible slots; competent overlap-aware reference already uses three. No actual reads saved or measured human/commercial gain. Median local batch preparation excludes input assembly and separate planning; not total workflow time. Distinct fixture scopes inherit existing topology.")

CATALOG_CASES=(
    (
        ("Synthetic stock room reconciliation","Depot custodian","Stock verification","tooling"),
        ("Synthetic machine inspection","Asset manager","Inspection window","fulfillment"),
        ("Synthetic warranty routing","Warranty coordinator","Return routing","failure_recovery"),
        ("Synthetic room allocation","Facility scheduler","Capacity allocation","price"),
    ),
    (
        ("Synthetic batch meter reconciliation","Meter custodian","Meter evidence","tooling"),
        ("Synthetic equipment access","Equipment scheduler","Access window","fulfillment"),
        ("Synthetic reservation recovery","Travel coordinator","Reservation recovery","failure_recovery"),
        ("Synthetic dispatch capacity","Dispatch planner","Capacity allocation","price"),
    ),
)


def evaluate_catalog(repeats=3,*,reference_payloads=False):
    """Compare public per-case native workflow against the exact catalog path.

    Two synthetic scenario topologies (one shared instant vs two distinct
    instants and changed source versions); both use competent local indexing.
    """
    if type(repeats) is not int or not 1<=repeats<=10:raise ValueError("bounded repeat count")
    if type(reference_payloads) is not bool:raise ValueError("explicit boolean reference benchmark mode required")
    from execution_workbench_retention import merge_context
    results=[]
    for index,cases in enumerate(CATALOG_CASES):
        with patch("test_execution_alternative_resume_batch.CASES",cases):
            b,c,v,pl,cap,review,prior,kw=checkpoint_fixture()
        journal=v["journal"];pin=prior["recovery_checkpoint_fingerprint"]
        reqs={x["case_id"]:x["request"] for x in pl["source_cases"]}
        waves={x["case_id"]:x["waves"] for x in review["cases"] if x["waves"]}
        opts=next_options(review,all_cases=True)
        selected=[o for o in opts if o["case_id"] in waves]
        assert len(selected)==3
        shared="https://catalogbench.example/shared";extra="https://catalogbench.example/extra";missing="https://catalogbench.example/missing"
        observations={};selections=[];scoped_input=[]
        for i,o in enumerate(selected):
            cid=o["case_id"];urls=[shared,missing if i==1 else extra]
            cutoff=NEW_DEADLINE if i==0 else LATER
            at=cutoff if index else NEW_DEADLINE
            t=next(x for x in merge_context(reqs[cid],waves[cid])["workbench"]["next_tasks"] if x["lever"]=="buyer")
            o.update(assessment_as_of=cutoff,directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=urls)])
            request=dict(reqs[cid],as_of=cutoff)
            pv=preview(request,waves[cid],o["directives"],**o["round_options"])
            assert pv["next_action"]=="IMPORT_EXACT_FRESH_SOURCE_SNAPSHOTS" and set(pv["fresh_source_urls"])==set(urls)
            selections.append(dict(case_id=cid,captured_at=at))
            for url in pv["fresh_source_urls"]:
                key=(request["origin"],url,at)
                body=None if url==missing else "Synthetic source version at "+at
                if reference_payloads and body is not None:
                    # Varied short/large payloads and exact version text; both
                    # arms consume the same deterministic observation index.
                    if url==shared:body+=(" Synthetic source context with distinct captured version."*(120 if at==NEW_DEADLINE else 180))
                    elif index:body+=" Additional synthetic detail."*60
                shot=dict(origin=key[0],url=url,captured_at=at,text=body,text_sha256=_page_digest(body) if body else None,
                    error=None if body else "Predeclared unavailable fixture")
                if key in observations:assert observations[key]==shot
                observations[key]=shot;scoped_input.append(shot)
        if index:selections.reverse()  # Different explicit case ordering.
        obs=list(observations.values())
        # Both arms use a distinct immutable observation index. Native input
        # arrays are assembled from it rather than re-reading any fixture.
        def native_next(prior_,pin_,choices):
            if prior_.get("retained_chain_fingerprint"):
                return recovery.prepare_pipeline_recovery_retained_next(b,c,journal,prior_,choices,**kw,expected_chain_fingerprint=pin_)
            return recovery.prepare_pipeline_recovery_next(b,c,journal,prior_,choices,**kw,expected_recovery_checkpoint_fingerprint=pin_)
        def native_batch(prior_,pin_,choices,selection,view=None):
            if view is None:view=native_next(prior_,pin_,choices)
            row=next(x["preview"] for x in view["cases"] if x["case_id"]==selection["case_id"])
            snapshots=[{k:observations[(row["active_request"]["origin"],url,selection["captured_at"])][k] for k in ("url","text","text_sha256","error")}
                for url in row["fresh_source_urls"]]
            sel=dict(case_id=selection["case_id"],choices=choices,expected_next_fingerprint=view["recovery_next_fingerprint"])
            return recovery.prepare_pipeline_recovery_fresh_batch(b,c,journal,prior_,sel,snapshots,**kw,
                expected_prior_fingerprint=pin_,captured_at=selection["captured_at"]),sel,snapshots
        def native_prepare():
            view=native_next(prior,pin,opts)
            return [native_batch(prior,pin,opts,s,view) for s in selections]
        def catalog_prepare():
            return recovery.prepare_pipeline_recovery_catalog_batches(b,c,journal,prior,opts,selections,obs,**kw,expected_prior_fingerprint=pin)
        native_prepared=native_prepare();native_review=[x[0] for x in native_prepared];catalog_review=catalog_prepare()
        assert [x["round"] for x in native_review]==[x["round"] for x in catalog_review["review_batches"]]
        completions=[];review_ids=set()
        for selection,batch in zip(selections,native_review,strict=True):
            collection=batch["round"]["collection"]
            notes=[dict(review_id=i["review_id"],quote=next(s["text"] for s in collection["pages"] if s["url"]==i["url"])[:120],
                classification="UNKNOWN",claim="Predeclared fixture disposition",decision_effect="Remain unresolved") for i in collection["review_items"]]
            ids={n["review_id"] for n in notes};assert not ids&review_ids;review_ids.update(ids)
            completions.append(dict(case_id=selection["case_id"],expected_round_fingerprint=batch["round"]["round_fingerprint"],
                notes=notes,recheck_by=UNTIL,separate_deadlines=False))
        compact=recovery.prepare_pipeline_recovery_compact_catalog_review(b,c,journal,prior,opts,selections,obs,**kw,expected_prior_fingerprint=pin)
        expanded=recovery.expand_pipeline_recovery_compact_catalog_review(b,c,journal,prior,compact,**kw,
            expected_prior_fingerprint=pin,expected_compact_catalog_review_fingerprint=compact["compact_catalog_review_fingerprint"])
        assert expanded==catalog_review and _size(compact)<_size(catalog_review)
        references=recovery.prepare_pipeline_recovery_compact_catalog_review(b,c,journal,prior,opts,selections,obs,**kw,
            expected_prior_fingerprint=pin,reference_fresh_bodies=True)
        ref_pin=references["compact_catalog_review_fingerprint"]
        ref_expanded=recovery.expand_pipeline_recovery_compact_catalog_review(b,c,journal,prior,references,**kw,
            expected_prior_fingerprint=pin,expected_compact_catalog_review_fingerprint=ref_pin)
        hydrated=[recovery.materialize_catalog_review_current_case(references,x["case_id"],expected_compact_catalog_review_fingerprint=ref_pin)["current_round_projection"] for x in references["review_batches"]]
        assert ref_expanded==catalog_review and hydrated==[x["current_round_projection"] for x in compact["review_batches"]]
        expected_refs=(3 if not index else 5) if reference_payloads else 0
        assert references["current_body_reference_count"]==expected_refs
        if reference_payloads:assert _size(references)<_size(compact)
        cp=catalog_review["catalog_plan"]
        def native_append():
            head=prior;head_pin=pin;choices=opts
            for i,(selection,completion) in enumerate(zip(selections,completions,strict=True)):
                batch,sel,snapshots=native_prepared[0] if i==0 else native_batch(head,head_pin,choices,selection)
                assert batch["round"]["round_fingerprint"]==completion["expected_round_fingerprint"]
                head=recovery.append_pipeline_recovery_fresh_completion(b,c,journal,head,sel,snapshots,completion["notes"],**kw,
                    expected_prior_fingerprint=head_pin,captured_at=selection["captured_at"],expected_fresh_batch_fingerprint=batch["fresh_batch_fingerprint"],
                    recheck_by=completion["recheck_by"],separate_deadlines=completion["separate_deadlines"])
                head_pin=head["retained_chain_fingerprint"];choices=[o for o in choices if o["case_id"]!=selection["case_id"]]
            return head
        def catalog_append():
            return recovery.append_pipeline_recovery_catalog_completions(b,c,journal,prior,cp,completions,**kw,
                expected_prior_fingerprint=pin,expected_catalog_plan_fingerprint=cp["catalog_plan_fingerprint"])
        functions=(native_prepare,catalog_prepare,native_append,catalog_append)
        timings={fn.__name__:[] for fn in functions};outputs={}
        for i in range(repeats):
            for fn in functions if i%2==0 else (catalog_prepare,native_prepare,catalog_append,native_append):
                t=perf_counter_ns();result=fn();timings[fn.__name__].append(perf_counter_ns()-t);outputs[fn.__name__]=result
        assert outputs["native_prepare"]==native_prepared and outputs["catalog_prepare"]==catalog_review
        chain=outputs["native_append"];returned=outputs["catalog_append"]
        assert chain==returned["chain"] and chain["event_count"]==3
        replay=recovery.replay_pipeline_recovery_retained_chain(b,c,journal,chain,**kw,expected_chain_fingerprint=chain["retained_chain_fingerprint"])
        assert len(replay["completed_cases"])==3 and not returned["execution_authorized"]
        counts={}
        for fn in functions:
            with patch.object(recovery,"_replay_checkpoint",wraps=recovery._replay_checkpoint) as restore,patch.object(recovery,"_native_next_from_replay",wraps=recovery._native_next_from_replay) as next_view:
                assert fn()==outputs[fn.__name__]
            counts[fn.__name__]=dict(restores=restore.call_count,native_next_views=next_view.call_count)
        results.append(dict(scenario="SHARED_INSTANT" if not index else "DISTINCT_INSTANTS",fixture_mechanisms=[x[0] for x in cases[1:]],
            original_questions=sum(len(x["pending_question_ids"]) for x in cp["case_actions"]),matched_native_rounds=3,matched_completed_cases=3,
            distinct_scoped_review_associations=len(review_ids),distinct_assertions=len(obs),scoped_assertion_references=len(scoped_input),
            catalog_assertion_bytes=_size(obs),separate_scoped_assertion_bytes=_size(scoped_input),
            native_review_artifact_bytes=_size(native_review),catalog_review_artifact_bytes=_size(catalog_review),
            compact_review_artifact_bytes=_size(compact),compact_review_exact_reconstruction=expanded==catalog_review,
            referenced_review_artifact_bytes=_size(references),current_body_reference_count=references["current_body_reference_count"],
            referenced_review_exact_reconstruction=ref_expanded==catalog_review,materialized_current_case_count=len(hydrated),
            native_final_chain_bytes=_size(chain),catalog_final_chain_bytes=_size(returned["chain"]),
            fresh_unavailable_count=returned["fresh_unavailable_count"],call_counts=counts,
            median_wall_ns={k:int(median(v)) for k,v in timings.items()}))
    assert all(x["original_questions"]==20 and x["matched_completed_cases"]==3 for x in results)
    return dict(protocol="goal5_heldout_observation_catalog_comparison_v1",reference_payloads=reference_payloads,scenarios=results,
        matched_native_rounds=sum(x["matched_native_rounds"] for x in results),
        matched_completed_cases=sum(x["matched_completed_cases"] for x in results),
        real_source_reads=0,actual_human_minutes=None,actual_cash=None,actual_superiority_proven=False,execution_authorized=False,
        limitation="Offline synthetic scopes with inherited fixture topology. Both native and catalog arms index the same distinct physical assertions; counts describe serialized references and local CPU, not external acquisitions avoided. Byte sizes are specified artifacts only, not total storage or actual human work. Compact review uses exact retained input separately; reconstruction is checked independently of timing. Separate native baseline uses supported pinned public APIs, not a claim against all possible private optimizations. Timings include local preparation, native replay and append, exclude fixture creation, note generation and external work; counts collected separately. No economic or independent authentication claim.")



def evaluate_catalog_materialization(repeats=5,*,window_planning=False,checkpoint_updates=False,root_completion=False):
    """Exact selected current projection, repeated public single vs one invocation."""
    if type(repeats) is not int or not 1<=repeats<=10:raise ValueError("bounded repeat count")
    from execution_workbench_sources import review as native_review
    # The larger synthetic population includes separate mechanism scopes; use
    # a controlled repeating UNKNOWN note instead of the original four-case
    # fixture helper's fixed four-entry classification array.
    scaled=(*CATALOG_CASES[0],*CATALOG_CASES[1][1:],
        ("Synthetic equipment allocation","Synthetic workshop operator","Scoped shared tool access","tooling"),
        ("Synthetic record reconciliation","Synthetic records reviewer","Scoped record review","trust"))
    def scaled_notes(population):
        rows=[]
        for c in population["cases"]:
            col=c["collection"]
            if not col or not col["review_items"]:continue
            row=col["review_items"][0]
            rows.append(dict(case_id=c["case_id"],notes=[dict(review_id=row["review_id"],quote="Synthetic operator terms.",
                classification="UNKNOWN",claim="Fixture context",decision_effect="Remain unresolved")],recheck_by=NEW_DEADLINE))
        return rows
    reports=[]
    for scale,scopes in enumerate((CATALOG_CASES[0],scaled)):
        with patch("test_execution_alternative_resume_batch.CASES",scopes),patch("test_execution_pipeline_recovery.submissions",scaled_notes):
            b,c,v,pl,cap,review,prior,kw=checkpoint_fixture()
        journal=v["journal"];pin=prior["recovery_checkpoint_fingerprint"]
        opts=next_options(review,all_cases=True);selections=[];observations={}
        shared="https://materialize.example/shared";missing="https://materialize.example/unavailable"
        for o in opts:
            row=next(x for x in review["cases"] if x["case_id"]==o["case_id"])
            if not row["waves"]:continue
            i=len(selections);at=NEW_DEADLINE if i%2==0 else LATER
            t=next(x for x in row["merged"]["workbench"]["next_tasks"] if x["lever"]=="buyer")
            urls=[shared,missing] if i==1 else [shared]
            o.update(assessment_as_of=at,directives=[dict(task_id=t["task_id"],alternative=(t["alternatives"] or [None])[0],urls=urls)])
            selections.append(dict(case_id=o["case_id"],captured_at=at))
            for url in urls:
                text=None if url==missing else ("Synthetic exact version at "+at+". ")+("Synthetic source context. "*(2500 if scale else 240))
                shot=dict(origin="FIXTURE",url=url,captured_at=at,text=text,text_sha256=_page_digest(text) if text else None,
                    error=None if text else "Synthetic unavailable")
                key=(url,at)
                if key in observations:assert observations[key]==shot
                observations[key]=shot
        selections.reverse()
        compact=recovery.prepare_pipeline_recovery_compact_catalog_review(b,c,journal,prior,opts,selections,list(observations.values()),**kw,
            expected_prior_fingerprint=pin,reference_fresh_bodies=True)
        compact_pin=compact["compact_catalog_review_fingerprint"]
        choices=[s["case_id"] for s in selections]
        # Scaled case explicitly leaves one case unrequested, not completed.
        if scale and not root_completion:choices.pop(1)
        if root_completion:
            from execution_workbench_review_recovery_checkpoint import _assemble,_verify_checkpoint
            from execution_workbench_round import complete_window_review_round,complete as native_complete
            from execution_workbench_review_recovery_completion import _receipt
            planned=recovery.plan_catalog_current_review_windows(compact,[dict(case_id=cid,start_window=0,max_windows=1) for cid in choices],
                expected_compact_catalog_review_fingerprint=compact_pin,max_chars=512,overlap_chars=64)
            updates=[]
            for i,row in enumerate(planned["case_worksheets"]):
                ws=row["worksheet"];w=ws["windows"][0];rid=w["review_ids"][0];quote=w["text"][:40]
                record=dict(window_index=w["index"],window_id=w["window_id"],review_id=rid,disposition="OBSERVED",reason="Synthetic source context",
                    observations=[dict(start=w["start"],end=w["start"]+len(quote),quote=quote,classification="CONTRADICTS" if i%3==1 else "UNKNOWN",
                        claim="Synthetic bounded observation",decision_effect="Remains unresolved")])
                updates.append(dict(operation="START",case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],
                    options=dict(expected_fingerprint=ws["collection_fingerprint"],max_chars=512,overlap_chars=64,max_next_windows=1,max_transient_attempts=2),
                    batch=dict(results=[record],failure_attempts=[],context_resolutions=[])))
            checkpoints=recovery.update_catalog_current_window_checkpoints(compact,updates,expected_compact_catalog_review_fingerprint=compact_pin)
            completions=[]
            for i,case in enumerate(checkpoints["case_checkpoints"]):
                obs=case["native_checkpoint"]["recovery"]["canonical_progress"]["observations"][0]
                completions.append(dict(case_id=case["case_id"],expected_round_fingerprint=case["expected_round_fingerprint"],case_window_checkpoint=case,
                    expected_case_window_checkpoint_fingerprint=case["case_window_checkpoint_fingerprint"],
                    selections=[dict(review_id=obs["review_id"],observation_id=obs["observation_id"])],recheck_by="2026-12-30T00:00:00Z",separate_deadlines=i%2==0))
            def two_stage():
                full=recovery.expand_pipeline_recovery_compact_catalog_review(b,c,journal,prior,compact,**kw,expected_prior_fingerprint=pin,
                    expected_compact_catalog_review_fingerprint=compact_pin)
                notes=[];receipts=[]
                for row,selection in zip(full["review_batches"],completions,strict=True):
                    rnd=row["round"];native=selection["case_window_checkpoint"]["native_checkpoint"]
                    native=_verify_checkpoint(rnd["active_request"],rnd["directives"],rnd["collection"],native,native["checkpoint_fingerprint"])
                    delta,_=_assemble(native["batches"]);options=native["options"];progress=native["recovery"]["canonical_progress"]
                    done=complete_window_review_round(rnd,delta["results"],selection["selections"],expected_round_fingerprint=row["expected_round_fingerprint"],
                        expected_progress_fingerprint=progress["progress_fingerprint"],max_chars=options["max_chars"],overlap_chars=options["overlap_chars"],
                        max_next_windows=options["max_next_windows"],context_resolutions=delta["context_resolutions"],
                        recheck_by=selection["recheck_by"],separate_deadlines=selection["separate_deadlines"])
                    rec=done["window_review_receipt"];receipts.append((rec,_receipt(native,rnd,rec)))
                    notes.append(dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],notes=rec["notes"],
                        recheck_by=selection["recheck_by"],separate_deadlines=selection["separate_deadlines"]))
                ordinary=recovery.append_pipeline_recovery_catalog_completions(b,c,journal,prior,full["catalog_plan"],notes,**kw,expected_prior_fingerprint=pin,
                    expected_catalog_plan_fingerprint=full["catalog_plan"]["catalog_plan_fingerprint"])
                return ordinary,receipts,_size(full)
            def direct():
                return recovery.append_pipeline_recovery_catalog_window_completions(b,c,journal,prior,compact,completions,**kw,
                    expected_prior_fingerprint=pin,expected_compact_catalog_review_fingerprint=compact_pin)
            expected=two_stage();actual=direct()
            assert expected[0]==actual["catalog_completion"]
            assert expected[1]==[(x["window_review_receipt"],x["window_recovery_receipt"]) for x in actual["window_companions"]]
            counts={};stats={"two_stage":[],"direct":[]}
            for i in range(repeats):
                for fn in (two_stage,direct) if i%2==0 else (direct,two_stage):
                    t=perf_counter_ns();value=fn();stats[fn.__name__].append(perf_counter_ns()-t)
                    assert value==(expected if fn is two_stage else actual)
            for fn in (two_stage,direct):
                with patch.object(recovery,"_fresh_prior",wraps=recovery._fresh_prior) as restores,patch.object(recovery,"_native_next_from_replay",wraps=recovery._native_next_from_replay) as views,patch("execution_workbench_round.complete",wraps=native_complete) as completes:
                    assert fn()==(expected if fn is two_stage else actual)
                counts[fn.__name__]=dict(root_restores=restores.call_count,native_next_views=views.call_count,native_completions=completes.call_count)
            n=len(choices)
            assert counts["two_stage"]==dict(root_restores=2,native_next_views=n+1,native_completions=2*n)
            assert counts["direct"]==dict(root_restores=1,native_next_views=n,native_completions=n)
            reports.append(dict(scenario="SMALL_MIXED" if not scale else "SCALED_MIXED",exact_ordinary_events=n,exact_native_window_companions=n,
                known_contrary_notes=sum(x["window_review_receipt"]["notes"][0]["classification"]=="CONTRADICTS" for x in actual["window_companions"]),
                unknown_notes=sum(x["window_review_receipt"]["notes"][0]["classification"]=="UNKNOWN" for x in actual["window_companions"]),
                baseline_expanded_intermediate_bytes=expected[2],ordinary_catalog_completion_bytes=_size(expected[0]),native_window_receipt_pairs_bytes=_size(expected[1]),
                direct_catalog_completion_with_companions_bytes=_size(actual),call_counts=counts,
                median_wall_ns={k:int(median(t)) for k,t in stats.items()}))
            continue
        if checkpoint_updates:
            from execution_workbench_review_recovery_checkpoint import start_window_recovery_checkpoint,append_window_recovery_checkpoint
            from test_execution_workbench_review_recovery import result,failure
            planned=recovery.plan_catalog_current_review_windows(compact,[dict(case_id=cid,start_window=0,max_windows=2) for cid in choices],
                expected_compact_catalog_review_fingerprint=compact_pin,max_chars=512,overlap_chars=64)
            rows=planned["case_worksheets"]
            initial=[]
            for i,row in enumerate(rows):
                cid=row["case_id"];ws=row["worksheet"];w=ws["windows"][0];rid=w["review_ids"][0]
                delta=dict(results=[],failure_attempts=[],context_resolutions=[])
                if i%2==0:delta["failure_attempts"]=[failure(w,[rid],cid,"TRANSIENT_TRANSPORT")]
                else:delta["results"]=[result(w,rid,"NEEDS_CONTEXT")]
                initial.append(dict(operation="START",case_id=cid,expected_round_fingerprint=row["expected_round_fingerprint"],
                    options=dict(expected_fingerprint=ws["collection_fingerprint"],max_chars=512,overlap_chars=64,max_next_windows=2,max_transient_attempts=2),
                    batch=delta))
            # Retain a previously started exact checkpoint for alternating cases.
            previous=recovery.update_catalog_current_window_checkpoints(compact,initial[::2],expected_compact_catalog_review_fingerprint=compact_pin)
            old={x["case_id"]:x for x in previous["case_checkpoints"]}
            updates=[]
            for row,opt in zip(rows,initial,strict=True):
                cid=row["case_id"]
                if cid not in old:updates.append(opt);continue
                prior=old[cid];w=row["worksheet"]["windows"][0];rid=w["review_ids"][0]
                delta=dict(results=[result(w,rid)],failure_attempts=[],context_resolutions=[])
                updates.append(dict(operation="APPEND",case_id=cid,expected_round_fingerprint=row["expected_round_fingerprint"],
                    prior_case_checkpoint=prior,expected_case_window_checkpoint_fingerprint=prior["case_window_checkpoint_fingerprint"],batch=delta))
            def two_stage():
                batch=recovery.materialize_catalog_review_current_cases(compact,choices,expected_compact_catalog_review_fingerprint=compact_pin)
                natives=[]
                for row,opt in zip(batch["cases"],updates,strict=True):
                    q=row["current_round_projection"];args=(q["active_request"],q["directives"],q["collection"])
                    if opt["operation"]=="START":
                        native=start_window_recovery_checkpoint(*args,options=opt["options"],batch=opt["batch"])
                    else:
                        prior=opt["prior_case_checkpoint"]["native_checkpoint"]
                        native=append_window_recovery_checkpoint(*args,checkpoint=prior,expected_checkpoint_fingerprint=prior["checkpoint_fingerprint"],batch=opt["batch"])
                    natives.append(native)
                return natives
            def direct():
                return recovery.update_catalog_current_window_checkpoints(compact,updates,expected_compact_catalog_review_fingerprint=compact_pin)
            expected=two_stage();actual=direct()
            assert expected==[x["native_checkpoint"] for x in actual["case_checkpoints"]] and actual["selected_case_ids"]==choices
            counts={};stats={"two_stage":[],"direct":[]}
            for i in range(repeats):
                for fn in (two_stage,direct) if i%2==0 else (direct,two_stage):
                    t=perf_counter_ns();value=fn();stats[fn.__name__].append(perf_counter_ns()-t)
                    assert value==(expected if fn is two_stage else actual)
            for fn in (two_stage,direct):
                with patch.object(recovery,"_current_catalog_context",wraps=recovery._current_catalog_context) as ctx,patch("execution_workbench_sources.review",wraps=native_review) as routes:
                    assert fn()==(expected if fn is two_stage else actual)
                counts[fn.__name__]=dict(catalog_context_checks=ctx.call_count,native_route_checks=routes.call_count)
            n=len(choices);appends=len(old);starts=n-appends
            assert counts["two_stage"]==dict(catalog_context_checks=1,native_route_checks=n+starts+2*appends)
            assert counts["direct"]==dict(catalog_context_checks=1,native_route_checks=starts+2*appends)
            hydrated=recovery.materialize_catalog_review_current_cases(compact,choices,expected_compact_catalog_review_fingerprint=compact_pin)
            progresses=[x["recovery"]["canonical_progress"] for x in expected]
            reports.append(dict(scenario="SMALL_MIXED" if not scale else "SCALED_MIXED",exact_native_checkpoints=n,started_cases=starts,
                appended_cases=appends,unrequested_case_count=len(actual["unrequested_case_ids"]),
                retained_raw_batches=sum(x["metrics"]["batches"] for x in expected),
                recorded_associations=sum(p["metrics"]["recorded_associations"] for p in progresses),
                unseen_associations=sum(p["metrics"]["unseen_associations"] for p in progresses),
                context_hold_associations=sum(p["metrics"]["context_hold_associations"] for p in progresses),
                retained_unique_failed_attempts=sum(x["recovery"]["metrics"]["unique_failed_attempts"] for x in expected),
                failed_with_recorded_associations=sum(x["recovery"]["metrics"]["failed_with_recorded_associations"] for x in expected),
                missing_reads=sum(len(p["missing_reads"]) for p in progresses),unassigned_tasks=sum(len(p["unassigned_pending_tasks"]) for p in progresses),
                baseline_intermediate_projection_bytes=_size(hydrated),baseline_native_checkpoint_bytes=_size(expected),
                direct_checkpoint_envelope_bytes=_size(actual),call_counts=counts,median_wall_ns={k:int(median(t)) for k,t in stats.items()}))
            continue
        if window_planning:
            from execution_workbench_sources import plan_review_windows
            windows=[dict(case_id=cid,start_window=i%2,max_windows=2) for i,cid in enumerate(choices)]
            def two_stage():
                batch=recovery.materialize_catalog_review_current_cases(compact,choices,expected_compact_catalog_review_fingerprint=compact_pin)
                rows=[]
                for row,selection in zip(batch["cases"],windows,strict=True):
                    q=row["current_round_projection"];col=q["collection"]
                    worksheet=plan_review_windows(q["active_request"],q["directives"],col,expected_fingerprint=col["collection_fingerprint"],
                        max_chars=512,overlap_chars=64,start_window=selection["start_window"],max_windows=selection["max_windows"])
                    rows.append(dict(case_id=row["case_id"],expected_round_fingerprint=row["expected_round_fingerprint"],
                        prior_waves_reference=row["prior_waves_reference"],worksheet=worksheet))
                return rows
            def direct():
                return recovery.plan_catalog_current_review_windows(compact,windows,expected_compact_catalog_review_fingerprint=compact_pin,
                    max_chars=512,overlap_chars=64)
            expected=two_stage();actual=direct()
            assert expected==actual["case_worksheets"] and actual["selected_case_ids"]==choices
            counts={};stats={"two_stage":[],"direct":[]}
            for i in range(repeats):
                for fn in (two_stage,direct) if i%2==0 else (direct,two_stage):
                    t=perf_counter_ns();result=fn();stats[fn.__name__].append(perf_counter_ns()-t)
                    assert result==(expected if fn is two_stage else actual)
            for fn in (two_stage,direct):
                with patch.object(recovery,"_current_catalog_context",wraps=recovery._current_catalog_context) as ctx,patch("execution_workbench_sources.review",wraps=native_review) as routes:
                    assert fn()==(expected if fn is two_stage else actual)
                counts[fn.__name__]=dict(catalog_context_checks=ctx.call_count,native_route_checks=routes.call_count)
            n=len(choices)
            assert counts["two_stage"]==dict(catalog_context_checks=1,native_route_checks=2*n)
            assert counts["direct"]==dict(catalog_context_checks=1,native_route_checks=n)
            hydrated=recovery.materialize_catalog_review_current_cases(compact,choices,expected_compact_catalog_review_fingerprint=compact_pin)
            worksheets=[row["worksheet"] for row in expected]
            reports.append(dict(scenario="SMALL_MIXED" if not scale else "SCALED_MIXED",
                exact_native_worksheets=n,returned_window_count=actual["returned_window_count"],
                unrequested_case_count=len(actual["unrequested_case_ids"]),
                omitted_windows=sum(w["omitted_after"]+w["omitted_before"] for w in worksheets),
                unreviewed_associations=sum(len(w["unreviewed"]) for w in worksheets),
                missing_reads=sum(len(w["missing_reads"]) for w in worksheets),
                unassigned_tasks=sum(len(w["unassigned_pending_tasks"]) for w in worksheets),
                baseline_intermediate_projection_bytes=_size(hydrated),baseline_worksheet_bytes=_size(expected),
                direct_worksheet_envelope_bytes=_size(actual),call_counts=counts,
                median_wall_ns={k:int(median(t)) for k,t in stats.items()}))
            continue
        def single():
            return [recovery.materialize_catalog_review_current_case(compact,cid,expected_compact_catalog_review_fingerprint=compact_pin) for cid in choices]
        def batch():
            return recovery.materialize_catalog_review_current_cases(compact,choices,expected_compact_catalog_review_fingerprint=compact_pin)
        a=single();z=batch();assert a==z["cases"] and z["selected_case_ids"]==choices
        assert z["unrequested_case_ids"]==[s["case_id"] for s in selections if s["case_id"] not in choices]
        stats={"single":[],"batch":[]}
        for i in range(repeats):
            for fn in (single,batch) if i%2==0 else (batch,single):
                t=perf_counter_ns();result=fn();stats[fn.__name__].append(perf_counter_ns()-t)
                assert result==(a if fn is single else z)
        counts={}
        for fn in (single,batch):
            with patch.object(recovery,"_require_compact_catalog_pin",wraps=recovery._require_compact_catalog_pin) as pinner,patch.object(recovery,"_catalog_observations",wraps=recovery._catalog_observations) as cat,patch("execution_workbench_sources.review",wraps=native_review) as routes:
                assert fn()==(a if fn is single else z)
            counts[fn.__name__]=dict(compact_pin_checks=pinner.call_count,catalog_checks=cat.call_count,native_current_route_checks=routes.call_count)
        assert counts["single"]==dict(compact_pin_checks=len(choices),catalog_checks=len(choices),native_current_route_checks=len(choices))
        assert counts["batch"]==dict(compact_pin_checks=1,catalog_checks=1,native_current_route_checks=len(choices))
        reports.append(dict(scenario="SMALL_MIXED" if not scale else "SCALED_MIXED",catalog_selected_cases=len(selections),
            explicitly_materialized_cases=len(choices),unrequested_case_count=len(z["unrequested_case_ids"]),exact_individual_projection_count=len(a),
            current_body_reference_count=compact["current_body_reference_count"],distinct_observation_count=len(observations),
            catalog_fixture_bytes=_size(compact),single_artifact_bytes=_size(a),batch_artifact_bytes=_size(z),call_counts=counts,
            median_wall_ns={k:int(median(t)) for k,t in stats.items()}))
    if root_completion:
        return dict(protocol="goal5_heldout_catalog_original_window_completion_comparison_v1",scenarios=reports,
            real_source_reads=0,actual_human_minutes=None,actual_cash=None,actual_superiority_proven=False,execution_authorized=False,
            limitation="Synthetic exact full-root window selection, ordinary native event chain and auxiliary receipt parity against competent separate expand, native completion and ordinary append. Local timing and deterministic operation counts only; no independent source/claim authentication, human or cash gain.")
    if checkpoint_updates:
        return dict(protocol="goal5_heldout_catalog_current_window_checkpoint_comparison_v1",scenarios=reports,
            real_source_reads=0,actual_human_minutes=None,actual_cash=None,actual_superiority_proven=False,execution_authorized=False,
            limitation="Synthetic native START/APPEND checkpoint parity against competent materialize-then-native checkpointing. Both retain prior raw history and validate native scope/progress; direct avoids intermediate projection and redundant current routing. No live provider, original full-root replay, human or commercial gain.")
    if window_planning:
        return dict(protocol="goal5_heldout_catalog_current_review_windows_comparison_v1",scenarios=reports,
            real_source_reads=0,actual_human_minutes=None,actual_cash=None,actual_superiority_proven=False,execution_authorized=False,
            limitation="Synthetic exact native bounded worksheet parity against competent two-stage batch materialization then native planning. Direct output omits the intermediate complete current round projection, not unknowns or omitted window counts. Local wall time and serialized artifact sizes only, no source acquisition, token, human or commercial gains.")
    return dict(protocol="goal5_heldout_catalog_current_materialization_comparison_v1",scenarios=reports,
        real_source_reads=0,actual_human_minutes=None,actual_cash=None,actual_superiority_proven=False,execution_authorized=False,
        limitation="Synthetic local current projections, exact per-case native collection checks in both arms; no source access, semantic notes or full original root replay. Timings include only caller-pinned local materialization, not source acquisition, fixture preparation, human review or commercial outcomes.")


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--compatible-windows",action="store_true")
    mode.add_argument("--catalog",action="store_true")
    mode.add_argument("--catalog-references",action="store_true")
    mode.add_argument("--catalog-materialization",action="store_true")
    mode.add_argument("--catalog-current-windows",action="store_true")
    mode.add_argument("--catalog-window-checkpoints",action="store_true")
    mode.add_argument("--catalog-window-completion",action="store_true")
    args=p.parse_args()
    print(json.dumps(evaluate_catalog_materialization(root_completion=True) if args.catalog_window_completion else evaluate_catalog_materialization(checkpoint_updates=True) if args.catalog_window_checkpoints else evaluate_catalog_materialization(window_planning=True) if args.catalog_current_windows else evaluate_catalog_materialization() if args.catalog_materialization else evaluate_catalog(reference_payloads=args.catalog_references) if args.catalog or args.catalog_references else evaluate_compatible_windows() if args.compatible_windows else evaluate(),sort_keys=True,indent=2))
