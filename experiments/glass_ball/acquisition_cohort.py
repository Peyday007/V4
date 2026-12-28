"""Read-only arithmetic for an exact externally recovered acquisition export.

This is a consumer, not an observation ledger, source verifier or authority.
The upstream observation owner must supply deduplicated identities and actual
receipt lineage. Even internally consistent event exports do not prove them.
"""
from collections import Counter
from heapq import heappop, heappush
from datetime import date, timedelta
from fractions import Fraction
from decimal import Decimal, InvalidOperation
import json
import math
import hashlib
from io import BytesIO
import re

from planning import binomial_upper_tail, PAYOUT_SCOPE, PARTIAL_REFUND_SCOPE

LEGACY_PROTOCOL='gb1_acquisition_observation_export_v1'
LINEAGE_PROTOCOL='gb1_acquisition_observation_export_v2'
DATED_PROTOCOL='gb1_acquisition_observation_export_v3'
PROTOCOL='gb1_acquisition_observation_export_v4'
BATCH_PROTOCOL='gb1_acquisition_observation_export_v5'
BATCH_RECORD_PROTOCOL='gb1_acquisition_joint_batch_record_v1'
BATCH_REFUND_PROTOCOL='gb1_acquisition_observation_export_v6'
BATCH_REFUND_RECORD_PROTOCOL='gb1_acquisition_joint_batch_record_v2'
BATCH_REJECTION_PROTOCOL='gb1_acquisition_observation_export_v7'
BATCH_REJECTION_RECORD_PROTOCOL='gb1_acquisition_joint_batch_record_v3'
BATCH_PROTOCOLS=(BATCH_PROTOCOL,BATCH_REFUND_PROTOCOL,BATCH_REJECTION_PROTOCOL)
BATCH_RECORD_FIELDS=('batch_id','contract_open_on','cutoff_on','recorded_on','commitment_id','supplier_id',
    'commitment_on','shared_cost','currency','disposition','accepted_on','unit_transaction_ids')
BATCH_REFUND_RECORD_FIELDS=BATCH_RECORD_FIELDS+('requested_cancelled_transaction_ids','refund_fee_total','supplier_obligation')
BATCH_REJECTION_RECORD_FIELDS=BATCH_REFUND_RECORD_FIELDS+('rejected_on',)
TRANSACTION_RECORD_PROTOCOL='gb1_acquisition_transaction_role_record_v1'
AVAILABILITY_PROTOCOL='gb1_acquisition_availability_record_v1'
OCCURRENCE_PROTOCOL='gb1_acquisition_occurrence_record_v1'
MAX_ROWS=10000
EXPORT_CONTRACT={
    'protocol':PROTOCOL,
    'fields':['protocol','cohort_scope','cohort_id','first_contact_on','last_contact_on','observed_through','prospects','remaining_reachable_ids','occurrence_receipts','remaining_availability','availability_receipts','transaction_events','transaction_receipts'],
    'joint_batch_protocol':BATCH_PROTOCOL,
    'joint_batch_extra_fields':['joint_batch','joint_batch_receipt'],
    'joint_batch_record_protocol':BATCH_RECORD_PROTOCOL,
    'joint_batch_record_fields':list(BATCH_RECORD_FIELDS),
    'joint_batch_receipt_fields':['batch_id','receipt','line_locator'],
    'joint_batch_rejection_protocol':BATCH_REJECTION_PROTOCOL,
    'joint_batch_rejection_record_protocol':BATCH_REJECTION_RECORD_PROTOCOL,
    'joint_batch_rejection_record_fields':list(BATCH_REJECTION_RECORD_FIELDS),
    'joint_batch_rejection_treatment':'v7 only: one funded shared cutoff commitment followed by rejection before acceptance; exact full roster and same rejection role/date, no voluntary cutoff cancellation, acceptance, payout or declared supplier recovery. Compare gross refund exposure from rejection, one shared declared supplier commitment and separate modeled refund fees; no actual expense, unpaid debt, liability discharge or authority established. Combined cutoff cancellation and subsequent rejection remain held.',
    'joint_batch_refund_protocol':BATCH_REFUND_PROTOCOL,
    'joint_batch_refund_record_protocol':BATCH_REFUND_RECORD_PROTOCOL,
    'joint_batch_refund_record_fields':list(BATCH_REFUND_RECORD_FIELDS),
    'joint_batch_refund_treatment':'v6 separately recovered exact v2 batch original plus typed unit roles. Only cutoff cancellation below retained minimum without supplier commitment or liability, or cutoff partial full-gross refunds with an accepted retained batch, one shared cost and joint escrow payout. Exact voluntary cancellation roster, funded/retained/refunded sets, gross amounts, modeled refund-cost exposure and declared supplier disposition must reconcile. Even a complete declared comparison holds for independent liability authentication/reconstruction; never proves actual cash, extinguishes obligations or releases execution. Declared additional refund fee total is not an actual expense receipt. Where the cancellation identity, funded roster and scoped contract reconcile, preserve per-unit unreconciled modeled gross refund exposure from exact declared partial, late or missing refund evidence; never net excess from one buyer against another or infer actual unpaid debt, expense or unrestricted cash. After-commitment rejection, other cancellations, multi-leg refunds and multiple batches remain held.',
    'joint_batch_treatment':'v5 extends v4 only for the explicitly scoped single committed, accepted batch. Separately recover an exact typed original line (record fields plus protocol, cohort_id and cohort_scope_sha256); complete unit transaction IDs refer to exactly the matched paid unit roles. Shared commitment at original cutoff anchor, funded full deposits within modeled unit bounds, shared liability once and common acceptance before payout must reconcile. Partial batches, multiple batches, cancellation/refund and unbound originals remain held in v5. Declared record comparison only, never producer authentication, completeness, cleared funds, expense proof, objective fit, or authority.',
    'transaction_record_protocol':TRANSACTION_RECORD_PROTOCOL,
    'transaction_event_fields':['event_id','buyer_id','cohort_paid_event_id','transaction_id','period_id','role','on','recorded_on','currency','amount','cash_class'],
    'transaction_receipt_fields':['event_id','receipt','line_locator'],
    'transaction_treatment':'One full leg per exact transaction/period/role; separately recovered typed original record (event fields plus protocol, cohort_id and cohort_scope_sha256), exact linked paid cohort identity; same native IDs/dates for generic paid/acceptance/clearance/refund. Distinct physical lines across all maps. Explicit gross decimal amount and cash class for each monetary leg; null for noncash roles. Settlement, restrictions, parties, completeness and real economic amounts still require independent proof. Never equate a deposit, fee, reimbursement, payout, cancellation or refund. Partial/multiple legs are held as unsupported, not added or dropped. Compare only matching roles and exact modeled clocks. Joint-batch v4 records identify individual transactions only, not a common batch, complete eligible/funded roster, original cutoff anchor, or shared commitment and costs. Explicitly hold shared batch reconciliation; unrelated unit payments cannot establish joint execution. v1-v3 omit these role declarations.',
    'transaction_roles':{'BOOKING':'NON_CASH','PAID_ORDER':'NON_CASH','SUPPLIER_COMMITMENT':'NON_CASH','ACCEPTANCE':'NON_CASH',
        'SALE_CLEARANCE':'UNRESTRICTED_SALE_CASH','RESTRICTED_DEPOSIT':'RESTRICTED_CUSTOMER_FUNDS',
        'FEE_CLEARANCE':'OWN_EARNED_FEE','VENDOR_ADVANCE':'OPERATOR_PRINCIPAL_DISBURSEMENT',
        'PRINCIPAL_REIMBURSEMENT':'PRINCIPAL_RECOVERY','VENDOR_EXPENSE':'OPERATOR_EXPENSE','DIRECT_VENDOR_PAYMENT':'OUTSIDE_OPERATOR_CASH',
        'BATCH_PAYOUT':'UNRESTRICTED_BATCH_CASH','FULL_BATCH_CANCELLATION':'NON_CASH','UNIT_CANCELLATION_AT_CUTOFF':'NON_CASH',
        'CANCELLATION':'NON_CASH','BATCH_DELIVERY_REJECTION':'NON_CASH','REFUND':'CUSTOMER_REFUND'},
    'availability_fields':['buyer_id','available_from','available_through','recorded_on'],
    'availability_receipt_fields':['buyer_id','receipt','line_locator'],
    'availability_record_protocol':AVAILABILITY_PROTOCOL,
    'availability_record_fields':['protocol','cohort_id','cohort_scope_sha256','buyer_id','available_from','available_through','recorded_on'],
    'availability_treatment':'Exactly one scope-matched, uncontacted declared buyer per remaining ID, with a contiguous inclusive date interval in which that identity is declared reachable every day (no inferred gaps); recorded on or before as-of and no older than evidence floor. Exact separate joint-support source record lines, same immutable original byte/locator rules as occurrences. Conditional day zero means objective as-of date, not proof of remaining hours. Distinct dated matching against fixed pilot plus conditional post-review scale or optimistic modeled contact-day envelope only; not predicted demand, genuine reachability, capacity, authorization or execution. v1/v2 are diagnostic only for dated availability.',
    'stage_timing_treatment':'Separate paid-order, accepted service, cash clearance and refund occurrence/recording dates; compare only a conditional necessary paid-to-clearance bound for a scalar sale-to-clearance forecast or same-unit acceptance-to-clearance for the explicit nonprepaid independent delivery contract. Keep absent and refunded-but-unresolved events, censored as-of day, and unmapped cash-role/period/commitment/cancellation clocks explicit; no derived occurrence or no-refund proof.',
    'prospect_fields':['buyer_id','delivery_status','contact','reply','paid','accepted','cleared','refund'],
    'event_fields':['id','on','recorded_on'],
    'delivery_statuses':['DELIVERED','BOUNCED','UNKNOWN'],
    'occurrence_receipt_fields':['event_id','receipt','line_locator'],
    'occurrence_receipt_reference_fields':['kind','id','sha256'],
    'occurrence_record_protocol':OCCURRENCE_PROTOCOL,
    'occurrence_record_fields':['protocol','cohort_id','cohort_scope_sha256','buyer_id','delivery_status','stage','event_id','on','recorded_on'],
    'occurrence_lineage_treatment':'Every declared occurrence must identify a distinct single physical UTF-8 JSON record line from a separately recovered original source/authorized observation-owner exact artifact, cited as external_receipt support on the joint check. Match exact scope fingerprint, cohort, buyer, stage, occurrence and recorded day, including contact delivery classification; delivery_status is null for other stages. Do not synthesize records from totals or silently normalize source formats. Other original formats require an independently checked producer/extraction lineage. No same digest/line alias reuse. A matching line is integrity and identity reconciliation only, never source authentication, event semantics, completeness or forecast proof. Legacy v1 remains diagnostic only with explicit missing lineage HOLD.',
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


def strict_plan_json(raw):
    """Decode one exact UTF-8 planning document, with no silent JSON aliases.

    The downstream model and fingerprints use ordinary Python JSON values
    and Decimal(str(value)). A numeric token which rounds/underflows during
    decoding is therefore not the supplied number: refuse it rather than
    reinterpret it. Use an exact decimal string where the contract permits.
    No normalization of duplicate object members, nonfinite values or
    invalid Unicode scalar strings, even within an otherwise ignored field.
    """
    def finite_decimal_token(token):
        try:
            value=float(token)
            if not math.isfinite(value) or Decimal(token)!=Decimal(str(value)):
                raise ValueError('JSON numeric token loses precision')
            return value
        except (InvalidOperation,OverflowError) as exc:
            raise ValueError('invalid JSON numeric token') from exc
    def nonfinite(_):raise ValueError('nonfinite JSON')
    text=raw.decode('utf-8')
    result=json.loads(text,object_pairs_hook=unique_json,parse_float=finite_decimal_token,parse_constant=nonfinite)
    # Raw UTF-8 is already strict. Only escaped surrogate code units can
    # introduce invalid Unicode; paired escapes and literal backslashes
    # remain valid. Refuse any invalid scalar before fingerprinting/review.
    if re.search(r'\\u[dD][89a-fA-F][0-9a-fA-F]{2}',text):
        json.dumps(result,ensure_ascii=False,allow_nan=False).encode('utf-8')
    return result


def declares_typed_cohort(raw):
    """Classification only for rejected JSON documents; never admit their values.

    Preserve every root protocol member, including one shadowed by another.
    This distinguishes a recognizable malformed cohort from other recovered
    evidence such as unstructured original logs. The bounded caller supplies
    only byte-matched shared support. Numeric values are immaterial here.
    """
    class ObjectPairs(list):pass
    try:
        pairs=json.loads(raw,object_pairs_hook=ObjectPairs,parse_int=lambda _:None,
                         parse_float=lambda _:None,parse_constant=lambda _:None)
        return isinstance(pairs,ObjectPairs) and any(k=='protocol' and isinstance(v,str) and v in
            (*BATCH_PROTOCOLS,PROTOCOL,DATED_PROTOCOL,LINEAGE_PROTOCOL,LEGACY_PROTOCOL) for k,v in pairs)
    except (ValueError,UnicodeError,RecursionError):return False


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


def stage_timing_diagnostic(observations,scope,through):
    """Compare declared date bins without silently equating transaction stages.

    A scalar sale-to-clearance forecast gives at most a necessary upper bound
    on paid-order-to-clearance, conditional on the same sale and cash role:
    booking cannot be later than its paid order. No booking/commitment event
    is supplied. Recurring and payer-route/batch cash events can have distinct
    anchors/roles; do not substitute a generic paid or cleared observation for
    their modeled period, deposit, payout, fee or reimbursement.
    """
    mode=scope['model_mode'];terms=scope.get('stage_timing_terms',{})
    collection=scope['collection_days']
    if type(collection) is not int or not 0<=collection<=3660:
        raise ValueError('invalid collection duration')
    paid=[r for r in observations if 'paid' in r]
    # The independent nonprepaid delivery contract specifies the acceptance
    # clock for the declared same unit. Recurring periods and batch/payer cash
    # roles remain unmapped. Even the independent comparison is conditional.
    scalar=(mode=='one_off' and 'delivery_contract' not in terms)
    delivery=terms.get('delivery_contract')
    after_bound=None
    if mode=='one_off' and isinstance(delivery,dict) and terms.get('customer_prepay') is False:
        if delivery.get('scope')=='CASH_BACKED_SUPPLIER_COMMITMENT_THEN_ACCEPTED_SERVICE_THEN_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO':
            after_bound=delivery['post_acceptance_clearance_days']
            acceptance=delivery['acceptance_lag_days']
            if any(type(n) is not int or not 0<=n<=3660 for n in (after_bound,acceptance)) or after_bound+acceptance!=collection:
                raise ValueError('invalid independent delivery clock')
    def pair(anchor,stage,bound=None):
        elapsed=[];missing=[];refunded=0;before=0;anchors=0;no_anchor=0
        for r in paid:
            if anchor not in r:
                no_anchor+=1
                continue
            anchors+=1
            if stage in r:
                lag=(r[stage]-r[anchor]).days
                elapsed.append(lag);before+=int(lag<0)
            elif stage!='refund' and 'refund' in r:
                # A refund does not establish cancellation, acceptance, or
                # cleared cash. The missing event remains unresolved.
                refunded+=1
            else:
                missing.append((through-r[anchor]).days)
        return dict(anchor=anchor,stage=stage,anchor_count=anchors,missing_anchor_count=no_anchor,
            observed_count=len(elapsed),before_anchor=before,
            min_observed_days=min(elapsed,default=None),max_observed_days=max(elapsed,default=None),
            unrecorded=len(missing)+refunded,unrecorded_with_refund=refunded,
            max_unrecorded_nonrefunded_age_days=max(missing,default=None),
            bound_days=bound,late_observed=sum(x>bound for x in elapsed) if bound is not None else None,
            unrecorded_past_bound=sum(x>bound for x in missing) if bound is not None else None,
            unrecorded_at_or_before_bound=sum(x<=bound for x in missing) if bound is not None else None)
    accept=pair('paid','accepted')
    clear=pair('paid','cleared',collection if scalar else None)
    refund=pair('paid','refund')
    after_accept=pair('accepted','cleared',after_bound)
    if (scalar and clear['late_observed']) or (after_bound is not None and (after_accept['late_observed'] or after_accept['before_anchor'])):
        status='HOLD_DECLARED_STAGE_TIMING_DISCREPANCY'
    elif refund['observed_count']:
        status='HOLD_DECLARED_REFUND_RECONCILIATION'
    elif not paid or accept['unrecorded'] or clear['unrecorded']:
        status='HOLD_UNRESOLVED_STAGE_TAILS'
    else:
        status='HOLD_STAGE_CLOCK_MAPPING_UNPROVEN'
    return dict(DENIED,status=status,timing_verified=False,paid_order_count=len(paid),
        model_mode=mode,collection_comparison=('CONDITIONAL_NECESSARY_BOUND_ONLY' if scalar else 'CONDITIONAL_SAME_UNIT_ACCEPTANCE_CLOCK_ONLY' if after_bound is not None else 'HOLD_STAGE_ROLE_OR_ANCHOR_UNMAPPED'),
        collection_bound_basis=('Modeled sale-to-cleared-cash duration is a conditional upper bound on same-sale paid-order-to-clearance; booking date not observed.' if scalar else 'Modeled same-unit acceptance-to-clearance, no prepay. Declared unit and unrestricted cash role require independent confirmation.' if after_bound is not None else None),
        paid_to_accepted=accept,paid_to_cleared=clear,paid_to_refund=refund,accepted_to_cleared=after_accept,
        limitations='Declared dates only, no elapsed timestamp, actual booking, commitment, cash amount/role, recurring period, cancellation, refund eligibility or obligation completion established. Missing recorded events are not zero outcomes. As-of day is censored. Unrecorded stages with refund remain unresolved, not assumed cancelled. No recorded refund is not evidence of no refund risk.')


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
        if (not isinstance(doc,dict) or doc.get('protocol') not in (*BATCH_PROTOCOLS,PROTOCOL,DATED_PROTOCOL,LINEAGE_PROTOCOL,LEGACY_PROTOCOL)
            or set(doc)!=(ROOT|({'occurrence_receipts','remaining_availability','availability_receipts','transaction_events','transaction_receipts'} if doc['protocol'] in (PROTOCOL,*BATCH_PROTOCOLS) else {'occurrence_receipts','remaining_availability','availability_receipts'} if doc['protocol']==DATED_PROTOCOL else {'occurrence_receipts'} if doc['protocol']==LINEAGE_PROTOCOL else set())|({'joint_batch','joint_batch_receipt'} if doc['protocol'] in BATCH_PROTOCOLS else set()))
            or json.dumps(doc['cohort_scope'],sort_keys=True,allow_nan=False)!=json.dumps(scope,sort_keys=True,allow_nan=False)):
            raise ValueError('typed export or exact current cohort scope differs')
        if doc['protocol'] in BATCH_PROTOCOLS and scope.get('model_mode')!='joint_batch':
            raise ValueError('joint batch extension requires exact joint batch mode')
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
        buyers=set();events=set();counts=Counter();contacts=Counter();paid_lags=[];observations=[]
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
            observations.append(observed)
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
            stage_timing=stage_timing_diagnostic(observations,scope,through),
            reply_rate=sample_diagnostic(q,m,rr),close_rate=sample_diagnostic(p,q,cr),
            timely_paid_per_eligible=ratio(p,m),max_observed_paid_lag_days=max(paid_lags,default=None),
            historical_contact_days=days,observed_contacts_per_calendar_day=ratio(counts['eligible'],days),
            peak_observed_contacts_per_day=peak,declared_remaining_unique_reachable_count=len(remaining),
            limitations='Point comparisons only, not a proven future capacity, paid market ceiling, causal effect, verified identity or statistical forecast. Date bins are not elapsed timestamps. Bounces remain distinct attempts; censored contacts excluded from mature rates. Other costs, fulfillment, collections, refund tails and exact remaining operational schedule need independent evidence.')
    except (ValueError,TypeError,KeyError,OverflowError,InvalidOperation,RecursionError):
        return result('HOLD_INVALID_MATCHED_COHORT',reason='Invalid scope, date, occurrence, unique identity, stage nesting or bounded export.')


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')


