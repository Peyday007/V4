"""Bounded, no-key public discovery. Search results are untrusted leads only.
No commercial finding is admitted here. Network errors are explicit outcomes."""
import ipaddress
import json
import os
import re
import socket
import time
import xml.etree.ElementTree as ET
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlencode, urldefrag
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_BYTES=600000
MAX_RESULTS=12
# Declares an automated reader, as SEC's fair-access policy asks. GB2_USER_AGENT lets the owner declare a name and contact.
CLIENT='Automated public filings research client research-client/1.0'
# A source page is read up to these sizes and cut there; an annual report is several megabytes of markup.
SOURCE_BYTES=3000000
FILING_BYTES=16000000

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

def fetch(url,timeout=12,source=False):
    if not public_url(url,resolve=True):raise ValueError('public HTTPS URL required')
    with build_opener(Redirect()).open(Request(url,headers={'User-Agent':os.environ.get('GB2_USER_AGENT') or CLIENT,'Accept':'text/html,application/rss+xml,application/xml,application/json,text/plain'}),timeout=timeout) as r:
        if not public_url(r.geturl(),resolve=True):raise ValueError('nonpublic final URL')
        limit=(FILING_BYTES if urlsplit(url).hostname=='www.sec.gov' else SOURCE_BYTES) if source else MAX_BYTES
        raw=r.read(limit+1)
    if source:return raw[:limit]
    if len(raw)>MAX_BYTES:raise ValueError('search page exceeds bounded bytes')
    return raw

def provider_xml(raw):
    # ElementTree reports an unknown declared encoding as LookupError.
    # Treat it like other malformed provider responses at the parser boundary.
    try:
        return ET.fromstring(raw)
    except LookupError as exc:
        raise ValueError('unsupported provider XML encoding') from exc

def rss_document(raw):
    doc=provider_xml(raw)
    # A syntactically valid challenge/error page is not a successful empty
    # RSS response. The adapters here request Bing's RSS 2.0 channel.
    if doc.tag != 'rss' or doc.find('channel') is None:
        raise ValueError('public search response missing RSS channel')
    return doc

def parse_rss(raw):
    doc=rss_document(raw)
    return [{'url':i.findtext('link',''),'title':i.findtext('title','')} for i in doc.findall('.//item')][:MAX_RESULTS]

# Domain anchors describe the real transaction, not an internal category label.
# They are search vocabulary only; they never assert a price, demand or profit.
# v3/v4: every earlier search asked DuckDuckGo first, which answers this client with a human-verification page that
# was read as "no results". Those receipts are not evidence that a market has no sources, so each search is owed again.
SEARCH_PROTOCOL='transaction-topic-v3'
HYPOTHESIS_SEARCH_PROTOCOL='market-language-v4'
TOPICS={
    'independent_service_delivery':('moving labor services',(('moving','mover','relocation'),('labor','helper','crew','service','job','booking'))),
    'prepaid_event_access':('paid event ticket sales venue rental',(('event','ticket','venue','festival'),)),
    'freight_brokerage':('freight broker loads shipping',(('freight','trucking','shipment','shipper'),)),
    'franchise_brokerage':('franchise brokers franchise sales',(('franchise',),)),
    'consignment_resale_intermediation':('consignment resale marketplace',(('consignment','consignor','resale','secondhand'),)),
    'equipment_rental_intermediation':('equipment rental marketplace',(('equipment','gear','tool'),('rental','rent','hire','lease'))),
    'laundry_pickup_fulfillment':('laundry pickup delivery service',(('laundry','laundering','wash'),)),
    'paid_tutoring_sessions':('paid tutoring lessons',(('tutor','tutoring','lesson'),)),
    'furniture_assembly_services':('furniture assembly service',(('furniture','IKEA'),('assembly','assemble','assembling'))),
    'digital_download_sales':('digital products downloads sales',(('digital','download'),)),
    'print_on_demand_merchandise':('print on demand merchandise',(('print','printing','printed'),('merchandise','shirt','apparel','demand'))),
    'owned_inventory_resale':('resale retail inventory',(('resale','reseller','retail'),('stock','inventory','goods','purchase'))),
    'last_mile_delivery_services':('last mile courier delivery',(('courier','delivery','deliveries','dispatch'),)),
    'recurring_residential_cleaning':('residential house cleaning services',(('cleaning','cleaners','housekeeping','maid'),)),
    'junk_removal_coordination':('junk removal hauling services',(('junk','waste','hauling'),('removal','collection','disposal','haul'))),
    'recurring_storage_space_rental':('self storage unit rental',(('storage',),('rent','rental','unit','space'))),
    'wholesale_product_distribution':('wholesale product distribution',(('wholesale','wholesaler','distribution','distributor'),)),
    'royalty_based_book_publishing':('book publishing author royalties',(('book','publishing','author'),)),
    'pet_care_booking':('pet sitting dog walking bookings',(('pet','dog','cat'),('sitting','walking','care','boarding'))),
    'venue_rental_coordination':('event venue rental bookings',(('venue','event','room','hall'),('rental','rent','booking','hire'))),
}
GENERIC={'commercial','independent','operator','platform','mechanism','service','services','business','niche','specialized','specialty','management','based','verification','access','customer','provider','buyer','supplier','aggregation','coordination','intermediation','transaction','delivery','licensing','transfer','certified','operating','specific','curated','temporary','high','level','on','demand'}

