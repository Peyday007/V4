"""Exact whole-objective task, detached response and original receipt byte join.

No network, identity creation, source authentication, economic or execution
approval. The protected coordinator must still establish each original's origin
and independent semantic lineage. This is a current-input byte/content gate.
"""
import base64
import binascii
import hashlib
from datetime import datetime
import re

from acquisition_cohort import canonical
from plan_integration import fingerprint, strict_plan_json, RECOVERY_TOTAL_BYTES, RECOVERY_PROTOCOL as RECOVERY_PROTOCOL_PRIOR
import whole_plan_review as review

TASK_PROTOCOL=review.TASK_PROTOCOL
DETACHED_RESPONSE_PROTOCOL=review.DETACHED_RESPONSE_PROTOCOL
RECOVERY_PROTOCOL='gb1_whole_review_original_recovery_v1'
MAX_ORIGINAL_BYTES=32*1024*1024
MAX_ORIGINAL_COUNT=2048


def task_document(goal,proposals,current):
    q=review.request(goal,proposals,current)
    if q is None:return None
    # Includes the original exact objective, ordered alternatives, complete
    # computed audit and manifest. This is for private protected dispatch,
    # not a public source or a request for actual commercial execution.
    return {'protocol':TASK_PROTOCOL,'request':q,'objective':goal,
            'proposals':proposals,'current_result':current}


def response_document(response):
    """The receipt address of these bytes cannot occur inside these bytes.

    The protected comment claims the hash/address of the *detached*
    response, including the already finalized task artifact address.
    """
    return {'protocol':DETACHED_RESPONSE_PROTOCOL,
            'review_response':{k:v for k,v in response.items() if k!='response_artifact'}}


def _strict_json(raw):
    return strict_plan_json(raw)


