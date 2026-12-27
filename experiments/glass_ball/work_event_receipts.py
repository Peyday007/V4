"""Held receipt requirements for the *existing* validated dated work diagnostic.

No receipt transport, independent review, real events, cash effects or authority.
Separates claimed occurrence identities and disjoint physical receipt lines from
the scenario's conditional arithmetic; never infer a calendar origin from as_of.
"""
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
import re


ROLES = {
    'INTAKE_TERMS':'Original per-attempt intake (including rejected/unpaid), payer/order and exact bounded price, work, revision, fee and earliest closure terms.',
    'WORK_EXPENSE':'Actual paid work cost with disjoint original expense posting(s); work and acceptance are not equivalent.',
    'REVISION_EXPENSE':'Actual distinct revision expense, round/order and original posting(s).',
    'FIXED_EXPENSE':'Actual fixed-cost debit; reconcile exact disjoint cost lines, never a reserve or duplicated obligation.',
    'OTHER_EXPENSE':'Actual separate expense debit; reconcile scope and any unsupported authorization/bounds separately.',
    'ACCEPTANCE':'Original buyer acceptance for this order and exact completed work; no payment implied.',
    'CAPTURE_GROSS':'Original gross processor capture for this payer/order; never bank clearance.',
    'PROCESSOR_FEE':'Original separate withheld processor fee line or disjoint allocation, counted as expense once.',
    'BANK_NET_PAYOUT':'Original bank-settled net payout distinguished from processor capture and gross paid demand.',
    'REFUND_GROSS':'Original full processor refund for this order; do not count it as surviving paid demand.',
    'REFUND_BANK_DEBIT':'Original bank debit backing the refund; separate from gross refund and original processor fee expense.',
    'OBLIGATION_CLOSURE':'Original proof all remaining payment, work, refund, dispute and revision rights for this order truly closed no earlier than the declared bound.',
    'OWNER_MINUTES':'Actual attributed owner-time log for this event, including explicit evidence for asserted zero; not capacity availability.',
    'STANDING_PAYMENT':'Original separate dated noncancellable standing obligation and disjoint paid line; not a second charge.',
    'ORIGIN':'Original objective/plan clock start record; as_of is evidence reference, not a claimed calendar origin.',
}


