"""Immutable authenticated transport pending-review metadata; not evidence.

Never manufacture a source review, rejection or qualifying outcome. External
V5 trusted original authentication proves job status and receipt origin;
this structural worker binds that hold to the actual exact retained scope.
"""
import copy
import re
from reviewed_source_priority import fingerprint,is_hash
from native_selection_clock import parse

PROTOCOL='gb2_native_pending_review_hold_v1'
AUTHORITY='PROTECTED_REVIEW_UNAVAILABLE_SCHEDULING_ONLY_NOT_A_VERDICT'
HISTORY='native_source_receipt_history'
FIELDS={'protocol','authority','lane','reason','expected_count','step_statuses','scope_sha256s','discovery_task_ids',
        'bundle_fingerprint','origin','request_fingerprint','request_issued_at','request_artifact_id','request_artifact_sha256',
        'commercial_qualification','rental_authorized','paid_ready'}
OUTCOMES={'success','failure','cancelled','timed_out','action_required','skipped','stale','neutral','startup_failure'}
REASONS={'source':{'ORIGINAL_SOURCE_REVIEW_INCOMPLETE'},
         'frame':{'ORIGINAL_FRAME_EXPORT_INCOMPLETE','INDEPENDENT_FRAME_RESPONSE_PENDING'}}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def validate_shape(record):
    from native_transport_replay import _origin
    require(isinstance(record,dict) and set(record)==FIELDS and record['protocol']==PROTOCOL
            and record['authority']==AUTHORITY and _origin(record['origin'])
            and record['commercial_qualification'] is False and record['rental_authorized'] is False
            and type(record['paid_ready']) is int and record['paid_ready']==0
            and record['lane'] in REASONS and record['reason'] in REASONS[record['lane']]
            and type(record['expected_count']) is int and 0<record['expected_count']<=100000
            and is_hash(record['bundle_fingerprint']),'invalid protected pending review hold')
    parse(record['origin']['completed_at'])
    scopes=record['scope_sha256s'];disc=record['discovery_task_ids']
    require(isinstance(scopes,list) and isinstance(disc,list) and bool(scopes or disc)
            and all(is_hash(x) for x in scopes) and all(isinstance(x,str) and re.fullmatch('[A-Za-z0-9_-]{1,96}',x) for x in disc)
            and scopes==sorted(set(scopes)) and disc==sorted(set(disc)),'invalid exact pending work scope denominator')
    statuses=record['step_statuses']
    require(isinstance(statuses,list) and all(x in OUTCOMES for x in statuses),'invalid original terminal review steps')
    if record['lane']=='source':
        require(len(statuses)==3 and statuses!=['success']*3,'source hold would replace completed source review')
        i=next(i for i,x in enumerate(statuses) if x!='success')
        require(all(x!='success' for x in statuses[i:]),'inconsistent source dependency step order')
    else:
        require(len(statuses)==1 and (statuses==['success'])==(record['reason']=='INDEPENDENT_FRAME_RESPONSE_PENDING'),
                'invalid frame hold reason')
    request=['request_fingerprint','request_issued_at','request_artifact_id','request_artifact_sha256']
    present=all(record[k] is not None for k in request)
    require(present or all(record[k] is None for k in request),'partial pending original request provenance')
    if present:
        require(is_hash(record['request_fingerprint']) and is_hash(record['request_artifact_sha256'])
                and type(record['request_artifact_id']) is int and record['request_artifact_id']>0
                and parse(record['request_issued_at'])<=parse(record['origin']['completed_at']),'invalid original public request provenance')
    if record['lane']=='source' and 'success' in statuses:require(present,'successful source stage missing request')
    if record['reason']=='INDEPENDENT_FRAME_RESPONSE_PENDING':require(present,'missing original successful framing export')
    return True

def bind(record,receipt,origin):
    validate_shape(record)
    require(record['origin']==origin and record['bundle_fingerprint']==receipt['bundle_fingerprint'],
            'pending review hold not bound to original protected transport')
    wanted=({'READABLE_SCOPED_PENDING_REVIEW','READABLE_CONSTRAINT_CONTEXT_PENDING_REVIEW'}
            if record['lane']=='source' else {'READABLE_UNSCOPED_CONTEXT_ONLY'})
    scopes=sorted({r['scope_sha256'] for r in receipt['records'] if r['status'] in wanted})
    discoveries=sorted({r['task_id'] for r in receipt.get('discovery_receipts',[]) if r['lead_count']>0})
    require(record['scope_sha256s']==scopes and record['discovery_task_ids']==discoveries,
            'pending review support/scope denominator changed')
    return True

def retain(state,receipt,origin,holds,*,source,frame):
    require(isinstance(holds,list) and 1<=len(holds)<=2,'invalid pending review lanes')
    out=copy.deepcopy(state);seen=set()
    for hold in holds:
        bind(hold,receipt,origin)
        lane=hold['lane']
        require(lane not in seen and (source if lane=='source' else frame) is None,
                'pending review conflicts with completed lane')
        seen.add(lane);ident=fingerprint(hold)
        require(out.setdefault(HISTORY,{}).setdefault(ident,copy.deepcopy(hold))==hold,'conflicting pending review history')
    return out

def scopes_for_latest(state,receipt,origin):
    """One-round deferral for exact known pending scopes; discovery leads
    remain eligible; unknown review is never a permanent rejection."""
    scopes=set()
    for k,record in state.get(HISTORY,{}).items():
        if not isinstance(record,dict) or record.get('protocol')!=PROTOCOL or record.get('origin')!=origin:continue
        try:
            require(k==fingerprint(record),'changed hold identity');bind(record,receipt,origin)
        except (TypeError,ValueError,KeyError):continue
        scopes.update(record['scope_sha256s'])
    return scopes
