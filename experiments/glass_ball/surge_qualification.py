"""Bounded parallel GB2 qualification. Independent on-disk ledgers avoid concurrent mutation.
Expected answers never enter model input. Every candidate receives identical fixtures.
"""
import argparse,concurrent.futures,json,re,time
from pathlib import Path
from types import SimpleNamespace
import runtime

def patterns_match(patterns,text):
    return all(re.search(p,text,re.I) for p in patterns)

def continuity_followup(args):
    # A rejected source is not a failed research capability. Preserve the
    # original accepted question and try up to three distinct discovered sources.
    original=runtime.state_at(args.state)
    seed_cycle=next(x for x in reversed(original['cycles']) if x.get('next_question'))
    question=seed_cycle['next_question'];origin=seed_cycle.get('next_question_origin')
    seed=seed_cycle.get('source_url')
    if not seed or origin!='model_review':raise ValueError('no model-generated original research question')
    attempts=[]
    for _ in range(3):
        before=runtime.state_at(args.state)
        args.url=None;args.question=question;args.discover_from=seed;args.deepen=True
        try:
            receipt=runtime.gb2(args)
        except (OSError,ValueError,RuntimeError) as exc:
            after=runtime.state_at(args.state)
            if any(after['claims'].get(k)!=v for k,v in before['claims'].items()) or after['cycles'][:len(before['cycles'])]!=before['cycles']:
                raise ValueError('continuity lost prior evidence') from exc
            attempts.append({'source':args.url,'error':str(exc)[:1200]})
            if not args.url or len(after['cycles'])==len(before['cycles']):break
            continue
        after=runtime.state_at(args.state);discovery=receipt.get('discovery_receipt') or {}
        preserved=all(after['claims'].get(k)==v for k,v in before['claims'].items()) and after['cycles'][:len(before['cycles'])]==before['cycles']
        new=[after['claims'][i] for i in receipt['money_knowledge_ids'] if i not in before['claims']]
        old_urls={v['url'] for v in before['claims'].values()}
        old_urls.update(c['source_url'] for c in before['cycles'] if c.get('source_url'))
        valid=bool(preserved and new and receipt.get('research_question')==question and discovery.get('seed_url')==seed and discovery.get('selected_url') not in old_urls and all(c['url']==discovery.get('selected_url') for c in new))
        return {'case':'autonomous-continuity','kind':'continuity','passed':valid,'previous_claims':len(original['claims']),'preserved':preserved,'question':question,'question_origin':origin,'discovery':discovery,'claims':new,'next_question':receipt.get('next_question'),'earlier_attempts':attempts}
    return {'case':'autonomous-continuity','kind':'continuity','passed':False,'question':question,'question_origin':origin,'earlier_attempts':attempts}

def run_positive_source(args, alternate_url, research):
    try:
        return research(args)
    except OSError as error:
        if not alternate_url or getattr(error, 'code', None) != 403:
            raise
        print(f'Qualification source returned 403: {args.url}; trying {alternate_url}', flush=True)
        args.url = alternate_url
        return research(args)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--directory',required=True);p.add_argument('--model',required=True);p.add_argument('--local-chat-url',required=True)
    p.add_argument('--cases',required=True);p.add_argument('--workers',type=int,choices=(1,2),default=2)
    a=p.parse_args();root=Path(a.directory);root.mkdir(parents=True,exist_ok=True)
    spec=json.loads(Path(a.cases).read_text());case_ids=[c['id'] for c in spec['positives']+spec['negatives']]
    if len(case_ids)!=len(set(case_ids)) or any(not re.fullmatch(r'[a-z0-9_-]+',i) for i in case_ids):raise ValueError('invalid or duplicate case id')
    if any((root/(i+'.json')).exists() for i in case_ids) or (root/'result.json').exists():raise ValueError('use a new test directory; never overwrite result history')
    def make_args(case):
        return SimpleNamespace(state=str(root/(case['id']+'.json')),model=a.model,local_chat_url=a.local_chat_url,inference_timeout=300,legacy_index=None,discover_from=None,deepen=False,url=case.get('url'),question=case.get('question'))
    def positive(case):
        start=time.monotonic();args=make_args(case)
        try:
            receipt=run_positive_source(args,case.get('alternate_url'),runtime.gb2);ledger=json.loads(Path(args.state).read_text())
            claims=[ledger['claims'][i] for i in receipt['money_knowledge_ids']]
            valid=any(patterns_match(case['quote_required'],c['quote']) and patterns_match(case['statement_required'],c['statement']) for c in claims)
            row={'case':case['id'],'kind':'positive','passed':valid,'claims':claims,'next_question':receipt.get('next_question'),'next_question_origin':receipt.get('next_question_origin'),'elapsed_seconds':round(time.monotonic()-start,1)}
        except Exception as e:row={'case':case['id'],'kind':'positive','passed':False,'error':str(e)[:5000],'elapsed_seconds':round(time.monotonic()-start,1)}
        print(json.dumps(row),flush=True);return row
    def negative(case):
        start=time.monotonic()
        try:
            args=make_args(case)
            if case.get('url'):
                text=runtime.retrieve(case['url'])
                if ' '.join(case['quote'].split()) not in ' '.join(text.split()):raise ValueError('negative control quote not present in actual source')
            result=runtime.review_money(args,case.get('question') or 'Does this source establish the proposed commercial relationship?',case.get('dimension') or 'commercial',case['quote'],case['statement'])
            row={'case':case['id'],'kind':'negative','passed':result.get('supported') is False,'review':result,'elapsed_seconds':round(time.monotonic()-start,1)}
        except Exception as e:row={'case':case['id'],'kind':'negative','passed':False,'error':str(e)[:5000],'elapsed_seconds':round(time.monotonic()-start,1)}
        print(json.dumps(row),flush=True);return row
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
        tasks=[pool.submit(positive,c) for c in spec['positives']]+[pool.submit(negative,c) for c in spec['negatives']]
        rows=[t.result() for t in tasks]
    seed=spec.get('continuity_seed')
    if seed:
        # One predetermined seed, no hand-supplied follow-up question or destination.
        # Seed ledger is already durable; independent process uses exact same state.
        case=next(c for c in spec['positives'] if c['id']==seed); args=make_args(case)
        args.url=None;args.question=None;args.deepen=True
        try:row=continuity_followup(args)
        except Exception as e:row={'case':'autonomous-continuity','kind':'continuity','passed':False,'selected_url':args.url,'error':str(e)[:5000]}
        print(json.dumps(row),flush=True);rows.append(row)
    result={'model':a.model,'elapsed_seconds':round(time.monotonic()-start,1),'workers':a.workers,'passed':all(r['passed'] for r in rows),'cases':rows}
    (root/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps({'summary':{k:v for k,v in result.items() if k!='cases'},'passed_cases':sum(r['passed'] for r in rows),'total_cases':len(rows)}),flush=True)
    return 0 if result['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
