"""One bounded GB2 session on its rented self-hosted model (V5's gb2-research.yml starts it).

  --mode evaluate   the held-out exam, then real live investigations (investigation.py) on a COPY of the ledger.
                    Nothing it learns is kept: it exists to be read.
  --mode research   live investigations on the ledger itself, left in ledger-out/ for the next session and for the V4 branch.

Every model call is written to <output>/calls.jsonl, reasoning included, because a decision nobody can read cannot
be judged. The session ends itself before GB2_DEADLINE_EPOCH, so no dossier is cut in half.
"""
import argparse
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from types import SimpleNamespace

import commercial_exam
import investigation
import market_sources
import research_policy
import research_preflight
import qualification
import runtime
import self_hosted

HERE = Path(__file__).resolve().parent
LEDGER = HERE / 'public-research-state.json'
CATALOG = HERE / 'research-tick.json'
LEDGER_OUT = HERE / 'ledger-out'
ROUND_SECONDS = 1500


def merge_ledgers(base, other):
    """Everything `base` holds, unchanged and first, then what only `other` holds. Two different records under one
    identity are refused: neither history may silently replace the other."""
    out = copy.deepcopy(base)
    for cid, claim in other.get('claims', {}).items():
        if out['claims'].setdefault(cid, claim) != claim:
            raise ValueError('the two ledgers disagree about claim ' + cid)
    known = {c.get('id'): c for c in out['cycles']}
    for cycle in other.get('cycles', []):
        if cycle.get('id') not in known:
            out['cycles'].append(cycle)
        elif known[cycle.get('id')] != cycle:
            raise ValueError('the two ledgers disagree about cycle ' + str(cycle.get('id')))
    for key, value in other.items():
        if key in ('claims', 'cycles'):
            continue
        if key not in out:
            out[key] = copy.deepcopy(value)
        elif isinstance(value, list) and isinstance(out[key], list):
            out[key] += [copy.deepcopy(v) for v in value if v not in out[key]]
        elif key in ('public_discovery_leads','native_source_receipt_history','native_transport_receipt_history',
                     'native_pending_positive_work','native_positive_extraction_history'):
            for ident, record in value.items():
                if out[key].setdefault(ident,copy.deepcopy(record))!=record:
                    raise ValueError('the two ledgers disagree about source metadata '+ident)
        elif key == 'search_receipts' and (base.get('native_source_receipt_history') or other.get('native_source_receipt_history')):
            for ident, record in value.items():
                if out[key].setdefault(ident,copy.deepcopy(record))!=record:
                    raise ValueError('the two ledgers disagree about source search '+ident)
        elif key == 'investigations':
            ours = out[key]
            for name, about in value['candidates'].items():
                ours['candidates'].setdefault(name, copy.deepcopy(about))
            for name, dossiers in value['dossiers'].items():
                held = ours['dossiers'].setdefault(name, [])
                held += [copy.deepcopy(d) for d in dossiers if d not in held]
            ours['decisions'] += [copy.deepcopy(d) for d in value['decisions'] if d not in ours['decisions']]
        elif isinstance(value, dict) and isinstance(out[key], dict) and key != 'research_frontier':
            for k, v in value.items():
                out[key].setdefault(k, copy.deepcopy(v))
    return out


def extends(longer, shorter):
    n = len(shorter['cycles'])
    book, older = longer.get('investigations', {}), shorter.get('investigations', {})
    if any(book.get('dossiers', {}).get(k, [])[:len(v)] != v for k, v in older.get('dossiers', {}).items()):
        return False
    for key in ('public_discovery_leads','native_source_receipt_history','native_transport_receipt_history',
                'native_pending_positive_work','native_positive_extraction_history'):
        if any(longer.get(key,{}).get(k)!=v for k,v in shorter.get(key,{}).items()):
            return False
    return longer['cycles'][:n] == shorter['cycles'] and all(longer['claims'].get(k) == v for k, v in shorter['claims'].items())


