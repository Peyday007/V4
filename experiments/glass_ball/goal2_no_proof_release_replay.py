"""Paired V5 E-2 archive and unqualified GB2 receipts. No actual transaction inferred.
Historical E-2 ledger is a planning scenario, not recorded buyer activity.
Controlled post-clearance expansions explicitly challenge the no-release path.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from goal2_complex_terminal_replay import PINS, blob
PARENT_WORK_BLOB='b572c61f94c5d8931369d5f622be0ecccd92a54a'


def worker(source,archive,ledgers):
    sys.path.insert(0,str(source.resolve()))
    import goal2_dated_work_replay as historical
    import test_dated_work_exposure as dated
    import plan_integration as integration
    import test_structural as scalar
    from test_plan_integration import invoke
    from test_preproof_work_exposure import audit,HISTORICAL,GOAL
    assert {n:historical.blob((archive/n).read_bytes()) for n in historical.PINNED}==historical.PINNED
    with historical.redirect_stdout(historical.StringIO()) as output:
        arch=historical.runpy.run_path(str(archive/'ledger.py'),run_name='__main__')
    assert output.getvalue().encode()==(archive/'ledger-output.txt').read_bytes()
    missing=dated.timeline(dated.model(historical.original_date_only(arch['T1']),terms=HISTORICAL,goal=GOAL,
                                      capture_proof_deadline_day=historical.PROOF_CUTOFF))
    assert missing['status']=='HOLD_INCOMPLETE_OR_UNBOUNDED_TIMELINE_BASIS'
    cases=[]
    for label in ('T0','T1','T2','T3'):
        for rounds,cost in ((2,3),(2,28),(3,43)):
            rows=historical.scenario_events(arch[label],rounds,cost,refund_closes=True)
            a=dated.timeline(dated.model(rows,terms=historical.bounded(rounds,cost),goal=GOAL,
                                         capture_proof_deadline_day=historical.PROOF_CUTOFF))
            assert a['status'].startswith('HOLD') and not a['execution_authorized']
            cases.append(dict(label=label,rounds=rounds,cost=cost,events_sha256=integration.fingerprint(rows),
                              result_sha256=integration.fingerprint(a)))
    actual=[]
    proposal=dict(mechanism='Historical pay-after-approval service',preproof_work_contract=HISTORICAL)
    for p in ledgers:
        h=hashlib.sha256(p.read_bytes()).hexdigest();assert h==PINS[p.name]
        out=invoke(p,[proposal],GOAL);old=invoke(p,[scalar.OLD],scalar.GOAL)
        assert out['proposals'][0]['conditional_preproof_work_audit']['status']=='HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE'
        for result in (out,old):
            assert result['gb2_integration']['authenticated_qualified_count']==0
            assert result['gb2_integration']['selected_plan'] is None and not result['execution_authorized']
        actual.append(dict(ledger_sha256=h,historical_result_sha256=integration.fingerprint(out),
                           failed_scalar_result_sha256=integration.fingerprint(old),selected_plan=None,
                           authenticated_qualified_count=0,execution_authorized=False))
        assert hashlib.sha256(p.read_bytes()).hexdigest()==h
    rows=dated.two_orders()
    third=dict(dated.intake('c','buyer-c'),work_ceiling=0,revision_round_limit=0,revision_cost_ceiling=0,fee_ceiling=0)
    variants={'original_two_orders':[], 'zero_cost_third_intake':[third], 'one_dollar_extra':[dated.action('OTHER_SPEND',amount=1)],
              'third_then_refund_then_fourth':[third,dated.action('REFUND',order_id='b',amount=1250),dict(third,order_id='d',payer_id='buyer-d')]}
    controls={}
    for name,extra in variants.items():
        ev=rows[:11]+[dict(day=25,sequence=0,owner_minutes=0,**e) for e in extra]+rows[11:]
        ev=[dict(e,sequence=i+1) for i,e in enumerate(ev)]
        a=dated.timeline(dated.model(ev,goal=dict(dated.G,target=2500)))
        controls[name]=dict(events_sha256=integration.fingerprint(ev),status=a['status'],
                           terms=a['declared_preproof_term_violations'],peak=a['maximum_committed_expense'],
                           cap_fits=a['no_proof_release_cap_fits'],first_cleared=a['first_cleared_threshold'],
                           objective=a['conditional_objective_check'],deadline=a['at_objective_deadline'],
                           actual_observations=a['actual_observations'],execution_authorized=a['execution_authorized'])
    return dict(archive_blobs=historical.PINNED,archive_output_sha256=historical.sha((archive/'ledger-output.txt').read_bytes()),
                original_unbounded=missing,archived_scenario_pairs=cases,actual=actual,controls=controls)


def main(parent,archive,ledgers):
    assert blob(parent/'work_at_risk_timeline.py')==PARENT_WORK_BLOB
    here=Path(__file__).resolve().parent
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),*map(str,ledgers)],
                                        check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    for key in ('archive_blobs','archive_output_sha256','original_unbounded','archived_scenario_pairs','actual'):
        assert before[key]==after[key],key
    for key,b in before['controls'].items():
        a=after['controls'][key]
        for field in set(a)-{'status','terms'}:
            assert a[field]==b[field],(key,field)
        assert not a['execution_authorized'] and not a['actual_observations']
        if key=='original_two_orders':
            assert a==b
        else:
            assert a['status']=='HOLD_DATED_LIMIT_OR_CONTRACT_BREACH'
            assert len(a['terms'])==len(b['terms'])+1
            assert a['terms'][0]['sequence']==12
    return dict(protocol='goal2_no_proof_release_replay_v1',classification=__doc__,
                parent_work_blob=PARENT_WORK_BLOB,result_work_blob=blob(here/'work_at_risk_timeline.py'),
                original_archived_scenario_checks=12,real_ledger_negative_pairs=6,
                before=before,after=after)


if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
