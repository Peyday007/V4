"""Exact retained books, captured choose responses, and controlled scheduler replay.
Snapshot timings are local CPU/lock-held work only; never claim live speed or qualification.
"""
import argparse
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import gpu_session
import investigation
import market_sources
import qualification
import runtime
from goal4_ledger_publication_replay import blob, sha, main as publication_replay


def digest(v):
    return sha(json.dumps(v, sort_keys=True, separators=(',', ':')).encode())


def old_module(path):
    spec = importlib.util.spec_from_file_location('old_gpu', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CATALOG = gpu_session.CATALOG
    return module


def forbidden(*a, **kw):
    raise AssertionError('no model or network in replay')


def snapshot_pairs(raw, replies):
    ledger = json.loads(raw)
    initial = digest(ledger)
    book = ledger['investigations']
    times = {'full': [], 'book': []}
    for i in range(8):
        for kind in (('full', 'book') if i % 2 == 0 else ('book', 'full')):
            start = time.monotonic_ns()
            view = copy.deepcopy(ledger) if kind == 'full' else gpu_session.selection_view(ledger)
            times[kind].append(time.monotonic_ns()-start)
            assert view['investigations'] == book
            del view
    outputs = []
    for index, captured in replies:
        reply = json.loads(captured['content'])
        results = []
        for kind in ('full', 'book'):
            view = copy.deepcopy(ledger) if kind == 'full' else gpu_session.selection_view(ledger)
            calls = []
            def ask(step, instruction, data, tokens):
                assert step == 'choose'
                calls.append((instruction, copy.deepcopy(data), tokens))
                return copy.deepcopy(reply)
            with patch.object(investigation, 'now', return_value='2026-12-26T00:00:00Z'):
                chosen = investigation.choose(view, ask, 9, busy=(), facts={}, prepared={})
            assert len(calls) == 1
            data = calls[0][1]
            assert set(chosen).issubset({r['name'] for r in data['candidates']})
            results.append((calls, chosen, view['investigations']))
        assert results[0] == results[1]
        call, chosen, after = results[1]
        data = call[0][1]
        outputs.append({'captured_call_line': index, 'captured_content_sha256': sha(captured['content'].encode()),
                        'request_sha256': digest(call), 'eligible': len(data['candidates']),
                        'settled': len(data['settled']), 'chosen': chosen,
                        'result_book_sha256': digest(after), 'equal_full_and_book': True})
    assert digest(ledger) == initial
    return {'sha256': sha(raw), 'bytes': len(raw), 'candidates': len(book['candidates']),
            'dossiers': sum(map(len,book['dossiers'].values())), 'top_level_keys': sorted(ledger),
            'snapshot_ns': times, 'median_ns': {k: statistics.median(v) for k,v in times.items()},
            'captured_choices': outputs}


def generic_scheduler(gpu, source, captured, *, expect_book_only):
    calls, snapshots, attempted = [], [], []
    real_choose = investigation.choose
    def choose(view, *a, **kw):
        snapshots.append(sorted(view))
        assert ('claims' not in view) == expect_book_only
        return real_choose(view, *a, **kw)
    def ask(endpoint, model, instruction, data, **kw):
        assert kw['trace']['step'] == 'choose'
        calls.append((instruction, copy.deepcopy(data), kw['max_tokens']))
        return json.loads(captured['content'])
    def stop(c, *a, **kw):
        attempted.append(c['name'])
        # Deliberate controlled error; never substitute a different candidate's result.
        raise OSError('controlled replay: no new outcome')
    sources = market_sources.Sources(index=SimpleNamespace(pages=[],errors=[]),fetch=forbidden)
    with tempfile.TemporaryDirectory() as td:
        state=Path(td)/'state.json'; state.write_bytes(source)
        out=Path(td)/'out'; out.mkdir()
        with patch.object(runtime, 'commercial_model_maps', return_value={}), \
             patch.object(investigation, 'legacy_contexts', return_value={}), \
             patch.object(investigation, 'adopt'), \
             patch.object(investigation, 'standing_costs', side_effect=forbidden), \
             patch.object(investigation, 'now', return_value='2026-12-26T00:00:00Z'), \
             patch.object(investigation, 'choose', side_effect=choose), \
             patch.object(investigation, 'investigate', side_effect=stop), \
             patch.object(market_sources, 'Sources', return_value=sources), \
             patch.object(market_sources, 'priced_jobs', return_value=[]), \
             patch.object(market_sources, 'catalogue', return_value={}), \
             patch.object(gpu.self_hosted,'complete',side_effect=ask), \
             patch.object(gpu,'remaining',return_value=2000), \
             contextlib.redirect_stdout(io.StringIO()):
            rows=gpu.investigations(state,'https://example.invalid/no-network','replay',out,count=1,width=2)
        assert len(rows)==len(attempted)==len(snapshots)==len(calls)==1
        assert 'controlled replay' in rows[0]['error']
        result=json.loads(state.read_bytes())
        original=json.loads(source)
        assert result['investigations']['dossiers']==original['investigations']['dossiers']
        return {'snapshot_keys':snapshots, 'request_sha256':digest(calls), 'attempted':attempted,
                'ledger_sha256':sha(state.read_bytes()), 'review_queue_sha256':sha((out/'independent-review-queue.json').read_bytes())}


def measure_publication(before, after, source):
    # Existing exact real-dossier harness, instrument only queue, output and chmod.
    timing={'review_queue':[], 'output_write':[], 'chmod':[]}
    review=qualification.review_packets
    write=Path.write_text
    chmod=Path.chmod
    def wrap(fn, key, accept=lambda a:True):
        def measured(*a, **kw):
            if not accept(a): return fn(*a, **kw)
            start=time.monotonic_ns()
            result=fn(*a, **kw)
            timing[key].append(time.monotonic_ns()-start)
            return result
        return measured
    with patch.object(qualification,'review_packets',side_effect=wrap(review,'review_queue')), \
         patch.object(Path,'write_text',wrap(write,'output_write',lambda a:a[0].name in ('investigations.json','independent-review-queue.json'))), \
         patch.object(Path,'chmod',wrap(chmod,'chmod')):
        # Same source in both lanes: this experiment measures current stage work,
        # not a before/after publication optimization.
        receipt=publication_replay(before,after,source)
    return {'raw_ns':timing,'median_ns':{k:statistics.median(v) for k,v in timing.items()},
            'max_ns':{k:max(v) for k,v in timing.items()},
            'persist_ns':[v for k in ('old_serial','new_serial','new_two_workers') for v in receipt[k]['actual_persist_ns']]}


def propose_pair(source, captured):
    ledger=json.loads(source)
    before=digest(ledger)
    # Historical captured price-page fields, with explicitly controlled non-source
    # identifiers: the transport input does not retain the original URL.
    offered=[dict(v,url=f'https://example.invalid/controlled-proposal/{k}')
             for k,v in captured['input']['priced_jobs'].items()]
    result=[]
    for view in (copy.deepcopy(ledger),gpu_session.selection_view(ledger)):
        calls=[]
        def ask(step, instruction, data, tokens):
            assert step=='propose'
            calls.append((instruction,copy.deepcopy(data),tokens))
            return json.loads(captured['content'])
        with patch.object(investigation,'now',return_value='2026-12-26T00:00:00Z'):
            added=investigation.propose(view,ask,12,lambda used,turn:offered,view['investigations']['standing'])
        assert len(calls)==1
        result.append((calls,added,view['investigations']))
    assert result[0]==result[1] and digest(ledger)==before
    calls,added,book=result[0]
    return {'captured_call_line':537,'captured_content_sha256':sha(captured['content'].encode()),
            'controlled_identifiers':True,'added_count':len(added),'added_names':added,
            'request_sha256':digest(calls),'result_book_sha256':digest(book),
            'exact_equal':True}


def main(before, current, d9, calls, publication_before):
    assert blob(before.read_bytes())=='69b69134d09647f039744091535ac0f15aafb42f'
    assert blob(Path(gpu_session.__file__).read_bytes())=='35184ca57b7d82e3ee879aa337212d3344bb8a1f'
    raw=calls.read_bytes()
    assert sha(raw)=='f0ac8b7d13d5a7933c61a84e7941d6eb56a9506f03e34c8dd3b89c3772df2275'
    rows=[json.loads(x) for x in raw.splitlines()]
    selected=[(i+1,rows[i]) for i in (0,50)]
    assert all('chosen' in json.loads(r['content']) for _,r in selected)
    cur=current.read_bytes()
    previous=d9.read_bytes()
    assert sha(cur)=='7424295dc5f62c7606e71f67f3a66b25dea55aeb9ce740f931769969b91777a8'
    assert sha(previous)=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    result={'protocol':'goal4_selection_snapshot_replay_v1',
            'classification':'Two immutable retained ledger books and two historical paid chooser replies, evaluated against current selection rules, not exact historical prompt reconstruction. Controlled generic scheduler error and no new investigations. No model/network, qualification or live speed claim.',
            'before_blob':blob(before.read_bytes()),'after_blob':blob(Path(gpu_session.__file__).read_bytes()),
            'calls_sha256':sha(raw),'paired':[snapshot_pairs(cur,selected),snapshot_pairs(previous,selected)]}
    old=generic_scheduler(old_module(before),cur,selected[0][1],expect_book_only=False)
    new=generic_scheduler(gpu_session,cur,selected[0][1],expect_book_only=True)
    assert {k:v for k,v in old.items() if k!='snapshot_keys'}=={k:v for k,v in new.items() if k!='snapshot_keys'}
    result['generic_scheduler']={'old':old,'new':new}
    result['proposal_pair']=propose_pair(cur,rows[536])
    result['publication_profile']=measure_publication(publication_before,Path(gpu_session.__file__),current)
    assert current.read_bytes()==cur and d9.read_bytes()==previous
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('before','current','d9','calls','publication_before'):p.add_argument(name,type=Path)
    a=p.parse_args()
    print(json.dumps(main(*[getattr(a,n).resolve() for n in ('before','current','d9','calls','publication_before')]),indent=2,sort_keys=True))
