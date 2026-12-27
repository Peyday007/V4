"""Verify exact 124-path reviewed projection; no network, model, or ref writes.

Inputs: prior exact 206-file projection and patched exact 207-file projection.
Retain earlier immutable manifests and the prior paired negative runner.
"""
import argparse
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ADD=HERE/'goal2_review_hold_precedence_release_addendum.json'

def sha(data):return hashlib.sha256(data).hexdigest()
def blob(data):return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def require(ok,message):
    if not ok:raise ValueError(message)
def check(root,pins):
    observed={p.name:blob(p.read_bytes()) for p in root.iterdir() if p.is_file()}
    require(observed==pins,'exact source/data mismatch: '+str(sorted(k for k in set(observed)|set(pins) if observed.get(k)!=pins.get(k))))

def project(prior,owned,emit=None):
    add=json.loads(ADD.read_bytes())
    names=['goal2_exact_release_delta_manifest.json','goal2_current_full_assembly_manifest.json',
           'goal2_candidate_coverage_release_addendum.json','goal2_semantic_original_binding_release_addendum.json',
           'goal2_staged_proof_release_addendum.json']
    raw=[(HERE/n).read_bytes() for n in names]
    require({n:sha(b) for n,b in zip(names,raw)}==add['prior_manifests'],'prior manifests changed')
    d,f,*updates=map(json.loads,raw)
    require(add['g1_base']==d['exact_g1_base']==f['g1_head'] and
            all(m['g1_base']==add['g1_base'] for m in updates),'wrong G1 source')
    delta={n:r['new_blob'] for n,r in d['changes'].items()}
    for update in updates:
        for n,r in update['changes_to_prior_assembled_delta'].items():
            require(delta.get(n)==r['prior_assembled_blob'],'stale addendum '+n)
            delta[n]=r['new_blob']
    pins=dict(f['g1'],**delta)
    check(prior,pins)
    changes=add['changes_to_prior_assembled_delta']
    require(set(changes)=={'plan_integration.py','test_review_hold_precedence.py'},'unexpected paths')
    for n,r in changes.items():
        require(pins.get(n)==r['prior_assembled_blob'] and blob((owned/n).read_bytes())==r['new_blob'],'wrong replacement '+n)
        pins[n]=delta[n]=r['new_blob']
    check(owned,pins)
    require(len(delta)==add['total_release_paths'] and len(pins)==add['total_minimal_source_data_files'],'wrong counts')
    if emit is not None:
        emit.mkdir(parents=True,exist_ok=False)
        for n in delta:(emit/n).write_bytes((owned/n).read_bytes())
        check(emit,delta)
    return dict(release_paths=len(delta),source_data_files=len(pins),addendum_sha256=sha(ADD.read_bytes()))

def negative(owned,ledgers):
    add=json.loads(ADD.read_bytes())
    old=HERE/'goal2_staged_proof_release_replay.py'
    require(sha(old.read_bytes())==add['prior_negative_runner_sha256'],'prior negative runner changed')
    from goal2_staged_proof_release_replay import negative as historical_negative
    return historical_negative(owned,ledgers)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prior',type=Path,required=True);p.add_argument('--owned',type=Path,required=True)
    p.add_argument('--emit',type=Path);p.add_argument('--ledgers',type=Path,nargs=3)
    a=p.parse_args();out=project(a.prior.resolve(),a.owned.resolve(),a.emit.resolve() if a.emit else None)
    if a.ledgers:out['actual_negative_pairs']=negative(a.owned.resolve(),[v.resolve() for v in a.ledgers])
    print(json.dumps(out,indent=2,sort_keys=True))
