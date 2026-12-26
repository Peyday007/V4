"""Read-only arithmetic for an exact externally recovered acquisition export.

This is a consumer, not an observation ledger, source verifier or authority.
The upstream observation owner must supply deduplicated identities and actual
receipt lineage. Even internally consistent event exports do not prove them.
"""
from collections import Counter
from datetime import date
from fractions import Fraction
from decimal import Decimal, InvalidOperation
import json
import re

from planning import binomial_upper_tail

PROTOCOL='gb1_acquisition_observation_export_v1'
MAX_ROWS=10000
EXPORT_CONTRACT={
    'protocol':PROTOCOL,
    'fields':['protocol','cohort_scope','cohort_id','first_contact_on','last_contact_on','observed_through','prospects','remaining_reachable_ids'],
    'prospect_fields':['buyer_id','delivery_status','contact','reply','paid','accepted','cleared','refund'],
    'event_fields':['id','on','recorded_on'],
    'delivery_statuses':['DELIVERED','BOUNCED','UNKNOWN'],
    'treatment':'Read-only exact-scope stage projection from an authorized observation owner; one distinct eligible buyer row, distinct occurrence IDs; null absent stage. Dates YYYY-MM-DD; include occurrence and recording dates. Observed-through matches current objective as-of; the as-of day is not assumed complete. Remaining reachable IDs are uncontacted exact-horizon pool declarations, not paid demand. Recover the exact same receipt address in joint and all five local claims; retain other supporting and contrary receipts separately. No synthetic export or aggregate-to-row inference.'
}
EVENTS=('contact','reply','paid','accepted','cleared','refund')
ROOT={'protocol','cohort_scope','cohort_id','first_contact_on','last_contact_on',
      'observed_through','prospects','remaining_reachable_ids'}
DENIED={'evidence_verified':False,'receipt_authenticated':False,'semantic_scope_verified':False,
        'forecasts_verified':False,'execution_authorized':False,
        'authority':'RECOVERED_EXPORT_CLAIMS_ARITHMETIC_ONLY; NO AUTHENTICATED OBSERVATION OR INDEPENDENT FORECAST PROOF'}


def result(status,**kw):return dict(DENIED,status=status,**kw)


