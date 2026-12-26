"""Credential-free adapter for original V5 CPU-preflight artifacts.

Only the protected coordinator may assert an authenticated review, handle
repository credentials, or authorize a rental. This adapter accepts pinned
original input bytes in a network-none V4 worker. The private receipt's exact
response fields are mapped to the existing task prepare contract; it is never
a substitute for checking the real independent comment at the protected gate.

Captured public historical inputs can be replayed without any private bytes.
That path is explicitly held and never supplies a live authenticated packet.
The quote-bearing result stays in the private worker.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

import exclusive_task_prepare as prep
import exclusive_native_prepare as native
from exclusive_task_replay import _pinned_json, MAX_FILE, MAX_MANIFEST, MAX_SOURCE_REQUEST, MAX_TOTAL
from reviewed_source_priority import KEYS, DECISIONS, ReviewedSources, digest, fingerprint, flat, is_hash

MANIFEST_PROTOCOL = 'gb2_cpu_preflight_free_preparation_inputs_v1'
RESULT_PROTOCOL = 'gb2_cpu_preflight_free_preparation_v1'
COMMON = ('ledger','focus','source_request','source_summary')
PROTECTED = COMMON + ('bundle','private_receipt')
HISTORICAL = COMMON + ('source_response',)
NATIVE = ('ledger','source_request','source_summary','bundle','private_receipt')
# Exact existing protected V5 input and opaque commitment bounds.
MAX_BUNDLE = 40 * 1024 * 1024
MAX_INDEX = 32 * 1024 * 1024
QUOTE_WORDS = 4
QUOTE_HASH_BYTES = 16
RECEIPT_PROTOCOL = 'gb2_protected_codex_preflight_v2'
RESPONSE_PROTOCOL = 'gb2_codex_external_review_v1'


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _response_from_receipt(request, receipt, summary):
    # This is the canonical response object defined by the actual V5
    # external_receipt contract. Do not create a private receipt from it,
    # or claim the derived object reproduces an unavailable original file.
    _require(set(receipt) == {'protocol','context','bundle_fingerprint',
        'request_fingerprint','responses','reviewer_identity'}
        and receipt['protocol'] == RECEIPT_PROTOCOL
        and receipt['context'] == request['context'] == summary['run_context']
        and receipt['bundle_fingerprint'] == request['bundle_fingerprint'] == summary['bundle_fingerprint']
        and receipt['request_fingerprint'] == fingerprint(request)
        and isinstance(receipt['reviewer_identity'],dict)
        and receipt['reviewer_identity'] == summary['reviewer_identity'],
        'private receipt identity or lineage mismatch')
    body = {'protocol':RESPONSE_PROTOCOL, 'context':receipt['context'],
            'bundle_fingerprint':receipt['bundle_fingerprint'],
            'request_fingerprint':receipt['request_fingerprint'],
            'responses':receipt['responses']}
    _require(fingerprint(body) == receipt['reviewer_identity'].get('body_fingerprint'),
             'private receipt response differs from bound original body')
    return body


def _commercial_rows(request, response, summary):
    """Preserve every exact accepted/question ID, never silently omit a row."""
    _require(list(sorted(response)) == sorted(('protocol','context','bundle_fingerprint','request_fingerprint','responses'))
        and response['protocol'] == RESPONSE_PROTOCOL
        and response['context'] == request['context'] == summary['run_context']
        and response['bundle_fingerprint'] == request['bundle_fingerprint'] == summary['bundle_fingerprint']
        and response['request_fingerprint'] == fingerprint(request)
        and fingerprint(response) == summary['reviewer_identity']['body_fingerprint'],
        'source response identity or lineage mismatch')
    batches, replies = request['batches'], response['responses']
    _require(isinstance(batches,list) and isinstance(replies,list)
             and 1 <= len(batches) == len(replies) == summary['reviewed_batches'] <= 36,
             'source batch accounting mismatch')
    seen=set(); rows=[]; expected=[]
    for batch, reply in zip(batches,replies):
        _require(isinstance(batch,list) and isinstance(reply,dict) and set(reply)=={'decisions'}
                 and isinstance(reply['decisions'],list), 'invalid source decision batch')
        indexed={d['id']:d for d in reply['decisions']}
        ids=[q['id'] for q in batch]
        _require(len(indexed)==len(reply['decisions'])==len(set(ids))==len(ids)
                 and set(indexed)==set(ids),'incomplete source decision set')
        for q in batch:
            if q['id'].startswith('control') or q.get('candidate')=='__CONTROL__':
                continue  # protected coordinator owns control adjudication
            ident=q['id']; d=indexed[ident]
            _require(ident not in seen and all(isinstance(q.get(k),str) and q[k] for k in KEYS)
                     and ident==fingerprint([q[k] for k in KEYS])
                     and isinstance(q.get('source_kind'),str) and q['source_kind']
                     and set(d)=={'id','decision','quote','reason'}
                     and all(isinstance(v,str) for v in d.values())
                     and d['decision'] in DECISIONS|{'INSUFFICIENT'},
                     'ambiguous or unbound source decision')
            seen.add(ident)
            quote=flat(d['quote'])
            _require((d['decision']=='INSUFFICIENT' and not quote) or
                     (d['decision'] in DECISIONS and QUOTE_WORDS<=len(quote.split())<=25),
                     'missing actual bounded source quote')
            rows.append((q,d,quote))
            if d['decision'] in DECISIONS:
                expected.append({'candidate':q['candidate'],'question_sha256':ident,
                    'source_sha256':q['text_sha256'],'quote_sha256':digest(quote),
                    'decision':d['decision']})
    _require(expected==summary['accepted'] and
             len({r['candidate'] for r in expected})==summary['ready_candidate_count'],
             'summary differs from full exact source decision set')
    return rows


def _window(quote, sha):
    words=flat(quote).split()
    return b''.join(hashlib.sha256(bytes.fromhex(sha)+' '.join(words[i:i+QUOTE_WORDS]).encode()).digest()[:QUOTE_HASH_BYTES]
                    for i in range(max(0,len(words)-QUOTE_WORDS+1)))


def _verify_commitments(request, rows):
    """Opaque original quote-index consistency only, not source/identity proof."""
    indexes=request.get('quote_window_indexes')
    _require(isinstance(indexes,dict), 'missing original quote commitments')
    needed={q['text_sha256'] for q,_,_ in rows}
    _require(set(indexes)==needed and all(is_hash(h) for h in needed),
             'quote commitments mismatch exact source identities')
    decoded={};total=0
    for sha,encoded in indexes.items():
        _require(isinstance(encoded,str) and len(encoded)<=((MAX_INDEX+2)//3)*4,
                 'unbounded source quote commitment')
        raw=base64.b64decode(encoded,validate=True)
        total+=len(raw)
        _require(total<=MAX_INDEX and len(raw)%QUOTE_HASH_BYTES==0,
                 'unbounded or malformed source quote commitments')
        decoded[sha]=raw
    for q,_,quote in rows:
        if not quote:
            continue
        needle=_window(quote,q['text_sha256'])
        raw=decoded[q['text_sha256']]
        pos=raw.find(needle)
        while pos>=0 and pos%QUOTE_HASH_BYTES:
            pos=raw.find(needle,pos+1)
        _require(pos>=0,'actual source quote missing from original commitment')


def _verify_bundle(bundle, focus, request, summary, rows):
    # Reuse G1 source-routing contract (body hash, admitted scope and frame).
    reviewed=ReviewedSources(bundle, request, summary, native_prepare_only=(focus is None))
    if focus is None:
        _require('focus' not in bundle and isinstance(bundle.get('native_decisive_source_tasks'),list),
                 'original default CPU bundle lacks exact native selection metadata')
    else:
        _require(bundle.get('focus')=={'manifest_fingerprint':fingerprint(focus),
                               'names':list(focus['focus'])},
                 'protected CPU bundle not bound to this exact focus')
    _require(len(reviewed.rows)==sum(bool(quote) for _,_,quote in rows),
             'protected source routing denominator mismatch')
    candidates={c['name']:c for c in bundle['candidates']}
    pages={(p['kind'],p['url'],p['text_sha256']):p for p in bundle['pages']}
    _require(len(candidates)==len(bundle['candidates']), 'duplicate prepared candidate')
    screen={tuple(r.get(k) for k in KEYS) for r in bundle['question_screen_receipts']
            if r.get('own_question') and r.get('decision_target')}
    # Include unaccepted questions too: retained uncertain work must not be
    # accidentally bound to another candidate or another transaction.
    for q,_,quote in rows:
        c=candidates.get(q['candidate']);page=pages.get((q['source_kind'],q['url'],q['text_sha256']))
        frame=(c.get('frame') or {}) if c is not None else {}
        scope_bound=(isinstance(frame,dict) and isinstance(q.get('buyer'),str)
                     and isinstance(q.get('transaction'),str)
                     and flat(q['buyer'])==flat(frame.get('customer'))
                     and flat(q['transaction'])==flat(frame.get('job')))
        # Default source review also includes ordinary unframed questions.
        # The originally unaccepted rows remain outside native task selection;
        # never allow an affirmative quote or any focused packet to use a
        # blank payer/unit. Preserve the exact full review denominator.
        complete_scope=bool(flat(q.get('buyer')) and flat(q.get('transaction')))
        _require(c is not None and page is not None
                 and q['url'] in bundle['candidate_pages'].get(q['candidate'],[])
                 and tuple(q[k] for k in KEYS) in screen
                 and any((a.get('kind'),flat(a.get('phrase')).lower(),a.get('decision_target'))==
                         (q['kind'],flat(q['phrase']).lower(),q['decision_target']) for a in c['queries'])
                 and scope_bound and (complete_scope or (focus is None and not quote)),
                  'source question not bound to actual prepared scope')
        if quote:
            _require(quote in flat(page['text']), 'actual bounded source quote missing from prepared body')


def replay(directory, manifest_sha256):
    """Exact pinned read-only transport; no repository token/request needed."""
    p=Path(directory)
    manifest,_=_pinned_json(p,'preflight-prepare-manifest.json',manifest_sha256,MAX_MANIFEST)
    _require(set(manifest)=={'protocol','artifacts'} and manifest['protocol']==MANIFEST_PROTOCOL,
             'exact CPU preflight adapter manifest required')
    artifacts=manifest['artifacts']
    _require(isinstance(artifacts,dict) and set(artifacts) in (set(PROTECTED),set(HISTORICAL),set(NATIVE)),
             'exact full protected or historical-only artifact roles required')
    is_native=set(artifacts)==set(NATIVE)
    protected=is_native or set(artifacts)==set(PROTECTED)
    roles=NATIVE if is_native else PROTECTED if protected else HISTORICAL
    data={};total=0
    for role in roles:
        limit=(prep.MAX_LEDGER if role=='ledger' else MAX_BUNDLE if role=='bundle'
               else MAX_SOURCE_REQUEST if role=='source_request' else MAX_FILE)
        if role not in ('ledger','bundle'):
            limit=min(limit,MAX_TOTAL-total)
        obj,size=_pinned_json(p,role+'.json',artifacts[role],limit)
        data[role]=obj
        if role not in ('ledger','bundle'):
            total+=size
    request,summary=data['source_request'],data['source_summary']
    response=(_response_from_receipt(request,data['private_receipt'],summary) if protected
              else data['source_response'])
    rows=_commercial_rows(request,response,summary)
    _verify_commitments(request,rows)
    if protected:
        _verify_bundle(data['bundle'],data.get('focus'),request,summary,rows)
    result=(native.prepare(data['ledger'],data['bundle'],request,response,summary,rows,ledger_sha256=artifacts['ledger'])
            if is_native else prep.prepare(data['ledger'],data['focus'],request,response,summary,ledger_sha256=artifacts['ledger']))
    return {'protocol':RESULT_PROTOCOL,'authority':'CPU_FREE_PREPARATION_STRUCTURE_ONLY_NOT_AUTHENTICATED',
            'mode':'PINNED_NATIVE_PROTECTED_INPUTS_FREE_ONLY' if is_native else 'PINNED_PROTECTED_INPUTS_STRUCTURAL_ONLY' if protected else 'HISTORICAL_CAPTURE_ONLY',
            'missing_original_inputs':[] if protected else ['bundle','private_receipt'],
            'hold':'PROTECTED_COORDINATOR_MUST_ASSERT_REAL_INDEPENDENT_REVIEW'
                if protected else 'HISTORICAL_ONLY_PRIVATE_INPUTS_UNAVAILABLE',
            'manifest_sha256':manifest_sha256,'artifact_sha256':artifacts,
            'source_response_fingerprint':fingerprint(response),
            'quote_commitments_checked':sum(bool(q) for _,_,q in rows),
            'actual_body_quotes_checked':sum(bool(q) for _,_,q in rows) if protected else None,
            'preparation':result,'reviewer_authenticated':False,'requires_task_review':False,
            'rental_authorized':False,'commercial_qualification':False,'paid_ready':0}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input_dir');parser.add_argument('manifest_sha256')
    args=parser.parse_args(argv)
    try: result=replay(args.input_dir,args.manifest_sha256)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):
        print('CPU preflight preparation refused: invalid, oversized or unbound inputs',file=sys.stderr)
        return 1
    print(json.dumps(result,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')))
    return 0


if __name__=='__main__':
    sys.exit(main())
