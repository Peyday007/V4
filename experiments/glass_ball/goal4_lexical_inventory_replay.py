"""Paired local CPU replay of prior and bounded exact lexical inventory on real retained ledgers.
No network, model, publication, new commercial knowledge, or qualification claim.
"""
import argparse, copy, hashlib, importlib.util, json, statistics, time
from pathlib import Path

PINS={'public-research-state.json':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295',
      'native-c8.json':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc',
      'native-current-62d5.json':'4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'}

def sha(x):return hashlib.sha256(x).hexdigest()
def digest(x):return sha(json.dumps(x,sort_keys=True,separators=(',',':')).encode())
def blob(x):return hashlib.sha1(b'blob '+str(len(x)).encode()+b'\0'+x).hexdigest()
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def measure(fn,b):
    t=time.monotonic_ns();c=time.process_time_ns();v=fn(b)
    return v,{'wall_ns':time.monotonic_ns()-t,'cpu_ns':time.process_time_ns()-c}
def main(parent,after,paths):
    assert blob(parent.read_bytes())=='d73318a9103ae6a92306a9f6ee0f5cfb7f11d8b9'
    old,new=load('before',parent),load('after',after)
    result=[]
    for path in paths:
        raw=path.read_bytes();h=sha(raw);assert h==PINS[path.name]
        original=json.loads(raw)['investigations'];base=digest(original)
        new._inventory_lexical.cache_clear()
        cold,ct=measure(new.inventory,original);o,ot=measure(old.inventory,original);assert cold==o
        pairs=[]
        for i in range(6):
            values={};timing={}
            for name in (('old','new') if i%2==0 else ('new','old')):
                values[name],timing[name]=measure((old if name=='old' else new).inventory,original)
            assert values['old']==values['new']==cold
            pairs.append(timing)
        # An actual retained book mutation fixture simulates an imported changed
        # finding, not a live market event. Never modify the original ledger.
        control=copy.deepcopy(original)
        name=next(n for n,ds in control['dossiers'].items() if n in control['candidates'] and new._retained_findings(ds))
        existing=next(iter(new._retained_findings(control['dossiers'][name]).values()))
        changed=dict(existing,id='controlled-cache-replacement-'+existing['id'],quote='Controlled actual paid orders; no market evidence.',commercial_dimensions=['refunds_disputes'])
        control['dossiers'][name].append({'findings':[changed]})
        lhs,rhs=old.inventory(control),new.inventory(control);assert lhs==rhs
        assert cold==new.inventory(original) and digest(original)==base and path.read_bytes()==raw
        med={k:{metric:statistics.median(p[k][metric] for p in pairs) for metric in ('wall_ns','cpu_ns')} for k in ('old','new')}
        result.append({'ledger':path.name,'sha256':h,'candidates':len(cold),'dossiers':sum(map(len,original['dossiers'].values())),
             'inventory_sha256':digest(cold),'controlled_mutation_sha256':digest(rhs),'cold':{'old':ot,'new':ct},
             'paired':pairs,'median':med,'warm_wall_wins':sum(p['new']['wall_ns']<p['old']['wall_ns'] for p in pairs),
             'cache':new._inventory_lexical.cache_info()._asdict(),'equal_all_inventory_rows':True})
    return {'protocol':'goal4_lexical_inventory_replay_v1','classification':__doc__,
            'parent_blob':blob(parent.read_bytes()),'after_blob':blob(after.read_bytes()),'ledgers':result}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('parent',type=Path);p.add_argument('after',type=Path);p.add_argument('ledgers',type=Path,nargs=3)
    a=p.parse_args();print(json.dumps(main(a.parent,a.after,a.ledgers),sort_keys=True,indent=2))
