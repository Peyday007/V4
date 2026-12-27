"""Goal 2 protected whole-objective claim intake; never a business approval.

Reuses G1's protected read-only reviewer identity owner. The entire current
coordinator result remains unchanged and separately reproducible; a receipt
is a linked claim, not an input to its own manifest and not proof of originals.
"""
import re
from datetime import datetime
from plan_integration import fingerprint, whole_plan_challenge_matches_inputs
PROTOCOL='gb1_whole_objective_review_response_v1'
REQUEST='gb1_whole_objective_review_request_v1'
TASK_PROTOCOL='gb1_whole_objective_review_task_v1'
DETACHED_RESPONSE_PROTOCOL='gb1_whole_objective_review_original_response_v1'
DENIED=dict(independent_lineage_verified=False,original_receipts_verified=False,
            whole_plan_review_verified=False,evidence_verified=False,selected_plan=None,execution_authorized=False)
HASH=re.compile('[a-f0-9]{64}')
REF=re.compile(r'([0-9a-f]{64}):([1-9][0-9]{0,19})')

def exact_text(s,limit=12000):
    return isinstance(s,str) and 0<len(s)<=limit and s.strip()==s

def address(r):
    if (not isinstance(r,dict) or set(r)!={'id','sha256'} or not exact_text(r['id'],512)
        or not isinstance(r['sha256'],str) or not HASH.fullmatch(r['sha256'])):
        raise ValueError('invalid original receipt reference')
    return r['id'],r['sha256']

def addresses(rows,*,unique_digests=True):
    if not isinstance(rows,list) or len(rows)>512:raise ValueError('bounded receipt list required')
    keys=[address(r) for r in rows]
    if len(set(keys))!=len(keys) or unique_digests and (len({x[1] for x in keys})!=len(keys) or len({x[0] for x in keys})!=len(keys)):raise ValueError('duplicate receipt address')
    return set(keys)

def request(goal,proposals,result):
    """Produce exact independent question only for a recomputed ready manifest."""
    try:
        m=result['gb2_integration']['whole_plan_challenge_manifest']
        if (m['status']!='INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY'
            or not whole_plan_challenge_matches_inputs(m['fingerprint'],goal,proposals,result)):
            raise ValueError('no current ready manifest')
        audits={p['index']:p for p in result['proposals']}
        rows=[]
        for alt in m['alternatives']:
            index=alt['index'];stage=audits.get(index,{}).get('gb2_binding',{}).get('whole_plan_review_preparation',{})
            semantic=[dict(path=r['path'],status=r['status'],required=r['required'],
                required_original_receipts=r['required_original_receipts']) for r in stage.get('mandatory_independent_semantic_challenges',[])]
            # Held alternatives may remain unresolved; any positive finding
            # must still address the exact claimed originals of its own role.
            for held in alt.get('held_work_semantic_challenges',[]):
                required=[{k:r[k] for k in ('id','sha256')} for r in alt['external_receipt_addresses']
                          if held['path']=='held_work.completeness' or any(role['check_id']==held['path'] for role in r['check_roles'])]
                semantic.append(dict(held,required_original_receipts=required))
            known={(r['id'],r['sha256']) for r in alt['external_receipt_addresses']}
            if any(not addresses(r['required_original_receipts'],unique_digests=False)<=known for r in semantic):
                raise ValueError('semantic original not in current alternative')
            if len({r['path'] for r in semantic})!=len(semantic):raise ValueError('duplicate challenge')
            rows.append(dict(index=index,proposal_sha256=alt['proposal_sha256'],audit_sha256=alt['audit_sha256'],
                disposition=alt['disposition'],ready=index in m['challenge_ready_alternative_indices'],
                mandatory_semantic_challenges=semantic,original_receipt_addresses=alt['external_receipt_addresses']))
        q=dict(DENIED,protocol=REQUEST,manifest_fingerprint=m['fingerprint'],alternatives=rows,
            objective_sha256=m['objective_sha256'],all_proposals_sha256=m['all_proposals_sha256'],
            current_result_sha256=m['current_result_sha256'],independent_task_requirement=m['independent_task_requirement'],
            no_action_comparison_required=True,no_action_comparison=m['no_action_comparison'],response_protocol=PROTOCOL,
            authority='CURRENT_EXACT_WHOLE_OBJECTIVE_INDEPENDENT_REVIEW_INPUT_ONLY',
            response_contract={'required_fields':['protocol','request_fingerprint','manifest_fingerprint','decision','recommended_index','alternatives','no_action_analysis','task_artifact','response_artifact'],
                'decision':['RECOMMEND_CONDITIONAL_PATH','NEEDS_EVIDENCE','REJECT'],
                'recommended_index':'Integer of exactly one ready alternative only for RECOMMEND_CONDITIONAL_PATH; otherwise null.',
                'alternative_fields':['index','proposal_sha256','disposition','analysis','considered_original_receipts','semantic_challenges'],
                'alternative_dispositions':['CONDITIONAL_PATH','NEEDS_EVIDENCE','REJECT'],
                'semantic_challenge_fields':['path','status','finding','analysis','support','counterevidence'],
                'semantic_findings':['SUPPORTED','CONTRADICTED','UNRESOLVED'],
                'receipt_address_fields':['id','sha256'],
                'original_task_and_response_artifacts':'Task bytes: protocol '+TASK_PROTOCOL+', exact request, original objective, ordered proposals and full current result. Response bytes: protocol '+DETACHED_RESPONSE_PROTOCOL+' with review_response excluding its own response_artifact address but including task_artifact. Publish the exact task first, then detached response, then protected comment naming both hashes. Original evidence, protected task/response origin and independent lineage still required.',
                'alternatives':'Every ordered index exactly once, including nonready and rejected alternatives; exact original receipt addresses, all check roles and every named semantic challenge retained. Explain no action separately. SUPPORTED requires every challenge-specific required_original_receipt in its support (not merely considered), additional evidence as needed, and no unresolved contrary original; CONTRADICTED requires contrary original. Shape and addresses do not prove source semantics.'})
        q['fingerprint']=fingerprint(q)
        return q
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return None

