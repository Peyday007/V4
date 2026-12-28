"""Exact 142-path additive release projection and immutable real negatives.

Reuses the previous exact 141-path projection, verifies changed/unchanged
source bytes, and emits no checkpoint, unrelated code, or live action.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

HERE=Path(__file__).resolve().parent
ADD=HERE/'goal2_review_identity_metadata_release_addendum.json'

def sha(raw):return hashlib.sha256(raw).hexdigest()
def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)

def project(prior,base,mixed,role,delivery,booking,batch,joint,original,refund,exposure,rejection,funding,mixreject,mixclock,sourcecutoff,packetcutoff,reviewlineage,wholecomment,owned,emit=None):
    add=json.loads(ADD.read_bytes())
    before=HERE/'goal2_whole_comment_original_release_addendum.json'
    runner=HERE/'goal2_whole_comment_original_release_replay.py'
    require(sha(before.read_bytes())==add['prior_addendum_sha256'] and
            sha(runner.read_bytes())==add['prior_runner_sha256'],'prior release handoff changed')
    from goal2_whole_comment_original_release_replay import project as prior_project
    from goal2_review_hold_precedence_release_replay import check
    with tempfile.TemporaryDirectory() as t:
        delta_dir=Path(t)/'delta'
        receipt=prior_project(prior,base,mixed,role,delivery,booking,batch,joint,original,refund,exposure,rejection,funding,mixreject,mixclock,sourcecutoff,packetcutoff,reviewlineage,wholecomment,delta_dir)
        require(receipt['release_paths']==141 and receipt['source_data_files']==224,'unexpected prior release size')
        delta={p.name:blob(p.read_bytes()) for p in delta_dir.iterdir() if p.is_file()}
        pins={p.name:blob(p.read_bytes()) for p in wholecomment.iterdir() if p.is_file()}
        changes=add['changes_to_prior_assembled_delta']
        require(set(changes)=={'plan_integration.py','whole_plan_review.py','test_protected_review_identity_metadata.py'},'unexpected changes')
        for name,row in changes.items():
            require(pins.get(name)==delta.get(name)==row['prior_assembled_blob'],'stale projection '+name)
            require(blob((owned/name).read_bytes())==row['new_blob'],'changed replacement '+name)
            pins[name]=delta[name]=row['new_blob']
        check(owned,pins)
        require(len(delta)==add['total_release_paths'] and len(pins)==add['total_minimal_source_data_files'],'wrong release size')
        if emit:
            emit.mkdir(parents=True,exist_ok=False)
            for name in delta:(emit/name).write_bytes((owned/name).read_bytes())
            check(emit,delta)
    return dict(release_paths=len(delta),source_data_files=len(pins),addendum_sha256=sha(ADD.read_bytes()))

def negative(owned,ledgers):
    add=json.loads(ADD.read_bytes())
    require(sha((HERE/'goal2_whole_comment_original_release_replay.py').read_bytes())==add['prior_runner_sha256'],'prior runner changed')
    from goal2_whole_comment_original_release_replay import negative as prior_negative
    return prior_negative(owned,ledgers)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('prior','base','mixed','role','delivery','booking','batch','joint','original','refund','exposure','rejection','funding','mixreject','mixclock','sourcecutoff','packetcutoff','reviewlineage','wholecomment','owned'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--emit',type=Path);p.add_argument('--ledgers',type=Path,nargs=3)
    a=p.parse_args();out=project(a.prior.resolve(),a.base.resolve(),a.mixed.resolve(),a.role.resolve(),a.delivery.resolve(),a.booking.resolve(),a.batch.resolve(),a.joint.resolve(),a.original.resolve(),a.refund.resolve(),a.exposure.resolve(),a.rejection.resolve(),a.funding.resolve(),a.mixreject.resolve(),a.mixclock.resolve(),a.sourcecutoff.resolve(),a.packetcutoff.resolve(),a.reviewlineage.resolve(),a.wholecomment.resolve(),a.owned.resolve(),a.emit.resolve() if a.emit else None)
    if a.ledgers:out['actual_negative_pairs']=negative(a.owned.resolve(),[x.resolve() for x in a.ledgers])
    print(json.dumps(out,indent=2,sort_keys=True))
