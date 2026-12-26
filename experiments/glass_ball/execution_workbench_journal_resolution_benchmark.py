"""Matched offline comparison of full exact history export and direct journal.

Both routes validate the same saved state and explicit choices. Count event
records and canonical history payload bytes passed by the caller (not disk IO,
internal CPU, elapsed time, or measured human effort).
"""
import json
from execution_dry_state import _canonical,_read_fixture_scenario
from execution_workbench_automation import (
    prepare_fixture_resolution,prepare_persisted_fixture_resolution,PROTOCOL,STATE_PROTOCOL)
from execution_workbench_automation_benchmark import CASES
from execution_workbench_resolution_preparation_benchmark import _exercise

def _compare(path,args,b,history,selections,prior):
    raw=path.read_bytes()
    exported=_read_fixture_scenario(path,b,state_protocol=STATE_PROTOCOL,scenario_protocol=PROTOCOL)
    assert exported["events"]==history
    baseline=prepare_fixture_resolution(*args,exported,selections)
    direct=prepare_persisted_fixture_resolution(path,*args,selections)
    return direct,dict(exact_preparation_match=direct==baseline==prior,
        journal_bytes_unchanged=raw==path.read_bytes(),
        baseline_history_records=len(exported["events"]),direct_history_records=0,
        baseline_history_payload_bytes=len(_canonical(exported).encode("utf-8")),
        direct_history_payload_bytes=0,direct_journal_path_fields=1)

def evaluate():
    cases=[_exercise(case,i,journal_compare=_compare) for i,case in enumerate(CASES)]
    rows=[r for c in cases for r in c["stages"]]
    total=lambda k:sum(r[k] for r in rows)
    return dict(protocol="goal5_controlled_journal_resolution_comparison_v1",cases=cases,
        stages=len(rows),exact_preparation_matches=total("exact_preparation_match"),
        exact_event_trace_matches=total("exact_event_and_trace_match"),
        pending_matches=total("expected_pending_match"),
        attempt_count_matches=total("historical_attempt_count_match"),
        journal_bytes_unchanged=total("journal_bytes_unchanged"),
        baseline_history_records=total("baseline_history_records"),
        direct_history_records=total("direct_history_records"),
        baseline_history_payload_bytes=total("baseline_history_payload_bytes"),
        direct_history_payload_bytes=total("direct_history_payload_bytes"),
        direct_journal_path_fields=total("direct_journal_path_fields"),
        resolution_attempts=total("new_fixture_attempts"),external_effects=total("external_effects"),
        retry_rule_matches=sum(c["retry_rule_match"] is True for c in cases),
        actual_cash=None,actual_human_minutes=None,actual_superiority_proven=False,execution_authorized=False,
        comparison="Caller-transferred canonical history records/bytes only; local history is still read and validated internally.")
if __name__=="__main__":print(json.dumps(evaluate(),sort_keys=True,indent=2))
