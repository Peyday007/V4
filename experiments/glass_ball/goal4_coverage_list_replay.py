"""Recorded home-service correction bases, unchanged coverage gate."""
import copy,hashlib,importlib.util,json,sys
from pathlib import Path

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def run(calls,before,after):
    sys.path.insert(0,str(Path(after).resolve().parent))
    old,new=load('before_coverage',before),load('after_coverage',after)
    rows=[]
    for i,line in enumerate(Path(calls).read_text().splitlines(),1):
        r=json.loads(line);p=r['input'];m=p.get('previous_model')
        if p.get('economic_profile')!='home_service' or not isinstance(m,dict):continue
        clone=copy.deepcopy(m)
        def classify(mod):
            try:return {'error':mod.uncovered(m,{})}
            except (ValueError,TypeError,KeyError,AttributeError,SyntaxError) as e:return {'exception':str(e)}
        a,b=classify(old),classify(new)
        assert a==b,(i,a,b)  # preserve even text-based downstream guards
        notes=new.coverage_list_diagnostics(m)
        assert clone==m
        rows.append({'call':i,'unchanged_refusal':a,'diagnostics':notes,'seconds':r['seconds'],'changed':bool(notes)})
    changes=[x for x in rows if x['changed']]
    assert {62,95,146,207,208} <= {x['call'] for x in changes},changes
    assert len(rows)>20
    return {'authority':'ACTUAL_CAPTURED_COVERAGE_SHAPE_DIAGNOSTIC_NOT_COST_PROOF',
            'calls_sha256':hashlib.sha256(Path(calls).read_bytes()).hexdigest(),
            'cases':len(rows),'changed':len(changes),'changed_calls':[x['call'] for x in changes],
            'sum_affected_call_seconds':round(sum(x['seconds'] for x in changes),2),
            'qualification_changed':False,'measured_live_seconds_saved':None,'rows':rows}
if __name__=='__main__':print(json.dumps(run(*sys.argv[1:]),indent=2,sort_keys=True))