def starting_ledger(committed, prior_dir):
    """The branch's ledger, or the last session's when that one continues it."""
    prior_file = Path(prior_dir) / LEDGER.name if prior_dir else None
    if not prior_file or not prior_file.is_file():
        return committed, 'committed'
    prior = json.loads(prior_file.read_text())
    if extends(committed, prior):
        return committed, 'committed (already holds the last session)'
    if extends(prior, committed):
        return prior, 'last session (continues the committed ledger)'
    return merge_ledgers(committed, prior), 'committed, then what only the last session holds'


def readable(*folders):
    """The ledger is replaced through mkstemp, which is owner-only, and the owner in the container is not the runner
    that uploads it. A result nobody can upload is a result that was paid for and lost."""
    for folder in folders:
        for f in Path(folder).glob('*.json*'):
            f.chmod(0o644)


def remaining():
    return float(os.environ['GB2_DEADLINE_EPOCH']) - time.time()


def rounds(state, endpoint, model, out, *, reserve=120):
    """The same operate command the CPU workflow runs, until time runs out or three dry rounds with nothing left to do."""
    rows, dry = [], 0
    while remaining() > reserve + 60:
        n = len(rows) + 1
        started = time.time()
        command = [sys.executable, str(HERE / 'runtime.py'), 'gb2', '--operate', '--state', str(state), '--local-chat-url', endpoint,
                   '--model', model, '--inference-timeout', '600', '--batch-review', '--sources-file', str(CATALOG)]
        try:
            p = subprocess.run(command, capture_output=True, text=True, cwd=HERE, timeout=min(ROUND_SECONDS, remaining() - reserve))
        except subprocess.TimeoutExpired:
            rows.append({'round': n, 'timed_out': True, 'seconds': round(time.time() - started, 1)})
            continue
        row = {'round': n, 'exit': p.returncode, 'seconds': round(time.time() - started, 1)}
        try:
            r = json.loads(p.stdout)
            row.update({k: r.get(k) for k in ('status', 'research_progress', 'new_money_claims', 'next_research_work')},
                       actions=[{k: a.get(k) for k in ('kind', 'model', 'facet', 'question', 'selection_reason')} for a in r.get('research_allocation', [])])
        except ValueError:
            row['error'] = p.stderr[-1500:]
        rows.append(row)
        print(json.dumps(row), flush=True)
        (out / 'rounds.json').write_text(json.dumps(rows, indent=2))
        readable(out, state.parent)
        if 'error' in row and sum('error' in r for r in rows[-3:]) == 3:
            break
        dry = 0 if row.get('research_progress') else dry + 1
        if dry >= 3 and row.get('next_research_work') in (0, None):
            break
    return rows


# At high effort gpt-oss-120b wrote four times as much, circled its own checklist until it was cut off, lost 5 of 20
# investigations to the clock and decided no better (session 5 against session 4, 2026-12-24).
EFFORT = {'pick': 'low', 'read': 'low', 'frame': 'medium', 'model': 'medium', 'correct': 'medium', 'patch': 'medium', 'choose': 'medium', 'challenge': 'medium'}


