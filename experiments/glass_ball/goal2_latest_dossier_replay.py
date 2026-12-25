"""Actual latest dossier changes, separate from immutable historical regressions."""
import hashlib,json,sys
from pathlib import Path
import plan_integration as p
import qualification
from goal2_captured_dossiers import historical_dossier,CAPTURED_51752576246
from test_objective_fit_packet import ObjectiveFitPacket
from test_plan_integration import invoke

LATEST='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'

def replay(path):
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    assert sha==LATEST
    state=json.loads(raw);docs=state['investigations']['dossiers']
    actual={}
    for k,old_fp in CAPTURED_51752576246.items():
        old=historical_dossier(docs,k);latest=docs[k][-1]
        assert p.fingerprint(old)==old_fp
        for mutated in ([row for row in docs[k] if p.fingerprint(row)!=old_fp],docs[k]+[old]):
            try:historical_dossier({k:mutated},k)
            except AssertionError:pass
            else:raise AssertionError("missing or duplicated original capture silently accepted")
        m=p.source_term_manifest(latest['model'],latest['result'],latest['findings'])
        assert latest['verdict'] in ('OPEN','PARKED') and not m['local_translation_verified']
        terms={n:{'declared_input':v['declared_input'],'computed_range':v['computed_range'],'source_state':v['source_state'],'finding_ids':v['finding_ids']}
               for n,v in m['terms'].items() if v['declared_input'] and v['declared_input']['role'] in ('revenue','rate')}
        actual[k]={'historical_fingerprint':old_fp,'current_fingerprint':p.fingerprint(latest),
                   'history_retained':True,'changed':p.fingerprint(latest)!=old_fp,'verdict':latest['verdict'],'reason':latest['reason'],
                   'revenue_expression':m['original_formulas']['revenue'],'revenue_and_rates':terms,
                   'source_support':{key:val['declared_support'] for key,val in m['source_support'].items()},
                   'cash_timing_source_verified':False,'local_translation_verified':False}
    gen=actual['emergency_generator_monthly_test'];venue=actual['venue_rental_coordination'];boiler=actual['boiler_annual_safety_inspection']
    assert gen['changed'] and gen['revenue_and_rates']['price_per_test']['computed_range']==[500.0,3000.0]
    d=docs['emergency_generator_monthly_test'][-1]
    assert d['result']['worst']==-2060.33
    assert set(d['result']['assumed'])=={'person_hours','material_cost','insurance_per_test'}
    assert not d['model']['support']['cash_timing']['established']
    gen['worst_conditional_arithmetic']=d['result']['worst'];gen['assumed_terms']=d['result']['assumed']
    gen['limitation']='Range and negative worst case are research hypotheses, not evidence of local paid/accepted service, demand, renewal or actual clearance.'
    assert not boiler['changed'] and boiler['revenue_and_rates']['rev_price']['computed_range'] is None
    assert venue['changed'] and venue['revenue_and_rates']['first_time_commission_rate']['computed_range']==[.15,.15]
    assert venue['revenue_and_rates']['repeat_commission_rate']['declared_input']['low']==.1
    assert venue['revenue_and_rates']['repeat_commission_rate']['computed_range'] is None # not used in current first-time formula
    assert venue['revenue_and_rates']['event_total_value']['computed_range'] is None
    venue['limitation']='First-time versus repeat schedule is distinct; retained different contract findings do not establish one matched local payment contract.'
    assert not qualification.review_packets(state)
    _,_,proposal,g=ObjectiveFitPacket().feasible()
    proposals=[dict(proposal,gb2_binding=dict(proposal['gb2_binding'],candidate=k)) for k in actual]
    result=invoke(path,proposals,g)
    assert result['gb2_integration']['authenticated_qualified_count']==0 and result['gb2_integration']['selected_plan'] is None
    for k,row in zip(actual,result['proposals']):
        assert row['gb2_binding']['status']=='PACKET_NOT_CURRENT' and not row['execution_authorized']
        actual[k]['binding_status']=row['gb2_binding']['status']
    assert not result['execution_authorized']
    return {'classification':'Immutable actual failed source dossier changes, not transaction or independent qualification evidence; stale proposal bindings are controlled negative probes',
            'ledger_sha256':sha,'historical_dossier_inputs_retained':True,'missing_or_duplicate_historical_capture_rejected':True,'actual_cases':actual,'qualified_count':0,'selected_plan':None,'execution_authorized':False}

if __name__=='__main__':print(json.dumps(replay(Path(sys.argv[1])),sort_keys=True,indent=2))
