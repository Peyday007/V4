"""Route retained cost quotes for existing judgment, never admit them.

Arithmetic's dropped inputs are not removed as costs. The diagnostic shows
the original failed citation and a same-topic, same-stated-payment-unit
retained quote when present. Quote labels are *routing* signals; payer,
supplier, geography, vehicle/specification, dates and cost completeness
still need independent verification. No search suppression or model call.
"""
import ast
import re

UNIT = {'day': {'per day','daily','$/day','dollars per day'},
        'hour': {'per hour','hourly','$/hour','dollars per hour'},
        'job': {'per job','$/job','dollars per job'},
        'month': {'per month','monthly','$/month','dollars per month'},
        'contact': {'per contact','$/contact','dollars per contact'}}
GENERIC={'cost','costs','charge','fee','fees','rate','price','amount','total','daily','hourly','monthly'}

def words(text):
    return set(re.findall(r'[a-z0-9]+',str(text).lower()))

def retained_cost_context(model, result, findings, *, states, example):
    if not all(isinstance(x,dict) for x in (model,result)) or not isinstance(findings,list):
        return []
    dropped=result.get('dropped'); unknown=result.get('unknown')
    if not isinstance(dropped,dict) or not isinstance(unknown,list):
        return []
    try:
        used={n.id for n in ast.walk(ast.parse(model['direct_costs'].lower(),mode='eval')) if isinstance(n,ast.Name)}
    except (KeyError,AttributeError,TypeError,SyntaxError,RecursionError):
        return []
    rows=[r for r in model.get('inputs',[]) if isinstance(r,dict)]
    if len({r.get('name') for r in rows})!=len(rows):
        return []
    by_id={}
    for f in findings:
        if not isinstance(f,dict) or not isinstance(f.get('id'),str):continue
        if f['id'] in by_id and by_id[f['id']]!=f:return []
        by_id[f['id']]=f
    notes=[]
    for r in rows:
        name=r.get('name')
        reason=dropped.get(name)
        if (not isinstance(name,str) or name not in used or name not in unknown or r.get('role')!='cost'
            or not isinstance(reason,str) or not reason.startswith('no cited finding states ')):
            continue
        a,b=r.get('low'),r.get('high')
        if not all(type(v) in (int,float) and 0<=v<float('inf') for v in (a,b)) or a>b:continue
        ids=r.get('finding_ids')
        if not isinstance(ids,list) or not ids or any(not isinstance(i,str) or i not in by_id for i in ids):continue
        cited=[by_id[i] for i in ids]
        # Refuse stale diagnostics: the current submitted bounds must in fact
        # be absent from the cited exact quotes, using the existing parser.
        if all(any(states(f.get('quote',''),v) for f in cited) for v in (a,b)):continue
        matched=re.fullmatch(r'(.+)_per_(day|hour|job|month|contact)',name)
        topic=words(matched.group(1))-GENERIC if matched else set()
        alternatives=[]
        if topic:
            for i,f in by_id.items():
                if (i in ids or f.get('basis') not in ('observed','estimate') or f.get('supports')!='economics'
                    or not f.get('source_kind') or not f.get('url') or f.get('unit','').strip().lower() not in UNIT[matched.group(2)]
                    or not topic<=words(f.get('what',''))):continue
                lo,hi=f.get('low'),f.get('high')
                quote=f.get('quote','')
                if (not isinstance(quote,str) or example.search(quote)
                    or not all(type(v) in (int,float) and 0<=v<float('inf') and states(quote,v) for v in (lo,hi))
                    or lo>hi):continue
                alternatives.append({'finding':f,'bound_relation':'EXACT_PROPOSED_BOUNDS' if (lo,hi)==(a,b) else 'DIFFERENT_SOURCE_RANGE'})
        notes.append({'input':name,'rejected_proposed_bounds':[a,b],'reason':reason,
                      'cited_findings':cited,'alternatives':alternatives,
                      'scope_verified':False,'search_may_be_skipped':False,
                      'authority':'RETAINED_QUOTE_ROUTING_ONLY_NOT_COST_ADMISSION',
                      'next_action':'Keep the cost unknown unless the exact quote, full range, payment unit, supplier/role, geography, date and transaction applicability are independently supported. A similar guide is not a local quote; never delete the cost or substitute unsupported bounds.'})
    return notes

def route_packet(data, findings, *, compute, standing, states, example, brief):
    """Enrich only the existing patch request; no new model/search operation.

    Recompute the actual base, not an earlier result reused during retry.
    The original evidence stays in its existing group; use ID pointers in
    compact diagnostics instead of duplicating source quotations.
    """
    if not standing:return data
    try:
        current=compute(data['previous_model'],list(findings.values()),standing=standing)
        notes=retained_cost_context(data['previous_model'],current,list(findings.values()),states=states,example=example)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,SyntaxError,RecursionError):
        return data
    if not notes:return data
    helpful={a['finding']['id'] for n in notes for a in n['alternatives']}
    rows=data['other_retained_evidence']
    routed=[]
    for n in notes:
        routed.append({k:v for k,v in n.items() if k not in ('alternatives','cited_findings','next_action')} |
            {'cited_finding_ids':[f['id'] for f in n['cited_findings']],
             'alternative_context':[{'id':a['finding']['id'],'bound_relation':a['bound_relation']} for a in n['alternatives']]})
    return dict(data,other_retained_evidence=[brief(findings[f['id']]) if f['id'] in helpful else f for f in rows],
        dropped_cost_review={'items':routed,'instruction':notes[0]['next_action']})
