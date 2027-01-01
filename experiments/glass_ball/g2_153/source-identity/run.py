"""Controlled receiving-boundary diagnostic: exact G2 source and archived fixture.
No network, no actual reviewer identity or opportunity, not real qualification.
"""
import ast, sys, types, pathlib, copy, re, json, socket
from datetime import datetime
def deny_network(*a,**k):
    raise AssertionError("unexpected network")
socket.socket=deny_network
root=pathlib.Path(__file__).parent
def extract(path,names,ns):
    tree=ast.parse((root/path).read_text(),filename=path)
    nodes=[n for n in tree.body if getattr(n,'name','') in names or
           (isinstance(n,ast.Assign) and any(getattr(x,'id','') in names for x in n.targets))]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),path,'exec'),ns)
runtime=types.ModuleType('runtime')
extract('runtime.py',{'ESTABLISHED_MODELS'},runtime.__dict__)
sys.modules['runtime']=runtime
import investigation as inv
import qualification as qual
ns={'inv':inv}
extract('test_investigation.py',{'finding'},ns)
extract('test_preflight_qualification.py',{'healthy_dossier'},ns)
bridge={'re':re,'datetime':datetime,'qualification':qual}
extract('plan_integration.py',{'protected_review_timestamp','candidate_review_receipts'},bridge)
receive=bridge['candidate_review_receipts']
state=ns['healthy_dossier']()
old=qual.review_packets(state)[0]
assert old['computed']['worst']==280 and not old['independently_verified']
changed=copy.deepcopy(state)
d=changed['investigations']['dossiers']['freight'][0]
price=next(f for f in d['findings'] if f['id']=='price')
url=price['url']
price['quote']=price['quote'].replace('$900','$950')
price.update(low=950,high=950)
model_price=next(i for i in d['model']['inputs'] if i['name']=='price')
model_price.update(low=950,high=950)
assert qual.review_packets(changed)==[]
d['challenge_fingerprint']=inv.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
new=qual.review_packets(changed)[0]
assert old['fingerprint']!=new['fingerprint']
assert new['computed']['worst']==330 and not new['independently_verified']
assert next(f['url'] for f in new['findings'] if f['id']=='price')==url
assert '$950' in next(f['quote'] for f in new['findings'] if f['id']=='price')
calls=[]
response={}
for digest in (old['fingerprint'],new['fingerprint']):
    response[digest]={'fingerprint':digest,'decision':'PASS','checks':{k:{'supported':True,'finding_ids':[i],'reason':'Scope matches this transaction'} for k,i in [('economics','price'),('demand','demand'),('acquisition','acquisition_gate'),('cash_timing','cash_timing'),('obligations','obligation_gate'),('startup_and_capacity','fulfillment')]},'cheapest_real_world_test':'Get an actual buyer and matching supplier quote.'}
mod=types.ModuleType('review_authority')
active=old['fingerprint']
def authenticated_response(comment_id,issue_number=2):
    calls.append((comment_id,issue_number))
    return response[active],dict(comment_id=42,issue_number=2,reviewer_id=7,created_at='2026-12-25T14:00:00Z')
mod.authenticated_response=authenticated_response
sys.modules['review_authority']=mod
assert receive([new],[])==([], {}) and calls==[]
records,qualified=receive([new],[old['fingerprint']+':42'])
assert records[0]['status']=='REVIEW_PACKET_NOT_CURRENT' and not qualified and calls==[]
old_ref_status=records[0]['status']
records,qualified=receive([new],[new['fingerprint']+':42'])
assert records[0]['status']=='PROTECTED_RESPONSE_NOT_VALID' and not qualified and calls==[(42,2)]
old_body_status=records[0]['status']
active=new['fingerprint']
records,qualified=receive([new],[new['fingerprint']+':42'])
assert records[0]['status']=='AUTHENTICATED_PACKET_REVIEW_PASS' and new['fingerprint'] in qualified and calls==[(42,2),(42,2)]
receipt=dict(case='CONTROLLED archived qualification fixture; no actual review or commercial qualification', exact_head='7e37f492fe7fa0916202cdfb047244d420361079',same_url=True,same_finding_id=True,old_worst=280,new_worst=330,old_fingerprint=old['fingerprint'],new_fingerprint=new['fingerprint'], stale_challenge_packets=0,old_reference=old_ref_status,old_body=old_body_status,matching_control_positive=records[0]['status'],network_calls=0,verifier_stub_calls=len(calls),commercial_evidence=False)
(root/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
