"""Paired current whole-review lineage intake. Actual ledger and wrong-scope
source/task bytes are negatives only. Positive task/response identities,
originals and commercial assertions are controlled. No authority or dispatch."""
import argparse,copy,hashlib,json,subprocess,sys,zipfile
from pathlib import Path
from goal2_complex_terminal_replay import PINS,blob

PARENT={'whole_plan_originals.py':'52bd666488736afbd370f55c48e8826939882c51'}
REQUEST_SHA='5d6552d4177d59a4f2327a8aec29d14da2fbe267c3eb07c1c9e71ff80eafba98'
ARCHIVE_SHA='0bfd097c674703943bc17f67e018156f9de6952976d5c987dc9163d142d8b969'
def sha(raw):return hashlib.sha256(raw).hexdigest()

def worker(src,archive,artifact,ledgers):
    sys.path.insert(0,str(src.resolve()))
    from test_whole_plan_originals import fixture,ref,row
    from test_whole_plan_recovery import case,ACTUAL_AGGREGATE
    from test_whole_held_comparison import comparison,make_claim
    from acquisition_cohort import canonical
    from plan_integration import fingerprint
    import whole_plan_originals as orig
    def project(out):
        b=out['whole_review_original_binding']
        h=b.get('protected_lineage_request')
        body={k:v for k,v in b.items() if k!='protected_lineage_request'}
        i=out['current_result']['gb2_integration']
        assert not out['execution_authorized'] and not b['execution_authorized'] and i['selected_plan'] is None
        handoff=None
        if h is not None:
            assert h['fingerprint']==fingerprint({k:v for k,v in h.items() if k!='fingerprint'})
            assert h['original_binding_fingerprint']==fingerprint(body)
            assert all(not h[k] for k in ('execution_authorized','independent_lineage_verified','evidence_verified','whole_plan_review_verified','original_receipts_verified'))
            assert h['selected_plan'] is None
            assert len(h['originals'])==b['required_count']
            handoff=dict(fingerprint=h['fingerprint'],status=h['status'],original_count=len(h['originals']),
                        prior_review_count=len(h['prior_reviews']),alternative_count=len(h['alternatives']),
                        unresolved_semantic_count=sum(c['finding']=='UNRESOLVED' for a in h['alternatives'] for c in a['challenges']),
                        selected_plan=None,execution_authorized=False)
        return dict(current_result=fingerprint(out['current_result']),claim=fingerprint(out['whole_review_claim']),
                    binding=fingerprint(body),status=b['status'],qualified=i['authenticated_qualified_count'],
                    matched=b.get('matched_count'),handoff=handoff,selected_plan=None,execution_authorized=False)
    f,run,m,o,q,response,claim,rec=fixture()
    opts=dict(whole_ref=q['fingerprint']+':44',whole_response=response)
    rows={'controlled_complete':project(run(m,whole_originals=rec,**opts))}
    missing=copy.deepcopy(rec);missing['receipts'].pop()
    rows['controlled_missing']=project(run(m,whole_originals=missing,**opts))
    same=run(m,whole_reviewer_id=7,**opts)['whole_review_claim']
    rows['controlled_same_reviewer']=project(run(m,whole_reviewer_id=7,whole_originals=dict(rec,claim_fingerprint=fingerprint(same)),**opts))
    bad,man=case(f,ACTUAL_AGGREGATE,all_receipts=True)
    rows['real_aggregate']=project(bad(man,whole_originals=rec,**opts))
    # Captured real G1 source-review task, not this exact GB1 objective task.
    with zipfile.ZipFile(artifact) as z:raw=z.read('request.json')
    assert sha(raw)==REQUEST_SHA
    wrong=copy.deepcopy(response);wrong['task_artifact']=ref('whole-task',raw)
    answer=canonical(orig.response_document(wrong));wrong['response_artifact']=ref('whole-response',answer)
    c=run(m,whole_ref=q['fingerprint']+':44',whole_response=wrong)['whole_review_claim']
    wrongrec=dict(rec,claim_fingerprint=fingerprint(c),
                  receipts=[row('whole-task',raw),row('whole-response',answer),rec['receipts'][2]])
    wrongout=run(m,whole_ref=q['fingerprint']+':44',whole_response=wrong,whole_originals=wrongrec)
    assert any(x['status']=='ORIGINAL_DOCUMENT_CONTENT_MISMATCH' and x['exact_bytes_match'] and x['sha256']==REQUEST_SHA
               for x in wrongout['whole_review_original_binding']['receipts'])
    rows['real_wrong_scope_task']=project(wrongout)
    actual=[]
    for path in ledgers:
        h=sha(path.read_bytes());assert h==PINS[path.name]
        val=project(run(m,path,whole_originals=rec,**opts))
        assert val['qualified']==0 and val['handoff'] is None
        actual.append(dict(ledger_sha256=h,**val))
    raw=archive.read_bytes();assert sha(raw)==ARCHIVE_SHA
    f,run,m,work,wr,o,q,doc,contract=comparison(raw)
    response,claim,rec=make_claim(f,run,m,work,wr,o,q)
    mix=run(m,alternatives=[work],work_recovery=wr,whole_ref=q['fingerprint']+':44',whole_response=response,whole_originals=rec)
    rows['controlled_mixed_with_illustrative_original_archive']=project(mix)
    return dict(cases=rows,actual_full_ledgers=actual,
                real_aggregate_sha256=sha(ACTUAL_AGGREGATE),real_wrong_scope_task_sha256=REQUEST_SHA,illustrative_archive_sha256=ARCHIVE_SHA)

def main(parent,archive,artifact,ledgers):
    here=Path(__file__).resolve().parent
    assert all(blob(parent/k)==v for k,v in PARENT.items())
    def run(src):return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),str(archive),str(artifact),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['actual_full_ledgers']==after['actual_full_ledgers']
    for name,b in before['cases'].items():
        a=after['cases'][name]
        assert {k:v for k,v in a.items() if k!='handoff'}=={k:v for k,v in b.items() if k!='handoff'}
        assert b['handoff'] is None
        if name in ('controlled_complete','controlled_mixed_with_illustrative_original_archive'):
            assert a['handoff']['status']=='PROTECTED_ORIGIN_CHALLENGE_INPUT_ONLY'
        else:assert a['handoff'] is None
    assert after['cases']['controlled_mixed_with_illustrative_original_archive']['handoff']['unresolved_semantic_count']>0
    return dict(protocol='goal2_whole_lineage_handoff_replay_v1',classification=__doc__,parent=PARENT,
                result={k:blob(here/k) for k in PARENT},paired_cases=len(before['cases'])+len(before['actual_full_ledgers']),
                before=before,after=after)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('parent',type=Path)
    p.add_argument('archive',type=Path);p.add_argument('artifact',type=Path);p.add_argument('ledgers',nargs=3,type=Path);a=p.parse_args()
    print(json.dumps(worker(a.parent,a.archive,a.artifact,a.ledgers) if a.worker else main(a.parent,a.archive,a.artifact,a.ledgers),indent=2,sort_keys=True))
