"""Paired replay of exact archived E-2 plan/scenario ledger, NOT actual activity.

Date-only records lack intake, approval, owner workload and event order.
First replay original as an incomplete negative. Then derive explicitly
controlled ordered counterfactual scenarios using the archive's own values;
compare expense, bank and retained revision arithmetic with its original
oracle. No actual buyer identities, dates, cash or permissions inferred.
"""
import argparse
from contextlib import redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
import runpy
from unittest.mock import patch

from goal2_historical_preproof_replay import PINNED, LEDGER_SHA, blob, sha
from test_preproof_work_exposure import HISTORICAL, GOAL
from test_dated_work_exposure import model, ordered, action, timeline
from test_plan_integration import invoke
from work_at_risk_timeline import SCOPE

START=date(2026,11,29);DEADLINE=date(2026,12,29)
PROOF_CUTOFF=(date(2026,12,14)-START).days

def day(d):return (d-START).days

def money(x):return Decimal(str(x)).quantize(Decimal(".01"))

def strmoney(x):return str(money(x))


def bounded(rounds,revision_cost):
    return dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',
                revision_round_limit=rounds,revision_cost_per_round=revision_cost)


def scenario_events(ledger, rounds, revision_cost, *, refund_closes):
    """Controlled order, contract closure and workload, NOT observed intake.
    Every monetary event uses exact archive values; put hypothetical intake/
    work/acceptance before modeled payment on its same date, preserve all
    original dated cash payments, and insert bounded revision liability.
    """
    entries=ledger.entries;rows=[]
    for e in entries:
        if e.kind=="SPEND":
            if e.ref not in {x.ref for x in entries if x.kind=="CUSTOMER_PAYMENT"}:
                kind="FIXED_SPEND" if e.phase=="PRE" else "OTHER_SPEND"
                rows.append((day(e.date),action(kind,amount=strmoney(e.amount))))
    for p in [e for e in entries if e.kind=="CUSTOMER_PAYMENT"]:
        oid=p.ref
        fee=next(x for x in entries if x.kind=="PROCESSOR_FEE" and x.ref==oid)
        work=[x for x in entries if x.kind=="SPEND" and x.ref==oid]
        refund=next((x for x in entries if x.kind=="REFUND" and x.ref==oid),None)
        payout=next((x for x in entries if x.kind=="PAYOUT" and x.ref==oid),None)
        close=next((x for x in entries if x.kind=="OBLIGATION_CLOSE" and x.ref==oid),None)
        # The archive treats a refunded order as closed. A separately
        # labeled counterfactual tests what happens without that declaration.
        close_day=day(close.date) if close else day(refund.date) if refund and refund_closes else day(p.date)+37
        rows.append((day(p.date),action('INTAKE',order_id=oid,payer_id='controlled-payer-'+oid,
                     price=strmoney(p.amount),work_ceiling=strmoney(sum((money(x.amount) for x in work),Decimal(0))),
                     revision_round_limit=rounds,revision_cost_ceiling=revision_cost,
                     fee_ceiling=strmoney(fee.amount),close_not_before_day=close_day)))
        rows.extend((day(x.date),action('WORK_SPEND',order_id=oid,amount=strmoney(x.amount))) for x in work)
        rows.append((day(p.date),action('ACCEPT',order_id=oid)))
        rows.append((day(p.date),action('CAPTURE',order_id=oid,amount=strmoney(p.amount),fee=strmoney(fee.amount))))
        if payout:rows.append((day(payout.date),action('PAYOUT',order_id=oid,amount=strmoney(payout.amount))))
        if refund:rows.append((day(refund.date),action('REFUND',order_id=oid,amount=strmoney(refund.amount))))
        if close or refund and refund_closes:rows.append((close_day,action('CLOSE',order_id=oid)))
    return ordered(sorted(rows,key=lambda x:x[0]))


def original_date_only(ledger):
    # Preserve dates and actual archive categories, without pretending that
    # the order of the append calls is a real order of same-day effects.
    return [dict(day=day(e.date),sequence=None,owner_minutes=None,kind='FIXED_SPEND',amount=strmoney(e.amount))
            for e in ledger.entries if e.kind=='SPEND' and e.phase=='PRE' and
            e.ref not in {p.ref for p in ledger.entries if p.kind=='CUSTOMER_PAYMENT'}]


