"""Actual retained source scope controls; separate controlled route sensitivities."""
import hashlib
import json
from pathlib import Path
import sys
from contextlib import redirect_stdout
import io
import qualification
from plan_integration import fingerprint, FRAME_FIELDS
from test_plan_integration import invoke
from test_payer_route import goal, proposal, audit, DIRECT, BORNE, ADVANCE

def main(path,root):
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    rootraw=root.read_bytes();rootsha=hashlib.sha256(rootraw).hexdigest()
    assert rootsha=='130f1dd0a0913526655f01f9f5ddb9d9be4a1394cac070b18629e75316e55f37'
    state=json.loads(raw);assert not qualification.review_packets(state)
    rootrows=json.loads(rootraw)['root_independent_checks']
    cases={'fire_alarm_inspection_coordination':None,
           'vehicle_emissions_testing_arrangement':None,
           'septic_system_inspection_coordination':'300'}
    rows=[];proposals=[]
    for name,amount in cases.items():
        dossier=state['investigations']['dossiers'][name][-1]
        q=proposal(DIRECT,price=None,cost_per_sale=None)
        for k,f in FRAME_FIELDS.items():q[k]=dossier['frame'][f]
        q['payer_route_contract']['vendor_amount_per_sale']=amount
        # Fire and septic are direct-payment provider source examples,
        # not established terms for the prospective local transaction.
        # Vehicle's actual local payer route is unknown: placeholder direct
        # diagnostic is not a route assertion, and fee is missing.
        q['gb2_binding']={'candidate':name,'packet_fingerprint':fingerprint(dossier),
                          'transaction_unit':(dossier.get('model') or {}).get('unit') or 'unknown'}
        proposals.append(q)
        rows.append({'candidate':name,'latest_dossier_sha256':fingerprint(dossier),
                     'latest_dossier_verdict':dossier['verdict'],'retained_frame':dossier['frame'],
                     'retained_model':dossier.get('model'),
                     'prior_source_scope_check':next(r for r in rootrows if r['candidate']==name),
                     'own_fee_established':False,'probe_declared_direct_vendor_amount':amount})
    with redirect_stdout(io.StringIO()):out=invoke(path,proposals,goal())
    assert out['gb2_integration']['authenticated_qualified_count']==0 and out['gb2_integration']['selected_plan'] is None
    for row,probe in zip(rows,out['proposals']):
        assert probe['verdict']=='MISSING_INPUTS' and 'price' in probe['missing']
        assert probe['gb2_binding']['status']=='PACKET_NOT_CURRENT' and not probe['execution_authorized']
        row.update(probe_verdict=probe['verdict'],binding=probe['gb2_binding'],missing=probe['missing'])
    controls={}
    for route in (DIRECT,BORNE,ADVANCE):
        r=audit(route); assert not r['execution_authorized']
        v=r['conditional_payer_route_audit']
        controls[route]=v
    return dict(classification='3 captured actual source scope controls and SEPARATE fabricated numeric diagnostic cases, not actual buyer or supplier transactions',
                ledger_sha256=sha,root_source_scope_receipt_sha256=rootsha,actual=rows,
                authenticated_qualified_count=0,selected_plan=None,execution_authorized=False,
                controlled_fee='20',controlled_vendor_amount='8.25',controlled_goal=goal(),controls=controls)
if __name__=='__main__':print(json.dumps(main(Path(sys.argv[1]),Path(sys.argv[2])),indent=2,sort_keys=True))
