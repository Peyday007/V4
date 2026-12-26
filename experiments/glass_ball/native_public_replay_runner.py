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
import stat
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

def _private_dir(path):
    if path.is_symlink():raise ValueError('private output directory required')
    info=path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError('owner-only output directory required')


def _write_new(path,raw):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
    except BaseException:
        path.unlink()
        raise


def _apply(ledger,catalog,packet,output,*,ledger_sha256,catalog_sha256,packet_sha256,positive_work_out=None,next_selection_at=None):
    state=read_pinned(ledger,ledger_sha256,MAX_LEDGER)
    sources=read_pinned(catalog,catalog_sha256,MAX_CATALOG)['sources']
    value=read_pinned(packet,packet_sha256,MAX_PACKET)
    roles=set(value)
    extended=roles in ({'source','frame','transport'},{'source','frame','transport','pending_reviews'})
    if (roles!={'source','frame'} and not extended) or not isinstance(sources,list):
        raise ValueError('invalid protected replay input roles')
    if extended:
        import native_transport_replay as transport
        lane=value['transport']
        if not isinstance(lane,dict) or set(lane)!={'receipt','origin'}:
            raise ValueError('exact authenticated transport lane required')
        origin=lane['origin']
        for kind in ('source','frame'):
            if value[kind] is None:continue
            ctx=value[kind]['request']['context']
            if (ctx['GITHUB_RUN_ID'],ctx['GITHUB_RUN_ATTEMPT'],ctx['GITHUB_SHA'])!=(origin['run_id'],origin['run_attempt'],origin['producer_sha']):
                raise ValueError('mixed original transport/review run contexts')
            if value[kind]['request']['bundle_fingerprint']!=lane['receipt']['bundle_fingerprint']:
                raise ValueError('mixed original transport/review bundle fingerprints')
        # All lanes bind the SAME starting ledger, never sequentially rebuilt
        # against a partially applied state. Transport alone is meaningful on
        # a real completed fetch step even if no review could be requested.
        transport_state=transport.retain(state,sources,lane['receipt'],origin)
    if extended and value['source'] is None and value['frame'] is None:
        import copy
        updated=copy.deepcopy(state);counts={'source':0,'frame':0}
    else:
        updated,counts=outcomes.retain_public_run(state,sources,source=value['source'],frame=value['frame'],
            transport_lane=lane if extended else None,transport_state=transport_state if extended else None)
    if extended:
        # Transport may also preserve native discovery metadata. Both review
        # and discovery append to the SAME original source history; merge by
        # immutable record ID without dropping either lane.
        updated[transport.HISTORY]=transport_state[transport.HISTORY]
        for key in ('public_discovery_leads','search_receipts'):
            if key in transport_state:updated[key]=transport_state[key]
        for key,record in transport_state.get('native_source_receipt_history',{}).items():
            if updated.setdefault('native_source_receipt_history',{}).setdefault(key,record)!=record:
                raise ValueError('conflicting original discovery / review history')
        if 'pending_reviews' in value:
            import native_pending_review as pending
            updated=pending.retain(updated,lane['receipt'],origin,value['pending_reviews'],source=value['source'],frame=value['frame'])
    # A positive source review must not disappear when the ephemeral original
    # prepare job ends. Rebuild a private free-work packet from exact originals.
    source=value['source'];work=None
    if source is not None and source['summary']['accepted']:
        if positive_work_out is None:
            raise ValueError('accepted reviewed source context requires private positive work output')
        work=outcomes.positive_work(state,sources,source['request'],source['response'],source['summary'])
        if extended:
            updated=transport.retain_pending_work(updated,work,origin)
            import native_positive_consumer as consumer
            identity=source['summary']['reviewer_identity']
            source_origin={'run_id':origin['run_id'],'run_attempt':origin['run_attempt'],
                           'producer_sha':origin['producer_sha'],'review_comment_id':identity['id'],
                           'reviewer_id':identity['reviewer_id'],'review_issue':identity['issue']}
            # Original-lane structural rederivation uses the original clock.
            # The NEXT task link must see the just-retained source and late
            # frame review; their actual review times are never overwritten.
            if next_selection_at is not None:
                from native_selection_clock import at,parse
                minimum=[parse(origin['completed_at']),parse(identity['created_at'])]
                if value['frame'] is not None:minimum.append(parse(value['frame']['reviewed_at']))
                if parse(next_selection_at)<max(minimum):
                    raise ValueError('next selection predates authenticated original review/transport completion')
                with at(next_selection_at):
                    updated,intake=consumer.consume(updated,sources,work,source_origin)
            else:
                updated,intake=consumer.consume(updated,sources,work,source_origin)
    # Only write after all lanes and all original/positive question accounting
    # validate. Never put the source quote or private draft into public stdout.
    _private_dir(output.parent)
    if positive_work_out is not None:
        if positive_work_out.parent.resolve()!=output.parent.resolve() or positive_work_out.resolve()==output.resolve():
            raise ValueError('separate positive work path in same owner-only directory required')
        _private_dir(positive_work_out.parent)
    raw=json.dumps(updated,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    work_raw=json.dumps(work,sort_keys=True,ensure_ascii=False,allow_nan=False).encode() if work is not None else None
    work_written=False
    try:
        if work_raw is not None:
            _write_new(positive_work_out,work_raw);work_written=True
        _write_new(output,raw)
    except BaseException:
        if work_written:positive_work_out.unlink()
        raise
    return {'protocol':'gb2_native_history_replay_summary_v1','authority':'STRUCTURAL_SCHEDULING_REPLAY_ONLY_REQUIRES_PROTECTED_ORIGINAL_AUTHENTICATION',
            'starting_ledger_fingerprint':fingerprint(state),'updated_ledger_fingerprint':fingerprint(updated),
            'output_sha256':hashlib.sha256(raw).hexdigest(),'source_records':counts['source'],'frame_records':counts['frame'],
                        'positive_free_tasks':len(work['tasks']) if work else 0,
            'unrouted_positive_questions':len(work['unrouted']) if work else 0,
            'positive_work_sha256':hashlib.sha256(work_raw).hexdigest() if work_raw is not None else None,
            **({'transport_records':len(lane['receipt']['records']),
                'pending_positive_records':len(updated.get(transport.PENDING,{})),
                'pending_review_lane_count':len(value.get('pending_reviews',[])),
                'literal_extracted_count':sum(r['literal_reference'] is not None for r in intake['results']) if work else 0} if extended else {}),
            'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}

def apply(ledger,catalog,packet,output,*,ledger_sha256,catalog_sha256,packet_sha256,positive_work_out=None,selection_at=None,next_selection_at=None):
    """Reconstruct the original selection clock when a protected caller has authenticated it.

    Legacy calls remain byte-compatible. This context cannot authenticate a
    timestamp or authorize review, research, qualification or rent.
    """
    args=dict(ledger_sha256=ledger_sha256,catalog_sha256=catalog_sha256,
              packet_sha256=packet_sha256,positive_work_out=positive_work_out,next_selection_at=next_selection_at)
    if selection_at is None:
        if next_selection_at is not None:raise ValueError('next clock without original clock')
        return _apply(ledger,catalog,packet,output,**args)
    from native_selection_clock import at
    if next_selection_at is None:raise ValueError('original replay clock requires separately recorded next selection clock')
    from native_selection_clock import parse
    if parse(next_selection_at)<parse(selection_at):raise ValueError('next selection predates original')
    with at(selection_at):
        return _apply(ledger,catalog,packet,output,**args)


def main():
    p=argparse.ArgumentParser()
    for role in ('ledger','catalog','packet'):
        p.add_argument('--'+role,type=Path,required=True)
        p.add_argument('--expect-'+role+'-sha256',required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--positive-work-out',type=Path);p.add_argument('--selection-at');p.add_argument('--next-selection-at');a=p.parse_args()
    try:
        value=apply(a.ledger,a.catalog,a.packet,a.out,ledger_sha256=a.expect_ledger_sha256,
                    catalog_sha256=a.expect_catalog_sha256,packet_sha256=a.expect_packet_sha256,positive_work_out=a.positive_work_out,selection_at=a.selection_at,next_selection_at=a.next_selection_at)
        print(json.dumps(value,sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        raise SystemExit('Original native scheduling replay refused; no commercial admission or rental.')

if __name__=='__main__':main()
