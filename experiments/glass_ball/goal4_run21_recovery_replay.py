"""Replay exact public-safe protected prepare #21 failure, no new retrieval."""
import argparse
import hashlib
import json
from pathlib import Path
from goal4_reviewed_worklist import plan_pending_review,stage_negative_review_recovery,negative_revisit_context
from reviewed_source_priority import fingerprint

def main(root):
    root=Path(root)
    def read(name,expected=None):
        raw=(root/name).read_bytes()
        if expected and hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('wrong exact artifact '+name)
        return json.loads(raw)
    request=read('run21-request.json','0585f835b6f50b4727cbff8931d92261e6f733663dbbc4db3829eceb9ac5bad5')
    summary=read('run21-independent-summary.json','051b7f156caea6908a3ed2cc4705f88f55c3dadafadb68f51831693e30feb1ea')
    preflight=read('run21-preflight-summary.json','ef182ab2dba5619e08ebb81e678facfa68a13f1561c048f6b8ae15f560293f6b')
    comment=read('run21-comment.json')
    assignment=plan_pending_review(request,reviewers=3,expected_request_fingerprint='5afe30191700040b441477752e78cca41f260826c9d3b1da1bffae0277b41d49')
    context=stage_negative_review_recovery(request,comment,summary)
    revisit=negative_revisit_context(request,context)
    assert context['counts']=={'reviewed_insufficient':92,'unique_candidates':35,'unique_source_snapshots':79,'ready_candidates':0,'commercial_rejections':0}
    assert revisit['counts']=={'unchanged_reviewed_source_questions':92,'new_or_changed_source_questions':0,'questions_retained_for_current_review':92}
    assert assignment['counts']['original_batch_snapshot_reads']==82 and assignment['counts']['assigned_snapshot_reads']==79
    assert preflight['attempted_queries']==36 and preflight['freshly_retrieved_page_count']==79 and preflight['retrieval_error_count']==0
    return {'classification':'Actual protected source-prepare failed cohort, offline deterministic scope/assignment replay only.',
        'run_id':51900525119,'job_id':160462681727,'request_artifact':17892949307,'receipt_artifact':17894081385,
        'request_zip_sha256':'335d0467446655f1f8dcae2a3d2598888c5c5a3e100499a0f9bac1459fcef643',
        'result_zip_sha256':'9b8922abf1c040abb6fdc9e5c76bd3d7d0d0d502a6fbefbaaa92eef370abee14',
        'preflight_summary':preflight,'protected_gate_status':summary['gate_status'],
        'review_comment_id':comment['id'],'review_comment_created_at':comment['created_at'],
        'response_fingerprint':fingerprint(json.loads(comment['body'])),
        'assignment':assignment,'negative_recovery_context':context,'exact_revisit_counts':revisit['counts'],
        'commercial_qualification':False,'paid_ready_count':0,'rental_authorized':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('receipts',type=Path);a=p.parse_args()
    print(json.dumps(main(a.receipts),sort_keys=True,ensure_ascii=False,indent=2))
