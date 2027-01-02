"""Reopen the actual public output for bounded CPU preparation. No inference."""
import hashlib
import json
import sys
from pathlib import Path

import market_sources
import research_preflight as preflight


def prepare(directory, output, sources):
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
    result = preflight.collect(plan, sources, preflight.parse_page, max_queries=36)
    if result['decision_evidence_readiness'] != 'NOT_VERIFIED':
        raise ValueError('free source retrieval cannot authorize paid work')
    # Keep fetched page content off public logs and out of the ledger. Record
    # per-question routing and source URL digests for subsequent independent review.
    receipt = dict(ledger_sha256=digest, candidate_count=len(names), routed=len(routed),
                   held=held, deferred=deferred, queries=plan['queries'][:36],
                   attempted=result['attempted_queries'], errors=len(result['retrieval_errors']),
                   prepared=result['prepared_candidate_count'], screened=result['question_screened_candidate_count'],
                   authority='UNVERIFIED_FREE_PREPARATION_ONLY',
                   source_checks=[{k:r[k] for k in ('candidate','phrase','decision_target','url','text_sha256','status')}
                                  for r in result['question_screen_receipts'] if r['own_question']])
    Path(output).write_text(json.dumps(receipt, sort_keys=True, indent=2)+'\n')
    print({k:v for k,v in receipt.items() if isinstance(v,int)})
    if not receipt['prepared'] or not receipt['source_checks']:
        raise ValueError('no readable question-linked sources, see preparation receipt')


if __name__ == '__main__':
    prepare(sys.argv[1], sys.argv[2], market_sources.Sources())
