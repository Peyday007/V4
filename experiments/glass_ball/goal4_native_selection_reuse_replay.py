"""Paired exact starting-ledger replay; artificial body-less transport controls."""
import argparse,hashlib,importlib.util,json,pathlib,sys,time
from unittest.mock import patch
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--preview',type=pathlib.Path,required=True,help='exact G1 preview glass_ball with handoff patch applied')
p.add_argument('--before',type=pathlib.Path,required=True,help='exact original native_transport_replay.py')
p.add_argument('--canonical',type=pathlib.Path,required=True)
p.add_argument('--prior',type=pathlib.Path,required=True)
p.add_argument('--out',type=pathlib.Path,required=True)
a=p.parse_args()
def blob(path):
 raw=path.read_bytes()
 return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
if blob(a.before)!='f3483872929f6bf82e88e01a8d3cd0255ebc8701' or blob(a.preview/'native_transport_replay.py')!='a8410592f8a40d1f8b5c9a9234dab1e557b246cd':
 raise ValueError('wrong exact before or after source')
sys.path.insert(0,str(a.preview.resolve()))
import native_transport_replay as new, native_replay_input as replay, native_selection_clock as clock
import runtime,research_preflight as pre
from reviewed_source_priority import fingerprint
from pathlib import Path
paths={'canonical':a.canonical,'prior':a.prior,'catalog':a.preview/'research-tick.json','envelope':a.preview/'integration_preflight/actual-c8-targeted-connector-leads.json'}
pins={'canonical':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc','prior':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295','catalog':'a2b13e227720cdb0a1d18f3c4a21cd518e621d0fe17f70e6ae2565332a490c87','envelope':'5f165de5c5981a0afebb4fa33531b45b04a6b9a1dcee1af73c70f97f8a6cb167','merged':'d441e9426ddf3850eae5e028229be906720550a04ba2e8b99e64db54d5a98371'}
effective='8c30ec3573e16aca5205cf7759ca48d0bce9eaab2bc0800151a9cea8ec410228'
spec=importlib.util.spec_from_file_location('old_transport',a.before)
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
with clock.at('2026-12-26T06:36:35Z'):
 data={k:p.read_bytes() for k,p in paths.items()}
 state,_=replay.reconstruct(data,pins,'https://github.com/Peyday007/V4/issues/2#issuecomment-8085062905',effective)
 print('exact effective verified',fingerprint(state),flush=True)
 catalog=json.loads(data['catalog'])['sources']
 direct=old.expected(state,catalog)
 print('tasks',[(k,d['candidate']) for k,(_,d) in direct.items()],flush=True)
 # Full private source body is not available; both rows deliberately
 # represent a CONTROLLED transport-error fixture, not actual outcomes.
 rows=[];errors=[]
 for k,(task,d) in direct.items():
  ident=old._identity(state,task,d);source=d['direct_source']
  rows.append(dict(task_id=k,candidate=d['candidate'],lead_id=d['lead_id'],request_fingerprint=ident['request_fingerprint'],url=source['url'],source_kind=source['kind'],body_sha256=None,status='RETRYABLE_TRANSPORT_ERROR',authority=old.ROW_AUTHORITY))
  errors.append(dict(url=source['url'],candidates=[d['candidate']],error='CONTROLLED TRANSPORT ERROR'))
 bundle={'native_only':True,'ledger_fingerprint':effective,'pages':[],'candidate_pages':{},'question_screen_receipts':[],'retrieval_errors':errors,'native_direct_transport_outcomes':rows,'native_source_search_receipts':[]}
 origin={'run_id':'999','run_attempt':'1','producer_sha':'a'*40,'artifact_id':999,'artifact_sha256':'b'*64,'completed_at':'2026-12-26T06:40:00Z'}
 results={}
 for version,mod in [('before',old),('after',new),('after2',new),('before2',old)]:
  with patch.object(pre,'prepare_plan',wraps=pre.prepare_plan) as plan,patch.object(runtime,'mechanism_frontier',wraps=runtime.mechanism_frontier) as frontier:
   t=time.perf_counter(); receipt=mod.export(state,catalog,bundle); export_elapsed=time.perf_counter()-t
   export_counts=[plan.call_count,frontier.call_count];plan.reset_mock();frontier.reset_mock()
   t=time.perf_counter();out=mod.retain(state,catalog,receipt,origin);retain_elapsed=time.perf_counter()-t
   result={'export_cpu_wall_s':round(export_elapsed,4),'retain_cpu_wall_s':round(retain_elapsed,4),'export_plan_frontier_calls':export_counts,'retain_plan_frontier_calls':[plan.call_count,frontier.call_count],'receipt_fingerprint':fingerprint(receipt),'result_fingerprint':fingerprint(out)}
   assert fingerprint(state)==effective
   results[version]=result;print(version,result,flush=True)
 assert len({r['receipt_fingerprint'] for r in results.values()})==1 and len({r['result_fingerprint'] for r in results.values()})==1
 a.out.write_text(json.dumps({'protocol':'g4_native_selection_reuse_replay_v1','authority':'OFFLINE_EXACT_LEDGER_CONTROLLED_TRANSPORT_OUTCOMES_NOT_AUTHENTICATED_ORIGINAL_OR_QUALIFICATION','pins':pins,'real_effective_ledger_fingerprint':effective,'actual_run22_tasks':sorted(direct),'controlled_fixture_errors':len(rows),'selected_discovery_count':0,'results':results,'commercial_qualification':False,'rental_authorized':False},sort_keys=True,indent=2)+'\n')