def _decode(row):
    if not isinstance(row,dict) or set(row)!={'id','sha256','data_base64'}:
        raise ValueError('invalid original receipt row')
    key=review.address({k:row[k] for k in ('id','sha256')})
    encoded=row['data_base64']
    if not isinstance(encoded,str) or len(encoded)>4*((MAX_ORIGINAL_BYTES+2)//3):
        raise ValueError('receipt exceeds encoded byte limit')
    raw=base64.b64decode(encoded,validate=True)
    if not raw or len(raw)>MAX_ORIGINAL_BYTES:raise ValueError('bounded nonempty receipt required')
    return key,raw


def _whole_comment_address(identity):
    """Address only the exact decoded current body returned by protected authority."""
    digest=identity.get('comment_body_sha256')
    if digest is None:return None
    if not isinstance(digest,str) or not review.HASH.fullmatch(digest):
        raise ValueError('malformed protected comment body digest')
    return review.address({'id':f"github:Peyday007/V4:issue:2:comment:{identity['comment_id']}",
                           'sha256':digest})


def _requirements(q,response,whole_comment=None):
    required={}
    def add(key,role):
        roles=required.setdefault(key,[])
        if role not in roles:roles.append(role)
        if len(required)>MAX_ORIGINAL_COUNT:raise ValueError('original count limit')
    for a,r in zip(q['alternatives'],response['alternatives']):
        for ref in a['original_receipt_addresses']:
            kind=('HELD_WORK_CLAIM_ORIGINAL' if any(x.get('role')=='claimed_event_receipt' for x in ref['check_roles'])
                  else 'PRIOR_PLAN_ORIGINAL')
            add(review.address({k:ref[k] for k in ('id','sha256')}),
                {'kind':kind,'alternative_index':a['index'],'check_roles':ref['check_roles']})
        for c in r['semantic_challenges']:
            for field,role in (('support','SEMANTIC_SUPPORT'),('counterevidence','SEMANTIC_COUNTEREVIDENCE')):
                for ref in c[field]:
                    add(review.address(ref),{'kind':role,'alternative_index':a['index'],'path':c['path']})
    evidence=set(required)
    task=review.address(response['task_artifact']);answer=review.address(response['response_artifact'])
    # Raw artifact addresses must not be re-labeled evidence or each other.
    if (task[0]==answer[0] or task[1]==answer[1]
        or any(k[0] in (task[0],answer[0]) or k[1] in (task[1],answer[1]) for k in evidence)):
        raise ValueError('original task/response aliases evidence')
    add(task,{'kind':'ORIGINAL_INDEPENDENT_TASK'})
    add(answer,{'kind':'ORIGINAL_INDEPENDENT_RESPONSE'})
    if whole_comment is not None:
        if any(k[0]==whole_comment[0] or k[1]==whole_comment[1] for k in required):
            raise ValueError('whole review comment aliases another original')
        add(whole_comment,{'kind':'ORIGINAL_PROTECTED_WHOLE_REVIEW_COMMENT'})
    return required,task,answer


def _reused_prior(current,manifest,required):
    """Reuse exact byte-matched current route originals, not a second store.

    The current result has already been computed with this recovery input by
    GB1. Re-check the route and per-address receipt/byte identity and digest.
    A held alternative may still lack originals: list them as missing.
    """
    if not isinstance(manifest,dict) or manifest.get('protocol')!=RECOVERY_PROTOCOL_PRIOR:
        return {}
    i=current['gb2_integration']
    if i['receipt_recovery_set']['status']!='CURRENT_RECOVERY_ADDRESSES_BOUND_ONLY':
        return {}
    routes={}
    for p in current['proposals']:
        link=p.get('gb2_binding',{});route=link.get('plan_review_resolution')
        if not route:continue
        # A local held diagnostic uses the resolution field for its hold,
        # not a protected fit receipt; never demand a nonexistent fit route.
        if not link.get('protected_plan_review_request'):continue
        binding=route['receipt_byte_binding']
        identity=(route['protected_request_fingerprint'],route['review_receipt_fingerprint'],route['response_fingerprint'])
        matches={(r['id'],r['sha256']) for r in binding['receipts']
                 if r['status']=='EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY' and r['exact_bytes_match'] is True}
        if identity in routes and routes[identity]!=matches:raise ValueError('ambiguous current original route')
        routes[identity]=matches
    reused={};size=0;seen=set()
    for r in manifest['routes']:
        identity=tuple(r[k] for k in ('protected_request_fingerprint','review_receipt_fingerprint','response_fingerprint'))
        if identity not in routes or identity in seen:raise ValueError('stale prior route')
        seen.add(identity)
        for raw_row in r['receipts']:
            key=review.address({k:raw_row[k] for k in ('id','sha256')})
            if key not in required or key not in routes[identity]:continue
            key,raw=_decode(raw_row)
            if hashlib.sha256(raw).hexdigest()!=key[1]:raise ValueError('prior original changed')
            if key in reused:
                if reused[key]!=raw:raise ValueError('prior original conflict')
            else:
                size+=len(raw)
                if size>RECOVERY_TOTAL_BYTES:raise ValueError('aggregate original byte bound')
                reused[key]=raw
    return reused



def _reused_held_work(current,manifest,required):
    """Reuse the current locally recovered held originals, never their truth."""
    from work_event_receipts import RECOVERY_PROTOCOL
    if manifest is None:return {}
    if (not isinstance(manifest,dict) or manifest.get('protocol')!=RECOVERY_PROTOCOL
            or current['gb2_integration'].get('work_event_receipt_recovery_set',{}).get('status')!='CURRENT_WORK_EVENT_RECOVERY_ADDRESSES_BOUND_ONLY'):
        raise ValueError('invalid current held-work recovery set')
    routes={}
    for p in current['proposals']:
        hold=p.get('gb2_binding',{}).get('work_at_risk_hold',{})
        binding=hold.get('work_event_receipt_byte_binding',{})
        if not binding:continue
        identity=(binding.get('work_event_contract_fingerprint'),binding.get('submitted_claims_sha256'))
        if identity in routes:raise ValueError('ambiguous held-work route')
        routes[identity]={(r['id'],r['sha256']) for r in binding.get('receipts',[])
                          if r['status']=='EXACT_BYTES_AND_DECLARED_SPANS_MATCH_ONLY' and r['exact_bytes_match'] is True}
    reused={};size=0;seen=set()
    for route in manifest['routes']:
        identity=(route['work_event_contract_fingerprint'],route['submitted_claims_sha256'])
        if identity not in routes or identity in seen:raise ValueError('stale held-work original route')
        seen.add(identity)
        for item in route['receipts']:
            key=review.address({k:item[k] for k in ('id','sha256')})
            if key not in required or key not in routes[identity]:continue
            key,raw=_decode(item)
            if hashlib.sha256(raw).hexdigest()!=key[1]:raise ValueError('held-work original changed')
            if key in reused:
                if raw!=reused[key]:raise ValueError('held-work original conflict')
            else:
                size+=len(raw)
                if size>RECOVERY_TOTAL_BYTES:raise ValueError('aggregate held-work bytes limit')
                reused[key]=raw
    return reused


def _protected_lineage_request(current,q,claim,binding):
    """Exact pending origin checks for the existing protected authority.

    Only called after this invocation recovered and reconciled every required
    original and established distinct review comment identities. Not a second
    reviewer/authority; this is a private, addressed work input, not an
    authenticated lineage receipt or any permission to dispatch or execute.
    """
    i=current['gb2_integration']
    m=i['whole_plan_challenge_manifest']
    response=claim['review_response']
    prior=[]
    for r in i['candidate_review_receipts']:
        prior.append(dict(kind='CANDIDATE_REVIEW',identity=r['g1_review_receipt']['review_identity'],
                          receipt_fingerprint=fingerprint(r),
                          target_fingerprint=r['candidate_packet_fingerprint']))
    for r in i['plan_review_receipts']:
        prior.append(dict(kind='LOCAL_PLAN_REVIEW',identity=r['review_identity'],
                          receipt_fingerprint=fingerprint(r),
                          target_fingerprint=r['protected_request_fingerprint']))
    prior.sort(key=lambda r:(r['identity']['comment_id'],r['kind'],r['target_fingerprint']))
    # The existing protected read may supply an exact digest of the original
    # decoded UTF-8 comment body (not a canonical JSON or task artifact hash).
    # Legacy adapters have no such digest: explicitly expose the unavailable
    # binding rather than letting a receipt identity imply exact original bytes.
    for r in prior:
        digest=r['identity'].get('comment_body_sha256')
        bound=isinstance(digest,str) and re.fullmatch(r'[0-9a-f]{64}',digest) is not None
        r['comment_body_sha256']=digest if bound else None
        r['comment_body_binding_status']=('AUTHENTICATED_COMMENT_BODY_DIGEST_RECORDED_ONLY' if bound
                                         else 'ORIGINAL_COMMENT_BODY_DIGEST_UNAVAILABLE')

    # Each named original remains separately addressable, even when two
    # references share bytes. Digest equality must not imply independent origin.
    originals=[{k:r[k] for k in ('id','sha256','roles','byte_count','receipt_authenticated')}
               for r in binding['receipts']]
    # Preserve every alternative's explicit finding, including an unresolved
    # challenge without a source address. The protected owner must not infer
    # that an empty original list means there was no semantic challenge.
    alternatives=[dict(index=e['index'],proposal_sha256=e['proposal_sha256'],
        audit_sha256=e['audit_sha256'],ready=e['ready'],claimed_disposition=r['disposition'],
        analysis_sha256=fingerprint(r['analysis']),
        challenges=[dict(path=c['path'],status=c['status'],finding=c['finding'],
            analysis_sha256=fingerprint(c['analysis']),support=c['support'],counterevidence=c['counterevidence'])
            for c in r['semantic_challenges']])
        for e,r in zip(q['alternatives'],response['alternatives'])]
    h=dict(review.DENIED,protocol='gb1_whole_review_protected_lineage_input_v1',
        status='PROTECTED_ORIGIN_CHALLENGE_INPUT_ONLY',
        request_fingerprint=q['fingerprint'],manifest_fingerprint=q['manifest_fingerprint'],
        current_result_sha256=q['current_result_sha256'],ledger_sha256=m['ledger_sha256'],
        objective_sha256=q['objective_sha256'],all_proposals_sha256=q['all_proposals_sha256'],
        claim_fingerprint=fingerprint(claim),
        original_binding_fingerprint=fingerprint(binding),
        response_fingerprint=binding['response_fingerprint'],
        claimed_decision=response['decision'],claimed_recommended_index=response['recommended_index'],
        whole_reviewer=claim['review_identity'],prior_reviews=prior,
        whole_review_comment_original=binding['whole_review_comment_original'],
        whole_comment_original_binding_status=binding['whole_comment_original_binding_status'],
        task_artifact=response['task_artifact'],response_artifact=response['response_artifact'],
        originals=originals,alternatives=alternatives,
        no_action_comparison_sha256=fingerprint(m['no_action_comparison']),
        no_action_analysis_sha256=fingerprint(response['no_action_analysis']),
        required_protected_checks={
            'task_origin':['immutable_repository_workflow_run_attempt_artifact_address',
                'exact_task_sha256_and_current_request_manifest','authenticated_approved_producer_actor',
                'dispatch_timestamp_before_independent_response'],
            'response_origin':['immutable_repository_workflow_run_attempt_artifact_address',
                'exact_response_sha256_and_original_task_address','authenticated_independent_reviewer_actor_matches_comment',
                'reviewer_distinct_from_producer_and_all_prior_reviewers','completion_after_task_and_before_comment'],
            'whole_review_comment_origin':['exact_authenticated_comment_body_utf8_sha256_and_response_semantics',
                'recover_missing_body_digest_through_existing_protected_identity_gate',
                'comment_body_and_detached_response_are_distinct_originals'],
            'prior_review_origin':['exact_authenticated_comment_body_utf8_sha256_and_response_semantics',
                'recover_missing_body_digest_through_existing_protected_identity_gate',
                'review_comment_original_not_a_substitute_for_independent_task_response_artifact_lineage'],
            'each_original':['authenticated_source_owner_and_original_address',
                'exact_original_sha256_and_source_timestamp','scope_and_role_specific_semantics',
                'support_and_counterevidence_challenge_no_unresolved_material_contradiction'],
            'whole_decision':['all_ordered_alternatives_and_no_action_independently_challenged',
                'current_objective_ledger_and_review_receipts_still_match','no_missing_material_evidence']},
        authority='Existing protected G1/V5 coordinator only; input does not attest provenance or grant dispatch, plan or execution authority.')
    h['fingerprint']=fingerprint(h)
    return h


def bind(goal,proposals,current,claim,prior_recovery,manifest,*,work_recovery=None):
    """Bind original bytes to the *fresh* protected claim/current audit.

    Caller declares bytes, never identity, authority or execution. All
    output flags for independent authenticity/plan approval remain false.
    """
    denied=dict(review.DENIED,all_original_bytes_match=False,
                original_task_content_matches=False,original_response_content_matches=False,
                authority='EXACT_ORIGINAL_BYTES_AND_DOCUMENT_CONTENT_ONLY; PROTECTED_ORIGIN_AND_INDEPENDENT_LINEAGE_REQUIRED')
    def hold(status):return dict(denied,status=status)
    q=review.request(goal,proposals,current)
    if q is None:return hold('HOLD_NO_CURRENT_WHOLE_REVIEW_REQUEST')
    try:
        if (not isinstance(claim,dict) or claim.get('status')!='AUTHENTICATED_WHOLE_REVIEW_CLAIM_PENDING_ORIGINALS'
            or claim.get('review_identity_authenticated') is not True
            or claim.get('request_fingerprint')!=q['fingerprint']
            or claim.get('manifest_fingerprint')!=q['manifest_fingerprint']):
            return hold('HOLD_CURRENT_AUTHENTICATED_WHOLE_CLAIM_REQUIRED')
        response=claim['review_response'];validation=review.validate(q,response)
        if not validation['valid_response'] or fingerprint(validation)!=fingerprint(claim['validation']):
            return hold('HOLD_CURRENT_WHOLE_REVIEW_RESPONSE_INVALID')
        # No claim text or manifest-supplied identity can establish distinctness.
        i=current['gb2_integration']
        prior=[r['g1_review_receipt']['review_identity'] for r in i['candidate_review_receipts']]
        prior.extend(r['review_identity'] for r in i['plan_review_receipts'])
        identity=claim['review_identity']
        def time(x):
            if not isinstance(x,str) or re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z',x) is None:raise ValueError('invalid UTC time')
            return datetime.fromisoformat(x[:-1]+'+00:00')
        if (not prior or type(identity.get('comment_id')) is not int or identity['comment_id']<=0
            or type(identity.get('reviewer_id')) is not int or identity['reviewer_id']<=0
            or type(identity.get('issue_number')) is not int or identity['issue_number']!=2
            or time(identity['created_at'])<=max(time(r['created_at']) for r in prior)):
            return hold('HOLD_CURRENT_WHOLE_CLAIM_IDENTITY_MISMATCH')
        distinct=identity['reviewer_id'] not in {r['reviewer_id'] for r in prior}
        if distinct is not claim['distinct_from_prior_reviewers'] or identity['comment_id'] in {r['comment_id'] for r in prior}:
            return hold('HOLD_CURRENT_WHOLE_CLAIM_IDENTITY_MISMATCH')
        whole_comment=_whole_comment_address(identity)
        required,task,answer=_requirements(q,response,whole_comment)
        if (not isinstance(manifest,dict) or set(manifest)!={'protocol','request_fingerprint','claim_fingerprint','receipts'}
            or manifest['protocol']!=RECOVERY_PROTOCOL or manifest['request_fingerprint']!=q['fingerprint']
            or manifest['claim_fingerprint']!=fingerprint(claim) or not isinstance(manifest['receipts'],list)
            or len(manifest['receipts'])>len(required)):
            return hold('HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET')
        reused=_reused_prior(current,prior_recovery,required)
        work=_reused_held_work(current,work_recovery,required)
        supplied=dict(reused)
        for key,raw in work.items():
            if key in supplied and supplied[key]!=raw:raise ValueError('prior/held original conflict')
            supplied[key]=raw
        size=sum(len(x) for x in supplied.values())
        if size>RECOVERY_TOTAL_BYTES:raise ValueError('aggregate reused original bytes limit')
        new_count=0
        for row in manifest['receipts']:
            key,raw=_decode(row)
            if key not in required or key in supplied:raise ValueError('duplicate/unknown original address')
            size+=len(raw)
            if size>RECOVERY_TOTAL_BYTES:raise ValueError('aggregate original byte limit')
            supplied[key]=raw;new_count+=1
        rows=[];matched=missing=bad=0
        task_match=answer_match=comment_match=False
        for key,roles in sorted(required.items()):
            row={'id':key[0],'sha256':key[1],'roles':roles,'receipt_authenticated':False,
                 'exact_bytes_match':False,'content_matches_current_document':None}
            raw=supplied.get(key)
            if raw is None:
                row.update(status='MISSING_ORIGINAL_BYTES');missing+=1
            elif hashlib.sha256(raw).hexdigest()!=key[1]:
                row.update(status='ORIGINAL_DIGEST_MISMATCH');bad+=1
            else:
                row.update(exact_bytes_match=True,byte_count=len(raw),
                           recovery_source='CURRENT_PRIOR_ROUTE_BYTES' if key in reused else 'CURRENT_HELD_WORK_BYTES' if key in work else 'EXPLICIT_WHOLE_ORIGINAL_BYTES')
                # Rehashed unrelated JSON is not the original review.
                if key in (task,answer,whole_comment):
                    expected=(task_document(goal,proposals,current) if key==task else
                              response_document(response) if key==answer else response)
                    try:ok=canonical(_strict_json(raw))==canonical(expected)
                    except (UnicodeError,ValueError,TypeError,RecursionError,OverflowError):ok=False
                    row['content_matches_current_document']=ok
                    if key==task:task_match=ok
                    elif key==answer:answer_match=ok
                    else:comment_match=ok
                    if not ok:
                        row.update(status='ORIGINAL_DOCUMENT_CONTENT_MISMATCH');bad+=1;rows.append(row);continue
                matched+=1;row['status']='EXACT_BYTES_MATCH_ONLY'
            rows.append(row)
        complete=missing==bad==0 and task_match and answer_match and (whole_comment is None or comment_match)
        comment_status=('WHOLE_COMMENT_BODY_DIGEST_UNAVAILABLE' if whole_comment is None else
                        'EXACT_WHOLE_COMMENT_BODY_MATCH_ONLY' if comment_match else
                        'HOLD_WHOLE_COMMENT_ORIGINAL_MISSING_OR_INVALID')
        status=('HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES' if not complete else
                'HOLD_DISTINCT_INDEPENDENT_WHOLE_REVIEWER_REQUIRED' if not distinct else
                'EXACT_WHOLE_ORIGINALS_MATCH_ONLY_PENDING_PROTECTED_LINEAGE')
        binding=dict(denied,status=status,request_fingerprint=q['fingerprint'],claim_fingerprint=fingerprint(claim),
                    response_fingerprint=validation['response_fingerprint'],review_identity=identity,
                    distinct_from_prior_reviewers=distinct,
                    all_original_bytes_match=complete,original_task_content_matches=task_match,
                    whole_review_comment_original=({'id':whole_comment[0],'sha256':whole_comment[1]} if whole_comment else None),
                    whole_comment_original_binding_status=comment_status,
                    original_response_content_matches=answer_match,required_count=len(required),
                    matched_count=matched,missing_count=missing,invalid_count=bad,
                    reused_prior_count=len(reused),**({'reused_work_count':len(set(work)-set(reused))} if work_recovery is not None else {}),new_receipt_count=new_count,receipts=rows,
                    protected_origin_requirements={
                        'task':'Authenticate original protected dispatch of exact task bytes, immutable artifact/run/attempt and qualified producer identity; it must precede original response.',
                        'response':'Authenticate immutable original response bytes, approved independent reviewer actor/task execution and completion chronology tied to this task and current comment; distinct from producer and previous reviewers.',
                        'evidence':'Authenticate each original receipt/observation source owner, exact content and timestamp, semantic scope, contradictory evidence and independent review of all alternatives. Bytes alone do not establish these.',
                        'authority':'Existing protected G1/V5 authority owns these checks. No caller-supplied provenance flag or authority accepted.'})
        if complete and distinct:
            binding['protected_lineage_request']=_protected_lineage_request(current,q,claim,binding)
        return binding
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError,binascii.Error):
        return hold('HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET')


