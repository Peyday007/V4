"""Reproduce the two existing protected review outputs; no model/source calls."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from goal4_review_dispatch import make_review_packets, assemble_response
from goal4_reviewed_worklist import fingerprint

CASES={
 '51900525119':('5afe30191700040b441477752e78cca41f260826c9d3b1da1bffae0277b41d49',92,0,8085265577),
 '51833510916':('2b5ad9213210e9079ce5e0d175833159cdb068b2d425bfa3c9aaa98cb908a3f0',85,41,8074176084),
}
PIN='77e27307f98c6cfb4111a176ec65cc75ec67bdba'

def git_blob(path):
    b=Path(path).read_bytes()
    return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def canonical_bytes(obj):
    return len(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode())

def replay(run, request_path, comment_path, summary_path, gate, workers=3):
    req=json.loads(Path(request_path).read_text())
    comment=json.loads(Path(comment_path).read_text())
    summary=json.loads(Path(summary_path).read_text())
    response=json.loads(comment['body'])
    request_hash,questions,positive,comment_id=CASES[run]
    identity=summary['reviewer_identity']
    if (fingerprint(req)!=request_hash or fingerprint(response)!=identity['body_fingerprint']
        or comment['id']!=identity['id'] or comment['id']!=comment_id
        or comment['user']['id']!=identity['reviewer_id']
        or comment['created_at']!=identity['created_at'] or comment['updated_at']!=comment['created_at']
        or comment['issue_url']!='https://api.github.com/repos/Peyday007/V5/issues/'+str(identity['issue'])
        or summary['run_context']!=req['context'] or summary['bundle_fingerprint']!=req['bundle_fingerprint']
        or summary['ledger_fingerprint']!=req['ledger_fingerprint']
        or req['context']['GITHUB_RUN_ID']!=run):
        raise ValueError('not exact original artifact/comment/summary binding')
    packets=make_review_packets(req,reviewers=workers,expected_request_fingerprint=request_hash)
    fragments=[{'protocol':'gb2_review_fragment_v1','packet_fingerprint':fingerprint(p),
                'decisions':[{'batch':s['batch'],'item':s['item'],
                              'decision':response['responses'][s['batch']]['decisions'][s['item']]}
                             for s in p['slots']]} for p in packets]
    out=assemble_response(req,packets,fragments,expected_request_fingerprint=request_hash,
                          quote_matches_index=gate.quote_matches_index,
                          verify_control_batch=lambda r:gate.verify_batch([],r))
    controls=sum(s['question']['id'].startswith('control-') for p in packets for s in p['slots'])
    actual=sum(len(p['slots']) for p in packets)-controls
    if out['response']!=response or actual!=questions or out['positive_quote_prechecks']!=positive:
        raise ValueError('original decisions or scope changed')
    sizes=[canonical_bytes(p) for p in packets];original=canonical_bytes(req)
    return {'run_id':run,'request_fingerprint':request_hash,'response_fingerprint':fingerprint(response),
            'comment_id':comment_id,'actual_questions':actual,'calibration_slots':controls,
            'positive_or_contradicting_actual_quote_prechecks':positive,
            'original_protected_ready_candidates':summary['ready_candidate_count'],
            'original_response_exact':True,'all_slots_retained':True,
            'original_canonical_request_bytes':original,'opaque_index_string_bytes':sum(len(s.encode()) for s in req['quote_window_indexes'].values()),
            'judgment_packet_bytes':sizes,'total_judgment_packet_bytes':sum(sizes),
            'serialized_judgment_payload_reduction_vs_one_full_request_bytes':original-sum(sizes),
            'quote_indexes_retained_with_cpu_coordinator':True,
            'review_authenticated_by_this_replay':False,'paid_ready_count':0,'rental_authorized':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--gate',required=True)
    p.add_argument('--run21',required=True);p.add_argument('--run20',required=True);p.add_argument('--out',required=True)
    a=p.parse_args()
    if git_blob(a.gate)!=PIN:raise ValueError('protected quote gate changed; reconcile before replay')
    spec=importlib.util.spec_from_file_location('protected_quote_gate',a.gate)
    gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
    d=Path(a.run21);e=Path(a.run20)
    cases=[replay('51900525119',d/'run21-request.json',d/'run21-comment.json',d/'run21-independent-summary.json',gate),
           replay('51833510916',e/'request.json',e/'comment.json',e/'independent-preflight-summary.json',gate)]
    result={'protocol':'gb2_review_judgment_packet_paired_replay_v1','authority':'ACTUAL_CAPTURED_DECISIONS_ROUNDTRIP_AND_SERIALIZATION_ONLY_NOT_LIVE_REVIEW',
            'exact_protected_gate_blob':PIN,'cohorts':cases,
            'limitations':'Three logical packet partitions, no new agent or review. Byte counts are deterministic serialization, NOT model tokens, labor, wall time or paid savings. Full original indexes retained locally. No live source or candidate review, no authentication by sidecar, no qualification or rental.'}
    Path(a.out).write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':main()
