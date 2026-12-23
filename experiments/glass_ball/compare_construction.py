"""Bounded model comparison on identical hypothetical cases and frozen public memory.
No production state writes. Raw receipts are diagnostics, not commercial evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import candidate_quality
import runtime

def compare(model, state, sources, output, infer=runtime.ask):
    output.mkdir(parents=True, exist_ok=True)
    original = state.read_bytes()
    catalog = sources.read_bytes()
    snapshot = output / 'isolated-state.json'
    snapshot.write_bytes(original)
    args = SimpleNamespace(state=str(snapshot), model=model,
        local_chat_url='http://127.0.0.1:8788/v1/chat/completions',
        inference_timeout=180)
    receipt = {'model': model, 'ledger_sha256': hashlib.sha256(original).hexdigest(),
        'source_catalog_sha256': hashlib.sha256(catalog).hexdigest(),
        'authority': 'MODEL_COMPARISON_DIAGNOSTIC_ONLY', 'commercial_qualification': False}
    def save():
        (output / 'comparison.json').write_text(json.dumps(receipt, indent=2))
    def checkpoint(row):
        receipt['open'] = row
        save()
    receipt['open'] = candidate_quality.run_open(args, infer, checkpoint=checkpoint)
    save()
    before = runtime.state_at(snapshot)
    # Two arms use the same immutable ledger/catalog; production screening is
    # exercised without promoting or writing any test hypothesis into live memory.
    runtime.generate_hypotheses(args, json.loads(catalog)['sources'])
    after = runtime.state_at(snapshot)
    assert after['claims'] == before['claims'] and after['cycles'] == before['cycles']
    assert state.read_bytes() == original and sources.read_bytes() == catalog
    receipt['production_path'] = after['discovery_batches'][-1]
    receipt['selection_authority'] = 'INDEPENDENT_SEMANTIC_REVIEW_REQUIRED'
    save()
    print(json.dumps(receipt, indent=2))
    return receipt

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--model',required=True)
    p.add_argument('--state',type=Path,required=True)
    p.add_argument('--sources',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    compare(a.model,a.state,a.sources,a.output)
