"""Exercise the exact G1 scheduler region, not an invented replacement loop.

Source/model/worker timing is mocked with actual recorded outcome rows. The
paired controlled cutoff is not a replay of historical wall-clock timing.
Apply goal4_focus_dispatch_handoff.patch to a temporary exact G1 source first.
"""
import argparse
import ast
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
from goal4_focus_dispatch_replay import capture


def scheduler(path):
    tree=ast.parse(path.read_text())
    f=next(s for s in tree.body if isinstance(s,ast.FunctionDef) and s.name=='investigations')
    start=next(i for i,s in enumerate(f.body)
               if (isinstance(s,ast.ImportFrom) and s.module=='goal4_focus_dispatch')
               or (isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Tuple)
                   and [n.id for n in s.targets[0].elts if isinstance(n,ast.Name)]==['queue','running','done','failures']))
    end=next(i for i,s in enumerate(f.body[start:],start)
             if isinstance(s,ast.Expr) and 'source-errors.json' in ast.unparse(s))
    return compile(ast.Module(body=f.body[start:end],type_ignores=[]),str(path),'exec')


def project(path, capture_rows, cutoff, *, width=9, disable_review=False):
    _,names,focus_rows,reviewed,results=capture_rows
    by_name={r['name']:r for r in results}
    rows=[]; submitted=[]; waves=[]; current=[]; clock=[600]
    class Future:
        def done(self): return True
        def result(self): return None
    class Pool:
        def __init__(self,n): assert n==width
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def submit(self,fn,name):
            submitted.append(name);current.append(name);fn(name);return Future()
    def wait(*args,**kwargs):
        waves.append(list(current));current.clear()
        if cutoff: clock[0]=419
    def one(name):rows.append(by_name[name])
    with TemporaryDirectory() as td:
        out=Path(td)
        env=dict(focus_names=names,focus_rows=focus_rows,reviewed=None if disable_review else reviewed,
                 rows=rows,lock=Lock(),out=out,count=None,width=width,
                 left=lambda:clock[0],ThreadPoolExecutor=Pool,wait=wait,
                 FIRST_COMPLETED=object(),one=one,json=json)
        exec(scheduler(path),env)
        # Unfocused fallback paths are not executed by this focused test.
        receipt=out/'focus-dispatch.json'
        return {'submitted':submitted,'waves':waves,'rows':rows,
                'receipt':json.loads(receipt.read_text()) if receipt.exists() else None}


def run(before,after,root):
    captured=capture(root)
    _,names,_,_,actual=captured
    b=project(before,captured,True);a=project(after,captured,True)
    full=project(after,captured,False); unreviewed=project(after,captured,True,disable_review=True)
    assert b['submitted']==names[:9] and b['receipt'] is None
    assert a['receipt']['dispatched_count']==len(a['submitted'])
    assert a['receipt']['not_dispatched_count']==len(names)-len(a['submitted'])
    assert a['receipt']['running_count']==0
    assert set(full['submitted'])==set(names) and len(full['submitted'])==len(names)
    assert {r['name']:r for r in full['rows']}=={r['name']:r for r in actual}
    assert full['receipt']['not_dispatched_count']==0
    assert unreviewed['submitted']==b['submitted'] and unreviewed['receipt']['ready_count']==0
    return {'artifact':root.name,'authority':'EXACT_SCHEDULER_REGION_CONTROLLED_CLOCK_ACTUAL_RECORDED_ROWS',
            'before_cutoff':b,'after_cutoff':a,'after_all':full,'after_no_review':unreviewed}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--before',type=Path,required=True);p.add_argument('--after',type=Path,required=True);p.add_argument('artifact_dir',type=Path,nargs='+')
    a=p.parse_args();print(json.dumps([run(a.before,a.after,root) for root in a.artifact_dir],sort_keys=True,indent=2))
