"""Offline full-suite parity experiment; no protected release or test waiver.

Copies an exact source directory once per process. All original test IDs are
discovered, whole test modules remain together, and every result reconciles to
the full inventory. No cross-run caching, new dependencies or external calls.
A serial order-dependent test interaction is NOT proven absent by sharding;
retain the normal serial gate until the owner validates this alternative.
"""
import argparse
import collections
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def file_digest(path):
    return sha(path.read_bytes())

def inventory(root):
    """Exact regular-file bytes, excluding only interpreter-generated caches."""
    rows=[]
    for p in sorted(root.rglob('*')):
        if any(x=='__pycache__' for x in p.relative_to(root).parts) or p.suffix=='.pyc':continue
        if p.is_symlink():raise ValueError('symlink in source tree')
        if p.is_dir():continue
        if not p.is_file():raise ValueError('nonregular source input')
        if len(rows)>=2000:raise ValueError('unbounded source inventory')
        rows.append([p.relative_to(root).as_posix(),file_digest(p)])
    return rows

def flatten(suite):
    for item in suite:
        if isinstance(item,unittest.TestSuite):yield from flatten(item)
        else:yield item

def discover():
    suite=unittest.defaultTestLoader.discover('.',pattern='test*.py')
    tests=list(flatten(suite))
    if unittest.defaultTestLoader.errors or not tests:raise ValueError('empty or failed full discovery')
    ids=[f'{i:06d}|{t.id()}' for i,t in enumerate(tests)]
    return tests,ids

def partition(ids,workers):
    # Do not split setUpModule/tearDownModule or ordered class methods.
    if workers==1:
        if not ids:raise ValueError('empty test inventory')
        return [ids]
    # Module fixture re-entry in serial discovery can disappear when
    # intervening modules run on different workers. Do not shard such a
    # suite, or silently deduplicate it; repair its discovery first.
    names=[x.split('|',1)[1] for x in ids]
    modules=[k for k,_ in itertools.groupby(n.rsplit('.',2)[0] for n in names)]
    classes=[k for k,_ in itertools.groupby(n.rsplit('.',1)[0] for n in names)]
    if (len(names)!=len(set(names)) or len(modules)!=len(set(modules)) or len(classes)!=len(set(classes))):
        raise ValueError('duplicate or re-entering fixture scope; retain serial gate')
    groups=collections.defaultdict(list)
    for test in ids:groups[test.split('|',1)[1].rsplit('.',2)[0]].append(test)
    if not groups or not 1<=workers<=min(4,len(groups)):raise ValueError('invalid worker count')
    loads=[0]*workers;assign={}
    for module,group in sorted(groups.items(),key=lambda x:(-len(x[1]),x[0])):
        worker=min(range(workers),key=lambda w:(loads[w],w));loads[worker]+=len(group);assign[module]=worker
    return [[t for t in ids if assign[t.split('|',1)[1].rsplit('.',2)[0]]==w] for w in range(workers)]

class Result(unittest.TextTestResult):
    def __init__(self,*args,**kw):
        super().__init__(*args,**kw);self.rows={};self.discrepancies=[];self.assignment={}
    def note(self,test,status):
        ident=self.assignment.get(id(test),'UNEXPECTED|'+test.id())
        if ident in self.rows:self.discrepancies.append(ident)
        self.rows[ident]=status
    def addSuccess(self,test):super().addSuccess(test);self.note(test,'PASS')
    def addError(self,test,err):super().addError(test,err);self.note(test,'ERROR')
    def addFailure(self,test,err):super().addFailure(test,err);self.note(test,'FAIL')
    def addSkip(self,test,reason):super().addSkip(test,reason);self.note(test,'SKIP')
    def addExpectedFailure(self,test,err):super().addExpectedFailure(test,err);self.note(test,'EXPECTED_FAILURE')
    def addUnexpectedSuccess(self,test):super().addUnexpectedSuccess(test);self.note(test,'UNEXPECTED_SUCCESS')
    def addSubTest(self,test,subtest,err):
        super().addSubTest(test,subtest,err)
        # Failure still makes the worker fail even when normal addFailure is
        # not invoked for the parent. Never promote a subtest to another test.
        if err is not None:self.note(test,'SUBTEST_FAIL')

def worker(mode,manifest,out):
    # Script is invoked by an absolute path outside the copied source tree.
    # Keep imports rooted in the exact private copy, not the orchestrator dir.
    sys.path.insert(0,str(Path.cwd()))
    tests,ids=discover()
    if mode=='discover':
        out.write_bytes(canonical(ids));return 0
    spec=json.loads(manifest.read_text())
    if ids!=spec['inventory']:raise ValueError('worker discovery differs from full inventory')
    wanted=spec['assigned']
    if len(wanted)!=len(set(wanted)) or not set(wanted)<=set(ids):raise ValueError('invalid shard manifest')
    wanted_set=set(wanted)
    pairs=[(ident,test) for ident,test in zip(ids,tests) if ident in wanted_set]
    if [i for i,_ in pairs]!=wanted:raise ValueError('shard order differs')
    mapping={id(test):ident for ident,test in pairs}
    if len(mapping)!=len(wanted):raise ValueError('same live test object occurs twice')
    class AssignedResult(Result):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs);self.assignment=mapping
    result=unittest.TextTestRunner(stream=sys.stderr,verbosity=0,resultclass=AssignedResult).run(unittest.TestSuite([t for _,t in pairs]))
    complete=(not result.discrepancies and set(result.rows)==set(wanted) and result.testsRun==len(wanted))
    # All skips, expected failures and errors remain visible, never converted
    # to PASS. For this exact no-skip protected preflight comparison, hold
    # on anything other than a PASS, even if unittest treats a skip as OK.
    ok=complete and result.wasSuccessful() and all(x=='PASS' for x in result.rows.values())
    out.write_bytes(canonical({'rows':result.rows,'tests_run':result.testsRun,'complete':complete,'ok':ok}))
    return 0 if ok else 1