# Public sources describe actual markets, not hypothetical advantages. Use
# concrete market language and equivalent transaction vocabulary; never require
# an invented adjective such as "underutilized" or "guaranteed" in source text.
MARKET_ALIASES=(
    ('tool','tools','equipment','machinery','gear'),
    ('rent','rental','rentals','hire','lease','sharing'),
    ('repair','repairs','repairing','maintenance','servicing'),
    ('farm','farmer','farms','agriculture','agricultural','produce','harvest'),
    ('surplus','excess','unsold','overstock','spoilage','waste'),
    ('consignment','consignor','consignee','consign'),
    ('resale','resell','secondhand','clothing','apparel'),
    ('data','dataset','datasets'),
    ('licensing','license','licence','licenses','licensed'),
)
MARKET_STOP=GENERIC|{'the','and','for','with','from','into','use','such','role','verified','derived','including','complex','rare','anonymized','obsolete','guaranteed','timely','underutilized','rapid','localized','non','downtime','fees','fee','pricing','prices','cost','costs','payment','payments','terms','log','logs','operational','heavy','local','industrial'}

def hypothesized_market(hypothesis):
    text=hypothesis.get('test_terms')
    if not isinstance(text,str) or not re.fullmatch(r'[a-zA-Z][a-zA-Z -]{4,62}',text) or not 2<=len(text.split())<=5:return None
    terms=[w for w in re.findall(r'[a-z]{3,}',text.lower()) if w not in MARKET_STOP or w in {'licensing','delivery'}]
    if not terms:return None
    groups=[]
    for term in terms:
        aliases=next((g for g in MARKET_ALIASES if term in g),(term,))
        if aliases not in groups:groups.append(aliases)
    # A given hypothesis needs a sufficiently specific market, not a bare
    # "cost" or "business" query. Evidence qualification remains independent.
    if len(groups)<2:return None
    compact=' '.join(dict.fromkeys(terms[:4]))
    return compact,tuple(groups[:2])

def transaction_topic(model,hypothesis=None):
    if model in TOPICS:return TOPICS[model]
    # New models use the actual proposed value exchange rather than relying on
    # invented taxonomy names. No user-specific or private text enters queries.
    hyp=hypothesis or {}
    market=hypothesized_market(hyp)
    if market:return market
    value=str(hyp.get('value',''))[:140]
    name_words=[w for w in re.findall(r'[a-z]{3,}',model.lower()) if w not in GENERIC]
    value_words=[w for w in re.findall(r'[a-z]{3,}',value.lower()) if w not in GENERIC and w not in {'the','and','for','with','from','into','use','such','role','verified','derived','including','complex','rare','anonymized','obsolete'}]
    # Name tokens define identity. Value words supplement query vocabulary,
    # not evidence authority. Require two distinguishing tokens when possible.
    anchors=name_words[:3] or value_words[:3]
    groups=tuple((w,) for w in anchors[:2])
    phrase=' '.join(dict.fromkeys(name_words[:4]+value_words[:4])) or model.replace('_',' ')
    return phrase,groups

