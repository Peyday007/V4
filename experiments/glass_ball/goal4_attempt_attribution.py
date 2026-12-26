"""Measure observed overlapping model request latency without treating it as GPU utilization.

Old receipts contain only durations: do not invent intervals or candidate IDs
for them. New attempt-v1 receipts carry a process/session monotonic interval,
logical request ID and candidate/dossier identity. Different sessions are never
merged on a single monotonic clock.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path


def union_ns(intervals):
    end=None
    total=0
    for start,stop in sorted(intervals):
        if end is None or start>end:
            total+=stop-start
            end=stop
        elif stop>end:
            total+=stop-end
            end=stop
    return total


def attribution(rows):
    sessions=defaultdict(list)
    old=0
    invalid=0
    aggregate_seconds=0.0
    for row in rows:
        aggregate_seconds+=float(row.get('seconds') or 0)
        if row.get('clock_version')!='attempt-v1':
            old+=1
            continue
        trace=row.get('trace') or {}
        start=row.get('attempt_started_monotonic_ns')
        stop=row.get('attempt_finished_monotonic_ns')
        if (not isinstance(trace.get('session_id'),str) or not trace['session_id']
            or not isinstance(row.get('logical_call_id'),str) or not row['logical_call_id']
            or type(start) is not int or type(stop) is not int or stop<start):
            invalid+=1
            continue
        sessions[trace['session_id']].append(row)
    report={}
    for session,attempts in sessions.items():
        # Reject a duplicate attempt identity rather than double-count it.
        identities={(r['logical_call_id'],r.get('attempt')) for r in attempts}
        if len(identities)!=len(attempts):
            report[session]={'status':'INVALID_DUPLICATE_ATTEMPT_IDENTITY'}
            continue
        def describe(batch):
            intervals=[(r['attempt_started_monotonic_ns'],r['attempt_finished_monotonic_ns']) for r in batch]
            return {'attempts':len(batch),
                'logical_calls':len({r['logical_call_id'] for r in batch}),
                'failed_attempts':sum('error' in r for r in batch),
                'aggregate_request_seconds':round(sum(b-a for a,b in intervals)/1e9,6),
                'request_in_flight_union_seconds':round(union_ns(intervals)/1e9,6)}
        steps=defaultdict(list)
        dossiers=defaultdict(list)
        for r in attempts:
            trace=r['trace']
            steps[trace.get('step') or 'UNKNOWN'].append(r)
            if trace.get('dossier_id'):
                dossiers[(trace.get('candidate'),trace['dossier_id'])].append(r)
        report[session]=dict(describe(attempts),status='OBSERVED_COMPLETED_ATTEMPT_INTERVALS',
            by_step={k:describe(v) for k,v in steps.items()},
            by_dossier=[dict(describe(v),candidate=k[0],dossier_id=k[1]) for k,v in dossiers.items()])
    return {'recorded_attempts_aggregate_seconds':round(aggregate_seconds,2),
        'legacy_attempts_without_intervals':old,'invalid_or_unscoped_attempts':invalid,
        'sessions':report,
        'limits':'Request-in-flight is not GPU utilization, server service time, complete paid wall time, or standalone attributable cost. Unlogged interrupted attempts cannot be counted. Stage unions overlap; never sum them as paid wall time.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('calls',type=Path)
    with p.parse_args().calls.open() as source:
        print(json.dumps(attribution(json.loads(line) for line in source),indent=2))