def resolve_exact_record_lines(expected,claims,joint_support,supplied,matched,*,id_field,match_status,mismatch_status):
    """Exact recovered bytes and physical lines, never producer authentication."""
    # The existing recovery boundary has already checked whole-byte
    # hashes. Decode each source once, not once per event/line. Preserve
    # existing LF/CRLF physical line semantics and fail closed on binary.
    requested={}
    for address,index in claims.values():
        requested.setdefault(address[1],set()).add(index)
    decoded={};results=Counter();unresolved=[]
    for eid,(address,index) in claims.items():
        if address not in joint_support:
            status='NOT_CITED_AS_JOINT_SUPPORT'
        elif address not in matched:
            status='MISSING_OR_INVALID_ORIGINAL_BYTES'
        else:
            digest=address[1]
            if digest not in decoded:
                raw=supplied[address]
                try:
                    raw.decode('utf-8','strict')
                    if b'\x00' in raw or b'\r' in raw.replace(b'\r\n',b''):raise ValueError('unsupported physical text')
                    decoded[digest]={}
                    needed=requested[digest]
                    last_needed=max(needed)
                    for number,raw_line in enumerate(BytesIO(raw),1):
                        if number in needed:decoded[digest][number]=raw_line
                        if number>=last_needed:break
                except (ValueError,UnicodeError):decoded[digest]=None
            lines=decoded[digest]
            if lines is None or index not in lines:
                status='ORIGINAL_LINE_UNRESOLVED'
            else:
                try:
                    actual=strict_plan_json(lines[index])
                    status=match_status if canonical(actual)==canonical(expected[eid]) else mismatch_status
                except (ValueError,UnicodeError,TypeError,RecursionError):status='ORIGINAL_LINE_NOT_EXACT_TYPED_RECORD'
        results[status]+=1
        if status!=match_status:unresolved.append({id_field:eid,'status':status})
    return results,unresolved


def audit_occurrence_lineage(doc,export_address,joint_support,supplied,matched,line_span,arithmetic):
    """Resolve exact claim-to-original lines, not origin or causal identity.

    The owner of the observation ledger/authorized extraction remains
    responsible for producing the records, linking native provider events
    and reconciling corrections. The consumer does not call a provider or
    fabricate a normalized row from an aggregate. Retain adverse declared
    arithmetic even when its receipt is missing.
    """
    denied=dict(independent_lineage_verified=False,receipt_authenticated=False,
                semantic_scope_verified=False,execution_authorized=False,
                authority='EXACT_DECLARED_OCCURRENCE_LINE_RECONCILIATION_ONLY_NOT_PROVENANCE_OR_AUTHORITY')
    def hold(status,**kw):return dict(denied,status=status,**kw)
    if doc['protocol']==LEGACY_PROTOCOL:
        return hold('HOLD_NO_OCCURRENCE_RECEIPT_DECLARATIONS')
    if arithmetic['status']=='HOLD_INVALID_MATCHED_COHORT':
        return hold('HOLD_INVALID_MATCHED_COHORT')
    invalid='HOLD_INVALID_OCCURRENCE_RECEIPT_MAP'
    try:
        scope_hash=hashlib.sha256(canonical(doc['cohort_scope'])).hexdigest()
        expected={}
        for row in doc['prospects']:
            for stage in EVENTS:
                e=row[stage]
                if e is None:continue
                expected[e['id']]=dict(protocol=OCCURRENCE_PROTOCOL,cohort_id=doc['cohort_id'],
                    cohort_scope_sha256=scope_hash,buyer_id=row['buyer_id'],
                    delivery_status=row['delivery_status'] if stage=='contact' else None,
                    stage=stage,event_id=e['id'],on=e['on'],recorded_on=e['recorded_on'])
        declared=doc['occurrence_receipts']
        if not isinstance(declared,list) or len(declared)!=len(expected):
            return hold(invalid,required_count=len(expected))
        if not expected:return hold('HOLD_NO_DECLARED_OCCURRENCES',required_count=0,matched_count=0)
        claims={};used=set()
        for c in declared:
            if not isinstance(c,dict) or set(c)!={'event_id','receipt','line_locator'}:return hold(invalid)
            eid=ident(c['event_id']);r=c['receipt']
            if eid not in expected or eid in claims or not isinstance(r,dict) or set(r)!={'kind','id','sha256'} or r['kind']!='external_receipt':
                return hold(invalid)
            if (not isinstance(r['id'],str) or not r['id'] or r['id'].strip()!=r['id']
                or not isinstance(r['sha256'],str) or re.fullmatch('[a-f0-9]{64}',r['sha256']) is None):
                return hold(invalid)
            address=(r['id'],r['sha256']);first,last=line_span(c['line_locator'])
            if first!=last or address[1]==export_address[1] or (address[1],first) in used:
                return hold(invalid)
            used.add((address[1],first));claims[eid]=(address,first)
        results,unresolved=resolve_exact_record_lines(expected,claims,joint_support,supplied,matched,
            id_field='event_id',match_status='EXACT_OCCURRENCE_LINE_MATCH_ONLY',mismatch_status='OCCURRENCE_LINE_SCOPE_OR_STAGE_MISMATCH')
        count=results['EXACT_OCCURRENCE_LINE_MATCH_ONLY']
        return hold('ALL_DECLARED_OCCURRENCE_LINES_MATCH_ONLY' if count==len(expected) else 'HOLD_OCCURRENCE_RECEIPTS_UNRESOLVED',
                    required_count=len(expected),matched_count=count,unresolved=unresolved,status_counts=dict(results))
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        return hold(invalid)


