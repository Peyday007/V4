"""Credential-free consume of a protected original-run replay packet.

The protected V5 coordinator authenticates GitHub originals before generating
the input and pins all raw file digests. Run this worker network-none with
read-only inputs and a private fresh output. Structural validation cannot
authenticate the original reviewer or confer evidence/qualification authority.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

import native_review_outcomes as outcomes
from reviewed_source_priority import fingerprint,is_hash

MAX_LEDGER=64*1024*1024
MAX_CATALOG=16*1024*1024
MAX_PACKET=64*1024*1024

def read_pinned(path,digest,limit):
    if not is_hash(digest) or path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=limit:
        raise ValueError('missing or unbounded pinned replay input')
    with path.open('rb') as f:raw=f.read(limit+1)
    if len(raw)>limit or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError('changed pinned replay input bytes')
    def pairs(items):
        obj={}
        for k,v in items:
            if k in obj:raise ValueError('duplicate input key')
            obj[k]=v
        return obj
    obj=json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite replay input')))
    if not isinstance(obj,dict):raise ValueError('expected pinned replay object')
    return obj

def apply(ledger,catalog,packet,output,*,ledger_sha256,catalog_sha256,packet_sha256):
    state=read_pinned(ledger,ledger_sha256,MAX_LEDGER)
    sources=read_pinned(catalog,catalog_sha256,MAX_CATALOG)['sources']
    value=read_pinned(packet,packet_sha256,MAX_PACKET)
    if set(value)!={'source','frame'} or not isinstance(sources,list):
        raise ValueError('invalid protected replay input roles')
    updated,counts=outcomes.retain_public_run(state,sources,source=value['source'],frame=value['frame'])
    # Only write after all lanes and exact original state hashes verified.
    # Parent is an ephemeral private output directory managed by V5.
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ValueError('private output directory required')
    raw=json.dumps(updated,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw)
    return {'protocol':'gb2_native_history_replay_summary_v1','authority':'STRUCTURAL_SCHEDULING_REPLAY_ONLY_REQUIRES_PROTECTED_ORIGINAL_AUTHENTICATION',
            'starting_ledger_fingerprint':fingerprint(state),'updated_ledger_fingerprint':fingerprint(updated),
            'output_sha256':hashlib.sha256(raw).hexdigest(),'source_records':counts['source'],'frame_records':counts['frame'],
            'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}

def main():
    p=argparse.ArgumentParser()
    for role in ('ledger','catalog','packet'):
        p.add_argument('--'+role,type=Path,required=True)
        p.add_argument('--expect-'+role+'-sha256',required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    try:
        value=apply(a.ledger,a.catalog,a.packet,a.out,ledger_sha256=a.expect_ledger_sha256,
                    catalog_sha256=a.expect_catalog_sha256,packet_sha256=a.expect_packet_sha256)
        print(json.dumps(value,sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        raise SystemExit('Original native scheduling replay refused; no commercial admission or rental.')

if __name__=='__main__':main()