def unique_json(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate JSON field')
        d[k]=v
    return d


def day(v):
    if not isinstance(v,str):raise ValueError('canonical observation date required')
    d=date.fromisoformat(v)
    if d.isoformat()!=v:raise ValueError('canonical observation date required')
    return d


def ident(v):
    if not isinstance(v,str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9:_./-]{0,159}',v) is None:
        raise ValueError('canonical opaque identity required')
    return v


def rate(v):
    n=Decimal(str(v))
    if not n.is_finite() or not 0<=n<=1:raise ValueError('invalid modeled fraction')
    return Fraction(n)


def ratio(n,d):return dict(numerator=n,denominator=d) if d else None


def sample_diagnostic(successes,trials,floor):
    # Not a market confidence guarantee. This exact conditional test is only
    # for small samples and an explicit independent identical Bernoulli model,
    # which this export never establishes. Larger/precision-heavy cohorts
    # retain exact counts/rates rather than inventing a p-value.
    r=dict(observed_fraction=ratio(successes,trials),iid_assumption_verified=False,
           one_sided_alpha='1/20',conditional_reject_null_rate_at_or_below_floor=None)
    if 0<trials<=512 and floor.denominator<=1000000:
        p=binomial_upper_tail(trials,successes,floor)
        r['conditional_reject_null_rate_at_or_below_floor']=p<=Fraction(1,20)
    return r


def audit_export(doc,scope):
    """Exact date-bin/unique identity reconciliation; no sampled forecast.

    One row per distinct eligible contacted identity; repeat contacts and
    orders must be retained upstream but not counted twice in this model.
    Each event carries distinct opaque occurrence identity, occurrence day,
    and observed/recorded day. `paid` is paid order, not booking. Acceptance
    and clearance may occur in either order (prepay); any refund stays separate.
    Remaining reachable IDs are declared unique, uncontacted, exact objective
    horizon pool: a ceiling check only, never evidence of willingness to pay.
    """
    try:
        if not isinstance(doc,dict) or set(doc)!=ROOT or doc['protocol']!=PROTOCOL or json.dumps(doc['cohort_scope'],sort_keys=True,allow_nan=False)!=json.dumps(scope,sort_keys=True,allow_nan=False):
            raise ValueError('typed export or exact current cohort scope differs')
        obj=scope['objective_scope'];loc=scope['declared_local_scope']
        if not isinstance(obj,dict) or not isinstance(loc,dict):raise ValueError('explicit objective and local evidence scope required')
        if any(loc[k]!=obj[k] for k in ('currency','geography','as_of')):raise ValueError('local and objective scope differ')
        ident(doc['cohort_id']); asof=day(obj['as_of']); start=day(doc['first_contact_on']);end=day(doc['last_contact_on']);through=day(doc['observed_through'])
        if not day(obj['evidence_not_before'])<=start<=end<=through==asof:
            raise ValueError('stale, future or unordered observation window')
        v=scope['values'];lag=v['sales_days'];daily=v['contacts_per_day'];market=v['market_sales']
        if any(type(n) is not int or n<0 for n in (lag,daily,market)):raise ValueError('invalid modeled integer terms')
        rr,cr=rate(v['reply_rate']),rate(v['close_rate'])
        rows=doc['prospects'];pool=doc['remaining_reachable_ids']
        if not isinstance(rows,list) or not isinstance(pool,list) or len(rows)>MAX_ROWS or len(pool)>MAX_ROWS:
            raise ValueError('bounded explicit prospect and remaining pool identity lists required')
        buyers=set();events=set();counts=Counter();contacts=Counter();paid_lags=[]
        for row in rows:
            if not isinstance(row,dict) or set(row)!={'buyer_id','delivery_status',*EVENTS}:raise ValueError('exact per-buyer observation fields required')
            buyer=ident(row['buyer_id'])
            if buyer in buyers:raise ValueError('duplicate eligible buyer identity')
            buyers.add(buyer);ds=row['delivery_status']
            if ds not in ('DELIVERED','BOUNCED','UNKNOWN'):raise ValueError('unrecognized contact delivery status')
            observed={}
            for stage in EVENTS:
                e=row[stage]
                if e is None:continue
                if not isinstance(e,dict) or set(e)!={'id','on','recorded_on'}:raise ValueError('exact occurrence and recorded dates required')
                eid=ident(e['id']);occurred=day(e['on']);recorded=day(e['recorded_on'])
                if eid in events:raise ValueError('duplicate occurrence identity')
                if not start<=occurred<=recorded<=through:raise ValueError('future, stale or impossible recorded occurrence')
                events.add(eid);observed[stage]=occurred
            if 'contact' not in observed or not start<=observed['contact']<=end:raise ValueError('contact outside declared acquisition cohort')
            for child,parent in (('reply','contact'),('paid','reply'),('accepted','paid'),('cleared','paid'),('refund','paid')):
                if child in observed and (parent not in observed or observed[child]<observed[parent]):raise ValueError('non-nested or chronologically impossible stages')
            if ds=='BOUNCED' and len(observed)>1:raise ValueError('bounced contact cannot establish a linked reply or paid order')
            c=observed['contact'];contacts[c]+=1;counts['eligible']+=1;counts[ds.lower()]+=1
            for stage in EVENTS[1:]:counts[stage]+=int(stage in observed)
            counts['accepted_cleared_not_refunded']+=int({'accepted','cleared'}<=observed.keys() and 'refund' not in observed)
            if 'paid' in observed:paid_lags.append((observed['paid']-c).days)
            # Do not assume the current as-of calendar day has already
            # ended. A contact due on that day is still censored.
            if (through-c).days<=lag:
                counts['censored_eligible']+=1;continue
            counts['mature_eligible']+=1
            for stage,label in (('reply','replies'),('paid','paid')):
                if stage in observed:
                    counts[('timely_' if (observed[stage]-c).days<=lag else 'late_')+label]+=1
        remaining=set()
        for raw in pool:
            buyer=ident(raw)
            if buyer in buyers or buyer in remaining:raise ValueError('remaining pool overlaps observed or duplicate buyers')
            remaining.add(buyer)
        counts_out={k:counts[k] for k in ('eligible','delivered','bounced','unknown','mature_eligible','censored_eligible',
            'reply','paid','timely_replies','timely_paid','late_replies','late_paid','accepted','cleared','accepted_cleared_not_refunded')}
        counts_out['refunded']=counts['refund']
        m,q,p=counts['mature_eligible'],counts['timely_replies'],counts['timely_paid']
        peak=max(contacts.values(),default=0);days=(end-start).days+1
        discrepancies=[]
        if m and Fraction(q,m)<rr:discrepancies.append('reply_rate')
        if q and Fraction(p,q)<cr:discrepancies.append('close_rate')
        if counts['late_paid']:discrepancies.append('sales_days')
        if counts['eligible'] and peak<daily:discrepancies.append('contacts_per_day')
        if len(remaining)<market:discrepancies.append('market_sales')
        if discrepancies:status='HOLD_POINT_ASSUMPTION_DISCREPANCY'
        elif not m or not q or counts['censored_eligible'] or counts['unknown']:
            status='HOLD_INSUFFICIENT_OR_CENSORED_COHORT'
        else:status='POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY'
        return result(status,counts=counts_out,discrepancies=discrepancies,
            reply_rate=sample_diagnostic(q,m,rr),close_rate=sample_diagnostic(p,q,cr),
            timely_paid_per_eligible=ratio(p,m),max_observed_paid_lag_days=max(paid_lags,default=None),
            historical_contact_days=days,observed_contacts_per_calendar_day=ratio(counts['eligible'],days),
            peak_observed_contacts_per_day=peak,declared_remaining_unique_reachable_count=len(remaining),
            limitations='Point comparisons only, not a proven future capacity, paid market ceiling, causal effect, verified identity or statistical forecast. Date bins are not elapsed timestamps. Bounces remain distinct attempts; censored contacts excluded from mature rates. Other costs, fulfillment, collections, refund tails and exact remaining operational schedule need independent evidence.')
    except (ValueError,TypeError,KeyError,OverflowError,InvalidOperation,RecursionError):
        return result('HOLD_INVALID_MATCHED_COHORT',reason='Invalid scope, date, occurrence, unique identity, stage nesting or bounded export.')


def audit_recovered(canonical,supplied,matched):
    """Only a byte-matched current receipt shared by every cohort check qualifies for arithmetic."""
    key=next((k for k,v in canonical['checks'].items() if v['descriptor'].get('cohort_term_names')),None)
    if key is None:return result('HOLD_NO_CURRENT_COHORT_CHECK')
    row=canonical['checks'][key];desc=row['descriptor']
    if row['claimed_status']!='SUPPORTED':return result('HOLD_COHORT_CHECK_UNRESOLVED')
    def refs(r):return {(v['id'],v['sha256']) for v in r['support_evidence'] if v['kind']=='external_receipt'}
    shared=refs(row)
    for term in desc['cohort_term_names']:
        other=canonical['checks']['local:'+term]
        if other['claimed_status']!='SUPPORTED':return result('HOLD_COHORT_CHECK_UNRESOLVED')
        shared&=refs(other)
    typed={}
    for address in sorted(shared&matched):
        raw=supplied[address]
        if len(raw)>8*1024*1024:continue
        try:doc=json.loads(raw,object_pairs_hook=unique_json)
        except (ValueError,UnicodeError,RecursionError):continue
        if isinstance(doc,dict) and doc.get('protocol')==PROTOCOL:
            typed.setdefault(address[1],(address,doc))  # identical bytes never count twice
    if not typed:return result('HOLD_NO_MATCHED_TYPED_COHORT',reason='Recover a current exact typed original export linked to every local acquisition claim; aggregates alone cannot establish individual outcomes.')
    if len(typed)!=1:return result('HOLD_MULTIPLE_COHORT_EXPORTS',reason='No automatic pooling or choice of conflicting cohorts.')
    address,doc=next(iter(typed.values()))
    return dict(audit_export(doc,desc['cohort_scope']),receipt_id=address[0],receipt_sha256=address[1])