def audit_remaining_horizon(arithmetic,scope):
    denied=dict(dated_availability_verified=False,forecast_verified=False,execution_authorized=False,
                authority='NECESSARY DECLARED POOL COUNT ONLY; NO FUTURE REACHABILITY OR MARKET PROOF')
    if 'declared_remaining_unique_reachable_count' not in arithmetic:
        return dict(denied,status='HOLD_INVALID_MATCHED_COHORT')
    pool=arithmetic['declared_remaining_unique_reachable_count']
    try:
        r=scope['remaining_contact_requirement']
        n=r['minimum_required_contacts_at_assumed_conversion']
        if n is not None and (type(n) is not int or n<0):raise ValueError('invalid count')
        def fixed_count(rows,day_key):
            if rows is None:return None
            if not isinstance(rows,list):raise ValueError('invalid conditional schedule')
            seen=set();total=0
            for row in rows:
                d=row[day_key];c=row['contacts']
                if type(d) is not int or type(c) is not int or not 0<=d<=scope['deadline_days'] or c<=0 or d in seen:raise ValueError('invalid conditional schedule')
                seen.add(d);total+=c
            return total,seen
        pilot_row=fixed_count(r['fixed_pilot_contact_schedule'],'day')
        scale_row=fixed_count(r['conditional_post_review_contact_schedule'],'contact_day')
        fixed=pilot_row[0] if pilot_row is not None else None
        scale=scale_row[0] if scale_row is not None else None
        if fixed==0 or (fixed is None and scale is not None):
            raise ValueError('empty or absent pilot')
        if pilot_row is not None and scale_row is not None and scale_row[1] and max(pilot_row[1])>=min(scale_row[1]):
            raise ValueError('overlapping or unordered phases')
        # A fixed policy already has an exact conditional denominator. The
        # generic assumed-conversion requirement is a DIFFERENT policy,
        # not an additional restriction on that fixed threshold schedule.
        lower=fixed if fixed is not None else n
        # The joined path's post-review cohort must be distinct from the
        # fixed pilot cohort; it is conditional, not a proof-release approval.
        joined=(fixed+scale if fixed is not None and scale is not None else None)
        gap=max(0,lower-pool) if lower is not None else None
        joined_gap=max(0,joined-pool) if joined is not None else None
        status=('HOLD_REMAINING_DISTINCT_CONTACT_SHORTFALL' if gap or joined_gap else
                'HOLD_CONTACT_REQUIREMENT_UNRESOLVED' if lower is None and joined is None else 'HOLD_DATED_REACHABILITY_UNPROVEN')
        comparator=({'contact_requirement_authority':'EXACT_FIXED_CONDITIONAL_SCHEDULE_NOT_ASSUMED_CONVERSION',
                     'generic_comparator_contact_shortfall':max(0,n-pool) if n is not None else None}
                    if fixed is not None else {})
        return dict(denied,status=status,declared_remaining_contact_count=pool,
                    minimum_required_contacts_at_assumed_conversion=n,fixed_pilot_contacts=fixed,
                    conditional_joined_path_contacts=joined,minimum_contact_shortfall=gap,conditional_joined_path_contact_shortfall=joined_gap,
                    **comparator,
                    modeled_windows={k:r[k] for k in ('assumed_booking_window_days','modeled_contact_purchase_window','conditional_acquisition_window_days')},
                    limitations='Availability on model-specific actual contact days, eligibility, operational capacity and actual paid demand require separate scope-matched evidence; no invented dates or automatic scale.')
    except (ValueError,TypeError,KeyError,OverflowError):
        return dict(denied,status='HOLD_CONTACT_REQUIREMENT_UNRESOLVED')


DATE_DENIED=dict(dated_availability_verified=False,forecast_verified=False,
                 receipt_authenticated=False,semantic_scope_verified=False,execution_authorized=False,
                 authority='DECLARED DATED UNIQUE CONTACT MATCHING ONLY; NOT ACTUAL FUTURE AVAILABILITY OR MARKET PROOF')


def match_contact_windows(windows,slots,required=None):
    """Maximum-cardinality assignment for contiguous per-buyer day intervals.

    Visit chronological capacity slots with earliest-expiring eligible buyer
    first. Each buyer can be popped once, so flexible identities cannot steal
    the only slot of sooner-expiring identities. O((buyers+days) log buyers);
    never expand a large daily count into individual nodes.
    """
    rows=sorted((a,b,buyer) for buyer,(a,b) in windows.items())
    heap=[];i=0;total=0;by_day=[]
    for d,cap in sorted(slots.items()):
        while i<len(rows) and rows[i][0]<=d:
            a,b,buyer=rows[i];heappush(heap,(b,buyer));i+=1
        while heap and heap[0][0]<d:heappop(heap)
        consumed=0;limit=cap if required is None else min(cap,required-total)
        while heap and consumed<limit:
            heappop(heap);consumed+=1
        total+=consumed
        if required is None:by_day.append(dict(day=d,required_contacts=cap,matched_contacts=consumed,shortfall=cap-consumed))
        if required is not None and total>=required:break
    need=sum(slots.values()) if required is None else required
    out=dict(required_contacts=need,matched_contacts=total,shortfall=need-total)
    if required is None:out['days']=by_day
    return out


def audit_dated_availability(doc,scope):
    """Conditional arithmetic only, even when declared windows match."""
    def out(status,**kw):return dict(DATE_DENIED,status=status,**kw)
    if doc.get('protocol') not in (*BATCH_PROTOCOLS,PROTOCOL,DATED_PROTOCOL):return out('HOLD_NO_DATED_AVAILABILITY_DECLARATIONS')
    try:
        if canonical(doc['cohort_scope'])!=canonical(scope):raise ValueError('scope')
        obj=scope['objective_scope'];asof=day(obj['as_of']);floor=day(obj['evidence_not_before'])
        deadline=scope['deadline_days'];daily=scope['values']['contacts_per_day'];lag=scope['values']['sales_days'];setup=scope['setup_days']
        if any(type(n) is not int or n<0 for n in (deadline,daily,lag,setup)) or not 1<=deadline<=3660:
            raise ValueError('invalid model horizon')
        pool=doc['remaining_reachable_ids'];rows=doc['remaining_availability']
        if not isinstance(pool,list) or not isinstance(rows,list) or len(rows)!=len(pool) or len(rows)>MAX_ROWS:raise ValueError('incomplete dated pool')
        occupied={ident(r['buyer_id']) for r in doc['prospects']}
        ids={ident(x) for x in pool}
        if len(ids)!=len(pool) or ids&occupied:raise ValueError('pool alias')
        windows={}
        for r in rows:
            if not isinstance(r,dict) or set(r)!={'buyer_id','available_from','available_through','recorded_on'}:raise ValueError('invalid dated row')
            buyer=ident(r['buyer_id']);a=(day(r['available_from'])-asof).days;b=(day(r['available_through'])-asof).days;recorded=day(r['recorded_on'])
            if buyer not in ids or buyer in windows or not 0<=a<=b<=deadline or not floor<=recorded<=asof:raise ValueError('wrong identity or dates')
            windows[buyer]=(a,b)
        if set(windows)!=ids:raise ValueError('incomplete IDs')
        req=scope['remaining_contact_requirement'];n=req['minimum_required_contacts_at_assumed_conversion']
        if n is not None and (type(n) is not int or n<0):raise ValueError('bad minimum')
        def fixed(rows,day_key):
            if rows is None:return None
            if not isinstance(rows,list) or len(rows)>deadline+1:raise ValueError('bad fixed schedule')
            slots={}
            for row in rows:
                d=row[day_key];c=row['contacts']
                if type(d) is not int or type(c) is not int or not setup<=d<=deadline or not 0<c<=daily or d in slots:
                    raise ValueError('bad fixed slot')
                slots[d]=c
            return slots
        pilot=fixed(req['fixed_pilot_contact_schedule'],'day')
        scale=fixed(req['conditional_post_review_contact_schedule'],'contact_day')
        checks={}
        if pilot is not None:
            if not pilot:raise ValueError('empty fixed pilot')
            checks['fixed_pilot']=match_contact_windows(windows,pilot)
            if scale is not None:
                if set(pilot)&set(scale) or (pilot and scale and max(pilot)>=min(scale)):raise ValueError('overlapping or unordered phase')
                checks['conditional_joined_path']=match_contact_windows(windows,{**pilot,**scale})
        elif scale is not None:raise ValueError('scale without pilot')
        elif n is not None:
            # Only a necessary optimistic envelope, not a fixed cash path.
            # Booking day minus the already modeled lag yields contact day.
            window=req['assumed_booking_window_days']
            if window is not None and scope.get('model_mode') in ('one_off','payer_route_one_off','joint_batch'):
                if not isinstance(window,list) or len(window)!=2 or any(type(v) is not int for v in window):raise ValueError('bad booking window')
                a,b=window
                if not 0<=a<=b<=deadline:raise ValueError('bad booking window')
                a=max(setup,a-lag);b=b-lag
                slots={d:daily for d in range(a,b+1)}
                checks['minimum_contact_window']=dict(match_contact_windows(windows,slots,n),
                    day_window=[a,b] if a<=b else None,assumed_contacts_per_day=daily,
                    basis='OPTIMISTIC BOOKING WINDOW LESS ASSUMED SALES LAG; NOT AN EXACT CASH OR OUTREACH SCHEDULE')
            elif req['conditional_acquisition_window_days'] is not None and scope.get('model_mode')=='recurring_initial_cohort':
                w=req['conditional_acquisition_window_days']
                if not isinstance(w,list) or len(w)!=2 or any(type(v) is not int for v in w) or not setup<=w[0]<=w[1]<=deadline:raise ValueError('bad cohort window')
                checks['minimum_contact_window']=dict(match_contact_windows(windows,{d:daily for d in range(w[0],w[1]+1)},n),
                    day_window=w,assumed_contacts_per_day=daily,basis='CONDITIONAL INITIAL COHORT WINDOW ONLY')
        status=('HOLD_DECLARED_DATED_CONTACT_SHORTFALL' if any(v['shortfall'] for v in checks.values()) else
                'DECLARED_DATED_MATCH_ONLY' if checks else 'HOLD_DATED_CONTACT_SCHEDULE_UNRESOLVED')
        return out(status,declared_dated_id_count=len(windows),**checks,
                   limitations='Each declared inclusive interval assumes reachability every day, not gaps or actual eligibility. Day zero is objective as-of date, not confirmed remaining hours. Fixed pilot and post-review scale use distinct people. Even a full assignment is neither source authentication nor future availability, cash path, conversion, or permission.')
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        return out('HOLD_INVALID_DATED_AVAILABILITY')


def audit_availability_lineage(doc,address,joint_support,supplied,matched,line_span,dated):
    denied=dict(independent_lineage_verified=False,receipt_authenticated=False,execution_authorized=False,
                authority='EXACT DECLARED AVAILABILITY LINE MATCH ONLY; NOT AUTHENTICATION OR FUTURE ELIGIBILITY')
    def hold(status,**kw):return dict(denied,status=status,**kw)
    if doc.get('protocol') not in (*BATCH_PROTOCOLS,PROTOCOL,DATED_PROTOCOL):return hold('HOLD_NO_DATED_AVAILABILITY_DECLARATIONS')
    if 'declared_dated_id_count' not in dated:return hold('HOLD_INVALID_DATED_AVAILABILITY')
    invalid='HOLD_INVALID_AVAILABILITY_RECEIPT_MAP'
    try:
        scope_hash=hashlib.sha256(canonical(doc['cohort_scope'])).hexdigest()
        expected={r['buyer_id']:dict(protocol=AVAILABILITY_PROTOCOL,cohort_id=doc['cohort_id'],cohort_scope_sha256=scope_hash,**r)
                  for r in doc['remaining_availability']}
        declared=doc['availability_receipts']
        if not isinstance(declared,list) or len(declared)!=len(expected):return hold(invalid,required_count=len(expected))
        if not expected:return hold('HOLD_NO_DECLARED_AVAILABILITY_RECORDS',required_count=0,matched_count=0)
        # A contact occurrence record cannot also be the future availability record.
        used=set()
        for c in doc['occurrence_receipts']:
            f,l=line_span(c['line_locator'])
            if f==l:used.add((c['receipt']['sha256'],f))
        claims={}
        for c in declared:
            if not isinstance(c,dict) or set(c)!={'buyer_id','receipt','line_locator'}:return hold(invalid)
            buyer=ident(c['buyer_id']);r=c['receipt']
            if buyer not in expected or buyer in claims or not isinstance(r,dict) or set(r)!={'kind','id','sha256'} or r['kind']!='external_receipt':return hold(invalid)
            if not isinstance(r['id'],str) or not r['id'] or r['id'].strip()!=r['id'] or not isinstance(r['sha256'],str) or re.fullmatch('[a-f0-9]{64}',r['sha256']) is None:return hold(invalid)
            ref=(r['id'],r['sha256']);first,last=line_span(c['line_locator'])
            if first!=last or ref[1]==address[1] or (ref[1],first) in used:return hold(invalid)
            used.add((ref[1],first));claims[buyer]=(ref,first)
        results,unresolved=resolve_exact_record_lines(expected,claims,joint_support,supplied,matched,
            id_field='buyer_id',match_status='EXACT_AVAILABILITY_LINE_MATCH_ONLY',mismatch_status='AVAILABILITY_LINE_SCOPE_OR_DATE_MISMATCH')
        count=results['EXACT_AVAILABILITY_LINE_MATCH_ONLY']
        return hold('ALL_DECLARED_AVAILABILITY_LINES_MATCH_ONLY' if count==len(expected) else 'HOLD_AVAILABILITY_RECEIPTS_UNRESOLVED',
                    required_count=len(expected),matched_count=count,unresolved=unresolved,status_counts=dict(results))
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        return hold(invalid)


