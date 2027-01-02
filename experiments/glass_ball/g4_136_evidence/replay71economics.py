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
paths=['../../g4-136-pr28/18457384323.zip','../../g4-136-pr28/18462783278.zip']
digests=['ba0a56d8e1e7789fb891e2ecd707f744100f9423af14df06a540d3a4e3d85f26','9f9fce5956bcf9e2c875a2bf252d388c9a4ca24346e1df41b32cb47cb958ef5a']
states=[]
for p,h in zip(paths,digests):
    assert hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()==h
    with zipfile.ZipFile(p) as z: states.append(json.loads(z.read('public-research-state.json')))
s70,s71=states
assert s71['research_decisions'][:604]==s70['research_decisions']
assert len(s71['research_decisions'])==652
def compile_source(source):
    tree=ast.parse(source.read_text())
    funcs={'candidate_packet','economics_evidence','economics_of','operate'}
    sliced=ast.Module(body=[f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name in funcs],type_ignores=[])
    env=dict(hashlib=hashlib,json=json,unit_economics=unit_economics,subprocess=subprocess,time=time,datetime=datetime,timezone=timezone)
    exec(compile(sliced,str(source),'exec'),env)
    return env

def run(source,chosen,prior,receipt,*,state=s71,record_target=None,exception=None):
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
targets=['consignment_risk_transfer_with_payment_guarantee','independent_service_delivery']
total=0
for target in targets:
    rows=[d for d in s71['research_decisions'][604:] if d['kind']=='unit_economics' and d['model']==target]
    assert rows and len(rows)==(2 if target==targets[0] else 1)
    current=s71['unit_economics'][target]
    evidence=env['economics_evidence'](s71,target,s71['commercial_model_maps'][target])
    mark=unit_economics.fingerprint(evidence)
    assert mark==current['fingerprint'] and all(d['fingerprint']==mark for d in rows)
    prior=s70['unit_economics'].get(target)
    history=[h for h in current.get('history',[]) if h['fingerprint']==mark]
    assert len(history)+1==len(rows)==current['attempts']
    if prior: assert prior['fingerprint']!=mark
    records=[dict(h,attempts=i+1,reasoner=current['reasoner'],authority=current['authority'],history=current['history'][:i]) for i,h in enumerate(history)]+[current]
    for d,r in zip(rows,records):
        try: unit_economics.assess(r['model'],evidence)
        except (ValueError,TypeError,KeyError) as e: assert str(e)==r['error'] and r['result'] is None
        else: raise AssertionError('unexpected economic admission')
        assert env['economics_of'](s71,target,s71['commercial_model_maps'][target]) is None
        assert research_policy.action_id(d)==d['decision_id']
        red=run(base,d,prior,r);green=run(patched,d,prior,r)
        assert red['failed']==d['outcome']['failed']==False and red['error']==d['outcome']['error']==None
        assert green['failed'] and green['error']==r['error']
        assert {k:v for k,v in red.items() if k not in ('failed','error')}=={k:v for k,v in green.items() if k not in ('failed','error')}
        assert not green['review_resolved'] and not green['facet_progress'] and research_policy._useful(d)==0.0
        total+=d['elapsed_seconds']
        print(d['decision_id'],d['completed_at'],'fingerprint',mark,'attempt',r['attempts'],'elapsed',d['elapsed_seconds'],'prior',None if prior is None else prior['fingerprint'],'assess',r['error'],'before',red['failed'],red['error'],'after',green['failed'],green['error'],'unchanged evidence and other outcome fields')
        prior=r
assert round(total,3)==428.687
print('PASS3/3 changed actual #71 deterministic failures and boundary correction using existing G4-134 patch; 428.687 summed decision seconds, not measured savings; source-slice replay only, no selection, inference or provider work.')
