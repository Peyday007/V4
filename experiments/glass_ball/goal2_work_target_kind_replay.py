"""Replay immutable archived E-2 cash scenarios with the objective kind removed.
The original archive is a plan, not live transaction evidence. Ordered events
are explicitly controlled translations; no payment or review authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT={'planning.py':'0a9862f8705d4323963808c6721e9884be13633e',
        'work_at_risk_timeline.py':'f1b282eae1b9f1dba2480e9a57082a017bcf77ec',
        'plan_integration.py':'d8504c9d1e1e09ba5f39073f971fd46d5d3327b2'}


def blob(p):
    r=p.read_bytes()
    return hashlib.sha1(b'blob '+str(len(r)).encode()+b'\0'+r).hexdigest()


def worker(src,archive,ledgers):
    sys.path.insert(0,str(src.resolve()))
    import goal2_work_scope_replay as earlier
    import goal2_dated_work_replay as historical
    from goal2_complex_terminal_replay import PINS
    import test_dated_work_exposure as dated
    from test_preproof_work_exposure import GOAL
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    from unittest.mock import patch
    import qualification

    previous=earlier.worker(src,archive,ledgers)
    # Reuse the exact original archive oracle, including T2 and T3 with
    # genuinely different dated costs. The translated sequences stay marked
    # controlled as the archive did not record actual event order/identities.
    with historical.redirect_stdout(historical.StringIO()) as output:
        arch=historical.runpy.run_path(str(archive/'ledger.py'),run_name='__main__')
    assert output.getvalue().encode()==(archive/'ledger-output.txt').read_bytes()
    proposals=[{'mechanism':'Controlled archive '+name,'preproof_work_contract':historical.bounded(2,3),
                'dated_work_contract':{'scope':dated.SCOPE,
                    'events':historical.scenario_events(arch[name],2,3,refund_closes=True),
                    'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':historical.PROOF_CUTOFF}}
               for name in ('T2','T3')]
    # The original objective is collected net of customer refunds. Omitting
    # its explicit kind must not reinterpret it as net operating cash.
    modes={'explicit_collected':dict(GOAL,target_kind='collected_cash'),
           'explicit_net':dict(GOAL,target_kind='net_cash'),
           'missing':{k:v for k,v in GOAL.items() if k!='target_kind'},
           'null':dict(GOAL,target_kind=None)}
    rows=[]
    for path in ledgers:
        h=hashlib.sha256(path.read_bytes()).hexdigest()
        assert h==PINS[path.name]
        bundle={}
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as review:
            for mode,g in modes.items():
                r=invoke(path,proposals,g)
                assert not r['execution_authorized'] and r['gb2_integration']['selected_plan'] is None
                assert r['gb2_integration']['authenticated_qualified_count']==0 and not r['gb2_integration']['review_packets']
                values=[]
                for label,p in zip(('T2','T3'),r['proposals']):
                    a=p['conditional_dated_work_audit']; m=a['conditional_objective_check']
                    common={k:v for k,v in a.items() if k not in ('conditional_objective_check','status')}
                    values.append({'scenario':label,'metric':m,'status':a['status'],
                        'deadline':a['at_objective_deadline'],'common_audit_sha256':fingerprint(common),
                        'full_audit_sha256':fingerprint(a),'result_sha256':fingerprint(p),
                        'objective_missing':r['missing_objective_inputs'],'actual_observations':a['actual_observations'],
                        'execution_authorized':p['execution_authorized']})
                bundle[mode]=values
            assert not review.called
        assert hashlib.sha256(path.read_bytes()).hexdigest()==h
        rows.append({'ledger_sha256':h,'modes':bundle,'qualified':0,'selected_plan':None,'review_reads':0})
    return {'previous':previous,'archive_target_cases':rows}


def main(parent,archive,ledgers):
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    here=Path(__file__).resolve().parent
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['previous']==after['previous']
    for b,a in zip(before['archive_target_cases'],after['archive_target_cases']):
        assert b['ledger_sha256']==a['ledger_sha256']
        for mode in ('explicit_collected','explicit_net'):
            assert b['modes'][mode]==a['modes'][mode],mode
        for col,net in zip(a['modes']['explicit_collected'],a['modes']['explicit_net']):
            assert col['metric']['target_met_on_declared_path'] is True
            assert net['metric']['target_met_on_declared_path'] is False
        for mode in ('missing','null'):
            for old,new in zip(b['modes'][mode],a['modes'][mode]):
                assert new['common_audit_sha256']==old['common_audit_sha256']
                assert old['metric']['target_kind']=='net_cash' and old['metric']['target_met_on_declared_path'] is False
                assert new['metric']['target_kind'] is None and new['metric']['amount'] is None
                assert new['metric']['target_met_on_declared_path'] is None and new['metric']['metric'] is None
                assert new['status']==old['status']=='HOLD_DATED_LIMIT_OR_CONTRACT_BREACH'
                assert new['objective_missing']==old['objective_missing']==['starting_cash','target_kind']
                assert not new['actual_observations'] and not new['execution_authorized']
    prior=before['previous']
    return {'protocol':'goal2_work_target_kind_replay_v1','classification':__doc__,
            'parent_blobs':PARENT,'result_blobs':{n:blob(here/n) for n in PARENT},
            'previous_scope_cases_equal':sum(len(r['cases']) for r in prior['scope_cases']),
            'previous_archive_scenario_equal':len(prior['prior_exact']['archived_scenario_pairs']),
            'previous_actual_negative_equal':len(prior['prior_exact']['actual'])*2,
            'explicit_metric_cases_equal':12,'missing_metric_cases_corrected':12,
            'before':before['archive_target_cases'],'after':after['archive_target_cases']}


if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__);p.add_argument('--parent',type=Path,required=True)
        p.add_argument('--archive',type=Path,required=True);p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
