"""Offline lexical-screen diagnostic against actual GB2 read prompts/outputs.

A screen is not semantic readiness. Match captured prompts to their original
candidate, frame, URL and question. The raw preflight full-page bundle was not
retained in the public artifact. Evaluate on the retained model-readable text
and exact admission procedure only, not an invented fresh preflight count.
"""
import argparse
import collections
import json
from pathlib import Path

import investigation as inv
import research_preflight as pre


def key(frame):
    return json.dumps(frame,sort_keys=True,ensure_ascii=False)


def replay(path):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    index=collections.defaultdict(dict)
    for name,dossiers in book['dossiers'].items():
        for dossier in dossiers:
            f=dossier.get('frame')
            if not f:
                continue
            for round_ in dossier.get('rounds',[]):
                questions=[q for q in round_.get('searches',[]) if isinstance(q,dict)]
                for page in round_.get('pages',[]):
                    for q in questions:
                        t=(name,q.get('kind'),q.get('phrase'),q.get('to_learn'),q.get('decision_target'))
                        index[(key(f),page.get('url'))][t]=q
    counts=collections.Counter()
    matrix=collections.Counter()
    misses=[]
    for line,raw in enumerate((path/'calls.jsonl').open(),1):
        c=json.loads(raw)
        if 'Read one page for the needs' not in c['instruction']:
            continue
        counts['read_calls']+=1
        d=c['input']
        page=d.get('page') or {}
        needs=set(d.get('needs') or [])
        selected=[(t,q) for t,q in index[(key(d.get('business')),page.get('url'))].items()
                  if q.get('to_learn') in needs or q.get('phrase') in needs]
        names={t[0] for t,q in selected}
        if len(names)!=1 or not page.get('text'):
            counts['unmatched_or_ambiguous']+=1
            continue
        counts['matched_calls']+=1
        name=next(iter(names))
        screened=any(pre.screen_question(name,q,page['text'])['status']=='LEXICAL_MATCH_ONLY'
                     for _,q in selected)
        try:
            got=json.loads(c['content'])
            if not isinstance(got,dict) or not isinstance(got.get('findings'),list):
                raise ValueError('malformed extraction')
        except (TypeError,ValueError):
            counts['matched_unparseable_model_response']+=1
            continue
        found,_=inv.admit(got['findings'],page,page['text'])
        exact_admitted=bool(found)
        # A positive admission here still has neither semantic validation nor
        # independent commercial qualification.
        matrix[('screen_match' if screened else 'screen_no_match')+'__'+('admitted_quote' if exact_admitted else 'no_admitted_quote')]+=1
        if exact_admitted and not screened:
            misses.append({'receipt_line':line,'candidate':name,'url':page.get('url'),
                           'admitted_findings':len(found)})
    return {'counts':counts,'diagnostic_matrix':matrix,'unmatched_admitted_quote_examples':misses,
            'authority':'admission replay on actual prompt excerpts, not semantic readiness, fresh preflight, or qualification'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    args=p.parse_args()
    print(json.dumps(replay(args.receipts),indent=2))
