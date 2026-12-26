"""Actual failed GB1 proposal on exact retained ledgers; conditional controls.
No new market work, no positive candidate or independent review asserted.
"""
import argparse,hashlib,json,subprocess,sys,tempfile
from pathlib import Path
from goal2_complex_terminal_replay import PINS,blob
PARENT='7ab86c12eb8b94ed601e5cbe2174352384595b25'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def worker(source,ledgers,response_file,phase):
    sys.path.insert(0,str(source.resolve()))
    import plan_integration as i
    import test_structural as base
    import test_recurring_cash as rec
    import test_batch_cash as batch
    import test_fixed_recurring_pilot as fixed_rec
    import test_fixed_batch_pilot as fixed_batch
    import test_objective_fit_packet as fit
    import test_plan_review_response as response
    from test_whole_plan_originals import fixture
    from test_whole_plan_recovery import case
    from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
    from test_plan_integration import invoke
    from goal2_captured_dossiers import historical_dossier
    def project(a):
        p=a['conditional_operating_plan']
        # Conditional event/cash and modeled results must remain exact. Only
        # operating stage resolution/decision dependencies are intentionally changed.
        return dict(verdict=a['verdict'],status=p['status'],
            numeric_sha256=i.fingerprint({k:v for k,v in a.items() if k.startswith('conditional_') and k!='conditional_operating_plan'}),
            outcome_sha256=i.fingerprint(p['modeled_outcome']),
            stage_sha256=i.fingerprint(p['stages']),stages={s['id']:{k:v for k,v in s.items() if k in
                ('depends_on','depends_on_any','resolution_rule','allowed_review_decisions','allowed_cutoff_decisions',
                 'conditional_dependency_on_review_decision','conditional_dependency_on_cutoff_decision',
                 'prior_stop_rule','authorized_in_current_plan','required_resolutions_by_branch','required_resolutions_by_cutoff_branch')}
                for s in p['stages'] if 'review' in s['id'] or s['id'] in ('reconcile','scale','batch_cutoff','accepted_delivery','period_1_commit','period_2_commit')},
            execution_authorized=a['execution_authorized'])
    actual=[]
    b=batch.BatchCashTest();fb=fixed_batch.FixedBatchPilotTest()
    for ledger in ledgers:
        h=sha(ledger);assert h==PINS[ledger.name]
        out=invoke(ledger,[base.OLD],base.GOAL);a=out['proposals'][0];integration=out['gb2_integration']
        assert a['conditional_cash']['settled_sales']==0 and a['conditional_cash']['net_cash']=='-50.00'
        assert integration['authenticated_qualified_count']==0 and integration['selected_plan'] is None and not out['execution_authorized']
        docs=json.loads(ledger.read_bytes())['investigations']['dossiers']
        rr=rec.proposal(price=next(x['low'] for x in historical_dossier(docs,'emergency_generator_monthly_test')['model']['inputs'] if x['name']=='rev'))
        joint=docs['pooled_local_advertising'][0]
        bb=b.terms(shared_fulfillment_cost=next(x['low'] for x in joint['model']['inputs'] if x['name']=='printing_per_home'))
        bb['price']=next(x['low'] for x in joint['model']['inputs'] if x['name']=='ad_slot_price')
        negatives=[]
        for proposal,g in [(rr,rec.goal()),(bb,fb.goal())]:
            neg=invoke(ledger,[proposal],g)
            assert neg['proposals'][0]['verdict']=='MISSING_INPUTS' and neg['gb2_integration']['authenticated_qualified_count']==0 and neg['gb2_integration']['selected_plan'] is None
            assert not neg['execution_authorized']
            negatives.append(i.fingerprint(neg))
        actual.append(dict(ledger_sha256=h,actual_failed_result_sha256=i.fingerprint(out),projection=project(a),missing_evidence_result_hashes=negatives,qualified=0,selected=None,execution_authorized=False))
        assert sha(ledger)==h
    p=b.terms(minimum_paid_units=6,refund_days=5);p['market_sales']=4
    controls={'archived_proposal_captured_context':project(base.StructuralTest().invoke(base.GOAL,[base.OLD])['proposals'][0]),
              'generic_recurring':project(rec.audit()),'generic_batch':project(b.audit(p))}
    fixed={'recurring':i.fingerprint(fixed_rec.audit(fixed_rec.terms(),fixed_rec.g())),
           'batch':i.fingerprint(fb.audit()),
           'scalar_complete_current':None,'scalar_actual_aggregate':None}
    f,run,m,o,q,r,c,orig=fixture()
    whole=run(m,whole_ref=q['fingerprint']+':44',whole_response=r,whole_originals=orig)
    assert whole['whole_review_original_binding']['all_original_bytes_match'] and not whole['execution_authorized']
    fixed['scalar_complete_current']=i.fingerprint(whole['current_result'])
    fixed['scalar_complete_envelope']=i.fingerprint(whole)
    neg,manifest=case(f,ACTUAL_AGGREGATE,all_receipts=True)
    ag=neg(manifest,whole_request=True)
    assert ag['whole_review_request'] is None
    fixed['scalar_actual_aggregate']=i.fingerprint(ag['current_result'])
    s,_,proposal,g=fit.ObjectiveFitPacket().feasible()
    q=invoke(s,[proposal],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']
    if phase=='old':response_file.write_text(json.dumps(response.synthetic_pass_shape(q),sort_keys=True))
    r=json.loads(response_file.read_text());current=response.synthetic_pass_shape(q)
    assert i.validate_plan_review_response(q,current)['valid_response']
    stale=i.validate_plan_review_response(q,r)
    assert stale['valid_response']==(phase=='old') and not stale.get('execution_authorized',False)
    return dict(actual=actual,controls=controls,fixed=fixed,controlled_review_request_sha256=q['fingerprint'],old_controlled_response_valid=stale['valid_response'],authority=False)
def main(parent,ledgers):
    assert blob(parent/'planning.py')==PARENT
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'old-response.json'
        def run(src,phase):
            return json.loads(subprocess.run([sys.executable,__file__,'--worker',phase,str(src),str(p),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
        before,after=run(parent,'old'),run(here,'new')
    assert before['fixed']==after['fixed']
    assert before['controlled_review_request_sha256']!=after['controlled_review_request_sha256']
    for a,b in zip(before['actual'],after['actual']):
        assert a['ledger_sha256']==b['ledger_sha256'] and a['missing_evidence_result_hashes']==b['missing_evidence_result_hashes']
    pairs=[(x['projection'],y['projection']) for x,y in zip(before['actual'],after['actual'])]
    pairs.extend((before['controls'][k],after['controls'][k]) for k in before['controls'])
    for a,b in pairs:
        for k in ('verdict','status','numeric_sha256','outcome_sha256','execution_authorized'):assert a[k]==b[k],k
        assert a['stage_sha256']!=b['stage_sha256']
        assert b['stages']['reconcile']['depends_on']==[] and not b['stages']['reconcile'].get('depends_on_any')
        assert 'NO_SUCCESS_PREREQUISITE' in b['stages']['reconcile']['resolution_rule']
    return dict(protocol='goal2_generic_terminal_replay_v1',classification='Actual recorded failed GB1 proposal replayed on original retained unqualified ledgers. Controlled generic cash branches and all positive/identity shapes are diagnostics, not observations. No new source, model, commercial approval or effect.',parent_planning_blob=PARENT,result_planning_blob=blob(here/'planning.py'),before=before,after=after,paired_numeric_and_outcome_matches=len(pairs))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    if '--worker' in sys.argv:
        p.add_argument('--worker',choices=('old','new'));p.add_argument('source',type=Path);p.add_argument('response_file',type=Path);p.add_argument('ledgers',type=Path,nargs='+');a=p.parse_args();o=worker(a.source,a.ledgers,a.response_file,a.worker)
    else:
        p.add_argument('parent',type=Path);p.add_argument('ledgers',type=Path,nargs='+');a=p.parse_args();o=main(a.parent,a.ledgers)
    print(json.dumps(o,sort_keys=True,indent=2))
