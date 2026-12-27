"""Retain one omitted, unsupported bundled direct cost as unknown.

An arbitrary stochastic challenge is not evidence that an input costs zero.
Only repair the exact contradictory one-term removal in an already vetoed
wrong-buyer model; changed cost structure or real source proof gets normal
judgment. Never infer a price, a zero, or a regulatory/operational absence.
"""
import ast
import copy
import re

BUNDLED=re.compile(r'\b(?:includ(?:ed|es)|embedded|bundled)\b.{0,70}\b(?:service|revenue|sale) price\b',re.I)


def terms(expr):
    node=ast.parse(expr,mode='eval').body
    def flatten(n):
        if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Add):
            return flatten(n.left)+flatten(n.right)
        return [n]
    return flatten(node)


def restore_unpriced_bundled_cost(previous,answer,objections,wrong_buyer,normalize_charges):
    """Return a new model/diagnostic or the untouched model, no new evidence.

    Call after atomic patch application; original arithmetic and coverage
    validation still run, with the ordinary independent buyer veto unchanged.
    """
    try:
        if not wrong_buyer or previous['unit']!=answer['unit'] or previous['revenue']!=answer['revenue']:
            return answer,None
        covered=previous['covers']['materials']
        if not isinstance(covered,list) or len(covered)!=1:
            return answer,None
        name=covered[0]
        if not isinstance(name,str) or not re.fullmatch(r'[a-z][a-z0-9_]{1,60}',name):
            return answer,None
        old=[r for r in previous['inputs'] if r.get('name')==name]
        new=[r for r in answer['inputs'] if r.get('name')==name]
        if len(old)!=1 or len(new)!=1:
            return answer,None
        old,new=old[0],new[0]
        if old.get('role')!='cost' or new.get('role')!='cost' or old.get('finding_ids')!=[] or new.get('finding_ids')!=[]:
            return answer,None
        if not (new.get('low')==new.get('high')==0 and type(new['low']) in (float,int) and type(new['high']) in (float,int)):
            return answer,None
        if not (type(old.get('low')) in (float,int) and type(old.get('high')) in (float,int) and 0<old['low']<=old['high']):
            return answer,None
        reason=answer['covers']['materials']
        if not isinstance(reason,str) or not BUNDLED.search(reason) or not BUNDLED.search(new.get('meaning','')):
            return answer,None
        if not isinstance(objections,list):
            return answer,None
        errors=[e for e in objections if isinstance(e,dict) and e.get('concerns')==name]
        if len(errors)!=1:
            return answer,None
        obj=errors[0]
        if obj.get('kind')!='wrong_value' or obj.get('low')!=0 or obj.get('high')!=0 or not BUNDLED.search(obj.get('what_is_wrong','')):
            return answer,None
        old_expr,_=normalize_charges(previous['revenue'],previous['direct_costs'])
        new_expr,_=normalize_charges(answer['revenue'],answer['direct_costs'])
        before=terms(old_expr); after=terms(new_expr)
        indexes=[i for i,t in enumerate(before) if isinstance(t,ast.Name) and t.id==name]
        if len(indexes)!=1:
            return answer,None
        before.pop(indexes[0])
        if [ast.dump(n) for n in before]!=[ast.dump(n) for n in after] or any(isinstance(n,ast.Name) and n.id==name for t in after for n in ast.walk(t)):
            return answer,None
        # No second materials coverage alias or cost substitution accepted;
        # the old cost was not proven, so deliberately do not restore its range.
        revised=copy.deepcopy(answer)
        row=next(r for r in revised['inputs'] if r['name']==name)
        row.update(low=None,high=None,meaning=old['meaning']+'; actual cost unresolved, included in buyer price is not evidence of zero operator expense.')
        revised['covers']['materials']=[name]
        revised['direct_costs']='('+answer['direct_costs']+') + '+name
        return revised,{'authority':'UNPRICED_COST_RESTORATION_NOT_EVIDENCE','input':name,
            'old_unverified_range':[old['low'],old['high']],'rejected_zero_update':copy.deepcopy(new),
            'rejected_coverage':reason,'rejected_objection':copy.deepcopy(obj),
            'requires':'source-bound operator material cost for exact transaction; remain buyer-vetoed'}
    except (KeyError,TypeError,ValueError,AttributeError,SyntaxError,RecursionError):
        return answer,None
