"""Exact actual retained ledgers, paired lexical inventory + probe optimization, no inference or I/O effects."""
import argparse,hashlib,importlib.util,json,pathlib,sys,time
from collections import Counter
from contextlib import ExitStack
from unittest.mock import patch

p=argparse.ArgumentParser(description=__doc__)
for name in ('preview','before','canonical','prior','current','out'):
    p.add_argument('--'+name,type=pathlib.Path,required=True)
a=p.parse_args()
def blob(path):
    raw=path.read_bytes()
    return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
assert blob(a.before)=='8624f7337868d119427774e8820691cc9b7482b1'
assert blob(a.preview/'commercial_screen.py')=='d73318a9103ae6a92306a9f6ee0f5cfb7f11d8b9'
assert hashlib.sha256(a.current.read_bytes()).hexdigest()=='4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'
sys.path.insert(0,str(a.preview.resolve()))
import commercial_screen as new, investigation as inv, research_preflight as pre
import native_replay_input as replay, native_selection_clock as clock, market_sources
from reviewed_source_priority import fingerprint
spec=importlib.util.spec_from_file_location('prior_screen',a.before)
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
paths={'canonical':a.canonical,'prior':a.prior,'catalog':a.preview/'research-tick.json','envelope':a.preview/'integration_preflight/actual-c8-targeted-connector-leads.json'}
pins={'canonical':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc','prior':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295','catalog':'a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87','envelope':'5f165de5c5981a0afebb4fa33531b45b04a6b9a1dcee1af73c70f97f8a6cb167','merged':'d441e9426ddf3850eae5e028229be906720550a04ba2e8b99e64db54d5a98371'}
effective='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
class CountPattern:
    def __init__(self,p,c,key):self.p,self.c,self.key=p,c,key
    def search(self,*args,**kwargs):
        self.c[self.key]+=1
        return self.p.search(*args,**kwargs)

def paired(name,state,catalog=None):
    before=fingerprint(state);results=[];counts={}
    kw={'native_catalog':catalog,'native_only':True} if catalog is not None else {}
    for label,mod in [('before',old),('after',new),('after',new),('before',old)]:
        with patch.object(pre,'commercial_screen',mod),patch.object(inv,'commercial_screen',mod):
            t=time.perf_counter()
            plan=pre.prepare_plan(state,market_sources.catalogue(),**kw)
            elapsed=time.perf_counter()-t
        assert fingerprint(state)==before
        row={'version':label,'elapsed_s':round(elapsed,6),'plan_fingerprint':fingerprint(plan),
             'inventory_count':len(plan['commercial_screening']),'prepared_for_transport_count':len(plan['candidates']),
             'query_count':plan['query_count'],'native_task_ids':[r['task_id'] for r in plan.get('native_decisive_source_tasks',[])],
             'evidence_authority':plan['decision_evidence_readiness']}
        assert row['evidence_authority']=='NOT_VERIFIED'
        results.append(row);print(name,row,flush=True)
    assert len({r['plan_fingerprint'] for r in results})==1
    for label,mod in [('before',old),('after',new)]:
        c=Counter()
        with ExitStack() as stack:
            stack.enter_context(patch.object(pre,'commercial_screen',mod))
            stack.enter_context(patch.object(inv,'commercial_screen',mod))
            stack.enter_context(patch.object(mod,'_MATCH',{k:CountPattern(v,c,'lexical_pattern_searches') for k,v in mod._MATCH.items()}))
            stack.enter_context(patch.object(mod,'_QUERY_SPEC',{k:(CountPattern(v[0],c,'material_pattern_searches'),*v[1:]) for k,v in mod._QUERY_SPEC.items()}))
            att=stack.enter_context(patch.object(mod,'attention_signals',wraps=mod.attention_signals))
            checked=pre.prepare_plan(state,market_sources.catalogue(),**kw)
            c['full_attention_calls']=att.call_count
        assert fingerprint(checked)==results[0]['plan_fingerprint']
        counts[label]=dict(c)
    # Every candidate and dimension still gets the same independently
    # computed inventory row. Raw and compatible histories, explicit and
    # completed/not-completed probe cases must be exactly preserved.
    book=state['investigations'];contexts=0;material=0;held=0;attention_n=0
    for key,candidate in book['candidates'].items():
        c=dict(candidate,name=key);raw=book.get('dossiers',{}).get(key,[])
        assert old.assessment(c,raw)==new.assessment(c,raw)==plan['commercial_screening'][key]
        for history in (raw,inv.compatible_dossiers(candidate,raw)):
            assert old.attention_signals(c,history)==new.attention_signals(c,history)
            attention_n+=1
            done=inv.completed_search_keys(history)
            baseline=old.priority_probe(c,history,done)
            scenarios=[set(),done]
            if baseline:scenarios.append(done|{(baseline['kind'],baseline['phrase'].lower())})
            for d in scenarios:
                x=old.priority_probe(c,history,d);y=new.priority_probe(c,history,d)
                assert x==y,(key,x,y)
                contexts+=1;material+=x is not None;held+=x is None
    assert fingerprint(state)==before
    return dict(name=name,state_fingerprint=before,results=results,operations=counts,
                compared_inventory_rows=len(book['candidates']),compared_attention_contexts=attention_n,
                compared_probe_contexts=contexts,matching_material_probe_count=material,matching_no_probe_count=held)

with clock.at('2026-12-26T06:36:35Z'):
    data={k:path.read_bytes() for k,path in paths.items()}
    state,_=replay.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-8085062905',effective)
    assert fingerprint(state)==effective
    catalog=json.loads(data['catalog'])['sources']
    cases=[paired('actual_run22_effective_native',state,catalog),
           paired('actual_paid_51836815409',json.loads(data['prior'])),
           paired('actual_current_operating_62d5bc1',json.loads(a.current.read_bytes()))]
    a.out.write_text(json.dumps({'protocol':'g4_lexical_inventory_replay_v1','authority':'OFFLINE_ACTUAL_LEDGER_CPU_PLAN_PARITY_NOT_SOURCE_REVIEW_OR_QUALIFICATION','pins':pins,'current_ledger_sha256':hashlib.sha256(a.current.read_bytes()).hexdigest(),'cases':cases,'commercial_qualification':False,'rental_authorized':False},sort_keys=True,indent=2)+'\n')
