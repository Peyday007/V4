"""Replay explicitly supplied historical or synthetic ledger cases offline.

Baseline is the existing validated public single-case intake for every
preassigned case, with no artificial repeated calls within a case. Batch
reuses the same exact parse. Measure actual local wall/CPU and parse calls,
not human/research-provider time, commercial quality or superiority.
No selection, ranking, source fetch or outcome promotion.
"""
import time
from unittest.mock import patch

import execution_intelligence as e


def _case_result(result):
    # Compare the whole canonical output, including all history, original
    # scope, unknowns and authority boundaries; never report case details.
    return dict(status="CONTEXT_ONLY",fingerprint=e._fingerprint(result),
                refs=len(result["source_references"]),
                levers=len(result["packet"]["research"]))


def _case_error(error):
    return dict(status="INTAKE_ERROR",fingerprint=e._fingerprint({"error":error}),
                refs=0,levers=0)


def measure_explicit_ledger_batch(ledger_bytes,candidates,*,expected_ledger_sha256,
                                  fixture_origin):
    if fixture_origin not in ("HISTORICAL_PUBLIC_FIXTURE","SYNTHETIC_FIXTURE"):
        raise ValueError("explicit offline fixture label required")
    ids=list(e._ids(candidates))
    if not 1<=len(ids)<=128 or len(ids)!=len(set(ids)):
        raise ValueError("bounded unique preassigned case IDs required")
    # Fail early for changed shared bytes; this outside-timing check is
    # common to both arms, whose actual validation calls are counted below.
    e._exact_json(ledger_bytes,expected_ledger_sha256)
    baseline=[]
    with patch.object(e,"_exact_json",wraps=e._exact_json) as parser:
        wall=time.perf_counter_ns();cpu=time.process_time_ns()
        for candidate in ids:
            try:
                result=e.ledger_research_intake(ledger_bytes,candidate,
                                                expected_ledger_sha256=expected_ledger_sha256)
            except ValueError as exc:
                baseline.append(_case_error(str(exc)))
            else:
                baseline.append(_case_result(result))
        baseline_time=dict(wall_ns=time.perf_counter_ns()-wall,cpu_ns=time.process_time_ns()-cpu,
                           exact_json_calls=parser.call_count)
    with patch.object(e,"_exact_json",wraps=e._exact_json) as parser:
        wall=time.perf_counter_ns();cpu=time.process_time_ns()
        out=e.ledger_research_intake_batch(ledger_bytes,ids,
                                          expected_ledger_sha256=expected_ledger_sha256)
        if [row["candidate"] for row in out["cases"]]!=ids:
            raise ValueError("batch did not preserve exact eligible population")
        batch=[_case_result(row["result"]) if row["status"]=="CONTEXT_ONLY"
               else _case_error(row["error"]) for row in out["cases"]]
        batch_time=dict(wall_ns=time.perf_counter_ns()-wall,cpu_ns=time.process_time_ns()-cpu,
                        exact_json_calls=parser.call_count)
    def count(rows,timing):
        return dict(**timing,context_count=sum(r["status"]=="CONTEXT_ONLY" for r in rows),
                    intake_error_count=sum(r["status"]=="INTAKE_ERROR" for r in rows),
                    source_occurrences=sum(r["refs"] for r in rows),
                    research_levers=sum(r["levers"] for r in rows))
    return dict(protocol="goal5_explicit_ledger_batch_offline_measurement_v1",
                fixture_origin=fixture_origin,ledger_sha256=expected_ledger_sha256,
                assigned_population_fingerprint=e._fingerprint(ids),assigned_count=len(ids),
                exact_output_count=sum(a==b for a,b in zip(baseline,batch,strict=True)),
                baseline=count(baseline,baseline_time),batch=count(batch,batch_time),
                context_semantic_quality_measured=False,real_research_time_measured=False,
                human_time_measured=False,commercial_superiority_proven=False,
                external_source_reads=0,execution_authorized=False)
