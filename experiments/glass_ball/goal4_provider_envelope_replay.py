"""Exact recorded questions, controlled HTTP bodies; not recovered original adapter receipts."""
import hashlib, json, re, sys, importlib, xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
base, ledger, mode = sys.argv[1:]
sys.path.insert(0, base)
import public_discovery as web
import market_sources as market
data=Path(ledger).read_bytes()
assert hashlib.sha256(data).hexdigest()=='15ff80689f0a48d0ca308267adb5d06874be0edf7ae668acf439477bb6fdacc9'
d=json.loads(data)
filings=[]; rss=[]
for name,ds in d['investigations']['dossiers'].items():
    for dos in ds:
        for rd in dos.get('rounds',[]):
            qs=rd.get('searches',[])
            for q in qs:
                if q['kind']=='filing':
                    leads=[p for p in rd.get('pages',[]) if p.get('kind')=='filing' and p.get('url') and p.get('sha256') and not p.get('unread')] if sum(x['kind']=='filing' for x in qs)==1 else []
                    filings.append((name,q,leads))
                if q['kind']=='web' and len(qs)==1 and (rd.get('source_pipeline') or {}).get('status')=='NO_SOURCE_RESULTS':
                    rss.append((name,q,[]))
assert len(filings)==62 and len(rss)==11
def filing_body(leads, **extra):
    hits=[]
    for p in leads:
        cik,accession,filename=urlsplit(p['url']).path.split('/')[-3:]
        adsh=accession[:10]+'-'+accession[10:12]+'-'+accession[12:]
        title=p['title']; form=re.search(r' (10-K|S-1) (\d{4}-\d\d-\d\d)$',title)
        assert form
        hits.append({'_id':adsh+':'+filename,'_source':{'ciks':[cik],'display_names':[title[:form.start()]],'form':form[1],'file_date':form[2]}})
    return json.dumps({'hits':{'hits':hits,'total':{'value':len(hits),'relation':'eq'}},**extra}).encode()
def source(fetch,index=lambda p:[]):
    return market.Sources(index=SimpleNamespace(search=index),fetch=fetch)
def cohort(rows,kind):
    report=[]
    for name,q,leads in rows:
        calls=[]
        bad= b'{"error":"controlled provider unavailable"}' if kind=='filing' else b'<html><body>controlled challenge</body></html>'
        good=filing_body(leads) if kind=='filing' else b'<rss version="2.0"><channel><title>Controlled empty</title></channel></rss>'
        def fetch(url,*a,**kw):
            calls.append(url);assert url.startswith('https://efts.sec.gov/') if kind=='filing' else url.startswith('https://www.bing.com/')
            return bad if len(calls)==1 else good
        index=[];s=source(fetch,lambda p:index.append(p) or [])
        result=s.search_preflight(q); s.search(q)
        observed=s.record_search_observation(q) if kind=='filing' else s.web_search_observation(q)
        report.append(dict(candidate=name,queryHash=hashlib.sha256(q['phrase'].encode()).hexdigest(),historicLeadCount=len(leads),calls=len(calls),indexCalls=len(index),returnedURLs=[x['url'] for x in result],status=observed['status']))
    return report