def requirements(goal, proposal, audited, anchor, retained_context):
    # Reuse owners of exact decimal arithmetic, fingerprint and receipt spans.
    from planning import num, integer
    from plan_integration import fingerprint, RECEIPT_LINE_LOCATOR_CONTRACT
    dated=audited.get('conditional_dated_work_audit') or {}
    contract=dated.get('contract')
    scope=audited.get('scope_contract') or {}
    req=[]
    base_scope={'objective_scope':goal.get('objective_scope'),'local_scope':proposal.get('local_scope'),
        'packet_buyer_label':proposal.get('buyer'),'packet_transaction_unit_label':proposal['gb2_binding']['transaction_unit'],
        'local_transaction_basis':'ONE_DECLARED_WORK_INTAKE; PACKET_LABEL_LINK_ONLY_NOT_UNIT_EQUIVALENCE'}
    def money(v):
        n=num(v,'event receipt amount')
        # Reconcile exact bounded decimal text without enormous exponents.
        if not n:return '0'
        if n.as_tuple().exponent<-78:raise ValueError('event amount precision outside receipt contract')
        v=format(n,'f')
        if len(v)>80:raise ValueError('event amount precision outside receipt contract')
        return v
    def add(ident,role,day,raw,order=None,payer=None,close=None,amount=None,minutes=None):
        req.append({'id':ident,'role':role,'receipt_requirement':ROLES[role],
            'event_scope':dict(base_scope,day=day,order_id=order,payer_id=payer,closure_not_before_day=close,
                               event_declaration=raw),
            'amount':None if amount is None else money(amount),'owner_minutes':minutes})
    if contract:
        # Dated contract only exists after the original chronological audit.
        events=contract['events'];orders={}
        standing=dated.get('standing_payment_events',[])
        if events or standing:
            add('timeline:ORIGIN','ORIGIN',0,None)
        for raw in events:
            kind=raw['kind'];seq=raw['sequence'];day=integer(raw['day'],'event day')
            order=raw['order_id'].casefold() if 'order_id' in raw else None
            if kind=='INTAKE':
                orders[order]={'payer':raw['payer_id'].casefold(),'close':integer(raw['close_not_before_day'],'close day'),
                               'fee':None,'paid_out':False}
            o=orders.get(order,{})
            def event(role,amount=None,minutes=None):
                add(f'event:{integer(seq, "event sequence")}:{role}',role,day,raw,order,o.get('payer'),o.get('close'),amount,minutes)
            if kind=='INTAKE':event('INTAKE_TERMS')
            elif kind in ('WORK_SPEND','REVISION_SPEND','FIXED_SPEND','OTHER_SPEND'):
                event({'WORK_SPEND':'WORK_EXPENSE','REVISION_SPEND':'REVISION_EXPENSE',
                       'FIXED_SPEND':'FIXED_EXPENSE','OTHER_SPEND':'OTHER_EXPENSE'}[kind],raw['amount'])
            elif kind=='ACCEPT':event('ACCEPTANCE')
            elif kind=='CAPTURE':
                event('CAPTURE_GROSS',raw['amount']);event('PROCESSOR_FEE',raw['fee']);o['fee']=raw['fee']
            elif kind=='PAYOUT':
                event('BANK_NET_PAYOUT',raw['amount']);o['paid_out']=True
            elif kind=='REFUND':
                event('REFUND_GROSS',raw['amount'])
                event('REFUND_BANK_DEBIT',raw['amount'] if o['paid_out'] else o['fee'])
            elif kind=='CLOSE':event('OBLIGATION_CLOSURE')
            else:raise ValueError('unrecognized audited work action')
            event('OWNER_MINUTES',minutes=integer(raw['owner_minutes'],'owner minutes'))
        for raw in standing:
            ident=raw['standing_payment_id']
            add(f'standing:{ident}:STANDING_PAYMENT','STANDING_PAYMENT',raw['day'],
                {k:raw[k] for k in ('day','standing_payment_id','amount')},amount=raw['amount'])
    status=('NO_AUDITED_EVENT_BASIS' if not contract else
            'NO_DECLARED_EVENTS' if not req else
            'UNSCOPED_EVENT_REQUIREMENTS_ONLY' if scope.get('status')!='ASSERTED_SCOPE_MATCH_NOT_VERIFIED' else
            'DECLARED_EVENT_REQUIREMENTS_ONLY')
    # Known public source context is not an original local receipt even when
    # it is presented under a different address. No arbitrary IO.
    retained_digests=sorted({v.get('admission_manifest',{}).get('sha256') for v in retained_context.values()
        if isinstance(v,dict) and isinstance(v.get('admission_manifest'),dict)
        and isinstance(v['admission_manifest'].get('sha256'),str)
        and re.fullmatch(r'[0-9a-f]{64}',v['admission_manifest']['sha256'])})
    result={**anchor,'protocol':'gb1_held_work_event_receipt_contract_v1','status':status,
        'scope_status':scope.get('status'),'dated_status':dated.get('status'),
        'unmodeled_proposal_terms':audited.get('unmodeled_proposal_terms',{}),'requirements':req,'retained_context_not_receipt_digests':retained_digests,
        'open_intakes_at_final':dated.get('final',{}).get('open_intakes'),
        'retained_expense_commitments_at_final':dated.get('final',{}).get('retained_expense_commitments'),
        'retained_refund_cash_reserve_at_final':dated.get('final',{}).get('retained_refund_cash_reserve'),
        'receipt_line_locator_contract':RECEIPT_LINE_LOCATOR_CONTRACT,
        'submission_fields':['contract_fingerprint','origin_date','rows'],
        'row_fields':['requirement_id','event_scope','event_date','closure_not_before_date','occurrence_id','receipt','line_locator','amount','owner_minutes'],
        'rules':['Claim the actual calendar origin separately; event date must equal that origin plus declared day. No inferred date from objective as_of.',
                 'Closure not-before date derives only from exact declared intake bound and claimed origin; other actual contractual due dates and clock precision require original terms.',
                 'Unpaid/rejected attempts and workload must not disappear. Split money across disjoint occurrence and physical receipt lines; asserted zero requires one exact row. Nonmonetary/owner time requires one exact row.',
                 'Never reuse a physical line or claimed occurrence ID across roles, including address aliases. Separate capture, fee, bank settlement, refund, bank debit and liability closure; these are not additive revenue.',
                 'Exact row reconciliation cannot establish the real cohort denominator, actual observations, semantic scope, original receipts, source translation, omitted liabilities, or independent review. Revise and re-audit a divergent path; never edit actual receipts to fit.'],
        'actual_observations':False,'receipt_lines_verified':False,'evidence_verified':False,
        'independent_lineage_verified':False,'execution_authorized':False}
    result['fingerprint']=fingerprint(result)
    return result


