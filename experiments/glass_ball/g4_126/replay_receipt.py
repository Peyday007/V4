"""Offline controlled transport, exact PR14 consumer and collector, actual saved ledger."""
import json,hashlib,sys
from pathlib import Path
import step2_public_prepare as step2
import research_preflight as pf
root=Path(__file__).resolve().parent
raw=Path(sys.argv[1]).read_bytes()
state=json.loads(raw)
# Controlled status wrapper, not a producer receipt: exactly the three fields the
# consumer checks. The underlying ledger is the actual saved state a1f58010...
d=root/'controlled_input'; d.mkdir(exist_ok=True)
(d/'public-research-state.json').write_bytes(raw)
(d/'public-research-status.json').write_text(json.dumps({
    'ledger_sha256':hashlib.sha256(raw).hexdigest(),
    'source_catalog_sha256':hashlib.sha256((root/'research-tick.json').read_bytes()).hexdigest(),
    'investigations':[{'name':n} for n in state['investigations']['candidates']]
}))
plan=pf.prepare_plan(state); q0,q1,q2=plan['queries'][:3]
key=lambda q:(q['kind'],q['phrase'])
assert len({key(q0),key(q1),key(q2)})==3
class Controlled:
    def __init__(self, failed):
        self.failed=key(failed)
        self.errors=[]
    def search(self,q):
        if key(q)==self.failed:
            self.errors.append({'query':q['phrase'],'error':'controlled transport timeout'})
            return []
        if key(q)==key(q2):
            return [{'kind':'web','url':'https://example.invalid/controlled','title':'controlled result','snippet':'controlled result'}]
        return []
    def web_search_observation(self,q):
        return {'status':'INCOMPLETE' if key(q)==self.failed else 'COMPLETE',
                'providers':{'controlled':'FAILED' if key(q)==self.failed else 'RETURNED'}}
    def read(self,h,parse):
        return 'Controlled retrieval text; garage floor repair labor hours are listed here. No market claim.'
# Observe exact underlying collection output without changing its return.
base=pf.collect
record=[]
def observe(*args,**kwargs):
    result=base(*args,**kwargs); record.append(result); return result
pf.collect=observe
for i,q in enumerate((q0,q1)):
    step2.prepare(d,root/f'receipt_{i}.json',Controlled(q))
r0,r1=[json.loads((root/f'receipt_{i}.json').read_text()) for i in (0,1)]
def observations(result):
    return [(r['phrase'],r.get('web_search_receipt',{}).get('status'),len(r['hits'])) for r in result['search_cache'][:3]]
assert observations(record[0])!=observations(record[1])
assert r0==r1
assert r0['attempted']==36 and r0['errors']==1
assert len(plan['queries'])>len(r0['queries'])
assert len(r0['queries'])==36
assert pf.prepare_plan(state)['queries'][:36]==r0['queries']
assert hashlib.sha256((d/'public-research-state.json').read_bytes()).hexdigest()==hashlib.sha256(raw).hexdigest()
print(json.dumps({'input_sha256':hashlib.sha256(raw).hexdigest(),
                  'queries_total':len(plan['queries']),'attempted':r0['attempted'],
                  'unexported_query_count':len(plan['queries'])-len(r0['queries']),
                  'scenario_A_underlying':observations(record[0]),'scenario_B_underlying':observations(record[1]),
                  'same_exported_receipt':r0==r1,'reported_errors':r0['errors'],
                  'prepared':r0['prepared'],'source_checks':len(r0['source_checks']),
                  'unchanged_replay_same_batch':True,
                  'export_keys':sorted(r0),
                  'qualification':'none; controlled transport only'},indent=2))
