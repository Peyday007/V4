"""Bounded, no-key public discovery. Search results are untrusted leads only.
No commercial finding is admitted here. Network errors are explicit outcomes."""
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs, urljoin, urlencode, urldefrag
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_BYTES=600000
MAX_RESULTS=12

def public_url(url,*,resolve=False):
    if not isinstance(url,str) or len(url)>2048:return False
    try:
        u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.port not in (None,443):return False
        host=u.hostname.rstrip('.').lower()
        if '.' not in host or host.endswith(('.local','.internal','.localhost','.test','.invalid','.onion')):return False
        try:
            ipaddress.ip_address(host)
            return False # reject literal IPs entirely
        except ValueError:pass
        if resolve:
            addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):return False
        return True
    except (ValueError,OSError):return False

class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not public_url(newurl,resolve=True):raise ValueError('nonpublic redirect forbidden')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url,timeout=12):
    if not public_url(url,resolve=True):raise ValueError('public HTTPS URL required')
    with build_opener(Redirect()).open(Request(url,headers={'User-Agent':'V4 GB2 public research','Accept':'text/html,application/rss+xml,application/xml,text/plain'}),timeout=timeout) as r:
        if not public_url(r.geturl(),resolve=True):raise ValueError('nonpublic final URL')
        raw=r.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('search page exceeds bounded bytes')
    return raw

class DuckLinks(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.href=None;self.parts=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='a' and 'result__a' in attrs.get('class','').split():
            self.href=attrs.get('href');self.parts=[]
    def handle_data(self,data):
        if self.href:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.href:
            href=urljoin('https://html.duckduckgo.com',self.href)
            u=urlsplit(href)
            if u.hostname and u.hostname.endswith('duckduckgo.com'):
                href=parse_qs(u.query).get('uddg',[''])[0]
            self.links.append({'url':href,'title':' '.join(' '.join(self.parts).split())})
            self.href=None

def parse_duck(raw):
    p=DuckLinks();p.feed(raw.decode('utf8','replace'));return p.links[:MAX_RESULTS]

def parse_rss(raw):
    doc=ET.fromstring(raw)
    return [{'url':i.findtext('link',''),'title':i.findtext('title','')} for i in doc.findall('.//item')][:MAX_RESULTS]

def query_variants(model,facet,context=''):
    label=model.replace('_',' ')
    terms={'service_unit_economics':'pricing operator costs margin',
           'brokerage_spread':'broker fees customer price supplier cost',
           'cash_timing':'payout terms collection deposits payment timing',
           'market_demand':'paid orders completed sales bookings annual report',
           'fulfillment_capacity':'maximum orders capacity operating limits supplier',
           'acquisition':'customer acquisition paying buyers sales channel',
           'risk_and_obligations':'operator liability insurance obligations refund',
           'repeat_revenue':'recurring payments renewals conditions'}[facet]
    return [f'{context or label} {terms}',f'{label} {terms} official report',f'{label} {terms} operator provider terms']

def words(text):
    return {w.rstrip('s') for w in re.findall('[a-z]{3,}',str(text).lower()) if w not in {'what','does','with','from','official','report','commercial','operator','which','evidence','about'}}

def find_leads(query,known,*,fetcher=fetch,limit=2):
    # Independent adapters. A blocked search provider cannot poison or
    # permanently terminate a commercial hypothesis.
    q=urlencode({'q':query})
    providers=[('duckduckgo_html','https://html.duckduckgo.com/html/?'+q,parse_duck),
               ('bing_rss','https://www.bing.com/search?'+q+'&format=rss',parse_rss)]
    errors=[];candidates=[];seen=set(known);target=words(query)
    for provider,url,parse in providers:
        try:
            rows=parse(fetcher(url))
        except (OSError,ValueError,ET.ParseError) as exc:
            errors.append({'provider':provider,'error':str(exc)[:160]});continue
        for row in rows:
            url=urldefrag(row.get('url',''))[0]
            if not public_url(url):continue
            u=urlsplit(url);identity=(u.hostname.lower(),u.path.rstrip('/'),u.query)
            if identity in seen:continue
            overlap=len(target & words(row.get('title','')+' '+u.path))
            if overlap<2:continue
            seen.add(identity)
            candidates.append(dict(url=url,title=row.get('title','')[:240],provider=provider,overlap=overlap))
        if candidates:break
    candidates.sort(key=lambda x:(-x['overlap'],x['url']))
    return {'query':query,'leads':candidates[:limit],'provider_errors':errors,'authority':'UNVERIFIED_DISCOVERY_METADATA_ONLY'}
