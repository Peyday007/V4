"""Actual D9 wage-question/known-finding projection; no live model or network."""
import ast,collections,hashlib,importlib.util,json,re,sys,types
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def deny(*a,**kw):raise AssertionError('unexpected network/model')
def exact_pool(path):
    tree=ast.parse(path.read_bytes())
    helper_names={'flat','inline_lead_duplicate','combine_wage_leads'}
    helpers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in helper_names]
    loops=[n for n in ast.walk(tree) if isinstance(n,ast.For) and isinstance(n.target,ast.Name) and n.target.id=='n'
           and any(isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='before_wage_grouping' for y in x.targets) for x in n.body)]
    assert len(loops)==1
    b=loops[0].body
    start=next(i for i,x in enumerate(b) if isinstance(x,ast.Assign) and any(isinstance(y,ast.Tuple) and any(isinstance(z,ast.Name) and z.id=='pool' for z in y.elts) for y in x.targets))
    stop=next(i for i,x in enumerate(b) if isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='before_wage_grouping' for y in x.targets))
    return compile(ast.Module(body=helpers,type_ignores=[]),str(path),'exec'),compile(ast.Module(body=b[start:stop],type_ignores=[]),str(path),'exec')
def project(codes,queries,hit_lists,findings,opened,candidate,focus=False):
    qiter=iter(hit_lists)
    class Src:
        def search(self,q):return next(qiter)
    env=dict(re=re,hashlib=hashlib,searches=queries,findings=findings,opened=opened,candidate=candidate,
             focused_recheck=focus,sources=Src(),workers=map,row={'source_queries':[]})
    exec(codes[0],env);exec(codes[1],env)
    return env['pool'],env['row'],env['combine_wage_leads'](env['pool'])
