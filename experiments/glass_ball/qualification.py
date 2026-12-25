"""Fail-closed handoff from live, source-bound investigation to a separate
commercial reviewer. A packet is a review request, never approval."""
import hashlib
import json

import investigation as inv


def review_packets(state):
    import runtime
    book=state.get('investigations',{})
    packets=[]
    for name,candidate in book.get('candidates',{}).items():
        if name in runtime.ESTABLISHED_MODELS or candidate.get('refinement_only'):continue
        dossiers=book.get('dossiers',{}).get(name,[])
        if not dossiers:continue
        d=dossiers[-1]
        if d.get('verdict')!='READY_TO_COMPARE' or d.get('version')!=inv.VERSION:continue
        if candidate.get('origin')=='existing_ledger' and d.get('economic_profile')!='transaction_specific':continue
        if d.get('automatic_cost_profile_migration') and inv.profile_migration_origin(dossiers) is None:continue
        model,frame,challenge=d.get('model'),d.get('frame'),d.get('challenge')
        if not isinstance(model,dict) or not isinstance(frame,dict) or not isinstance(challenge,dict):continue
        if challenge.get('fatal') is not False or not isinstance(challenge.get('errors'),list):continue
        if not all(frame.get(k) for k in ('business','customer','job','reached_by')):continue
        findings={f['id']:f for old in dossiers for f in old.get('findings',[]) if isinstance(f,dict) and f.get('id') and f.get('quote') and f.get('url')}
        held=list(findings.values())
        standing=None if d.get('economic_profile')=='transaction_specific' else book.get('standing')
        if standing and inv.automatic_cost_profile_gap(frame,model,d.get('economic_profile')):continue
        try:
            if not standing and inv.uncovered_general(model,held):continue
            result=inv.compute(model,held,standing=standing)
            if not standing:
                canonical=dict(model,contribution=f"({model['revenue']}) - ({model['direct_costs']})")
                if inv.compute(canonical,held)!=result:continue
            if standing and inv.uncovered(model,result):continue
            if result.get('unknown') or result.get('assumed') or (result.get('worst') or 0)<=0:continue
            if inv.decision_fingerprint(model,held,frame,standing)!=d.get('challenge_fingerprint'):continue
            support=inv.support_of(model,held,standing)
            if not all(v['established'] and v['finding_ids'] for v in support.values()):continue
            stressed=inv.stress(model,held,challenge,standing)
            if stressed.get('disputed') or stressed.get('unknown') or (stressed.get('worst') or 0)<=0:continue
            verdict,_=inv.verdict(result,support,challenge,model.get('blocker'),held,stressed,len(dossiers),
                                  wrong_buyer=inv.anothers_price(model,held,frame['customer']))
            if verdict!='READY_TO_COMPARE':continue
            startup=inv.startup_of(model,held,result,frame=frame)
        except (ValueError,TypeError,KeyError,AttributeError,SyntaxError):continue
        packet={'candidate':name,'frame':frame,'model':model,'computed':result,'stressed':stressed,
                'support':support,'startup':startup,'standing':standing,'findings':[inv.brief(f) for f in held],
                'same_model_challenge':challenge,'challenge_fingerprint':d['challenge_fingerprint'],
                'review_tasks':['Check same buyer, scope, transaction unit and period for all prices and costs.',
                                'Check all costs, startup, cash exposure, repeatability and obligations against exact quotes.',
                                'Distinguish actual paid demand from advertised or theoretical prices.',
                                'Challenge acquisition, fulfillment, and the prudent lower-end economics independently.',
                                'Record decisive counterevidence and a cheapest real-world validation test.'],
                'review_response_schema':{'fingerprint':'copy this packet fingerprint','decision':'PASS|NEEDS_EVIDENCE|REJECT','checks':{k:{'supported':'boolean','finding_ids':'exact packet IDs','reason':'source-bound explanation'} for k in REVIEW_CHECKS},'cheapest_real_world_test':'one concrete test'},
                'stage':'INDEPENDENT_REVIEW_DUE','independently_verified':False,
                'authority':'SOURCE_BOUND_RECOMPUTED_DOSSIER_NOT_INDEPENDENT_QUALIFICATION_OR_GOAL_FIT'}
        packet['fingerprint']=hashlib.sha256(json.dumps(packet,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        packets.append(packet)
    return packets

REVIEW_CHECKS=('economics','demand','acquisition','cash_timing','obligations','startup_and_capacity')


def validate_review_response(packet, response):
    """Validate scope and content, not external identity. A caller must
    separately verify the reviewer's authenticated independent provenance."""
    denied={'valid_response':False,'independently_verified':False}
    if not isinstance(response,dict) or response.get('fingerprint')!=packet.get('fingerprint'):
        return denied
    if response.get('decision') not in ('PASS','NEEDS_EVIDENCE','REJECT'):
        return denied
    checks=response.get('checks')
    if not isinstance(checks,dict) or set(checks)!=set(REVIEW_CHECKS):return denied
    ids={f['id'] for f in packet.get('findings',[]) if f.get('id')}
    ok=[]
    for name,c in checks.items():
        if not isinstance(c,dict) or type(c.get('supported')) is not bool:return denied
        refs=c.get('finding_ids')
        if not isinstance(refs,list) or any(not isinstance(x,str) for x in refs) or not set(refs)<=ids:return denied
        if c['supported'] and not refs:return denied
        if name in packet.get('support',{}) and c['supported'] and not set(refs)&set(packet['support'][name]['finding_ids']):return denied
        if not isinstance(c.get('reason'),str) or len(c['reason'].split())<3:return denied
        ok.append(c['supported'])
    if response['decision']=='PASS' and not all(ok):return denied
    if response['decision']!='PASS' and all(ok):return denied
    test=response.get('cheapest_real_world_test')
    if not isinstance(test,str) or len(test.split())<3:return denied
    return {'valid_response':True,'independently_verified':False,'decision':response['decision'],
            'authority':'RESPONSE_SHAPE_AND_EVIDENCE_SCOPE_ONLY_AUTHENTICATED_PROVENANCE_REQUIRED'}

def verify_independent_review(packet,comment_id,issue_number=2):
    """Called only on the protected coordinator; exact packet binds the review.
    No local response can become independent verification by itself."""
    from review_authority import authenticated_response
    response,identity=authenticated_response(comment_id,issue_number=issue_number)
    receipt=validate_review_response(packet,response)
    if not receipt['valid_response']:
        return receipt
    return dict(receipt, independently_verified=receipt['decision']=='PASS',
                authority='AUTHENTICATED_PACKET_BOUND_INDEPENDENT_REVIEW',review_identity=identity,
                fingerprint=packet['fingerprint'])
