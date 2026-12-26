"""Actual latest nine balance aliases, exact no-plan negative control."""
import hashlib,json,sys
from pathlib import Path
import plan_integration as p
import qualification
import test_objective_fit_packet
from test_plan_integration import invoke

NAMES={'working_capital','working_capital_need','working_capital_needed'}
SHA='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'

def replay(path):
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest();assert sha==SHA
    s=json.loads(raw);actual={}
    for candidate,ds in s['investigations']['dossiers'].items():
        d=ds[-1];model=d.get('model') or {};manifest=p.source_term_manifest(model,d.get('result'),d.get('findings',[]))
        for name in sorted(NAMES & set(manifest['terms'])):
            row=manifest['terms'][name];source=row['declared_input'];desc={}
            assert source and source['low'] is None and source['high'] is None
            p.restrict_source_mapping(desc,name,row,['cost_per_sale','fee_rate'],manifest['original_formulas'])
            assert desc['source_mapping_basis']=='CAPITAL_BALANCE_NOT_INCOME_OR_EXPENSE' and desc['allowed_local_terms']==[]
            assert candidate not in actual and d['verdict'] in ('OPEN','PARKED')
            actual[candidate]={'dossier_sha256':p.fingerprint(d),'verdict':d['verdict'],'reason':d['reason'],
                'term':source,'expression_roles':row['expression_roles'],'original_direct_costs':manifest['original_formulas']['direct_costs'],
                'computed_range':row['computed_range'],'source_state':row['source_state'],'source_mapping_constraint':desc}
    assert len(actual)==9
    costs=sum(r['term']['role']=='cost' for r in actual.values())
    expense_use=sum('direct_costs' in r['expression_roles'] for r in actual.values())
    assert costs==5 and expense_use==7
    # Legitimate interest cost is a separate source term, not a balance.
    d=s['investigations']['dossiers']['freight_brokerage'][-1]
    m=p.source_term_manifest(d['model'],d['result'],d['findings'])
    fee=m['terms']['working_capital_cost_per_load']
    assert fee['declared_input']['role']=='cost'
    assert p.source_non_cash_basis('working_capital_cost_per_load',fee['declared_input']) is None
    assert not qualification.review_packets(s)
    _,_,proposal,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
    proposals=[dict(proposal,gb2_binding=dict(proposal['gb2_binding'],candidate=k)) for k in actual]
    result=invoke(path,proposals,g)
    assert result['gb2_integration']['authenticated_qualified_count']==0 and result['gb2_integration']['selected_plan'] is None
    for key,row in zip(actual,result['proposals']):
        assert row['gb2_binding']['status']=='PACKET_NOT_CURRENT' and not row['execution_authorized']
        actual[key]['binding_status']=row['gb2_binding']['status']
    assert not result['execution_authorized']
    return {'classification':'Actual unqualified source input failures; controlled stale binding probes; no local capital facility, expense or transaction proof',
        'ledger_sha256':sha,'actual_cases':actual,'balance_aliases':len(actual),'source_cost_role':costs,
        'included_in_source_direct_costs':expense_use,'legitimate_financing_charge_source_declaration':fee['declared_input'],
        'qualified_count':0,'selected_plan':None,'execution_authorized':False}

if __name__=='__main__':print(json.dumps(replay(Path(sys.argv[1])),sort_keys=True,indent=2))
