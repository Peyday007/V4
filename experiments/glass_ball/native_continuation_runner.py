"""Credential-free cumulative replay worker; protected caller pins raw inputs.

No arbitrary predecessor selection, source review authentication, evidence
admission, network credentials, or rental. It writes the reconstructed
private ledger and a public-safe overlay only after exact reconstruction.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

import native_continuation_overlay as overlay
import native_public_replay_runner as replay
from native_selection_clock import parse
from reviewed_source_priority import fingerprint,is_hash

MAX_OVERLAY=16*1024*1024

def _raw(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()

def _sha(raw):
    return hashlib.sha256(raw).hexdigest()

def _require(ok,msg):
    if not ok:raise ValueError(msg)

def advance(base_path,catalog_path,packet_path,output_dir,*,base_sha256,catalog_sha256,packet_sha256,
            expected_starting_state,selection_at,next_selection_at,previous_path=None,
            previous_sha256=None,previous_fingerprint=None):
    """Replay one completed authenticated predecessor, never invent missing history.

    All input hashes originate in protected V5. For bootstrap, the protected
    fixed base is exact starting state. A previous cumulative overlay is
    required when an expected original starting state differs from that base.
    """
    base=replay.read_pinned(base_path,base_sha256,replay.MAX_LEDGER)
    catalogue=replay.read_pinned(catalog_path,catalog_sha256,replay.MAX_CATALOG)
    catalog=catalogue['sources'];_require(isinstance(catalog,list),'invalid native catalog')
    packet=replay.read_pinned(packet_path,packet_sha256,replay.MAX_PACKET)
    _require(set(packet) in ({'source','frame','transport'},{'source','frame','transport','pending_reviews'}) and isinstance(packet['transport'],dict)
             and set(packet['transport'])=={'receipt','origin'},'new continuation requires complete protected transport lane')
    origin=packet['transport']['origin'];receipt=packet['transport']['receipt']
    _require(is_hash(expected_starting_state),'explicit authenticated original state fingerprint required')
    _require(parse(selection_at)<=parse(origin['completed_at'])<=parse(next_selection_at),
             'misordered original and next selection clocks')
    if packet['source'] is not None:
        _require(parse(packet['source']['summary']['reviewer_identity']['created_at'])<=parse(next_selection_at),'next selection predates original source review')
    if packet['frame'] is not None:
        _require(parse(packet['frame']['reviewed_at'])<=parse(next_selection_at),'next selection predates original frame review')
    if previous_path is None:
        _require(previous_sha256 is None and previous_fingerprint is None,'missing pinned original starting overlay')
        before=base;previous=None
    else:
        previous=replay.read_pinned(previous_path,previous_sha256,MAX_OVERLAY)
        before=overlay.restore(base,catalog,previous,expected_sha256=previous_fingerprint)
    _require(fingerprint(before)==expected_starting_state==receipt['ledger_fingerprint']
             and receipt['catalog_fingerprint']==fingerprint(catalog),'original starting state/catalog mismatch')
    replay._private_dir(output_dir)
    with tempfile.TemporaryDirectory(prefix='native-replay-',dir=output_dir) as d:
        temp=Path(d);before_raw=_raw(before)
        replay._write_new(temp/'before.json',before_raw)
        result=replay.apply(temp/'before.json',catalog_path,packet_path,temp/'after.json',
            ledger_sha256=_sha(before_raw),catalog_sha256=catalog_sha256,
            packet_sha256=packet_sha256,positive_work_out=temp/'positive-work.json',
            selection_at=selection_at,next_selection_at=next_selection_at)
        after=replay.read_pinned(temp/'after.json',result['output_sha256'],replay.MAX_LEDGER)
        manifest=overlay.export(base,catalog,after,origin=origin,selection_at=selection_at,
                                previous=previous,expected_previous_sha256=previous_fingerprint)
        semantic=fingerprint(manifest);raw=_raw(manifest)
        _require(len(raw)<=MAX_OVERLAY,'cumulative overlay exceeds protected bound; re-anchor required')
        _require(overlay.restore(base,catalog,manifest,expected_sha256=semantic)==after,
                 'cumulative scheduling overlay does not reconstruct prior replay')
        writes=[('ledger.json',_raw(after)),('starting-overlay.json',raw)]
        # Raw source work is owner-only and NEVER uploaded with the overlay.
        if (temp/'positive-work.json').is_file():
            work=(temp/'positive-work.json').read_bytes()
            _require(_sha(work)==result['positive_work_sha256'],'changed private positive-work packet')
            writes.append(('private-positive-work.json',work))
        committed=[]
        try:
            for name,body in writes:
                replay._write_new(output_dir/name,body);committed.append(output_dir/name)
        except BaseException:
            for path in committed:path.unlink()
            raise
    return {'protocol':'gb2_native_continuation_summary_v1','authority':overlay.AUTHORITY,
            'generation':manifest['generation'],'base_fingerprint':manifest['base_sha256'],
            'catalog_fingerprint':manifest['catalog_sha256'],'ledger_fingerprint':manifest['state_sha256'],
            'ledger_sha256':result['output_sha256'],'starting_overlay_sha256':_sha(raw),
            'starting_overlay_fingerprint':semantic,'previous_overlay_fingerprint':previous_fingerprint,
            'selection_at':next_selection_at,'original_selection_at':selection_at,
            'source_records':result['source_records'],'frame_records':result['frame_records'],
            'transport_records':result['transport_records'],'pending_review_lane_count':result.get('pending_review_lane_count',0),'positive_free_tasks':result['positive_free_tasks'],
            'unrouted_positive_questions':result['unrouted_positive_questions'],
            'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}

def main():
    p=argparse.ArgumentParser()
    for role in ('base','catalog','packet'):
        p.add_argument('--'+role,type=Path,required=True)
        p.add_argument('--expect-'+role+'-sha256',required=True)
    p.add_argument('--previous',type=Path);p.add_argument('--expect-previous-sha256')
    p.add_argument('--expect-previous-fingerprint');p.add_argument('--expect-starting-state',required=True)
    p.add_argument('--selection-at',required=True);p.add_argument('--next-selection-at',required=True)
    p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    try:
        summary=advance(a.base,a.catalog,a.packet,a.output_dir,base_sha256=a.expect_base_sha256,
            catalog_sha256=a.expect_catalog_sha256,packet_sha256=a.expect_packet_sha256,
            expected_starting_state=a.expect_starting_state,selection_at=a.selection_at,next_selection_at=a.next_selection_at,
            previous_path=a.previous,previous_sha256=a.expect_previous_sha256,
            previous_fingerprint=a.expect_previous_fingerprint)
        print(json.dumps(summary,sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        raise SystemExit('Native continuation refused; no commercial admission or rental.')

if __name__=='__main__':main()
