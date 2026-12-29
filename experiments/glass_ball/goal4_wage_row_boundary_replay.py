"""Actual D9 question/receipt replay + retained official BLS excerpt.
Controlled source transport/extraction, NOT historical provider or model replay."""
import ast,collections,difflib,hashlib,html,importlib.util,json,re,sys,types
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

def sha(raw):return hashlib.sha256(raw).hexdigest()
def blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m;spec.loader.exec_module(m);return m
def deny(*a,**kw):raise AssertionError('unexpected network or real model')
def exact(path,names,env):
    raw=path.read_bytes()
    nodes=[n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name in names or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in n.targets)]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env);return env
def main():
    market,invpath,deps,ledger,excerpt=map(Path,sys.argv[1:])
    raw=ledger.read_bytes();assert sha(raw)=='d9ebcc1ef4d24c5ef0e6cfee286951bd803155d365cf4398ad7e4bdcd887c295'
    d=json.loads(raw);data=excerpt.read_bytes();assert sha(data)=='97e60326a15e4fe167bc25601c97c3565a63f91de6e54c55caa4615a5849fb43'
    e=json.loads(data);body='\n'.join(r['text'] for r in e['rows']).encode()
    web=types.ModuleType('public_discovery');web.fetch=deny;web.HTTPError=HTTPError;web.CLIENT='controlled';web.MAX_BYTES=1
    web.public_url=lambda u,**kw:urlsplit(u).scheme=='https' and bool(urlsplit(u).hostname)
    class IncompleteSearchResponse(ValueError):pass
    web.IncompleteSearchResponse=IncompleteSearchResponse;sys.modules['public_discovery']=web
    m=load(market,'current_market')
    u=load(deps/'unit_economics.py','unit_economics');c=load(deps/'commercial_screen.py','commercial_screen')
    ie=exact(invpath,{'combine_wage_leads','flat','locate','number','admit','relevant_text','runs','read_page','TOPICS','EXAMPLE'},
             dict(re=re,hashlib=hashlib,difflib=difflib,unit_economics=u,commercial_screen=c,READ='CONTROLLED_EXTRACTION'))
    grouping=ie.get('combine_wage_leads',lambda a:a)
    pairs=[];historic_reads=[];historic_claims=[]
    for name,ds in d['investigations']['dossiers'].items():
        for dossier in ds:
            historic_claims.extend(f for f in dossier.get('findings',[]) if f.get('source_kind')=='wage')
            for r in dossier.get('rounds',[]):
                qs=[q for q in r.get('searches',[]) if q.get('kind')=='wage']
                if qs:
                    assert len(qs)==1
                    pairs.append((name,qs[0]))
                    historic_reads.extend(p for p in r.get('pages',[]) if p.get('kind')=='wage')
    assert len(pairs)==133 and len(historic_reads)==62
    calls=[]
    def fetch(url,**kw):
        assert url==e['url'];calls.append(url);return body
    src=m.Sources(fetch=fetch,post=deny)
    all_rows={};request_rows=visible=accepted=single_accepted=0;groups=0;cross_cases=cross_accepted=ambiguous_cases=ambiguous_accepted=0
    historic_same_row_positive=set();historic_grouped_positive=set();same_body_hash=set()
    for _,q in pairs:
        hits=src.search(q)
        rows=[dict(h,id='p'+str(i)) for i,h in enumerate(hits)]
        for row in rows:all_rows[sha(row['text'].encode())]=row
        pool=grouping(rows)
        assert rows==[dict(h,id='p'+str(i)) for i,h in enumerate(hits)]
        # Project exact examine URL dedup on all available wage options.
        chosen=list({p['url']:p for p in reversed(pool)}.values())
        if not rows:continue
        assert len(chosen)==1
        page=chosen[0]; groups+=len(rows)>1
        request_rows+=len(rows)
        def finding(row,quote=None,low=None,high=None):
            a,b=sorted(map(float,re.search(r'median \$([\d.]+), mean \$([\d.]+)',row['text']).groups()))
            return dict(what=row['title'],quote=quote or row['text'],low=a if low is None else low,high=b if high is None else high,unit='dollars per hour',scope='United States',basis='observed')
        prompts=[]
        wanted=[finding(row) for row in rows]
        def extract(step,model,packet,n):
            prompts.append(packet)
            return dict(findings=wanted if 'refused_quotes' not in packet else [])
        note,got,refused=ie['read_page'](extract,src,deny,page,{},[q['phrase']])
        assert note.get('sha256')==sha(page['text'].encode()) and prompts
        visible+=sum(row['text'] in prompts[0]['page']['text'] for row in rows)
        accepted+=len(got)
        for row,f in zip(rows,wanted):
            one,_=ie['admit']([f],row,row['text']); assert len(one)==1
            single_accepted+=len(one)
        # Real historic quotes whose exact source row is reproduced by the
        # retained excerpt. Count only quote+number matches in one row;
        # no inference about the historical raw table or other claims.
        for f in historic_claims:
            if not isinstance(f.get('quote'),str) or f.get('low') is None or f.get('high') is None:continue
            matching=[row for row in rows if ie['flat'](f['quote']).lower() in ie['flat'](row['text']).lower()]
            if len(matching)!=1:continue
            single,_=ie['admit']([f],matching[0],matching[0]['text'])
            if not single:continue
            key=single[0]['id'];historic_same_row_positive.add(key)
            out,_=ie['admit']([f],page,page['text'])
            if out and out[0]['id']==key:historic_grouped_positive.add(key)
        if len(rows)>1 and len(pool)==1:
            assert len(rows)==2
            a,b=rows
            av=set(map(float,re.search(r'median \$([\d.]+), mean \$([\d.]+)',a['text']).groups()))
            bv=set(map(float,re.search(r'median \$([\d.]+), mean \$([\d.]+)',b['text']).groups()))
            if av-bv and bv-av:
                lo,hi=sorted((min(av-bv),min(bv-av)))
                cross=finding(a,ie['flat'](a['text']+' '+b['text']),lo,hi)
                cross_cases+=1
                kept,_=ie['admit']([cross],page,page['text']);cross_accepted+=bool(kept)
                # Unrelated sources with a multiline body must retain the
                # existing general quote path; only grouped official wages
                # get row-local semantics. These are controlled negatives.
                for unrelated in (dict(page,kind='guide'),dict(page,url='https://example.test/table')):
                    ungrouped,_=ie['admit']([cross],unrelated,unrelated['text'])
                    assert ungrouped
            ambiguous=dict(what='ambiguous occupation',quote="This is pay before the employer's payroll taxes and insurance.",low=None,high=None,basis='observed')
            ambiguous_cases+=1
            kept,_=ie['admit']([ambiguous],page,page['text']);ambiguous_accepted+=bool(kept)
    same_body_hash={p['sha256'] for p in historic_reads if p.get('sha256') in all_rows}
    result=dict(ledger=sha(raw),excerpt=sha(data),marketBlob=blob(market.read_bytes()),investigationBlob=blob(invpath.read_bytes()),rawRequests=len(pairs),
                historicWageReads=len(historic_reads),historicWageFindingOccurrences=len(historic_claims),historicUniqueReadBodyHashMatches=len(same_body_hash),
                historicExactQuoteIds=len(historic_same_row_positive),historicExactQuoteIdsRetained=len(historic_grouped_positive),
                controlledTransportFetches=len(calls),multiRowQuestionOccurrences=groups,returnedRows=request_rows,visibleRows=visible,admittedExactRows=accepted,
                singleRowAdmitted=single_accepted,crossRowControls=cross_cases,crossRowErroneousAdmissions=cross_accepted,
                ambiguousControls=ambiguous_cases,ambiguousErroneousAdmissions=ambiguous_accepted,
                authority='CONTROLLED_PROJECTION_NO_MODEL_COMMERCIAL_QUALIFICATION_OR_ACTUAL_PROVIDER_TIMING')
    print(json.dumps(result,indent=2),flush=True)
    assert request_rows==visible==accepted==single_accepted and len(historic_grouped_positive)==len(historic_same_row_positive)
    assert cross_cases>0 and ambiguous_cases>0 and cross_accepted==ambiguous_accepted==0
    assert len(calls)==1
if __name__=='__main__':main()
