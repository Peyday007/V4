"""Offline paired exact Run22 input; controlled future selection, no source fetch."""
import argparse, copy, hashlib, importlib.util, json, pathlib, sys
from unittest.mock import patch

p=argparse.ArgumentParser()
p.add_argument('--preview',type=pathlib.Path,required=True)
p.add_argument('--before',type=pathlib.Path,required=True)
p.add_argument('--receipts',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
root=a.preview.resolve();sys.path.insert(0,str(root))
import native_replay_input as replay, native_selection_clock as clock, market_sources, research_preflight as pre
import native_direct_preflight as ndp, native_transport_replay as nt, runtime, research_policy
from reviewed_source_priority import fingerprint
spec=importlib.util.spec_from_file_location('pre_before',a.before)
before=importlib.util.module_from_spec(spec);spec.loader.exec_module(before)
paths={'canonical':a.receipts/'native-c8.json','prior':a.receipts/'public-research-state.json','catalog':root/'research-tick.json','envelope':root/'integration_preflight/actual-c8-targeted-connector-leads.json'}
pins={'canonical':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc','prior':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295','catalog':'a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87','envelope':'5f165de5c5981a0afebb4fa33531b45b04a6b9a1dcee1af73c70f97f8a6cb167','merged':'d441e9426ddf3850eae5e028229be906720550a04ba2e8b99e64db54d5a98371'}
effective='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
class Offline:
    errors=[]
    def __init__(self):self.reads=[]
    def search(self,q):raise AssertionError('network/search forbidden')
    def read(self,h,parse):
        self.reads.append(h['url'])
        raise OSError('CONTROLLED unavailable body; not an observed provider error')
with clock.at('2026-12-26T06:36:35Z'):
    data={k:path.read_bytes() for k,path in paths.items()}
    state,_=replay.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-8085062905',effective)
    cat=json.loads(data['catalog'])['sources'];facts=market_sources.catalogue()
    observed=before.prepare_plan(state,facts,native_catalog=cat,native_only=True)
    revised=pre.prepare_plan(state,facts,native_catalog=cat,native_only=True)
    assert observed==revised and len(observed['native_decisive_source_tasks'])==2
    assert fingerprint(observed)=='277a7f86cca390290fcf60f00fcf20b850409cb69699da42f55323b98f4fb4ee'
    saved={};original=research_policy.select
    def capture(*args,**kw):
        result=original(*args,**kw);saved['ranked']=result[1];return result
    with patch.object(research_policy,'select',side_effect=capture):
        _,f=runtime.mechanism_frontier(state,cat,autonomous=True)
    ranked=saved['ranked']; ready=[t for t in ranked if ndp.retained_direct_task(state,t,cat,constraint_context=True)]
    assert len(ready)==3 and len(ranked)==12
    direct=[ndp.retained_direct_task(state,t,cat,constraint_context=True) for t in ready]
    failed=dict(nt._identity(state,ready[0],direct[0]),body_sha256=None,status='RETRYABLE_TRANSPORT_ERROR')
    # NOT a protected receipt: controlled next-selection test from public failure count/real scope.
    controlled=copy.deepcopy(state);controlled[nt.HISTORY]={'CONTROLLED_DIAGNOSTIC_ONLY':{}}
    with patch.object(nt,'_latest_retry_rows',return_value=[failed]):
        _,next_f=runtime.mechanism_frontier(controlled,cat,autonomous=True)
        next_plan=pre.prepare_plan(controlled,facts,native_catalog=cat,native_only=True)
    assert len(next_plan['native_decisive_source_tasks'])==1
    # Existing source contract is candidate keyed. Force the two real eligible
    # event tasks into one controlled frontier, with no actual new outcome.
    rows=[]
    for selection in [ready[1:],list(reversed(ready[1:]))]:
        assert len(selection)==2 and len({x['model'] for x in selection})==1
        out={}
        for label,mod in [('before',before),('after',pre)]:
            with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':selection})):
                plan=mod.prepare_plan(state,facts,native_catalog=cat,native_only=True)
                offline=Offline();bundle=mod.collect(plan,offline,str,max_queries=2,max_anchors=0)
                error=None;rec=None
                try:
                    with patch.object(pre,'prepare_plan',wraps=mod.prepare_plan):
                        rec=nt.export(state,cat,bundle)
                except ValueError as e:error=str(e)
            out[label]={'declared_task_ids':[r['task_id'] for r in plan['native_decisive_source_tasks']],
                        'candidate_rows':len(plan['candidates']),'planned_queries':plan['query_count'],
                        'attempted_urls':offline.reads,'outcome_ids':[r['task_id'] for r in bundle['native_direct_transport_outcomes']],
                        'slot_holds':plan.get('native_candidate_slot_holds',[]),'export_error':error,
                        'export_records':[r['task_id'] for r in rec['records']] if rec else [],
                        'decision_ready':bundle['decision_evidence_ready_candidate_count']}
        assert out['before']['export_error']=='missing or duplicate direct transport outcomes'
        assert out['after']['export_error'] is None and out['after']['candidate_rows']==1
        assert out['after']['export_records']==[selection[0]['decision_id']]
        assert out['after']['slot_holds'][0]['task_id']==selection[1]['decision_id']
        assert out['after']['attempted_urls']==[selection[0]['root']]
        assert out['after']['decision_ready'] is None
        rows.append(out)
    assert fingerprint(state)==effective
    result={'authority':'OFFLINE_ACTUAL_INPUT_CONTROLLED_ROUTING_NOT_NEW_SOURCE_OR_AUTHENTICATED_REVIEW',
            'actual_run':51910002967,'effective_ledger':effective,'original_plan':fingerprint(observed),
            'original_plan_unchanged':True,'inventory':len(observed['commercial_screening']),
            'global_ranked_actions':len(ranked),'exact_direct_candidates':len({t['model'] for t in ready}),
            'exact_direct_task_ids':[t['decision_id'] for t in ready],
            'controlled_single_failure_next_global_ids':[t['decision_id'] for t in next_f['selected']],
            'controlled_single_failure_native_ids':[r['task_id'] for r in next_plan['native_decisive_source_tasks']],
            'controlled_same_candidate_cases':rows,'paid_ready':0,'commercial_qualification':False,
            'before_source_sha256':hashlib.sha256(a.before.read_bytes()).hexdigest(),
            'after_source_sha256':hashlib.sha256((root/'research_preflight.py').read_bytes()).hexdigest()}
    a.out.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print(json.dumps(result,sort_keys=True,indent=2))
