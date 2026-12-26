"""Paired exact-source replay. Historical ledgers and Run23 receipt negative;
all complete typed buyer/role records and review identities are controlled.
No evidence, forecast, selection or execution authority.
"""
import argparse, hashlib, json, subprocess, sys, zipfile
from pathlib import Path
from goal2_complex_terminal_replay import PINS, blob
PARENT={'planning.py':'7ab86c12eb8b94ed601e5cbe2174352384595b25',
        'plan_integration.py':'82a2c5ddfe0d851fb5c8f4b43cfe38b62f5b6d2a',
        'acquisition_cohort.py':'f564886c64cbcd6d77b26a6daf380607e53097a1'}
RUN23_STATE='937f130dac077882b9ecd252d240b39741f57dfdfa9dddb2adbc46239d7783d3'
ARCHIVES={'consumed.zip':'001c6753f9edc811696e2663919ef9249ad63c5ce258c278f1e40655d2526609',
          'public-review.zip':'912bcd6c3b4502348ddaa51a1a8ab9c3e21b718c1d5cddecf5a09993c733129b',
          'receipts.zip':'672caf453088bbd9aa57aea4371517196f4207251f0cbe30bccf0d340b24571a'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def worker(source,run23,ledgers):
    sys.path.insert(0,str(source.resolve()))
    from test_whole_plan_ready import full_run,complete_inputs
    from test_whole_plan_recovery import complete_fixture,case,projection
    from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
    from test_acquisition_event_lineage import encode
    from test_plan_integration import invoke
    from test_structural import GOAL,OLD
    from goal2_captured_dossiers import historical_dossier
    from test_fixed_recurring_pilot import terms as recurring,g as recurring_goal
    from test_fixed_batch_pilot import FixedBatchPilotTest
    from decimal import Decimal
    import plan_integration as pi
    def project(out,b,q):
        c=out['gb2_integration']['whole_plan_challenge_manifest']
        assert not out['execution_authorized'] and out['gb2_integration']['selected_plan'] is None
        assert not q['whole_plan_review_verified'] and not c['whole_plan_review_verified']
        return dict(stage=q['status'],deterministic_holds=q['deterministic_holds'],
            semantic_challenges=q.get('mandatory_independent_semantic_challenges',[]),
            arithmetic_sha256=pi.fingerprint(b['acquisition_cohort_arithmetic']),
            matched=b['matched_count'],required=b['required_count'],
            manifest=c['status'],manifest_sha256=c['fingerprint'],
            ready_indices=c['challenge_ready_alternative_indices'],execution_authorized=False)
    cases={fault or 'complete_typed_declared':project(*full_run(fault)) for fault in
           (None,'dated_short','availability_line','missing_role','late_clearance','missing_acceptance','cash','refund','actual_aggregate_as_lines')}
    neg,manifest=case(complete_fixture(),ACTUAL_AGGREGATE,all_receipts=True)
    out=neg(manifest);cases['actual_aggregate']=project(out,*projection(out))
    assert cases['actual_aggregate']['stage']=='HOLD_DETERMINISTIC_RECONCILIATION'
    f,d,r,b=complete_inputs();run,m=case(f,encode(d),(r,b),all_receipts=True)
    actual=[]
    batch=FixedBatchPilotTest()
    for ledger in [*ledgers,run23/'reconstructed/state-after-intake.json']:
        digest=sha(ledger)
        assert digest==(RUN23_STATE if ledger.name=='state-after-intake.json' else PINS[ledger.name])
        docs=json.loads(ledger.read_bytes())['investigations']['dossiers']
        rec=historical_dossier(docs,'emergency_generator_monthly_test');joint=docs['pooled_local_advertising'][0]
        rinputs={i['name']:i['low'] for i in rec['model']['inputs']}
        binputs={i['name']:i['low'] for i in joint['model']['inputs']}
        assert rinputs['rev'] is binputs['ad_slot_price'] is binputs['printing_per_home'] is None
        rr=recurring();rr['price']=rinputs['rev'];bb=batch.terms();bb['price']=binputs['ad_slot_price'];bb['batch_contract']['shared_fulfillment_cost']=binputs['printing_per_home']
        rows=[]
        for name,q,gg in [('actual_original_failed',OLD,GOAL),('actual_periodic_missing_price',rr,recurring_goal()),
                         ('actual_joint_missing_price_and_cost',bb,batch.goal())]:
            o=invoke(ledger,[q],gg);a=o['proposals'][0];i=o['gb2_integration']
            assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not o['execution_authorized']
            if name=='actual_original_failed':assert a['conditional_cash']['settled_sales']==0 and Decimal(a['conditional_cash']['net_cash'])==-50
            else:assert a['verdict']=='MISSING_INPUTS'
            rows.append(dict(case=name,fingerprint=pi.fingerprint(o),verdict=a['verdict']))
        o=run(m,ledger);i=o['gb2_integration'];c=i['whole_plan_challenge_manifest']
        assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not o['execution_authorized']
        assert c['status']=='HOLD_NO_AUTHENTICATED_QUALIFIED_CANDIDATE'
        assert c['challenge_ready_alternative_indices']==[]
        actual.append(dict(ledger_sha256=digest,actual_controls=rows,complete_controlled_reference_on_unqualified_ledger=dict(
            status=c['status'],recovery_set=i['receipt_recovery_set']['status'],packets=len(i['review_packets']),
            fingerprint=pi.fingerprint(o),qualified=0,selected=None,execution_authorized=False)))
    return dict(cases=cases,actual_ledgers=actual)

def main(parent,run23,ledgers):
    here=Path(__file__).resolve().parent
    for name,h in PARENT.items():assert blob(parent/name)==h
    for name,h in ARCHIVES.items():assert sha(run23/name)==h
    with zipfile.ZipFile(run23/'receipts.zip') as z:
        s=json.loads(z.read('preflight-summary.json'));d=json.loads(z.read('native-reviewed-disposition-summary.json'))
    assert s['ledger_fingerprint']=='3225167bd42186060c68883d07740eab61681f0242a93f157fae75e498f07b94'
    assert s['native_selected_task_count']==2 and s['retrieval_error_count']==1
    assert s['native_scoped_association_count']==0 and s['native_constraint_association_count']==1
    assert d['commercial_qualification'] is False and d['paid_ready']==0
    def run(src):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(run23),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    a,b=(v['cases']['complete_typed_declared'] for v in (before,after))
    assert a['stage']=='HOLD_DETERMINISTIC_RECONCILIATION' and b['stage']=='INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY'
    assert a['arithmetic_sha256']==b['arithmetic_sha256'] and a['matched']==b['matched']==b['required']
    assert b['ready_indices']==[0] and a['manifest_sha256']!=b['manifest_sha256']
    assert {r['status'] for r in b['semantic_challenges']}=={'HOLD_STAGE_CLOCK_MAPPING_UNPROVEN','HOLD_DATED_REACHABILITY_UNPROVEN'}
    for k,v in after['cases'].items():
        if k=='complete_typed_declared':continue
        assert v['stage']=='HOLD_DETERMINISTIC_RECONCILIATION' and v['ready_indices']==[]
        assert before['cases'][k]['arithmetic_sha256']==v['arithmetic_sha256']
    assert before['cases']['actual_aggregate']==after['cases']['actual_aggregate']
    assert before['actual_ledgers']==after['actual_ledgers']
    return dict(protocol='goal2_whole_ready_replay_v1',
        classification='Original immutable real captured ledger/aggregate negatives; Run23 public artifacts exact and G1 prospective scheduling-only reconstruction, not original protected bytes. Positive typed observations, identities and review shapes are controlled. No market evidence, qualification, independent whole-plan approval, paid or business action.',
        parent=PARENT,run23=dict(id=51989924463,artifacts=ARCHIVES,protected_starting_ledger_reported=s['ledger_fingerprint'],
             prospective_scheduling_state=RUN23_STATE,selected_tasks=2,source_errors=1,scoped_associations=0,constraint_reviewed=1,commercial_qualification=False),
        before=before,after=after)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--worker',action='store_true');a.add_argument('source',type=Path);a.add_argument('run23',type=Path);a.add_argument('ledgers',type=Path,nargs='+');v=a.parse_args()
    print(json.dumps(worker(v.source,v.run23,v.ledgers) if v.worker else main(v.source,v.run23,v.ledgers),indent=2,sort_keys=True))
