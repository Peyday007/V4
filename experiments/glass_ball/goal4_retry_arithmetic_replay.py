"""Paired replay of actual paid patch packets; no retrieval/model calls."""
import copy, hashlib, importlib.util, json, sys
from pathlib import Path

def load(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def run(calls_path,ledger_path,recorded_path,projected_path):
    sys.path.insert(0,str(Path(projected_path).resolve().parent))
    old,new=load('recorded_inv',recorded_path),load('projected_inv',projected_path)
    calls=[json.loads(r) for r in Path(calls_path).read_text().splitlines()]
    state=json.loads(Path(ledger_path).read_text())['investigations']
    out=[]
    for n,r in enumerate(calls,1):
        q=r['input'];model=q.get('previous_model')
        if not isinstance(model,dict) or not isinstance(model.get('inputs'),list):continue
        names=[k for k,ds in state['dossiers'].items() if any(d.get('frame')==q['business'] for d in ds)]
        assert len(names)==1,(n,names)
        held=[]
        for f in q['new_findings']+q['retained_cited_findings']+q['other_retained_evidence']:
            if 'source_kind' in f:held.append(f);continue
            matches={json.dumps(z,sort_keys=True):z for d in state['dossiers'][names[0]] for z in d.get('findings',[])
                     if z.get('id')==f['id'] and all(z.get(k)==v for k,v in f.items())}
            assert len(matches)==1,(n,f['id'],len(matches))
            held.append(next(iter(matches.values())))
        standing=state['standing'] if q['economic_profile']=='home_service' else None
        # Independently recreate recorded-source arithmetic, using same
        # nonmutating normalization/expressions as recorded validate().
        def arithmetic(mod):
            m=copy.deepcopy(model)
            try:
                if standing:
                    m['direct_costs'],_=mod.normalize_automatic_charges(m.get('revenue'),m.get('direct_costs'))
                    m,_=mod.normalize_payroll_charge(m,held)
                else:
                    m['contribution']=f"({m['revenue']}) - ({m['direct_costs']})"
                return mod.compute(m,held,standing=standing),None
            except (ValueError,TypeError,KeyError,AttributeError,SyntaxError,OverflowError,RecursionError) as e:
                return None,str(e)[:500]
        prior=q.get('previous_result');actual,err=arithmetic(old)
        current,error=arithmetic(new)
        original=digest([model,held,prior])
        ctx=new.patch_arithmetic_context(model,held,standing)
        assert ctx['result']==current and ctx['arithmetic_error']==error,(n,error,ctx)
        assert digest([model,held,prior])==original
        # Compact changed inputs; include known-to-unknown and refusal.
        a=prior.get('known',{}) if isinstance(prior,dict) else {}
        b=actual.get('known',{}) if isinstance(actual,dict) else {}
        changed={k:{'recorded_previous':a.get(k),'recorded_base':b.get(k)}
                 for k in sorted(set(a)|set(b)) if a.get(k)!=b.get(k)}
        out.append({'call':n,'candidate':names[0],'recorded_seconds':r['seconds'],
                    'recorded_validation_error':q.get('validation_error'),
                    'recorded_previous_result_present':prior is not None,
                    'recorded_previous_result_equals_exact_base_arithmetic':prior==actual and err is None,
                    'recorded_previous_result_differs_nonnull':prior is not None and prior!=actual,
                    'recorded_exact_base_refusal':err,'recorded_known_range_differences':changed,
                    'projected_arithmetic_refusal':error,
                    'projected_unknown':current.get('unknown',[]) if current else None,
                    'projected_dropped':current.get('dropped',{}) if current else None,
                    'projected_result_sha256':digest(current),
                    'recorded_base_result_sha256':digest(actual),
                    'recorded_previous_result_sha256':digest(prior)})
    assert len(out)==87,len(out)
    case=next(x for x in out if x['call']==140)
    assert case['recorded_known_range_differences']['revenue_range']=={'recorded_previous':[4800.0,10000.0],'recorded_base':None},case
    assert 'revenue_range' in case['projected_unknown']
    return {'authority':'ACTUAL_CAPTURED_PATCH_ARITHMETIC_CONTEXT_NOT_COMMERCIAL_PROOF',
            'calls_sha256':hashlib.sha256(Path(calls_path).read_bytes()).hexdigest(),
            'ledger_sha256':hashlib.sha256(Path(ledger_path).read_bytes()).hexdigest(),
            'recorded_source_sha256':hashlib.sha256(Path(recorded_path).read_bytes()).hexdigest(),
            'projected_source_sha256':hashlib.sha256(Path(projected_path).read_bytes()).hexdigest(),
            'patch_packets':len(out),'nonnull_stale_context_count':sum(x['recorded_previous_result_differs_nonnull'] for x in out),
            'actual_live_seconds_saved':None,'actual_qualification':False,'cases':out}
if __name__=='__main__':print(json.dumps(run(*sys.argv[1:]),sort_keys=True,indent=2))