def matches_topic(text,groups):
    tokens=words(text)
    return bool(groups) and all(any(words(term) <= tokens and words(term) for term in group) for group in groups)

def reference_trivia(url):
    u=urlsplit(url);host=(u.hostname or '').lower();path=u.path.lower()
    return (host.startswith(('dictionary.','thesaurus.','en.wiktionary.')) or
            host in {'www.merriam-webster.com','www.dictionary.com','www.thefreedictionary.com'} or
            '/dictionary/' in path or '/thesaurus/' in path or '/math-vocabulary/' in path)

def lead_matches_scope(url,title,groups):
    return not reference_trivia(url) and matches_topic(str(title)+' '+urlsplit(url).path,groups)

def query_variants(model,facet,context='',hypothesis=None):
    topic,_=transaction_topic(model,hypothesis)
    # Three concise, distinct real-world evidence searches. Never repeat the
    # entire old research question (which may target a different relationship).
    terms={
        'service_unit_economics':('price cost to provide service','operator pricing direct costs','price list supplier charges'),
        'brokerage_spread':('broker commission supplier payment','intermediary fee customer charges','broker commission terms fee schedule'),
        'cash_timing':('customer payment terms payout','deposit settlement payment schedule','payment terms supplier invoice'),
        'market_demand':('completed orders sales volume','paid bookings annual report','transactions completed historical'),
        'fulfillment_capacity':('booking limit crew size capacity','maximum orders per day provider','service operating limits supply'),
        'acquisition':('how buyers book service','customer acquisition channel paid customers','sales channels buyer booking'),
        'risk_and_obligations':('operator liability refund terms','service provider obligations insurance','terms conditions cancellation'),
        'repeat_revenue':('recurring payments renewals','subscription renewal payment terms','repeat purchase recurring billing')}
    queries=[f'{topic} {t}' for t in terms[facet]]
    h=hypothesis or {}
    test=h.get('test_terms')
    if h.get('anchor')==facet and hypothesized_market(h):
        # The first search uses concise real market phrases; alternatives
        # independently seek both revenue and direct supplier costs.
        queries=[f'{topic} pricing fees',f'{topic} cost rates',f'{topic} commission terms' if facet=='brokerage_spread' else f'{topic} service price list']
    return queries

def words(text):
    return {w.rstrip('s') for w in re.findall('[a-z]{3,}',str(text).lower()) if w not in {'what','does','with','from','official','report','commercial','operator','which','evidence','about'}}

# What a company's own filing calls each question. SEC full-text search is a public, keyless service; it matches the
# body of the document, so a hit's title says who filed and never what the passage says.
FILING_TERMS={'service_unit_economics':'"cost of revenue"','brokerage_spread':'"take rate"','cash_timing':'"payment terms"',
    'market_demand':'"number of orders"','fulfillment_capacity':'capacity','acquisition':'"customer acquisition"',
    'risk_and_obligations':'refunds','repeat_revenue':'recurring'}

def filing_query(topic,extra=''):
    """The trade's own name as an exact phrase. Loose words match any filing that contains them anywhere: "last mile
    courier" returned a drug company. The phrase alone is the fallback; no filing is an honest answer."""
    found=re.findall(r'[a-z]+',topic.lower());size=3 if len(found)>2 and found[1] in {'on','of','and','to','in','for'} else 2
    phrase='"'+' '.join(found[:size])+'"'
    return (phrase+' '+extra,phrase) if extra else (phrase,)

class IncompleteSearchResponse(ValueError):
    """Provider returned an incomplete response; its leads retain no evidence authority."""
    def __init__(self, message, leads):
        super().__init__(message)
        self.leads = leads