def reconcile(manifest, submitted, *, provided=False):
    """Check exact declared claims only; return unresolved address set, never proof."""
    from plan_integration import fingerprint, receipt_line_span, normalized
    def output(status,**extra):
        return {'status':status,'authority':'CLAIM ADDRESSES/ARITHMETIC ONLY; NO RECEIPT RETRIEVAL, ACTUAL COHORT OR SEMANTIC VERIFICATION',
                'actual_observations':False,'receipt_lines_verified':False,'evidence_verified':False,
                'independent_lineage_verified':False,'execution_authorized':False,**extra}
    req={r['id']:r for r in manifest['requirements']}
    if len(req)!=len(manifest['requirements']):return output('INVALID_EVENT_RECEIPT_CONTRACT')
    if not provided:return output('NO_EVENT_RECEIPT_CLAIMS_SUBMITTED',unresolved_requirements=list(req))
    if manifest['fingerprint']!=fingerprint({k:v for k,v in manifest.items() if k!='fingerprint'}):
        return output('INVALID_EVENT_RECEIPT_CONTRACT')
    def exact_id(v):return isinstance(v,str) and bool(v.strip()) and v==v.strip() and len(v)<=256
    def exact_date(raw):
        if not isinstance(raw,str) or date.fromisoformat(raw).isoformat()!=raw:raise ValueError('canonical calendar date required')
        return date.fromisoformat(raw)
    def amount(raw):
        if not isinstance(raw,str) or len(raw)>80 or not re.fullmatch(r'\d+(?:\.\d+)?',raw):raise ValueError('exact nonnegative decimal receipt amount required')
        n=Decimal(raw)
        if not n.is_finite() or n>Decimal('1000000000000'):raise ValueError('receipt amount outside numeric bound')
        return Fraction(n)
    try:submitted_digest=fingerprint(submitted)
    except (ValueError,TypeError,OverflowError):submitted_digest=None
    try:
        if (not isinstance(submitted,dict) or set(submitted)!=set(manifest['submission_fields'])
                or submitted['contract_fingerprint']!=manifest['fingerprint']):raise ValueError('stale or malformed exact work event receipt binding')
        start=exact_date(submitted['origin_date']);rows=submitted['rows']
        if not isinstance(rows,list) or len(rows)>16384:raise ValueError('bounded event receipt rows required')
        if manifest['status'] in ('NO_AUDITED_EVENT_BASIS','NO_DECLARED_EVENTS'):
            if rows:raise ValueError('cannot allocate receipts to absent audited events')
            return output('EVENT_BASIS_UNRESOLVED',unresolved_requirements=list(req))
        amounts={k:Fraction(0) for k in req};counts={k:0 for k in req};occurrences=set();refs={};ranges={}
        for row in rows:
            if not isinstance(row,dict) or set(row)!=set(manifest['row_fields']):raise ValueError('malformed event receipt row')
            ident=row['requirement_id']
            if not isinstance(ident,str) or ident not in req:raise ValueError('unknown work receipt requirement')
            r=req[ident];scope=r['event_scope']
            # Fingerprint equality prevents 0/False and other Python-equal
            # nonidentical JSON from silently changing asserted scope.
            if fingerprint(row['event_scope'])!=fingerprint(scope):raise ValueError('work event/order/payer/scope mismatch')
            day=scope['day'];due=scope['closure_not_before_day']
            if exact_date(row['event_date'])!=start+timedelta(days=day):raise ValueError('work receipt day mismatches claimed calendar origin')
            if due is None:
                if row['closure_not_before_date'] is not None:raise ValueError('unmodeled closure date')
            elif exact_date(row['closure_not_before_date'])!=start+timedelta(days=due):
                raise ValueError('closure date mismatches declared earliest boundary')
            posting=row['occurrence_id']
            if not exact_id(posting) or normalized(posting) in occurrences:raise ValueError('duplicate or invalid receipt occurrence ID')
            occurrences.add(normalized(posting))
            ref=row['receipt']
            if (not isinstance(ref,dict) or set(ref)!={'kind','id','sha256'} or ref['kind']!='external_receipt'
                    or not exact_id(ref['id']) or not isinstance(ref['sha256'],str) or not re.fullmatch(r'[0-9a-f]{64}',ref['sha256'])):
                raise ValueError('exact external receipt address required')
            h=ref['sha256']
            if h in manifest['retained_context_not_receipt_digests']:raise ValueError('retained public excerpt is not an original local event receipt')
            if ref['id'] in refs and refs[ref['id']]!=h:raise ValueError('conflicting receipt digests')
            refs[ref['id']]=h
            first,last=receipt_line_span(row['line_locator']);ranges.setdefault(h,[]).append((first,last))
            counts[ident]+=1
            if r['amount'] is not None:
                if row['owner_minutes'] is not None:raise ValueError('money line cannot also claim owner time')
                v=amount(row['amount']);expected=amount(r['amount'])
                if not v and expected:raise ValueError('zero padding of positive obligation')
                amounts[ident]+=v
                if amounts[ident]>expected or not expected and counts[ident]>1:raise ValueError('work receipt allocation exceeds declared amount or repeats zero')
            else:
                if row['amount'] is not None or counts[ident]!=1 or fingerprint(row['owner_minutes'])!=fingerprint(r['owner_minutes']):
                    raise ValueError('nonmonetary/time receipt must match one exact declared row')
        for spans in ranges.values():
            spans.sort()
            if any(b[0]<=a[1] for a,b in zip(spans,spans[1:])):raise ValueError('overlapping receipt content lines across work events or roles')
        missing=[k for k,r in req.items() if not counts[k] or r['amount'] is not None and amounts[k]!=amount(r['amount'])]
        status=('EVENT_SCOPE_UNRESOLVED' if manifest['status']=='UNSCOPED_EVENT_REQUIREMENTS_ONLY' else
                'INCOMPLETE_CLAIM_SET' if missing else 'CLAIM_RECONCILIATION_ONLY')
        return output(status,unresolved_requirements=missing,reconciled_requirement_count=len(req)-len(missing),
            submitted_claims_sha256=submitted_digest,claimed_origin_date=submitted['origin_date'],
            external_receipt_addresses=[{'id':k,'sha256':v} for k,v in sorted(refs.items())],
            claimed_rows=rows)
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError) as exc:
        # Keep a bounded specific reason and exact raw claims address (if
        # serializable), but never emit partial authority on a conflict.
        reason=str(exc)[:300] if isinstance(exc,ValueError) else 'Malformed work event receipt claims'
        return output('INVALID_EVENT_RECEIPT_CLAIMS',unresolved_requirements=list(req),
                      submitted_claims_sha256=submitted_digest,reason=reason)


