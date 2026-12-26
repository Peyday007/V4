"""Replay actual native CPU-only successor against prior zero-ready review.

Do not admit claims or dispatch work. This records exact captured scope,
transport partition and different cohort denominators; the original protected
gate and Goal 1 remain the source/qualification authorities.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

from goal4_review_dispatch import make_review_packets, assemble_response
from goal4_review_dispatch_replay import canonical_bytes, git_blob
from goal4_reviewed_worklist import (fingerprint, review_items,
    stage_negative_review_recovery, negative_revisit_context)
from reviewed_source_priority import digest

PIN='0e5c6c51be959e0ef53a4face0ca7f3e4287e6bb'
NATIVE='51910002967'
PRIOR='51900525119'
REQUEST='a2be5959d3346e3e1b110ad2c669cdbb0d7ad1c5c33a820b304e2b6334eb89d4'
RESPONSE='c1b7c97ca6326452f9a72523532737ab37b9fbce84c93f22f8fc793ac64b515d'
PREVIOUS='5afe30191700040b441477752e78cca41f260826c9d3b1da1bffae0277b41d49'
ARCHIVES={'17897013133':'c5d87d17033caa9503076c16cad98f2a2b1eced91225fa020b26b1ee07d0d112',
          '17896659943':'92edc8fd8a6ee74e514b4cef0e963f8accb662cd69112274df1e1f356102024d'}

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def load_gate(path):
    if git_blob(path)!=PIN:
        raise ValueError('protected native quote gate changed')
    spec=importlib.util.spec_from_file_location('native_quote_gate',path)
    gate=importlib.util.module_from_spec(spec);spec.loader.exec_module(gate)
    return gate

def read_capture(root):
    d=Path(root)
    # Verify exact connector-advertised archives AND extracted bytes. A
    # rehashed local summary is not a new protected receipt.
    for ident,expected in ARCHIVES.items():
        archive=d/(ident+'.zip')
        if sha(archive)!=expected:raise ValueError('native artifact ZIP changed')
        with ZipFile(archive) as z:
            for name in z.namelist():
                if not name.endswith('/') and z.read(name)!=(d/ident/name).read_bytes():
                    raise ValueError('native artifact extraction differs from original ZIP')
    p=d/'17896659943'
    def read(path):return json.loads(path.read_bytes())
    return (read(d/'17897013133/request.json'),read(d/'comment.json'),
            read(p/'independent-preflight-summary.json'),read(p/'native-preparation-summary.json'),
            read(p/'native-reviewed-disposition-summary.json'),read(p/'preflight-summary.json'))

def verify_native_capture(req, comment, summary, prep, dispos, preflight, gate, *, capacity=3):
    """Reject stale, promoted or scope-mismatched actual receipt copies."""
    response=json.loads(comment['body'])
    identity=summary['reviewer_identity']
    if (fingerprint(req)!=REQUEST or fingerprint(response)!=RESPONSE
        or response['request_fingerprint']!=REQUEST or req['context']['GITHUB_RUN_ID']!=NATIVE
        or identity['body_fingerprint']!=RESPONSE or comment['id']!=8086765864
        or comment['id']!=identity['id'] or comment['user']['id']!=identity['reviewer_id']
        or comment['created_at']!=identity['created_at'] or comment['updated_at']!=comment['created_at']
        or comment['url']!='https://github.com/Peyday007/V5/issues/'+str(identity['issue'])+'#issuecomment-'+str(identity['id'])
        or req['review_issue']!='https://github.com/Peyday007/V5/issues/'+str(identity['issue'])
        or response['context']!=req['context'] or summary['run_context']!=req['context']
        or response['bundle_fingerprint']!=req['bundle_fingerprint']
        or summary['bundle_fingerprint']!=req['bundle_fingerprint']
        or summary['ledger_fingerprint']!=req['ledger_fingerprint']
        or summary['protocol']!='gb2_protected_codex_preflight_v2'
        or summary['authority']!='PROTECTED_AUTHENTICATED_NATIVE_CPU_PREPARE_ONLY_NOT_QUALIFICATION_OR_RENTAL'
        or summary['gate_mode']!='NATIVE_CPU_PREPARE_ONLY'
        or summary['gate_status']!='INSUFFICIENT_DECISION_EVIDENCE'
        or summary['reviewed_batches']!=len(req['batches'])
        or summary['rental_authorized'] is not False or type(summary['paid_ready']) is not int
        or summary['paid_ready']!=0):
        raise ValueError('native protected capture context mismatch')
    questions,decisions=review_items(req,response)
    if len(questions)!=1 or len(summary['accepted'])!=1 or summary['ready_candidate_count']!=1:
        raise ValueError('native capture denominator mismatch')
    q=next(iter(questions.values()));d=decisions[q['id']]
    accepted=summary['accepted'][0]
    if (q['decision_target']!='dimension_legality' or d['decision']!='ANSWERS_QUESTION'
        or accepted!={'candidate':q['candidate'],'question_sha256':q['id'],
                       'source_sha256':q['text_sha256'],'quote_sha256':digest(d['quote']),
                       'decision':d['decision']}):
        raise ValueError('constraint context no longer binds exact reviewed question')
    for r in (prep,dispos):
        if (r['source_request_fingerprint']!=REQUEST or r['source_response_fingerprint']!=RESPONSE
            or r['source_summary_fingerprint']!=fingerprint(summary)
            or r['commercial_qualification'] is not False or r['rental_authorized'] is not False
            or type(r['paid_ready']) is not int or r['paid_ready']!=0):
            raise ValueError('native prep/disposition capture mismatched or promoted')
    if (prep['protocol']!='gb2_native_private_cpu_receipt_v1'
        or dispos['protocol']!='gb2_native_reviewed_disposition_summary_v1'
        or prep['effective_starting_ledger_fingerprint']!=req['ledger_fingerprint']
        or dispos['starting_ledger_sha256']!=req['ledger_fingerprint']
        or prep['bundle_fingerprint']!=req['bundle_fingerprint']
        or prep['counts']['paid_ready']!=0 or prep['counts']['native_scoped']!=0
        or prep['counts']['proposed']!=0 or prep['counts']['free_drafts']!=0
        or prep['counts']['selected_source_questions']!=0
        or prep['counts']['other_source_questions']!=1
        or prep['quote_commitments_checked']!=1 or prep['actual_body_quotes_checked']!=1
        or dispos['constraint_context_reviewed_count']!=1 or dispos['direct_insufficient_count']!=0
        or preflight['ledger_fingerprint']!=req['ledger_fingerprint']
        or preflight['native_only'] is not True
        or preflight['native_acquisition_status']!='CONSTRAINT_REVIEW_INPUTS_PRESENT'
        or preflight['native_selected_task_count']!=2
        or preflight['attempted_queries']!=2 or preflight['freshly_retrieved_page_count']!=1
        or preflight['retrieval_error_count']!=1 or preflight['native_scoped_association_count']!=0
        or preflight['native_constraint_association_count']!=1
        or preflight['native_frame_request_count']!=0):
        raise ValueError('native exact captured readiness denominators changed')
    packets=make_review_packets(req,reviewers=capacity,expected_request_fingerprint=REQUEST)
    fragments=[{'protocol':'gb2_review_fragment_v1','packet_fingerprint':fingerprint(p),
                'decisions':[{'batch':s['batch'],'item':s['item'],
                              'decision':response['responses'][s['batch']]['decisions'][s['item']]}
                             for s in p['slots']]} for p in packets]
    result=assemble_response(req,packets,fragments,expected_request_fingerprint=REQUEST,
                             quote_matches_index=gate.quote_matches_index,
                             verify_control_batch=lambda r:gate.verify_batch([],r))
    if result['response']!=response or result['positive_quote_prechecks']!=1:
        raise ValueError('captured native response not reproduced')
    if any(not any(not s['question']['id'].startswith('control-') for s in p['slots'])
           or sum(s['question']['id'].startswith('control-') for s in p['slots'])<4 for p in packets):
        raise ValueError('empty or uncalibrated judgment worker proposed')
    return {'native_selected_tasks':2,'retrieved_pages':1,'retrieval_errors':1,
            'current_exact_source_questions':1,'conditional_constraint_contexts':1,
            'commercial_source_questions_ready':0,'paid_ready':0,
            'protected_generic_ready_candidate_count_not_commercial_readiness':1,
            'commercial_qualification':False,'rental_authorized':False,
            'review_authenticated_by_this_replay':False,'original_response_exact':True,
            'requested_worker_capacity':capacity,'actual_logical_packets':len(packets),
            'calibration_slots':sum(s['question']['id'].startswith('control-') for p in packets for s in p['slots']),
            'positive_quote_prechecks':result['positive_quote_prechecks'],
            'canonical_original_request_bytes':canonical_bytes(req),
            'canonical_judgment_packet_bytes':sum(canonical_bytes(p) for p in packets)}

def pair_actual(native_root,prior_root,gate_path):
    req,comment,summary,prep,dispos,preflight=read_capture(native_root)
    gate=load_gate(gate_path)
    result=verify_native_capture(req,comment,summary,prep,dispos,preflight,gate)
    p=Path(prior_root)
    previous=json.loads((p/'run21-request.json').read_text())
    if fingerprint(previous)!=PREVIOUS:raise ValueError('wrong prior actual request')
    old=stage_negative_review_recovery(previous,json.loads((p/'run21-comment.json').read_text()),
                                      json.loads((p/'run21-independent-summary.json').read_text()))
    revisit=negative_revisit_context(req,old)
    before,_=review_items(previous);after,_=review_items(req)
    old_candidates={q['candidate'] for q in before.values()};new_candidates={q['candidate'] for q in after.values()}
    old_snapshots={(q['source_kind'],q['url'],q['text_sha256']) for q in before.values()}
    new_snapshots={(q['source_kind'],q['url'],q['text_sha256']) for q in after.values()}
    return {'protocol':'gb2_goal4_native_successor_replay_v1',
            'authority':'CAPTURED_PUBLIC_RECEIPT_PAIR_AND_TRANSPORT_ONLY_NOT_SOURCE_OR_REVIEW_AUTHENTICATION',
            'prior_run':PRIOR,'native_run':NATIVE,
            'request_fingerprint':REQUEST,'response_fingerprint':RESPONSE,
            'protected_gate_blob':PIN,
            'artifact_zip_sha256':{'request':sha(Path(native_root)/'17897013133.zip'),
                                  'receipts':sha(Path(native_root)/'17896659943.zip')},
            'prior_actual_questions':len(before),'prior_unique_candidates':len(old_candidates),
            'prior_reviewed_insufficient':old['counts']['reviewed_insufficient'],
            'current_unique_candidates':len(new_candidates),
            'same_candidate_count':len(old_candidates & new_candidates),
            'exact_source_snapshot_overlap':len(old_snapshots & new_snapshots),
            'scope_revisit_counts':revisit['counts'],'native_cpu_preparation':result,
            'limitations':'Different task cohorts, not a controlled throughput comparison. A generic protected ready count of one is conditional permit context only; no paid-ready or qualified candidate. No fresh source reads, review, new agents, execution or time savings attributed to packet partition.'}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--native',required=True);p.add_argument('--prior',required=True)
    p.add_argument('--gate',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();out=pair_actual(a.native,a.prior,a.gate)
    Path(a.out).write_text(json.dumps(out,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':main()
