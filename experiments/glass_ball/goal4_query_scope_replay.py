"""Exact paid cohort query-scope replay, no source fetch, model or ledger write.

A round outcome is not attributable to one query. We only map exact
frame + previous short query + retained intent to a unique original question;
the latest dossier must still request the identical question and report no
new evidence to make scope repair eligible. No commercial status changes.
"""
import argparse
import collections
import json
from pathlib import Path
import investigation as inv
from goal4_read_funnel_replay import match_cohort, frame_key


def replay(p):
    b=json.loads((p/'public-research-state.json').read_text())['investigations']
    rows=json.loads((p/'investigations.json').read_text())
    matched,_=match_cohort(b,rows)
    idx=collections.defaultdict(dict)
    def index(frame,raws,source):
        if not isinstance(frame,dict) or not isinstance(raws,list):return
        frame=frame_key({k:frame.get(k) for k in ('business','customer','job','reached_by','biggest_doubt')})
        for x in raws:
            old=inv.tidy_searches([x],set(),1)
            if not old:continue
            q=old[0]
            ident=(q['kind'],q['phrase'],q['to_learn'],q.get('decision_target'))
            idx[frame,ident][json.dumps(x,sort_keys=True,ensure_ascii=False)]=source
    for name,ds in b['dossiers'].items():
        for i,d in enumerate(ds):
            index(d.get('frame'),(d.get('model') or {}).get('next_searches'),f'{name} dossier {i}')
            for c in d.get('corrections',[]):
                index(d.get('frame'),(c.get('model') or {}).get('next_searches'),f'{name} dossier {i} correction')
    for line,raw in enumerate((p/'calls.jsonl').open(),1):
        try:
            c=json.loads(raw);out=json.loads(c['content']);inp=c['input']
            if not isinstance(out,dict):continue
            fr=out if 'job' in out and 'customer' in out else inp.get('business')
            for key in ('searches','next_searches'):index(fr,out.get(key),f'call {line}')
        except (ValueError,TypeError,KeyError,AttributeError):continue
    counts=collections.Counter()
    examples=[]
    for name,ds in matched.items():
        for d in ds:
            for r in d.get('rounds',[]):
                status=(r.get('source_pipeline') or {}).get('status')
                for q in r.get('searches',[]):
                    counts['round_requests']+=1
                    if q.get('decision_target') or q.get('kind')!='web':continue
                    counts['ordinary_web_requests']+=1
                    ident=(q['kind'],q['phrase'],q['to_learn'],q.get('decision_target'))
                    found=idx.get((frame_key(d['frame']),ident),{})
                    if len(found)!=1:
                        counts['unmatched' if not found else 'ambiguous']+=1;continue
                    counts['exact_unique_question_origins']+=1
                    raw,source=next(iter(found.items()));source_row=inv.search_row(json.loads(raw))
                    words=inv.search_words(source_row);full=' '.join(words)
                    if 5<len(words)<=12 and len(full)<=80:
                        counts['shortened_within_adapter_limit']+=1
                        counts['shortened_round_'+str(status)]+=1
                        if status in ('NO_RELEVANT_EVIDENCE','NO_SOURCE_RESULTS'):
                            examples.append({'candidate':name,'old_phrase':q['phrase'],'full_phrase':full,
                                             'origin':source,'round_status':status})
    pending=[];selected=[]
    for name,ds in b['dossiers'].items():
        c=dict(b['candidates'][name],name=name)
        valid=inv.compatible_dossiers(c,ds)
        for q in inv.truncated_query_repairs(valid):
            pending.append({'candidate':name,'verdict':valid[-1]['verdict'],'query':q})
        q=inv.prior_decision_query(c,valid)
        if q and q.get('query_scope_repair') and inv.priced(c,ds):
            selected.append({'candidate':name,'verdict':valid[-1]['verdict'],'query':q})
    return {'matched_paid_investigations':len(rows),'matched_candidates':len(matched),'counts':counts,
            'failed_round_scope_losses':examples,'still_requested_exact_recovery_questions':pending,
            'one_recovery_selected_per_candidate':selected,
            'authority':'READ_ONLY_SCHEDULER_REPLAY_NOT_FILTERING_OR_QUALIFICATION',
            'limitations':'Round outcome is not individual-query causality. Broader retrieval and subsequent admission remain untested; no source/model calls or savings/qualification claim.'}


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('receipts',type=Path)
    print(json.dumps(replay(a.parse_args().receipts),indent=2))