RECOVERY_PROTOCOL='gb1_held_work_receipt_recovery_v1'
RECOVERABLE_CLAIM_STATUSES={'CLAIM_RECONCILIATION_ONLY','INCOMPLETE_CLAIM_SET','EVENT_SCOPE_UNRESOLVED'}


def bind_claim_bytes(manifest,submitted,audit,recovered):
    """Bind exact already-supplied bytes to regenerated held event claims.

    This is byte integrity only, not authentication of the supplier, semantic
    verification, actual observation, or a protected independent task.
    """
    import hashlib
    from plan_integration import fingerprint,receipt_span_bytes,RECOVERY_TOTAL_BYTES
    flags={'authority':'EXACT BYTE/SPAN INTEGRITY ONLY; ACTUAL OCCURRENCE, SCOPE, SETTLEMENT AND LINEAGE UNVERIFIED',
        'evidence_verified':False,'receipt_authenticated':False,'semantic_scope_verified':False,
        'independent_lineage_verified':False,'actual_observations':False,'execution_authorized':False}
    def hold(status,reason):return dict(flags,status=status,reason=reason)
    try:
        if (manifest['protocol']!='gb1_held_work_event_receipt_contract_v1'
                or manifest['fingerprint']!=fingerprint({k:v for k,v in manifest.items() if k!='fingerprint'})
                or audit!=reconcile(manifest,submitted,provided=True)
                or audit['status'] not in RECOVERABLE_CLAIM_STATUSES):
            return hold('HOLD_INVALID_CURRENT_WORK_EVENT_BINDING','Current event declaration or claim reconciliation changed or is unresolved.')
        required={(r['id'],r['sha256']):[] for r in audit['external_receipt_addresses']}
        if not required:return hold('HOLD_NO_EVENT_RECEIPT_ADDRESSES','No valid claimed original event receipt addresses.')
        for row in audit['claimed_rows']:
            ref=row['receipt'];required[(ref['id'],ref['sha256'])].append(row)
        if not isinstance(recovered,list) or len(recovered)>len(required):
            return hold('HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET','Unexpected recovered document set.')
        supplied={};size=0
        for row in recovered:
            if (not isinstance(row,dict) or set(row)!={'id','sha256','data'}
                    or not isinstance(row['id'],str) or not isinstance(row['sha256'],str)):
                return hold('HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET','Malformed receipt address.')
            addr=(row['id'],row['sha256']);raw=row['data']
            if addr not in required or addr in supplied or not isinstance(raw,bytes) or not raw or len(raw)>32*1024*1024:
                return hold('HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET','Unrequested, duplicate or invalid original bytes.')
            size+=len(raw)
            if size>RECOVERY_TOTAL_BYTES:return hold('HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET','Aggregate receipt byte ceiling exceeded.')
            supplied[addr]=raw
        rows=[];matched=missing=invalid=0
        for addr,claims in sorted(required.items()):
            result={'id':addr[0],'sha256':addr[1],'exact_bytes_match':False,'claim_spans':[],
                'receipt_authenticated':False,'semantic_scope_verified':False}
            raw=supplied.get(addr)
            if raw is None:
                missing+=1;result['status']='MISSING_ORIGINAL_BYTES'
            elif hashlib.sha256(raw).hexdigest()!=addr[1]:
                invalid+=1;result['status']='RECEIPT_DIGEST_MISMATCH'
            else:
                result.update(exact_bytes_match=True,byte_count=len(raw));bad=False
                for claim in claims:
                    item={'requirement_id':claim['requirement_id'],'occurrence_id':claim['occurrence_id'],
                          'claim_fingerprint':fingerprint(claim),'line_locator':claim['line_locator']}
                    try:item.update(status='SPAN_MATCH_ONLY',span=receipt_span_bytes(raw,addr[1],claim['line_locator']))
                    except ValueError:item.update(status='SPAN_UNRESOLVED');bad=True
                    result['claim_spans'].append(item)
                if bad:
                    result['status']='CLAIM_SPAN_UNRESOLVED';invalid+=1
                else:
                    result['status']='EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY';matched+=1
            rows.append(result)
        status=('HOLD_MISSING_OR_INVALID_EVENT_RECEIPT_BYTES' if missing or invalid else
                'HOLD_UNSCOPED_EVENT_CLAIMS_BYTES_MATCH_ONLY' if audit['status']=='EVENT_SCOPE_UNRESOLVED' else
                'HOLD_INCOMPLETE_EVENT_CLAIMS_BYTES_MATCH_ONLY' if audit['unresolved_requirements'] else
                'ALL_CLAIMED_EVENT_BYTES_AND_SPANS_MATCH_ONLY')
        return dict(flags,status=status,work_event_contract_fingerprint=manifest['fingerprint'],
            submitted_claims_sha256=audit['submitted_claims_sha256'],unresolved_requirements=audit['unresolved_requirements'],
            matched_count=matched,missing_count=missing,invalid_count=invalid,receipts=rows)
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError):
        return hold('HOLD_INVALID_CURRENT_WORK_EVENT_BINDING','Malformed current event contract or claim binding.')


