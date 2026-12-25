"""Paired replay of real captured patch prompts and unchanged model outputs.
No inference, source reads, qualification or estimated savings.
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
from goal4_bundled_cost_replay import region


def parts(path):
    tree=ast.parse(path.read_text())
    validators=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='validate']
    routes=[n for n in ast.walk(tree) if isinstance(n,ast.If) and
            ast.unparse(n.test)=="error and error.startswith('invalid or repeated input ')"]
    assert len(validators)==1 and len(routes)<=1
    compile_nodes=lambda nodes:compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec')
    return region(path),compile_nodes(validators),compile_nodes(routes)


def route(mod,code,data,standing):
    ns=dict(vars(mod),data=copy.deepcopy(data),patch_base=data['previous_model'],
            error=data.get('validation_error'),standing=standing)
    exec(code,ns)
    return ns['data']


def validate(mod,codes,delta,data,held,standing):
    try:
        delta=copy.deepcopy(delta); base=copy.deepcopy(data['previous_model'])
        objections=copy.deepcopy(data.get('correct_these'))
        if standing and objections:
            delta,_=mod.preserve_challenged_price_proxy(base,delta,objections,list(held.values()),data['business']['customer'])
        delta,_=mod.normalize_home_service_patch(base,delta,standing)
        ns=dict(vars(mod),patch_base=base,delta=delta,standing=standing,objections=objections,
                findings=held,dossier={'frame':data['business']},error=data.get('validation_error'),
                work={},general=data.get('economic_profile')=='transaction_specific')
        exec(codes[0],ns);exec(codes[1],ns)
        answer=ns['answer']; result=ns['validate'](answer)
        return ['accepted',answer,result]
    except (ValueError,TypeError,AttributeError,KeyError,SyntaxError) as exc:
        return ['refused',str(exc)]


def replay(path,before,after,bc,ac):
    calls=[json.loads(l) for l in (path/'calls.jsonl').read_text().splitlines()]
    ledger=json.loads((path/'public-research-state.json').read_text())['investigations']
    index=index_findings(ledger); counts=Counter(); changes=[]; failures=[]
    for line,c in enumerate(calls,1):
        d=c['input']
        if 'previous_model' not in d:continue
        counts['captured_patches']+=1
        standing=ledger['standing'] if d.get('economic_profile')=='home_service' else None
        b=route(before,bc[2],d,standing); a=route(after,ac[2],d,standing)
        assert b==d and all(a[k]==v for k,v in b.items())
        if a!=b:
            changes.append({'line':line,'seconds':c['seconds'],'old_error':d['validation_error'],
                            'diagnostics':a['cpu_input_schema_errors']})
        try:delta=json.loads(c['content'])
        except (ValueError,TypeError):
            counts['malformed_output']+=1;continue
        try:held=captured_findings(d,index,True)
        except KeyError:
            counts['unreplayable_evidence']+=1;continue
        old=validate(before,bc,delta,b,held,standing);new=validate(after,ac,delta,a,held,standing)
        assert old==new,(line,old,new)
        counts[old[0]+'_unchanged']+=1
        if old[0]=='refused' and 'invalid or repeated input' in old[1]:
            failures.append({'line':line,'seconds':c['seconds'],'unchanged_refusal':old[1],
                             'reply_sha256':hashlib.sha256(c['content'].encode()).hexdigest()})
    return {'calls_sha256':hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
            'counts':dict(counts),'changed_packets':changes,'actual_unchanged_schema_refusals':failures}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True);p.add_argument('--projected',type=Path,required=True)
    p.add_argument('captures',type=Path,nargs='+');args=p.parse_args()
    sys.path.insert(0,str(args.baseline.parent.resolve()))
    before=load(args.baseline,'before_g1');after=load(args.projected,'after_g1')
    print(json.dumps([replay(c,before,after,parts(args.baseline),parts(args.projected)) for c in args.captures],indent=2))