def parse_filings(raw):
    doc=json.loads(raw);rows=[];companies=set()
    if not isinstance(doc,dict) or not isinstance(doc.get('hits'),dict):
        raise ValueError('SEC response missing hits envelope')
    envelope=doc['hits']; hits=envelope.get('hits')
    if not isinstance(hits,list):
        raise ValueError('SEC response missing valid hits list')
    total=envelope.get('total')
    if isinstance(total,dict):total=total.get('value')
    shards=doc.get('_shards')
    partial=bool(doc.get('error') or doc.get('timed_out') or
                 (isinstance(shards,dict) and shards.get('failed')) or
                 (not hits and isinstance(total,int) and total>0))
    for hit in hits:
        if not isinstance(hit,dict):
            partial=True
            continue
        src=hit.get('_source') or {}
        if not isinstance(src,dict) or any(k in src and not isinstance(src[k],list) for k in ('ciks','display_names')):
            partial=True
            continue
        adsh,_,name=str(hit.get('_id','')).partition(':');cik=str((src.get('ciks') or [''])[0]).lstrip('0')
        if not re.fullmatch(r'\d{10}-\d{2}-\d{6}',adsh) or not re.fullmatch(r'[\w.-]+\.html?',name) or not cik.isdigit() or cik in companies:continue
        companies.add(cik) # one filing per company: another year's copy of the same report is not another source
        who=re.sub(r'\s*\(CIK.*','',str((src.get('display_names') or [''])[0]))
        rows.append({'url':f'https://www.sec.gov/Archives/edgar/data/{cik}/{adsh.replace("-","")}/{name}','title':f'{who} {src.get("form","")} {src.get("file_date","")}'})
    if partial:
        raise IncompleteSearchResponse('SEC search response incomplete',rows[:MAX_RESULTS])
    return rows[:MAX_RESULTS]

def lead_eligible(provider,url,title,groups):
    # A filing was selected by its own text; each passage still has to be about the transaction (evidence_passages).
    if provider=='sec_full_text':return urlsplit(url).hostname=='www.sec.gov'
    return lead_matches_scope(url,title,groups)

def find_leads(query,known,*,fetcher=fetch,limit=2,topic_groups=None,filings=None):
    # Independent adapters. A blocked search provider cannot poison or
    # permanently terminate a commercial hypothesis.
    q=urlencode({'q':query})
    providers=[('bing_rss','https://www.bing.com/search?'+q+'&format=rss',parse_rss)]
    for f in filings or ():providers.append(('sec_full_text','https://efts.sec.gov/LATEST/search-index?'+urlencode({'q':f,'forms':'10-K,S-1'}),parse_filings))
    errors=[];found={};seen=set(known);target=words(query);sec_complete=False
    for provider,url,parse in providers:
        if provider=='sec_full_text' and sec_complete and found.get(provider):continue # the narrower query already answered
        try:
            # SEC full-text search answers a share of good requests with a 500 and the next one normally.
            for attempt in range(3 if provider=='sec_full_text' else 1):
                try:raw=fetcher(url);break
                except HTTPError as exc:
                    if exc.code!=500 or attempt==2:raise
                    time.sleep(1.5)
            rows=parse(raw)
            if provider=='sec_full_text':sec_complete=True
        except IncompleteSearchResponse as exc:
            # Preserve actual untrusted lead rows from an incomplete provider,
            # while keeping the failed search visible to the caller.
            errors.append({'provider':provider,'error':str(exc)[:160]})
            rows=exc.leads
        except (OSError,ValueError,ET.ParseError) as exc:
            errors.append({'provider':provider,'error':str(exc)[:160]});continue
        candidates=found.setdefault(provider,[])
        for row in rows:
            url=urldefrag(row.get('url',''))[0]
            if not public_url(url) or reference_trivia(url):continue
            if topic_groups is not None and not lead_eligible(provider,url,row.get('title',''),topic_groups):continue
            u=urlsplit(url);identity=(u.hostname.lower(),u.path.rstrip('/'),u.query)
            if identity in seen:continue
            overlap=len(target & words(row.get('title','')+' '+u.path))
            if provider!='sec_full_text' and overlap<2:continue
            seen.add(identity)
            candidates.append(dict(url=url,title=row.get('title','')[:240],provider=provider,overlap=overlap))
    # Each provider's best, in turn: a page of loosely matching websites must not crowd out the one filing.
    for provider,rows in found.items():
        if provider!='sec_full_text':rows.sort(key=lambda x:(-x['overlap'],x['url']))
    leads=[r for tier in zip(*[rows+[None]*(limit-len(rows)) if len(rows)<limit else rows[:limit] for rows in found.values()]) for r in tier if r] if found else []
    return {'query':query,'leads':leads[:limit*max(1,len(found))],'provider_errors':errors,'authority':'UNVERIFIED_DISCOVERY_METADATA_ONLY'}
