"""Measure observed overlapping model request latency without treating it as GPU utilization.

Old receipts contain only durations: do not invent intervals or candidate IDs
for them. New attempt-v1 receipts carry a process/session monotonic interval,
logical request ID and candidate/dossier identity. Different sessions are never
merged on a single monotonic clock.
"""
import argparse
from collections import defaultdict
import json
from math import isfinite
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


def text_id(value):
    return isinstance(value,str) and bool(value.strip())


def attempt_valid(row):
    trace=row.get('trace')
    start=row.get('attempt_started_monotonic_ns')
    stop=row.get('attempt_finished_monotonic_ns')
    return (isinstance(trace,dict) and text_id(trace.get('session_id'))
            and text_id(row.get('logical_call_id')) and type(row.get('attempt')) is int and row['attempt']>0
            and type(start) is int and type(stop) is int and 0<=start<=stop
            and all(trace.get(k) is None or text_id(trace[k]) for k in ('step','candidate','dossier_id')))


PUB_VERSION='ledger-publication-v1'
APPEND_KEYS=('dossier_append_lock_requested_monotonic_ns',
             'dossier_append_lock_acquired_monotonic_ns','dossier_append_finished_monotonic_ns')
FINAL_KEYS=('publication_lock_requested_monotonic_ns','publication_lock_acquired_monotonic_ns',
            'finished_monotonic_ns','ledger_persist_started_monotonic_ns','ledger_persist_finished_monotonic_ns')


def publication_intervals(row):
    # A failed investigation has no successful append, but can still durably
    # publish an error row and ledger. No interval inferred from integer seconds.
    error='error' in row
    if error and any(k in row for k in APPEND_KEYS):
        return None
    keys=('started_monotonic_ns',)+(() if error else APPEND_KEYS)+FINAL_KEYS
    times=[row.get(k) for k in keys]
    if (not all(text_id(row.get(k)) for k in ('name','session_trace_id','dossier_trace_id'))
        or (error and 'verdict' in row) or (not error and not text_id(row.get('verdict')))
        or any(type(t) is not int or t<0 for t in times)
        or times!=sorted(times)):
        return None
    start=times[0]
    request,acquire,finished,persist_start,persist_stop=times[-5:]
    waits=[(request,acquire)]
    locked=[(acquire,persist_stop)]
    candidate_end=request
    if not error:
        app_request,app_acquire,app_stop=times[1:4]
        waits.append((app_request,app_acquire))
        locked.append((app_acquire,app_stop))
        candidate_end=app_request
    return {'persist':(persist_start,persist_stop),'waits':waits,'locked':locked,
            'candidate_window':(start,candidate_end)}


