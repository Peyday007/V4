"""Real source declarations and candidate refusal; artificial response-shape attacks only."""
import hashlib,json,sys
from pathlib import Path
import qualification
import plan_integration as p
from goal2_receipt_role_replay import main as earlier
from test_acquisition_review_scope import actual_rows,acquisition_case
from test_plan_integration import invoke
from test_plan_review_response import shaped,synthetic_pass_shape,fit_case,translation_case,fake_receipt
from test_source_role_translation import claim
from test_payer_adverse_owner import obj

def main(paid,native):
    prior=Path(__file__).parent/'goal2_joined_terminal_cohort_replay_receipt.json'
    immutable=Path(__file__).parent/'goal2_receipt_role_replay_receipt.json'
    retained=earlier(paid,native,prior)
    assert retained['actual_ledger_controls']==json.loads(immutable.read_bytes())['actual_ledger_controls']
    cohorts={}
    for label,path,expected in (
        ('paid',paid,'d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'),
        ('native',native,'c8b1e083091acb2b3478bd4b2c44308897bedb8f39e3cef348fbd2e994f17efc')):
        raw=Path(path).read_bytes();assert hashlib.sha256(raw).hexdigest()==expected
        state=json.loads(raw);assert not qualification.review_packets(state)
        cases=[];props=[]
        for cid in ('fire_alarm_inspection_coordination','digital_download_sales','equipment_rental_intermediation','junk_removal_coordination','niche_data_aggregation_licensing'):
            ds=state['investigations']['dossiers'][cid];d=ds[-1];model=d['model']
            findings={f['id']:f for old in ds for f in old.get('findings',[])}
            manifest=p.source_term_manifest(model,d.get('result'),list(findings.values()))
            terms={}
            for name,source in manifest['terms'].items():
                desc={};p.restrict_source_mapping(desc,name,source,['cost_per_sale','fee_rate'],manifest['original_formulas'])
                if desc.get('source_mapping_basis')!='ACQUISITION_STAGE_OR_HORIZON_REQUIRES_EXACT_EQUIVALENCE':continue
                terms[name]={'source':source,'mapping_constraint':desc}
                assert 'close_rate' not in desc['allowed_local_terms'] and 'reply_rate' not in desc['allowed_local_terms']
            prop={k:d['frame'][f] for k,f in p.FRAME_FIELDS.items()}
            prop.update(price=None,cost_per_sale=None,gb2_binding=dict(candidate=cid,packet_fingerprint=p.fingerprint(d),transaction_unit=model['unit']))
            props.append(prop);cases.append(dict(candidate=cid,dossier_fingerprint=p.fingerprint(d),source_verdict=d['verdict'],source_reason=d['reason'],acquisition_declarations=terms))
        out=invoke(Path(path),props,obj())
        assert out['gb2_integration']['authenticated_qualified_count']==0
        assert out['gb2_integration']['selected_plan'] is None and not out['execution_authorized']
        for row,a in zip(cases,out['proposals']):
            assert a['verdict']=='MISSING_INPUTS' and a['gb2_binding']['status']=='PACKET_NOT_CURRENT'
            row.update(verdict=a['verdict'],binding=a['gb2_binding'],execution_authorized=False)
        cohorts[label]=dict(ledger_sha256=expected,cases=cases,qualified_count=0,selected_plan=None)
    row=actual_rows(Path(paid))['closerate']
    attacks=[]
    for translation in (False,True):
        req=acquisition_case([row],translation)
        for term in ('reply_rate','close_rate','market_sales','sales_days'):
            result=p.validate_plan_review_response(req,claim(req,'closerate',term))
            assert not result['valid_response'] and not result['evidence_verified']
            attacks.append(dict(protocol=req['protocol'],source='closerate',destination=term,valid_response=False,reason=result.get('reason')))
    scoped=[]
    import copy
    for req,key in ((fit_case()[3],'proof:acquisition'),(translation_case(),'translation:acquisition')):
        good=synthetic_pass_shape(req);bad=copy.deepcopy(good);bad['checks'][key]['support_evidence']=[fake_receipt('unrelated')]
        a=p.validate_plan_review_response(req,good);b=p.validate_plan_review_response(req,bad)
        assert a['valid_response'] and not a['evidence_verified'] and not b['valid_response']
        scoped.append(dict(protocol=req['protocol'],cohort=req['review_response_schema']['checks'][key],
                           linked_shape_valid=True,unrelated_proof_shape_valid=False,refusal=b.get('reason'),execution_authorized=False))
    return dict(classification="Actual immutable source declarations and unqualified dossiers; synthetic claim controls, not observed local acquisition or authenticated review.",
        previous_real_receipt_sha256=hashlib.sha256(immutable.read_bytes()).hexdigest(),untouched_previous_real_probes=retained['actual_ledger_controls'],
        actual_cohorts=cohorts,actual_declaration_controlled_mappings=attacks,controlled_joint_proof=scoped,execution_authorized=False)
if __name__=='__main__':print(json.dumps(main(*sys.argv[1:]),sort_keys=True,indent=2))
