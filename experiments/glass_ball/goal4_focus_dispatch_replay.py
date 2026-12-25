"""Paired actual focus receipts; metadata only, no model or source admission."""
import argparse
import json
from pathlib import Path
from reviewed_source_priority import ReviewedSources, fingerprint, digest, flat, KEYS
from goal4_focus_dispatch import FocusDispatch


def capture(root):
    load=lambda n:json.loads((root/n).read_text())
    manifest, summary=load('focus-manifest.json'),load('summary.json')
    assert fingerprint(manifest)==summary['focus']['manifest_fingerprint']
    names=summary['focus']['names']
    assert names==list(manifest['focus'])
    req, protected, comment=load('request.json'),load('independent-preflight-summary.json'),load('review-comment.json')
    body=json.loads(comment['body'])
    assert comment['id']==protected['reviewer_identity']['id'] and comment['user_id']==protected['reviewer_identity']['reviewer_id']
    assert comment['created_at']==comment['updated_at']==protected['reviewer_identity']['created_at']
    assert fingerprint(body)==protected['reviewer_identity']['body_fingerprint'] and fingerprint(req)==body['request_fingerprint']
    assert req['bundle_fingerprint']==protected['bundle_fingerprint']==body['bundle_fingerprint']
    assert req['context']==protected['run_context']==body['context']
    assert manifest['ledger_fingerprint']==req['ledger_fingerprint']==protected['ledger_fingerprint']
    assert protected['gate_status']=='PASS'
    items={i['id']:i for batch in req['batches'] for i in batch}
    decisions={i['id']:i for b in body['responses'] for i in b['decisions']}
    # Metadata-only diagnostic; the paid bundle's full source bodies are not
    # available, so never use these objects for admission or authenticate anew.
    reviewed=ReviewedSources.__new__(ReviewedSources); reviewed.rows=[]
    for r in protected['accepted']:
        q=items[r['question_sha256']]; d=decisions[q['id']]
        assert q['id']==fingerprint([q[k] for k in KEYS]) and q['candidate']==r['candidate']
        assert q['text_sha256']==r['source_sha256'] and digest(flat(d['quote']))==r['quote_sha256'] and d['decision']==r['decision']
        reviewed.rows.append((q,{'url':q['url']},r))
    rows={}
    for name in names:
        entry=manifest['focus'][name]; question=entry['question']
        scopes={(q['buyer'],q['transaction']) for q in items.values()
                if q.get('candidate')==name and q.get('kind')==question['kind']
                and flat(q.get('phrase')).lower()==flat(question['phrase']).lower()
                and q.get('decision_target')==question['decision_target']
                and flat(q.get('question'))==flat(question['to_learn'])}
        assert len(scopes)==1,(name,scopes)
        buyer, transaction=scopes.pop()
        rows[name]={'name':name,'frame':{'customer':buyer,'job':transaction},
                    'focus_question':question,'focus_research_frame':entry.get('research_frame')}
    results=load('investigations.json')
    assert results==summary['investigations'] and {r['name'] for r in results}==set(names)
    ledger=load('public-research-state.json')
    assert not load('status.json')['qualified_candidate_count']
    for r in results:
        d=ledger['investigations']['dossiers'][r['name']][-1]
        assert d['verdict']==r['verdict'] and len(d['findings'])==r['findings']
    return summary, names, rows, reviewed, results


def replay(root, width=9):
    summary,names,rows,reviewed,results=capture(root)
    plan=FocusDispatch(names,rows,reviewed)
    after=plan.receipt(plan.order,results,stop='QUEUE_EXHAUSTED')
    # Simulated dispatch cutoff uses actual candidate order and actual rows;
    # this is not a measured wall-time or counterfactual finding prediction.
    subset=plan.order[:width]
    cutoff=plan.receipt(subset,[r for r in results if r['name'] in subset],stop='TIME_RESERVE')
    return {'manifest_fingerprint':summary['focus']['manifest_fingerprint'],
            'authority':'ACTUAL_RECEIPT_METADATA_ROUTING_REPLAY_NOT_ADMISSION_OR_QUALIFICATION',
            'original_order':names,'prioritized_order':plan.order,
            'first_wave_before_ready':sum(bool(plan.ids[n]) for n in names[:width]),
            'first_wave_after_ready':sum(bool(plan.ids[n]) for n in subset),
            'actual_unready_fallbacks':[r for r in results if not plan.ids[r['name']]],
            'all_completed':after,
            'controlled_cutoff':cutoff}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('artifact_dir',type=Path,nargs='+');a=p.parse_args()
    print(json.dumps([replay(d) for d in a.artifact_dir],sort_keys=True,indent=2))
