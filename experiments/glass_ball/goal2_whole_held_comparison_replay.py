"""Exact paired prior/current held-work comparison and three immutable real negative ledgers.
Mixed review identities and receipt mappings are controlled; actual archive explicitly illustrative.
"""
import argparse, hashlib,json,subprocess,sys
from pathlib import Path
from goal2_complex_terminal_replay import blob,PINS

PARENT={'plan_integration.py':'c23ee41c9f61dd565edfe8fffcb020909ce7f8fa','runtime.py':'c8d34e52810e13be75e4f73580bfe24e22a5f6e4',
        'work_event_receipts.py':'94ba11beff1cff13c13f3998fd419a2b0a72a158','whole_plan_review.py':'b06d2cafa8373749a0de3a678af673501e5309e7',
        'whole_plan_originals.py':'84d63c9b38e70a83e3082ebf291c3e8b07e5e383'}
ARCHIVE='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'

def worker(src,archive,ledgers):
    # Test transport helpers from current revision only add optional local
    # work-recovery input; the code under test is imported from the exact src.
    import importlib.util
    here=Path(__file__).resolve().parent
    sys.path.insert(0,str(src.resolve()))
    for name in ('test_protected_plan_review_bridge','test_whole_plan_recovery','test_whole_held_comparison'):
        spec=importlib.util.spec_from_file_location(name,here/(name+'.py'))
        module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    from test_whole_held_comparison import comparison,make_claim
    from plan_integration import fingerprint
    raw=archive.read_bytes();assert hashlib.sha256(raw).hexdigest()==ARCHIVE
    mixed=[]
    for label,opts in [('archived_illustration',{}),('omitted_fee_and_missing_bytes',dict(missing_fee=True,omit_bytes=True))]:
        f,run,m,w,wr,o,q,doc,contract=comparison(raw,**opts)
        response,claim,rec=make_claim(f,run,m,w,wr,o,q)
        out=run(m,alternatives=[w],work_recovery=wr,whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
        v=out['whole_review_original_binding']
        a=q['alternatives'][1];hold=o['proposals'][1]['gb2_binding']['work_at_risk_hold']
        assert not v['execution_authorized'] and not v['whole_plan_review_verified'] and v['selected_plan'] is None
        assert not a['ready'];assert o['gb2_integration']['whole_plan_challenge_manifest']['challenge_ready_alternative_indices']==[0]
        mixed.append(dict(label=label,held_contract_fingerprint=contract['fingerprint'],hold_sha256=fingerprint(hold),
            address_count=len(a['original_receipt_addresses']),semantic_challenge_count=len(a['mandatory_semantic_challenges']),
            requirement_count=len(contract['requirements']),whole_original_status=v['status'],missing=v.get('missing_count'),
            matched=v.get('matched_count'),reused_held=v.get('reused_work_count'),actual_observations=False,
            selected_plan=None,execution_authorized=False))
    negatives=[]
    for path in ledgers:
        digest=hashlib.sha256(path.read_bytes()).hexdigest();assert digest==PINS[path.name]
        neg=run(m,path,alternatives=[w],work_recovery=wr,whole_request=True,whole_ref=q['fingerprint']+':44',whole_response=response,whole_task=True,whole_originals=rec)
        cur=neg['current_result'];i=cur['gb2_integration']
        assert not i['authenticated_qualified_count'] and i['selected_plan'] is None and neg['whole_review_request'] is None
        assert neg['whole_review_task'] is None and not neg['execution_authorized']
        assert neg['whole_review_original_binding']['status']=='HOLD_NO_CURRENT_WHOLE_REVIEW_REQUEST'
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
        negatives.append(dict(ledger_sha256=digest,current_result_sha256=fingerprint(cur),
                              qualified=0,plan_review_request=None,whole_original_status=neg['whole_review_original_binding']['status'],execution_authorized=False))
    return dict(mixed=mixed,real_negatives=negatives)
def main(parent,archive,ledgers):
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    a,b=run(parent),run(here)
    assert a['real_negatives']==b['real_negatives']
    for x,y in zip(a['mixed'],b['mixed']):
        assert x['hold_sha256']==y['hold_sha256'] and x['held_contract_fingerprint']==y['held_contract_fingerprint']
        assert x['address_count']==x['semantic_challenge_count']==0
        assert y['address_count']==1 and y['semantic_challenge_count']==y['requirement_count']+1
        assert x['whole_original_status']=='HOLD_INVALID_WHOLE_ORIGINAL_RECOVERY_SET'
    assert b['mixed'][0]['whole_original_status']=='EXACT_WHOLE_ORIGINALS_MATCH_ONLY_PENDING_PROTECTED_LINEAGE'
    assert b['mixed'][0]['reused_held']==1
    assert b['mixed'][1]['whole_original_status']=='HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES' and b['mixed'][1]['missing']==1
    return dict(protocol='goal2_whole_held_comparison_replay_v1',classification=__doc__,parent=PARENT,
                result_blobs={n:blob(here/n) for n in PARENT},actual_archive_sha256=ARCHIVE,
                paired_cases=5,before=a,after=b)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('parent',type=Path);p.add_argument('archive',type=Path);p.add_argument('ledgers',type=Path,nargs=3);a=p.parse_args()
    print(json.dumps(worker(a.parent,a.archive,a.ledgers) if a.worker else main(a.parent,a.archive,a.ledgers),indent=2,sort_keys=True))
