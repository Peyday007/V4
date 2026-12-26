"""Reproduce controlled chronology stress plus immutable archived/GB2 negative controls.

This is offline diagnostic arithmetic, not an actual market outcome or a plan.
Usage: python goal2_failed_unit_cost_stress_replay.py LEDGER [OUTPUT]
"""
import hashlib
import json
from pathlib import Path
import sys

from test_fixed_pilot_design import get,p,g
from test_preproof_work_exposure import audit,HISTORICAL
from test_plan_integration import invoke
from test_fit_admission_prerequisites import scoped_fit

def replay(ledger):
    ledger=Path(ledger)
    ledger_sha=hashlib.sha256(ledger.read_bytes()).hexdigest()
    if ledger_sha!='60f78683cc69f4943c3168d4786090ba37df5f8e4bcd8986c90f50d855e48385':
        raise ValueError('expected exact paid run 51752576246 ledger')
    archive_receipt=Path(__file__).with_name('goal2_historical_preproof_replay_receipt.json')
    scenarios={}
    for name,objective in [('cap500',g(target=900,deadline_days=30,cap=500,starting_cash=260)),
                           ('cap1000',g(target=900,deadline_days=30,cap=1000,starting_cash=260)),
                           ('pilot_only',g())]:
        a,v=get(p(),objective)
        j=v['fixed_design_audit']['joined_threshold_path']
        scenarios[name]={'objective':objective,'base_fits':j['fits'],'base_net_cash':j['net_cash'],
                         'base_committed':j['committed_expense'],'stress':j['all_contact_unit_cost_sensitivity'],
                         'execution_authorized':a['execution_authorized']}
    _,archive=audit(HISTORICAL)
    _,p0,g0,_=scoped_fit()
    actual=invoke(ledger,[p0],g0)
    return {'authority':'CONTROLLED CONDITIONAL ECONOMIC STRESS; ACTUAL ARCHIVED PLAN TERMS AND REAL GB2 LEDGER AS NEGATIVE CONTROLS; NO MARKET OUTCOMES',
            'prior_exact_archive_receipt_sha256':hashlib.sha256(archive_receipt.read_bytes()).hexdigest(),
            'archived_terms_hold':archive['conditional_preproof_work_audit']['status'],
            'archived_maximum_commitment':archive['conditional_preproof_work_audit']['maximum_preproof_commitment'],
            'archived_execution_authorized':archive['execution_authorized'],
            'real_gb2_ledger_sha256':ledger_sha,
            'real_authenticated_qualified_count':actual['gb2_integration']['authenticated_qualified_count'],
            'real_selected_plan':actual['gb2_integration']['selected_plan'],
            'real_execution_authorized':actual['execution_authorized'],'controlled_stress_cases':scenarios}

if __name__=='__main__':
    result=json.dumps(replay(sys.argv[1]),indent=2,sort_keys=True)+'\n'
    if len(sys.argv)>2:Path(sys.argv[2]).write_text(result)
    else:print(result,end='')