def audit_recovered(canonical,supplied,matched,line_span):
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
    typed={};invalid_typed=set()
    for address in sorted(shared&matched):
        raw=supplied[address]
        if len(raw)>8*1024*1024:continue
        try:doc=strict_plan_json(raw)
        except (ValueError,UnicodeError,RecursionError):
            if declares_typed_cohort(raw):invalid_typed.add(address[1])
            continue
        if isinstance(doc,dict) and doc.get('protocol') in (*BATCH_PROTOCOLS,PROTOCOL,DATED_PROTOCOL,LINEAGE_PROTOCOL,LEGACY_PROTOCOL):
            typed.setdefault(address[1],(address,doc))  # identical bytes never count twice
    if invalid_typed:return result('HOLD_INVALID_MATCHED_COHORT',invalid_typed_receipt_sha256=sorted(invalid_typed),
        reason='A jointly cited, byte-matched typed cohort failed exact JSON decoding; do not choose a different cohort while it remains unresolved.')
    if not typed:return result('HOLD_NO_MATCHED_TYPED_COHORT',reason='Recover a current exact typed original export linked to every local acquisition claim; aggregates alone cannot establish individual outcomes.')
    if len(typed)!=1:return result('HOLD_MULTIPLE_COHORT_EXPORTS',reason='No automatic pooling or choice of conflicting cohorts.')
    address,doc=next(iter(typed.values()))
    arithmetic=audit_export(doc,desc['cohort_scope'])
    lineage=audit_occurrence_lineage(doc,address,refs(row),supplied,matched,line_span,arithmetic)
    dated=(audit_dated_availability(doc,desc['cohort_scope']) if arithmetic['status']!='HOLD_INVALID_MATCHED_COHORT' else
           dict(DATE_DENIED,status='HOLD_INVALID_MATCHED_COHORT'))
    dated['lineage']=audit_availability_lineage(doc,address,refs(row),supplied,matched,line_span,dated)
    if dated['status']=='DECLARED_DATED_MATCH_ONLY' and dated['lineage']['status']!='ALL_DECLARED_AVAILABILITY_LINES_MATCH_ONLY':
        dated['status']='HOLD_DATED_AVAILABILITY_RECEIPTS_UNRESOLVED'
    roles=audit_transaction_roles(doc,address,refs(row),supplied,matched,line_span,arithmetic,lineage)
    # Only export exact addresses after the relevant complete line maps were
    # reconciled. The typed cohort itself is part of the source dependency;
    # a different current receipt cannot substitute for its original lines.
    def originals(*maps):
        keys={address}
        for name in maps:
            keys.update((c['receipt']['id'],c['receipt']['sha256']) for c in doc[name])
        return [{'id':ident,'sha256':digest} for ident,digest in sorted(keys)]
    if (lineage.get('status')=='ALL_DECLARED_OCCURRENCE_LINES_MATCH_ONLY'
            and roles.get('status')=='DECLARED_ROLE_CLOCK_COMPARISON_ONLY'):
        roles['required_original_receipts']=originals('occurrence_receipts','transaction_receipts')
        if doc['protocol'] in BATCH_PROTOCOLS:
            batch=doc['joint_batch_receipt']['receipt']
            roles['required_original_receipts']=sorted(roles['required_original_receipts']+
                [{'id':batch['id'],'sha256':batch['sha256']}],key=lambda r:(r['id'],r['sha256']))
            roles['required_original_receipts']=[dict(id=i,sha256=d) for i,d in sorted({
                (r['id'],r['sha256']) for r in roles['required_original_receipts']})]
    batch_scope=roles.get('batch_scope_reconciliation',{})
    if (doc['protocol'] in (BATCH_REFUND_PROTOCOL,BATCH_REJECTION_PROTOCOL)
            and (batch_scope.get('declared_comparison_complete') is True
                 or isinstance(batch_scope.get('declared_refund_exposure'),dict))):
        keys={(r['id'],r['sha256']) for r in originals('occurrence_receipts','transaction_receipts')}
        receipt=doc['joint_batch_receipt']['receipt'];keys.add((receipt['id'],receipt['sha256']))
        batch_scope['required_original_receipts']=[dict(id=i,sha256=d) for i,d in sorted(keys)]
    if dated.get('status')=='DECLARED_DATED_MATCH_ONLY':
        dated['required_original_receipts']=originals('availability_receipts')
    return dict(arithmetic,transaction_role_timing=roles,receipt_id=address[0],receipt_sha256=address[1],occurrence_lineage=lineage,remaining_horizon=audit_remaining_horizon(arithmetic,desc['cohort_scope']),dated_availability=dated)


def _cash_role_hold():
    return dict(DENIED,status='HOLD_ROLE_RECEIPTS_OR_SCOPE_UNRESOLVED',
                actual_cash_verified=False,amount_checks=[],issues=[],unresolved_roles=[],
                batch_unit_dispositions=[])


def unmapped_transaction_roles(mode,group):
    """A known role is not necessarily mapped by the current cash model.

    Vendor legs have distinct payer-route semantics. Other models may already
    include vendor costs in a unit term, but there is no typed role-to-cost
    mapping here; neither silently ignore nor add the leg a second time.
    Batch-specific cancellation likewise cannot be projected into another
    transaction model. An independent translation/reconstruction is required.
    """
    foreign=set()
    if mode!='payer_route_one_off':
        foreign.update({'VENDOR_ADVANCE','PRINCIPAL_REIMBURSEMENT','VENDOR_EXPENSE','DIRECT_VENDOR_PAYMENT'})
    if mode!='joint_batch':
        foreign.update({'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','BATCH_DELIVERY_REJECTION'})
    return sorted(foreign & group.keys())


def joint_batch_scope_hold(groups,scope):
    """A transaction identity cannot identify a shared contractual batch.

    Even identical dates, prices and individually matched source lines cannot
    establish that separate units funded the same commitment at its cutoff.
    v4 has no separately bound shared-batch original or membership map. Keep
    unit clock/amount diagnostics, withhold any shared-batch conclusion.
    """
    return result('HOLD_BATCH_SCOPE_UNRESOLVED',
        declared_unit_count=len(groups),
        declared_transaction_ids=sorted({key[1] for key in groups}),
        modeled_cutoff_day=scope['stage_timing_terms'].get('batch_contract.booking_cutoff_day'),
        batch_identity_verified=False,shared_commitment_verified=False,
        funded_cutoff_verified=False,shared_cost_verified=False,
        required_original_facts=[
            'Exact batch identity, contractual calendar anchor and cutoff; no inference from cohort dates.',
            'Complete independently scoped batch member roster and each transaction/deposit/refund binding.',
            'Funded eligible members and minimum/maximum commitment at cutoff; distinguish other batches and late deposits.',
            'One actual shared supplier commitment and cost liability, allocation and cancellation/refund terms tied to that batch.'],
        limitations='No common batch, shared expense, funded cutoff, or actual cash total established by these individual records.')


