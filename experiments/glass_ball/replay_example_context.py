"""Read-only actual candidate replay. No model calls, no commercial qualification."""
import hashlib, importlib.util, json, pathlib, sys
ledger, before, before_pre, code, output=map(pathlib.Path,sys.argv[1:])
sys.path.insert(0,str(code.resolve()))
import investigation as new
import research_preflight as pre
spec=importlib.util.spec_from_file_location('inv_before',before)
old=importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
raw=ledger.read_bytes()
digest=hashlib.sha256(raw).hexdigest()
assert digest=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
state=json.loads(raw); book=state['investigations']
examples={}
for n,ds in book['dossiers'].items():
    for d in ds:
        for f in d.get('findings',[]):
            if new.financial_model_example(f):
                examples[n,f['id']]={'candidate':n,'finding_id':f['id'],'url':f['url'],'recorded_basis':f['basis'],'old_demand_lexical':old.actual_demand(f),'new_demand_lexical':new.actual_demand(f),'quote_sha256':hashlib.sha256(f['quote'].encode()).hexdigest()}
assert len(examples)==15
assert sum(x['old_demand_lexical'] and not x['new_demand_lexical'] for x in examples.values())==3
assert not any(x['new_demand_lexical'] for x in examples.values())
def capture(mod):
    seen={}
    def ask(step,prompt,payload,limit):
        seen.update(payload); return {'chosen':[]}
    mod.choose(json.loads(raw),ask,30)
    return {r['name']:r for r in seen['candidates']+seen['settled']}, {r['name'] for r in seen['candidates']}
a,ae=capture(old); b,be=capture(new)
assert ae==be and set(a)==set(b)
pspec=importlib.util.spec_from_file_location('pre_before',before_pre)
oldpre=importlib.util.module_from_spec(pspec);pspec.loader.exec_module(oldpre);oldpre.inv=old
def cpu(mod):
    return {r['name']:r for r in mod.prepare_plan(json.loads(raw))['candidates']}
n='regulatory_compliance_documentation_verification'
def view(row):
    r=row.get('computed') or {}
    return {'best':r.get('best'),'middle':r.get('middle'),'worst':r.get('worst'),'partial_ceiling':r.get('ceiling_before_unknown_costs'),'scope_hold':row.get('scope_hold'),'target':(row.get('decision_query') or {}).get('decision_target'),'verdict':row.get('verdict')}
def exact_summary(mod):
    ds=mod.compatible_dossiers(book['candidates'][n],book['dossiers'][n])
    kw={'source_history':book['dossiers'][n]} if mod is new else {}
    row=mod.summary(n,book['candidates'][n],ds,**kw)
    row['decision_query']=mod.prior_decision_query(dict(book['candidates'][n],name=n),ds,**kw)
    return view(row)
sa,sb=exact_summary(old),exact_summary(new)
print('actual chooser:',view(a[n]),view(b[n]),'actual summary:',sa,sb,flush=True)
assert sa['best'] is not None and sb['best'] is None and sb['target']=='revenue_rate'
p,q=cpu(oldpre),cpu(pre)
assert set(p)==set(q)
changed=[{'candidate':i,'before':view(a[i]),'after':view(b[i])} for i in a if view(a[i])!=view(b[i])]
def econ(r):return r['stored_economics_for_scheduling_only']
out={'schema':'g1-financial-model-example-provenance-replay-v1','base_commit':'c2864ebdb6a434e84aa09294233f1b8e2df8ce44','ledger_sha256':digest,'before_inv_sha256':hashlib.sha256(before.read_bytes()).hexdigest(),'after_inv_sha256':hashlib.sha256((code/'investigation.py').read_bytes()).hexdigest(),'candidate_records':len(book['candidates']),'example_findings':list(examples.values()),'chooser_rows':len(a),'chooser_eligible_before_after':[len(ae),len(be)],'changed_visible_ranking_or_route':changed,'regulatory_exact_summary_before_after':[sa,sb],'cpu_eligible_before_after':[len(p),len(q)],'changed_cpu_economics':[{'candidate':i,'before':econ(p[i]),'after':econ(q[i])} for i in p if econ(p[i])!=econ(q[i])],'new_qualification':False,'ledger_mutated':False,'no_model_call':True}
assert hashlib.sha256(ledger.read_bytes()).hexdigest()==digest
output.write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k!='example_findings'},indent=2))
