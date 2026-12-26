"""Exact actual ledger paired in-process direct request reuse; no network, model or source bodies."""
import argparse, hashlib, importlib.util, json, pathlib, sys, time
from unittest.mock import patch
p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--before',type=pathlib.Path,required=True)
p.add_argument('--receipts',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
root=a.preview.resolve();sys.path.insert(0,str(root))
import native_replay_input as replay, native_selection_clock as clock, market_sources, research_preflight as pre
import runtime, investigation as inv
from reviewed_source_priority import fingerprint
spec=importlib.util.spec_from_file_location('pre_before',a.before)
before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
paths={'canonical':a.receipts/'native-c8.json','prior':a.receipts/'public-research-state.json','catalog':root/'research-tick.json','envelope':root/'integration_preflight/actual-c8-targeted-connector-leads.json'}
pins={'canonical':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc','prior':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295','catalog':'a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87','envelope':'5f165de5c5981a0afebb4fa33531b45b04a6b9a1dcee1af73c70f97f8a6cb167','merged':'d441e9426ddf3850eae5e028229be906720550a04ba2e8b99e64db54d5a98371'}
effective='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
def digest(b):return hashlib.sha256(b).hexdigest()

def run(mod,state,cat,facts,native):
    with patch.object(inv,'prior_decision_query',wraps=inv.prior_decision_query) as queries, \
         patch.object(inv,'summary',wraps=inv.summary) as summaries, \
         patch.object(runtime,'mechanism_frontier',wraps=runtime.mechanism_frontier) as selector, \
         patch.object(runtime,'decisive_source_request',wraps=runtime.decisive_source_request) as requests, \
         patch.object(runtime,'catalog_with_discovered',wraps=runtime.catalog_with_discovered) as catalogs:
        then=time.perf_counter()
        plan=mod.prepare_plan(state,facts,native_catalog=cat,native_only=native)
        wall=time.perf_counter()-then
        metrics={'wall_seconds':round(wall,6),'prior_decision_query_calls':queries.call_count,
                 'summary_calls':summaries.call_count,'frontier_calls':selector.call_count,
                 'decisive_source_request_calls':requests.call_count,'catalog_with_discovered_calls':catalogs.call_count}
    return plan,metrics

with clock.at('2026-12-26T06:36:35Z'):
    data={k:path.read_bytes() for k,path in paths.items()}
    state,_=replay.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-8085062905',effective)
    cat=json.loads(data['catalog'])['sources'];facts=market_sources.catalogue()
    raw_current=(a.receipts/'native-current-62d5.json').read_bytes()
    assert digest(raw_current)=='4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'
    ledgers=[('run22_effective',state,effective),('paid_51836815409',json.loads(data['prior']),fingerprint(json.loads(data['prior']))),
             ('operating_62d5',json.loads(raw_current),fingerprint(json.loads(raw_current)))]
    rows=[]
    for label,ledger,sha in ledgers:
        for native,order in [(True,(before,pre)),(True,(pre,before)),(False,(before,pre))] if label=='run22_effective' else [(True,(pre,before)),(False,(before,pre))]:
            results={};plans={}
            for mod in order:
                side='before' if mod is before else 'after'
                plan,m=run(mod,ledger,cat,facts,native)
                assert fingerprint(ledger)==sha
                plans[side]=plan;results[side]=m
            old,new=plans['before'],plans['after']
            assert old==new,(label,native,fingerprint(old),fingerprint(new))
            assert len(new['commercial_screening'])==len(ledger['investigations']['candidates'])
            assert all(m['frontier_calls']==1 for m in results.values())
            if label=='run22_effective' and native:
                assert fingerprint(new)=='277a7f86cca390290fcf60f00fcf20b850409cb69699da42f55323b98f4fb4ee'
                assert [r['task_id'] for r in new['native_decisive_source_tasks']]==['9b802b282d8e420e20008e97','299234c16367a900214b941f']
                assert results['before']['decisive_source_request_calls']==4
                assert results['after']['decisive_source_request_calls']==2
                assert results['after']['catalog_with_discovered_calls']<results['before']['catalog_with_discovered_calls']
            for key in ('prior_decision_query_calls','summary_calls','frontier_calls'):
                assert results['before'][key]==results['after'][key]
            assert results['after']['decisive_source_request_calls']<=results['before']['decisive_source_request_calls']
            assert results['after']['catalog_with_discovered_calls']<=results['before']['catalog_with_discovered_calls']
            rows.append({'ledger':label,'ledger_fingerprint':sha,'native_only':native,'order':['before' if x is before else 'after' for x in order],
                         'complete_plan_fingerprint':fingerprint(new),'inventory_count':len(new['commercial_screening']),
                         'candidate_count':len(new['candidates']),'query_count':new['query_count'],
                         'native_task_ids':[r['task_id'] for r in new.get('native_decisive_source_tasks',[])],
                         'native_slot_holds':new.get('native_candidate_slot_holds',[]),'decision_ready':new['decision_evidence_ready_candidate_count'],**results})
    result={'authority':'EXACT_ACTUAL_LEDGER_OFFLINE_DIRECT_REQUEST_REUSE_NOT_COMMERCIAL_ADMISSION',
            'actual_run':51910002967,'effective_ledger':effective,'original_paid_ledger_sha256':pins['prior'],
            'operating_ledger_sha256':digest(raw_current),'comparisons':rows,
            'before_sha256':digest(a.before.read_bytes()),'after_sha256':digest((root/'research_preflight.py').read_bytes()),
            'paid_calls':0,'external_reads':0,'independent_qualification_proven':False}
a.out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(json.dumps(result,indent=2,sort_keys=True))
