"""Actual saved GB2 and E2 archive negatives; controlled receipt-allocation probes."""
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
import plan_integration as p
import qualification
from test_cash_allocation_review import archive_line_probe, funded_fit, split_fit
from test_plan_review_response import synthetic_pass_shape
from test_plan_integration import invoke


def replay(ledger, archive):
    raw=ledger.read_bytes(); archive_raw=archive.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    archive_sha=hashlib.sha256(archive_raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    assert archive_sha=='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'
    text=archive_raw.decode()
    t1=text.split('T1 proof, nothing more',1)[1].split('T2 $10k threshold',1)[0]
    assert re.search(r'spend: review\s+340\.00',t1)
    assert re.search(r'total spending\s+487\.00.*pre-proof spending 287\.00',t1)
    assert '2 plan(s) inside their 30-day revision window (cost already counted)' in t1
    req,good,duplicate=archive_line_probe()
    a=p.validate_plan_review_response(req,good)
    b=p.validate_plan_review_response(req,duplicate)
    assert a['valid_response'] and not a['evidence_verified'] and not b['valid_response']
    scalar=split_fit(); response=synthetic_pass_shape(scalar)
    c=p.validate_plan_review_response(scalar,response)
    bad=copy.deepcopy(response)
    row=bad['checks']['source:payment']
    row['mapped_local_terms']=['cost_per_sale']
    row['cash_allocations']=[dict(row['cash_allocations'][0],local_term='cost_per_sale',amount='20')]
    d=p.validate_plan_review_response(scalar,bad)
    assert c['valid_response'] and not c['objective_fit_verified'] and not d['valid_response']
    state=json.loads(raw)
    dossier=state['investigations']['dossiers']['freight_brokerage'][-1]
    assert dossier['verdict']=='OPEN' and len(qualification.review_packets(state))==0
    _,proposal,goal,_=funded_fit()
    proposal['gb2_binding']['candidate']='freight_brokerage'
    result=invoke(ledger,[proposal],goal)
    i=result['gb2_integration'];binding=result['proposals'][0]['gb2_binding']
    assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None
    assert binding['status']=='PACKET_NOT_CURRENT' and not result['execution_authorized']
    return {'authority':'ACTUAL_ARCHIVED_RESEARCH_AND_ILLUSTRATIVE_PLAN_NEGATIVES; CONTROLLED ALLOCATION SHAPES ONLY',
       'ledger_sha256':sha,'archive_sha256':archive_sha,
       'actual_latest_freight':{'candidate':'freight_brokerage','verdict':dossier['verdict'],'reason':dossier['reason'],
         'unreconciled_frame':dossier['frame'],'recorded_model_inputs':dossier['model']['inputs'],
         'dossier_count':len(state['investigations']['dossiers']),'review_packets':0,'binding_status':binding['status'],
         'authenticated_qualified_count':0,'selected_plan':None,'execution_authorized':False},
       'archived_e2_t1':{'classification':'Illustrative threshold scenario, NOT actual receipt or transaction',
          'paid_review_cost':340,'total_spend':487,'preproof_spend':287,'open_revision_windows':2,
          'note':'Archive explicitly says cost already counted; reclassifying the same paid review expense as unpaid would duplicate it. Distinct additional liabilities would require their own actual evidence.'},
       'controlled_opening_funding':{'contract':req['review_response_schema']['cash_allocation_contract']['opening_funding'],
         'distinct_lines':a,'aliased_paid_line_as_held':b},
       'controlled_scalar_split':{'contract':scalar['review_response_schema']['cash_allocation_contract']['scalar_source'],
          'matched_amounts':c,'same_aggregate_wrong_local_term':d},
       'independently_verified':False,'execution_authorized':False}

if __name__=='__main__':
    print(json.dumps(replay(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True,indent=2))
