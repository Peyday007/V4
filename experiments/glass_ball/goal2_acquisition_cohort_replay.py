"""Immutable actual ledger and actual aggregate receipt, controlled cohort arithmetic."""
import copy, hashlib, json, sys
from pathlib import Path
from goal2_acquisition_scope_replay import main as previous
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE, fixture, export, recover, audit, event


def main(paid,native,current_native):
    prior=Path(__file__).with_name('goal2_acquisition_scope_replay_receipt.json')
    expected=json.loads(prior.read_bytes());current=previous(paid,native)
    assert current['actual_cohorts']==expected['actual_cohorts']
    assert current['untouched_previous_real_probes']==expected['untouched_previous_real_probes']
    # Latest operating ledger has incorporated retained paid findings. Re-read
    # exact branch bytes; do not assume they are unchanged from old native pin.
    import qualification, plan_integration as integration
    from test_plan_integration import invoke
    from test_payer_adverse_owner import obj
    path=Path(current_native);raw=path.read_bytes();current_sha=hashlib.sha256(raw).hexdigest()
    assert current_sha=='4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'
    state=json.loads(raw);assert not qualification.review_packets(state)
    props=[];fresh=[]
    for row in current['actual_cohorts']['native']['cases']:
        cid=row['candidate'];d=state['investigations']['dossiers'][cid][-1]
        prop={k:d['frame'][v] for k,v in integration.FRAME_FIELDS.items()}
        prop.update(price=None,cost_per_sale=None,gb2_binding=dict(candidate=cid,packet_fingerprint=integration.fingerprint(d),transaction_unit=d['model']['unit']))
        props.append(prop);fresh.append(dict(candidate=cid,dossier_fingerprint=integration.fingerprint(d),source_verdict=d['verdict']))
    checked=invoke(path,props,obj());assert checked['gb2_integration']['authenticated_qualified_count']==0 and checked['gb2_integration']['selected_plan'] is None and not checked['execution_authorized']
    for row,a in zip(fresh,checked['proposals']):
        assert a['verdict']=='MISSING_INPUTS' and a['gb2_binding']['status']=='PACKET_NOT_CURRENT'
        row.update(verdict=a['verdict'],binding=a['gb2_binding']['status'],execution_authorized=False)
    f=fixture();base=export(f[4],f[5])
    actual=recover(f,ACTUAL_AGGREGATE)
    assert actual['status']=='HOLD_NO_MATCHED_TYPED_COHORT'
    rows=[]
    for name in ('coherent_small_sample','duplicate_buyer','late_payment','overlapping_pool','recorded_after_cutoff','changed_scope','short_pool_and_refund','censored_due_snapshot_day'):
        q=copy.deepcopy(base)
        if name=='duplicate_buyer':q['prospects'].append(copy.deepcopy(q['prospects'][0]))
        if name=='late_payment':q['prospects'][0]['paid']=event('paid-0','2026-12-05');q['prospects'][0]['accepted']=event('accept-0','2026-12-05')
        if name=='overlapping_pool':q['remaining_reachable_ids'].append('buyer-0')
        if name=='recorded_after_cutoff':q['prospects'][0]['paid']['recorded_on']='2026-12-25'
        if name=='changed_scope':q['cohort_scope']['buyer']='different buyer'
        if name=='short_pool_and_refund':q['remaining_reachable_ids']=[];q['prospects'][0]['refund']=event('refund-0','2026-12-07')
        if name=='censored_due_snapshot_day':
            q['first_contact_on']=q['last_contact_on']='2026-12-22'
            for i,r in enumerate(q['prospects']):r.update(contact=event('new-'+str(i),'2026-12-22'),reply=None,paid=None,accepted=None,cleared=None)
        result=audit(f,q)
        assert not result['evidence_verified'] and not result['execution_authorized']
        rows.append(dict(case=name,result=result))
    ff=fixture(fit=True);fit=audit(ff,export(ff[4],ff[5]));assert fit['status']=='POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY'
    return dict(classification='Actual immutable unqualified GB2 ledgers and actual historical campaign aggregate bytes; deliberately synthetic observation export and review identities for arithmetic only, no buyer or payment invented as real.',
        prior_replay_sha256=hashlib.sha256(prior.read_bytes()).hexdigest(),actual_ledger_cohorts_unchanged=True,
        actual_paid_dossier_count=len(current['actual_cohorts']['paid']['cases']),actual_native_dossier_count=len(current['actual_cohorts']['native']['cases']),
        current_native_operating_head='62d5bc1772e9917069cd2440c641f6a0c9eed6a3',current_native_ledger_sha256=current_sha,current_native_controls=fresh,
        prior_payer_negative_controls=current['untouched_previous_real_probes'],actual_aggregate=dict(run_id=51868623105,job_id=160360135664,
        line_sha256=hashlib.sha256(ACTUAL_AGGREGATE).hexdigest(),line=ACTUAL_AGGREGATE.decode().strip(),result=actual),
        controlled=rows,controlled_fit=fit,actual_qualified_count=0,selected_plan=None,execution_authorized=False)

if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
