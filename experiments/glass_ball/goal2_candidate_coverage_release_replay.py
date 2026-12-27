"""Replay exact 120-path historical delta plus narrowly scoped two-file addendum.
Use goal2_exact_release_delta_replay.py first to reconstruct prior 203-file
assembly. No G1/production branch write; no model/network call.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent

def sha(raw):return hashlib.sha256(raw).hexdigest()
def blob(raw):return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
def require(valid,why):
    if not valid:raise ValueError(why)
def check(root,pins):
    require({p.name:blob(p.read_bytes()) for p in root.iterdir() if p.is_file()}==pins,'exact file set/blob mismatch: '+str(root))

def replay(prior,owned,ledgers,archive,log,*,verify_only=False,negative_only=False,emit=None):
    paths=['goal2_exact_release_delta_manifest.json','goal2_current_full_assembly_manifest.json','goal2_candidate_coverage_release_addendum.json']
    dr,fr,ar=[(HERE/p).read_bytes() for p in paths]
    d,f,a=map(json.loads,(dr,fr,ar))
    require(a['protocol']=='gb1_exact_release_delta_addendum_v1' and a['prior_delta_sha256']==sha(dr)
        and a['prior_full_manifest_sha256']==sha(fr) and a['g1_base']==d['exact_g1_base']==f['g1_head'],'wrong base')
    require(set(a['changes_to_prior_assembled_delta'])=={'plan_integration.py','test_whole_candidate_coverage.py'},'wrong addendum')
    pins=dict(f['g1'],**{k:v['new_blob'] for k,v in d['changes'].items()})
    check(prior,pins)
    changes=dict(d['changes'])
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)/'experiments/glass_ball';shutil.copytree(prior,src,ignore=shutil.ignore_patterns('__pycache__'))
        for n,c in a['changes_to_prior_assembled_delta'].items():
            require(pins.get(n)==c['prior_assembled_blob'],'stale addendum: '+n)
            raw=(owned/n).read_bytes();require(blob(raw)==c['new_blob'],'wrong owned blob: '+n)
            (src/n).write_bytes(raw);pins[n]=c['new_blob']
            changes[n]={'new_blob':c['new_blob']}
        check(src,pins)
        require(len(pins)==a['total_minimal_source_data_files'] and len(changes)==a['total_release_paths'],'wrong coverage')
        if emit:
            emit.mkdir(parents=True,exist_ok=False)
            for n,c in changes.items():(emit/n).write_bytes((src/n).read_bytes())
            check(emit,{n:c['new_blob'] for n,c in changes.items()})
        out={'addendum_sha256':sha(ar),'source_data_files':len(pins),'release_paths':len(changes)}
        if verify_only:return out
        # Preserve the exact three real-ledger stale-reference CLI outputs.
        q=Path(td)
        goal=q/'goal.json';goal.write_text(json.dumps({'objective':'CONTROLLED runtime projection negative','target':1000,'cap':300,'deadline_days':30,'starting_cash':300,'preproof_cap':50,'target_kind':'net_cash'}))
        proposals=q/'proposals.json';proposals.write_text('[]')
        recovery=q/'recovery.json';recovery.write_text('{"protocol":"gb1_plan_receipt_recovery_v1","routes":[]}')
        expected={
            'd9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295':'b7073ee6c6a228a460328e143dc4361dad1803be585e58ca8d5f77e557fcdc99',
            'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc':'93ada2096ea7f5fd1e009e5a4bcd83e5b55a10f70aef8ef86bda2c6496c4de3e',
            '4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d':'5fbc0bc10366738d11ad9c5b4d2ce107ce3f8a53fce3163037519d4e12c8d9e0'}
        require([sha(x.read_bytes()) for x in ledgers]==list(expected),'wrong real replay inputs')
        require(sha(archive.read_bytes())==a['external_real_test_inputs']['E2_illustrative_archive_sha256'],'wrong E-2 archive')
        env=dict(os.environ,PYTHONPATH=str(src),GOAL2_REAL_LEDGER=str(ledgers[0]),GOAL2_LATEST_NATIVE_LEDGER=str(ledgers[2]),GOAL2_WORK_ARCHIVE=str(archive))
        env.pop('PYTHONOPTIMIZE',None)
        out['actual_negative_pairs']=[]
        args=['gb1','--goal',str(goal),'--proposals',str(proposals),'--gb1-candidate-review','a'*64+':42','--gb1-plan-review','b'*64+':43','--gb1-receipt-recovery',str(recovery),'--gb1-whole-review-request','--gb1-whole-review-task']
        for ledger,digest in zip(ledgers,expected):
            r=subprocess.run([sys.executable,str(src/'runtime.py'),*args,'--state',str(ledger)],cwd=q,env=env,capture_output=True,check=True)
            value=json.loads(r.stdout);h=sha(json.dumps(value,sort_keys=True,separators=(',',':')).encode())
            i=value['current_result']['gb2_integration']
            require(h==expected[digest] and not i['authenticated_qualified_count'] and not i['review_packets']
                and i['selected_plan'] is None and value['whole_review_task'] is None and value['execution_authorized'] is False,'actual negative changed')
            out['actual_negative_pairs'].append({'ledger_sha256':digest,'result_sha256':h,'exact_prior_equal':True})
        if negative_only:return out
        r=subprocess.run([sys.executable,'-m','unittest','discover','-v'],cwd=src,env=env,capture_output=True)
        raw=r.stdout+r.stderr;log.write_bytes(raw)
        report=raw.decode(errors='replace')
        require(r.returncode==0 and not re.search(r'^OK \(skipped=',report,re.M),'unresolved test failures/skips')
        out.update(tests=int(re.findall(r'^Ran (\d+) tests? in ',report,re.M)[-1]),full_log_sha256=sha(raw),authority=a['authority'])
        return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('prior_assembled','owned_source','d9','c8','native','archive','log'):p.add_argument(n,type=Path)
    p.add_argument('--verify-only',action='store_true');p.add_argument('--negative-only',action='store_true');p.add_argument('--emit',type=Path)
    x=p.parse_args()
    print(json.dumps(replay(x.prior_assembled.resolve(),x.owned_source.resolve(),[x.d9.resolve(),x.c8.resolve(),x.native.resolve()],
        x.archive.resolve(),x.log.resolve(),verify_only=x.verify_only,negative_only=x.negative_only,emit=x.emit.resolve() if x.emit else None),sort_keys=True,indent=2))
