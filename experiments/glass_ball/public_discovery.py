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

# Domain anchors describe the real transaction, not an internal category label.
# They are search vocabulary only; they never assert a price, demand or profit.
SEARCH_PROTOCOL='transaction-topic-v2'
HYPOTHESIS_SEARCH_PROTOCOL='market-language-v3'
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

def find_leads(query,known,*,fetcher=fetch,limit=2,topic_groups=None):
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
            if not public_url(url) or reference_trivia(url):continue
            if topic_groups is not None and not lead_matches_scope(url,row.get('title',''),topic_groups):continue
            u=urlsplit(url);identity=(u.hostname.lower(),u.path.rstrip('/'),u.query)
            if identity in seen:continue
            overlap=len(target & words(row.get('title','')+' '+u.path))
            if overlap<2:continue
            seen.add(identity)
            candidates.append(dict(url=url,title=row.get('title','')[:240],provider=provider,overlap=overlap))
        if candidates:break
    candidates.sort(key=lambda x:(-x['overlap'],x['url']))
    return {'query':query,'leads':candidates[:limit],'provider_errors':errors,'authority':'UNVERIFIED_DISCOVERY_METADATA_ONLY'}
