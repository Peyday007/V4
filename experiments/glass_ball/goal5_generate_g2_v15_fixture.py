"""Generate labeled synthetic G5 interoperability inputs with exact G2 owner API; no protected response dispatch."""
import hashlib,gzip,json,sys
from pathlib import Path
import plan_integration as p
from test_plan_review_response import fit_case,translation_case,shaped,synthetic_pass_shape,fake_receipt
from test_startup_allocation import case,claim
from test_startup_dimension import request,BLOCKED

def raw(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
def sha(v):return hashlib.sha256(raw(v)).hexdigest()

def wrap(r,response):
    validated=p.validate_plan_review_response(r,response)
    assert validated['valid_response'], validated
    assert not validated['evidence_verified'] and not validated['execution_authorized']
    w=p.protected_plan_review_request(r,{'comment_id':0,'g1_review_receipt':{'review_identity':{'fixture_only':True}}})
    envelope={'protocol':'gb1_protected_plan_review_response_v1','protected_request_fingerprint':w['fingerprint'],'plan_review_response':response}
    res=p.plan_review_resolution(w,{'review_response':envelope,'comment_id':0,'response_fingerprint':p.fingerprint(envelope)})
    return {'request':r,'request_sha256':sha(r),'protected_request':w,'protected_request_sha256':sha(w),'resolution':res,'resolution_sha256':sha(res)}

cases={}
a=fit_case()[-1];cases['fit_unresolved']=wrap(a,shaped(a))
b=translation_case();cases['translation_absent_local']=wrap(b,shaped(b))
c=case();cases['startup_suballocation']=wrap(c,claim(c,('25','25')))
d=request(*BLOCKED[0]);cases['startup_capital']=wrap(d,shaped(d))
# Same exact request, new reviewed claim (two roles bound to same controlled address).
rr=shaped(c); receipt=fake_receipt('shared-contrary-fixture')
rr['checks']['local:price']['support_evidence']=[receipt]
rr['checks']['startup:1'].update(status='CONTRADICTED',counterevidence=[receipt],reason='Controlled contrary scope, not actual evidence.')
cases['shared_counter']=wrap(c,rr)
# Output deliberately cannot prove commercial truth; G2 validated shape only.
out={'authority':'SYNTHETIC_G2_GENERATED_REQUESTS_AND_RESPONSE_SHAPES_ONLY_NOT_EVIDENCE','upstream_commit':'3921dc3a93ed195cdf9c13fee67851bdc70213dc','upstream_plan_integration_blob':'3bbb1e662d06f62f6dd23bf44645054acbb58d42','cases':cases}
if len(sys.argv)!=2:raise SystemExit('Usage: python goal5_generate_g2_v15_fixture.py <new-output.gz>')
path=Path(sys.argv[1]);data=gzip.compress(raw(out),mtime=0)
with path.open('xb') as saved:saved.write(data)
for k,v in cases.items(): print(k,len(v['request']['review_response_schema']['checks']),v['resolution']['status'],sum(len(x.get('unverified_cash_allocations',[])) for x in v['resolution']['external_receipt_requirements']))
print('fixture sha',hashlib.sha256(path.read_bytes()).hexdigest())