def recheck_protected_lineage_input(expected_fingerprint,goal,proposals,current,reference,
                                    prior_recovery,manifest,*,work_recovery=None):
    """Existing protected coordinator pre-consumption check.

    Supply freshly recomputed trusted GB1 inputs/result, not an old envelope.
    Reread the protected reviewer comment through its existing authority;
    rebind recovered originals against that current claim. Never trust a
    caller-presented lineage-input document or its self-declared hash alone.
    A match is only a current work-input match, NOT evidence verification,
    task dispatch permission, an independent review, or plan authorization.
    """
    def hold(reason):return dict(review.DENIED,status=reason,current_lineage_input_matches=False)
    if not isinstance(expected_fingerprint,str) or not review.HASH.fullmatch(expected_fingerprint):
        return hold('HOLD_INVALID_PROTECTED_LINEAGE_INPUT_FINGERPRINT')
    claim=review.protected_claim(goal,proposals,current,reference)
    binding=bind(goal,proposals,current,claim,prior_recovery,manifest,work_recovery=work_recovery)
    h=binding.get('protected_lineage_request')
    if h is None:return hold('HOLD_PROTECTED_LINEAGE_INPUT_NO_LONGER_READY')
    if h['fingerprint']!=expected_fingerprint:return hold('HOLD_PROTECTED_LINEAGE_INPUT_CHANGED')
    return dict(review.DENIED,status='CURRENT_PROTECTED_LINEAGE_INPUT_REPRODUCED_ONLY',
                current_lineage_input_matches=True,protected_lineage_request=h)
