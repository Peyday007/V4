"""Exact receipt replay for the bounded small-pool deterministic choice path."""
import argparse
import collections
import json
from pathlib import Path

import investigation as inv
from goal4_read_funnel_replay import frame_key,match_cohort


def replay(path):
    book=json.loads((path/'public-research-state.json').read_text())['investigations']
    cohort,_=match_cohort(book,json.loads((path/'investigations.json').read_text()))
    counts=collections.Counter()
    kinds=collections.Counter()
    pairs=[]
    mixed_contract_query_pools=[]
    for line,raw in enumerate((path/'calls.jsonl').open(),1):
        call=json.loads(raw)
        if 'Choose the pages most likely' not in call['instruction']:
            continue
        counts['picker_calls']+=1
        data=call['input']
        options=data['pages']
        urls={p['url'] for p in options}
        kinds.update(p.get('kind') for p in options)
        matches=[]
        for name,dossiers in cohort.items():
            for d in dossiers:
                if frame_key(d.get('frame'))!=frame_key(data['business']):
                    continue
                for r in d['rounds']:
                    if r['pool']==len(options) and {q.get('to_learn') or q.get('phrase') for q in r['searches']}<=set(data['needed']):
                        matches.append((name,r))
        if len(matches)!=1:
            counts['ambiguous_picker_round']+=1
            continue
        name,round_=matches[0]
        counts['matched_picker_round']+=1
        if any(q.get('kind')=='contracts' for q in round_['searches']):
            mixed_contract_query_pools.append({'line':line,'candidate':name,'pool_kinds':dict(collections.Counter(p.get('kind') for p in options))})
        pages=round_['pages']
        actual={p['url'] for p in pages}
        outside=actual-urls
        if inv.deterministic_small_pool(options,list(outside),False):
            # Every available option actually got read, with no anchor/re-read
            # beyond the captured picker pool. No quote or model output is
            # fabricated to calculate this bounded route's observed call delta.
            if len(urls)==len(options) and actual==urls and len(pages)==len(options):
                counts['same_page_set_without_picker']+=1
                pairs.append({'line':line,'candidate':name,'pages':len(urls),'call_seconds':call['seconds'],
                              'historical_new_findings':round_['source_pipeline']['new_findings']})
            else:
                counts['small_pool_page_set_changed_or_ambiguous']+=1
        elif len(options)==3:
            counts['three_page_pool_preserved']+=1
    return {'counts':counts,'paired_same_page_sets':pairs,
            'historical_picker_seconds_removed_from_replay':round(sum(p['call_seconds'] for p in pairs),2),
            'captured_picker_pool_source_kinds':kinds,'contract_question_pools':mixed_contract_query_pools,
            'limits':'Exact historical page sets and arithmetic of recorded calls, not measured live wall-time savings; no inference on missing source hits or quality.'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('receipts',type=Path)
    print(json.dumps(replay(p.parse_args().receipts),indent=2))
