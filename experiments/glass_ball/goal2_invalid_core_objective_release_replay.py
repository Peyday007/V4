"""Extend the exact prior 145-path projection, preserving all unlisted paths.

Prior assembly and delta must come from the existing objective blocked alternatives replay.
No network, release, qualification or business action.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ADD=HERE/'goal2_invalid_core_objective_release_addendum.json'

def sha(raw):return hashlib.sha256(raw).hexdigest()
def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def pins(root):return {p.name:blob(p.read_bytes()) for p in root.iterdir() if p.is_file()}
def pin_sha(p):return sha(json.dumps(p,sort_keys=True,separators=(',',':')).encode())
def require(ok,message):
    if not ok:raise ValueError(message)

def project(parent,prior_delta,owned,emit=None):
    a=json.loads(ADD.read_bytes())
    old=pins(parent);prior=pins(prior_delta);actual=pins(owned)
    require(len(old)==228 and len(prior)==145 and
            pin_sha(old)==a['prior_minimal_source_data_pins_sha256'] and
            pin_sha(prior)==a['prior_release_delta_pins_sha256'],'wrong prior exact assembly/delta')
    require(all(old.get(k)==v for k,v in prior.items()),'prior delta differs from parent assembly')
    changes=a['changes_to_prior_assembled_delta']
    require(set(changes)=={'planning.py','plan_integration.py','test_invalid_core_objective.py'},'unexpected addendum files')
    for k,c in changes.items():
        require(old.get(k)==prior.get(k)==c['prior_assembled_blob'],'stale prior '+k)
        require(actual.get(k)==c['new_blob'],'wrong replacement '+k)
        old[k]=prior[k]=c['new_blob']
    require(old==actual and len(actual)==a['total_minimal_source_data_files'] and
            len(prior)==a['total_release_paths'],'projection mismatch')
    if emit:
        emit.mkdir(parents=True,exist_ok=False)
        for k in prior:(emit/k).write_bytes((owned/k).read_bytes())
        require(pins(emit)==prior,'emitted delta mismatch')
    return dict(release_paths=len(prior),source_data_files=len(old),addendum_sha256=sha(ADD.read_bytes()))

def negative(owned,ledgers,prior_runner_dir,address_runner_dir,routing_runner_dir,review_runner_dir):
    a=json.loads(ADD.read_bytes())
    runner=prior_runner_dir/'goal2_objective_blocked_alternatives_release_replay.py'
    prior=prior_runner_dir/'goal2_objective_blocked_alternatives_release_addendum.json'
    require(sha(runner.read_bytes())==a['prior_runner_sha256'] and
            sha(prior.read_bytes())==a['prior_addendum_sha256'],'prior negative runner changed')
    sys.path.insert(0,str(prior_runner_dir))
    from goal2_objective_blocked_alternatives_release_replay import negative as prior_negative
    return prior_negative(owned,ledgers,address_runner_dir,routing_runner_dir,review_runner_dir)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('parent','prior-delta','owned','prior-runner-dir','address-runner-dir','routing-runner-dir','review-runner-dir'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--emit',type=Path);p.add_argument('--ledgers',type=Path,nargs=3)
    a=p.parse_args();out=project(a.parent.resolve(),a.prior_delta.resolve(),a.owned.resolve(),a.emit.resolve() if a.emit else None)
    if a.ledgers:out['actual_negative_pairs']=negative(a.owned.resolve(),[x.resolve() for x in a.ledgers],a.prior_runner_dir.resolve(),a.address_runner_dir.resolve(),a.routing_runner_dir.resolve(),a.review_runner_dir.resolve())
    print(json.dumps(out,indent=2,sort_keys=True))
