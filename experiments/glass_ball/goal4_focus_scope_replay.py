"""Replay exact paid frame inputs/outputs against authenticated request metadata.

Full prepared bodies are unavailable. Build metadata-only routing rows after
verifying the retained authenticated receipt; never run fetching/inference or
use these rows as verified live snapshots. --investigate exercises the exact
current paid frame boundary with source/model work after framing disabled.
"""
import argparse,json
from pathlib import Path
from types import SimpleNamespace
from reviewed_source_priority import ReviewedSources, prepared_focus_frame, fingerprint, digest, flat, KEYS

def run(root, exercise=False):
    load=lambda n:json.loads((root/n).read_text())
    req=load('request.json'); summary=load('independent-preflight-summary.json'); comment=load('review-comment.json'); body=json.loads(comment['body'])
    assert comment['id']==summary['reviewer_identity']['id'] and comment['user_id']==summary['reviewer_identity']['reviewer_id']
    assert comment['created_at']==comment['updated_at']==summary['reviewer_identity']['created_at']
    assert fingerprint(body)==summary['reviewer_identity']['body_fingerprint'] and fingerprint(req)==body['request_fingerprint']
    assert req['bundle_fingerprint']==summary['bundle_fingerprint']==body['bundle_fingerprint'] and req['context']==summary['run_context']==body['context']
    assert req['ledger_fingerprint']==summary['ledger_fingerprint']
    items={i['id']:i for batch in req['batches'] for i in batch}; decisions={i['id']:i for b in body['responses'] for i in b['decisions']}
    # Diagnostics only: no source bodies and no claim of full gateway replay.
    reviewed=ReviewedSources.__new__(ReviewedSources); reviewed.rows=[]
    for r in summary['accepted']:
        q=items[r['question_sha256']]; d=decisions[q['id']]
        assert q['id']==fingerprint([q[k] for k in KEYS]) and q['candidate']==r['candidate'] and q['text_sha256']==r['source_sha256']
        assert digest(flat(d['quote']))==r['quote_sha256'] and d['decision']==r['decision']
        reviewed.rows.append((q,{'url':q['url']},r))
    ledger=load('public-research-state.json'); rows=[]
    for line,s in enumerate((root/'calls.jsonl').read_text().splitlines(),1):
        call=json.loads(s); data=call.get('input') or {}; candidate=data.get('candidate') or {}
        if not isinstance(candidate,dict) or not candidate.get('focus_research_frame') or 'earlier_investigations' not in data:continue
        actual=json.loads(call['content']); name=candidate['name']; dossiers=ledger['investigations']['dossiers'][name]
        assert len(dossiers)==1 and not data['earlier_investigations'] and not data['already_known']
        assert all(flat(actual[k])==flat(dossiers[-1]['frame'][k]) for k in ('customer','job'))
        q=next(item for item,_,_ in reviewed.rows if item['candidate']==name)
        question={k:q[k] for k in ('kind','phrase','decision_target')}; question['to_learn']=q['question']
        frame,receipt=prepared_focus_frame(candidate, question, [], reviewed)
        before=reviewed.matching(name,[question],actual); after=reviewed.matching(name,[question],frame)
        assert [p['_review_routing']['question_sha256'] for p in after]==receipt['reviewed_question_ids'] or sorted(p['_review_routing']['question_sha256'] for p in after)==receipt['reviewed_question_ids']
        assert prepared_focus_frame(candidate,question,[dossiers[-1]],reviewed) is None
        assert prepared_focus_frame(candidate,question,[],None) is None
        assert prepared_focus_frame(candidate,dict(question,phrase='unrelated'),[],reviewed) is None
        row={'line':line,'candidate':name,'observed_frame_seconds':call['seconds'],'reviewed_routes_before':len(before),'reviewed_routes_after':len(after),'scope_hash':receipt['scope_sha256'],'acquisition_unknown':frame['reached_by'] is None}
        if exercise:
            import investigation as inv
            for enabled in (False,True):
                calls=[]
                def ask(step,*args):
                    calls.append(step)
                    assert step=='frame',step
                    return actual
                dossier=inv.investigate(candidate,[],ask,SimpleNamespace(reviewed=reviewed if enabled else None),None,time_left=lambda:0,legacy={**data['retained_context'],'evidence':[]},focus_question=question,max_rounds=1)
                row['integrated_'+str(enabled)]={'frame_calls':calls.count('frame'),'route_count':len(reviewed.matching(name,[question],dossier['frame'])),'verdict':dossier['verdict']}
                assert dossier['verdict']!='READY_TO_COMPARE'
        rows.append(row)
    return {'authority':'METADATA_ONLY_ROUTE_REPLAY_NOT_EVIDENCE_OR_QUALIFICATION','rows':rows,'observed_frame_seconds':round(sum(r['observed_frame_seconds'] for r in rows),2)}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('artifact_dir',type=Path);p.add_argument('--investigate',action='store_true');a=p.parse_args();print(json.dumps(run(a.artifact_dir,a.investigate),sort_keys=True,indent=2))
