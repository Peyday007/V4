"""Reopen the actual public output for bounded CPU preparation. No inference."""
import hashlib
import json
import re
import sys
from pathlib import Path

import market_sources
import research_preflight as preflight


WIDTH = 36


def advance(plan, prior, starting_digest, *, width=WIDTH, route=None):
    """Defer only identical, readable questions for this run. No ledger writes."""
    queries = plan['queries']
    if not prior or prior.get('ledger_sha256') != starting_digest:
        return plan, 0
    if prior.get('authority') != 'UNVERIFIED_FREE_PREPARATION_ONLY':
        return plan, 0
    # Compare all routing inputs, including buyer, economics and prior findings.
    if prior.get('routing_sha256') != (route or routing_hash(plan)):
        return plan, 0
    batch = prior.get('queries')
    if batch != queries[:width] or prior.get('attempted') != len(batch):
        return plan, 0
    return defer_readable(plan, [prior])


def defer_readable(plan, receipts):
    return defer_queries(plan, readable_queries(plan, receipts))


def attempted_keys(receipt):
    keys = {preflight.fingerprint(q) for q in receipt.get('queries', [])}
    outcomes = receipt.get('query_outcomes')
    if isinstance(outcomes, dict):
        keys.update(outcomes)
    return keys


def valid_digest(value):
    return isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value)


def readable_queries(plan, receipts):
    # Reconcile each attempted key with its own batch. Later attempts supersede earlier ones.
    readable = set()
    for receipt in receipts:
        outcomes = receipt.get('query_outcomes')
        checks = {(r['candidate'], r['kind'], r['phrase'], r['decision_target'])
                  for r in receipt.get('source_checks', []) if valid_digest(r.get('text_sha256'))}
        readable.difference_update(attempted_keys(receipt))
        for q in receipt.get('queries', []):
            key = preflight.fingerprint(q)
            if 'query_outcomes' in receipt and (not isinstance(outcomes,dict)
                    or outcomes.get(key) != 'READABLE_UNVERIFIED'):
                continue
            if q['candidates'] and all((name, q['kind'], q['phrase'], q.get('decision_target')) in checks
                                       for name in q['candidates']):
                readable.add(key)
    return readable & {preflight.fingerprint(q) for q in plan['queries']}


def defer_queries(plan, covered):
    queries = plan['queries']
    # Failed questions retain priority. Never mark a search as completed.
    pending = [q for q in queries if preflight.fingerprint(q) not in covered]
    return dict(plan, queries=pending + [q for q in queries if preflight.fingerprint(q) in covered]), len(queries)-len(pending)


def advance_published(plan, initial, final, starting_digest, published_digest):
    """Replay both batches of an authenticated producing run on its published ledger."""
    if not initial or not final or final.get('ledger_sha256') != published_digest:
        return plan, 0
    continued, carried = advance(plan, initial, starting_digest)
    limit = min(WIDTH, len(plan['queries']) - carried)
    if (final.get('authority') != 'UNVERIFIED_FREE_PREPARATION_ONLY'
            or final.get('routing_sha256') != routing_hash(plan)
            or final.get('carried_readable_queries') != carried
            or final.get('prior_ledger_sha256') != (starting_digest if carried else None)
            or final.get('queries') != continued['queries'][:limit]
            or final.get('attempted') != limit
            or initial.get('ledger_sha256') != starting_digest
            or initial.get('routing_sha256') != routing_hash(plan)):
        return plan, 0
    if initial.get('queries') != plan['queries'][:WIDTH] or initial.get('attempted') != len(initial['queries']):
        return plan, 0
    if initial.get('authority') != 'UNVERIFIED_FREE_PREPARATION_ONLY':
        return plan, 0
    return defer_readable(plan, [initial, final])


def routing_hash(plan):
    return preflight.fingerprint({k:v for k,v in plan.items() if k != 'ledger_fingerprint'})


