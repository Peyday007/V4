"""Paired real-ledger holds and byte-level rejection of real source-review originals."""
import argparse, hashlib, json, subprocess, sys
from pathlib import Path
from goal2_complex_terminal_replay import blob,PINS

PARENT={'runtime.py':'cb919d2b720b6cfa62c10d60da66f40fb3e21a03',
        'whole_plan_review.py':'e2b3ed51a9f8ba5547149bebb6535796d67a6aa2',
        'plan_integration.py':'308feedaf9960ee4338b3d2b3dde8b0b344dca5c'}
PINS=set(PINS.values()) | {'3225167bd42186060c68883d07740eab61681f0242a93f157fae75e498f07b94',
                          '937f130dac077882b9ecd252d240b39741f57dfdfa9dddb2adbc46239d7783d3'}
ARTIFACTS={'request.json':'5d6552d4177d59a4f2327a8aec29d14da2fbe267c3eb07c1c9e71ff80eafba98',
           'response.json':'1372f9709323c20b39bd3b5d912d9de1e3270a45664f497fb9fceb8dba800b8e',
           'public-review.zip':'912bcd6c3b4502348ddaa51a1a8ab9c3e21b718c1d5cddecf5a09993c733129b',
           'receipts.zip':'672caf453088bbd9aa57aea4371517196f4207251f0cbe30bccf0d340b24571a'}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def worker(source,artifacts,ledgers):
    sys.path.insert(0,str(source.resolve()))
    from test_whole_plan_response import ready
    from test_whole_plan_recovery import case
    from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
    import plan_integration as p
    f,run,m,o,q=ready()
    result={'controlled_current_snapshot':p.fingerprint(o),'actual':[]}
    for path in ledgers:
        digest=sha(path.read_bytes());assert digest in PINS
        neg=run(m,path,whole_request=True);i=neg['current_result']['gb2_integration']
        assert i['authenticated_qualified_count']==0 and i['selected_plan'] is None and not neg['execution_authorized']
        assert neg['whole_review_request'] is None
        result['actual'].append(dict(ledger_sha256=digest,current_result_sha256=p.fingerprint(neg['current_result']),
            qualified=0,selected=None,whole_review_request=None,execution_authorized=False))
    assert {x['ledger_sha256'] for x in result['actual']}==PINS
    neg,man=case(f,ACTUAL_AGGREGATE,all_receipts=True)
    a=neg(man,whole_request=True);assert a['whole_review_request'] is None
    result['actual_aggregate_sha256']=p.fingerprint(a['current_result'])
    if (source/'whole_plan_originals.py').exists():
        import copy
        from acquisition_cohort import canonical
        from test_whole_plan_originals import fixture,ref,row
        import whole_plan_originals as orig
        import whole_plan_review as w
        f,run,m,o,q,response,claim,rec=fixture()
        env=run(m,whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec,whole_task=True)
        v=env['whole_review_original_binding'];assert v['all_original_bytes_match'] and v['matched_count']==47
        assert not v['whole_plan_review_verified'] and not v['execution_authorized'] and v['selected_plan'] is None
        sources={name:(artifacts/name).read_bytes() for name in ARTIFACTS}
        assert {name:sha(raw) for name,raw in sources.items()}==ARTIFACTS
        real_controls=[]
        for name,role in [('request.json','task'),('response.json','response')]:
            r=copy.deepcopy(response);raw=sources[name]
            task=raw if role=='task' else canonical(orig.task_document(f[2],[f[1]],o))
            r['task_artifact']=ref('whole-task',task)
            answer=raw if role=='response' else canonical(orig.response_document(r))
            r['response_artifact']=ref('whole-response',answer)
            c=run(m,whole_ref=q['fingerprint']+':44',whole_response=r)['whole_review_claim']
            manifest=dict(rec,claim_fingerprint=w.fingerprint(c),
                          receipts=[row('whole-task',task),row('whole-response',answer),rec['receipts'][2]])
            bound=orig.bind(f[2],[f[1]],o,c,m,manifest)
            assert bound['status']=='HOLD_MISSING_OR_INVALID_WHOLE_ORIGINAL_BYTES'
            invalid=[x for x in bound['receipts'] if x['status']=='ORIGINAL_DOCUMENT_CONTENT_MISMATCH']
            assert len(invalid)==1 and invalid[0]['exact_bytes_match'] and invalid[0]['sha256']==ARTIFACTS[name]
            real_controls.append(dict(name=name,role=role,sha256=ARTIFACTS[name],exact_bytes_match=True,
                                      content_matches_current_document=False,execution_authorized=False))
        # Real ledgers also cannot obtain a whole task or original claims via the optional path.
        for path in ledgers:
            neg=run(m,path,whole_ref=q['fingerprint']+':44',whole_response=response,whole_task=True,whole_originals=rec)
            assert neg['whole_review_task'] is None and not neg['execution_authorized']
            assert neg['whole_review_original_binding']['status']=='HOLD_NO_CURRENT_WHOLE_REVIEW_REQUEST'
        result['originals']={'controlled_binding_status':v['status'],'matched':v['matched_count'],
            'prior_reused':v['reused_prior_count'],'new_receipts':v['new_receipt_count'],'verified':False,
            'reference_artifacts':ARTIFACTS,'actual_rehashed_wrong_scope_controls':real_controls,
            'real_ledgers_no_task_or_binding':len(ledgers),'execution_authorized':False}
    return result

def main(parent,artifacts,ledgers):
    assert all(blob(parent/name)==h for name,h in PARENT.items())
    here=Path(__file__).resolve().parent
    def run(src):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(artifacts),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    a,b=run(parent),run(here);assert {k:b[k] for k in a}==a and 'originals' not in a
    return dict(protocol='goal2_whole_originals_replay_v1',classification='Positive originals and review identities controlled. Actual captured G1 source-review request/response are wrong-scope negative byte controls only, not whole-plan reviews; Run23 prospective reconstruction not an admitted live result. No live effects or provenance claimed.',parent=PARENT,before=a,after=b)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('source',type=Path)
    p.add_argument('artifacts',type=Path);p.add_argument('ledgers',type=Path,nargs='+');a=p.parse_args()
    print(json.dumps(worker(a.source,a.artifacts,a.ledgers) if a.worker else main(a.source,a.artifacts,a.ledgers),indent=2,sort_keys=True))