def investigations(state, endpoint, model, out, *, count=None, reserve=150, width=9, prepared=None, reviewed=None, native_frames=None):
    """Choose, investigate and decide until the session's time is spent. Several candidates are worked at once: the
    rented GPU answers many requests together for the price of one. The ledger is saved after every dossier."""
    ledger = runtime.state_at(state)
    sources = market_sources.Sources(prepared=prepared, reviewed=reviewed)
    (out / 'source-index.json').write_text(json.dumps({'pages': len(sources.index.pages), 'errors': sources.index.errors}))
    lock, rows = threading.Lock(), []
    focus_names=(prepared or {}).get('focus',{}).get('names',[])
    focus_rows={c['name']:c for c in (prepared or {}).get('candidates',[]) if c['name'] in focus_names}
    if focus_names and set(focus_names)!=set(focus_rows):raise ValueError('prepared focus candidate mismatch')

    def left():
        return remaining() - reserve

    session_trace_id = uuid.uuid4().hex
    def ask(step, instruction, data, max_tokens, *, candidate=None, dossier_id=None):
        return self_hosted.complete(endpoint, model, instruction, data, max_tokens=max_tokens, timeout=max(30, min(600, left())), parse=runtime.parse_output, effort=EFFORT.get(step, 'medium'),
                                    trace={'session_id':session_trace_id,'step':step,'candidate':candidate,'dossier_id':dossier_id})

    def page_text(markup):
        parser = runtime.Text()
        parser.feed(markup)
        everything = ' '.join(' '.join(parser.parts).split())
        body = parser.full()
        return body if len(body) * 4 > len(everything) else everything # an <article> card is not the page's article

    book_names = {name: {k:about[k] for k in ('value','payer','collector','anchor','test_terms','falsifier','cash_capture','direct_cost','advantage','access') if about.get(k)} for name, about in ledger.get('research_hypotheses', {}).items()}
    maps = runtime.commercial_model_maps(ledger, json.loads(CATALOG.read_text())['sources'])
    legacy = investigation.legacy_contexts(ledger, maps)
    for name, held in maps.items():
        if held['status'] != 'GENERAL_REFERENCE_ONLY' and name not in runtime.ESTABLISHED_MODELS:
            book_names.setdefault(name, {})
    investigation.adopt(ledger, book_names, legacy)
    book = ledger['investigations']

    held = book.get('standing')
    if not held or held.get('version') != investigation.VERSION or held['at'][:7] != investigation.now()[:7]:
        with ThreadPoolExecutor(6) as pool:
            held = book['standing'] = investigation.standing_costs(sources, page_text, lambda f, xs: list(pool.map(f, xs)))
    print('STANDING', json.dumps({k: held[k] for k in ('costs', 'leads', 'stale')}), flush=True)
    facts = market_sources.catalogue()

    def one(name):
        started = time.time()
        started_monotonic = time.monotonic_ns()
        started_epoch = time.time_ns()
        dossier_id = uuid.uuid4().hex
        def candidate_ask(step, instruction, data, max_tokens):
            return ask(step, instruction, data, max_tokens, candidate=name, dossier_id=dossier_id)
        prior = book['dossiers'].get(name, [])
        with ThreadPoolExecutor(6) as pool:
            try:
                candidate=dict(book['candidates'][name], name=name)
                focus_row=focus_rows.get(name,{})
                if focus_row.get('focus_research_frame'):
                    candidate['focus_research_frame']=focus_row['focus_research_frame']
                    candidate.setdefault('payer',focus_row['focus_research_frame'].get('customer'))
                    candidate.setdefault('value',focus_row['focus_research_frame'].get('job'))
                d = investigation.investigate(candidate, prior, candidate_ask, sources, page_text, time_left=left, standing=held, legacy=legacy.get(name), max_rounds=1, workers=lambda f, xs: list(pool.map(f, xs)),focus_question=focus_row.get('focus_question'),native_frame_context=(native_frames or {}).get(name))
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                row = {'name': name, 'error': f'{type(exc).__name__}: {exc}'[:400], 'seconds': round(time.time() - started)}
            else:
                row = {'name': name, 'verdict': d['verdict'], 'reason': d['reason'], 'result': d['result'], 'stressed': d['stressed'], 'findings': len(d['findings']), 'rounds': len(d['rounds']), 'seconds': round(time.time() - started)}
                d['throughput_trace_id'] = dossier_id
                with lock:
                    book['dossiers'].setdefault(name, []).append(d)
        with lock:
            row.update(session_trace_id=session_trace_id, dossier_trace_id=dossier_id,
                       started_epoch_ns=started_epoch, finished_epoch_ns=time.time_ns(),
                       started_monotonic_ns=started_monotonic, finished_monotonic_ns=time.monotonic_ns())
            runtime.persist_state(state, ledger)
            rows.append(row)
            (out / 'investigations.json').write_text(json.dumps(rows, indent=2))
            (out / 'independent-review-queue.json').write_text(json.dumps(qualification.review_packets(ledger),indent=2))
            readable(out, state.parent)
            print(json.dumps(row), flush=True)

    # A finished candidate is replaced at once: waiting for the slowest of five left the card idle.
    # Exact source-ready focused questions get the first available slots.
    # Unreviewed questions remain in the receipt and return to free review.
    from goal4_focus_dispatch import FocusDispatch
    focus_dispatch = FocusDispatch(focus_names, focus_rows, reviewed) if focus_names else None
    queue, running, done, failures = ([n for n in focus_dispatch.order if focus_dispatch.ids[n]] if focus_dispatch else list(focus_names)), {}, 0, 0
    ready_count = len(queue)
    dispatched, focus_stop = [], None

    def publish_focus():
        if focus_dispatch:
            with lock:
                receipt = focus_dispatch.receipt(dispatched, rows, stop=focus_stop)
            target = out / 'focus-dispatch.json'
            tmp = out / 'focus-dispatch.tmp'
            tmp.write_text(json.dumps(receipt, indent=2))
            tmp.chmod(0o644)
            tmp.replace(target)

    publish_focus()
    if focus_names: count=ready_count
    with ThreadPoolExecutor(width) as pool:
        while True:
            for f in [f for f in running if f.done()]:
                f.result()
                del running[f]
            available = left()
            if available < 420 or (count is not None and done >= count) or (len(rows) >= 2 * width and all('error' in r for r in rows[-2 * width:])):
                if focus_dispatch and focus_stop is None:
                    focus_stop = (('ALL_DISPATCHED' if ready_count == len(focus_names) else 'NEEDS_SOURCE_REVIEW') if done >= ready_count else
                                  'TIME_RESERVE' if available < 420 else 'ERROR_CIRCUIT_BREAKER')
                queue = []
                publish_focus()
                if not running:
                    break
            elif focus_names and not queue:
                if not running:break
            elif len(running) < width and not queue:
                with lock:
                    view = copy.deepcopy(ledger)
                busy = set(running.values())
                mine = view['investigations']
                if sum(n not in mine['dossiers'] and n not in busy and investigation.priced(c, []) for n, c in mine['candidates'].items()) < width:
                    try:
                        investigation.propose(view, ask, 12, lambda skip, turn: market_sources.priced_jobs(sources.index, skip, turn, facts=facts), held)
                    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                        print(json.dumps({'propose': f'{type(exc).__name__}: {exc}'[:300]}), flush=True)
                try:
                    queue = investigation.choose(view, ask, width, busy, facts, prepared=(prepared or {}).get('candidate_pages',{}))
                except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                    # One lost answer does not end a paid session, nor cost it the investigations still running.
                    print(json.dumps({'choose': f'{type(exc).__name__}: {exc}'[:300]}), flush=True)
                    failures += 1
                    if failures >= 3 and not running:
                        break
                    wait(running, timeout=20, return_when=FIRST_COMPLETED) if running else time.sleep(5)
                    continue
                failures = 0
                with lock:
                    for n, c in mine['candidates'].items():
                        book['candidates'].setdefault(n, c)
                    book['decisions'] += mine['decisions'][len(book['decisions']):]
                    runtime.persist_state(state, ledger)
                if not queue and not running:
                    break
            while queue and len(running) < width and (count is None or done < count):
                name = queue.pop(0)
                running[pool.submit(one, name)] = name
                done += 1
                if focus_dispatch:
                    dispatched.append(name)
            publish_focus()
            if running:
                wait(running, timeout=20, return_when=FIRST_COMPLETED)
    if focus_dispatch:
        if focus_stop is None:
            focus_stop = ('ALL_DISPATCHED' if ready_count == len(focus_names) else 'NEEDS_SOURCE_REVIEW') if done == ready_count else 'QUEUE_STOPPED'
        publish_focus()
    (out / 'source-errors.json').write_text(json.dumps(sources.errors, indent=2))
    (out / 'source-snapshot-metrics.json').write_text(json.dumps(sources.read_snapshot_metrics(), indent=2))
    return rows


