"""Preserve actual source startup disclosures, test their expense routing on a controlled request."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import qualification
import plan_integration as p
from test_plan_integration import invoke
from test_plan_review_response import fit_case,shaped
from test_startup_dimension import request,claimed,EXPENSES


def main(path):
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    state=json.loads(raw);assert not qualification.review_packets(state)
    actual=[];controls={}
    for candidate,dossiers in state['investigations']['dossiers'].items():
        for dossier in dossiers:
            for i,row in enumerate((dossier.get('model') or {}).get('startup') or []):
                basis=p.startup_non_cash_basis(row)
                if basis is None:continue
                label=row['what'];meaning=row.get('meaning','')
                actual.append(dict(candidate=candidate,dossier_sha256=p.fingerprint(dossier),verdict=dossier['verdict'],
                                   startup_index=i,declaration=row,basis=basis))
                key=(label,meaning)
                if key in controls:continue
                # Label/meaning copied; controlled unit economics, $50
                # startup cost and receipt-shaped fixture, not actual proof.
                req=request(label,meaning)
                descriptor=req['review_response_schema']['checks']['startup:0']
                assert descriptor['source_mapping_basis']==basis
                denied=p.validate_plan_review_response(req,claimed(req))
                assert not denied['valid_response'] and not denied['execution_authorized']
                assert p.validate_plan_review_response(req,shaped(req))['valid_response']
                assert p.validate_plan_review_response(req,claimed(req,'NOT_APPLICABLE'))['valid_response']
                controls[key]=dict(label=label,meaning=meaning,basis=basis,reason=denied['reason'],unresolved_valid=True,nonapplicability_shape_valid=True,evidence_verified=False)
    names=sorted({a['candidate'] for a in actual})
    assert len(actual)==11 and len(controls)==7 and len(names)==6
    _,prop,goal,_=fit_case();proposals=[]
    for name in names:
        q=copy.deepcopy(prop);q['gb2_binding']['candidate']=name;proposals.append(q)
    out=invoke(path,proposals,goal)
    assert out['gb2_integration']['selected_plan'] is None and out['gb2_integration']['authenticated_qualified_count']==0
    for row in out['proposals']:
        assert row['gb2_binding']['status']=='PACKET_NOT_CURRENT' and not row['execution_authorized']
    expenses=[]
    for label,meaning in EXPENSES:
        req=request(label,meaning);v=p.validate_plan_review_response(req,claimed(req))
        assert v['valid_response'] and not v['evidence_verified'] and not v['execution_authorized']
        expenses.append(dict(label=label,valid_shape=True,evidence_verified=False))
    return dict(classification='Actual immutable GB2 startup declarations; separately controlled response mapping using their labels, no actual qualified packet or independent proof',
                ledger_sha256=sha,actual_occurrences=actual,actual_unique_candidates=names,actual_binding_status='PACKET_NOT_CURRENT',
                actual_qualified_count=0,selected_plan=None,execution_authorized=False,
                controlled_distinct_source_labels=list(controls.values()),controlled_genuine_fee_labels=expenses)
if __name__=='__main__':print(json.dumps(main(Path(sys.argv[1])),indent=2,sort_keys=True))
