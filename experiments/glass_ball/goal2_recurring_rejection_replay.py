"""Actual unresolved service dossiers + explicitly controlled adverse renewal paths."""
import hashlib,json,sys
from decimal import Decimal as D
from pathlib import Path
import test_recurring_cash as r
import test_fixed_recurring_pilot as f
from test_plan_integration import invoke

def replay(path):
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    assert sha=='60f78683cc69f4943c3168d4786090ba37df5f8e4bcd8986c90f50d855e48385'
    docs=json.loads(raw)['investigations']['dossiers'];negative=[]
    for name,k in [('emergency_generator_monthly_test','rev'),('boiler_annual_safety_inspection','rev_price')]:
        d=docs[name][-1];terms={i['name']:i for i in d['model']['inputs']}
        assert terms[k]['low'] is None
        a=invoke(path,[r.proposal(price=terms[k]['low'])],r.goal())
        assert a['proposals'][0]['verdict']=='MISSING_INPUTS'
        i=a['gb2_integration'];assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None
        assert not a['execution_authorized']
        negative.append({'candidate':name,'actual_verdict':d['verdict'],'actual_reason':d['reason'],
            'actual_price_input':terms[k],'other_recorded_terms':terms,
            'plan_verdict':a['proposals'][0]['verdict'],'qualified_count':0,'selected_plan':None,'execution_authorized':False})
    p=f.terms();g=f.g();a=r.audit(p,g);design=a['conditional_recurring_pilot_audit']
    # No source claim that the controlled $100/$20 rate or buyer counts apply to the actual candidates.
    cases={k:v for k,v in design['scenarios'].items() if 'service_rejection_period_' in k}
    values={}
    for k,v in cases.items():
        units=[row['committed_units'] for row in v['periods']]
        paid=[row['cleared_units'] for row in v['periods']]
        # Independent arithmetic given explicitly controlled counts and fees.
        incurred=D(10)+D(2)*6+D(20)*sum(units)+D(5)*sum(paid)
        cleared=D(100)*sum(paid)
        assert D(v['committed_spend'])==incurred and D(v['total_spend'])==incurred
        assert D(v['net_cash'])==cleared-incurred and D(v['collected_cash'])==cleared
        assert not v['meets_fixed_thresholds'] and not D(v['unpaid_committed_expense'])
        assert sum(D(e['commitment_delta']) for e in v['events'])==incurred
        values[k]={'committed_units':units,'cleared_units':paid,'incurred':str(incurred),'collected':str(cleared),'net':str(cleared-incurred)}
    assert D(cases['service_rejection_period_1']['net_cash'])==218
    assert D(cases['full_cohort_service_rejection_period_2']['net_cash'])==758
    assert cases['full_cohort_service_rejection_period_2']['meets_target']
    assert not a['execution_authorized'] and not a['commercially_supported']
    return {'authority':'ACTUAL_UNRESOLVED_DOSSIER_NEGATIVES_AND_CONTROLLED_ADVERSE_PATHS_NOT_LIVE_MARKET_RESULTS',
            'ledger_sha256':sha,'actual_negative_cases':negative,
            'controlled_assumptions':'Fixed synthetic six contacts, three voluntary service periods, $100 unit price, $20 incurred service cost, $5 fee only on actual clearance, $10 setup and $2 per contact. No extra liability or recovery in limited scenario. Exact price, terms and actual renewal probabilities not proven.',
            'controlled_objective':g,'controlled_proposal':p,'controlled_rejection_scenarios':cases,
            'independent_arithmetic_oracle':values,'commercially_verified':False,'execution_authorized':False}
if __name__=='__main__':
    Path(sys.argv[2]).write_text(json.dumps(replay(Path(sys.argv[1])),sort_keys=True,indent=2)+'\n')
