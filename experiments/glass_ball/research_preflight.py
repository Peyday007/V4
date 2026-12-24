"""CPU-only preparation. Search results and raw pages are untrusted leads,
never claims, qualification receipts, or paid-model tasks. Reuse the exact
ledger and retrieval functions that the GPU session uses."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import investigation as inv
import market_sources


def fingerprint(ledger):
    return hashlib.sha256(json.dumps(ledger, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def prepare_plan(state, facts=None):
    book=state.get('investigations', {})
    candidates=[]
    facts=facts or {}
    for name,candidate in book.get('candidates',{}).items():
        prior=book.get('dossiers',{}).get(name,[])
        valid=inv.compatible_dossiers(candidate,prior)
        if not inv.priced(candidate,prior):
            continue
        latest=valid[-1] if valid else {}
        verdict=latest.get('verdict')
        decisive=inv.prior_decision_query(dict(candidate,name=name),valid)
        if (verdict in ('ABANDONED','READY_TO_COMPARE') or verdict=='PARKED' and not decisive) and inv.current(valid):
            continue
        if latest and len(inv.current(valid)) >= (3 if (latest.get('result') or {}).get('middle',0) and (latest['result']['middle'] or 0)>0 else 2) and not (decisive or inv.useful_continuation(valid)):
            continue
        done=inv.completed_search_keys(prior)
        opened={p.get('url') for d in prior for r in d.get('rounds',[]) for p in r.get('pages',[])}
        # Do not claim old incompatible economic verdicts; retain exact source quotes.
        found={f['id']:inv.brief(f) for d in prior for f in d.get('findings',[]) if isinstance(f,dict) and f.get('id') and f.get('quote')}
        model=latest.get('model') or {}
        q=[decisive] if decisive else inv.tidy_searches(model.get('next_searches'),set(done),5)
        price=candidate.get('price_page')
        anchor=price if price and price not in opened and not decisive else None
        if not q and not anchor and not found:
            continue
        r=inv.without_unknown_costs(dict(latest.get('result') or {}))
        candidates.append({'name':name,'verdict':verdict or 'UNINVESTIGATED','frame':latest.get('frame'),
                           'price_page':anchor,'price_page_title':candidate.get('price_page_title'),
                           'price_catalogue_lead':facts.get(price),'source_recovery_due':inv.source_recovery_due(valid),'retained_findings':list(found.values()),
                           'decisive_gap':decisive['to_learn'] if decisive else model.get('decisive_gap'),'queries':q,
                           'stored_economics_for_scheduling_only':{k:r.get(k) for k in ('middle','worst','unknown','assumed','turns_on')}})
    # Evidence-rich candidates first; a lower-end supported contribution and
    # the existence of a question matter, not an optimistic uncosted ceiling.
    def priority(c):
        r=c['stored_economics_for_scheduling_only']
        return (not c.get('source_recovery_due'),not bool(r['worst'] is not None and r['worst']>0 and not r['unknown']),
                not any(q.get('decision_target') for q in c['queries']),
                not bool(r['middle'] is not None and r['middle']>0 and not r['unknown']),
                not bool(c['queries']),-min(len(c['retained_findings']),20),c['name'])
    candidates.sort(key=priority)
    queries={}
    # Round-robin across candidates so one uncertain candidate does not consume
    # all of the bounded source collection budget.
    for i in range(max((len(c['queries']) for c in candidates),default=0)):
        for c in candidates:
            if i>=len(c['queries']):continue
            q=c['queries'][i]; key=(q['kind'],q['phrase'].lower())
            row=queries.setdefault(key,dict(q,candidates=[]))
            if c['name'] not in row['candidates']:row['candidates'].append(c['name'])
    return {'protocol':'gb2_cpu_preflight_v1','ledger_fingerprint':fingerprint(state),
            'candidates':candidates,'queries':list(queries.values()),'query_count':len(queries),
            'prepared_candidate_count':0,'authority':'RETAINED_QUOTES_AND_UNTRUSTED_PUBLIC_LEADS_NOT_QUALIFICATION'}


def collect(plan,sources,parse,max_queries=36,pages_per_query=3,max_anchors=12):
    selected=plan['queries'][:max_queries]
    rows=[];pages={};candidate_pages={};failures=[]
    def find(q):
        try:return q,sources.search(q),None
        except (OSError,ValueError,TypeError,KeyError) as e:return q,[],str(e)[:180]
    with ThreadPoolExecutor(6) as pool:
        for q,hits,error in pool.map(find,selected):
            if error:failures.append({'query':q['phrase'],'error':error})
            # Preserve all lead choices for the model, fetch a small bounded
            # subset now. Model may still choose another page later.
            rows.append({'kind':q['kind'],'phrase':q['phrase'],'hits':hits})
            for h in inv.ranked_pages(hits,[q],sources)[:pages_per_query]:
                url=h.get('url')
                if not url:continue
                p=pages.setdefault((h.get('kind'),url),{'page':h,'candidates':set()})
                p['candidates'].update(q['candidates'])
        for c in [c for c in plan['candidates'] if c.get('price_page')][:max_anchors]:
            h={'kind':'guide','url':c['price_page'],'title':c.get('price_page_title') or ''}
            pages.setdefault(('guide',h['url']),{'page':h,'candidates':set()})['candidates'].add(c['name'])
        def read(row):
            h=row['page']
            try:
                body=sources.read(h,parse)
                if not isinstance(body,str) or not body.strip():raise ValueError('empty source body')
                return row,body,None
            except (OSError,ValueError,TypeError,KeyError) as e:return row,None,str(e)[:180]
        saved=[]
        for row,body,error in pool.map(read,pages.values()):
            h=row['page']
            if error:
                failures.append({'url':h.get('url'),'error':error});continue
            saved.append({'kind':h['kind'],'url':h['url'],'text':body,'text_sha256':hashlib.sha256(body.encode()).hexdigest(),'retrieved_at':inv.now()})
            for name in row['candidates']:candidate_pages.setdefault(name,set()).add(h['url'])
    return dict(plan,search_cache=rows,pages=saved,
                candidate_pages={name:sorted(urls) for name,urls in candidate_pages.items()},
                prepared_candidate_count=len(candidate_pages),attempted_queries=len(rows),
                retrieval_errors=failures+list(getattr(sources,'errors',[])),
                authority='UNTRUSTED_PREPARED_SOURCE_TEXT_REQUIRES_EXACT_QUOTE_AND_SCOPE_ADMISSION')


def parse_page(markup):
    import runtime
    parser=runtime.Text();parser.feed(markup)
    everything=' '.join(' '.join(parser.parts).split());body=parser.full()
    return body if len(body)*4>len(everything) else everything


def main():
    import gpu_session
    p=argparse.ArgumentParser()
    p.add_argument('--state',type=Path,default=gpu_session.LEDGER)
    p.add_argument('--prior');p.add_argument('--output',type=Path,required=True)
    p.add_argument('--fetch',action='store_true');p.add_argument('--max-queries',type=int,default=36)
    p.add_argument('--min-prepared',type=int,default=0)
    args=p.parse_args()
    state,_=gpu_session.starting_ledger(json.loads(args.state.read_text()),args.prior)
    plan=prepare_plan(state,market_sources.catalogue())
    result=collect(plan,market_sources.Sources(),parse_page,max_queries=min(80,max(1,args.max_queries))) if args.fetch else plan
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result.get(k) for k in ('query_count','prepared_candidate_count','attempted_queries','authority')}))
    if result['prepared_candidate_count']<args.min_prepared:
        raise SystemExit('insufficient independently retrieved source packets; do not rent the GPU')

if __name__=='__main__':main()
