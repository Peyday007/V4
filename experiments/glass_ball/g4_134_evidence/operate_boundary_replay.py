"""Network-denied source-slice replay. Only scheduler/evidence collaborators stubbed;
actual operate AST, exact candidate packet, economics evidence and validator are used.
No native selection rerun and no model call. Control transitions explicitly derived."""
import ast,copy,hashlib,json,pathlib,socket,subprocess,time,zipfile
from datetime import datetime,timezone
def deny(*a,**k): raise RuntimeError('network denied')
socket.socket.connect=deny;socket.create_connection=deny
import unit_economics,research_policy

base=pathlib.Path('runtime.py')
patched=pathlib.Path('runtime.reconciled.py')
paths=['/workspace/scratch/89a5d07a9bea/g2-173/18456851005.zip',
       '/workspace/scratch/89a5d07a9bea/g2-174/18457384323.zip']
digests=['ccce7e97ff411378325e8d965dc0aaf1e6a72c62a114bf7ee59be3aa92b54180',
         'ba0a56d8e1e7789fb891e2ecd707f744100f9423af14df06a540d3a4e3d85f26']
states=[]
for p,h in zip(paths,digests):
    assert hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()==h
    with zipfile.ZipFile(p) as z: states.append(json.loads(z.read('public-research-state.json')))
s69,s70=states
attempts=[d for d in s70['research_decisions'][-48:] if d['decision_id']=='90df5e1131e77dbf6fc91428']
a,b=attempts; target=a['model']; mark=a['fingerprint']; r2=s70['unit_economics'][target]
hist=[x for x in r2['history'] if x['fingerprint']==mark]
assert len(hist)==1 and r2['attempts']==2
# Actual first receipt's historical projection omits fields assigned by the exact
# record writer. Restore the known monotone attempt count and matching metadata.
r1=dict(hist[0],attempts=1,reasoner=r2['reasoner'],authority=r2['authority'],history=r2['history'][:-1])
r0=s69['unit_economics'][target]
assert r0['fingerprint']!=mark and r1['fingerprint']==r2['fingerprint']==mark

def compile_source(source):
    tree=ast.parse(source.read_text())
    funcs={'candidate_packet','economics_evidence','economics_of','operate'}
    sliced=ast.Module(body=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name in funcs],type_ignores=[])
    env=dict(hashlib=hashlib,json=json,unit_economics=unit_economics,subprocess=subprocess,time=time,datetime=datetime,timezone=timezone)
    exec(compile(sliced,str(source),'exec'),env)
    return env

def run(source,chosen,prior,receipt,*,state=s70,record_target=None,exception=None):
    """Actual receipt replay at operate; no action selection or provider execution."""
    env=compile_source(source)
    d=copy.deepcopy(chosen); name=d['model']; record_target=record_target or name
    def reduced_maps():
        return {k:copy.deepcopy(state['commercial_model_maps'][k]) for k in {name,record_target} if k in state['commercial_model_maps']}
    maps=reduced_maps()
    claims={i:state['claims'][i] for m in maps.values() for x in m['facets'].values() for i in x['claim_ids']}
    current={'claims':copy.deepcopy(claims),'cycles':[],'commercial_model_maps':maps,'unit_economics':{record_target:copy.deepcopy(prior)} if prior is not None else {},'research_decisions':[]}
    options=['--unit-economics-action',record_target]
    def get(_): return copy.deepcopy(current)
    def put(_,s):
        current.clear(); current.update(copy.deepcopy(s))
    def mechanism(s,*args,**kwargs): return [options],{'selected':[d]}
    def attempt(opts):
        assert opts==options
        if receipt is not None: current['unit_economics'][record_target]=copy.deepcopy(receipt)
        if exception is not None: raise ValueError(exception)
        return bool(receipt and not receipt.get('error'))
    env.update(state_at=get, persist_state=put, mechanism_frontier=mechanism,
               commercial_model_maps=lambda state,*args: state['commercial_model_maps'],
               retain_frontier=lambda *a,**k:None,save_cycle=lambda *a,**k: (_ for _ in ()).throw(AssertionError('no cycle writes expected')))
    env['operate']('scratch',attempt,[{'mechanism':'service_unit_economics'}],autonomous=True)
    assert len(current['research_decisions'])==1
    assert current['claims']==claims and current['cycles']==[]
    if receipt is not None: assert current['unit_economics'][record_target]==receipt
    return current['research_decisions'][0]['outcome']

env=compile_source(base)
ev=env['economics_evidence'](s70,target,s70['commercial_model_maps'][target])
assert unit_economics.fingerprint(ev)==mark
for num,(decision,prior,receipt) in enumerate(((a,r0,r1),(b,r1,r2)),1):
    red=run(base,decision,prior,receipt); green=run(patched,decision,prior,receipt)
    assert red['failed']==decision['outcome']['failed']==False and red['error'] is None
    assert green['failed'] and green['error']==receipt['error']
    assert not green['review_resolved'] and not green['facet_progress']
    assert {k:v for k,v in red.items() if k not in ('failed','error')}=={k:v for k,v in green.items() if k not in ('failed','error')}
    print(f'actual #70 failed attempt {num}: before={red["failed"]}/{red["error"]} after={green["failed"]}/{green["error"]}, evidence unchanged')

# Control receipt from real historical record that still independently validates.
valid=next((n,r) for n,r in s70['unit_economics'].items() if n in s70['commercial_model_maps'] and env['economics_of'](s70,n,s70['commercial_model_maps'][n]) is not None)
n,r=valid
d=next(d for d in reversed(s70['research_decisions']) if d['kind']=='unit_economics' and d['model']==n and d['fingerprint']==r['fingerprint'])
prior=dict(r,attempts=r['attempts']-1)
res=run(patched,d,prior,r)
assert res==run(base,d,prior,r) and res['review_resolved'] and not res['failed']
print('positive actual native-verifier control: validated record, unchanged classification')

# Negative controls are explicitly derived from actual received records.
# A removal from a copied actual map is a derived changed-evidence control,
# not a claim that the native ledger removed evidence.
changed_state=dict(s70,commercial_model_maps=copy.deepcopy(s70['commercial_model_maps']))
first_facet=next(f for f in changed_state['commercial_model_maps'][target]['facets'].values() if f['claim_ids'])
first_facet['claim_ids'].pop()
assert unit_economics.fingerprint(env['economics_evidence'](changed_state,target,changed_state['commercial_model_maps'][target]))!=mark
for label,decision,prior,receipt,kw in [
    ('stale unchanged record',b,r1,r1,{}),
    ('wrong fingerprint record',b,r1,r0,{}),
    ('no attempt advancement',b,r1,dict(r2,attempts=1),{}),
    ('changed evidence fingerprint',b,r1,r2,{'state':changed_state}),
    ('other handler',dict(b,kind='source_search'),r1,r2,{}),
    ('existing raised error',b,r1,r2,{'exception':'existing typed error'}),
]:
    red=run(base,decision,prior,receipt,**kw); green=run(patched,decision,prior,receipt,**kw)
    assert red==green,(label,red,green)
    print('control unchanged:',label,green['failed'],green['error'])
print('PASS 2 actual #70 negative receipts changed as required; 1 real success and 6 derived isolation controls unchanged; no model/provider calls, no remote writes, selection/retry policy untouched')
