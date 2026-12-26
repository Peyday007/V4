"""Replay real corpus negatives and separately controlled response claims."""
import copy
import hashlib
import json
import sys
from pathlib import Path
import qualification
import plan_integration as p
from test_omitted_local_review import fit_case,translation_case,supports
from test_plan_review_response import shaped,synthetic_pass_shape
from test_plan_integration import invoke
from test_standing_cash import schedule


def main(ledger):
    raw=ledger.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    state=json.loads(raw)
    assert not qualification.review_packets(state)
    scope={
      'niche_data_aggregation_licensing':['gateway_monthly_fee','gateway_months','price_per_dataset','working_capital_need'],
      'venue_rental_coordination':['acquisition_cost_per_venue','event_total_value','working_capital_needed'],
      'freight_brokerage':['carrier_cost_per_load','shipper_acquisition_cost_per_load','financing_cost_per_load','working_capital_amount_per_load'],
      'security_camera_install':['revenue_range','person_hours','over_insurance','over_winning_the_customer'],
      'kiosk_touch_screen_installation':['selling_price','licensing_fee','permit_cost'],
    }
    cs,proposal,goal,fit=fit_case()
    proposals=[];actual=[]
    for key,names in scope.items():
        row=state['investigations']['dossiers'][key][-1]
        m=p.source_term_manifest(row['model'],row['result'],row['findings'])
        assert not m['local_translation_verified']
        actual.append(dict(candidate=key,dossier_sha256=p.fingerprint(row),verdict=row['verdict'],
            terms={name:{k:m['terms'][name].get(k) for k in ('source_state','computed_range','role','meaning')} for name in names}))
        q=copy.deepcopy(proposal);q['gb2_binding']['candidate']=key;proposals.append(q)
    assert actual[0]['terms']['gateway_monthly_fee']['computed_range']==[20.,30.]
    assert actual[0]['terms']['gateway_months']['source_state']=='ASSUMED_NOT_SOURCE_PROOF'
    assert actual[0]['terms']['price_per_dataset']['computed_range'] is None
    assert actual[-1]['terms']['selling_price']['computed_range'] is None
    result=invoke(ledger,proposals,goal)
    assert result['gb2_integration']['authenticated_qualified_count']==0
    assert result['gb2_integration']['selected_plan'] is None and not result['execution_authorized']
    for record,row in zip(actual,result['proposals']):
        binding=row['gb2_binding']; assert binding['status']=='PACKET_NOT_CURRENT'
        assert 'objective_fit_review_request' not in binding and 'source_to_local_translation_request' not in binding
        record['binding_status']=binding['status'];record['execution_authorized']=row['execution_authorized']
        assert not row['execution_authorized']
    controls=[]
    for req in (fit,translation_case()):
        for key,desc in req['review_response_schema']['checks'].items():
            if desc['item_kind']!='local_term' or not desc['allow_not_applicable']:continue
            bad=p.validate_plan_review_response(req,supports(req,key))
            absent=p.validate_plan_review_response(req,synthetic_pass_shape(req))
            unresolved=p.validate_plan_review_response(req,shaped(req))
            assert not bad['valid_response'] and absent['valid_response'] and unresolved['valid_response']
            assert all(not val['evidence_verified'] and not val['execution_authorized'] for val in (bad,absent,unresolved))
            controls.append(dict(request=req['protocol'],check=key,rejected=bad['reason'],
                explicit_nonapplicability_shape_valid=True,unresolved_shape_valid=True,evidence_verified=False,execution_authorized=False))
    assert len(controls)==7
    # Controlled scenario uses the lower recorded monthly fee only as an
    # illustrative NEW cost, not a known freight-specific obligation.
    amt=actual[0]['terms']['gateway_monthly_fee']['computed_range'][0]
    q=copy.deepcopy(proposal);q['standing_cost_contract']=schedule(('fixture-standing',0,amt))
    before=invoke(cs,[proposal],goal)['proposals'][0]
    after=invoke(cs,[q],goal)['proposals'][0]
    old_cash=before['conditional_execution_sequence']['no_proof_release']['cash']
    new_cash=after['conditional_execution_sequence']['no_proof_release']['cash']
    revised=after['gb2_binding']['source_to_local_translation_request']
    assert old_cash['meets_target'] and not new_cash['meets_target']
    assert not p.validate_plan_review_response(revised,synthetic_pass_shape(fit))['valid_response']
    def short(c):return {k:c[k] for k in ('net_cash','meets_target','committed_spend','standing_cost_spend','settled_sales')}
    return dict(classification='Actual immutable unqualified candidate dossiers; separate controlled malformed reviewer and cash scenario, no receipts or qualification fabricated',
        actual_ledger_sha256=sha,actual_candidates=actual,actual_qualified_count=0,selected_plan=None,execution_authorized=False,
        omitted_local_controls=controls,controlled_cost_revision=dict(amount=amt,old_request=fit['fingerprint'],new_request=revised['fingerprint'],
        stale_response_refused=True,without_proof_release_before=short(old_cash),without_proof_release_after=short(new_cash)))
if __name__=='__main__':print(json.dumps(main(Path(sys.argv[1])),indent=2,sort_keys=True))