def hypotheses(state, endpoint, model, out):
    """GB2's real construction path, once per discovery strategy, on a copy."""
    sources = json.loads(CATALOG.read_text())['sources']
    args = SimpleNamespace(state=str(state), model=model, local_chat_url=endpoint, inference_timeout=600)
    original = research_policy.choose_discovery_method
    try:
        for method in research_policy.DISCOVERY_METHODS:
            research_policy.choose_discovery_method = lambda context, stats, m=method: (m, {m: 1.0})
            runtime.generate_hypotheses(args, sources)
    finally:
        research_policy.choose_discovery_method = original
    batches = runtime.state_at(state)['discovery_batches'][-len(research_policy.DISCOVERY_METHODS):]
    (out / 'hypotheses.json').write_text(json.dumps(batches, indent=2))
    return batches


def bounded_discovery(state,endpoint,model,out):
    """Reserve a small part of a sufficiently long existing session for
    differentiated, goal-free commercial discovery, not endless guide mining.
    Existing runtime selects strategies from recorded outcomes. A failed
    discovery is checkpointed; it does not prevent current investigations."""
    budget=min(180,int(remaining()*0.10))
    if budget<100 or remaining()<1000:
        return {'status':'DEFERRED_FOR_EXISTING_DECISIVE_WORK'}
    args=SimpleNamespace(state=str(state),model=model,local_chat_url=endpoint,inference_timeout=budget//2)
    before=len(runtime.state_at(state).get('discovery_batches',[]))
    started=time.monotonic()
    runtime.generate_hypotheses(args,json.loads(CATALOG.read_text())['sources'])
    batches=runtime.state_at(state).get('discovery_batches',[])[before:]
    receipt={'status':'DISCOVERY_ATTEMPTED','batch_count':len(batches),'admitted_hypotheses':sum(len(b.get('admitted',[])) for b in batches),'seconds':round(time.monotonic()-started,2),'authority':'UNVERIFIED_HYPOTHESES_ONLY'}
    (out/'bounded-discovery.json').write_text(json.dumps(receipt,indent=2))
    return receipt


def load_prepared(path, ledger):
    if path is None:return None
    bundle=json.loads(Path(path).read_text())
    if bundle.get('protocol')!='gb2_cpu_preflight_v1' or bundle.get('ledger_fingerprint')!=research_preflight.fingerprint(ledger):
        raise ValueError('prepared source packet does not match the exact starting ledger')
    valid_urls={p['url'] for p in bundle.get('pages',[]) if isinstance(p,dict) and p.get('url') and isinstance(p.get('text'),str) and p['text'].strip() and hashlib.sha256(p['text'].encode()).hexdigest()==p.get('text_sha256')}
    count=sum(bool(set(urls)&valid_urls) for urls in bundle.get('candidate_pages',{}).values())
    if not count or count!=bundle.get('prepared_candidate_count'):
        raise ValueError('prepared source packet is empty or invalid')
    if bundle.get('focus'):
        names=bundle['focus'].get('names')
        listed=[c.get('name') for c in bundle.get('candidates',[])]
        if (not isinstance(names,list) or not 1<=len(names)<=research_preflight.MAX_FOCUS or len(set(names))!=len(names) or names!=listed
            or not set(names)<=set(ledger.get('investigations',{}).get('candidates',{}))
            or any(not c.get('focus_question') for c in bundle.get('candidates',[]))):
            raise ValueError('invalid exact bounded focus scope')
    return bundle


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--mode', choices=['evaluate', 'research'], required=True)
    p.add_argument('--prior')
    p.add_argument('--prepared',type=Path)
    p.add_argument('--review-routing-request',type=Path)
    p.add_argument('--review-routing-summary',type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output
    out.mkdir(parents=True, exist_ok=True)
    os.environ['GB2_LLM_LOG'] = str(out / 'calls.jsonl')
    endpoint, model = os.environ['GB2_LLM_URL'].rstrip('/') + '/chat/completions', os.environ['GB2_LLM_MODEL']
    if not self_hosted.is_pod_url(endpoint):
        raise SystemExit('GB2_LLM_URL is not this project\'s own pod')
    committed = json.loads(LEDGER.read_text())
    before, origin = starting_ledger(committed, a.prior)
    prepared=load_prepared(a.prepared,before)
    reviewed=None
    if a.review_routing_request or a.review_routing_summary:
        from reviewed_source_priority import ReviewedSources
        if not (prepared and a.review_routing_request and a.review_routing_summary):
            raise ValueError("review routing needs both exact review inputs and prepared bundle")
        reviewed=ReviewedSources(prepared,json.loads(a.review_routing_request.read_text()),json.loads(a.review_routing_summary.read_text()))
    state = out / 'isolated-state.json' if a.mode == 'evaluate' else LEDGER_OUT / LEDGER.name
    state.parent.mkdir(parents=True, exist_ok=True)
    resumed=before
    native_frames={}
    if prepared and not prepared.get('focus'):
        catalog=json.loads(CATALOG.read_text())['sources']
        if prepared.get('native_source_search_receipts'):
            from native_source_resume import resume
            resumed=resume(before,prepared,catalog)
        if a.mode=='research':
            from native_frame_context import contexts
            native_frames=contexts(before,prepared,catalog,resumed)
    runtime.persist_state(state,resumed)
    summary = {'mode': a.mode, 'model': model, 'ledger_origin': origin, 'started_with_cycles': len(before['cycles']),
               'started_with_claims': len(before['claims']), 'prepared_candidate_count': (prepared or {}).get('prepared_candidate_count',0),
               'preflight_transport_ready_candidate_count': (prepared or {}).get('transport_ready_candidate_count'),
               'preflight_question_screened_candidate_count': (prepared or {}).get('question_screened_candidate_count'),
               'preflight_question_screened_packet_count': (prepared or {}).get('question_screened_packet_count'),
               'preflight_decision_evidence_ready_candidate_count': None,
               'preflight_decision_evidence_readiness': 'NOT_VERIFIED'}

    def save():
        (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    save()
    if a.mode == 'evaluate':
        def infer(instruction, data, temperature):
            return self_hosted.complete(endpoint, model, instruction, data, max_tokens=1500, timeout=600,
                                        parse=runtime.parse_output, temperature=temperature)
        exam = commercial_exam.run(infer, checkpoint=lambda r: (out / 'exam.json').write_text(json.dumps(r, indent=2)))
        summary['exam'] = {k: exam[k] for k in ('by_skill', 'keyed_total', 'complete')}
        print(json.dumps(summary['exam']), flush=True)
        save()
        save()
    if a.mode=='research' and not (prepared or {}).get('focus'):
        summary['bounded_discovery']=bounded_discovery(state,endpoint,model,out)
        save()
    if (prepared or {}).get('focus'):summary['focus']=prepared['focus']
    summary['investigations'] = investigations(state, endpoint, model, out, prepared=prepared, reviewed=reviewed, native_frames=native_frames)
    after = json.loads(state.read_text())
    if not extends(after, resumed):
        raise SystemExit('prior research history changed; this ledger is not kept')
    summary.update(cycles=len(after['cycles']), claims=len(after['claims']), ledger_sha256=hashlib.sha256(state.read_bytes()).hexdigest())
    packets=qualification.review_packets(after)
    (out / 'independent-review-queue.json').write_text(json.dumps(packets,indent=2))
    summary['independent_review_due']=len(packets)
    status = runtime.status_receipt(after, json.loads(CATALOG.read_text())['sources'])
    (out / 'status.json').write_text(json.dumps(status, indent=2) + '\n')
    if a.mode == 'research':
        shutil.copy(state, out / LEDGER.name)
    save()
    readable(out, state.parent)
    print(json.dumps({k: v for k, v in summary.items() if k != 'investigations'}, indent=2), flush=True)


if __name__ == '__main__':
    main()
