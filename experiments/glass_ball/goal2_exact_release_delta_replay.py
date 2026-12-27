"""Reproduce the minimal reviewable GB1 release delta, without writing a peer ref.

The earlier full assembly included historical G2 scripts/receipts not intended
for release. Use its verified byte pins, but materialize only the 120 named
changes on the exact G1 source/data base. The two additional files are test
dependencies, not production logic. No model, network, release, or authority.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from goal2_current_full_assembly_replay import blob, sha

HERE=Path(__file__).resolve().parent
PRIOR=HERE/'goal2_current_full_assembly_manifest.json'
DELTA=HERE/'goal2_exact_release_delta_manifest.json'
RED_ERRORS={'test_scalar_delivery','test_exact_captured_archive_is_not_proof_of_claimed_funding',
            'test_nontext_bytes_with_claimed_text_locator_do_not_resolve'}
DEPENDENCIES={'goal2_captured_dossiers.py','goal2_receipt_role_replay_receipt.json'}


def require(condition,message):
    if not condition: raise ValueError(message)


def exact(path,pin):
    value=path.read_bytes()
    require(blob(value)==pin,f'wrong exact source bytes: {path}')
    return value


def verify(root,pins):
    # Only inspect regular input names in the reconstructed temporary tree.
    # Ignore Python's generated cache directory, not extra source or data.
    names={p.name for p in root.iterdir() if p.is_file()}
    require(names==set(pins),f'unexpected/missing input names: {sorted(names ^ set(pins))}')
    for name,pin in pins.items():exact(root/name,pin)


def run(g2,g1,overlay,ledger,native,archive,mode,log,compare=None,emit=None):
    prior_raw=PRIOR.read_bytes()
    m=json.loads(prior_raw);d=json.loads(DELTA.read_bytes())
    require(d['protocol']=='gb1_exact_reviewable_release_delta_v1','wrong delta protocol')
    require(sha(prior_raw)==d['prior_full_assembly_manifest_sha256'],'stale assembly manifest')
    require(d['exact_g1_base']==m['g1_head'] and d['preserve_all_unlisted_paths'] is True,'wrong base')
    require(set(d['changes'])==set(m['source_change_set'])|set(m['test_expectation_migration'])|
            {n for n in m['assembled'] if n.startswith('test_') and n not in m['g1']}|DEPENDENCIES,
            'delta does not match exact change set')
    changes=d['changes']
    for name,c in changes.items():
        require(c['prior_blob']==m['g1'].get(name) and c['new_blob']==m['assembled'][name],f'stale delta pin: {name}')
    for name,p in [('D9_ledger_sha256',ledger),('native_ledger_sha256',native),('E2_illustrative_archive_sha256',archive)]:
        require(sha(p.read_bytes())==d['external_real_test_inputs'][name],f'wrong replay input: {name}')
    require(blob(native.read_bytes())==m['g1']['public-research-state.json'],'native ledger must be exact G1 state')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);src=root/'experiments/glass_ball';src.mkdir(parents=True)
        for name,pin in m['g1'].items():
            # Overlay is only for reconstructing an exact historical source
            # from retained verified copies. An absent overlay is normal.
            p=overlay/name if overlay is not None and (overlay/name).is_file() else g1/name
            (src/name).write_bytes(exact(p,pin))
        verify(src,m['g1'])
        exact(g2/'runtime.py',m['g2']['runtime.py'])
        patch=g2/'goal2_current_runtime_handoff.patch'
        exact(patch,d['runtime_handoff_patch_blob'])
        subprocess.run(['patch','--batch','-p1','-i',str(patch)],cwd=root,check=True,capture_output=True)
        active={n:c for n,c in changes.items() if mode!='red' or n not in DEPENDENCIES}
        for name,c in active.items():
            if name!='runtime.py':
                (src/name).write_bytes(exact(g2/name,c['new_blob']))
        pins=dict(m['g1'],**{n:c['new_blob'] for n,c in active.items()})
        verify(src,pins)
        if compare is not None:verify(compare,pins)
        if emit is not None:
            require(mode!='red','cannot emit incomplete historical red delta')
            require(not emit.exists(),'delta output path must not exist')
            emit.mkdir(parents=True)
            for name,c in active.items():
                (emit/name).write_bytes(exact(src/name,c['new_blob']))
            verify(emit,{n:c['new_blob'] for n,c in active.items()})
        out={'protocol':d['protocol'],'mode':mode,'g1_base':d['exact_g1_base'],
             'g2_input':d['exact_goal2_input'],'delta_manifest_sha256':sha(DELTA.read_bytes()),
             'changed_path_count':len(active),'tested_source_data_file_count':len(pins),
             'test_module_count':sum(n.startswith('test_') for n in pins),
             'authority':d['authority']}
        if mode=='verify':return out
        env=dict(os.environ,PYTHONPATH=str(src),GOAL2_REAL_LEDGER=str(ledger),GOAL2_LATEST_NATIVE_LEDGER=str(native),GOAL2_WORK_ARCHIVE=str(archive))
        env.pop('PYTHONOPTIMIZE',None)
        tests=['test_scalar_delivery','test_plan_receipt_recovery'] if mode in ('red','focused') else ['discover']
        r=subprocess.run([sys.executable,'-m','unittest',*tests,'-v'],cwd=src,env=env,capture_output=True)
        raw=r.stdout+r.stderr
        log.write_bytes(raw)
        report=raw.decode(errors='replace')
        n=int(re.findall(r'^Ran (\d+) tests? in ',report,re.M)[-1])
        errors=set(re.findall(r'^ERROR: (\w+)',report,re.M))
        failures=set(re.findall(r'^FAIL: (\w+)',report,re.M))
        if mode=='red':
            require(r.returncode!=0 and errors==RED_ERRORS and not failures and n==9,'unexpected original failed-input result')
        else:
            require(r.returncode==0 and not errors and not failures and not re.search(r'^OK \(skipped=',report,re.M),'unresolved release delta test failure or skip')
        return dict(out,tests_run=n,errors=sorted(errors),failures=sorted(failures),exit_code=r.returncode,log_sha256=sha(raw))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('g2_source','g1_source','ledger','native_ledger','archive','log'):p.add_argument(name,type=Path)
    p.add_argument('--g1-overlay',type=Path)
    p.add_argument('--mode',choices=('red','focused','full','verify'),default='full')
    p.add_argument('--compare',type=Path,help='Exact independently tested minimal source/data directory')
    p.add_argument('--emit-delta',type=Path,help='New output directory with only exact named review files; no peer writes')
    a=p.parse_args()
    paths=[a.g2_source,a.g1_source,a.g1_overlay,a.ledger,a.native_ledger,a.archive]
    print(json.dumps(run(*(x.resolve() if x else None for x in paths),a.mode,a.log.resolve(),
                         a.compare.resolve() if a.compare else None,
                         a.emit_delta.resolve() if a.emit_delta else None),indent=2,sort_keys=True))