def run(source,ledger,workers,*,timeout=600):
    source=source.resolve();ledger=ledger.resolve()
    if not source.is_dir() or not ledger.is_file():raise ValueError('missing exact input')
    start=time.monotonic()
    tree=inventory(source);ledger_hash=file_digest(ledger);script=Path(__file__).resolve()
    with tempfile.TemporaryDirectory(prefix='goal4-test-parity-') as d:
        root=Path(d)
        def clone(i):
            dst=root/('source-'+str(i));shutil.copytree(source,dst,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            if inventory(dst)!=tree:raise ValueError('source byte drift')
            return dst
        def env(dst):
            tmp=dst.parent/('tmp-'+dst.name);tmp.mkdir(exist_ok=True)
            return dict(os.environ,PYTHONDONTWRITEBYTECODE='1',TMPDIR=str(tmp),GOAL2_REAL_LEDGER=str(ledger),
                        GOAL4_PREFLIGHT_SOURCE=str(dst/'research_preflight.py'))
        first=clone('inventory')
        original=root/'inventory.json'
        # No shared stdout, temp or writable source between worker processes.
        r=subprocess.run([sys.executable,str(script),'--worker','discover','--out',str(original)],
                         cwd=first,env=env(first),capture_output=True,timeout=timeout)
        if r.returncode or not original.is_file():raise ValueError('failed full test inventory')
        ids=json.loads(original.read_text())
        slices=partition(ids,workers)
        def one(i):
            dst=clone(i)
            manifest=root/('manifest-'+str(i)+'.json');out=root/('result-'+str(i)+'.json')
            manifest.write_bytes(canonical({'inventory':ids,'assigned':slices[i]}))
            t=time.monotonic()
            child=subprocess.run([sys.executable,str(script),'--worker','run','--manifest',str(manifest),'--out',str(out)],
                cwd=dst,env=env(dst),capture_output=True,timeout=timeout)
            elapsed=time.monotonic()-t
            if not out.is_file():raise ValueError('worker exited without complete result')
            result=json.loads(out.read_text())
            good=(child.returncode==0 and result['ok'] is True and result['complete'] is True
                  and result['tests_run']==len(slices[i]) and set(result['rows'])==set(slices[i])
                  and all(x=='PASS' for x in result['rows'].values()))
            return result['rows'],{'assigned':len(slices[i]),'status_counts':dict(collections.Counter(result['rows'].values())),
                                  'wall_seconds':round(elapsed,6),'returncode':child.returncode,'ok':good}
        with ThreadPoolExecutor(max_workers=workers) as pool:
            completed=list(pool.map(one,range(workers)))
        rows={};details=[]
        for results,detail in completed:
            if set(rows)&set(results):raise ValueError('overlapping result identities')
            rows.update(results);details.append(detail)
        if ledger_hash!=file_digest(ledger) or tree!=inventory(source):raise ValueError('original inputs changed')
        ok=set(rows)==set(ids) and all(w['ok'] for w in details)
        return {'source_inventory_sha256':sha(canonical(tree)),'source_files':len(tree),'ledger_sha256':ledger_hash,
                'test_inventory_sha256':sha(canonical(ids)),'test_count':len(ids),
                'unique_test_count':len({i.split('|',1)[1] for i in ids}),
                'unique_test_inventory_sha256':sha(canonical(sorted({i.split('|',1)[1] for i in ids}))),
                'unique_status_sha256':sha(canonical(sorted({(i.split('|',1)[1],v) for i,v in rows.items()}))),
                'result_sha256':sha(canonical(rows)),
                'status_counts':dict(collections.Counter(rows.values())),'workers':details,
                'elapsed_seconds':round(time.monotonic()-start,6),'ok':ok,
                'authority':'OFFLINE_TEST_PARITY_ONLY_NOT_PROTECTED_RELEASE_OR_COMMERCIAL_PROOF'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path);p.add_argument('--ledger',type=Path)
    p.add_argument('--workers',type=int,default=1);p.add_argument('--worker',choices=['discover','run'])
    p.add_argument('--manifest',type=Path);p.add_argument('--out',type=Path)
    args=p.parse_args()
    if args.worker:return worker(args.worker,args.manifest,args.out)
    if not args.source or not args.ledger:p.error('exact source and ledger required')
    result=run(args.source,args.ledger,args.workers)
    print(json.dumps(result,sort_keys=True,indent=2))
    return 0 if result['ok'] else 1
if __name__=='__main__':sys.exit(main())
