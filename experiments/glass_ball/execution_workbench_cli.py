"""Offline exact-input interface for Goal 5's general-purpose workbench.

All commands read and write local evidence artifacts only. The source import
command receives caller-supplied text snapshots, not live retrieval or source
admission. Live public reading, when separately scoped, uses the callable
execution_workbench_sources.collect with the existing G1 public reader.
"""
import argparse
import json
import os
import stat
from pathlib import Path

from execution_intelligence import _exact_json, _publish_private_receipt
from execution_workbench import _fields, build
from execution_workbench_scope_adjudication import (prepare_scope_adjudication,prepare_scope_research_round,
    preview_scope_research_search_receipt,capture_scope_research_search,start_scope_research_round,complete_scope_research_round)
from execution_workbench_decisions import challenge, map_criterion_context, map_parent_counterevidence_context, prepare_pending_decision_recovery, start_pending_decision_fresh_round
from execution_workbench_numeric import compare, extract_numeric_observations
from execution_workbench_priority_value import prioritize
from execution_workbench_priority_round import prepare_priority, start_priority, prepare_literal_priority, start_literal_priority
from execution_workbench_gb1 import prepare as prepare_gb1, route as route_gb1, prepare_checks, start_gb1_checks
from execution_workbench_gb1_resolution import prepare_resolution, start_resolution_checks, complete_resolution_checks, index_resolution_completions
from execution_workbench_gb1_recovery import prepare_recovery_manifest
from execution_workbench_gb1_work_events import prepare_work_event_recovery_manifest
from execution_workbench_gb1_held_work import prepare_held_work, start_held_work, complete_held_work
from execution_workbench_gb1_held_payer import prepare_held_payer
from execution_workbench_gb1_whole_challenge import prepare_whole_challenge,prepare_whole_alternative_checks
from execution_workbench_cohort import design as design_cohort, compare as compare_cohort
from execution_workbench_allocation import prepare as prepare_matched_allocation, reveal as reveal_matched_allocation, review_recorded_assignment
from execution_workbench_exposure import review as review_matched_exposure
from execution_workbench_partial_outcomes import review as review_partial_cohort_outcomes, review_completion_transition
from execution_workbench_g3 import prepare_g3_cohort_review, review_g3_money_exports, review_g3_cohort_records, review_g3_journey_exports, review_g3_cohort_evidence
from execution_workbench_retention import merge_context
from execution_workbench_archive import pack,unpack,append,recover_rounds,complete_and_archive
from execution_workbench_automation import (prepare as prepare_automation, rehearse as rehearse_automation,
    prepare_fixture_resolution, prepare_persisted_fixture_resolution, rehearse_persisted as rehearse_automation_persisted,
    inspect_persisted as inspect_automation_persisted, verify_persisted_transition,
    prepare_fixture_conflict_review,prepare_persisted_fixture_conflict_review,
    prepare_fixture_exhaustion_review,prepare_persisted_fixture_exhaustion_review,
    prepare_fixture_attempts,prepare_persisted_fixture_attempts,append_prepared_fixture_attempts,verify_prepared_fixture_attempts)
from execution_workbench_tools import prepare_tool_choice, start_tool_choice, map_tool_choice_context, map_tool_choice_parent_counterevidence_context, compare_tool_terms, compare_tool_terms_compact, start_tool_choice_compact, expand_tool_receipt
from execution_workbench_measurement import prepare_local_fixture, compare_local_fixture, review_local_fixture
from execution_workbench_cache import plan_reuse, _collect_from_plan, collect_retained_version, plan_retained_reviews
from execution_workbench_sources import prepare, collect, review, ingest_context, SnapshotReader, ExactRoundSnapshotReader
from execution_workbench_queries import ExactRoundSearchSnapshotReader
from execution_workbench_queries import plan as plan_queries, search as search_queries, route as route_leads, route_coverage, route_bounded_coverage, route_bounded_complete_coverage, route_refined_complete_coverage, route_exchange_complete_coverage, route_residual_coverage, suggest_anchors, suggest_anchor_components, apply_anchor_review
from execution_workbench_round import start as start_round, complete as complete_round, preview as preview_round, start_retained_review_round, SearchReceiptPending
from execution_workbench_query_progress import prepare_query_progress, start_query_progress, capture_query_progress_search
from execution_workbench_continuation import plan_continuation, plan_multi_continuation, prepare_continuation_round, start_continuation_round, prepare_multi_continuation_round, start_multi_continuation_round, start_continuation_retained_review_round, start_multi_continuation_retained_review_round


AUTOMATION_JOURNAL_COMMANDS=("initialize_automation_journal","append_automation_journal","inspect_automation_journal")


