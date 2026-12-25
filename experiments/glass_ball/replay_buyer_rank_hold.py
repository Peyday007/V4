"""Replay actual chooser and CPU query routes without inference or ledger writes.
Usage: python replay_buyer_rank_hold.py LEDGER BEFORE_INV BEFORE_PREFLIGHT AFTER_GLASS_BALL OUTPUT
"""
import importlib.util, sys, json, hashlib, collections, pathlib
ledger_path,before_inv,before_pre,code,output=map(pathlib.Path,sys.argv[1:])
sys.path.insert(0,str(code.resolve()))
import investigation as new
import research_preflight as pre
spec=importlib.util.spec_from_file_location('inv_before',before_inv)
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
raw=ledger_path.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
def capture(module):
    state=json.loads(raw); seen={}
    def ask(step,prompt,payload,limit):
        seen.update(payload)
        return {'chosen':[]}
    chosen=module.choose(state,ask,30)
    return seen, chosen
a,ac=capture(old);b,bc=capture(new)
ar={r['name']:r for r in a['candidates']+a['settled']};br={r['name']:r for r in b['candidates']+b['settled']}
aelig={r['name'] for r in a['candidates']};belig={r['name'] for r in b['candidates']}
held=[n for n,r in br.items() if r.get('buyer_price_hold')]
keys=('best','worst','middle','ceiling_before_unknown_costs','orders_needed_per_customer')
num=lambda r:{k:(r.get('computed') or {}).get(k) for k in keys if isinstance((r.get('computed') or {}).get(k),(int,float))}
def query(r):return (r.get('decision_query') or {}).get('decision_target')
def phrase(r):return (r.get('decision_query') or {}).get('phrase')
changes=[{'candidate':n,'old_target':query(ar[n]),'new_target':query(br[n]),'old_query':phrase(ar[n]),'new_query':phrase(br[n]),'known_buyer_price_hold':n in held} for n in ar if phrase(ar[n])!=phrase(br[n])]
print('rows',len(ar),len(br),'eligible',len(aelig),len(belig),'removed',sorted(aelig-belig),'added',sorted(belig-aelig))
print('held',len(held),'numeric suppressed',sum(bool(num(ar[n])) and not num(br[n]) for n in held),'unheld numeric changes',[n for n in ar if n not in held and num(ar[n])!=num(br[n])])
print('changed queries',len(changes));print(*changes,sep='\n')
assert set(ar)==set(br)
assert not (aelig-belig)
assert all(not num(br[n]) for n in held)
assert all(num(ar[n])==num(br[n]) for n in ar if n not in held)
assert hashlib.sha256(ledger_path.read_bytes()).hexdigest()==hashlib.sha256(raw).hexdigest()
out={'schema':'g1-known-buyer-price-chooser-and-routing-replay-v1','before_commit':'3d60a03f2d3a3faf4ab41bb89395603b2f02ba96','raw_ledger_sha256':hashlib.sha256(raw).hexdigest(),'before_investigation_sha256':hashlib.sha256((before_inv).read_bytes()).hexdigest(),'after_investigation_sha256':hashlib.sha256((code/'investigation.py').read_bytes()).hexdigest(),'rows':len(ar),'eligible_before':len(aelig),'eligible_after':len(belig),'removed_eligible':sorted(aelig-belig),'added_eligible':sorted(belig-aelig),'held_rows':[{'candidate':n,'old_numeric_historical_inputs':num(ar[n]),'new_numeric_ranking_inputs':num(br[n]),'old_verdict':ar[n]['verdict'],'new_verdict':br[n]['verdict']} for n in held],'changed_query_rows':changes,'unchanged_unheld_numeric':sum(n not in held for n in ar),'chooser_stub_before':ac,'chooser_stub_after':bc,'no_model_call':True,'no_ledger_mutation':True,'qualification_created':False,'note':'Dry replay of both deterministic paths and a no-op chooser. Different reservations and routing are not measured commercial selection quality. Stored old numbers are historical invalid input receipts only.'}
# Compare CPU preparation using the exact previous module and old investigation.
spec=importlib.util.spec_from_file_location('pre_before',before_pre)
pre_old=importlib.util.module_from_spec(spec);spec.loader.exec_module(pre_old);pre_old.inv=old
old_pre=pre_old.prepare_plan(json.loads(raw));new_pre=pre.prepare_plan(json.loads(raw))
op={r['name']:r for r in old_pre['candidates']};np={r['name']:r for r in new_pre['candidates']}
assert not set(op)-set(np)
ph=[n for n,r in np.items() if r.get('buyer_price_hold')]
econom=lambda r:r['stored_economics_for_scheduling_only']
assert all(all(econom(np[n]).get(k) is None for k in ('middle','worst','turns_on')) for n in ph)
neworder=list(np);oldorder=list(op)
otherchanges=[n for n in op if n not in ph and econom(op[n])!=econom(np[n])]
out['cpu_preflight']={'before_count':len(op),'after_count':len(np),'removed':sorted(set(op)-set(np)),'added':sorted(set(np)-set(op)),'held_count':len(ph),'previous_positive_worst_now_held':[n for n in ph if n in op and (econom(op[n]).get('worst') or 0)>0],'other_changed_scheduling_economics':otherchanges,'held_schedule_comparison':[{'candidate':n,'old_rank_1based':oldorder.index(n)+1 if n in op else None,'new_rank_1based':neworder.index(n)+1,'old_numeric':{k:econom(op[n]).get(k) for k in ('middle','worst','turns_on')} if n in op else None,'new_numeric':{k:econom(np[n]).get(k) for k in ('middle','worst','turns_on')}} for n in ph]}
bbook=json.loads(raw)['investigations']
out['cpu_preflight']['other_changes_existing_scope_holds']={n:new.summary(n,bbook['candidates'][n],new.compatible_dossiers(bbook['candidates'][n],bbook['dossiers'].get(n,[]))).get('scope_hold') for n in otherchanges}
assert all(out['cpu_preflight']['other_changes_existing_scope_holds'].values())
print('CPU before/after',len(op),len(np),'held',len(ph),'positive worst suppressed',out['cpu_preflight']['previous_positive_worst_now_held'],'other changes',otherchanges)
output.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