def validate(q,response):
    denied=dict(DENIED,valid_response=False)
    try:
        if (not isinstance(response,dict) or set(response)!={'protocol','request_fingerprint','manifest_fingerprint','decision','recommended_index','alternatives','no_action_analysis','task_artifact','response_artifact'}
            or response['protocol']!=PROTOCOL or response['request_fingerprint']!=q['fingerprint']
            or response['manifest_fingerprint']!=q['manifest_fingerprint'] or not exact_text(response['no_action_analysis'])):
            raise ValueError('invalid response binding')
        artifacts=[address(response[k]) for k in ('task_artifact','response_artifact')]
        if artifacts[0][0]==artifacts[1][0] or artifacts[0][1]==artifacts[1][1]:raise ValueError('distinct artifacts required')
        rows=response['alternatives'];expected=q['alternatives']
        if not isinstance(rows,list) or len(rows)!=len(expected):raise ValueError('must cover all alternatives')
        selected=response['recommended_index'];decision=response['decision'];recommendations=[];evidence=set()
        if decision not in ('RECOMMEND_CONDITIONAL_PATH','NEEDS_EVIDENCE','REJECT'):raise ValueError('unknown decision')
        for r,e in zip(rows,expected):
            if (not isinstance(r,dict) or set(r)!={'index','proposal_sha256','disposition','analysis','considered_original_receipts','semantic_challenges'}
                or type(r['index']) is not int or r['index']!=e['index'] or r['proposal_sha256']!=e['proposal_sha256']
                or r['disposition'] not in ('CONDITIONAL_PATH','NEEDS_EVIDENCE','REJECT')
                or not exact_text(r['analysis'])):raise ValueError('invalid alternative')
            required={(x['id'],x['sha256']) for x in e['original_receipt_addresses']}
            if addresses(r['considered_original_receipts'],unique_digests=False)!=required:raise ValueError('original addresses omitted or changed')
            evidence.update(required)
            challenges=r['semantic_challenges'];needed=e['mandatory_semantic_challenges']
            if not isinstance(challenges,list) or len(challenges)!=len(needed):raise ValueError('missing semantic challenge')
            for c,n in zip(challenges,needed):
                if (not isinstance(c,dict) or set(c)!={'path','status','finding','analysis','support','counterevidence'}
                    or c['path']!=n['path'] or c['status']!=n['status'] or not exact_text(c['analysis'])
                    or c['finding'] not in ('SUPPORTED','CONTRADICTED','UNRESOLVED')):raise ValueError('invalid challenge')
                supporting=addresses(c['support'],unique_digests=False);contrary=addresses(c['counterevidence'])
                required_support=addresses(n['required_original_receipts'],unique_digests=False)
                # A byte alias is not an extra independent source. Preserve
                # multiple exact required stable addresses where the same
                # bytes were explicitly mapped; reject invented aliases.
                for digest in {x[1] for x in supporting}:
                    aliases={x for x in supporting if x[1]==digest}
                    if len(aliases)>1 and not aliases<=required_support:raise ValueError('ambiguous supporting aliases')
                evidence.update(supporting|contrary)
                if (supporting&contrary or {x[1] for x in supporting}&{x[1] for x in contrary}
                    or {x[0] for x in supporting}&{x[0] for x in contrary}):raise ValueError('aliased support and counterevidence')
                if c['finding']=='SUPPORTED' and (not supporting or contrary or not required_support<=supporting):raise ValueError('unsupported or contradicted support')
                if c['finding']=='CONTRADICTED' and not contrary:raise ValueError('contradiction needs receipt')
            if r['disposition']=='CONDITIONAL_PATH':
                if not e['ready'] or any(c['finding']!='SUPPORTED' for c in challenges):raise ValueError('unready or unresolved recommendation')
                recommendations.append(r['index'])
        if (any(e[0]==a[0] or e[1]==a[1] for e in evidence for a in artifacts)
            or len({e[0] for e in evidence})!=len(evidence)):
            raise ValueError('ambiguous original evidence identity or task/response alias')
        if decision=='RECOMMEND_CONDITIONAL_PATH':
            if type(selected) is not int or recommendations!=[selected]:raise ValueError('one ready recommendation required')
        elif selected is not None or recommendations:raise ValueError('hold/reject cannot recommend')
        return dict(DENIED,valid_response=True,claimed_decision=decision,claimed_recommended_index=selected,
                    response_fingerprint=fingerprint(response),authority='RESPONSE_SHAPE_ONLY; NO PROOF OF ARTIFACTS, RECEIPTS OR REVIEW')
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return denied