fr=cohort(filings,'filing');wr=cohort(rss,'web')
result=dict(filingQueries=len(fr),webQueries=len(wr),filingCalls=sum(x['calls'] for x in fr),webCalls=sum(x['calls'] for x in wr),filingRecoveredURLs=sum(len(x['returnedURLs']) for x in fr),historicFilingURLs=sum(x['historicLeadCount'] for x in fr),filingComplete=sum(x['status']=='COMPLETE' for x in fr),webComplete=sum(x['status']=='COMPLETE' for x in wr),cases=fr+wr)
print(json.dumps(result,sort_keys=True,indent=2),flush=True)
assert all(x['calls']==2 and x['status']=='COMPLETE' for x in fr+wr)
assert all(x['indexCalls']==1 for x in wr)
assert all(set(x['returnedURLs'])=={p['url'] for p in f[2]} for x,f in zip(fr,filings))
q=filings[0][1]; leads=next(f[2] for f in filings if len(f[2])>1); good=filing_body(leads)
# Valid empty caches once; malformed responses never become a complete negative.
for bad in (b'{}',b'{"hits":{}}',b'{"hits":{"hits":null}}',b'{"hits":{"hits":[null]}}',b'{"hits":{"hits":[],"total":{"value":2}}}',b'{"hits":{"hits":[]},"timed_out":true}',b'{"hits":{"hits":[]},"_shards":{"failed":1}}'):
    calls=[]; s=source(lambda *a,**kw:calls.append(1) or bad)
    assert s.search_preflight(q)==[] and s.search(q)==[] and len(calls)==2
    assert s.record_search_observation(q)['status']=='INCOMPLETE'
calls=[];s=source(lambda *a,**kw:calls.append(1) or filing_body([]))
assert s.search_preflight(q)==[] and s.search(q)==[] and len(calls)==1
assert s.record_search_observation(q)['status']=='COMPLETE'
# Partial genuine known URL rows cannot disappear because another shard failed.
partial=filing_body(leads,timed_out=True)
calls=[];s=source(lambda *a,**kw:calls.append(1) or partial)
r=s.search_preflight(q); assert {x['url'] for x in r}=={x['url'] for x in leads}
assert s.record_search_observation(q)['status']=='INCOMPLETE' and len(calls)==2
calls=[];s=source(lambda *a,**kw: partial if not calls.append(1) and len(calls)==1 else good)
r=s.search_preflight(q); assert {x['url'] for x in r}=={x['url'] for x in leads}
assert s.record_search_observation(q)['status']=='COMPLETE' and len(calls)==2
# Direct discovery shares parser and keeps partial leads, and explicitly reports error.
def direct_fetch(url):
    return partial if 'efts.sec.gov' in url else b'<rss><channel/></rss>'
direct=web.find_leads('environmental compliance costs',[],fetcher=direct_fetch,filings=['"environmental compliance costs"'],limit=5)
assert {x['url'] for x in direct['leads']}=={x['url'] for x in leads}
assert any(x['provider']=='sec_full_text' for x in direct['provider_errors'])
q=rss[0][1]; calls=[];s=source(lambda *a,**kw:calls.append(1) or b'<rss><channel/></rss>')
assert s.search_preflight(q)==[] and s.search(q)==[] and len(calls)==1
for bad in (b'<html><body>challenge</body></html>',b'<rss/>',b'<error/>'):
    calls=[];s=source(lambda *a,**kw:calls.append(1) or bad)
    assert s.search_preflight(q)==[] and s.search(q)==[] and len(calls)==2
    assert s.web_search_observation(q)['status']=='INCOMPLETE'
# A malformed item cannot erase valid sibling leads.
mixed=json.loads(good);mixed['hits']['hits'].append(None)
try:web.parse_filings(json.dumps(mixed).encode())
except web.IncompleteSearchResponse as exc:assert {x['url'] for x in exc.leads}=={x['url'] for x in leads}
else:raise AssertionError('partial malformed hit certified complete')
# An existing alternate term can still repair an incomplete first filing response.
directcalls=[]
def fallback_fetch(url):
    if 'efts.sec.gov' not in url:return b'<rss><channel/></rss>'
    directcalls.append(url)
    return partial if len(directcalls)==1 else good
direct=web.find_leads('environmental compliance costs',[],fetcher=fallback_fetch,filings=['"environmental compliance costs"','"compliance costs"'],limit=5)
assert len(directcalls)==2 and {x['url'] for x in direct['leads']}=={x['url'] for x in leads}
print('CONTROL PASS: valid empty, malformed, incomplete, partial recall, bounded retry, direct discovery')
