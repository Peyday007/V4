"""Paired exact runtime persistence on retained actual ledgers. No live work."""
import argparse, ast, hashlib, itertools, json, os, resource, statistics, tempfile, time
from pathlib import Path
from unittest.mock import patch

BASE='11981f6f0690c316e4cf6200f3201bc6bb27e056'
RESULT='a4371839a31aea589eda9944c2c77334311aac34'
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def load(p,expected):
    raw=p.read_bytes();assert blob(raw)==expected
    node=next(x for x in ast.parse(raw).body if isinstance(x,ast.FunctionDef) and x.name=='persist_state')
    ns=dict(json=json,os=os,tempfile=tempfile,Path=Path,islice=itertools.islice)
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(p),'exec'),ns)
    return ns['persist_state']

def measure(fn,state,path,expected):
    start=time.monotonic();cpu=time.process_time();fn(path,state)
    elapsed=time.monotonic()-start;cput=time.process_time()-cpu
    assert sha(path.read_bytes())==expected
    return dict(wall_s=round(elapsed,6),cpu_s=round(cput,6))

def count(fn,state,path,expected):
    calls=0;max_chars=0;total_chars=0;syncs=0;replaces=0
    old_open,old_sync,old_replace=os.fdopen,os.fsync,os.replace
    class Spy:
        def __init__(self,f):self.f=f
        def __enter__(self):return self
        def __exit__(self,*args):return self.f.__exit__(*args)
        def write(self,s):
            nonlocal calls,max_chars,total_chars
            calls+=1;max_chars=max(max_chars,len(s));total_chars+=len(s);return self.f.write(s)
        def flush(self):return self.f.flush()
        def fileno(self):return self.f.fileno()
    def sync(fd):
        nonlocal syncs
        syncs+=1;return old_sync(fd)
    def replace(a,b):
        nonlocal replaces
        replaces+=1;return old_replace(a,b)
    with patch.object(os,'fdopen',side_effect=lambda *a,**k:Spy(old_open(*a,**k))),patch.object(os,'fsync',side_effect=sync),patch.object(os,'replace',side_effect=replace):fn(path,state)
    assert sha(path.read_bytes())==expected and syncs==replaces==1
    return dict(write_calls=calls,max_write_characters=max_chars,total_characters=total_chars,fsync_calls=syncs,atomic_replace_calls=replaces)

def main(before,after,ledgers,reps):
    old,new=load(before,BASE),load(after,RESULT)
    rows=[]
    for ledger in ledgers:
        raw=ledger.read_bytes();original=sha(raw);state=json.loads(raw);expected=sha(json.dumps(state,indent=2).encode())
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'ledger.json';stats={k:count(fn,state,p,expected) for k,fn in [('old',old),('new',new)]}
            assert stats['old']['total_characters']==stats['new']['total_characters'] and stats['new']['write_calls']<stats['old']['write_calls']
            # Timings uninstrumented, alternate order to reduce thermal/cache effects.
            pairs=[]
            for i in range(reps):
                order=[('old',old),('new',new)] if i%2==0 else [('new',new),('old',old)]
                pairs.append(dict(order=[name for name,_ in order],**{name:measure(fn,state,p,expected) for name,fn in order}))
            median={name:{m:statistics.median(x[name][m] for x in pairs) for m in ('wall_s','cpu_s')} for name in ('old','new')}
        assert sha(ledger.read_bytes())==original
        rows.append(dict(input_sha256=original,input_bytes=len(raw),expected_output_sha256=expected,source_claims=len(state.get('claims',{})),source_cycles=len(state.get('cycles',[])),stats=stats,pairs=pairs,medians=median,
                 median_reduction_pct={m:round(100*(1-median['new'][m]/median['old'][m]),3) for m in ('wall_s','cpu_s')},input_unchanged=True))
    return dict(protocol='goal4_exact_state_persistence_replay_v1',base_runtime_blob=BASE,new_runtime_blob=RESULT,rows=rows,python=os.sys.version.split()[0],repetitions=reps,
        classification='Actual retained ledger bytes, local exact-source writer replay; no live runtime or market action. Timing includes encoding/write/flush/fsync/rename, excludes parsing and hash validation. Alternating order, no speed/cost extrapolation.',max_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('before',type=Path);p.add_argument('after',type=Path);p.add_argument('ledgers',nargs='+',type=Path);p.add_argument('--reps',type=int,default=5);a=p.parse_args()
    print(json.dumps(main(a.before,a.after,a.ledgers,a.reps),indent=2,sort_keys=True))
