"""Conservative, CPU-only paid queue admission policy.

Reference timing from completed exact V5 runs 51733240930 (10 in ~317 s)
and 51752576246 (8 in ~255 s). These were concurrent, one-round batches;
1.9 tasks/min is a planning proxy, not a promised live throughput rate.
Independent preflight authority, budget, approval, and commercial
qualification are separate and mandatory. This policy can only HOLD.
"""
from decimal import Decimal, ROUND_CEILING

WIDTH = 9
MAX_FOCUS = 36  # existing protected V5 review/CPU first-pass bound
MIN_WAVES = 3   # avoid repeating the 8–11 minute startup for one short wave
RATE = Decimal('1.9')
MIN_USE_FRACTION = Decimal('0.8')
# Existing executor reserves 150 seconds plus 420 seconds to launch a round.
RESERVE_MINUTES = Decimal('9.5')


def workload_decision(ready, total, minutes):
    if (any(type(x) is not int for x in (ready,total,minutes))
        or not 0 <= ready <= total <= 140 or not 10 <= minutes <= 180):
        raise ValueError('invalid bounded queue or time window')
    required=max(WIDTH*MIN_WAVES, int((max(Decimal(0),Decimal(minutes)-RESERVE_MINUTES)
                                    * RATE * MIN_USE_FRACTION).to_integral_value(rounding=ROUND_CEILING)))
    return {
        'decision':'WORKLOAD_SUFFICIENT_ESTIMATE_ONLY' if ready>=required else 'HOLD_INSUFFICIENT_REVIEWED_WORK',
        'reviewed_ready':ready, 'prepared_total':total, 'required_ready':required,
        'unreviewed_deferred':total-ready, 'requested_model_minutes':minutes,
        'rate_reference_tasks_per_minute':str(RATE), 'dispatch_reserve_minutes':str(RESERVE_MINUTES),
        'policy':'three full waves and 80% of usable window at historical proxy; no guarantee of elapsed time',
        'reference_runs':[51733240930,51752576246],
        'commercial_qualification':False,'rental_authorized':False,
    }


def source_only_workload(source_ready, total, minutes):
    """Source-reviewed scopes are not independently admitted difficult tasks.

    Keep the original arithmetic comparator for diagnostic planning until a
    protected, prerequisite-complete exclusive-task review exists. No hard
    task readiness can be inferred solely from source review.
    """
    comparator = workload_decision(source_ready, total, minutes)
    result = workload_decision(0, total, minutes)
    return {**result, 'decision': 'HOLD_MISSING_AUTHENTICATED_EXCLUSIVE_TASK_REVIEW',
            'source_ready': source_ready, 'source_only_comparator': comparator,
            'policy': 'source-ready scopes require exact task and prerequisite review; zero hard-task readiness inferred'}
