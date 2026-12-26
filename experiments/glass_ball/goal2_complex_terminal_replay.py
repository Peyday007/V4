"""Exact parent paired replay; historical GB2 dossiers and controlled fixed-cohort stages."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path

PINS={'public-research-state.json':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295',
      'native-c8.json':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc',
      'native-current-62d5.json':'4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'}
PARENT={'planning.py':'f6ec9bb1467bae92dba154b3bf6ed5016ef73d36','plan_integration.py':'8307941db2f4283c11111a19c128111643862b50'}
def blob(path):
    data=path.read_bytes()
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
def worker(source,ledgers):
    sys.path.insert(0,str(source.resolve()))
    from test_fixed_recurring_pilot import terms,g,audit
    from test_fixed_batch_pilot import FixedBatchPilotTest
    from test_plan_integration import invoke
    from test_structural import GOAL,OLD
    from goal2_captured_dossiers import historical_dossier
    import plan_integration as pi
    batch=FixedBatchPilotTest()
    specs=[('recurring',terms(),g(),audit(terms(),g())),
           ('batch',batch.terms(),batch.goal(),batch.audit())]
    controls={}
    for label,p,goal,row in specs:
        fixed=row['conditional_'+label+'_pilot_audit'];stage={r['id']:r for r in row['conditional_operating_plan']['stages']}
        terminal_ids=['proof_review','reconcile']+(['period_0_review','period_1_commit','period_1_review','period_2_commit'] if label=='recurring' else ['batch_cutoff','accepted_delivery','refund','payout_clearance'])
        generic=dict(p);generic.pop('pilot_design_contract')
        from test_plan_integration import fixture
        generic_row=invoke(fixture()[0],[generic],goal)['proposals'][0]
        controls[label]={'fixed_cash_fingerprint':pi.fingerprint(fixed),
                         'modeled_outcome_fingerprint':pi.fingerprint(row['conditional_operating_plan']['modeled_outcome']),
                         'status':row['conditional_operating_plan']['status'],'generic_result':pi.fingerprint(generic_row),
                         'terminal_stages':{k:stage[k] for k in terminal_ids},
                         'execution_authorized':row['execution_authorized']}
    actual=[]
    for ledger in ledgers:
        assert hashlib.sha256(ledger.read_bytes()).hexdigest()==PINS[ledger.name]
        docs=json.loads(ledger.read_bytes())['investigations']['dossiers']
        rec=historical_dossier(docs,'emergency_generator_monthly_test')
        joint=docs['pooled_local_advertising'][0]
        assert rec['verdict']==joint['verdict']=='OPEN'
        rinputs={i['name']:i['low'] for i in rec['model']['inputs']}
        binputs={i['name']:i['low'] for i in joint['model']['inputs']}
        assert rinputs['rev'] is binputs['ad_slot_price'] is binputs['printing_per_home'] is None
        rr=terms();rr['price']=rinputs['rev']
        bb=batch.terms();bb['price']=binputs['ad_slot_price'];bb['batch_contract']['shared_fulfillment_cost']=binputs['printing_per_home']
        proposals=[('actual_original_failed',OLD,GOAL),('actual_periodic_missing_price',rr,g()),
                   ('actual_joint_missing_price_and_cost',bb,batch.goal()),
                   ('controlled_fixed_recurring',terms(),g()),('controlled_fixed_batch',batch.terms(),batch.goal())]
        rows=[]
        for label,p,goal in proposals:
            o=invoke(ledger,[p],goal);integ=o['gb2_integration'];row=o['proposals'][0]
            assert integ['authenticated_qualified_count']==0 and integ['selected_plan'] is None and not o['execution_authorized']
            if label.startswith('actual_') and label!='actual_original_failed':
                assert row['verdict']=='MISSING_INPUTS'
                assert 'conditional_recurring_pilot_audit' not in row and 'conditional_batch_pilot_audit' not in row
            rows.append({'case':label,'result_fingerprint':pi.fingerprint(o),'verdict':row['verdict'],
                         'qualified':integ['authenticated_qualified_count'],'selected':integ['selected_plan'],
                         'execution_authorized':o['execution_authorized'],
                         'conditional_status':row.get('conditional_operating_plan',{}).get('status')})
        actual.append({'ledger_sha256':PINS[ledger.name],'recurring_dossier_fingerprint':pi.fingerprint(rec),
                       'joint_dossier_fingerprint':pi.fingerprint(joint),'cases':rows})
    return {'controls':controls,'actual_negative_controls':actual}
def main(parent,ledgers):
    here=Path(__file__).resolve().parent
    for name,expected in PARENT.items():assert blob(parent/name)==expected
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    old,new=run(parent),run(here)
    for label in ('batch','recurring'):
        a,b=old['controls'][label],new['controls'][label]
        for key in ('fixed_cash_fingerprint','modeled_outcome_fingerprint','generic_result','status','execution_authorized'):
            assert a[key]==b[key],(label,key)
        assert b['terminal_stages']['proof_review']['depends_on']==[]
        assert not a['execution_authorized'] and not b['execution_authorized']
    r0,r1=(v['controls']['recurring']['terminal_stages'] for v in (old,new))
    assert r0['period_0_review']['depends_on']==['period_0_clear'] and r1['period_0_review']['depends_on']==[]
    assert r0['proof_review']['depends_on']==['period_0_clear','period_1_clear','period_2_clear']
    assert r1['period_1_commit']['conditional_dependency_on_review_decision']=='CONTINUE_AUTHORIZED_FIXED_COHORT'
    b0,b1=(v['controls']['batch']['terminal_stages'] for v in (old,new))
    assert b0['batch_cutoff']['depends_on']==['refundable_deposits'] and b1['batch_cutoff']['depends_on']==[]
    assert b0['proof_review']['depends_on']==['batch_cutoff']
    assert b1['accepted_delivery']['conditional_dependency_on_cutoff_decision']=='COMMIT_AUTHORIZED_FIXED_BATCH'
    for a,b in zip(old['actual_negative_controls'],new['actual_negative_controls']):
        assert a['ledger_sha256']==b['ledger_sha256']
        for ar,br in zip(a['cases'],b['cases']):
            assert all(ar[k]==br[k] for k in ('case','verdict','qualified','selected','execution_authorized','conditional_status'))
            if ar['case'].startswith('actual_'):assert ar['result_fingerprint']==br['result_fingerprint']
    return {'protocol':'goal2_complex_terminal_replay_v1','classification':'Actual immutable historical GB2 ledgers and captured unpriced joint/periodic dossiers plus original failed GB1 proposal; fixed-cohort dates, branch statuses and cash are controlled conditional terms not actual outcomes; no scheduler execution, review or authority.',
            'parent':PARENT,'before':old,'after':new}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--worker',action='store_true')
    parser.add_argument('source',type=Path);parser.add_argument('ledgers',type=Path,nargs='+')
    args=parser.parse_args()
    print(json.dumps(worker(args.source,args.ledgers) if args.worker else main(args.source,args.ledgers),indent=2,sort_keys=True))