def run(archive,ledger_file):
    assert {n:blob((archive/n).read_bytes()) for n in PINNED}==PINNED
    assert sha(ledger_file.read_bytes())==LEDGER_SHA
    original=StringIO()
    with redirect_stdout(original):arch=runpy.run_path(str(archive/'ledger.py'),run_name='__main__')
    assert original.getvalue().encode()==(archive/'ledger-output.txt').read_bytes()
    actual_rows=original_date_only(arch['T1'])
    orig=model(actual_rows,terms=HISTORICAL,goal=GOAL,capture_proof_deadline_day=PROOF_CUTOFF)
    assert timeline(orig)['status']=='HOLD_INCOMPLETE_OR_UNBOUNDED_TIMELINE_BASIS'
    partial=model(actual_rows,terms=bounded(2,3),goal=GOAL,capture_proof_deadline_day=PROOF_CUTOFF)
    assert partial['verdict']=='INVALID' and 'date-only archives' in partial['reason']
    first_payment=next(e for e in arch['T1'].entries if e.kind=='CUSTOMER_PAYMENT')
    first_fee=next(e for e in arch['T1'].entries if e.kind=='PROCESSOR_FEE' and e.ref==first_payment.ref)
    # Even a controlled ordering of an exact archive payment cannot supply
    # missing intake and acceptance events or establish a real order.
    missing_intake=model(ordered([(day(first_payment.date),action('CAPTURE',order_id=first_payment.ref,
        amount=strmoney(first_payment.amount),fee=strmoney(first_fee.amount)))]),terms=bounded(2,3),
        goal=GOAL,capture_proof_deadline_day=PROOF_CUTOFF)
    assert missing_intake['verdict']=='INVALID' and 'prior open intake' in missing_intake['reason']
    cases=[];proposals=[]
    for name in ('T0','T1','T2','T3'):
        scenario=arch[name]
        rows=scenario.entries
        bank=money(scenario.settled_by(DEADLINE))-sum((money(e.amount) for e in rows if e.kind=='SPEND' and e.date<=DEADLINE),Decimal(0))
        expense=sum((money(e.amount) for e in rows if e.kind in ('SPEND','PROCESSOR_FEE') and e.date<=DEADLINE),Decimal(0))
        open_count=len(scenario.open_obligations(DEADLINE))
        for rounds,rc in ((2,3),(2,28),(3,43)):
            terms=bounded(rounds,rc)
            ev=scenario_events(scenario,rounds,rc,refund_closes=True)
            pp=model(ev,terms=terms,goal=GOAL,capture_proof_deadline_day=PROOF_CUTOFF)
            a=timeline(pp);d=a['at_objective_deadline']
            assert Decimal(d['bank_cash_delta'])==bank,(name,d,bank)
            assert Decimal(d['cumulative_expense'])==expense
            assert len(d['open_intakes'])==open_count
            assert Decimal(d['retained_expense_commitments'])==open_count*rounds*rc
            assert Decimal(d['committed_expense'])==expense+open_count*rounds*rc
            # Independent original-archive daily end-of-day oracle: no sorted
            # event sequence is necessary to establish this minimum observed
            # scenario exposure. For these cohorts all maxima match exactly.
            daily=[]
            for i in range(day(DEADLINE)+1):
                dt=START+timedelta(days=i)
                spent_day=sum((money(e.amount) for e in rows if e.kind in ('SPEND','PROCESSOR_FEE') and e.date<=dt),Decimal(0))
                reserve=money(arch['committed_open'](len(scenario.open_obligations(dt)),rc-3,rounds))
                daily.append((dt.isoformat(),spent_day+reserve))
            max_day,original_peak=max(daily,key=lambda x:x[1])
            assert Decimal(a['maximum_committed_expense'])==original_peak,(name,rounds,rc,a['maximum_committed_expense'],original_peak)
            assert a['cash_backing_fits'] is None and not pp['execution_authorized']
            assert a['first_cleared_threshold'] is None or a['first_capture_threshold']['day']<a['first_cleared_threshold']['day']
            assert a['status'].startswith('HOLD')
            assert a['conditional_objective_check']['target_met_on_declared_path']==(name in ('T2','T3'))
            if (name,rounds,rc) in (('T2',2,28),('T3',2,3)):
                assert Decimal(d['committed_expense'])<=2000<original_peak
                assert a['total_expense_cap_fits'] is False
            cases.append({'archived_scenario':name,'rounds':rounds,'revision_cost':rc,
                          'original_bank_delta':str(bank),'original_expense':str(expense),'original_open_count':open_count,'original_daily_peak_exposure':str(original_peak),'original_peak_first_day':max_day,
                          'recomputed_deadline':d,'first_capture_threshold':a['first_capture_threshold'],
                          'first_cleared_threshold':a['first_cleared_threshold'],
                          'before_cleared_threshold_peak_expense':a['before_cleared_threshold_peak_expense'],
                          'before_cleared_threshold_cap_fits':a['before_cleared_threshold_cap_fits'],
                          'no_proof_release_cap_fits':a['no_proof_release_cap_fits'],
                          'maximum_committed_expense':a['maximum_committed_expense'],'total_expense_cap_fits':a['total_expense_cap_fits'],
                          'required_opening_cash':a['peak_required_opening_cash'],'cash_backing_fits':a['cash_backing_fits'],
                          'status':a['status'],'conditional_objective_check':a['conditional_objective_check']})
            # One controlled timeline per archived scenario in actual ledger negative.
            if rounds==2 and rc==3:proposals.append({'mechanism':'Controlled archived scenario '+name,
                   'preproof_work_contract':terms,'dated_work_contract':dict(scope=SCOPE,events=ev,
                      minimum_paid_amount_per_order=1250,capture_proof_deadline_day=PROOF_CUTOFF)})
    extra=timeline(model(scenario_events(arch['T2'],2,3,refund_closes=False),
                         terms=bounded(2,3),goal=GOAL,capture_proof_deadline_day=PROOF_CUTOFF))
    assert len(extra['at_objective_deadline']['open_intakes'])==9
    assert Decimal(extra['at_objective_deadline']['retained_expense_commitments'])==54
    assert extra['final']['open_intakes']==['a7']
    proposals.append({'mechanism':'Actual original date-only archive', 'preproof_work_contract':HISTORICAL,
                      'dated_work_contract':dict(scope=SCOPE,events=actual_rows,
                       minimum_paid_amount_per_order=1250,capture_proof_deadline_day=PROOF_CUTOFF)})
    with patch('qualification.verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
        result=invoke(ledger_file,proposals,GOAL)
        gate.assert_not_called()
    assert result['gb2_integration']['authenticated_qualified_count']==0
    assert result['gb2_integration']['selected_plan'] is None and not result['execution_authorized']
    for p in result['proposals']:
        assert 'conditional_cash' not in p and p['plan_defensibility']['status']=='NOT_PROVEN'
        assert 'protected_plan_review_request' not in p['gb2_binding']
    return {'authority':'ORIGINAL HISTORICAL PLANNING INPUTS; CONTROLLED ORDERED SCENARIOS NOT REAL TRANSACTIONS',
            'archive_blobs':PINNED,'original_archive_output_sha256':sha((archive/'ledger-output.txt').read_bytes()),
            'actual_paid_gb2_ledger_sha256':LEDGER_SHA,'actual_paid_gb2_run':51752576246,
            'original_missing_bounds':timeline(orig),'date_only_order_negative':partial['reason'],'payment_without_intake_negative':missing_intake['reason'],
            'actual_archive_date_only_event_counts':{n:len(arch[n].entries) for n in ('T0','T1','T2','T3')},
            'controlled_cases_matched':len(cases),'cases':cases,
            'refund_does_not_implicitly_close_negative':{'deadline_open_count':len(extra['at_objective_deadline']['open_intakes']),
            'deadline_retained_expense_commitments':extra['at_objective_deadline']['retained_expense_commitments'],
            'final_open_intakes':extra['final']['open_intakes']},
            'real_ledger_proposals':len(result['proposals']),'review_reads':0,'selected_plan':None,'execution_authorized':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--archive',type=Path,required=True);p.add_argument('--ledger',type=Path,required=True)
    args=p.parse_args();print(json.dumps(run(args.archive,args.ledger),indent=2))
