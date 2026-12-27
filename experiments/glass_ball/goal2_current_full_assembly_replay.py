"""Exact published G1 + owned G2 offline assembly verification, including tests.

The eight production-source changes are independent of migration of the two
known obsolete preproof expectations. The harness also includes the owned
regression files/fixtures only for offline acceptance (not production code).
No peer ref, workflow, network or rental is called by this runner.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
MANIFEST=HERE/'goal2_current_full_assembly_manifest.json'
TEST_PATCH=HERE/'goal2_current_assembly_test_handoff.patch'
RED_FAILURES={
    'test_failed_native_proposal_explores_decisions_without_promoting',
    'test_native_unverified_majority_rates_and_wrong_offer_not_ranked',
    'test_collections_are_not_net_cash',
    'test_timing_and_working_cash_gates',
}
NATIVE_SHA='4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'

def sha(raw):return hashlib.sha256(raw).hexdigest()

def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def read(path,expected):
    raw=path.read_bytes()
    assert blob(raw)==expected,(str(path),blob(raw),expected)
    return raw

def verify(dirpath,expected):
    for n,h in expected.items():read(dirpath/n,h)
    assert {p.name for p in dirpath.glob('test_*.py')}=={n for n in expected if n.startswith('test_') and n.endswith('.py')}

def run(g2,g1_overlay,ledger,native,archive,mode,log,compare=None):
    m=json.loads(MANIFEST.read_bytes())
    assert m['protocol']=='goal2_full_current_assembly_pins_v1'
    for f,h in [(ledger,m['ledger_sha256']),(native,NATIVE_SHA),(archive,m['archive_sha256'])]:
        assert sha(f.read_bytes())==h,(str(f),h)
    assert m['g1']['public-research-state.json']==blob(native.read_bytes())
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);src=root/'experiments/glass_ball';src.mkdir(parents=True)
        for name,h in m['g2'].items():(src/name).write_bytes(read(g2/name,h))
        for name,h in m['g1'].items():
            p=g1_overlay/name
            if not p.is_file():p=g2/name
            (src/name).write_bytes(read(p,h))
        runtime_patch=(g2/'goal2_current_runtime_handoff.patch').resolve()
        subprocess.run(['patch','--batch','-p1','-i',str(runtime_patch)],cwd=root,capture_output=True,check=True)
        for name in m['source_change_set']:
            if name!='runtime.py':(src/name).write_bytes(read(g2/name,m['g2'][name]))
        if mode!='red':
            subprocess.run(['patch','--batch','-p1','-i',str(TEST_PATCH.resolve())],cwd=root,capture_output=True,check=True)
        expected=dict(m['assembled'])
        if mode=='red':
            for n in m['test_expectation_migration']:expected[n]=m['g1'][n]
        verify(src,expected)
        if compare:verify(compare,expected)
        out={'mode':mode,'g1_head':m['g1_head'],'g2_head':m['g2_head'],
             'assembled_file_count':len(expected),'test_module_count':sum(n.startswith('test_') and n.endswith('.py') for n in expected),
             'exact_file_manifest_sha256':sha(MANIFEST.read_bytes()),'test_migration_patch_sha256':sha(TEST_PATCH.read_bytes()),
             'authority':'OFFLINE TEST ASSEMBLY ONLY; NOT RELEASE, INDEPENDENT REVIEW, COMMERCIAL PROOF OR EXECUTION'}
        if mode=='verify':return out
        env=dict(os.environ,PYTHONPATH=str(src),GOAL2_REAL_LEDGER=str(ledger.resolve()),
                 GOAL2_LATEST_NATIVE_LEDGER=str(native.resolve()),GOAL2_WORK_ARCHIVE=str(archive.resolve()))
        tests=['test_planning','test_acceptance'] if mode=='red' else ['discover']
        r=subprocess.run([sys.executable,'-m','unittest',*tests,'-v'],cwd=src,env=env,capture_output=True)
        raw=r.stdout+r.stderr
        log.write_bytes(raw)
        report=raw.decode(errors='replace')
        n=int(re.findall(r'^Ran (\d+) tests? in ',report,re.M)[-1])
        failures=set(re.findall(r'^FAIL: (\w+)',report,re.M))
        errors=set(re.findall(r'^ERROR: (\w+)',report,re.M))
        if mode=='red':
            assert r.returncode!=0 and failures==RED_FAILURES and not errors,(failures,errors)
        else:
            assert r.returncode==0 and not failures and not errors and not re.search(r'^OK \(skipped=',report,re.M),report[-5000:]
        return dict(out,tests_run=n,failures=sorted(failures),errors=sorted(errors),
                    exit_code=r.returncode,log_sha256=sha(raw))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['g2_source','g1_overlay','ledger','native_ledger','archive','log']:p.add_argument(n,type=Path)
    p.add_argument('--mode',choices=['red','full','verify'],default='full')
    p.add_argument('--compare',type=Path,help='Verify a previously tested tree byte-for-byte against the expected manifest')
    a=p.parse_args()
    print(json.dumps(run(a.g2_source.resolve(),a.g1_overlay.resolve(),a.ledger.resolve(),
                         a.native_ledger.resolve(),a.archive.resolve(),a.mode,a.log.resolve(),
                         a.compare.resolve() if a.compare else None),indent=2,sort_keys=True))
