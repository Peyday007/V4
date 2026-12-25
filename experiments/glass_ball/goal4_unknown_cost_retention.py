"""Protect already-unresolved costs from unrelated mechanical coverage repair.

The previous exact arithmetic refusal is not a commercial finding. Only a
strictly unrelated coverage retry deleting one additive term and its one
input, with no other economics/support change, is projected to the previous
cost as unknown. Changed structures or evidence-based edits stay on the
ordinary judgment path. This function grants no authority.
"""
import ast
import copy

def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n,ast.Name)}

def _terms(node):
    return _terms(node.left)+_terms(node.right) if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add) else [node]

def preserve_dropped_cost(previous,delta,error,findings,*,compute,standing,states,example):
    try:
        if (not standing or not isinstance(error,str) or 'which direct_costs does not use' not in error
            or not isinstance(delta,dict) or delta.get('input_updates',[]) or delta.get('support_updates',{})
            or set(delta.get('set',{}))!={'direct_costs'}):return delta,[]
        removals=delta.get('input_remove')
        if not isinstance(removals,list) or len(removals)!=1 or not isinstance(removals[0],str):return delta,[]
        name=removals[0]
        if name in error:return delta,[] # the named removal is not the unrelated defect
        rows=previous['inputs']; old=[r for r in rows if r.get('name')==name]
        if len(old)!=1 or old[0].get('role')!='cost':return delta,[]
        before=ast.parse(previous['direct_costs'].lower(),mode='eval').body
        after=ast.parse(delta['set']['direct_costs'].lower(),mode='eval').body
        prior,proposed=_terms(before),_terms(after)
        removed=[t for t in prior if name in _names(t)]
        if len(removed)!=1 or name in _names(after):return delta,[]
        # Exact unchanged remaining additive terms. No alternate cost term,
        # change in sign, unit, allocation, structure or scope inferred.
        if [ast.dump(t) for t in prior if t not in removed]!=[ast.dump(t) for t in proposed]:return delta,[]
        before_names=_names(before);after_names=_names(after)
        gone=before_names-after_names
        current=compute(previous,findings,standing=standing)
        from goal4_retained_cost_context import retained_cost_context
        notes=[n for n in retained_cost_context(previous,current,findings,states=states,example=example) if n['input']==name]
        if len(notes)!=1:return delta,[]
        covers=previous['covers']; updates=delta.get('cover_updates')
        if not isinstance(covers,dict) or not isinstance(updates,dict):return delta,[]
        hit=[k for k,v in covers.items() if isinstance(v,list) and name in v]
        if len(hit)!=1:return delta,[]
        k=hit[0]
        # Restore precisely the affected category; any other changed cost
        # reference stays ordinary. Actual unrelated coverage sentences may
        # fix shape, but never count as proof of nonapplicability.
        if k in error or updates.get(k)!=[v for v in covers[k] if v not in gone]:return delta,[]
        if any(not isinstance(v,str) or v not in before_names for v in covers[k]):return delta,[]
        revised=copy.deepcopy(delta)
        revised['input_remove']=[]
        revised['input_updates']=[{'name':name,'low':None,'high':None,'finding_ids':[],
                                    'meaning':str(old[0].get('meaning',''))+' — unresolved cost; previous citation did not establish the proposed bounds.'}]
        revised['set']['direct_costs']=previous['direct_costs']
        revised['cover_updates'][k]=covers[k]
        return revised,[{'authority':'RESTORED_UNKNOWN_COST_NOT_ADMITTED_EVIDENCE',
                         'input':name,'prior_input':copy.deepcopy(old[0]),'citation_rejection':notes[0]['reason'],
                         'unapplied_removal':name,'restored_cost_term':ast.unparse(removed[0]),
                         'unrelated_error':error,'scope_verified':False}]
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,SyntaxError,RecursionError):return delta,[]

def preserve_retry_permit(previous,answer,receipts,findings,wrong_buyer):
    """Reuse iteration 22's exact unpriced-permit owner on the historical retry.

    A failed mechanical correction may replace a carried unidentified fee
    with an unsupported no-fee claim. Preserve the original claimed
    non-applicable materials prose and explicit unknown fee, never the new
    unsupported certainty. All existing permit-owner preconditions still apply.
    """
    from goal4_permit_carry import MATERIALS,PERMIT_GAP,preserve_unpriced_permit
    try:
        if not receipts or wrong_buyer is not True:return answer,None
        old=previous['covers']; new=answer['covers']
        permit=old['permit']
        if (old['materials']!=[MATERIALS] or not isinstance(permit,list) or len(permit)!=1
            or not isinstance(permit[0],str) or not PERMIT_GAP.search(permit[0])
            or new['materials']!='There are no material purchases; the junk is waste, so no material cost applies.'
            or new['permit']!='Operator must hold a commercial waste‑hauler license; no separate permit fee is required.'):
            return answer,None
        # Use only the old exact two claims and the already-restored model.
        # The prior permit owner checks no licence source, obligation, scope,
        # formula, capacity and input conditions before creating unknown.
        carried=copy.deepcopy(answer)
        carried['covers']['materials']=[MATERIALS]
        carried['covers']['permit']=permit
        base=copy.deepcopy(carried)
        base['covers']['materials']=MATERIALS
        base['covers']['permit']=permit[0]
        if previous['support']['obligations']!=answer['support']['obligations'] or previous['startup']!=answer['startup']:
            return answer,None
        patched,note=preserve_unpriced_permit(base,carried,findings,wrong_buyer)
        if note:
            note['unapplied_retry_materials']=new['materials']
            note['unapplied_retry_permit']=new['permit']
            return patched,note
        return answer,None
    except (KeyError,TypeError,AttributeError,ValueError):return answer,None
