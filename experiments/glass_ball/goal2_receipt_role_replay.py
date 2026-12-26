"""Actual immutable dossier negatives and controlled reviewer role integrity."""
import hashlib,json,sys
from pathlib import Path
import qualification
import plan_integration as p
from test_plan_integration import invoke
from test_plan_review_response import fit_case,translation_case,shaped,fake_receipt
from test_payer_adverse_owner import obj


def main(paid,native,prior):
    historical=json.loads(Path(prior).read_bytes())
    rows={}
    for label,path,expected,original in (
        ('paid',paid,'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295',historical['actual_probes']),
        ('native',native,'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc',historical['native_actual_probes'])):
        raw=Path(path).read_bytes();assert hashlib.sha256(raw).hexdigest()==expected
        state=json.loads(raw);assert not qualification.review_packets(state)
        props=[];receipts=[]
        for old in original:
            name=old['candidate'];d=state['investigations']['dossiers'][name][-1]
            assert p.fingerprint(d)==old['dossier_fingerprint']
            q={'price':None,'cost_per_sale':None,'gb2_binding':{'candidate':name,'packet_fingerprint':p.fingerprint(d),'transaction_unit':(d.get('model') or {}).get('unit') or 'unknown'}}
            for k,f in p.FRAME_FIELDS.items():q[k]=d['frame'][f]
            props.append(q)
            receipts.append({'candidate':name,'dossier_fingerprint':p.fingerprint(d),'actual_frame':d['frame']})
        out=invoke(Path(path),props,obj());i=out['gb2_integration']
        assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not out['execution_authorized']
        for row,a in zip(receipts,out['proposals']):
            assert a['verdict']=='MISSING_INPUTS' and a['gb2_binding']['status']=='PACKET_NOT_CURRENT'
            assert not a['execution_authorized'] and 'protected_plan_review_request' not in a['gb2_binding']
            row.update(verdict=a['verdict'],missing=a['missing'],binding=a['gb2_binding'])
        rows[label]={'ledger_sha256':expected,'probes':receipts,'qualified':0,'selected_plan':None,'execution_authorized':False}
    cases=[]
    for route,req in [('fit',fit_case()[3]),('translation',translation_case())]:
        for kind in ('opposing_alias','padded_conflict','cross_check_roles','distinct_content'):
            reply=shaped(req);r=reply['checks']['local:price'];other=reply['checks']['local:cost_per_sale'];src=fake_receipt('original')
            r['support_evidence']=[src]
            if kind=='opposing_alias':r['counterevidence']=[dict(src,id='different-address')]
            if kind=='padded_conflict':other['counterevidence']=[dict(src,id=' original ',sha256='a'*64)]
            if kind=='cross_check_roles':other['counterevidence']=[dict(src,id='different-address')]
            if kind=='distinct_content':r['counterevidence']=[dict(src,id='different-address',sha256='a'*64)]
            result=p.validate_plan_review_response(req,reply)
            assert result['valid_response']==(kind in ('cross_check_roles','distinct_content')),result
            assert not result['execution_authorized']
            cases.append({'route':route,'case':kind,'valid_shape':result['valid_response'],'reason':result.get('reason'),'evidence_verified':result.get('evidence_verified',False),'execution_authorized':False})
    return {'classification':'Actual captured unqualified dossiers; controlled response shapes only, no authenticated external receipt or review. No business action.', 'prior_receipt_sha256':hashlib.sha256(Path(prior).read_bytes()).hexdigest(),'actual_ledger_controls':rows,'controlled_response_checks':cases}
if __name__=='__main__': print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
