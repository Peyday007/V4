"""Actual immutable multi-expense declarations + separate exact local allocation probes."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import plan_integration as p
import qualification
from test_plan_integration import invoke
from test_plan_review_response import fit_case,shaped
from test_startup_allocation import case,claim


def main(path):
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    state=json.loads(raw);assert not qualification.review_packets(state)
    pairs={
        'restaurant_hood_cleaning_coordination':('Business license','General liability insurance (annual)'),
        'regulatory_compliance_documentation_verification':('Direct marketing campaign printing and mailing','First‑year small‑business liability insurance premium'),
        'cabinet_hardware_install':('general liability insurance ($2\u202fmillion coverage)','local business license'),
    }
    rows=[];proposals=[]
    _,prop,g,_=fit_case()
    for name,labels in pairs.items():
        for dossier in state['investigations']['dossiers'][name]:
            startup=(dossier.get('model') or {}).get('startup') or []
            selected=[r for r in startup if r['what'] in labels]
            if len(selected)==2:
                rows.append(dict(candidate=name,dossier_sha256=p.fingerprint(dossier),verdict=dossier['verdict'],source_startup=selected))
        q=copy.deepcopy(prop);q['gb2_binding']['candidate']=name;proposals.append(q)
    assert len(rows)==9
    out=invoke(path,proposals,g)
    assert out['gb2_integration']['authenticated_qualified_count']==0 and out['gb2_integration']['selected_plan'] is None
    assert all(r['gb2_binding']['status']=='PACKET_NOT_CURRENT' and not r['execution_authorized'] for r in out['proposals'])
    req=case()
    # Fixture has two 50 source claims, but local amount 50. Source ranges
    # cannot establish local scope. Distinct 25 + 25 claims are shape-only.
    badalias=claim(req,('25','25'));a=badalias['checks']['startup:1']['cash_allocations'][0]
    alias=dict(a['receipt'],id='different-url-same-document')
    a.update(receipt=alias,line_locator='lines:1-1')
    badalias['checks']['startup:1']['support_evidence'].append(alias)
    badalias['checks']['local:setup_cost']['support_evidence'].append(alias)
    cases={'same_receipt_id_no_line_claims':(claim(req),False),
           'two_50_allocations_to_one_50_local_event':(claim(req,('50','50')),False),
           'intersecting_line_ranges':(claim(req,('25','25'),('lines:1-2','lines:2-3')),False),
           'same_receipt_bytes_different_addresses':(badalias,False),
           'two_disjoint_itemized_local_allocations':(claim(req,('25','25')),True),
           'unresolved_all':(shaped(req),True)}
    result={}
    for k,(response,expect) in cases.items():
        r=p.validate_plan_review_response(req,response)
        assert r['valid_response']==expect and not r['evidence_verified'] and not r['execution_authorized']
        result[k]=dict(valid_shape=expect,reason=r.get('reason'),evidence_verified=False,execution_authorized=False)
    response=claim(req,('25','25'))
    target=dict(current_request=req,fingerprint='controlled-fixture',missing_declared_inputs=[],
        declared_inputs_complete_for_final_fit_check=False,review_purpose='controlled fixture')
    receipt=dict(review_response={'plan_review_response':response},comment_id=43,response_fingerprint=p.fingerprint(response))
    route=p.plan_review_resolution(target,receipt)
    allocations=[a for r in route['external_receipt_requirements'] for a in r.get('unverified_cash_allocations',[])]
    assert len(allocations)==2 and all(a['allocation_role']=='STARTUP_SOURCE_SUBALLOCATION_NOT_ADDITIONAL_COST' for a in allocations)
    assert not route['execution_authorized'] and not route['evidence_verified']
    return dict(classification='Nine actual source dossier occurrences, no independently established local expenses; separate controlled allocation claims',
                ledger_sha256=sha,actual=rows,actual_unique_candidates=list(pairs),actual_binding_status='PACKET_NOT_CURRENT',
                actual_qualified_count=0,selected_plan=None,execution_authorized=False,
                controlled_local_setup_amount='50',controlled_distinct_source_expense_claims=['50','50'],controls=result,
                controlled_route=dict(status=route['status'],suballocations=allocations,evidence_verified=False,execution_authorized=False))
if __name__=='__main__':print(json.dumps(main(Path(sys.argv[1])),indent=2,sort_keys=True))