def apply_current_work_recovery(result,proposals,supplied_manifest):
    """Regenerate route addresses from this invocation only; no fetched IO.

    A malformed, duplicate or stale route invalidates the entire supplied set.
    Partial valid documents remain explicit holds; never expose original data.
    """
    from plan_integration import decode_receipt_recovery_rows,RECOVERY_TOTAL_BYTES
    routes={};duplicates=False;targets=[]
    # Contract and claim audit come from the canonical current GB1 result.
    for item in result.get('proposals',[]):
        hold=item.get('gb2_binding',{}).get('work_at_risk_hold')
        if not hold:continue
        c=hold.get('work_evidence_contract',{})
        manifest=c.get('work_event_receipt_contract');audit=c.get('work_event_receipt_claim_audit',{})
        if not manifest or audit.get('status') not in RECOVERABLE_CLAIM_STATUSES or not audit.get('external_receipt_addresses'):continue
        submitted=proposals[item['index']]['gb2_binding']['work_event_receipt_claims']
        key=(manifest['fingerprint'],audit['submitted_claims_sha256'])
        triple=(manifest,submitted,audit);targets.append((hold,key,triple))
        if key in routes:duplicates=True
        routes[key]=triple
    bindings={};invalid=False
    if supplied_manifest is not None:
        try:
            doc=supplied_manifest
            if (duplicates or not isinstance(doc,dict) or set(doc)!={'protocol','routes'}
                    or doc['protocol']!=RECOVERY_PROTOCOL or not isinstance(doc['routes'],list)
                    or not doc['routes'] or len(doc['routes'])>len(routes)):
                raise ValueError('invalid work recovery route set')
            total=0;supplied={}
            for entry in doc['routes']:
                if (not isinstance(entry,dict) or set(entry)!={'work_event_contract_fingerprint','submitted_claims_sha256','receipts'}
                        or not all(isinstance(entry[k],str) for k in ('work_event_contract_fingerprint','submitted_claims_sha256'))):
                    raise ValueError('malformed route')
                key=(entry['work_event_contract_fingerprint'],entry['submitted_claims_sha256'])
                if key in supplied or key not in routes:raise ValueError('stale or duplicate current route')
                required={(r['id'],r['sha256']) for r in routes[key][2]['external_receipt_addresses']}
                docs,size=decode_receipt_recovery_rows(entry['receipts'],required,RECOVERY_TOTAL_BYTES-total)
                total+=size;supplied[key]=docs
            bindings={k:bind_claim_bytes(*routes[k],docs) for k,docs in supplied.items()}
            if any(v['status'] in ('HOLD_INVALID_CURRENT_WORK_EVENT_BINDING','HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET') for v in bindings.values()):
                raise ValueError('invalid current byte binding')
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError):
            invalid=True;bindings={}
        result['gb2_integration']['work_event_receipt_recovery_set']={
            'status':'HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET' if invalid else 'CURRENT_WORK_EVENT_RECOVERY_ADDRESSES_BOUND_ONLY',
            'current_route_count':len(routes),'supplied_route_count':len(bindings),'execution_authorized':False}
    for hold,key,triple in targets:
        hold['work_event_receipt_byte_binding']=bindings.get(key) or bind_claim_bytes(*triple,[])

