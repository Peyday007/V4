"""Replay retained dossier outputs into private copies through actual GPU publication.
Controlled dispatch and captured-result substitution only; no model/source/review authority.
"""
import argparse, contextlib, copy, hashlib, importlib.util, io, json, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

def sha(raw): return hashlib.sha256(raw).hexdigest()
def blob(raw): return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def digest(v): return sha(json.dumps(v,sort_keys=True).encode())
def main(before,after,ledger_path,*,observe=None):
    sys.path.insert(0,str(after.parent))
    import market_sources
    import runtime
    from reviewed_source_priority import ReviewedSources
    source=ledger_path.read_bytes()
    original=json.loads(source)
    book=original['investigations']
    # Two distinct held candidates and distinct captured outcomes; nothing new inferred.
    names=['regulatory_compliance_documentation_verification','niche_data_aggregation_licensing']
    captured={n:copy.deepcopy(book['dossiers'][n][-1]) for n in names}
    assert {d['verdict'] for d in captured.values()}=={'PARKED','OPEN'}
    prepared={'focus':{'names':names},'candidates':[]}
    reviewed=ReviewedSources.__new__(ReviewedSources)
    reviewed.rows=[]
    for name in names:
        frame=captured[name]['frame']
        question={'kind':'web','phrase':'controlled publication replay','decision_target':'dimension_unit_margin',
                  'to_learn':'Receipt only; replay captured dossier without new evidence.'}
        prepared['candidates'].append(dict(name=name,frame=frame,focus_research_frame=frame,focus_question=question))
        reviewed.rows.append((dict(question,candidate=name,buyer=frame['customer'],transaction=frame['job'],question=question['to_learn']),
                              {'url':'https://example.invalid/control'}, {'question_sha256':name}))
    def forbid(*a,**k): raise AssertionError('no model, network, or new standing-source work in this replay')
    def once(path,version,width):
        spec=importlib.util.spec_from_file_location('gpu_'+version,path)
        gpu=importlib.util.module_from_spec(spec);spec.loader.exec_module(gpu)
        gpu.CATALOG=after.parent/'research-tick.json'
        sources=market_sources.Sources(index=SimpleNamespace(pages=[],errors=[]),fetch=forbid)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);state=root/'state.json';state.write_bytes(source)
            out=root/'out';out.mkdir()
            persist_calls=[]
            ids=iter(['replay-session','replay-dossier-1','replay-dossier-2'])
            real_persist=runtime.persist_state
            def persist(path,obj):
                start=time.monotonic_ns()
                real_persist(path,obj)
                persist_calls.append((start,time.monotonic_ns()))
            def investigate(c,*args,**kwargs):
                return copy.deepcopy(captured[c['name']])
            with patch.object(gpu.uuid,'uuid4',side_effect=lambda:SimpleNamespace(hex=next(ids))), \
                 patch.object(gpu.runtime,'commercial_model_maps',return_value={}), \
                 patch.object(gpu.investigation,'legacy_contexts',return_value={}), \
                 patch.object(gpu.investigation,'adopt'), \
                 patch.object(gpu.investigation,'investigate',side_effect=investigate), \
                 patch.object(gpu.investigation,'standing_costs',side_effect=forbid), \
                 patch.object(gpu.self_hosted,'complete',side_effect=forbid), \
                 patch.object(gpu.market_sources,'Sources',return_value=sources), \
                 patch.object(gpu,'remaining',return_value=2000), \
                 patch.object(runtime,'persist_state',side_effect=persist), \
                 contextlib.redirect_stdout(io.StringIO()):
                rows=gpu.investigations(state,'https://example.invalid/no-network','replay-only',out,width=width,prepared=prepared,reviewed=reviewed)
            assert len(rows)==len(persist_calls)==2
            raw_rows=json.loads((out/'investigations.json').read_text())
            assert raw_rows==rows
            if observe is not None:observe(version,width,raw_rows)
            result=json.loads(state.read_bytes())
            for n in names:
                history=result['investigations']['dossiers'][n]
                assert history[:-1]==book['dossiers'][n]
                replay=dict(history[-1]);replay.pop('throughput_trace_id')
                assert replay==captured[n]
            assert result['claims']==original['claims'] and result['cycles']==original['cycles']
            queue=json.loads((out/'independent-review-queue.json').read_text())
            stages=[]
            if version=='new':
                for r,(a,b) in zip(rows,persist_calls):
                    assert r['publication_clock_version']=='ledger-publication-v1'
                    assert r['started_monotonic_ns']<=r['dossier_append_lock_requested_monotonic_ns']<=r['dossier_append_lock_acquired_monotonic_ns']<=r['dossier_append_finished_monotonic_ns']<=r['publication_lock_requested_monotonic_ns']<=r['publication_lock_acquired_monotonic_ns']<=r['finished_monotonic_ns']<=r['ledger_persist_started_monotonic_ns']<=a<=b<=r['ledger_persist_finished_monotonic_ns']
                    stages.append(dict(candidate=r['name'],append_lock_wait_ns=r['dossier_append_lock_acquired_monotonic_ns']-r['dossier_append_lock_requested_monotonic_ns'],append_lock_requested=r['dossier_append_lock_requested_monotonic_ns'],append_lock_acquired=r['dossier_append_lock_acquired_monotonic_ns'],append_finished=r['dossier_append_finished_monotonic_ns'],lock_wait_ns=r['publication_lock_acquired_monotonic_ns']-r['publication_lock_requested_monotonic_ns'],persist_ns=r['ledger_persist_finished_monotonic_ns']-r['ledger_persist_started_monotonic_ns'],actual_call_ns=b-a,
                        lock_requested=r['publication_lock_requested_monotonic_ns'],lock_acquired=r['publication_lock_acquired_monotonic_ns'],persist_started=r['ledger_persist_started_monotonic_ns'],persist_finished=r['ledger_persist_finished_monotonic_ns']))
                assert stages[0]['persist_finished']<=stages[1]['lock_acquired']
            else:
                assert all('ledger_persist_finished_monotonic_ns' not in r for r in rows)
            return dict(result_sha256=sha(state.read_bytes()),queue_sha256=digest(queue),queue_count=len(queue),
                        output_by_candidate={r['name']:{k:r[k] for k in ('verdict','reason','result','stressed','findings','rounds')} for r in rows},
                        persisted_dossiers=[dict(name=n,original_count=len(book['dossiers'][n]),replayed_count=len(result['investigations']['dossiers'][n])) for n in names],
                        intervals=stages,actual_persist_ns=[b-a for a,b in persist_calls])
    old,new=once(before,'old',1),once(after,'new',1)
    assert old['result_sha256']==new['result_sha256'] and old['queue_sha256']==new['queue_sha256'] and old['output_by_candidate']==new['output_by_candidate']
    concurrent=once(after,'new',2)
    assert concurrent['queue_sha256']==new['queue_sha256'] and concurrent['output_by_candidate']==new['output_by_candidate']
    assert sha(ledger_path.read_bytes())==sha(source)
    for row in (old,new,concurrent):
        row['output_sha256']=digest(row.pop('output_by_candidate'))
    return dict(protocol='goal4_ledger_publication_replay_v1',classification='Actual retained ledger and two captured dossier outputs; controlled dispatch and output substitution on temporary copies only. No live judgment or source review; timing scope limited to dossier-append lock, final publication lock and successful persisted ledger writes.',
                input_sha256=sha(source),input_bytes=len(source),before_blob=blob(before.read_bytes()),after_blob=blob(after.read_bytes()),runtime_blob=blob(Path(runtime.__file__).read_bytes()),captured={n:{'sha256':digest(d),'verdict':d['verdict']} for n,d in captured.items()},
                old_serial=old,new_serial=new,new_two_workers=concurrent)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('before',type=Path);p.add_argument('after',type=Path);p.add_argument('ledger',type=Path)
    a=p.parse_args();print(json.dumps(main(a.before.resolve(),a.after.resolve(),a.ledger.resolve()),indent=2,sort_keys=True))
