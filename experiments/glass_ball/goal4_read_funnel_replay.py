"""Join captured read prompts to exact historical cohort and actual retained use.

Actual investigation rows must correspond exactly to suffix dossiers of the
same candidate. Page/need/frame matches are candidate-level only when multiple
rounds share the identity: do not invent per-call causality. An admitted quote,
retained finding or historical arithmetic/support citation is NOT independent
commercial verification.
"""
import argparse
import collections
import json
from pathlib import Path

import investigation as inv
import research_preflight as pre


def frame_key(frame):
    return json.dumps(frame,sort_keys=True,ensure_ascii=False)


def match_cohort(book,rows):
    remain=collections.Counter(r['name'] for r in rows)
    matched=collections.defaultdict(list)
    prior={}
    for name,n in remain.items():
        dossiers=book['dossiers'].get(name,[])
        if len(dossiers)<n:
            raise ValueError('not enough exact candidate dossiers: '+name)
        prior[name]={f['id'] for d in dossiers[:-n] for f in d.get('findings',[])}
    for row in rows:
        name=row['name']
        dossiers=book['dossiers'][name]
        d=dossiers[len(dossiers)-remain[name]]
        remain[name]-=1
        expected={k:d.get(k) for k in ('verdict','reason','result','stressed')}
        expected.update(findings=len(d.get('findings',[])),rounds=len(d.get('rounds',[])))
        if any(row.get(k)!=v for k,v in expected.items()):
            raise ValueError('row does not exactly match retained dossier: '+name)
        matched[name].append(d)
    return matched,prior


def observed_use(d):
    model=d.get('model') or {}
    known=(d.get('result') or {}).get('known') or {}
    ids=set()
    for r in model.get('inputs') or []:
        if isinstance(r,dict) and str(r.get('name','')).lower() in known:
            ids.update(i for i in r.get('finding_ids',[]) if isinstance(i,str))
    for support in (d.get('support') or {}).values():
        if isinstance(support,dict) and support.get('established') is True:
            ids.update(i for i in support.get('finding_ids',[]) if isinstance(i,str))
    return ids


def replay(path):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    rows=json.loads((path/'investigations.json').read_text())
    matched,prior=match_cohort(book,rows)
    index=collections.defaultdict(dict)
    retained=collections.defaultdict(set)
    used=collections.defaultdict(set)
    for name,dossiers in matched.items():
        for d in dossiers:
            retained[name].update(f['id'] for f in d.get('findings',[]))
            used[name].update(observed_use(d))
            for rnd in d.get('rounds',[]):
                for p in rnd.get('pages',[]):
                    for q in rnd.get('searches',[]):
                        if isinstance(q,dict):
                            idx=(name,q.get('kind'),q.get('phrase'),q.get('to_learn'),q.get('decision_target'))
                            index[(frame_key(d.get('frame')),p.get('url'))][idx]=q
    counts=collections.Counter()
    screen=collections.defaultdict(collections.Counter)
    kinds=collections.defaultdict(collections.Counter)
    useful=set()
    newly_retained=set()
    distinct_candidates=set()
    misses=[]
    for line,raw in enumerate((path/'calls.jsonl').open(),1):
        call=json.loads(raw)
        if 'Read one page for the needs' not in call['instruction']:
            continue
        counts['read_attempts']+=1
        data=call['input']
        p=data.get('page') or {}
        needs=set(data.get('needs') or [])
        questions=[(key,q) for key,q in index[(frame_key(data.get('business')),p.get('url'))].items()
                    if q.get('to_learn') in needs or q.get('phrase') in needs]
        names={key[0] for key,q in questions}
        if len(names)!=1 or not p.get('text'):
            counts['unmatched_or_ambiguous_candidate']+=1
            continue
        name=next(iter(names))
        counts['matched_candidate']+=1
        distinct_candidates.add(name)
        k=kinds[p.get('kind') or 'UNKNOWN']
        k['attempts']+=1
        matched_screen=any(pre.screen_question(name,q,p['text'])['status']=='LEXICAL_MATCH_ONLY'
                           for key,q in questions)
        sc=screen['LEXICAL_MATCH_ONLY' if matched_screen else 'NO_MATCH']
        sc['attempts']+=1
        try:
            response=json.loads(call['content'])
            if not isinstance(response,dict) or not isinstance(response.get('findings'),list):
                raise ValueError('malformed response')
        except (TypeError,ValueError):
            counts['unparseable']+=1
            continue
        quotes,_=inv.admit(response['findings'],p,p['text'])
        ids={f['id'] for f in quotes}
        exact=ids & retained[name]
        novel=exact-prior[name]
        recorded_use=novel & used[name]
        for tag,values in (('admitted_quote',ids),('retained_exact_id',exact),
                           ('new_exact_id',novel),('new_id_cited_in_known_or_established_result',recorded_use)):
            if values:
                counts[tag+'_attempts']+=1
                k[tag+'_attempts']+=1
                sc[tag+'_attempts']+=1
        newly_retained.update((name,i) for i in novel)
        useful.update((name,i) for i in recorded_use)
        if not matched_screen and recorded_use:
            misses.append({'line':line,'candidate':name,'kind':p.get('kind'),'url':p.get('url'),'exact_used_ids':sorted(recorded_use)})
    return {'matched_investigation_rows':len(rows),'matched_unique_investigation_candidates':len(matched),
        'read_counts':counts,'distinct_matched_read_candidates':len(distinct_candidates),
        'unique_candidate_new_exact_retained_finding_pairs':len(newly_retained),
        'unique_candidate_new_exact_cited_finding_pairs':len(useful),
        'unique_candidates_with_new_exact_cited_findings':len({n for n,_ in useful}),
        'by_screen':dict(screen),'by_source_kind':dict(kinds),'screen_misses_with_actual_citation':misses,
        'limits':'Read attempt to candidate mapping, exact finding ID citations across actual cohort; not per-call causality, semantic truth, or independent qualification.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    print(json.dumps(replay(p.parse_args().receipts),indent=2))
