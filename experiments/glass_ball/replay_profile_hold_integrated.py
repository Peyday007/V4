"""Compare exact current base to narrow profile-hold patch on the original paid ledger."""
from pathlib import Path
import copy,hashlib,importlib.util,json,subprocess,sys
base='b945c79c6eb8fd3c61af2cde7736ed58b532f3f4'
here=Path(__file__).parent
old_path=Path(sys.argv[1])
new_path=Path(sys.argv[2]).resolve()
old_blobs={'investigation.py':'0ae84749f3630247f65ded55e04164eca63c9a78','qualification.py':'6a657681cb401424fbe70f67a2f75f4db7484254','research_preflight.py':'ee7feca20d8ddc56835c7b140ba7852fc672504b'}
for f,git_sha in old_blobs.items():
    assert subprocess.check_output(['git','hash-object',str(old_path/f)],text=True).strip()==git_sha
sys.path.insert(0,str(new_path))
import investigation as new, research_preflight as new_pre, qualification as new_qual
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod)
    return mod
old=load('profile_base_investigation',old_path/'investigation.py')
old_pre=load('profile_base_preflight',old_path/'research_preflight.py');old_pre.inv=old
old_qual=load('profile_base_qualification',old_path/'qualification.py');old_qual.inv=old
receipts=Path(sys.argv[3])
ledger=receipts/'public-research-state.json'
def sha(data):return hashlib.sha256(data).hexdigest()
before_state=ledger.read_bytes(); digest=sha(before_state)
assert digest=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
state=json.loads(before_state); book=state['investigations']
dispatch=json.loads((receipts/'focus-dispatch.json').read_text())
models=json.loads((receipts/'investigations.json').read_text())
completed={r['name']:r for r in dispatch['items'] if r['status']=='COMPLETED'}
assert len(completed)==len(models)==29 and set(completed)=={r['name'] for r in models}
for r in models:
    d=book['dossiers'][r['name']][-1]
    for k in ('verdict','reason','result','stressed'):
        assert r[k]==d.get(k), (r['name'],k)
    assert d['verdict']==completed[r['name']]['verdict']=='OPEN'
def captures(mod):
    box={}
    def ask(step,instruction,packet,tokens):
        assert step=='choose'
        box.update(packet); return {}
    mod.choose(copy.deepcopy(state),ask,8)
    return box
old_c,new_c=captures(old),captures(new)
oelig,nelig={r['name'] for r in old_c['candidates']},{r['name'] for r in new_c['candidates']}
assert oelig==nelig
old_plan=old_pre.prepare_plan(state);new_plan=new_pre.prepare_plan(state)
op,np={r['name']:r for r in old_plan['candidates']},{r['name']:r for r in new_plan['candidates']}
assert set(op)==set(np)
a,b={},{}
for n,c in book['candidates'].items():
    ds=new.compatible_dossiers(c,book['dossiers'].get(n,[]))
    a[n]=old.summary(n,c,ds,source_history=book['dossiers'].get(n,[]));b[n]=new.summary(n,c,ds,source_history=book['dossiers'].get(n,[]))
affected=[n for n,r in b.items() if r.get('automatic_cost_profile_hold')]
assert set(affected)=={'business_license_renewal_assistance','restaurant_hood_cleaning_coordination','septic_system_inspection_coordination','grease_trap_quarterly_cleaning'}
assert set(affected)<=set(completed)
assert all(a[n]==b[n] for n in a if n not in affected)
rows=[]
for n in affected:
    d=book['dossiers'][n][-1];m=d['model'];r=d.get('result') or {};assert d['verdict']=='OPEN'
    row={'candidate':n,'stored_verdict':d['verdict'],'operator_frame':d['frame'],'dossier_version':d['version'],'economic_profile':d.get('economic_profile'),'revenue_expression':m['revenue'],'direct_costs_expression':m['direct_costs'],'retained_numeric_overheads':r.get('overheads'),'direct_costs_inputs':{i['name']:{k:i.get(k) for k in ('role','low','high','finding_ids')} for i in m['inputs']},'before':a[n]['computed'],'after':b[n]['computed'],'hold':b[n]['automatic_cost_profile_hold'],'chooser_eligible_before':n in oelig,'chooser_eligible_after':n in nelig,'cpu_eligible_before':n in op,'cpu_eligible_after':n in np,'cpu_before':op.get(n,{}).get('stored_economics_for_scheduling_only'),'cpu_after':np.get(n,{}).get('stored_economics_for_scheduling_only'),'queries_before':op.get(n,{}).get('queries'),'queries_after':np.get(n,{}).get('queries'),'new_finding_count':len(d['findings'])}
    assert all(row['after'].get(k) is None for k in ('best','middle','worst','turns_on','ceiling_before_unknown_costs'))
    assert row['before'].get('unknown')==row['after'].get('unknown') and row['before'].get('assumed')==row['after'].get('assumed')
    assert row['queries_before']==row['queries_after']
    rows.append(row)
assert len(old_qual.review_packets(state))==len(new_qual.review_packets(state))==0
assert ledger.read_bytes()==before_state and state==json.loads(before_state)
result={'base_sha':base,'verified_old_git_blobs':old_blobs,'ledger_sha256':digest,'ledger_unchanged':True,'exact_model_decisions_matched':len(models),'all_final_open':True,'candidate_count':len(book['candidates']),'summary_untouched_count':len(a)-len(affected),'scope_holds':len(affected),'known_unsupported_numeric_result_holds':sum(bool(r['retained_numeric_overheads']) for r in rows),'chooser_eligible_before':len(oelig),'chooser_eligible_after':len(nelig),'cpu_eligible_before':len(op),'cpu_eligible_after':len(np),'independent_review_packets_before':0,'independent_review_packets_after':0,'authority':'READ_ONLY_ORIGINAL_LEDGER_REPLAY_NOT_QUALIFICATION_OR_PROOF_OF_ALTERNATE_ECONOMICS','rows':rows}
out=Path(sys.argv[4]);out.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
print({k:v for k,v in result.items() if k not in ('rows','verified_old_git_blobs')})
print(out,sha(out.read_bytes()))
