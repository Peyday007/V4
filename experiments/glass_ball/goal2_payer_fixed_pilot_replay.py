"""Real immutable scope negatives + explicitly controlled joint cash/pilot replay."""
import hashlib,json,sys
from contextlib import redirect_stdout
import io
from pathlib import Path
import qualification
from plan_integration import fingerprint,FRAME_FIELDS
from test_plan_integration import invoke
from test_payer_fixed_pilot import p,g,get,fixed
from test_payer_route import DIRECT,BORNE,ADVANCE
from test_fixed_pilot_design import design

def main(ledger_path,scope_path):
    ledger=Path(ledger_path);blob=ledger.read_bytes();sha=hashlib.sha256(blob).hexdigest()
    scope_bytes=Path(scope_path).read_bytes();source_sha=hashlib.sha256(scope_bytes).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    assert source_sha=='130f1dd0a0913526655f01f9f5ddb9d9be4a1394cac070b18629e75316e55f37'
    state=json.loads(blob);assert not qualification.review_packets(state)
    scope=json.loads(scope_bytes)['root_independent_checks']
    rows=[];proposals=[]
    for name,vendor in (('fire_alarm_inspection_coordination',None),('vehicle_emissions_testing_arrangement',None),
                        ('septic_system_inspection_coordination','300')):
        d=state['investigations']['dossiers'][name][-1]
        # The route and fixed operational placeholders are a diagnostic
        # proposal, NOT evidence of fee, scope, delivery or approval.
        q=p(DIRECT,price=None,cost_per_sale=None)
        for k,f in FRAME_FIELDS.items():q[k]=d['frame'][f]
        q['payer_route_contract']['vendor_amount_per_sale']=vendor
        q['gb2_binding']={'candidate':name,'packet_fingerprint':fingerprint(d),
                         'transaction_unit':(d.get('model') or {}).get('unit') or 'unknown'}
        proposals.append(q)
        rows.append({'candidate':name,'dossier_fingerprint':fingerprint(d),'source_scope':next(r for r in scope if r['candidate']==name),
                     'declared_vendor_amount_diagnostic_only':vendor,'own_fee_established':False})
    with redirect_stdout(io.StringIO()):out=invoke(ledger,proposals,g())
    assert out['gb2_integration']['authenticated_qualified_count']==0 and out['gb2_integration']['selected_plan'] is None
    for row,a in zip(rows,out['proposals']):
        assert a['verdict']=='MISSING_INPUTS' and 'price' in a['missing']
        assert a['gb2_binding']['status']=='PACKET_NOT_CURRENT' and not a['execution_authorized']
        row.update(verdict=a['verdict'],missing=a['missing'],binding=a['gb2_binding'])
    controls={}
    for route in (DIRECT,BORNE,ADVANCE):
        r=get(p(route));v=r['fixed_pilot_design_audit'];j=v['joined_threshold_path']
        assert j and not j['execution_authorized'] and not r['execution_authorized']
        assert v['fits'] is (route!=BORNE)
        if route==BORNE:assert 'TARGET_UNREACHED_AT_DECLARED_FLOOR_IN_JOINED_POLICY' in v['failures']
        controls[route]={'fixed_pilot':v,'route_status':r['status'],
                         'base':r['no_proof_release'],'late_fee':r['late_fee_clearance_no_proof_release'],
                         'missed_principal':r['reimbursement_failure_no_proof_release']}
    negatives={}
    for name,raw,objective in (('cash',p(),g(starting_cash='112.49')),
         ('preproof',p(),g(preproof_cap='112.49')),('pilot_cap',p(pilot_design_contract=design(max_committed_expense='112.49')),g()),
         ('late_principal_cutoff',p(lag=8),g())):
        r=fixed(raw,objective);assert not r['fits'] and r['joined_threshold_path'] is None
        negatives[name]=r
    return {'authority':'ACTUAL SOURCE/LEDGER NEGATIVES; SEPARATE CONTROLLED FEE AND COST SCENARIOS; NOT COMMERCIAL PROOF',
            'ledger_sha256':sha,'source_scope_receipt_sha256':source_sha,'actual_probes':rows,
            'control_fixture':{'fee':20,'vendor_amount':'8.25','other_unit_cost':2,'distinct_contact_cost':1,
                               'sample_size':10,'success_threshold':8,'goal':g()},
            'controlled_routes':controls,'controlled_adverse':negatives,
            'selected_plan':None,'authenticated_qualified_count':0,'execution_authorized':False}

if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),indent=2,sort_keys=True))