def prepare(directory, output, sources, prior=None, starting_digest=None, packet=None, history=None):
    directory = Path(directory)
    raw = (directory / 'public-research-state.json').read_bytes()
    status = json.loads((directory / 'public-research-status.json').read_bytes())
    digest = hashlib.sha256(raw).hexdigest()
    if status['ledger_sha256'] != digest:
        raise ValueError('research status does not describe this ledger')
    if status.get('source_catalog_sha256') != hashlib.sha256(Path(__file__).with_name('research-tick.json').read_bytes()).hexdigest():
        raise ValueError('catalog changed since discovery')
    state = json.loads(raw)
    plan = preflight.prepare_plan(state)
    routed = {row['name'] for row in plan['candidates']}
    held = plan.get('candidate_holds', {})
    deferred = plan.get('anchor_deferrals', {})
    names = set(state['investigations']['candidates'])
    if not names or names != routed | set(held) | set(deferred) or len(names) != len(plan['candidates']) + len(held) + len(deferred):
        raise ValueError('every candidate needs exactly one disposition')
    if names != {row['name'] for row in status['investigations']}:
        raise ValueError('candidate ledger and status disagree')
    if any(len(plan['commercial_screening'][n]['dimensions']) != 20 for n in names):
        raise ValueError('incomplete criterion inventory')
    route = routing_hash(plan)
    original = plan
    covered = set()
    if history:
        first, last, producer_input = history
        published_digest = starting_digest or digest
        if (last.get('ledger_sha256') == published_digest
                and last.get('routing_sha256') == route
                and last.get('authority') == 'UNVERIFIED_FREE_PREPARATION_ONLY'
                and 'covered_queries' in last):
            batches = [last]
            if (first and first.get('ledger_sha256') == producer_input
                    and first.get('routing_sha256') == route
                    and first.get('authority') == last['authority']):
                batches.insert(0, first)
            attempted = set().union(*(attempted_keys(batch) for batch in batches))
            covered.update(set(last['covered_queries']) - attempted)
            covered.update(set(last['covered_queries']) & readable_queries(plan, batches))
        else:
            _, carried = advance_published(plan, first, last, producer_input, published_digest)
            if carried:
                covered.update(readable_queries(plan, [first, last]))
    covered.intersection_update(preflight.fingerprint(q) for q in plan['queries'])
    plan, historical = defer_queries(plan, covered)
    _, reused = advance(plan, prior, starting_digest,
                        width=min(WIDTH, len(plan['queries']) - historical), route=route)
    if reused:
        covered.update(readable_queries(original, [prior]))
    plan, deferred_count = defer_queries(original, covered)
    limit = min(WIDTH, len(plan['queries']) - deferred_count)
    result = preflight.collect(plan, sources, preflight.parse_page, max_queries=limit)
    if result['decision_evidence_readiness'] != 'NOT_VERIFIED':
        raise ValueError('free source retrieval cannot authorize paid work')
    if packet is not None and result['prepared_candidate_count']:
        # Only on the ephemeral runner. Test the actual receiving path before
        # allowing this packet to influence the next free batch.
        import gpu_session
        Path(packet).write_text(json.dumps(result))
        restored = gpu_session.load_prepared(packet, state)
        if preflight.fingerprint(result) != preflight.fingerprint(restored):
            raise ValueError('packet changed on reload')
    # Keep fetched page content off public logs and out of the ledger. Record
    # per-question routing and source URL digests for subsequent independent review.
    receipt = dict(ledger_sha256=digest, candidate_count=len(names), routed=len(routed),
                   held=held, deferred=deferred, queries=plan['queries'][:limit],
                   routing_sha256=route, carried_readable_queries=reused,
                   prior_ledger_sha256=starting_digest if reused else None,
                   packet_sha256=preflight.fingerprint(result),
                   attempted=result['attempted_queries'], errors=len(result['retrieval_errors']),
                   query_outcomes=result['query_outcomes'],
                   prepared=result['prepared_candidate_count'], screened=result['question_screened_candidate_count'],
                   authority='UNVERIFIED_FREE_PREPARATION_ONLY',
                   source_checks=[{k:r.get(k) for k in ('candidate','kind','phrase','decision_target','url','text_sha256','status','window_start_word')}
                                  for r in result['question_screen_receipts'] if r['own_question']])
    receipt['historically_carried_queries'] = historical
    # Persist scheduling hints and their fingerprints, never evidence authority.
    receipt['covered_queries'] = sorted(
        covered | readable_queries(original, [receipt])
    )
    Path(output).write_text(json.dumps(receipt, sort_keys=True, indent=2)+'\n')
    print({k:v for k,v in receipt.items() if isinstance(v,int)})
    if limit and (not receipt['prepared'] or not receipt['source_checks']):
        raise ValueError('no readable question-linked sources, see preparation receipt')


if __name__ == '__main__':
    output = Path(sys.argv[2])
    prior = None
    starting_digest = None
    if len(sys.argv) > 3 and Path(sys.argv[3]).is_file():
        prior = json.loads(Path(sys.argv[3]).read_text())
    if len(sys.argv) > 3 and sys.argv[3] != '-':
        starting_digest = hashlib.sha256(Path('public-research-state.json').read_bytes()).hexdigest()
    history = None
    if len(sys.argv) > 4:
        folder = Path(sys.argv[4])
        if (folder / 'producer-input.sha256').is_file():
            history = (json.loads((folder / 'initial-receipt.json').read_text()),
                       json.loads((folder / 'free-receipt.json').read_text()),
                       (folder / 'producer-input.sha256').read_text().strip())
    prepare(sys.argv[1], output, market_sources.Sources(), prior, starting_digest,
            output.with_suffix('.runner-only.json'), history)
