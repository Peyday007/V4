"""Controlled exact G2 request/response routing. Never authentic receipts or review.
Run with pinned owner modules on PYTHONPATH from their directory.
"""
import hashlib
import json
import lzma
from pathlib import Path
import plan_integration as owner
from planning import PILOT_SCOPE, CONTACT_COST_SCOPE
from test_fit_admission_prerequisites import scoped_fit
from test_plan_integration import invoke
from test_plan_review_response import shaped, synthetic_pass_shape, fit_case, translation_case, fake_receipt


def raw(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()


def emit():
    s,p,g,_=scoped_fit()
    # Scaled variant of the established controlled two-unit fixture. The
    # branch under test is the owner's actual generated staged hold, not a
    # manual edit to an asserted response or live opportunity.
    p.update(collection_days=1,acquisition_cost_per_contact=0,acquisition_cost_scope=CONTACT_COST_SCOPE,
        delivery_contract={'acceptance_lag_days':0,'late_clearance_sensitivity_days':1,
            'post_acceptance_clearance_days':1,'scope':'CASH_BACKED_SUPPLIER_COMMITMENT_THEN_ACCEPTED_SERVICE_THEN_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO'},
        pilot_design_contract={'contact_schedule':[{'contacts':2,'day':0}], 'conversion_floor':'0.2',
            'design_alternative_rate':'0.95','max_committed_expense':1240,'minimum_paid_delivered_cleared':2,
            'minimum_power':'0.8','observation_cutoff_day':2,'one_sided_alpha':'0.05','review_day':3,
            'sample_size':2,'scope':PILOT_SCOPE})
    cases=[]
    for label,req,pass_shape in [
        ('ordinary',invoke(s,[p],dict(g,target=500))['proposals'][0]['gb2_binding']['objective_fit_review_request'],True),
        ('staged_pass',invoke(s,[p],dict(g,target=700))['proposals'][0]['gb2_binding']['objective_fit_review_request'],True),
        ('staged_unresolved',invoke(s,[p],dict(g,target=1000))['proposals'][0]['gb2_binding']['objective_fit_review_request'],False),
        ('staged_contradiction',invoke(s,[p],dict(g,target=700))['proposals'][0]['gb2_binding']['objective_fit_review_request'],False),
        ('incomplete',fit_case()[3],True),
        ('translation',translation_case(),False),
    ]:
        response=(synthetic_pass_shape if pass_shape else shaped)(req)
        if label=='staged_contradiction':
            response['decision']='REJECT'
            response['checks']['proof:cash_sequence'].update(status='CONTRADICTED',counterevidence=[fake_receipt('counter')])
        assert owner.validate_plan_review_response(req,response)['valid_response'],label
        # Only synthetic identity metadata to exercise pure owner constructors.
        # These are not protected review intake or authorized receipt bytes.
        candidate={'comment_id':0,'g1_review_receipt':{'review_identity':{'classification':'FIXTURE_ONLY','comment_id':0}}}
        wrapper=owner.protected_plan_review_request(req,candidate)
        envelope={'protocol':'gb1_protected_plan_review_response_v1',
                  'protected_request_fingerprint':wrapper['fingerprint'],'plan_review_response':response}
        receipt={'comment_id':0,'review_response':envelope,'response_fingerprint':owner.fingerprint(envelope),
                 'classification':'FIXTURE_ONLY_NO_AUTHENTICATION'}
        resolution=owner.plan_review_resolution(wrapper,receipt)
        cases.append({'label':label,'protected_request':wrapper,'resolution':resolution,
                      'protected_request_sha256':hashlib.sha256(raw(wrapper)).hexdigest(),
                      'resolution_sha256':hashlib.sha256(raw(resolution)).hexdigest()})
        print(label,wrapper['review_purpose'],resolution['status'],len(resolution['checks']),len(resolution['external_receipt_requirements']))
    pins={p.name:hashlib.sha1(('blob '+str(len(p.read_bytes()))+'\0').encode()+p.read_bytes()).hexdigest()
          for p in sorted(Path('.').glob('*.py')) if p.name!=Path(__file__).name}
    return raw({'classification':'CONTROLLED OWNER ROUTES ONLY; NO COMMERCIAL OR AUTHENTIC REVIEW EVIDENCE',
                'owner_commit':'c36a680f864322910fa619e958b3feab2963e900','source_blobs':pins,'cases':cases})


if __name__=='__main__':
    import sys
    data=emit();Path(sys.argv[1]).write_bytes(lzma.compress(data,preset=6));print('fixture',len(data),hashlib.sha256(data).hexdigest())