def main():
    market,inv,ledger,excerpt=map(Path,sys.argv[1:])
    lr=ledger.read_bytes();er=excerpt.read_bytes()
    assert sha(lr)=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    assert sha(er)=='97e60326a15e4fe167bc25601c97c3565a63f91de6e54c55caa4615a5849fb43'
    d=json.loads(lr);e=json.loads(er);body='\n'.join(r['text'] for r in e['rows']).encode()
    web=types.ModuleType('public_discovery');web.fetch=deny;web.HTTPError=HTTPError;web.CLIENT='controlled';web.MAX_BYTES=1
    web.public_url=lambda u,**kw:urlsplit(u).scheme=='https' and bool(urlsplit(u).hostname)
    web.IncompleteSearchResponse=type('IncompleteSearchResponse',(ValueError,),{})
    sys.modules['public_discovery']=web
    spec=importlib.util.spec_from_file_location('current_market',market);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    calls=[]
    def fetch(url,**kw):
        assert url==e['url'];calls.append(url);return body
    src=m.Sources(fetch=fetch,post=deny)
    codes=exact_pool(inv)
    # Same dossier's findings are only added when an actual round records
    # its new_finding_ids; older ambiguous dossiers enter history at end.
    cases=[]; counts=collections.Counter(); observed_examples=[]
    for name,ds in d['investigations']['dossiers'].items():
        prior={};opened=set();prior_hashes=set()
        for dossier in ds:
            final={f['id']:f for f in dossier.get('findings',[])}
            for r in dossier.get('rounds',[]):
                qs=[q for q in r.get('searches',[]) if q.get('kind')=='wage']
                if qs:
                    assert len(qs)==1
                    hits=[src.search(q) for q in qs]
                    pool,row,group=project(codes,qs,hits,prior,opened,dossier.get('candidate',{}))
                    counts['actualRequests']+=1
                    ids=lambda rows:{(h['url'],h['kind'],h['text']) for h in rows}
                    # One retained official inline body per exact identity.
                    before=ids(hits[0]);after=ids(pool)
                    counts['returnedRows']+=len(before);counts['retainedRows']+=len(after)
                    counts['nonemptyGroupedQuestions']+=bool(group)
                    counts['retainedGroupedBodies']+=sum(any(t in g.get('text','') for g in group) for _,_,t in after)
                    counts['historicalAnchorRows']+=sum(u==dossier.get('candidate',{}).get('price_page') for u,k,t in before)
                    for h in hits[0]:
                        known=[f for f in prior.values() if f.get('quote') and f['quote'] in ' '.join(h['text'].split())]
                        if not known:continue
                        counts['historicQuoteOverlapRows']+=1
                        was_read=(h['url'],sha(h['text'].encode())) in prior_hashes
                        counts['overlapWithEarlierExactPageHash' if was_read else 'overlapWithoutEarlierExactPageHash']+=1
                        kept=(h['url'],h['kind'],h['text']) in after
                        counts['knownQuoteRowsRetained']+=kept
                        if len(observed_examples)<6 and not was_read:
                            observed_examples.append(dict(candidate=name,query=qs[0]['phrase'],rowTitle=h['title'],rowSha256=sha(h['text'].encode()),knownFindingIds=[f['id'] for f in known],retained=kept))
                    if hits[0]:cases.append((qs[0],hits[0][0]))
                for p in r.get('pages',[]):
                    if not (p.get('unread') or p.get('extraction_error')):
                        opened.add(p['url'])
                        if p.get('sha256'):prior_hashes.add((p['url'],p['sha256']))
                for i in r.get('source_pipeline',{}).get('new_finding_ids',[]):
                    if i in final:prior[i]=final[i]
            prior.update(final)
    assert counts['actualRequests']==133 and counts['returnedRows']==159
    assert counts['historicQuoteOverlapRows']>0 and cases
    # Controlled exact repeats and known-quote-bearing changed facts. Reuse
    # actual queries and recorded official row text; appended content/other
    # roles and URLs are deliberately fabricated diagnostics, never evidence.
    controls=collections.Counter()
    for q,h in cases:
        q2=dict(q,phrase=q['phrase']+' alternate decision question')
        old={'id':'CONTROLLED','quote':h['text'].split(';')[0],'url':h['url'],'source_kind':h['kind']}
        changed=dict(h,text=h['text']+' CONTROLLED different term.',snippet=h['snippet']+' CONTROLLED different term.')
        other=dict(h,url='https://example.test/controlled-other-record')
        different=dict(h,kind='contract',title='CONTROLLED other kind')
        metadata=dict(h,title=h['title']+' CONTROLLED other scope')
        for focus in (False,True):
            pool,row,group=project(codes,[q,q2],[[h,changed,other,different,metadata],[h]],{'CONTROLLED':old},{h['url']},{},focus)
            out=[{k:v for k,v in p.items() if k!='id'} for p in pool]
            controls['cases']+=1
            controls['exactDuplicateCollapsed']+=out.count(h)==1
            controls['allDistinctRetained']+=all(x in out for x in (changed,other,different,metadata))
            controls['allDistinctGroupedSafe']+=any(changed['text'] in g.get('text','') for g in group)
            # no old known quote: duplicate should not inflate contender pool.
            p2,_,_=project(codes,[q,q2],[[h],[h]],{},set(),{},focus)
            controls['repeatCollapsedWithoutQuote']+=len(p2)==1
    result=dict(ledger=sha(lr),excerpt=sha(er),investigationBlob=blob(inv.read_bytes()),marketBlob=blob(market.read_bytes()),
                counts=dict(counts),examples=observed_examples,controls=dict(controls),controlledTransportFetches=len(calls),
                authority='ACTUAL_QUESTION_HISTORY_AND_RETAINED_OFFICIAL_EXCERPT_PROJECTION_NOT_HISTORIC_PROVIDER_OR_MODEL_REPLAY')
    print(json.dumps(result,indent=2),flush=True)
    assert counts['historicalAnchorRows']==0
    assert counts['returnedRows']==counts['retainedRows']==counts['retainedGroupedBodies']
    assert counts['historicQuoteOverlapRows']==counts['knownQuoteRowsRetained']
    assert controls['cases']==controls['exactDuplicateCollapsed']==controls['allDistinctRetained']==controls['allDistinctGroupedSafe']==controls['repeatCollapsedWithoutQuote']
    assert len(calls)==1
if __name__=='__main__':main()
