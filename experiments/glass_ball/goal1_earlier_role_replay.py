"""Read-only actual old role route replay, no real source or model invocation."""
import copy,hashlib,importlib.util,json,subprocess,sys
from pathlib import Path
here=Path(__file__).parent
base='bbe9d2e773e2cba15d355ddaadc7adfc44fbaff2'
old_path=here
modules=here/'replay/experiments/glass_ball'
base_blobs={'investigation-before-role.py':'eca3da85c50891ae926e1a71d77694fa5dfe56ff','qualification.py':'86bccac49a8456d02c0791c874f96761e6094620',
            'research_preflight.py':'468956a550a49729ad3b69b99293c8b464ed54c2','test_profile_migration_route.py':'e382a831badc429b33a2ec56230755dc45560d92'}
for fname,h in base_blobs.items():
    assert subprocess.check_output(['git','hash-object',str((old_path if fname=='investigation-before-role.py' else modules)/fname)],text=True).strip()==h
sys.path.insert(0,str(modules))
import investigation as inv
import qualification as qual
spec=importlib.util.spec_from_file_location('previous_role_base',old_path/'investigation-before-role.py')
old=importlib.util.module_from_spec(spec);sys.modules[spec.name]=old;spec.loader.exec_module(old)
ledger=modules/'public-research-state.json'
def sha(b):return hashlib.sha256(b).hexdigest()
original=ledger.read_bytes();d=sha(original)
assert d=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
state=json.loads(original);book=state['investigations']
red=json.loads((here/'goal1_earlier_role_actual_red_51836815409.json').read_text())
names={r['candidate'] for r in red}
before_known={n for n,ds in book['dossiers'].items() if old.profile_migration_origin(ds) is not None}
after_known={n for n,ds in book['dossiers'].items() if inv.profile_migration_origin(ds) is not None}
assert after_known-before_known==names and before_known<=after_known
for n in ['childcare_background_check_coordination','bat_removal','ceiling_fan_install','carpet_repair','siding_repair','replace_toilet_flange']:
    assert inv.profile_migration_origin(book['dossiers'][n]) is None
class Intercept(BaseException):pass
rows=[]
# Preserve original search-completion policy: older v2 searches remain in
# archive; they are not asserted complete under today's retry/transport gate.
for r in red:
    n=r['candidate'];pr=book['dossiers'][n];latest=pr[-1];c=dict(book['candidates'][n],name=n)
    before=copy.deepcopy(pr);held={f['id']:f for p in pr for f in p.get('findings',[])}
    done=old.completed_search_keys(pr)
    q=old.prior_decision_query(c,pr,source_history=pr,done=done)
    assert q==inv.prior_decision_query(c,pr,source_history=pr,done=done)
    assert old.priced(c,pr)==inv.priced(c,pr)==True
    assert inv.profile_migration_origin(pr) is latest
    summary=inv.summary(n,c,pr,source_history=pr)
    old_summary=old.summary(n,c,pr,source_history=pr)
    assert summary.get('automatic_cost_profile_hold')
    for k in ('unknown','assumed'):
        assert summary['computed'].get(k)==old_summary.get('computed',{}).get(k)
    result={'candidate':n,'old_first_intercept':r['old_first_intercept'],'retained_count':len(held),
            'completed_query_count':len(done),'prior_question_retained':q,'frame':latest['frame'],
            'profile_receipt':inv.profile_migration_receipt(latest),'model_invocations':0,'network_calls':0}
    if not held:
        searches=[]
        class EmptySource:
            def search(self,query):searches.append(query);return []
            def read(self,*args):raise AssertionError('unexpected real source read')
        out=inv.investigate(c,pr,lambda *a: (_ for _ in ()).throw(AssertionError('no model with zero facts')),
                            EmptySource(),str,standing=book['standing'],max_rounds=1)
        assert searches==[q] and out['frame']==latest['frame']
        assert out['economic_profile']=='transaction_specific' and out['model'] is None and out['result'] is None
        assert out['verdict']=='OPEN' and out['work_receipt']['full_model_calls']==0
        assert out['rounds'][0]['source_pipeline']['status']=='NO_SOURCE_RESULTS'
        assert out['automatic_cost_profile_migration']==result['profile_receipt']
        result.update(new_first_route='SCOPED_WEB_SOURCE_ONLY',stubbed_empty_source=True,model_built=False,
                      new_verdict=out['verdict'],source_attempt=searches[0],known_amounts_added=0)
    else:
        packet={}
        class NoSource:
            def search(self,*args):raise AssertionError('a paid model should be intercepted before source where retained evidence exists')
            def read(self,*args):raise AssertionError('unexpected real source read')
        def stop(step,instruction,data,*args):
            assert step=='model' and instruction==inv.GENERAL_MODEL
            assert data['business']==latest['frame']
            assert {f['id'] for f in data['findings']}==set(held)
            assert set(data['searches_already_run'])=={f'{kind}: {phrase}' for kind,phrase in done}
            assert not any(k in data for k in ('previous_model','previous_result','lead_costs_by_trade'))
            packet.update(frame=data['business'],findings=sorted(held),completed_queries=sorted(data['searches_already_run']))
            raise Intercept()
        try:inv.investigate(c,pr,stop,NoSource(),str,standing=book['standing'])
        except Intercept:pass
        else:raise AssertionError('expected one interrupted model route')
        result.update(new_first_route='GENERAL_MODEL',intercepted_packet=packet,model_built=False,known_amounts_added=0)
    assert pr==before and result['retained_count']==r['retained_count']
    rows.append(result)
assert qual.review_packets(state)==[] and ledger.read_bytes()==original
out=here/'goal1_earlier_role_integrated_51836815409.json'
report={'base_sha':base,'base_blob_shas':base_blobs,'ledger_sha256':d,'ledger_unchanged':True,
        'actual_red_receipt_sha256':sha((here/'goal1_earlier_role_actual_red_51836815409.json').read_bytes()),
        'actual_latest_additional_roles':len(after_known-before_known),'previous_held_role_count_unchanged':len(before_known),
        'actual_source_bearing_route_corrections':sum(r['retained_count']>0 for r in rows),'zero_facts_source_first':sum(r['retained_count']==0 for r in rows),
        'negative_actual_controls':6,'same_scoped_questions':4,'actual_model_calls':0,'actual_network_calls':0,'qualification_created':False,
        'authority':'ACTUAL RETAINED INPUT ROUTE INTERCEPTION, NOT MODEL OUTCOME OR COMMERCIAL QUALIFICATION','rows':rows}
out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
print({k:v for k,v in report.items() if k not in ('rows','base_blob_shas')})
print(out,sha(out.read_bytes()))