def audit_joint_batch_original(doc,scope,groups,address,joint_support,supplied,matched,line_span):
    """One original single-batch identity and scope, compared not authenticated."""
    base=joint_batch_scope_hold(groups,scope)
    if doc['protocol'] not in BATCH_PROTOCOLS:return base
    def out(status,**kw):return dict(base,status=status,scope_comparison_required=True,**kw)
    invalid='HOLD_INVALID_BATCH_SCOPE_EXPORT'
    try:
        terms=scope['stage_timing_terms'];record=doc['joint_batch']
        if terms.get('customer_prepay') is not True or terms.get('batch_contract.payout_contract.scope')!=PAYOUT_SCOPE:
            return out('HOLD_UNMAPPED_BATCH_CASH_BACKING')
        refund_variant=doc['protocol']==BATCH_REFUND_PROTOCOL
        rejection_variant=doc['protocol']==BATCH_REJECTION_PROTOCOL
        fields=BATCH_REJECTION_RECORD_FIELDS if rejection_variant else BATCH_REFUND_RECORD_FIELDS if refund_variant else BATCH_RECORD_FIELDS
        if not isinstance(record,dict) or set(record)!=set(fields):
            return out(invalid)
        batch_id=ident(record['batch_id']);supplier_id=ident(record['supplier_id'])
        full_cancel=refund_variant and record['disposition']=='CANCELLED_BELOW_RETAINED_MINIMUM'
        if refund_variant and record['disposition'] not in ('CANCELLED_BELOW_RETAINED_MINIMUM','PARTIALLY_REFUNDED_COMMITTED_ACCEPTED'):
            return out('HOLD_UNSUPPORTED_BATCH_DISPOSITION')
        if rejection_variant and record['disposition']!='COMMITTED_DELIVERY_REJECTED':
            return out('HOLD_UNSUPPORTED_BATCH_DISPOSITION')
        if not (refund_variant or rejection_variant) and record['disposition']!='COMMITTED_ACCEPTED':
            return out('HOLD_UNSUPPORTED_BATCH_DISPOSITION')
        commitment_id=(None if full_cancel and record['commitment_id'] is None else ident(record['commitment_id']))
        if batch_id==commitment_id or record['currency']!=scope['objective_scope']['currency']:
            return out(invalid)
        ids=record['unit_transaction_ids']
        if not isinstance(ids,list) or not 0<len(ids)<=MAX_ROWS or len(set(map(ident,ids)))!=len(ids):
            return out(invalid)
        open_on,cutoff,recorded=(day(record[k]) for k in ('contract_open_on','cutoff_on','recorded_on'))
        through=day(doc['observed_through'])
        if not day(scope['objective_scope']['evidence_not_before'])<=open_on<=cutoff<=recorded<=through:
            return out(invalid)
        rejected=None
        if rejection_variant:
            commit=day(record['commitment_on']);rejected=day(record['rejected_on']);accepted=None
            if record['accepted_on'] is not None or not open_on<=commit<=rejected<=recorded:return out(invalid)
        elif full_cancel:
            commit=None if record['commitment_on'] is None else day(record['commitment_on'])
            accepted=None if record['accepted_on'] is None else day(record['accepted_on'])
        else:
            commit,accepted=(day(record[k]) for k in ('commitment_on','accepted_on'))
            if not open_on<=commit<=accepted<=recorded:return out(invalid)
        amount=record['shared_cost']
        if not isinstance(amount,str) or not re.fullmatch(r'(0|[1-9][0-9]{0,11})(\.[0-9]{1,8})?',amount):
            return out(invalid)
        modeled=Decimal(str(terms['batch_contract.shared_fulfillment_cost']))
        actual=Decimal(amount);price=Decimal(str(scope['price']))
        if not modeled.is_finite() or modeled<0 or not price.is_finite() or price<=0:
            return out(invalid)
        min_units,max_units,capacity,cutoff_day,fulfill,payout=(terms['batch_contract.'+k] for k in
            ('minimum_paid_units','maximum_paid_units','delivery_capacity_units','booking_cutoff_day',
             'fulfillment_days','payout_contract.post_acceptance_payout_days'))
        if (any(type(v) is not int for v in (min_units,max_units,capacity,cutoff_day,fulfill,payout))
                or not 0<min_units<=max_units<=capacity or not 0<=cutoff_day<=scope['deadline_days']
                or not 0<=fulfill<=3660 or not 0<=payout<=3660):
            return out(invalid)
        c=doc['joint_batch_receipt'];r=c['receipt']
        if (not isinstance(c,dict) or set(c)!={'batch_id','receipt','line_locator'}
                or c['batch_id']!=batch_id or not isinstance(r,dict)
                or set(r)!={'kind','id','sha256'} or r['kind']!='external_receipt'
                or not isinstance(r['id'],str) or not r['id'] or r['id'].strip()!=r['id']
                or not isinstance(r['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',r['sha256'])):
            return out('HOLD_INVALID_BATCH_SCOPE_RECEIPT_MAP')
        a,b=line_span(c['line_locator']);ref=(r['id'],r['sha256'])
        used={(v['receipt']['sha256'],line_span(v['line_locator'])[0])
              for name in ('occurrence_receipts','availability_receipts','transaction_receipts')
              for v in doc[name]}
        if a!=b or ref[1]==address[1] or (ref[1],a) in used:
            return out('HOLD_INVALID_BATCH_SCOPE_RECEIPT_MAP')
        expected={batch_id:dict(protocol=BATCH_REJECTION_RECORD_PROTOCOL if rejection_variant else BATCH_REFUND_RECORD_PROTOCOL if refund_variant else BATCH_RECORD_PROTOCOL,cohort_id=doc['cohort_id'],
            cohort_scope_sha256=hashlib.sha256(canonical(scope)).hexdigest(),**record)}
        match='EXACT_BATCH_SCOPE_LINE_MATCH_ONLY'
        results,unresolved=resolve_exact_record_lines(expected,{batch_id:(ref,a)},joint_support,supplied,matched,
            id_field='batch_id',match_status=match,mismatch_status='BATCH_SCOPE_LINE_SCOPE_OR_VALUE_MISMATCH')
        lineage=dict(required_count=1,matched_count=results[match],unresolved=unresolved,status_counts=dict(results),
                     independent_lineage_verified=False)
        if results[match]!=1:return out('HOLD_BATCH_SCOPE_RECEIPT_UNRESOLVED',lineage=lineage)
        # A typed terminal event cannot silently add a completed/refunded
        # unit to the generic cohort, whose independently byte-matched
        # denominator would then contradict this exact batch comparison.
        rows={r['buyer_id']:r for r in doc['prospects']}
        terminal_issues=[]
        for (bid,tid,_),g in sorted(groups.items()):
            for stage,role in (('accepted','ACCEPTANCE'),('cleared','BATCH_PAYOUT'),('refund','REFUND')):
                if role in g and (rows[bid][stage] or {}).get('id')!=g[role]['event_id']:
                    terminal_issues.append('TERMINAL_ROLE_WITHOUT_EXACT_GENERIC_OCCURRENCE:'+stage+':'+tid)
        if terminal_issues:
            return out('HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY',lineage=lineage,issues=terminal_issues,
                       declared_comparison_complete=False)
        if refund_variant or rejection_variant:
            return compare_batch_refund_original(record,scope,groups,out,lineage,
                open_on,cutoff,recorded,commit,accepted,price,actual,modeled,
                min_units,max_units,capacity,cutoff_day,fulfill,payout,full_cancel,rejected_on=rejected)
        issues=[];funded=0
        # No two independent batches, omitted members or invented units can
        # satisfy one shared obligation. A roster is a declaration only.
        if set(ids)!={key[1] for key in groups}:issues.append('BATCH_ROSTER_NOT_EXACT_DECLARED_TRANSACTIONS')
        if (cutoff-open_on).days!=cutoff_day:issues.append('BATCH_CUTOFF_MODEL_DAY_MISMATCH')
        if commit!=cutoff:issues.append('COMMITMENT_NOT_AT_CUTOFF')
        if not 0<=(accepted-commit).days<=fulfill:issues.append('JOINT_ACCEPTANCE_OUTSIDE_FULFILLMENT_BOUND')
        if actual!=modeled:issues.append('SHARED_COST_DIFFERS_FROM_MODEL')
        cancelled=terms.get('batch_contract.partial_refund_contract.cancelled_paid_units_at_cutoff',0)
        if type(cancelled) is not int or not 0<=cancelled<=max_units:return out(invalid)
        if cancelled:issues.append('MODELED_PARTIAL_CANCELLATION_REQUIRES_SEPARATE_BATCH_RECONCILIATION')
        required={'BOOKING','PAID_ORDER','RESTRICTED_DEPOSIT','SUPPLIER_COMMITMENT','ACCEPTANCE','BATCH_PAYOUT'}
        for key,g in sorted(groups.items()):
            tid=key[1]
            def issue(code):issues.append(code+':'+tid)
            if not required<=g.keys():
                issue('SHARED_MEMBER_REQUIRED_ROLE_MISSING');continue
            if {'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','CANCELLATION','REFUND'}&g.keys():
                issue('CANCELLATION_OR_REFUND_REQUIRES_SEPARATE_BATCH_RECONCILIATION');continue
            # The accepted-batch original asserts funded membership and
            # fulfillment, not subsequent payout. Later payout evidence can
            # legitimately postdate the original; later records of its own
            # asserted legs cannot establish the as-recorded comparison.
            if any(day(g[r]['recorded_on'])>recorded for r in required-{'BATCH_PAYOUT'}):
                issue('BATCH_ORIGINAL_PREDATES_CUTOFF_ROLE_RECORD')
            booking=day(g['BOOKING']['on']);paid=day(g['PAID_ORDER']['on']);dep=day(g['RESTRICTED_DEPOSIT']['on'])
            if not open_on<=booking<=paid<=dep<=cutoff:issue('MEMBER_FUNDING_OUTSIDE_ORDERED_CUTOFF_WINDOW')
            if not open_on<=booking<=cutoff:issue('BOOKING_OUTSIDE_BATCH_CONTRACT_WINDOW')
            if not open_on<=paid<=cutoff:issue('PAID_ORDER_OUTSIDE_BATCH_CONTRACT_WINDOW')
            if dep>cutoff:issue('DEPOSIT_AFTER_CUTOFF')
            if dep<open_on:issue('DEPOSIT_BEFORE_BATCH_CONTRACT_WINDOW')
            if Decimal(g['RESTRICTED_DEPOSIT']['amount'])!=price:issue('DEPOSIT_NOT_FULL_MODELED_GROSS')
            elif open_on<=booking<=paid<=dep<=cutoff:funded+=1
            if day(g['SUPPLIER_COMMITMENT']['on'])!=commit:issue('MEMBER_COMMITMENT_DATE_DIFFERS_FROM_SHARED_COMMITMENT')
            if not commit<=day(g['ACCEPTANCE']['on'])<=accepted:issue('MEMBER_ACCEPTANCE_OUTSIDE_JOINT_DELIVERY')
            released=day(g['BATCH_PAYOUT']['on'])
            if released<accepted:issue('PAYOUT_BEFORE_JOINT_ACCEPTANCE')
            elif (released-accepted).days>payout:issue('PAYOUT_AFTER_JOINT_ACCEPTANCE_BOUND')
            if Decimal(g['BATCH_PAYOUT']['amount'])!=price:issue('PAYOUT_NOT_FULL_MODELED_GROSS')
        if not min_units<=funded<=max_units or len(ids)>max_units or len(ids)>capacity or funded!=len(ids):
            issues.append('FUNDED_UNITS_OUTSIDE_MODELED_BOUNDS')
        return out('HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY' if issues else 'DECLARED_BATCH_SCOPE_COMPARISON_ONLY',
            lineage=lineage,issues=issues,declared_batch_id=batch_id,declared_commitment_id=commitment_id,declared_supplier_id=supplier_id,
            declared_contract_open_on=record['contract_open_on'],declared_cutoff_on=record['cutoff_on'],
            declared_joint_acceptance_on=record['accepted_on'],funded_unit_count=funded,
            shared_cost_comparison=dict(declared_gross=format(actual,'f'),modeled_gross=format(modeled,'f'),
                discrepancy=actual!=modeled),limitations='One declared original batch comparison only; full-source completeness, operator/customer obligations, actual cash and authentication remain independently unproven.')
    except (ValueError,TypeError,KeyError,OverflowError,InvalidOperation,RecursionError):
        return out(invalid)


def compare_batch_refund_original(record,scope,groups,out,lineage,open_on,cutoff,recorded,commit,accepted,
                                  price,actual,modeled,min_units,max_units,capacity,cutoff_day,fulfill,payout,full_cancel,rejected_on=None):
    """An adverse original can reconcile dates and declared amounts, never discharge liabilities.

    The original is separately byte-matched by the existing caller. This
    narrow model covers cutoff cancellation and the separately versioned
    postcommit rejection before acceptance, including explicitly requested
    cutoff cancellations only when the remaining funded batch meets the
    minimum. The two disjoint member dispositions have different refund
    clocks. No post-acceptance claim, supplier recovery, or multi-leg
    monetary event is inferred from absent events.
    """
    rejection_variant=rejected_on is not None
    invalid='HOLD_INVALID_BATCH_SCOPE_EXPORT';terms=scope['stage_timing_terms']
    prefix='batch_contract.partial_refund_contract.'
    if terms.get(prefix+'scope')!=PARTIAL_REFUND_SCOPE:return out('HOLD_UNMAPPED_BATCH_REFUND_CONTRACT',lineage=lineage)
    voluntary_count,partial_lag,full_lag=(terms[prefix+'cancelled_paid_units_at_cutoff'],terms[prefix+'partial_refund_days'],terms['batch_contract.refund_days'])
    if (any(type(v) is not int for v in (voluntary_count,partial_lag,full_lag))
            or not 0<=voluntary_count<=max_units or not 0<=partial_lag<=3660 or not 0<=full_lag<=3660):
        return out(invalid,lineage=lineage)
    fee=Decimal(str(terms[prefix+'refund_fee_per_unit']))
    raw_fee=record['refund_fee_total']
    if (not fee.is_finite() or fee<0 or not isinstance(raw_fee,str)
            or not re.fullmatch(r'(0|[1-9][0-9]{0,15})(\.[0-9]{1,8})?',raw_fee)):
        return out(invalid,lineage=lineage)
    refund_fee=Decimal(raw_fee)
    ids=set(record['unit_transaction_ids']);requested=record['requested_cancelled_transaction_ids']
    if not isinstance(requested,list) or len(requested)>MAX_ROWS or len(set(map(ident,requested)))!=len(requested):
        return out(invalid,lineage=lineage)
    requested=set(requested)
    issues=[]
    if not requested<=ids:issues.append('REQUESTED_CANCELLATION_ROSTER_NOT_FUNDED_MEMBERS')
    if ids!={k[1] for k in groups}:issues.append('BATCH_ROSTER_NOT_EXACT_DECLARED_TRANSACTIONS')
    if (cutoff-open_on).days!=cutoff_day:issues.append('BATCH_CUTOFF_MODEL_DAY_MISMATCH')
    # A full cutoff cancellation is modeled with no shared supplier commitment
    # or cancellation charge; a live liability or unknown terms cannot be
    # guessed away. A full post-commitment rejection is a different route.
    if rejection_variant:
        if record['supplier_obligation']!='SINGLE_SHARED_COMMITMENT_AT_CUTOFF_NO_RECOVERY_DECLARED':
            issues.append('REJECTED_SHARED_SUPPLIER_LIABILITY_UNRESOLVED')
        if commit!=cutoff:issues.append('COMMITMENT_NOT_AT_CUTOFF')
        if not 0<=(rejected_on-commit).days<=fulfill:issues.append('JOINT_REJECTION_OUTSIDE_FULFILLMENT_BOUND')
        if actual!=modeled:issues.append('SHARED_COST_DIFFERS_FROM_MODEL')
    elif full_cancel:
        if (record['supplier_obligation']!='NO_SUPPLIER_COMMITMENT_OR_LIABILITY_AT_CUTOFF'
                or record['commitment_id'] is not None or commit is not None or accepted is not None or actual!=0):
            issues.append('FULL_CANCELLATION_SUPPLIER_LIABILITY_UNRESOLVED')
    else:
        if record['supplier_obligation']!='SINGLE_SHARED_COMMITMENT_AT_CUTOFF':
            issues.append('RETAINED_SHARED_SUPPLIER_LIABILITY_UNRESOLVED')
        if commit!=cutoff:issues.append('COMMITMENT_NOT_AT_CUTOFF')
        if not 0<=(accepted-commit).days<=fulfill:issues.append('JOINT_ACCEPTANCE_OUTSIDE_FULFILLMENT_BOUND')
        if actual!=modeled:issues.append('SHARED_COST_DIFFERS_FROM_MODEL')
    funded=0;refunded=0;retained=0;cancelled_count=0;refund_role_count=0
    # Separate scope/identity defects from actual refund discrepancies. A
    # valid cancellation can have incomplete or late refund evidence; retain
    # a conditional exposure even then, without treating it as settled.
    refund_issues=[];exposure_units=[]
    through=day(scope['objective_scope']['as_of'])
    common={'BOOKING','PAID_ORDER','RESTRICTED_DEPOSIT'}
    for key,g in sorted(groups.items()):
        tid=key[1]
        def issue(code):issues.append(code+':'+tid)
        if not common<=g.keys():
            issue('SHARED_MEMBER_REQUIRED_ROLE_MISSING');continue
        if any(day(g[r]['recorded_on'])>recorded for r in common|
               ({'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','SUPPLIER_COMMITMENT','ACCEPTANCE','BATCH_DELIVERY_REJECTION'}&g.keys())):
            issue('BATCH_ORIGINAL_PREDATES_CUTOFF_ROLE_RECORD')
        booking,paid,dep=(day(g[r]['on']) for r in ('BOOKING','PAID_ORDER','RESTRICTED_DEPOSIT'))
        if not open_on<=booking<=paid<=dep<=cutoff:issue('MEMBER_FUNDING_OUTSIDE_ORDERED_CUTOFF_WINDOW')
        if Decimal(g['RESTRICTED_DEPOSIT']['amount'])!=price:issue('DEPOSIT_NOT_FULL_MODELED_GROSS')
        elif open_on<=booking<=paid<=dep<=cutoff:funded+=1
        cancelled=rejection_variant or full_cancel or tid in requested
        # Voluntary members leave before the shared commitment. They owe the
        # cutoff-anchored partial refund even if every committed member is
        # subsequently rejected. The same funded unit cannot take both paths.
        member_rejected=rejection_variant and tid not in requested
        role='BATCH_DELIVERY_REJECTION' if member_rejected else 'FULL_BATCH_CANCELLATION' if full_cancel else 'UNIT_CANCELLATION_AT_CUTOFF'
        anchor=rejected_on if member_rejected else cutoff
        cancellation_roles={'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','CANCELLATION','BATCH_DELIVERY_REJECTION'}
        if cancelled:
            cancelled_count+=1
            def refund_issue(code):refund_issues.append(code+':'+tid)
            if role not in g or (cancellation_roles&g.keys())!={role}:
                issue('CANCELLATION_ROSTER_ROLE_MISMATCH')
            elif day(g[role]['on'])!=anchor:issue('REJECTION_NOT_AT_DECLARED_BATCH_REJECTION' if member_rejected else 'CANCELLATION_NOT_AT_CUTOFF')
            allowed=common|{role,'REFUND'}
            if member_rejected:
                allowed.add('SUPPLIER_COMMITMENT')
                if 'SUPPLIER_COMMITMENT' not in g or day(g['SUPPLIER_COMMITMENT']['on'])!=commit:
                    issue('MEMBER_COMMITMENT_DATE_DIFFERS_FROM_SHARED_COMMITMENT')
                if {'ACCEPTANCE','BATCH_PAYOUT'}&g.keys():issue('REJECTED_MEMBER_HAS_ACCEPTANCE_OR_PAYOUT')
            elif {'SUPPLIER_COMMITMENT','ACCEPTANCE','BATCH_PAYOUT'}&g.keys():
                issue('CANCELLED_MEMBER_HAS_COMMITMENT_ACCEPTANCE_OR_PAYOUT')
            due=anchor+timedelta(days=full_lag if full_cancel or member_rejected else partial_lag)
            refund=g.get('REFUND')
            declared=Decimal(0)
            is_late=False
            if refund is None:
                refund_issue('MISSING_FULL_REFUND_ROLE')
            else:
                refund_role_count+=1
                declared=Decimal(refund['amount'])
                if declared!=price:refund_issue('REFUND_NOT_FULL_MODELED_GROSS')
                when=day(refund['on']);is_late=when>due
                if when<anchor:issue('REFUND_OUTSIDE_REJECTION_BOUND' if member_rejected else 'REFUND_OUTSIDE_CUTOFF_BOUND')
                elif is_late:refund_issue('REFUND_OUTSIDE_REJECTION_BOUND' if member_rejected else 'REFUND_OUTSIDE_CUTOFF_BOUND')
                if day(refund['recorded_on'])>recorded:issue('BATCH_ORIGINAL_PREDATES_DECLARED_REFUND_RECORD')
                # A mismatched amount is not a fully refunded unit.
                if declared==price and when>=anchor and day(refund['recorded_on'])<=recorded:refunded+=1
            gap=max(Decimal(0),price-declared)
            exposure_units.append(dict(transaction_id=tid,buyer_id=key[0],
                deposit_event_id=g['RESTRICTED_DEPOSIT']['event_id'],
                cancellation_event_id=g.get(role,{}).get('event_id'),
                cancellation_role=role,refund_anchor_on=anchor.isoformat(),
                refund_event_id=refund['event_id'] if refund else None,
                refund_on=refund['on'] if refund else None,due_on=due.isoformat(),
                modeled_full_refund_gross=format(price,'f'),declared_refund_role_gross=format(declared,'f') if refund else None,
                unreconciled_modeled_refund_gross=format(gap,'f'),
                declared_excess_refund_gross=format(max(Decimal(0),declared-price),'f'),
                past_due_unreconciled_modeled_refund_gross=format(gap if through>due else Decimal(0),'f'),
                declared_late_refund_gross=format(declared if is_late else Decimal(0),'f')))
            if g.keys()-allowed:issue('UNMAPPED_CANCELLED_MEMBER_ROLE')
        else:
            if cancellation_roles&g.keys() or 'REFUND' in g:issue('CANCELLATION_ROSTER_ROLE_MISMATCH')
            required=common|{'SUPPLIER_COMMITMENT','ACCEPTANCE','BATCH_PAYOUT'}
            if g.keys()!=required:issue('RETAINED_MEMBER_ROLE_SET_NOT_EXACT');continue
            if day(g['SUPPLIER_COMMITMENT']['on'])!=commit:issue('MEMBER_COMMITMENT_DATE_DIFFERS_FROM_SHARED_COMMITMENT')
            if not commit<=day(g['ACCEPTANCE']['on'])<=accepted:issue('MEMBER_ACCEPTANCE_OUTSIDE_JOINT_DELIVERY')
            if not 0<=(day(g['BATCH_PAYOUT']['on'])-accepted).days<=payout:issue('PAYOUT_OUTSIDE_JOINT_ACCEPTANCE_BOUND')
            if Decimal(g['BATCH_PAYOUT']['amount'])!=price:issue('PAYOUT_NOT_FULL_MODELED_GROSS')
            retained+=1
    if not 0<funded<=max_units or len(ids)>capacity or funded!=len(ids):issues.append('FUNDED_UNITS_OUTSIDE_MODELED_BOUNDS')
    if voluntary_count>funded:issues.append('REQUESTED_CANCELLATION_COUNT_EXCEEDS_FUNDED_UNITS')
    if len(requested)!=voluntary_count:issues.append('REQUESTED_CANCELLATION_COUNT_DIFFERS_FROM_MODEL')
    if rejection_variant:
        if not min_units<=funded-len(requested)<=max_units or retained or cancelled_count!=funded:issues.append('REJECTED_BATCH_FUNDED_UNITS_OUTSIDE_MODELED_BOUNDS')
        elif refunded!=funded:refund_issues.append('REJECTED_BATCH_NOT_ALL_FUNDED_UNITS_REFUNDED')
    elif full_cancel:
        if funded-len(requested)>=min_units:issues.append('FULL_CANCELLATION_NOT_BELOW_RETAINED_MINIMUM')
        if retained or cancelled_count!=funded:issues.append('FULL_CANCELLATION_NOT_ALL_FUNDED_UNITS_REFUNDED')
        elif refunded!=funded:refund_issues.append('FULL_CANCELLATION_NOT_ALL_FUNDED_UNITS_REFUNDED')
    elif not (0<len(requested)==cancelled_count and retained==funded-cancelled_count and min_units<=retained<=max_units):
        issues.append('RETAINED_OR_REFUNDED_UNITS_OUTSIDE_MODELED_BOUNDS')
    elif refunded!=cancelled_count:refund_issues.append('RETAINED_OR_REFUNDED_UNITS_OUTSIDE_MODELED_BOUNDS')
    # The model's full-refund fee exposure follows cancellation obligations,
    # not the number of refund roles whose payment has already been recorded.
    modeled_fee=fee*cancelled_count
    if refund_fee!=modeled_fee:refund_issues.append('REFUND_FEE_LIABILITY_DIFFERS_FROM_MODEL')
    all_issues=issues+refund_issues
    kw=dict(lineage=lineage,issues=all_issues,declared_comparison_complete=not all_issues,
        declared_batch_id=record['batch_id'],declared_supplier_id=record['supplier_id'],declared_commitment_id=record['commitment_id'],
        declared_cutoff_on=record['cutoff_on'],declared_joint_acceptance_on=record['accepted_on'],
        funded_unit_count=funded,refunded_unit_count=refunded,retained_unit_count=retained,
        recorded_refund_role_count=refund_role_count,
        requested_cancelled_transaction_ids=sorted(requested),declared_disposition=record['disposition'],
        liability_extinguished=False,actual_cash_verified=False)
    # Only an internally reconciled cancellation identity and scope can
    # produce this arithmetic. Unmatched/missing evidence is not proof a
    # payment was never made; excess from one buyer cannot offset another.
    if not issues and len(exposure_units)==cancelled_count:
        def total(field):
            return format(sum((Decimal(u[field]) for u in exposure_units if u[field] is not None),Decimal(0)),'f')
        kw['declared_refund_exposure']=dict(currency=record['currency'],cutoff_on=cutoff.isoformat(),
            observed_through=through.isoformat(),units=exposure_units,
            **{field:total(field) for field in ('modeled_full_refund_gross','declared_refund_role_gross',
                'unreconciled_modeled_refund_gross','declared_excess_refund_gross',
                'past_due_unreconciled_modeled_refund_gross','declared_late_refund_gross')},
            declared_shared_supplier_liability=format(actual,'f'),
            modeled_additional_refund_fee_exposure=format(modeled_fee,'f'),
            declared_additional_refund_fee_liability=format(refund_fee,'f'),
            actual_cash_verified=False,liability_extinguished=False,execution_authorized=False,
            limitations='Modeled conditional refund exposure less exact declared role amounts on each cancelled unit; refunded_unit_count counts exact full-gross roles, not partial or excess amounts. Missing lines do not prove nonpayment; late means later date bin than modeled due day; due day remains censored. Supplier and fee amounts are separate declared/model liabilities, not verified payments or net cash. Authenticate completeness, actual bank/escrow movement, fees and obligations before reconstruction.')
    if rejection_variant:
        kw['declared_rejection_on']=record['rejected_on']
        if not issues:
            kw['declared_committed_at_cutoff_unit_count']=funded-len(requested)
        if 'declared_refund_exposure' in kw:kw['declared_refund_exposure']['rejected_on']=record['rejected_on']
    if all_issues:return out('HOLD_DECLARED_BATCH_SCOPE_DISCREPANCY',**kw)
    return out('HOLD_BATCH_REJECTION_LIABILITY_REVIEW_REQUIRED' if rejection_variant else 'HOLD_BATCH_REFUND_LIABILITY_REVIEW_REQUIRED',**kw,
        declared_amounts=dict(restricted_gross=format(price*funded,'f'),refunded_gross=format(price*refunded,'f'),
            payout_gross=format(price*retained,'f'),shared_supplier_liability=format(actual,'f'),
            additional_refund_fee_liability=format(refund_fee,'f')),
        required_independent_resolution='Authenticate complete funded/voluntary/refunded/retained roster, actual escrow movement, refund receipts, separate fee expense receipts, supplier terms and any remaining liabilities. Reconstruct or stop; do not treat declared parity as successful validation or net cash.',
        limitations='Exact declared single adverse batch amounts and clocks only; neither refund extinction, actual cash, net economics, complete cost coverage, nor supplier release is proven.')


def compare_declared_gross_roles(groups,scope,batch_comparison=None):
    """Conditional gross-unit comparisons ONLY after exact typed line matching.

    The existing model counts price as gross sale/own fee and books processor
    expense separately. A restricted deposit is not an additional sale when
    its value is released. No observed account balances, actual liquidity,
    liability discharge, net cash or authorization can be derived here.
    """
    mode=scope['model_mode'];terms=scope['stage_timing_terms']
    price=Decimal(str(scope['price']))
    if not price.is_finite() or price<=0:raise ValueError('positive modeled unit price required')
    amounts=[];issues=[];missing=[];batch=[]
    cancellations={'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','CANCELLATION','BATCH_DELIVERY_REJECTION'}
    for key,g in sorted(groups.items()):
        base=dict(buyer_id=key[0],transaction_id=key[1],period_id=key[2])
        def issue(code):issues.append(dict(base,code=code))
        def need(role,reason='MISSING_EXACT_FULL_ROLE'):
            missing.append(dict(base,role=role,reason=reason))
        def compare(role,expected,*,required=True):
            if role not in g:
                if required:need(role)
                return
            observed=Decimal(g[role]['amount'])
            if expected is None:
                need(role,'MODEL_GROSS_AMOUNT_UNMAPPED')
                return
            expected=Decimal(str(expected))
            if not expected.is_finite() or expected<=0:raise ValueError('positive modeled gross amount required')
            different=observed!=expected
            amounts.append(dict(base,role=role,event_id=g[role]['event_id'],cash_class=g[role]['cash_class'],
                                expected_gross=format(expected,'f'),declared_gross=format(observed,'f'),
                                discrepancy=different))
            if different:issue('GROSS_ROLE_AMOUNT_DIFFERS_FROM_MODEL:'+role)
        unmapped=unmapped_transaction_roles(mode,g)
        for role in unmapped:issue('UNMODELED_TRANSACTION_ROLE:'+role)
        cancelled=bool(cancellations&g.keys())
        if 'PAID_ORDER' not in g:need('PAID_ORDER')
        if mode=='joint_batch':
            before_issues=len(issues);before_missing=len(missing)
            compare('RESTRICTED_DEPOSIT',price)
            dep=g.get('RESTRICTED_DEPOSIT');payout=g.get('BATCH_PAYOUT');refund=g.get('REFUND')
            if payout:
                compare('BATCH_PAYOUT',price)
                if cancelled or refund:issue('BATCH_PAYOUT_AND_CANCELLATION_OR_REFUND')
                if dep and Decimal(dep['amount'])!=Decimal(payout['amount']):issue('BATCH_PAYOUT_AMOUNT_DIFFERS_FROM_DEPOSIT')
                if dep and day(payout['on'])<day(dep['on']):issue('BATCH_PAYOUT_BEFORE_DEPOSIT')
                if 'ACCEPTANCE' not in g:need('ACCEPTANCE')
                elif day(payout['on'])<day(g['ACCEPTANCE']['on']):issue('BATCH_PAYOUT_BEFORE_ACCEPTANCE')
            if refund:
                compare('REFUND',price)
                if (not {'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','BATCH_DELIVERY_REJECTION'}&g.keys()
                    or 'UNIT_CANCELLATION_AT_CUTOFF' in g and 'batch_contract.partial_refund_contract.partial_refund_days' not in terms):
                    need('CANCELLATION','EXACT_MODELED_CANCELLATION_ROLE_REQUIRED')
                if dep and Decimal(dep['amount'])!=Decimal(refund['amount']):issue('BATCH_REFUND_AMOUNT_DIFFERS_FROM_DEPOSIT')
                if dep and day(refund['on'])<day(dep['on']):issue('BATCH_REFUND_BEFORE_DEPOSIT')
                if any(day(refund['on'])<day(g[r]['on']) for r in cancellations&g.keys()):
                    issue('BATCH_REFUND_BEFORE_CANCELLATION')
            if dep and 'BOOKING' in g and day(dep['on'])<day(g['BOOKING']['on']):issue('BATCH_DEPOSIT_BEFORE_BOOKING')
            if dep and 'ACCEPTANCE' in g and day(g['ACCEPTANCE']['on'])<day(dep['on']):issue('BATCH_ACCEPTANCE_BEFORE_DEPOSIT')
            if dep and any(day(g[r]['on'])<day(dep['on']) for r in
                           {'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','BATCH_DELIVERY_REJECTION'}&g.keys()):
                issue('BATCH_CANCELLATION_BEFORE_DEPOSIT')
            if len(cancellations&g.keys())>1:issue('CONFLICTING_CANCELLATION_ROLES')
            if not payout and not refund:need('REFUND' if cancelled else 'BATCH_PAYOUT')
            disposition=('CONFLICTING_RELEASE_AND_REFUND_HOLD' if payout and (cancelled or refund) else
                         'AMOUNT_OR_ORDER_UNRESOLVED' if unmapped or len(issues)>before_issues or len(missing)>before_missing else
                         'PAYOUT_RELEASE_OF_SAME_DECLARED_DEPOSIT_ONLY' if payout and dep else
                         'REFUND_OF_SAME_DECLARED_DEPOSIT_ONLY' if refund and dep else
                         'RESTRICTED_OR_UNRESOLVED_DEPOSIT_HOLD')
            batch.append(dict(base,disposition=disposition,deposit_event_id=dep['event_id'] if dep else None,
                              payout_event_id=payout['event_id'] if payout else None,
                              refund_event_id=refund['event_id'] if refund else None))
        elif mode=='payer_route_one_off':
            compare('FEE_CLEARANCE',price)
            route=terms.get('payer_route_contract.route')
            vendor=terms.get('payer_route_contract.vendor_amount_per_sale')
            expected_roles={'COORDINATOR_ADVANCES_REIMBURSED':('VENDOR_ADVANCE','PRINCIPAL_REIMBURSEMENT'),
                            'COORDINATOR_BEAR_UNREIMBURSED':('VENDOR_EXPENSE',),
                            'BUYER_PAYS_VENDOR_DIRECT':('DIRECT_VENDOR_PAYMENT',)}[route]
            for role in expected_roles:compare(role,vendor)
            for role in ('VENDOR_ADVANCE','PRINCIPAL_REIMBURSEMENT','VENDOR_EXPENSE','DIRECT_VENDOR_PAYMENT'):
                if role not in expected_roles and role in g:issue('CASH_ROLE_CONTRADICTS_PAYER_ROUTE:'+role)
            if 'VENDOR_ADVANCE' in g and 'PRINCIPAL_REIMBURSEMENT' in g:
                if Decimal(g['VENDOR_ADVANCE']['amount'])!=Decimal(g['PRINCIPAL_REIMBURSEMENT']['amount']):
                    issue('VENDOR_PRINCIPAL_AMOUNT_NOT_RECONCILED')
                if day(g['PRINCIPAL_REIMBURSEMENT']['on'])<day(g['VENDOR_ADVANCE']['on']):
                    issue('PRINCIPAL_RECOVERY_BEFORE_ADVANCE')
        else:
            compare('SALE_CLEARANCE',price)
        if mode!='joint_batch' and (cancelled or 'REFUND' in g):
            need('REFUND','NO_MATCHED_MODEL_REFUND_LIABILITY_CONTRACT')
    if not groups:missing.append(dict(role='TRANSACTION',reason='NO_DECLARED_FULL_TRANSACTION'))
    status=('HOLD_DECLARED_CASH_DISCREPANCY' if issues else
            'HOLD_CASH_ROLE_INCOMPLETE' if missing or not amounts else 'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
    # An individual-unit diagnostic remains useful, but plural units or an
    # explicit modeled cutoff require shared batch identity before the
    # aggregate comparison status can be clear.
    if (mode=='joint_batch' and status=='DECLARED_GROSS_ROLE_COMPARISON_ONLY'
            and (len(groups)>1 or 'batch_contract.booking_cutoff_day' in terms
                 or (batch_comparison or {}).get('scope_comparison_required') is True)
            and (batch_comparison or {}).get('status')!='DECLARED_BATCH_SCOPE_COMPARISON_ONLY'):
        status='HOLD_BATCH_SCOPE_UNRESOLVED'
    return dict(DENIED,status=status,actual_cash_verified=False,amount_checks=amounts,issues=issues,
                unresolved_roles=missing,batch_unit_dispositions=batch,
                limitations='Declared full gross leg parity only; no summation, fees, net cash, cleared-funds authentication, intraday ordering, liability discharge, or completed actual transaction implied. Partial/multiple legs remain held; no credit to objective.')


def audit_transaction_roles(doc,address,joint_support,supplied,matched,line_span,arithmetic,lineage):
    """Scope-bound read-only declared role clock. No actual cash credit."""
    def out(status,**kw):
        return dict(DENIED,status=status,timing_verified=False,clock_checks=[],cash_reconciliation=_cash_role_hold(),**kw)
    if doc.get('protocol') not in (*BATCH_PROTOCOLS,PROTOCOL):return out('HOLD_NO_TRANSACTION_ROLE_DECLARATIONS')
    if arithmetic['status']=='HOLD_INVALID_MATCHED_COHORT':return out('HOLD_INVALID_MATCHED_COHORT')
    try:
        scope=doc['cohort_scope'];terms=scope['stage_timing_terms'];mode=scope['model_mode']
        through=day(doc['observed_through']);start=day(doc['first_contact_on'])
        periods=terms.get('recurring_contract.periods',[])
        period_map={r['id']:r for r in periods} if mode=='recurring_initial_cohort' else {}
        if mode=='recurring_initial_cohort' and not period_map:raise ValueError('missing modeled periods')
        first_period=next(iter(period_map),None)
        rows={r['buyer_id']:r for r in doc['prospects']};generic={}
        for r in rows.values():
            for stage in EVENTS:
                e=r[stage]
                if e:generic[e['id']]=(r['buyer_id'],stage,e)
        events=doc['transaction_events']
        if not isinstance(events,list) or len(events)>MAX_ROWS:raise ValueError('bounded role events required')
        expected={};groups={};transactions={};periods_seen={};linked=set()
        scope_hash=hashlib.sha256(canonical(scope)).hexdigest()
        roles=EXPORT_CONTRACT['transaction_roles']
        stage_roles={'paid':{'PAID_ORDER'},'accepted':{'ACCEPTANCE'},
                     'cleared':{'SALE_CLEARANCE','RESTRICTED_DEPOSIT','FEE_CLEARANCE','PRINCIPAL_REIMBURSEMENT','BATCH_PAYOUT'},
                     'refund':{'REFUND'}}
        for e in events:
            if not isinstance(e,dict) or set(e)!=set(EXPORT_CONTRACT['transaction_event_fields']):raise ValueError('role event shape')
            eid=ident(e['event_id']);bid=ident(e['buyer_id']);tid=ident(e['transaction_id'])
            buyer=rows[bid];paid=buyer['paid'];period=e['period_id'];role=e['role']
            if not paid or e['cohort_paid_event_id']!=paid['id'] or eid in expected:raise ValueError('paid cohort binding')
            if (period not in period_map if period_map else period is not None):raise ValueError('wrong period')
            if not start<=day(buyer['contact']['on'])<=day(e['on'])<=day(e['recorded_on'])<=through:raise ValueError('bad role dates')
            if e['currency']!=scope['objective_scope']['currency'] or e['cash_class']!=roles[role]:raise ValueError('wrong currency or role')
            if role=='BATCH_DELIVERY_REJECTION' and doc['protocol']!=BATCH_REJECTION_PROTOCOL:raise ValueError('rejection role requires v7 export')
            if e['cash_class']=='NON_CASH':
                if e['amount'] is not None:raise ValueError('noncash amount')
            else:
                a=e['amount']
                if not isinstance(a,str) or not re.fullmatch(r'(0|[1-9][0-9]{0,11})(\.[0-9]{1,8})?',a) or Decimal(a)<=0:
                    raise ValueError('exact positive decimal currency amount required')
            key=(bid,tid,period)
            if tid in transactions and transactions[tid]!=key:raise ValueError('transaction identity reuse')
            transactions[tid]=key
            if (bid,period) in periods_seen and periods_seen[bid,period]!=tid:raise ValueError('multiple transaction legs per modeled unit')
            periods_seen[bid,period]=tid
            g=groups.setdefault(key,{})
            if role in g:raise ValueError('multiple full or partial role legs unsupported')
            g[role]=e
            if eid in generic:
                b,stage,x=generic[eid]
                if b!=bid or role not in stage_roles.get(stage,set()) or e['on']!=x['on'] or e['recorded_on']!=x['recorded_on'] or period!=first_period:
                    raise ValueError('generic occurrence role/date differs')
                linked.add(eid)
            expected[eid]=dict(protocol=TRANSACTION_RECORD_PROTOCOL,cohort_id=doc['cohort_id'],cohort_scope_sha256=scope_hash,**e)
        declared=doc['transaction_receipts']
        if not isinstance(declared,list) or len(declared)!=len(expected):return out('HOLD_INVALID_TRANSACTION_RECEIPT_MAP')
        used=set();claims={}
        for c in doc['occurrence_receipts']+doc['availability_receipts']:
            a,b=line_span(c['line_locator'])
            if a!=b or (c['receipt']['sha256'],a) in used:return out('HOLD_INVALID_TRANSACTION_RECEIPT_MAP')
            used.add((c['receipt']['sha256'],a))
        for c in declared:
            r=c['receipt'];eid=ident(c['event_id'])
            if (set(c)!={'event_id','receipt','line_locator'} or eid not in expected or eid in claims
                or set(r)!={'kind','id','sha256'} or r['kind']!='external_receipt' or not isinstance(r['id'],str)
                or not r['id'] or r['id'].strip()!=r['id'] or not isinstance(r['sha256'],str) or not re.fullmatch('[a-f0-9]{64}',r['sha256'])):
                return out('HOLD_INVALID_TRANSACTION_RECEIPT_MAP')
            a,b=line_span(c['line_locator']);ref=(r['id'],r['sha256'])
            if a!=b or ref[1]==address[1] or (ref[1],a) in used:return out('HOLD_INVALID_TRANSACTION_RECEIPT_MAP')
            claims[eid]=(ref,a);used.add((ref[1],a))
        results,unresolved=resolve_exact_record_lines(expected,claims,joint_support,supplied,matched,
                id_field='event_id',match_status='EXACT_TRANSACTION_ROLE_LINE_MATCH_ONLY',mismatch_status='TRANSACTION_ROLE_LINE_SCOPE_OR_VALUE_MISMATCH')
        n=results['EXACT_TRANSACTION_ROLE_LINE_MATCH_ONLY']
        line=dict(required_count=len(expected),matched_count=n,unresolved=unresolved,status_counts=dict(results),independent_lineage_verified=False)
        if n!=len(expected) or lineage['status']!='ALL_DECLARED_OCCURRENCE_LINES_MATCH_ONLY':
            return out('HOLD_TRANSACTION_RECEIPTS_UNRESOLVED',lineage=line)
        required=set(eid for eid,(_,stage,_) in generic.items() if stage in stage_roles)
        if not expected or linked!=required:
            return out('HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED',lineage=line,missing_generic_occurrence_ids=sorted(required-linked))
        expected_clearance={'one_off':'SALE_CLEARANCE','payer_route_one_off':'FEE_CLEARANCE','joint_batch':'BATCH_PAYOUT','recurring_initial_cohort':'SALE_CLEARANCE'}.get(mode)
        wrong=[eid for eid in linked if generic[eid][1]=='cleared' and expected[eid]['role']!=expected_clearance]
        if wrong:return out('HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED',lineage=line,incompatible_clearance_ids=sorted(wrong))
        batch_comparison=(audit_joint_batch_original(doc,scope,groups,address,joint_support,supplied,matched,line_span)
                          if mode=='joint_batch' else None)
        checks=[];acquisition_checks=[];issues=[];missing=[]
        collection=scope['collection_days']
        def clock(key,g,a,b,bound):
            if type(bound) is not int or not 0<=bound<=3660:raise ValueError('invalid modeled clock')
            if a not in g or b not in g:
                age=(through-day(g[a]['on'])).days if a in g else None
                missing.append(dict(transaction_id=key[1],period_id=key[2],anchor=a,stage=b,bound_days=bound,
                    observed_anchor_age_days=age,unrecorded_past_bound=age>bound if age is not None else None))
                return
            delta=(day(g[b]['on'])-day(g[a]['on'])).days
            checks.append(dict(transaction_id=key[1],period_id=key[2],anchor=a,stage=b,bound_days=bound,observed_days=delta,discrepancy=not 0<=delta<=bound))
        def order(g,a,b):
            if a in g and b in g and day(g[b]['on'])<day(g[a]['on']):issues.append('CHRONOLOGY:'+a+'>'+b)
        def explicit_delivery_clocks(key,g,clearance_role):
            delivery=terms.get('delivery_contract')
            if delivery is None:return False
            if (not isinstance(delivery,dict) or terms.get('customer_prepay') is not False
                or delivery.get('scope')!='CASH_BACKED_SUPPLIER_COMMITMENT_THEN_ACCEPTED_SERVICE_THEN_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO'):
                raise ValueError('unmapped explicit delivery contract')
            acceptance=delivery['acceptance_lag_days'];clearance=delivery['post_acceptance_clearance_days']
            if any(type(n) is not int or not 0<=n<=3660 for n in (acceptance,clearance)) or acceptance+clearance!=collection:
                raise ValueError('invalid explicit delivery clock')
            # The cash-backed model commits at booking and models acceptance
            # from that day, not from a later actual commitment. A faster
            # clearance cannot compensate for a missed fulfillment deadline.
            clock(key,g,'SUPPLIER_COMMITMENT','ACCEPTANCE',acceptance)
            clock(key,g,'ACCEPTANCE',clearance_role,clearance)
            clock(key,g,'BOOKING','ACCEPTANCE',acceptance)
            return True
        def initial_acquisition_clock(key,g):
            # The modeled acquisition funnel (eligible contact -> reply ->
            # booked sale) has a distinct booking anchor. Matching the
            # generic paid-order window and the downstream collection clock
            # cannot establish it. A direct/pre-existing booking may be real
            # but cannot support this same reply-conditioned forecast.
            if mode=='recurring_initial_cohort' and key[2]!=first_period:return
            buyer=rows[key[0]]
            contact=buyer['contact'];reply=buyer['reply']
            lag=scope['values']['sales_days']
            if type(lag) is not int or not 0<=lag<=3660:raise ValueError('invalid acquisition clock')
            if 'BOOKING' not in g:
                missing.append(dict(transaction_id=key[1],period_id=key[2],
                    anchor='CONTACT',stage='BOOKING',bound_days=lag))
                return
            booking=day(g['BOOKING']['on']);delta=(booking-day(contact['on'])).days
            acquisition_checks.append(dict(transaction_id=key[1],period_id=key[2],
                contact_event_id=contact['id'],reply_event_id=reply['id'] if reply else None,
                booking_event_id=g['BOOKING']['event_id'],bound_days=lag,observed_days=delta,
                discrepancy=not 0<=delta<=lag))
            if reply is None:
                missing.append(dict(transaction_id=key[1],period_id=key[2],stage='LINKED_REPLY'))
            elif booking<day(reply['on']):issues.append('CHRONOLOGY:REPLY>BOOKING')
        for key,g in sorted(groups.items()):
            initial_acquisition_clock(key,g)
            # Paid orders do not prove booking or cleared unrestricted cash.
            if 'PAID_ORDER' not in g:missing.append(dict(transaction_id=key[1],stage='PAID_ORDER'))
            if 'ACCEPTANCE' not in g and not {'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','CANCELLATION','BATCH_DELIVERY_REJECTION'}&g.keys():
                missing.append(dict(transaction_id=key[1],stage='ACCEPTANCE'))
            order(g,'BOOKING','PAID_ORDER');order(g,'SUPPLIER_COMMITMENT','ACCEPTANCE')
            # These models reserve the supplier obligation at booking (or
            # at the funded batch cutoff). A supplier commitment before the
            # declared order/deposit cannot be reconciled to that cash clock.
            # The event may be real; hold for a different/translated plan,
            # rather than treating it as an invented expense or ignoring it.
            order(g,'BOOKING','SUPPLIER_COMMITMENT')
            for role in unmapped_transaction_roles(mode,g):
                issues.append('UNMODELED_TRANSACTION_ROLE:'+role)
            if mode=='joint_batch':
                # Versioned batch originals own the ordered funding gate.
                # The v4 role-only path has no original to compare.
                if doc['protocol']==PROTOCOL:order(g,'PAID_ORDER','RESTRICTED_DEPOSIT')
                order(g,'RESTRICTED_DEPOSIT','SUPPLIER_COMMITMENT')
            if mode=='payer_route_one_off':
                order(g,'BOOKING','VENDOR_ADVANCE');order(g,'BOOKING','VENDOR_EXPENSE')
            if mode=='one_off':
                if any(r in g for r in ('RESTRICTED_DEPOSIT','FEE_CLEARANCE','PRINCIPAL_REIMBURSEMENT','BATCH_PAYOUT')):
                    return out('HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED',lineage=line)
                if 'SALE_CLEARANCE' in g or 'CANCELLATION' not in g:clock(key,g,'BOOKING','SALE_CLEARANCE',collection)
                if not explicit_delivery_clocks(key,g,'SALE_CLEARANCE') and terms.get('customer_prepay') is False:
                    order(g,'ACCEPTANCE','SALE_CLEARANCE')
            elif mode=='payer_route_one_off':
                route=terms.get('payer_route_contract.route')
                if 'SALE_CLEARANCE' in g or 'RESTRICTED_DEPOSIT' in g or 'BATCH_PAYOUT' in g:
                    return out('HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED',lineage=line)
                if route not in ('COORDINATOR_ADVANCES_REIMBURSED','BUYER_PAYS_VENDOR_DIRECT','COORDINATOR_BEAR_UNREIMBURSED'):raise ValueError('missing payer route')
                clock(key,g,'BOOKING','FEE_CLEARANCE',collection)
                if not explicit_delivery_clocks(key,g,'FEE_CLEARANCE'):
                    order(g,'ACCEPTANCE','FEE_CLEARANCE')
                if route=='COORDINATOR_ADVANCES_REIMBURSED':
                    clock(key,g,'BOOKING','PRINCIPAL_REIMBURSEMENT',terms['payer_route_contract.reimbursement_lag_days'])
                    order(g,'VENDOR_ADVANCE','PRINCIPAL_REIMBURSEMENT')
                    if 'VENDOR_ADVANCE' not in g:missing.append(dict(transaction_id=key[1],stage='VENDOR_ADVANCE'))
                    else:
                        vendor=terms.get('payer_route_contract.vendor_amount_per_sale')
                        if vendor is not None and Decimal(g['VENDOR_ADVANCE']['amount'])!=Decimal(str(vendor)):
                            issues.append('VENDOR_ADVANCE_MODEL_AMOUNT_DISCREPANCY')
                        if 'PRINCIPAL_REIMBURSEMENT' in g and Decimal(g['VENDOR_ADVANCE']['amount'])!=Decimal(g['PRINCIPAL_REIMBURSEMENT']['amount']):
                            issues.append('PRINCIPAL_AMOUNT_DISCREPANCY')
                elif 'PRINCIPAL_REIMBURSEMENT' in g or 'VENDOR_ADVANCE' in g:issues.append('PRINCIPAL_ROLE_CONTRADICTS_PAYER_ROUTE')
            elif mode=='joint_batch':
                if 'SALE_CLEARANCE' in g or 'FEE_CLEARANCE' in g or 'PRINCIPAL_REIMBURSEMENT' in g:return out('HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED',lineage=line)
                if 'BATCH_DELIVERY_REJECTION' in g:
                    clock(key,g,'SUPPLIER_COMMITMENT','BATCH_DELIVERY_REJECTION',terms['batch_contract.fulfillment_days'])
                    clock(key,g,'BATCH_DELIVERY_REJECTION','REFUND',terms['batch_contract.refund_days'])
                elif 'FULL_BATCH_CANCELLATION' in g:
                    clock(key,g,'FULL_BATCH_CANCELLATION','REFUND',terms['batch_contract.refund_days'])
                elif 'UNIT_CANCELLATION_AT_CUTOFF' in g and 'batch_contract.partial_refund_contract.partial_refund_days' in terms:
                    clock(key,g,'UNIT_CANCELLATION_AT_CUTOFF','REFUND',terms['batch_contract.partial_refund_contract.partial_refund_days'])
                elif 'CANCELLATION' in g or 'REFUND' in g:missing.append(dict(transaction_id=key[1],stage='EXACT_CANCELLATION_ROLE_UNRESOLVED'))
                else:
                    lag=terms.get('batch_contract.payout_contract.post_acceptance_payout_days')
                    if lag is not None:
                        if batch_comparison and (batch_comparison['status']=='DECLARED_BATCH_SCOPE_COMPARISON_ONLY'
                                or (batch_comparison.get('declared_comparison_complete') is True
                                    and batch_comparison.get('status')=='HOLD_BATCH_REFUND_LIABILITY_REVIEW_REQUIRED')):
                            # Full shared acceptance is the modeled payout
                            # anchor; earlier individual acceptance is not.
                            delta=(day(g['BATCH_PAYOUT']['on'])-day(batch_comparison['declared_joint_acceptance_on'])).days
                            checks.append(dict(transaction_id=key[1],period_id=key[2],anchor='JOINT_BATCH_ACCEPTANCE',
                                stage='BATCH_PAYOUT',bound_days=lag,observed_days=delta,discrepancy=not 0<=delta<=lag))
                        else:clock(key,g,'ACCEPTANCE','BATCH_PAYOUT',lag)
                    else:missing.append(dict(transaction_id=key[1],stage='EXACT_BATCH_PAYOUT_CLOCK_UNRESOLVED'))
                    # Native successful batch has a separate commitment-to-
                    # acceptance clock. The protected scope supplies this
                    # explicit bound; do not infer it from payout duration.
                    if 'batch_contract.fulfillment_days' in terms:
                        clock(key,g,'SUPPLIER_COMMITMENT','ACCEPTANCE',terms['batch_contract.fulfillment_days'])
                # A fully funded order must reach restricted deposit within
                # the modeled booking-to-deposit window, even when refunded.
                # A quick payout/refund cannot compensate for a late deposit.
                clock(key,g,'BOOKING','RESTRICTED_DEPOSIT',collection)
                for role in ('FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','BATCH_DELIVERY_REJECTION'):
                    order(g,'RESTRICTED_DEPOSIT',role)
            elif mode=='recurring_initial_cohort':
                if any(r in g for r in ('RESTRICTED_DEPOSIT','FEE_CLEARANCE','PRINCIPAL_REIMBURSEMENT','BATCH_PAYOUT')):
                    return out('HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED',lineage=line)
                clock(key,g,'SUPPLIER_COMMITMENT','ACCEPTANCE',period_map[key[2]]['acceptance_lag_days'])
                clock(key,g,'ACCEPTANCE','SALE_CLEARANCE',collection)
                # No inference of renewal eligibility from later event alone.
                if key[2]!=first_period:
                    missing.append(dict(transaction_id=key[1],stage='INDEPENDENT_PRIOR_PERIOD_COMPLETION_AND_RENEWAL_REQUIRED'))
            else:raise ValueError('unknown model mode')
            if 'REFUND' in g:issues.append('REFUND_REQUIRES_LIABILITY_RECONCILIATION')
            elif {'FULL_BATCH_CANCELLATION','UNIT_CANCELLATION_AT_CUTOFF','CANCELLATION','BATCH_DELIVERY_REJECTION'}&g.keys():
                missing.append(dict(transaction_id=key[1],stage='REFUND_OR_LIABILITY_CLOSURE_UNRESOLVED'))
        status=('HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY' if issues or any(c['discrepancy'] for c in checks+acquisition_checks) else
                'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED' if missing or not checks else 'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        batch_scope={}
        if mode=='joint_batch':
            batch_scope['batch_scope_reconciliation']=batch_comparison
            if (status=='DECLARED_ROLE_CLOCK_COMPARISON_ONLY'
                    and (len(groups)>1 or 'batch_contract.booking_cutoff_day' in terms
                         or batch_comparison.get('scope_comparison_required') is True)
                    and batch_comparison['status']!='DECLARED_BATCH_SCOPE_COMPARISON_ONLY'):
                status='HOLD_BATCH_SCOPE_UNRESOLVED'
        return dict(DENIED,status=status,timing_verified=False,lineage=line,clock_checks=checks,acquisition_clock_checks=acquisition_checks,unresolved_clocks=missing,
                    role_discrepancies=issues,cash_reconciliation=compare_declared_gross_roles(groups,scope,batch_comparison),**batch_scope,limitations='Full-leg declared dates and amounts only; no actual cash aggregation, cleared-funds authentication, contractual completion, refund extinction, period renewal or forecast proof. Missing and partial roles held. As-of day censored.')
    except (ValueError,TypeError,KeyError,OverflowError,InvalidOperation,RecursionError):
        return out('HOLD_INVALID_TRANSACTION_ROLE_EXPORT')
