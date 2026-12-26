"""Private CPU-only native preflight packaging for a protected coordinator.

Run in the pinned, credential-free, network-none V4 worker with a read-only
owner-only input mount and separate owner-only writable private-output mount
(as the same execution UID; root in an isolated container is supported). The coordinator must separately authenticate the
complete original source review at the protected gate. No part of this wrapper
asserts identity, accepts a focused/historical substitute, or grants paid work.

Input dir: the five exact role-named NATIVE files. In particular ledger.json
must be the *effective* starting ledger captured at CPU preflight, after the
committed/prior selection or merge, not a later ledger. Do not recreate missing
original bundle/private receipt. Preserve exact input bytes. Only the fixed
allowlisted receipt is emitted on stdout; quote-bearing drafts stay private.

  python -m exclusive_native_runner --mode prepare --inputs /private-inputs \
    --private-output-dir /private-output [--expect-manifest-sha256 DIGEST]
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

import exclusive_task_preflight as adapter
import exclusive_native_prepare as native
import exclusive_task_prepare as prep
from exclusive_task_replay import MAX_FILE, MAX_SOURCE_REQUEST, MAX_TOTAL
from reviewed_source_priority import fingerprint

PROTOCOL = 'gb2_native_private_cpu_receipt_v1'
RESULT_NAME = 'native-preparation-private.json'
MODE = 'PINNED_NATIVE_PROTECTED_INPUTS_FREE_ONLY'
COUNTS = ('native_scoped','outside_native','selected_source_questions',
          'other_source_questions','free_drafts','proposed','paid_ready')
FALSE_FLAGS = ('reviewer_authenticated','requires_task_review','commercial_qualification','rental_authorized')
BLOCK = 1024 * 1024


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _sha(value):
    _require(isinstance(value,str) and re.fullmatch(r'[a-f0-9]{64}',value) is not None,
             'exact lowercase SHA256 required')
    return value


def _json_bytes(value):
    return (json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,
                       separators=(',',':'))+'\n').encode('utf-8')


def _owner_dir(value):
    p=Path(value)
    st=p.stat(follow_symlinks=False)
    _require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid()
             and not st.st_mode&0o077, 'private directory must be owner-only and not a symlink')
    return p.resolve(strict=True)


def _write_private(path, raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as out:
        out.write(raw)


def _copy_pinned(source, target, limit):
    """Copy exact bounded bytes to a private stage; never modify source data."""
    fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as reader:
        orig=os.fstat(reader.fileno())
        _require(stat.S_ISREG(orig.st_mode) and 0<orig.st_size<=limit,
                 'regular bounded original private artifact required')
        h=hashlib.sha256();size=0
        out_fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(out_fd,'wb') as out:
            while True:
                data=reader.read(min(BLOCK,limit+1-size))
                if not data:
                    break
                size+=len(data)
                _require(size<=limit,'private artifact exceeds bound')
                h.update(data)
                out.write(data)
        after=os.fstat(reader.fileno())
        _require(size==orig.st_size==after.st_size and orig.st_mtime_ns==after.st_mtime_ns
                 and orig.st_ctime_ns==after.st_ctime_ns, 'private source artifact changed while being pinned')
    return h.hexdigest(),size


def _public_receipt(result, raw, manifest_sha256, artifacts):
    """Strict allowlist, including validation of every exported variable."""
    _require(result.get('protocol')==adapter.RESULT_PROTOCOL and result.get('mode')==MODE
             and result.get('hold')=='PROTECTED_COORDINATOR_MUST_ASSERT_REAL_INDEPENDENT_REVIEW'
             and result.get('missing_original_inputs')==[]
             and result.get('manifest_sha256')==manifest_sha256
             and result.get('artifact_sha256')==artifacts and set(artifacts)==set(adapter.NATIVE)
             and all(result.get(k) is False for k in FALSE_FLAGS)
             and type(result.get('paid_ready')) is int and result['paid_ready']==0,
             'not an exact native private free-only replay')
    p=result['preparation']
    _require(p.get('protocol')==native.PROTOCOL and all(p.get(k) is False for k in FALSE_FLAGS)
             and p.get('ledger_sha256')==artifacts['ledger']
             and p.get('source_response_fingerprint')==result.get('source_response_fingerprint')
             and 'focus_fingerprint' not in p and 'proposals' not in p,
             'native private draft shape or authority mismatch')
    counts=p['counts']
    _require(set(counts)==set(COUNTS) and all(type(counts[k]) is int and counts[k]>=0 for k in COUNTS)
             and counts['free_drafts']<=counts['native_scoped']
             and counts['free_drafts']==len(p['native_free_drafts'])
             and counts['native_scoped']==len(p['records'])
             and counts['outside_native']==len(p['outside_native'])
             and counts['selected_source_questions']==len(p['native_selected_source_question_ids'])
             and counts['other_source_questions']==len(p['other_source_question_ids'])
             and counts['proposed']==counts['paid_ready']==0,
             'native result count or admission mismatch')
    qcount=result.get('quote_commitments_checked');body_count=result.get('actual_body_quotes_checked')
    _require(type(qcount) is int and qcount>=0 and type(body_count) is int and body_count==qcount
             and body_count<=counts['selected_source_questions']+counts['other_source_questions'],
             'native exact quote denominator mismatch')
    native_fp=_sha(p['native_preparation_fingerprint'])
    _require(native_fp==fingerprint({k:v for k,v in p.items() if k!='native_preparation_fingerprint'}),
             'native preparation fingerprint mismatch')
    # Deliberately no paths, names, task IDs, sources, URLs, raw response,
    # exceptions, descriptions, quote-bearing drafts or arbitrary strings.
    return {'protocol':PROTOCOL,'authority':'PUBLIC_SAFE_NATIVE_COUNTS_AND_HASHES_ONLY',
            'mode':'prepare','hold':'PROTECTED_REVIEW_ASSERTION_REMAINS_REQUIRED',
            'manifest_sha256':_sha(manifest_sha256),
            'artifact_sha256':{role:_sha(artifacts[role]) for role in adapter.NATIVE},
            'effective_starting_ledger_fingerprint':_sha(p['ledger_fingerprint']),
            'bundle_fingerprint':_sha(p['bundle_fingerprint']),
            'source_request_fingerprint':_sha(p['source_request_fingerprint']),
            'source_response_fingerprint':_sha(p['source_response_fingerprint']),
            'source_summary_fingerprint':_sha(p['source_summary_fingerprint']),
            'native_preparation_fingerprint':native_fp,
            'private_result_sha256':hashlib.sha256(raw).hexdigest(),
            'counts':{k:counts[k] for k in COUNTS},'quote_commitments_checked':qcount,
            'actual_body_quotes_checked':body_count, 'reviewer_authenticated':False,
            'requires_task_review':False,'commercial_qualification':False,
            'rental_authorized':False,'paid_ready':0}


def run(input_dir, private_output_dir, *, mode, expected_manifest_sha256=None):
    _require(mode=='prepare','private adapter allowed only in prepare mode')
    if expected_manifest_sha256 is not None:
        _sha(expected_manifest_sha256)
    source=_owner_dir(input_dir); output=_owner_dir(private_output_dir)
    _require(source!=output and not source.is_relative_to(output) and not output.is_relative_to(source),
             'private input and output directories must be separate')
    final=output/RESULT_NAME
    _require(not os.path.lexists(final),'refusing to replace prior private result')
    with tempfile.TemporaryDirectory(prefix='.native-inputs-',dir=output) as scratch:
        staging=Path(scratch);artifacts={};total=0
        for role in adapter.NATIVE:
            limit=(prep.MAX_LEDGER if role=='ledger' else adapter.MAX_BUNDLE if role=='bundle'
                   else MAX_SOURCE_REQUEST if role=='source_request' else MAX_FILE)
            if role not in ('ledger','bundle'):
                limit=min(limit,MAX_TOTAL-total)
            name=role+'.json'
            artifacts[role],size=_copy_pinned(source/name,staging/name,limit)
            if role not in ('ledger','bundle'):
                total+=size
        manifest=_json_bytes({'protocol':adapter.MANIFEST_PROTOCOL,'artifacts':artifacts})
        manifest_sha256=hashlib.sha256(manifest).hexdigest()
        if expected_manifest_sha256 is not None:
            _require(expected_manifest_sha256==manifest_sha256,'independently pinned manifest mismatch')
        _write_private(staging/'preflight-prepare-manifest.json',manifest)
        # Existing replay independently checks the raw hashes and bounded
        # original input structure and refuses wrong scope/quote/receipt.
        result=adapter.replay(staging,manifest_sha256)
        raw=_json_bytes(result)
        public=_public_receipt(result,raw,manifest_sha256,artifacts)
        _write_private(final,raw)
    return public


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',required=True,choices=('prepare',))
    parser.add_argument('--inputs',required=True)
    parser.add_argument('--private-output-dir',required=True)
    parser.add_argument('--expect-manifest-sha256')
    args=parser.parse_args(argv)
    try:
        public=run(args.inputs,args.private_output_dir,mode=args.mode,
                   expected_manifest_sha256=args.expect_manifest_sha256)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError):
        print('native private preparation refused: invalid, missing or unbound input',file=sys.stderr)
        return 1
    sys.stdout.write(_json_bytes(public).decode('utf-8'))
    return 0


if __name__=='__main__':
    sys.exit(main())
