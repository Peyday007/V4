"""Use authenticated, rederived accepted source context for free work only.

No source fetch, quote storage in public ledger, source admission,
commercial calculation, qualification, execution or spending authority.
The protected caller must authenticate the original source review and supply
the exact private positive-work packet (not a user-created approximation).
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re

from reviewed_source_priority import fingerprint,is_hash
from native_review_outcomes import origin_valid, FIELDS, HASH_FIELDS, PROTOCOL as REVIEW_PROTOCOL, AUTHORITY as REVIEW_AUTHORITY

HISTORY='native_positive_extraction_history'
PROTOCOL='gb2_native_positive_extraction_v1'
AUTHORITY='DETERMINISTIC_LITERAL_SOURCE_CONTEXT_ONLY_NOT_ADMISSION'
# Whole span and modal preserved; no legal operator applicability, logical
# combination of listed conditions, cost allocation, or causality inferred.
_PERMIT=re.compile(r'(?P<permit>A (?:[A-Za-z][A-Za-z -]{0,60} )?permit) (?P<modal>may be required) if (?P<subject>[A-Za-z][A-Za-z -]{1,70}): (?P<conditions>[A-Za-z0-9][A-Za-z0-9 ,;:.()/-]{0,500})',re.I)
_COUNT=re.compile(r'\b(?P<comparison>more than|at least|fewer than|less than|up to) (?P<count>[0-9]{1,8}) (?P<unit>attendees|participants|people|guests)\b',re.I)
UNKNOWN=['operator_role_and_applicability','actual_authorization_and_approval_timing',
         'applicable_fee_and_other_obligations','matched_buyer_paid_demand',
         'matched_transaction_unit_and_volume','all_incurred_costs_and_allocation',
         'payment_terms_and_cleared_cash']


def require(ok,msg):
    if not ok:raise ValueError(msg)


def literal(source):
    if source['source_review_decision']!='ANSWERS_QUESTION':return None
    q=source['quote']
    if m:=_PERMIT.fullmatch(q):
        thresholds=[{'comparison':x['comparison'].lower(),'count':int(x['count']),'unit':x['unit'].lower()}
                    for x in _COUNT.finditer(m['conditions'])]
        return {'type':'conditional_permit_requirement','modal':m['modal'].lower(),
                'permit_label':m['permit'],'condition_subject':m['subject'],
                'conditions_literal':m['conditions'],'condition_logic':'UNSPECIFIED',
                'literal_thresholds':thresholds,
                'authority':'LITERAL_SOURCE_POLICY_ONLY_OPERATOR_APPLICABILITY_UNPROVEN'}
    from exclusive_task_prepare import _literal_policy
    return _literal_policy(source)


def _bind(state,work,item,source_origin):
    source=item['source'];qid=source['question_id'];origin=item.get('origin',source_origin)
    require(origin==source_origin and origin_valid(origin),'wrong original source-review authority')
    require(all(is_hash(source.get(k)) for k in ('question_id','source_sha256','quote_sha256'))
            and isinstance(source.get('quote'),str) and hashlib.sha256(source['quote'].encode()).hexdigest()==source['quote_sha256'],
            'source quote commitment mismatch')
    # This narrow legacy bootstrap accepts only the exact authenticated,
    # hash-bound scheduling row. Generic pending-work transport is not enabled.
    legacy=[r for key,r in state.get('native_source_receipt_history',{}).items()
        if key==fingerprint(r) and set(r)==FIELDS
        and r['protocol']==REVIEW_PROTOCOL and r['authority']==REVIEW_AUTHORITY
        and r['disposition']=='REVIEWED_CONSTRAINT_CONTEXT'
        and all(is_hash(r[k]) for k in HASH_FIELDS)
        and r.get('question_id')==qid and r.get('origin')==origin
        and r.get('scope_sha256')==item.get('scope_sha256') and r.get('source_sha256')==source['source_sha256']
        and r.get('request_sha256')==work['source_request_fingerprint']
        and r.get('response_sha256')==work['source_response_fingerprint']
        and r.get('summary_sha256')==work['source_summary_fingerprint']]
    require(len(legacy)==1,'no exact reviewed source context for accepted work')
    return source


def consume(state,catalog,work,source_origin):
    require(isinstance(work,dict) and work.get('protocol')=='gb2_native_original_positive_free_work_v1'
            and work.get('authority')=='PRIVATE_EXACT_REVIEWED_SOURCE_CONTEXT_ONLY_NOT_ADMISSION_OR_QUALIFICATION'
            and work.get('catalog_fingerprint')==fingerprint(catalog)
            and work.get('work_fingerprint')==fingerprint({k:v for k,v in work.items() if k!='work_fingerprint'})
            and work.get('commercial_qualification') is False and work.get('rental_authorized') is False
            and type(work.get('paid_ready')) is int and work['paid_ready']==0
            and origin_valid(source_origin),'not exact protected positive work')
    import runtime
    from native_direct_preflight import retained_direct_task
    _,frontier=runtime.mechanism_frontier(state,catalog,autonomous=True)
    next_direct=[]
    for task in frontier['selected']:
        d=retained_direct_task(state,task,catalog,constraint_context=True)
        if d:next_direct.append(d)
    out=copy.deepcopy(state);private=[];seen=set()
    for kind in ('tasks','unrouted'):
        require(isinstance(work.get(kind),list),'invalid work denominator')
        for item in work[kind]:
            source=_bind(state,work,item,source_origin)
            qid=source['question_id'];require(qid not in seen,'duplicate positive work');seen.add(qid)
            extracted=literal(source) if kind=='tasks' else None
            # Do not interpret unsupported clauses. Connect only an existing
            # exact next task, not a new candidate selected by this consumer.
            linked=[{'task_id':d['task_id'],'request_fingerprint':fingerprint(d['request'])}
                    for d in next_direct if kind=='tasks'
                    and d['candidate']==item['candidate'] and d['frame'] is not None
                    and fingerprint(d['frame'])==item.get('frame_fingerprint')
                    and d['query']['decision_target']==item.get('decision_target')
                    and d['direct_source']['url']!=source['source_url']]
            record={'protocol':PROTOCOL,'authority':AUTHORITY,'question_id':qid,
                    'source_sha256':source['source_sha256'],'quote_sha256':source['quote_sha256'],
                    'scope_sha256':item.get('scope_sha256'),'frame_fingerprint':item.get('frame_fingerprint'),
                    'original_work_fingerprint':work['work_fingerprint'],'item_fingerprint':fingerprint(item),
                    'literal_reference_sha256':fingerprint(extracted) if extracted else None,
                    'literal_type':extracted['type'] if extracted else None,
                    'disposition':'SOURCE_PROPOSITION_EXTRACTED_APPLICABILITY_OPEN' if extracted else 'HOLD_EXACT_SCOPE_OR_EXTRACTION',
                    'unresolved':list(UNKNOWN),'linked_existing_native_tasks':linked,'original_source_origin':copy.deepcopy(source_origin),
                    'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
            rid=fingerprint(record)
            history=out.setdefault(HISTORY,{})
            existing=[key for key,r in history.items() if
                      (r.get('original_work_fingerprint'),r.get('item_fingerprint'),r.get('question_id'))==
                      (work['work_fingerprint'],fingerprint(item),qid)]
            require(not existing or existing==[rid],
                    'accepted work already bound to a different immutable disposition')
            require(history.setdefault(rid,record)==record,'immutable positive extraction collision')
            private.append({'record_id':rid,'literal_reference':extracted,'linked_existing_native_tasks':linked,
                            'unknowns':list(UNKNOWN)})
    return out,{'protocol':'gb2_native_positive_consumption_private_v1','authority':AUTHORITY,
                'work_fingerprint':work['work_fingerprint'],'results':private,
                'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}


def public_receipt(state,updated,work,result,*,ledger_sha256,work_sha256,origin_sha256,
                   updated_sha256,private_result_sha256):
    """Only typed hashes, exact review IDs, fixed dispositions and counters.
    No quote/body, private literal reference, free text or commercial claims."""
    require(all(is_hash(x) for x in (ledger_sha256,work_sha256,origin_sha256,
                updated_sha256,private_result_sha256)), 'invalid receipt byte pins')
    require({k:v for k,v in state.items() if k!=HISTORY}==
            {k:v for k,v in updated.items() if k!=HISTORY}, 'changed non-history state')
    before=state.get(HISTORY,{})
    history=updated[HISTORY]
    require(all(history.get(k)==v for k,v in before.items()), 'changed earlier history')
    rows=[]
    expected={i['source']['question_id']:i for k in ('tasks','unrouted') for i in work[k]}
    require(len(expected)==sum(len(work[k]) for k in ('tasks','unrouted'))==len(result['results']),
            'positive work denominator mismatch')
    allowed=('SOURCE_PROPOSITION_EXTRACTED_APPLICABILITY_OPEN','HOLD_EXACT_SCOPE_OR_EXTRACTION')
    for r in result['results']:
        key=r['record_id'];rec=history[key]
        item=expected.pop(rec['question_id']);source=item['source']
        require(key==fingerprint(rec) and is_hash(key)
                and rec['original_work_fingerprint']==work['work_fingerprint']
                and rec['item_fingerprint']==fingerprint(item)
                and rec['source_sha256']==source['source_sha256']
                and rec['quote_sha256']==source['quote_sha256']
                and origin_valid(rec['original_source_origin'])
                and rec['disposition'] in allowed
                and all(is_hash(rec[k]) for k in ('question_id','source_sha256','quote_sha256',
                    'original_work_fingerprint','item_fingerprint'))
                and all(rec[k] is None or is_hash(rec[k]) for k in
                        ('scope_sha256','frame_fingerprint','literal_reference_sha256'))
                and rec['unresolved']==UNKNOWN
                and rec['commercial_qualification'] is False and rec['rental_authorized'] is False
                and type(rec['paid_ready']) is int and rec['paid_ready']==0,
                'invalid positive record binding')
        links=rec['linked_existing_native_tasks']
        require(isinstance(links,list) and all(set(x)=={'task_id','request_fingerprint'}
                 and re.fullmatch(r'[a-f0-9]{24}',x['task_id']) and is_hash(x['request_fingerprint'])
                 for x in links),'invalid linked task identity')
        rows.append({'record_id':key,**{k:rec[k] for k in (
            'question_id','source_sha256','quote_sha256','scope_sha256','frame_fingerprint',
            'original_work_fingerprint','item_fingerprint','literal_reference_sha256',
            'disposition','unresolved','linked_existing_native_tasks','original_source_origin')}})
    require(not expected and set(history)==set(before)|{r['record_id'] for r in rows},
            'missing or extra positive history')
    binding={k:work[k] for k in ('source_request_fingerprint','source_response_fingerprint','source_summary_fingerprint')}
    require(all(is_hash(x) for x in binding.values()), 'invalid original review packet fingerprints')
    return {'protocol':'gb2_native_positive_consumption_receipt_v1',
            **binding,
            'authority':'HASH_ONLY_POSITIVE_WORK_DISPOSITION_NOT_QUALIFICATION',
            'input_ledger_sha256':ledger_sha256,'work_sha256':work_sha256,
            'origin_sha256':origin_sha256,'updated_ledger_sha256':updated_sha256,
            'private_result_sha256':private_result_sha256,
            'work_fingerprint':work['work_fingerprint'],'accepted_count':len(rows),
            'records':rows,'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}


def main():
    from native_public_replay_runner import read_pinned, _private_dir, _write_new, MAX_LEDGER, MAX_CATALOG, MAX_PACKET
    p=argparse.ArgumentParser()
    for role in ('ledger','catalog','work','origin'):
        p.add_argument('--'+role,required=True,type=Path)
        p.add_argument('--expect-'+role+'-sha256',required=True)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--private-result',required=True,type=Path)
    p.add_argument('--receipt',required=True,type=Path)
    a=p.parse_args()
    require(a.out.parent.resolve()==a.private_result.parent.resolve()==a.receipt.parent.resolve()
            and len({a.out.resolve(),a.private_result.resolve(),a.receipt.resolve()})==3,
            'distinct private outputs in one owner-only directory required')
    _private_dir(a.out.parent)
    z=[read_pinned(getattr(a,k),getattr(a,'expect_'+k+'_sha256'),limit) for k,limit in
       zip(('ledger','catalog','work','origin'),(MAX_LEDGER,MAX_CATALOG,MAX_PACKET,1024*1024))]
    updated,result=consume(z[0],z[1]['sources'],z[2],z[3])
    raw=lambda v:json.dumps(v,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    result_raw,updated_raw=raw(result),raw(updated)
    receipt=public_receipt(z[0],updated,z[2],result,ledger_sha256=a.expect_ledger_sha256,
        work_sha256=a.expect_work_sha256,origin_sha256=a.expect_origin_sha256,
        updated_sha256=hashlib.sha256(updated_raw).hexdigest(),
        private_result_sha256=hashlib.sha256(result_raw).hexdigest())
    created=[]
    try:
        for path,data in ((a.private_result,result_raw),(a.out,updated_raw),(a.receipt,raw(receipt))):
            _write_new(path,data);created.append(path)
    except BaseException:
        for path in created:path.unlink()
        raise
    print(json.dumps({'consumed':len(result['results']),'literal_extracted':sum(r['literal_reference'] is not None for r in result['results']),
                      'linked_existing_tasks':sum(len(r['linked_existing_native_tasks']) for r in result['results']),
                      'commercial_qualification':False,'paid_ready':0}))

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        raise SystemExit('Native positive-work intake refused; no commercial qualification or rental.')