def protected_claim(goal,proposals,result,reference):
    """One fresh protected comment, no favorable subset or self-reused receipt."""
    q=request(goal,proposals,result)
    def deny(reason):return dict(DENIED,status=reason,review_identity_authenticated=False)
    if q is None:return deny('HOLD_NO_CURRENT_CHALLENGE_READY_MANIFEST')
    m=REF.fullmatch(reference) if isinstance(reference,str) else None
    if not m or m[1]!=q['fingerprint']:return deny('HOLD_WHOLE_REVIEW_REFERENCE_NOT_CURRENT')
    ident=int(m[2])
    try:
        i=result['gb2_integration']
        prior=[r['g1_review_receipt']['review_identity'] for r in i['candidate_review_receipts']]
        prior.extend(r['review_identity'] for r in i['plan_review_receipts'])
        if not prior or ident in {r['comment_id'] for r in prior}:return deny('HOLD_REUSED_REVIEW_COMMENT')
        from review_authority import authenticated_response
        response,identity=authenticated_response(ident,issue_number=2)
        def ts(x):
            if not isinstance(x,str) or re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z',x) is None:raise ValueError('invalid time')
            return datetime.fromisoformat(x[:-1]+'+00:00')
        if (not isinstance(identity,dict) or type(identity.get('comment_id')) is not int or identity['comment_id']!=ident
            or type(identity.get('issue_number')) is not int or identity['issue_number']!=2
            or type(identity.get('reviewer_id')) is not int or identity['reviewer_id']<=0
            or ts(identity['created_at'])<=max(ts(r['created_at']) for r in prior)):
            raise ValueError('invalid identity or chronology')
        v=validate(q,response)
        if not v['valid_response']:return deny('HOLD_WHOLE_REVIEW_RESPONSE_INVALID')
        return dict(DENIED,status='AUTHENTICATED_WHOLE_REVIEW_CLAIM_PENDING_ORIGINALS',
            review_identity_authenticated=True,review_identity=identity,
            distinct_from_prior_reviewers=identity['reviewer_id'] not in {r['reviewer_id'] for r in prior},
            request_fingerprint=q['fingerprint'],manifest_fingerprint=q['manifest_fingerprint'],
            review_response=response,validation=v,
            authority='COMMENT_IDENTITY_AND_EXACT_CURRENT_RESULT_CLAIM_ONLY; AUTHENTICATE ORIGINAL TASK, RESPONSE, EVIDENCE AND INDEPENDENT LINEAGE BEFORE ANY PLAN DECISION')
    except (ValueError,TypeError,KeyError,AttributeError,OSError,ImportError,RuntimeError,OverflowError):
        return deny('HOLD_WHOLE_REVIEW_AUTHORITY_OR_IDENTITY_UNAVAILABLE')
