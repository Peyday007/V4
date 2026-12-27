"""Paired immutable E-2 archive and actual GB2 negative ledgers.
Controlled local scope declarations on original planning terms are not
market evidence, actual payments, independent review, or authorization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PARENT='3ae9fc8b9b4b1abb10408aef0abc6316aa539af9'


def blob(p):
    raw=p.read_bytes()
    return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()


def worker(source,archive,ledgers):
    sys.path.insert(0,str(source.resolve()))
    import goal2_no_proof_release_replay as prior
    import test_dated_work_exposure as dated
    from test_preproof_work_exposure import HISTORICAL,GOAL
    from test_plan_integration import invoke
    from plan_integration import fingerprint
    from unittest.mock import patch
    import qualification

    # Reuse exact archive oracle and actual negative outputs with all prior
    # no-release transitions, rather than invent a fresh commercial fixture.
    previous=prior.worker(source,archive,ledgers)
    local={'currency':'USD','geography':'United States E-2 business-plan service','as_of':'2026-11-26'}
    goal=dict(dated.G,target=2500,objective_scope=dict(local,evidence_not_before='2026-11-26'))
    def p(scope,dated_path=True,terms=dated.TERMS):
        q={'mechanism':'Archived pay-after-approval E-2 service','preproof_work_contract':terms}
        if scope is not None:q['local_scope']=scope
        if dated_path:q['dated_work_contract']={'scope':dated.SCOPE,'events':dated.two_orders(),
            'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14}
        return q
    cases=[('matching',p(local)),('wrong_currency',p(dict(local,currency='EUR'))),
           ('wrong_market',p(dict(local,geography='France'))),('wrong_date',p(dict(local,as_of='2026-12-26'))),
           ('no_local_scope',p(None)),('malformed_currency',p(dict(local,currency='$'))),
           ('original_unbounded_no_local_scope',p(None,False,HISTORICAL))]
    out=[]
    def record(a):
        e=a.get('conditional_preproof_work_audit');d=a.get('conditional_dated_work_audit')
        return {'verdict':a['verdict'],'scope_contract':a.get('scope_contract'),'reason':a.get('reason'),
                'envelope_sha256':None if e is None else fingerprint(e),
                'envelope_status':None if e is None else e['status'],
                'maximum_commitment':None if e is None else e['maximum_preproof_commitment'],
                'dated_sha256':None if d is None else fingerprint(d),
                'dated_metric':None if d is None else d.get('conditional_objective_check'),
                'execution_authorized':a['execution_authorized'],'commercially_supported':a['commercially_supported'],
                'binding_status':a['gb2_binding']['status']}
    for path in ledgers:
        orig=hashlib.sha256(path.read_bytes()).hexdigest()
        assert orig==prior.PINS[path.name]
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as reviewer:
            results=invoke(path,[q for _,q in cases],goal)
            # Exact historical missing cash and local scope, then wrong
            # objective currency, and a separately incompatible payer route.
            missing=dict(goal);missing.pop('starting_cash')
            missing['objective_scope']=dict(goal['objective_scope'],currency='EUR')
            r2=invoke(path,[p(local),dict(p(None),payer_adverse_contract={'scope':'declared but overlapping'})],missing)
            r3=invoke(path,[p(local)],dict(dated.G,target=2500))
            assert not reviewer.called
        for r in (results,r2,r3):
            assert r['gb2_integration']['authenticated_qualified_count']==0
            assert r['gb2_integration']['selected_plan'] is None
            assert r['gb2_integration']['review_packets']==[]
            assert not r['execution_authorized']
        rows=dict(zip((n for n,_ in cases),map(record,results['proposals'])))
        rows.update(missing_cash_wrong_objective_currency=record(r2['proposals'][0]),
                    missing_cash_overlapping_adverse=record(r2['proposals'][1]),
                    no_objective_scope=record(r3['proposals'][0]))
        assert hashlib.sha256(path.read_bytes()).hexdigest()==orig
        out.append({'ledger_sha256':orig,'cases':rows,'selected_plan':None,'review_reads':0,'authenticated_qualified_count':0})
    return {'prior_exact':previous,'scope_cases':out}


def main(parent,archive,ledgers):
    assert blob(parent/'planning.py')==PARENT
    here=Path(__file__).resolve().parent
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['prior_exact']==after['prior_exact']
    for b,a in zip(before['scope_cases'],after['scope_cases']):
        assert b['ledger_sha256']==a['ledger_sha256']
        for named,new in a['cases'].items():
            old=b['cases'][named]
            assert not new['execution_authorized'] and not new['commercially_supported']
            if named=='matching':
                assert new['envelope_sha256']==old['envelope_sha256']
                assert new['dated_sha256']==old['dated_sha256']
                assert new['scope_contract']['status']=='ASSERTED_SCOPE_MATCH_NOT_VERIFIED'
                assert new['dated_metric']['target_met_on_declared_path']
                continue
            assert new['envelope_sha256'] is None and new['dated_sha256'] is None,named
            assert new['verdict']=={
                'wrong_currency':'OBJECTIVE_SCOPE_MISMATCH','wrong_market':'OBJECTIVE_SCOPE_MISMATCH',
                'wrong_date':'OBJECTIVE_SCOPE_MISMATCH','no_local_scope':'MISSING_LOCAL_SCOPE',
                'malformed_currency':'INVALID','original_unbounded_no_local_scope':'MISSING_LOCAL_SCOPE',
                'missing_cash_wrong_objective_currency':'OBJECTIVE_SCOPE_MISMATCH',
                'missing_cash_overlapping_adverse':'INVALID','no_objective_scope':'OBJECTIVE_SCOPE_REQUIRED'}[named]
            assert old['envelope_sha256'] is not None,named
            if named not in ('original_unbounded_no_local_scope',):
                assert old['dated_metric']['target_met_on_declared_path'],named
    # Preserve prior result fingerprints in a compact explicit digest.
    import hashlib
    digest=lambda x:hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()
    return {'protocol':'goal2_work_scope_replay_v1','classification':__doc__,
            'parent_planning_blob':PARENT,'result_planning_blob':blob(here/'planning.py'),
            'archive_and_prior_replay_sha256':digest(before['prior_exact']),
            'archive_blobs':before['prior_exact']['archive_blobs'],
            'archived_scenario_equal':len(before['prior_exact']['archived_scenario_pairs']),
            'prior_actual_negative_equal':len(before['prior_exact']['actual'])*2,
            'previous_controlled_no_release_equal':len(before['prior_exact']['controls']),
            'scope_case_comparisons':sum(len(p['cases']) for p in after['scope_cases']),
            'before':before['scope_cases'],'after':after['scope_cases']}


if __name__=='__main__':
    if sys.argv[1]=='--worker':
        print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),list(map(Path,sys.argv[4:]))),sort_keys=True))
    else:
        p=argparse.ArgumentParser(description=__doc__)
        p.add_argument('--parent',type=Path,required=True);p.add_argument('--archive',type=Path,required=True)
        p.add_argument('ledgers',type=Path,nargs=3)
        a=p.parse_args();print(json.dumps(main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
