"""Actual old/new route and scheduler replay, no source or model invocations."""
import copy,hashlib,importlib.util,json,sys,subprocess
from pathlib import Path
ledger,oldpath,newpath,output=map(Path,sys.argv[1:])
sys.path.insert(0,str(newpath.resolve()))
import investigation as inv, research_preflight as pre, qualification as qual
def load(n,p):
    s=importlib.util.spec_from_file_location(n,p); m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
old=load('old_inv',oldpath/'investigation.py')
op=load('old_pre',oldpath/'research_preflight.py');op.inv=old
original=ledger.read_bytes(); digest=hashlib.sha256(original).hexdigest()
assert digest=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
base='42620dfff98c27fa65df5ef23944182847eed56b'
old_blobs={'investigation.py':'f4b866d5216e3bb288d6524cca2497eb3f73e130','qualification.py':'3c2f9955e4f5a56ff6a98af3d023e13dc55a2d47','research_preflight.py':'efe71448e719dcfa83088c1fe2b405d83ec492d7'}
for f,h in old_blobs.items():assert subprocess.check_output(['git','hash-object',str(oldpath/f)],text=True).strip()==h
state=json.loads(original);book=state['investigations']
class Intercept(BaseException):pass
class NoSource:
    reviewed=None
    def __getattr__(self,key):
        def fail(*a,**k):raise Intercept('source:'+key)
        return fail
rows=[]
for n,c in book['candidates'].items():
    ds=book['dossiers'].get(n,[])
    if not ds:continue
    if not old.automatic_cost_profile_gap(ds[-1].get('frame'),ds[-1].get('model'),ds[-1].get('economic_profile')):continue
    before=copy.deepcopy(ds)
    packet={}
    def stop_old(step,instruction,data,max_tokens):raise Intercept('model:'+step)
    def stop_new(step,instruction,data,max_tokens):
        assert step=='model' and instruction==inv.GENERAL_MODEL
        assert data['business']==ds[-1]['frame']
        assert {f['id'] for f in data['findings']}=={f['id'] for d in ds for f in d.get('findings',[])}
        assert set(data['searches_already_run'])=={f'{k}: {q}' for k,q in inv.completed_search_keys(ds)}
        assert not any(k in data for k in ('previous_model','previous_result','lead_costs_by_trade'))
        packet.update({'first_step':step,'general_model':True,'finding_ids':sorted(f['id'] for f in data['findings']),'finished_queries':sorted(data['searches_already_run']),'frame_unchanged':True,'old_model_loaded':False,'standing_loaded':False})
        raise Intercept('model:GENERAL_MODEL')
    def call(m,ask):
        try:m.investigate(dict(c,name=n),ds,ask,NoSource(),str,standing=book['standing'])
        except Intercept as e:return str(e)
        raise AssertionError('no interception')
    a,b=call(old,stop_old),call(inv,stop_new)
    assert a=='source:search' and b=='model:GENERAL_MODEL'
    assert ds==before
    rows.append({'name':n,'old_first_step':a,'new_first_step':b,'packet':packet,'origin':inv.profile_migration_receipt(ds[-1])})
assert len(rows)==4
def capture(mod):
    p={}
    def ask(step,instruction,data,limit):p.update(data);return {}
    mod.choose(json.loads(original),ask,30)
    return {r['name']:r for r in p['candidates']+p['settled']},{r['name'] for r in p['candidates']}
a,ae=capture(old);b,be=capture(inv)
assert a==b and ae==be and len(ae)==128
p=op.prepare_plan(json.loads(original));q=pre.prepare_plan(json.loads(original))
assert p==q and len(p['candidates'])==126
assert qual.review_packets(state)==[] and ledger.read_bytes()==original
out={'schema':'g1-actual-profile-migration-route-intercept-v1','base_sha':base,'ledger_sha256':digest,'before_git_blobs':old_blobs,'after_git_blobs':{f:subprocess.check_output(['git','hash-object',str(newpath/f)],text=True).strip() for f in old_blobs},'actual_migrated_routes':rows,'candidate_count':len(book['candidates']),'exact_chooser_packets_unchanged':len(a),'chooser_eligible_before_after':[len(ae),len(be)],'exact_preflight_plan_unchanged':True,'cpu_eligible_before_after':[len(p['candidates']),len(q['candidates'])],'inference_calls':0,'network_calls':0,'qualification_created':False,'ledger_mutated':False,'authority':'ACTUAL_INPUT_INTERCEPTION_AND_DRY_REPLAY_NOT_NEW_MODEL_OUTPUT_OR_QUALIFICATION'}
output.write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
print({k:v for k,v in out.items() if k!='actual_migrated_routes'})
