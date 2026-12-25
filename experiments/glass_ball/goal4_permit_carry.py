"""Restore exact carried coverage shape without claiming an unidentified fee is absent.

Narrowly applicable to an unresolved, wrong-buyer, per-job waste-hauling model
whose unchanged direct arithmetic and coverage were merely wrapped in lists.
A licence fee might be absent, fixed, periodic or per job: none is established.
Unknown cost is a blocker, not an assertion that a per-job charge exists.
"""
import ast
import copy
import re

LICENSING=re.compile(r'permit|licen[cs]|registration|certif',re.I)
PERMIT_GAP=re.compile(r'\bmust hold\b.{1,100}\blicen[cs]e\b.{0,100}\bno separate permit cost identified\.?$',re.I)
NAME='permit_cost_per_job'
MATERIALS='No material purchases; junk is waste.'


def preserve_unpriced_permit(previous,answer,findings,wrong_buyer):
    """No source admission or scope promotion. Ordinary validators still run."""
    try:
        if wrong_buyer is not True or previous['unit']!=answer['unit'] or answer['unit']!='USD per job':
            return answer,None
        pc,ac=previous['covers'],answer['covers']
        permit=pc['permit']
        if (pc['materials']!=MATERIALS or ac['materials']!=[MATERIALS]
            or not isinstance(permit,str) or not PERMIT_GAP.search(permit) or ac['permit']!=[permit]
            or set(pc)!=set(ac) or any(pc[k]!=ac[k] for k in pc if k not in ('materials','permit'))):
            return answer,None
        obligations=previous['support']['obligations']
        if obligations.get('established') is not False or answer['support']['obligations']!=obligations:
            return answer,None
        if previous['startup']!=[] or answer['startup']!=[]:
            return answer,None
        # Never overwrite a real finding or one that could resolve scope.
        # If licensing source context exists, let ordinary judgment use it.
        if not isinstance(findings,list) or any(not isinstance(f,dict) or LICENSING.search(
                str(f.get('what',''))+' '+str(f.get('quote',''))) for f in findings):
            return answer,None
        before=ast.parse(previous['direct_costs'],mode='eval')
        after=ast.parse(answer['direct_costs'],mode='eval')
        if ast.dump(before)!=ast.dump(after):
            return answer,None
        old={r['name']:r for r in previous['inputs']}
        new={r['name']:r for r in answer['inputs']}
        if (len(old)!=len(previous['inputs']) or len(new)!=len(answer['inputs']) or len(new)>=14
            or any(LICENSING.search(n) for n in set(old)|set(new))):
            return answer,None
        used={n.id for n in ast.walk(before) if isinstance(n,ast.Name)}
        # Preserve every direct-cost input, including unresolved truck rental,
        # rather than allowing a retry to delete an expense to fix metadata.
        if any(n not in old or n not in new or old[n]!=new[n] for n in used):
            return answer,None
        revised=copy.deepcopy(answer)
        revised['covers']['materials']=MATERIALS
        revised['covers']['permit']=[NAME]
        revised['inputs'].append({'name':NAME,'role':'cost','low':None,'high':None,'finding_ids':[],
            'meaning':'Unresolved local waste-hauler licence/permit applicability, fee and timing. '
                      'Determine whether there is a charge, and if so its complete cost and correct allocation; '
                      'no per-job fee, zero, or legal requirement established.'})
        revised['direct_costs']='('+answer['direct_costs']+') + '+NAME
        return revised,{'authority':'UNKNOWN_PERMIT_SCOPE_AND_COST_NOT_EVIDENCE',
            'input':NAME,'carried_materials_reason':MATERIALS,
            'unresolved_permit_claim':permit,'preserved_direct_inputs':sorted(used),
            'requires':'independent exact jurisdiction and service scope, requirements, fees and timing/allocation; '
                       'materials non-applicability remains an unverified carried claim; retain buyer veto'}
    except (KeyError,TypeError,ValueError,AttributeError,SyntaxError,RecursionError):
        return answer,None
