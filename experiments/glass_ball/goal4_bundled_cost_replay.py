"""Exercise the exact current G1 applied-patch region on captured patches.
No model calls or new source retrieval; gross retry opportunity is not a live saving.
"""
import argparse
import ast
import copy
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from goal4_tier_proxy_replay import load, index_findings, captured_findings


def region(path):
    tree=ast.parse(path.read_text())
    blocks=[n for n in ast.walk(tree) if isinstance(n,ast.Try) and n.body and
            ast.unparse(n.body[0])=='answer = apply_model_patch(patch_base, delta)']
    assert len(blocks)==1
    return compile(ast.Module(body=blocks[0].body,type_ignores=[]),str(path),'exec')


def validate(mod,source,delta,data,findings,standing):
    try:
        delta=copy.deepcopy(delta); earlier=copy.deepcopy(data['previous_model'])
        objections=copy.deepcopy(data.get('correct_these'))
        if objections:
            delta,_=mod.preserve_challenged_price_proxy(earlier,delta,objections,list(findings.values()),data['business']['customer'])
        delta,_=mod.normalize_home_service_patch(earlier,delta,standing)
        scope=dict(vars(mod),patch_base=earlier,delta=delta,standing=standing,objections=objections,
                   findings=findings,dossier={'frame':data['business']},error=data.get('validation_error'),work={})
        exec(source,scope)
        answer=scope['answer']; work=scope['work']
        direct,_=mod.normalize_automatic_charges(answer['revenue'],answer['direct_costs'])
        answer['direct_costs']=direct
        answer,_=mod.normalize_payroll_charge(answer,list(findings.values()))
        got=mod.compute(answer,list(findings.values()),standing=standing)
        if issue:=mod.uncovered(answer,got):
            return 'refused',issue,answer,got,work
        return 'accepted',None,answer,got,work
    except (ValueError,TypeError,AttributeError,KeyError,SyntaxError) as exc:
        return 'refused',str(exc),None,None,{}


def replay(path,before,after,old,new):
    calls=[json.loads(l) for l in (path/'calls.jsonl').read_text().splitlines()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    all_held=index_findings(ledger); counts=Counter(); changes=[]
    for i,c in enumerate(calls):
        d=c['input']
        if 'previous_model' not in d or d.get('economic_profile')!='home_service':
            continue
        counts['captured_home_service_patches']+=1
        try:
            delta=json.loads(c['content'])
        except (ValueError,TypeError):
            counts['malformed_output']+=1;continue
        try:
            held=captured_findings(d,all_held,True)
        except KeyError:
            counts['unreplayable_evidence']+=1;continue
        b=validate(before,old,delta,d,held,ledger['standing'])
        a=validate(after,new,delta,d,held,ledger['standing'])
        counts[b[0]+'_to_'+a[0]]+=1
        if b==a: continue
        assert b[0]=='refused' and a[0]=='accepted' and 'materials: being in the price' in b[1]
        assert len(a[4]['unpriced_bundled_cost_restorations'])==1
        receipt=a[4]['unpriced_bundled_cost_restorations'][0]
        assert receipt['input'] in a[3]['unknown']
        buyer=d['business']['customer']
        assert after.anothers_price(a[2],list(held.values()),buyer)
        support=after.support_of(a[2],list(held.values()),ledger['standing'])
        # Even the actual adverse challenge cannot override the scope veto.
        stressed=after.stress(a[2],list(held.values()),{'errors':d['correct_these']},ledger['standing'])
        word=after.verdict(a[3],support,{'errors':d['correct_these']},None,list(held.values()),stressed,wrong_buyer=True)[0]
        assert word=='OPEN'
        targets=after.decision_targets(d['business'],a[2],a[3],list(held.values()),buyer,True)
        assert receipt['input'] in targets
        subsequent=[]
        for j,n in enumerate(calls[i+1:],i+1):
            nd=n['input']
            if nd.get('business')!=d['business']: continue
            if nd.get('validation_error')!=b[1][:400]: break
            subsequent.append({'line':j+1,'seconds':n['seconds'],'authority':'RECORDED_SAME_ERROR_RETRY'})
        changes.append({'line':i+1,'prior_error':b[1],'unknown':a[3]['unknown'],'verdict':word,
                        'targets':targets,'receipt':receipt,'same_error_retries':subsequent,
                        'gross_followup_call_seconds':round(sum(x['seconds'] for x in subsequent),2)})
    return {'calls_sha256':hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
            'counts':counts,'transitions':changes}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--projected',type=Path,required=True);p.add_argument('captures',type=Path,nargs='+')
    a=p.parse_args();sys.path.insert(0,str(a.baseline.parent.resolve()))
    b=load(a.baseline,'before_g1'); n=load(a.projected,'after_g1')
    old,new=region(a.baseline),region(a.projected)
    print(json.dumps([replay(c,b,n,old,new) for c in a.captures],indent=2))
