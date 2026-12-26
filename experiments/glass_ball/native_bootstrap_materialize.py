"""Apply a reviewed fixed scheduling delta to an exact protected legacy base.

This is an explicit migration/re-anchor, not fresh research or independent
verification. The protected caller supplies exact raw and semantic pins.
No source body, private receipt, or claims are included in the delta.
"""
import argparse
import hashlib
import json
from pathlib import Path
from native_public_replay_runner import read_pinned,_private_dir,_write_new,MAX_LEDGER,MAX_CATALOG
from native_continuation_overlay import _reconstruct,_delta
from reviewed_source_priority import fingerprint,is_hash

PROTOCOL='gb2_native_reviewed_bootstrap_delta_v1'
AUTHORITY='SCHEDULING_ONLY_REQUIRES_PROTECTED_REVIEWED_BASE_ANCHOR'
FIELDS={'protocol','authority','original_ledger_fingerprint','catalog_fingerprint',
        'resulting_ledger_fingerprint','maps','commercial_qualification','rental_authorized','paid_ready'}
MAX_DELTA=16*1024*1024

def _require(ok,msg):
    if not ok:raise ValueError(msg)

def materialize(base,catalog,delta,*,expected_base,expected_catalog,expected_result):
    _require(isinstance(delta,dict) and set(delta)==FIELDS and delta['protocol']==PROTOCOL
             and delta['authority']==AUTHORITY and delta['commercial_qualification'] is False
             and delta['rental_authorized'] is False and type(delta['paid_ready']) is int and delta['paid_ready']==0
             and all(is_hash(x) for x in (expected_base,expected_catalog,expected_result))
             and fingerprint(base)==expected_base==delta['original_ledger_fingerprint']
             and fingerprint(catalog)==expected_catalog==delta['catalog_fingerprint']
             and expected_result==delta['resulting_ledger_fingerprint'],'wrong protected bootstrap delta or pins')
    result=_reconstruct(base,delta['maps'])
    _require(fingerprint(result)==expected_result,'wrong materialized legacy base')
    return result

def export_review_proposal(base,catalog,result):
    """Create candidate delta for independent protected review, not approval."""
    maps=_delta(base,result)
    _require(_reconstruct(base,maps)==result,'cannot represent exact legacy base as reviewed scheduling delta')
    return {'protocol':PROTOCOL,'authority':AUTHORITY,'original_ledger_fingerprint':fingerprint(base),
            'catalog_fingerprint':fingerprint(catalog),'resulting_ledger_fingerprint':fingerprint(result),
            'maps':maps,'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}

def main():
    p=argparse.ArgumentParser()
    for k in ('base','catalog','delta'):
        p.add_argument('--'+k,type=Path,required=True);p.add_argument('--expect-'+k+'-sha256',required=True)
    p.add_argument('--expect-original-fingerprint',required=True);p.add_argument('--expect-catalog-fingerprint',required=True)
    p.add_argument('--expect-result-fingerprint',required=True);p.add_argument('--expect-result-sha256',required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    base=read_pinned(a.base,a.expect_base_sha256,MAX_LEDGER);catalog=read_pinned(a.catalog,a.expect_catalog_sha256,MAX_CATALOG)['sources']
    delta=read_pinned(a.delta,a.expect_delta_sha256,MAX_DELTA)
    result=materialize(base,catalog,delta,expected_base=a.expect_original_fingerprint,
                       expected_catalog=a.expect_catalog_fingerprint,expected_result=a.expect_result_fingerprint)
    raw=json.dumps(result,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    _require(hashlib.sha256(raw).hexdigest()==a.expect_result_sha256,'changed materialized base bytes')
    _private_dir(a.out.parent);_write_new(a.out,raw)

if __name__=='__main__':main()