def dispatch(envelope):
    if not isinstance(envelope, dict):
        raise ValueError("expected exact command envelope")
    op = envelope.get("operation")
    if op=="update_catalog_current_window_checkpoints":
        from execution_pipeline_recovery import update_catalog_current_window_checkpoints
        _fields(envelope,("operation","compact_review","case_updates","expected_compact_catalog_review_fingerprint"))
        return update_catalog_current_window_checkpoints(envelope["compact_review"],envelope["case_updates"],
            expected_compact_catalog_review_fingerprint=envelope["expected_compact_catalog_review_fingerprint"])
    if op=="plan_catalog_current_review_windows":
        from execution_pipeline_recovery import plan_catalog_current_review_windows
        _fields(envelope,("operation","compact_review","case_windows","expected_compact_catalog_review_fingerprint","max_chars","overlap_chars"))
        return plan_catalog_current_review_windows(envelope["compact_review"],envelope["case_windows"],
            expected_compact_catalog_review_fingerprint=envelope["expected_compact_catalog_review_fingerprint"],
            max_chars=envelope["max_chars"],overlap_chars=envelope["overlap_chars"])
    if op=="materialize_catalog_current_cases":
        from execution_pipeline_recovery import materialize_catalog_review_current_cases
        _fields(envelope,("operation","compact_review","case_ids","expected_compact_catalog_review_fingerprint"))
        return materialize_catalog_review_current_cases(envelope["compact_review"],envelope["case_ids"],
            expected_compact_catalog_review_fingerprint=envelope["expected_compact_catalog_review_fingerprint"])
    if op in AUTOMATION_JOURNAL_COMMANDS:
        keys=("request","waves","task_id","criteria","mappings","action")
        inspection=op=="inspect_automation_journal"
        _fields(envelope,("operation","journal_path")+keys+(() if inspection else ("scenario",)))
        path=envelope["journal_path"]
        if not isinstance(path,str) or not path.strip():
            raise ValueError("explicit local synthetic journal path required")
        args=[envelope[k] for k in keys]
        if inspection:
            return inspect_automation_persisted(path,*args)
        scenario=envelope["scenario"]
        if op=="append_automation_journal" and (not isinstance(scenario,dict) or not scenario.get("events")):
            raise ValueError("append requires a nonempty exact fixture batch; use inspect for read-only recovery")
        return rehearse_automation_persisted(path,*args,scenario,initialize=op=="initialize_automation_journal")
    if op=="verify_automation_journal_transition":
        keys=("request","waves","task_id","criteria","mappings","action","scenario")
        _fields(envelope,("operation","journal_path")+keys+("before_event_count","before_history_fingerprint"))
        path=envelope["journal_path"]
        if not isinstance(path,str) or not path.strip():
            raise ValueError("explicit local synthetic journal path required")
        return verify_persisted_transition(path,*(envelope[k] for k in keys),
            before_event_count=envelope["before_event_count"],before_history_fingerprint=envelope["before_history_fingerprint"])
    if op=="prepare_persisted_automation_resolution":
        keys=("request","waves","task_id","criteria","mappings","action","selections")
        _fields(envelope,("operation","journal_path")+keys)
        path=envelope["journal_path"]
        if not isinstance(path,str) or not path.strip():
            raise ValueError("explicit local synthetic journal path required")
        return prepare_persisted_fixture_resolution(path,*(envelope[k] for k in keys))
    if op in ("prepare_automation_conflict_review","prepare_persisted_automation_conflict_review",
              "prepare_automation_exhaustion_review","prepare_persisted_automation_exhaustion_review"):
        persisted=op.startswith("prepare_persisted_")
        exhaustion=op in ("prepare_automation_exhaustion_review","prepare_persisted_automation_exhaustion_review")
        keys=("request","waves","task_id","criteria","mappings","action")
        _fields(envelope,("operation",)+keys+("selections",)+(("journal_path",) if persisted else ("history",)))
        args=[envelope[k] for k in keys]
        if persisted:
            path=envelope["journal_path"]
            if not isinstance(path,str) or not path.strip():
                raise ValueError("explicit local synthetic journal path required")
            fn=prepare_persisted_fixture_exhaustion_review if exhaustion else prepare_persisted_fixture_conflict_review
            return fn(path,*args,envelope["selections"])
        fn=prepare_fixture_exhaustion_review if exhaustion else prepare_fixture_conflict_review
        return fn(*args,envelope["history"],envelope["selections"])
    if op in ("prepare_automation_attempts","prepare_persisted_automation_attempts","append_prepared_automation_attempts","verify_prepared_automation_attempts"):
        keys=("request","waves","task_id","criteria","mappings","action")
        persisted=op!="prepare_automation_attempts"
        prepared=op in ("append_prepared_automation_attempts","verify_prepared_automation_attempts")
        fields=(("journal_path",) if persisted else ("history",))+(("preparation","expected_preparation_fingerprint") if prepared else ("selections",))
        if prepared and "allow_disjoint_history" in envelope:fields+=("allow_disjoint_history",)
        _fields(envelope,("operation",)+keys+fields)
        args=[envelope[k] for k in keys]
        if not persisted:return prepare_fixture_attempts(*args,envelope["history"],envelope["selections"])
        path=envelope["journal_path"]
        if not isinstance(path,str) or not path.strip():raise ValueError("explicit local synthetic journal path required")
        if op=="prepare_persisted_automation_attempts":return prepare_persisted_fixture_attempts(path,*args,envelope["selections"])
        fn=verify_prepared_fixture_attempts if op=="verify_prepared_automation_attempts" else append_prepared_fixture_attempts
        return fn(path,*args,envelope["preparation"],expected_preparation_fingerprint=envelope["expected_preparation_fingerprint"],allow_disjoint_history=envelope.get("allow_disjoint_history",False))
    if op=="prepare_automation_resolution":
        keys=("request","waves","task_id","criteria","mappings","action","history","selections")
        _fields(envelope,("operation",)+keys)
        return prepare_fixture_resolution(*(envelope[k] for k in keys))
    if op in ("prepare_automation_rehearsal","rehearse_automation"):
        keys=("request","waves","task_id","criteria","mappings","action")
        _fields(envelope,("operation",)+keys+(("scenario",) if op=="rehearse_automation" else ()))
        args=[envelope[k] for k in keys]
        return rehearse_automation(*args,envelope["scenario"]) if op=="rehearse_automation" else prepare_automation(*args)
    if op=="review_local_fixture":
        keys=("request","waves","profile","implementations","mappings","fixture_request","fixture","design","records")
        _fields(envelope,("operation",)+keys)
        return review_local_fixture(*(envelope[k] for k in keys))
    if op in ("prepare_local_fixture","compare_local_fixture"):
        keys=("request","profile","implementations","fixture")+(("design","records") if op=="compare_local_fixture" else ())
        _fields(envelope,("operation",)+keys)
        return (compare_local_fixture if op=="compare_local_fixture" else prepare_local_fixture)(*(envelope[k] for k in keys))
    if op=="expand_tool_receipt":
        _fields(envelope,("operation","receipt"))
        return expand_tool_receipt(envelope["receipt"])
    if op in ("compare_tool_terms","compare_tool_terms_compact"):
        keys=("request","waves","profile","implementations","mappings","measures","observations","policy")
        _fields(envelope,("operation",)+keys)
        return (compare_tool_terms_compact if op=="compare_tool_terms_compact" else compare_tool_terms)(*(envelope[k] for k in keys))
    if op in ("prepare_tool_choice","map_tool_choice_context","map_tool_choice_parent_counterevidence_context"):
        keys=("request","waves","profile","implementations","mappings")+ (("assessments",) if op!="prepare_tool_choice" else ())
        _fields(envelope,("operation",)+keys)
        return (map_tool_choice_parent_counterevidence_context if op=="map_tool_choice_parent_counterevidence_context" else map_tool_choice_context if op=="map_tool_choice_context" else prepare_tool_choice)(*(envelope[k] for k in keys))
    if op == "build":
        _fields(envelope, ("operation", "request"))
        return build(envelope["request"])
    if op in ("prepare_source_population_review","apply_source_population_review"):
        from execution_workbench_source_population import prepare_source_population_review,apply_source_population_review
        keys=("operation","cases","plan","population","expected_population_fingerprint")
        if op=="prepare_source_population_review":
            _fields(envelope,keys)
            return prepare_source_population_review(envelope["cases"],envelope["plan"],envelope["population"],
                expected_population_fingerprint=envelope["expected_population_fingerprint"])
        _fields(envelope,keys+("worksheet","submissions","expected_worksheet_fingerprint"))
        return apply_source_population_review(envelope["cases"],envelope["plan"],envelope["population"],
            envelope["worksheet"],envelope["submissions"],expected_population_fingerprint=envelope["expected_population_fingerprint"],
            expected_worksheet_fingerprint=envelope["expected_worksheet_fingerprint"])
    if op in ("prepare_source_population","import_source_population_snapshots"):
        from execution_workbench_source_population import prepare_source_population,import_source_population_snapshots
        if op=="prepare_source_population":
            if "common_captured_at" in envelope:
                _fields(envelope,("operation","cases","common_captured_at"))
                return prepare_source_population(envelope["cases"],common_captured_at=envelope["common_captured_at"])
            _fields(envelope,("operation","cases"))
            return prepare_source_population(envelope["cases"])
        _fields(envelope,("operation","cases","plan","snapshots","expected_plan_fingerprint","captured_at"))
        return import_source_population_snapshots(envelope["cases"],envelope["plan"],envelope["snapshots"],
            expected_plan_fingerprint=envelope["expected_plan_fingerprint"],captured_at=envelope["captured_at"])
    if op == "prepare":
        _fields(envelope, ("operation", "request", "directives"))
        return prepare(envelope["request"], envelope["directives"])
    if op == "collect_snapshot":
        _fields(envelope, ("operation", "request", "directives", "snapshots"))
        request, directives = envelope["request"], envelope["directives"]
        packet = prepare(request, directives)
        snapshots = envelope["snapshots"]
        urls = {u for j in packet["work_items"] for u in j["urls"]}
        if not isinstance(snapshots, dict) or set(snapshots) != urls:
            raise ValueError("snapshots must correspond exactly to scoped requested URLs")
        if any(v is not None and (not isinstance(v, str) or not v.strip()) for v in snapshots.values()):
            raise ValueError("supply exact nonempty text or explicit null unavailable marker")
        return collect(request, directives, reader=SnapshotReader(snapshots),
                       capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
    if op == "plan_review_windows":
        from execution_workbench_sources import plan_review_windows
        options = ("expected_fingerprint", "max_chars", "overlap_chars", "start_window", "max_windows")
        _fields(envelope, ("operation", "request", "directives", "collection") + options)
        return plan_review_windows(*(envelope[k] for k in ("request", "directives", "collection")),
                                   **{k: envelope[k] for k in options})
    if op in ("start_window_recovery_checkpoint","append_window_recovery_checkpoint"):
        from execution_workbench_review_recovery_checkpoint import (
            start_window_recovery_checkpoint,append_window_recovery_checkpoint)
        is_append=op=="append_window_recovery_checkpoint"
        options=("checkpoint","expected_checkpoint_fingerprint","batch") if is_append else ("options","batch")
        _fields(envelope,("operation","request","directives","collection")+options)
        call=append_window_recovery_checkpoint if is_append else start_window_recovery_checkpoint
        return call(*(envelope[k] for k in ("request","directives","collection")),
                    **{k:envelope[k] for k in options})
    if op == "prepare_window_review_recovery":
        from execution_workbench_review_recovery import prepare_window_review_recovery
        options=("expected_fingerprint","expected_progress_fingerprint","max_chars","overlap_chars",
                 "results","max_next_windows","failure_attempts","max_transient_attempts")
        options+=tuple(k for k in ("next_policy","context_resolutions","failure_repairs") if k in envelope)
        _fields(envelope,("operation","request","directives","collection")+options)
        return prepare_window_review_recovery(*(envelope[k] for k in ("request","directives","collection")),
                                              **{k:envelope[k] for k in options})
    if op == "reconcile_review_windows":
        from execution_workbench_sources import reconcile_review_windows
        options = ("expected_fingerprint","max_chars","overlap_chars","results","max_next_windows")
        if "next_policy" in envelope:options+=("next_policy",)
        if "context_resolutions" in envelope:options+=("context_resolutions",)
        _fields(envelope, ("operation","request","directives","collection") + options)
        return reconcile_review_windows(*(envelope[k] for k in ("request","directives","collection")),
                                        **{k:envelope[k] for k in options})
    if op in ("review", "ingest"):
        keys = ("operation", "request", "directives", "collection", "notes", "expected_fingerprint")
        _fields(envelope, keys + (("recheck_by",) if op == "ingest" else ()))
        args = [envelope[k] for k in ("request", "directives", "collection", "notes")]
        options = {"expected_fingerprint": envelope["expected_fingerprint"]}
        if op == "ingest":
            return ingest_context(*args, **options, recheck_by=envelope["recheck_by"])
        return review(*args, **options)
    if op in ("archive_history","append_history"):
        extra=() if op=="archive_history" else ("archive","expected_fingerprint")
        _fields(envelope,("operation","request","waves")+extra+(("rounds",) if "rounds" in envelope else ()))
        rounds=envelope.get("rounds")
        if "rounds" in envelope and not isinstance(rounds,list):
            raise ValueError("explicit original round list required")
        archive=(pack(envelope["waves"],rounds=rounds) if op=="archive_history" else
                 append(envelope["archive"],envelope["waves"],expected_fingerprint=envelope["expected_fingerprint"],rounds=rounds))
        waves=unpack(archive)
        replay=merge_context(envelope["request"],waves) if waves else None
        if replay is None:build(envelope["request"])
        return {"archive":archive,"replay":replay,"execution_authorized":False}
    if op == "recover_continuation_rounds":
        _fields(envelope,("operation","archive","expected_fingerprint","round_fingerprints"))
        originals=recover_rounds(envelope["archive"],envelope["round_fingerprints"],
                                expected_fingerprint=envelope["expected_fingerprint"])
        return {"rounds":originals,"round_fingerprints":envelope["round_fingerprints"],
                "archive_fingerprint":envelope["expected_fingerprint"],"execution_authorized":False}
    if op == "merge":
        _fields(envelope, ("operation", "request", "waves"))
        return merge_context(envelope["request"], envelope["waves"])
    if op in ("prepare_scope_research_round","preview_scope_research_search_receipt","capture_scope_research_search_snapshot","scope_research_round_snapshot"):
        keys=("request","waves","task_id","criteria","mappings","assessments")
        if op=="prepare_scope_research_round":
            _fields(envelope,("operation","options")+keys)
            return prepare_scope_research_round(*(envelope[k] for k in keys),**envelope["options"])
        if op=="capture_scope_research_search_snapshot":
            _fields(envelope,("operation","options","expected_fingerprint","search_snapshots")+keys)
            searches=envelope["search_snapshots"]
            if not isinstance(searches,dict) or any(not isinstance(v,list) for v in searches.values()):
                raise ValueError("explicit exact scope search snapshots required")
            used=set()
            result=capture_scope_research_search(*(envelope[k] for k in keys),
                expected_fingerprint=envelope["expected_fingerprint"],search_reader=ExactRoundSearchSnapshotReader(searches,used),
                search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",**envelope["options"])
            if set(searches)!=used:raise ValueError("snapshots must match requested scope search keys")
            return result
        imported="search_result" in envelope
        if op=="preview_scope_research_search_receipt":
            _fields(envelope,("operation","options","expected_fingerprint","search_result")+keys)
            return preview_scope_research_search_receipt(*(envelope[k] for k in keys),
                expected_fingerprint=envelope["expected_fingerprint"],search_result=envelope["search_result"],**envelope["options"])
        _fields(envelope,("operation","options","expected_fingerprint","source_snapshots",
                          "search_result" if imported else "search_snapshots")+keys)
        searches,sources=envelope.get("search_snapshots",{}),envelope["source_snapshots"]
        if (not isinstance(searches,dict) or not isinstance(sources,dict)
                or any(not isinstance(v,list) for v in searches.values())
                or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in sources.values())
                or (imported and not isinstance(envelope["search_result"],dict))):
            raise ValueError("explicit exact scope search/page snapshots or captured receipt required")
        used_search=set();used_read=set()
        transport={"search_result":envelope["search_result"]} if imported else {"search_reader":ExactRoundSearchSnapshotReader(searches,used_search)}
        # Known offline adapter keys are checked by the existing exact plan
        # and retained-body cache before any query/page callback.
        result=start_scope_research_round(*(envelope[k] for k in keys),expected_fingerprint=envelope["expected_fingerprint"],
            **transport,source_reader=ExactRoundSnapshotReader(sources,used_read),search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",
            source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",**envelope["options"])
        if set(searches)!=used_search or set(sources)!=used_read:
            raise ValueError("snapshots must exactly match requested scope search/read keys")
        return result
    if op == "review_reply_aggregate":
        from execution_workbench_reply_aggregate import review as review_reply_aggregate
        _fields(envelope,("operation","request","source","expected_request_fingerprint"))
        return review_reply_aggregate(envelope["request"],envelope["source"],expected_request_fingerprint=envelope["expected_request_fingerprint"])
    if op == "complete_scope_research_round":
        keys=("request","waves","task_id","criteria","mappings","assessments")
        optional=("separate_deadlines",) if "separate_deadlines" in envelope else ()
        _fields(envelope,("operation","options","expected_fingerprint","expected_round_fingerprint","round","notes","recheck_by")+keys+optional)
        return complete_scope_research_round(*(envelope[k] for k in keys),
            expected_fingerprint=envelope["expected_fingerprint"],expected_round_fingerprint=envelope["expected_round_fingerprint"],
            round_=envelope["round"],notes=envelope["notes"],recheck_by=envelope["recheck_by"],
            separate_deadlines=envelope.get("separate_deadlines",False),**envelope["options"])
    if op == "prepare_scope_adjudication":
        keys=("request","waves","task_id","criteria","mappings","assessments")
        optional=tuple(k for k in ("parent_candidate_reviews","numeric_measures") if k in envelope)
        _fields(envelope,("operation",)+keys+optional)
        return prepare_scope_adjudication(*(envelope[k] for k in keys),
                     parent_candidate_reviews=envelope.get("parent_candidate_reviews"),numeric_measures=envelope.get("numeric_measures"))
    if op in ("map_criterion_context","map_parent_counterevidence_context"):
        keys=("request","waves","task_id","criteria","mappings","assessments")
        _fields(envelope,("operation",)+keys)
        return (map_parent_counterevidence_context if op=="map_parent_counterevidence_context" else map_criterion_context)(*(envelope[k] for k in keys))
    if op=="prepare_pending_decision_recovery":
        keys=("request","waves","task_id","criteria","mappings")
        _fields(envelope,("operation",)+keys+("cell_ids","max_batches"))
        return prepare_pending_decision_recovery(*(envelope[k] for k in keys),
            cell_ids=envelope["cell_ids"],max_batches=envelope["max_batches"])
    if op == "challenge":
        _fields(envelope, ("operation", "request", "waves", "task_id", "criteria", "mappings"))
        return challenge(*(envelope[k] for k in ("request", "waves", "task_id", "criteria", "mappings")))
    if op == "extract_numeric_observations":
        keys=("request","waves","task_id","criteria","mappings","measures")
        optional=("parent_candidate_reviews",) if "parent_candidate_reviews" in envelope else ()
        _fields(envelope,("operation",)+keys+optional)
        return extract_numeric_observations(*(envelope[k] for k in keys),parent_candidate_reviews=envelope.get("parent_candidate_reviews"))
    if op == "diagnose_quoted_bound_constraints":
        from execution_workbench_bound_constraints import diagnose
        keys=("request","waves","task_id","criteria","mappings","measures","observations","policy")
        optional=("parent_candidate_reviews",) if "parent_candidate_reviews" in envelope else ()
        _fields(envelope,("operation",)+keys+optional)
        return diagnose(*(envelope[k] for k in keys),parent_candidate_reviews=envelope.get("parent_candidate_reviews"))
    if op == "compare_numeric":
        keys = ("request", "waves", "task_id", "criteria", "mappings", "measures", "observations")
        optional=("parent_candidate_reviews",) if "parent_candidate_reviews" in envelope else ()
        _fields(envelope, ("operation",) + keys+optional)
        return compare(*(envelope[k] for k in keys),parent_candidate_reviews=envelope.get("parent_candidate_reviews"))
    if op == "prepare_literal_priority_round":
        keys=("request","waves","task_id","criteria","mappings","measures","policy")
        optional=tuple(k for k in ("parent_candidate_reviews","include_bound_priority") if k in envelope)
        _fields(envelope,("operation",)+keys+optional)
        return prepare_literal_priority(*(envelope[k] for k in keys),parent_candidate_reviews=envelope.get("parent_candidate_reviews"),include_bound_priority=envelope.get("include_bound_priority",False))
    if op in ("prioritize_decision", "prepare_priority_round"):
        keys = ("request", "waves", "task_id", "criteria", "mappings", "measures", "observations", "policy")
        optional=tuple(k for k in ("parent_candidate_reviews","include_bound_priority") if k in envelope)
        _fields(envelope, ("operation",) + keys+optional)
        return (prioritize if op=="prioritize_decision" else prepare_priority)(*(envelope[k] for k in keys),parent_candidate_reviews=envelope.get("parent_candidate_reviews"),include_bound_priority=envelope.get("include_bound_priority",False))
    if op in ("prepare_gb1_whole_challenge","prepare_gb1_whole_alternative_checks"):
        extra=("alternative_index","as_of","focus","check_ids","waves") if op=="prepare_gb1_whole_alternative_checks" else ()
        _fields(envelope,("operation","inputs_json","inputs_sha256","result_json","result_sha256","manifest_fingerprint","origin")+extra)
        f=prepare_whole_alternative_checks if extra else prepare_whole_challenge
        return f(envelope["inputs_json"].encode("utf-8"),envelope["inputs_sha256"],
                 envelope["result_json"].encode("utf-8"),envelope["result_sha256"],envelope["manifest_fingerprint"],
                 **{k:envelope[k] for k in ("origin",)+extra})
    if op=="prepare_gb1_held_payer":
        _fields(envelope,("operation","contract_json","contract_sha256","candidate_packet_json","candidate_packet_sha256","origin"))
        if not all(isinstance(envelope[k],str) for k in ("contract_json","candidate_packet_json")):
            raise ValueError("exact held payer contract and candidate packet JSON text required")
        return prepare_held_payer(envelope["contract_json"].encode("utf-8"),envelope["contract_sha256"],
            envelope["candidate_packet_json"].encode("utf-8"),envelope["candidate_packet_sha256"],origin=envelope["origin"])
    if op=="prepare_gb1_held_work":
        keys=("origin","as_of","check_ids")
        _fields(envelope,("operation","contract_json","contract_sha256","candidate_packet_json","candidate_packet_sha256")+keys)
        if not all(isinstance(envelope[k],str) for k in ("contract_json","candidate_packet_json")):
            raise ValueError("exact held contract and candidate packet JSON text required")
        return prepare_held_work(envelope["contract_json"].encode("utf-8"),envelope["contract_sha256"],
            envelope["candidate_packet_json"].encode("utf-8"),envelope["candidate_packet_sha256"],
            **{k:envelope[k] for k in keys})
    if op=="start_gb1_joint_receipt_checkpoint":
        from execution_workbench_gb1_joint_receipt_checkpoint import start_joint_receipt_checkpoint
        _fields(envelope,("operation","plan_routes","work_event_routes","originals","origin","as_of"))
        return start_joint_receipt_checkpoint(envelope["plan_routes"],envelope["work_event_routes"],
            envelope["originals"],origin=envelope["origin"],as_of=envelope["as_of"])
    if op=="inspect_gb1_joint_receipt_checkpoint":
        from execution_workbench_gb1_joint_receipt_checkpoint import inspect_joint_receipt_checkpoint
        _fields(envelope,("operation","checkpoint","checkpoint_fingerprint"))
        return inspect_joint_receipt_checkpoint(envelope["checkpoint"],envelope["checkpoint_fingerprint"])
    if op=="export_gb1_joint_receipt_checkpoint_manifest":
        from execution_workbench_gb1_joint_receipt_checkpoint import export_joint_receipt_checkpoint_manifest
        _fields(envelope,("operation","checkpoint","checkpoint_fingerprint","family"))
        return export_joint_receipt_checkpoint_manifest(envelope["checkpoint"],envelope["checkpoint_fingerprint"],
            family=envelope["family"])
    if op=="append_gb1_joint_receipt_checkpoint":
        from execution_workbench_gb1_joint_receipt_checkpoint import append_joint_receipt_checkpoint
        _fields(envelope,("operation","checkpoint","checkpoint_fingerprint","originals"))
        return append_joint_receipt_checkpoint(envelope["checkpoint"],envelope["checkpoint_fingerprint"],envelope["originals"])
    if op=="prepare_gb1_joint_receipt_recovery_preflight":
        from execution_workbench_gb1_joint_receipts import prepare_joint_receipt_recovery_preflight
        _fields(envelope,("operation","plan_routes","work_event_routes","originals","origin","as_of"))
        return prepare_joint_receipt_recovery_preflight(envelope["plan_routes"],envelope["work_event_routes"],
            envelope["originals"],origin=envelope["origin"],as_of=envelope["as_of"])
    if op=="prepare_gb1_work_event_receipt_recovery_manifest":
        _fields(envelope,("operation","routes","originals","origin","as_of"))
        return prepare_work_event_recovery_manifest(envelope["routes"],envelope["originals"],origin=envelope["origin"],as_of=envelope["as_of"])
    if op=="prepare_gb1_receipt_recovery_manifest":
        _fields(envelope,("operation","routes","originals","origin","as_of"))
        return prepare_recovery_manifest(envelope["routes"],envelope["originals"],origin=envelope["origin"],as_of=envelope["as_of"])
    if op=="prepare_gb1_resolution":
        keys=("origin","as_of","focus","check_ids","waves")
        _fields(envelope,("operation","protected_request_json","protected_request_sha256","resolution_json","resolution_sha256")+keys)
        return prepare_resolution(envelope["protected_request_json"].encode("utf-8"),envelope["protected_request_sha256"],
                                  envelope["resolution_json"].encode("utf-8"),envelope["resolution_sha256"],
                                  **{k:envelope[k] for k in keys})
    if op=="prepare_gb1_check_tasks":
        keys=("gb1_request_json","gb1_request_sha256","request","waves","check_ids")
        _fields(envelope,("operation",)+keys)
        return prepare_checks(envelope[keys[0]].encode("utf-8"),*(envelope[k] for k in keys[1:]))
    if op in ("prepare_gb1", "route_gb1"):
        prefix = ("operation", "gb1_request_json", "gb1_request_sha256")
        keys = (("origin", "as_of", "focus", "supplemental") if op == "prepare_gb1" else
                ("request", "waves", "task_id", "criteria", "mappings", "links"))
        _fields(envelope, prefix + keys)
        raw = envelope["gb1_request_json"].encode("utf-8")
        digest = envelope["gb1_request_sha256"]
        if op == "prepare_gb1":
            return prepare_gb1(raw, digest, **{k: envelope[k] for k in keys})
        return route_gb1(raw, digest, *(envelope[k] for k in keys))
    if op=="review_g3_cohort_evidence":
        keys=("packet","experiment","design","g3_scope","money_exports","allocations","journey_exports","event_exports","records")
        optional=tuple(k for k in ("project_total_export","project_row_export","project_commitment_export","include_paired_diagnostics","include_practical_margin_diagnostic","include_guardrail_sensitivity","include_unresolved_outcome_recovery","exposure_records","allocation_context","partial_outcome_records","prior_outcome_context","outcome_history_context") if k in envelope)
        _fields(envelope,("operation",*keys,*optional))
        return review_g3_cohort_evidence(*(envelope[k] for k in keys),**{k:envelope[k] for k in optional})
    if op=="review_g3_journey_exports":
        keys=("packet","experiment","design","g3_scope","exports","event_exports")
        _fields(envelope,("operation",*keys))
        return review_g3_journey_exports(*(envelope[k] for k in keys))
    if op=="review_g3_cohort_records":
        keys=("packet","experiment","design","g3_scope","exports","allocations","records")
        optional=tuple(k for k in ("include_paired_diagnostics","include_unresolved_outcome_recovery") if k in envelope)
        _fields(envelope,("operation",*keys,*optional))
        return review_g3_cohort_records(*(envelope[k] for k in keys),**{k:envelope[k] for k in optional})
    if op=="review_g3_money_exports":
        keys=("packet","experiment","design","g3_scope","exports","allocations")
        _fields(envelope,("operation",)+keys)
        return review_g3_money_exports(*(envelope[k] for k in keys))
    if op=="prepare_g3_cohort_review":
        _fields(envelope,("operation","packet","experiment","design","g3_scope"))
        return prepare_g3_cohort_review(envelope["packet"],envelope["experiment"],envelope["design"],envelope["g3_scope"])
    if op == "prepare_matched_allocation":
        keys=("packet","experiment_options","cohort_options","eligible_roster","seed_commitment_sha256")
        _fields(envelope,("operation",*keys))
        return prepare_matched_allocation(*(envelope[k] for k in keys))
    if op == "reveal_matched_allocation":
        keys=("packet","commitment","seed_hex","expected_commitment_fingerprint")
        _fields(envelope,("operation",*keys))
        return reveal_matched_allocation(*(envelope[k] for k in keys))
    if op == "review_matched_allocation":
        keys=("packet","commitment","seed_hex","expected_commitment_fingerprint","experiment","design")
        _fields(envelope,("operation",*keys))
        return review_recorded_assignment(*(envelope[k] for k in keys))
    if op == "diagnose_paired_cash_randomization":
        from execution_workbench_paired_inference import diagnose
        keys=("packet","commitment","seed_hex","expected_commitment_fingerprint","experiment","design","records","observed_through")
        optional=("include_practical_margin_diagnostic",) if "include_practical_margin_diagnostic" in envelope else ()
        _fields(envelope,("operation",*keys,*optional))
        return diagnose(*(envelope[k] for k in keys[:-1]),observed_through=envelope["observed_through"],
                        include_practical_margin_diagnostic=envelope.get("include_practical_margin_diagnostic",False))
    if op == "design_cohort":
        _fields(envelope, ("operation", "packet", "experiment", "options"))
        return design_cohort(envelope["packet"], envelope["experiment"], **envelope["options"])
    if op == "review_outcome_history":
        from execution_workbench_partial_outcomes import review_outcome_history
        keys=("packet","experiment","design","snapshots","observed_through")
        optional=tuple(k for k in ("expected_prior_history_fingerprint","include_stable_work_index") if k in envelope)
        _fields(envelope,("operation",*keys,*optional))
        return review_outcome_history(*(envelope[k] for k in keys[:-1]),observed_through=envelope["observed_through"],
                                      **{k:envelope[k] for k in optional})
    if op == "review_partial_outcome_transition":
        keys=("packet","experiment","design","prior_complete_records","prior_partial_records",
              "expected_prior_review_fingerprint","current_complete_records","current_partial_records","observed_through")
        _fields(envelope,("operation",*keys))
        return review_completion_transition(*(envelope[k] for k in keys[:-1]),observed_through=envelope["observed_through"])
    if op == "review_partial_cohort_outcomes":
        keys=("packet","experiment","design","complete_records","partial_records","observed_through")
        _fields(envelope,("operation",*keys))
        return review_partial_cohort_outcomes(*(envelope[k] for k in keys[:-1]),observed_through=envelope["observed_through"])
    if op == "review_matched_exposure":
        _fields(envelope,("operation","packet","experiment","design","records","observed_through"))
        return review_matched_exposure(envelope["packet"],envelope["experiment"],envelope["design"],
                                       envelope["records"],observed_through=envelope["observed_through"])
    if op == "compare_cohort":
        keys=("operation", "packet", "experiment", "design", "records", "observed_through")
        keys+=tuple(k for k in ("include_paired_diagnostics","include_unresolved_outcome_recovery","include_guardrail_sensitivity") if k in envelope)
        _fields(envelope,keys)
        return compare_cohort(envelope["packet"], envelope["experiment"], envelope["design"], envelope["records"],
                              observed_through=envelope["observed_through"],
                              include_paired_diagnostics=envelope.get("include_paired_diagnostics",False),
                              include_unresolved_outcome_recovery=envelope.get("include_unresolved_outcome_recovery",False),
                              include_guardrail_sensitivity=envelope.get("include_guardrail_sensitivity",False))
    if op=="plan_retained_reviews":
        _fields(envelope,("operation","request","waves","max_batches"))
        return plan_retained_reviews(envelope["request"],envelope["waves"],max_batches=envelope["max_batches"])
    if op=="start_retained_review_round":
        keys=("request","waves","worksheet","batch_fingerprint")
        _fields(envelope,("operation",)+keys)
        return start_retained_review_round(*(envelope[k] for k in keys))
    if op=="collect_retained_version":
        keys=("request","directives","waves","selections")
        _fields(envelope,("operation",*keys))
        return collect_retained_version(*(envelope[k] for k in keys))
    if op in ("plan_reuse_deadline_groups","collect_reuse_deadline_groups_snapshot","complete_reuse_deadline_groups"):
        from execution_workbench_cache import (plan_reuse_deadline_groups,_collect_deadline_groups_from_plan,
                                                complete_reuse_deadline_groups)
        keys=("request","directives","waves")
        extras=(("snapshots",) if op=="collect_reuse_deadline_groups_snapshot" else
                ("batch","group_notes") if op=="complete_reuse_deadline_groups" else ())
        _fields(envelope,("operation",)+keys+("recheck_by",)+extras)
        req,ds,waves=(envelope[k] for k in keys);deadline=envelope["recheck_by"]
        if op=="complete_reuse_deadline_groups":
            return complete_reuse_deadline_groups(req,ds,waves,envelope["batch"],envelope["group_notes"],recheck_by=deadline)
        plan=plan_reuse_deadline_groups(req,ds,waves,recheck_by=deadline)
        if op=="plan_reuse_deadline_groups":return plan
        snapshots=envelope["snapshots"]
        if (not isinstance(snapshots,dict) or set(snapshots)!=set(plan["fresh_urls"])
            or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in snapshots.values())):
            raise ValueError("provide only exact fresh-read misses, nonempty text or explicit null")
        return _collect_deadline_groups_from_plan(req,plan,reader=SnapshotReader(snapshots),capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
    if op in ("plan_reuse", "collect_reuse_snapshot"):
        keys = ("operation", "request", "directives", "waves")
        _fields(envelope, keys + (("snapshots",) if op == "collect_reuse_snapshot" else ()))
        req, ds, waves = (envelope[k] for k in ("request", "directives", "waves"))
        plan = plan_reuse(req, ds, waves)
        if op == "plan_reuse":
            return plan
        snapshots = envelope["snapshots"]
        if not isinstance(snapshots, dict) or set(snapshots) != set(plan["fresh_urls"]):
            raise ValueError("provide only exact fresh-read misses, not reused URL bodies")
        if any(v is not None and (not isinstance(v, str) or not v.strip()) for v in snapshots.values()):
            raise ValueError("supply nonempty text or explicit null for every fresh read")
        return _collect_from_plan(req, ds, plan, reader=SnapshotReader(snapshots), capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
    if op=="apply_query_anchor_review":
        _fields(envelope,("operation","request","query_plan","selections"))
        return apply_anchor_review(envelope["request"],envelope["query_plan"],envelope["selections"])
    if op=="suggest_query_anchor_components":
        _fields(envelope,("operation","request","query_plan")+tuple(k for k in ("prior_waves",) if k in envelope))
        return suggest_anchor_components(envelope["request"],envelope["query_plan"],prior_waves=envelope.get("prior_waves"))
    if op=="suggest_query_anchors":
        _fields(envelope,("operation","request","query_plan")+tuple(k for k in ("prior_waves",) if k in envelope))
        return suggest_anchors(envelope["request"],envelope["query_plan"],prior_waves=envelope.get("prior_waves"))
    if op == "plan_queries":
        _fields(envelope, ("operation", "request", "max_queries", "anchors")+tuple(k for k in ("query_policy","recheck_associations") if k in envelope))
        return plan_queries(envelope["request"],max_queries=envelope["max_queries"],anchors=envelope["anchors"],query_policy=envelope.get("query_policy","ORDERED"),recheck_associations=envelope.get("recheck_associations"))
    if op == "search_snapshot":
        _fields(envelope, ("operation", "request", "query_plan", "snapshots")+tuple(k for k in ("prior_waves",) if k in envelope))
        snapshots=envelope["snapshots"]
        if (not isinstance(snapshots,dict) or set(snapshots)!={q["phrase"] for q in envelope["query_plan"]["queries"]}
                or any(not isinstance(rows,list) for rows in snapshots.values())):
            raise ValueError("explicit snapshot for every exact query required")
        class SnapshotSearch:
            def search(self,item):return snapshots[item["phrase"]]
        return search_queries(envelope["request"],envelope["query_plan"],reader=SnapshotSearch(),capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",prior_waves=envelope.get("prior_waves"))
    if op=="route_leads_bounded_residual_coverage":
        _fields(envelope,("operation","request","query_plan","search_result","max_urls_per_association","max_unique_urls","prior_waves"))
        return route_residual_coverage(envelope["request"],envelope["query_plan"],envelope["search_result"],
            max_urls_per_association=envelope["max_urls_per_association"],max_unique_urls=envelope["max_unique_urls"],prior_waves=envelope["prior_waves"])
    if op in ("route_leads","route_leads_coverage","route_leads_bounded_coverage","route_leads_bounded_complete_coverage","route_leads_refined_complete_coverage","route_leads_exchange_complete_coverage"):
        _fields(envelope, ("operation", "request", "query_plan", "search_result", "max_urls_per_association", "max_unique_urls"))
        return (route_exchange_complete_coverage if op=="route_leads_exchange_complete_coverage" else route_refined_complete_coverage if op=="route_leads_refined_complete_coverage" else route_bounded_complete_coverage if op=="route_leads_bounded_complete_coverage" else route_bounded_coverage if op=="route_leads_bounded_coverage" else route_coverage if op=="route_leads_coverage" else route_leads)(envelope["request"],envelope["query_plan"],envelope["search_result"],
                           max_urls_per_association=envelope["max_urls_per_association"],max_unique_urls=envelope["max_unique_urls"])
    if op in ("prepare_bound_priority_continuation","bound_priority_continuation_snapshot","start_bound_priority_continuation_retained_review",
              "bound_priority_continuation_pending_fresh_snapshot"):
        from execution_workbench_priority_round import (prepare_bound_priority_continuation,start_bound_priority_continuation,
            start_bound_priority_continuation_retained_review,start_bound_priority_continuation_pending_fresh)
        keys=("request","waves","task_id","criteria","mappings","measures","observations","policy")
        rest=("prior_rounds","continuation_options")
        extras=tuple(k for k in ("parent_candidate_reviews",) if k in envelope)
        fresh=op=="bound_priority_continuation_pending_fresh_snapshot"
        snapshot=op=="bound_priority_continuation_snapshot" or fresh
        retained=op=="start_bound_priority_continuation_retained_review"
        _fields(envelope,("operation",)+keys+rest+extras+
            (("expected_fingerprint","source_snapshots") if snapshot else ("expected_fingerprint","batch_fingerprint") if retained else ())+
            (("fresh_work_fingerprints","options") if fresh else ()))
        args=[envelope[k] for k in keys];kwargs={k:envelope[k] for k in rest+extras}
        if retained:
            return start_bound_priority_continuation_retained_review(*args,**kwargs,
                expected_fingerprint=envelope["expected_fingerprint"],batch_fingerprint=envelope["batch_fingerprint"])
        if not snapshot:return prepare_bound_priority_continuation(*args,**kwargs)
        sources=envelope["source_snapshots"]
        if not isinstance(sources,dict) or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in sources.values()):
            raise ValueError("explicit source snapshots required")
        used=set()
        class PriorityContinuationSnapshots(SnapshotReader):
            def read(self,item,parse):
                used.add(item["url"]);return super().read(item,parse)
        if fresh:kwargs.update(fresh_work_fingerprints=envelope["fresh_work_fingerprints"],options=envelope["options"])
        result=(start_bound_priority_continuation_pending_fresh if fresh else start_bound_priority_continuation)(
            *args,**kwargs,expected_fingerprint=envelope["expected_fingerprint"],
            source_reader=PriorityContinuationSnapshots(sources),source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        if used!=set(sources):raise ValueError("snapshots must exactly match requested fresh continuation URLs")
        return result
    if op in ("prepare_continuation_round","prepare_multi_continuation_round"):
        multi=op=="prepare_multi_continuation_round";key="prior_rounds" if multi else "prior_round"
        _fields(envelope,("operation","request","waves",key,"options"))
        return (prepare_multi_continuation_round if multi else prepare_continuation_round)(
            envelope["request"],envelope["waves"],envelope[key],**envelope["options"])
    if op in ("start_continuation_retained_review_round","start_multi_continuation_retained_review_round"):
        multi=op=="start_multi_continuation_retained_review_round";key="prior_rounds" if multi else "prior_round"
        _fields(envelope,("operation","request","waves",key,"options","expected_fingerprint","batch_fingerprint"))
        return (start_multi_continuation_retained_review_round if multi else start_continuation_retained_review_round)(
            envelope["request"],envelope["waves"],envelope[key],expected_fingerprint=envelope["expected_fingerprint"],
            batch_fingerprint=envelope["batch_fingerprint"],**envelope["options"])
    if op in ("continuation_round_snapshot","multi_continuation_round_snapshot"):
        multi=op=="multi_continuation_round_snapshot";key="prior_rounds" if multi else "prior_round"
        _fields(envelope,("operation","request","waves",key,"options","expected_fingerprint","source_snapshots"))
        sources=envelope["source_snapshots"]
        if (not isinstance(sources,dict) or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in sources.values())):
            raise ValueError("explicit source snapshots required")
        used=set()
        class ContinuationSnapshots(SnapshotReader):
            def read(self,item,parse):
                used.add(item["url"]);return super().read(item,parse)
        result=(start_multi_continuation_round if multi else start_continuation_round)(envelope["request"],envelope["waves"],envelope[key],
            expected_fingerprint=envelope["expected_fingerprint"],source_reader=ContinuationSnapshots(sources),
            source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",**envelope["options"])
        if used!=set(sources):
            raise ValueError("snapshots must exactly match requested fresh continuation URLs")
        return result
    if op=="prepare_query_progress":
        _fields(envelope,("operation","request","waves","prior_rounds","options"))
        return prepare_query_progress(envelope["request"],envelope["waves"],envelope["prior_rounds"],**envelope["options"])
    if op=="preview_query_progress_search_receipt":
        _fields(envelope,("operation","request","waves","prior_rounds","options","expected_fingerprint","search_result"))
        return capture_query_progress_search(envelope["request"],envelope["waves"],envelope["prior_rounds"],
            expected_fingerprint=envelope["expected_fingerprint"],search_result=envelope["search_result"],**envelope["options"])
    if op=="capture_query_progress_search_snapshot":
        _fields(envelope,("operation","request","waves","prior_rounds","options","expected_fingerprint","search_snapshots"))
        searches=envelope["search_snapshots"]
        if not isinstance(searches,dict) or any(not isinstance(v,list) for v in searches.values()):
            raise ValueError("explicit exact bound search snapshots required")
        used=set()
        result=capture_query_progress_search(envelope["request"],envelope["waves"],envelope["prior_rounds"],
            expected_fingerprint=envelope["expected_fingerprint"],search_reader=ExactRoundSearchSnapshotReader(searches,used),
            search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",**envelope["options"])
        if set(searches)!=used:raise ValueError("snapshots must match requested query progression search keys")
        return result
    if op=="query_progress_round_snapshot":
        imported="search_result" in envelope
        _fields(envelope,("operation","request","waves","prior_rounds","options","expected_fingerprint",
                          "search_result" if imported else "search_snapshots","source_snapshots"))
        searches,sources=envelope.get("search_snapshots",{}),envelope["source_snapshots"]
        if (not isinstance(searches,dict) or not isinstance(sources,dict)
                or any(not isinstance(v,list) for v in searches.values())
                or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in sources.values())):
            raise ValueError("explicit bounded search/page snapshots required")
        used_search=set();used_read=set()
        # The bound callable checks the progress pin and receipt once, then
        # checks exact fresh page keys on that same invocation-local plan.
        transport={"search_result":envelope["search_result"]} if imported else {"search_reader":ExactRoundSearchSnapshotReader(searches,used_search)}
        result=start_query_progress(envelope["request"],envelope["waves"],envelope["prior_rounds"],
            expected_fingerprint=envelope["expected_fingerprint"],**transport,
            source_reader=ExactRoundSnapshotReader(sources,used_read),search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",
            source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",**envelope["options"])
        if set(searches)!=used_search or set(sources)!=used_read:
            raise ValueError("snapshots must exactly match requested query progression keys")
        return result
    if op=="plan_multi_round_continuation":
        _fields(envelope,("operation","request","waves","prior_rounds","options"))
        return plan_multi_continuation(envelope["request"],envelope["waves"],envelope["prior_rounds"],**envelope["options"])
    if op=="plan_round_continuation":
        _fields(envelope,("operation","request","waves","prior_round","options"))
        return plan_continuation(envelope["request"],envelope["waves"],envelope["prior_round"],**envelope["options"])
    if op in ("prepare_active_source_refresh","active_source_refresh_snapshot"):
        from execution_workbench_round import prepare_active_source_refresh,start_active_source_refresh
        snapshot=op=="active_source_refresh_snapshot"
        _fields(envelope,("operation","request","waves","directives","options")+
                (("expected_fingerprint","source_snapshots") if snapshot else ()))
        args=[envelope[k] for k in ("request","waves","directives")]
        options=envelope["options"]
        prepared=prepare_active_source_refresh(*args,**options)
        if not snapshot:return prepared
        sources=envelope["source_snapshots"]
        if (not isinstance(sources,dict) or set(sources)!=set(prepared["round_preview"]["fresh_source_urls"])
                or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in sources.values())):
            raise ValueError("exact active refresh snapshots required")
        return start_active_source_refresh(*args,expected_fingerprint=envelope["expected_fingerprint"],
            source_reader=SnapshotReader(sources),source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT",**options)
    if op=="import_exact_round_snapshots":
        from execution_workbench_round import import_round_snapshots
        _fields(envelope,("operation","request","waves","directives","options","search_result","expected_preview_fingerprint","captured_at","snapshots"))
        return import_round_snapshots(envelope["request"],envelope["waves"],envelope["directives"],envelope["snapshots"],
            **envelope["options"],search_result=envelope["search_result"],
            expected_preview_fingerprint=envelope["expected_preview_fingerprint"],captured_at=envelope["captured_at"])
    if op=="preview_research_round":
        _fields(envelope,("operation","request","waves","directives","options","search_result"))
        return preview_round(envelope["request"],envelope["waves"],envelope["directives"],**envelope["options"],search_result=envelope["search_result"])
    if op in ("pending_decision_fresh_round_snapshot","research_round_snapshot","priority_round_snapshot","literal_priority_round_snapshot","tool_choice_round_snapshot","tool_choice_priority_round_snapshot","tool_choice_priority_compact_round_snapshot","gb1_check_round_snapshot","gb1_resolution_round_snapshot","gb1_held_work_round_snapshot"):
        fields=("operation", "waves", "directives", "options", "search_snapshots", "source_snapshots")
        if op not in ("gb1_resolution_round_snapshot","gb1_held_work_round_snapshot"):fields+=("request",)
        fresh_fields=("task_id","criteria","mappings","cell_ids","max_batches","expected_recovery_fingerprint","fresh_work_fingerprints")
        if op=="pending_decision_fresh_round_snapshot":fields=tuple(k for k in fields if k!="directives")+fresh_fields
        decision_fields=("task_id","criteria","mappings","measures","observations","policy")
        if op=="literal_priority_round_snapshot":decision_fields=("task_id","criteria","mappings","measures","policy")
        tool_fields=("profile","implementations","mappings")
        gb1_fields=("gb1_request_json","gb1_request_sha256","check_ids")
        resolution_fields=("protected_request_json","protected_request_sha256","resolution_json","resolution_sha256","origin","as_of","focus","check_ids")
        held_fields=("contract_json","contract_sha256","candidate_packet_json","candidate_packet_sha256","origin","as_of","check_ids")
        tool_ops=("tool_choice_round_snapshot","tool_choice_priority_round_snapshot","tool_choice_priority_compact_round_snapshot")
        gb1_ops=("gb1_check_round_snapshot","gb1_resolution_round_snapshot","gb1_held_work_round_snapshot")
        priority_ops=("priority_round_snapshot","literal_priority_round_snapshot")
        extra=("terms",) if op in tool_ops[1:] else ()
        if (op=="research_round_snapshot" or op in tool_ops+gb1_ops+priority_ops) and "search_result" in envelope:
            extra+=("search_result",)
        if (op=="research_round_snapshot" or op in tool_ops+gb1_ops) and "capture_search_only" in envelope:
            extra+=("capture_search_only",)
        if op in ("priority_round_snapshot","literal_priority_round_snapshot"):
            extra+=tuple(k for k in ("parent_candidate_reviews","include_bound_priority") if k in envelope)
        _fields(envelope, fields + (decision_fields if op in ("priority_round_snapshot","literal_priority_round_snapshot") else tool_fields if op in ("tool_choice_round_snapshot","tool_choice_priority_round_snapshot","tool_choice_priority_compact_round_snapshot") else gb1_fields if op=="gb1_check_round_snapshot" else resolution_fields if op=="gb1_resolution_round_snapshot" else held_fields if op=="gb1_held_work_round_snapshot" else ()) + extra)
        searches,sources=envelope["search_snapshots"],envelope["source_snapshots"]
        if (not isinstance(searches,dict) or not isinstance(sources,dict)
                or any(not isinstance(v,list) for v in searches.values())
                or any(v is not None and (not isinstance(v,str) or not v.strip()) for v in sources.values())):
            raise ValueError("explicit bounded search/page snapshots required")
        if op=="pending_decision_fresh_round_snapshot" and searches:
            raise ValueError("fresh recovery does not search")
        capture_search_only=envelope.get("capture_search_only",False)
        if type(capture_search_only) is not bool or (capture_search_only and sources):
            raise ValueError("capture only requires a boolean flag and empty source snapshots")
        captured_search_import=(op=="research_round_snapshot" or op in tool_ops+gb1_ops) and envelope.get("search_result") is not None
        if op in priority_ops:
            if "search_result" in envelope and not isinstance(envelope["search_result"],dict):
                raise ValueError("exact priority search receipt required")
            captured_search_import=("search_result" in envelope or
                (isinstance(envelope["options"],dict) and "search_result" in envelope["options"]))
        if captured_search_import and searches:
            raise ValueError("exact captured search requires empty fresh search snapshots")
        used_search=set();used_read=set()
        readers=dict(search_reader=ExactRoundSearchSnapshotReader(searches,used_search),source_reader=ExactRoundSnapshotReader(sources,used_read),
                     search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        if captured_search_import:readers["search_reader"]=None
        if capture_search_only:readers["source_reader"]=None
        if op=="pending_decision_fresh_round_snapshot":
            result=start_pending_decision_fresh_round(envelope["request"],envelope["waves"],
                *(envelope[k] for k in fresh_fields[:3]),**{k:envelope[k] for k in fresh_fields[3:]},
                options=envelope["options"],source_reader=ExactRoundSnapshotReader(sources,used_read),source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
        elif op in ("priority_round_snapshot","literal_priority_round_snapshot"):
            result=(start_literal_priority if op=="literal_priority_round_snapshot" else start_priority)(envelope["request"],envelope["waves"],*(envelope[k] for k in decision_fields),
                                  directives=envelope["directives"],options=envelope["options"],parent_candidate_reviews=envelope.get("parent_candidate_reviews"),include_bound_priority=envelope.get("include_bound_priority",False),search_result=envelope.get("search_result"),**readers)
        elif op in ("tool_choice_round_snapshot","tool_choice_priority_round_snapshot","tool_choice_priority_compact_round_snapshot"):
            result=(start_tool_choice_compact if op=="tool_choice_priority_compact_round_snapshot" else start_tool_choice)(envelope["request"],envelope["waves"],*(envelope[k] for k in tool_fields),
                                     directives=envelope["directives"],options=envelope["options"],**{k:envelope[k] for k in extra},**readers)
        elif op=="gb1_held_work_round_snapshot":
            if not all(isinstance(envelope[k],str) for k in ("contract_json","candidate_packet_json")):
                raise ValueError("exact held work input JSON text required")
            result=start_held_work(envelope["contract_json"].encode("utf-8"),envelope["contract_sha256"],
                envelope["candidate_packet_json"].encode("utf-8"),envelope["candidate_packet_sha256"],
                **{k:envelope[k] for k in ("origin","as_of","check_ids","waves","directives","options")},**readers,
                search_result=envelope.get("search_result"),capture_search_only=capture_search_only)
        elif op=="gb1_resolution_round_snapshot":
            result=start_resolution_checks(envelope["protected_request_json"].encode("utf-8"),envelope["protected_request_sha256"],
                envelope["resolution_json"].encode("utf-8"),envelope["resolution_sha256"],
                **{k:envelope[k] for k in ("origin","as_of","focus","check_ids","waves","directives","options")},**readers,
                search_result=envelope.get("search_result"),capture_search_only=capture_search_only)
        elif op=="gb1_check_round_snapshot":
            result=start_gb1_checks(envelope["gb1_request_json"].encode("utf-8"),envelope["gb1_request_sha256"],
                envelope["request"],envelope["waves"],envelope["check_ids"],directives=envelope["directives"],
                options=envelope["options"],**readers,search_result=envelope.get("search_result"),capture_search_only=capture_search_only)
        else:
            result=start_round(envelope["request"],envelope["waves"],envelope["directives"],**envelope["options"],**readers,
                search_result=envelope.get("search_result"),capture_search_only=capture_search_only)
        if set(searches)!=used_search or set(sources)!=used_read:
            raise ValueError("snapshots must exactly match actually requested fresh search/read keys")
        return result
    if op=="index_gb1_resolution_completions":
        _fields(envelope,("operation","protected_request_json","protected_request_sha256","resolution_json","resolution_sha256",
                          "origin","as_of","focus","archive","expected_archive_fingerprint","sidecars"))
        return index_resolution_completions(envelope["protected_request_json"].encode("utf-8"),envelope["protected_request_sha256"],
            envelope["resolution_json"].encode("utf-8"),envelope["resolution_sha256"],
            **{k:envelope[k] for k in ("origin","as_of","focus","archive","expected_archive_fingerprint","sidecars")})
    if op=="complete_gb1_held_work_round":
        _fields(envelope,("operation","contract_json","contract_sha256","candidate_packet_json","candidate_packet_sha256",
                          "held_round","notes","expected_fingerprint","recheck_by")+
                (("separate_deadlines",) if "separate_deadlines" in envelope else ()))
        if not all(isinstance(envelope[k],str) for k in ("contract_json","candidate_packet_json")):
            raise ValueError("exact held work input JSON text required")
        return complete_held_work(envelope["contract_json"].encode("utf-8"),envelope["contract_sha256"],
            envelope["candidate_packet_json"].encode("utf-8"),envelope["candidate_packet_sha256"],
            envelope["held_round"],envelope["notes"],expected_fingerprint=envelope["expected_fingerprint"],recheck_by=envelope["recheck_by"],
            separate_deadlines=envelope.get("separate_deadlines",False))
    if op=="complete_gb1_resolution_round":
        _fields(envelope,("operation","protected_request_json","protected_request_sha256","resolution_json",
                          "resolution_sha256","resolution_round","notes","expected_resolution_round_fingerprint","recheck_by")+
                (("separate_deadlines",) if "separate_deadlines" in envelope else ()))
        return complete_resolution_checks(envelope["protected_request_json"].encode("utf-8"),envelope["protected_request_sha256"],
            envelope["resolution_json"].encode("utf-8"),envelope["resolution_sha256"],envelope["resolution_round"],envelope["notes"],
            expected_resolution_round_fingerprint=envelope["expected_resolution_round_fingerprint"],recheck_by=envelope["recheck_by"],
            separate_deadlines=envelope.get("separate_deadlines",False))
    if op == "complete_archived_round":
        _fields(envelope,("operation","archive","round","notes","recheck_by","expected_fingerprint")+
                (("separate_deadlines",) if "separate_deadlines" in envelope else ()))
        return complete_and_archive(envelope["archive"],envelope["round"],envelope["notes"],
            expected_fingerprint=envelope["expected_fingerprint"],recheck_by=envelope["recheck_by"],
            separate_deadlines=envelope.get("separate_deadlines",False))
    if op == "complete_window_recovery_checkpoint_and_archive":
        from execution_workbench_review_recovery_completion import complete_window_recovery_checkpoint_and_archive
        options=("expected_archive_fingerprint","expected_round_fingerprint",
                 "expected_checkpoint_fingerprint","recheck_by")
        if "separate_deadlines" in envelope:options+=("separate_deadlines",)
        _fields(envelope,("operation","archive","round","checkpoint","selections")+options)
        return complete_window_recovery_checkpoint_and_archive(*(envelope[k] for k in
            ("archive","round","checkpoint","selections")),**{k:envelope[k] for k in options})
    if op == "recover_window_recovery_receipts":
        from execution_workbench_review_recovery_completion import recover_window_recovery_receipts
        options=("expected_archive_fingerprint","expected_receipt_fingerprints")
        _fields(envelope,("operation","archive","receipts")+options)
        return recover_window_recovery_receipts(envelope["archive"],envelope["receipts"],
                                               **{k:envelope[k] for k in options})
    if op == "recover_window_recovery_receipt":
        from execution_workbench_review_recovery_completion import recover_window_recovery_receipt
        options=("expected_archive_fingerprint","expected_receipt_fingerprint")
        _fields(envelope,("operation","archive","receipt")+options)
        return recover_window_recovery_receipt(envelope["archive"],envelope["receipt"],
                                              **{k:envelope[k] for k in options})
    if op == "complete_window_review_and_archive":
        from execution_workbench_archive import complete_window_review_and_archive
        options=("expected_fingerprint","expected_round_fingerprint","expected_progress_fingerprint",
                 "max_chars","overlap_chars","max_next_windows","recheck_by")
        if "next_policy" in envelope:options+=("next_policy",)
        if "context_resolutions" in envelope:options+=("context_resolutions",)
        if "separate_deadlines" in envelope:options+=("separate_deadlines",)
        _fields(envelope,("operation","archive","round","results","selections")+options)
        return complete_window_review_and_archive(envelope["archive"],envelope["round"],envelope["results"],
                                                  envelope["selections"],**{k:envelope[k] for k in options})
    if op == "recover_window_review_receipts":
        from execution_workbench_archive import recover_window_review_receipts
        _fields(envelope,("operation","archive","receipt_fingerprints","expected_fingerprint"))
        receipts=recover_window_review_receipts(envelope["archive"],envelope["receipt_fingerprints"],
                                                expected_fingerprint=envelope["expected_fingerprint"])
        return {"receipts":receipts,"receipt_fingerprints":envelope["receipt_fingerprints"],
                "archive_fingerprint":envelope["expected_fingerprint"],"execution_authorized":False}
    if op == "complete_window_review_round":
        from execution_workbench_round import complete_window_review_round
        options=("expected_round_fingerprint","expected_progress_fingerprint","max_chars",
                 "overlap_chars","max_next_windows","recheck_by")
        if "next_policy" in envelope:options+=("next_policy",)
        if "context_resolutions" in envelope:options+=("context_resolutions",)
        if "separate_deadlines" in envelope:options+=("separate_deadlines",)
        _fields(envelope,("operation","round","results","selections")+options)
        return complete_window_review_round(envelope["round"],envelope["results"],envelope["selections"],
                                            **{k:envelope[k] for k in options})
    if op == "preview_round_deadlines":
        from execution_workbench_round_deadlines import preview_round_deadlines
        _fields(envelope, ("operation", "round", "expected_round_fingerprint", "recheck_by"))
        return preview_round_deadlines(envelope["round"],expected_round_fingerprint=envelope["expected_round_fingerprint"],
                                       recheck_by=envelope["recheck_by"])
    if op == "complete_round":
        _fields(envelope, ("operation", "round", "notes", "recheck_by")+
                (("separate_deadlines",) if "separate_deadlines" in envelope else ()))
        return complete_round(envelope["round"],envelope["notes"],recheck_by=envelope["recheck_by"],
                              separate_deadlines=envelope.get("separate_deadlines",False))
    raise ValueError("unsupported offline workbench operation")


# Snapshot operations with an existing native checked search-receipt import.
_PENDING_SEARCH_EXCLUSIVE_OPS=("query_progress_round_snapshot","scope_research_round_snapshot")
_PENDING_SEARCH_SHARED_OPS=("research_round_snapshot","priority_round_snapshot","literal_priority_round_snapshot",
    "tool_choice_round_snapshot","tool_choice_priority_round_snapshot","tool_choice_priority_compact_round_snapshot",
    "gb1_check_round_snapshot","gb1_resolution_round_snapshot","gb1_held_work_round_snapshot")


_STAGED_SEARCH_COLLECTION_OPS={"capture_query_progress_search_snapshot":"query_progress_round_snapshot",
                               "capture_scope_research_search_snapshot":"scope_research_round_snapshot"}


def _capture_collection_operation(original):
    op=original.get("operation")
    if op in _STAGED_SEARCH_COLLECTION_OPS:
        if "capture_search_only" in original:raise ValueError("exclusive staged search has no capture flag")
        return _STAGED_SEARCH_COLLECTION_OPS[op],True
    flag=original.get("capture_search_only",False)
    if type(flag) is not bool:raise ValueError("explicit boolean capture flag required")
    if flag and (op not in _PENDING_SEARCH_SHARED_OPS or op in ("priority_round_snapshot","literal_priority_round_snapshot")):
        raise ValueError("operation has no explicit intentional search capture")
    return op,flag


def _resume_pending_search_envelope(original,original_sha,pending,sources):
    """Rebuild only deterministic transport fields; native replay still owns evidence gates."""
    from execution_intelligence import _fingerprint,NOT_AUTHORIZED
    op,staged=_capture_collection_operation(original)
    original_op=original.get("operation")
    if op not in _PENDING_SEARCH_EXCLUSIVE_OPS+_PENDING_SEARCH_SHARED_OPS or "journal_path" in original:
        raise ValueError("operation has no explicit checked search recovery")
    successful=pending.get("protocol")=="goal5_offline_command_result_v1"
    if successful:
        _fields(pending,("protocol","operation","input_sha256","result"))
        if not staged or pending["operation"]!=original_op or pending["input_sha256"]!=original_sha:
            raise ValueError("intentional capture receipt must match exact original staged input")
        capture=pending["result"]
    else:
        parent_fields=("protocol","operation","input_sha256","status","reason","capture","execution_authorized")
        if "resume_provenance" in pending:parent_fields+=("resume_provenance",)
        _fields(pending,parent_fields)
        if (pending["protocol"]!="goal5_offline_pending_search_receipt_v1" or pending["operation"]!=op
                or pending["input_sha256"]!=original_sha or pending["status"]!="SOURCE_COLLECTION_PENDING"
                or pending["execution_authorized"] is not False or not isinstance(pending["reason"],str)
                or not pending["reason"].strip()):
            raise ValueError("pending receipt must match the exact original input and operation")
        if staged and "resume_provenance" not in pending:
            raise ValueError("pending staged collection requires original capture lineage")
        if "resume_provenance" in pending:
            lineage=pending["resume_provenance"]
            if staged:
                _fields(lineage,("original_operation","parent_search_receipt_sha256","parent_receipt_protocol",
                                "corrected_source_snapshots_sha256","effective_command_fingerprint"))
                if lineage["original_operation"]!=original_op or lineage["parent_receipt_protocol"] not in (
                        "goal5_offline_command_result_v1","goal5_offline_pending_search_receipt_v1"):
                    raise ValueError("pending staged collection lineage differs")
                digests=(lineage[k] for k in ("parent_search_receipt_sha256","corrected_source_snapshots_sha256","effective_command_fingerprint"))
            else:
                _fields(lineage,("parent_pending_sha256","corrected_source_snapshots_sha256","effective_command_fingerprint"))
                digests=lineage.values()
            if any(not isinstance(v,str) or len(v)!=64 or any(c not in "0123456789abcdef" for c in v)
                   for v in digests):
                raise ValueError("malformed pending receipt recovery provenance")
        capture=pending["capture"]
    bound=op=="query_progress_round_snapshot"
    scoped_capture=successful and original_op=="capture_scope_research_search_snapshot"
    pin="preparation" if scoped_capture else "progress_fingerprint" if bound else "query_plan_fingerprint"
    _fields(capture,("protocol",pin,"search_result","round_preview","source_context_authenticated",
                    "execution_authorized","authority","checkpoint_fingerprint"))
    protocol=("goal5_scope_research_search_receipt_v1" if scoped_capture else
              "goal5_bound_query_search_checkpoint_v1" if bound else "goal5_round_search_checkpoint_v1")
    if (capture["protocol"]!=protocol or capture["execution_authorized"] is not False
            or capture["source_context_authenticated"] is not False or capture["authority"]!=NOT_AUTHORIZED
            or capture["checkpoint_fingerprint"]!=_fingerprint({k:v for k,v in capture.items() if k!="checkpoint_fingerprint"})):
        raise ValueError("invalid checked search capture")
    if scoped_capture:
        prep=capture["preparation"]
        if (not isinstance(prep,dict) or prep.get("scope_research_fingerprint")!=original.get("expected_fingerprint")
                or prep.get("scope_research_fingerprint")!=_fingerprint({k:v for k,v in prep.items() if k!="scope_research_fingerprint"})):
            raise ValueError("scope capture preparation differs from exact original")
    preview,search=capture["round_preview"],capture["search_result"]
    if not isinstance(preview,dict) or not isinstance(search,dict):
        raise ValueError("explicit pending preview and search receipt required")
    qp=preview.get("query_plan")
    if (not isinstance(qp,dict) or preview.get("preview_fingerprint")!=_fingerprint({k:v for k,v in preview.items() if k!="preview_fingerprint"})
            or search.get("search_fingerprint")!=_fingerprint({k:v for k,v in search.items() if k!="search_fingerprint"})
            or preview.get("execution_authorized") is not False or preview.get("source_context_authenticated") is not False
            or preview.get("search_result_fingerprint")!=search.get("search_fingerprint")
            or qp.get("query_plan_fingerprint")!=search.get("query_plan_fingerprint")
            or (bound and capture[pin]!=original.get("expected_fingerprint"))
            or (not bound and not scoped_capture and capture[pin]!=search.get("query_plan_fingerprint"))):
        raise ValueError("pending search capture and original scope pins must agree")
    exclusive_stage=original_op in _STAGED_SEARCH_COLLECTION_OPS
    if not isinstance(original.get("options"),dict):raise ValueError("original explicit snapshot operation required")
    if exclusive_stage:
        if "source_snapshots" in original or "search_result" in original:
            raise ValueError("exclusive staged capture accepts only raw search snapshots")
    elif "source_snapshots" not in original or (staged and original["source_snapshots"]!={}):
        raise ValueError("original explicit snapshot operation required")
    if any(v is not None and (not isinstance(v,str) or not v.strip()) for v in sources.values()):
        raise ValueError("corrected source snapshots require text or explicit unavailable null")
    recovered=dict(original,operation=op,source_snapshots=sources)
    if staged:recovered.pop("capture_search_only",None)
    options=dict(original["options"])
    prior=[]
    if "search_result" in original:prior.append(original["search_result"])
    if op in ("priority_round_snapshot","literal_priority_round_snapshot") and "search_result" in options:
        prior.append(options.pop("search_result"))
        recovered["options"]=options
    if len(prior)>1 or (prior and prior[0]!=search):
        raise ValueError("pending receipt differs from original imported search")
    raw=original.get("search_snapshots")
    if prior:
        if (op in _PENDING_SEARCH_EXCLUSIVE_OPS and "search_snapshots" in original) or (op in _PENDING_SEARCH_SHARED_OPS and raw!={}):
            raise ValueError("original receipt import cannot also contain raw search snapshots")
    else:
        planned=qp.get("queries")
        if (not isinstance(raw,dict) or any(not isinstance(v,list) for v in raw.values())
                or not isinstance(planned,list) or not planned or any(not isinstance(q,dict) or not isinstance(q.get("phrase"),str) for q in planned)
                or set(raw)!={q["phrase"] for q in planned}):
            raise ValueError("original exact raw search snapshot keys required")
        from execution_workbench_queries import _normalized_search_row
        if (search.get("capture_origin")!="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT" or
                search.get("queries")!=[_normalized_search_row(q,raw[q["phrase"]]) for q in planned]):
            raise ValueError("pending search differs from exact original raw snapshots")
    if op in _PENDING_SEARCH_EXCLUSIVE_OPS:
        recovered.pop("search_snapshots",None)
    else:
        recovered["search_snapshots"]={}
    recovered["search_result"]=search
    return recovered


def _load_local_private_json_file(path,expected_sha256,*,label):
    from execution_intelligence import _read_private_exact_json
    from execution_workbench_gb1_recovery import MAX_MANIFEST_BYTES
    return _read_private_exact_json(path,expected_sha256,label=label,limit=MAX_MANIFEST_BYTES+256)


def _load_local_joint_checkpoint_file(path,expected_sha256):
    """Read only an explicitly named private canonical local checkpoint file."""
    from execution_workbench_gb1_resolution import _canonical
    raw,checkpoint=_load_local_private_json_file(path,expected_sha256,label="checkpoint")
    if raw!=_canonical(checkpoint):
        raise ValueError("expected standalone canonical checkpoint file")
    return checkpoint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--recovery-manifest-only",action="store_true",
                        help="Write the exact standalone local G2 receipt recovery carrier (no wrapper); refuses absent routes.")
    parser.add_argument("--checkpoint-only",action="store_true",
                        help="Write only the canonical private joint receipt checkpoint for start/append.")
    parser.add_argument("--checkpoint-file",type=Path,
                        help="Explicit private canonical joint checkpoint file for a delta append or native export.")
    parser.add_argument("--checkpoint-sha256",help="Exact SHA-256 of the separately supplied checkpoint file.")
    receipt_file=parser.add_mutually_exclusive_group()
    receipt_file.add_argument("--pending-search-file",type=Path,help="Private exact pending or staged search receipt.")
    receipt_file.add_argument("--search-receipt-file",dest="pending_search_file",type=Path,help="Private exact staged or pending search receipt.")
    receipt_sha=parser.add_mutually_exclusive_group()
    receipt_sha.add_argument("--pending-search-sha256",help="Exact bytes SHA-256 of the pending or staged receipt.")
    receipt_sha.add_argument("--search-receipt-sha256",dest="pending_search_sha256",help="Exact bytes SHA-256 of the staged or pending search receipt.")
    parser.add_argument("--source-snapshots-file",type=Path,help="Private corrected URL-to-text-or-null snapshot map.")
    parser.add_argument("--source-snapshots-sha256",help="Exact bytes SHA-256 of the corrected snapshot map.")
    args = parser.parse_args()
    try:
        # Reject deterministically unusable destinations before loading private
        # inputs, imports or research callbacks. The atomic writer still owns
        # the later race/no-clobber check; journals recheck before mutation.
        if args.output.exists() or args.output.is_symlink():
            raise FileExistsError("unused private receipt output path required")
        if not args.output.parent.is_dir():
            raise FileNotFoundError("private receipt output parent directory must exist")
        attached=(args.pending_search_file,args.pending_search_sha256,args.source_snapshots_file,args.source_snapshots_sha256)
        resume=any(v is not None for v in attached)
        resume_provenance=None
        if resume:
            if not all(v is not None for v in attached) or args.checkpoint_only or args.recovery_manifest_only or args.checkpoint_file is not None or args.checkpoint_sha256 is not None:
                raise ValueError("pending search recovery requires both private file/digest pairs and normal receipt mode")
            _,original=_load_local_private_json_file(args.input,args.sha256,label="original command")
            _,pending=_load_local_private_json_file(args.pending_search_file,args.pending_search_sha256,label="pending receipt")
            _,sources=_load_local_private_json_file(args.source_snapshots_file,args.source_snapshots_sha256,label="corrected snapshots")
            envelope=_resume_pending_search_envelope(original,args.sha256,pending,sources)
            from execution_intelligence import _fingerprint
            _,staged=_capture_collection_operation(original)
            if staged:
                resume_provenance=dict(original_operation=original["operation"],parent_search_receipt_sha256=args.pending_search_sha256,
                    parent_receipt_protocol=pending["protocol"],corrected_source_snapshots_sha256=args.source_snapshots_sha256,
                    effective_command_fingerprint=_fingerprint(envelope))
            else:
                resume_provenance=dict(parent_pending_sha256=args.pending_search_sha256,
                    corrected_source_snapshots_sha256=args.source_snapshots_sha256,effective_command_fingerprint=_fingerprint(envelope))
        else:
            envelope = _exact_json(args.input.read_bytes(), args.sha256)
        op=envelope.get("operation")
        if args.checkpoint_only and (args.recovery_manifest_only or op not in
                ("start_gb1_joint_receipt_checkpoint","append_gb1_joint_receipt_checkpoint")):
            raise ValueError("checkpoint-only requires start/append and cannot be combined with manifest-only")
        if (args.checkpoint_file is None)!=(args.checkpoint_sha256 is None):
            raise ValueError("explicit checkpoint file and exact file SHA-256 must be supplied together")
        if args.checkpoint_file is not None:
            if op=="append_gb1_joint_receipt_checkpoint":
                _fields(envelope,("operation","checkpoint_fingerprint","originals"))
            elif op=="export_gb1_joint_receipt_checkpoint_manifest":
                _fields(envelope,("operation","checkpoint_fingerprint","family"))
            elif op=="inspect_gb1_joint_receipt_checkpoint":
                _fields(envelope,("operation","checkpoint_fingerprint"))
            else:raise ValueError("separate checkpoint file requires explicit delta append, inspection or native export")
            envelope=dict(envelope,checkpoint=_load_local_joint_checkpoint_file(args.checkpoint_file,args.checkpoint_sha256))
        recovery=op in ("prepare_gb1_receipt_recovery_manifest","prepare_gb1_work_event_receipt_recovery_manifest")
        checkpoint_export=envelope.get("operation")=="export_gb1_joint_receipt_checkpoint_manifest"
        if args.recovery_manifest_only and not (recovery or checkpoint_export):
            raise ValueError("standalone recovery carrier requires an explicit GB1 recovery operation")
        # Every explicit journal-path envelope uses the same private receipt
        # preflight, including future read-only preparation operations.
        journal_command=("journal_path" in envelope or op in AUTOMATION_JOURNAL_COMMANDS
                         or op in ("prepare_persisted_automation_resolution","prepare_persisted_automation_conflict_review",
                                   "verify_automation_journal_transition","prepare_persisted_automation_attempts","append_prepared_automation_attempts","verify_prepared_automation_attempts","prepare_persisted_automation_exhaustion_review"))
        if journal_command:
            # An already occupied or aliased receipt path is a known failure,
            # not a reason to mutate a fixture journal before refusing it.
            journal_path=envelope.get("journal_path")
            if not isinstance(journal_path,str) or not journal_path.strip():
                raise ValueError("explicit local synthetic journal path required")
            journal=Path(journal_path)
            if args.output.exists() or args.output.is_symlink():
                raise FileExistsError("new local fixture receipt path required")
            canonical_journal=journal.resolve()
            reserved={canonical_journal,*(Path(str(canonical_journal)+suffix)
                                        for suffix in ("-journal","-wal","-shm"))}
            if args.output.resolve() in reserved or args.input.resolve() in reserved:
                raise ValueError("fixture command and receipt must not alias the journal or SQLite sidecars")
            if not args.output.parent.is_dir():
                raise FileNotFoundError("fixture receipt parent directory must exist")
            if journal.exists():
                info=journal.lstat()
                if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode)&0o077 or (
                    hasattr(os,"geteuid") and info.st_uid!=os.geteuid()):
                    raise ValueError("existing fixture journal must be an owner-private regular file")
        pending_search = False
        try:
            result = dispatch(envelope)
        except SearchReceiptPending as exc:
            # The checked adapter has already completed an exact search.
            # Preserve the original checkpoint across the process boundary
            # without advertising collection success or publishing private
            # evidence to stdout/stderr. Invalid/uncaptured searches still
            # follow the ordinary error path. No second capture or replay.
            if journal_command or args.checkpoint_only or args.recovery_manifest_only or args.checkpoint_file is not None:
                raise ValueError("pending search requires a normal offline receipt") from exc
            pending_search = True
            output = {"protocol": "goal5_offline_pending_search_receipt_v1",
                      "operation": op, "input_sha256": args.sha256,
                      "status": "SOURCE_COLLECTION_PENDING", "reason": exc.reason,
                      "capture": exc.capture, "execution_authorized": False}
        else:
            output = {"protocol": "goal5_offline_command_result_v1", "operation": op,
                      "input_sha256": args.sha256, "result": result}
        if args.checkpoint_file is not None:
            output["attached_checkpoint_file_sha256"]=args.checkpoint_sha256
        if resume_provenance is not None:
            output["resume_provenance"]=resume_provenance
        if args.checkpoint_only:
            from execution_workbench_gb1_resolution import _canonical
            from execution_workbench_gb1_recovery import MAX_MANIFEST_BYTES
            raw=_canonical(result["checkpoint"])
            if len(raw)>MAX_MANIFEST_BYTES+256:raise ValueError("checkpoint file exceeds byte bound")
        elif args.recovery_manifest_only:
            from execution_workbench_gb1_resolution import _canonical
            from execution_workbench_gb1_recovery import MAX_MANIFEST_BYTES
            if checkpoint_export and not result["raw_manifest_allowed"]:
                raise ValueError("checkpoint raw carrier held; retain joint diagnostics and inspect native address/version holds")
            manifest=result["manifest"]
            if manifest is None or result["status"] in ("HOLD_NO_EXTERNAL_RECEIPTS_REQUESTED","HOLD_NO_RECOVERABLE_ORIGINAL_ADDRESSES"):
                raise ValueError("no current original receipt addresses; inspect held diagnostics instead")
            raw=_canonical(manifest)
            if len(raw)>MAX_MANIFEST_BYTES:raise ValueError("recovery carrier exceeds G2 byte bound")
        else:
            raw=(json.dumps(output, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode("utf-8")
        # Every command may carry commercially sensitive scopes, source
        # quotes or receipt references. Publish only complete owner-private
        # bytes through the existing atomic no-clobber owner.
        try:
            _publish_private_receipt(args.output,raw)
        except OSError as exc:
            if journal_command:
                if op in ("initialize_automation_journal","append_automation_journal","append_prepared_automation_attempts"):
                    raise OSError("fixture journal may already be committed; inspect exact journal and output, use a new receipt path, never reset") from exc
                raise OSError("read-only fixture receipt publication uncertain; inspect output or repeat the exact inspection/preparation with a new receipt path") from exc
            raise
        if pending_search:
            parser.exit(1,"Source collection pending; exact search checkpoint published to the requested private output. Correct source configuration and resume with the captured search receipt.\n")
        if op in ("prepare_source_population","import_source_population_snapshots",
                  "prepare_source_population_review","apply_source_population_review") and (
                result["intake_error_count"] or result.get("missing_group_count",0) or result.get("review_error_count",0)):
            # All case and source errors are already in the complete private receipt.
            raise SystemExit(1)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