def whole_comparison_requirements(link):
    """Project held-only receipt roles into the existing whole-objective review.

    Exact addresses are not facts. Missing claims and unmatched spans stay
    explicit; even fully matched bytes require independent scope/occurrence
    and completeness challenge. The alternative remains held, never ready.
    """
    hold=link.get('work_at_risk_hold')
    if not hold:return None
    evidence=hold.get('work_evidence_contract',{})
    contract=evidence.get('work_event_receipt_contract',{})
    audit=evidence.get('work_event_receipt_claim_audit',{})
    binding=hold.get('work_event_receipt_byte_binding',{})
    rows=audit.get('claimed_rows',[])
    from plan_integration import fingerprint
    matched={s['claim_fingerprint'] for d in binding.get('receipts',[])
             for s in d.get('claim_spans',[]) if d.get('exact_bytes_match') is True and s['status']=='SPAN_MATCH_ONLY'}
    required=contract.get('requirements',[])
    by_requirement={r['id']:[] for r in required}
    external={}
    for r in rows:
        ident=r['requirement_id'];addr=(r['receipt']['id'],r['receipt']['sha256'])
        by_requirement[ident].append(r)
        role={'check_id':'held_work.'+ident,'role':'claimed_event_receipt'}
        check=external.setdefault(addr,{'id':addr[0],'sha256':addr[1],'check_roles':[]})
        if role not in check['check_roles']:check['check_roles'].append(role)
    if set(external)!={(r['id'],r['sha256']) for r in audit.get('external_receipt_addresses',[])}:
        raise ValueError('held work claim addresses do not match current audit')
    challenges=[]
    for r in required:
        ident=r['id'];claims=by_requirement[ident]
        if not claims or ident in audit.get('unresolved_requirements',[]):
            status='HOLD_EVENT_CLAIM_UNRESOLVED'
        elif any(fingerprint(c) not in matched for c in claims):
            status='HOLD_EVENT_ORIGINAL_SPAN_UNRESOLVED'
        else:status='HOLD_EVENT_SEMANTICS_AND_ORIGIN_UNVERIFIED'
        challenges.append({'path':'held_work.'+ident,'status':status,
            'required':r['receipt_requirement']+' Independently authenticate actual issuer, occurrence/record/settlement clocks, exact order/payer, scope and claimed amount or time; identify contrary evidence. Missing or byte-matched claims never establish actual occurrence.'})
    challenges.append({'path':'held_work.completeness','status':'HOLD_WORK_MODEL_AND_OBSERVED_COMPLETENESS_UNVERIFIED',
        'required':'Independently challenge the complete attempted intake cohort, missing/contrary events, actual workload, fulfillment, costs, unclosed refund and revision obligations, current objective economics and alternatives. Do not accept an illustrative ledger or treat undeclared events as absent. This held path cannot be recommended.'})
    return {'external_receipt_addresses':[external[k] for k in sorted(external)],'semantic_challenges':challenges}
