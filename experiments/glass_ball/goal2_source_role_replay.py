"""Immutable real failed-dossier diagnostic plus labeled controlled shape checks."""
import hashlib,json,sys
from pathlib import Path
import qualification
import plan_integration as p
from test_source_role_translation import role_case,claim
from test_objective_fit_packet import ObjectiveFitPacket
from test_plan_integration import invoke
from test_plan_review_response import shaped

def replay(path):
    raw=path.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    assert sha=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    s=json.loads(raw)
    dossiers=s['investigations']['dossiers']['freight_brokerage']
    actual=[]
    names=('cash_conversion_days','carrier_payment_days','working_capital_amount_per_load','cost_of_capital')
    for i,d in enumerate(dossiers):
        m=d['model'];manifest=p.source_term_manifest(m,d.get('result'),d['findings'])
        rows={}
        for k in names:
            if k not in manifest['terms']:continue
            source=manifest['terms'][k];desc={}
            p.restrict_source_mapping(desc,k,source,['cost_per_sale','fee_rate'],manifest['original_formulas'])
            assert 'price' not in desc.get('allowed_local_terms',[]) if 'allowed_local_terms' in desc else 'price' in desc['forbidden_local_terms']
            row={k:source[k] for k in ('declared_input','source_state','computed_range','expression_roles','missing_finding_ids')}
            row['retained_findings']=[{k:f.get(k) for k in ('id','quote','unit','scope','low','high')} for f in source['retained_findings']]
            row['mapping_constraint']=desc
            rows[k]=row
        if rows:actual.append({'dossier_index':i,'verdict':d['verdict'],'reason':d['reason'],'dossier_sha256':p.fingerprint(d),'terms':rows})
    assert len(actual)>=2
    latest=actual[-1]['terms']
    assert latest['cash_conversion_days']['declared_input']['low']==30
    assert latest['cash_conversion_days']['declared_input']['high']==90
    assert latest['carrier_payment_days']['declared_input']['low']==15
    assert latest['working_capital_amount_per_load']['declared_input']['high']==393.48
    assert latest['working_capital_amount_per_load']['mapping_constraint']['allowed_local_terms']==[]
    assert latest['cash_conversion_days']['mapping_constraint']['allowed_local_terms']==['collection_days']
    earlier=actual[0]['terms']['cash_conversion_days']['mapping_constraint']
    assert earlier['allowed_local_terms']==[] # gap != customer payment time
    assert not qualification.review_packets(s)
    _,_,proposal,g=ObjectiveFitPacket().feasible()
    stale=dict(proposal,gb2_binding=dict(proposal['gb2_binding'],candidate='freight_brokerage'))
    out=invoke(path,[stale],g)
    assert out['proposals'][0]['gb2_binding']['status']=='PACKET_NOT_CURRENT'
    assert out['gb2_integration']['authenticated_qualified_count']==0 and out['gb2_integration']['selected_plan'] is None
    controls={}
    for complex in (False,True):
        req=role_case(complex)
        checks={}
        for source in names[:3]:
            for local in ('price','cost_per_sale','fee_rate','collection_days'):
                expected=(source=='cash_conversion_days' and local=='collection_days')
                val=p.validate_plan_review_response(req,claim(req,source,local))
                assert val['valid_response']==expected and not val['evidence_verified'] and not val['execution_authorized'],(source,local,val)
                checks[source+' -> '+local]={'valid_shape':expected,'reason':val.get('reason'),'evidence_verified':False}
        assert p.validate_plan_review_response(req,shaped(req))['valid_response']
        controls[req['protocol']]={'checks':checks,'unresolved_allowed':True,'response_protocol':req['review_response_schema']['response_protocol']}
    return {'classification':'Captured real failed source inputs, NOT qualified; separate controlled mapping claims, NOT receipt evidence',
            'ledger_sha256':sha,'actual_dossiers':actual,'actual_binding':'PACKET_NOT_CURRENT','authenticated_qualified_count':0,
            'selected_plan':None,'synthetic_controls':controls,'execution_authorized':False}

if __name__=='__main__':
    print(json.dumps(replay(Path(sys.argv[1])),sort_keys=True,indent=2))