def publication_attribution(rows,publications):
    reports={}
    candidates=defaultdict(list)
    calls=defaultdict(list)
    reasons=defaultdict(set)
    legacy=invalid=0
    for row in publications:
        if not isinstance(row,dict):
            invalid+=1
            continue
        version=row.get('publication_clock_version')
        if version is None and not any(k in row for k in APPEND_KEYS+FINAL_KEYS
                                       if k!='finished_monotonic_ns'):
            legacy+=1
            continue
        session=row.get('session_trace_id')
        info=publication_intervals(row) if version==PUB_VERSION else None
        if info is None:
            invalid+=1
            if text_id(session):
                reasons[session].add('MALFORMED_OR_UNSUPPORTED_PUBLICATION')
            continue
        candidates[session].append((row,info))
    legacy_attempts=bad_attempts=0
    for row in rows:
        if not isinstance(row,dict):
            bad_attempts+=1
            continue
        if row.get('clock_version')!='attempt-v1':
            legacy_attempts+=1
            continue
        if not attempt_valid(row):
            bad_attempts+=1
            trace=row.get('trace')
            if isinstance(trace,dict) and text_id(trace.get('session_id')):
                reasons[trace['session_id']].add('MALFORMED_ATTEMPT')
            continue
        calls[row['trace']['session_id']].append(row)

    def seconds(ns): return round(ns/1e9,9)
    for session in sorted(set(candidates)|set(calls)|set(reasons)):
        pubs=candidates[session]
        attempts=calls[session]
        issues=reasons[session]
        by_id={}
        for row,info in pubs:
            dossier=row['dossier_trace_id']
            if dossier in by_id:issues.add('DUPLICATE_PUBLICATION_IDENTITY')
            by_id[dossier]=(row['name'],info)
        attempt_ids=set()
        observed={}
        all_model=[]
        for row in attempts:
            key=(row['logical_call_id'],row['attempt'])
            if key in attempt_ids:issues.add('DUPLICATE_ATTEMPT_IDENTITY')
            attempt_ids.add(key)
            trace=row['trace']
            dossier=trace.get('dossier_id')
            name=trace.get('candidate')
            interval=(row['attempt_started_monotonic_ns'],row['attempt_finished_monotonic_ns'])
            all_model.append(interval)
            if dossier is None and name is None:continue  # session-wide scheduling request
            if not text_id(dossier) or not text_id(name):
                issues.add('INCOMPLETE_CANDIDATE_ATTEMPT_IDENTITY')
                continue
            if dossier in observed and observed[dossier]!=name:
                issues.add('CONFLICTING_CANDIDATE_ATTEMPT_IDENTITY')
            observed[dossier]=name
            if dossier in by_id:
                expected,info=by_id[dossier]
                start,stop=info['candidate_window']
                if name!=expected or interval[0]<start or interval[1]>stop:
                    issues.add('ATTEMPT_PUBLICATION_SCOPE_OR_CLOCK_MISMATCH')
        locked=sorted(x for _,info in pubs for x in info['locked'])
        # Both append and final persist run under the same lock. Overlap
        # contradicts this producer contract; unknown later output work is
        # intentionally outside these recorded intervals.
        if any(a[1]>b[0] for a,b in zip(locked,locked[1:])):
            issues.add('OVERLAPPING_SERIALIZED_LOCK_INTERVALS')
        rr={'valid_publications':len(pubs),
            'error_publications':sum('error' in row for row,_ in pubs),
            'observed_valid_model_attempts':len(attempts),
            'matched_candidate_attempt_identities':len(set(observed)&set(by_id)),
            'observed_candidate_attempt_identities_without_valid_publication':len(set(observed)-set(by_id)),
            'publication_identities_without_candidate_attempt':len(set(by_id)-set(observed))}
        if issues:
            reports[session]=dict(rr,status='INVALID_SESSION_PUBLICATION_ATTRIBUTION',reasons=sorted(issues),
                valid_publications=0,individually_well_formed_publication_rows=len(pubs))
            continue
        if not pubs:
            reports[session]=dict(rr,status='NO_VALID_PUBLICATION_INTERVALS')
            continue
        persist=[info['persist'] for _,info in pubs]
        wait=[x for _,info in pubs for x in info['waits']]
        writes=union_ns(persist)
        model=union_ns(all_model)
        combined=union_ns(persist+all_model)
        reports[session]=dict(rr,status='OBSERVED_PUBLICATION_INTERVALS',
            ledger_persist_union_seconds=seconds(writes),
            worker_lock_wait_aggregate_seconds=seconds(sum(b-a for a,b in wait)),
            worker_lock_wait_union_seconds=seconds(union_ns(wait)),
            observed_model_request_union_seconds=seconds(model) if attempts else None,
            ledger_model_request_overlap_seconds=seconds(writes+model-combined) if attempts else None,
            ledger_or_model_request_union_seconds=seconds(combined) if attempts else None)
    return {'protocol':'goal4-publication-attribution-v1',
            'supplied_publication_rows':legacy+invalid+sum(map(len,candidates.values())),
            'legacy_publication_rows_without_intervals':legacy,
            'invalid_publication_rows':invalid,
            'legacy_model_attempt_rows_without_intervals':legacy_attempts,
            'invalid_model_attempt_rows':bad_attempts,'sessions':reports,
            'limits':'Observed completed intervals only. A candidate attempt without a valid publication is unresolved in the supplied receipts, not proof of termination, interruption or a missing ledger write. Completely unlogged work is unobservable. Worker waits can overlap each other and model requests; never add them to paid wall time. No later output/queue work, GPU utilization or cost attribution claimed.'}


def attribution(rows,publications=None):
    if publications is not None:
        rows=list(rows)
    sessions=defaultdict(list)
    old=0
    invalid=0
    aggregate_seconds=0.0
    invalid_duration=0
    for row in rows:
        if not isinstance(row,dict):
            invalid+=1
            invalid_duration+=1
            continue
        try:
            duration=float(row.get('seconds') or 0)
            if isfinite(duration) and duration>=0:aggregate_seconds+=duration
            else:invalid_duration+=1
        except (ValueError,TypeError,OverflowError):
            invalid_duration+=1
        if row.get('clock_version')!='attempt-v1':
            old+=1
            continue
        if not attempt_valid(row):
            invalid+=1
            continue
        sessions[row['trace']['session_id']].append(row)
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
    result={'recorded_attempts_aggregate_seconds':round(aggregate_seconds,2),
        'legacy_attempts_without_intervals':old,'invalid_or_unscoped_attempts':invalid,
        'sessions':report,
        'limits':'Request-in-flight is not GPU utilization, server service time, complete paid wall time, or standalone attributable cost. Unlogged interrupted attempts cannot be counted. Stage unions overlap; never sum them as paid wall time.'}
    if invalid_duration:
        result['invalid_reported_duration_rows']=invalid_duration
    if publications is not None:
        result['publication_attribution']=publication_attribution(rows,publications)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('calls',type=Path)
    p.add_argument('--publications',type=Path,help='Exact investigations.json receipt (optional)')
    a=p.parse_args()
    pubs=json.loads(a.publications.read_text()) if a.publications is not None else None
    if a.publications is not None and not isinstance(pubs,list):
        p.error('publications receipt must be a JSON list')
    with a.calls.open() as source:
        print(json.dumps(attribution((json.loads(line) for line in source),pubs),indent=2))
