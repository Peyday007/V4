"""Read-only replay of captured authenticated review/run receipts.
The full prepared bundle is absent; counterfactual page ordering is metadata-only,
not a replay of source fetching, inference, or the protected gateway.
"""
import argparse
import json
from pathlib import Path
from reviewed_source_priority import fingerprint, digest, flat, prioritize, KEYS

def main():
    p=argparse.ArgumentParser(); p.add_argument('receipts',type=Path); args=p.parse_args()
    def load(name): return json.loads((args.receipts/name).read_text())
    req=load('request.json'); summary=load('independent-preflight-summary.json')
    comment=load('review-comment.json'); body=json.loads(comment['body'])
    assert fingerprint(body)==summary['reviewer_identity']['body_fingerprint']
    assert comment['id']==summary['reviewer_identity']['id'] and comment['user_id']==summary['reviewer_identity']['reviewer_id']
    assert comment['created_at']==comment['updated_at']==summary['reviewer_identity']['created_at']
    assert fingerprint(req)==body['request_fingerprint']
    assert req['bundle_fingerprint']==summary['bundle_fingerprint']==body['bundle_fingerprint']
    assert req['context']==summary['run_context']==body['context']
    assert req['ledger_fingerprint']==summary['ledger_fingerprint']
    items={i['id']:i for batch in req['batches'] for i in batch}
    decisions={i['id']:i for b in body['responses'] for i in b['decisions']}
    ledger=load('public-research-state.json'); calls=[json.loads(l) for l in (args.receipts/'calls.jsonl').read_text().splitlines()]
    rows=[]; missed=[]
    for row in summary['accepted']:
        q=items[row['question_sha256']]; assert fingerprint([q[k] for k in KEYS])==q['id']
        assert q['candidate']==row['candidate'] and q['text_sha256']==row['source_sha256']
        d=decisions[q['id']]; quote=flat(d['quote'])
        assert d['decision']==row['decision'] and digest(quote)==row['quote_sha256']
        dossier=ledger['investigations']['dossiers'][q['candidate']][-1]
        rounds=[r for r in dossier['rounds'] if any((s['kind'],s['phrase'],s.get('decision_target'))==(q['kind'],q['phrase'],q['decision_target']) for s in r['searches'])]
        assert len(rounds)==1
        rnd=rounds[0]
        notes=[p for p in rnd['pages'] if p['url']==q['url']]
        exact=[p for p in notes if p.get('sha256')==row['source_sha256']]
        scope=tuple(flat(dossier['frame'][k]) for k in ('customer','job'))
        readinputs=[(n,c) for n,c in enumerate(calls,1) if c.get('input',{}).get('page',{}).get('url')==q['url']
                    and tuple(flat(c['input'].get('business',{}).get(k)) for k in ('customer','job'))==scope
                    and any(flat(r.get('to_learn') or r['phrase']) in [flat(x) for x in c['input'].get('needs',[])] for r in rnd['searches'])]
        retained=[f for f in dossier['findings'] if f['url']==q['url'] and (quote in flat(f['quote']) or flat(f['quote']) in quote)]
        out=dict(candidate=q['candidate'],url=q['url'],question_sha256=q['id'],exact_source_read=bool(exact),
                 model_excerpt_contains_review_quote=any(quote in flat(c['input']['page']['text']) for _,c in readinputs),
                 matching_retained_quote_ids=[f['id'] for f in retained],
                 exact_scope_match=(flat(q['buyer']),flat(q['transaction']))==scope,
                 read_lines=[n for n,_ in readinputs])
        rows.append(out)
        if not exact:
            accepted_same=[]
            for r in summary['accepted']:
                a=items[r['question_sha256']]
                if tuple(a[k] for k in KEYS[:4])==tuple(q[k] for k in KEYS[:4]) and (flat(a['buyer']),flat(a['transaction']))==scope:
                    accepted_same.append(dict(url=a['url'],kind=a['source_kind']))
            ordering=prioritize(rnd['pages'],accepted_same)
            missed.append(dict(candidate=q['candidate'],actual=[{'url':p['url'],'findings':p.get('findings')} for p in rnd['pages']],
                               metadata_only_initial=[p['url'] for p in ordering[:3]],fallback_urls=[p['url'] for p in ordering[3:]],
                               empty_actual_calls=[dict(line=n,seconds=c['seconds']) for n,c in enumerate(calls,1)
                                if c.get('input',{}).get('page',{}).get('url') in {p['url'] for p in rnd['pages'] if p.get('findings')==0}]))
    print(json.dumps(dict(accepted=len(rows),exact_source_reads=sum(r['exact_source_read'] for r in rows),
                          exact_quotes_in_model_input=sum(r['model_excerpt_contains_review_quote'] for r in rows),
                          quote_containment_retained=sum(bool(r['matching_retained_quote_ids']) for r in rows),
                          exact_scope_matches=sum(r['exact_scope_match'] for r in rows),rows=rows,missed=missed,
                          authority='CAPTURED_RECEIPT_REPLAY_NOT_NEW_SOURCE_READ_OR_QUALIFICATION'),indent=2))

if __name__=='__main__':main()
