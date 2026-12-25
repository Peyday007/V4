"""No-cost replay of an actual retained source mismatch, not a qualified opportunity."""
import argparse
import hashlib
import json
from pathlib import Path
import plan_integration as p
from test_plan_review_response import fit_case, synthetic_pass_shape
from test_plan_integration import invoke


def replay(path):
    payload=path.read_bytes()
    ds=json.loads(payload)['investigations']['dossiers']['venue_rental_coordination']
    original=ds[-1]
    findings={f['id']:f for d in ds for f in d.get('findings',[])}
    manifest=p.source_term_manifest(original['model'],original['result'],list(findings.values()))
    rate=manifest['terms']['commission_rate']
    assert original['verdict']=='OPEN'
    assert rate['computed_range']==[.1,.1] and '15%' in rate['declared_input']['meaning']
    ids=p.source_contract_binding_ids(manifest)
    assert {'fb2910ea09a','f2fb9448119','fca4b9f12ee'}<=set(ids)
    assert findings['fb2910ea09a']['url']!=findings['f2fb9448119']['url']
    # The controlled scalar proposal is solely a negative test against the
    # actual ledger and a diagnostic demonstration of the review contract.
    _,proposal,goal,req=fit_case()
    result=invoke(path,[proposal],goal)
    response=synthetic_pass_shape(req)
    good=p.validate_plan_review_response(req,response)
    stripped={**response,'checks':{k:v for k,v in response['checks'].items() if not k.startswith('source:') and k!='proof:source_contract_coherence'}}
    bad=p.validate_plan_review_response(req,stripped)
    assert good['valid_response'] and not good['objective_fit_verified'] and not bad['valid_response']
    assert result['gb2_integration']['authenticated_qualified_count']==0
    assert result['gb2_integration']['selected_plan'] is None and not result['execution_authorized']
    return {'ledger_sha256':hashlib.sha256(payload).hexdigest(),
            'candidate':'venue_rental_coordination','dossier_verdict':original['verdict'],
            'dossier_sha256':p.fingerprint(original),'declared_commission':rate,
            'source_support_groups':manifest['source_support'],
            'bound_contract_finding_ids':ids,
            'bound_contract_findings':[findings[i] for i in ids if i in findings],
            'authority':'ACTUAL RECORDED SOURCE DECLARATIONS AND INCONSISTENT MODEL ONLY; NO LOCAL TRANSACTION, QUALIFICATION, INDEPENDENT REVIEW OR PLAN AUTHORIZATION',
            'controlled_fit_schema':{'source_checks':sorted(k for k in req['review_response_schema']['checks'] if k.startswith('source:')),
                'coherence_check':req['review_response_schema']['checks']['proof:source_contract_coherence'],
                'complete_claim_shape_valid':good['valid_response'],'complete_claim_fit_verified':good['objective_fit_verified'],
                'aggregate_only_claim_valid':bad['valid_response'],'aggregate_only_refusal':bad['reason']},
            'actual_ledger_negative':{'authenticated_qualified_count':result['gb2_integration']['authenticated_qualified_count'],
                'selected_plan':None,'execution_authorized':result['execution_authorized'],
                'binding_status':result['proposals'][0]['gb2_binding']['status']}}

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('ledger',type=Path);args=a.parse_args()
    print(json.dumps(replay(args.ledger),ensure_ascii=False,sort_keys=True,indent=2))
