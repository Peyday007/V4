"""Replay two retained paid-run receipts without external calls. Requires exact G4 replay helper files and parent investigation snapshot."""
import argparse,importlib.util,sys,ast,copy,json,hashlib,collections
from pathlib import Path
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--baseline',type=Path,required=True)
parser.add_argument('--evidence-helper',type=Path,required=True)
parser.add_argument('--dispatch-helper',type=Path,required=True)
parser.add_argument('captures',type=Path,nargs='+')
args=parser.parse_args()
sys.path.insert(0,str(Path(__file__).resolve().parent))
current=Path(__file__).with_name('investigation.py')
def load(p,n):
    s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
r=load(args.evidence_helper,'evidence_replay')
before=load(args.baseline,'before')
after=load(current,'after')
dispatch=load(args.dispatch_helper,'dispatch')
from goal4_focus_dispatch import FocusDispatch
from paid_workload import workload_decision

def patch_region(p):
    tree=ast.parse(Path(p).read_text())
    blocks=[n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and ast.unparse(n.test)=="isinstance(patch_base, dict) and isinstance(patch_base.get('inputs'), list)"]
    assert len(blocks)==1
    body=blocks[0].body
    start=next(i+1 for i,n in enumerate(body) if isinstance(n,ast.Assign) and ast.unparse(n.targets[0])=='delta' and 'ask(' in ast.unparse(n.value))
    return compile(ast.Module(body=body[start:],type_ignores=[]),str(p),'exec')

def validate(mod,region,data,delta,findings,standing):
    work={'patch_representation_repairs':[],'patch_errors':0}
    scope=dict(vars(mod),patch_base=copy.deepcopy(data['previous_model']),delta=copy.deepcopy(delta),
           result=data.get('previous_result'),standing=standing,objections=data.get('correct_these'),
           findings=findings,dossier={'frame':data['business']},work=work)
    try:
        exec(region,scope)
        m=scope['answer']
        source=Path(mod.__file__).read_text()
        nested=[n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.FunctionDef) and n.name=='validate']
        assert len(nested)==1
        scope.update(general=standing is None)
        exec(compile(ast.Module(body=nested,type_ignores=[]),mod.__file__,'exec'),scope)
        got=scope['validate'](m)
        return {'state':'ARITHMETIC_VALIDATED_ONLY','model':m,'result':got,'repairs':sorted(k for k,v in work.items() if v)}
    except (ValueError,TypeError,AttributeError,KeyError,SyntaxError) as e:
        return {'state':'REFUSED','reason':str(e),'repairs':sorted(k for k,v in work.items() if v)}
base=patch_region(args.baseline);new=patch_region(current)
out=[]
for path in args.captures:
    summ,names,rows,reviewed,results=dispatch.capture(path)
    cohort=FocusDispatch(names,rows,reviewed); ready=[n for n in cohort.order if cohort.ids[n]]
    q=cohort.receipt(ready,[x for x in results if x['name'] in ready],stop='NEEDS_SOURCE_REVIEW' if len(ready)<len(names) else 'ALL_DISPATCHED')
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    held=r.index_findings(book);counts=collections.Counter();changes=[]
    for line,call in enumerate(map(json.loads,(path/'calls.jsonl').read_text().splitlines()),1):
        d=call['input']
        if 'previous_model' not in d:continue
        try: raw=json.loads(call['content']); evidence=r.captured_findings(d,held,True)
        except (ValueError,KeyError,TypeError):counts['unreplayable']+=1;continue
        standing=book['standing'] if d['economic_profile']=='home_service' else None
        b=validate(before,base,d,raw,evidence,standing); a=validate(after,new,d,raw,evidence,standing)
        counts[b['state']+' -> '+a['state']]+=1
        if b!=a:
            changes.append({'line':line,'before':b['state'],'after':a['state'],'before_reason':b.get('reason'),'after_reason':a.get('reason'),
                'after_repairs':a['repairs'],'unknown':(a.get('result') or {}).get('unknown'),
                'buyer_price_unverified': bool(a.get('model') and after.anothers_price(a['model'],list(evidence.values()),d['business']['customer']))})
    out.append({'run_id':reviewed.rows[0][2].get('run_id',json.loads((path/'independent-preflight-summary.json').read_text())['run_context']['GITHUB_RUN_ID']),
      'calls_sha256':hashlib.sha256((path/'calls.jsonl').read_bytes()).hexdigest(),'ledger_sha256':hashlib.sha256((path/'public-research-state.json').read_bytes()).hexdigest(),
      'dispatch':{k:q[k] for k in ['planned_count','ready_count','dispatched_count','not_dispatched_count']},
      'withheld_for_free_review':[x['name'] for x in q['items'] if x['status']=='NOT_DISPATCHED'],
      'workload':workload_decision(len(ready),len(names),90),'patch_replay_counts':counts,'changed_patch_diagnostics':changes})
print(json.dumps(out,indent=2))
