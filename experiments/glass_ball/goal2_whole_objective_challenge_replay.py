"""Actual historical negative ledgers + actual campaign aggregate; controlled comparisons."""
import argparse,copy,hashlib,importlib.util,json,sys
from pathlib import Path
from unittest.mock import patch
import plan_integration as p
from test_whole_plan_recovery import case,complete_fixture,projection
from test_whole_plan_challenge import challenge
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE,fixture
from test_acquisition_event_lineage import encode
from test_acquisition_role_clock import controlled,bind_roles
from goal2_captured_dossiers import CAPTURED_51752576246

PINS={'public-research-state.json':'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295',
      'native-c8.json':'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc',
      'native-current-62d5.json':'4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'}

def without_challenge(out):
    return dict(out,gb2_integration={k:v for k,v in out['gb2_integration'].items() if k!='whole_plan_challenge_manifest'})

def compact(packet):
    out={k:v for k,v in packet.items() if k not in ('alternatives','independent_task_requirement')}
    out['independent_task_requirement_sha256']=p.fingerprint(packet['independent_task_requirement'])
    out['alternatives']=[dict({k:v for k,v in row.items() if k!='external_receipt_addresses'},
        external_receipt_address_count=len(row['external_receipt_addresses']),
        external_receipt_addresses_sha256=p.fingerprint(row['external_receipt_addresses'])) for row in packet['alternatives']]
    return out

def main(before,ledgers):
    spec=importlib.util.spec_from_file_location('g2_parent',before)
    parent=importlib.util.module_from_spec(spec);spec.loader.exec_module(parent)
    assert hashlib.sha1(b'blob '+str(before.stat().st_size).encode()+b'\0'+before.read_bytes()).hexdigest()=='726000ba285fd1f2021ee1599b5ed236e46d902f'
    f=complete_fixture();run,m=case(f,ACTUAL_AGGREGATE,all_receipts=True)
    alternate=dict(f[1],price=100,refund_reserve=100)
    a=run(m);b=run(m,alternatives=[alternate]);c=run(m,alternatives=[dict(alternate,refund_reserve=101)])
    with patch.dict(sys.modules,plan_integration=parent):
        pa=run(m);pb=run(m,alternatives=[alternate]);pc=run(m,alternatives=[dict(alternate,refund_reserve=101)])
    assert all(without_challenge(x)==y for x,y in [(a,pa),(b,pb),(c,pc)])
    old=[x['proposals'][0]['gb2_binding']['whole_plan_review_preparation']['fingerprint'] for x in (pa,pb,pc)]
    assert len(set(old))==1
    new=[challenge(x) for x in (a,b,c)]
    assert len({x['fingerprint'] for x in new})==3
    assert all(x['status']=='HOLD_NO_CHALLENGE_READY_ALTERNATIVE' for x in new)
    assert not p.whole_plan_challenge_matches_current(new[0]['fingerprint'],b)
    assert not p.whole_plan_challenge_matches_current(new[1]['fingerprint'],c)
    assert p.whole_plan_challenge_matches_inputs(new[1]['fingerprint'],f[2],[f[1],alternate],b)
    assert not p.whole_plan_challenge_matches_inputs(new[1]['fingerprint'],f[2],[alternate,f[1]],b)
    assert projection(b)[0]['matched_count']==projection(b)[0]['required_count']==43
    actual=[]
    for ledger in ledgers:
        digest=hashlib.sha256(ledger.read_bytes()).hexdigest()
        assert PINS[ledger.name]==digest
        # Existing actual dossier identifiers; proposals remain controlled
        # and intentionally have stale packet fingerprints.
        alternatives=[dict(f[1],gb2_binding=dict(f[1]['gb2_binding'],candidate=k)) for k in CAPTURED_51752576246]
        out=run(m,ledger,alternatives=alternatives)
        with patch.dict(sys.modules,plan_integration=parent):
            old_out=run(m,ledger,alternatives=alternatives)
        assert without_challenge(out)==old_out
        packet=challenge(out)
        assert packet['status']=='HOLD_NO_AUTHENTICATED_QUALIFIED_CANDIDATE'
        assert packet['challenge_ready_alternative_indices']==[] and packet['submitted_alternative_count']==4
        assert all(x['binding_status']=='PACKET_NOT_CURRENT' for x in packet['alternatives'])
        actual.append({'ledger_sha256':digest,'review_ready_packets':len(out['gb2_integration']['review_packets']),
                       'qualified':0,'controlled_stale_candidate_binding_names':list(CAPTURED_51752576246),
                       'challenge':compact(packet),'prior_output_unchanged':True})
    r=fixture(True,collection_days=5);doc,data=controlled(r);rr,data=bind_roles(doc,data)
    role_run,rm=case(r,encode(doc),(rr,data),all_receipts=True)
    role=role_run(rm,alternatives=[{'buyer':'unmatched'}])
    with patch.dict(sys.modules,plan_integration=parent):role_old=role_run(rm,alternatives=[{'buyer':'unmatched'}])
    assert without_challenge(role)==role_old
    rb,rstage=projection(role)
    assert rb['acquisition_cohort_arithmetic']['transaction_role_timing']['cash_reconciliation']['status']=='HOLD_DECLARED_CASH_DISCREPANCY'
    rc=challenge(role)
    assert rc['status']=='HOLD_NO_CHALLENGE_READY_ALTERNATIVE'
    stale=copy.deepcopy(m);stale['routes'][0]['response_fingerprint']='a'*64
    st=challenge(run(stale))
    assert st['status']=='HOLD_INVALID_CURRENT_REVIEW_OR_RECOVERY_SET'
    return {'protocol':'goal2_whole_objective_challenge_replay_v1',
            'classification':'Exact historical actual ledgers and campaign aggregate. All proposal alternatives, review identities/companion amounts and role events are controlled probes, not actual market observations or reviewer evidence.',
            'actual_aggregate_sha256':hashlib.sha256(ACTUAL_AGGREGATE).hexdigest(),
            'prior_recovery_receipt_sha256':hashlib.sha256(Path(__file__).with_name('goal2_whole_plan_recovery_replay_receipt.json').read_bytes()).hexdigest(),
            'parent_per_alternative_preparation_fingerprints':old,
            'changed_portfolio_fingerprints':[x['fingerprint'] for x in new],
            'exact_parent_output_unchanged_except_new_manifest':True,
            'aggregate_cases':[{'byte_matches':43,'manifest':compact(x)} for x in new],
            'actual_ledger_negative_cases':actual,
            'role_cash_discrepancy':{'matched':rb['matched_count'],'required':rb['required_count'],
                  'status':'HOLD_DECLARED_CASH_DISCREPANCY','manifest':compact(rc)},
            'stale_recovery':compact(st),'selected_plan':None,'execution_authorized':False}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--before',required=True,type=Path);ap.add_argument('ledgers',nargs=3,type=Path)
    a=ap.parse_args()
    print(json.dumps(main(a.before,a.ledgers),sort_keys=True,indent=2))
