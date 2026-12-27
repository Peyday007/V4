"""Exact 123-path projection and optional replay of previously captured negative ledgers.
Use the immutable 205-file prior reconstructed assembly; no live sources, inference or branch writes.
"""
import argparse,hashlib,json,os,re,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def require(x,message):
    if not x:raise ValueError(message)
def check(root,pins):
    current={p.name:blob(p.read_bytes()) for p in root.iterdir() if p.is_file()}
    require(current==pins,'source/data pin mismatch: '+str(sorted(k for k in set(current)|set(pins) if current.get(k)!=pins.get(k))))
def project(prior,owned,emit=None):
    add=json.loads((HERE/'goal2_staged_proof_release_addendum.json').read_bytes())
    names=['goal2_exact_release_delta_manifest.json','goal2_current_full_assembly_manifest.json','goal2_candidate_coverage_release_addendum.json','goal2_semantic_original_binding_release_addendum.json']
    raw=[(HERE/n).read_bytes() for n in names]
    require({n:sha(b) for n,b in zip(names,raw)}==add['prior_manifests'],'prior manifest changed')
    d,f,c,a=map(json.loads,raw)
    require(add['g1_base']==d['exact_g1_base']==f['g1_head']==a['g1_base']==c['g1_base'],'wrong G1 base')
    delta={n:r['new_blob'] for n,r in d['changes'].items()}
    for m in (c,a):
        for n,r in m['changes_to_prior_assembled_delta'].items():
            require(delta.get(n)==r['prior_assembled_blob'],'prior addendum mismatch: '+n)
            delta[n]=r['new_blob']
    pins=dict(f['g1'],**delta);check(prior,pins)
    changes=add['changes_to_prior_assembled_delta']
    require(set(changes)=={'plan_integration.py','test_staged_proof_review_purpose.py'},'unexpected changes')
    for n,r in changes.items():
        require(pins.get(n)==r['prior_assembled_blob'] and blob((owned/n).read_bytes())==r['new_blob'],'wrong owned replacement: '+n)
        pins[n]=delta[n]=r['new_blob']
    check(owned,pins)
    require(len(delta)==add['total_release_paths'] and len(pins)==add['total_minimal_source_data_files'],'wrong file counts')
    if emit is not None:
        emit.mkdir(parents=True,exist_ok=False)
        for n in delta:(emit/n).write_bytes((owned/n).read_bytes())
        check(emit,delta)
    return {'release_paths':len(delta),'source_data_files':len(pins),'addendum_sha256':sha((HERE/'goal2_staged_proof_release_addendum.json').read_bytes())}
def negative(owned,ledgers):
    expected={
      'd9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295':'b7073ee6c6a228a460328e143dc4361dad1803be585e58ca8d5f77e557fcdc99',
      'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc':'93ada2096ea7f5fd1e009e5a4bcd83e5b55a10f70aef8ef86bda2c6496c4de3e',
      '4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d':'5fbc0bc10366738d11ad9c5b4d2ce107ce3f8a53fce3163037519d4e12c8d9e0'}
    require([sha(x.read_bytes()) for x in ledgers]==list(expected),'wrong actual ledgers')
    results=[]
    with tempfile.TemporaryDirectory() as t:
        q=Path(t);goal=q/'goal.json';goal.write_text(json.dumps({'objective':'CONTROLLED runtime projection negative','target':1000,'cap':300,'deadline_days':30,'starting_cash':300,'preproof_cap':50,'target_kind':'net_cash'}))
        p=q/'proposals.json';p.write_text('[]');r=q/'recovery.json';r.write_text('{"protocol":"gb1_plan_receipt_recovery_v1","routes":[]}')
        args=['gb1','--goal',str(goal),'--proposals',str(p),'--gb1-candidate-review','a'*64+':42','--gb1-plan-review','b'*64+':43','--gb1-receipt-recovery',str(r),'--gb1-whole-review-request','--gb1-whole-review-task']
        for ledger,digest in zip(ledgers,expected):
            run=subprocess.run([sys.executable,str(owned/'runtime.py'),*args,'--state',str(ledger)],cwd=q,env=dict(os.environ,PYTHONPATH=str(owned)),capture_output=True,check=True)
            value=json.loads(run.stdout);h=sha(json.dumps(value,sort_keys=True,separators=(',',':')).encode());i=value['current_result']['gb2_integration']
            require(h==expected[digest] and not i['authenticated_qualified_count'] and not i['review_packets'] and i['selected_plan'] is None and value['whole_review_request'] is None and value['whole_review_task'] is None and value['execution_authorized'] is False,'negative changed')
            results.append(dict(ledger_sha256=digest,result_sha256=h,exact_prior_equal=True))
    return results
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prior',type=Path,required=True);p.add_argument('--owned',type=Path,required=True);p.add_argument('--emit',type=Path);p.add_argument('--ledgers',type=Path,nargs=3)
    x=p.parse_args();out=project(x.prior.resolve(),x.owned.resolve(),x.emit.resolve() if x.emit else None)
    if x.ledgers:out['actual_negative_pairs']=negative(x.owned.resolve(),[v.resolve() for v in x.ledgers])
    print(json.dumps(out,indent=2,sort_keys=True))
