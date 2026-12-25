"""Exact candidate source reconstruction from retained artifacts; no calls."""
import copy,hashlib,importlib.util,json,sys
from pathlib import Path
def load(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(calls_path,ledger_path,before,after):
    sys.path.insert(0,str(Path(after).resolve().parent))
    old,new=load('cap_before',before),load('cap_after',after)
    calls=[json.loads(r) for r in Path(calls_path).read_text().splitlines()]
    state=json.loads(Path(ledger_path).read_text())['investigations']; dossiers=state['dossiers']
    out=[]
    for n,r in enumerate(calls,1):
        q=r['input'];m=q.get('previous_model',{})
        if len(m.get('inputs',[]))<=14:continue
        name=[k for k,ds in dossiers.items() if any(d.get('frame')==q['business'] for d in ds)]
        assert len(name)==1,(n,name)
        rows=q['new_findings']+q['retained_cited_findings']+q['other_retained_evidence']
        held=[]
        for f in rows:
            if 'source_kind' in f:held.append(f);continue
            matched={json.dumps(z,sort_keys=True):z for d in dossiers[name[0]] for z in d.get('findings',[])
                     if z.get('id')==f['id'] and all(z.get(k)==v for k,v in f.items())}
            assert len(matched)==1,(n,f['id'],len(matched))
            held.append(next(iter(matched.values())))
        use_standing=q.get('economic_profile')=='home_service'
        def calc(mod):
            model=copy.deepcopy(m)
            try:
                if use_standing:
                    return {'result':mod.compute(model,held,standing=state['standing'])}
                model,_=mod.normalize_general_coverage_shape(model,held)
                if error:=mod.uncovered_general(model,held):raise ValueError(error)
                model['contribution']=f"({model['revenue']}) - ({model['direct_costs']})"
                return {'result':mod.compute(model,held)}
            except (ValueError,TypeError,KeyError,AttributeError) as e:return {'refused':str(e)}
        a,b=calc(old),calc(new)
        if use_standing:assert a==b,(n,a,b)
        if n in (93,164):
            assert a=={'refused':'give 2 to 14 inputs'} and b['result']['best'] is None and b['result']['worst'] is None
        retry=json.loads(r['content'])
        out.append({'call':n,'candidate':name[0],'input_count':len(m['inputs']),'held_source_count':len(held),
                    'before':a,'after':b,'actual_retry_removed_inputs':retry.get('input_remove',[]),
                    'recorded_call_seconds':r['seconds']})
    assert [x['call'] for x in out]==[32,44,93,161,164]
    return {'authority':'ACTUAL_CAPTURED_INPUT_CAP_ARITHMETIC_NOT_QUALIFICATION','calls_sha256':h(calls_path),
            'ledger_sha256':h(ledger_path),'before_sha256':h(before),'after_sha256':h(after),'cases':out,
            'actual_live_seconds_saved':None,'actual_qualification':False}
if __name__=='__main__':print(json.dumps(run(*sys.argv[1:]),sort_keys=True,indent=2))
