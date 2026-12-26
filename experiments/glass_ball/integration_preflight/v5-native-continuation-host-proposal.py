"""PROPOSAL ONLY: V5 host-side metadata handoff, no credentials to V4.

Policy and exact V4 code pins come only from protected reviewed checkout.
No approval from this script, no deployment, no paid work or source actions.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import stat
import re

POLICY_PROTOCOL='gb2_reviewed_native_continuation_policy_v1'
POLICY_FIELDS={'protocol','native_v4_pin','bootstrap_identity','base_sha256','base_fingerprint',
               'catalog_sha256','catalog_fingerprint','reviewed_producers'}
HOST_FILES={'gb2-review-gate.py','gb2-native-replay-origin.py','gb2-native-continuation.py',
            'gb2-native-continuation-host.py','gb2-native-frame-public.py','gb2-native-prepare-public.py',
            'gb2-native-dispositions-public.py'}
MAX_JSON=16*1024*1024
HANDOFF_FIELDS={'protocol','context','is_bootstrap','base_sha256','base_fingerprint','catalog_sha256','catalog_fingerprint',
                'starting_state_fingerprint','original_selection_at','packet_sha256','previous_sha256','previous_fingerprint',
                'commercial_qualification','rental_authorized','paid_ready'}

def require(ok,msg):
    if not ok:raise ValueError(msg)

def hash64(x):return isinstance(x,str) and re.fullmatch('[a-f0-9]{64}',x) is not None
def sha40(x):return isinstance(x,str) and re.fullmatch('[a-f0-9]{40}',x) is not None
def raw(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def finger(x):return digest(raw(x))
def private_dir(path):
    s=path.stat();require(not path.is_symlink() and stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o077,'owner-only host directory required')

def read(path,limit=MAX_JSON):
    require(not path.is_symlink() and path.is_file() and 0<path.stat().st_size<=limit,'missing or unbounded host JSON')
    def pairs(items):
        out={}
        for k,v in items:
            require(k not in out,'duplicate host JSON key');out[k]=v
        return out
    v=json.loads(path.read_bytes(),object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
    require(isinstance(v,dict),'expected host JSON object');return v

def put(path,value):
    data=raw(value);fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:f.write(data)
    return digest(data)

def noauthority(x):
    return x.get('commercial_qualification') is False and x.get('rental_authorized') is False and type(x.get('paid_ready')) is int and x['paid_ready']==0

def policy(value,code_pin):
    require(set(value)==POLICY_FIELDS and value['protocol']==POLICY_PROTOCOL and sha40(code_pin)
            and value['native_v4_pin']==code_pin and all(hash64(value[k]) for k in ('base_sha256','base_fingerprint','catalog_sha256','catalog_fingerprint'))
            and isinstance(value['reviewed_producers'],list) and all(sha40(s) for s in value['reviewed_producers'])
            and len(value['reviewed_producers'])==len(set(value['reviewed_producers'])),'unreviewed or incomplete native policy')
    b=value['bootstrap_identity']
    require(isinstance(b,dict) and set(b)=={'run_id','run_attempt','producer_sha'}
            and type(b['run_id']) is int and b['run_id']>0 and type(b['run_attempt']) is int and b['run_attempt']==1
            and sha40(b['producer_sha']),'unverified bootstrap execution pin')
    return value

def same_producer(auth,root,sha,fetch,token):
    """Compare actual protected executable blob identities, not a run label.
    No retrieval/execution of code from candidate producer. If any relevant
    protected file differs, require explicit reviewed policy reconciliation.
    """
    paths=['.github/workflows/gb2-research.yml','.github/gb2-native-continuation-policy.json','.github/gb2-native-bootstrap-delta.json','package.json','package-lock.json']
    paths+=['scripts/'+p for p in sorted(HOST_FILES)]
    for path in paths:
        local=root/path
        require(local.is_file() and not local.is_symlink(),'missing protected executable identity')
        data=local.read_bytes();blob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data,usedforsecurity=False).hexdigest()
        reply=fetch(f'{auth.ROOT}/contents/{path}?ref={sha}',token)
        if not isinstance(reply,dict) or reply.get('type')!='file' or reply.get('path')!=path or reply.get('sha')!=blob:return False
    return True

def resolve(auth,coord,gate,config,code_pin,root,output,*,fetch,download,token,context):
    private_dir(output);p=policy(config,code_pin)
    # Current protected checkout is independently approved by production
    # branch protection; earlier unrelated production revisions may be used
    # only if identical protected executable identities are proven.
    approved=set(p['reviewed_producers'])|{context['GITHUB_SHA']}
    def verifier(sha):
        if sha in approved:return True
        if same_producer(auth,root,sha,fetch,token):
            approved.add(sha);return True
        return False
    identity=coord.resolve_predecessor(auth,context,p['bootstrap_identity'],approved,
                                      fetch=fetch,token=token,verify_producer=verifier)
    result={'protocol':'gb2_native_protected_host_handoff_v1','context':context,
            'is_bootstrap':identity['is_bootstrap'],'base_sha256':p['base_sha256'],'base_fingerprint':p['base_fingerprint'],
            'catalog_sha256':p['catalog_sha256'],'catalog_fingerprint':p['catalog_fingerprint'],
            'starting_state_fingerprint':p['base_fingerprint'],'original_selection_at':None,'packet_sha256':None,
            'previous_sha256':None,'previous_fingerprint':None,'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
    if not identity['is_bootstrap']:
        got=coord.authenticate_predecessor(auth,gate,identity,fetch=fetch,download=download,token=token,
                                         expected_base=p['base_fingerprint'],expected_catalog=p['catalog_fingerprint'])
        result.update(starting_state_fingerprint=got['starting_state_fingerprint'],original_selection_at=got['selection_at'],
                      packet_sha256=put(output/'packet.json',got['packet']),
                      previous_sha256=got['starting_overlay_sha256'],previous_fingerprint=got['starting_overlay_fingerprint'])
        if got['starting_overlay'] is not None:
            require(put(output/'previous.json',got['starting_overlay'])==result['previous_sha256'],'changed protected starting overlay output')
    put(output/'handoff.json',result)
    return result

def publish(coord,gate,handoff,ledger,preflight,transport,selection_at,output,starting_overlay=None):
    """Publish only exact public-safe transport and scheduling context.

    No host role reads private original reviewer receipt or source quote text.
    Caller supplies hash-only preflight summary and transport exporter result.
    """
    private_dir(output)
    require(set(handoff)==HANDOFF_FIELDS and handoff['protocol']=='gb2_native_protected_host_handoff_v1' and noauthority(handoff),
            'invalid protected handoff')
    # Ledger parameter is hash-only effective-state fingerprint, derived in
    # credential-free V4; never copy ledger or raw bundle into artifact dir.
    fields={'protocol','ledger_fingerprint','query_count','attempted_queries','prepared_candidate_count',
            'question_screened_candidate_count','decision_evidence_readiness','authority','freshly_retrieved_page_count',
            'retrieval_error_count','native_only','native_selected_task_count','native_scoped_association_count',
            'native_constraint_association_count','native_acquisition_status','native_frame_request_count'}
    require(set(preflight)==fields,'unexpected preflight summary fields; private data not exportable')
    require(set(transport)=={'protocol','authority','ledger_fingerprint','catalog_fingerprint','bundle_fingerprint','records',
                             'discovery_receipts','commercial_qualification','rental_authorized','paid_ready'},'unexpected transport fields')
    require(hash64(ledger) and ledger==preflight.get('ledger_fingerprint')==transport.get('ledger_fingerprint')
            and preflight.get('native_only') is True and transport.get('catalog_fingerprint')==handoff['catalog_fingerprint']
            and transport.get('protocol')=='gb2_native_transport_checkpoint_v2' and noauthority(transport)
            and isinstance(transport.get('records'),list) and isinstance(transport.get('discovery_receipts'),list)
            and hash64(transport.get('bundle_fingerprint')),'unbound effective native state or transport summary')
    require(len(transport['records'])<=36 and len(transport['discovery_receipts'])<=36,'unbounded native transport denominator')
    context={'protocol':coord.CONTEXT_PROTOCOL,'context':handoff['context'],'selection_at':selection_at,
             'base_fingerprint':handoff['base_fingerprint'],'catalog_fingerprint':handoff['catalog_fingerprint'],
             'ledger_fingerprint':ledger,'bundle_fingerprint':transport['bundle_fingerprint'],
             'transport_checkpoint_fingerprint':gate.fingerprint(transport),'starting_overlay_fingerprint':None,
             'starting_overlay_sha256':None,'generation':0,'previous_origin':None,
             'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
    require(isinstance(selection_at,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z',selection_at),'canonical native clock required')
    if handoff['is_bootstrap']:
        require(starting_overlay is None and ledger==handoff['base_fingerprint'],'bootstrap state changed')
    else:
        require(isinstance(starting_overlay,dict) and set(starting_overlay)==coord.OVERLAY_FIELDS and noauthority(starting_overlay)
                and starting_overlay['base_sha256']==handoff['base_fingerprint']
                and starting_overlay['catalog_sha256']==handoff['catalog_fingerprint']
                and starting_overlay['state_sha256']==ledger and starting_overlay['previous_checkpoint_sha256']==handoff['previous_fingerprint']
                and starting_overlay['previous_state_sha256']==handoff['starting_state_fingerprint']
                and type(starting_overlay['generation']) is int and starting_overlay['generation']>=1,'unbound replayed overlay')
        context.update(starting_overlay_fingerprint=gate.fingerprint(starting_overlay),
                       starting_overlay_sha256=digest(raw(starting_overlay)),generation=starting_overlay['generation'],
                       previous_origin=starting_overlay['origin'])
        put(output/'starting-overlay.json',starting_overlay)
    require(set(context)==coord.CONTEXT_FIELDS,'wrong protected context schema')
    new=dict(preflight,native_transport_checkpoint_fingerprint=context['transport_checkpoint_fingerprint'],
             native_transport_record_count=len(transport['records']),native_discovery_record_count=len(transport['discovery_receipts']),
             native_continuation_context=context)
    put(output/'native-transport-checkpoint.json',transport)
    put(output/'preflight-summary.json',new)
    return context

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='mode',required=True)
    a=s.add_parser('resolve');a.add_argument('--output',type=Path,required=True);a.add_argument('--native-pin',required=True)
    b=s.add_parser('publish')
    for role in ('handoff','preflight','transport','output'):b.add_argument('--'+role,type=Path,required=True)
    b.add_argument('--starting-overlay',type=Path);b.add_argument('--ledger-fingerprint',required=True);b.add_argument('--selection-at',required=True)
    x=p.parse_args();root=Path(__file__).resolve().parent.parent
    gate=load(root/'scripts/gb2-review-gate.py','native_gate')
    coord=load(root/'scripts/gb2-native-continuation.py','native_coord')
    if x.mode=='resolve':
        context=gate.context()
        require(subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()==context['GITHUB_SHA'],'host checkout changed')
        require(subprocess.check_output(['git','-C',str(root/'v4'),'rev-parse','HEAD'],text=True).strip()==x.native_pin,'V4 checkout changed')
        auth=load(root/'scripts/gb2-native-replay-origin.py','native_origin')
        token=os.environ.get('GITHUB_TOKEN');require(bool(token),'missing protected read-only token')
        result=resolve(auth,coord,gate,read(root/'.github/gb2-native-continuation-policy.json'),x.native_pin,root,x.output,
                       fetch=gate.github_get,download=auth.gh_download,token=token,context=context)
        # No original quote text in stdout.
        print(json.dumps({'is_bootstrap':result['is_bootstrap'],'paid_ready':0}))
    else:
        handoff=read(x.handoff);require(handoff['context']==gate.context(),'foreign protected host handoff')
        publish(coord,gate,handoff,x.ledger_fingerprint,read(x.preflight),read(x.transport),x.selection_at,
                x.output,read(x.starting_overlay) if x.starting_overlay else None)

if __name__=='__main__':main()
